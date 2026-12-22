# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE: sketch curves and texts as an operation's geometry (Fusion takes them wherever
it takes an edge: a sign's lettering, the outline of an inlay, a line to trace).

A pick is (sketch, "EdgeN") or (text, ""): a click on one curve takes the chain it belongs to, a
click on a letter the whole text. Everything here is in a setup's coordinates."""

import FreeCAD as App

from . import manufacture_core as core
from . import manufacture_regions as regions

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
        return "gone: %s" % exc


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
                    "%s does not lie level in this setup (at right angles to the tool), so %s "
                    "cannot follow it: turn the setup (Setup > Orientation), or draw the curves "
                    "on a level plane." % (obj.Label, title)
                )
            z = round(box.ZMin, 4)
            picked = out.setdefault(z, Picked(z))
            (picked.letters if item.ShapeType == "Face" else picked.edges).append(item)
    return out, lost


def parts_of(kind, chosen, placement, title):
    """The engine's parts (manufacture_core.engine_plan) for the picked curves, and how many
    picks are gone: ([part], lost)."""
    import Part

    found, lost = collect(chosen, placement, title)
    parts = []
    for z in sorted(found, reverse=True):
        picked = found[z]
        base = {"base": [], "bottom": z, "curves": True}
        if kind in ("trace", "engrave"):
            parts.append(dict(base, areas=[picked.outline()], letters=picked.areas()))
            continue
        if kind == "slot":
            for edge in picked.edges + [e for f in picked.letters for e in f.Edges]:
                parts.append(dict(base, areas=[Part.makeCompound([edge])]))
            continue
        closed, opened = picked.loops()
        if opened:
            raise core.CamError(
                "%s of the picked curves %s no closed loop, and %s needs the area inside one: "
                "close it in the sketch, or follow it with Trace."
                % (
                    "One" if len(opened) == 1 else "%d" % len(opened),
                    "makes" if len(opened) == 1 else "make",
                    title,
                )
            )
        if kind != "contour2d":
            parts.append(dict(base, areas=picked.areas(), side="inside"))
            continue
        # each loop its own contour: the tool stays outside a loop, inside a loop in a loop
        wires = closed + [w for f in picked.letters for w in f.Wires]
        faces = [Part.Face(w) for w in wires]
        for i, face in enumerate(faces):
            inside = 0
            point = face.Vertexes[0].Point
            for j, other in enumerate(faces):
                if j != i and other.isInside(point, 1e-6, False):
                    inside += 1
            parts.append(
                dict(base, areas=[face], side="inside" if inside % 2 else "outside", closed=True)
            )
    return parts, lost
