# SPDX-License-Identifier: LGPL-2.1-or-later
"""TABLES > Revision Table: the sheet's revision table (drawing_revisions.py) made in its top
right corner the first time, and its rows typed in the dialog (REV, DESCRIPTION, DATE, BY);
Add Revision adds a row with the next letter, today's date and the user; Delete Row takes the
selected row away. The table on the sheet follows each change; OK keeps it (one undo step),
Cancel puts it back as it was. Double-click the table to edit it again."""

from . import commands, drawing_revisions, drawing_ui, warn
from .compat import QtWidgets
from .drawing_ui import DrawingPanel
from .i18n import tr


class RevisionTablePanel(DrawingPanel):
    title = tr("Revision Table")
    icon = "dw_table"

    def __init__(self, page, table=None):
        super().__init__(page, self.title)
        self.table = table or drawing_revisions.revision_table_of(page)
        if self.table is None:
            self.table = drawing_revisions.add_revision_table(page)
        self.grid = QtWidgets.QTableWidget(0, len(drawing_revisions.COLUMNS))
        self.grid.setObjectName("Fission180RevisionRows")
        # (as drawing_core.REVISION_COLUMNS writes them on the sheet, in English there)
        headings = {
            "Rev": tr("REV", about="revision, a table's heading"),
            "Description": tr("DESCRIPTION"),
            "Date": tr("DATE"),
            "By": tr("BY", about="who made the revision, a table's heading"),
        }
        self.grid.setHorizontalHeaderLabels([headings[c[0]] for c in drawing_revisions.COLUMNS])
        self.grid.horizontalHeader().setStretchLastSection(True)
        self.grid.setMinimumHeight(140)
        self.layout.addRow(self.grid)
        buttons = QtWidgets.QHBoxLayout()
        self.add_button = QtWidgets.QPushButton(tr("Add Revision"))
        self.add_button.setObjectName("Fission180AddRevision")
        self.delete_button = QtWidgets.QPushButton(tr("Delete Row"))
        self.delete_button.setObjectName("Fission180DeleteRevision")
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.delete_button)
        holder = QtWidgets.QWidget()
        holder.setLayout(buttons)
        self.layout.addRow(holder)
        self._fill(drawing_revisions.rows_of(self.table))
        self.grid.cellChanged.connect(self._changed)
        self.add_button.clicked.connect(self.add_row)
        self.delete_button.clicked.connect(self.delete_row)
        self.finish_layout()
        self.say(tr("Type into the rows; Add Revision for a new one. OK keeps the table."))

    def _fill(self, rows):
        self.grid.blockSignals(True)
        self.grid.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, (key, _caption, _w) in enumerate(drawing_revisions.COLUMNS):
                self.grid.setItem(r, c, QtWidgets.QTableWidgetItem(row.get(key, "")))
        self.grid.blockSignals(False)

    def rows(self):
        out = []
        for r in range(self.grid.rowCount()):
            row = {}
            for c, (key, _caption, _w) in enumerate(drawing_revisions.COLUMNS):
                item = self.grid.item(r, c)
                row[key] = item.text() if item is not None else ""
            out.append(row)
        return out

    def _changed(self, *_args):
        try:
            drawing_revisions.set_rows(self.table, self.rows())
            self.schedule()
        except Exception as exc:
            warn("revision table: %s" % exc)

    def add_row(self, description="Description of the change"):  # no-tr
        try:
            rows = drawing_revisions.add_revision(self.table, description)
            self._fill(rows)
            self.grid.setCurrentCell(len(rows) - 1, 1)
            self.schedule()
        except Exception as exc:
            warn("revision table: %s" % exc)

    def delete_row(self):
        try:
            row = self.grid.currentRow()
            if row < 0:
                self.message.setText(tr("Click a row first."))
                return
            rows = self.rows()
            del rows[row]
            self._fill(drawing_revisions.set_rows(self.table, rows))
            self.schedule()
        except Exception as exc:
            warn("revision table: %s" % exc)


class RevisionTableCommand(drawing_ui._Base):
    title = tr("Revision Table")
    tip = tr("The sheet's revisions: what changed, when and by whom")
    icon = "dw_table"

    def run(self):
        drawing_ui._start(RevisionTablePanel)


def edit_at(page, point):
    """A double-click on the sheet's revision table opens its dialog. False when it is not
    under the mouse."""
    table = drawing_revisions.revision_table_of(page)
    if table is None:
        return False
    x0, y0, x1, y1 = drawing_revisions.rect_of(table)
    if not (x0 <= point[0] <= x1 and y0 <= point[1] <= y1):
        return False
    if not commands.finish_open_dialog():
        return True
    drawing_ui._open_panel(lambda: RevisionTablePanel(page, table), "Revision Table")  # no-tr
    return True


COMMANDS = {"Fission180_DrawingRevisionTable": RevisionTableCommand}
