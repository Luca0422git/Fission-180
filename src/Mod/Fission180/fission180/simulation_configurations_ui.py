# SPDX-License-Identifier: LGPL-2.1-or-later
"""SIMULATION > SOLVE > Solve Configurations: which size is strong enough. The window of
simulation_configurations.py: the configurations with a tick, what is asked of the part, a Solve
button that names the count, the progress with Cancel, and the table with the answer in words.

The window is in front while it solves (the design must not change under it); a timer gives the
solve its turns, so it repaints and Cancel works. Opened again it shows what the study keeps, and
finds out in the background which of it is still true. Spec:
docs/fission180/dev/briefs/track-together.md, part 1."""

import os

import FreeCADGui as Gui

from . import bodies, layout_items, ui_icon, warn
from . import simulation_configurations as sizes
from . import simulation_configurations_core as core
from . import simulation_core
from .compat import QtCore, QtGui, QtWidgets
from .number_box import NumberBox
from .simulation_dialogs import ERROR_STYLE, NOTE_STYLE, FocusBack, tick_style
from .i18n import tjoin, tr, trn

TURN_MS = 40  # between two turns of the solve
ROW = QtCore.Qt.UserRole
TITLES = {key: title for key, title, _here in simulation_core.STUDY_TYPES}
GOOD, BAD = "#3cc46a", "#ff8a80"


