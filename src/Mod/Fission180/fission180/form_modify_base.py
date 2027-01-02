# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > MODIFY: what its tools share (no Qt, no FreeCAD: numpy only).

Checks of picks and numbers, the last look at every cage a tool returns (`done`), chains and
loops of edges, the sides of faces with the T points on them (`Sides`), and where the surface
lies above each point (`Surface`)."""

import math

import numpy as np

from . import form_cage as fc, form_subdiv as fs
from .i18n import tr, trn

EPS = 1e-6  # of a side's length: nearer than this is the same place


# -------------------------------------------------------------------- picks and numbers
def number(value, name, low=None, high=None):
    """The value as a finite float between the two (both allowed)."""
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        raise fc.FormError("%s needs a number." % name) from None  # no-tr
    if not math.isfinite(value):
        raise fc.FormError("%s needs a number." % name)  # no-tr
    if (low is not None and value < low) or (high is not None and value > high):
        if high is None:
            raise fc.FormError("%s must be at least %g." % (name, low))  # no-tr
        raise fc.FormError("%s must be between %g and %g." % (name, low, high))  # no-tr
    return value


def whole(value, name, low, high):
    value = number(value, name, low, high)
    if value != int(value):
        raise fc.FormError("%s must be a whole number." % name)  # no-tr
    return int(value)


def choice(value, name, allowed):
    if value not in allowed:
        raise fc.FormError("%s must be one of: %s." % (name, ", ".join(allowed)))  # no-tr
    return value


def vector(value, name):
    """A direction as three numbers of length 1."""
    place = position(value, name)
    size = np.linalg.norm(place)
    if size < 1e-12:
        raise fc.FormError(tr("{name} has no direction.", name=name))
    return place / size


def position(value, name):
    try:
        place = np.array(value, dtype=float).reshape(3)
    except (TypeError, ValueError):
        raise fc.FormError("%s needs three numbers." % name) from None  # no-tr
    if not np.isfinite(place).all():
        raise fc.FormError("%s needs three numbers." % name)  # no-tr
    return place


def _numbers(values, count, what):
    try:
        out = list(dict.fromkeys(int(v) for v in values))
    except (TypeError, ValueError):
        raise fc.FormError("Pick %s of the form." % what) from None  # no-tr
    if any(v < 0 or v >= count for v in out):
        raise fc.FormError(
            tr("Some of the picked faces are not there any more. Pick them again.") if what == "faces" else
            tr("Some of the picked points are not there any more. Pick them again."))  # fmt: skip
    return out


def pick_faces(cage, faces, least=1):
    out = _numbers(faces, len(cage.faces), "faces")
    if len(out) < least:
        raise fc.FormError(trn("Pick at least one face.", "Pick at least {n} faces.", least))
    return out


def pick_points(cage, points, least=1):
    out = _numbers(points, len(cage.points), "points")
    if len(out) < least:
        raise fc.FormError(trn("Pick at least one point.", "Pick at least {n} points.", least))
    return out


def pick_edges(cage, edges, least=1):
    try:
        out = list(dict.fromkeys(fc.edge(int(a), int(b)) for a, b in edges))
    except (TypeError, ValueError):
        raise fc.FormError(tr("Pick edges of the form.")) from None
    there = cage.edges()
    if any(e not in there for e in out):
        raise fc.FormError(tr("Some of the picked edges are not there any more. Pick them again."))
    if len(out) < least:
        raise fc.FormError(trn("Pick at least one edge.", "Pick at least {n} edges.", least))
    return out


# -------------------------------------------------------------------- the last look
def unsound(cage):
    """cage.problems(), and what it does not look for: sides whose T points do not fit, and points
    where a closed piece of surface touches another one ([]: sound). Rims may touch in a point:
    that is how two bodies look between one Weld and the next."""
    out = cage.problems()
    if out:
        return out
    if not cage.faces:
        return [tr("The form has no faces.")]
    edges = cage.edges()
    ways = {(a, f[(i + 1) % len(f)]): n for n, f in enumerate(cage.faces) for i, a in enumerate(f)}
    if any(len(there) > 2 for there in edges.values()):
        return [tr("More than two faces meet at an edge.")]
    links = [[] for _ in cage.points]  # (face, face) that go on into each other at a point
    for (a, b), there in edges.items():
        if len(there) == 2:
            links[a].append(there)
            links[b].append(there)
    for (a, b), on in cage.split_sides().items():
        if len(edges[(a, b)]) != 1:
            return [tr("A T point lies on an edge with a face on both sides.")]
        whole_face = edges[(a, b)][0]
        chain = [a, *on, b] if (b, a) in ways else [b, *on[::-1], a]
        # (the big face runs chain[-1] -> chain[0]; the small ones run along the chain)
        if any(p in cage.faces[whole_face] for p in on):
            return [tr("A T point is a corner of the face it ends at.")]
        small = [ways.get(way) for way in zip(chain, chain[1:])]
        if None in small or any(len(edges[fc.edge(*w)]) != 1 for w in zip(chain, chain[1:])):
            return [tr("A T point's neighbours do not fit the side it lies on.")]
        links[chain[0]].append((whole_face, small[0]))
        links[chain[-1]].append((whole_face, small[-1]))
        for p, one, two in zip(chain[1:], small, small[1:]):
            links[p] += [(whole_face, one), (whole_face, two)]
    rims = np.zeros(len(cage.points), dtype=int)
    for e in cage.rim():
        rims[list(e)] += 1
    for p, there in enumerate(cage.around()):
        parent = {f: f for pair in links[p] for f in pair}
        parent.update({f: f for f in there})

        def root(f):
            while parent[f] != f:
                f = parent[f]
            return f

        for one, two in links[p]:
            parent[root(one)] = root(two)
        pieces = len({root(f) for f in parent})
        if rims[p] != (0 if pieces == 1 and rims[p] == 0 else 2 * pieces):
            return [tr("Two pieces of the form touch in one point only.")]
    return []


def done(cage, why=tr("That would fold the form onto itself. Pick something else.")):
    """The cage when it is sound; else FormError(why)."""
    if unsound(cage):
        raise fc.FormError(why)
    return cage


def picked(points=(), edges=(), faces=()):
    """What is picked after a tool."""
    return {"points": sorted(set(points)), "edges": sorted(set(edges)), "faces": sorted(set(faces))}


# -------------------------------------------------------------------- chains and loops
def directed(edges):
    """{edge: (from, to)}: the edges of each line run one after the other; a line ends where not
    exactly two of the edges meet. The first edge of a line runs from its smaller point."""
    at = {}
    for e in edges:
        for p in e:
            at.setdefault(p, []).append(e)
    out = {}
    for start in sorted(edges):
        if start in out:
            continue
        out[start] = start
        for forward in (True, False):
            now = start
            while True:
                p = out[now][1 if forward else 0]
                if len(at[p]) != 2:
                    break
                other = at[p][0] if at[p][1] == now else at[p][1]
                if other in out:
                    break
                far = other[0] if other[1] == p else other[1]
                out[other] = (p, far) if forward else (far, p)
                now = other
    return out


def ways_of(cage):
    """{(a, b): the face that runs from a to b}."""
    return {(a, f[(i + 1) % len(f)]): n for n, f in enumerate(cage.faces) for i, a in enumerate(f)}


def rim_ways(cage):
    """{a: [b, ...]}: the rim, running as its faces run."""
    rim, out = set(cage.rim()), {}
    for a, b in ways_of(cage):
        if fc.edge(a, b) in rim:
            out.setdefault(a, []).append(b)
    return out


def rim_loop(cage, picked_edge, ways=None):
    """The points of the hole or outline the rim edge belongs to, running as its faces run: the
    shortest way round when rims touch."""
    ways = rim_ways(cage) if ways is None else ways
    a, b = picked_edge
    if b not in ways.get(a, ()):
        a, b = b, a
    if b not in ways.get(a, ()):
        raise fc.FormError(tr("Pick an edge at the rim of a hole or of an open body."))
    came, level = {b: None}, [b]
    while level and a not in came:
        after = []
        for p in level:
            for q in ways.get(p, ()):
                if q not in came:
                    came[q] = p
                    after.append(q)
        level = after
    if a not in came:
        raise fc.FormError(tr("The rim there does not run all the way round."))
    loop, p = [], a
    while p is not None:
        loop.append(p)
        p = came[p]
    loop.reverse()  # b ... a
    return [a, *loop[:-1]]


def rim_line(cage, edges, picked=False):
    """([points], closed): rim edges as one line, running as their faces run. picked: how what goes wrong
    calls them: the picked edges (True) or the edges."""
    ways, after, ends = rim_ways(cage), {}, set()
    for a, b in edges:
        if b not in ways.get(a, ()):
            a, b = b, a
        if b not in ways.get(a, ()):
            raise fc.FormError(
                tr("Only edges at a rim can be joined: one of the picked edges is not.") if picked else
                tr("Only edges at a rim can be joined: one of the edges is not."))  # fmt: skip
        if a in after or b in ends:
            raise fc.FormError(
                tr("The picked edges must be one line, without branches.") if picked else
                tr("The edges must be one line, without branches."))  # fmt: skip
        after[a] = b
        ends.add(b)
    apart = (
        tr("The picked edges must hang together in one line.")
        if picked
        else tr("The edges must hang together in one line.")
    )
    starts = [a for a in after if a not in ends]
    if len(starts) > 1:
        raise fc.FormError(apart)
    p = starts[0] if starts else min(after)
    line = [p]
    while p in after:
        p = after.pop(p)
        line.append(p)
    if after:
        raise fc.FormError(apart)
    closed = line[0] == line[-1]
    return (line[:-1] if closed else line), closed


# -------------------------------------------------------------------- changing what is joined
def rebuild(cage, faces, points=None, creases=None, tees=None, corners=None, frozen=None, knots=None):
    """A cage with these faces, everything not given as it was; what lost its edge or its point
    goes too, and points without a face. -> (Cage, {old point: new point})."""
    out = fc.Cage(cage.points if points is None else points, faces,
                  cage.creases if creases is None else creases,
                  cage.corners if corners is None else corners,
                  cage.tees if tees is None else tees,
                  cage.frozen if frozen is None else frozen, cage.symmetry,
                  cage.knots if knots is None else knots)  # fmt: skip
    edges = out.edges()
    out.knots = {e: k for e, k in out.knots.items() if e in edges}
    out.creases = {e for e in out.creases if e in edges}
    out.tees = {p: side for p, side in out.tees.items() if side in edges}
    if not out.faces:
        raise fc.FormError(tr("Nothing would be left of the form."))
    return fc.compact(out)


def without_tees(cage, faces=None):
    """The T points on the sides of these faces (None: all) as real corners of the faces, which then
    have more than four: what tools that join and cut faces work on. The numbers stay."""
    if not cage.tees:
        return cage
    sides, chosen = cage.split_sides(), None if faces is None else set(faces)
    out, gone, creases = [], set(), set(cage.creases)
    for n, face in enumerate(cage.faces):
        new = []
        for i, a in enumerate(face):
            b = face[(i + 1) % len(face)]
            new.append(a)
            on = sides.get(fc.edge(a, b))
            if on and (chosen is None or n in chosen):
                gone.update(on)
                new += on if a < b else on[::-1]
                creases.discard(fc.edge(a, b))
        out.append(new)
    return fc.Cage(cage.points, out, creases, cage.corners,
                   {p: s for p, s in cage.tees.items() if p not in gone},
                   cage.frozen, cage.symmetry, cage.knots)  # fmt: skip


def touching(cage, points):
    """The faces with one of these points as a corner or as a T point on a side."""
    points = set(points)
    out = {n for n, face in enumerate(cage.faces) if points.intersection(face)}
    edges = cage.edges()
    for p, side in cage.tees.items():
        if p in points:
            out.update(edges[side])
    return out


def moved(cage, places):
    """The cage with {point: place} moved; frozen points stay."""
    points = cage.points.copy()
    for p, place in places.items():
        if p not in cage.frozen:
            points[p] = place
    if not np.isfinite(points).all():
        raise fc.FormError(tr("A point would have no place."))
    return cage.copy(points)


# -------------------------------------------------------------------- sides with T points
class Sides:
    """Each side of each face as a stretch of one line (`key`: the two ends of the longest edge
    there), measured from 0 to 1. The faces on one bank of a line and on the other may cut it in
    different places: those are the T points. Cutting faces only says where each bank uses a point
    (`use`); `finish` works out T points and creases."""

    def __init__(self, cage):
        self.cage, self.points = cage, [p for p in cage.points]
        self.at, self.stretch, self.used = {}, {}, {}
        line_of, edges = {}, cage.edges()
        for (a, b), on in cage.split_sides().items():
            chain = [a, *on, b]
            steps = [float(np.linalg.norm(cage.points[q] - cage.points[p]))
                     for p, q in zip(chain, chain[1:])]  # fmt: skip
            if min(steps) <= 1e-9 * max(steps) or max(steps) == 0:
                steps = [1.0] * len(steps)
            u = [0.0, *(np.cumsum(steps) / sum(steps)).tolist()]
            u[-1] = 1.0
            self.at[(a, b)] = [(x, p) for x, p in zip(u, chain)]
            for i, pair in enumerate(zip(chain, chain[1:])):
                line_of[fc.edge(*pair)] = ((a, b), u[i], u[i + 1], pair, 1)
        self.creased, self.knots = {}, {}
        for e in edges:
            key, u0, u1, pair, bank = line_of.get(e, (e, 0.0, 1.0, e, 0))
            self.at.setdefault(key, [(0.0, key[0]), (1.0, key[1])])
            self.used.setdefault(key, [{}, {}])
            for nth, n in enumerate(edges[e]):
                face = cage.faces[n]
                i = next(i for i, a in enumerate(face)
                         if fc.edge(a, face[(i + 1) % len(face)]) == e)  # fmt: skip
                ends = (u0, u1) if face[i] == pair[0] else (u1, u0)
                self.stretch[(n, i)] = (key, *ends, max(bank, nth))
                self.used[key][max(bank, nth)].update({u0: pair[0], u1: pair[1]})
            if e in cage.creases:
                self.creased.setdefault(key, []).append((u0, u1))
            if e in cage.knots:
                self.knots.setdefault(key, []).append((u0, u1, cage.knots[e]))

    def param(self, face, side, t):
        """(key, u, bank) of the place t along the side; u is that of a point there already."""
        key, u0, u1, bank = self.stretch[(face, side)]
        u = u0 + (u1 - u0) * t
        for there, _p in self.at[key]:
            if abs(there - u) < EPS:
                return key, there, bank
        return key, u, bank

    def point(self, key, u):
        """The point at u of the line, made (on the straight way between its neighbours) when there
        is none."""
        there = self.at[key]
        for i, (x, p) in enumerate(there):
            if abs(x - u) < EPS:
                return p
            if x > u:
                break
        (x0, p0), (x1, p1) = there[i - 1], there[i]
        t = (u - x0) / (x1 - x0)
        self.points.append(self.points[p0] * (1 - t) + self.points[p1] * t)
        there.insert(i, (u, len(self.points) - 1))
        return len(self.points) - 1

    def use(self, face, side, t):
        """The point at t along the side, as a corner of faces on this bank."""
        key, u, bank = self.param(face, side, t)
        p = self.point(key, u)
        self.used[key][bank][u] = p
        return p

    def finish(self, faces, symmetry=None):
        """The Cage of these faces."""
        cage, tees, creases, knots = self.cage, {}, set(), {}
        for key, banks in self.used.items():
            for mine, other in (banks, banks[::-1]):
                if not other:
                    continue  # (a rim)
                line = sorted(other)
                for u, p in mine.items():
                    if u not in other:
                        i = int(np.searchsorted(line, u))
                        tees[p] = fc.edge(other[line[i - 1]], other[line[i]])
            for u0, u1 in self.creased.get(key, ()):
                for bank in banks:
                    line = sorted(bank)
                    creases.update(fc.edge(bank[x], bank[y]) for x, y in zip(line, line[1:])
                                   if u0 - EPS < (x + y) / 2 < u1 + EPS)  # fmt: skip
            for u0, u1, k in self.knots.get(key, ()):  # (each piece its share of them)
                for bank in banks:
                    line = sorted(bank)
                    knots.update({fc.edge(bank[x], bank[y]): k * (y - x) / (u1 - u0)
                                  for x, y in zip(line, line[1:])
                                  if x > u0 - EPS and y < u1 + EPS})  # fmt: skip
        return fc.Cage(np.array(self.points), faces, creases, cage.corners, tees, cage.frozen,
                       cage.symmetry if symmetry is None else symmetry, knots)  # fmt: skip

    def clashes(self, wanted):
        """[(key, bank, u)]: where a bank has to be cut too: between two points both banks have,
        only one of them may have more. wanted: {key: [set of u, set of u]} with the ends."""
        out = []
        for key, (one, two) in wanted.items():
            if not one or not two:
                continue
            both = sorted(one & two)
            for x, y in zip(both, both[1:]):
                mine = [u for u in one if x < u < y]
                yours = [u for u in two if x < u < y]
                if mine and yours:
                    if len(mine) <= len(yours):
                        out += [(key, 1, u) for u in mine]
                    else:
                        out += [(key, 0, u) for u in yours]
        return out


# -------------------------------------------------------------------- where the surface lies
class Surface:
    """The surface's places above the cage's points, and how they follow the points."""

    def __init__(self, cage):
        self.cage, self.made = cage, fs.Refined(cage, 1)
        self.count = len(cage.points)

    def places(self, points=None):
        return self.made.places(self.cage.points if points is None else points)[: self.count]

    def follow(self, points, rows=None):
        """The matrix: how far the surface above `rows` moves when each of `points` moves by 1."""
        rows, out = points if rows is None else rows, []
        for i in range(0, len(points), 200):
            some = points[i : i + 200]
            unit = np.zeros((self.count, len(some)))
            unit[some, np.arange(len(some))] = 1.0
            out.append(self.made.places(unit)[rows])
        return np.hstack(out)


def surface_to(cage, places, tolerance=1e-6):
    """The cage whose surface lies at {point: place}: those control points are moved (the least that
    does it), the others and frozen ones stay."""
    points = [p for p in places if p not in cage.frozen]
    if not points:
        return cage.copy()
    surface = Surface(cage)
    goal = np.array([places[p] for p in points])
    matrix = surface.follow(points)
    want = goal - surface.places()[points]
    step = np.linalg.lstsq(matrix, want, rcond=1e-10)[0]
    size = max(1.0, float(np.ptp(cage.points, axis=0).max()))
    if abs(matrix @ step - want).max() > tolerance * size or abs(step).max() > 100 * size:
        raise fc.FormError(tr("The surface cannot reach there with these points alone. Pick more "
                           "points, or use Control Points."))  # fmt: skip
    out = cage.points.copy()
    out[points] += step
    return cage.copy(out)


def move_to(cage, places, kind):
    """{point: place}, for the control points themselves or for the surface above them."""
    choice(kind, "The kind of points", ("control", "surface"))  # no-tr
    return moved(cage, places) if kind == "control" else surface_to(cage, places)


def normals(cage):
    """The outward direction at each point: the mean of its faces', weighted by their size."""
    out = np.zeros_like(cage.points)
    for face in cage.faces:
        p = cage.points[list(face)]
        out[list(face)] += np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0)
    size = np.linalg.norm(out, axis=1)
    out[size > 0] /= size[size > 0, None]
    return out
