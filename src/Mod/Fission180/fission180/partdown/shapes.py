# SPDX-License-Identifier: LGPL-2.1-or-later
"""The shapes of a planned Partdown sketch as plain geometry: is a point in the area, how large
is it, where do its outlines run. Pure logic, no FreeCAD.

A shape is a closed chain of lines, arcs and cubic pieces. A point is tested against those curves
themselves (each cut where it turns back in y, then one root per piece), so a point 0.01 mm from
an edge is on the right side. offset() asks for the distance to the real outline of what it moves
(the line where two joined shapes meet is none), drawn with chords that stay within CHORD of it
(within COARSE where a sketch has very many pieces, such as a plate with a thousand holes)."""

import math

from fission180.ai import spline_fit

from .sketching import NEAR
from .text import Trouble
from .values import number
from ..i18n import tr

CHORD = 1e-5  # mm: how far a chord may stay behind its curve
COARSE = 1e-3
SIDE = 3  # chord distances: how far beside an outline its two sides are looked at
TURN = 2 * math.pi
GAP = 0.1  # mm: how far apart the ends of an outline are joined
WANTED = 150_000  # chords in one sketch, before they get coarser
MAX_WANTED = 5_000_000
MAX_CHORDS = 300_000  # in one outline
SHARP = math.radians(10.0), math.radians(150.0)  # how much an outline turns at a corner that offset(sharp) keeps sharp
TINY = 1e-4  # mm: a chord shorter than this is no side of a corner
MAX_WORK = 600_000  # shapes asked about places beside one outline (some seconds)
TOO_FINE = tr("This sketch is too large, or has too many pieces, to work out its outline.")


# ---- the curves


class Line:
    def __init__(self, a, b):
        self.a, self.b = tuple(a), tuple(b)

    def at(self, t):
        (ax, ay), (bx, by) = self.a, self.b
        return ax + (bx - ax) * t, ay + (by - ay) * t

    def turns(self):
        return []

    def many(self, _chord=CHORD):
        """How many chords stay within a distance of it."""
        return 1

    def said(self):
        return {"kind": "line", "from": list(self.a), "to": list(self.b)}

    def moved(self, move):
        return Line(move(self.a), move(self.b))


class Arc:
    """From a to b around c; sweep in radians, below 0 when it runs clockwise."""

    def __init__(self, c, a, b, sweep):
        self.c, self.a, self.b, self.sweep = tuple(c), tuple(a), tuple(b), sweep
        self.r = math.dist(c, a)
        self.start = math.atan2(a[1] - c[1], a[0] - c[0])

    def at(self, t):
        if t in (0, 1):  # (exactly the ends that the next piece begins with)
            return self.b if t else self.a
        angle = self.start + self.sweep * t
        return self.c[0] + self.r * math.cos(angle), self.c[1] + self.r * math.sin(angle)

    def turns(self):
        """Where it runs level: at the top and at the bottom of its circle."""
        out = []
        for top in (0.5 * math.pi, 1.5 * math.pi):
            for k in range(-3, 4):
                t = (top + k * TURN - self.start) / self.sweep
                if 1e-9 < t < 1 - 1e-9:
                    out.append(t)
        return sorted(out)

    def many(self, chord=CHORD):
        if self.r <= chord:
            return 4
        return max(1, math.ceil(abs(self.sweep) / (2 * math.acos(1 - chord / self.r))))

    def said(self):
        out = {"kind": "arc", "from": list(self.a), "to": list(self.b), "center": list(self.c)}
        out.update(radius=self.r, ccw=self.sweep > 0)
        return out

    def moved(self, move):
        turned = _cross(move((0, 0)), move((1, 0)), move((0, 1)))
        return Arc(move(self.c), move(self.a), move(self.b), self.sweep if turned > 0 else -self.sweep)


class Cubic:
    """A cubic piece by its four Bezier points."""

    def __init__(self, *poles):
        self.poles = [tuple(p) for p in poles]
        self.a, self.b = self.poles[0], self.poles[3]

    def at(self, t):
        if t in (0, 1):
            return self.b if t else self.a
        s = 1 - t
        w = (s * s * s, 3 * s * s * t, 3 * s * t * t, t * t * t)
        return (
            sum(k * p[0] for k, p in zip(w, self.poles)),
            sum(k * p[1] for k, p in zip(w, self.poles)),
        )

    def turns(self):
        y0, y1, y2, y3 = (p[1] for p in self.poles)
        a, b, c = y3 - 3 * y2 + 3 * y1 - y0, 2 * (y2 - 2 * y1 + y0), y1 - y0
        if abs(a) < 1e-14:
            found = [-c / b] if abs(b) > 1e-14 else []
        else:
            under = b * b - 4 * a * c
            root = math.sqrt(under) if under > 0 else 0.0
            q = -(b + math.copysign(root, b)) / 2
            found = [] if under <= 0 else [q / a] + ([c / q] if q else [])
        return sorted(t for t in found if 1e-9 < t < 1 - 1e-9)

    def many(self, chord=CHORD):
        p = self.poles
        bend = max(math.hypot(p[i][0] - 2 * p[i + 1][0] + p[i + 2][0], p[i][1] - 2 * p[i + 1][1] + p[i + 2][1]) for i in (0, 1))
        return max(1, math.ceil(math.sqrt(6 * bend / (8 * chord))))

    def said(self):
        return {"kind": "cubic", "points": [list(p) for p in self.poles]}

    def moved(self, move):
        return Cubic(*(move(p) for p in self.poles))


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


# ---- splines


def slopes(points, closed=False, ends=None):
    """(parameters, the curve's derivative at each point) of the spline through the points: spaced
    by the square root of the distances; closed, or with "not-a-knot" ends (ai/spline_fit.py), or
    with the directions `ends` there."""
    points = [tuple(float(v) for v in p) for p in points]
    try:
        if closed:
            u = spline_fit.spaced(points + points[:1])
            found = spline_fit._slopes_closed(points, u)
            return u, found + found[:1]
        u = spline_fit.spaced(points)
        return u, spline_fit._slopes_open(points, u, ends)
    except spline_fit.FitError as error:
        raise Trouble("%s." % str(error).capitalize())


