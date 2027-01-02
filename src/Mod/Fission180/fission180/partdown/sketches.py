# SPDX-License-Identifier: LGPL-2.1-or-later
"""A planned Partdown sketch drawn as a Fission sketch: fully defined, and as a person would leave it (no Qt).

Every shape is drawn once and stays a shape: a rectangle has a width, a height and a middle, a circle its
diameter, a path its corners. What the text calculates with is a dimension with that formula; the other
places are fixed (Fix) instead of dimensioned, so a traced outline has no hundred numbers on it. A mirrored
shape is tied to its original by symmetry, a repeated one by its distance, so the original moves them all. The
points of a spline are fit points that can be dragged (sketch_fit_points).

What is no outline of the area the text asks for (the line where two halves meet, a shape that only an
offset is made from) is drawn as construction. The area itself is told by the step that uses it: regions()
gives the profiles that `+`, `-` and `&` leave, which is what a person clicks.

FreeCAD's solver solves the whole sketch each time something is added, so all of it is added at once."""

import math

import FreeCAD as App
import Part
import Sketcher

from .. import merge_faces
from . import crossings, shapes, sized
from .numbers_of import NEAR, add, any_of, minus, said, times, val
from .numbers_of import flat as _flat
from .numbers_of import same as _same
from ..i18n import tr

BESIDE = 2e-4  # mm: how far beside a curve its two sides are looked at
LOOKS = (0.443, 0.187, 0.831)  # where that is done, of a stretch between two places where other curves meet it
FIT = 2e-4  # mm: how near a spline runs to the exact offset of a spline
X_AXIS, Y_AXIS, ORIGIN = ("axis", -1), ("axis", -2), ("origin", 0)


WORKED_OUT = ("stroke", "gear", "text", "import", "outline")  # shapes whose outline is worked out: outlines.py draws them


class SketchError(ValueError):
    """The sketch cannot be drawn as it stands; the message says why."""


# ---- what is to be drawn


class Loop:
    """One closed outline: corners with their numbers and the curves between them, a circle, or a closed
    spline. `sizes`: the numbers of a shape that has its own (a rectangle, a slot). `tie`: (another Loop, "mirror",
    across, at) or (another Loop, "moved", dx, dy)."""

    def __init__(self, kind, name, corners=(), curves=(), **more):
        self.kind, self.name = kind, name
        self.corners, self.curves = list(corners), list(curves)
        self.center = more.get("center")
        self.d = more.get("d")
        self.points = more.get("points")
        self.sizes = more.get("sizes")
        self.like, self.tie = None, None
        self.source = kind  # what it is in the text: "rect", "path" ...
        self.drawn = None  # what the Drawing made of it


def _name(text):
    return "".join(c if c.isalnum() or c == "_" else "_" for c in str(text))


def _loops_of(shape):
    """The Loops of one drawn shape."""
    if shape["kind"] in WORKED_OUT:
        from . import outlines  # (it needs this file)

        return outlines.loops(shape, _name(shape["id"]))
    return [_of_shape(shape)]


def _of_shape(shape):
    """The Loop of a drawn shape with one outline."""
    kind, name = shape["kind"], _name(shape["id"])
    zero = [0.0, 0.0]
    if kind == "circle":
        d = times(shape["r"], 2.0) if "r" in shape else shape["d"]
        return Loop("round", name, center=shape.get("center") or zero, d=d)
    if kind == "spline":
        return Loop("ring", name, points=[list(p) for p in shape["points"]])
    if kind == "path":
        corners, curves = [], []
        for piece in shape["pieces"]:
            if piece["kind"] == "spline":
                corners.append(piece["points"][0])
                curves.append({"kind": "spline", "inner": piece["points"][1:-1], "smooth": piece.get("smooth")})
                continue
            corners.append(piece["from"])
            if piece["kind"] == "line":
                curves.append({"kind": "line"})
            else:
                curves.append({"kind": "arc", "center": _flat(piece["center"]), "ccw": bool(piece["ccw"]),
                               "radius": piece.get("radius"), "by": _held_by(piece)})  # fmt: skip
        return Loop("chain", name, corners, curves)
    if kind == "polygon" and not any_of(shape.get("corner")):
        return Loop("chain", name, shape["points"], [{"kind": "line"} for _ in shape["points"]])
    sizes = dict(shape)
    if kind in ("rect", "ngon", "ellipse"):
        sizes["center"] = shape.get("center") or zero
    if kind == "ellipse" and sized.keeps(shape):
        return Loop("oval", name, sizes=sizes, center=sizes["center"])
    loop = _of_pieces(name, shapes.chain(shape))
    sides = {"rect": 4, "slot": 2}.get(kind) or len(shape.get("points") or loop.curves)
    if sized.keeps(shape) and sum(c["kind"] == "line" for c in loop.curves) == sides:
        loop.sizes = sizes
    elif sized.any_said(shape):
        loop = _fixed(loop, name)
    return loop


def _held_by(piece):
    """What the text gives an arc by, besides its two ends: ("through", point) or ("center", point) where a formula
    is in it or in the ends. (With a radius the ends move and the radius stays.)"""
    given = piece.get("given")
    if given in ("through", "center") and sized.any_said([piece["from"], piece["to"], piece[given]]):
        return given, piece[given]
    return None


def _fixed(loop, name, put=None):
    """The same outline as curves that are fixed where they are drawn: for what FreeCAD's solver cannot keep. follow.py
    works them out again when a parameter changes."""
    curves = [_curve_put(c, put) if put else c for c in _geometry(loop)]
    corners = [_flat(put(p) if put else p) for p in loop.corners]
    was = [c.get("was", c["kind"]) for c in loop.curves] or [loop.kind]
    out = Loop("fixed", name, corners, [{"kind": "given", "curve": c, "was": w} for c, w in zip(curves, was)])
    out.source = loop.source
    return out


def _driven(loop):
    """Does a formula move or change this outline?"""
    parts = [loop.corners, loop.center, loop.d, loop.points, loop.sizes]
    parts += [curve.get(key) for curve in loop.curves for key in ("inner", "radius", "by")]
    return any(sized.any_said(part) for part in parts)


def _of_pieces(name, pieces):
    """A Loop of the plain geometry shapes.py works out (its numbers have no formulas any more)."""
    corners, curves = [], []
    for piece in pieces:
        told = piece if isinstance(piece, dict) else piece.said()
        if told["kind"] == "cubic":
            corners.append(list(told["points"][0]))
            curves.append({"kind": "given", "curve": _bezier(told["points"])})
            continue
        corners.append(list(told["from"]))
        if told["kind"] == "line":
            curves.append({"kind": "line"})
        else:
            curves.append({"kind": "arc", "center": tuple(told["center"]), "ccw": bool(told["ccw"]), "radius": None})
    return Loop("chain", name, corners, curves)


def _geometry_of(piece):
    """[the Part curve] of a Line or an Arc of shapes.py."""
    loop = _of_pieces("", [piece])
    return _geometry(Loop("chain", "", [piece.a, piece.b], loop.curves + [{"kind": "line"}]))[:1]


