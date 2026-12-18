# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a live picture stops when its value goes past what the part can take.

While a handle is dragged (or a number typed), Fillet / Chamfer (fillet_live.py), Press Pull /
Offset Face, Shell and Extrude (live_shapes.py) and Draft (draft_live.py) show a picture that
follows every mouse move, and the exact solid is built only when the mouse rests. The value
itself stops at the largest one that works (value_limits.py: Luca's rule), but that limit is
found by building the solid, so on the first drag past it nothing knew it yet: the picture
followed the arrow into geometry no solid can have (Luca, 2026-12-17: a fillet dragged to
19.64 mm on a 20 mm square prism drew rounds crossing each other in a pyramid of triangles
poking out of the top; "this happens to everything that goes past its limit").

Each picture now says what is impossible in its own geometry (its `trouble()`, a few numpy
operations on the points it draws anyway):

  * an outline that turns back on itself (outline_turned): a face that shrank through
    nothing (a hole's wall pushed out past its axis, a taper wider than its profile, a shell
    wall thicker than half the part, a fillet's band longer at its far line than its edge);
  * a point that leaves the part where the picture must stay inside it (outside_box): a face
    pushed in past the opposite one, a shell's inner wall, a round's band;
  * two pieces of one outline that meet (meeting): far-apart parts of a tapered profile
    growing into each other (a U whose arms widen together, a waist pinching shut, a hole
    widening into the outline or into another hole).

and Stop below keeps the picture at the furthest value on the way there that is still
possible: found once by bisection over the picture alone (a few milliseconds), then every
later move past it is answered without looking again. Only the PICTURE stops: the value, the
arrow and OK still follow value_limits (the exact limit), so a picture's own bound can never
keep the value below what the part really takes; the exact solid replaces the picture as soon
as the mouse rests, as before.

Pure Python (numpy where it is there): unit tested in Fission180Tests/unit/test_live_stop.py.
"""

import math

try:  # FreeCAD ships numpy; without it the checks find nothing (the picture as before)
    import numpy as _np
except Exception:  # pragma: no cover
    _np = None

STEP = 0.01  # how close the picture's stop is found (mm or degrees along the way)
MAX_LOOKS = 40  # the most pictures one bisection looks at


# -- a picture's values as numbers --------------------------------------------------------------
def flatten(values):
    """(shape, numbers): the numbers of `values` (a number, or dicts / lists / tuples of them,
    with anything else - names, flags, None - kept in `shape`), in a fixed order. Two values
    with the same shape lie on one straight way (lerp) and rebuild() puts numbers back."""
    numbers = []

    def walk(v):
        if isinstance(v, bool) or v is None or isinstance(v, str):
            return ("=", v)
        if isinstance(v, (int, float)):
            numbers.append(float(v))
            return "#"
        if isinstance(v, dict):
            return ("d", tuple((k, walk(v[k])) for k in sorted(v, key=repr)))
        if isinstance(v, (list, tuple)):
            return ("l" if isinstance(v, list) else "t", tuple(walk(x) for x in v))
        return ("=", repr(v))

    return walk(values), numbers


def rebuild(shape, numbers):
    """The values of `shape` (flatten) with `numbers` in it."""
    it = iter(numbers)

    def make(s):
        if s == "#":
            return float(next(it))
        kind, body = s
        if kind == "=":
            return body
        if kind == "d":
            return {k: make(x) for k, x in body}
        items = [make(x) for x in body]
        return items if kind == "l" else tuple(items)

    return make(shape)


def _lerp(a, b, t):
    return [x + (y - x) * t for x, y in zip(a, b)]


def _norm(a):
    return math.sqrt(sum(x * x for x in a))


def _sub(a, b):
    return [x - y for x, y in zip(a, b)]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


class Stop:
    """Where one picture stops, for one set of picks (a new one per picture). at(values,
    fits) gives the values to draw: `values` when the picture is possible there, else the
    furthest values on the straight way to them from the last values drawn (or `start`) that
    are. The values found not to be possible are kept: a move further the same way is held at
    once, without looking at the picture again (fits() is not called)."""

    def __init__(self, step=STEP):
        self.step = step
        self.shape = None
        self.fit = None  # the numbers last drawn that are possible
        self.bad = None  # the nearest numbers found not possible, past `fit` on the way there
        self.looks = 0  # pictures looked at (tests: never a bisection on every move)

    def reset(self):
        self.shape, self.fit, self.bad = None, None, None

    def _fits(self, fits, shape, numbers):
        self.looks += 1
        try:
            return bool(fits(rebuild(shape, numbers)))
        except ValueError:
            return False  # (a size the picture cannot draw at all: not possible either)

    def _held(self, x):
        """True when `x` lies on the way from `fit` through `bad`, at or past `bad`."""
        if self.fit is None or self.bad is None:
            return False
        way, ahead = _sub(self.bad, self.fit), _sub(x, self.fit)
        length, going = _norm(way), _norm(ahead)
        if length < 1e-12 or going < length * (1.0 - 1e-9):
            return False
        return _dot(way, ahead) >= length * going * (1.0 - 1e-9)

    def _still_ahead(self, x):
        """True when `bad` is still ahead of `x` on the same way (`x` fits, between them)."""
        if self.fit is None or self.bad is None:
            return False
        way, rest = _sub(self.bad, self.fit), _sub(self.bad, x)
        length, left = _norm(way), _norm(rest)
        if length < 1e-12 or left < 1e-12:
            return False
        return _dot(way, rest) >= length * left * (1.0 - 1e-9)

    def at(self, values, fits, start=None):
        """The values to draw for `values` (the same object when it is possible), or None when
        nothing on the way is (no values drawn before, `start` None or not possible either).
        `fits(values)` says whether the picture is possible there; it may raise ValueError
        for `values` themselves (the caller's own "cannot draw this": passed on)."""
        shape, x = flatten(values)
        if shape != self.shape:
            self.reset()
            self.shape = shape
        if self._held(x):
            return rebuild(shape, self.fit)
        self.looks += 1
        if fits(values):
            if not self._still_ahead(x):
                self.bad = None
            self.fit = x
            return values
        lo = self.fit
        if lo is None:
            if start is None:
                return None
            start_shape, lo = flatten(start)
            if start_shape != shape or not self._fits(fits, shape, lo):
                return None
        length = _norm(_sub(x, lo))
        a, b = 0.0, 1.0
        for _ in range(MAX_LOOKS):
            if (b - a) * length <= self.step:
                break
            m = 0.5 * (a + b)
            if self._fits(fits, shape, _lerp(lo, x, m)):
                a = m
            else:
                b = m
        self.fit, self.bad = _lerp(lo, x, a), _lerp(lo, x, b)
        return rebuild(shape, self.fit)


# -- what no solid can have ---------------------------------------------------------------------
class Outline:
    """Pieces of a picture's outlines that keep their direction while the values change: a
    face's edge (live_shapes, draft_live), a round's rails along its edge (fillet_live). `ref`:
    the points where they start (N x 3: the picture at no change, or at a tiny size), `pairs`
    (M x 2): the pieces, by point index. Pieces shorter than `tol` there are left out (an
    extrusion's sides at length 0)."""

    def __init__(self, ref, pairs, tol):
        self.tol = float(tol)
        self.a = self.b = self.dirs = None
        if _np is None:
            return
        ref = _np.asarray(ref, dtype=float).reshape(-1, 3)
        pairs = _np.asarray(pairs, dtype=int).reshape(-1, 2)
        if len(pairs) == 0 or len(ref) == 0:
            return
        d = ref[pairs[:, 1]] - ref[pairs[:, 0]]
        length = _np.linalg.norm(d, axis=1)
        keep = length > self.tol
        if not keep.any():
            return
        self.a, self.b = pairs[keep, 0], pairs[keep, 1]
        self.dirs = d[keep] / length[keep][:, None]

    def turned(self, points, skip=None):
        """True when a piece now points the other way (its face shrank through nothing).
        `skip`: a boolean per point; pieces with both ends skipped are not looked at."""
        if self.dirs is None:
            return False
        points = _np.asarray(points, dtype=float)
        d = points[self.b] - points[self.a]
        along = _np.einsum("ij,ij->i", d, self.dirs)
        bad = along < -self.tol
        if skip is not None:
            bad &= ~(skip[self.a] & skip[self.b])
        return bool(bad.any())


def _point_piece(p, q0, q1):
    """Distances from the points p to the pieces q0-q1 (K x 2 each)."""
    d = q1 - q0
    dd = _np.einsum("ij,ij->i", d, d)
    t = _np.einsum("ij,ij->i", p - q0, d) / _np.where(dd > 0.0, dd, 1.0)
    t = _np.clip(_np.where(dd > 0.0, t, 0.0), 0.0, 1.0)
    r = p - (q0 + d * t[:, None])
    return _np.hypot(r[:, 0], r[:, 1])


def _apart(a, b, c, d):
    """Distances between the pieces a-b and c-d (K x 2 each): 0 where they cross."""

    def side(p, q0, q1):
        u, v = q1 - q0, p - q0
        return u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]

    s1, s2 = side(c, a, b), side(d, a, b)
    t1, t2 = side(a, c, d), side(b, c, d)
    crossed = (s1 * s2 < 0.0) & (t1 * t2 < 0.0)
    dist = _np.minimum(
        _np.minimum(_point_piece(a, c, d), _point_piece(b, c, d)),
        _np.minimum(_point_piece(c, a, b), _point_piece(d, a, b)),
    )
    return _np.where(crossed, 0.0, dist)


def _close_pairs(a, b, tol):
    """(i, j), i < j, of pieces a-b (M x 2 each) whose boxes, grown by `tol`, may overlap:
    by a grid of cells about twice a typical piece long (a piece goes into every cell its
    box covers), so pieces only meet the ones in their own cells."""
    lo, hi = _np.minimum(a, b) - tol, _np.maximum(a, b) + tol
    span = hi - lo
    size = max(float(_np.median(_np.maximum(span[:, 0], span[:, 1]))) * 2.0, tol * 4.0, 1e-9)
    while True:
        c0 = _np.floor(lo / size).astype(_np.int64)
        c1 = _np.floor(hi / size).astype(_np.int64)
        per = (c1[:, 0] - c0[:, 0] + 1) * (c1[:, 1] - c0[:, 1] + 1)
        if int(per.sum()) <= 8 * len(a) + 1000:
            break
        size *= 2.0  # (long pieces over many cells: bigger cells)
    piece = _np.repeat(_np.arange(len(a)), per)
    k = _np.arange(len(piece)) - _np.repeat(_np.cumsum(per) - per, per)
    width = (c1[:, 0] - c0[:, 0] + 1)[piece]
    cx = c0[piece, 0] + k % width
    cy = c0[piece, 1] + k // width
    key = (cx - cx.min()) * (int(cy.max() - cy.min()) + 1) + (cy - cy.min())
    order = _np.lexsort((piece, key))
    key, piece = key[order], piece[order]
    first = _np.r_[0, _np.flatnonzero(key[1:] != key[:-1]) + 1]
    size_of = _np.diff(_np.r_[first, len(key)])
    start = _np.repeat(first, size_of)
    end = start + _np.repeat(size_of, size_of)
    counts = end - _np.arange(len(key)) - 1
    n = int(counts.sum())
    if n == 0:
        return _np.zeros(0, dtype=int), _np.zeros(0, dtype=int)
    row = _np.repeat(_np.arange(len(key)), counts)
    col = row + 1 + (_np.arange(n) - _np.repeat(_np.cumsum(counts) - counts, counts))
    i, j = piece[row], piece[col]
    keep = (lo[i, 0] <= hi[j, 0]) & (lo[j, 0] <= hi[i, 0])
    keep &= (lo[i, 1] <= hi[j, 1]) & (lo[j, 1] <= hi[i, 1])
    return i[keep], j[keep]


def meeting(points, ref, pairs, groups, tol):
    """True when two pieces of the same group that lie apart in `ref` (more than `tol`) now
    touch or cross: `points` and `ref` (N x 2, in a plane: the moved outline and the outline
    as drawn), `pairs` (M x 2, the pieces by point index), `groups` (M: which outline each
    piece belongs to). Pieces that touch as drawn (the next piece of a polyline, a corner
    where two edges meet) are left out by `ref`. Pieces only meet the ones near them
    (_close_pairs): 20,000 pieces cost a few milliseconds."""
    if _np is None:
        return False
    pts = _np.asarray(points, dtype=float).reshape(-1, 2)
    ref = _np.asarray(ref, dtype=float).reshape(-1, 2)
    pairs = _np.asarray(pairs, dtype=int).reshape(-1, 2)
    groups = _np.asarray(groups).reshape(-1)
    if len(pairs) < 2 or len(pts) == 0:
        return False
    a, b = pts[pairs[:, 0]], pts[pairs[:, 1]]
    i, j = _close_pairs(a, b, tol)
    pi, pj = pairs[i], pairs[j]
    keep = groups[i] == groups[j]
    keep &= ~(  # (the next piece of the same polyline)
        (pi[:, 0] == pj[:, 0])
        | (pi[:, 0] == pj[:, 1])
        | (pi[:, 1] == pj[:, 0])
        | (pi[:, 1] == pj[:, 1])
    )
    i, j = i[keep], j[keep]
    if len(i) == 0:
        return False
    near = _apart(a[i], b[i], a[j], b[j]) <= tol
    if not near.any():
        return False
    i, j = i[near], j[near]
    ra, rb = ref[pairs[:, 0]], ref[pairs[:, 1]]
    return bool((_apart(ra[i], rb[i], ra[j], rb[j]) > tol).any())


def pairs_of(counts):
    """[(i, i + 1)] of the pieces of polylines with these point counts, one after the other."""
    out, base = [], 0
    for n in counts:
        out += [(base + k, base + k + 1) for k in range(int(n) - 1)]
        base += int(n)
    return out


def outside_box(points, box, margin):
    """True when a point lies more than `margin` outside `box` ((xmin, ymin, zmin), (xmax,
    ymax, zmax))."""
    if _np is None or box is None:
        return False
    points = _np.asarray(points, dtype=float).reshape(-1, 3)
    if len(points) == 0:
        return False
    lo = _np.asarray(box[0], dtype=float) - margin
    hi = _np.asarray(box[1], dtype=float) + margin
    return bool(((points < lo) | (points > hi)).any())


def box_of(bound_box):
    """((xmin, ymin, zmin), (xmax, ymax, zmax)) of a FreeCAD BoundBox (None when invalid)."""
    try:
        if not bound_box.isValid():
            return None
        return (
            (bound_box.XMin, bound_box.YMin, bound_box.ZMin),
            (bound_box.XMax, bound_box.YMax, bound_box.ZMax),
        )
    except Exception:
        return None


def part_box(shape, tol):
    """(box, margin) of a part for outside_box: the box of its geometry, from a copy without
    its display mesh (the box of a shape the window has shown is its mesh's, a little short of
    curved faces: a cylinder of radius 5 shown coarsely measured 4.998; 4 ms for 100 faces),
    with a margin of `tol`. If that fails, its own box with a margin of half a percent."""
    try:
        box = box_of(shape.copy(False, False).BoundBox)
        if box is not None:
            return box, tol
    except Exception:
        pass
    try:
        bound = shape.BoundBox
        return box_of(bound), 0.005 * bound.DiagonalLength + tol
    except Exception:
        return None, tol
