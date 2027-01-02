# SPDX-License-Identifier: LGPL-2.1-or-later
"""The same solid with its modeled threads in a form FreeCAD's drawings are quick with (no Qt, no document).

A modeled thread has one long face for each flank, for its crest and for its root, through all its turns. That is right
for picking, and dear for a drawing: FreeCAD's search for hidden lines compares every line with every face, and a face of
twenty turns lies in front of and behind everything, itself too. A crest or root that is a fitted free-form surface is an
outline everywhere, seen along its axis. Here

- each long face is cut into one face a turn (a crest or root: two), between corners of its edges;
- a crest or root is put on the true cylinder it was fitted to, a cylinder for each half turn (for one that goes all the
  way round FreeCAD's cuts go wrong: the section of a bolt came out whole);
- the new joints say of themselves that both sides go on smoothly, so a drawing does not show them.

No form is calculated anew: edges, corners and flanks are the part's own, taken over number by number from OpenCASCADE's
text of the shape. What is not exactly as expected leaves that face, or the whole part, as it is.
"""

import math
import re

# no-tr: begin (an OpenCASCADE text, and reasons only the log hears)
SAME = 1e-7  # in turns, of a corner's place along the thread
FIT = 5e-6  # mm: a crest or root this near a cylinder all along is one
LOOSE = 5e-5  # mm
LONG = 2.5  # turns: shorter faces are left
_RECORD = re.compile(r"(?m)^(?=(?:Ve|Ed|Wi|Fa|Sh|So|CS|Co)[ \t]*$)")


class _Leave(Exception):
    """This face is not as expected: it stays as it is."""


def _number(value):
    return repr(float(value))


# -- the text ------------------------------------------------------------------------------------
class _Item:
    """One corner, edge, wire, face...: kind, its own lines, its flags, [(sign, item, location)]."""

    __slots__ = ("kind", "own", "flags", "parts")

    def __init__(self, kind, own, flags, parts):
        self.kind, self.own, self.flags, self.parts = kind, own, flags, parts


def _count(tokens, at, need):
    return tokens[at : at + need], at + need


def _curve(tokens, at, wide):
    """Where the curve that starts at `at` ends; wide: 2 on a surface, 3 in the room."""
    kind = tokens[at]
    simple = {"1": 5, "2": 8, "3": 9, "4": 8, "5": 9} if wide == 2 else {"1": 7, "2": 14, "3": 15, "4": 14, "5": 15}
    if kind in simple:
        return at + simple[kind]
    if kind == "6":
        return at + 3 + (int(tokens[at + 2]) + 1) * (wide + (tokens[at + 1] == "1"))
    if kind == "7":
        return at + 6 + int(tokens[at + 4]) * (wide + (tokens[at + 1] == "1")) + 2 * int(tokens[at + 5])
    if kind == "8":  # (a stretch of another)
        return _curve(tokens, at + 3, wide)
    if kind == "9":  # (beside another)
        return _curve(tokens, at + (2 if wide == 2 else 5), wide)
    raise ValueError("a curve of kind %s" % kind)


def _curve2d(tokens, at):
    end = _curve(tokens, at, 2)
    return tokens[at:end], end


def _surface_end(tokens, at):
    kind = tokens[at]
    simple = {"1": 13, "2": 14, "3": 15, "4": 14, "5": 15}
    if kind in simple:
        return at + simple[kind]
    if kind == "6":  # (a curve pulled along)
        return _curve(tokens, at + 4, 3)
    if kind == "7":  # (a curve turned round)
        return _curve(tokens, at + 7, 3)
    if kind in ("8", "9"):
        each = 4 if "1" in tokens[at + 1 : at + 3] else 3
        if kind == "8":
            return at + 5 + (int(tokens[at + 3]) + 1) * (int(tokens[at + 4]) + 1) * each
        nu, nv, ku, kv = (int(x) for x in tokens[at + 7 : at + 11])
        return at + 11 + nu * nv * each + 2 * ku + 2 * kv
    if kind == "10":  # (a piece of another)
        return _surface_end(tokens, at + 5)
    if kind == "11":  # (beside another)
        return _surface_end(tokens, at + 2)
    raise ValueError("a surface of kind %s" % kind)


def _surface(tokens, at):
    end = _surface_end(tokens, at)
    return tokens[at:end], end


def _records(text, reader):
    tokens, at, out = text.split(), 0, []
    while at < len(tokens):
        one, at = reader(tokens, at)
        out.append(one)
    return out


