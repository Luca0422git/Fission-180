# SPDX-License-Identifier: LGPL-2.1-or-later
"""What AutoConstrain proposes for a sketch (sketch_autoconstrain.py), without FreeCAD: pure
Python, unit tested.

Fusion's AutoConstrain (Autodesk help "Automatically constrain and dimension your sketch")
reads the drawing, and offers results that each say how many constraints and dimensions they
add and whether the sketch is fully constrained then; a datum (a point) is what positions are
measured from; Modify Geometry lets curves move by up to a tolerance. How Fusion picks its
relations is not published: the rules here are Fission 180's own.

relations() reads what the drawing already looks like (ends that meet, level and upright
lines, smooth joints, equal radii, holes in a row, both halves alike) and dimensions() lists the
sizes and places that are left, best first. Neither knows what the solver will accept: the
caller tries them in this order and keeps the ones that take freedom away.

A relation or dimension is a Candidate: `args` for Sketcher.Constraint, `instead` other args to
try when the sketch does not take them, and `drops` older relations it says better.
Curves: dicts {"id", "kind" (line, circle, arc, point, other), "pts" {1 start, 2 end, 3 centre},
"r", "out" {1, 2: unit direction the curve leaves that end}, "construction", "fixed", "helper"}.
The origin is point (-1, 1), the axes are curves -1 and -2, projected curves -3 and on.
"""

import math
from .i18n import tjoin, tr, trn

ORIGIN = (-1, 1)
H_AXIS, V_AXIS = -1, -2

SIZES, DATUM, SYMMETRIC = "sizes", "datum", "symmetric"
STYLES = (SIZES, SYMMETRIC, DATUM)
TITLES = {
    SIZES: tr("Sizes, then places"),
    DATUM: tr("Measured from the datum"),
    SYMMETRIC: tr("Symmetric"),
}
DIMENSIONS = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle")
ZERO = 1e-7


class Candidate:
    def __init__(self, args, instead=(), drops=()):
        self.args = tuple(args)
        self.instead = [tuple(a) for a in instead]
        self.drops = [tuple(d) for d in drops]

    @property
    def dimension(self):
        return self.args[0] in DIMENSIONS

    def __repr__(self):
        return "Candidate%r" % (self.args,)


class Groups:
    """Union-find."""

    def __init__(self):
        self.up = {}

    def of(self, x):
        self.up.setdefault(x, x)
        root = x
        while self.up[root] != root:
            root = self.up[root]
        while self.up[x] != root:
            self.up[x], x = root, self.up[x]
        return root

    def same(self, a, b):
        return self.of(a) == self.of(b)

    def join(self, a, b):
        """True when they were apart."""
        a, b = self.of(a), self.of(b)
        if a == b:
            return False
        self.up[b] = a
        return True


def slots(args):
    """The places in `args` that hold a curve's number."""
    kind, n = args[0], len(args)
    if kind in ("Radius", "Diameter", "Block") or (kind in ("Horizontal", "Vertical") and n == 2):
        return (1,)
    if kind == "Distance" and n == 3:
        return (1,)
    if n == 3:  # two whole curves (Parallel, Perpendicular, Equal, Tangent)
        return (1, 2)
    if kind == "Symmetric":
        return (1, 3, 5)
    return (1, 3)


def curves_of(args):
    return [args[i] for i in slots(args)]


def renumbered(args, numbers):
    """`args` with every curve number looked up in `numbers` (axes stay)."""
    out = list(args)
    for i in slots(args):
        out[i] = numbers.get(out[i], out[i])
    return tuple(out)


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def length(curve):
    return _d(curve["pts"][1], curve["pts"][2])


def _size(c):
    if c["kind"] == "line":
        return length(c)
    return c.get("r", math.inf)


