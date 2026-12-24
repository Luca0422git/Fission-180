# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo and Redo in a design with a joint, or after a click on an eye, build nothing again (real FreeCAD, no window; run by
Fission180Tests/unit/test_picks_renumbered_freecad.py). Prints "undo joint check BAD <what>" for every
failed check and "undo joint check done <n>" at the end.

A joint has no shape: a change of a part under one left it out of date after the Undo, and the whole
design was built again for it (two minutes for a design of 39 bodies, found 2026-12-24). What a joint
works out is in its own values, and the Undo puts those back. A component is marked as changed when something
in it is shown or hidden (FreeCAD does it): nothing is to be built for that either.
"""

import FreeCAD as App

from Fission180Tests.headless.assembly_hunt_check import boxes, joined, step

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\nundo joint check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _looks(doc):
    """Where every part stands, how large it is, and where the joints meet."""
    out = {}
    for obj in doc.Objects:
        for name in ("Placement", "Placement1", "Placement2"):
            if name in obj.PropertiesList:
                place = getattr(obj, name)
                out[obj.Name, name] = [round(x, 6) for x in tuple(place.Base) + tuple(place.Rotation.getYawPitchRoll())]
        if "Shape" in obj.PropertiesList and not obj.Shape.isNull():
            out[obj.Name, "size"] = round(obj.Shape.Volume, 6)
    return out


def _differ(one, other):
    return {k: (one.get(k), other.get(k)) for k in set(one) | set(other) if one.get(k) != other.get(k)}


def _go(doc, tool, want, what):
    """Undo or redo as an AI app does it: the design as it was (`want`), nothing built again, and nothing
    that a rebuild of everything would still change."""
    from fission180 import undo_fast
    from fission180.ai import headless

    before = undo_fast.stats["rebuilt"]
    said = headless.call(tool, {}, headless.HeadlessHost())
    now = _looks(doc)
    _print(not said["is_error"] and now == want, "%s %s: as it was" % (tool, what), (said["text"][:200], _differ(now, want)))
    _print(undo_fast.stats["rebuilt"] == before, "%s %s: nothing built again" % (tool, what))
    left = [o.Name for o in doc.Objects if "Touched" in o.State or "Invalid" in o.State]
    _print(not left, "%s %s: nothing left to compute" % (tool, what), left)


def eyes():
    """A part in a component is hidden or shown, then a change of the part is undone."""
    from fission180 import components, undo_fast

    doc = App.newDocument("Eyes")
    doc.UndoMode = 1
    part = components.new_component(doc, "Lid")
    body = components.new_body_in(doc, part, "Plate")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    other = components.new_body_in(doc, part, "Knob")
    other.newObject("PartDesign::AdditiveBox", "KnobBox")
    doc.recompute()
    first = _looks(doc)

    def longer():
        with step(doc, "longer"):
            box.Length = 25

    other.Visibility = False
    _print("Touched" in part.State, "FreeCAD marks the component for a hidden part", part.State)
    longer()
    second = _looks(doc)
    _print(_differ(first, second), "the longer part is another one")
    _go(doc, "undo", first, "after a part was hidden")
    _print(not other.Visibility, "...and it is still hidden")
    other.Visibility = True
    before = undo_fast.stats["rebuilt"]
    doc.redo()
    fast = undo_fast.settle_without_rebuild(doc)
    _print(fast and undo_fast.stats["rebuilt"] == before and _looks(doc) == second, "redo after an eye was clicked: nothing built again")
    # a component moved and not computed is another matter
    doc.recompute()
    part.Placement.Base = App.Vector(5, 0, 0)
    other.Visibility = False
    longer()
    box.Length = 25
    doc.recompute()
    with step(doc, "wider"):
        box.Width = 33
    part.Placement.Base = App.Vector(9, 0, 0)
    doc.undo()
    _print(not undo_fast.settle_without_rebuild(doc), "a component moved outside the step still counts")
    doc.recompute()
    _print(box.Width.Value == 10 and abs(body.Shape.Volume - 2500) < 1e-6, "...and the Undo is right", body.Shape.Volume)
    App.closeDocument(doc.Name)


def main():
    from fission180 import joints, undo_fast
    from fission180.ai import headless

    headless.HeadlessHost()  # (starts what watches over a design, undo_fast too)
    doc, (a, b, c) = boxes(3)
    try:
        with step(doc, "joints"):
            first = joined(doc, "rigid", b, a)
            joined(doc, "slider", c, b)
        joints.solve(doc)
        doc.recompute()
        looks = [_looks(doc)]

        def higher():
            a.Height = 16

        def moved():
            joints.set_offset(first, z=4)

        for what, change in (("a part made higher", higher), ("a joint's offset", moved)):
            with step(doc, what):
                change()
                doc.recompute()
                joints.solve(doc)
            looks.append(_looks(doc))
            _print(_differ(looks[-2], looks[-1]), "%s changes the design" % what)
        _go(doc, "undo", looks[1], "a joint's offset")
        _go(doc, "undo", looks[0], "a part made higher")
        _go(doc, "redo", looks[1], "a part made higher")
        _go(doc, "undo", looks[0], "a part made higher, once more")
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        _print(_looks(doc) == looks[0], "all of it built again gives the same", _differ(_looks(doc), looks[0]))
        with step(doc, "higher again"):  # (the joint still follows its part after all that)
            higher()
            doc.recompute()
            joints.solve(doc)
        _print(_looks(doc) == looks[1], "the same change again gives the same", _differ(_looks(doc), looks[1]))
        _print(undo_fast.stats["skipped"] >= 4, "the fast way was taken", undo_fast.stats)
    finally:
        App.closeDocument(doc.Name)
    eyes()
    print("\nundo joint check done %d" % _count[0], flush=True)
