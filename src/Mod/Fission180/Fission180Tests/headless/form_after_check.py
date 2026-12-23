# SPDX-License-Identifier: LGPL-2.1-or-later
"""What people do with a form once it is finished, on ten different ones, in real FreeCAD without a
window (Fission180Tests/unit/test_form_after_freecad.py runs it). Each design is made and changed through
the AI connector's tools, which are the dialogs' own steps.

On each: Shell (hollow, and open at its flat face), a Hole in the flat face, a Fillet round it, Combine with
a box (Join, Cut, Intersect), Split Body and Section Analysis on the origin planes, STEP out and in, 3MF,
Mass, and the form edited again under a hole and a box joined on: a point pulled a little, pulled right
through the form (it crosses itself), and put back.

Measured against numbers from outside: a wall is there where the skin is nearer than its thickness and not
where it is further (places by chance), a hole takes away pi r^2 h, what is joined and cut adds up, a mass is
that of the form's own surface.

Prints "form after OK|BAD <what>" and "form after done <n>".

    freecadcmd -c "from Fission180Tests.headless import form_after_check as c; c.main(['mouse'])" """

import math
import os
import random
import re
import tempfile

import FreeCAD as App
import numpy as np
import Part

DONE, HOST = [0], []
SOME = {"mirror": {"symmetry": "mirror", "length_symmetry": False, "width_symmetry": True}}
ROUND_ENDS = [{"do": "fill_hole", "pick": {"edges": {"rim": [20, 0, z]}}, "mode": "fill_star"} for z in (0, 40)]
FORMS = {
    # a computer mouse on a flat bottom, its sides lean where they meet it
    "mouse": [
        dict(SOME["mirror"], do="box", length=110, width=62, height=38, length_faces=4, width_faces=2,
             height_faces=2),
        {"do": "move", "pick": {"points": {"box": [20, -40, 25, 60, 40, 40]}}, "by": [0, 0, -14]},
        {"do": "move", "pick": {"points": [[0, 31, 19]]}, "by": [0, -5, 0]},
        {"do": "reach", "through": [[[-27, 0, 38], [-22, 0, 40]]]},
        {"do": "crease", "pick": {"edges": {"around": {"facing": [0, 0, -1], "within": 50}}}},
    ],
    # a knob with six grips, open at both ends, filled
    "knob": [
        {"do": "cylinder", "diameter": 40, "height": 18, "diameter_faces": 18, "height_faces": 3,
         "symmetry": "circular", "symmetric_faces": 6},
        {"do": "move", "pick": {"faces": {"box": [14, 0, 5, 25, 7, 13]}}, "out": -3},
        {"do": "fill_hole", "pick": {"edges": {"rim": [20, 0, 18]}}, "mode": "fill_star"},
        {"do": "fill_hole", "pick": {"edges": {"rim": [20, 0, 0]}}, "mode": "fill_star"},
        {"do": "crease", "pick": {"edges": {"around": [[0, 0, 0]]}}},
    ],
    # a chair's seat and back, a plane pulled out and thickened
    "chair": [
        dict(SOME["mirror"], do="plane", length=420, width=400, length_faces=4, width_faces=4),
        {"do": "pull_out", "pick": {"edges": {"box": [-211, -201, -1, -209, 201, 1]}}, "by": [-60, 0, 120]},
        {"do": "pull_out", "pick": "last", "by": [-60, 0, 180]},
        {"do": "move", "pick": {"points": {"box": [-100, -20, -5, 120, 20, 5]}}, "by": [0, 0, -30]},
        {"do": "thicken", "thickness": 8},
    ],
    "pebble": [
        {"do": "box", "length": 60, "width": 40, "height": 30, "length_faces": 3, "width_faces": 3,
         "height_faces": 2},
        {"do": "crease", "pick": {"edges": {"around": {"facing": [0, 0, 1], "within": 30}}}},
    ],
    "ball": [{"do": "sphere", "diameter": 40}],
    "ring": [{"do": "torus", "diameter_1": 60, "diameter_2": 16}],
    "hard box": [{"do": "box", "length": 50, "width": 40, "height": 20}, {"do": "crease", "pick": {"edges": "all"}}],
    "jar": [
        {"do": "cylinder", "diameter": 40, "height": 40, "diameter_faces": 8, "height_faces": 3},
        *ROUND_ENDS,
        {"do": "insert_edge", "pick": {"edges": [[20, 0, 26]]}, "at": 0.5},
    ],
    "fish": [
        dict(SOME["mirror"], do="quadball", diameter=50, span_faces=2),
        {"do": "pull_out", "pick": {"faces": {"facing": [1, 0, 0], "within": 40}}, "by": [20, 0, 5], "scale": 0.7},
    ],
    "rod": [{"do": "pipe", "curves": [[0, 0, 0], [40, 0, 0], [60, 30, 20]], "diameter": 12, "end_type": "square"}],
}  # fmt: skip
WALL = {"chair": 2, "rod": 1}


