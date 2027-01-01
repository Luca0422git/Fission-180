# SPDX-License-Identifier: LGPL-2.1-or-later
"""A shell that a change before it breaks is red in the timeline, and its dialog says why. Only real input, but for the
part and the change.

A box 60 x 40 x 30 with an oval foot below it, FreeCAD's own Shell step on it, open at the top, 2 mm. The foot moved to
the side of the box: the step is red. A double click opens it: OK stays open and says why, Esc leaves it. Ctrl+Z: sound
and not red. Ctrl+Y: red, and the part as it was after the change. Ctrl+Z again.

Why it is red differs. Plain FreeCAD calls the step up to date, its faces crossing each other, and Fission 180 finds it
(shell_rescue.went_wrong). In our own program FreeCAD's step refuses the wall itself (core patch 32): it is in error,
and the part goes through unshelled and sound.

Then the same for a step that fails in both programs: a fillet that no longer fits, for its own radius and for the box
under it. An Undo or a Redo brings back shapes, not FreeCAD's mark of an error: that is undo_fast's work.
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import limit_race_steps as r
from Fission180Tests.gui import shell_draft_steps as sd
from Fission180Tests.gui import timeline_input as tl

V = App.Vector
s = {}


def new_part():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("ShellBroken")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 60, 40, 30
    s["oval"] = oval = body.newObject("Sketcher::SketchObject", "Oval")  # (a round foot Fission 180 walls itself)
    oval.addGeometry(Part.Ellipse(V(0, 0, 0), 6, 4))
    oval.Placement = App.Placement(V(30, 20, -20), App.Rotation())
    foot = body.newObject("PartDesign::Pad", "Foot")
    foot.Profile, foot.Length = oval, 30
    body.Tip = foot
    doc.recompute()
    h.fit()


def shell():
    Gui.Selection.clearSelection()
    h.ribbon("Shell")


def top():
    h.click(V(30, 20, 30))


def two():
    p = sd.shell_panel()
    if h.check("the Shell dialog, the top taken away", p is not None and len(p.names()) == 1):
        sd.type_into(p.inside.widget, "2")
    h.task_button("OK")


def step():
    return sd.shells()[0]


def is_red():
    return tl.item("Shell 1").status == "error"


def as_it_is(one):
    """What a failed step holds: is it in error for FreeCAD, and the part it hands on."""
    shape = one.Shape
    return "Invalid" in one.State, shape.isValid(), round(shape.Volume, 3)


def move_the_foot():
    from fission180 import shelling

    h.check(
        "FreeCAD's own step, a sound shell",
        step().TypeId == shelling.NATIVE and step().Shape.isValid(),
    )
    h.check("not red", not is_red())
    doc = App.ActiveDocument
    doc.openTransaction("Move the foot")
    s["oval"].Placement = App.Placement(V(4, 20, -20), App.Rotation())
    doc.recompute()
    doc.commitTransaction()


def said():
    s["after"] = in_error, sound_part, _volume = as_it_is(step())
    h.check("in error, or its faces cross each other", in_error or not sound_part, (step().State, s["after"]))
    h.check("it is red in the timeline", is_red(), tl.states())
    h.shot("shell-broken-by-edit")
    tl.double_click("Shell 1")


def ok():
    h.check("a double click opens it", sd.shell_panel() is not None)
    h.task_button("OK")


def why():
    p = sd.shell_panel()
    if h.check("OK stays open", p is not None):
        h.check("and says why", "no wall thickness works here" in r.red(p), r.red(p))
        h.shot("shell-broken-dialog")
    h.press(QtCore.Qt.Key_Escape)


def left():
    h.check("Esc closes it", sd.shell_panel() is None)
    h.check("still red", is_red())
    tl.undo()


def undone():
    h.check("Ctrl+Z: a sound shell, not red", step().Shape.isValid() and not is_red())
    tl.redo()


def redone():
    h.check("Ctrl+Y: red again", is_red(), tl.states())
    h.check("... and the part as after the change", as_it_is(step()) == s["after"], (as_it_is(step()), s["after"]))
    tl.undo()


def sound():
    h.check("Ctrl+Z: sound", step().Shape.isValid() and not is_red())


def fillet_that_no_longer_fits(name, radius, edit):
    """The steps for a box with one edge rounded, and `edit`(box, fillet) after which the fillet cannot be made."""
    f = {}

    def red():
        return tl.item("Fillet 1").status == "error"

    def looks(when, right, broken):
        now = as_it_is(f["fillet"])
        h.check("%s, %s: %s" % (name, when, "red" if broken else "not red"), red() == broken, tl.states())
        h.check("... the part as it was then", now == right, (now, right))

    def build():
        from fission180 import blend

        doc = App.newDocument("FilletBroken")
        body = doc.addObject("PartDesign::Body", "Body")
        f["box"] = box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 60, 40, 30
        doc.recompute()
        edge = next(
            "Edge%d" % (i + 1)
            for i, one in enumerate(box.Shape.Edges)
            if (one.CenterOfMass - V(0, 20, 30)).Length < 1e-6
        )
        f["fillet"] = blend.make(body, box, [edge], "fillet", {"radius": radius})
        doc.recompute()
        h.fit()

    def broken():
        f["before"] = as_it_is(f["fillet"])
        h.check("%s: a sound fillet, not red" % name, f["before"][:2] == (False, True) and not red(), f["before"])
        doc = App.ActiveDocument
        doc.openTransaction("Edit")
        edit(f["box"], f["fillet"])
        doc.recompute()
        doc.commitTransaction()

    def told():
        f["after"] = as_it_is(f["fillet"])
        h.check("%s: in error after the edit" % name, f["after"][0] and red(), (f["after"], tl.states()))
        tl.undo()

    def back():
        looks("Ctrl+Z", f["before"], False)
        tl.redo()

    def again():
        looks("Ctrl+Y", f["after"], True)
        tl.undo()

    def back_again():
        looks("Ctrl+Z again", f["before"], False)
        tl.redo()

    def computed():
        looks("Ctrl+Y again", f["after"], True)
        for one in App.ActiveDocument.Objects:
            one.touch()
        App.ActiveDocument.recompute()

    def end():
        looks("all computed", f["after"], True)

    steps = [build, broken, told, back, again, back_again, computed, end]
    return [tl.step(one, "%s_%s" % (name, one.__name__)) for one in steps]


def too_large(_box, fillet):
    fillet.Radius = 200


def lower(box, _fillet):
    box.Height = 12


h.run(
    "shell_broken_by_edit",
    [new_part, shell, top, two, move_the_foot, said, ok, why, left, undone, redone, sound]
    + fillet_that_no_longer_fits("radius", 3.0, too_large)
    + fillet_that_no_longer_fits("lower_box", 20.0, lower),
    paced_by="state",
)
