# SPDX-License-Identifier: LGPL-2.1-or-later
"""Volume, area, middle and moments of a solid, summed face by face as finely as each face needs (no Qt;
needs FreeCAD's Part). FreeCAD's own numbers look at a fixed number of places on a face: on a finished form
(large smooth faces of many spans) its Volume is up to 0.3 % off, so a Join of two bodies came out "bigger
than both together" and was refused though the shape was right. mass_exact's other way, cutting the solid into
slabs, took 2 s there and stayed as wrong; this only reads the faces, some milliseconds each.

    measure(solid) -> Measured, or None when a face is of a kind it cannot read
    volume(solid)  -> mm3, or None

Every number is an integral over the faces (Gauss's theorem). Over a whole patch: Gauss points in every
stretch between two knots, exact for polynomials. Over a part of a patch: the integral along u is done
first (F), then F dv round the face's outline (Green), whose curves are followed closely. Which way round
the outline runs is told by the flat area it encloses, which must be positive. The check on all of it: the
faces' directions, each as long as its area, add up to nothing round a closed solid; and the volume can be summed
along x, along y or along z alone, and comes out the same three times (Measured.apart: a stretch of a tube that was
counted twice, or not at all, has no direction left over, but is no solid along its axis)."""

import itertools
import math

import numpy as np

from . import face_facts

PLACES = 8  # Gauss points in a stretch
SUMS = 17  # volume, area, 3 for the middle, 6 for the moments, 3 for the direction, the volume along x, y and z
WAY, ALONG = slice(11, 14), slice(14, 17)
FAR = np.array([1, 0, 2, 2, 2, 3, 3, 3, 3, 3, 3, 0, 0, 0, 1, 1, 1])  # each grows with this power of the distance
APART = 1e-3  # of the volume: what is summed along x, y and z may differ by (a thin hose whose edges are 1e-5 open)
OPEN = 1e-5  # of the area: directions that add up to more than this are not those of a closed solid (a
# piece cut off a form is 2e-6 off: OpenCASCADE draws the line of the cut to a ten-thousandth of a mm)
WIDE = 1e-3  # of the area: at most so much more for edges the kernel left open
SETTLED = 1e-9  # of all of it: a stretch is halved until its sums change by less (_Patch.settle) ...
HALVED = 10  # ... or so many times (a hose whose section turns over within a hundredth of a mm) ...
SPREAD = 2, 8  # ... or until so many times as many stretches change as at first, and more than so many (a fold)
GRID = 100_000  # places of a patch worked out in one piece (settle): 17 sums each, and twice that on the way
SANE = 0.03  # (FreeCAD's own area is up to 1 % off on a stretched face)
STEPS = 16  # an outline's curve in so many stretches, at least
EXACT_DEGREE = 5  # (PLACES points are exact to degree 15: the volume of a patch of degree d is of 3 d - 1)
EASY_DEGREE = 3  # (in a plane a piece of such a curve sums up polynomials of degree 14: 8 places are exact)
CHUNK = 1000  # places of an outline summed in one piece
SMOOTH = 20  # places between two knots that tell a smooth sum, at least (_before_smooth) ...
TAIL = 1e-10  # ... when the last terms of its row are at most so much of the largest
ROUND = ("Cylinder", "Cone", "Sphere", "Toroid")
OTHERS = ("SurfaceOfExtrusion", "SurfaceOfRevolution", "BezierSurface")
BOUNDS = ("Forward", "Reversed")  # (a cut of two rings left lines and faces lying inside the part, "Internal")
WAYS = ((0, 0), (1, 0), (0, 1), (2, 0), (1, 1), (0, 2))  # derived so often along u and v
_X, _W = np.polynomial.legendre.leggauss(PLACES)


def _slope_table():
    """What gives the slopes at the Gauss points of the polynomial through its values there (FreeCAD's
    curves on a surface tell their places, but not their slopes)."""
    powers = np.vander(_X, PLACES, increasing=True)
    slopes = np.zeros((PLACES, PLACES))
    slopes[:, 1:] = powers[:, :-1] * np.arange(1, PLACES)
    return slopes @ np.linalg.inv(powers)


_D = _slope_table()


class Measured:
    """volume, area, center (x, y, z), inertia (3 x 3 rows, density 1, about the center, with
    OpenCASCADE's signs)."""

    def __init__(self, sums, origin, sane=False):
        self.sane = sane  # (each face's area is that of FreeCAD's own number, nearly: _sane)
        volume, area = float(sums[0]), float(sums[1])
        self.apart = float(np.abs(sums[ALONG] - volume).max()) / abs(volume)  # (0 for a solid: see APART)
        middle = sums[2:5] / volume
        square, mixed = sums[5:8], sums[8:11]  # (x2, y2, z2; xy, yz, zx)
        second = np.array([[square[0], mixed[0], mixed[2]], [mixed[0], square[1], mixed[1]],
                           [mixed[2], mixed[1], square[2]]]) - volume * np.outer(middle, middle)  # fmt: skip
        self.volume, self.area = volume, area
        self.center = tuple((middle + origin).tolist())
        self.inertia = (np.eye(3) * np.trace(second) - second).tolist()


