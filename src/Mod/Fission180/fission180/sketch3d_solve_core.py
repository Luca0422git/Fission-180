# SPDX-License-Identifier: LGPL-2.1-or-later
"""The solver of 3D sketch curves: constraints and dimensions on points in space (no
FreeCAD, no Qt: unit tested). Why Fission 180 has its own, and its limits:
docs/fission180/dev/hunt-reports/sketch-3d.md.

FreeCAD's sketch solver is flat: every point of it has two coordinates. The 3D curves of a
sketch (sketch3d.py) are kept as points with three; what holds them is solved here.

A Model holds the points and the curves by point number (a line: two points; an arc: start,
middle, end; a spline's tangent handle: its fit point and one more point). A constraint is
one text, "kind|refs|dimension|label": the refs are

    p3 a point; l2 a line; a0 an arc or circle; c0 its centre; n0 the normal of its plane;
    t0s / t0e its direction at its start / end; h1 a spline's tangent handle;
    s0 a spline, s0s / s0e its start / end;
    O the sketch's origin; X Y Z its axes; XY YZ ZX its planes;
    g7 / g7:1 a line / a point of the flat sketch (by geometry id); m0 a face, edge or
    corner of the model (its place in the 3D curves' References)

(plus words of the kind itself: the sign of a distance), `dimension` names the property that
holds the value of a dimension, `label` is where its text sits.

Each constraint is a few equations that are 0 when it is met. The solver takes damped Newton
steps (Levenberg-Marquardt), which meet them all while moving the points as little as
possible. Which points may move is tried from few to many (solve): the end a dimension
moves, then all but the end it is measured from, then everything not tied.
"""

import math

import numpy

from .sketch3d_core import (
    AXIS_DIRECTIONS,
    NORMALS,
    add,
    cross,
    dot,
    length,
    mul,
    parse_spline,
    sub,
)
from .i18n import tr

ZERO = (0.0, 0.0, 0.0)
TOL = 1e-9  # mm (for a sketch of 1 mm; it grows with the sketch)
FLOOR = 1e-9  # damping that always stays: a freedom no equation feels gets no push
SMALL = 1e-4  # mm: a line this short is gone

LENGTH, DISTANCE, ANGLE, RADIUS, DIAMETER = "length", "distance", "angle", "radius", "diameter"
DIMENSIONS = (LENGTH, DISTANCE, ANGLE, RADIUS, DIAMETER)
COINCIDENT, MIDPOINT, FIX = "coincident", "midpoint", "fix"
PARALLEL, PERPENDICULAR, COLLINEAR = "parallel", "perpendicular", "collinear"
TANGENT, EQUAL, CONCENTRIC = "tangent", "equal", "concentric"
SYMMETRIC, CURVATURE = "symmetric", "curvature"
CROSSED = "x"  # among a Symmetric's refs: the start of one mirrors the end of the other
FLAGS = ("+", "-", CROSSED)
GEOMETRIC = (
    COINCIDENT,
    MIDPOINT,
    FIX,
    PARALLEL,
    PERPENDICULAR,
    COLLINEAR,
    TANGENT,
    EQUAL,
    CONCENTRIC,
    SYMMETRIC,
    CURVATURE,
)
TITLES = {
    LENGTH: tr("Length"),
    DISTANCE: tr("Distance"),
    ANGLE: tr("Angle"),
    RADIUS: tr("Radius"),
    DIAMETER: tr("Diameter"),
    COINCIDENT: tr("Coincident"),
    MIDPOINT: tr("Midpoint"),
    FIX: tr("Fix", about="constraint"),
    PARALLEL: tr("Parallel"),
    PERPENDICULAR: tr("Perpendicular"),
    COLLINEAR: tr("Collinear"),
    TANGENT: tr("Tangent"),
    EQUAL: tr("Equal"),
    CONCENTRIC: tr("Concentric"),
    SYMMETRIC: tr("Symmetry"),
    CURVATURE: tr("Curvature"),
}


class SolveError(ValueError):
    """The constraints cannot be met; `culprits`: numbers of constraints in the way."""

    def __init__(self, text, culprits=()):
        ValueError.__init__(self, text)
        self.culprits = list(culprits)


# -- the stored texts ------------------------------------------------------------------------
class Constraint:
    """One stored constraint, read."""

    def __init__(self, kind, refs, name="", label=None, driven=False):
        self.kind = kind
        self.refs = list(refs)
        self.name = name
        self.label = label  # (x, y, z) of the text from the middle of what is measured
        self.driven = driven  # shows the size, does not set it

    def text(self):
        label = "" if self.label is None else ";".join("%.6g" % v for v in self.label)
        parts = [self.kind, ",".join(self.refs), self.name, label, "driven" if self.driven else ""]
        while len(parts) > 2 and not parts[-1]:
            parts.pop()
        return "|".join(parts)

    @property
    def is_dimension(self):
        return self.kind in DIMENSIONS

    def __repr__(self):
        return "Constraint(%r)" % self.text()


def parse(text):
    """The Constraint a stored text says, or None for one that cannot be read."""
    parts = (text or "").split("|")
    if len(parts) < 2 or parts[0] not in DIMENSIONS + GEOMETRIC:
        return None
    parts += [""] * (5 - len(parts))
    label = None
    if parts[3]:
        try:
            label = tuple(float(v) for v in parts[3].split(";"))
        except ValueError:
            label = None
        if label is not None and len(label) != 3:
            label = None
    refs = [r for r in parts[1].split(",") if r]
    return Constraint(parts[0], refs, parts[2], label, parts[4] == "driven")


def _number(ref):
    """(letter, number, rest) of a ref that names a stored thing ("p12", "t0s"), or None."""
    if not ref or ref[0] not in "placntshm" or not ref[1:2].isdigit():
        return None
    end = 1
    while end < len(ref) and ref[end].isdigit():
        end += 1
    return ref[0], int(ref[1:end]), ref[end:]


_LISTS = {"p": "p", "l": "l", "a": "a", "c": "a", "n": "a", "t": "a", "s": "s", "h": "h", "m": "m"}


def renumber(texts, maps):
    """The stored constraints after some of the curves went. maps: {"p" | "l" | "a" | "s" |
    "h" | "m": {old number: new number}} (a list not given stays as it is). A constraint that
    names something gone goes too. Returns (texts, the numbers of the ones that went)."""
    out, gone = [], []
    for n, text in enumerate(texts):
        c = parse(text)
        if c is None:
            gone.append(n)
            continue
        refs = []
        for ref in c.refs:
            found = _number(ref)
            if found is None or _LISTS[found[0]] not in maps:
                refs.append(ref)
                continue
            new = maps[_LISTS[found[0]]].get(found[1])
            if new is None:
                refs = None
                break
            refs.append("%s%d%s" % (found[0], new, found[2]))
        if refs is None:
            gone.append(n)
            continue
        c.refs = refs
        out.append(c.text())
    return out, gone


# -- circles through three points ----------------------------------------------------------------
def circle(a, m, b):
    """(centre, normal) of the circle from a through m to b; the normal turns that way round
    (not of unit length). Three points on a line: None."""
    u, v = sub(m, a), sub(b, a)
    n = cross(u, v)
    d = dot(n, n)
    if d <= 1e-18 * max(1e-12, dot(u, u) * dot(v, v)):
        return None
    c = add(mul(cross(v, n), -dot(u, u)), mul(cross(u, n), dot(v, v)))
    return add(a, mul(c, -1.0 / (2.0 * d))), n