def spline(points, closed=False):
    """What an interpolation needs for the same curve: {"parameters", "start", "end"}: a parameter
    for each point (closed: the first point once more at the end) and the derivatives at the ends."""
    u, found = slopes([[number(v) for v in p] for p in points], closed)
    return {"parameters": u, "start": list(found[0]), "end": list(found[-1])}


def way(curve, end):
    """The direction (a unit vector) of a Line, an Arc or a Cubic at its start (0) or end (1); None: it has none."""
    if isinstance(curve, Line):
        dx, dy = curve.b[0] - curve.a[0], curve.b[1] - curve.a[1]
    elif isinstance(curve, Arc):
        p, s = (curve.b if end else curve.a), math.copysign(1.0, curve.sweep)
        dx, dy = -(p[1] - curve.c[1]) * s, (p[0] - curve.c[0]) * s
    else:
        (ax, ay), (bx, by) = (curve.poles[2:] if end else curve.poles[:2])
        dx, dy = bx - ax, by - ay
    size = math.hypot(dx, dy)
    return None if size < 1e-12 else (dx / size, dy / size)


def smooth_ends(row, closed):
    """For each curve of a run, the directions a spline has to take at its ends because of `smooth:`: None, or (start,
    end), each None where it is free. row: a Line, an Arc or a Cubic, or a tuple (the points of a spline, "start",
    "end", "both" or None) for each. closed: the last curve goes on into the first one."""
    n, out, busy = len(row), [None] * len(row), set()

    def ends(k):
        if out[k] is None:
            if k in busy:
                raise Trouble(
                    tr("smooth: has no direction to follow here: two splines that meet both follow each other. Leave smooth: out"
                       " at one of the two.")
                )
            busy.add(k)
            told, found = row[k][1], [None, None]
            for i, word, other in ((0, "start", k - 1), (1, "end", k + 1)):
                if told in (word, "both") and (closed or 0 <= other < n):
                    found[i] = at(other % n, 1 - i)
            busy.discard(k)
            out[k] = tuple(found)
        return out[k]

    def at(k, end):
        curve = row[k]
        if isinstance(curve, tuple):
            curve = cubics(curve[0], ends=ends(k))[-1 if end else 0]
        found = way(curve, end)
        if found is None:
            raise Trouble(
                tr("smooth: has no direction to follow here: the curve beside it stands still. Leave smooth: out at one of the two.")
            )
        return found

    return [ends(k) if isinstance(one, tuple) and one[1] else None for k, one in enumerate(row)]


def cubics(points, closed=False, ends=None):
    """The spline as cubic pieces, one between each two points."""
    points = [tuple(float(v) for v in p) for p in points]
    u, found = slopes(points, closed, ends)
    ring = points + points[:1] if closed else points
    out = []
    for i in range(len(ring) - 1):
        h = (u[i + 1] - u[i]) / 3.0
        (ax, ay), (bx, by), (sx, sy), (ex, ey) = ring[i], ring[i + 1], found[i], found[i + 1]
        out.append(Cubic((ax, ay), (ax + sx * h, ay + sy * h), (bx - ex * h, by - ey * h), (bx, by)))
    return out


# ---- each drawn shape as one closed chain


def _flat(point):
    return number(point[0]), number(point[1])


def _path(shape):
    return [curve for row in rows(shape) for curve in row]


def rows(shape):
    """The curves of a path or a stroke, piece by piece: [[Line | Arc | Cubic, ...]]."""
    row = []
    for piece in shape["pieces"]:
        if piece["kind"] == "spline":
            row.append(([_flat(p) for p in piece["points"]], piece.get("smooth")))
        elif piece["kind"] == "line":
            row.append(Line(_flat(piece["from"]), _flat(piece["to"])))
        else:
            ends = _flat(piece["from"]), _flat(piece["to"])
            row.append(arc_between(_flat(piece["center"]), *ends, piece["ccw"]))
    ends = smooth_ends(row, shape["kind"] != "stroke")
    return [cubics(one[0], ends=e) if isinstance(one, tuple) else [one] for one, e in zip(row, ends)]


def arc_between(c, a, b, ccw):
    sweep = math.atan2(b[1] - c[1], b[0] - c[0]) - math.atan2(a[1] - c[1], a[0] - c[0])
    if ccw:
        while sweep <= 1e-12:
            sweep += TURN
    else:
        while sweep >= -1e-12:
            sweep -= TURN
    return Arc(c, a, b, sweep)


def _circle(center, r):
    a, b = (center[0] + r, center[1]), (center[0] - r, center[1])
    return [Arc(center, a, b, math.pi), Arc(center, b, a, math.pi)]


def rounded(points, corner=0):
    """A polygon with a radius at its corners (one for all, or a list) as lines and arcs."""
    n = len(points)
    radii = [number(r) for r in corner] if isinstance(corner, list) else [number(corner)] * n
    if not any(radii):
        return [Line(a, b) for a, b in zip(points, points[1:] + points[:1])]
    corners, needs = [], []
    for i in range(n):
        before, p, after = points[i - 1], points[i], points[(i + 1) % n]
        u, v = _unit(p, before), _unit(p, after)
        cosine = max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1]))
        half = math.acos(cosine) / 2.0  # half the angle between the two sides
        r = radii[i]
        if r <= 0 or half > math.pi / 2 - 1e-9:
            corners.append((p, p, None))
            needs.append(0.0)
            continue
        reach = r / math.tan(half) if half > 1e-9 else math.inf
        a = (p[0] + u[0] * reach, p[1] + u[1] * reach)
        b = (p[0] + v[0] * reach, p[1] + v[1] * reach)
        middle = _unit((0, 0), (u[0] + v[0], u[1] + v[1]))
        far = r / math.sin(half) if half > 1e-9 else math.inf
        c = (p[0] + middle[0] * far, p[1] + middle[1] * far)
        corners.append((a, b, c))
        needs.append(reach)
    out = []
    for i in range(n):
        length, k = math.dist(points[i], points[(i + 1) % n]), (i + 1) % n
        if needs[i] + needs[k] > length + 1e-6:
            raise Trouble(tr("A corner's radius does not fit: the side between two corners is too short."))
        (a, b, c), start = corners[i], corners[k][0]
        if c is not None:
            out.append(arc_between(c, a, b, _cross(points[i - 1], points[i], points[k]) > 0))
        if math.dist(b, start) > 1e-9:
            out.append(Line(b, start))
        elif out:  # (two corners that touch: they share the point)
            corners[k] = (b, corners[k][1], corners[k][2])
    return _joined_up(out)