class _Text:
    """OpenCASCADE's text of a shape, taken apart."""

    def __init__(self, text):
        marks = ["Locations", "Curve2ds", "Curves", "Polygon3D", "PolygonOnTriangulations", "Surfaces",
                 "Triangulations", "TShapes"]  # fmt: skip
        found = [re.search(r"(?m)^%s (\d+)[ \t]*$" % name, text) for name in marks]
        if any(f is None for f in found):
            raise ValueError("not the text of a shape")
        cut = {n: text[f.end() : (found[i + 1].start() if i + 1 < len(found) else len(text))]
               for i, (n, f) in enumerate(zip(marks, found))}  # fmt: skip
        if any(int(f.group(1)) for n, f in zip(marks, found) if n in ("Polygon3D", "PolygonOnTriangulations", "Triangulations")):
            raise ValueError("a shape with its mesh")
        self.head = text[: found[0].start()]
        self.places = self._places(cut["Locations"], int(found[0].group(1)))
        self.curves2d = _records(cut["Curve2ds"], _curve2d)
        self.curves = _records(cut["Curves"], lambda tokens, at: (tokens[at : _curve(tokens, at, 3)], _curve(tokens, at, 3)))
        self.surfaces = _records(cut["Surfaces"], _surface)
        if len(self.curves) != int(found[2].group(1)) or len(self.curves2d) != int(found[1].group(1)) or len(self.surfaces) != int(found[5].group(1)):
            raise ValueError("curves or surfaces that do not add up")
        self._shapes(cut["TShapes"], int(found[7].group(1)))
        self._flat = {}

    def _places(self, text, count):
        """The table's own lines, and each place as [(number of a simple place, power)]."""
        tokens, at = text.split(), 0
        self.place_lines, chains = [], [()]
        while at < len(tokens):
            if tokens[at] == "1":
                one, at = _count(tokens, at, 13)
                chains.append(((len(chains), 1),))
            else:
                end, chain = at + 1, ()
                while tokens[end] != "0":
                    chain = _times(_power(chains[int(tokens[end])], int(tokens[end + 1])), chain)  # (the last one comes first)
                    end += 2
                one, at = tokens[at : end + 1], end + 1
                chains.append(chain)
            self.place_lines.append(" ".join(one))
        if len(chains) != count + 1:
            raise ValueError("places that do not add up")
        return chains

    def place(self, *chain):
        """The number of the place that is the product of these, made when there is none."""
        whole = ()
        for one in chain:
            whole = _times(whole, one)
        for number, known in enumerate(self.places):
            if known == whole:
                return number
        self.places.append(whole)
        self.place_lines.append("2 %s 0" % " ".join("%d %d" % x for x in reversed(whole)))
        return len(self.places) - 1

    def _shapes(self, text, count):
        blocks = _RECORD.split(text)[1:]
        if len(blocks) != count:
            raise ValueError("shapes that do not add up")
        self.items, last = [], None
        for block in blocks:
            lines = block.split("\n")
            kind = lines[0].strip()
            at = next(i for i, line in enumerate(lines) if re.fullmatch(r"[01]{7}", line.strip()))
            parts, rest = [], " ".join(lines[at + 1 :])
            star = rest.index("*")
            tokens = rest[:star].split()
            for ref, place in zip(tokens[::2], tokens[1::2]):
                index = int(ref[1:])  # (counted from the end)
                parts.append((ref[0], self.items[count - index], int(place)))
            self.items.append(_Item(kind, "\n".join(lines[1:at]), lines[at].strip(), parts))
            last = rest[star + 1 :].split()
        self.root = (last[0][0], self.items[count - int(last[0][1:])], int(last[1]))

    def flat(self, curve, t):
        """Where that curve on a surface is at t, worked out once (a border is gone round again after each cut)."""
        one = self.curves2d[curve - 1]
        key = id(one), t
        if key not in self._flat:
            self._flat[key] = one, _on_curve2d(one, t)  # (the curve too: its id is not another's as long as it is here)
        return self._flat[key][1]

    def replace(self, face, made, faces):
        """These faces stand for `face`, wherever it is used; made: all their items."""
        at = self.items.index(face)
        self.items[at : at + 1] = made
        for item in self.items:
            if any(part is face for _s, part, _p in item.parts):
                item.parts = [(s, one, p) for s, part, p in item.parts for one in (faces if part is face else [part])]

    def text(self):
        number = {id(item): len(self.items) - i for i, item in enumerate(self.items)}
        out = [self.head, "Locations %d\n" % len(self.place_lines)]
        out += [line + "\n" for line in self.place_lines]
        out.append("Curve2ds %d\n" % len(self.curves2d))
        out += [" ".join(one) + "\n" for one in self.curves2d]
        out.append("Curves %d\n" % len(self.curves))
        out += [" ".join(one) + "\n" for one in self.curves]
        out.append("Polygon3D 0\nPolygonOnTriangulations 0\nSurfaces %d\n" % len(self.surfaces))
        out += [" ".join(one) + "\n" for one in self.surfaces]
        out.append("Triangulations 0\n\nTShapes %d\n" % len(self.items))
        for item in self.items:
            out.append("%s\n%s\n%s\n" % (item.kind, item.own, item.flags))
            out.append("".join("%s%d %d " % (s, number[id(i)], p) for s, i, p in item.parts) + "*\n")
        out.append("\n%s%d %d \n" % (self.root[0], number[id(self.root[1])], self.root[2]))
        return "".join(out)


