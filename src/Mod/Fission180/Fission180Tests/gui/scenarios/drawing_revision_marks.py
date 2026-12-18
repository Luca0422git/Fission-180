# SPDX-License-Identifier: LGPL-2.1-or-later
"""Revision markers and clouds with real clicks (known issue fixed 2026-12-18: drawings had
none). The plate of the drawing2_* scenarios; the sheet's revision table has A and B (made by
script, as TABLES > Revision Table makes it).

A  SYMBOLS > Revision Marker: its Revision list is the table's (A, B), B chosen; a click on
   the sheet: a triangle with B there; OK.
B  SYMBOLS > Revision Cloud: two corners round hole 2: a scalloped cloud round them with B at
   its corner; A chosen in the list: the cloud says A; OK. Ctrl+Z takes the cloud away,
   Ctrl+Y brings it back.
C  Double-click the marker: its dialog, B; Cancel. The view moved 10 mm: the cloud (drawn round
   part of it) goes along, the marker (on the paper beside it) stays.
"""

import FreeCAD as App

from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h

state = {}


def marks(kind):
    return w.annotations(kind)


def data(obj):
    from fission180 import drawing_annot

    return drawing_annot.annotation_data(obj)


def texts(obj):
    from fission180 import drawing_annot

    return [p[4] for p in drawing_annot.prims_of(obj) if p[0] == "text"]


def revisions():
    from fission180 import drawing_revisions

    doc = App.ActiveDocument
    doc.openTransaction("Revision Table")
    table = drawing_revisions.add_revision_table(d.page())
    drawing_revisions.add_revision(table, "Hole 2 moved", by="LS")
    doc.commitTransaction()
    doc.recompute()


# -- A ------------------------------------------------------------------------------------------
def a_command():
    w.menu("SYMBOLS", "Revision Marker")


def a_list():
    p = d.panel_of("RevisionMarkerPanel")
    if not h.check("the Revision Marker dialog", p is not None, d.panel()):
        return
    items = [p.rev.itemText(i) for i in range(p.rev.count())]
    h.check("the table's revisions", items == ["A", "B"], items)
    h.check("the newest chosen", p.rev.currentText() == "B", p.rev.currentText())
    w.click(30.0, -35.0)


def a_made():
    found = marks("revmark")
    if h.check("a marker", len(found) == 1, found):
        h.check("with B in its triangle", texts(found[0]) == ["B"], texts(found[0]))
    w.ok()


# -- B ------------------------------------------------------------------------------------------
def b_command():
    h.check("OK closes the dialog", d.panel() is None, d.panel())
    w.menu("SYMBOLS", "Revision Cloud")


def b_first():
    p = d.panel_of("RevisionCloudPanel")
    if h.check("the Revision Cloud dialog", p is not None, d.panel()):
        w.click(10.0, 0.0)


def b_second():
    w.move(28.0, 18.0)
    w.click(31.0, 20.0)


def b_made():
    found = marks("revcloud")
    if not h.check("a cloud", len(found) == 1, found):
        return
    from fission180 import drawing_annot

    prims = drawing_annot.prims_of(found[0])
    arcs = [p for p in prims if p[0] == "arc"]
    h.check("scalloped (arcs) round the area", len(arcs) >= 10, len(arcs))
    h.check("with B at its corner", texts(found[0]) == ["B"], texts(found[0]))
    d.panel_of("RevisionCloudPanel").rev.setCurrentText("A")


def b_letter():
    found = marks("revcloud")
    h.check("A chosen: the cloud says A", texts(found[0]) == ["A"], texts(found[0]))
    w.ok()


def b_undo():
    h.check("OK closes the dialog", d.panel() is None, d.panel())
    d.undo()


def b_undone():
    h.check("Ctrl+Z: the cloud is gone", not marks("revcloud"), marks("revcloud"))
    h.check("the marker stays", len(marks("revmark")) == 1)
    d.redo()


def b_redone():
    h.check("Ctrl+Y: the cloud is back", len(marks("revcloud")) == 1)
    obj = marks("revmark")[0]
    x, y = data(obj)["off"]
    d.double_click_at(x, y)


# -- C ------------------------------------------------------------------------------------------
def c_dialog():
    p = d.panel_of("RevisionMarkerPanel")
    if h.check("double-click: the marker's dialog", p is not None, d.panel()):
        h.check("with B", p.rev.currentText() == "B", p.rev.currentText())
        w.cancel()


def c_move_view():
    from fission180 import drawing, drawing_annot

    cloud = marks("revcloud")[0]
    state["cloud"] = drawing_annot.ac.bbox(drawing_annot.prims_of(cloud))
    state["marker"] = drawing_annot.ac.bbox(drawing_annot.prims_of(marks("revmark")[0]))
    view = w.base()
    x, y = drawing.view_position(view)
    drawing.set_place(view, x + 10.0, y)
    App.ActiveDocument.recompute()


def c_moved():
    from fission180 import drawing_annot

    def moved_by(obj, before):
        after = drawing_annot.ac.bbox(drawing_annot.prims_of(obj))
        return round(after[0] - before[0], 6)

    h.wait_for(
        lambda: moved_by(marks("revcloud")[0], state["cloud"]) == 10.0, "the cloud to follow"
    )
    h.check("the cloud drawn round part of the view moves with it", True)
    h.check(
        "the marker on the paper stays",
        moved_by(marks("revmark")[0], state["marker"]) == 0.0,
        moved_by(marks("revmark")[0], state["marker"]),
    )


h.run(
    "drawing_revision_marks",
    [w.new_design("RevMarks")]
    + w.sheet_steps()
    + [d.wait_geometry(1500), revisions, a_command, a_list, a_made]
    + [b_command, b_first, b_second, b_made, b_letter, b_undo, b_undone, b_redone, c_dialog]
    + [c_move_view, c_moved],
    paced_by="state",
)
