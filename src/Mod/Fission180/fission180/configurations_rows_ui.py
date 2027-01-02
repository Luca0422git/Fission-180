# SPDX-License-Identifier: LGPL-2.1-or-later
"""Configuration Table > Check All: every configuration built aside, with what fails in it, its volume,
mass and size (configurations_rows.py does the work; track D2). The design stays free to work on: the
window holds no command, and the work is done by another program where there can be one."""

import FreeCAD as App

from . import configurations_rows as cr
from . import design_units, layout_items, properties_core, ui_icon, warn
from .compat import QtCore, QtWidgets
from .parameters_ui import ERROR_STYLE
from .i18n import tr, trn

ROW = QtCore.Qt.UserRole


class CheckWindow(QtWidgets.QDialog):
    def __init__(self, table):
        super().__init__(table)
        self.table, self.check, self._shown = table, None, None
        self.setObjectName("Fission180CheckConfigurations")
        self.setWindowTitle(tr("Check All Configurations"))
        self.setWindowIcon(ui_icon("configuration_table"))
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.resize(720, 360)
        layout = QtWidgets.QVBoxLayout(self)
        self.summary = QtWidgets.QLabel("")
        self.summary.setObjectName("Fission180CheckConfigurationsSummary")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setMaximumHeight(8)
        layout.addWidget(self.bar)
        self.list = QtWidgets.QTreeWidget()
        self.list.setObjectName("Fission180CheckConfigurationsList")
        self.list.setRootIsDecorated(False)
        self.list.setHeaderLabels([tr("Configuration"), tr("Volume"), tr("Mass"), tr("Size"), tr("What fails")])
        self.list.setToolTip(tr("Double-click a configuration to make it the active one"))
        self.list.itemDoubleClicked.connect(lambda item, _c: self._activate(item.data(0, ROW)))
        self.list.currentItemChanged.connect(lambda *_: self._tell())
        layout.addWidget(self.list, 1)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180CheckConfigurationsMessage")
        self.message.setWordWrap(True)
        self.message.setStyleSheet(ERROR_STYLE)
        layout.addWidget(self.message)
        foot = QtWidgets.QHBoxLayout()
        self.again = QtWidgets.QPushButton(tr("Stop"))
        self.again.setObjectName("Fission180CheckConfigurationsAgain")
        self.again.setAutoDefault(False)
        self.again.clicked.connect(lambda *_: self.stop() if self._running() else self.start())
        foot.addWidget(self.again)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
        for button in buttons.buttons():
            button.setAutoDefault(False)
        buttons.rejected.connect(self.reject)
        foot.addWidget(buttons, 1)
        layout_items.add_layout(layout, foot)
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self._tick)
        self.start()

    def _running(self):
        return self.check is not None and self.check.running

    def start(self):
        self.stop()
        try:
            self.check = cr.Check(self.table.doc)
            self.message.setText("")
        except Exception as exc:
            warn("configurations: Check All: %s" % exc)
            self.check = None
            self.message.setText("⚠ " + str(exc))
        self._shown = None
        self.show_results()
        self.timer.start()

    def stop(self):
        if self.check is not None:
            self.check.stop()
            self.show_results()

    def _tick(self):
        """What is new is shown; when all is done it only looks whether the design has changed since."""
        try:
            if self.check is None or self.check.doc_name not in App.listDocuments():
                self.close()
                return
            was = self.check.running
            self.check.poll()
            self.show_results()
            if was and not self.check.running:
                self.table._reload_later()  # (the marks in the table)
        except Exception as exc:
            warn("configurations: Check All: %s" % exc)

    def show_results(self):
        check = self.check
        running = self._running()
        self.again.setText(tr("Stop") if running else tr("Check Again"))
        self.bar.setVisible(running)
        if check is None:
            self.summary.setText("")
            self.list.clear()
            return
        old = set() if running else check.outdated()
        state = (len(check.results), check.now, running, check.error, frozenset(old))
        if state == self._shown:
            return
        self._shown = state
        self.bar.setRange(0, len(check.rows))
        self.bar.setValue(len(check.results))
        said = check.words()
        if old:
            said += " " + (
                tr("The design has changed since: check again.")
                if len(old) == len(check.rows)
                else trn("{n} changed since: check again.", "{n} changed since: check again.", len(old))
            )
        self.summary.setText(said)
        unit = design_units.length_unit(self.table.doc)
        self.list.blockSignals(True)
        self.list.clear()
        self.list.blockSignals(False)
        for row_id in check.rows:
            got = check.results.get(row_id)
            words = [check.names.get(row_id, "")] + self._words(got, row_id, unit)
            item = QtWidgets.QTreeWidgetItem(self.list, words)
            item.setData(0, ROW, row_id)
            item.setToolTip(4, words[4])
            if got is not None and not got["ok"]:
                item.setIcon(0, warning_icon(self))
            if row_id in old:
                item.setDisabled(True)
                item.setToolTip(0, tr("Changed since it was checked"))
        for c in range(4):
            self.list.resizeColumnToContents(c)
        self._tell()

    def _tell(self):
        """The whole reason of the row clicked, or of the first that fails, under the list: the column cuts
        it off."""
        now = self.list.currentItem()
        items = [now] if now is not None else []
        items += [self.list.topLevelItem(i) for i in range(self.list.topLevelItemCount())]
        whys = [item.text(4) for item in items if item.text(4)]
        if self.check is not None:
            self.message.setText(whys[0] if whys else "")

    def _words(self, got, row_id, unit):
        if got is None:
            return ["...", "", "", ""] if row_id == self.check.now else ["", "", "", ""]
        if not got["ok"]:
            return ["", "", "", got["why"]]
        if not got["bodies"]:
            return ["", "", "", tr("Nothing is shown in it.")]
        factor = properties_core.MM_PER_UNIT.get(unit, 1.0)
        size = " x ".join(properties_core.number(v / factor) for v in got["size"])
        return [
            properties_core.pretty(properties_core.volume_text(got["volume"], unit)),
            properties_core.mass_text(got["mass"], unit),
            "%s %s" % (size, unit),
            "",
        ]

    def _activate(self, row_id):
        if row_id:
            self.table.activate(row_id)

    def marks(self):
        """{row id: why} of the configurations that cannot be built, as far as that still holds."""
        if self.check is None:
            return {}
        old = self.check.outdated()
        return {i: r["why"] for i, r in self.check.results.items() if not r["ok"] and i not in old}

    def done(self, result):
        self.timer.stop()
        if self.check is not None:
            self.check.stop()
        self.table.checker = None
        super().done(result)
        self.table._reload_later()


def warning_icon(widget):
    return widget.style().standardIcon(QtWidgets.QStyle.SP_MessageBoxWarning)


def open_check(table):
    from .configurations_ui import _finish_open_command

    try:
        if table.checker is not None:
            if not table.checker._running():
                table.checker.start()
        elif _finish_open_command():
            table.checker = CheckWindow(table)
        if table.checker is not None:
            table.checker.show()
            table.checker.raise_()
        return table.checker
    except Exception as exc:
        warn("configurations: Check All: %s" % exc)
        table.say(str(exc))
        return None
