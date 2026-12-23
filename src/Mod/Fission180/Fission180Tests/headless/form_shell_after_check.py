# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shell on forms that had holes, pockets and roundings since they were finished (fission180/form_shell_after.py),
in real FreeCAD without a window. The wall is measured from outside, against its own definition: a place in
the part is solid when it is nearer to a face that stays than the wall is thick, and hollow else. The part's own
faces and FreeCAD's distance say it, not the module that made the wall.

    freecadcmd -c "from Fission180Tests.headless import form_shell_after_check as c; c.main()"

prints "shell after OK|BAD <what>" and "shell after done <n>". main(("holes",)) runs one part."""

import math
import os
import random
import tempfile
import time

import FreeCAD as App
import Part

from Fission180Tests.headless import form_after_check as after
from Fission180Tests.headless import form_shell_check as plain
from Fission180Tests.headless import form_solid_search as search

DONE = [0]
SPOTS = 40


def check(what, good, note=""):
    DONE[0] += 1
    print("shell after %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % (note,) if note != "" else ""), flush=True)
    return good


def wall(what, part, shape, thick, gone=()):
    """Random places in `part`: solid nearer than `thick` to its kept faces, hollow further away."""
    kept = Part.Compound([f for f in part.Faces if not any(f.isSame(g) for g in gone)])
    low, chance, wrong, seen = part.BoundBox, random.Random(11), [], [0, 0]
    solid = part.Solids[0]
    while sum(seen) < SPOTS:
        spot = App.Vector(*(chance.uniform(*e) for e in (
            (low.XMin, low.XMax), (low.YMin, low.YMax), (low.ZMin, low.ZMax))))  # fmt: skip
        if not solid.isInside(spot, 1e-6, False):
            continue
        far, _points, support = kept.distToShape(Part.Vertex(spot))
        if abs(far - thick) < 0.04 * thick or seen[far > thick] >= SPOTS * 2 // 3 or far > 6 * thick:
            continue
        seen[far > thick] += 1
        there = shape.isInside(spot, 1e-6, False)
        if there != (far < thick):
            # (over an inside corner, a hole's bottom edge, sharp walls meet further away)
            if not (there and far < 1.5 * thick and support[0][0] != "Face"):
                wrong.append(([round(x, 2) for x in spot], round(far, 3)))
    check("%s: %g mm all over" % (what, thick), not wrong, wrong[:3])


def shelled(it, what, thick, opened=False):
    """The body shelled as the connector does it, measured, and the shell taken back."""
    from fission180 import form_shell_after

    part, begin = it.body(), time.process_time()
    gone = [f for f in part.Faces if opened and form_shell_after._in_plane(f, it.flat)]
    text, bad = after.call("shell", thickness=thick, **({"faces": it.on()} if opened else {"body": True}))
    took = time.process_time() - begin
    if not check("%s: made" % what, not bad, text[:300] if bad else "%.1f s" % took):
        return None
    shape = it.body()
    good = plain.sound(shape)
    check("%s: one sound solid" % what, good is True, good)
    wall(what, part, shape, thick, gone)
    from fission180 import volume_exact

    volume = volume_exact.volume(shape.Solids[0])
    after.call("undo")
    return volume


def refused(it, what, thick, words, opened=False):
    text, bad = after.call("shell", thickness=thick, **({"faces": it.on()} if opened else {"body": True}))
    check("%s: refused in words" % what, bad and words in text, text[:400])
    if not bad:
        after.call("undo")


def mouse(name):
    after.FORMS[name] = plain.MOUSE
    return after.After(name)


def drilled(it, x=25, z=14, diameter=8):
    """A hole right through the mouse, from side to side."""
    it.do("a hole across", "primitive", kind="cylinder", plane="XZ", x=x, y=z, offset=-40, diameter=diameter, height=80,
          operation="cut")  # fmt: skip


def holes():
    it = mouse("drilled mouse")
    bare = shelled(it, "the form alone", 1.5)
    it.do("hole", "hole", face=it.on(), at=it.on()["at"], diameter=6, depth=8, drill_point="flat")
    volume = shelled(it, "a hole in its flat face", 1.5)
    want = bare - math.pi * 9 * 8 + math.pi * 4.5**2 * (9.5 - 1.5)
    check("a hole in its flat face: the volume by hand", volume and abs(volume - want) < 2e-5 * want, (volume, want))
    refused(it, "that hole's face taken away", 1.5, "stand alone", True)
    it.back()
    drilled(it)
    shelled(it, "a hole across", 1.5)
    shelled(it, "a hole across, open below", 1.5, True)
    App.closeDocument(it.doc.Name)


def roundings():
    it = mouse("rounded mouse")
    it.do("fillet", "fillet", edges={"on_faces": it.on()}, radius=2)
    shelled(it, "its foot rounded 2 mm", 1.5)
    shelled(it, "its foot rounded 2 mm, a thicker wall", 2.2)
    refused(it, "the rounded foot taken away", 1.5, "is rounded", True)
    it.do("hole", "hole", face=it.on(), at=it.on()["at"], diameter=8, depth=9, drill_point="flat")
    x, y, z = it.at
    it.do("the hole's bottom rounded", "fillet", edges={"type": "circle", "at": [round(x, 3), round(y, 3), 9], "count": 1}, radius=1)
    shelled(it, "and a hole with a round bottom", 1.5)
    App.closeDocument(it.doc.Name)


def pattern():
    it = mouse("mouse with a row of holes")
    it.do("hole", "hole", face=it.on(), at=[-20, 0, 0], diameter=5, depth=6, drill_point="flat")
    text, bad = after.call("rectangular_pattern", features=[it.step.getParentGeoFeatureGroup().Tip.Name], direction="X", quantity=3, distance=14, distribution="spacing")
    if check("a row of holes", not bad, text[:300] if bad else ""):
        it.steps += 1
        shelled(it, "a row of holes", 1.5)
    App.closeDocument(it.doc.Name)


def pocket():
    it = mouse("mouse with a pocket")
    it.do("a pocket in its back", "primitive", kind="box", plane="XY", x=-20, y=-8, offset=27, length=22, width=16,
          height=30, operation="cut")  # fmt: skip
    shelled(it, "a pocket in its back", 1.5)
    shelled(it, "a pocket in its back, open below", 1.5, True)
    it.do("a post on it", "primitive", kind="cylinder", plane="XY", x=30, y=0, offset=20, diameter=8, height=40,
          operation="join")  # fmt: skip
    refused(it, "a post on it", 1.5, "adds material")
    App.closeDocument(it.doc.Name)


def rough():
    """The search's forms, which OpenCASCADE does not offset, each with a hole across its middle."""
    for seed in plain.SEEDS:
        edits, _cage = search.case(seed)
        name = "drilled seed %d" % seed
        after.FORMS[name] = edits
        it = after.After(name)
        middle, thick = it.box.Center, round(0.03 * it.size, 2)
        it.do("a hole up through it", "primitive", kind="cylinder", plane="XY", x=round(middle.x + 0.2 * it.box.XLength, 2),
              y=round(middle.y, 2), offset=round(it.box.ZMin - 5, 2), diameter=round(0.08 * it.size, 2),
              height=round(it.box.ZLength + 10, 2), operation="cut")  # fmt: skip
        shelled(it, name, thick)
        App.closeDocument(it.doc.Name)