def _bezier(points):
    curve = Part.BezierCurve()
    curve.setPoles([App.Vector(x, y, 0) for x, y in points])
    return curve.toBSpline()


def _mirrored(loop, name, across, at):
    k = 0 if across == "y" else 1

    def put(point):
        out = list(point)
        out[k] = add(times(at, 2.0), minus(point[k])) if val(at) or said(at) else minus(point[k])
        return out

    out = _moved_loop(loop, name, put, turned_over=True)
    out.tie = (loop, "mirror", across, at)
    return out


def _own_image(loop, across, at):
    """Is it its own mirror image, whatever the parameters become (a rectangle or a circle in the middle)? Drawn twice,
    its lines would lie on each other and FreeCAD would make areas of them that are no good."""
    center = loop.center if loop.kind == "round" else None
    if loop.source in ("rect", "ellipse") and loop.sizes and not any_of(loop.sizes.get("turn")):
        center = loop.sizes["center"]
    if center is None:
        return False
    return not any(val(n) or said(n) for n in (center[0 if across == "y" else 1], at))


def _shifted(loop, name, by):
    return _moved_loop(loop, name, lambda p: [add(p[0], by[0]), add(p[1], by[1])])


def _moved_loop(loop, name, put, turned_over=False):
    if loop.kind == "oval":
        if turned_over:
            return _fixed(loop, name, put)
        center = put(loop.center)
        out = Loop("oval", name, center=center, sizes=dict(loop.sizes, center=center))
        out.source = loop.source
        return out
    curves = []
    for curve in loop.curves:
        curve = dict(curve)
        if "center" in curve:
            curve["center"] = _flat(put(curve["center"]))
        if curve["kind"] == "arc" and turned_over:
            curve["ccw"] = not curve["ccw"]
        if "inner" in curve:
            curve["inner"] = [put(p) for p in curve["inner"]]
        if curve.get("by"):
            curve["by"] = curve["by"][0], put(curve["by"][1])
        if "curve" in curve:
            curve["curve"] = _curve_put(curve["curve"], put)
        curves.append(curve)
    out = Loop(loop.kind, name, [put(p) for p in loop.corners], curves, d=loop.d)
    out.source = loop.source
    if loop.center is not None:
        out.center = put(loop.center)
    if loop.points is not None:
        out.points = [put(p) for p in loop.points]
    if loop.sizes is not None and not turned_over:
        out.sizes = dict(loop.sizes)
        for key in ("center", "from", "to"):
            if key in out.sizes:
                out.sizes[key] = put(out.sizes[key])
        if "points" in out.sizes:
            out.sizes["points"] = [put(p) for p in out.sizes["points"]]
    return out


def _arc(p, middle, q):
    """The arc from p over middle to q (its own direction counter-clockwise, as a sketch keeps arcs)."""
    turn = (middle - p).cross(q - p).z
    centre = Part.Arc(p, middle, q).toShape().Curve.Center
    if turn < 0:
        p, q = q, p
    a, b = (math.atan2(v.y - centre.y, v.x - centre.x) for v in (p, q))
    circle = Part.Circle(App.Vector(centre.x, centre.y, 0), App.Vector(0, 0, 1), (p - centre).Length)
    return Part.ArcOfCircle(circle, a, b if b > a else b + 2.0 * math.pi)


def _curve_put(curve, put):
    def at(v):
        return App.Vector(*_flat(put((v.x, v.y))), 0)

    if isinstance(curve, Part.LineSegment):
        return Part.LineSegment(at(curve.StartPoint), at(curve.EndPoint))
    if isinstance(curve, Part.ArcOfCircle):
        middle = curve.value((curve.FirstParameter + curve.LastParameter) / 2.0)
        return _arc(at(curve.StartPoint), at(middle), at(curve.EndPoint))
    if isinstance(curve, Part.Circle):
        return Part.Circle(at(curve.Center), App.Vector(0, 0, 1), curve.Radius)
    if isinstance(curve, Part.Ellipse):
        middle, long, short = curve.Center, curve.XAxis * curve.MajorRadius, curve.YAxis * curve.MinorRadius
        c, a, b = at(middle), at(middle + long), at(middle + short)
        if (a - c).cross(b - c).z < 0:
            b = c * 2.0 - b
        return Part.Ellipse(a, b, c)
    curve = curve.copy()
    for i, pole in enumerate(curve.getPoles(), start=1):
        curve.setPole(i, App.Vector(*_flat(put((pole.x, pole.y))), 0))
    return curve