def measure(solid, either_way=False):
    """Measured, or None: a face cannot be read, or they do not close. A solid that is inside out has a volume below 0:
    None too, but for `either_way`."""
    try:
        faces = solid.Faces
        origin = _origin(solid, faces)
        total, sane = np.zeros(SUMS), True
        for face in faces:
            if face.Orientation not in BOUNDS:
                continue
            share = _kept_share(face, origin)
            if share is None:
                return None
            total += share
            sane = sane and face_facts.kept(face, "sane", lambda: _sane(face, share))
        # (counted from the solid's own middle: an outline drawn to a ten-thousandth of a mm does not quite close)
        middle = solid.BoundBox.Center
        off = (np.array([middle.x, middle.y, middle.z]) - origin) * total[WAY]
        total[0] -= float(off.sum()) / 3.0
        total[ALONG] -= off
        good = np.isfinite(total).all() and (total[0] > 0 or either_way and total[0] < 0) and np.linalg.norm(total[WAY]) < _open(solid, total[1])
        return Measured(total, origin, sane) if good else None
    except Exception:
        return None


def read_ahead(shape):
    """Reads the faces of a solid, or one face, and keeps what they come to: a generator, so that the caller can
    let the window live in between (a face cut out of a free-form patch by many curves takes up to a second).
    measure() and face_area() have nothing left to do but add up then. Ends early at a face of a kind that
    cannot be read."""
    if shape.ShapeType == "Face":
        faces, origin = [shape], _middle(shape)
    else:
        faces = shape.Faces
        for k, face in enumerate(faces):  # (_origin asks for the print of each)
            face_facts.print_of(face)
            if k % 20 == 19:
                yield
        origin = _origin(shape, faces)
        faces = [f for f in faces if f.Orientation in BOUNDS]
    at = tuple(origin.tolist())
    for face in faces:
        share = face_facts.known(face, ("sums", at))
        if share is None:
            face_facts.put(face, "origin", at)
            share = yield from _share_steps(face, origin)
            if share is None:
                return
            face_facts.put(face, ("sums", at), share)
        face_facts.kept(face, "sane", lambda face=face, share=share: _sane(face, share))
        yield


def _open(solid, area):
    """How much the directions may add up to: more where the kernel itself left the edges open (a fillet's are up to
    0.09 mm wide), as no number of such a solid is surer than that."""
    wide = sum(e.Tolerance * e.Length for e in solid.Edges if e.Tolerance > 2e-6 and not e.Degenerated)
    return OPEN * area + min(wide, WIDE * area)


def _origin(solid, faces):
    """Where places are counted from: the middle of the solid, or the one that most of its faces were summed
    from before when that is about as near (then only the faces a step changed are summed)."""
    box = solid.BoundBox
    middle = np.array([box.Center.x, box.Center.y, box.Center.z])
    votes = {}
    for face in faces:
        was = face_facts.known(face, "origin")
        if was is not None:
            votes[was] = votes.get(was, 0) + 1
    if votes:
        best = np.array(max(votes, key=votes.get))
        if np.linalg.norm(best - middle) <= 0.5 * box.DiagonalLength:
            return best
    return middle


def _kept_share(face, origin):
    """_share, kept for the face (face_facts). (A face where two bodies met is turned round: another print.)"""
    at = tuple(origin.tolist())

    def work():
        face_facts.put(face, "origin", at)
        return _share(face, origin)

    return face_facts.kept(face, ("sums", at), work)


def _sane(face, share):
    """The face's area is FreeCAD's within SANE: its outline was read right. (With the directions that add up to
    nothing this stands for comparing the whole with FreeCAD's volume, which sums every face again.)"""
    return abs(float(share[1]) - face.Area) <= SANE * abs(face.Area)


def volume(solid):
    found = measure(solid)
    return None if found is None else found.volume


def _middle(face):
    middle = face.BoundBox.Center
    return np.array([middle.x, middle.y, middle.z])


def face_area(face):
    """The area of one face (mm2), or None."""
    try:
        share = _kept_share(face, _middle(face))
        return float(share[1]) if share is not None and np.isfinite(share[1]) and share[1] > 0 else None
    except Exception:
        return None


def lost(whole, pieces):
    """How much of the volume of `whole` the `pieces` it was cut into lack (mm3; below 0: they hold more), or
    None when a face is of a kind this cannot read. Only the faces the cut changed are read: a face that went
    into a piece as it was counts the same in both, and one that lies between two pieces counts to neither."""
    origin = _origin(whole, whole.Faces)
    left = {}
    for way, faces in ((1.0, whole.Faces), (-1.0, [f for piece in pieces for f in piece.Faces])):
        for face in faces:
            same = left.setdefault(face.hashCode(), [])
            for k, (sign, other) in enumerate(same):
                turned = face.Orientation != other.Orientation
                if other.isSame(face) and (sign != way) != turned:
                    del same[k]
                    break
            else:
                same.append((way, face))
    total = np.zeros(SUMS)
    try:
        for way, face in (one for same in left.values() for one in same):
            share = _kept_share(face, origin)
            if share is None:
                return None
            total += way * share
    except Exception:
        return None
    return float(total[0]) if np.isfinite(total).all() else None