class Drawing:
    """The curves with what is known of them so far: which points are one point (`spots`),
    which share an x or a y (`xs`, `ys`), which lines run alike up to a right angle (`ways`),
    which radii are equal (`radii`)."""

    def __init__(self, curves, existing=(), datum=ORIGIN, tol=1e-3):
        self.curves = {c["id"]: c for c in curves}
        self.own = [c for c in curves if not c.get("helper") and c["id"] >= 0]
        self.tol = tol
        # how far off each curve may be: the tolerance, but never more than a tenth of its size
        # (with 1 mm to spare the two sides of a 1 mm slot are not one line)
        self.slack = {c["id"]: min(tol, max(1e-3, 0.1 * _size(c))) for c in curves}
        self.points = {ORIGIN: (0.0, 0.0)}
        for c in curves:
            if c.get("helper"):
                continue
            for pos, p in c["pts"].items():
                self.points[(c["id"], pos)] = p
        self.datum = datum if datum in self.points else ORIGIN
        self.spots, self.xs, self.ys = Groups(), Groups(), Groups()
        self.ways, self.radii = Groups(), Groups()
        self.on = set()  # (point group's member, curve) said to lie on it
        self.tangent = set()  # frozenset of two curves
        self.level = set()  # lines held level or upright
        for args in existing:
            self.learn(args)

    def give(self, *curves):
        """The tolerance for something said of these curves (the origin and axes: any)."""
        return min([self.tol] + [self.slack[g] for g in curves if g in self.slack])

    def lines(self):
        return [c for c in self.own if c["kind"] == "line" and length(c) > ZERO]

    # -- what a constraint says -------------------------------------------------------------
    def learn(self, args):
        """Take in what a constraint says (one that is there, or one just proposed)."""
        kind = args[0]
        if kind == "Coincident":
            self._one_spot(args[1:3], args[3:5])
        elif kind in ("Horizontal", "Vertical"):
            groups = self.ys if kind == "Horizontal" else self.xs
            if len(args) == 2:
                groups.join((args[1], 1), (args[1], 2))
                self.ways.join("axes", args[1])
                self.level.add(args[1])
            else:
                groups.join(tuple(args[1:3]), tuple(args[3:5]))
        elif kind == "PointOnObject":
            self.on.add((tuple(args[1:3]), args[3]))
            if args[3] == H_AXIS:
                self.ys.join(tuple(args[1:3]), ORIGIN)
            elif args[3] == V_AXIS:
                self.xs.join(tuple(args[1:3]), ORIGIN)
        elif kind == "Tangent":
            self.tangent.add(frozenset(curves_of(args)))
            if len(args) == 5:
                self._one_spot(args[1:3], args[3:5])
        elif kind in ("Parallel", "Perpendicular"):
            self.ways.join(args[1], args[2] if len(args) == 3 else args[3])
        elif kind == "Equal":
            self.radii.join(args[1], args[2])

    def _one_spot(self, a, b):
        a, b = tuple(a), tuple(b)
        self.spots.join(a, b)
        self.xs.join(a, b)
        self.ys.join(a, b)


# -- relations ------------------------------------------------------------------------------------
def relations(drawing, style):
    """[Candidate]: what the drawing already looks like, strongest first. What another one
    says already is left out (as far as it can be told without solving)."""
    found = []

    def add(args, instead=(), drops=()):
        drawing.learn(args)
        found.append(Candidate(args, instead, drops))

    _joints(drawing, add)
    _level(drawing, add)
    _on_curves(drawing, add)
    _touching(drawing, add)
    _ways(drawing, add)
    _equal(drawing, add)
    _rows(drawing, add)
    if style == SYMMETRIC:
        _symmetry(drawing, add)
    return found


def _clusters(d):
    """Lists of points lying on one spot (two or more), the one to tie the others to first: a
    point that cannot move, then a curve's end, then a centre."""
    items = sorted(d.points.items(), key=lambda kv: (kv[1][0], kv[0]))
    apart = Groups()
    start = 0
    for i, (key, p) in enumerate(items):
        while items[start][1][0] < p[0] - d.tol:
            start += 1
        for j in range(start, i):
            if _d(items[j][1], p) <= d.give(items[j][0][0], key[0]):
                apart.join(items[j][0], key)
    out = {}
    for key, _p in items:
        out.setdefault(apart.of(key), []).append(key)

    def rank(key):
        fixed = key[0] < 0 or d.curves[key[0]].get("fixed")
        return (key != ORIGIN, not fixed, key[1] == 3, key)

    return [sorted(keys, key=rank) for keys in out.values() if len(keys) > 1]


