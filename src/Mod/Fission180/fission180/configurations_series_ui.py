# SPDX-License-Identifier: LGPL-2.1-or-later
"""Configuration Table > Add Series: a range or a list of one column, or every combination of two,
with the count, the names and the values to see before anything is added (configurations_series.py
does the work; track D2)."""

from . import configurations_series as cs
from . import configurations_core as core
from . import layout_items, parameters_complete, ui_icon, warn
from .compat import QtCore, QtWidgets
from .parameters_ui import ERROR_STYLE
from .i18n import tjoin, tr, trn

RANGE, LIST = 0, 1


class _Slot(QtWidgets.QGroupBox):
    """One column that varies: which, and its values (a range, a typed list, or ticks)."""

    changed = QtCore.Signal()

    def __init__(self, title, columns, optional):
        super().__init__(title)
        self.setObjectName("Fission180Series" + title.replace(" ", ""))
        self.columns = columns
        form = QtWidgets.QFormLayout(self)
        self.column = QtWidgets.QComboBox()
        if optional:
            self.column.addItem(tr("None", about="no column, rule, symmetry, tolerance or material condition"), None)
        for column in columns:
            self.column.addItem(column.label, column.id)
        form.addRow(tr("Column"), self.column)
        self.how = QtWidgets.QComboBox()
        self.how.addItems([tr("From, to, step"), tr("A list of values")])
        form.addRow(tr("Values"), self.how)
        self.first, self.last, self.step = (QtWidgets.QLineEdit() for _i in range(3))
        for box, name in ((self.first, "First"), (self.last, "Last"), (self.step, "Step")):
            box.setObjectName("Fission180Series" + name)
            parameters_complete.mark(box)
            form.addRow({"First": tr("From", about="where a range begins"), "Last": tr("To", about="where a range ends"), "Step": tr("Step", about="from one simulated point to the next")}[name], box)
            box.textChanged.connect(lambda *_: self.changed.emit())
        self.typed = QtWidgets.QLineEdit()
        self.typed.setObjectName("Fission180SeriesList")
        self.typed.setPlaceholderText("50; 75; 120")
        self.typed.textChanged.connect(lambda *_: self.changed.emit())
        form.addRow(tr("List"), self.typed)
        self.ticks = QtWidgets.QListWidget()
        self.ticks.setObjectName("Fission180SeriesTicks")
        self.ticks.setMaximumHeight(150)
        self.ticks.itemChanged.connect(lambda *_: self.changed.emit())
        form.addRow(tr("Values"), self.ticks)
        self.form = form
        self.column.currentIndexChanged.connect(lambda *_: self._picked())
        self.how.currentIndexChanged.connect(lambda *_: self._show())
        self._picked()

    def chosen(self):
        return next((c for c in self.columns if c.id == self.column.currentData()), None)

    def _picked(self):
        """Another column: its values to tick, or a range that starts at what the design has."""
        column = self.chosen()
        self.ticks.blockSignals(True)
        self.ticks.clear()
        try:
            for value, words in self._choices(column):
                item = QtWidgets.QListWidgetItem(words, self.ticks)
                item.setData(QtCore.Qt.UserRole, value)
                on = column.kind in core.SWITCHES
                item.setCheckState(QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)
        except ValueError as exc:
            warn("configurations: %s" % exc)
        finally:
            self.ticks.blockSignals(False)
        self._show()

    def _choices(self, column):
        if column is None or column.size:
            return []
        if column.kind in core.SWITCHES:
            on, off = core.SWITCHES[column.kind]
            return [(True, on), (False, off)]
        return column.choices()

    def _row(self, widget, shown):
        widget.setVisible(shown)
        label = self.form.labelForField(widget)
        if label is not None:
            label.setVisible(shown)

    def _show(self):
        column = self.chosen()
        size = column is not None and column.size
        ticks = self.ticks.count() > 0
        ranged = size and self.how.currentIndex() == RANGE
        self._row(self.how, size)
        for box in (self.first, self.last, self.step):
            self._row(box, ranged)
            box.setPlaceholderText(column.unit if size else "")
        self._row(self.typed, column is not None and not ranged and not ticks)
        self._row(self.ticks, ticks)
        self.changed.emit()

    def values(self):
        """((column, values), note) or None without a column. Raises Error with what is missing."""
        column = self.chosen()
        if column is None:
            return None
        if self.ticks.count():
            items = [self.ticks.item(i) for i in range(self.ticks.count())]
            found = [i.data(QtCore.Qt.UserRole) for i in items if i.checkState() == QtCore.Qt.Checked]
            if not found:
                raise cs.Error(tr("Tick the values of {column}.", column=column.label))
            return (column, found), ""
        if column.size and self.how.currentIndex() == RANGE:
            values, note = cs.ranged(column, self.first.text(), self.last.text(), self.step.text())
            return (column, values), note
        return (column, cs.listed(column, cs.split_list(self.typed.text()))), ""