class Plan:
    """The Loops of a planned sketch, each shape once: `loops` in the order of the text."""

    def __init__(self, step):
        self.step = step
        self.shapes = {s["id"]: s for s in step["shapes"]}
        self.names = step.get("names") or {}
        self.made, self.loops = {}, []
        self.grown = {}  # an offset shape -> its area as OpenCASCADE made it (its curves in the sketch meet to 1e-5 mm)
        self.of(step["area"])

    def of(self, tree):
        if isinstance(tree, dict):
            ((_sign, parts),) = tree.items()
            return [loop for part in parts for loop in self.of(part)]
        if tree in self.names:
            return self.of(self.names[tree])
        if tree not in self.made:
            shape = self.shapes[tree]
            made = self._derived(shape) if "of" in shape else _loops_of(shape)
            if "of" not in shape:
                for loop in made:
                    loop.source = shape["kind"]
            self.made[tree] = made
            self.loops += [loop for loop in made if loop not in self.loops]
        return self.made[tree]

    def _derived(self, shape):
        kind, name = shape["kind"], _name(shape["id"])

        def called(k, many):
            return name if many == 1 else "%s_%d" % (name, k + 1)

        if kind in ("offset", "round"):
            return self._offset(shape, name)
        inner = self.of(shape["of"]) if kind == "mirror" else self._unplaced(shape["of"])
        if kind == "mirror":
            across, at = shape["across"], shape.get("at") or 0.0
            return [loop if _own_image(loop, across, at) else _mirrored(loop, called(i, len(inner)), across, at)
                    for i, loop in enumerate(inner)]  # fmt: skip
        if kind in ("move", "repeat"):
            places = [shape["by"]] if kind == "move" else shape["at"]
            out, counted = [], sized.any_said((shape.get("layout") or {}).get("count"))
            for k, place in enumerate(places):
                for i, loop in enumerate(inner):
                    put = _shifted(loop, called(k * len(inner) + i, len(places) * len(inner)), place)
                    if k and (counted or loop.kind == "oval"):  # (how many there are can change)
                        put = _fixed(put, put.name)
                    elif k:
                        put.like = out[i]
                        by = [add(place[c], minus(places[0][c])) for c in (0, 1)]
                        put.tie = (out[i], "moved", by[0], by[1])
                    out.append(put)
            return out
        moves = shapes.places(shape)
        if moves is None:
            raise SketchError(tr("{shape}() of a shape is not converted yet.", shape=kind))
        out, counted = [], sized.any_said(shape.get("count"))
        for k, (a, b, c, d, e, f) in enumerate(moves):
            for i, loop in enumerate(inner):
                name_ = called(k * len(inner) + i, len(moves) * len(inner))
                if kind == "spin" and not k:
                    out.append(_shifted(loop, name_, [0.0, 0.0]))
                    continue
                put = lambda p, m=(a, b, c, d, e, f): [  # noqa: E731
                    m[0] * val(p[0]) + m[1] * val(p[1]) + m[4], m[2] * val(p[0]) + m[3] * val(p[1]) + m[5]]  # fmt: skip
                out.append(self._turned(loop, name_, put, shape["angle"] if kind == "turn" else None,
                                        counted or sized.any_said(shape.get("step"))))  # fmt: skip
        return out

    def _turned(self, loop, name, put, angle, counted):
        """A shape turned round the origin, by an angle of the text or as one of several copies. Its numbers stay
        dimensions where they can; where a formula would be lost, its curves are fixed and follow.py moves them."""
        if loop.kind == "round" and not sized.any_said([loop.center, angle]) and not counted:
            return _moved_loop(loop, name, put)
        if loop.sizes and angle is not None:
            sizes = sized.turned(loop.sizes, put, angle)
            if sizes is not None:
                out = Loop("oval", name) if loop.kind == "oval" else _moved_loop(loop, name, put)
                out.source, out.sizes, out.center = loop.source, sizes, sizes.get("center")
                return out
        if loop.kind in ("fixed", "oval") or counted or sized.any_said(angle) or _driven(loop):
            return _fixed(loop, name, put)
        out = _moved_loop(loop, name, put)
        out.sizes = None
        return out

    def _unplaced(self, tree):
        """The Loops of what is repeated or moved: they stand only where they are put, not where they
        were drawn, so they are not among the sketch's own."""
        aside, self.loops = self.loops, []
        try:
            return self.of(tree)
        finally:
            self.loops = aside

    def _offset(self, shape, name):
        face = self.face(shape["of"])
        by = val(shape["by"])
        steps = (by,) if shape["kind"] == "offset" else shapes.rounding(by)
        for step in steps:
            face = _grown(face, step, shape.get("sharp"))
        self.grown[shape["id"]] = face
        wires = [w for f in face.Faces for w in f.Wires]
        if not wires:
            raise SketchError(tr("offset() by {distance} mm leaves nothing of the shape.", distance="%g" % (by),))
        out = []
        for i, wire in enumerate(wires):
            curves = [{"kind": "given", "curve": curve} for curve in _curves_of(wire)]
            corners = [(c["curve"].StartPoint.x, c["curve"].StartPoint.y) for c in curves]
            loop = Loop("fixed", name if len(wires) == 1 else "%s_%d" % (name, i + 1), corners, curves)
            loop.tie = (list(self.of(shape["of"])), "offset", shape["by"], shape["of"])
            out.append(loop)
        return out

    def face(self, tree):
        """The area of a tree as flat faces (OpenCASCADE's own `+`, `-` and `&`)."""
        if isinstance(tree, dict):
            ((sign, parts),) = tree.items()
            made = [self.face(p) for p in parts]
            if sign == "+":
                shape = made[0].multiFuse(made[1:]) if len(made) > 1 else made[0]
            elif sign == "-":
                shape = made[0].cut(made[1:])
            else:
                shape = made[0]
                for other in made[1:]:
                    shape = shape.common(other)
            return Part.makeCompound(merge_faces.splitter(shape).Faces)
        if tree in self.names:
            return self.face(self.names[tree])
        shape = self.shapes[tree]
        if shape["kind"] == "mirror":
            normal = App.Vector(1, 0, 0) if shape["across"] == "y" else App.Vector(0, 1, 0)
            return self.face(shape["of"]).mirror(normal * val(shape.get("at") or 0.0), normal)
        loops = self.of(tree)
        if tree in self.grown:
            return self.grown[tree]
        faces = [Part.Face(Part.Wire([c.toShape() for c in _geometry(loop)])) for loop in loops]
        for face in faces:
            face.validate()
        if shape["kind"] in ("text", "import", "outline"):  # (letters stand apart, with holes in them)
            from .. import text

            return Part.makeCompound(text.make_faces([Part.Wire([c.toShape() for c in _geometry(loop)]) for loop in loops]))
        shape = merge_faces.splitter(faces[0].multiFuse(faces[1:])) if len(faces) > 1 else faces[0]
        return Part.makeCompound(shape.Faces)


def _grown(face, by, sharp=False):
    """The faces with their outlines moved outward by `by` (below 0: inward), round where they open, or sharp."""
    out = []
    for one in face.Faces:
        edge = one.Edges[0]
        if len(one.Edges) == 1 and type(edge.Curve).__name__ == "Circle":  # (OpenCASCADE cannot make a circle smaller)
            if edge.Curve.Radius + by > 1e-6:
                out.append(Part.Face(Part.Wire(Part.makeCircle(edge.Curve.Radius + by, edge.Curve.Center))))
            continue
        try:
            made = one.makeOffset2D(by, 0, False, False, False)
        except Exception as exc:
            raise SketchError(tr("offset() by {distance} mm of this outline is more than FreeCAD can do ({error}).", distance="%g" % (by,), error=str(exc).strip()))
        found = made.Faces or [Part.Face(w) for w in made.Wires]
        out += _sharpened(found, one, by) if sharp else found
    if not out:
        raise SketchError(tr("offset() by {distance} mm leaves nothing of the shape.", distance="%g" % (by),))
    shape = merge_faces.splitter(out[0].multiFuse(out[1:])) if len(out) > 1 else out[0]
    return Part.makeCompound(shape.Faces)


def _sharpened(faces, source, by):
    """The faces of an offset outline with a corner in place of each arc that OpenCASCADE put round a corner of `source`.
    (It has a way of its own to do this, which gives nothing where splines meet.)"""
    tips = _tips(source, by)
    if not tips:
        return faces
    arcs = [e for f in faces for e in f.Edges if type(e.Curve).__name__ in ("Circle", "ArcOfCircle")]
    if all(any(_spans(arc, a, b) for arc in arcs) for _p, a, _tip, b in tips):
        return [_with_corners(face, source, abs(by)) for face in faces]
    # some of an arc lies in another part of the outline: what is missing at each corner is added (or taken away)
    kites = [Part.Face(Part.makePolygon([*tip, tip[0]])) for tip in tips]
    whole = faces[0].multiFuse(faces[1:] + kites) if by > 0 else Part.makeCompound(faces).cut(kites)
    return merge_faces.splitter(whole).Faces


def _spans(arc, a, b):
    ends = [arc.valueAt(arc.FirstParameter), arc.valueAt(arc.LastParameter)]
    return any((p - a).Length < 1e-5 and (q - b).Length < 1e-5 for p, q in (ends, ends[::-1]))


