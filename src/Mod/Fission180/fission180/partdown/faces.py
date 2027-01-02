# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which faces and edges of the part a Partdown name means (`plate.top`, `edges(foot.bottom)`), no Qt.

Every step that is built leaves a Trace: the surfaces its faces lie on, by the language's words (start, end, sides,
floor, walls, the piece of the sketch). A face of the part as it stands belongs to a step when a point inside
it lies on one of those surfaces. So a face is found by where it is, not by a number that changes."""

import re

import FreeCAD as App
import Part
from ..i18n import tr, trn

NEAR = 2e-4  # mm: a face lies on a surface of a step
ON = 1e-3  # mm: a point lies on an edge
TOWARD = {
    "top": App.Vector(0, 0, 1),
    "bottom": App.Vector(0, 0, -1),
    "right": App.Vector(1, 0, 0),
    "left": App.Vector(-1, 0, 0),
    "back": App.Vector(0, 1, 0),
    "front": App.Vector(0, -1, 0),
}
# (the x direction of what is placed on a face that looks a way)
ACROSS = {"top": (1, 0, 0), "bottom": (1, 0, 0), "front": (1, 0, 0), "back": (-1, 0, 0), "right": (0, 1, 0),
          "left": (0, -1, 0)}  # fmt: skip
WORDS = {"side": "sides", "wall": "walls"}


class FaceError(ValueError):
    """The faces or edges named cannot be found; the message says why."""


class Trace:
    """The surfaces a step made: `parts` {word: [face]}, `pieces` {(shape, piece name, index): [face]}, or a
    step told by the difference it made (`before`, `after`: shapes)."""

    def __init__(self, parts=None, pieces=None, before=None, after=None):
        self.parts, self.pieces = parts or {}, pieces or {}
        self.before, self.after = before, after
        self.looked = []  # [(face, the way it looked)] of flat faces that a later step tilted: `right` still means them
        self.each = []  # of a line that makes several (holes): the same as `parts` for each of them
        self.of, self.moves = [], None  # of copies: the lines they copy, and what gives the moves of the copies

    def all(self):
        if self.after is not None and not self.parts:
            old = Part.makeCompound(self.before.Faces) if self.before is not None else None
            self.parts["new"] = [f for f in self.after.Faces if old is None or not lies_on(f, old.Faces)]
        return [f for faces in self.parts.values() for f in faces]


def inside_point(face):
    """(a point inside a face, the way the face looks there)."""
    from .. import extrude

    point = extrude.interior_point(face)
    u, v = face.Surface.parameter(point)
    return point, face.normalAt(u, v)


def lies_on(face, surfaces):
    point, normal = inside_point(face)
    spot = Part.Vertex(point)
    for other in surfaces:
        box = other.BoundBox
        box.enlarge(0.01)
        if not box.isInside(point) or spot.distToShape(other)[0] > NEAR:
            continue
        try:
            u, v = other.Surface.parameter(point)
            if abs(abs(other.normalAt(u, v).dot(normal)) - 1.0) < 1e-3:
                return True
        except Exception:
            return True
    return False


def flat_way(face):
    """The way a flat face looks, or None for a curved one."""
    if type(face.Surface).__name__ != "Plane" and not _is_straight(face.Surface):
        return None
    return inside_point(face)[1]


def _is_straight(surface):
    """What becomes of a plane when a solid is resized in one direction only: a spline between four points of a plane."""
    if type(surface).__name__ != "BSplineSurface" or (surface.UDegree, surface.VDegree) != (1, 1):
        return False
    if (surface.NbUPoles, surface.NbVPoles) != (2, 2) or surface.isURational() or surface.isVRational():
        return False
    a, b, c, d = (surface.getPole(u, v) for u, v in ((1, 1), (1, 2), (2, 1), (2, 2)))
    normal = (b - a).cross(c - a)
    return normal.Length > 0 and abs((d - a).dot(normal)) <= 1e-7 * normal.Length


def _trace_of(name, traces):
    if traces.get(name) is None:
        raise FaceError(tr("{name} is not a step before this one.", name=name))
    return traces[name]


def _surfaces(term, traces):
    """The surfaces of a term's step, before its `near` and the way they look are asked."""
    trace, moves = _trace_of(term["step"], traces), moves_of(term, traces)
    word, piece, index = term.get("face"), term.get("piece"), term.get("index")
    word = WORDS.get(word, word)
    parts = trace.parts
    if index is not None and trace.moves:  # (all that one copy of a pattern has)
        found = [f for name in trace.of for f in _trace_of(name, traces).all()]
        parts, index, moves = {"all": found}, None, [_one_of(trace.moves(), index, term)] + moves
    elif index is not None:
        parts = _one_of(trace.each, index, term)
    if piece and piece.get("name"):
        if index is not None:
            raise FaceError(tr("{step} has no number of its own for a piece of its sketch.", step=term["step"]))
        surfaces = _pieces(trace, piece)
    elif word is None or word in TOWARD or word == "near":
        surfaces = trace.all() if parts is trace.parts else [f for row in parts.values() for f in row]
    elif word in parts:
        surfaces = parts[word]
    else:
        raise FaceError(tr("{step} has no faces called {face}.", step=term["step"], face=word))
    for move in moves:
        surfaces = [moved(f, move) for f in surfaces]
    return surfaces, moves