def arc_middle(centre, a, b, like):
    """The middle of the arc about `centre` from a to b, on the side of `like`."""
    r = length(sub(a, centre))
    d = sub(mul(add(a, b), 0.5), centre)
    if length(d) <= 1e-9 * max(r, 1.0):
        d = sub(like, centre)
    d = mul(d, r / max(length(d), 1e-12))
    one, other = add(centre, d), sub(centre, d)
    near = length(sub(one, like)) <= length(sub(other, like))
    return one if near else other


# -- the model ---------------------------------------------------------------------------------
class Model:
    """points [(x, y, z)]; tied: numbers of points held from outside (they never move); lines
    [(a, b)]; arcs [(a, m, b, closed)]; handles [(fit point, handle point)]; splines
    [(point numbers, closed)]; spots [(spline, place)] of each handle; constraints
    [Constraint]; values {dimension name: mm or radians}; outside {ref: ("point", p) |
    ("line", p, direction) | ("plane", p, normal) | ("surface", f) } for the refs g... and
    m... (f(point) -> (signed distance, unit normal))."""

    def __init__(
        self,
        points,
        lines=(),
        arcs=(),
        handles=(),
        constraints=(),
        values=None,
        tied=(),
        outside=None,
        splines=(),
        spots=(),
    ):
        self.points = [tuple(float(v) for v in p) for p in points]
        self.lines = list(lines)
        self.arcs = list(arcs)
        self.handles = list(handles)
        self.constraints = [parse(c) if isinstance(c, str) else c for c in constraints]
        self.values = dict(values or {})
        self.tied = set(tied)
        self.outside = dict(outside or {})
        self.splines = list(splines)
        self.spots = list(spots)

    def size(self):
        return max([1.0] + [max(abs(v) for v in p) for p in self.points])

    # -- what a ref is: (point numbers, function of their places) -----------------------------
    def point_of(self, ref):
        """(ids, f) with f(places) the point a ref names, or None."""
        if ref == "O":
            return (), lambda q: ZERO
        if ref in self.outside:
            what = self.outside[ref]
            return ((), lambda q: what[1]) if what[0] == "point" else None
        found = _number(ref)
        if found is None:
            return None
        kind, n, _rest = found
        if kind == "p" and n < len(self.points):
            return (n,), lambda q: q[0]
        if kind == "c" and n < len(self.arcs):

            def centre(q):
                got = circle(*q)
                return got[0] if got is not None else mul(q[0], 1e9)

            return tuple(self.arcs[n][:3]), centre
        return None

    def line_of(self, ref):
        """(ids, f) with f(places) = (a point, a direction) of what a ref names when it has a
        direction (a line, an axis, a handle, an arc's end), or None."""
        if ref in AXIS_DIRECTIONS:
            d = AXIS_DIRECTIONS[ref]
            return (), lambda q: (ZERO, d)
        if ref in self.outside:
            what = self.outside[ref]
            return ((), lambda q: (what[1], what[2])) if what[0] == "line" else None
        found = _number(ref)
        if found is None:
            return None
        kind, n, rest = found
        if kind == "l" and n < len(self.lines):
            return tuple(self.lines[n]), lambda q: (q[0], sub(q[1], q[0]))
        if kind == "h" and n < len(self.handles):
            return tuple(self.handles[n]), lambda q: (q[0], sub(q[1], q[0]))
        if kind in "tn" and n < len(self.arcs):

            def direction(q):
                got = circle(*q)
                if got is None:  # (straight: along its ends)
                    return q[0], sub(q[2], q[0])
                centre, normal = got
                if kind == "n":
                    return centre, normal
                at = q[0] if rest == "s" else q[2]
                return at, cross(normal, sub(at, centre))

            return tuple(self.arcs[n][:3]), direction
        return None

    def plane_of(self, ref):
        """(a point, the unit normal) of the flat thing a ref names, or None."""
        if ref in NORMALS:
            return ZERO, NORMALS[ref]
        what = self.outside.get(ref)
        if what is not None and what[0] == "plane":
            return what[1], unit(what[2])
        return None

    def arc_of(self, ref):
        found = _number(ref)
        if found is not None and found[0] == "a" and found[1] < len(self.arcs):
            return self.arcs[found[1]]
        return None

    def handle_at(self, spline, place):
        """The point number of the handle's end at a fit point, or None."""
        for (s, at), (_fit, end) in zip(self.spots, self.handles):
            if (s, at) == (spline, place):
                return end
        return None

    def bend_of(self, ref):
        """(ids, f) with f(places) = (point, unit direction, curvature vector) of a curve at
        its end: a line, an arc's end (t0s) or a spline's (s0s); None when it has none. A
        spline's needs the handles of its last two points: the last piece is then one Bezier
        curve, whose curvature its control points give."""
        found = _number(ref)
        if found is None:
            return None
        kind, n, rest = found
        if kind == "l" and n < len(self.lines):
            return tuple(self.lines[n]), lambda q: (q[0], unit(sub(q[1], q[0])), ZERO)
        if kind == "t" and n < len(self.arcs):

            def round_end(q):
                got = circle(*q)
                at = q[0] if rest == "s" else q[2]
                if got is None:
                    return at, unit(sub(q[2], q[0])), ZERO
                off = sub(got[0], at)
                return at, unit(cross(got[1], off)), mul(off, 1.0 / max(dot(off, off), 1e-18))

            return tuple(self.arcs[n][:3]), round_end
        if kind != "s" or n >= len(self.splines) or rest not in ("s", "e"):
            return None
        idx, closed = self.splines[n]
        places = list(range(len(idx)))
        if closed or len(idx) < 2:
            return None
        if rest == "e":
            places.reverse()
        h0, h1 = self.handle_at(n, places[0]), self.handle_at(n, places[1])
        if h0 is None or h1 is None:
            return None
        way = 1.0 if rest == "s" else -1.0  # (a handle's end lies ahead along the curve)
        ids = [idx[places[0]], idx[places[1]], h0, h1]
        if len(idx) > 2:
            ids.append(idx[places[2]])

        def bent(q):
            p0, p1 = q[0], q[1]
            span = length(sub(p1, p0))
            both = (span + length(sub(q[4], p1))) / 2 if len(q) > 4 else span
            a = mul(sub(q[2], p0), way)
            c2 = sub(p1, mul(sub(q[3], p1), way * span / max(both, 1e-12)))
            u = unit(a)
            across = _perpendicular_parts(sub(sub(c2, p0), a), u)
            return p0, u, mul(across, 2.0 / (3.0 * max(dot(a, a), 1e-18)))

        return tuple(ids), bent

    def points_in(self, ref):
        """The numbers of the points a ref stands on."""
        if ref[:1] == "s":
            found = _number(ref)
            if found is None or found[1] >= len(self.splines):
                return []
            got = self.bend_of(ref)
            return list(got[0]) if got is not None else list(self.splines[found[1]][0])
        for read in (self.point_of, self.line_of):
            got = read(ref)
            if got is not None:
                return list(got[0])
        arc = self.arc_of(ref)
        return list(arc[:3]) if arc is not None else []

    def value(self, c):
        try:
            return float(self.values[c.name])
        except KeyError:
            raise SolveError(tr("the value of a {dimension} is gone", dimension=TITLES[c.kind].lower()))