def check(what, good, note=""):
    DONE[0] += 1
    print("form after %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % (note,) if note else ""), flush=True)
    return good


def call(_tool, **args):
    from fission180.ai import headless

    if not HOST:
        HOST.append(headless.HeadlessHost())
    answer = headless.call(_tool, args, HOST[0])
    return answer["text"], bool(answer["is_error"])


def volume(shape):
    """Right to the last digits, unlike FreeCAD's own on faces like these."""
    from fission180 import mass_exact

    return sum(mass_exact.volume(solid) for solid in shape.Solids)


class After:
    """One finished form in a design of its own."""

    def __init__(self, name):
        from fission180 import form

        self.name = name
        call("new_design", name=name)
        text, bad = call("create_form", name="Form", edits=FORMS[name])
        if bad:
            raise RuntimeError(text)
        self.doc = App.ActiveDocument
        self.step = next(o for o in self.doc.Objects if form.is_form(o))
        self.form = self.step.Shape
        self.volume = volume(self.form)
        self.box = self.form.optimalBoundingBox(True)
        self.size = max(self.box.XLength, self.box.YLength, self.box.ZLength)
        flat = [f for f in self.form.Faces if type(f.Surface).__name__ == "Plane"]
        self.flat = min(flat, key=lambda f: (-round(f.Area, 3), f.CenterOfMass.z)) if flat else None
        self.at = self._spot_on_flat() if flat else None
        self.steps, self.last = 0, None

    def _spot_on_flat(self):
        """A place in the flat face with room round it (the middle of a ring lies beside it)."""
        face, rim = self.flat, Part.Compound(self.flat.Edges)
        u0, u1, v0, v1 = face.ParameterRange
        spots = [(u0 + (u1 - u0) * a / 24, v0 + (v1 - v0) * b / 24) for a in range(1, 24) for b in range(1, 24)]
        spots = [face.valueAt(*uv) for uv in spots if face.isPartOfDomain(*uv)]
        return max(spots, key=lambda p: rim.distToShape(Part.Vertex(p))[0])

    def check(self, what, good, note=""):
        return check("%s: %s" % (self.name, what), good, note)

    def body(self):
        return self.step.getParentGeoFeatureGroup().Shape

    def do(self, what, _tool, **args):
        text, bad = call(_tool, **args)
        if bad:
            self.check(what, False, "%s: %s" % (_tool, text[:400].replace("\n", " ")))
            raise Stop()
        self.steps += 1
        return text

    def back(self):
        """Everything after the form undone; the form is as it was."""
        while self.steps:
            call("undo")
            self.steps -= 1
        now = volume(self.body())
        if abs(now / self.volume - 1) > 1e-9:
            self.check("undone, it is as before", False, (now, self.volume))

    def sound(self, shape=None, moved=False):
        """True, or what is wrong with the body. moved: it has walls moved in by OpenCASCADE, which draws
        the lines between them to a ten-thousandth of a mm and writes a finer figure on them: FreeCAD's
        stricter check of a part for booleans finds fault with that, on any shelled smooth part."""
        shape = shape or self.body()
        if self.last is None or not self.last[0].isSame(shape) or self.last[1] != moved:
            self.last = shape, moved, self._sound(shape, moved)
        return self.last[2]

    def _sound(self, shape, moved):
        if len(shape.Solids) != 1 or not shape.isValid() or not shape.Shells[0].isClosed():
            return "%d solids, valid %s" % (len(shape.Solids), shape.isValid())
        try:
            shape.check(not moved)
        except Exception as exc:
            return str(exc)[:200]
        return not self.failed() or self.failed()

    def failed(self):
        return [(o.Name, o.getStatusString()) for o in self.doc.Objects if not o.isValid()]

    def on(self):
        """The flat face, in the connector's words."""
        normal = self.flat.normalAt(*self.flat.Surface.parameter(self.flat.CenterOfMass))
        return {"type": "plane", "normal": [round(x, 6) + 0.0 for x in normal],
                "at": [round(x, 4) for x in self.at], "count": 1}  # fmt: skip


class Stop(Exception):
    """A step was refused; it is said already."""


# ------------------------------------------------------------------------------- one after the other
def walls(it, opening=None):
    thick = WALL.get(it.name, 1.5)
    what = "Shell %g mm%s" % (thick, ", open at its flat face" if opening else ", hollow")
    pick = {"faces": it.on()} if opening else {"body": True}
    it.do(what, "shell", thickness=thick, **pick)
    shape, kept = it.body(), [f for f in it.form.Faces if not opening or not f.isSame(opening)]
    it.check(what + ": sound", it.sound(moved=True) is True, it.sound(moved=True))
    skin, chance, wrong, seen = Part.Compound(kept), random.Random(3), [], 0
    low, high = it.box, 0.03 * thick
    while seen < 40:
        spot = App.Vector(*(chance.uniform(*e) for e in (
            (low.XMin, low.XMax), (low.YMin, low.YMax), (low.ZMin, low.ZMax))))  # fmt: skip
        far = skin.distToShape(Part.Vertex(spot))[0]
        if seen % 2 and far > 2 * thick or abs(far - thick) < high or not it.form.isInside(spot, 1e-6, False):
            continue  # (every other one near the wall)
        seen += 1
        if shape.isInside(spot, 1e-6, False) != (far < thick):
            wrong.append((tuple(round(x, 2) for x in spot), round(far, 3)))
    it.check(what + ": wall and hollow where they should be", not wrong, wrong[:3])


def shell(it):
    walls(it)


def shell_open(it):
    if it.flat is not None:
        walls(it, it.flat)


def hole(it):
    if it.flat is None:
        return
    it.do("Hole", "hole", face=it.on(), at=it.on()["at"], diameter=3, depth=2, drill_point="flat")
    took, want = it.volume - volume(it.body()), math.pi * 1.5**2 * 2
    it.check("Hole in its flat face", it.sound() is True and abs(took / want - 1) < 1e-4, (it.sound(), took, want))


def fillet(it):
    if it.flat is None:
        return
    it.do("Fillet", "fillet", edges={"on_faces": it.on()}, radius=1)
    took, most = it.volume - volume(it.body()), sum(e.Length for e in it.flat.Edges)
    it.check("Fillet round its flat face", it.sound() is True and 0 < took < most, (it.sound(), took, most))


def block(it):
    """A box across the form's skin, up and to one side, as a body of its own: its volume."""
    size, target = round(it.size * 0.35, 2), it.box.Center + App.Vector(0.5, 0.12, 0.45) * it.size
    spots = [(f, u0 + (u1 - u0) * a / 6, v0 + (v1 - v0) * b / 6) for f in it.form.Faces
             for u0, u1, v0, v1 in (f.ParameterRange,) for a in range(1, 6) for b in range(1, 6)]  # fmt: skip
    places = [f.valueAt(u, v) for f, u, v in spots if f.isPartOfDomain(u, v)]
    on = min(places, key=lambda p: (p - target).Length)
    it.do("a box", "primitive", kind="box", plane="XY", x=round(on.x - size / 2, 2), y=round(on.y - size / 2, 2),
          offset=round(on.z - size / 2, 2), length=size, width=size, height=size, operation="new_body",
          name="Block")  # fmt: skip
    it.block = next(o for o in it.doc.findObjects("PartDesign::Body") if o.Label == "Block").Shape.copy()
    return size**3


def combine(it):
    got = {}
    for kind in ("join", "cut", "intersect"):
        whole = block(it)
        it.do("Combine, %s" % kind, "combine", target="Form", tools=["Block"], operation=kind)
        it.check("Combine, %s with a box: sound" % kind, it.sound() is True, it.sound())
        got[kind] = volume(it.body())
        it.back()
    both = got["join"] + got["intersect"] - it.volume - whole, got["cut"] + got["intersect"] - it.volume
    it.check("Combine: what is joined, cut and shared adds up", max(map(abs, both)) < 1e-5 * it.volume, both)


def split(it):
    for plane, low, high in (("XY", it.box.ZMin, it.box.ZMax), ("XZ", it.box.YMin, it.box.YMax),
                             ("YZ", it.box.XMin, it.box.XMax)):  # fmt: skip
        if low > -0.5 or high < 0.5:
            continue
        text = it.do("Section Analysis %s" % plane, "section_analysis", plane={"plane": plane})
        it.steps -= 1  # (a picture, no step)
        found = re.search(r'"cut_area_mm2":\s*([0-9.]+)', text)
        want = _cut_area(it.form, plane)
        it.check("Section Analysis %s" % plane, found and abs(float(found.group(1)) / want - 1) < 1e-3,
                 (text[:200], want))  # fmt: skip
        it.do("Split Body %s" % plane, "split_body", body="Form", tool=plane)
        parts = [o.Shape for o in it.doc.findObjects("PartDesign::Body")]
        bad = [said for said in map(it.sound, parts) if said is not True]
        whole = sum(map(volume, parts))
        it.check("Split Body %s" % plane, len(parts) > 1 and not bad and abs(whole / it.volume - 1) < 1e-6,
                 (len(parts), bad, whole, it.volume))  # fmt: skip
        it.back()


def _cut_area(shape, plane):
    """The area of the cut, from the lines in which it crosses the form's small triangles (each has the inside
    on its left, so holes count by themselves)."""
    out = {"XY": 2, "XZ": 1, "YZ": 0}[plane]
    x, y = (out + 1) % 3, (out + 2) % 3
    points, sides = shape.copy().tessellate(shape.BoundBox.DiagonalLength / 20000)
    corners = np.array([tuple(p) for p in points])[np.array(sides)]
    corners[:, :, out] -= 1e-6  # (never right through a corner)
    total, up = 0.0, corners[:, :, out] > 0
    for i in range(3):  # the corner alone on its side
        j, k = (i + 1) % 3, (i + 2) % 3
        some = (up[:, j] == up[:, k]) & (up[:, i] != up[:, j])
        a, b, c = corners[some, i], corners[some, j], corners[some, k]
        p = a + (b - a) * (a[:, out] / (a[:, out] - b[:, out]))[:, None]
        q = a + (c - a) * (a[:, out] / (a[:, out] - c[:, out]))[:, None]
        total += np.sum(np.where(up[some, i], 1, -1) * (p[:, x] * q[:, y] - p[:, y] * q[:, x])) / 2
    return abs(total)


def files(it):
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "form.step")
    it.do("STEP", "export", format="step", path=path)
    it.steps -= 1
    back = Part.read(path)
    it.check("STEP out: the same solid", it.sound(back) is True and len(back.Faces) == len(it.form.Faces)
             and abs(volume(back) / it.volume - 1) < 1e-9, (it.sound(back), volume(back), it.volume))  # fmt: skip
    it.do("STEP in", "import_file", path=path, name="Back")
    came = [o for o in it.doc.findObjects("PartDesign::Body") if o.Shape.Solids and o.Label.startswith("Back")]
    came = came or [o for o in it.doc.findObjects("PartDesign::Body") if o.Shape.Solids][-1:]
    it.check("STEP in: a body of the same size", came and abs(volume(came[0].Shape) / it.volume - 1) < 1e-9)
    it.back()
    path = os.path.join(folder, "form.3mf")
    it.do("3MF", "export", format="3mf", path=path)
    it.steps -= 1
    import Mesh

    mesh = Mesh.Mesh(path)
    it.check("3MF: a closed mesh of the same size", mesh.isSolid() and not mesh.hasNonManifolds()
             and not mesh.hasSelfIntersections() and abs(mesh.Volume / it.volume - 1) < 0.006,
             (mesh.isSolid(), mesh.hasNonManifolds(), mesh.hasSelfIntersections(), mesh.Volume, it.volume))  # fmt: skip