def _tips(source, by):
    """[(a corner of the face, where its offset begins to be round, the tip, where it ends)]"""
    out = []
    for wire in source.Wires:
        runs = [_Run(edge) for edge in wire.OrderedEdges]
        if len(runs) == 1 and runs[0].edge.isClosed() and runs[0].goes_on(runs[0]):
            continue
        middle = runs[0].length / 2.0
        p, d = runs[0].at(middle), runs[0].slope(middle).normalize()
        left = source.isInside(p + App.Vector(-d.y, d.x, 0) * 1e-4, 1e-7, True)
        if not left:  # (the area lies on the right of the wire: read it the other way round)
            for run in runs:
                run.back = not run.back
            runs.reverse()
        for before, after in zip(runs, runs[1:] + runs[:1]):
            p, u, v = after.at(0.0), before.slope(before.length).normalize(), after.slope(0.0).normalize()
            found = shapes._tip((p.x - u.x, p.y - u.y, p.x, p.y), (p.x, p.y, p.x + v.x, p.y + v.y), by)
            if found is not None:
                out.append([p] + [App.Vector(x, y, 0) for x, y in found[1]])
    return out


def _with_corners(face, source, by):
    corners = [v.Point for v in source.Vertexes]
    wires, changed = [], False
    for wire in [face.OuterWire] + [w for w in face.Wires if not w.isSame(face.OuterWire)]:
        edges = []
        for edge in wire.OrderedEdges:
            ends = _tip_of_arc(edge, corners, by)
            if ends is None:
                edges.append(edge)
                continue
            changed = True
            edges += [Part.makeLine(ends[0], ends[1]), Part.makeLine(ends[1], ends[2])]
        wires.append(Part.Wire(edges))
    if not changed:
        return face
    new = Part.Face(wires[0]) if len(wires) == 1 else Part.Face(wires, "Part::FaceMakerBullseye")
    return new if new.isValid() and abs(new.Area) >= 0.5 * abs(face.Area) else face


def _tip_of_arc(edge, corners, by):
    """(begin, where the two sides meet, end) of an arc round a corner; None for any other curve and for one so short
    that nobody could tell."""
    curve = edge.Curve
    if type(curve).__name__ not in ("Circle", "ArcOfCircle") or abs(curve.Radius - by) > 1e-6 or edge.isClosed():
        return None
    turn = edge.LastParameter - edge.FirstParameter
    if not shapes.SHARP[0] < turn < shapes.SHARP[1]:
        return None
    if min((c - curve.Center).Length for c in corners) > 1e-5:
        return None
    a, b = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
    if edge.Orientation == "Reversed":
        a, b = b, a
    out = (a + b) / 2.0 - curve.Center
    return a, curve.Center + out.normalize() * (by / math.cos(turn / 2.0)), b


def _curves_of(wire):
    """The curves of an offset outline as a sketch can hold them, in order. OpenCASCADE cuts the offset of a
    spline into many short pieces: the ones that run on smoothly become one spline again. It also begins a closed
    outline somewhere else each time it is asked; here it begins at its leftmost, lowest corner, so that the same
    numbers give the same curves (follow.py compares them)."""
    runs, edges = [], list(wire.OrderedEdges)

    def begin(edge):
        p = edge.valueAt(edge.LastParameter if edge.Orientation == "Reversed" else edge.FirstParameter)
        return round(p.x, 6), round(p.y, 6)

    if wire.isClosed():
        first = min(range(len(edges)), key=lambda i: begin(edges[i]))
        edges = edges[first:] + edges[:first]
    for edge in edges:
        kind = type(edge.Curve).__name__
        simple = kind in ("Line", "LineSegment") or (kind in ("Circle", "ArcOfCircle") and not edge.isClosed())
        run = _Run(edge)
        if not simple and runs and isinstance(runs[-1], list) and runs[-1][-1].goes_on(run):
            runs[-1].append(run)
        else:
            runs.append(edge if simple else [run])
    closed = False
    if isinstance(runs[0], list) and isinstance(runs[-1], list) and runs[-1][-1].goes_on(runs[0][0]):
        if len(runs) == 1:
            closed = True
        else:
            runs[0] = runs.pop() + runs[0]
    out = []
    for run in runs:
        if isinstance(run, list):
            out.append(_fitted(run, closed))
            continue
        first, last = run.ParameterRange
        ends = run.valueAt(first), run.valueAt(last)
        if run.Orientation == "Reversed":
            ends = ends[::-1]
        if type(run.Curve).__name__ in ("Line", "LineSegment"):
            out.append(Part.LineSegment(*ends))
        else:
            out.append(_arc(ends[0], run.valueAt((first + last) / 2.0), ends[1]))
    return out


class _Run:
    """One piece of an offset outline, read in the direction the outline runs."""

    def __init__(self, edge):
        self.edge, (self.first, self.last) = edge, edge.ParameterRange
        self.back = edge.Orientation == "Reversed"
        self.length = self.last - self.first

    def _u(self, t):
        return self.last - t if self.back else self.first + t

    def at(self, t):
        return self.edge.valueAt(self._u(t))

    def slope(self, t):
        return self.edge.derivative1At(self._u(t)) * (-1.0 if self.back else 1.0)

    def goes_on(self, other):
        """`other` begins where this one ends, at the same speed and in the same direction."""
        a, b = self.slope(self.length), other.slope(0.0)
        near = (self.at(self.length) - other.at(0.0)).Length < 1e-5
        return near and (a - b).Length < 1e-4 * max(a.Length, b.Length)

    def knots(self):
        base = self.edge.Curve
        while hasattr(base, "BasisCurve"):
            base = base.BasisCurve
        try:
            inner = [k - self.first for k in base.getKnots()]
        except AttributeError:
            return []
        return [self.length - t if self.back else t for t in inner if 0.0 < t < self.length]


def _fitted(runs, closed=False):
    """One spline within FIT of the pieces of an offset outline, with their directions at both ends."""
    begins, total = [], 0.0
    for run in runs:
        begins.append(total)
        total += run.length
    close = 1e-5 * total

    def which(t):
        i = max(k for k, begin in enumerate(begins) if begin <= t + 1e-12 or k == 0)
        return runs[i], min(max(t - begins[i], 0.0), runs[i].length)

    def at(t):
        run, u = which(t)
        return run.at(u)

    ends = sorted([b + k for b, run in zip(begins, runs) for k in run.knots()] + begins + [total])
    apart = [0.0]
    for t in ends:
        if t - apart[-1] > close and total - t > close:
            apart.append(t)
    apart.append(total)
    places = [a + (b - a) * k / 3.0 for a, b in zip(apart, apart[1:]) for k in range(3)] + [total]
    while True:
        points = [at(t) for t in places]
        curve = Part.BSplineCurve()
        if closed:
            curve.interpolate(Points=points[:-1], Parameters=places, PeriodicFlag=True)
        else:
            curve.interpolate(Points=points, Parameters=places, InitialTangent=runs[0].slope(0.0),
                              FinalTangent=runs[-1].slope(runs[-1].length), Scale=False)  # fmt: skip
        more = [(a + b) / 2.0 for a, b in zip(places, places[1:])
                if b - a > close and max((curve.value(t) - at(t)).Length
                                         for t in (a + (b - a) * k / 4.0 for k in (1, 2, 3))) > FIT]  # fmt: skip
        if not more or len(places) > 600:
            return curve
        places = sorted(places + more)