def unit(a):
    n = length(a)
    return mul(a, 1.0 / n) if n > 1e-12 else ZERO


def angle_between(a, b):
    return math.atan2(length(cross(a, b)), dot(a, b))


class _Eq:
    """Some equations: ids: the numbers of the points they read; f(places) -> [numbers]."""

    __slots__ = ("ids", "f", "owner")

    def __init__(self, ids, f, owner=-1):
        self.ids = tuple(ids)
        self.f = f
        self.owner = owner


def _joined(*parts):
    """One id list for several (ids, f), with a reader for each: ([ids], [g]) where g(places
    of all) gives f of its own."""
    ids, readers = [], []
    for own, f in parts:
        at = []
        for i in own:
            if i not in ids:
                ids.append(i)
            at.append(ids.index(i))
        readers.append(lambda q, f=f, at=tuple(at): f([q[k] for k in at]))
    return ids, readers


def _no(c):
    return SolveError(tr("{constraint} does not fit what it is on", constraint=TITLES[c.kind]))


def _perpendicular_parts(d, u):
    """d without its part along the unit direction u (three numbers, 0 when they are parallel)."""
    return sub(d, mul(u, dot(d, u)))


def _parallel(la, lb):
    ids, (a, b) = _joined(la, lb)
    return ids, lambda q: cross(unit(a(q)[1]), unit(b(q)[1]))


def _on_line(point, line):
    ids, (p, l) = _joined(point, line)

    def f(q):
        at, d = l(q)
        return _perpendicular_parts(sub(p(q), at), unit(d))

    return ids, f


def _same(pa, pb):
    ids, (a, b) = _joined(pa, pb)
    return ids, lambda q: sub(a(q), b(q))


def _whole_arc(arc):
    return tuple(arc[:3]), lambda q: q


def _radius(q):
    got = circle(*q)
    return length(sub(q[0], got[0])) if got is not None else 1e9


def _on_circle(point, arc):
    ids, (p, a) = _joined(point, _whole_arc(arc))

    def f(q):
        three = a(q)
        got = circle(*three)
        if got is None:
            return [1e6, 1e6]
        off = sub(p(q), got[0])
        return [dot(off, unit(got[1])), length(off) - length(sub(three[0], got[0]))]

    return ids, f


def equations(model, c, owner=-1):
    """The _Eq list of a constraint; SolveError when its refs do not fit it."""
    kind, refs = c.kind, c.refs
    first = refs[0] if refs else ""
    second = refs[1] if len(refs) > 1 else ""
    pa, pb = model.point_of(first), model.point_of(second)
    la, lb = model.line_of(first), model.line_of(second)
    arc_a, arc_b = model.arc_of(first), model.arc_of(second)
    out = []

    def eq(made):
        out.append(_Eq(made[0], made[1], owner))
        return out

    if kind == FIX:
        return out  # (its points do not move: fixed())
    if kind in (COINCIDENT, CONCENTRIC):
        if pa is not None and pb is not None:
            return eq(_same(pa, pb))
        if pa is not None and lb is not None:
            return eq(_on_line(pa, lb))
        if pa is not None and arc_b is not None:
            return eq(_on_circle(pa, arc_b))
        return _on_surface(model, c, eq)
    if kind == MIDPOINT:
        if pa is not None and lb is not None and _number(second) and second[0] == "l":
            ids, (p, l) = _joined(pa, (lb[0], lambda q: mul(add(q[0], q[1]), 0.5)))
            return eq((ids, lambda q: sub(p(q), l(q))))
        if pa is not None and arc_b is not None:
            return eq(_same(pa, (tuple(arc_b[:3]), lambda q: q[1])))
        raise _no(c)
    if kind in (PARALLEL, PERPENDICULAR):
        plane = model.plane_of(second)
        if la is not None and plane is not None:
            n = plane[1]
            along = (kind == PARALLEL) != (first[:1] == "n")  # (n: an arc's own plane)
            if along:
                return eq((la[0], lambda q: [dot(unit(la[1](q)[1]), n)]))
            return eq((la[0], lambda q: cross(unit(la[1](q)[1]), n)))
        if la is None or lb is None:
            raise _no(c)
        if kind == PARALLEL:
            return eq(_parallel(la, lb))
        ids, (a, b) = _joined(la, lb)
        return eq((ids, lambda q: [dot(unit(a(q)[1]), unit(b(q)[1]))]))
    if kind == COLLINEAR:
        if la is None or lb is None:
            raise _no(c)
        ids, (a, b) = _joined(la, lb)

        def both(q):
            (oa, da), (ob, db) = a(q), b(q)
            u = unit(db)
            return list(_perpendicular_parts(sub(oa, ob), u)) + list(
                _perpendicular_parts(sub(add(oa, da), ob), u)
            )

        return eq((ids, both))
    if kind == TANGENT:
        if la is not None and lb is not None:
            return eq(_parallel(la, lb))
        if arc_a is not None and arc_b is None:
            la, arc_b = lb, arc_a
        if la is not None and arc_b is not None:
            ids, (l, a) = _joined(la, _whole_arc(arc_b))

            def touch(q):
                at, d = l(q)
                three = a(q)
                got = circle(*three)
                if got is None:
                    return [1e6] * 3
                centre, n = got[0], unit(got[1])
                off = _perpendicular_parts(sub(at, centre), unit(d))
                r = length(sub(three[0], centre))
                return [dot(unit(d), n), dot(sub(at, centre), n), length(off) - r]

            return eq((ids, touch))
        raise _no(c)
    if kind == SYMMETRIC:
        return _symmetric(model, c, eq)
    if kind == CURVATURE:
        ba, bb = model.bend_of(first), model.bend_of(second)
        if ba is None or bb is None:
            raise _no(c)
        ids, (a, b) = _joined(ba, bb)

        def bends(q):
            (_pa, u, ka), (_pb, v, kb) = a(q), b(q)
            # (as lengths: how far the curves part within a tenth of the way to the next point)
            reach = length(sub(q[1], q[0])) ** 2 / 20.0
            return list(cross(u, v)) + list(mul(sub(ka, kb), reach))

        return eq((ids, bends))
    if kind == EQUAL:
        if arc_a is not None and arc_b is not None:
            ids, (a, b) = _joined(_whole_arc(arc_a), _whole_arc(arc_b))
            return eq((ids, lambda q: [_radius(a(q)) - _radius(b(q))]))
        if la is not None and lb is not None and first[0] == second[0] == "l":
            ids, (a, b) = _joined(la, lb)
            return eq((ids, lambda q: [length(a(q)[1]) - length(b(q)[1])]))
        raise _no(c)
    if c.driven:
        return out
    value = model.value(c)
    return eq(_measured(model, c, lambda got: [got - value]))


def _mirrored(p, about):
    """A point turned over a line (at, direction) or mirrored in a plane (at, normal, True)."""
    at, d = about[0], unit(about[1])
    off = sub(p, at)
    along = mul(d, dot(off, d))
    if len(about) > 2:
        return sub(p, mul(along, 2.0))
    return add(at, sub(mul(along, 2.0), off))


