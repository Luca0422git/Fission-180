# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: brushes, for shaping clay by hand (no Qt, no FreeCAD: numpy only): Grab, Inflate, Smooth, Flatten
and Pinch. Fusion's Form has none; sculpting programs do.

A Clay is a cage made ready: where its points stand on the smooth surface, which of them are joined, and how
the surface follows them. A Stroke is one drag of the mouse over it: a line on the surface as it was when the
button went down. Each point that is joined to the place under the mouse inside the ring gets a share (1 on
the line, 0 at the ring) by its distance from the whole line, not dab by dab: so the result does not depend
on how quickly the mouse went, and going over a place twice in one stroke does no more than once (Smooth
excepted, which evens out a little more with every step).

A brush says how far the surface shall go (`_wish`); the cage's points that take it there are found from the
surface's own weights (`Clay.solve`). In a form with a symmetry every partner gets the turned or mirrored
move, points on the mirror stay on it. Frozen points stay, creases stay creases.

The window: form_brush_ui. The AI connector's edit `brush`: run(). Why so: docs/fission180/dev/briefs/track-b2.md."""

import math

import numpy as np

from . import form_cage as fc, form_subdiv as fs
from .i18n import tjoin, tr, trn

GRAB, INFLATE, SMOOTH, FLATTEN, PINCH = KINDS = (tr("Grab"), tr("Inflate"), tr("Smooth"), tr("Flatten"), tr("Pinch"))
STRENGTH = {GRAB: 100.0, INFLATE: 50.0, SMOOTH: 50.0, FLATTEN: 50.0, PINCH: 50.0}  # %, to begin with
TURNS = (INFLATE, PINCH)  # those that can be turned round (press in, spread)
HEIGHT = 0.1  # Inflate at 100 %: this much of the ring's width
DRAW = 0.5  # Pinch at 100 %: this much of the way to the line (more would fold)
SIDE = 0.2, 0.7  # Flatten: how far a place has to look the plane's way to move at all, and in full (cosines)
CLOSE = 0.2  # of the ring's radius: from where on Pinch draws less
STEP = 0.25  # of the ring's radius: how far apart the places of a line are at most
ROUNDS = 14  # of solve
KEEN = 4  # how much the nearer side counts where a stroke and its mirrored one meet
MOST = 6000  # faces after which Refine Here stops
WHOLE = 1600  # up to so many it halves all of the form, which is exact
SMALL = 1e-9


def levels(count):
    return 3 if count <= 160 else 2 if count <= 1200 else 1  # (as form_look draws them)


def falloff(t, flat=0.0):
    """The share at t of the way from the line to the ring; flat: this much of the way it is whole."""
    t = np.clip((t - flat) / (1.0 - flat), 0.0, 1.0)
    return 1.0 - t * t * (3.0 - 2.0 * t)


