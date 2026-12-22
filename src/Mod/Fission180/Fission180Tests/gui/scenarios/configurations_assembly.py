# SPDX-License-Identifier: LGPL-2.1-or-later
"""An assembly that picks its parts' configurations, rows and columns dragged, and a drawing's
configuration table (gap G-66) with real input.

Bracket.FCStd: Short (40 long, 8000 mm3) and Long (60, 12000 mm3). Frame.FCStd: Bracket - Short
inserted; its own table: an Insert column for it, a Part Number column, three rows.

A  Frame's second row picks Long from the list in the Insert column: the design stays 8000 mm3;
   active: 12000 mm3; Ctrl+Z: 8000 again.
B  Type a part number; the box offers no parameter names and takes the text as it is.
C  Drag the third row above the second; drag the Part Number column before the Insert column.
D  A drawing: TABLES > Configuration Table, untick the Insert column, click a place: a row for
   each configuration. Double-click it: its dialog. Edit the view with the scope Drawing.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import configurations_steps as cs
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

s = {}


def conf():
    from fission180 import configurations

    return configurations


def doc():
    return App.getDocument(s["frame"])


def volume():
    from fission180 import bodies

    return round(sum(b.Shape.Volume for b in bodies.present_bodies(doc()) if b.Shape.Solids), 3)


def names():
    return [r["name"] for r in conf().load(doc())["rows"]]


def heads():
    grid = cs.table().top
    return [grid.horizontalHeaderItem(c).text() for c in range(2, grid.columnCount())]


def setup():
    from fission180 import configurations_ui, design_insert

    Gui.activateWorkbench("Fission180Workbench")
    folder = tempfile.mkdtemp()
    part, ids = cs.bracket()
    part.saveAs(os.path.join(folder, "Bracket.FCStd"))
    frame = App.newDocument("Frame")
    frame.saveAs(os.path.join(folder, "Frame.FCStd"))
    s["frame"] = frame.Name
    comp = design_insert.insert_linked(frame, part, configuration=ids["short"])
    App.closeDocument(part.Name)
    App.setActiveDocument(frame.Name)
    conf().create(frame)
    s["insert"], s["number"] = conf().add_columns(
        frame,
        [
            conf().aspect_for(frame, "insert", comp),
            conf().aspect_for(frame, "property", name="part_number"),
        ],
    )
    s["first"] = conf().load(frame)["active"]
    s["two"], s["three"] = conf().add_rows(frame, 2)
    frame.clearUndos()
    h.fit()
    configurations_ui.show_table(frame)


setup.done = lambda: cs.table() is not None
setup.done_what = "the table is open"


def a_pick():
    h.check("A: the first says Short", cs.text(cs.table().top, s["first"], s["insert"]) == "Short")
    cs.pick(cs.table().top, s["two"], s["insert"], "Long")


a_pick.done = lambda: cs.text(cs.table().top, s["two"], s["insert"]) == "Long"
a_pick.done_what = "the second row says Long"


def a_activate():
    h.check("A: the design did not change", volume() == 8000, volume())
    top = cs.table().top
    w.click(top.viewport(), cs.center(top, s["two"], None))


a_activate.done = lambda: volume() == 12000
a_activate.done_what = "the long bracket is in the frame"


def a_undo():
    Gui.getMainWindow().activateWindow()
    QtWidgets.QApplication.processEvents()
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


a_undo.done = lambda: volume() == 8000
a_undo.done_what = "Undo brings the short one back"


def b_number():
    h.check("A: Undo: the first is active", conf().load(doc())["active"] == s["first"])
    top = cs.table().top
    cs.front(cs.table())
    w.double_click(top.viewport(), cs.center(top, s["three"], s["number"]))
    editor = [e for e in top.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    if h.check("B: an editor opened", bool(editor)):
        editor[0].clear()
        w.type_text(editor[0], "FR-3/a")
        w.key(editor[0], QtCore.Qt.Key_Return)


b_number.done = lambda: cs.text(cs.table().top, s["three"], s["number"]) == "FR-3/a"
b_number.done_what = "the part number is in the cell"


def c_row():
    h.check("C: as made", names() == ["Frame", "Configuration 2", "Configuration 3"], names())
    cs.drag_row(cs.table().top, s["three"], s["first"], below=True)


c_row.done = lambda: names() == ["Frame", "Configuration 3", "Configuration 2"]
c_row.done_what = "the third row is the second"


def c_first():
    cs.drag_row(cs.table().top, s["first"], s["two"], below=True)
    h.settle()
    h.check("C: the original one stays on top", names()[0] == "Frame", names())
    h.check("C: and the table says why", "stays at the top" in cs.table().message.text())
    s["heads"] = heads()
    cs.drag_column(cs.table().top, 3, 2)


c_first.done = lambda: heads() == s["heads"][::-1]
c_first.done_what = "the columns changed places"


def c_name():
    cs.drag_column(cs.table().top, 1, 3)
    h.settle()
    h.check("C: the names stay in front", cs.table().top.horizontalHeader().visualIndex(1) == 1)
    h.shot("C-dragged")
    cs.table().close()


def d_new():
    d.file_menu("New Drawing")


d_new.done = lambda: d.panel_of("CreateDrawingPanel") is not None
d_new.done_what = "Create Drawing is open"


def d_ok():
    d.ok()


d_ok.done = lambda: d.panel_of("BaseViewPanel") is not None
d_ok.done_what = "Base View is open"


def d_place():
    d.click_at(150, 120)
    d.ok()


d_place.done = lambda: d.panel() is None
d_place.done_what = "the view is placed"


def d_table():
    d.group_menu("TABLES", "Configuration Table")


d_table.done = lambda: d.panel_of("ConfigurationTablePanel") is not None
d_table.done_what = "the table's dialog is open"


def d_click():
    panel = d.panel_of("ConfigurationTablePanel")
    box = panel.columns
    h.check("D: both columns", box.count() == 2, box.count())
    at = [i for i in range(2) if "Insert" in box.item(i).text()][0]
    rect = box.visualItemRect(box.item(at))
    w.click(box.viewport(), QtCore.QPoint(rect.left() + 9, rect.center().y()))
    h.check("D: Insert unticked", panel.chosen() == [s["number"]], panel.chosen())
    d.move_to(40, 270)
    d.click_at(40, 270)
    d.ok()


d_click.done = lambda: d.panel() is None
d_click.done_what = "the dialog closed"


def tables():
    from fission180 import drawing_configtable

    return drawing_configtable.tables_of(d.page())


def d_check():
    from fission180 import drawing_export

    if not h.check("D: one table", len(tables()) == 1):
        return
    cells = drawing_export.table_cells(tables()[0])
    h.check(
        "D: a row for each",
        cells
        == [
            ["CONFIGURATION", "PART NUMBER"],
            ["Frame", ""],
            ["Configuration 3", "FR-3/a"],
            ["Configuration 2", ""],
        ],
        cells,
    )
    h.shot("D-table")
    d.double_click_at(50, 262)


d_check.done = lambda: d.panel_of("ConfigurationTablePanel") is not None
d_check.done_what = "a double-click opens its dialog"


def d_again():
    h.check("D: with its columns", d.panel_of("ConfigurationTablePanel").chosen() == [s["number"]])
    d.ok()


d_again.done = lambda: d.panel() is None
d_again.done_what = "the dialog closed"


def d_view():
    d.double_click_at(*d.position(d.bases()[0]))


d_view.done = lambda: d.panel_of("BaseViewPanel") is not None
d_view.done_what = "Edit View is open"


def d_scope():
    from fission180 import configurations, drawing_ui

    panel = d.panel_of("BaseViewPanel")
    # A configuration is made in a hidden copy of the design, which holds the same drawing: a
    # look at the tab in front meanwhile found the copy's page and ended the open dialog.
    page = d.page()
    with configurations._open_copy(page.Document) as copy:
        App.setActiveDocument(copy.Name)
        found = drawing_ui.active_page()
        h.check(
            "D: the page in front is the design's",
            found is not None and found.Document.Name == page.Document.Name,
            found and found.Document.Name,
        )
        drawing_ui.sync_mode()
    if not h.check("D: the dialog stays", d.panel_of("BaseViewPanel") is panel):
        return
    d.choose(panel.scope, "Drawing")
    d.choose(panel.configuration, "Configuration 2")
    d.ok()


def _shown():
    from fission180 import drawing_configuration as dc

    return dc.configuration_of(d.bases()[0])


d_scope.done = lambda: d.panel() is None and _shown() == s["two"]
d_scope.done_what = "the drawing shows the second configuration"


def d_end():
    h.check("D: kept for new views", d.page().Fission180Configuration == s["two"])
    h.check("D: the design is as it was", volume() == 8000, volume())


h.run(
    "configurations_assembly",
    [
        setup,
        a_pick,
        a_activate,
        a_undo,
        b_number,
        c_row,
        c_first,
        c_name,
        d_new,
        d_ok,
        d_place,
        d_table,
        d_click,
        d_check,
        d_again,
        d_view,
        d_scope,
        d_end,
    ],
    paced_by="state",
)