class SeriesDialog(QtWidgets.QDialog):
    def __init__(self, table):
        super().__init__(table)
        self.table, self.plan = table, None
        self.setObjectName("Fission180AddSeries")
        self.setWindowTitle(tr("Add Series"))
        self.setWindowIcon(ui_icon("configuration_table"))
        self.setModal(True)
        self.resize(620, 620)
        layout = QtWidgets.QVBoxLayout(self)
        self.columns = cs.fields(table.doc)
        self.slots = [
            _Slot(tr("First column"), self.columns, False),
            _Slot(tr("Combined with"), self.columns, True),
        ]
        for slot in self.slots:
            layout.addWidget(slot)
        form = QtWidgets.QFormLayout()
        self.pattern = QtWidgets.QLineEdit()
        self.pattern.setObjectName("Fission180SeriesName")
        self.pattern.setToolTip(
            tr(
                "What stands in braces is replaced by the value of that column, {number} by the number",
                number="{n}",
            )
        )
        form.addRow(tr("Name"), self.pattern)
        self.hint = QtWidgets.QLabel(
            tr(
                "{columns} in the name writes the value of that column, {number} counts 1, 2, 3.",
                columns=tjoin(tr(" or ", about="between the names of a list"), ["{%s}" % c.word for c in self.columns]),
                number="{n}",
            )
        )
        self.hint.setTextFormat(QtCore.Qt.PlainText)
        self.hint.setWordWrap(True)
        form.addRow("", self.hint)
        layout_items.add_layout(layout, form)
        self.summary = QtWidgets.QLabel("")
        self.summary.setObjectName("Fission180SeriesSummary")
        self.summary.setTextFormat(QtCore.Qt.PlainText)
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.list = QtWidgets.QTreeWidget()
        self.list.setObjectName("Fission180SeriesPreview")
        self.list.setRootIsDecorated(False)
        self.list.setHeaderLabels([tr("Configuration")])
        layout.addWidget(self.list, 1)
        self.message = QtWidgets.QLabel("")
        self.message.setTextFormat(QtCore.Qt.PlainText)
        self.message.setWordWrap(True)
        self.message.setStyleSheet(ERROR_STYLE)
        layout.addWidget(self.message)
        self.buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        # (a moment after the last key: 500 names are not worked out for every letter)
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.refresh)
        self.pattern.textChanged.connect(lambda *_: self.timer.start())
        for slot in self.slots:
            slot.changed.connect(self._changed)
        self._changed()
        self.refresh()

    def _changed(self):
        columns = [c for c in (slot.chosen() for slot in self.slots) if c is not None]
        self.pattern.setPlaceholderText(cs.default_pattern(columns))
        self.timer.start()

    def refresh(self):
        """The count, the names and the values as they would be now."""
        self.timer.stop()
        self.plan = None
        said = ""
        self.list.clear()
        try:
            found = [v for v in (slot.values() for slot in self.slots) if v is not None]
            self.plan = cs.plan(
                self.table.doc, [v for v, _note in found], self.pattern.text(), [n for _v, n in found]
            )
        except ValueError as exc:
            said = str(exc)
        except Exception as exc:
            warn("configurations: Add Series: %s" % exc)
            said = str(exc) or exc.__class__.__name__
        self.message.setText(said)
        rows = self.plan.rows if self.plan is not None else []
        self.summary.setText(self.plan.words() if self.plan is not None else "")
        if self.plan is not None:
            self.list.setHeaderLabels([tr("Configuration")] + [c.label for c in self.plan.columns])
            self.list.addTopLevelItems([QtWidgets.QTreeWidgetItem([r["name"]] + r["words"]) for r in rows])
            for c in range(self.list.columnCount()):
                self.list.resizeColumnToContents(c)
        ok = self.buttons.button(QtWidgets.QDialogButtonBox.Ok)
        ok.setEnabled(bool(rows))
        ok.setText(tr("Add {count}", count=len(rows)) if rows else tr("Add"))

    def accept(self):
        self.refresh()  # (what is typed now, not what was a moment ago)
        if self.plan is None or not self.plan.rows:
            return
        try:
            names = cs.make(self.table.doc, self.plan)
        except Exception as exc:
            warn("configurations: Add Series: %s" % exc)
            self.message.setText(str(exc))
            return
        super().accept()
        self.table.say("")
        self.table.tell(trn("{n} configuration added.", "{n} configurations added.", len(names)))
        QtCore.QTimer.singleShot(0, self.table._reload_later)


def open_series(table):
    from .configurations_ui import _finish_open_command

    try:
        if not _finish_open_command():
            return None
        table.series = SeriesDialog(table)
        table.series.open()
        return table.series
    except Exception as exc:
        warn("configurations: Add Series: %s" % exc)
        table.say(str(exc))
        return None