def edited():
    """The form pulled under the hole and the shell; saved, opened, worked out anew; undone."""
    from fission180 import form

    it = mouse("edited mouse")
    drilled(it)
    it.do("shell", "shell", thickness=1.5, faces=it.on())
    first = after.volume(it.body())
    it.do("pull the form", "edit_form", edits=[{"do": "move", "pick": {"points": [after._far_point(it, form.cage_of(it.step))]},
                                               "by": [0, 0, 3]}])  # fmt: skip
    now = after.volume(it.body())
    check("the form pulled: hole and shell follow", not it.failed() and plain.sound(it.body()) is True and abs(now - first) > 1,
          (it.failed(), first, now))  # fmt: skip
    path = os.path.join(tempfile.mkdtemp(), "mouse.FCStd")
    it.doc.saveAs(path)
    App.closeDocument(it.doc.Name)
    doc = App.openDocument(path)
    body = next(o for o in doc.Objects if form.is_form(o)).getParentGeoFeatureGroup()
    same = after.volume(body.Shape)
    for obj in doc.Objects:
        obj.touch()
    doc.recompute()
    bad = [(o.Label, o.getStatusString()) for o in doc.Objects if not o.isValid()]
    again = after.volume(body.Shape)
    check("saved, opened, worked out anew: the same", not bad and max(abs(same / now - 1), abs(again / now - 1)) < 1e-9, (bad, now, same, again))
    App.closeDocument(doc.Name)
    os.remove(path)


PARTS = (holes, roundings, pattern, pocket, rough, edited)


def main(which=None):
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for part in PARTS:
        if which and part.__name__ not in which:
            continue
        try:
            part()
        except after.Stop:
            check(part.__name__, False, "a step was refused")
        except Exception as exc:
            import traceback

            traceback.print_exc()
            check(part.__name__, False, repr(exc)[:300])
    print("shell after done %d" % DONE[0], flush=True)