def _one_of(rows, index, term):
    from . import values

    k = int(values.number(index))
    if not 0 <= k < len(rows):
        raise FaceError(tr("{step}[{number}] is not there: there are {count} of them.", step=term["step"], number=k, count="%d" % (len(rows),)))
    return rows[k]


def moves_of(term, traces):
    """What moves the original of a copy that is named to that copy, one after the other."""
    out = []
    for copy in reversed(term.get("copy") or []):
        trace = _trace_of(copy["step"], traces)
        if not trace.moves:
            raise FaceError(tr("{step} has no copies.", step=copy["step"]))
        rows = trace.moves()
        if copy.get("index") is None and len(rows) > 1:
            raise FaceError(trn("{step} has {n} copy: a number behind it says which one.", "{step} has {n} copies: a number behind it says which one.", len(rows), step=copy["step"]))
        out.append(_one_of(rows, copy.get("index") or 0, copy))
    return out


def moved(shape, move):
    """A copy of `shape` where a pattern's move brings it: a placement, or ("mirror", point, normal)."""
    if isinstance(move, tuple):
        return shape.mirror(move[1], move[2])
    out = shape.copy()
    out.transformShape(move.toMatrix(), True)
    return out


def turned(way, moves):
    """A direction after the moves."""
    for move in moves:
        way = way - move[2] * (2 * way.dot(move[2])) if isinstance(move, tuple) else move.Rotation.multVec(way)
    return way


def _of_term(term, traces, shape):
    trace = _trace_of(term["step"], traces)
    word = WORDS.get(term.get("face"), term.get("face"))
    surfaces, moves = _surfaces(term, traces)
    names = ["Face%d" % (i + 1) for i, f in enumerate(shape.Faces) if lies_on(f, surfaces)]
    if word in TOWARD:
        way, found = TOWARD[word], []
        if turned(way, moves).dot(way) < 1.0 - 1e-6:
            raise FaceError(tr("{face} of a copy that is turned: the file does not say whether that is the {face} of the part or of "
                            "what was copied.", face=word))  # fmt: skip
        for name in names:
            looks = flat_way(shape.getElement(name))
            looks = next((old for one, old in trace.looked if lies_on(shape.getElement(name), [one])), looks)
            if looks is not None and looks.dot(way) > 1.0 - 1e-6:
                found.append((shape.getElement(name).CenterOfMass.dot(way), name))
        far = max((d for d, _n in found), default=0.0)
        names = [n for d, n in found if term.get("near") or term.get("any") or d > far - 1e-6]
    if term.get("near"):
        from . import values

        spot = Part.Vertex(App.Vector(*(values.number(c) for c in term["near"])))
        names = sorted(names, key=lambda n: shape.getElement(n).distToShape(spot)[0])[:1]
    if not names:
        raise FaceError(tr("no face of the part is left that is {face}.", face=said(term)))
    return names


def _pieces(trace, piece):
    found, wanted = [], _shapes(piece, {key[0] for key in trace.pieces})
    for (shape, name, index), faces in trace.pieces.items():
        if (wanted is not None and shape not in wanted) or name != piece["name"]:
            continue
        if piece.get("index") in (None, index):
            found += faces
    if not found:
        raise FaceError(tr("the piece {piece} of the sketch is not found.", piece=piece["name"]))
    return found


def _shapes(piece, known):
    """The names in the sketch of the shape of a piece; one of a set (`rim[2]`) is called rim_3 there."""
    name = piece.get("shape")
    if name is None or (name in known and piece.get("copy") is None):
        return None if name is None else {name}
    if piece.get("copy") is not None:
        from . import values

        return {k for k in known if re.fullmatch(r"%s_%d(_\d+)*" % (re.escape(name), values.number(piece["copy"]) + 1), k)}
    return {k for k in known if re.fullmatch(r"%s(_\d+)+" % re.escape(name), k)}


def _count(num):
    from . import values

    return int(values.number(num))


def said(term):
    piece = term.get("piece") or {}
    inner = "(%s)" % ".".join(str(v) for v in (piece.get("shape"), piece.get("name")) if v) if piece else ""
    copies = "".join("%s%s." % (c["step"], "" if c.get("index") is None else "[%s]" % _count(c["index"])) for c in term.get("copy") or [])
    own = term["step"] + ("" if term.get("index") is None else "[%s]" % _count(term["index"]))
    return copies + own + (".%s%s" % (term["face"], inner) if term.get("face") else "")