def _joined_up(pieces):
    """Each piece begins exactly where the one before it ends."""
    for i, piece in enumerate(pieces):
        piece.a = pieces[i - 1].b
    return pieces


def _unit(a, b):
    size = math.dist(a, b)
    if size < 1e-12:
        raise Trouble(tr("Two corners of an outline are in the same place."))
    return (b[0] - a[0]) / size, (b[1] - a[1]) / size


def _rect(shape):
    w, h = number(shape["width"]) / 2.0, number(shape["height"]) / 2.0
    chain = rounded([(-w, -h), (w, -h), (w, h), (-w, h)], shape.get("corner", 0))
    return _put(chain, shape)


def _put(chain, shape):
    """A shape drawn round the origin, turned about its own middle and moved to its center."""
    x, y = _flat(shape.get("center", (0, 0)))
    angle = math.radians(number(shape.get("turn", 0)))
    move = _turning(angle, (x, y))
    return [piece.moved(move) for piece in chain] if angle or x or y else chain


def _turning(angle, by):
    c, s = math.cos(angle), math.sin(angle)
    return lambda p: (c * p[0] - s * p[1] + by[0], s * p[0] + c * p[1] + by[1])


def _slot(shape):
    a, b = _flat(shape["from"]), _flat(shape["to"])
    ra = number(shape["width"]) / 2.0
    rb = number(shape.get("end_width", shape["width"])) / 2.0
    length = math.dist(a, b)
    if abs(ra - rb) >= length:
        raise Trouble(tr("One round end of this slot lies inside the other."))
    lean = math.asin((ra - rb) / length)  # how far the sides turn from the slot's own direction
    along = math.atan2(b[1] - a[1], b[0] - a[0])
    up, down = along + math.pi / 2 - lean, along - math.pi / 2 + lean

    def at(c, r, angle):
        return c[0] + r * math.cos(angle), c[1] + r * math.sin(angle)

    right = Line(at(a, ra, down), at(b, rb, down))
    left = Line(at(b, rb, up), at(a, ra, up))
    return [right, arc_between(b, right.b, left.a, True), left, arc_between(a, left.b, right.a, True)]


def _ngon(shape):
    n = int(number(shape["count"]))
    r = number(shape["across"]) / 2.0 / math.cos(math.pi / n)
    points = [(r * math.cos(TURN * k / n), r * math.sin(TURN * k / n)) for k in range(n)]
    return _put(rounded(points), shape)


def _ellipse(shape):
    a, b, n = number(shape["width"]) / 2.0, number(shape["height"]) / 2.0, 32
    reach = 4.0 / 3.0 * math.tan(TURN / n / 4)  # (cubic pieces: 1e-9 of its size off)
    out = []
    for k in range(n):
        p, q = TURN * k / n, TURN * ((k + 1) % n) / n
        (cp, sp), (cq, sq) = (math.cos(p), math.sin(p)), (math.cos(q), math.sin(q))
        poles = [(cp, sp), (cp - reach * sp, sp + reach * cp), (cq + reach * sq, sq - reach * cq), (cq, sq)]
        out.append(Cubic(*((a * x, b * y) for x, y in poles)))
    return _put(out, shape)


_CHAINS = {
    "rect": _rect,
    "circle": lambda s: _circle(
        _flat(s.get("center", (0, 0))), number(s["r"]) if "r" in s else number(s["d"]) / 2.0
    ),
    "slot": _slot,
    "polygon": lambda s: rounded([_flat(p) for p in s["points"]], s.get("corner", 0)),
    "ngon": _ngon,
    "ellipse": _ellipse,
    "spline": lambda s: cubics([_flat(p) for p in s["points"]], True),
    "path": _path,
    "stroke": lambda s: _strokes().chain(s),
    "gear": lambda s: _gears().chain(s),
    "text": lambda s: _letters().chain(s),
    "import": lambda s: _drawings().chain(s),
    "outline": lambda s: _rims().chain(s),
}


def _strokes():
    from . import strokes  # (it needs this file)

    return strokes


def _gears():
    from . import gears

    return gears


def _letters():
    from . import letters

    return letters


def _drawings():
    from . import drawings

    return drawings


def _rims():
    from . import rims

    return rims


def chain(shape):
    """The curves of one drawn shape, in place, each beginning where the last one ends (a text or a drawing: one outline
    after the other, the holes in it clockwise)."""
    if shape["kind"] not in _CHAINS:
        raise Trouble(tr("{shape}() is not converted yet.", shape=shape["kind"]), shape.get("line", 0))
    try:
        return _CHAINS[shape["kind"]](shape)
    except Trouble as trouble:
        raise trouble.at(shape.get("line", 0))


# ---- areas


class _Region:
    """An area: inside(x, y); bounds(): [x0, y0, x1, y1] that it does not leave; curves(): the
    chords that its edge can run along, in groups [(the region that they belong to, chords)]."""

    _edge = None
    weight = 1  # how many shapes one question can ask
    chord = CHORD

    def edge(self):
        """Its real outline: [(ax, ay, bx, by)], the area on the left of each chord."""
        if self._edge is None:
            self._edge = _outline(self)
        return self._edge