def _symmetric(model, c, eq):
    """Two points, lines or arcs that mirror each other about a line or a plane."""
    refs = [r for r in c.refs if r not in FLAGS]
    if len(refs) != 3:
        raise _no(c)
    line, plane = model.line_of(refs[2]), model.plane_of(refs[2])
    if plane is not None:
        about = ((), lambda q: (plane[0], plane[1], True))
    elif line is not None and refs[2][0] not in "tn":
        about = line
    else:
        raise _no(c)

    def pair(pa, pb):
        ids, (a, b, l) = _joined(pa, pb, about)
        eq((ids, lambda q: sub(_mirrored(a(q), l(q)), b(q))))

    one, other = model.point_of(refs[0]), model.point_of(refs[1])
    if one is not None and other is not None:
        pair(one, other)
        return eq(((), lambda q: [0.0]))
    arcs = [model.arc_of(r) for r in refs[:2]]
    if None not in arcs and arcs[0][3] and arcs[1][3]:  # two whole circles
        pair(model.point_of("c" + refs[0][1:]), model.point_of("c" + refs[1][1:]))
        ids, (a, b) = _joined(_whole_arc(arcs[0]), _whole_arc(arcs[1]))
        eq((ids, lambda q: [_radius(a(q)) - _radius(b(q))]))
        na, nb = model.line_of("n" + refs[0][1:]), model.line_of("n" + refs[1][1:])
        ids2, (a2, b2, l) = _joined(na, nb, about)

        def level(q):
            d, at = unit(a2(q)[1]), l(q)
            turned = sub(_mirrored(add(at[0], d), at), at[0])
            return cross(turned, unit(b2(q)[1]))

        return eq((ids2, level))
    if None not in arcs and not arcs[0][3] and not arcs[1][3]:
        own = [list(a[:3]) for a in arcs]
    else:
        own = [list(model.points_in(r)) for r in refs[:2] if r[0] == "l"]
    if len(own) != 2:
        raise _no(c)
    if CROSSED in c.refs:
        own[1].reverse()
    for i, j in zip(*own):
        pair(((i,), lambda q: q[0]), ((j,), lambda q: q[0]))
    return eq(((), lambda q: [0.0]))


def crossed(model, refs):
    """True when the start of refs[0] mirrors nearer to the end of refs[1] (about refs[2])."""
    own = []
    for ref in refs[:2]:
        ids = model.points_in(ref)
        if ref[0] not in "la" or len(ids) < 2:
            return False
        own.append((model.points[ids[0]], model.points[ids[-1]]))
    plane = model.plane_of(refs[2])
    if plane is not None:
        about = (plane[0], plane[1], True)
    else:
        ids, f = model.line_of(refs[2])
        about = f([model.points[i] for i in ids])
    a, b = (_mirrored(p, about) for p in own[0])
    c, d = own[1]
    straight = length(sub(a, c)) + length(sub(b, d))
    return length(sub(a, d)) + length(sub(b, c)) < straight - 1e-9


def _on_surface(model, c, eq):
    """A point (or both ends of a line) on a plane or a face."""
    first, second = c.refs[0], c.refs[1] if len(c.refs) > 1 else ""
    held = []
    if model.point_of(first) is not None:
        held = [model.point_of(first)]
    elif first[:1] == "l" and model.line_of(first) is not None:
        a, b = model.line_of(first)[0]
        held = [((a,), lambda q: q[0]), ((b,), lambda q: q[0])]
    plane = model.plane_of(second)
    what = model.outside.get(second)
    if not held or (plane is None and (what is None or what[0] != "surface")):
        raise _no(c)
    out = []
    for ids, p in held:
        if plane is not None:
            out = eq((ids, lambda q, p=p: [dot(sub(p(q), plane[0]), plane[1])]))
        else:
            out = eq((ids, lambda q, p=p: [what[1](p(q))[0]]))
    return out


def _measured(model, c, use):
    """(ids, f): use(what the dimension measures), its direction's sign taken out."""
    kind, refs = c.kind, c.refs
    if kind in (RADIUS, DIAMETER):
        arc = model.arc_of(refs[0])
        if arc is None:
            raise _no(c)
        k = 2.0 if kind == DIAMETER else 1.0
        return tuple(arc[:3]), lambda q: use(k * _radius(q))
    if kind == LENGTH:
        pa, pb = model.point_of(refs[0]), model.point_of(refs[1])
        if pa is None or pb is None:
            raise _no(c)
        ids, (a, b) = _joined(pa, pb)
        return ids, lambda q: use(length(sub(b(q), a(q))))
    signs = [-1.0 if r == "-" else 1.0 for r in refs if r in "+-"]
    names = [r for r in refs if r not in "+-"]
    if kind == ANGLE:
        la, lb = model.line_of(names[0]), model.line_of(names[1])
        plane = model.plane_of(names[1])
        if la is not None and plane is not None:
            s = signs[0] if signs else 1.0
            return la[0], lambda q: use(
                s * (math.pi / 2 - angle_between(la[1](q)[1], plane[1]))
            )
        if la is None or lb is None:
            raise _no(c)
        s = signs + [1.0, 1.0]
        ids, (a, b) = _joined(la, lb)
        return ids, lambda q: use(angle_between(mul(a(q)[1], s[0]), mul(b(q)[1], s[1])))
    # a distance: two points along an axis; a point and a line; a point (a line) and a plane
    s = signs[0] if signs else 1.0
    pa = model.point_of(names[0])
    if len(names) == 3:
        pb, d = model.point_of(names[1]), AXIS_DIRECTIONS.get(names[2])
        if pa is None or pb is None or d is None:
            raise _no(c)
        ids, (a, b) = _joined(pa, pb)
        return ids, lambda q: use(s * dot(sub(b(q), a(q)), d))
    if pa is None:
        raise _no(c)
    plane = model.plane_of(names[1])
    if plane is not None:
        return pa[0], lambda q: use(s * dot(sub(pa[1](q), plane[0]), plane[1]))
    what = model.outside.get(names[1])
    if what is not None and what[0] == "surface":
        return pa[0], lambda q: use(s * what[1](pa[1](q))[0])
    lb = model.line_of(names[1])
    if lb is None:
        raise _no(c)
    ids, (p, l) = _joined(pa, lb)

    def off(q):
        at, d = l(q)
        return use(length(_perpendicular_parts(sub(p(q), at), unit(d))))

    return ids, off


def measure(model, c):
    """What a dimension measures now (mm or radians)."""
    ids, f = _measured(model, c, lambda got: got)
    return f([model.points[i] for i in ids])


def side(model, refs):
    """"+" or "-": the way a distance or an angle to a plane runs now (kept in its refs)."""
    kind = ANGLE if model.line_of(refs[0]) is not None else DISTANCE
    return "-" if measure(model, Constraint(kind, list(refs) + ["+"])) < 0 else "+"


def rays(model, refs):
    """The signs that make an angle between two lines the one at the corner they share; for lines
    that share none, the smaller one."""
    lines = [model.line_of(r) for r in refs]
    ids = [line[0] for line in lines]
    if all(len(i) == 2 for i in ids):
        for s1, i in (("+", ids[0][0]), ("-", ids[0][1])):
            for s2, j in (("+", ids[1][0]), ("-", ids[1][1])):
                if i == j or length(sub(model.points[i], model.points[j])) <= 1e-6:
                    return [s1, s2]
    d1, d2 = (f([model.points[i] for i in own])[1] for own, f in lines)
    return ["+", "+" if dot(d1, d2) >= 0 else "-"]


