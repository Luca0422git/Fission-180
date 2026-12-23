# SPDX-License-Identifier: LGPL-2.1-or-later
"""Forms OpenCASCADE does not make hollow (a crease that runs out into a smooth face, many smooth faces at one
point) get walls from their own cage (fission180/form_shell.py): the wall is measured from outside, at random
places, and what comes after it follows when the form is edited and when the design is opened again.

    from Fission180Tests.headless import form_shell_check; form_shell_check.main()   (in freecadcmd)"""

import os
import random
import tempfile

import FreeCAD as App
import Part

from Fission180Tests.headless import form_after_check as after
from Fission180Tests.headless import form_solid_search as search

DONE = [0]
MOUSE = after.FORMS["mouse"] + [
    {"do": "crease", "pick": {"edges": [[0, 0, 40]]}},  # one line on its back, sharp in the middle of the smooth
]
SEEDS = (1, 2)  # of the search: a ring with a round crease, a vase with one sharp line


def check(what, good, note=""):
    DONE[0] += 1
    print("form shell %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % (note,) if note else ""), flush=True)
    return good


def wall(what, it, shape, inside, outside, kept, openings=()):
    """Random places in and round the form: solid where they are nearer to its kept faces than the wall is
    thick, and nowhere else. openings: (point, normal) of the faces taken away: nothing lies past them."""
    skin, chance, wrong, seen = Part.Compound(kept), random.Random(7), [], 0
    low = it.box
    most, edge = max(inside, outside), 0.04 * max(inside, outside)
    while seen < 24:
        spot = App.Vector(*(chance.uniform(a - 2 * outside, b + 2 * outside) for a, b in (
            (low.XMin, low.XMax), (low.YMin, low.YMax), (low.ZMin, low.ZMax))))  # fmt: skip
        far, within = skin.distToShape(Part.Vertex(spot))[0], it.form.isInside(spot, 1e-6, False)
        thick = inside if within else outside
        if abs(far - thick) < edge or far < 1e-3 or seen % 3 and far > 2 * most:
            continue
        if any(abs((spot - at).dot(normal)) < edge for at, normal in openings):
            continue
        # (outside a sharp crease the wall runs on to a corner: further than its thickness)
        if not within and thick < far < 2 * thick:
            continue
        seen += 1
        want = far < thick and not any((spot - at).dot(normal) > 0 for at, normal in openings)
        if shape.isInside(spot, 1e-6, False) != want:
            wrong.append((tuple(round(x, 2) for x in spot), round(far, 3), within))
    check(what, not wrong, wrong[:3])


def sound(shape):
    try:
        shape.check(True)
    except Exception as exc:
        return str(exc)[:200]
    return len(shape.Solids) == 1 and shape.isValid() and all(s.isClosed() for s in shape.Shells)


def rough():
    """Forms of the seeded search."""
    for seed in SEEDS:
        edits, cage = search.case(seed)
        after.FORMS["seed %d" % seed] = edits
        it = after.After("seed %d" % seed)
        thick = round(0.03 * it.size, 2)
        it.do("shell", "shell", thickness=thick, body=True)
        shape = it.body()
        check("%s hollow, %g mm: sound" % (it.name, thick), sound(shape) is True and len(shape.Shells) == 2, sound(shape))
        wall("%s: the wall is %g mm all over" % (it.name, thick), it, shape, thick, 0.0, it.form.Faces)
        App.closeDocument(it.doc.Name)


def _taken(it):
    flat = it.flat
    return ((flat.CenterOfMass, flat.normalAt(*flat.Surface.parameter(flat.CenterOfMass))),)


def opened():
    """The mouse without its bottom, inside, outside and both; a hole in it, the form edited, the file closed."""
    from fission180 import form, form_shell, shelling

    after.FORMS["creased mouse"] = MOUSE
    it = after.After("creased mouse")
    own = form_shell.of(it.form.Solids[0])
    check("its line on the back runs out", own is not None and own.fades)
    kept, gone = [f for f in it.form.Faces if not f.isSame(it.flat)], _taken(it)
    name = "Face%d" % (1 + next(i for i, f in enumerate(it.form.Faces) if f.isSame(it.flat)))
    for what, inside, outside in (("inside", 1.5, 0.0), ("outside", 0.0, 1.2), ("both", 1.5, 0.8)):
        if what == "both":  # (the connector's shell has one wall: as the dialog makes it)
            shape = shelling.trial(it.form, [name], {"direction": what, "inside": inside, "outside": outside})
        else:
            it.do("shell " + what, "shell", thickness=inside or outside, faces=it.on(), direction=what)
            shape = it.body()
        check("open mouse, %s: one sound solid with one skin" % what,
              sound(shape) is True and len(shape.Shells) == 1, sound(shape))  # fmt: skip
        wall("open mouse, %s: the wall where it should be" % what, it, shape, inside, outside, kept, gone)
        rims = [f for f in shape.Faces if type(f.Surface).__name__ == "Plane" and len(f.Wires) == 2]
        check("open mouse, %s: its rim is one flat ring" % what, len(rims) == 1)
        it.back()
    it.do("shell", "shell", thickness=1.5, faces=it.on())
    it.do("hole", "hole", face={"type": "plane", "normal": [0, 0, -1], "count": 1}, at=[0, 30.1, 0], diameter=0.5,
          depth=3, drill_point="flat")  # fmt: skip
    it.do("fillet", "fillet", edges={"on_faces": {"type": "plane", "normal": [0, 0, -1], "at": [10, 30.2, 0], "count": 1}},
          radius=0.2)  # fmt: skip
    check("a hole in the rim, the rim and the hole rounded: sound", sound(it.body()) is True, sound(it.body()))
    before = after.volume(it.body())
    it.do("edit the form", "edit_form", edits=[{"do": "move", "pick": {"points": [after._far_point(it, form.cage_of(it.step))]},
                                                "by": [0, 0, 3]}])  # fmt: skip
    now = after.volume(it.body())
    check("the form pulled 3 mm up: shell, hole and fillet follow", not it.failed() and sound(it.body()) is True
          and abs(now - before) > 1, (it.failed(), now - before))  # fmt: skip
    path = os.path.join(tempfile.mkdtemp(), "mouse.FCStd")
    it.doc.saveAs(path)
    App.closeDocument(it.doc.Name)
    doc = App.openDocument(path)
    body = next(o for o in doc.Objects if form.is_form(o)).getParentGeoFeatureGroup()
    same = after.volume(body.Shape)
    for obj in doc.Objects:
        obj.touch()
    doc.recompute()
    again = after.volume(body.Shape)
    bad = [o.Label for o in doc.Objects if not o.isValid()]
    check("saved, opened and computed again: the same", not bad and max(abs(same / now - 1), abs(again / now - 1)) < 1e-9,
          (bad, now, same, again))  # fmt: skip
    App.closeDocument(doc.Name)
    os.remove(path)


def late():
    """A wall refused after a rounding: at once, and the words say what helps; it does."""
    after.FORMS["grip"] = [
        {"do": "box", "length": 40, "width": 34, "height": 110, "length_faces": 2, "width_faces": 2, "height_faces": 5},
        {"do": "move", "pick": {"points": {"box": [-40, -40, 75, 40, 40, 125]}}, "by": [14, 0, 0]},
        {"do": "crease", "pick": {"edges": {"around": {"facing": [0, 0, -1], "within": 50}}}}]
    it = after.After("grip")
    bottom = {"type": "plane", "normal": [0, 0, -1], "count": 1}
    it.do("fillet", "fillet", edges={"on_faces": bottom}, radius=1)
    text, bad = after.call("shell", thickness=1.5, faces=bottom)
    check("after a rounding: refused with what helps", bad and ("just after the Form step" in text or "before that rounding" in text), text)
    it.do("marker back", "roll_timeline", after=it.step.Name)
    it.do("shell", "shell", thickness=1.5, faces=bottom)
    it.do("marker to the end", "roll_timeline", to="end")
    check("the Shell before the rounding: both there", it.sound(moved=True) is True and not it.failed()
          and after.volume(it.body()) < 0.2 * it.volume, (it.sound(moved=True), after.volume(it.body())))  # fmt: skip
    App.closeDocument(it.doc.Name)


def kernels_own():
    """Walls of OpenCASCADE's own offset pass the check of a part for booleans too: their edges say their real
    gaps (a ball drawn out with the brush, a pebble with a sharp line all round)."""
    after.FORMS["drawn ball"] = [
        {"do": "quadball", "diameter": 60, "span_faces": 6},
        {"do": "brush", "kind": "grab", "path": [[30, 0, 0]], "size": 40, "by": [15, 0, 0]}]
    for name, thick in (("drawn ball", 2), ("pebble", 1.5)):
        it = after.After(name)
        it.do("shell", "shell", thickness=thick, body=True)
        check("%s hollow: sound for booleans" % name, sound(it.body()) is True, sound(it.body()))
        App.closeDocument(it.doc.Name)


def reopened():
    """A jar hollowed by OpenCASCADE's own offset: a sound part also after the design was closed and opened (its
    edges' tolerances are written with fewer digits)."""
    it = after.After("jar")
    it.do("shell", "shell", thickness=1.5, body=True)
    check("the jar is sound", it.body().isValid())
    path = os.path.join(tempfile.mkdtemp(), "jar.FCStd")
    it.doc.saveAs(path)
    App.closeDocument(it.doc.Name)
    doc = App.openDocument(path)
    wrong = [o.Label for o in doc.Objects if hasattr(o, "Shape") and not o.Shape.isNull() and not o.Shape.isValid()]
    check("and after opening it again", not wrong, wrong)
    App.closeDocument(doc.Name)
    os.remove(path)


def folded():
    """A knob whose top bends more tightly than its wall is thick: OpenCASCADE's own offset folds over itself
    there (isValid and the check for booleans see nothing; 19,724 triangles of its 3MF ran through each other)."""
    from fission180 import export, form_shell

    after.FORMS["tight knob"] = [
        {"do": "cylinder", "diameter": 40, "height": 18, "diameter_faces": 18, "height_faces": 3,
         "symmetry": "circular", "symmetric_faces": 6},
        {"do": "move", "pick": {"faces": {"box": [14, 0, 5, 25, 7, 13]}}, "out": -3},
        {"do": "fill_hole", "pick": {"edges": {"rim": [20, 0, 18]}}, "mode": "fill_star"},
        {"do": "fill_hole", "pick": {"edges": {"rim": [20, 0, 0]}}, "mode": "fill_star"},
        {"do": "crease", "pick": {"edges": {"around": [[0, 0, 0]]}}},
        {"do": "move", "pick": {"faces": {"near": [0, 0, 17.8], "count": 1}}, "by": [0, 0, 2]}]
    it = after.After("tight knob")
    solid = it.body().Solids[0]
    kernels = solid.makeOffsetShape(-1.5, 1e-7, False, False, 0, 2)
    check("the kernel's own wall is seen to fold", form_shell.folds_over(kernels))
    it.do("shell", "shell", thickness=1.5, body=True)
    check("the knob's wall does not", not form_shell.folds_over(it.body()))
    check("tight knob hollow: sound for booleans", sound(it.body()) is True, sound(it.body()))
    check("its triangles do not cross", not export.mesh_of(it.body()).hasSelfIntersections())
    App.closeDocument(it.doc.Name)


def main(which=None):
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for part in (rough, opened, late, reopened, kernels_own, folded):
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
    print("form shell done %d" % DONE[0], flush=True)
