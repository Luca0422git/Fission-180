# SPDX-License-Identifier: LGPL-2.1-or-later
"""Steps of Fission 180 that went by the number of a pick FreeCAD had lost ("?Face9": some_picks.BY_NUMBER) until
0.1.0-beta.7.1 (real FreeCAD, no window; run by Fission180Tests/unit/test_picks_renumbered_freecad.py). Prints
"by number check BAD <what>" for every failed check and "by number check done <n>" at the end.

The sketch under them is drawn anew, new lines first, so that FreeCAD finds nothing by itself:
  * as large as before, but for a little: the number is right. A design saved like that stays as it was;
  * from another corner, or as another outline: the number is another face, edge or corner. The step finds its own again
    or says that it is gone; it never goes on, green, with the other one. (But where that one is made and lies the same
    way, in a design saved like that: nothing tells it from the right one, and it stays as it was.)
"""

import math
import os
import tempfile

import FreeCAD as App
import Part

_count = [0]
V = App.Vector


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\nby number check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def loop(points):
    points = [V(x, y, 0) for x, y in points]
    return [Part.LineSegment(a, b) for a, b in zip(points, points[1:] + points[:1])]


def rounded(x0, y0, x1, y1, r):
    def line(a, b, c, d):
        return Part.LineSegment(V(a, b, 0), V(c, d, 0))

    def arc(x, y, start):
        return Part.ArcOfCircle(Part.Circle(V(x, y, 0), V(0, 0, 1), r), start * math.pi, (start + 0.5) * math.pi)

    return [
        line(x0 + r, y0, x1 - r, y0), arc(x1 - r, y0 + r, 1.5), line(x1, y0 + r, x1, y1 - r), arc(x1 - r, y1 - r, 0),
        line(x1 - r, y1, x0 + r, y1), arc(x0 + r, y1 - r, 0.5), line(x0, y1 - r, x0, y0 + r), arc(x0 + r, y0 + r, 1),
    ]  # fmt: skip