# -- solving --------------------------------------------------------------------------------------
class _System:
    def __init__(self, model, eqs, free, scale):
        self.eqs = eqs
        self.free = list(free)
        self.column = {i: 3 * k for k, i in enumerate(self.free)}
        self.step = 1e-6 * max(1.0, scale)
        self.scale = scale

    def residual(self, points):
        out = []
        for eq in self.eqs:
            out.extend(eq.f([points[i] for i in eq.ids]))
        return numpy.array(out, dtype=float)

    def jacobian(self, points):
        rows = []
        h = self.step
        width = 3 * len(self.free)
        for eq in self.eqs:
            places = [points[i] for i in eq.ids]
            block = None
            for k, i in enumerate(eq.ids):
                at = self.column.get(i)
                if at is None:
                    continue
                keep = places[k]
                for axis in range(3):
                    p = list(keep)
                    p[axis] = keep[axis] + h
                    places[k] = tuple(p)
                    up = eq.f(places)
                    p[axis] = keep[axis] - h
                    places[k] = tuple(p)
                    down = eq.f(places)
                    if block is None:
                        block = numpy.zeros((len(up), width))
                    block[:, at + axis] = [(a - b) / (2 * h) for a, b in zip(up, down)]
                places[k] = keep
            if block is None:
                block = numpy.zeros((len(eq.f(places)), width))
            rows.append(block)
        return numpy.vstack(rows) if rows else numpy.zeros((0, width))


def _scaled(r, J):
    """Rows made comparable: how far (mm) a point has to go to meet each."""
    norm = numpy.sqrt((J * J).sum(axis=1)) if J.shape[1] else numpy.zeros(len(r))
    k = numpy.where(norm > 1e-7, 1.0 / numpy.maximum(norm, 1e-7), 1.0)
    return r * k, J * k[:, None], k


def _iterate(system, points, limit=60):
    """The points moved until every equation is 0, or None."""
    points = list(points)
    tol = TOL * max(1.0, system.scale)
    damp = 1e-4
    r = system.residual(points)
    slow = 0  # rounds that hardly got nearer: it settles where the equations are not met
    for _round in range(limit):
        J = system.jacobian(points)
        rs, Js, k = _scaled(r, J)
        worst = float(numpy.abs(rs).max()) if len(rs) else 0.0
        if worst <= tol:
            return points
        if not J.shape[1] or not numpy.isfinite(worst):
            return None
        # (the normal equations, not singular values: ten times quicker, asked at every mouse
        # move; what they lose in digits the next round makes good)
        cost = float(rs @ rs)
        normal, pull = Js.T @ Js, Js.T @ rs
        one = numpy.eye(len(pull))
        better = False
        for _try in range(12):
            move = -numpy.linalg.solve(normal + max(damp * min(1.0, cost), FLOOR) * one, pull)
            far = float(numpy.abs(move).max())
            most = 2.0 * max(system.scale, worst)
            if far > most:
                move *= most / far
            trial = list(points)
            for i, at in system.column.items():
                p = points[i]
                trial[i] = tuple(p[j] + float(move[at + j]) for j in range(3))
            r_new = system.residual(trial)
            cost_new = float(((r_new * k) ** 2).sum())
            if cost_new < cost * (1 - 1e-6):
                better = True
                break
            damp = max(damp, 1e-9) * 8.0
            if float(numpy.abs(move).max()) < tol * 1e-3:
                break
        if not better:
            return None
        slow = slow + 1 if cost_new > 0.9 * cost else 0
        if slow >= 6:
            return None
        points, r = trial, r_new
        damp = max(damp * 0.05, 1e-12)
    return None


def _nearest(system, start, points, rounds):
    """Of the ways the equations are met near `points`, the one with the points nearest to
    where they were (`start`): the steps to a solution end a little aside of it."""
    at = [(i, column) for i, column in system.column.items()]

    def away(places):
        out = numpy.zeros(3 * len(at))
        for i, column in at:
            out[column : column + 3] = sub(start[i], places[i])
        return out

    d = away(points)
    for _round in range(rounds):
        J = system.jacobian(points)
        if not J.size:
            return points
        normal = J.T @ J
        held = numpy.linalg.solve(normal + FLOOR * numpy.eye(len(d)), normal @ d)
        step = d - held  # (what no equation feels)
        if float(numpy.abs(step).max()) <= 1e-7 * max(1.0, system.scale):
            return points
        trial = list(points)
        for i, column in at:
            trial[i] = add(points[i], tuple(float(v) for v in step[column : column + 3]))
        trial = _iterate(system, trial, 15)
        if trial is None:
            return points
        d_new = away(trial)
        if float(d_new @ d_new) >= float(d @ d) * (1 - 1e-9):
            return points
        points, d = trial, d_new
    return points


def _jiggled(points, free, amount):
    """The free points moved a little, each its own way, always the same (a corner bent off a
    straight line has no way it prefers: the solver must be pushed off it)."""
    out = list(points)
    for k, i in enumerate(free):
        a = 1.0 + 2.399963 * (k + 1)
        d = (math.cos(a), math.sin(a), 0.5 * math.cos(2.1 * a))
        out[i] = add(points[i], mul(d, amount))
    return out


def fixed(model):
    """The points that never move: tied ones and those a Fix holds."""
    out = set(model.tied)
    for c in model.constraints:
        if c.kind == FIX:
            for ref in c.refs:
                out.update(model.points_in(ref))
    return out


def _all_equations(model):
    out = []
    for n, c in enumerate(model.constraints):
        out += equations(model, c, n)
    for a, m, b, closed in model.arcs:
        if not closed and m not in model.tied:
            # an arc's middle point stays in the middle: it has no freedom of its own
            out.append(
                _Eq(
                    (a, m, b),
                    lambda q: [length(sub(q[1], q[0])) - length(sub(q[2], q[1]))],
                )
            )
    return out


def points_felt(model):
    """The numbers of the points an equation is about: solve() put them where they are."""
    return {i for eq in _all_equations(model) for i in eq.ids}


def _groups(model, eqs, held):
    """The points (not held) tied together by equations: [set]."""
    parent = {}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for eq in eqs:
        ids = [i for i in eq.ids if i not in held]
        for i in ids:
            parent.setdefault(i, i)
        for i in ids[1:]:
            parent[root(i)] = root(ids[0])
    groups = {}
    for i in parent:
        groups.setdefault(root(i), set()).add(i)
    return sorted(groups.values(), key=min)


def _off(eqs, points, scale):
    """The equations that are not met."""
    tol = TOL * max(1.0, scale) * 10
    return [eq for eq in eqs if max(abs(v) for v in eq.f([points[i] for i in eq.ids])) > tol]