class Clay:
    """One cage ready for strokes. again(cage): the same for another cage; where only the points moved
    nothing is worked out twice."""

    def __init__(self, cage, fine=None):
        """fine: the form_subdiv.Refined of the picture, if there is one (its points may be older)."""
        if not cage.faces:
            raise fc.FormError(tr("The form is empty: make a body first (CREATE > Box, Cylinder...)."))
        self.fine = fine or fs.Refined(cage, levels(len(cage.faces)))
        n = self.count = len(cage.points)
        self.row, self.col, self.val = self.fine.sums(np.arange(n))
        # who shares a face with whom (across it too), and who an edge
        size = np.array([len(f) for f in cage.faces])
        self.first = np.concatenate([[0], np.cumsum(size)])
        self.corner = np.array([p for f in cage.faces for p in f], dtype=np.int64)
        pairs = [(a, b) for f in cage.faces for a in f for b in f if a != b]
        for p, (a, b) in cage.tees.items():
            pairs += [(p, a), (a, p), (p, b), (b, p)]
        pairs = np.unique(np.array(pairs, dtype=np.int64), axis=0)
        self.near_a, self.near_b = pairs.T
        self._beside(cage)
        self._twins(cage)
        self.stay = np.zeros(n, dtype=bool)
        self.stay[list(cage.frozen)] = True
        self._stand(cage)

    def again(self, cage):
        old = self.cage
        same = (cage.faces == old.faces and cage.creases == old.creases and cage.corners == old.corners
                and cage.tees == old.tees and cage.knots == old.knots and cage.frozen == old.frozen
                and _alike(cage.symmetry, old.symmetry))  # fmt: skip
        if not same:
            return Clay(cage)
        self._stand(cage)
        return self

    def _stand(self, cage):
        self.cage = cage
        self.surface = self.fine.places(cage.points)
        self.spots = self.surface[: self.count].copy()
        self.normals = self._normals(self.spots)
        self._tris = None

    def _normals(self, places):
        """Outwards at each of the cage's points: its faces' normals, as long as the faces are big."""
        after = np.arange(len(self.corner)) + 1
        after[self.first[1:] - 1] = self.first[:-1]
        p, q = places[self.corner], places[self.corner[after]]
        size = np.diff(self.first)
        whole = np.add.reduceat(np.cross(p, q), self.first[:-1], axis=0)
        each = np.repeat(whole, size, axis=0)
        out = np.stack([np.bincount(self.corner, each[:, k], self.count) for k in range(3)], 1)
        return out / np.maximum(np.linalg.norm(out, axis=1), 1e-300)[:, None]

    # ---------------------------------------------------------------- what touches what
    def _beside(self, cage):
        """For Smooth: each point's neighbours along edges; on a crease or a rim only those along it; a
        corner and an end of a crease none (they stay)."""
        sharp, rim = {}, cage.rim()
        for a, b in cage.creases | set(rim):
            sharp.setdefault(a, []).append(b)
            sharp.setdefault(b, []).append(a)
        rows = []
        faces, on_rim = np.bincount(self.corner, minlength=self.count), {p for e in rim for p in e}
        self.line = np.zeros(self.count, dtype=bool)
        for p, near in enumerate(cage.neighbours()):
            along = sharp.get(p, ())
            if p in cage.corners or len(along) > 2 or (p in on_rim and faces[p] == 1):
                continue
            if along:
                self.line[p] = True
                if len(along) == 1:
                    continue  # (where a crease runs out: it holds the crease's length)
                near = along
            rows += [(p, q) for q in near]
        rows = np.array(rows, dtype=np.int64).reshape(-1, 2)
        self.beside_a, self.beside_b = rows.T
        self.beside_n = np.bincount(self.beside_a, minlength=self.count)

    def _twins(self, cage):
        """[(turn, partner of each point or -1)]: the moves of the symmetries, without doing nothing."""
        self.twins = []
        if not cage.symmetry:
            return
        from . import form_symmetry

        for one in form_symmetry.clusters(cage):
            found = form_symmetry.Partners(cage, one)
            for g in range(1, len(found.moves)):
                self.twins.append((found.moves[g][:3, :3], np.asarray(found.points[g])))

    # ---------------------------------------------------------------- places on the surface
    def triangles(self):
        if self._tris is None:
            q = self.fine.quads
            corner = q[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3)
            a, b, c = (self.surface[corner[:, k]] for k in range(3))
            self._tris = corner, np.repeat(np.asarray(self.fine.source), 2), a, b - a, c - a
        return self._tris

    def foot(self, place, face=None):
        """(the surface's place nearest to `place`, its three small points, their shares, the cage's face).
        face: only there."""
        corner, source, a, u, v = self.triangles()
        some = np.nonzero(source == face)[0] if face is not None else None
        if some is not None and len(some):
            corner, source, a, u, v = (x[some] for x in (corner, source, a, u, v))
        place = np.asarray(place, dtype=float)
        shares = _nearest_shares(place - a, u, v)
        at = a + shares[:, 1:2] * u + shares[:, 2:] * v
        i = int(((at - place) ** 2).sum(1).argmin())
        return at[i], corner[i], shares[i], int(source[i])

    def between(self, one, two, step):
        """Places on the surface from `one` to `two` (both feet), at most `step` apart, `two` the last."""
        gap = float(np.linalg.norm(two[0] - one[0]))
        many = max(1, min(400, int(math.ceil(gap / max(step, SMALL)))))
        return [self.foot(one[0] + (two[0] - one[0]) * k / many) for k in range(1, many)] + [two]

    def wide(self, face):
        """How wide a face of the cage is on the surface, the longer way, mm."""
        spots = self.spots[self.corner[self.first[face]:self.first[face + 1]]]
        sides = np.linalg.norm(np.roll(spots, -1, axis=0) - spots, axis=1)
        if len(sides) == 4:
            return float(max(sides[0] + sides[2], sides[1] + sides[3]) / 2)
        return float(sides.mean())

    def coarse(self, face, size):
        """Why a ring `size` mm wide is too small for the faces there, or ""."""
        wide = self.wide(face)
        if wide <= size / 2 * (1 + 1e-6):
            return ""
        return (tr("The faces here are {wide} mm wide, too coarse for a {size} mm brush: make it {larger} mm or larger, or "
                "press Refine Here.", wide=_mm(wide), size=_mm(size), larger=_mm(_up(2 * wide))))  # fmt: skip

    # ---------------------------------------------------------------- how the surface follows
    def follow(self, move):
        """How far the surface goes at the cage's points when these move so."""
        return _summed(self.row, self.val[:, None] * move[self.col], self.count)

    def solve(self, wish, where):
        """The moves of the points `where` that bring the surface over them as near to `wish` as it goes
        without waves (the wish is given again and again what is still missing)."""
        rows = np.nonzero(where[self.row] & where[self.col])[0]
        if not len(rows):
            return np.zeros_like(wish)
        used = np.nonzero(where)[0]
        small = np.zeros(self.count, dtype=np.int64)
        small[used] = np.arange(len(used))
        row, col, val = small[self.row[rows]], small[self.col[rows]], self.val[rows][:, None]
        want = wish[used]
        move = want.copy()
        for _ in range(ROUNDS):
            move += want - _summed(row, val * move[col], len(used))
        most = 3.0 * float(np.linalg.norm(want, axis=1).max())
        size = np.linalg.norm(move, axis=1)
        move *= np.minimum(1.0, most / np.maximum(size, 1e-300))[:, None]
        out = np.zeros_like(wish)
        out[used] = move
        return out

    def everywhere(self, share, wish):
        """(shares, wishes) with those of every partner turned to its side."""
        if not self.twins:
            return share, wish
        weight = share**KEEN
        total, over, most = weight[:, None] * wish, weight.copy(), share.copy()
        for turn, partner in self.twins:
            mine = np.nonzero((partner >= 0) & (share > 0))[0]
            there = partner[mine]
            total[there] += weight[mine, None] * (wish[mine] @ turn.T)
            over[there] += weight[mine]
            most[there] = np.maximum(most[there], share[mine])
        return most, total / np.maximum(over, 1e-300)[:, None]