def _joints(d, add):
    for keys in sorted(_clusters(d)):
        first = keys[0]
        ends = [k for k in keys if k[0] >= 0 and k[1] in (1, 2)]
        if len(ends) == 2 and len(keys) == 2 and _smooth(d, *ends):
            a, b = ends
            if frozenset((a[0], b[0])) not in d.tangent:
                joined = a + b
                drops = []
                if d.spots.same(a, b):
                    drops = [("Coincident",) + joined, ("Coincident",) + b + a]
                add(("Tangent",) + joined, [("Coincident",) + joined], drops)
            continue
        for key in keys[1:]:
            if first[0] < 0 and key[0] < 0:
                continue
            if key[0] == first[0]:
                continue  # (a curve's own two ends)
            if not d.spots.same(first, key):
                add(("Coincident",) + first + key)


def _smooth(d, a, b):
    """Two ends that meet run on into each other (a line into an arc, two arcs)."""
    ca, cb = d.curves[a[0]], d.curves[b[0]]
    if a[0] == b[0] or {ca["kind"], cb["kind"]} - {"line", "arc"}:
        return False
    if ca["kind"] == cb["kind"] == "line":
        return False  # (two lines in one direction: Collinear's business, a rare drawing)
    ua, ub = ca["out"].get(a[1]), cb["out"].get(b[1])
    if ua is None or ub is None or _dot(ua, ub) > 0:
        return False
    size = min(length(c) if c["kind"] == "line" else c["r"] for c in (ca, cb))
    return abs(_cross(ua, ub)) * size <= d.give(a[0], b[0])


def _level(d, add):
    for c in d.lines():
        a, b = c["pts"][1], c["pts"][2]
        dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
        g = c["id"]
        tol = d.give(g)
        if max(dx, dy) <= 4 * tol:
            continue
        if dy <= tol and not d.ys.same((g, 1), (g, 2)):
            add(("Horizontal", g))
        elif dx <= tol and not d.xs.same((g, 1), (g, 2)):
            add(("Vertical", g))


def _spots(d, wanted=None):
    """One key per spot of the sketch's own curves: [(key, place)]."""
    seen, out = set(), []
    for key in sorted(k for k in d.points if k[0] >= 0):
        if wanted is not None and not wanted(key):
            continue
        root = d.spots.of(key)
        if root not in seen:
            seen.add(root)
            out.append((key, d.points[key]))
    return out


def _on_curve(p, c, tol):
    """p lies on the drawn part of curve c, away from its ends."""
    if c["kind"] == "line":
        a, b = c["pts"][1], c["pts"][2]
        size = _d(a, b)
        if size <= 4 * tol:
            return False
        u = ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
        v = (p[0] - a[0], p[1] - a[1])
        return abs(_cross(u, v)) <= tol and 2 * tol < _dot(u, v) < size - 2 * tol
    if c["kind"] in ("circle", "arc"):
        centre = c["pts"][3]
        if abs(_d(p, centre) - c["r"]) > tol:
            return False
        if c["kind"] == "circle":
            return True
        if min(_d(p, c["pts"][1]), _d(p, c["pts"][2])) <= 2 * tol:
            return False
        a = [math.atan2(q[1] - centre[1], q[0] - centre[0]) for q in (c["pts"][1], p, c["pts"][2])]
        return (a[1] - a[0]) % (2 * math.pi) < (a[2] - a[0]) % (2 * math.pi)
    return False


def _on_curves(d, add):
    datum = d.points[d.datum]
    for key, p in _spots(d):
        mates = [k for k in d.points if d.spots.same(k, key)]
        for g, c in sorted(d.curves.items()):
            if c.get("helper") or any(k[0] == g for k in mates):
                continue
            if any((k, g) in d.on for k in mates) or not _on_curve(p, c, d.give(key[0], g)):
                continue
            add(("PointOnObject", key[0], key[1], g))
            break
        if d.spots.same(key, d.datum):
            continue
        # in line with the datum: on an axis when that is the origin
        for axis, groups, name, i in (
            (H_AXIS, d.ys, "Horizontal", 1),
            (V_AXIS, d.xs, "Vertical", 0),
        ):
            if abs(p[i] - datum[i]) > d.give(key[0]) or groups.same(key, d.datum):
                continue
            if d.datum == ORIGIN:
                add(("PointOnObject", key[0], key[1], axis))
            elif _loose(d, key):
                add((name,) + tuple(d.datum) + key)


