# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Box over two bodies acts on both, like Fusion's Objects To Cut (known issue until
2026-12-18: "A Box ... that goes into two bodies cuts only the one it goes into most";
primitive_bodies.py, the dialogs' Bodies to Cut row).

Two plates side by side, each its own body: Plate1 x 0-40, Plate2 x 40-80, both 30 deep and
5 thick (z 0-5), 6000 mm3 each.

B1  Click Plate1's top face, Box, corners (30, 10) and (50, 20) on it: a 20 x 10 box on
    both plates, Join, and "Bodies to Join" lists both.
B2  The height arrow dragged down into the plates: Cut by itself, and the row follows the
    drag ("Bodies to Cut", both); -5 typed: each plate loses 10 x 10 x 5 = 500.
B3  The row clicked, then Plate2: it is left out (only Plate1 is cut: 5500 and 6000);
    clicked again: taken back. OK: 5500 each, one Box in the timeline.
B4  Double-click it in the timeline: the row lists both again; Length 30: Plate2 loses
    20 x 10 x 5 (5000), Plate1 still 10 x 10 x 5 (5500). OK. Undo: 5500 each; Redo: 5500 and 5000.
B5  Saved and opened again: 5500 and 5000, recomputed too.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import primitive_input as pi

V = App.Vector
s = {}


def panel():
    return pi.panel("BoxPanel")


def near(a, b, tol=1e-6):
    return pi.near(a, b, tol)


def plates():
    doc = App.ActiveDocument
    return [doc.getObject(s["plates"][0]), doc.getObject(s["plates"][1])]


def volumes():
    return [round(b.Shape.Volume, 6) for b in plates()]


def row_names(p):
    return (p.bodies_row.label.text(), p.bodies_field.button.text(), p.bodies_row.names.text())