def mass(it):
    from fission180 import form
    from Fission180Tests.headless import form_solid_measure

    text = it.do("Mass", "physical_properties")
    it.steps -= 1
    found = re.search(r'"volume_mm3":\s*([0-9.]+)', text)
    surface = form_solid_measure.volume_of(form.cage_of(it.step))
    it.check("Mass: the volume inside the form's own surface", found and abs(float(found.group(1)) / surface - 1) < 2e-5,
             (found and found.group(1), surface))  # fmt: skip


def edited(it):
    """The form changed under a hole and a box joined on."""
    from fission180 import form, timeline_ops

    took = 0.0
    if it.flat is not None:
        it.do("Hole", "hole", face=it.on(), at=it.on()["at"], diameter=3, depth=2, drill_point="flat")
        took = math.pi * 1.5**2 * 2
    block(it)
    it.do("Combine", "combine", target="Form", tools=["Block"], operation="join")
    before, cage = volume(it.body()), form.cage_of(it.step)
    away = _far_point(it, cage)
    reach = round(0.04 * it.size, 2)
    way = [0, 0, reach]
    text = it.do("Edit Form under later steps", "edit_form", edits=[
        {"do": "move", "pick": {"points": [away]}, "by": way}])  # fmt: skip
    grown = volume(it.step.Shape) - it.volume
    here = volume(it.body())
    shared = volume(it.step.Shape.common(it.block))
    want = volume(it.step.Shape) - took + it.block.Volume - shared
    it.check("edited under later steps: they are all there still", it.sound() is True and grown != 0
             and abs(here / want - 1) < 1e-5, (it.sound(), here, want, grown))  # fmt: skip
    picked = [float(x) for x in re.search(r"point at \(([^)]+)\)", text).group(1).split(",")]
    through = it.box.Center - App.Vector(*picked)  # (over to the other side and out there)
    through = [round(8.0 * it.size * x / through.Length, 2) for x in through]
    text = it.do("pulled through itself", "edit_form", edits=[
        {"do": "move", "pick": {"points": [picked]}, "by": through}])  # fmt: skip
    note = form.problem(it.step)
    said = [timeline_ops.problem(o)[1] for o in it.doc.Objects if not o.isValid()]
    if it.step.Shape.Solids:
        it.check("pulled right through itself", False, "still a solid")
    else:
        it.check("pulled right through itself: said, no broken solid", "crosses itself" in note
                 and not it.body().Solids and said and all("no solid" in s for s in said), (note, said))  # fmt: skip
    picked = [float(x) for x in re.search(r"point at \(([^)]+)\)", text).group(1).split(",")]
    it.do("put back", "edit_form", edits=[
        {"do": "move", "pick": {"points": [picked]}, "by": [-through[0], -through[1], round(-through[2] - reach, 2)]}])  # fmt: skip
    now = volume(it.body())
    it.check("put back: all as it was", it.sound() is True and abs(now / before - 1) < 1e-6, (it.sound(), now, before))