def _loose(d, key):
    """A circle's centre or a sketch point: what is put in a row with others. (An arc that
    runs on smoothly into its neighbours has its centre from them.)"""
    c = d.curves[key[0]]
    if c["kind"] == "circle" or c["kind"] == "point":
        return True
    return c["kind"] == "arc" and key[1] == 3 and not any(c["id"] in pair for pair in d.tangent)


def _touching(d, add):
    """Tangent where a line touches a circle, or two circles touch, between their ends."""
    rounds = [
        c for c in d.curves.values() if c["kind"] in ("circle", "arc") and not c.get("helper")
    ]
    lines = [c for c in d.curves.values() if c["kind"] == "line" and not c.get("helper")]
    for r in rounds:
        for c in lines:
            pair = frozenset((r["id"], c["id"]))
            tol = d.give(r["id"], c["id"])
            if pair in d.tangent or (r["id"] < 0 and c["id"] < 0) or length(c) <= 4 * tol:
                continue
            a, b, centre = c["pts"][1], c["pts"][2], r["pts"][3]
            t = ((centre[0] - a[0]) * (b[0] - a[0]) + (centre[1] - a[1]) * (b[1] - a[1])) / (
                length(c) ** 2
            )
            foot = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            if _on_curve(foot, c, tol) and _on_curve(foot, r, tol):
                add(("Tangent", c["id"], r["id"]))
    for i, a in enumerate(rounds):
        for b in rounds[i + 1 :]:
            if frozenset((a["id"], b["id"])) in d.tangent or (a["id"] < 0 and b["id"] < 0):
                continue
            ca, cb = a["pts"][3], b["pts"][3]
            gap, tol = _d(ca, cb), d.give(a["id"], b["id"])
            if gap <= 4 * tol:
                continue
            outside = abs(gap - a["r"] - b["r"]) <= tol
            if not outside and abs(gap - abs(a["r"] - b["r"])) > tol:
                continue
            way = 1.0 if outside or a["r"] > b["r"] else -1.0
            u = ((cb[0] - ca[0]) / gap * way, (cb[1] - ca[1]) / gap * way)
            spot = (ca[0] + a["r"] * u[0], ca[1] + a["r"] * u[1])
            if _on_curve(spot, a, tol) and _on_curve(spot, b, tol):
                add(("Tangent", a["id"], b["id"]))


def _meet(d, a, b):
    return any(d.spots.same((a["id"], i), (b["id"], j)) for i in (1, 2) for j in (1, 2))


def _ways(d, add):
    """Square corners, then lines that run alike (neither level nor upright)."""
    lines = [c for c in d.lines() if length(c) > 4 * d.give(c["id"])]
    unit = {c["id"]: c["out"][1] for c in lines}
    pairs = []
    for i, a in enumerate(lines):
        for b in lines[i + 1 :]:
            size = min(length(a), length(b))
            ua, ub = unit[a["id"]], unit[b["id"]]
            meet, tol = _meet(d, a, b), d.give(a["id"], b["id"])
            if abs(_dot(ua, ub)) * size <= tol:
                pairs.append((0 if meet else 2, a["id"], b["id"], "Perpendicular"))
            elif abs(_cross(ua, ub)) * size <= tol:
                pairs.append((1, a["id"], b["id"], "Parallel"))
    for rank, a, b, name in sorted(pairs):
        if rank < 2 and not d.ways.same(a, b):
            add((name, a, b))


