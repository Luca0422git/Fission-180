# SPDX-License-Identifier: LGPL-2.1-or-later
"""MODIFY > Title Block Layout: the sheet's title block as a list of fields (name, caption,
X, Y, width, height, text size, in mm inside the block, X from its left, Y from its bottom) and
the block's size. Changes show on the sheet as they are typed; OK keeps them (one undo step),
Cancel puts the old title block back. Save as Template keeps the layout by name: Create
Drawing's Template list offers it for new drawings (drawing_templates.py). A field named
@projection holds the projection symbol, @standard the standard's name."""

import FreeCAD as App

from . import commands, drawing, drawing_templates, drawing_ui, transactions, warn
from . import drawing_core as core
from .compat import QtWidgets
from .drawing_ui import DrawingPanel
from .number_box import NumberBox
from .i18n import tr

COLUMNS = (
    tr("Field", about="of a title block"),
    tr("Caption"),
    "X",
    "Y",
    tr("Width"),
    tr("Height"),
    tr("Text", about="how high a field's letters are"),
)


class TitleBlockLayoutPanel(DrawingPanel):
    title = tr("Title Block Layout")
    icon = "dw_title_block"

    def __init__(self, page):
        super().__init__(page, self.title)
        if not drawing._get(page, "Fission180TitleBlock", True):
            raise drawing.DrawingError(
                tr("This sheet has no title block (a blank sheet): make the drawing with a "
                "title block to lay one out.")
            )
        layout = drawing.layout_of(page) or core.default_layout()
        self.logo = layout.get("logo")  # (chosen in the Title Block dialog)
        self.width = NumberBox()
        self.width.setObjectName("Fission180TitleWidth")
        self.height = NumberBox()
        self.height.setObjectName("Fission180TitleHeight")
        for box, value in ((self.width, layout["width"]), (self.height, layout["height"])):
            box.setRange(5.0, 1000.0)
            box.setDecimals(1)
            box.setSuffix(" mm")
            box.setValue(float(value))
            self.layout.addRow(tr("Width") if box is self.width else tr("Height"), box)
        self.grid = QtWidgets.QTableWidget(0, len(COLUMNS))
        self.grid.setObjectName("Fission180TitleFields")
        self.grid.setHorizontalHeaderLabels(list(COLUMNS))
        self.grid.setMinimumHeight(220)
        self.layout.addRow(self.grid)
        row = QtWidgets.QHBoxLayout()
        self.add_button = QtWidgets.QPushButton(tr("Add Field"))
        self.add_button.setObjectName("Fission180AddTitleField")
        self.delete_button = QtWidgets.QPushButton(tr("Delete Field"))
        self.delete_button.setObjectName("Fission180DeleteTitleField")
        self.reset_button = QtWidgets.QPushButton(tr("Fission 180's"))
        self.reset_button.setObjectName("Fission180DefaultTitleBlock")
        for button in (self.add_button, self.delete_button, self.reset_button):
            row.addWidget(button)
        holder = QtWidgets.QWidget()
        holder.setLayout(row)
        self.layout.addRow(holder)
        self.name = QtWidgets.QLineEdit()
        self.name.setObjectName("Fission180TemplateName")
        self.name.setPlaceholderText(tr("A name for this template"))
        self.save_button = QtWidgets.QPushButton(tr("Save as Template"))
        self.save_button.setObjectName("Fission180SaveTemplate")
        save_row = QtWidgets.QHBoxLayout()
        save_row.addWidget(self.name)
        save_row.addWidget(self.save_button)
        save_holder = QtWidgets.QWidget()
        save_holder.setLayout(save_row)
        self.layout.addRow(save_holder)
        self._fill(layout)
        self.grid.cellChanged.connect(self.changed)
        self.width.valueChanged.connect(self.changed)
        self.height.valueChanged.connect(self.changed)
        self.add_button.clicked.connect(self.add_field)
        self.delete_button.clicked.connect(self.delete_field)
        self.reset_button.clicked.connect(self.reset)
        self.save_button.clicked.connect(self.save_template)
        self.finish_layout()
        self.say(tr("Type into the fields: the title block follows. OK keeps it."))

    # -- the list ---------------------------------------------------------------------------
    def _fill(self, layout):
        self.grid.blockSignals(True)
        self.width.blockSignals(True)
        self.height.blockSignals(True)
        self.width.setValue(float(layout["width"]))
        self.height.setValue(float(layout["height"]))
        self.grid.setRowCount(len(layout["cells"]))
        for r, cell in enumerate(layout["cells"]):
            for c, value in enumerate(cell):
                text = ("%g" % value) if isinstance(value, float) else str(value)
                self.grid.setItem(r, c, QtWidgets.QTableWidgetItem(text))
        self.grid.blockSignals(False)
        self.width.blockSignals(False)
        self.height.blockSignals(False)

    def layout_now(self):
        cells = []
        for r in range(self.grid.rowCount()):
            cell = []
            for c in range(len(COLUMNS)):
                item = self.grid.item(r, c)
                cell.append(item.text().strip() if item is not None else "")
            if not any(cell):
                continue
            cells.append(cell)
        now = {"width": self.width.value(), "height": self.height.value(), "cells": cells}
        if self.logo and any(c[0] == core.LOGO_KEY for c in cells):
            now["logo"] = self.logo
        return now

    def changed(self, *_args):
        try:
            layout = core.clean_layout(self.layout_now())
        except ValueError as exc:
            self.message.setText(str(exc))
            return False
        self.message.setText("")
        try:
            drawing.set_layout(self.page, layout)
            self.schedule()
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))
            return False
        except Exception as exc:
            warn("title block layout: %s" % exc)
            return False
        return True

    def add_field(self):
        try:
            layout = self.layout_now()
            taken = {str(c[0]) for c in layout["cells"]}
            n = 1
            while "Field%d" % n in taken:
                n += 1
            h = min(9.0, layout["height"])
            layout["cells"].append(["Field%d" % n, "FIELD %d" % n, 0.0, 0.0, 30.0, h, 3.5])
            self._fill(layout)
            self.grid.setCurrentCell(self.grid.rowCount() - 1, 0)
            self.changed()
        except Exception as exc:
            warn("title block layout: %s" % exc)

    def delete_field(self):
        row = self.grid.currentRow()
        if row < 0:
            self.message.setText(tr("Click a field first."))
            return
        self.grid.removeRow(row)
        self.changed()

    def reset(self):
        self._fill(core.default_layout())
        self.changed()

    def save_template(self):
        try:
            layout = core.clean_layout(self.layout_now())
            path = drawing_templates.save(self.name.text(), layout)
            self.message.setText("")
            self.say(tr("Saved: Create Drawing's Template list offers {name}.", name=self.name.text().strip()))
            return path
        except (ValueError, drawing.DrawingError) as exc:
            self.message.setText(str(exc))
        except Exception as exc:
            warn("save template: %s" % exc)
        return None

    def accept(self):
        if not self.changed():
            return False
        return super().accept()