def turned(lines, how):
    return lines[len(lines) // 2 :] + lines[: len(lines) // 2] if how == "turned" else lines


class Plate:
    """A plate: a scale about its front left corner, or a shell or a draft of its front in a second body."""

    kinds = ("scale", "shell in a second body", "draft in a second body")
    at = (0, 0, 40, 30)

    def __init__(self, doc, kind):
        self.doc, self.kind, self.at = doc, kind, type(self).at
        self.body = doc.addObject("PartDesign::Body", "Body")
        sketch = self.body.newObject("Sketcher::SketchObject", "Lines")
        sketch.Geometry = self.lines("")
        pad = self.body.newObject("PartDesign::Pad", "Plate")
        pad.Profile, pad.Length = sketch, 20
        doc.recompute()
        self.names = [self.make(pad).Name, self.source(pad).Name]

    def source(self, pad):
        return pad

    step = property(lambda self: self.doc.getObject(self.names[0]))
    base = property(lambda self: self.doc.getObject(self.names[1]))

    def lines(self, how):
        a, b, c, d = self.at
        if how == "another":
            return loop([(c, b + 6), (c, d), (a, d), (a, b), (a + 10, b), (a + 10, b + 6)])
        return turned(loop([(a, b), (c, b), (c, d), (a, d)]), how)

    def make(self, pad):
        from fission180 import drafting, modify_bodies, scale, shelling

        if self.kind == "scale":
            corner = self.vertexes(pad.Shape, V(0, 0, 20))[0]
            return scale.make(self.body, pad, (pad, corner), {"uniform": True, "factor": 1.5})
        first = self.doc.addObject("PartDesign::Body", "First")
        sketch = first.newObject("Sketcher::SketchObject", "FirstLines")
        sketch.Geometry = loop([(100, 0), (140, 0), (140, 30), (100, 30)])
        lead = first.newObject("PartDesign::Pad", "FirstPlate")
        lead.Profile, lead.Length = sketch, 20
        self.doc.recompute()
        front = self.front(lead.Shape, 0)
        if self.kind.startswith("shell"):
            step = shelling.make(first, lead, front, {"inside": 1.0, "outside": 0.0, "direction": "inside"})
            kind = modify_bodies.ShellFollower
        else:
            plane = next(o for o in first.Origin.OriginFeatures if o.Role == "XY_Plane")
            options = dict(drafting.default_options(), angle=3.0)
            step, kind = drafting.make(first, lead, (plane, ""), front, options, own=True), modify_bodies.DraftFollower
        return modify_bodies.sync(step, [(self.body, self.front(pad.Shape, 0))], kind, "Second")[0]

    @staticmethod
    def vertexes(shape, point):
        return ["Vertex%d" % i for i, v in enumerate(shape.Vertexes, 1) if (v.Point - point).Length < 1e-6]

    @staticmethod
    def front(shape, y):
        return [
            "Face%d" % i for i, f in enumerate(shape.Faces, 1) if abs(f.BoundBox.YMin - y) + f.BoundBox.YLength < 1e-6
        ]

    @staticmethod
    def edges(shape, *points):
        there = [e.CenterOfMass for e in shape.Edges]
        return ["Edge%d" % i for i, c in enumerate(there, 1) if any((c - p).Length < 1e-6 for p in points)]

    def picks(self):
        """{link of the step: names it may have}"""
        shape = self.base.Shape
        if self.kind == "scale":
            return {"Point": self.vertexes(shape, V(self.at[0], self.at[1], shape.BoundBox.ZMax))}
        return {"Faces": self.front(shape, self.at[1])}

    def draw(self, how):
        a, b, c, d = type(self).at
        self.at = (a - 1, b - 1, c + 1.5, d + 2)
        sketch = self.doc.Lines
        count = sketch.GeometryCount
        sketch.addGeometry(self.lines(how), False)
        sketch.delGeometries(list(range(count)))


class Tube(Plate):
    """A closed tube of sheet metal, ripped open: its front wall, the line where that runs into a bend, or across it."""

    kinds = ("rip of a face", "rip along an edge", "rip between points")

    def lines(self, how):
        a, b, c, d = self.at
        if how == "another":  # (its corners are bent wider: no edge has the number of the same one)
            return turned(rounded(a, b, c, d, 5), "turned") + rounded(a + 1, b + 1, c - 1, d - 1, 4)
        return turned(rounded(a, b, c, d, 3), how) + turned(rounded(a + 1, b + 1, c - 1, d - 1, 2), how)

    def make(self, pad):
        from fission180 import rip, sm_convert, timeline_ops

        self.sheet = sm_convert.make(self.body, pad, self.front(pad.Shape, 0)[0])
        timeline_ops.recompute(self.doc)
        self.bend = 3
        spec = {"type": {"face": "face", "edge": "edge", "points": "points"}[self.kind.split()[-1]], "gap": 0.5}
        for link, names in self.picks_on(self.sheet.Shape).items():
            spec[link.lower()] = names[0]
        if spec["type"] == "points":
            spec.update(offset1=15, offset2=15)
        return rip.make(self.body, self.sheet, spec)

    def source(self, pad):
        return self.sheet

    def draw(self, how):
        Plate.draw(self, how)
        self.bend = 5 if how == "another" else 3

    def picks(self):
        return self.picks_on(self.base.Shape)

    def picks_on(self, shape):
        a, b, c, _d = self.at
        high = shape.BoundBox.ZMax
        if self.kind.endswith("face"):
            return {"Face": self.front(shape, b)}
        if self.kind.endswith("edge"):
            return {"Edge": self.edges(shape, V(c - self.bend, b, high / 2))}
        middle = (a + c) / 2
        return {"Point1": self.edges(shape, V(middle, b, 0)), "Point2": self.edges(shape, V(middle, b, high))}


class Bent(Plate):
    """A U of sheet metal with one of its two bends laid flat."""

    kinds = ("unfold",)
    at = (0, 0, 60, 40)

    def lines(self, how):
        x, y, right, top = self.at
        wide, left = right - x, top - y - (0 if how != "another" else 12)

        def line(a, b, c, d):
            return Part.LineSegment(V(x + a, y + b, 0), V(x + c, y + d, 0))

        def arc(cx, r, start):
            circle = Part.Circle(V(x + cx, y + 5, 0), V(0, 0, 1), r)
            return Part.ArcOfCircle(circle, start * math.pi, (start + 0.5) * math.pi)

        out = [
            line(5, 0, wide - 5, 0), arc(wide - 5, 5, 1.5), line(wide, 5, wide, 30), line(wide, 30, wide - 2, 30),
            line(wide - 2, 30, wide - 2, 5), arc(wide - 5, 3, 1.5), line(wide - 5, 2, 5, 2), arc(5, 3, 1),
            line(2, 5, 2, left), line(2, left, 0, left), line(0, left, 0, 5), arc(5, 5, 1),
        ]  # fmt: skip
        return turned(out, "turned" if how == "another" else how)

    def make(self, pad):
        from fission180 import sheetmetal_flat, sm_convert, timeline_ops

        self.sheet = sm_convert.make(self.body, pad, self.front(pad.Shape, 0)[0])
        timeline_ops.recompute(self.doc)
        picks = self.picks_on(self.sheet.Shape)
        return sheetmetal_flat.make_unfold(self.body, self.sheet, picks["Stationary"][0], picks["Bends"][:1])

    source = Tube.source

    def picks(self):
        return self.picks_on(self.base.Shape)

    def picks_on(self, shape):
        middle = (self.at[0] + self.at[2]) / 2
        bends = [
            "Face%d" % i for i, f in enumerate(shape.Faces, 1)
            if isinstance(f.Surface, Part.Cylinder) and f.CenterOfMass.x > middle
        ]  # fmt: skip
        return {"Stationary": self.front(shape, self.at[1]), "Bends": bends}


class Box(Plate):
    """A box without a floor and a lid: a lip on the inner edges of its rim, or on the one in front."""

    kinds = ("lip", "lip on one edge")
    at = (0, 0, 60, 40)

    def lines(self, how):
        a, b, c, d = self.at
        inner = loop([(a + 3, b + 3), (c - 3, b + 3), (c - 3, d - 3), (a + 3, d - 3)])
        if how == "another":
            outer = loop([(a, b), (c, b), (c, b + 20), (c + 5, b + 20), (c + 5, d), (a, d)])
            return turned(outer, "turned") + turned(inner, "turned")
        return turned(loop([(a, b), (c, b), (c, d), (a, d)]), how) + turned(inner, how)

    def make(self, pad):
        from fission180 import plastic_lip

        sizes = dict(lip_width=1, lip_height=1, clearance=0.1, clearance_height=0.1, inner_draft=0, outer_draft=0)
        return plastic_lip.make(pad, self.rim(pad.Shape), dict(sizes, type="lip"))

    def rim(self, shape):
        a, b, c, d = self.at
        x, y, z = (a + c) / 2, (b + d) / 2, shape.BoundBox.ZMax
        front = V(x, b + 3, z)
        if self.kind == "lip on one edge":
            return self.edges(shape, front)
        return self.edges(shape, front, V(x, d - 3, z), V(a + 3, y, z), V(c - 3, y, z))

    def picks(self):
        return {"Edges": self.rim(self.base.Shape)}


def _names(step, link):
    from fission180 import curves

    return [sub for _linked, subs in curves._items(getattr(step, link)) for sub in subs]


def drawn_anew(shape, kind, how, saved):
    """`saved`: nothing looks for the lost picks (as in a design of before), which is saved, opened and changed."""
    from fission180 import picks, timeline_ops

    what = "%s, drawn anew %s%s" % (kind, how, ", saved" if saved else "")
    doc = App.newDocument("Anew")
    doc.UndoMode = 1
    try:
        it = shape(doc, kind)
        timeline_ops.recompute(doc)
        timeline_ops.remember_references(doc)
        _print(it.step.isValid() and right(it), "%s: built" % what, said(it))
        doc.openTransaction("Edit")
        if saved:
            with picks.paused():
                it.draw(how)
                App.Document.recompute(doc)
        else:
            it.draw(how)
            timeline_ops.recompute(doc)
        doc.commitTransaction()
        if saved:
            lost = any(name.startswith("?") for link in it.picks() for name in _names(it.step, link))
            _print(lost and (it.step.isValid() or how != "larger"), "%s: by its number" % what, said(it))
            volume = it.body.Shape.Volume
            path = os.path.join(tempfile.mkdtemp(), "Anew.FCStd")
            doc.saveAs(path)
            App.closeDocument(doc.Name)
            it.doc = doc = App.openDocument(path)
            it.body = doc.Body
            timeline_ops.settle(doc)
            doc.openTransaction("Edit")
            doc.Plate.Length = 25
            timeline_ops.recompute(doc)
            doc.commitTransaction()
        timeline_ops.settle(doc)
        if how == "larger":
            _print(it.step.isValid() and right(it), "%s: still that one" % what, said(it))
            if saved and kind.split()[0] not in ("unfold", "lip", "scale"):  # (longer: there is more of it)
                _print(it.body.Shape.Volume > volume, "%s: the part follows" % what, (it.body.Shape.Volume, volume))
        else:
            told = "Invalid" in it.step.State and len(it.step.getStatusString()) > 20
            _print(right(it) if it.step.isValid() else told, "%s: its own or none" % what, said(it))
    finally:
        App.closeDocument(doc.Name)


def right(it):
    """Every pick of the step is one it may have."""
    return all(name in may for link, may in it.picks().items() for name in _names(it.step, link)) and all(
        _names(it.step, link) for link in it.picks()
    )


def said(it):
    return {link: (_names(it.step, link), may) for link, may in it.picks().items()}, it.step.getStatusString()


def main():
    from fission180 import picks, timeline_ops

    picks.install()
    timeline_ops.install_guard()
    for shape in (Plate, Tube, Bent, Box):
        for kind in shape.kinds:
            for how in ("larger", "turned", "another"):
                for saved in (False, True):
                    try:
                        drawn_anew(shape, kind, how, saved)
                    except Exception as exc:
                        _print(False, "%s, drawn anew %s, %s: ran" % (kind, how, saved), repr(exc))
    print("\nby number check done %d" % _count[0], flush=True)