def _facing(cosine):
    """The share of a place by how far it looks the plane's way (Flatten)."""
    return 1.0 - falloff((cosine - SIDE[0]) / (SIDE[1] - SIDE[0]))


def _alike(one, two):
    def bare(some):
        return [{k: v for k, v in s.items() if k not in ("on", "isolated")} for s in some]

    def out(some):
        return [len(s.get("isolated", ())) for s in some]

    return bare(one) == bare(two) and out(one) == out(two)


def _summed(row, values, count):
    return np.stack([np.bincount(row, values[:, k], count) for k in range(values.shape[1])], 1)


def _nearest_shares(p, u, v):
    """For triangles 0, u, v: the shares of their corners at the place nearest to p."""
    uu, uv, vv = (u * u).sum(1), (u * v).sum(1), (v * v).sum(1)
    pu, pv = (p * u).sum(1), (p * v).sum(1)
    whole = np.maximum(uu * vv - uv * uv, 1e-300)
    s, t = (vv * pu - uv * pv) / whole, (uu * pv - uv * pu) / whole
    out = np.stack([1 - s - t, s, t], 1)
    wrong = np.nonzero((out < 0).any(1))[0]
    if len(wrong):
        uu, uv, vv, pu, pv = (x[wrong] for x in (uu, uv, vv, pu, pv))
        k = np.clip(pu / np.maximum(uu, 1e-300), 0, 1)
        m = np.clip(pv / np.maximum(vv, 1e-300), 0, 1)
        w = np.clip((pv - pu + uu - uv) / np.maximum(uu - 2 * uv + vv, 1e-300), 0, 1)
        o = np.zeros_like(k)
        ways = np.stack([np.stack([k, o], 1), np.stack([o, m], 1), np.stack([1 - w, w], 1)])
        far = (ways[..., 0] ** 2 * uu + 2 * ways[..., 0] * ways[..., 1] * uv + ways[..., 1] ** 2 * vv
               - 2 * ways[..., 0] * pu - 2 * ways[..., 1] * pv)  # fmt: skip
        best = ways[far.argmin(0), np.arange(len(wrong))]
        out[wrong] = np.c_[1 - best.sum(1), best]
    return out