def _equal(d, add):
    for kind in ("circle", "arc"):
        heads = []
        for c in [c for c in d.own if c["kind"] == kind]:
            head = next(
                (h for h in heads if abs(h["r"] - c["r"]) <= d.give(h["id"], c["id"])), None
            )
            if head is None:
                heads.append(c)
            elif not d.radii.same(head["id"], c["id"]):
                add(("Equal", head["id"], c["id"]))
    # sides of one length only where they meet (a square, a hexagon): lines drawn on a grid
    # are often of one length by chance
    lines = d.lines()
    for i, a in enumerate(lines):
        for b in lines[i + 1 :]:
            if abs(length(a) - length(b)) <= d.give(a["id"], b["id"]) and not d.radii.same(
                a["id"], b["id"]
            ):
                if _meet(d, a, b):
                    add(("Equal", a["id"], b["id"]))


def _rows(d, add):
    """Holes and points in one row or column."""
    spots = _spots(d, lambda k: _loose(d, k))
    for name, groups, i in (("Horizontal", d.ys, 1), ("Vertical", d.xs, 0)):
        heads = []
        for key, p in sorted(spots, key=lambda s: (s[1][1 - i], s[0])):
            head = next((h for h in heads if abs(h[1][i] - p[i]) <= d.give(h[0][0], key[0])), None)
            if head is None:
                heads.append((key, p))
            elif not groups.same(head[0], key):
                add((name,) + head[0] + key)


def _symmetry(d, add):
    """Both halves alike: about the datum point, then about the axes through the origin or a
    construction line."""
    spots = _spots(d)
    held_x, held_y = set(), set()  # pairs of x (y) groups said to be opposite

    def pair(groups, a, b):
        return frozenset((groups.of(a), groups.of(b)))

    def find(place, but):
        for key, p in spots:
            if key != but and _d(p, place) <= d.give(key[0], but[0]):
                return key
        return None

    cx, cy = d.points[d.datum]
    for key, p in spots:
        other = find((2 * cx - p[0], 2 * cy - p[1]), key)
        if other is None or other < key or d.spots.same(key, d.datum):
            continue
        x, y = pair(d.xs, key, other), pair(d.ys, key, other)
        if len(x) < 2 or len(y) < 2 or x in held_x or y in held_y:
            continue
        add(("Symmetric",) + key + other + tuple(d.datum))
        held_x.add(x)
        held_y.add(y)
    mirrors = []
    if d.datum == ORIGIN:
        mirrors = [(V_AXIS, (0.0, 0.0), (0.0, 1.0)), (H_AXIS, (0.0, 0.0), (1.0, 0.0))]
    mirrors += [(c["id"], c["pts"][1], c["out"][1]) for c in d.lines() if c.get("construction")]
    for g, origin, u in mirrors:
        for key, p in spots:
            if key[0] == g:
                continue
            v = (p[0] - origin[0], p[1] - origin[1])
            off = _cross(u, v)
            if abs(off) <= 4 * d.tol:
                continue  # (it lies on the mirror line, or nearly)
            other = find((p[0] + 2 * off * u[1], p[1] - 2 * off * u[0]), key)
            if other is None or other < key or other[0] == g:
                continue
            upright, level = abs(u[0]) <= 1e-9, abs(u[1]) <= 1e-9
            drops = []
            if upright or level:
                along, across = (d.ys, d.xs) if upright else (d.xs, d.ys)
                held = held_x if upright else held_y
                opposite = pair(across, key, other)
                if len(opposite) < 2 or opposite in held:
                    continue
                if along.same(key, other):
                    # the line between them is held level already: the symmetry says it too
                    name = "Horizontal" if upright else "Vertical"
                    line = _line_between(d, key, other)
                    if line is None:
                        continue
                    drops = [(name, line)]
                held.add(opposite)
            add(("Symmetric",) + key + other + (g,), (), drops)


def _line_between(d, a, b):
    for c in d.lines():
        ends = ((c["id"], 1), (c["id"], 2))
        if d.spots.same(a, ends[0]) and d.spots.same(b, ends[1]):
            return c["id"]
        if d.spots.same(a, ends[1]) and d.spots.same(b, ends[0]):
            return c["id"]
    return None


