# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE: sketch curves and texts as an operation's geometry (Fusion takes them wherever
it takes an edge: a sign's lettering, the outline of an inlay, a line to trace).

A pick is (sketch, "EdgeN") or (text, ""): a click on one curve takes the chain it belongs to, a
click on a letter the whole text. Everything here is in a setup's coordinates."""

import math

import FreeCAD as App

from . import manufacture_core as core
from . import manufacture_leads as leads
from . import manufacture_regions as regions
from . import manufacture_side as side
from .i18n import tr, trn

V = App.Vector
LEVEL = 1e-4  # mm: a curve lies level when it rises less than this
JOIN = 1e-4  # mm: ends this close are one point


def is_sketch(obj):
    try:
        return obj is not None and obj.isDerivedFrom("Sketcher::SketchObject")
    except Exception:
        return False


def is_curves(obj):
    """A sketch or a sketch's text: something whose curves can be machined."""
    from . import text

    return is_sketch(obj) or text.is_text(obj)


def global_shape(obj):
    """The curves (a sketch) or letters (a text) in design coordinates."""
    from . import extrude, text

    if text.is_text(obj):
        if "Touched" in obj.State:
            obj.recompute()
        return extrude._to_global(obj.Shape.copy(), obj)
    shape = obj.Shape.copy()
    shape.Placement = obj.getGlobalPlacement()
    return shape


def text_at(doc, point, reach=0.02):
    """The shown text with a letter right at `point` (design coordinates), or None."""
    import Part

    from . import text

    vertex = Part.Vertex(V(*point))
    for obj in doc.Objects:
        if not text.is_text(obj):
            continue
        try:
            if obj.ViewObject is None or not obj.ViewObject.isVisible():
                continue
            for face in global_shape(obj).Faces:
                box = face.BoundBox
                box.enlarge(reach)
                if box.isInside(vertex.Point) and face.distToShape(vertex)[0] < reach:
                    return obj
        except Exception:
            continue
    return None


def signature(obj):
    """What a toolpath along these curves depends on."""
    try:
        shape = global_shape(obj)
        out = []
        for edge in shape.Edges:
            points = [edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)]
            points.append(edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0))
            out.append([round(edge.Length, 4)] + [round(c, 4) for p in points for c in p])
        return core.digest(out)
    except Exception as exc:
        return "gone: %s" % exc  # no-tr (compared, never shown)


def _ends(edge):
    return [
        edge.valueAt(edge.FirstParameter),
        edge.valueAt(edge.LastParameter),
    ]


def chain(sketch, name):
    """The names of the sketch's curves joined end to end to the clicked one, as far as there is
    one way on (Fusion's chain selection): a whole closed loop, or an open run up to its ends
    or to a place where several curves meet."""
    edges = sketch.Shape.Edges
    try:
        first = int(name[4:]) - 1
        start = edges[first]
    except Exception:
        return [name]
    if start.isClosed():
        return [name]
    taken = [first]

    def walk(point):
        while True:
            meeting = [
                i
                for i, e in enumerate(edges)
                if not e.isClosed() and any((p - point).Length < JOIN for p in _ends(e))
            ]
            following = [i for i in meeting if i not in taken]
            if len(meeting) != 2 or len(following) != 1:
                return
            taken.append(following[0])
            a, b = _ends(edges[following[0]])
            point = b if (a - point).Length < JOIN else a

    for end in _ends(start)[::-1]:
        walk(end)
    return ["Edge%d" % (i + 1) for i in sorted(taken)]


def around(sketch, name):
    """The names of the sketch's curves round one of its closed areas ("InternalFaceN")."""
    import Part

    face = sketch.InternalShape.Faces[int(name[len("InternalFace") :]) - 1]
    middles = [
        Part.Vertex(e.valueAt((e.FirstParameter + e.LastParameter) / 2.0)) for e in face.Edges
    ]
    out = []
    for i, edge in enumerate(sketch.Shape.Edges):
        if any(edge.distToShape(m)[0] < JOIN for m in middles):
            out.append("Edge%d" % (i + 1))
    return out