def _movers(model, wrong, points):
    """[sets of points to try to move, few first] for the constraints that are not met: the
    end a thing was drawn to moves, what it is measured from stays."""
    ends, anchors = set(), set()
    for owner in {eq.owner for eq in wrong if eq.owner >= 0}:
        c = model.constraints[owner]
        own = [model.points_in(r) for r in c.refs]
        own = [ids for ids in own if ids]
        if not own:
            continue
        if c.kind in (RADIUS, DIAMETER):
            ends.update(own[0])  # the arc changes, the lines it joins stay
            continue
        if c.kind == CURVATURE:
            # the spline's handles turn and stretch, its points stay
            fits = {i for idx, _closed in model.splines for i in idx}
            ends.update(i for r in c.refs[:1] for i in model.points_in(r) if i not in fits)
            continue
        if c.kind == SYMMETRIC:
            second = model.points_in(c.refs[1])  # it goes where the first one mirrors to
            ends.update(second)
            anchors.update(i for r in (c.refs[0], c.refs[2]) for i in model.points_in(r))
            continue
        if c.kind in (COINCIDENT, MIDPOINT, DISTANCE) and model.point_of(c.refs[0]) is not None:
            if own[0] == model.points_in(c.refs[0]) and len(own) > 1 and len(own[-1]) > 1:
                own = own[1:] + own[:1]  # a point put on a line or an arc: the point goes there
        last = own[-1]
        if len(own) == 1:
            anchors.update(last[:-1])
        elif len(last) == 1:
            anchors.update(i for ids in own[:-1] for i in ids if i not in last)
        else:
            anchors.update(i for ids in own[:-1] for i in ids if i not in last[-1:])
        ends.add(last[-1])
    anchors -= ends
    return ends, anchors


def _shrunk(model, before, after):
    """Lines and arcs that had a size and have none now."""
    out = []
    for name, curves in (("line", model.lines), ("arc", [arc[:3] for arc in model.arcs])):
        for n, ids in enumerate(curves):
            was = length(sub(before[ids[0]], before[ids[-1]]))
            now = length(sub(after[ids[0]], after[ids[-1]]))
            if was > SMALL and now < max(SMALL, was * 1e-5):
                out.append((name, n))
    return out


def _long_way(three, points):
    """True for an arc of more than half a turn."""
    a, m, b = (points[i] for i in three)
    got = circle(a, m, b)
    middle = mul(add(a, b), 0.5)
    return got is not None and dot(sub(m, middle), sub(got[0], middle)) > 0


def _turned_back(model, before, after):
    """True when a line that ran smoothly into an arc now runs back over it (a fillet larger
    than its line): the equations are met, the shape is not what was drawn."""
    for c in model.constraints:
        if c.kind != TANGENT:
            continue
        la, lb = model.line_of(c.refs[0]), model.line_of(c.refs[1])
        if la is None or lb is None:
            continue
        ids, (a, b) = _joined(la, lb)

        def way(points):
            q = [points[i] for i in ids]
            return dot(unit(a(q)[1]), unit(b(q)[1]))

        was = way(before)
        if abs(was) <= 1 - 1e-6:
            continue  # (not tangent until now)
        if was * way(after) < 0:
            return True
        # or both turned round: the line reversed and the arc going the long way
        line, end = sorted(c.refs, key=lambda r: r[0] != "l")
        arc = _number(end)
        if line[0] == "l" and arc is not None and arc[0] == "t":
            ends = model.lines[_number(line)[1]]
            then, now = (sub(q[ends[1]], q[ends[0]]) for q in (before, after))
            three = model.arcs[arc[1]][:3]
            if dot(then, now) < 0 and _long_way(three, before) != _long_way(three, after):
                return True
    return False


def _spoilt(model, before, after):
    return bool(_shrunk(model, before, after)) or _turned_back(model, before, after)


def _solve_group(model, eqs, group, points, scale, quick=False):
    """The points of one group moved until its equations are met; None when they cannot be."""
    wrong = _off(eqs, points, scale)
    if not wrong:
        return points
    ends, anchors = _movers(model, wrong, points) if not quick else (set(), set())
    tries = []
    for free in (ends & group, group - anchors, group):
        if free and free not in tries:
            tries.append(free)
    for free in tries:
        free = sorted(free)
        system = _System(model, eqs, free, scale)
        pushes = (0.0,) if quick or len(free) < len(group) else (0.0, 1e-3, 0.05, 0.3)
        for push in pushes:
            start = _jiggled(points, free, push * scale) if push else points
            try:
                got = _iterate(system, start)
            except (ArithmeticError, numpy.linalg.LinAlgError):
                got = None
            if got is not None and not _spoilt(model, points, got):
                near = _nearest(system, points, got, 2 if quick else 8)
                return got if _spoilt(model, points, near) else near
    return None


def _with_own(groups, eqs):
    """[(group, its equations, in their order)]: read once, whatever the number of groups."""
    of = {i: n for n, group in enumerate(groups) for i in group}
    own = [[] for _group in groups]
    for eq in eqs:
        for n in {of[i] for i in eq.ids if i in of}:
            own[n].append(eq)
    return list(zip(groups, own))


def _solve_once(model, points, quick=False):
    """quick: one try from where the points are, for a drag (asked at every mouse move)."""
    held = fixed(model)
    eqs = _all_equations(model)
    scale = model.size()
    points = list(points)
    for eq in _off([e for e in eqs if all(i in held for i in e.ids)], points, scale):
        raise SolveError(tr("held points are in the way"), [eq.owner])
    for group, own in _with_own(_groups(model, eqs, held), eqs):
        got = _solve_group(model, own, group, points, scale, quick)
        if got is None:
            raise SolveError(
                tr("the constraints cannot all be met"), sorted({eq.owner for eq in own} - {-1})
            )
        points = got
    return points


def solve(model):
    """The points where every constraint is met, as near as can be to where they are. Raises
    SolveError. A dimension that jumps far is walked there in steps."""
    if not model.constraints:
        return list(model.points)
    try:
        return _solve_once(model, model.points)
    except SolveError as exc:
        first = exc
    wanted = dict(model.values)
    start = {}
    for c in model.constraints:
        if c.is_dimension and not c.driven:
            try:
                start[c.name] = measure(model, c)
            except (SolveError, ArithmeticError):
                pass
    if all(abs(wanted[n] - v) <= 1e-9 for n, v in start.items()):
        raise first
    try:
        for steps in (6, 30):
            points = list(model.points)
            try:
                for k in range(1, steps + 1):
                    for name, v in start.items():
                        model.values[name] = v + (wanted[name] - v) * k / steps
                    points = _solve_once(model, points)
                return points
            except SolveError:
                continue
    finally:
        model.values = wanted
    raise first


def rank(model, points, without=(), within=None):
    """How many of the points' freedoms the constraints take (without: numbers left out;
    within: only those of the points joined to these)."""
    held = fixed(model)
    total = 0
    eqs = [eq for eq in _all_equations(model) if eq.owner not in without or eq.owner < 0]
    scale = model.size()
    for group, own in _with_own(_groups(model, eqs, held), eqs):
        if within is not None and not within & group:
            continue
        J = _System(model, own, sorted(group), scale).jacobian(points)
        _r, J, _k = _scaled(numpy.zeros(J.shape[0]), J)
        if J.size:
            s = numpy.linalg.svd(J, compute_uv=False)
            total += int((s > 1e-6 * max(1.0, s[0])).sum())
    return total


def freedom(model, points=None):
    """How many ways the curves can still move (0: fully constrained)."""
    points = points if points is not None else model.points
    used = set()
    for ids in [list(p) for p in model.lines] + [list(a[:3]) for a in model.arcs]:
        used.update(ids)
    used.update(i for idx, _closed in model.splines for i in idx)
    used.update(h[1] for h in model.handles)
    for c in model.constraints:
        for ref in c.refs:
            used.update(model.points_in(ref))
    free = used - fixed(model)
    return max(0, 3 * len(free) - rank(model, points))


