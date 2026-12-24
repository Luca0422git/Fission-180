# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown sketches whose shapes share edges, touch and lie on each other, in FreeCAD without a window. Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown shapes done <n>".

Every solid is compared with OpenCASCADE's own booleans of the shapes as plain prisms (never with the importer's
own areas): the outlines that once gave a wrong solid, and outlines made by a random generator with a fixed seed."""

import math
import random
import traceback

import FreeCAD as App
import Part

from .partdown_build_check import built, part, solid

V = App.Vector
HIGH = 5
_checks = {"n": 0}


def say(ok, what):
    _checks["n"] += 1
    print("partdown %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def block(points):
    corners = [V(x, y, 0) for x, y in points]
    return Part.Face(Part.makePolygon(corners + corners[:1])).extrude(V(0, 0, HIGH))


def apart(a, b, pick):
    """mm3 that only one of two solids has. OpenCASCADE's cut itself goes wrong where two round pieces only touch:
    then a thousand places say whether both are the same."""
    left = sum(s.Volume for x, y in ((a, b), (b, a)) for s in x.cut(y).Solids)
    if left < 1e-5 or abs(a.Volume - b.Volume) > 1e-5 * b.Volume:
        return left
    box, one, other = b.BoundBox, a.Solids, b.Solids
    for _k in range(1000):
        p = V(pick.uniform(box.XMin, box.XMax), pick.uniform(box.YMin, box.YMax), pick.uniform(0, HIGH))
        near = [any(s.isInside(p, 1e-4, True) for s in solids) for solids in (one, other)]
        if near[0] != near[1]:
            return left
    return 0.0


class Drawn:
    """Shapes on a coarse grid, joined, cut and copied at random: many of their edges lie on each other."""

    def __init__(self, seed):
        self.pick, self.lines, self.solids = random.Random(seed), [], {}

    def shape(self):
        pick, name = self.pick, "s%d" % (len(self.solids) + 1)
        kind = pick.choice(["rect", "rect", "polygon", "polygon", "circle"])
        x, y = pick.randint(-6, 2), pick.randint(-6, 2)
        if kind == "circle":
            d = pick.choice([2, 4, 6, 8])
            text, made = "circle(d: %d, center: [%d, %d])" % (d, x, y), Part.makeCylinder(d / 2.0, HIGH, V(x, y, 0))
        elif kind == "rect":
            w, h = 2 * pick.randint(1, 4), 2 * pick.randint(1, 4)
            text = "rect(%d, %d, center: [%d, %d])" % (w, h, x, y)
            made = Part.makeBox(w, h, HIGH, V(x - w / 2.0, y - h / 2.0, 0))
        else:
            a, b, c, d = (pick.randint(1, 5) for _i in range(4))
            points = pick.choice([[(x, y), (x + a + b, y), (x + a + b, y + c), (x + a, y + c), (x + a, y + c + d), (x, y + c + d)],
                                  [(x, y), (x + a + b, y), (x, y + c + d)]])  # fmt: skip
            text, made = "polygon(%s)" % [list(p) for p in points], block(points)
        self.lines.append("%s = %s" % (name, text))
        self.solids[name] = made
        return name, made

    def tree(self, deep):
        pick = self.pick
        if not deep:
            if self.solids and pick.random() < 0.35:
                name = pick.choice(list(self.solids))
                return name, self.solids[name]
            return self.shape()
        text, one = self.tree(deep - 1)
        how = pick.choice(["+", "+", "-", "&", "mirror", "repeat"])
        if how == "mirror":
            across = pick.choice("xy")
            return "mirror(%s, across: %s)" % (text, across), one.mirror(V(), V(1, 0, 0) if across == "y" else V(0, 1, 0))
        if how == "repeat":
            by = pick.choice([[2, 0], [0, 3], [-1, 2], [3, -3]])
            return "repeat(%s, at: [[0, 0], %s])" % (text, by), one.fuse(one.translated(V(*by, 0)))
        more, other = self.tree(deep - 1)
        return "(%s %s %s)" % (text, how, more), {"+": one.fuse, "-": one.cut, "&": one.common}[how](other)


def compared(what, lines, tree, wanted, pick):
    text = "sketch s on xy { %s\nwhole = %s }\nbody = extrude(s, %d)" % ("\n".join(lines), tree, HIGH)
    doc, made = built({"a.part": part(text)})
    if made.findings:
        say(False, "%s: %s | %s" % (what, made.findings[0]["reason"], text))
    else:
        got, sketch = solid(made), next(o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject")
        left = apart(got, wanted, pick)
        good = left < 1e-5 and got.isValid() and abs(got.Volume - wanted.Volume) < 1e-5 * wanted.Volume
        good = good and sketch.solve() == 0 and sketch.FullyConstrained
        say(good, "%s: %.1e mm3 off, %s%s" % (what, left, "sound" if got.isValid() else "a fault in it",
                                              "" if good else " | " + text))  # fmt: skip
    App.closeDocument(doc.Name)


def shared_edges():
    """Outlines that once gave a wrong solid, each for a reason of its own."""

    def disc(r, x, y):
        return Part.makeCylinder(r, HIGH, V(x, y, 0))

    def box(w, h, x, y):
        return Part.makeBox(w, h, HIGH, V(x - w / 2.0, y - h / 2.0, 0))

    pick, ell = random.Random(1), [[1, -6], [5, -6], [5, 0], [4, 0], [4, -4], [1, -4]]
    three = [disc(4, x, -1) for x in (-3, -4, -5)]
    corner = [[1, -3], [7, -3], [7, 2], [5, 2], [5, 6], [1, 6]]
    touch = [disc(4, -3, -3), block(corner)]
    touch += [s.translated(V(1, -2, 0)) for s in touch]
    for what, lines, tree, wanted in (
        ("a side that ends inside the next area", ["a = rect(8, 6)", "b = rect(4, 9, center: [3.5, 1.5])"],
         "mirror(b - a, across: y) + b",
         box(4, 9, 3.5, 1.5).fuse(box(4, 9, -3.5, 1.5).cut(box(8, 6, 0, 0)))),
        ("an area whose centre lies on its own edge", ["a = polygon(%s)" % ell], "a", block(ell)),
        ("an outline of which only a short end is seen", ["a = circle(d: 8, center: [2, -2])", "b = rect(6, 8, center: [4, -2])"],
         "a + b", disc(4, 2, -2).fuse(box(6, 8, 4, -2))),
        ("a circle twice in one place", ["a = circle(d: 8, center: [-3, -1])"], "repeat(repeat(a, at: [[0, 0], [-1, 0]]), at: [[0, 0], [-1, 0]])",
         three[0].fuse(three[1:])),
        ("an outline that touches itself", ["a = circle(d: 8, center: [-3, -3])", "b = polygon(%s)" % corner],
         "repeat(a + b, at: [[0, 0], [1, -2]])", touch[0].fuse(touch[1:])),
        ("two circles that touch", ["a = circle(d: 8, center: [4, -4])"], "a + mirror(a, across: y)",
         Part.makeCompound([disc(4, 4, -4), disc(4, -4, -4)])),
        ("two of three circles that touch", ["a = circle(d: 2, center: [1, -2])"],
         "a + mirror(a, across: y) + repeat(a, at: [[0, -3], [1, -3]])",
         Part.makeCompound([disc(1, 1, -2), disc(1, -1, -2), disc(1, 1, -5).fuse(disc(1, 2, -5))])),
    ):  # fmt: skip
        compared(what, lines, tree, wanted, pick)


def at_random(count=60):
    for seed in range(count):
        drawn = Drawn(seed)
        tree, wanted = drawn.tree(drawn.pick.choice([1, 2, 2, 3]))
        if not wanted.isNull() and wanted.Solids and wanted.Volume > 2.0:
            compared("outline %d" % seed, drawn.lines, tree, wanted, drawn.pick)


WAVE = """h = path([0, 0], spline([[12, -1.5], [28, 0.5], [40, 3]]), line([40, 6]), spline([[27, 3.5], [13, 2], [0, 2.5]]))
bar = h + mirror(h, across: y)"""


def gaps():
    """A part cut out of another one with a gap: its outline is that much larger, its corners sharp. FreeCAD cannot move
    many curved walls, so the part is made again with a larger outline; the sketch for it has to have its area."""
    from fission180.partdown import shapes

    bar = part("sketch s on xy {\n%s\n}\nbody = extrude(s, 5)" % WAVE)
    for gap in (0.1, 0.6):
        doc, made = built({"bar.part": bar, "box.part": part(
            "sketch s on xy {\na = rect(120, 60)\n}\nblock = extrude(s, 40, both: true)\n"
            'room = cut(import: "bar.part", gap: %g)' % gap)}, "box.part")  # fmt: skip
        stops = [f["reason"] for f in made.findings if f["level"] != "note"]
        grown = _mitred(_in_order(shapes.area_of(_first_step(bar)).region.edge()), gap) * (5.0 + 2.0 * gap)
        room = 120.0 * 60.0 * 40.0 - (solid(made).Volume if not stops else 0.0)
        say(not stops and solid(made).isValid() and abs(room - grown) < 2e-4 * grown,
            "a bar of two mirrored halves cut out %g mm larger: %.3f mm3 for %.3f %s" % (gap, room, grown, stops))  # fmt: skip
        App.closeDocument(doc.Name)
    for what, points, by, size in (
        ("a notch narrower than two gaps", [[0, 0], [20, 0], [20, 10], [11, 10], [11, 3], [9.5, 3], [9.5, 10], [0, 10]], 1, 264.0),
        ("a corner that opens inward", [[0, 0], [20, 0], [20, 4], [4, 4], [4, 18], [0, 18]], -1, 64.0),
    ):
        step = _first_step(part("sketch s on xy {\na = polygon(%s)\n}\nbody = extrude(s, 5)" % points))
        step = dict(step, shapes=step["shapes"] + [{"id": "big", "kind": "offset", "of": "a", "by": by, "sharp": True}], area="big")
        found = _drawn_area(step)
        say(abs(found - size) < 1e-6 and abs(shapes.area(step) - size) < 1e-3, "%s: %.6f mm2 for %g" % (what, found, size))


def _first_step(text):
    from fission180.partdown import plan

    return plan.make({"files": {"a.part": text}, "main": "a.part", "left_out": []})["parts"][0]["steps"][0]


def _mitred(chords, by):
    """The area of a polygon whose sides are all moved outward and go on until they meet: what it had, a strip along
    each side, and at each corner by * by * tan(half of what it turns)."""
    size = by * sum(math.dist(c[:2], c[2:]) for c in chords)
    size += 0.5 * sum(ax * by_ - bx * ay for ax, ay, bx, by_ in chords)
    for (ax, ay, bx, by_), (cx, cy, dx, dy) in zip(chords, chords[1:] + chords[:1]):
        ux, uy, vx, vy = bx - ax, by_ - ay, dx - cx, dy - cy
        size += by * by * math.tan(0.5 * math.atan2(ux * vy - uy * vx, ux * vx + uy * vy))
    return size


def _in_order(chords):
    after, out = {tuple(round(v, 6) + 0.0 for v in c[:2]): c for c in chords}, [chords[0]]
    while len(out) < len(chords):
        out.append(after[tuple(round(v, 6) + 0.0 for v in out[-1][2:])])
    return out


def _drawn_area(step):
    """The areas a sketch of this step has where the text means them, in mm2."""
    from fission180.partdown import sketches

    doc = App.newDocument("areas")
    sketch = doc.addObject("Sketcher::SketchObject", "S")
    sketches.draw(sketch, step, lambda num, unit="mm": None)
    sketch.MakeInternals = True
    doc.recompute()
    found = sum(sketch.InternalShape.getElement(n[len("Internal"):]).Area for n, _p in sketches.regions(sketch, step))
    App.closeDocument(doc.Name)
    return found


def main():
    for check in (shared_edges, gaps, at_random):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc()[-1500:].replace("\n", " / ")))
        for doc in list(App.listDocuments().values()):
            App.closeDocument(doc.Name)
    print("partdown shapes done %d" % _checks["n"], flush=True)