class _Shape(_Region):
    def __init__(self, pieces, chord=CHORD):
        self.pieces, self.chord = pieces, chord
        self.rows = [row for piece in pieces for row in _rows(piece)]
        self.low = min(r[0] for r in self.rows)
        self.high = max(r[1] for r in self.rows)
        self.bands = None
        if len(self.rows) > 16 and self.high > self.low:  # (many pieces: sorted by height)
            many = min(len(self.rows), 400)
            self.bands, self.step = [[] for _k in range(many)], (self.high - self.low) / many
            for row in self.rows:
                for k in range(self.band(row[0]), self.band(row[1]) + 1):
                    self.bands[k].append(row)

    def band(self, y):
        return min(max(int((y - self.low) / self.step), 0), len(self.bands) - 1)

    def bounds(self):
        ends = [piece.a[0] for piece in self.pieces]
        left, right = min(ends + [r[2] for r in self.rows]), max(ends + [r[3] for r in self.rows])
        return [left, self.low, right, self.high]

    def inside(self, x, y):
        if not self.low <= y < self.high:
            return False
        odd = False
        rows = self.rows if self.bands is None else self.bands[self.band(y)]
        for low, high, left, right, piece, t0, t1 in rows:
            if low <= y < high and x < right and (x < left or _crossing(piece, t0, t1, y) > x):
                odd = not odd
        return odd

    def edge(self):
        """(one closed chain: all of it is edge)"""
        if self._edge is None:
            ((_owner, chords),) = self.curves()
            around = sum(a[0] * b[1] - a[1] * b[0] for a, b in chords)
            self._edge = [(*a, *b) if around > 0 else (*b, *a) for a, b in chords if a != b]
        return self._edge

    def curves(self):
        out = []
        if sum(piece.many(self.chord) for piece in self.pieces) > MAX_CHORDS:
            raise Trouble(TOO_FINE)
        for piece in self.pieces:
            n = piece.many(self.chord)
            points = [piece.at(k / n) for k in range(n)] + [piece.at(1)]
            out += zip(points, points[1:])
        return [(self, out)]


def _rows(piece):
    """The parts of a piece that only go up or only go down: (low, high, left, right, piece, t0, t1)."""
    cuts = [0] + piece.turns() + [1]
    out = []
    for t0, t1 in zip(cuts, cuts[1:]):
        # (its own ends: at(1) can lie a rounding error away from the start of the next piece, and a point at just that
        # height would pass between the two)
        a, b = piece.at(t0) if t0 else piece.a, piece.at(t1) if t1 < 1 else piece.b
        if a[1] == b[1]:
            continue
        if isinstance(piece, Line):
            left, right = min(a[0], b[0]), max(a[0], b[0])
        elif isinstance(piece, Cubic):  # (a Bezier curve stays within its control points)
            left, right = (f(p[0] for p in piece.poles) for f in (min, max))
        else:
            left, right = piece.c[0] - piece.r - 1e-9, piece.c[0] + piece.r + 1e-9
        out.append((min(a[1], b[1]), max(a[1], b[1]), left, right, piece, t0, t1))
    return out


def _crossing(piece, t0, t1, y):
    """The x where a part that only rises or falls passes the height y."""
    if isinstance(piece, Line):
        (ax, ay), (bx, by) = piece.a, piece.b
        return ax + (bx - ax) * (y - ay) / (by - ay)
    if isinstance(piece, Arc):
        half = math.sqrt(max(piece.r**2 - (y - piece.c[1]) ** 2, 0.0))
        right = piece.at(0.5 * (t0 + t1))[0] > piece.c[0]
        return piece.c[0] + (half if right else -half)
    return piece.at(_where(piece, t0, t1, y))[0]


def _where(piece, t0, t1, y):
    """The parameter of a cubic piece at the height y, between t0 and t1 (Newton's steps, and a
    halving where one would leave the part that is left)."""
    y0, y1, y2, y3 = (p[1] for p in piece.poles)
    a, b, c, d = y3 - 3 * y2 + 3 * y1 - y0, 3 * (y2 - 2 * y1 + y0), 3 * (y1 - y0), y0 - y
    rises = ((a * t1 + b) * t1 + c) * t1 > ((a * t0 + b) * t0 + c) * t0
    t = 0.5 * (t0 + t1)
    for _round in range(60):
        off = ((a * t + b) * t + c) * t + d
        if (off < 0) == rises:
            t0 = t
        else:
            t1 = t
        slope = (3 * a * t + 2 * b) * t + c
        step = t - off / slope if slope else t0
        if not t0 < step < t1:
            step = 0.5 * (t0 + t1)
        if abs(step - t) < 1e-13:
            return step
        t = step
    return t


class _Two(_Region):
    """a + b, a - b, a & b"""

    def __init__(self, sign, parts):
        self.sign, self.parts, self.cells = sign, parts, None
        self.weight, self.chord = sum(p.weight for p in parts), parts[0].chord
        if sign == "+" and len(parts) > 8:
            self.sort_in()

    def sort_in(self):
        """Many parts: which of them reach into each square of the area."""
        boxes, (x0, y0, x1, y1) = [p.bounds() for p in self.parts], self.bounds()
        self.many = many = min(math.ceil(math.sqrt(len(boxes))), 30)
        self.corner, self.steps = (x0, y0), ((x1 - x0) / many or 1.0, (y1 - y0) / many or 1.0)
        self.cells = [[] for _k in range(many * many)]
        for part, box in zip(self.parts, boxes):
            (i0, j0), (i1, j1) = self.cell(box[0], box[1]), self.cell(box[2], box[3])
            for i in range(i0, i1 + 1):
                for j in range(j0, j1 + 1):
                    self.cells[i * many + j].append(part)
        self.weight = max(sum(p.weight for p in cell) for cell in self.cells)

    def cell(self, x, y):
        (x0, y0), (dx, dy), last = self.corner, self.steps, self.many - 1
        return min(max(int((x - x0) / dx), 0), last), min(max(int((y - y0) / dy), 0), last)

    def bounds(self):
        boxes = [p.bounds() for p in (self.parts if self.sign == "+" else self.parts[:1])]
        return [f(b[k] for b in boxes) for k, f in enumerate((min, min, max, max))]

    def inside(self, x, y):
        if self.sign == "+":
            parts = self.parts
            if self.cells is not None:
                i, j = self.cell(x, y)
                parts = self.cells[i * self.many + j]
            return any(p.inside(x, y) for p in parts)
        first, second = self.parts
        if self.sign == "-":
            return first.inside(x, y) and not second.inside(x, y)
        return first.inside(x, y) and second.inside(x, y)

    def curves(self):
        return [c for part in self.parts for c in part.curves()]


