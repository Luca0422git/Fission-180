# SPDX-License-Identifier: LGPL-2.1-or-later
"""A shell that an earlier step broke says so, in real FreeCAD without a window: run by
Fission180Tests/unit/test_shell_computed_freecad.py. Each check prints "shell computed OK|BAD <what>",
the last line "shell computed done <n> checks, <m> bad".

A box 60 x 40 x 30 with an oval foot below it, open at the top, 2 mm inside wall: FreeCAD's own Shell
step (Thickness). The foot moved to the side of the box: the step is "Up-to-date" and its faces cross each
other (2026-12-30: nothing said so). It is red in the timeline then; not after Undo, again after Redo, not
in a design that is merely opened, and its walls are looked at once. (That is FreeCAD 1.1.4; Fission 180's own
program refuses this wall with a reason, core patch 32: then only that is asked.) Where Fission 180's own step builds
the wall, as with a round foot, it takes the place of FreeCAD's (shell_rescue.repair)."""

import os
import tempfile
import traceback

import FreeCAD as App
import Part

V = App.Vector
CHECKS = []


def _print(ok, what):
    CHECKS.append(bool(ok))
    print("shell computed %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _design(name, oval=False):
    """(the design, its foot, its shell)"""
    from fission180 import shelling

    doc = App.newDocument(name)
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 60, 40, 30
    doc.recompute()
    if oval:  # (a side that is no plane, cylinder, cone or ball: no way of ours walls it when it stands out at the side)
        drawn = body.newObject("Sketcher::SketchObject", "Oval")
        drawn.addGeometry(Part.Ellipse(V(0, 0, 0), 6, 4))
        drawn.Placement = App.Placement(V(30, 20, -20), App.Rotation())
        foot = body.newObject("PartDesign::Pad", "Foot")
        foot.Profile, foot.Length = drawn, 30
    else:
        foot = body.newObject("PartDesign::AdditiveCylinder", "Foot")
        foot.Radius, foot.Height = 5, 30
        foot.Placement = App.Placement(V(30, 20, -20), App.Rotation())
    doc.recompute()
    faces = foot.Shape.Faces
    top = max(range(len(faces)), key=lambda i: faces[i].CenterOfMass.z)
    shell = shelling.make(
        body, foot, ["Face%d" % (top + 1)], {"direction": "inside", "inside": 2.0}
    )
    doc.recompute()
    doc.clearUndos()
    return doc, foot, shell


def _move(doc, foot, x):
    doc.openTransaction("Move the foot")
    (getattr(foot, "Profile", None) or [foot])[0].Placement = App.Placement(V(x, 20, -20), App.Rotation())
    doc.recompute()
    doc.commitTransaction()


def _red(shell):
    from fission180 import shell_rescue, timeline_ops

    kind, why = timeline_ops.problem(shell)
    return kind == "error" and why == shell_rescue.BROKEN_WALL % (2, "inside")


def said_at_the_step():
    from fission180 import shell_rescue, shelling, timeline_ops

    looks = []
    look = shell_rescue._wrong_wall
    shell_rescue._wrong_wall = lambda obj: looks.append(obj.Name) or look(obj)
    try:
        doc, foot, shell = _design("ShellSaid", oval=True)
        _print(
            shell.TypeId == shelling.NATIVE and shell.Shape.isValid(),
            "FreeCAD's own step, a sound shell",
        )
        _print(timeline_ops.problem(shell) == ("", ""), "nothing to say about it")
        _move(doc, foot, 4)
        if "Invalid" in shell.State:  # (core patch 32: Fission 180's own program refuses this wall itself)
            kind, why = timeline_ops.problem(shell)
            _print(kind == "error" and "wall cannot be made" in why, "the program refuses it itself, red: %s" % why)
            doc.undo()
            doc.recompute()  # (as the window does after Undo)
            _print(shell.Shape.isValid() and timeline_ops.problem(shell) == ("", ""), "Undo: not red")
            App.closeDocument(doc.Name)
            return
        fine = "Up-to-date" in shell.State and not shell.Shape.isValid()
        _print(
            fine, "the foot at the side: FreeCAD's step is up to date and broken %s" % shell.State
        )
        del looks[:]
        _print(_red(shell), "it is red: %s" % (timeline_ops.problem(shell),))
        _print(_red(shell) and len(looks) == 1, "asked again: looked at once (%d)" % len(looks))
        _print(
            shell_rescue.repair(doc) == [], "no step of ours builds this wall: it stays FreeCAD's"
        )
        doc.undo()
        _print(shell.Shape.isValid() and timeline_ops.problem(shell) == ("", ""), "Undo: not red")
        doc.redo()
        _print(not shell.Shape.isValid() and _red(shell), "Redo: red")
        _print(len(looks) <= 2, "Undo and Redo: the broken one is not looked at again (%s)" % looks)
        path = os.path.join(tempfile.mkdtemp(), "shell.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        shell = [o for o in doc.Objects if o.TypeId == shelling.NATIVE][0]
        del looks[:]
        _print(not shell.Shape.isValid(), "saved and opened: as broken as it was")
        _print(
            timeline_ops.problem(shell) == ("", "") and not looks, "but not red, and not looked at"
        )
        shell.touch()
        doc.recompute()
        _print(_red(shell), "computed again: red")
        App.closeDocument(doc.Name)
        other, _foot, _shell = _design("ShellOther")
        kept = {name for name, _step in shell_rescue._COMPUTED}
        _print(kept == {other.Name}, "what is kept of closed designs is gone %s" % kept)
        App.closeDocument(other.Name)
    finally:
        shell_rescue._wrong_wall = look


def round_foot():
    """Since 2027-01-01 Fission 180's own step walls the round foot at the side too."""
    from fission180 import shell_rescue, shelling, timeline_ops

    doc, foot, shell = _design("ShellRound")
    _move(doc, foot, 4)
    timeline_ops.problem(shell)
    shell_rescue.computed(shell)
    made = shell_rescue.repair(doc)
    _print(len(made) == 1 and made[0].TypeId != shelling.NATIVE, "a round foot at the side: ours in its place %s" % made)
    shape = made[0].Shape if made else None
    # (measured at 1500 places when it was first made: every one right)
    _print(made and shape.isValid() and abs(shape.Volume - 16579.60) < 0.05, "sound, %s mm3" % (shape and shape.Volume))
    _print(made and timeline_ops.problem(made[0]) == ("", ""), "not red")
    App.closeDocument(doc.Name)


def ours_in_its_place():
    """(The look at the wall is made to say that a sound one is broken.)"""
    from fission180 import shell_rescue, shelling

    look, breaks = shell_rescue._wrong_wall, shelling._native_breaks
    try:
        doc, _foot, shell = _design("ShellOurs")
        volume, label = shell.Shape.Volume, shell.Label
        shell_rescue._wrong_wall = lambda obj: "broken"
        shell.touch()
        doc.recompute()
        shell_rescue._COMPUTED.clear()
        shell_rescue.computed(shell)
        _print(shell_rescue.broken_native(doc) == [shell], "a broken wall is one to repair")
        _print(
            shell_rescue.repair(doc) == [], "FreeCAD's step again would be no help: left as it is"
        )
        shelling._native_breaks = lambda *args: True
        made = shell_rescue.repair(doc)
        ok = len(made) == 1 and made[0].TypeId != shelling.NATIVE and made[0].Label == label
        _print(ok, "Fission 180's step in its place %s" % [(o.TypeId, o.Label) for o in made])
        near = made and abs(made[0].Shape.Volume - volume) < 1e-6 * volume
        _print(near, "with the same walls (%s, %.3f)" % ([o.Shape.Volume for o in made], volume))
        App.closeDocument(doc.Name)
    finally:
        shell_rescue._wrong_wall, shelling._native_breaks = look, breaks


def main():
    from fission180 import shell_rescue

    shell_rescue.watch()  # (as in the program)
    for case in (said_at_the_step, round_foot, ours_in_its_place):
        try:
            case()
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s raised %s" % (case.__name__, exc))
    print("shell computed done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