def _share(face, origin):
    """The face's part of every sum, or None."""
    steps = _share_steps(face, origin)
    while True:
        try:
            next(steps)
        except StopIteration as end:
            return end.value


def _share_steps(face, origin):
    """_share, with a yield after each piece of the work."""
    kind = type(face.Surface).__name__
    if kind in ROUND:
        return (yield from _summed(face, _Round(face, origin)))
    if kind in OTHERS:
        same = face.copy(False, False).toNurbs().Faces  # (not drawn: see body_gap.Measured)
        if len(same) != 1 or type(same[0].Surface).__name__ != "BSplineSurface":
            return None
        yield
        return (yield from _share_steps(same[0], origin))
    if kind not in ("Plane", "BSplineSurface", "OffsetSurface"):
        return None
    patch = _Patch(face, origin)
    if kind != "Plane" and _whole(face, patch):
        face_facts.put(face, "sane", True)  # (no outline to read)
        return _way(face) * patch.all()
    return (yield from _summed(face, patch))


def _way(face):
    way = np.full(SUMS, -1.0 if face.Orientation == "Reversed" else 1.0)
    way[1] = 1.0  # (an area has no direction)
    return way


def _summed(face, patch):
    """The sums over a part of a patch, from its outline (a generator, as _share_steps)."""
    other = patch.turned() if isinstance(patch, _Patch) else None
    if other is not None:  # (first along the way with fewer stretches: u and v change places)
        found = yield from _summed(face, other)
        if found is not None:
            area = found[1]
            found = -found
            found[1] = area
        return found
    outline = _outline(face, patch)
    if outline is None:
        return None
    u, v, dv = outline
    steps = np.abs(dv) > 1e-14 * (patch.ends[3] - patch.ends[2])
    u, v, dv = u[steps], v[steps], dv[steps]
    # (where v stays the same nothing is added, and the two long sides of a lofted wall of 96 points were
    # 1,500 such places, each with the whole wall summed up to it: 25 s for a lamp shade by code, 2026-12-23)
    around = float(u @ dv)
    if around == 0.0:
        return np.zeros(SUMS)
    yield
    total, done = np.zeros(SUMS), 0
    for found in patch.along_u(u, v):
        total += dv[done : done + len(found)] @ found
        done += len(found)
        yield
    return _way(face) * np.sign(around) * total