def _mm(value):
    return "%g" % float("%.3g" % value)


def _up(value):
    """A size a little above `value` with two digits, so that typing it is enough."""
    if value <= 0:
        return 0.0
    unit = 10.0 ** (math.floor(math.log10(value)) - 1)
    return math.ceil(value / unit - 1e-9) * unit


class Stroke:
    """One stroke. foot: Clay.foot where it begins. to(foot): the line goes on to there. pull(vector): Grab.
    points: the cage's points now (they are the clay's until something moved)."""

    def __init__(self, clay, kind, size, strength, foot, turned=False):
        if kind not in KINDS:
            raise fc.FormError("There is no brush %s. There are: %s." % (kind, ", ".join(KINDS)))  # no-tr
        size, strength = _number(size, "The size"), _number(strength, "The strength")  # no-tr
        if size <= 0:
            raise fc.FormError(tr("The size of a brush is above 0."))
        if not 0 < strength <= 100:
            raise fc.FormError(tr("The strength is above 0 and at most 100 %."))
        why = clay.coarse(foot[3], size)
        if why:
            raise fc.FormError(why)
        self.clay, self.kind, self.radius, self.strength = clay, kind, size / 2.0, strength / 100.0
        self.side = -1.0 if turned and kind in TURNS else 1.0
        self.last, self.held, self._due = foot, foot, False
        self.points = clay.cage.points
        self.far = np.full(clay.count, np.inf)  # from the line, at best
        self.nearest = np.zeros((clay.count, 3))  # the line's place there
        self.reach(foot, foot)
        if kind == GRAB:
            self._ready_to_grab()
        elif kind == FLATTEN:
            self._plane()
        if kind != GRAB:
            self._work()

    # ---------------------------------------------------------------- the line
    def reach(self, one, two):
        """Take in the piece of the line from `one` to `two`. Returns the shares of this piece alone."""
        clay, a = self.clay, one[0]
        way = two[0] - a
        long = float(way @ way)
        t = np.clip((clay.spots - a) @ way / long, 0, 1) if long > 0 else np.zeros(clay.count)
        at = a + t[:, None] * way
        far = np.linalg.norm(clay.spots - at, axis=1)
        near = far < self.radius
        # only what hangs together with the place under the mouse inside the ring
        inside = np.zeros(clay.count, dtype=bool)
        for foot in (one, two):
            inside[clay.corner[clay.first[foot[3]]:clay.first[foot[3] + 1]]] = True
        inside &= near
        ok = near[clay.near_a] & near[clay.near_b]
        a, b = clay.near_a[ok], clay.near_b[ok]
        while True:
            more = b[inside[a] & ~inside[b]]
            if not len(more):
                break
            inside[more] = True
        far = np.where(inside, far, np.inf)
        better = far < self.far
        self.far[better], self.nearest[better] = far[better], at[better]
        return falloff(np.minimum(far / self.radius, 1.0))

    def to(self, foot, lifted=False, work=True):
        """The mouse went on to `foot`. lifted: it was off the clay meanwhile, so nothing between counts; so it is
        with a leap wider than the ring (over an edge to what lies behind). work: False: more follows at once,
        finish() then works out where the points go."""
        if self.kind == GRAB:
            raise ValueError("Grab is pulled, not drawn")  # no-tr
        gap = float(np.linalg.norm(foot[0] - self.last[0]))
        if gap < 1e-6 * self.radius and not lifted:
            return self.points
        share = self.reach(foot if lifted or gap > 2 * self.radius else self.last, foot)
        self.last = foot
        if self.kind == SMOOTH:
            self._smooth(share)
        else:
            self._due = True
            if work:
                self.finish()
        return self.points

    def finish(self):
        if self._due:
            self._due = False
            self._work()

    # ---------------------------------------------------------------- the brushes
    def _work(self):
        clay = self.clay
        t = np.minimum(self.far / self.radius, 1.0)
        if self.kind == SMOOTH:
            self._smooth(falloff(t))
            return
        share = falloff(t, 0.5 if self.kind == FLATTEN else 0.0)
        if self.kind == INFLATE:
            wish = share[:, None] * clay.normals * (self.side * self.strength * HEIGHT * 2 * self.radius)
        elif self.kind == FLATTEN:
            middle, up = self.plane
            # (only what looks the plane's way: a wide ring would lay the sides and the back onto it too)
            share = share * _facing(clay.normals @ up)
            wish = -self.strength * (share * ((clay.spots - middle) @ up))[:, None] * up
        else:
            way = np.where(share[:, None] > 0, self.nearest - clay.spots, 0.0)
            way -= (way * clay.normals).sum(1)[:, None] * clay.normals
            # (what is near the line already comes less: many strokes in one place would lay it on itself)
            gap = np.linalg.norm(way, axis=1)
            wish = (self.side * DRAW * self.strength * share * gap / (gap + CLOSE * self.radius))[:, None] * way
        self._move(share, wish)

    def _move(self, share, wish):
        clay = self.clay
        share, wish = clay.everywhere(share, wish)
        where = (share > 0) & ~clay.stay
        # (Pinch moves the points themselves: asked for on the surface, repeated strokes would cross them)
        self.points = clay.cage.points + (np.where(where[:, None], wish, 0.0) if self.kind == PINCH else
                                          clay.solve(wish, where))  # fmt: skip

    def _plane(self):
        """Flatten's plane: the middle of what is under the ring where the stroke begins."""
        clay = self.clay
        share = falloff(np.minimum(self.far / self.radius, 1.0))
        if not share.any():
            share[clay.corner[clay.first[self.held[3]]:clay.first[self.held[3] + 1]]] = 1.0
        a, b, c = clay.surface[self.held[1]]
        up = np.cross(b - a, c - a)
        for _ in range(3):  # (of what looks the same way as the place under the mouse, not of the sides and the back)
            size = np.linalg.norm(up)
            if size < SMALL:
                raise fc.FormError(tr("There is no side to flatten here: the clay looks every way under this ring."))
            some = share * _facing(clay.normals @ (up / size))
            up = (some[:, None] * clay.normals).sum(0) if some.any() else up
        some = some if some.any() else share
        self.plane = (some[:, None] * clay.spots).sum(0) / some.sum(), up / max(np.linalg.norm(up), SMALL)

    def _ready_to_grab(self):
        """What a pull of 1 mm along X, Y and Z does; the place taken hold of goes exactly along."""
        clay = self.clay
        share = falloff(np.minimum(self.far / self.radius, 1.0))
        place, small, part, _face = self.held
        row, col, val = clay.fine.sums(small)
        # (points on a mirror cannot leave it: how much the place follows is asked of the shares alone)
        alone = clay.solve(np.repeat(share[:, None], 1, axis=1), (share > 0) & ~clay.stay)
        goes = float((part[row] * val * alone[col, 0]).sum())
        if goes < 0.2:
            raise fc.FormError(tr("What is under the brush is frozen. UnFreeze it first.") if clay.stay.any() else
                               tr("The clay cannot follow here: take a larger brush, or press Refine Here."))  # fmt: skip
        self.moves = []
        for k in range(3):
            wish = share[:, None] * np.eye(3)[k]
            shares, wish = clay.everywhere(share, wish)
            self.moves.append(clay.solve(wish, (shares > 0) & ~clay.stay) / goes)

    def pull(self, vector):
        """Grab: the place taken hold of went this far."""
        x, y, z = (self.strength * float(v) for v in vector)
        self.points = self.clay.cage.points + x * self.moves[0] + y * self.moves[1] + z * self.moves[2]
        return self.points

    def _smooth(self, share):
        """Each point half way to the middle of its neighbours, times its share; what the clay bends as a whole
        under the ring stays (a ball does not shrink)."""
        clay = self.clay
        share, _none = clay.everywhere(share, np.zeros((clay.count, 3)))
        share = np.where(clay.stay | (clay.beside_n == 0), 0.0, share)
        if not share.any():
            return
        p, many = self.points, np.maximum(clay.beside_n, 1)[:, None]
        way = _summed(clay.beside_a, p[clay.beside_b] - p[clay.beside_a], clay.count) / many
        plain = np.where(clay.line, 0.0, share)
        if plain.any():
            up = clay._normals(p)
            bend = float((plain * (way * up).sum(1)).sum() / plain.sum())
            way -= np.where(clay.line, 0.0, bend)[:, None] * up
        self.points = p + 0.5 * self.strength * share[:, None] * way

    # ---------------------------------------------------------------- the end
    def moved(self):
        return self.points is not self.clay.cage.points and bool(
            np.abs(self.points - self.clay.cage.points).max(initial=0.0) > 1e-9)  # fmt: skip

    def cage(self):
        """The cage after the stroke (the one from before it when nothing moved)."""
        old = self.clay.cage
        if not self.moved():
            return old
        if not np.isfinite(self.points).all():
            raise fc.FormError(tr("This stroke gives no shape."))
        new = old.copy(self.points)
        if new.symmetry:
            from . import form_symmetry

            new = form_symmetry.settled(old, new)
        return new


