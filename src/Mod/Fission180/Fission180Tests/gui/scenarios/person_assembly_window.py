# SPDX-License-Identifier: LGPL-2.1-or-later
"""A screw in the last hole of a row, and the row made shorter with the mouse (gaps G-01, G-05).

A plate with a row of four holes, a screw jointed into the fourth (set up through the program's own functions).

  1  Rectangular Pattern 1 opened by a double-click, quantity 3, OK: the screw stays where it was and its joint says that its
     edge is gone (it sat in the third hole, 24 mm off, without a word, and stayed there after Undo)
  2  Ctrl+Z: the hole is back, the joint is in order, the screw is in it; Ctrl+Y and Ctrl+Z once more
  3  Extrude 1 opened, 22 typed, OK: the screw goes up with the plate; Ctrl+Z
  4  Extrude 1 turned round (-10), OK, and turned back (10), OK: the round on the plate's top edge is on the top edge
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import pattern_steps as ps
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.headless import hard_edits as hard
from Fission180Tests.headless import whole_design_check as whole
from Fission180Tests.headless.edits_kept_check import UP, X, disc, extrude, face, fillet, line, rect, sketch

V = App.Vector
S = {}


def set_up():
    from fission180 import joints

    Gui.activateWorkbench("Fission180Workbench")
    row = {"op": "rectangular_pattern", "id": "p1", "features": ["e2"], "direction": "X", "quantity": 4,
           "distance": 24, "distribution": "spacing"}  # fmt: skip
    b = hard.build("Row", [
        sketch("s1", "XY", [rect("base", 0, 0, 100, 40)]), extrude("e1", "s1", 10, "new_body"),
        sketch("s2", "XY", [disc("bolt", 10, 20, 2.5)], 10, face(UP, z=10)),
        extrude("e2", "s2", 30, "cut", flip=True), row, fillet("f1", line(X, y=0, z=10), 1),
        {"op": "components_from_bodies", "id": "k", "bodies": ["e1"], "label": "Base"},
    ])  # fmt: skip
    doc, base = b.doc, b.objects["k"]
    joints.ground(base)
    screw = whole._pin(doc, "Screw", 2.4, 20, 5)
    doc.openTransaction("Joint")
    made = joints.create_joint(doc, "rigid", *whole._round_pick(screw, 2.4, V(0, 0, 0), "a screw"),
                               *whole._round_pick(base, 2.5, V(82, 20, 10), "the fourth hole"))  # fmt: skip
    joints.align(made, first=True)
    doc.commitTransaction()
    S.update(b=b, screw=screw.Name, joint=made.Name, titles={k: o.Name for k, o in b.objects.items()})
    h.fit()


def at():
    here = App.ActiveDocument.getObject(S["screw"]).getGlobalPlacement().multVec(V())
    return tuple(round(v, 3) + 0.0 for v in here)


def said():
    from fission180 import timeline_ops

    return timeline_ops.problem(App.ActiveDocument.getObject(S["joint"]))[1]


def holes():
    part = App.ActiveDocument.getObject(S["titles"]["f1"]).Shape
    return len({round(e.Curve.Center.x, 3) for e in part.Edges
                if e.Curve.TypeId == "Part::GeomCircle" and abs(e.Curve.Radius - 2.5) < 1e-6})  # fmt: skip


def title(key):
    name = S["titles"][key]
    return next(i.display for i in t.tl().items() if i.name == name)


def begun():
    h.check("the screw is in the fourth hole", at() == (82.0, 20.0, 10.0) and not said(), (at(), said()))


def count_open():
    ps.timeline_double_click(title("p1"))


count_open.done = lambda: ps.panel() is not None
count_open.done_what = "the pattern's dialog"


def count_three():
    ps.type_quantity(ps.panel().quantity, 3)


def count_ok():
    h.task_button("OK")


count_ok.done = lambda: ps.panel() is None and holes() == 3 and said() != ""
count_ok.done_what = "three holes, and the joint says that its edge is gone"


def shorter():
    h.check("three holes: the screw stays where it was", at() == (82.0, 20.0, 10.0), at())


def undo():
    t.ctrl("z")


undo.done = lambda: holes() == 4 and said() == ""
undo.done_what = "four holes and the joint in order"


def undone():
    h.check("Ctrl+Z: the screw is in the fourth hole", at() == (82.0, 20.0, 10.0), at())


def redo():
    t.ctrl("y")


redo.done = lambda: holes() == 3 and said() != ""
redo.done_what = "three holes again, and said so"


def again(fn, name):
    step = t.step(lambda: fn(), name)
    for what in ("done", "done_what"):
        if hasattr(fn, what):
            setattr(step, what, getattr(fn, what))
    return step


def panel():
    found = blend_steps.active_panel()
    return found if found is not None and "xtrude" in type(found).__name__ else None


def extrude_to(value, name):
    """Extrude 1 opened, the distance typed, OK."""

    def begin():
        t.double_click(title("e1"))

    begin.done = lambda: panel() is not None
    begin.done_what = "the Extrude dialog"

    def typed():
        ps.type_value(panel().distance.widget, value)

    def ok():
        h.task_button("OK")

    ok.done = lambda: panel() is None
    ok.done_what = "the dialog closed"
    return [again(begin, name + "_open"), again(typed, name + "_type"), again(ok, name + "_ok")]


def thicker():
    h.check("22 thick: the screw went up with the plate", at() == (82.0, 20.0, 22.0) and not said(), (at(), said()))


def thin_again():
    h.check("Ctrl+Z: 10 thick", at() == (82.0, 20.0, 10.0) and not said(), (at(), said()))


thick_undo = again(undo, "thick_undo")
thick_undo.done = lambda: at() == (82.0, 20.0, 10.0)
thick_undo.done_what = "the screw down again"


def round_at():
    feature = App.ActiveDocument.getObject(S["titles"]["f1"])
    linked, subs = feature.Base
    return round(linked.Shape.getElement(subs[0].split(".")[-1]).CenterOfMass.z, 3)


def turned_round():
    h.check("turned round: the round is on the Extrude's far end", round_at() == -10.0, round_at())


def turned_back():
    h.check("turned back: the round is on the top edge", round_at() == 10.0, round_at())
    h.check("...and the screw in its hole", at() == (82.0, 20.0, 10.0) and not said(), (at(), said()))


steps = [set_up, begun, count_open, count_three, count_ok, shorter, undo, undone, redo, again(shorter, "shorter_2")]
steps += [again(undo, "undo_2"), again(undone, "undone_2")]
steps += extrude_to("22", "thick") + [thicker, thick_undo, thin_again]
steps += extrude_to("-10", "turn") + [turned_round] + extrude_to("10", "back") + [turned_back]

h.run("person_assembly_window", steps, paced_by="state")