# -- dimensions -----------------------------------------------------------------------------------
def dimensions(drawing, style, only=None):
    """[Candidate]: sizes and places that may be missing, best first: more than are needed (the
    caller stops when nothing can move). `only`: the curves to list them for."""
    d = drawing
    own = [c for c in d.own if only is None or c["id"] in only]
    helpers = [
        c
        for c in d.curves.values()
        if c.get("helper") and c["kind"] == "line" and (only is None or c["id"] in only)
    ]
    out = []
    seen = set()
    for c in own:
        if c["kind"] in ("circle", "arc") and d.radii.of(c["id"]) not in seen:
            seen.add(d.radii.of(c["id"]))
            whole = c["kind"] == "circle"
            size = ("Diameter", c["id"], 2 * c["r"]) if whole else ("Radius", c["id"], c["r"])
            out.append(Candidate(size))
    lines = sorted(
        (c for c in own if c["kind"] == "line" and length(c) > ZERO),
        key=lambda c: (bool(c.get("construction")), -length(c), c["id"]),
    )
    spots = {k: d.points[k] for k in d.points if k[0] >= 0 and (only is None or k[0] in only)}
    if style != DATUM:
        for c in lines:
            a, b = (c["id"], 1), (c["id"], 2)
            level = abs(c["pts"][1][1] - c["pts"][2][1]) <= d.tol
            upright = abs(c["pts"][1][0] - c["pts"][2][0]) <= d.tol
            if level or upright:
                out.append(_step(d, a, b, 0 if level else 1))
        for c in lines:
            if not _along_axis(d, c):
                out.append(Candidate(("Distance", c["id"], length(c))))
        for c in lines:
            if not _along_axis(d, c):
                out += _angles(d, c, lines)
        out += _across(d, spots)
    # places from the datum: the nearest of each row and column first
    for i, groups in ((0, d.xs), (1, d.ys)):
        rows = {}
        for key, p in spots.items():
            if groups.same(key, d.datum):
                continue
            root = groups.of(key)
            near = (abs(p[1 - i] - d.points[d.datum][1 - i]), key)
            if root not in rows or near < rows[root]:
                rows[root] = near
        keys = [key for _near, key in rows.values()]
        keys.sort(key=lambda k: (abs(d.points[k][i] - d.points[d.datum][i]), k))
        out += [_step(d, d.datum, k, i) for k in keys]
    if d.datum != ORIGIN and d.datum in spots:
        out += [_step(d, ORIGIN, d.datum, i) for i in (0, 1)]  # (the datum's own place)
    for c in helpers:  # an ellipse's two axes
        out.append(Candidate(("Distance", c["id"], length(c))))
    for c in helpers:
        out.append(_helper_way(c))
    return [c for c in out if c is not None]


def _along_axis(d, c):
    a, b = c["pts"][1], c["pts"][2]
    return min(abs(a[0] - b[0]), abs(a[1] - b[1])) <= d.tol


def _across(d, spots):
    """Pairs held opposite each other: the whole width between them says both places."""
    out = []
    for i, groups in ((0, d.xs), (1, d.ys)):
        middle = d.points[d.datum][i]
        first = {}
        for key, p in sorted(spots.items()):
            first.setdefault(groups.of(key), (key, p[i]))
        items = list(first.values())
        for n, (key, v) in enumerate(items):
            for other, w in items[n + 1 :]:
                if abs(v + w - 2 * middle) <= d.tol and abs(v - w) > 4 * d.tol:
                    if _loose(d, key) and _loose(d, other):
                        out.append(_step(d, key, other, i))
    return out


def _step(d, a, b, i):
    """The level (i 0) or upright (i 1) distance from a to b, never negative; two points in
    line are put in line instead."""
    gap = d.points[b][i] - d.points[a][i]
    if abs(gap) <= max(d.tol, ZERO):
        return Candidate((("Vertical", "Horizontal")[i],) + tuple(a) + tuple(b))
    if gap < 0:
        a, b, gap = b, a, -gap
    return Candidate((("DistanceX", "DistanceY")[i],) + tuple(a) + tuple(b) + (gap,))


