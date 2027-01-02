# SPDX-License-Identifier: LGPL-2.1-or-later
"""Configuration Table > Spreadsheet: the table written to a file, and one read back with a list of
what will change first (configurations_sheet.py does the work; track D2)."""

import os

from . import configurations_sheet as cs
from . import layout_items, ui_icon, warn
from .compat import QtCore, QtWidgets
from .parameters_ui import ERROR_STYLE
from .i18n import tfmt, tjoin, tr, trn

FILTER = tr("Spreadsheet (*.xlsx);;CSV, a plain text table (*.csv)")
READ_FILTER = tr("Spreadsheet (*.xlsx *.csv *.txt)")
SHOWN = 500  # lines of a group in the list: more are counted


def menu(table):
    """The menu of the Spreadsheet button of the Configuration Table's window."""
    made = QtWidgets.QMenu(table)
    made.setObjectName("Fission180ConfigurationSpreadsheetMenu")
    later = lambda fn: lambda *_: QtCore.QTimer.singleShot(0, fn)
    made.addAction(tr("Export to a Spreadsheet...")).triggered.connect(later(lambda: ask_export(table)))
    made.addAction(tr("Import from a Spreadsheet...")).triggered.connect(later(lambda: ask_import(table)))
    return made


def ask_export(table):
    try:
        path, kind = QtWidgets.QFileDialog.getSaveFileName(
            table, tr("Export Configuration Table"), cs.default_path(table.doc), FILTER
        )
        if not path:
            return
        if "csv" in kind and not path.lower().endswith(".csv"):
            path = os.path.splitext(path)[0] + ".csv" if path.lower().endswith(".xlsx") else path + ".csv"
        done = cs.export_table(table.doc, path)
        table.say("")
        table.tell(
            trn(
                "{n} configuration written to {file}. Change it, save it, then Spreadsheet > Import.",
                "{n} configurations written to {file}. Change it, save it, then Spreadsheet > Import.",
                done["configurations"],
                file=done["path"],
            )
        )
    except Exception as exc:
        warn("configurations: export to a spreadsheet: %s" % exc)
        table.say(str(exc))


def ask_import(table):
    try:
        path, _kind = QtWidgets.QFileDialog.getOpenFileName(
            table, tr("Import Configuration Table"), os.path.dirname(cs.default_path(table.doc)), READ_FILTER
        )
        if path:
            table.importer = ImportDialog(table, path)
            table.importer.open()
    except Exception as exc:
        warn("configurations: import from a spreadsheet: %s" % exc)
        table.say(str(exc))