OK, CONFLICT, REDUNDANT = "ok", "conflict", "redundant"


class Verdict:
    """What a new constraint does: OK (points: where everything goes), CONFLICT (it cannot be
    met with the others) or REDUNDANT (they say it already); culprits: their numbers."""

    def __init__(self, what, points=None, culprits=()):
        self.what = what
        self.points = points
        self.culprits = list(culprits)


def judge(model, new):
    """What the constraint `new` does in the model (which does not hold it yet)."""
    old = model.constraints
    held = fixed(model)
    number = len(old)
    try:
        model.constraints = old + [new]
        try:
            points = solve(model)
        except SolveError:
            return Verdict(CONFLICT, None, _in_the_way(model, new, number))
        if new.kind == FIX:
            own = {i for r in new.refs for i in model.points_in(r)}
            return Verdict(REDUNDANT if own <= held else OK, points)
        # (what is not joined to the new one is the same with it and without it)
        own = {i for r in new.refs for i in model.points_in(r)}
        joined = set()
        for group in _groups(model, _all_equations(model), held):
            if own & group:
                joined |= group
        whole = rank(model, points, within=joined)
        if whole > rank(model, points, (number,), joined):
            return Verdict(OK, points)
        culprits = []
        for j, c in enumerate(old):
            if c.kind == FIX or c.driven:
                continue
            if not joined & {i for r in c.refs for i in model.points_in(r)}:
                continue
            if rank(model, points, (j,), joined) > rank(model, points, (j, number), joined):
                culprits.append(j)
        return Verdict(REDUNDANT, points, culprits)
    finally:
        model.constraints = old


def _in_the_way(model, new, number):
    """The constraints without which the new one can be met (each taken out in turn)."""
    old = model.constraints[:number]
    near = _near(model, old, new)
    out = []
    for j in near[:14]:
        model.constraints = [c for k, c in enumerate(old) if k != j] + [new]
        try:
            _solve_once(model, model.points)
            out.append(j)
        except SolveError:
            pass
    return sorted(out) or sorted(near[:4])


def in_the_way(model, number):
    """The constraints that keep constraint `number` (its new value) from being met."""
    all_of = model.constraints
    new = all_of[number]
    others = [n for n in range(len(all_of)) if n != number]
    try:
        model.constraints = [all_of[n] for n in others] + [new]
        return [others[k] for k in _in_the_way(model, new, len(others))]
    finally:
        model.constraints = all_of


def _near(model, old, new):
    """The constraints joined to `new` through shared points, nearest first."""
    reach = {i for r in new.refs for i in model.points_in(r)}
    left = {j: {i for r in c.refs for i in model.points_in(r)} for j, c in enumerate(old)}
    out = []
    while True:
        found = [j for j in sorted(left) if left[j] & reach]
        if not found:
            return out
        for j in found:
            out.append(j)
            reach |= left.pop(j)


def drag(model, moves, start=None):
    """The points after some are put at new places ({number: place}) and the rest follow the
    constraints. A point that cannot go there goes as near as the constraints let it. A point
    that is tied or fixed stays. start: where the solve starts for all the points (a spline's
    handle goes along with its point). Returns the points, or None when there is no way."""
    held = fixed(model)
    moves = {i: p for i, p in moves.items() if i not in held}
    if not moves:
        return None
    keep_points, keep_tied = model.points, model.tied
    start = [
        p if i in held else q for i, (p, q) in enumerate(zip(model.points, start or model.points))
    ]
    for i, p in moves.items():
        start[i] = tuple(p)
    try:
        model.points = start
        for tied in (set(keep_tied) | set(moves), keep_tied):
            model.tied = tied
            try:
                got = _solve_once(model, start, quick=True)
            except SolveError:
                continue
            if not _spoilt(model, keep_points, got):
                return got
        return None
    finally:
        model.points, model.tied = keep_points, keep_tied


# -- what a dimension looks like ------------------------------------------------------------------------
def _square_to(d, prefer=((0.0, 0.0, 1.0), (1.0, 0.0, 0.0))):
    """A unit direction square to d."""
    for other in prefer:
        side = cross(d, other)
        if length(side) > 1e-6 * max(1e-12, length(d)):
            return unit(side)
    return (1.0, 0.0, 0.0)


def _closest(la, lb):
    """The point halfway between where two lines come nearest to each other."""
    (a, u), (b, v) = la, lb
    w = sub(a, b)
    uu, uv, vv = dot(u, u), dot(u, v), dot(v, v)
    den = uu * vv - uv * uv
    if den <= 1e-12 * max(1e-12, uu * vv):
        return a
    s = (uv * dot(v, w) - vv * dot(u, w)) / den
    t = (uu * dot(v, w) - uv * dot(u, w)) / den
    return mul(add(add(a, mul(u, s)), add(b, mul(v, t))), 0.5)


def layout(model, c):
    """(lines, text place, middle) of a dimension: polylines and the point its text stands at.
    c.label (from the middle of what is measured) moves the text and the lines with it."""
    at = [model.points[i] for i in range(len(model.points))]

    def read(got):
        return got[1]([at[i] for i in got[0]])

    names = [r for r in c.refs if r not in "+-"]
    signs = [-1.0 if r == "-" else 1.0 for r in c.refs if r in "+-"] + [1.0, 1.0]
    if c.kind in (RADIUS, DIAMETER):
        three = [at[i] for i in model.arc_of(names[0])[:3]]
        centre = circle(*three)[0]
        rim = three[1]
        start = sub(mul(centre, 2.0), rim) if c.kind == DIAMETER else centre
        middle = mul(add(start, rim), 0.5)
        text = add(middle, c.label) if c.label else middle
        lines = [[start, rim]]
        if c.label:
            lines.append([middle, text])
        return lines, text, middle
    if c.kind == ANGLE:
        la = read(model.line_of(names[0]))
        other = model.line_of(names[1])
        if other is not None:
            lb = read(other)
            u, v = unit(mul(la[1], signs[0])), unit(mul(lb[1], signs[1]))
            corner = _closest(la, lb) if names[1] not in AXIS_DIRECTIONS else la[0]
        else:
            u = unit(la[1])
            n = model.plane_of(names[1])[1]
            corner = la[0]
            v = unit(sub(u, mul(n, dot(u, n))))
            if length(v) < 0.5:
                v = _square_to(n)
        reach = length(c.label) if c.label else 0.35 * length(la[1])
        turn = angle_between(u, v)
        side = unit(sub(v, mul(u, dot(u, v))))
        arc = [
            add(
                corner,
                mul(
                    add(mul(u, math.cos(turn * k / 16)), mul(side, math.sin(turn * k / 16))),
                    reach,
                ),
            )
            for k in range(17)
        ]
        lines = [arc]
        if other is None or names[1] in AXIS_DIRECTIONS:
            lines.append([corner, add(corner, mul(v, reach * 1.15))])
        return lines, arc[8], corner
    a = read(model.point_of(names[0]))
    if c.kind == LENGTH or len(names) == 3:
        b = read(model.point_of(names[1]))
        if len(names) == 3:
            d = AXIS_DIRECTIONS[names[2]]
            corner = add(a, mul(d, dot(sub(b, a), d)))
        else:
            corner = b
    else:
        plane, line = model.plane_of(names[1]), model.line_of(names[1])
        what = model.outside.get(names[1])
        if plane is not None:
            b = sub(a, mul(plane[1], dot(sub(a, plane[0]), plane[1])))
        elif line is not None:
            base, d = read(line)
            b = add(base, mul(unit(d), dot(sub(a, base), unit(d))))
        else:
            away, n = what[1](a)
            b = sub(a, mul(n, away))
        corner = b
    along = sub(corner, a)
    middle = mul(add(a, corner), 0.5)
    offset = c.label
    if not offset:
        offset = mul(_square_to(along), 0.15 * length(along))
    u = unit(along)
    out = sub(offset, mul(u, dot(offset, u)))
    lines = [[add(a, out), add(corner, out)], [a, add(a, out)], [corner, add(corner, out)]]
    if length(sub(corner, b)) > 1e-9:
        lines.append([corner, b])
    return lines, add(middle, offset), middle