class _Moved(_Region):
    """A copy in another place: x' = a x + b y + e, y' = c x + d y + f (turned or mirrored)."""

    def __init__(self, base, a, b, c, d, e, f):
        self.base, self.m, self.weight, self.chord = base, (a, b, c, d, e, f), base.weight, base.chord

    def inside(self, x, y):
        a, b, c, d, e, f = self.m  # (the inverse of a turn or a mirror is its transpose)
        x, y = x - e, y - f
        return self.base.inside(a * x + c * y, b * x + d * y)

    def move(self, p):
        a, b, c, d, e, f = self.m
        return a * p[0] + b * p[1] + e, c * p[0] + d * p[1] + f

    def bounds(self):
        x0, y0, x1, y1 = self.base.bounds()
        spots = [self.move(p) for p in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))]
        return [f(p[k] for p in spots) for f in (min, max) for k in (0, 1)]

    def edge(self):
        if self._edge is None:
            turned = self.m[0] * self.m[3] - self.m[1] * self.m[2] < 0
            put = [(*self.move(c[:2]), *self.move(c[2:])) for c in self.base.edge()]
            self._edge = [c[2:] + c[:2] for c in put] if turned else put
        return self._edge

    def curves(self):
        """(the base's real edge, worked out once for all of its copies)"""
        return [(self, [(c[:2], c[2:]) for c in self.edge()])]


class _Offset(_Region):
    """All within a distance of an area, or all of it that is further than that from its edge. `sharp`: where that is
    round about a corner, its two sides go on until they meet instead (not at a very flat or a very pointed corner:
    SHARP)."""

    def __init__(self, base, by, sharp=False):
        self.base, self.by, self.weight, self.chord = base, by, base.weight + 1, base.chord
        self.around = _without_tails(base.edge())
        self.near = _Near(self.around, max(abs(by), 0.2))
        self.tips, self.kites = {}, None
        if sharp and abs(by) > NEAR:
            self.tips = self.corners()
            self.kites = _Near([(*spot, *tip[1], tip) for spot, tip in self.tips.items()], max(abs(by), 0.2))

    def corners(self):
        """{place of a corner that opens: (where its round part begins, the tip, where it ends)}. A corner where two
        shapes cross is not one point but a few chords shorter than TINY: the two longer ones beside them count."""
        after = {}
        for ax, ay, bx, by in self.around:
            after.setdefault((round(ax, 7), round(ay, 7)), []).append((ax, ay, bx, by))
        out = {}
        for chord in self.around:
            if math.dist(chord[:2], chord[2:]) < TINY:
                continue
            on = after.get((round(chord[2], 7), round(chord[3], 7)), ())
            for _k in range(20):
                if len(on) != 1 or math.dist(on[0][:2], on[0][2:]) >= TINY:
                    break
                on = after.get((round(on[0][2], 7), round(on[0][3], 7)), ())
            for other in on:
                found = _tip(chord, other, self.by)
                if found is not None:
                    out[found[0]] = found[1]
        return out

    def bounds(self):
        far = max(self.by, 0.0)
        out = [v + (far if k > 1 else -far) for k, v in enumerate(self.base.bounds())]
        for _a, (x, y), _b in self.tips.values() if self.by > 0 else ():
            out = [min(out[0], x), min(out[1], y), max(out[2], x), max(out[3], y)]
        return out

    def inside(self, x, y):
        if self.by >= 0:
            return self.base.inside(x, y) or self.near.within(x, y, self.by) or self.at_tip(x, y)
        return self.base.inside(x, y) and not self.near.within(x, y, -self.by) and not self.at_tip(x, y)

    def at_tip(self, x, y):
        """In the corner that a round one leaves out."""
        if not self.tips:
            return False
        for px, py, _tx, _ty, (a, tip, b) in self.kites.around(x, y, abs(self.by)):
            sides = [_cross(p, q, (x, y)) for p, q in zip(((px, py), a, tip, b), (a, tip, b, (px, py)))]
            if all(s >= 0 for s in sides) or all(s <= 0 for s in sides):
                return True
        return False

    def sides(self):
        """(the chords of the base's edge with how far each one moves, the angles of the two that meet at each place,
        how much the edge turns there)"""
        ends, rows, by = {}, [], self.by
        for ax, ay, bx, by_ in self.around:
            size = math.hypot(bx - ax, by_ - ay)
            if size < NEAR:
                continue
            nx, ny = (by_ - ay) / size, (ax - bx) / size  # (away from the area)
            a, b, angle = (round(ax, 7), round(ay, 7)), (round(bx, 7), round(by_, 7)), math.atan2(ny, nx)
            ends.setdefault(a, [None, None])[1] = angle
            ends.setdefault(b, [None, None])[0] = angle
            rows.append((ax, ay, bx, by_, nx * by, ny * by, size, a, b))
        turns = {
            spot: None if None in pair else (pair[1] - pair[0] + math.pi) % TURN - math.pi
            for spot, pair in ends.items()
        }
        return rows, ends, turns

    def curves(self):
        """Each chord of the edge moved sideways, as far as its neighbour then crosses it, and an
        arc round each corner that opens."""
        out, by = [], self.by
        if abs(by) < NEAR:
            return self.base.curves()
        rows, ends, turns = self.sides()

        def opens(turn):  # (on a curve a corner is so flat that its arc is no more than a point)
            return (turn > 0) == (by > 0) and abs(by) * turn * turn / 8.0 > self.chord

        def crossed(spot):  # how much of a moved chord lies behind its neighbour there
            turn = turns[spot]
            return 0.0 if turn is None or opens(turn) else -by * math.tan(turn / 2.0)

        for ax, ay, bx, by_, mx, my, size, a, b in rows:
            t0, t1 = crossed(a) / size, 1 - crossed(b) / size
            if t0 < t1:
                dx, dy = bx - ax, by_ - ay
                out.append(((ax + dx * t0 + mx, ay + dy * t0 + my), (ax + dx * t1 + mx, ay + dy * t1 + my)))
        fine = math.sqrt(4 * self.chord / abs(by))
        for tip in self.tips.values():
            out += zip(tip, tip[1:])
        for spot, turn in turns.items():
            if spot in self.tips:
                continue
            if turn is None:
                before, turn = 0.0, TURN
            elif not opens(turn):
                continue
            else:
                before = ends[spot][0]
            n = max(1, math.ceil(abs(turn) / fine))
            points = [
                (spot[0] + by * math.cos(before + turn * k / n), spot[1] + by * math.sin(before + turn * k / n))
                for k in range(n + 1)
            ]
            out += zip(points, points[1:])
        return [(self, out)]