# -- the plates ---------------------------------------------------------------------------------
def setup():
    from fission180 import primitives

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("ManyBodies")
    names = []
    for i, x in enumerate((0, 40), start=1):
        body = doc.addObject("PartDesign::Body", "Plate%d" % i)
        body.Label = "Plate%d" % i
        body.Placement = App.Placement(V(x, 0, 0), App.Rotation())
        xy = [o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
        options = {"x": 0, "y": 0, "length": 40, "width": 30, "height": 5, "operation": "join"}
        primitives.make("box", (xy, ""), options)
        doc.recompute()
        names.append(body.Name)
    s["plates"] = names
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", doc.getObject(names[0]))
    doc.clearUndos()
    h.fit()


setup.done = lambda: all(near(v, 6000.0) for v in volumes())
setup.done_what = "two plates of 6000 mm3"


# -- B1 -----------------------------------------------------------------------------------------
def select_top():
    h.click(V(20, 15, 5))


select_top.done = lambda: bool(Gui.Selection.getSelectionEx())
select_top.done_what = "Plate1's top face selected"


def box():
    pi.menu("Box")


box.done = lambda: panel() is not None and panel().state == "place"
box.done_what = "the Box dialog places on the face"


def corner_a():
    h.click(V(30, 10, 5))


corner_a.done = lambda: panel() is not None and len(panel().points) == 1
corner_a.done_what = "the first corner placed"


def corner_b():
    h.click(V(50, 20, 5))


corner_b.done = lambda: panel() is not None and panel().state == "ready"
corner_b.done_what = "the box is placed"


def on_both():
    p = panel()
    h.check(
        "20 x 10 on the face",
        (p.length.value(), p.width.value()) == (20.0, 10.0),
        (p.length.value(), p.width.value()),
    )
    h.check("on top of the plates: Join", p.operation.currentText() == "Join")
    label, count, names = row_names(p)
    h.check(
        "B1 Bodies to Join lists both plates",
        label == "Bodies to Join" and count == "2 bodies" and "Plate1" in names and "Plate2" in names,
        (label, count, names),
    )
    handle = p.handles.get("height")
    h.check("a height arrow", handle is not None)
    if handle is not None:
        pi.drag_handle(handle, -4.0)


def _cut_both():
    p = panel()
    return p is not None and p.operation.currentText() == "Cut" and p.height.value() < 0


on_both.done = _cut_both
on_both.done_what = "dragged into the plates: Cut"


def cut_both():
    p = panel()
    label, count, names = row_names(p)
    h.check(
        "B2 the row follows the drag: Bodies to Cut, both plates",
        label == "Bodies to Cut" and count == "2 bodies",
        (label, count, names),
    )
    h.shot("B2-cut")
    ui.type_into(p.height.widget, "-5")


cut_both.done = lambda: all(near(v, 5500.0) for v in volumes())
cut_both.done_what = "each plate cut: 5500 mm3"


# -- B3 -----------------------------------------------------------------------------------------
def row_clicked():
    h.check("B2 -5: 5500 each", all(near(v, 5500.0) for v in volumes()), volumes())
    ui.click(panel().bodies_field.button)


row_clicked.done = lambda: panel() is not None and panel().bodies_active
row_clicked.done_what = "the Bodies to Cut row takes the clicks"


def leave_out():
    h.click(V(70, 15, 5))


def _left_out():
    return near(volumes()[1], 6000.0) and near(volumes()[0], 5500.0)


leave_out.done = _left_out
leave_out.done_what = "Plate2 left out: only Plate1 cut"


def take_back():
    p = panel()
    label, count, names = row_names(p)
    h.check("B3 Plate2 left out: 1 body", count == "1 body" and "Plate2" not in names, names)
    h.click(V(70, 15, 5))


take_back.done = lambda: all(near(v, 5500.0) for v in volumes())
take_back.done_what = "Plate2 taken back: both cut"


def ok():
    h.check("B3 taken back: 2 bodies", row_names(panel())[1] == "2 bodies", row_names(panel()))
    h.task_button("OK")


ok.done = pi.no_dialog
ok.done_what = "OK closed the dialog"


def after_ok():
    h.check("B3 kept: 5500 each", all(near(v, 5500.0) for v in volumes()), volumes())
    boxes = pi.steps_of("SubtractiveBox")
    h.check("one Box step (a hidden one in Plate2)", len(boxes) == 1, [b.Name for b in boxes])
    titles = ui.timeline_titles()
    # (the plates are Box 1 and Box 2)
    h.check("one Box more in the timeline", titles.count("Box 3") == 1 and "Box 4" not in titles, titles)
    s["title"] = "Box 3"
    ui.double_click_timeline(s["title"])


after_ok.done = lambda: panel() is not None and panel().editing and panel().state == "ready"
after_ok.done_what = "the Box is open for editing"


# -- B4 -----------------------------------------------------------------------------------------
def editing():
    p = panel()
    label, count, names = row_names(p)
    h.check("B4 the edit lists both plates again", count == "2 bodies", (label, count, names))
    ui.type_into(p.length.widget, "30")


editing.done = lambda: near(volumes()[1], 5000.0)
editing.done_what = "Plate2 cut 20 long: 5000"


def edit_ok():
    h.check("B4 Length 30: 5500 and 5000", volumes() == [5500.0, 5000.0], volumes())
    h.task_button("OK")


edit_ok.done = pi.no_dialog
edit_ok.done_what = "OK closed the dialog"


def undo():
    h.check("B4 kept", volumes() == [5500.0, 5000.0], volumes())
    ui.quick_access("Undo")


undo.done = lambda: all(near(v, 5500.0) for v in volumes())
undo.done_what = "Undo: 5500 each"


def redo():
    ui.quick_access("Redo")


redo.done = lambda: near(volumes()[1], 5000.0)
redo.done_what = "Redo: 5500 and 5000"


# -- B5 -----------------------------------------------------------------------------------------
def save_reopen():
    doc = App.ActiveDocument
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_manybodies_"), "ManyBodies.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    App.openDocument(path)


save_reopen.done = lambda: App.ActiveDocument is not None and len(plates()) == 2 and all(
    b is not None for b in plates()
)
save_reopen.done_what = "the design is open again"


def reopened():
    from fission180 import primitive_bodies

    h.check("B5 reopened: 5500 and 5000", volumes() == [5500.0, 5000.0], volumes())
    doc = App.ActiveDocument
    for obj in doc.Objects:
        obj.touch()
    doc.recompute()
    h.check("B5 recomputed: 5500 and 5000", volumes() == [5500.0, 5000.0], volumes())
    lead = pi.steps_of("SubtractiveBox")[0]
    kinds = [type(f.Proxy).__name__ for f in primitive_bodies.followers_of(lead)]
    h.check("B5 its hidden step in Plate2 is back", kinds == ["PrimitiveFollower"], kinds)
    bad = [o.Label for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    h.check("B5 nothing in error", not bad, bad)


h.run(
    "primitives_many_bodies",
    [
        setup,
        select_top,
        box,
        corner_a,
        corner_b,
        on_both,
        cut_both,
        row_clicked,
        leave_out,
        take_back,
        ok,
        after_ok,
        editing,
        edit_ok,
        undo,
        redo,
        save_reopen,
        reopened,
    ],
    paced_by="state",
)