def spline(points, closed, ends=None):
    """The language's curve through points. ends: the directions it has to take there (shapes.smooth_ends)."""
    from ..ai import spline_def, spline_fit

    made = spline_fit.through(points, closed=closed, ends=ends)
    return spline_def.build(made, lambda p: App.Vector(p[0], p[1], 0))


def _bent(curve):
    """Is it a spline that is more than a line between two points?"""
    return curve["kind"] == "spline" and bool(curve["inner"] or curve.get("smooth"))


def _smooth_ends(loop):
    """The directions that `smooth:` asks of the splines of a Loop, one entry for each curve."""
    if not any(curve.get("smooth") for curve in loop.curves):
        return [None] * len(loop.curves)
    row, n = [], len(loop.curves)
    for k, curve in enumerate(loop.curves):
        a, b = _flat(loop.corners[k]), _flat(loop.corners[(k + 1) % n])
        if curve["kind"] == "spline":
            row.append(([a] + [_flat(p) for p in curve["inner"]] + [b], curve.get("smooth")))
        elif curve["kind"] == "arc":
            row.append(shapes.arc_between(curve["center"], a, b, curve["ccw"]))
        else:
            row.append(shapes.Line(a, b))
    return shapes.smooth_ends(row, True)


def _geometry(loop):
    """The Part curves of a Loop, one after another (an arc's own direction is always counter-clockwise)."""
    up = App.Vector(0, 0, 1)
    if loop.kind == "round":
        return [Part.Circle(App.Vector(*_flat(loop.center), 0), up, val(loop.d) / 2.0)]
    if loop.kind == "ring":
        return [spline([_flat(p) for p in loop.points], True)]
    if loop.kind == "oval":
        return [sized.ellipse(loop.sizes)]
    if not loop.corners:  # (one closed curve)
        return [curve["curve"] for curve in loop.curves]
    out, n, ends = [], len(loop.curves), _smooth_ends(loop)
    for k, curve in enumerate(loop.curves):
        a, b = _flat(loop.corners[k]), _flat(loop.corners[(k + 1) % n])
        if curve["kind"] == "line" or (curve["kind"] == "spline" and not _bent(curve)):
            out.append(Part.LineSegment(App.Vector(*a, 0), App.Vector(*b, 0)))
        elif curve["kind"] == "spline":
            out.append(spline([a] + [_flat(p) for p in curve["inner"]] + [b], False, ends[k]))
        elif curve["kind"] == "arc":
            (cx, cy), (p, q) = curve["center"], (a, b) if curve["ccw"] else (b, a)
            r = (math.dist((cx, cy), p) + math.dist((cx, cy), q)) / 2.0
            turn = [math.atan2(y - cy, x - cx) for x, y in (p, q)]
            if turn[1] <= turn[0] + 1e-12:
                turn[1] += 2.0 * math.pi
            out.append(Part.ArcOfCircle(Part.Circle(App.Vector(cx, cy, 0), up, r), *turn))
        else:
            out.append(curve["curve"])
    return out


# ---- the drawing