# constraint signs: polylines in a square from -0.5 to 0.5 (Fission 180's own drawing)
def _ring(cx, cy, r, n=12):
    return [
        (cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n))
        for k in range(n + 1)
    ]


SIGNS = {
    COINCIDENT: [_ring(0, 0, 0.3), [(-0.45, 0), (0.45, 0)]],
    MIDPOINT: [[(-0.45, -0.3), (0.45, -0.3), (0, 0.4), (-0.45, -0.3)]],
    FIX: [
        [(-0.35, -0.45), (0.35, -0.45), (0.35, 0.05), (-0.35, 0.05), (-0.35, -0.45)],
        [(-0.2, 0.05), (-0.2, 0.35), (0, 0.45), (0.2, 0.35), (0.2, 0.05)],
    ],
    PARALLEL: [[(-0.35, -0.4), (0.05, 0.4)], [(-0.05, -0.4), (0.35, 0.4)]],
    PERPENDICULAR: [[(-0.4, -0.4), (0.4, -0.4)], [(0, -0.4), (0, 0.4)]],
    COLLINEAR: [[(-0.45, -0.3), (-0.05, 0.0)], [(0.05, 0.08), (0.45, 0.38)]],
    TANGENT: [_ring(0, -0.12, 0.3), [(-0.45, 0.18), (0.45, 0.18)]],
    EQUAL: [[(-0.35, 0.15), (0.35, 0.15)], [(-0.35, -0.15), (0.35, -0.15)]],
    CONCENTRIC: [_ring(0, 0, 0.42), _ring(0, 0, 0.18)],
    SYMMETRIC: [[(0, -0.45), (0, 0.45)], [(-0.15, 0.3), (-0.42, 0), (-0.15, -0.3)],
                [(0.15, 0.3), (0.42, 0), (0.15, -0.3)]],
    CURVATURE: [[(-0.45, -0.3), (-0.2, 0.15), (0.2, 0.15), (0.45, -0.3)], [(-0.45, 0.35), (0.45, 0.35)]],
}


def sign_place(model, c):
    """The point a constraint's sign stands beside: the middle of the first curve it is on."""
    for ref in c.refs:
        ids = model.points_in(ref)
        if ref[0] == "t" and ids:
            return model.points[ids[0] if ref[-1] == "s" else ids[2]]
    for ref in c.refs:
        ids = model.points_in(ref)
        if ref[0] == "a" and ids:
            return model.points[ids[1]]
        if ids:
            total = (0.0, 0.0, 0.0)
            for i in ids:
                total = add(total, model.points[i])
            return mul(total, 1.0 / len(ids))
    return ZERO


# -- rounding a corner -----------------------------------------------------------------------------
def fillet(corner, a, b, radius):
    """(start on the line corner-a, middle, end on the line corner-b, centre) of the arc of
    `radius` that rounds the corner between two lines. ValueError with a plain reason."""
    da, db = sub(a, corner), sub(b, corner)
    la, lb = length(da), length(db)
    if la <= SMALL or lb <= SMALL:
        raise ValueError(tr("one of the lines has no length."))
    ua, ub = unit(da), unit(db)
    angle = angle_between(ua, ub)
    if angle < 1e-6 or math.pi - angle < 1e-6:
        raise ValueError(tr("the two lines run in one line: there is no corner to round."))
    if radius <= 0:
        raise ValueError(tr("the radius must be more than 0."))
    back = radius / math.tan(angle / 2)
    most = min(la, lb) * math.tan(angle / 2)
    if back >= min(la, lb) - SMALL:
        raise ValueError(tr("the radius must be less than {most} mm here.", most="%.4g" % most))
    half = unit(add(ua, ub))
    centre = add(corner, mul(half, radius / math.sin(angle / 2)))
    middle = add(centre, mul(half, -radius))
    return add(corner, mul(ua, back)), middle, add(corner, mul(ub, back)), centre


# -- typed values while drawing ----------------------------------------------------------------------
def direction(plane, angle, rise=0.0):
    """The unit direction at `angle` from the plane's first axis in the plane and `rise` out
    of it (radians)."""
    from .sketch3d_core import AXES

    u, v = AXES[plane]
    n = NORMALS[plane]
    flat = add(mul(u, math.cos(angle)), mul(v, math.sin(angle)))
    return add(mul(flat, math.cos(rise)), mul(n, math.sin(rise)))


def angles(plane, d):
    """(angle in the plane, rise out of it) of a direction: direction() turned round."""
    from .sketch3d_core import AXES

    u, v = AXES[plane]
    x, y, z = dot(d, u), dot(d, v), dot(d, NORMALS[plane])
    flat = math.hypot(x, y)
    if flat <= 1e-12 * max(1.0, abs(z)):
        return 0.0, math.copysign(math.pi / 2, z) if z else 0.0
    return math.atan2(y, x), math.atan2(z, flat)


def spline_handles(texts):
    """[(spline, place among its points, handle point)] from the stored "2:0:7"."""
    out = []
    for text in texts:
        try:
            s, at, p = (int(v) for v in text.split(":"))
        except ValueError:
            continue
        out.append((s, at, p))
    return out


def handle_pairs(splines, handles):
    """[(fit point, handle point)] of the stored handles (a broken one: its own point twice)."""
    out = []
    for s, at, p in handles:
        idx = parse_spline(splines[s]) if s < len(splines) else []
        out.append((idx[at] if at < len(idx) else p, p))
    return out


def spline_tangents(points, closed, handles):
    """(parameters, tangents, flags) for an interpolated spline through `points` with tangent
    handles {place: handle point}: the handle ends a third of the way to the next point
    along the curve, as a Bezier handle does, so its length says how far the curve follows it."""
    n = len(points)
    u = [0.0]
    pairs = list(zip(points, points[1:])) + ([(points[-1], points[0])] if closed else [])
    for a, b in pairs:
        u.append(u[-1] + max(length(sub(b, a)), 1e-9))
    tangents, flags = [], []
    for i in range(n):
        spans = []
        if i + 1 < len(u):
            spans.append(u[i + 1] - u[i])
        if i > 0:
            spans.append(u[i] - u[i - 1])
        elif closed:
            spans.append(u[-1] - u[-2])
        got = handles.get(i)
        d = sub(got, points[i]) if got is not None else ZERO
        good = got is not None and length(d) > 1e-9
        tangents.append(mul(d, 3.0 * len(spans) / sum(spans)) if good else ZERO)
        flags.append(good)
    return u, tangents, flags
