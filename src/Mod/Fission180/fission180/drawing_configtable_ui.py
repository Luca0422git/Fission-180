# SPDX-License-Identifier: LGPL-2.1-or-later
"""TABLES > Configuration Table (drawing_configtable.py): tick the columns, drag them into the
order wanted, click where the table's top left corner goes. Double-click a table: the same
dialog with its columns."""

from . import drawing_configtable, drawing_tools, drawing_ui
from .compat import QtCore, QtWidgets
from .drawing_ui import DrawingPanel
from .i18n import tr


class ConfigurationTablePanel(DrawingPanel):
    title = tr("Configuration Table")
    icon = "dw_table"

    def __init__(self, page, table=None):
        super().__init__(page, self.title)
        self.table = table
        self.editing = table is not None
        found = drawing_configtable.choices(page.Document)  # (raises: no configurations)
        chosen = drawing_configtable._chosen(table) if table is not None else [c for c, _t in found]
        captions = dict(found)
        self.columns = QtWidgets.QListWidget()
        self.columns.setObjectName("Fission180DrawingConfigurationColumns")
        self.columns.setDragDropMode(QtWidgets.QAbstractItemView.InternalMove)
        self.columns.setMaximumHeight(180)
        self.columns.setToolTip(tr("Tick what the table shows; drag a line to change the order"))
        order = [c for c in chosen if c in captions] + [c for c, _t in found if c not in chosen]
        for column_id in order:
            item = QtWidgets.QListWidgetItem(captions[column_id])
            item.setData(QtCore.Qt.UserRole, column_id)
            item.setCheckState(
                QtCore.Qt.Checked if column_id in chosen else QtCore.Qt.Unchecked
            )
            self.columns.addItem(item)
        self.layout.addRow(self.columns)
        self.columns.itemChanged.connect(lambda *_: self._changed())
        self.columns.model().rowsMoved.connect(lambda *_: self._changed())
        self.finish_layout()
        self.say(
            tr("Change the columns, then OK.")
            if self.editing
            else tr("Click where the table's top left corner goes.")
        )

    def chosen(self):
        items = [self.columns.item(i) for i in range(self.columns.count())]
        return [
            i.data(QtCore.Qt.UserRole) for i in items if i.checkState() == QtCore.Qt.Checked
        ]

    def _changed(self):
        if self._closed or self.table is None:
            return
        drawing_configtable.set_columns(self.table, self.chosen())
        self.schedule()

    def on_move(self, point, event):
        if self._closed or self.table is not None:
            return
        self.clear_overlay()
        w, h = size = drawing_configtable.size_for(self.page.Document, self.chosen(), self.page)
        point = drawing_tools.corner_inside(self.page, point, size)
        self.overlay_rect(point[0], point[1], point[0] + w, point[1] - h)

    def on_press(self, point, event):
        if self.table is not None:
            return True
        size = drawing_configtable.size_for(self.page.Document, self.chosen(), self.page)
        point = drawing_tools.corner_inside(self.page, point, size)
        self.table = drawing_configtable.add(self.page, self.chosen(), point)
        self.clear_overlay()
        self.say(tr("Change the columns, then OK."))
        self.schedule()
        return True

    def accept(self):
        if self.table is None:
            self.message.setText(tr("Click where the table goes first."))
            return False
        return super().accept()


def edit_at(page, point):
    """A double-click on a configuration table opens its dialog. True when it was on one."""
    for table in drawing_configtable.tables_of(page):
        x0, y0, x1, y1 = drawing_configtable.rect_of(table)
        if x0 <= point[0] <= x1 and y0 <= point[1] <= y1:
            drawing_ui._later(
                drawing_ui._open_panel,
                lambda: ConfigurationTablePanel(page, table),
                "configuration table",  # no-tr
            )
            return True
    return False


class ConfigurationTableCommand(drawing_ui._Base):
    title = tr("Configuration Table")
    tip = tr("A row for each configuration of the design, with the columns you pick")
    icon = "dw_table"

    def run(self):
        drawing_ui._start(ConfigurationTablePanel)


COMMANDS = {"Fission180_DrawingConfigurationTable": ConfigurationTableCommand}