class ImportDialog(QtWidgets.QDialog):
    """What the file changes, what is new and what cannot be read; Import does it."""

    def __init__(self, table, path):
        super().__init__(table)
        self.table, self.path, self.plan = table, path, None
        self.setObjectName("Fission180ImportConfigurations")
        self.setWindowTitle(tr("Import Configuration Table: {file}", file=os.path.basename(path)))
        self.setWindowIcon(ui_icon("configuration_table"))
        self.setModal(True)
        self.resize(720, 460)
        layout = QtWidgets.QVBoxLayout(self)
        self.summary = QtWidgets.QLabel("")
        self.summary.setObjectName("Fission180ImportConfigurationsSummary")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.list = QtWidgets.QTreeWidget()
        self.list.setObjectName("Fission180ImportConfigurationsList")
        self.list.setHeaderLabels([tr("Configuration"), tr("Column"), tr("Now, or what is wrong"), tr("In the file"), tr("Line", about="number of the line in a file")])
        layout.addWidget(self.list, 1)
        self.delete = QtWidgets.QCheckBox("")
        self.delete.setObjectName("Fission180ImportConfigurationsDelete")
        self.delete.toggled.connect(lambda *_: self._state())
        layout.addWidget(self.delete)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet(ERROR_STYLE)
        layout.addWidget(self.message)
        foot = QtWidgets.QHBoxLayout()
        again = QtWidgets.QPushButton(tr("Read Again"))
        again.setObjectName("Fission180ImportConfigurationsAgain")
        again.setToolTip(tr("Read the file once more, after you changed and saved it"))
        again.setAutoDefault(False)
        again.clicked.connect(lambda *_: self.again())
        foot.addWidget(again)
        self.buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        self.buttons.button(QtWidgets.QDialogButtonBox.Ok).setText(tr("Import"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        foot.addWidget(self.buttons, 1)
        layout_items.add_layout(layout, foot)
        self.read()

    def again(self):
        try:
            self.read()
        except Exception as exc:
            self.plan = None
            self.list.clear()
            self.summary.setText("")
            self.message.setText("⚠ " + str(exc))
            self._state()

    def read(self):
        """Raises Error when the file is no table at all."""
        self.plan = cs.plan(self.table.doc, cs.read_file(self.path))
        self.message.setText("")
        self._fill()
        self._state()

    def _group(self, title, rows, warning=False):
        if not rows:
            return
        group = QtWidgets.QTreeWidgetItem(self.list, [("⚠ " if warning else "") + title + " (%d)" % len(rows)])
        group.setFirstColumnSpanned(True)
        group.setFlags(QtCore.Qt.ItemIsEnabled)
        for row in rows[:SHOWN]:
            item = QtWidgets.QTreeWidgetItem(group, [str(x) for x in row])
            for c, text in enumerate(row):
                item.setToolTip(c, str(text))
        if len(rows) > SHOWN:
            QtWidgets.QTreeWidgetItem(group, [trn("and {n} more", "and {n} more", len(rows) - SHOWN)])
        group.setExpanded(True)

    def _fill(self):
        plan = self.plan
        self.list.clear()
        self._group(
            tr("Cannot be read, stays as it is"),
            [
                (u["configuration"], u["column"], u["why"], u["text"], u["line"])
                for u in sorted(plan.unread, key=lambda u: u["line"])
            ],
            warning=True,
        )
        self._group(
            tr("Changes"), [(c["configuration"], c["column"], c["old"], c["new"], "") for c in plan.changes]
        )
        self._group(
            tr("New configurations"),
            [
                (n["name"], "", "", tjoin(", ", [tfmt("{column}: {value}", column=c, value=v) for c, v in n["words"].items()]), n["line"])
                for n in plan.new
            ],
        )
        self._group(
            tr("Renamed"), [(r["old"], tr("Configuration"), r["old"], r["new"], "") for r in plan.renamed]
        )
        stay = [m for m in plan.missing]
        self._group(
            tr("Not in the file"),
            [
                (m["name"], "", "", tr("the original: it always stays") if m["original"] else "", "")
                for m in stay
            ],
        )
        for c in range(self.list.columnCount()):
            self.list.resizeColumnToContents(c)
            if self.list.columnWidth(c) > 240:
                self.list.setColumnWidth(c, 240)
        gone = len([m for m in stay if not m["original"]])
        self.delete.setVisible(bool(gone))
        self.delete.setText(
            trn(
                "Delete the configuration that is not in the file",
                "Delete the {n} configurations that are not in the file",
                gone,
            )
        )
        if not gone:
            self.delete.setChecked(False)

    def _state(self):
        ok = self.buttons.button(QtWidgets.QDialogButtonBox.Ok)
        ok.setEnabled(self.plan is not None and self.plan.anything(self.delete.isChecked()))
        if self.plan is not None:
            self.summary.setText(cs.words(self.plan, self.delete.isChecked()))

    def accept(self):
        self.message.setText("")
        try:
            cs.apply(self.table.doc, self.plan, self.delete.isChecked())
        except Exception as exc:
            warn("configurations: import from a spreadsheet: %s" % exc)
            self.message.setText("⚠ " + str(exc))
            return
        said = cs.words(self.plan, self.delete.isChecked())
        super().accept()
        self.table.say("")
        self.table.tell(tr("From the file: {what}", what=said))
        QtCore.QTimer.singleShot(0, self.table._reload_later)