def _number(value, what):
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise fc.FormError("%s needs a number." % what) from None  # no-tr
    if not math.isfinite(value):
        raise fc.FormError("%s needs a number." % what)  # no-tr
    return value


# -------------------------------------------------------------------- Refine Here
def too_wide(clay, foot, size):
    """The cage's faces under the ring that are too wide for it."""
    middle = np.add.reduceat(clay.spots[clay.corner], clay.first[:-1], axis=0) / np.diff(clay.first)[:, None]
    ups = np.add.reduceat(clay.normals[clay.corner], clay.first[:-1], axis=0)
    out = []
    for f in np.nonzero(np.linalg.norm(middle - foot[0], axis=1) < size)[0].tolist():
        spots = clay.spots[clay.corner[clay.first[f]:clay.first[f + 1]]]
        within = np.linalg.norm(spots - foot[0], axis=1).min() < size / 2 or f == foot[3]
        if within and float(ups[f] @ ups[foot[3]]) > 0 and clay.wide(f) > size / 2:
            out.append(f)
    return out if foot[3] in out or not out else out + [foot[3]]


def refine(cage, place, size, rounds=8):
    """(the cage with the faces under the ring halved until the brush has room, a sentence). The shape stays: as
    long as the form is small all of it is halved, which is exact everywhere; the last time only the
    faces under the ring."""
    from . import form_modify  # noqa: F401  (its tools are in the registry then)
    from . import form_tools as ft

    before, nearly = len(cage.faces), False
    for _ in range(rounds):
        clay = Clay(cage)
        foot = clay.foot(place)
        if not clay.coarse(foot[3], size):
            break
        many = len(cage.faces)
        if clay.wide(foot[3]) > size * (1 + 1e-6) and 4 * many <= WHOLE and not cage.tees and len(cage.bodies()) == 1:
            faces = list(range(many))
        else:
            faces = too_wide(clay, foot, size) or [foot[3]]
        new, bent = halved(ft, cage, faces)
        if len(new.faces) > MOST:
            raise fc.FormError(tr("The form would get more than {most} faces. Take a larger brush.", most=MOST))
        cage, nearly = new, nearly or bent
    more = len(cage.faces) - before
    if not more:
        return cage, tr("The faces are fine enough here.")
    said = trn("{n} face more.", "{n} faces more.", more)
    return cage, said + " " + tr("The shape changed a little there.") if nearly else said