def _tip(before, after, by):
    """(the corner between two chords, [where the offset by `by` would begin to be round there, where the two sides meet
    when they go on, where it would end]); None where the corner does not open, or too little or too much."""
    (ax, ay, bx, by_), (cx, cy, dx, dy) = before, after
    ux, uy, vx, vy = bx - ax, by_ - ay, dx - cx, dy - cy
    first, turn = math.atan2(-ux, uy), math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
    if (turn > 0) != (by > 0) or not SHARP[0] < abs(turn) < SHARP[1]:
        return None
    t = ((cx - ax) * vy - (cy - ay) * vx) / (ux * vy - uy * vx)  # (where the two lines meet)
    x, y = (bx, by_) if (bx, by_) == (cx, cy) else (ax + ux * t, ay + uy * t)
    ways = ((first, by), (first + turn / 2.0, by / math.cos(turn / 2.0)), (first + turn, by))
    return (round(x, 7), round(y, 7)), [(x + far * math.cos(angle), y + far * math.sin(angle)) for angle, far in ways]


def rounding(by, line=0):
    """The offsets that round the corners of a shape by `by`: inward and out again rounds those that stand out, further out
    and back those that go in."""
    if by <= 0:
        raise Trouble(tr("round() needs a radius larger than 0."), line)
    return -by, 2.0 * by, -by


class _Traced(_Shape):
    """The area within the outline of another one, which it answers for much faster."""

    def __init__(self, region):
        self._edge = _without_tails(region.edge())
        super().__init__([Line((ax, ay), (bx, by)) for ax, ay, bx, by in self._edge], region.chord)


def _without_tails(chords):
    """The outline with ends that meet exactly (a gap of 1e-9 mm would turn a whole line of places inside out), and with one
    point for each run of chords shorter than TINY: where two curves cross, their last chords go past each other and back,
    so the corner there would turn the wrong way."""
    chords = [((round(ax, 7), round(ay, 7)), (round(bx, 7), round(by, 7))) for ax, ay, bx, by in chords]
    short = {a: b for a, b in chords if math.dist(a, b) < TINY}
    now = {}
    for begin in set(short) - set(short.values()):
        spot = short.get(begin)
        while spot is not None and spot not in now and math.dist(begin, spot) < 3 * TINY:
            now[spot] = begin
            spot = short.get(spot)
    return [(*now.get(a, a), *now.get(b, b)) for a, b in chords if now.get(a, a) != now.get(b, b)]


def _rounded(base, by, line):
    """`base` with its corners rounded; refused where a part of it is too narrow for that: a wall or a gap that closes on
    the way, or a side that is gone at the end."""
    first = _Offset(base, by)
    out, many = base, _closed(first.around)
    for step in rounding(by, line):
        out = _Offset(out, step)
        if not out.edge():
            raise Trouble(tr("round() by {radius} mm leaves nothing of this shape.", radius="%g" % (by),), line)
        out = _Traced(out)
        if _closed(out.edge()) != many:
            raise Trouble(tr("round() by {radius} mm is more than a narrow place of this shape can take: what is left there is not"
                          " defined.", radius="%g" % (by),), line)  # fmt: skip
    close, near = 1e-3, _Near(out.edge(), 0.2)
    for side in _straight_on(first):
        if sum(math.dist(c[:2], c[2:]) for c in side) < 0.01:
            continue  # (between the two last chords of curves that cross)
        if not any(near.within(x, y, close) for x, y in _spots(side, math.sqrt(2.0 * by * close))):
            (ax, ay), (bx, by_) = side[0][:2], side[-1][2:]
            raise Trouble(tr("round() by {radius} mm leaves nothing of the side from [{ax}, {ay}] to [{bx}, {by}] of this shape: it is"
                          " too short for that.", radius="%g" % (by,), ax="%.4g" % (ax,), ay="%.4g" % (ay,), bx="%.4g" % (bx,), by="%.4g" % (by_,)), line)  # fmt: skip
    return out


def _closed(chords):
    """How many outlines there are."""
    group = {}

    def of(spot):
        while group.setdefault(spot, spot) != spot:
            group[spot] = spot = group[group[spot]]
        return spot

    for chord in chords:
        group[of(chord[:2])] = of(chord[2:])
    return sum(1 for spot in group if group[spot] == spot)


def _straight_on(offset):
    """The outline that is offset, cut at its corners: [[chord, ...], ...]"""
    rows, _ends, turns = offset.sides()
    begins = {row[7]: row for row in rows}
    corners = [row for row in rows if turns[row[7]] is None or abs(turns[row[7]]) > 0.05]
    left, out = {id(row) for row in rows}, []
    for first in corners + rows:
        side, row = [], first
        while row is not None and id(row) in left:
            left.remove(id(row))
            side.append(row[:4])
            turn = turns[row[8]]
            row = None if turn is None or abs(turn) > 0.05 else begins.get(row[8])
        if side:
            out.append(side)
    return out


def _spots(side, step):
    """Places on a side, not further apart than `step`."""
    for ax, ay, bx, by in side:
        n = min(max(1, math.ceil(math.dist((ax, ay), (bx, by)) / step)), 2000)
        for k in range(n):
            yield ax + (bx - ax) * (k + 0.5) / n, ay + (by - ay) * (k + 0.5) / n


class _Near:
    """Chords sorted into squares, to ask quickly whether one lies within a distance."""

    def __init__(self, chords, size):
        self.size, self.cells = size, {}
        for chord in chords:
            self.add(chord)

    def add(self, chord):
        ax, ay, bx, by = chord[:4]
        s = self.size
        for i in range(math.floor(min(ax, bx) / s), math.floor(max(ax, bx) / s) + 1):
            for j in range(math.floor(min(ay, by) / s), math.floor(max(ay, by) / s) + 1):
                self.cells.setdefault((i, j), []).append(chord)

    def around(self, x, y, far):
        s = self.size
        for i in range(math.floor((x - far) / s), math.floor((x + far) / s) + 1):
            for j in range(math.floor((y - far) / s), math.floor((y + far) / s) + 1):
                yield from self.cells.get((i, j), ())

    def within(self, x, y, far):
        limit = far * far
        return any(_apart2(x, y, chord) < limit for chord in self.around(x, y, far))


def _apart2(x, y, chord):
    """The square of a point's distance from a chord."""
    ax, ay, bx, by = chord[:4]
    dx, dy = bx - ax, by - ay
    size = dx * dx + dy * dy
    t = ((x - ax) * dx + (y - ay) * dy) / size if size else 0.0
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    dx, dy = ax + dx * t - x, ay + dy * t - y
    return dx * dx + dy * dy