class TitleBlockLayoutCommand(drawing_ui._Base):
    title = tr("Title Block Layout")
    tip = tr("Lay out the title block's fields; save it as a template for new drawings")
    icon = "dw_title_block"

    def run(self):
        if not commands.finish_open_dialog():
            return
        drawing_ui._start(TitleBlockLayoutPanel)


class NewDrawingTemplateCommand(drawing_ui._Base):
    """File > New Drawing Template: an empty sheet of its own with Title Block Layout open on
    it. The template is what Save as Template keeps; the sheet need not be saved."""

    title = tr("New Drawing Template")
    tip = tr("Lay out a title block of your own and save it as a template for new drawings")
    icon = "dw_title_block"

    def IsActive(self):
        return True

    def run(self):
        if not commands.finish_open_dialog():
            return
        drawing_ui.load_techdraw()
        doc = App.newDocument("DrawingTemplate")
        doc.Label = "Drawing Template"
        doc.openTransaction(tr("New Drawing Template"))
        page = drawing.create_drawing(doc, [], label="Template", empty=True)  # no-tr
        doc.recompute()
        transactions.close(doc)
        drawing_ui.open_drawing(page)
        drawing_ui._later(_lay_out, page, ms=300)  # (its tab first, as New Drawing)


def _lay_out(page):
    drawing_ui._open_panel(lambda: TitleBlockLayoutPanel(page), "New Drawing Template")  # no-tr


COMMANDS = {
    "Fission180_DrawingTitleBlockLayout": TitleBlockLayoutCommand,
    "Fission180_NewDrawingTemplate": NewDrawingTemplateCommand,
}