class Drawing:
    """Puts a Plan into a sketch. `words(num, unit)` gives the text of a number's formula for Fission, or None for a
    bare number."""

    ORIGIN = ORIGIN

    def __init__(self, sketch, step, words, plain=False):
        self.sketch, self.step, self.words = sketch, step, words
        self.plain = plain  # (which curves are construction is not asked: that takes the time)
        self.plan = Plan(step)
        self.curves = []  # [Part curve, is it construction]
        self.shown = []  # the splines whose fit points are shown: numbers in self.curves
        self.beside = {}  # {such a number: the curves it goes on from without a corner (smooth:), None: it does not}
        self.held = []  # (kind, places, value, name, formula)
        self.notes, self.crossings, self.where = [], None, []

    def lay_out(self):
        """The curves (`curves`) and what holds them, nothing put into the sketch yet."""
        for loop in self.plan.loops:
            self._loop(loop)
        if not self.curves:
            raise SketchError(tr("the sketch is empty."))
        return self

    def draw(self):
        self.lay_out()
        self._put()
        return self

    # -- the curves of one outline

    def _curve(self, geometry, construction=None):
        if construction is None:
            construction = not self.plain and not self._is_outline(geometry)
        self.curves.append([geometry, construction])
        return len(self.curves) - 1

    def _is_outline(self, curve):
        """Some of the curve has the sketch's area on one side only (asked once between each two places where another
        curve meets it: what is an outline there is one all along)."""
        if self.crossings is None:
            self.crossings = crossings.Crossings([g for loop in self.plan.loops for g in _geometry(loop)])
        area = shapes.area_of(self.step)
        for first, last in self.crossings.stretches(curve):
            for t in LOOKS:
                p, d = curve.getD1(first + (last - first) * t)
                size = math.hypot(d.x, d.y)
                if size < 1e-12:
                    continue
                x, y = -d.y / size * BESIDE, d.x / size * BESIDE
                if area.inside(p.x + x, p.y + y) != area.inside(p.x - x, p.y - y):
                    return True
        return False

    def _loop(self, loop):
        if loop.drawn is not None:
            return
        loop.drawn = {}
        source = loop.tie[0] if loop.tie else None
        if isinstance(source, Loop):
            self._loop(source)
        elif source:
            for one in source:
                self._loop(one)
        geometry = _geometry(loop)
        if loop.kind == "round":
            self._round(loop, geometry[0])
        elif loop.kind == "ring":
            self._ring(loop, geometry[0])
        elif loop.kind == "oval":
            sized.oval(self, loop, geometry[0])
        elif loop.kind == "fixed":
            loop.drawn["curves"] = [self._curve(g) for g in geometry]
            for k in loop.drawn["curves"]:
                self._hold("Block", [(k, 0)])
            if loop.corners:
                self._joints(loop, geometry)
        else:
            self._chain(loop, geometry)

    def _hold(self, kind, places, value=None, name="", formula=None):
        if name:  # no dot: FreeCAD writes the formulas of a.b to the file, and cannot read them again
            name = plain = name.replace(".", "_")
            taken, k = {row[3] for row in self.held}, 1
            while name in taken:
                k += 1
                name = "%s_%d" % (plain, k)
        self.held.append((kind, places, value, name, formula))

    def _dimension(self, kind, places, num, name, unit="mm"):
        self._hold(kind, places, val(num), name, self.words(num, unit) if said(num) else None)

    def _angle(self, places, num, name):
        """The direction of a line, counted from the x axis."""
        self._hold("Angle", places, math.radians(val(num)), name, self.words(num, "deg") if said(num) else None)

    def _at(self, place, point, name, tags=("x", "y")):
        """A point put at its numbers, counted from the origin."""
        if all(abs(val(c)) < NEAR and not said(c) for c in point):
            self._hold("Coincident", [place, ORIGIN])
            return
        for c, axis, kind, tag in ((0, Y_AXIS, "DistanceX", tags[0]), (1, X_AXIS, "DistanceY", tags[1])):
            if abs(val(point[c])) < NEAR and not said(point[c]):
                self._hold("PointOnObject", [place, axis])
            else:
                self._dimension(kind, [ORIGIN, place], point[c], "%s.%s" % (name, tag))

    def _mirror_line(self, across, at):
        if not val(at) and not said(at):
            return Y_AXIS if across == "y" else X_AXIS
        lines = self.__dict__.setdefault("mirrors", {})
        key = (across, val(at), said(at))
        if key not in lines:
            size, x = 10.0, val(at)
            ends = ((x, -size), (x, size)) if across == "y" else ((-size, x), (size, x))
            k = self._curve(Part.LineSegment(*(App.Vector(*e, 0) for e in ends)), True)
            self._hold("Vertical" if across == "y" else "Horizontal", [(k, 0)])
            kind = "DistanceX" if across == "y" else "DistanceY"
            self._dimension(kind, [ORIGIN, (k, 1)], at, "mirror_%d.at" % (len(lines) + 1))
            other = 1 if across == "y" else 0
            for pos, end in ((1, ends[0]), (2, ends[1])):
                self._hold(("DistanceY", "DistanceX")[other == 0], [ORIGIN, (k, pos)], end[other])
            lines[key] = (k, 0)
        return lines[key]

    def _round(self, loop, circle):
        k = self._curve(circle)
        loop.drawn.update(curves=[k], center=(k, 3))
        if loop.tie and loop.tie[1] == "mirror":
            self._hold("Symmetric", [loop.tie[0].drawn["center"], (k, 3), self._mirror_line(*loop.tie[2:])])
            self._hold("Equal", [(loop.tie[0].drawn["curves"][0], 0), (k, 0)])
            return
        if loop.like is not None:
            self._hold("Equal", [(loop.like.drawn["curves"][0], 0), (k, 0)])
        else:
            self._dimension("Diameter", [(k, 0)], loop.d, loop.name + ".d")
        self._at((k, 3), loop.center, loop.name)

    def _ring(self, loop, curve):
        k = self._curve(curve)
        loop.drawn["curves"] = [k]
        self.shown.append(k)
        for i, point in enumerate(loop.points):
            self._fit_point(loop, k, 0, i, point, i)

    def _fit_point(self, loop, k, which, i, point, tag):
        """A point a spline runs through: tied to its original, driven by its formulas, or fixed."""
        place = ("fit", k, i)
        if loop.tie:
            self._tied(loop, ("fit", loop.tie[0].drawn["curves"][which], i), place)
        elif any(said(c) for c in point):
            self._at(place, point, loop.name, ("x%s" % (tag + 1), "y%s" % (tag + 1)))
        else:
            self._hold("Block", [place])

    def _tied(self, loop, original, place):
        kind = loop.tie[1]
        if kind == "mirror":
            self._hold("Symmetric", [original, place, self._mirror_line(*loop.tie[2:])])
            return
        for c, name in ((2, "DistanceX"), (3, "DistanceY")):
            by = loop.tie[c]
            if not val(by) and not said(by):
                self._hold("Vertical" if c == 2 else "Horizontal", [original, place])
            else:
                self._hold(name, [original, place], val(by), "", self.words(by, "mm") if said(by) else None)

    def _joints(self, loop, geometry):
        """Where each curve begins and ends, as places."""
        n = len(geometry)
        starts, ends = [], []
        for k, curve in zip(loop.drawn["curves"], loop.curves):
            back = curve["kind"] == "arc" and not curve["ccw"]
            if curve["kind"] == "given":
                corner = _flat(loop.corners[len(starts)])
                at = geometry[len(starts)].StartPoint
                back = math.dist((at.x, at.y), corner) > 1e-5
            starts.append((k, 2 if back else 1))
            ends.append((k, 1 if back else 2))
        loop.drawn.update(starts=starts, ends=ends, corners=list(starts))
        return [(ends[k - 1], starts[k]) for k in range(n)]

    def _chain(self, loop, geometry):
        n = len(geometry)
        on_line = self._on_mirror(loop)
        source = loop.tie[0].drawn if loop.tie else None
        drawn = []
        for k, one in enumerate(geometry):
            if loop.curves[k]["kind"] == "line" and k in on_line and (k + 1) % n in on_line and source:
                drawn.append(source["curves"][k])  # (a line on the mirror's own line is its own image)
            else:
                drawn.append(self._curve(one))
        loop.drawn["curves"] = drawn
        joints = self._joints(loop, geometry)
        if source:
            for k in range(n):
                if drawn[k] == source["curves"][k]:
                    loop.drawn["starts"][k], loop.drawn["ends"][k] = source["starts"][k], source["ends"][k]
            joints = [(loop.drawn["ends"][k - 1], loop.drawn["starts"][k]) for k in range(n)]
        for k, one in enumerate(geometry):
            if isinstance(one, Part.BSplineCurve) and loop.curves[k]["kind"] == "spline":
                self.shown.append(drawn[k])
                smooth = loop.curves[k].get("smooth")
                if smooth:  # (the curves whose direction it follows at its start and its end)
                    self.beside[drawn[k]] = [drawn[k - 1] if smooth != "end" else None,
                                             drawn[(k + 1) % n] if smooth != "start" else None]  # fmt: skip
        if loop.sizes is not None and loop.like is None:
            sized.hold(self, loop, joints)
        elif loop.tie:
            self._copy(loop, joints, on_line)
        else:
            self._outline(loop, joints)

    def _on_mirror(self, loop):
        """The corners that lie on the line they are mirrored across."""
        if not loop.tie or loop.tie[1] != "mirror":
            return set()
        c = 0 if loop.tie[2] == "y" else 1
        at = loop.tie[3]
        return {k for k, p in enumerate(loop.corners) if _same(p[c], at) or
                (abs(val(p[c]) - val(at)) < NEAR and not said(loop.tie[0].corners[k][c]))}  # fmt: skip

    def _meet(self, joints):
        for a, b in joints:
            if a != b and a[0] != b[0]:
                self._hold("Coincident", [a, b])

    def _copy(self, loop, joints, on_line):
        """A shape tied to the one it was made from: each corner, each point of its splines, its arcs."""
        source, (_loop, kind, *_rest) = loop.tie[0].drawn, loop.tie
        own = [k for k, c in enumerate(loop.drawn["curves"]) if c != source["curves"][k]]
        self._meet(joints)
        for k in range(len(loop.corners)):
            at = loop.drawn["starts"][k]
            if at == source["starts"][k]:
                continue
            if kind == "mirror" and k in on_line:
                if at[0] != source["starts"][k][0] and loop.drawn["ends"][k - 1] != source["ends"][k - 1]:
                    self._hold("Coincident", [source["starts"][k], at])
            else:
                self._tied(loop, source["starts"][k], at)
        for k in own:
            curve, original, copy = loop.curves[k], source["curves"][k], loop.drawn["curves"][k]
            if curve["kind"] == "arc":
                if not self._smooth_arc(loop, k):
                    if self._is_half(copy):
                        self._middle_of_half(copy)
                    else:
                        self._hold("Equal", [(original, 0), (copy, 0)])
            elif _bent(curve):
                for i, point in enumerate(curve["inner"], start=1):
                    self._tied(loop, ("fit", original, i), ("fit", copy, i))
                for end in (1, -2):
                    self._tied(loop, ("pole", original, end), ("pole", copy, end))
            elif curve["kind"] == "given":
                self._hold("Block", [(copy, 0)])

    def _outline(self, loop, joints):
        """A path or polygon: its corners with a formula get dimensions, the others are fixed: by the points of the
        splines that end there, by the lines between two of them, else by a point of their own."""
        n = len(loop.corners)
        curves, drawn = loop.curves, loop.drawn["curves"]
        driven = [any(said(c) for c in p) for p in loop.corners]
        fixed = [False] * n
        self._meet(joints)
        tag = 0
        for k, curve in enumerate(curves):
            if not _bent(curve):
                continue
            for end, i in ((k, 0), ((k + 1) % n, -1)):
                if not driven[end] and not fixed[end]:
                    self._hold("Block", [("fit", drawn[k], i)])
                    fixed[end] = True
            if n == 1:  # (one spline that comes back to its first point, with a corner there)
                self._hold("Block", [("fit", drawn[k], -1)])
            for i, point in enumerate(curve["inner"], start=1):
                self._fit_point(loop, drawn[k], k, i, point, n + tag)
                tag += 1
            for end in (1, -2):
                self._hold("Block", [("pole", drawn[k], end)])
        for k, curve in enumerate(curves):
            a, b = k, (k + 1) % n
            straight = curve["kind"] == "line" or (curve["kind"] == "spline" and not _bent(curve))
            whole = straight or curve["kind"] == "given"
            if whole and a != b and not (driven[a] or driven[b] or fixed[a] or fixed[b]):
                self._hold("Block", [(drawn[k], 0)])
                fixed[a] = fixed[b] = True
        for k in range(n):
            if not driven[k] and not fixed[k]:
                p = self._curve(Part.Point(App.Vector(*_flat(loop.corners[k]), 0)), True)
                self._hold("Block", [(p, 0)])
                self._hold("Coincident", [loop.drawn["starts"][k], (p, 1)])
                fixed[k] = True
        self._driven(loop.name, loop.corners, loop.drawn["starts"],
                     [k if c["kind"] == "line" else None for k, c in zip(drawn, curves)], fixed)  # fmt: skip
        for k, curve in enumerate(curves):
            if curve["kind"] == "arc":
                self._last_of_arc(loop, k)
            elif curve["kind"] == "given" and ("Block", [(drawn[k], 0)], None, "", None) not in self.held:
                self._hold("Block", [(drawn[k], 0)])

    def corners_held(self, name, points, places, lines):
        """The corner points of an outline whose corners are round: dimensions for those a formula drives, the others
        fixed. lines[k]: the curve from corner k to the next one."""
        fixed = []
        for point, place in zip(points, places):
            fixed.append(not any(said(c) for c in point))
            if not fixed[-1]:
                continue
            if not isinstance(self.curves[place[0]][0], Part.Point):  # (a sharp corner among round ones)
                p = self._curve(Part.Point(App.Vector(*_flat(point), 0)), True)
                self._hold("Coincident", [place, (p, 1)])
                place = p, 1
            self._hold("Block", [(place[0], 0)])
        self._driven(name, points, places, lines, fixed)

    def _driven(self, name, corners, places, lines, fixed):
        """Dimensions for the corners a formula drives, as few as say it: a corner on a level or upright line with one
        that is known takes that number from it."""
        n = len(corners)
        known = {(k, c) for k in range(n) if fixed[k] for c in (0, 1)}
        open_ = [(k, c) for k in range(n) if not fixed[k] for c in (0, 1)]
        level = {0: "Vertical", 1: "Horizontal"}
        while open_:
            for k, c in open_:
                num, place = corners[k][c], places[k]
                if abs(val(num)) < NEAR and not said(num):
                    self._hold("PointOnObject", [place, Y_AXIS if c == 0 else X_AXIS])
                    break
                beside = [((k - 1) % n, (k - 1) % n), ((k + 1) % n, k)]
                line = next((lines[at] for other, at in beside if (other, c) in known and lines[at] is not None
                             and _same(corners[other][c], num)), None)  # fmt: skip
                if line is not None:
                    self._hold(level[c], [(line, 0)])
                    break
            else:
                k, c = open_[0]
                self._dimension("DistanceX" if c == 0 else "DistanceY", [ORIGIN, places[k]],
                                corners[k][c], "%s.%s%d" % (name, "xy"[c], k + 1))  # fmt: skip
            known.add((k, c))
            open_.remove((k, c))

    def _last_of_arc(self, loop, k):
        """An arc between two known ends has one freedom left: smooth with a line beside it, or its radius."""
        here, by = loop.drawn["curves"][k], loop.curves[k].get("by")
        if by:
            self._arc_by(loop, k, *by)
            return
        if self._smooth_arc(loop, k):
            return
        if self._is_half(here):
            self._middle_of_half(here)
            return
        radius = loop.curves[k].get("radius")
        self._dimension("Radius", [(here, 0)], radius if radius is not None else self.curves[here][0].Radius,
                        "%s.radius%d" % (loop.name, k + 1))  # fmt: skip

    def _arc_by(self, loop, k, how, point):
        """An arc whose ends a formula moves: through a point of the text, or round a center."""
        here, name = loop.drawn["curves"][k], "%s.%s%d" % (loop.name, how, k + 1)
        if how == "through":
            p = self._curve(Part.Point(App.Vector(*_flat(point), 0)), True)
            if any(said(c) for c in point):
                self._at((p, 1), point, name)
            else:
                self._hold("Block", [(p, 0)])
            self._hold("PointOnObject", [(p, 1), (here, 0)])
            return
        a, b = loop.corners[k], loop.corners[(k + 1) % len(loop.corners)]
        c = 1 if abs(val(b[0]) - val(a[0])) > abs(val(b[1]) - val(a[1])) else 0
        self._dimension(("DistanceX", "DistanceY")[c], [ORIGIN, (here, 3)], point[c], "%s.%s" % (name, "xy"[c]))

    def _is_half(self, k):
        """Half a circle: its radius cannot hold it (it is the smallest its two ends allow)."""
        arc = self.curves[k][0]
        return abs((arc.EndPoint - arc.StartPoint).Length - 2.0 * arc.Radius) < 1e-4 * arc.Radius

    def _middle_of_half(self, k):
        arc = self.curves[k][0]
        across, to = arc.EndPoint - arc.StartPoint, arc.Center - arc.StartPoint
        kind, by = ("DistanceY", to.y) if abs(across.x) > abs(across.y) else ("DistanceX", to.x)
        if abs(by) < NEAR:
            self._hold("Horizontal" if kind == "DistanceY" else "Vertical", [(k, 1), (k, 3)])
        else:
            self._hold(kind, [(k, 1), (k, 3)], by)

    def _smooth_arc(self, loop, k):
        """Tangent with a straight line beside it, where it is drawn so."""
        n = len(loop.curves)
        here = loop.drawn["curves"][k]
        arc = self.curves[here][0]
        for other, own, its in ((k - 1, loop.drawn["starts"][k], loop.drawn["ends"][k - 1]),
                                ((k + 1) % n, loop.drawn["ends"][k], loop.drawn["starts"][(k + 1) % n])):  # fmt: skip
            line = self.curves[loop.drawn["curves"][other]][0]
            if loop.curves[other]["kind"] != "line" or not isinstance(line, Part.LineSegment):
                continue
            p = arc.StartPoint if own[1] == 1 else arc.EndPoint
            along, out = line.EndPoint - line.StartPoint, p - arc.Center
            if abs(along.normalize().dot(out.normalize())) < 1e-6:
                for i, held in enumerate(self.held):
                    if held[0] == "Coincident" and set(held[1]) == {own, its}:
                        self.held[i] = ("Tangent", [its, own], None, "", None)
                        return True
        return False

    def pieces(self):
        """[((shape, piece name, index), its curve)] of the curves that are outlines, as the language names them."""
        out = []
        for loop in self.plan.loops:
            for k, drawn in enumerate(dict.fromkeys(loop.drawn["curves"])):
                curve, construction = self.curves[drawn]
                if not construction:
                    out.append(((loop.name, *_piece_name(loop, k, curve)), curve))
        return out

    # -- into FreeCAD

    def _put(self):
        from .. import sketch_fit_points

        sketch = self.sketch
        self.base = sketch.GeometryCount
        self.where = [self.base + k for k in range(len(self.curves))]
        run = []
        for i, (curve, construction) in enumerate(self.curves):  # (in runs of one kind: their order stays)
            run.append(curve)
            if i + 1 == len(self.curves) or self.curves[i + 1][1] != construction:
                sketch.addGeometry(run, construction)
                run = []
        sketch_fit_points.show_all(sketch, [self.base + k for k in self.shown])
        self.fits = {k: sketch_fit_points.points(sketch, self.base + k) for k in self.shown}
        self.poles = {k: sketch_fit_points.control_points(sketch, self.base + k) for k in self.shown}
        self._hold_all([row for row in self.held])

    def put_more(self, those):
        """Some of the curves put into a sketch that has the others already (`where`: at these numbers)."""
        for k in those:
            self.where[k] = self.sketch.addGeometry(*self.curves[k])
        self._hold_all([row for row in self.held if any(place[0] in those for place in row[1])])

    def _hold_all(self, rows):
        sketch, first = self.sketch, self.sketch.ConstraintCount
        made = [self._constraint(row) for row in rows]
        sketch.addConstraint(made)
        rows = self._settle(first, rows)
        for i, (_kind, _places, _value, name, _formula) in enumerate(rows):
            if name:
                sketch.renameConstraint(first + i, name)
        self._formulas(first, rows)

    def _constraint(self, row):
        kind, places, value, _name_, _formula = row
        args = []
        for place in places:
            geo, pos = self._place(place, kind in ("Block", "Equal"))
            args += [geo] if pos is None else [geo, pos]
        if value is not None:
            args.append(float(value))
        return Sketcher.Constraint(kind, *args)

    def _place(self, place, whole):
        """A place as the sketch numbers it: (curve, point of it or None)."""
        if place == ORIGIN:
            return -1, 1
        if place[0] == "axis":
            return place[1], None
        if place[0] == "fit":
            return self.fits[place[1]][place[2]], None if whole else 1
        if place[0] == "pole":
            return self.poles[place[1]][place[2]], None if whole else 3
        return self.where[place[0]], place[1] or None

    def _settle(self, first, rows):
        """Take out what the solver finds said twice. Raises when it cannot hold the shapes as drawn."""
        sketch = self.sketch
        for _try in range(4):
            state = sketch.solve()
            extra = set(sketch.RedundantConstraints) | set(sketch.PartiallyRedundantConstraints)
            clash = set(sketch.ConflictingConstraints)
            if state == 0 and not extra and not clash:
                return rows
            gone = sorted((i - 1 for i in extra or clash if i - 1 >= first), reverse=True)
            if not gone:
                break
            for i in gone:
                sketch.delConstraint(i)
                self.notes.append("said twice: %s %s" % rows[i - first][:2])  # no-tr
                del rows[i - first]
        raise SketchError(tr("the shapes of this sketch do not hold together (the solver says {state}).", state=state))

    def _formulas(self, first, rows):
        from .. import parameters, parameters_core

        names = None
        for i, row in enumerate(rows):
            if row[4]:
                names = names or parameters.user_names(self.sketch.Document)
                parameters.set_expression(self.sketch, "Constraints[%d]" % (first + i),
                                          parameters_core.to_freecad(row[4], names))  # fmt: skip