def _far_point(it, cage):
    """The place of a point of the form away from the box, and not of the flat face, which must stay flat."""
    from fission180 import form_script

    places = form_script.Places(cage).points
    middle = np.array(it.box.Center)
    score = (places - middle) @ np.array([-1.0, -0.3, 0.6])
    if it.flat is not None:
        spots = np.array([tuple(it.flat.Surface.projectPoint(App.Vector(*p))) for p in places])
        score[np.linalg.norm(spots - places, axis=1) < 1e-6] = -np.inf
    return [round(float(x), 4) for x in places[int(np.argmax(score))]]


STEPS = (shell, shell_open, hole, fillet, combine, split, files, mass, edited)


# the two forms of most faces take minutes over all of it: what the unit test leaves out of them
SLOW = {"knob": ("shell_open", "fillet", "combine", "split", "files"), "ball": ("combine", "split", "files")}


def main(names=None, steps=None, quick=False):
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    import time

    for name in FORMS:
        if names and name not in names:
            continue
        try:
            it = After(name)
        except Exception as exc:
            check(name, False, repr(exc)[:600])
            continue
        for step in STEPS:
            if steps and step.__name__ not in steps or quick and step.__name__ in SLOW.get(name, ()):
                continue
            begin = time.perf_counter()
            try:
                step(it)
            except Stop:
                pass
            except Exception as exc:
                import traceback

                traceback.print_exc()
                it.check(step.__name__, False, repr(exc)[:300])
            it.back()
            print("   (%s %s %.1f s)" % (name, step.__name__, time.perf_counter() - begin), flush=True)
        App.closeDocument(it.doc.Name)
    print("form after done %d" % DONE[0], flush=True)