def _power(chain, power):
    if power == 0:
        return ()
    one = chain if power > 0 else tuple((n, -p) for n, p in reversed(chain))
    out = ()
    for _ in range(abs(power)):
        out = _times(out, one)
    return out


def _times(a, b):
    out = list(a)
    for number, power in b:
        if out and out[-1][0] == number:
            power += out.pop()[1]
            if power:
                out.append((number, power))
        else:
            out.append((number, power))
    return tuple(out)


# -- splines -------------------------------------------------------------------------------------
def _spline(degree, knots, poles, t):
    """The point of a (not rational) spline at t; knots with their repeats."""
    k = degree
    while k < len(poles) - 1 and knots[k + 1] <= t:
        k += 1
    d = [poles[j + k - degree] for j in range(degree + 1)]
    for r in range(1, degree + 1):
        for j in range(degree, r - 1, -1):
            low, high = knots[j + k - degree], knots[j + 1 + k - r]
            a = (t - low) / (high - low) if high > low else 0.0
            d[j] = tuple((1.0 - a) * x + a * y for x, y in zip(d[j - 1], d[j]))
    return d[degree]


def _repeated(tokens):
    out = []
    for knot, times in zip(tokens[::2], tokens[1::2]):
        out += [float(knot)] * int(times)
    return out


def _on_curve2d(one, t):
    if one[0] == "1":
        px, py, dx, dy = (float(x) for x in one[1:5])
        return px + t * dx, py + t * dy
    if one[0] == "8":  # (a stretch of another)
        return _on_curve2d(one[3:], t)
    if one[0] == "7" and one[1] == "0" and one[2] == "0":
        degree, n = int(one[3]), int(one[4])
        numbers = [float(x) for x in one[6 : 6 + 2 * n]]
        return _spline(degree, _repeated(one[6 + 2 * n :]), list(zip(numbers[::2], numbers[1::2])), t)
    raise _Leave("a border of another kind")