class SolveConfigurationsDialog(FocusBack, QtWidgets.QDialog):
    def __init__(self, study):
        super().__init__(Gui.getMainWindow())
        self.study, self.doc = study, study.Document
        self.kind = sizes.kind_of(study)
        self.run = None  # the simulation_configurations.Run at work
        self.table_rows = []
        self.setObjectName("Fission180SimConfigurations")
        self.setWindowTitle(tr("Solve Configurations: {study}", study=study.Label))
        self.setWindowIcon(ui_icon("sim_solve_configurations"))
        self.setModal(True)
        self.resize(900, 480)
        layout = QtWidgets.QVBoxLayout(self)
        head = QtWidgets.QLabel(
            tr("Solves this {study_type} study for every ticked configuration, one after the other, and "
            "compares them. The design stays as it is.", study_type=TITLES[self.kind])
        )
        head.setWordWrap(True)
        head.setStyleSheet(NOTE_STYLE)
        layout.addWidget(head)
        layout_items.add_layout(layout, self._asked())
        self.table = QtWidgets.QTableWidget(0, 0)
        self.table.setObjectName("Fission180SimConfigurationsTable")
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setWordWrap(True)  # (why a row failed takes a sentence or two)
        self.table.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.table.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        tick_style(self.table)
        self.table.itemChanged.connect(lambda *_: self._state())
        self.table.itemSelectionChanged.connect(self._state)
        layout.addWidget(self.table, 1)
        self.answer = QtWidgets.QLabel("")
        self.answer.setObjectName("Fission180SimConfigurationsAnswer")
        self.answer.setWordWrap(True)
        self.answer.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        layout.addWidget(self.answer)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setObjectName("Fission180SimConfigurationsProgress")
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        layout.addWidget(self.bar)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180SimConfigurationsMessage")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        layout_items.add_layout(layout, self._buttons())
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(TURN_MS)
        self.timer.timeout.connect(self._turn)
        self.fill(first=True)
        self._check()

    # -- its parts
    def _asked(self):
        """What is asked of the part: a tick and a number."""
        row = QtWidgets.QHBoxLayout()
        self.asks = QtWidgets.QCheckBox(core.wish(self.kind)[1])
        self.asks.setObjectName("Fission180SimConfigurationsAsks")
        self.box = NumberBox()
        self.box.setObjectName("Fission180SimConfigurationsTarget")
        self.box.setDecimals(2)
        self.box.setRange(-459.67 if self.kind == "thermal" else 0.01, 1e9)
        now, unit = sizes.target_shown(self.study, sizes.target(self.study))
        self.box.setSuffix(" " + unit if unit else "")
        self.asks.setChecked(now is not None)
        start = {"modal": 100.0, "thermal": 80.0, "injection_molding": 90.0}.get(self.kind, 3.0)
        if now is None:
            now = sizes.target_shown(self.study, start)[0]
        self.box.setValue(now)
        self.box.setEnabled(self.asks.isChecked())
        self.box.setToolTip(tr("What each configuration is compared with"))
        self.asks.toggled.connect(self._target)
        self.box.editingFinished.connect(self._target)
        self.box.valueChanged.connect(self._stepped)
        row.addWidget(self.asks)
        row.addWidget(self.box)
        row.addStretch(1)
        return row

    def _buttons(self):
        row = QtWidgets.QHBoxLayout()
        self.export = QtWidgets.QPushButton(tr("Export CSV..."))
        self.export.setObjectName("Fission180SimConfigurationsExport")
        self.export.setToolTip(tr("Write the table to a file that Excel opens"))
        self.export.clicked.connect(self.ask_export)
        self.show_one = QtWidgets.QPushButton(tr("Show"))
        self.show_one.setObjectName("Fission180SimConfigurationsShow")
        self.show_one.setToolTip(
            tr("Make the selected configuration the active one and solve it, to see its coloured "
            "results on the model")
        )
        self.show_one.clicked.connect(self._show)
        self.go = QtWidgets.QPushButton(tr("Solve"))
        self.go.setObjectName("Fission180SimConfigurationsGo")
        self.go.clicked.connect(self.solve)
        self.close_button = QtWidgets.QPushButton(tr("Close"))
        self.close_button.setObjectName("Fission180SimConfigurationsClose")
        self.close_button.clicked.connect(self.reject)
        for button in (self.export, self.show_one, self.go, self.close_button):
            button.setAutoDefault(False)  # (Enter ends the typing of the number, no more)
        row.addWidget(self.export)
        row.addWidget(self.show_one)
        row.addStretch(1)
        row.addWidget(self.go)
        row.addWidget(self.close_button)
        return row

    # -- the table
    def fill(self, first=False):
        """Every configuration with what is known of it; the ticks and the selection stay."""
        ticked, chosen = (None if first else set(self.ticked())), self.selected()
        rows = self.table_rows = sizes.rows(self.study)
        asked = sizes.target(self.study)
        units, number = sizes.unit_words(self.doc), sizes.shown(self.doc, unit=False)
        worst = core.worst(self.kind, rows)
        main = core.judged_by(self.kind, rows)
        head = core.headers(self.kind, units) + [tr("Result")]
        self.table.blockSignals(True)
        try:
            self.table.setColumnCount(len(head))
            self.table.setHorizontalHeaderLabels(head)
            self.table.setRowCount(len(rows))
            for r, row in enumerate(rows):
                texts = core.cells(self.kind, row, number)
                said = core.verdict(self.kind, row, asked, worst[None])
                last = core.status(row, said)
                if row.get("state") and row["fresh"] is None and self._checking():
                    last = tr("Looking whether it is still so...")
                for c, text in enumerate(texts + [last]):
                    item = QtWidgets.QTableWidgetItem(text)
                    if 0 < c < len(texts):
                        item.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                    if row.get("state") and not core.counts(row):
                        item.setForeground(QtGui.QBrush(QtGui.QColor("#9aa4b2")))
                    self.table.setItem(r, c, item)
                self.table.item(r, len(texts)).setToolTip(last)
                name = self.table.item(r, 0)
                name.setData(ROW, row["id"])
                name.setFlags(name.flags() | QtCore.Qt.ItemIsUserCheckable)
                on = ticked is None or row["id"] in ticked
                name.setCheckState(QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)
                if row["active"]:
                    font = name.font()
                    font.setBold(True)
                    name.setFont(font)
                    name.setToolTip(tr("The active configuration"))
                self._colour(r, row, asked, main)
                if row["id"] == chosen:
                    self.table.selectRow(r)
        finally:
            self.table.blockSignals(False)
        self._widths()
        said = sizes.answer(self.study, rows, asked)
        self.answer.setText(tjoin("\n", said))
        self._state()

    def _widths(self):
        """The numbers as wide as they are, the rest for the last column, which wraps."""
        header, last = self.table.horizontalHeader(), self.table.columnCount() - 1
        header.setMinimumSectionSize(40)
        for c in range(last):
            header.setSectionResizeMode(c, QtWidgets.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(last, QtWidgets.QHeaderView.Stretch)
        self.table.resizeRowsToContents()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        try:
            self.table.resizeRowsToContents()
        except Exception as exc:
            warn("solve configurations: %s" % exc)

    def _colour(self, r, row, asked, main):
        """The number that decides, green or red (the last column says it in words)."""
        good = core.reaches(self.kind, row, asked)
        if good is None or main not in core.keys(self.kind):
            return
        item = self.table.item(r, 2 + core.keys(self.kind).index(main))
        item.setForeground(QtGui.QBrush(QtGui.QColor(GOOD if good else BAD)))

    def ticked(self):
        """[row id] of the ticked configurations, in the table's order."""
        items = [self.table.item(r, 0) for r in range(self.table.rowCount())]
        return [i.data(ROW) for i in items if i is not None and i.checkState() == QtCore.Qt.Checked]

    def selected(self):
        r = self.table.currentRow()
        item = self.table.item(r, 0) if r >= 0 and self.table.selectedItems() else None
        return item.data(ROW) if item is not None else None

    def _checking(self):
        return self.run is not None and not self.run.solve

    def _solving(self):
        return self.run is not None and self.run.solve

    def _state(self):
        """What can be clicked now."""
        count, busy = len(self.ticked()), self._solving()
        self.go.setText(trn("Solve {n} Configuration", "Solve {n} Configurations", count) if count else tr("Solve"))
        self.go.setEnabled(count > 0 and not busy)
        self.go.setToolTip("" if count else tr("Tick a configuration first"))
        self.close_button.setText(tr("Cancel") if busy else tr("Close"))
        self.show_one.setEnabled(not busy and self.selected() is not None)
        self.export.setEnabled(not busy and any(r.get("state") for r in self.table_rows))
        self.table.setEnabled(not busy)
        self.asks.setEnabled(not busy)
        self.box.setEnabled(not busy and self.asks.isChecked())
        self.bar.setVisible(busy)

    def say(self, text, error=False):
        self.message.setStyleSheet(ERROR_STYLE if error else NOTE_STYLE)
        self.message.setText(text)

    # -- what is asked
    def _stepped(self, *_):
        if self.box._typed is None:  # (an arrow of the box: no typing that is still going on)
            self._target()

    def _target(self, *_):
        try:
            value = self.box.value() if self.asks.isChecked() else None
            sizes.set_target(self.study, sizes.target_typed(self.study, value))
            self.say("")
            self.fill()
        except Exception as exc:
            self.say(str(exc), error=True)

    # -- at work
    def solve(self):
        try:
            chosen = self.ticked()
            if not chosen or self._solving():
                return
            self._stop()
            self.run = sizes.Run(self.study, chosen)
            self.say(tr("Making a copy of the design..."))
            self._state()
            self.timer.start()
        except Exception as exc:
            self.run = None
            self._state()
            self.say(str(exc), error=True)

    def _check(self):
        """Which of the kept results are still true: found out while the window is open."""
        if sizes.unknown(self.study):
            self.run = sizes.Run(self.study, solve=False)
            self.say(tr("Looking which results are still true..."))
            self.fill()
            self.timer.start()

    def _turn(self):
        try:
            run = self.run
            if run is None:
                self.timer.stop()
                return
            before = run.done
            state = run.poll()
            if self.run is not run:
                return  # (closed meanwhile)
            if state != "running":
                self._ended(run, state)
                return
            if run.solve:
                self.bar.setValue(int(1000 * run.progress))
                self.say(tr("{doing} ({number} of {count})", doing=run.message, number=max(run.number, 1), count=run.count))
            if run.done != before:
                self.fill()
        except Exception as exc:
            warn("solve configurations: %s" % exc)
            self._stop()
            self.say(str(exc), error=True)
            self._state()

    def _ended(self, run, state):
        self.timer.stop()
        self.run = None
        if not bodies.alive(self.study):
            self.reject()
            return
        self.fill()
        if state == "failed":
            self.say(run.message, error=True)
        elif not run.solve:
            self.say("")
        elif state == "cancelled":
            done = len(run.solved) + len(run.failed)
            self.say(tr("Cancelled: {done} of {count} finished; what they gave is kept.", done=done, count=run.count))
        else:
            self.say("")

    def _stop(self):
        """End the work now (the hidden copy is closed, the solver stopped)."""
        self.timer.stop()
        run, self.run = self.run, None
        if run is not None and run.state == "running":
            run.cancel()
            while run.poll() == "running":
                pass

    def reject(self):
        """Cancel while it solves (Esc too): what is done is kept; else the window closes."""
        try:
            if self._solving() and bodies.alive(self.study):
                self.say(tr("Stopping..."))
                self.run.cancel()
                return
            self._stop()
        except Exception as exc:
            warn("solve configurations: %s" % exc)
        super().reject()

    def closeEvent(self, event):
        try:
            self._stop()
        except Exception as exc:
            warn("solve configurations: %s" % exc)
        super().closeEvent(event)

    # -- afterwards
    def ask_export(self):
        try:
            from . import export_ui

            name = "".join(
                "_" if ch in '<>:"/\\|?*' else ch
                for ch in "%s - %s.csv" % (self.doc.Label or "Design", self.study.Label)
            )
            start = os.path.join(export_ui._home(self.doc), name)
            path = export_ui._save_dialog(tr("Export CSV"), start, "CSV (*.csv)")
            if not path:
                return
            if not path.lower().endswith(".csv"):
                path += ".csv"
            sizes.write_csv(self.study, path, self.table_rows)
            export_ui._remember_folder(path)
            self.say(tr("Written: {path}", path=path))
        except Exception as exc:
            self.say(str(exc), error=True)

    def _show(self):
        """The selected configuration becomes the active one and is solved the usual way."""
        from . import commands, configurations, simulation_solve_dialog

        try:
            row_id = self.selected()
            if row_id is None or self._solving():
                return
            self._stop()
            broken = configurations.activate(self.doc, row_id)
            if broken:
                self.fill()
                self.say(broken, error=True)
                return
            study = self.study
            self.accept()
            simulation_solve_dialog.start([study])
        except Exception as exc:
            warn("solve configurations: %s" % exc)
            commands.tell(str(exc))


def open_dialog(study):
    """The window for a study, or None after telling why there is none."""
    from . import commands, simulation, simulation_solve_dialog

    if not commands.finish_open_dialog():
        return None
    why = sizes.problem(study.Document)
    if not why:
        try:
            simulation._binary("ccx")
        except simulation.SimulationError as exc:
            why = str(exc)
    if why:
        commands.tell(why)
        return None
    if simulation_solve_dialog.solving():
        simulation_solve_dialog.show_status()
        commands.tell(tr("A solve is running: wait for it or cancel it."))
        return None
    dialog = SolveConfigurationsDialog(study)
    dialog.show()
    return simulation_solve_dialog._keep(dialog)