def find(terms, traces, shape):
    """The names of the faces of `shape` that a sum of faces means."""
    names = []
    for term in terms:
        names += [n for n in _of_term(term, traces, shape) if n not in names]
    return names


def one_flat(terms, traces, shape):
    """(name, face, the way it looks) of the one flat face that is named."""
    names = find(terms, traces, shape)
    if len(names) > 1:  # (one plane, in pieces: any of them)
        first = shape.getElement(names[0])
        way, d = flat_way(first), None
        if way is not None:
            d = first.CenterOfMass.dot(way)
        same = [n for n in names if way is not None and flat_way(shape.getElement(n)) is not None
                and flat_way(shape.getElement(n)).dot(way) > 1 - 1e-9
                and abs(shape.getElement(n).CenterOfMass.dot(way) - d) < 1e-6]  # fmt: skip
        if len(same) != len(names):
            raise FaceError(trn(
                "{faces} means {n} face, and one flat face is needed.",
                "{faces} means {n} faces, and one flat face is needed.",
                len(names), faces=" + ".join(said(t) for t in terms),
            ))  # fmt: skip
    face = shape.getElement(names[0])
    way = flat_way(face)
    if way is None:
        raise FaceError(tr("{faces} is not flat.", faces=" + ".join(said(t) for t in terms)))
    return names[0], face, way


def edges(spec, traces, shape):
    """The names of the edges an `edges(...)` means."""
    near = spec.get("near")
    # (with a point, `top` is any step that looks up, not the highest alone)
    between = [set(find([dict(t, any=True) for t in terms] if near else terms, traces, shape)) for terms in spec.get("between") or []]
    if not between and not near:
        raise FaceError(tr("the edges are not named by faces."))
    beside = {}
    for i, face in enumerate(shape.Faces, start=1):
        for edge in face.Edges:
            beside.setdefault(edge.hashCode(), []).append(("Face%d" % i, edge))
    found = []
    for i, edge in enumerate(shape.Edges, start=1):
        at = {name for name, other in beside.get(edge.hashCode(), []) if other.isSame(edge)}
        if len(at) < 2 or edge.Degenerated:
            continue  # (the seam of a round face)
        hit = not between or at & between[0] if len(between) < 2 else any(
            a in between[0] and b in between[1] for a in at for b in at if a != b)  # fmt: skip
        if hit:
            found.append(("Edge%d" % i, edge, at))
    for word in spec.get("only") or []:
        found = [row for row in found if _is(word, row, shape)]
    if not found:
        raise FaceError(tr("no edge of the part is left between those faces."))
    if near:
        found = [_nearest(found, near)]
    return [name for name, _edge, _at in found]


def _nearest(rows, near):
    """The one edge that a point picks: straight and round edges are hit exactly, any other goes by its middle."""
    from . import values

    point = App.Vector(*(values.number(c) for c in near))
    spot = Part.Vertex(point)
    on = [row for row in rows if type(row[1].Curve).__name__ in ("Line", "Circle") and row[1].distToShape(spot)[0] < ON]
    if len(on) > 1:
        raise FaceError(
            tr(
                "the point [{point}] lies on more than one edge: at a corner it does not say which.",
                point="%g, %g, %g" % tuple(point),
            )
        )
    return on[0] if on else min(rows, key=lambda row: (_middle(row[1]) - point).Length)


def _middle(edge):
    try:
        return edge.valueAt(edge.getParameterByLength(edge.Length / 2.0))
    except Exception:
        return edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)


def _is(word, row, shape):
    _name, edge, at = row
    straight = type(edge.Curve).__name__ in ("Line", "LineSegment")
    if word in ("straight", "circular"):
        return straight if word == "straight" else type(edge.Curve).__name__ == "Circle"
    if word in ("vertical", "horizontal"):
        along = edge.tangentAt(edge.FirstParameter)
        return straight and (abs(along.z) > 1 - 1e-6 if word == "vertical" else abs(along.z) < 1e-6)
    if word in ("convex", "concave"):
        return _bulges(edge, [shape.getElement(n) for n in sorted(at)][:2]) == (word == "convex")
    raise FaceError(tr("edges that are {kind} are not converted yet.", kind=word))


def _bulges(edge, two):
    """The part stands out at this edge (True) or has a corner there (False)."""
    u = (edge.FirstParameter + edge.LastParameter) / 2.0
    point, ways = edge.valueAt(u), []
    for face in two:
        a, b = face.Surface.parameter(point)
        ways.append(face.normalAt(a, b))
    into = ways[0].cross(edge.tangentAt(u))
    # (a small step into the first face, away from the edge)
    step = point + into * 1e-3
    if Part.Vertex(step).distToShape(two[0])[0] > 1e-4:
        step = point - into * 1e-3
    return (step - point).dot(ways[1]) < 0