def halved(ft, cage, faces):
    """(each of the faces in four, whether the shape changed a little). Exact keeps the shape; where it cannot,
    Simple nearly does."""
    try:
        new, after = ft.TOOLS["Subdivide"](cage, {"faces": faces}, _halving(ft, "Exact"))
        if not after.get("note"):
            return new, False
    except fc.FormError:
        pass
    return ft.TOOLS["Subdivide"](cage, {"faces": faces}, _halving(ft, "Simple"))[0], True


def _halving(ft, mode):
    out = {}
    for option in ft.TOOLS["Subdivide"].options:
        if option.kind == "choice" and mode in option.choices:
            out[option.name] = mode
        elif option.kind == "count":
            out[option.name] = 2
    return out


# -------------------------------------------------------------------- one whole stroke, by numbers
def run(cage, kind, path, size, strength=None, by=None, turned=False, times=1, finer=False):
    """(the cage after it, a sentence) of a stroke along `path`, places on the form or near it. by: how far
    Grab pulls. times: how often the stroke is done. finer: Refine Here first where it is too coarse."""
    kind = next((k for k in KINDS if k.lower() == str(kind).lower()), kind)
    strength = STRENGTH.get(kind, 50.0) if strength is None else strength
    path = np.asarray(path, dtype=float).reshape(-1, 3)
    size, notes = _number(size, "The size"), []  # no-tr
    if not len(path) or not np.isfinite(path).all():
        raise fc.FormError("A brush needs a place [x, y, z] on the form, or several for a line.")  # no-tr
    if kind == GRAB:
        if by is None or not np.any(by):
            raise fc.FormError("Grab needs by: how far it pulls, [x, y, z] in mm.")  # no-tr
        if len(path) != 1:
            raise fc.FormError("Grab takes hold of one place.")  # no-tr
    elif by is not None:
        raise fc.FormError("by is for Grab.")  # no-tr
    if finer and size > 0:
        for place in path:
            cage, said = refine(cage, place, size)
            if "more" in said:
                notes.append(said)
    clay = Clay(cage)
    big = float(np.ptp(clay.surface, axis=0).max())
    for _ in range(int(times)):
        feet = [clay.foot(place) for place in path]
        for place, foot in zip(path, feet):
            if np.linalg.norm(place - foot[0]) > 0.35 * big:
                raise fc.FormError("Nothing of the form is near (%s)." % ", ".join("%g" % x for x in place))  # no-tr
        stroke = Stroke(clay, kind, size, strength, feet[0], turned)
        for one, two in zip(feet, feet[1:]):
            for foot in clay.between(one, two, STEP * size / 2):
                why = clay.coarse(foot[3], size)
                if why:
                    raise fc.FormError(why)
                stroke.to(foot, work=False)
        stroke.finish()
        if kind == GRAB:
            stroke.pull(by)
        cage = stroke.cage()
        clay = clay.again(cage)
    return cage, tjoin(" ", notes)