def _angles(d, c, lines):
    """The angle of a slanted line to a line it meets (a level or upright one first)."""
    out = []
    for other in sorted(lines, key=lambda o: (o["id"] not in d.level, o["id"])):
        if other["id"] == c["id"]:
            continue
        for i in (1, 2):
            for j in (1, 2):
                if d.spots.same((c["id"], i), (other["id"], j)):
                    a, b = (c, i), (other, j)
                    turn = math.atan2(
                        _cross(a[0]["out"][i], b[0]["out"][j]), _dot(a[0]["out"][i], b[0]["out"][j])
                    )
                    if turn < 0:  # (FreeCAD: counter-clockwise from the first line)
                        a, b, turn = b, a, -turn
                    if 1e-4 < turn < math.pi - 1e-4:
                        out.append(Candidate(("Angle", a[0]["id"], a[1], b[0]["id"], b[1], turn)))
    return out[:2]


def _helper_way(c):
    """Which way an ellipse's axis runs: level, upright, or how far its ends stand apart."""
    a, b = c["pts"][1], c["pts"][2]
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dy) <= 1e-6 * max(abs(dx), ZERO):
        return Candidate(("Horizontal", c["id"]))
    if abs(dx) <= 1e-6 * max(abs(dy), ZERO):
        return Candidate(("Vertical", c["id"]))
    ends = ((c["id"], 1), (c["id"], 2)) if dx > 0 else ((c["id"], 2), (c["id"], 1))
    return Candidate(("DistanceX",) + ends[0] + ends[1] + (abs(dx),))


def near_misses(drawing, tol):
    """How many lines are almost level or upright and how many ends almost meet: what Modify
    Geometry with the tolerance `tol` would put right and the drawing as it is does not say."""
    lines = 0
    for c in drawing.lines():
        a, b = c["pts"][1], c["pts"][2]
        off = min(abs(a[0] - b[0]), abs(a[1] - b[1]))
        if drawing.tol < off <= tol and length(c) > 20 * off:
            lines += 1
    ends = [k for k in drawing.points if k[0] >= 0 and k[1] in (1, 2)]
    ends.sort(key=lambda k: drawing.points[k])
    gaps, start = 0, 0
    for i, k in enumerate(ends):
        p = drawing.points[k]
        while drawing.points[ends[start]][0] < p[0] - tol:
            start += 1
        for other in ends[start:i]:
            if other[0] != k[0] and drawing.tol < _d(drawing.points[other], p) <= tol:
                gaps += 1
                break
    return lines, gaps


# -- telling results apart ------------------------------------------------------------------------
def signature(accepted, drawing):
    """The same for two results that say the same things (whichever of the points on one spot
    they name)."""
    out = set()
    for args in accepted:
        kind = args[0]
        if len(args) >= 5 and kind != "Angle":
            points = [drawing.spots.of(tuple(args[i : i + 2])) for i in (1, 3)]
            out.add((kind, frozenset(points), tuple(args[5:6]) if kind == "Symmetric" else ()))
        else:
            out.add((kind, tuple(sorted(curves_of(args))) if kind != "Angle" else ()))
    return frozenset(out)


def counts(accepted):
    """(constraints, dimensions)."""
    sizes = sum(1 for args in accepted if args[0] in DIMENSIONS)
    return len(accepted) - sizes, sizes


def counted(accepted):
    """ "3 constraints, 1 dimension"."""
    relations_, sizes = counts(accepted)
    return tjoin(
        ", ",
        [
            trn("{n} constraint", "{n} constraints", relations_),
            trn("{n} dimension", "{n} dimensions", sizes),
        ],
    )


def said(accepted, left):
    """A result tile's second line."""
    if left == 0:
        freedom = tr("Fully constrained.")
    else:
        freedom = trn("{n} way to move left.", "{n} ways to move left.", left)
    return tjoin(". ", [counted(accepted), freedom])


def keep_all_that_fit(items, fits):
    """The items accepted one after the other, in order, with few tries: fits(list) adds the
    list and says whether the sketch took it (when not, it is as it was). A list that does not
    fit is halved: the same answer as one by one."""
    kept = []

    def go(part):
        if not part:
            return
        if fits(part):
            kept.extend(part)
        elif len(part) > 1:
            half = len(part) // 2
            go(part[:half])
            go(part[half:])

    go(list(items))
    return kept