def _outline(region):
    """The chords of a region's curves that have the area on one side only, turned so that it is
    on their left. Where the outlines of two shapes run along each other, one of them counts."""
    groups = [g for g in region.curves() if g[1]]
    if not groups:
        return []
    if sum(len(chords) for _owner, chords in groups) > MAX_CHORDS:
        raise Trouble(TOO_FINE)
    boxes = [_box(chords) for _owner, chords in groups]
    size = max(max(b[k + 2] for b in boxes) - min(b[k] for b in boxes) for k in (0, 1))
    longest = max(size / 300.0, 0.02)
    kept = _Near([], max(longest, 0.2))
    kept.left = MAX_WORK
    out = []
    for k, (owner, chords) in enumerate(groups):
        if len(groups) > 1 and _alone(k, groups, boxes):
            out += _whole(region, owner)
            continue
        for a, b in chords:
            length = math.dist(a, b)
            if length < 1e-9:
                continue
            n = max(1, math.ceil(length / longest))
            for i in range(n):
                p = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
                q = b if i == n - 1 else (a[0] + (b[0] - a[0]) * (i + 1) / n, a[1] + (b[1] - a[1]) * (i + 1) / n)
                _sort(region, p, q, kept, out)
    return out + _gaps(out)


def _loose(chords):
    """The places where a chord ends and none begins, and those where one begins and none ends."""
    count = {}
    for ax, ay, bx, by in chords:
        count[bx, by] = count.get((bx, by), 0) + 1
        count[ax, ay] = count.get((ax, ay), 0) - 1
    ends = [spot for spot, n in count.items() for _k in range(n)]
    return ends, [spot for spot, n in count.items() for _k in range(-n)]


def _gaps(chords):
    """The short chords that are missing where two outlines cross at a very small angle (there the
    area between them is too thin to see for a while)."""
    ends, starts = _loose(chords)
    near = _Near([(*spot, *spot, k) for k, spot in enumerate(starts)], GAP)
    found = []
    for i, end in enumerate(ends):
        for spot in near.around(*end, GAP):
            found.append((math.dist(end, spot[:2]), i, spot[4]))
    out, done, used = [], set(), set()
    for far, i, k in sorted(found):
        if i not in done and k not in used and far <= GAP:
            done.add(i)
            used.add(k)
            out.append((*ends[i], *starts[k]))
    return out


def _box(chords):
    """[x0, y0, x1, y1] round chords (a, b), a little wider."""
    xs, ys = [p[0] for pair in chords for p in pair], [p[1] for pair in chords for p in pair]
    return [min(xs) - 1e-3, min(ys) - 1e-3, max(xs) + 1e-3, max(ys) + 1e-3]


def _alone(k, groups, boxes):
    """Does no other outline come near this one (a hole in a plate, say)?"""
    x0, y0, x1, y1 = boxes[k]
    for i, (a0, b0, a1, b1) in enumerate(boxes):
        if i == k or a0 > x1 or a1 < x0 or b0 > y1 or b1 < y0:
            continue
        for (ax, ay), (bx, by) in groups[i][1]:
            if (ax > x0 or bx > x0) and (ax < x1 or bx < x1) and (ay > y0 or by > y0) and (ay < y1 or by < y1):
                return False
    return True


def _whole(region, owner):
    """The edge of a shape that stands alone: all of it is edge of the region, or nothing."""
    chords = owner.edge()
    if not chords:
        return []
    ax, ay, bx, by = max(chords, key=lambda c: math.dist(c[:2], c[2:]))
    side = _sides(region, (ax, ay), (bx, by), math.dist((ax, ay), (bx, by)), 0.5)
    if side == 0:
        return []
    return chords if side > 0 else [c[2:] + c[:2] for c in chords]


def _sort(region, a, b, kept, out):
    """Keeps a chord if it is edge, drops it if not, halves it where that changes on the way."""
    kept.left -= region.weight
    if kept.left < 0:
        raise Trouble(TOO_FINE)
    length = math.dist(a, b)
    end = min(0.03, 2e-4 / length)
    looks = (0.5,) if length < 1e-5 else (end, 0.5, 1 - end)
    found = set()
    for t in looks:
        side = _sides(region, a, b, length, t)
        if side:
            chord = (*a, *b) if side > 0 else (*b, *a)
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            if any(_twins(chord, x, y, other, 5 * region.chord) for other in kept.around(x, y, 5 * region.chord)):
                side = 0  # (another outline that is kept runs along it here)
        found.add(side)
    if len(found) > 1:
        middle = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
        _sort(region, a, middle, kept, out)
        _sort(region, middle, b, kept, out)
    elif side:
        kept.add(chord)
        out.append(chord)


def _twins(chord, x, y, other, far):
    """Does another chord run along this one at (x, y), the same way?"""
    ax, ay, bx, by = other
    dx, dy, ex, ey = bx - ax, by - ay, chord[2] - chord[0], chord[3] - chord[1]
    size = dx * dx + dy * dy
    if not 0 < (x - ax) * dx + (y - ay) * dy < size:  # (beside its end: the next one of a chain)
        return False
    if _apart2(x, y, other) > far * far:
        return False
    return dx * ex + dy * ey > 0.99 * math.sqrt(size) * math.hypot(ex, ey)


def _sides(region, a, b, length, t):
    """1: the area is on the left of a -> b only, -1: on the right only, 0: on both or on none."""
    far = SIDE * region.chord
    x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
    nx, ny = (a[1] - b[1]) / length * far, (b[0] - a[0]) / length * far
    return region.inside(x + nx, y + ny) - region.inside(x - nx, y - ny)


# ---- a planned sketch