def _piece_name(loop, k, curve):
    """(name, index) of curve k of a Loop: `rim`, `edge[2]`, `seg[0]`, `left`, `start_cap` ..."""
    kind = loop.source
    if kind in ("circle", "spline", "ellipse"):
        return "rim", None
    if kind == "path":
        return "seg", k
    if kind in WORKED_OUT:
        from . import outlines

        return outlines.piece_name(kind, k, len(loop.curves))
    if kind not in ("rect", "slot", "polygon", "ngon"):
        return "edge", k
    kinds = [c.get("was", c["kind"]) for c in loop.curves]
    straight = [i for i, one in enumerate(kinds) if one == "line"]
    round_ = [i for i, one in enumerate(kinds) if one == "arc"]
    if kind == "slot":
        return {0: "right", 1: "end_cap", 2: "left", 3: "start_cap"}.get(k, "edge"), None
    if kind == "rect" and k in straight and len(straight) == 4:
        return ("bottom", "right", "top", "left")[straight.index(k)], None
    return ("edge", straight.index(k)) if k in straight else ("corner", round_.index(k))


def draw(sketch, step, words):
    """Draw a planned sketch step into an empty sketch. Returns the Drawing (its `notes`)."""
    from . import rims

    return Drawing(sketch, rims.whole(sketch, step), words).draw()


