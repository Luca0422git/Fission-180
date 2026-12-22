# SPDX-License-Identifier: LGPL-2.1-or-later
"""A decal's scale typed on its arrow (gap G-33), a decal put on a component's copy and listed in
every copy, and one whose face moves and changes shape at once (gap G-60).

A component Wheel (a 40 x 30 x 10 box) and its copy Wheel:2 at x 100.

  1. INSERT > Decal, click the copy's top: the decal is Wheel's own (its body), drawn on both.
  2. The arrow that scales has a box, "1"; dragging the arrow changes it; "2" typed there: twice as
     wide and high; "3/2" works; "0" and a word are refused with the reason and change nothing.
  3. OK. The browser lists the decal under Wheel and under Wheel:2; Edit Decal from the copy's row
     opens the one decal with its values; Cancel. Undo is one step, Redo brings both rows back.
  4. The box made 60 x 20 x 25 and put 50 mm along Y in one step: the decal is on both tops still.
  5. Saved, closed and opened: the same rows, sizes and places.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import arrow_input as ai
from Fission180Tests.gui import fixdecal_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import polish2_steps as p2
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as wi

V = App.Vector
s = {}


def the_decal():
    found = f.decals()
    return found[0] if len(found) == 1 else None


def rows():
    """[(component, node)] of every decal row of the browser."""
    from fission180 import browser_ui

    tree = browser_ui.widget()
    tree.refresh(force=True)
    found = []

    def walk(node, component):
        if node.get("kind") == "component":
            component = node["label"]
        if node.get("kind") == "decal":
            found.append((component, node))
        for child in node.get("children") or []:
            walk(child, component)

    walk(tree._tree, None)
    return found


def size():
    obj = the_decal()
    return obj.BaseWidth * obj.ScaleX, obj.BaseHeight * obj.ScaleY


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import components, instances

    doc = App.newDocument("Decals")
    part = components.new_component(doc, "Wheel")
    body = components.new_body_in(doc, part)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    doc.recompute()
    copy = instances.make_instance(part, placement=App.Placement(V(100, 0, 0), App.Rotation()))
    doc.recompute()
    s.update(body=body.Name, box=box.Name, copy=copy.Name)
    f.use_picture()
    h.fit()


def insert_decal():
    si.menu_item("INSERT", "Decal")


insert_decal.done = lambda: f.panel() is not None
insert_decal.done_what = "the Decal dialog"


def click_the_copy():
    pl.click_on_plane(V(120, 15, 10))


click_the_copy.done = lambda: f.panel() is not None and f.panel().feature() is not None
click_the_copy.done_what = "a decal laid"


def on_the_original():
    obj = the_decal()
    h.check("1 it is Wheel's own decal", obj is not None and obj.Body.Name == s["body"], obj)
    h.check("1 drawn on the copy too", obj.ViewObject.Proxy.copies_drawn() == 1)
    box = ai.value_box("scale")
    h.check("2 the scale arrow has a box", box is not None and box.isVisible(), box)
    h.check("2 it says 1", box is not None and box.text() == "1", box and box.text())
    s["size"] = size()
    arrow = f.panel().handle_by["scale"]
    start = ai.head_point(arrow)
    h.drag(h.screen_point(start), h.screen_point(start + arrow.direction * 3.0))


def dragged():
    now = size()
    h.check("2 the drag made it bigger", now[0] > s["size"][0] + 1, (s["size"], now))
    said = float(ai.value_box("scale").text())
    h.check("2 the box follows", abs(said - the_decal().ScaleX) < 1e-3, said)
    type_scale("2")


def type_scale(text, end=QtCore.Qt.Key_Tab):
    box = ai.value_box("scale")
    wi.click(box)
    box.selectAll()
    wi.type_text(box, text)
    wi.key(box, end)


def near(a, b):
    return all(abs(x - y) < 1e-3 * max(1, abs(y)) for x, y in zip(a, b))


def typed():
    want = (2 * s["size"][0], 2 * s["size"][1])
    h.check("2 typed 2: twice the first size both ways", near(size(), want), (size(), want))
    p = f.panel()
    h.check("2 the fields say so", p.scale_x.value() == 2 and p.scale_y.value() == 2)
    h.shot("scale-box")
    type_scale("3/2")


def formula():
    want = (1.5 * s["size"][0], 1.5 * s["size"][1])
    h.check("2 a sum works too", near(size(), want), (size(), want))
    type_scale("0", QtCore.Qt.Key_Return)  # (Enter is OK too: not with this)


def refused():
    want = (1.5 * s["size"][0], 1.5 * s["size"][1])
    said = f.panel().message.text()
    h.check("2 0 is refused with the reason", "between 0.001" in said, said)
    h.check("2 ... the dialog stays open", f.panel() is not None)
    h.check("2 ... and changes nothing", near(size(), want), size())
    type_scale("wide")


def refused_word():
    said = f.panel().message.text()
    h.check("2 a word too", said.startswith("⚠"), said)
    h.check("2 ... nothing changed", abs(the_decal().ScaleX - 1.5) < 1e-6, the_decal().ScaleX)


def ok():
    type_scale("1.5", QtCore.Qt.Key_Return)  # Enter takes it and is OK


ok.done = lambda: f.panel() is None
ok.done_what = "the dialog to close"


def listed():
    found = rows()
    names = [c for c, _n in found]
    h.check("3 a row under Wheel and under its copy", names == ["Wheel:1", "Wheel:2"], names)
    keys = {n["key"] for _c, n in found}
    objects = {n["object"] for _c, n in found}
    h.check("3 both are the one decal", len(keys) == 2 and len(objects) == 1, (keys, objects))
    h.check("3 the copy's row says so", "every copy" in found[-1][1]["tip"], found[-1][1]["tip"])
    from fission180 import browser_ui

    browser_ui._edit_object(App.ActiveDocument.getObject(found[-1][1]["object"]))


listed.done = lambda: f.panel() is not None
listed.done_what = "Edit Decal"


def edited():
    p = f.panel()
    h.check("3 Edit Decal with its scale", p.title == "Edit Decal" and p.scale_x.value() == 1.5)
    h.check("3 its box says 1.5", ai.value_box("scale").text() == "1.5", ai.value_box("scale").text())
    h.task_button("Cancel")


edited.done = lambda: f.panel() is None
edited.done_what = "the dialog to close"


def undo():
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


undo.done = lambda: not f.decals()
undo.done_what = "the decal to go"


def redo():
    h.check("3 Undo: no row", rows() == [], rows())
    h.press(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


redo.done = lambda: the_decal() is not None and bool(the_decal().MeshPoints)
redo.done_what = "the decal to come back"


def reshape():
    h.check("3 Redo: both rows", len(rows()) == 2, rows())
    x, y, _z = places()[0]  # (a click is a pixel or two off the middle, 20, 15)
    s["off"] = (x - 20, y - 15)
    h.check("3 near the middle of the top", max(map(abs, s["off"])) < 1, places())
    doc = App.ActiveDocument
    box = doc.getObject(s["box"])
    box.Length, box.Width, box.Height = 60, 20, 25
    box.Placement.Base = V(0, 50, 0)
    doc.recompute()
    h.fit()


def places():
    """The middle of the decal as drawn, on the original and on the copy."""
    drawn = [f.drawn_points(the_decal())] + f.copy_points(the_decal())
    out = []
    for points in drawn:
        box = App.BoundBox()
        for point in points:
            box.add(point)
        middle = box.Center
        out.append(tuple(round(getattr(middle, a), 1) + 0.0 for a in "xyz"))
    return out


def as_wanted(found):
    dx, dy = s["off"]
    want = [(30 + dx, 60 + dy, 25), (130 + dx, 60 + dy, 25)]
    return len(found) == 2 and all(
        abs(a - b) < 0.11 for f_, w in zip(found, want) for a, b in zip(f_, w)
    )


def reshaped():
    obj = the_decal()
    h.check("4 not red", "Invalid" not in obj.State, obj.State)
    found = places()
    h.check("4 on both tops, in the middle", as_wanted(found), (found, s["off"]))
    h.shot("reshaped")
    s["file"] = os.path.join(tempfile.mkdtemp(prefix="fission180-decal-"), "Decals.FCStd")
    doc = App.ActiveDocument
    doc.saveAs(s["file"])
    from fission180 import versions_ui

    versions_ui.close_without_asking(doc)
    App.openDocument(s["file"])


reshaped.done = lambda: the_decal() is not None and the_decal().ViewObject.Proxy is not None
reshaped.done_what = "the design opened again"


def opened():
    h.fit()
    h.check("5 the rows again", [c for c, _n in rows()] == ["Wheel:1", "Wheel:2"], rows())
    found = places()
    h.check("5 the same places", as_wanted(found), (found, s["off"]))
    h.check("5 the same size", abs(the_decal().ScaleX - 1.5) < 1e-6, the_decal().ScaleX)
    f.forget_picture()


h.run(
    "decal_copies_scale",
    [
        setup,
        insert_decal,
        click_the_copy,
        on_the_original,
        dragged,
        typed,
        formula,
        refused,
        refused_word,
        ok,
        listed,
        edited,
        undo,
        redo,
        reshape,
        reshaped,
        opened,
    ],
    paced_by="state",
)