class Area:
    """The area of a planned sketch (or, with `tree`, of one of its shapes)."""

    def __init__(self, step, tree=None):
        self.shapes = {s["id"]: s for s in step["shapes"]}
        self.names, self.done, self.chains, self.counted = step.get("names", {}), {}, {}, {}
        self.chord = CHORD
        wanted = self.count(step["area"] if tree is None else tree)
        if wanted > MAX_WANTED:
            raise Trouble(TOO_FINE, step.get("line", 0))
        if wanted > WANTED:
            self.chord = min(CHORD * (wanted / WANTED) ** 2, COARSE)
        self.region = self.of(step["area"] if tree is None else tree)

    def count(self, tree):
        """How many fine chords the outlines have, every copy counted."""
        if not isinstance(tree, str):
            ((_sign, parts),) = tree.items()
            return sum(self.count(p) for p in parts)
        if tree not in self.counted:
            shape = self.shapes.get(tree, {})
            if tree in self.names:
                found = self.count(self.names[tree])
            elif "of" in shape:
                found = self.count(shape["of"]) * len(places(shape) or [1])
            else:
                self.chains[tree] = chain(shape)
                found = sum(piece.many() for piece in self.chains[tree])
            self.counted[tree] = found
        return self.counted[tree]

    def of(self, tree):
        if isinstance(tree, str):
            if tree not in self.done:
                self.done[tree] = (
                    self.of(self.names[tree]) if tree in self.names else self.shape(self.shapes[tree])
                )
            return self.done[tree]
        ((sign, parts),) = tree.items()
        return _Two(sign, [self.of(p) for p in parts])

    def shape(self, shape):
        kind = shape["kind"]
        if kind == "stroke" and _strokes().crosses(self.chains[shape["id"]]):
            return _Two("+", [_Shape(band, self.chord) for band in _strokes().bands(shape)])
        if "of" not in shape:
            return _Shape(self.chains[shape["id"]], self.chord)
        base = self.of(shape["of"])
        if kind == "offset":
            return _Offset(base, number(shape["by"]), bool(shape.get("sharp")))
        if kind == "round":
            return _rounded(base, number(shape["by"]), shape.get("line", 0))
        moves = places(shape)
        if moves is None:
            raise Trouble(tr("{shape}() of a shape is not converted yet.", shape=kind), shape.get("line", 0))
        copies = [_Moved(base, *move) for move in moves]
        return copies[0] if len(copies) == 1 else _Two("+", copies)

    def inside(self, x, y):
        return self.region.inside(x, y)

    def grown(self, by):
        """The area with everything within a distance of it, or (below 0) without that."""
        return _Offset(self.region, by)

    def size(self):
        """How large the area is, in mm2 (from its outline, by chords)."""
        edge = self.region.edge()
        ends, starts = _loose((*(round(v, 7) + 0.0 for v in c),) for c in edge)
        if ends or starts:
            raise Trouble(tr("The outline of this sketch could not be closed: two of its shapes lie almost on each other."))
        x = edge[0][0] if edge else 0.0  # (counted from there: exact far from the origin as well)
        return 0.5 * sum((ax - x + bx - x) * (by - ay) for ax, ay, bx, by in edge)

    def box(self):
        """[x0, y0, x1, y1]"""
        edge = self.region.edge()
        if not edge:
            return None
        xs, ys = [v for c in edge for v in (c[0], c[2])], [v for c in edge for v in (c[1], c[3])]
        return [min(xs), min(ys), max(xs), max(ys)]


def places(shape):
    """Where a mirror, move, turn, repeat or spin puts its shape: [(a, b, c, d, e, f)], a point
    [x, y] going to [a x + b y + e, c x + d y + f]. None for what is no copy."""
    kind = shape["kind"]
    if kind == "mirror":
        twice = 2.0 * number(shape.get("at", 0))
        return [(-1, 0, 0, 1, twice, 0) if shape["across"] == "y" else (1, 0, 0, -1, 0, twice)]
    if kind == "move":
        return [(1, 0, 0, 1) + _flat(shape["by"])]
    if kind == "repeat":
        return [(1, 0, 0, 1) + _flat(p) for p in shape["at"]]
    if kind in ("turn", "spin"):
        count = int(number(shape["count"])) if kind == "spin" else 1
        step = number(shape["angle"]) if kind == "turn" else number(shape.get("step", 360.0 / max(count, 1)))
        out = []
        for k in range(count):
            angle = math.radians(step * (k if kind == "spin" else 1))
            c, s = math.cos(angle), math.sin(angle)
            out.append((c, -s, s, c, 0.0, 0.0))
        return out
    return None


def loops(step):
    """Each drawn shape where the area has it: [{"shape": id, "pieces": [line, arc or cubic]}];
    what stands inside an offset comes as {"shape", "by", "of": [...]}."""
    shapes, names = {s["id"]: s for s in step["shapes"]}, step.get("names", {})

    def of(tree):
        if isinstance(tree, dict):
            ((_sign, parts),) = tree.items()
            return [loop for part in parts for loop in of(part)]
        if tree in names:
            return of(names[tree])
        shape = shapes[tree]
        if "of" not in shape:
            return [{"shape": tree, "chain": chain(shape)}]
        inner = of(shape["of"])
        if shape["kind"] == "offset":
            return [{"shape": tree, "by": number(shape["by"]), "of": inner}]
        moves = places(shape)
        if moves is None:
            raise Trouble(tr("{shape}() of a shape is not converted yet.", shape=shape["kind"]), shape.get("line", 0))
        return [_carried(loop, move) for move in moves for loop in inner]

    return [_said(loop) for loop in of(step["area"])]


def _carried(loop, move):
    a, b, c, d, e, f = move
    if "of" in loop:
        return dict(loop, of=[_carried(inner, move) for inner in loop["of"]])
    put = [piece.moved(lambda p: (a * p[0] + b * p[1] + e, c * p[0] + d * p[1] + f)) for piece in loop["chain"]]
    return dict(loop, chain=put)


def _said(loop):
    if "of" in loop:
        return dict(loop, of=[_said(inner) for inner in loop["of"]])
    return {"shape": loop["shape"], "pieces": [piece.said() for piece in loop["chain"]]}


_last = []  # the sketches asked about last: [(step, Area)]


def area_of(step):
    """The Area of a planned sketch, kept while the same step is asked about."""
    for known, area in _last:
        if known is step or all(known.get(k) == step.get(k) for k in ("area", "names", "shapes")):
            return area
    area = Area(step)
    _last.insert(0, (step, area))
    del _last[6:]
    return area


def inside(step, x, y):
    """Does a point lie in the area of a planned sketch?"""
    return area_of(step).inside(x, y)


def area(step):
    """The size of a planned sketch's area in mm2."""
    return area_of(step).size()