def _along(curve, a, b, numbers, more=(), reach=None):
    """Gauss points along a curve from a to b: (the places, their steps with the weights). reach: how far a piece
    of a polynomial curve may go in each of the two ways without steps in it (_reach), or None."""
    breaks = [a, b, *more]
    kind = type(curve).__name__
    if hasattr(curve, "getKnots"):
        breaks += curve.getKnots()
    ends = np.unique(np.array([x for x in breaks if a <= x <= b], dtype=float))
    ends = ends[np.concatenate([[True], np.diff(ends) > 1e-12 * (b - a)])]
    most = max(2, -(-STEPS // (len(ends) - 1)))
    if kind.startswith("Line"):
        steps = 1
    elif reach and kind.startswith("BSpline") and curve.Degree <= EASY_DEGREE and not curve.isRational():
        # (a line where two bodies cut comes in 20 to 50 short pieces: with 16 places in each they took most
        # of the time of a part with hundreds of faces)
        corners = np.array([numbers(curve.value(t)) for t in ends.tolist()])
        steps = min(most, max(1, math.ceil((np.abs(np.diff(corners, axis=0)).max(axis=0) / reach).max())))
    elif reach and kind.startswith(("Circle", "ArcOfCircle")) and min(reach) == math.inf:
        steps = max(1, math.ceil((b - a) / (math.pi / 4.0)))
    else:
        steps = most
    if steps > 1:
        ends = np.unique(np.concatenate([np.linspace(p, q, steps + 1) for p, q in zip(ends, ends[1:])]))
    half = np.diff(ends) / 2.0
    t = ((ends[:-1] + half)[:, None] + half[:, None] * _X).ravel()
    at = np.array([numbers(curve.value(x)) for x in t.tolist()])
    rows = at.reshape(len(half), PLACES, -1)
    way = np.einsum("gk,skc->sgc", _D, rows) * _W[None, :, None]  # (the stretch's length goes out)
    return at, way.reshape(at.shape)


def _outline(face, patch):
    """The outline in the patch's own u and v: (u, v, steps in v) at places all along it."""
    found_at, found_way = [], []
    reach = _reach(face, patch)
    for wire in face.Wires:
        edges = [e for e in wire.Edges if e.Orientation in BOUNDS]
        for edge in edges + _far_sides(face, edges, patch):
            found = face.curveOnSurface(edge)
            if not found:
                return None
            curve, a, b = found
            more = ()
            if type(curve).__name__.startswith("Line"):  # (stops at every knot of the patch it passes)
                p, q = curve.value(a), curve.value(b)
                more = [a + (b - a) * (k - x) / (y - x) for x, y, knots in (
                    (p.x, q.x, patch.knots[patch.swapped][2]), (p.y, q.y, patch.knots[1 - patch.swapped][2]))
                    if abs(y - x) > 1e-9 * (knots[-1] - knots[0]) for k in knots]  # fmt: skip
            elif patch.swapped:
                more = _stops(curve, a, b, patch)
            at, way = _along(curve, a, b, (lambda p: (p.y, p.x)) if patch.swapped else (lambda p: (p.x, p.y)),
                             more, reach)  # fmt: skip
            found_at.append(at)
            found_way.append(-way if edge.Orientation == "Reversed" else way)
    if not found_at:
        return None
    at, way = np.vstack(found_at), np.vstack(found_way)
    return at[:, 0], at[:, 1], way[:, 1]


def _reach(face, patch):
    """How far along u and v a piece of the outline may go for PLACES points to be enough: in a plane any way (the
    sums are polynomials), round a cylinder or cone a sixteenth, on a patch a quarter of a stretch. None: not known
    (a patch with stretches in the way that is summed last, whose ends the outline does not stop at)."""
    kind = type(face.Surface).__name__
    if kind == "Plane":
        return (math.inf, math.inf)
    if kind in ("Cylinder", "Cone"):
        return (math.pi / 8.0, math.inf)
    if not isinstance(patch, _Patch) or patch.weights is not None or patch.moved:
        return None
    if not patch.swapped and len(patch.knots[1][2]) > 2:
        return None
    return tuple(float(np.diff(knots).min()) / 4.0 for _every, _degree, knots in patch.knots)


def _stops(curve, a, b, patch):
    """Where a curve of the outline passes a knot of the patch in the way that is summed last: a smooth curve
    between two of them has smooth sums."""
    knots = patch.knots[1][2]
    at = np.linspace(a, b, 2 * STEPS + 1)
    x = np.array([curve.value(t).x for t in at.tolist()])  # (swapped: the patch's own u is summed last)
    out = []
    for t0, t1, x0, x1 in zip(at, at[1:], x, x[1:]):
        first, last = np.searchsorted(knots, (min(x0, x1), max(x0, x1)), side="right")
        for knot in knots[first:last]:
            low, high, x_low = t0, t1, x0
            for _ in range(30):
                middle = (low + high) / 2.0
                there = curve.value(middle).x
                if (there > knot) == (x_low > knot):
                    low, x_low = middle, there
                else:
                    high = middle
            out.append((low + high) / 2.0)
    return out


def _far_sides(face, edges, patch):
    """A line where the patch closes on itself (a seam) stands once in a wire's list, though the outline runs along
    both its sides on a whole round: those lines, the other way round. Not the ones the face lies on one side of only
    (half a round that a cut left): taken for both sides its area came out 20 times too large, and the slow way
    measured the solid (11 s, and 1e-4 off). Told by the corners: as many lines must end in each as begin there."""
    seams = [e.reversed() for e in edges if e.isSeam(face)]
    if not seams:
        return seams

    def ends(edge):
        curve, a, b = face.curveOnSurface(edge)
        p, q = curve.value(a), curve.value(b)
        p, q = (p.x, p.y), (q.x, q.y)
        return (q, p) if edge.Orientation == "Reversed" else (p, q)

    size = np.array([patch.ends[1] - patch.ends[0], patch.ends[3] - patch.ends[2]]) * 1e-3 + 1e-9
    if patch.swapped:
        size = size[::-1]

    def meet(lines):
        left = [np.array(q) for _p, q in lines]
        for p, _q in lines:
            hit = next((k for k, q in enumerate(left) if (np.abs(q - p) < size).all()), None)
            if hit is None:
                return False
            del left[hit]
        return True

    try:
        near, far = [ends(e) for e in edges], [ends(e) for e in seams]
        if len(seams) <= 8:
            for without in range(len(seams) + 1):
                for some in itertools.combinations(range(len(seams)), len(seams) - without):
                    if meet(near + [far[k] for k in some]):
                        return [seams[k] for k in some]
    except TypeError:  # (a line without a place on the patch: the caller finds it too)
        pass
    return seams


def _whole(face, patch):
    """The face is its whole patch: its edges run along the patch's own ends and cover each of them once (more
    than four where smaller patches lie beside it, as on a form)."""
    if len(face.Wires) != 1:
        return False
    u0, u1, v0, v1 = patch.ends
    covered = {"u0": 0.0, "u1": 0.0, "v0": 0.0, "v1": 0.0}
    for edge in face.Edges:
        found = face.curveOnSurface(edge)
        if not found or not type(found[0]).__name__.startswith("Line"):
            return False
        curve, a, b = found
        p, q = curve.value(a), curve.value(b)
        on = [name for name, x, y, end, span in (
            ("u0", p.x, q.x, u0, u1 - u0), ("u1", p.x, q.x, u1, u1 - u0), ("v0", p.y, q.y, v0, v1 - v0),
            ("v1", p.y, q.y, v1, v1 - v0)) if abs(x - end) < 1e-9 * span and abs(y - end) < 1e-9 * span]  # fmt: skip
        if len(on) != 1:
            return False
        if edge.isSeam(face):  # (a tube, a ring: it runs along both ends)
            on = [on[0][0] + "0", on[0][0] + "1"]
        for name in on:
            covered[name] += abs(q.y - p.y) / (v1 - v0) if name[0] == "u" else abs(q.x - p.x) / (u1 - u0)
    return all(abs(part - 1.0) < 1e-8 for part in covered.values())


class _Round:
    """A cylinder, cone, ball or ring: u is the angle round its axis, and what is summed is a wave in u of at
    most WAVES turns. So a few places round the axis tell all of it, and the integral from 0 to any u is exact,
    also past a whole turn. (As a B-spline surface each place of the outline had 136 others summed up to it: two
    rings that cut into each other took 1 s.)"""

    swapped = 0
    WAVES = 5
    AROUND = 2 * WAVES + 1

    def __init__(self, face, origin):
        surface = face.Surface
        self.ends = face.ParameterRange
        kind = type(surface).__name__
        bent = kind in ("Sphere", "Toroid")  # (along v a wave too: a stop at every eighth of a round)
        stops = max(2, math.ceil((self.ends[3] - self.ends[2]) / (math.pi / 4.0)) + 1) if bent else 2
        self.knots = [(None, 0, np.array(self.ends[:2])), (None, 0, np.linspace(*self.ends[2:], stops))]
        self.turns = [2.0 * math.pi, 2.0 * math.pi if kind == "Toroid" else None]

        def at(u, v):
            return np.array(tuple(surface.value(u, v)))

        # its frame, told by its own places: the middle, and the ways at u = 0 and a quarter turn
        v0 = 0.0
        if kind == "Cone":
            v0 = (1.0 - surface.Radius) / math.sin(surface.SemiAngle)  # (where it is 1 mm in radius)
        middle = (at(0.0, v0) + at(math.pi, v0)) / 2.0
        one, two = at(0.0, v0) - middle, at(math.pi / 2.0, v0) - middle
        self.x, self.y = one / np.linalg.norm(one), two / np.linalg.norm(two)
        self.z = np.array(tuple(surface.Axis))
        self.z = self.z / np.linalg.norm(self.z)
        if kind == "Cylinder":
            self.line = lambda v: (np.full_like(v, surface.Radius), v, np.zeros_like(v), np.ones_like(v))
        elif kind == "Cone":
            s, c = math.sin(surface.SemiAngle), math.cos(surface.SemiAngle)
            self.line = lambda v: (surface.Radius + v * s, v * c, np.full_like(v, s), np.full_like(v, c))
        else:
            far, r = (surface.MajorRadius, surface.MinorRadius) if kind == "Toroid" else (0.0, surface.Radius)
            self.line = lambda v: (far + r * np.cos(v), r * np.sin(v), -r * np.sin(v), r * np.cos(v))
        # (z may point the other way in a mirrored frame: asked at a place)
        v1 = v0 + 0.3
        radius, high, _dr, _dh = (float(a[0]) for a in self.line(np.array([v1])))
        base = float(self.line(np.array([v0]))[1][0])
        if (at(0.0, v1) - middle) @ self.z * (high - base) < 0:
            self.z = -self.z
        self.middle = middle - base * self.z - origin
        told = self.middle + radius * self.x + high * self.z
        if np.abs(told - (at(0.0, v1) - origin)).max() > 1e-7 * (1.0 + np.abs(told).max()):
            raise ValueError("another frame than expected")  # no-tr
        turn = np.arange(self.AROUND) * 2.0 * math.pi / self.AROUND
        self.round = np.cos(turn)[:, None] * self.x + np.sin(turn)[:, None] * self.y
        self.across = np.cos(turn)[:, None] * self.y - np.sin(turn)[:, None] * self.x
        self.turn = turn

    def along_u(self, u, v):
        """The same as _Patch.along_u."""
        r, h, dr, dh = (a[None, :, None] for a in self.line(v))
        out, across = self.round[:, None, :], self.across[:, None, :]
        at = self.middle + r * out + h * self.z
        found = _summands(at, np.cross(r * across, dr * out + dh * self.z))  # (places round, outline, sums)
        waves = np.fft.rfft(found, axis=0) / self.AROUND
        total = waves[0].real * u[:, None]
        for k in range(1, self.WAVES + 1):
            total += 2.0 * (waves[k] * ((np.exp(1j * k * u) - 1.0) / (1j * k))[:, None]).real
        yield total


def _summands(at, n):
    """What is summed, at each place with this normal (as long as the patch is big there): volume, area, first and
    second moments, direction, and the volume along each axis."""
    x2 = at * at
    return np.concatenate([
        np.einsum("...c,...c->...", at, n)[..., None] / 3.0,
        np.sqrt(np.einsum("...c,...c->...", n, n))[..., None],
        x2 * n / 2.0, x2 * at * n / 3.0, x2 * at[..., [1, 2, 0]] * n / 2.0, n, at * n], axis=-1)  # fmt: skip


class _Patch:
    """A B-spline surface (or a plane, as one flat patch; or one moved out along its normals, the inside of
    a shelled form) as arrays; its places are counted from `origin`."""

    swapped = 0  # 1: u and v have changed places (turned)

    def turned(self):
        """The patch with u and v in each other's place when it has far fewer stretches along v, else None. What
        is summed along u is summed at every place of the outline: a wall of a long sketch spline with grooves cut
        into it had 10,000 places, each with hundreds along the spline before it (27 s for one face), and 8 this way."""
        if self.swapped or 2 * (len(self.knots[1][2]) - 1) > len(self.knots[0][2]) - 1:
            return None
        other = object.__new__(_Patch)
        other.swapped, other.moved, other.turns = 1, self.moved, self.turns[::-1]
        other.knots = self.knots[::-1]
        other.poles = np.swapaxes(self.poles, 0, 1)
        other.weights = None if self.weights is None else self.weights.T
        other.ends = (*self.ends[2:], *self.ends[:2])
        return other

    def __init__(self, face, origin):
        surface, self.weights, self.moved = face.Surface, None, 0.0
        if type(surface).__name__ == "OffsetSurface":
            self.moved, surface = float(surface.OffsetValue), surface.BasisSurface
            if type(surface).__name__ != "BSplineSurface" or surface.isURational() or surface.isVRational():
                raise ValueError("moved off another kind of surface")  # no-tr
        if type(surface).__name__ == "Plane":
            self.turns = [None, None]
            self.ends = u0, u1, v0, v1 = face.ParameterRange
            self.knots = [(np.array([a, a, b, b]), 1, np.array([a, b])) for a, b in ((u0, u1), (v0, v1))]
            self.poles = np.array([[tuple(surface.value(u, v)) for v in (v0, v1)] for u in (u0, u1)]) - origin
            return
        self.turns = [None, None]  # where the patch closes on itself: how long once round is
        u0, u1, v0, v1 = surface.bounds()
        if surface.isUClosed() or surface.isUPeriodic():
            self.turns[0] = u1 - u0
        if surface.isVClosed() or surface.isVPeriodic():
            self.turns[1] = v1 - v0
        if surface.isUPeriodic() or surface.isVPeriodic():
            surface = surface.copy()
            surface.setUNotPeriodic()
            surface.setVNotPeriodic()
        self.knots = []
        for knots, many, degree in (
            (surface.getUKnots(), surface.getUMultiplicities(), surface.UDegree),
            (surface.getVKnots(), surface.getVMultiplicities(), surface.VDegree),
        ):
            every = np.repeat(np.array(knots, dtype=float), many)
            inside = [k for k in knots if every[degree] <= k <= every[-degree - 1]]
            self.knots.append((every, int(degree), np.array(inside, dtype=float)))
        self.poles = np.array([[tuple(p) for p in row] for row in surface.getPoles()]) - origin
        if surface.isURational() or surface.isVRational():
            # (a quotient of polynomials: PLACES points are not exact for it, and a coil's wall goes
            # right round in one stretch: 2e-5 of its volume was missing)
            self.weights = np.array(surface.getWeights())
            self.poles = self.poles * self.weights[:, :, None]
        if self.weights is not None or max(surface.UDegree, surface.VDegree) > EXACT_DEGREE:
            self.settle()
        self.ends = tuple(surface.bounds())

    def settle(self):
        """The stretches of a rational patch, or of one of a high degree, cut in half until the sums over them stay the
        same. (What the kernel sweeps is of degree 10 along the path, and where a hose's section turns over, within a
        hundredth of its length, 1e-3 of the volume was missing: the hose was taken for one that is open.)

        What changes there is a place or two, however often they are halved. Where a patch folds over (moved in further
        than it is bent: the inside of a shelled form, past the outline mostly) the fold runs across every stretch, each
        halving finds more that change, and none settles: 16 GB of memory were not enough for one face (2026-12-30). Such
        a patch is left at two halvings, or as it is when it is moved: at a corner that is drawn together to a point (a
        form has them) the way to move it is 0/0, and the finer it is read there the worse are the sums."""
        whole = list(self.knots)
        far = np.abs(self.poles).max() / (1.0 if self.weights is None else np.abs(self.weights).min())
        for which in (0, 1, 0):  # (what is summed across may have been too coarse for the first)
            every, degree, breaks = self.knots[which]
            now = self._strips(which, breaks)
            allowed = SETTLED * np.abs(now[:, 1]).sum() * far**FAR
            found, ends, first = [breaks], np.stack([breaks[:-1], breaks[1:]], axis=1), 0
            for _ in range(HALVED):
                middle = ends.mean(axis=1)
                halves = np.stack([ends[:, 0], middle, middle, ends[:, 1]], axis=1).reshape(-1, 2)
                parts = self._strips(which, halves)
                moved = (np.abs(parts[::2] + parts[1::2] - now) > allowed).any(axis=1)
                many = int(moved.sum())
                if not many:
                    break
                first = first or many
                if many > max(SPREAD[0] * first, SPREAD[1]):
                    self.knots[which] = (every, degree, np.unique(np.concatenate(found[:3])))
                    self.knots = whole if self.moved else self.knots
                    return
                found.append(middle[moved])
                ends, now = halves[np.repeat(moved, 2)], parts[np.repeat(moved, 2)]
            self.knots[which] = (every, degree, np.unique(np.concatenate(found)))

    def _strips(self, which, ends):
        """The sums over each stretch along u (0) or v (1), right across the patch. ends: its breaks, or [[a, b], ...]."""
        if ends.ndim == 1:
            ends = np.stack([ends[:-1], ends[1:]], axis=1)
        across, by = self._spread(1 - which)
        some = max(1, GRID // (PLACES * len(across)))
        return np.concatenate([self._some(which, ends[k : k + some], across, by) for k in range(0, len(ends), some)])

    def _some(self, which, ends, across, by):
        half = np.diff(ends, axis=1) / 2.0
        at, weight = (ends[:, :1] + half + half * _X).ravel(), (half * _W).ravel()
        found = self._grid(at, across) if which == 0 else np.swapaxes(self._grid(across, at), 0, 1)
        return np.einsum("xyk,x,y->xk", found, weight, by).reshape(len(ends), PLACES, SUMS).sum(axis=1)

    def _sums(self, at, along_u, along_v, *more, w=None):
        """What is summed, at each place: volume, area, first and second moments, direction. `more`: how
        the slopes change (along u and u, u and v, v and v), for a surface that is moved."""
        if w is not None:
            w, wu, wv = (x[..., None] for x in w)
            at = at / w
            along_u, along_v = (along_u - at * wu) / w, (along_v - at * wv) / w
        n = np.cross(along_u, along_v)
        if more:
            uu, uv, vv = more
            long = np.linalg.norm(n, axis=-1, keepdims=True)
            up = n / long
            at = at + self.moved * up
            turns = []
            for a, b in ((uu, uv), (uv, vv)):
                turn = np.cross(a, along_v) + np.cross(along_u, b)
                turn = (turn - up * np.einsum("...c,...c->...", turn, up)[..., None]) / long
                turns.append(self.moved * turn)
            along_u, along_v = along_u + turns[0], along_v + turns[1]
            n = np.cross(along_u, along_v)
        return _summands(at, n)

    def _spread(self, which):
        """Gauss points in every stretch of one direction."""
        breaks = self.knots[which][2]
        half = np.diff(breaks) / 2.0
        return ((breaks[:-1] + half)[:, None] + half[:, None] * _X).ravel(), (half[:, None] * _W).ravel()

    def _grid(self, u, v):
        """What is summed at every u with every v."""
        first_u, bu = near_basis(*self.knots[0][:2], u)
        first_v, bv = near_basis(*self.knots[1][:2], v)
        rows = first_u[:, None] + np.arange(bu[0].shape[1])
        columns = first_v[:, None] + np.arange(bv[0].shape[1])

        def on(poles, ways):
            few = poles[:, columns]
            along = [np.einsum("yj,iyj...->iy...", b, few) for b in bv]
            return [np.einsum("xi,xiy...->xy...", bu[i], along[j][rows]) for i, j in ways]

        return self._sums(*on(self.poles, self._ways()), w=self._weights(on))

    def _ways(self):
        """How often to derive along u and v: the place and the slopes, and for a moved surface how they
        change."""
        return WAYS if self.moved else WAYS[:3]

    def _weights(self, on):
        return None if self.weights is None else on(self.weights, WAYS[:3])

    def all(self):
        (u, wu), (v, wv) = self._spread(0), self._spread(1)
        return np.einsum("x,y,xyk->k", wu, wv, self._grid(u, v))

    def along_u(self, u, v):
        """For each place (u, v) the sums from the patch's beginning to u at that v: a few places at a time."""
        breaks, others = self.knots[0][2], self.knots[1][2]
        rounds = np.zeros(len(u))
        if self.turns[0]:  # (an outline across the line where the patch closes goes on past its end)
            rounds = np.floor((u - breaks[0]) / self.turns[0])
            u = u - rounds * self.turns[0]
        if self.turns[1]:
            v = v - np.floor((v - others[0]) / self.turns[1]) * self.turns[1]
        u = np.clip(u, breaks[0], breaks[-1])
        v = np.clip(v, others[0], others[-1])
        k = np.clip(np.searchsorted(breaks, u, side="right") - 1, 0, len(breaks) - 2)
        before = None
        if len(breaks) > 2 or rounds.any():  # (the stretches before the one a place is in)
            before = self._before(k, v, rounds)
            yield before[:0]  # (that was the first piece of the work)
        for some in range(0, len(v), CHUNK):
            part = slice(some, some + CHUNK)
            found = self._last_stretch(u[part], v[part], k[part])
            yield found if before is None else found + before[part]

    def _last_stretch(self, u, v, k):
        """The sums from the knot before each place to it."""
        breaks = self.knots[0][2]
        half = (u - breaks[k]) / 2.0
        near = (breaks[k] + half)[:, None] + half[:, None] * _X
        first_u, bu = near_basis(*self.knots[0][:2], near.ravel())
        first_v, bv = near_basis(*self.knots[1][:2], v)
        bu = [b.reshape(len(v), PLACES, -1) for b in bu]
        first_u = first_u.reshape(len(v), PLACES)[:, 0]  # (the places of one row lie in one stretch)
        rows = first_u[:, None, None] + np.arange(bu[0].shape[2])[None, :, None]
        columns = first_v[:, None, None] + np.arange(bv[0].shape[1])[None, None, :]

        def on(poles, ways):
            few = poles[rows, columns]  # (the control points each place feels)
            along = [np.einsum("pj,pij...->pi...", b, few) for b in bv]
            return [np.einsum("pgi,pi...->pg...", bu[i], along[j]) for i, j in ways]

        rest = self._sums(*on(self.poles, self._ways()), w=self._weights(on))
        rest = np.einsum("pgk,g,p->pk", rest, _W, half)
        return rest

    def _before(self, k, v, rounds):
        """For each place the sums over the k whole stretches before its own at its v, and over the whole
        patch for each time round it."""
        found = self._before_smooth(k, v, rounds)
        if found is not None:
            return found
        every = np.concatenate([np.zeros((1, len(v), SUMS)), np.cumsum(self._stretches(v), axis=0)])
        return every[k, np.arange(len(v))] + rounds[:, None] * every[-1]

    def _stretches(self, v):
        """The sums over each whole stretch along u, at each v."""
        at, weight = self._spread(0)
        found = self._grid(at, v) * weight[:, None, None]
        return found.reshape(-1, PLACES, len(v), found.shape[-1]).sum(axis=1)

    def _before_smooth(self, k, v, rounds):
        """_before from few places: between two knots along v the sums over a whole stretch are smooth (all but
        the area are polynomials), so their values at SMOOTH places tell them at every other. An outline of
        11,000 places had each of them summed along the whole patch (4 s for one face of 28, and the window
        stood still when such a body was selected, 2026-12-28). None: too few places to be worth it, or the last
        terms of the row are not next to nothing."""
        others = self.knots[1][2]
        spans = np.clip(np.searchsorted(others, v, side="right") - 1, 0, len(others) - 2)
        met, span = np.unique(spans, return_inverse=True)
        many = max(SMOOTH, 5 * self.knots[1][1] + 3)
        if 2 * many * len(met) > len(v):
            return None
        turn = math.pi * (np.arange(many) + 0.5) / many
        low, wide = others[met], others[met + 1] - others[met]
        at = low[:, None] + wide[:, None] * (np.cos(turn) + 1.0) / 2.0
        found = self._stretches(at.ravel())
        found = found.reshape(len(found), len(met), many, SUMS)
        table = np.cos(np.arange(many)[:, None] * turn) * 2.0 / many  # (Chebyshev's row through these places)
        table[0] /= 2.0
        row = np.einsum("nj,ksjc->ksnc", table, found)
        most = np.abs(row).max(axis=(0, 1, 2))
        # (a sum that is nothing but rounding has no small last terms: measured by what it could be)
        far = np.abs(self.poles).max() / (1.0 if self.weights is None else np.abs(self.weights).min())
        most = np.maximum(most, 1e-6 * most[1] * far**FAR)
        if (np.abs(row[:, :, -2:]).max(axis=(0, 1, 2)) > TAIL * most).any():
            return None
        every = np.concatenate([np.zeros((1, *row.shape[1:])), np.cumsum(row, axis=0)])
        x = np.arccos(np.clip(2.0 * (v - low[span]) / wide[span] - 1.0, -1.0, 1.0))
        there = np.cos(x[:, None] * np.arange(many))
        out = np.einsum("pn,pnc->pc", there, every[k, span])
        if rounds.any():
            out += rounds[:, None] * np.einsum("pn,pnc->pc", there, every[-1, span])
        return out


def _spans(knots, degree, x):
    span = np.clip(np.searchsorted(knots, x, side="right") - 1, degree, len(knots) - degree - 2)
    return np.where(x >= knots[-1], len(knots) - degree - 2, span)


def near_basis(knots, degree, x):
    """basis(), only the degree + 1 functions that are not 0 at each place: (the number of the first one, the
    three arrays). On a long spline that is a tenth of them."""
    span = _spans(knots, degree, x)
    levels = [np.ones((len(x), 1))]
    for d in range(1, degree + 1):
        lower, out = levels[-1], np.zeros((len(x), d + 1))
        for k in range(d):  # (function span - d + 1 + k of the degree below goes into two)
            low, high = knots[span - d + 1 + k], knots[span + 1 + k]
            share = lower[:, k] / (high - low)
            out[:, k] += (high - x) * share
            out[:, k + 1] += (x - low) * share
        levels.append(out)

    def slopes(lower, d):  # of the d + 1 functions of degree d, from the d of the degree below
        out = np.zeros((len(x), d + 1))
        for k in range(d):
            share = d * lower[:, k] / (knots[span + 1 + k] - knots[span - d + 1 + k])
            out[:, k] -= share
            out[:, k + 1] += share
        return out

    first = slopes(levels[-2], degree)
    second = slopes(slopes(levels[-3], degree - 1), degree) if degree > 1 else np.zeros_like(first)
    return span - degree, (levels[-1], first, second)