class Picked:
    """The curves an operation was given: edges (and a text's letters as faces) at one height."""

    def __init__(self, z):
        self.z = z
        self.edges = []  # a sketch's curves
        self.letters = []  # a text's faces

    def outline(self):
        """Every curve of it, a letter's edges too, as one shape of edges."""
        import Part

        return Part.makeCompound(self.edges + [e for f in self.letters for e in f.Edges])

    def loops(self):
        """(closed wires, open wires) of the sketch's curves."""
        import Part

        closed, opened = [], []
        for edges in Part.sortEdges(self.edges, JOIN) if self.edges else []:
            wire = Part.Wire(edges)
            (closed if wire.isClosed() else opened).append(wire)
        return closed, opened

    def areas(self):
        """The areas inside the closed loops (a loop in a loop is an island) and the letters."""
        closed, _opened = self.loops()
        return regions._faces_of(closed) + list(self.letters)


def collect(chosen, placement, title):
    """Picks [(object, sub)] as {height: Picked}, `placement`: setup -> design. Refuses curves
    that are not level (at right angles to the tool)."""
    inverse = placement.inverse()
    out = {}
    lost = 0
    for obj, sub in chosen:
        shape = global_shape(obj)
        shape.Placement = inverse.multiply(shape.Placement)
        try:
            items = [shape.getElement(sub)] if sub else list(shape.Faces or shape.Edges)
        except Exception:
            lost += 1
            continue
        for item in items:
            box = item.BoundBox
            if box.ZLength > LEVEL:
                raise core.CamError(
                    tr(
                        "{sketch} does not lie level in this setup (at right angles to the tool), so {operation} "
                        "cannot follow it: turn the setup (Setup > Orientation), or draw the curves "
                        "on a level plane.",
                        sketch=obj.Label,
                        operation=title,
                    )
                )
            z = round(box.ZMin, 4)
            picked = out.setdefault(z, Picked(z))
            (picked.letters if item.ShapeType == "Face" else picked.edges).append(item)
    return out, lost


def parts_of(kind, chosen, placement, title, beside=False):
    """The engine's parts (manufacture_core.engine_plan) for the picked curves, and how many
    picks are gone: ([part], lost). `beside`: Trace with Sideways Compensation."""
    import Part

    found, lost = collect(chosen, placement, title)
    parts = []
    for z in sorted(found, reverse=True):
        picked = found[z]
        base = {"base": [], "bottom": z, "curves": True}
        if kind == "trace" and beside:
            every = list(picked.outline().Edges)
            parts += [dict(base, curve=c) for c, _z in ways(every, title)]
            continue
        if kind in ("trace", "engrave"):
            parts.append(dict(base, areas=[picked.outline()], letters=picked.areas()))
            continue
        if kind == "slot":
            for edge in picked.edges + [e for f in picked.letters for e in f.Edges]:
                parts.append(dict(base, areas=[Part.makeCompound([edge])]))
            continue
        closed, opened = picked.loops()
        if kind == "chamfer2d":
            wires = closed + [w for f in picked.letters for w in f.Wires]
            for wire, inside in _nested(wires):
                parts.append(dict(base, curve=way(wire), side="inside" if inside else "outside"))
            parts += [dict(base, curve=way(wire), open=True) for wire in opened]
            continue
        if opened and kind == "contour2d":
            parts += [dict(base, curve=way(wire), open=True) for wire in opened]
            opened = []
        if opened:
            raise core.CamError(
                trn(
                    "One of the picked curves makes no closed loop, and {operation} needs the area "
                    "inside one: close it in the sketch, or follow it with Trace.",
                    "{n} of the picked curves make no closed loop, and {operation} needs the area "
                    "inside one: close it in the sketch, or follow it with Trace.",
                    len(opened),
                    operation=title,
                )
            )
        if kind != "contour2d":
            parts.append(dict(base, areas=picked.areas(), side="inside"))
            continue
        # each loop its own contour: the tool stays outside a loop, inside a loop in a loop
        wires = closed + [w for f in picked.letters for w in f.Wires]
        for wire, inside in _nested(wires):
            parts.append(
                dict(
                    base,
                    areas=[Part.Face(wire)],
                    side="inside" if inside else "outside",
                    closed=True,
                )
            )
    return parts, lost


