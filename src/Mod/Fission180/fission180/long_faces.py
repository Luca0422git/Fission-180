# SPDX-License-Identifier: LGPL-2.1-or-later
"""The same solid with its long free-form faces in pieces, for FreeCAD's drawings (no Qt, no document).

A bent rod, a hose or a cable from another program's STEP file has two faces a hundred times as long as they are wide,
each made of dozens of stretches. FreeCAD's search for hidden lines tries every line against the whole of a face, and
such a face lies in front of and behind itself everywhere: two rods took nine tenths of the time of a drawing with a
hundred bodies. Cut into pieces, a line is held against the ones it meets only.

* A long face is cut across, along its own lines, where two of its stretches meet. The new joints say of themselves that
  both sides go on smoothly, so a drawing does not show them.
* Stretches that meet with nothing said about how smoothly (each a spline of its own, as those files have them) are
  joined as smoothly as they do meet, to a millionth of a millimetre: FreeCAD searches each bend that may be a corner.

What is not exactly as expected leaves that cut, or the whole part, as it is. The text of a shape and what can be done
with it: thread_turns.py, which does the same for modeled threads."""

import math

from . import thread_turns as turns

SPANS = 6  # stretches along a face: from so many on it may be long
SLIM = 10  # ... this many times as long as wide
WINDS = 2 * math.pi  # ... and turning this much on its way (a hose that lies nearly straight is quick as it is)
SAME = 1e-6  # mm: what joining two stretches may change at the most
LEAST = 3  # repeats of a knot: smoother is no quicker
NEAR = 5e-6  # mm: two corners this near are one place along the face
EVEN = 0.01  # how far a spring may be from an even one, as a part of its size


def is_long(shape):
    return any(_middle(face) for face in shape.Faces)


def _middle(face):
    """The line along the middle of a long face as points at even steps; [] for any other face."""
    surface = face.Surface
    if type(surface).__name__ != "BSplineSurface" or max(surface.NbUKnots, surface.NbVKnots) <= SPANS:
        return []
    ends = face.ParameterRange
    for way, knots in enumerate((surface.getUKnots(), surface.getVKnots())):
        low, high = ends[2 * way : 2 * way + 2]
        inner = sum(low < knot < high for knot in knots)
        if inner >= SPANS - 1:
            along = _line(surface, way, ends, 6 * (inner + 1))
            if _length(along) > SLIM * _length(_line(surface, 1 - way, ends, 12)):
                steps = [(q - p).normalize() for p, q in zip(along, along[1:]) if (q - p).Length > 1e-9]
                if sum(p.getAngle(q) for p, q in zip(steps, steps[1:])) > WINDS:
                    return along
    return []


def _line(surface, way, ends, count):
    """Points of the surface's line through the middle of its face, along u (way 0) or v (1)."""
    first, last = ends[2 * way : 2 * way + 2]
    middle = sum(ends[2 - 2 * way : 4 - 2 * way]) / 2
    along = [first + (last - first) * k / count for k in range(count + 1)]
    return [surface.value(*((t, middle) if way == 0 else (middle, t))) for t in along]


def _length(points):
    return sum((q - p).Length for p, q in zip(points, points[1:]))


def coils(shape):
    """The axes of the shape's springs that are one long tube. (Seen along its axis such a spring is quicker drawn as it is:
    its turns lie on each other there, and each piece's lines would be held against those of all the others.)"""
    found = []
    for face in shape.Faces:
        points = _middle(face)
        if points and (face.Surface.isUClosed() or face.Surface.isVClosed()):
            axis = _axis(points)
            if axis is not None:
                found.append(axis)
    return found