class _Strip:
    """A thread's surface: straight from one helix to another, once round for each 1 of its v."""

    def __init__(self, one):
        if one[0] != "9" or one[1:6] != ["0", "0", "0", "0", "1"] or one[7] != "2" or one[9] != "2":
            raise _Leave("no ruled surface")
        self.degree, n = int(one[6]), int(one[8])
        ku, kv = int(one[9]), int(one[10])
        numbers = [float(x) for x in one[11 : 11 + 6 * n]]
        poles = list(zip(numbers[::3], numbers[1::3], numbers[2::3]))
        self.rows = poles[:n], poles[n:]
        rest = one[11 + 6 * n :]
        u = _repeated(rest[: 2 * ku])
        if u != [0.0, 0.0, 1.0, 1.0]:
            raise _Leave("another width")
        self.knots = _repeated(rest[2 * ku : 2 * (ku + kv)])
        self.low, self.high = self.knots[0], self.knots[-1]
        if self.high - self.low < LONG:
            raise _Leave("short")
        self._axis()

    def at(self, u, v):
        a, b = (_spline(self.degree, self.knots, row, v) for row in self.rows)
        return tuple((1.0 - u) * x + u * y for x, y in zip(a, b))

    def _axis(self):
        """The way one turn goes on, and a point of the axis; _Leave when it is no thread."""
        low = self.low
        start = self.at(0, low + 0.1)
        step = _minus(self.at(0, low + 1.1), start)
        self.pitch = _length(step)
        if self.pitch < 1e-3:
            raise _Leave("closed on itself")
        self.way = tuple(x / self.pitch for x in step)
        for u in (0.0, 1.0):
            for v in (low + 0.35, (low + self.high) / 2 - 0.5, self.high - 1.05):
                if _length(_minus(_minus(self.at(u, v + 1), self.at(u, v)), step)) > FIT:
                    raise _Leave("no even thread")
        a, b = self.at(0, low + 0.1), self.at(0, low + 0.6)  # half a turn apart
        self.centre = tuple((x + y) / 2 for x, y in zip(a, b))
        self.zero = _dot(_minus(a, self.centre), self.way)

    def cylinder(self):
        """(the cylinder's text, the map (u, v) -> its (angle, height)), or None when it is none."""
        def polar(u, v):
            d = _minus(self.at(u, v), self.centre)
            z = _dot(d, self.way)
            return z, _minus(d, tuple(z * w for w in self.way))

        v0 = self.low + 0.1
        z0, out = polar(0, v0)
        radius = _length(out)
        if radius < 1e-3:
            return None
        x = tuple(c / radius for c in out)
        y = _cross(self.way, x)
        turn = 1.0 if _dot(polar(0, v0 + 0.25)[1], y) > 0 else -1.0
        wide = polar(1, v0)[0] - z0
        if abs(wide) < 1e-6:
            return None
        count = int((self.high - self.low) * 7) + 9
        for k in range(count):
            v = self.low + (self.high - self.low) * k / (count - 1.0)
            angle = turn * 2 * math.pi * (v - v0)
            for u in (0.0, 0.5, 1.0):
                want = tuple(c + radius * (math.cos(angle) * p + math.sin(angle) * q) + (z0 + self.pitch * (v - v0) + wide * u) * w
                             for c, p, q, w in zip(self.centre, x, y, self.way))  # fmt: skip
                if _length(_minus(want, self.at(u, v))) > FIT:
                    return None
        # (a cylinder looks outward; where the thread's own surface looked inward the face is turned round: _put_on. One
        # that counts its angle the other way round would look inward too, and FreeCAD's cuts go wrong with it)
        def text(angle):
            """The cylinder with its angle counted from there."""
            c, s = math.cos(angle), math.sin(angle)
            a = tuple(c * p + s * q for p, q in zip(x, y))
            b = tuple(c * q - s * p for p, q in zip(x, y))
            return ["2"] + [_number(c) for c in self.centre + self.way + a + b] + [_number(radius)]

        spin, flip = turn * 2 * math.pi, turn * wide > 0

        def to(u, v):
            return spin * (v - v0), z0 + self.pitch * (v - v0) + wide * u

        return text, to, flip