def _nested(wires):
    """[(closed wire, does it lie inside an uneven number of the others)]."""
    import Part

    faces = [Part.Face(w) for w in wires]
    out = []
    for i, wire in enumerate(wires):
        point = wire.Vertexes[0].Point
        within = [j for j, f in enumerate(faces) if j != i and f.isInside(point, 1e-6, False)]
        out.append((wire, bool(len(within) % 2)))
    return out


def way(wire):
    """A level wire as G-code at height 0 (manufacture_side): straight pieces and arcs, in the
    order and direction it was drawn; a closed one runs anticlockwise."""
    import Part

    if not isinstance(wire, Part.Wire):
        wire = Part.Wire([wire])
    moves, at = [], None
    edges = wire.OrderedEdges
    for i, edge in enumerate(edges):
        points = _points(edge)
        if at is None and len(edges) > 1:
            after = [p for e in (edges[1],) for p in _ends(e)]
            if min((points[-1][0] - p).Length for p in after) > min(
                (points[0][0] - p).Length for p in after
            ):
                points = _back(points)
        elif at is not None and (points[-1][0] - at).Length < (points[0][0] - at).Length:
            points = _back(points)
        elif at is None and edge.Orientation == "Reversed" and not edge.isClosed():
            points = _back(points)
        for (a, _c, _turn), (b, centre, turn) in zip(points, points[1:]):
            start, end = (round(a.x, 6), round(a.y, 6), 0.0), (round(b.x, 6), round(b.y, 6), 0.0)
            if moves:
                start = moves[-1].end
            moves.append(
                leads.Move(turn or "G1", start, end, None if centre is None else centre[:2])
            )
        at = points[-1][0]
    if side.is_closed(moves):
        moves[-1].end = moves[0].start
        if side.area(moves) < 0:
            moves = side.turned_back(moves)
    first = "G0 X%.6f Y%.6f Z0.000000" % moves[0].start[:2]
    return leads.write([first] + moves)


def _points(edge):
    """[(point, the arc's centre or None, "G2" / "G3" / None)]: how each place is reached from the
    one before it."""
    kind = edge.Curve.TypeId
    a, b = edge.FirstParameter, edge.LastParameter
    if kind == "Part::GeomLine":
        return [(edge.valueAt(a), None, None), (edge.valueAt(b), None, None)]
    if kind == "Part::GeomCircle":
        centre = edge.Curve.Center
        turn = "G3" if edge.Curve.Axis.z > 0 else "G2"
        count = max(1, int(math.ceil((b - a) / math.pi - 1e-6)))  # (no arc of more than a half)
        places = [edge.valueAt(a + (b - a) * i / count) for i in range(count + 1)]
        return [(places[0], None, None)] + [(p, centre, turn) for p in places[1:]]
    return [(p, None, None) for p in edge.discretize(QuasiDeflection=0.004)]


def _back(points):
    other = {"G2": "G3", "G3": "G2", None: None}
    out = [(points[-1][0], None, None)]
    for i in range(len(points) - 1, 0, -1):
        out.append((points[i - 1][0], points[i][1], other[points[i][2]]))
    return out


def ways(edges, title):
    """The picked edges of a part or sketch, joined end to end: [(curve, height)]."""
    import Part

    out = []
    for group in Part.sortEdges(edges, JOIN) if edges else []:
        wire = Part.Wire(group)
        if wire.BoundBox.ZLength > LEVEL:
            raise core.CamError(
                tr(
                    "{operation} goes up or down along the picked edges, and Sideways Compensation is for level "
                    "ones: set it to Center (Passes tab), or pick edges at one height.",
                    operation=title,
                )
            )
        out.append((way(wire), round(wire.BoundBox.ZMin, 4)))
    return out