def _axis(points):
    """The axis of a line that winds round it evenly in more than one turn, or None."""
    steps = [(q - p).normalize() for p, q in zip(points, points[1:])]
    apart = [step - steps[0] for step in steps]
    widest = max(apart, key=lambda way: way.Length)
    axis = max((widest.cross(way) for way in apart), key=lambda way: way.Length)
    if axis.Length < 0.1:
        return None
    axis.normalize()
    climb = steps[0].dot(axis)
    if abs(climb) < 1e-3 or any(abs(step.dot(axis) - climb) > EVEN for step in steps):
        return None
    flat = [p - axis * p.dot(axis) for p in points]
    ways = [(step - axis * climb).normalize() for step in steps]
    if sum(p.getAngle(q) for p, q in zip(ways, ways[1:])) < 2 * math.pi:
        return None
    a, b, c = flat[0], flat[len(flat) // 3], flat[2 * len(flat) // 3]
    ab, ac = b - a, c - a
    square = ab.cross(ac)
    if square.Length < 1e-9:
        return None
    centre = a + (square.cross(ab) * ac.dot(ac) + ac.cross(square) * ab.dot(ab)) / (2 * square.dot(square))
    wide = (a - centre).Length
    return axis if all(abs((p - centre).Length - wide) <= EVEN * wide for p in flat) else None


class _Surface:
    """A free-form surface's line of the text, taken apart."""

    def __init__(self, one):
        if one[0] != "9":
            raise turns._Leave("no spline surface")  # no-tr
        self.each = 4 if "1" in one[1:3] else 3
        self.degrees = int(one[5]), int(one[6])
        nu, nv, ku, kv = (int(x) for x in one[7:11])
        numbers = [float(x) for x in one[11 : 11 + nu * nv * self.each]]
        rest = one[11 + nu * nv * self.each :]
        self.knots = rest[: 2 * ku], rest[2 * ku : 2 * (ku + kv)]  # (each with how often)
        poles = [tuple(numbers[i : i + self.each]) for i in range(0, len(numbers), self.each)]
        if self.each == 4:
            poles = [tuple(c * p[3] for c in p[:3]) + (p[3],) for p in poles]
        self.rows = [poles[i : i + nv] for i in range(0, len(poles), nv)]  # (one for each u)
        for way in (0, 1):
            if one[3 + way] == "1":  # (a tube: its last row is its first)
                self._opened(way)

    def _opened(self, way):
        knots, times = self.knots[way], str(self.degrees[way])
        if knots[1] != times or knots[-1] != times:
            raise turns._Leave("a tube without a seam")  # no-tr
        knots[1] = knots[-1] = str(self.degrees[way] + 1)
        self.rows = [row + row[:1] for row in self.rows] if way else self.rows + self.rows[:1]

    def line(self, way, at):
        """The surface's own curve where u (way 0) or v (way 1) is `at`, as a line of the text."""
        rows = self.rows if way else list(zip(*self.rows))
        knots = turns._repeated(self.knots[way])
        poles = [turns._spline(self.degrees[way], knots, row, at) for row in rows]
        if self.each == 4:
            poles = [tuple(c / p[3] for c in p[:3]) + (p[3],) for p in poles]
        other = self.knots[1 - way]
        return (
            ["7", "1" if self.each == 4 else "0", "0", str(self.degrees[1 - way]), str(len(poles)), str(len(other) // 2)]
            + [turns._number(c) for pole in poles for c in pole] + list(other)
        )  # fmt: skip

    def point(self, u, v):
        return on_spline(self.line(1, v), u)


def on_spline(one, t):
    """The point of a spline of the text, rational or not, at t."""
    rational, degree, count = one[1] == "1", int(one[3]), int(one[4])
    each = 4 if rational else 3
    numbers = [float(x) for x in one[6 : 6 + each * count]]
    poles = [tuple(numbers[i : i + each]) for i in range(0, len(numbers), each)]
    if rational:
        poles = [tuple(c * p[3] for c in p[:3]) + (p[3],) for p in poles]
    found = turns._spline(degree, turns._repeated(one[6 + each * count :]), poles, t)
    return tuple(c / found[3] for c in found[:3]) if rational else found


# -- stretches joined ----------------------------------------------------------------------------
def _joined(one):
    """A spline curve or surface of the text whose stretches are joined as smoothly as they meet (a knot that is there as
    often as the degree says nothing about that)."""
    import FreeCAD as App
    import Part

    surface = one[0] == "9"
    if one[0] not in ("7", "9"):
        return one
    round_ = [x == "1" for x in (one[3:5] if surface else one[2:3])]
    rational = "1" in (one[1:3] if surface else one[1:2])
    each = 4 if rational else 3
    if surface:
        degrees, (nu, nv, ku), at = (int(one[5]), int(one[6])), (int(x) for x in one[7:10]), 11
        count = nu * nv
        knots = [one[at + count * each :][: 2 * ku], one[at + count * each + 2 * ku :]]
    else:
        degrees, count, at = (int(one[3]),), int(one[4]), 6
        knots = [one[6 + count * each :]]
    if not any(len(k) > 6 and max(int(x) for x in k[3:-2:2]) >= d for d, k in zip(degrees, knots)):
        return one
    numbers = [float(x) for x in one[at : at + count * each]]
    poles = [App.Vector(*numbers[i : i + 3]) for i in range(0, len(numbers), each)]
    weights = numbers[3::4] if rational else [1.0] * count
    places, repeats = [[float(x) for x in k[::2]] for k in knots], [[int(x) for x in k[1::2]] for k in knots]
    if surface:
        rows = lambda items: [items[i : i + nv] for i in range(0, count, nv)]  # noqa: E731
        spline = Part.BSplineSurface()
        spline.buildFromPolesMultsKnots(rows(poles), *repeats, *places, *round_, *degrees, rows(weights))
        less = (spline.removeUKnot, spline.removeVKnot)
    else:
        spline = Part.BSplineCurve()
        spline.buildFromPolesMultsKnots(poles, *repeats, *places, *round_, *degrees, weights)
        less = (spline.removeKnot,)
    done = 0
    for degree, times, remove in zip(degrees, repeats, less):
        for number in range(len(times) - 1, 1, -1):
            if times[number - 1] < degree:
                continue
            for fewer in range(degree - 1, LEAST - 1, -1):
                if not remove(number, fewer, SAME):
                    break
                done += 1
    if not done:
        return one
    if surface:
        poles, weights = ([x for row in table for x in row] for table in (spline.getPoles(), spline.getWeights()))
        ends = [(spline.getUKnots(), spline.getUMultiplicities()), (spline.getVKnots(), spline.getVMultiplicities())]
        head = one[:7] + [str(x) for x in (spline.NbUPoles, spline.NbVPoles, spline.NbUKnots, spline.NbVKnots)]
    else:
        poles, weights = spline.getPoles(), spline.getWeights()
        ends = [(spline.getKnots(), spline.getMultiplicities())]
        head = one[:4] + [str(len(poles)), str(spline.NbKnots)]
    out = list(head)
    for pole, weight in zip(poles, weights):
        out += [turns._number(c) for c in ((*pole, weight) if rational else tuple(pole))]
    for places, repeats in ends:
        for knot, times in zip(places, repeats):
            out += [turns._number(knot), str(times)]
    return out


# -- a face cut across ---------------------------------------------------------------------------
def _cuts_of(surface, ring, way):
    """Where to cut: each place in which two stretches meet, between the ends of the border."""
    along = [one[4][way] for one in ring]
    low, high = min(along), max(along)
    knots = [float(k) for k in surface.knots[way][::2]]
    inner = [k for k in knots if low + 1e-9 < k < high - 1e-9]
    return inner if len(inner) >= SPANS - 1 else []


def _side(way, one, at, speed):
    """How a piece of the border meets the line `at`: ("corner", (u, v)) where it begins near it, ("across", None) where
    it crosses it, None."""
    a, b = one[4], one[5]
    if abs(a[way] - at) * speed < NEAR:
        return "corner"
    if abs(b[way] - at) * speed >= NEAR and (a[way] - at) * (b[way] - at) < 0:
        return "across"
    return None


def _speed(surface, way, ring):
    """Millimetres for each 1 of u or v on the way along the face (roughly)."""
    u, v = (sum(one[4][k] for one in ring) / len(ring) for k in (0, 1))
    step = 1e-4 * (float(surface.knots[way][-2]) - float(surface.knots[way][0]))
    there = [u, v]
    there[way] += step if there[way] + step < float(surface.knots[way][-2]) else -step
    return max(1e-9, math.dist(surface.point(u, v), surface.point(*there)) / step)


def _corners(whole, face, number, place, surface, way, at, speed):
    """Both sides of the face have a corner at `at` now, edges being cut in two for it where there was none. False: the
    border does not cross there just twice."""
    ring = turns._border(whole, face, number, place)
    met = [(one, how) for one, how in ((one, _side(way, one, at, speed)) for one in ring) if how]
    if len(met) != 2:
        return False
    done = []
    for one, how in met:
        if how == "corner":
            continue
        sign, edge, _where, row, _a, _b = one
        if edge in done:  # (a tube closed on itself: its one seam is both sides)
            continue
        done.append(edge)
        words = turns._on_a_face(edge.own.split("\n")[row], sign)
        curve, first, last = whole.curves2d[int(words[1]) - 1], float(words[4]), float(words[5])
        rising = turns._on_curve2d(curve, last)[way] > turns._on_curve2d(curve, first)[way]
        for _ in range(70):
            middle = (first + last) / 2
            if (turns._on_curve2d(curve, middle)[way] < at) == rising:
                first = middle
            else:
                last = middle
        there = turns._on_curve2d(curve, middle)
        turns._split(whole, edge, middle, (surface.point(*there), int(words[3])))
    return True


def _cut(whole, face, number, place, surface, way, cuts):
    """The face as pieces between these cuts: (the new items, the faces among them)."""
    ring = turns._border(whole, face, number, place)
    pairs, speed = [], _speed(surface, way, ring)
    for at in cuts:
        ends = [n for n, one in enumerate(ring) if _side(way, one, at, speed) == "corner"]
        if len(ends) != 2:
            continue
        ends.sort(key=lambda n: ring[n][4][1 - way])
        pairs.append((at, *ends))

    def joint(at, low, high):
        a, b = ring[low][4], ring[high][4]
        if b[1 - way] - a[1 - way] < 1e-9:
            raise turns._Leave("a joint without length")  # no-tr
        return surface.line(way, at), place, a[1 - way], b[1 - way]

    if not pairs:
        raise turns._Leave("nowhere to cut")  # no-tr
    for one in ring:  # (joined, face and edge are as far apart as SAME allows)
        for item in (one[1], *(part for _s, part, _p in one[1].parts)):
            if float(item.own.split(None, 1)[0]) < turns.LOOSE:
                turns._loosen(item)
    return turns.apart(whole, face, number, place, ring, pairs, joint, way)


def rewritten(text):
    """(the text of the same solid with its long faces in pieces, how many faces that were)."""
    whole = turns._Text(text)
    whole.curves = [_joined(one) for one in whole.curves]
    whole.surfaces = [_joined(one) for one in whole.surfaces]
    plan = []
    for face in [item for item in whole.items if item.kind == "Fa"]:
        words = face.own.split()
        number, place = int(words[2]), int(words[3])
        try:
            surface = _Surface(whole.surfaces[number - 1])
            ring = turns._border(whole, face, number, place)
            ways = [(cuts, way) for way in (0, 1) for cuts in [_cuts_of(surface, ring, way)] if cuts]
            if not ways:
                continue
            cuts, way = max(ways, key=lambda one: len(one[0]))
            speed = _speed(surface, way, ring)
            made = [at for at in cuts if _corners(whole, face, number, place, surface, way, at, speed)]
            if made:
                plan.append((face, number, place, surface, way, made))
        except (turns._Leave, ValueError, IndexError, StopIteration):
            continue
    count = 0
    for face, *how in plan:
        before = len(whole.curves2d), len(whole.curves)
        try:
            made, faces = _cut(whole, face, *how)
        except (turns._Leave, ValueError, IndexError, StopIteration):
            del whole.curves2d[before[0] :], whole.curves[before[1] :]
            continue
        whole.replace(face, made, faces)
        count += 1
    return (whole.text(), count) if count else (text, 0)


def light(shape):
    """`shape` with its long faces in pieces; `shape` itself when it has none, or when the outcome is not the very same
    solid."""
    if not is_long(shape):
        return shape
    return turns.checked(shape, rewritten, lambda made: _alike(made, shape), "a long face's pieces")  # no-tr


def _alike(made, shape):
    """The pieces are as much of their surfaces as the long faces were. (Not in mm: FreeCAD measures such a face badly, the
    volume of a hose by half.)"""
    before, now = (sum((b - a) * (d - c) for a, b, c, d in _ranges(one)) for one in (shape, made))
    return abs(now - before) <= 1e-6 * before


def _ranges(shape):
    return [f.ParameterRange for f in shape.Faces if type(f.Surface).__name__ == "BSplineSurface"]