def _minus(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _length(a):
    return math.sqrt(_dot(a, a))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


# -- a face cut into turns -----------------------------------------------------------------------
def _on_a_face(line, sign):
    """An edge's line [2, its curve on a face, that surface, its place, from, to], or None for its other lines. (Where a
    face closes on itself the edge has two curves on it, one for each way it is run through.)"""
    words = line.split()
    if words[:1] == ["3"]:
        other = re.match(r"\d+", words[2]).group()  # (how smooth it is stands right behind it: "2G1")
        words = ["2", words[1] if sign == "+" else other] + words[-4:]
    return words if words[:1] == ["2"] else None


def _border(whole, face, surface, place):
    """The face's border in order: [(sign, edge, its place, the line of its curve on the surface, (u, v) from, to)]."""
    if len(face.parts) != 1 or face.parts[0][2] != 0:
        raise _Leave("more than one border")
    ring = []
    for sign, edge, where in face.parts[0][1].parts:
        want = _times(_power(whole.places[where], -1), whole.places[place])
        hits = []
        for number, line in enumerate(edge.own.split("\n")):
            words = _on_a_face(line, sign)
            if words and int(words[2]) == surface and whole.places[int(words[3])] == want:
                hits.append((number, int(words[1]), float(words[4]), float(words[5])))
        if len(hits) != 1:
            raise _Leave("an edge it has twice")
        number, curve, first, last = hits[0]
        a, b = whole.flat(curve, first), whole.flat(curve, last)
        ring.append((sign, edge, where, number, a, b) if sign == "+" else (sign, edge, where, number, b, a))
    for order in (ring, ring[::-1]):
        if all(math.dist(one[5], other[4]) < 1e-4 for one, other in zip(order, order[1:] + order[:1])):
            return order
    raise _Leave("a border with a gap")


def _corner(one):
    """(the corner where a border's piece starts, [the places it stands by])."""
    sign, edge, where = one[:3]
    want = "+" if sign == "+" else "-"
    for s, corner, own in edge.parts:
        if s == want:
            return corner, (where, own)
    raise _Leave("an edge without its corner")


def _cuts(strip, ring, apart):
    """[(v, border number on the one side, on the other)] where both sides have a corner, a turn apart."""
    by = {}
    for number, one in enumerate(ring):
        u, v = one[4]
        by.setdefault(round(v / SAME / 10), []).append((u, v, number))
    out = []
    for found in by.values():
        if len(found) == 2 and abs(found[0][0] - found[1][0]) > 0.3:
            found.sort()
            out.append((found[0][1], found[0][2], found[1][2]))
    out.sort()
    first = min(one[4][1] for one in ring)
    last = max(one[4][1] for one in ring)
    kept, before = [], first
    for cut in out:
        if cut[0] - before > 0.2 and last - cut[0] > 0.2 and (not kept or cut[0] - before > apart):
            kept.append(cut)
            before = cut[0]
    return kept


def _turns(whole, face, surface, place):
    """The face as one face a turn (new items, the faces among them), or _Leave."""
    strip = _Strip(whole.surfaces[surface - 1])
    ring = _border(whole, face, surface, place)
    cuts = _cuts(strip, ring, 0.45 if strip.cylinder() is not None else 0.95)
    if not cuts:
        raise _Leave("no corners to cut between")

    def joint(v, low, high):
        p, q = strip.at(ring[low][4][0], v), strip.at(ring[high][4][0], v)
        long = _length(_minus(q, p))
        if long < 1e-6:
            raise _Leave("a joint without length")
        way = tuple(c / long for c in _minus(q, p))
        return ["1"] + [_number(c) for c in p + way], 0, 0.0, long

    return (strip, *apart(whole, face, surface, place, ring, cuts, joint, 1))


def apart(whole, face, surface, place, ring, cuts, line_of, way):
    """The face cut at each (where, number of a border's piece on the one side, on the other), from low to high along u
    (way 0) or v (1): (the new items, the faces among them). line_of(where, low, high) gives the cut's own curve, its place,
    and where it begins and ends on that."""
    made, rings, rest = [], [], list(range(len(ring)))
    for v, low, high in cuts:
        a, b = (_corner(ring[n]) for n in (low, high))
        line, stand, first, last = line_of(v, low, high)
        whole.curves.append(line)
        curve = len(whole.curves)
        whole.curves2d.append(_straight(first, last, ring[low][4], ring[high][4]))
        flat = len(whole.curves2d)
        ends = _number(first), _number(last)
        own = " 1e-05 1 1 0\n1  %d %d %s %s\n2  %d %d %d %s %s\n4 CN %d %d %d %d\n0\n" % (
            curve, stand, *ends, flat, surface, place, *ends, surface, place, surface, place)  # fmt: skip
        ends = [(s, c, whole.place(*(whole.places[x] for x in stands))) for s, (c, stands) in (("+", a), ("-", b))]
        joint = _Item("Ed", own, "0101000", ends)
        made.append(joint)
        # the part of the border behind the cut goes on; the part before it is a face
        i, j = rest.index(low), rest.index(high)
        one = rest[i:j] if i < j else rest[i:] + rest[:j]  # from low's corner to high's
        other = rest[j:] + rest[:i] if i < j else rest[j:i]
        middle = lambda part: sum(ring[n][4][way] for n in part if n >= 0) / max(1, sum(n >= 0 for n in part))  # noqa: E731
        if middle(one) < middle(other):
            rings.append((one, ("-", joint)))
            keep, key = other, ("+", joint)
        else:
            rings.append((other, ("+", joint)))
            keep, key = one, ("-", joint)
        joints = getattr(whole, "_joints", None)
        if joints is None:
            joints = whole._joints = {}
        number = -len(joints) - 1
        joints[number] = key
        rest = keep + [number]
    rings.append((rest[:-1], whole._joints[rest[-1]]))
    faces = []
    for part, closing in rings:
        parts = [(ring[n][0], ring[n][1], ring[n][2]) if n >= 0 else whole._joints[n] + (0,) for n in part]
        wire = _Item("Wi", "", "0101100", parts + [closing + (0,)])
        faces.append(_Item("Fa", face.own, face.flags, [(face.parts[0][0], wire, 0)]))
        made += [wire, faces[-1]]
    return made, faces


def _on_curve(one, t):
    """The point of a curve in the room at t."""
    if one[0] == "1":
        n = [float(x) for x in one[1:7]]
        return tuple(a + t * b for a, b in zip(n[:3], n[3:]))
    if one[0] == "7" and one[1] == "0" and one[2] == "0":
        degree, n = int(one[3]), int(one[4])
        numbers = [float(x) for x in one[6 : 6 + 3 * n]]
        return _spline(degree, _repeated(one[6 + 3 * n :]), list(zip(numbers[::3], numbers[1::3], numbers[2::3])), t)
    raise _Leave("an edge of another kind")


def _halves(whole, face, surface, place):
    """A crest or root gets corners half way round each turn, on both sides."""
    strip = _Strip(whole.surfaces[surface - 1])
    if strip.cylinder() is None:
        return
    ring = _border(whole, face, surface, place)
    cuts = [cut[0] for cut in _cuts(strip, ring, 0.95)]
    halves = [cut + 0.5 for cut in cuts] + [cuts[0] - 0.5] if cuts else []
    for _sign, edge, _where, number, a, b in ring:
        low, high = sorted((a[1], b[1]))
        inside = [h for h in halves if low + 0.05 < h < high - 0.05]
        if not inside or any(line.split()[:1] == ["3"] for line in edge.own.split("\n")):
            continue
        if len(inside) > 1:
            raise _Leave("an edge of more than a turn")
        words = edge.own.split("\n")[number].split()
        curve, first, last = whole.curves2d[int(words[1]) - 1], float(words[4]), float(words[5])
        rising = _on_curve2d(curve, last)[1] > _on_curve2d(curve, first)[1]
        for _ in range(60):
            middle = (first + last) / 2
            if (_on_curve2d(curve, middle)[1] < inside[0]) == rising:
                first = middle
            else:
                last = middle
        _split(whole, edge, middle)


def _split(whole, edge, t, there=None):
    """The edge as two that meet at t, wherever it is used. there: (the point, its place) where that is known."""
    lines = edge.own.split("\n")
    main = next((line.split() for line in lines[1:] if line.split()[:1] == ["1"]), None)
    if main is None or len(edge.parts) != 2:
        raise _Leave("an edge without its curve")
    point, stands = there or (_on_curve(whole.curves[int(main[1]) - 1], t), int(main[2]))
    corner = _Item("Ve", "1e-05\n%s\n0 0\n" % " ".join(_number(c) for c in point), "0101101", [])
    start = next(part for part in edge.parts if part[0] == "+")
    end = next(part for part in edge.parts if part[0] == "-")

    def piece(low):
        out = []
        for number, line in enumerate(lines):
            words = line.split()
            if number and words[:1] in (["1"], ["2"], ["3"]):
                words[-1 if low else -2] = _number(t)
                line = " ".join(words)
            out.append(line)
        parts = [start, ("-", corner, stands)] if low else [("+", corner, stands), end]
        return _Item("Ed", "\n".join(out), edge.flags, parts)

    a, b = piece(True), piece(False)
    for item in whole.items:
        if item.kind != "Wi" or not any(part is edge for _s, part, _p in item.parts):
            continue
        onward, parts = _onward(item), []
        for s, part, p in item.parts:
            if part is edge:
                parts += [(s, one, p) for one in ((a, b) if (s == "+") == onward else (b, a))]
            else:
                parts.append((s, part, p))
        item.parts = parts
    at = whole.items.index(edge)
    whole.items[at : at + 1] = [corner, a, b]


def _onward(wire):
    """True when the wire lists its edges in the way it runs (FreeCAD writes some the other way round)."""
    def ends(entry):
        sign, edge, _p = entry
        found = {s: part for s, part, _q in edge.parts}
        return (found.get("+"), found.get("-")) if sign == "+" else (found.get("-"), found.get("+"))

    pairs = list(zip(wire.parts, wire.parts[1:]))
    there = sum(ends(one)[1] is ends(other)[0] for one, other in pairs)
    back = sum(ends(one)[0] is ends(other)[1] for one, other in pairs)
    if there == back:
        raise _Leave("a border that runs both ways")
    return there > back


def _straight(first, last, a, b):
    """A straight line on a surface from a (at first) to b (at last), as a spline of two poles."""
    return ["7", "0", "0", "1", "2", "2"] + [_number(x) for x in (*a, *b)] + [_number(first), "2", _number(last), "2"]


def _loosen(item):
    """An edge or corner says how exact it is at least (the thread's own say 0.000005, and are up to 0.00003 off)."""
    first, _line, after = item.own.partition("\n")
    words = first.split()
    words[0] = _number(max(float(words[0]), LOOSE))
    item.own = " %s\n%s" % (" ".join(words), after)


def _put_on(whole, surface, faces, to):
    """The half turns of one crest or root, each on a cylinder of its own, away from where its angle starts (on one that
    goes all the way round FreeCAD's cuts go wrong: a section came out whole). All of them or _Leave."""
    text, move, flip = to
    plan = []
    for face in faces:
        edges, lowest = [], None
        for _sign, edge, _where in face.parts[0][1].parts:
            for number, line in enumerate(edge.own.split("\n")):
                words = line.split()
                if words[:1] == ["3"] and int(words[3]) == surface:
                    raise _Leave("closed on itself")
                if words[:1] != ["2"] or int(words[2]) != surface:
                    continue
                one, first, last = whole.curves2d[int(words[1]) - 1], float(words[4]), float(words[5])
                if one[0] == "1":
                    poles, ends = [_on_curve2d(one, first), _on_curve2d(one, last)], (first, last)
                elif one[0] == "7" and one[1] == "0" and one[2] == "0":
                    numbers = [float(x) for x in one[6 : 6 + 2 * int(one[4])]]
                    poles, ends = list(zip(numbers[::2], numbers[1::2])), None
                else:
                    raise _Leave("a border of another kind")
                poles = [move(u, v) for u, v in poles]
                angles = [move(*_on_curve2d(one, x))[0] for x in (first, last)]
                lowest = min(angles if lowest is None else [lowest] + angles)
                edges.append((edge, line, words, one, poles, ends))
        if len(edges) != len(face.parts[0][1].parts):
            raise _Leave("an edge that is not on it")
        plan.append((face, edges, lowest - math.pi / 2))
    gone, places = {}, {}
    for face, edges, back in plan:
        whole.surfaces.append(text(back))
        own = len(whole.surfaces)
        for edge, line, words, one, poles, ends in edges:
            poles = [(a - back, b) for a, b in poles]
            if ends is not None:
                whole.curves2d.append(_straight(*ends, *poles))
            else:
                whole.curves2d.append(one[:6] + [_number(x) for pole in poles for x in pole] + one[6 + 2 * len(poles) :])
            added = "2  %d %d %s" % (len(whole.curves2d), own, " ".join(words[3:]))
            gone.setdefault(id(edge), (edge, line, []))[2].append(added)
            places.setdefault(id(edge), []).append(own)
        first, _line, after = face.own.partition("\n")  # (an empty line has to follow)
        words = first.split()
        face.own = "%s  %s %d %s\n%s" % (words[0], words[1], own, words[3], after)
        if flip:
            other = {"+": "-", "-": "+"}
            face.parts = [(other.get(s, s), wire, p) for s, wire, p in face.parts]
            for item in whole.items:
                if any(part is face for _s, part, _p in item.parts):
                    item.parts = [(other.get(s, s) if part is face else s, part, p) for s, part, p in item.parts]
    for edge, line, added in gone.values():
        for one in [edge] + [part for _s, part, _p in edge.parts]:
            _loosen(one)
        lines = edge.own.split("\n")
        at = lines.index(line)
        lines[at : at + 1] = added
        owns = places[id(edge)]
        for number, row in enumerate(lines):
            words = row.split()
            if words[:1] != ["4"]:
                continue
            if len(owns) == 2 and int(words[2]) == surface and int(words[4]) == surface:
                words[2], words[4] = str(owns[0]), str(owns[1])
            else:
                words = [str(owns[0]) if k in (2, 4) and word == str(surface) else word for k, word in enumerate(words)]
            lines[number] = " ".join(words)
        edge.own = "\n".join(lines)


def rewritten(text):
    """(the text of the same solid with its thread faces cut into turns, how many faces that were)."""
    whole, changed = _Text(text), {}
    for face in [item for item in whole.items if item.kind == "Fa"]:
        words = face.own.split()
        if whole.surfaces[int(words[2]) - 1][0] == "9":
            try:
                _halves(whole, face, int(words[2]), int(words[3]))
            except (_Leave, ValueError, IndexError, StopIteration):
                continue
    for face in [item for item in whole.items if item.kind == "Fa"]:
        words = face.own.split()
        surface, place = int(words[2]), int(words[3])
        if whole.surfaces[surface - 1][0] != "9":
            continue
        before = len(whole.curves2d), len(whole.curves)
        try:
            strip, made, faces = _turns(whole, face, surface, place)
        except (_Leave, ValueError, IndexError, StopIteration):
            del whole.curves2d[before[0] :], whole.curves[before[1] :]
            continue
        whole.replace(face, made, faces)
        changed[id(face)] = faces
        to = strip.cylinder()
        if to is not None:
            try:
                _put_on(whole, surface, faces, to)
            except _Leave:
                pass
    return (whole.text(), len(changed)) if changed else (text, 0)


_LIGHT = []  # [((what of it is cut, a solid's text), its light solid or None)]: the last ones
LIGHT_KEPT = 6


def light(shape):
    """`shape` with its long thread faces one a turn; `shape` itself when it has none, or when the outcome is not the
    very same solid."""
    if not any(type(f.Surface).__name__ == "BSplineSurface" and f.Surface.NbUPoles == 2 for f in shape.Faces):
        return shape

    def alike(made):
        return (
            abs(made.Area - shape.Area) <= 1e-6 * shape.Area
            and abs(made.Volume - shape.Volume) <= 1e-5 * abs(shape.Volume)
            and _cuts_well(made, axes(shape))
        )

    return checked(shape, rewritten, alike, "a thread's turns")


def checked(shape, rewritten, alike, what):
    """`shape` as rewritten(its text) has it, or itself when that is no good solid or not alike(it)."""
    import Part

    try:
        before = shape.copy(True, False).exportBrepToString()
        for known, made in _LIGHT:
            if known == (what, before):
                return made.copy() if made is not None else shape  # (four bolts alike)
        text, count = rewritten(before)
        if not count:
            return shape
        made = Part.Shape()
        made.importBrepFromString(text)
        good = (
            made.ShapeType == shape.ShapeType
            and len(made.Solids) == len(shape.Solids)
            and made.isValid()
            and alike(made)
        )
        if not good:
            from . import log

            log("%s for the drawing: not the same solid, the part's own faces are drawn" % what)
        _LIGHT.insert(0, ((what, before), made if good else None))
        del _LIGHT[LIGHT_KEPT:]
        return made if good else shape
    except Exception as exc:
        from . import log

        log("%s for the drawing: %s" % (what, exc))
        return shape


def _cuts_well(solid, ways):
    """A cut through the solid along its thread gives a good part of it (a section view is such a cut)."""
    import FreeCAD as App
    import Part

    box = solid.BoundBox
    size = box.DiagonalLength * 2
    way = ways[0] if ways else App.Vector(0, 0, 1)
    turn = App.Rotation(App.Vector(1, 0, 0), way.cross(App.Vector(0.3, 0.5, 0.81)))
    block = Part.makeBox(size, 2 * size, 2 * size, App.Vector(0, -size, -size))
    block.Placement = App.Placement(box.Center, turn)
    half = solid.cut(block)
    # (where it went wrong the solid came out whole, or as nothing, or as no good solid)
    return half.isValid() and 0.02 < half.Volume / solid.Volume < 0.98


_AXES = []  # [(a shape, the axes of its long threads)]: the last ones


def axes(shape):
    """The directions of the axes of a shape's modeled threads."""
    if shape is None or shape.isNull():
        return []
    for known, found in _AXES:
        if known.isEqual(shape):
            return found
    found = []
    for face in shape.Faces:
        surface = face.Surface
        if type(surface).__name__ != "BSplineSurface" or surface.NbUPoles != 2 or surface.VDegree < 4:
            continue
        low, high = face.ParameterRange[2:]
        if high - low < LONG:
            continue
        a, b, c = (surface.value(0.0, low + x) for x in (0.1, 1.1, 1.6))
        d = surface.value(0.0, low + 0.6)
        step = b - a
        if step.Length < 1e-3 or ((c - d) - step).Length > 1e-4:
            continue
        step.normalize()
        if not any(abs(step.dot(k)) > 1 - 1e-9 for k in found):
            found.append(step)
    _AXES.insert(0, (shape, found))
    del _AXES[24:]
    return found
# no-tr: end