def regions(sketch, step):
    """The areas of the sketch ("InternalFaceN") that the text's area covers: [(name, a point inside)]."""
    from .. import extrude, mass_exact, sketch_regions
    from . import rims

    step = rims.whole(sketch, step)
    extrude.ensure_regions(sketch)
    found, size, around = [], 0.0, 0.0
    for i, face in enumerate(sketch.InternalShape.Faces, start=1):
        point = sketch_regions.inner_point(face)
        if point is not None and shapes.inside(step, point.x, point.y):
            found.append(("InternalFace%d" % i, (point.x, point.y)))
            size += mass_exact.area(face)
            around += face.Length
    want = shapes.area(step)
    if not found or abs(size - want) > off_by(step, around, want):
        raise SketchError(tr("its areas come to {size} mm2, the text's shapes to {wanted} mm2.", size="%.4f" % (size,), wanted="%.4f" % (want,)))
    return found


def off_by(step, around, size):
    """mm2 that two measurements of one area may lie apart: its outline is worked out in chords, and the offset of a
    spline runs up to FIT beside the exact one."""
    grown = any(shape["kind"] in ("offset", "round") for shape in step["shapes"])
    return around * (2.0 * shapes.area_of(step).chord + (FIT if grown else 0.0)) + 1e-6 * size + 1e-6
