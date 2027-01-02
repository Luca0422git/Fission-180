# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: the inside of a wall as a form of its own (no Qt, no FreeCAD: numpy only).

Shell moves every face of a part in by the wall's thickness and looks for where the moved faces meet.
OpenCASCADE does that face by face and gives up where a crease runs out into a smooth face, or where many
smooth faces meet at a star point: of 61 random forms (form_solid_search) it hollowed 26, and this 6 more
(2026-12-23; the others bend more tightly than the wall is thick). A form knows more than its faces: the points of its cage. Here a second cage of the same
make is looked for whose surface lies `depth` under the first one's. Each of its points on the surface is
known: `depth` along the normal; under a crease the place that is `depth` from the faces on both sides of it,
and the points round about make room for it (`_moved`). The cage's points follow from those places by one
linear sum. Between the points the distance is measured, and the cage made finer where that is not near
enough.

The lines, corners and faces of the inside are the outside's own, so nothing has to be cut, and it is known
beforehand which face lies under which. Where the form bends more tightly than the wall is thick the inside
would fold: `inside` says so and gives none (Fusion refuses there too)."""

import numpy as np

from . import form_cage as fc
from . import form_check
from . import form_knots
from . import form_patches as fp
from . import form_subdiv as fs
from .i18n import tr

NEAR = 0.01  # mm: how far the wall may be from its thickness somewhere...
SHARE = 0.01  # ... or this much of the thickness (twice that where a finer inside would have too many faces)
MOST = 10000  # faces of the inside at most
ROUGH = 0.1  # of the thickness: a wall further off somewhere is none; one between that and twice NEAR is said
TIGHT = tr("The form bends more tightly than this wall is thick.")
FLAT = 0.02  # the sine of the angle at a face's corner under which it is none
ROOM = 4  # how far beside a crease the points still make room, in times it moves along the face
START = np.array([-25.0, 48.0, -36.0, 16.0, -3.0])  # a cubic's direction at the first of five points of it
FEW = 3000  # places for a first look at the wall
MANY = 400  # faces from which on each is halved once less
DEEP = 3  # how often a face is halved to read how it bends


class Folded(fc.FormError):
    """No inside at this depth: it folds, or one side of it runs into another."""


class Outside:
    """A closed cage made ready: its faces halved `finer` times, where its points stand on the surface, which
    way each face looks there and how it bends. source: the cage's face under each of its faces."""

    def __init__(self, cage, finer=0):
        plain = form_knots.plain(cage)
        self.base, self.source = plain.cage, np.asarray(plain.source)
        while any(len(f) != 4 for f in self.base.faces) or fp.Surface._folded(self.base):
            self._halve()
        for _ in range(finer):
            self._halve()
        self.faces = np.array(self.base.faces, dtype=np.int64)
        self.corner = self.faces.ravel()  # the point at each corner of each face, in the order of Net's sides
        self.size = float(np.ptp(self.base.points, axis=0).max()) or 1.0
        surface = fp.Surface(self.base)
        self.spot = surface.spot
        self.deep = DEEP if len(self.faces) < MANY else DEEP - 1
        self.fine = fs.Refined(self.base, self.deep)
        self.normal = self._normals(surface)
        self._sheets(self._bends())
        self.sharp = np.zeros(len(self.fine.points), dtype=bool)  # points of it on a crease
        for one in self.base.creases:
            self.sharp[self.fine.lines[one]] = True
        self.limit = fs.limit(self.base)
        self._laid = None

    def _halve(self):
        self.base, _weights, below = fs.refine(self.base)
        self.source = self.source[below]

    def _normals(self, surface):
        """The normal at each corner of each face, from its patch (the very one the solid gets)."""
        # along a side the surface is a cubic, and the points of the finer faces on it are five of it or more
        rows = np.array([self.fine.lines[e][:5] + self.fine.lines[e][:-6:-1] for e in self.base.edges()])
        rows = np.concatenate([rows[:, :5], rows[:, 5:]])
        go = np.einsum("p,kpc->kc", START, self.fine.points[rows])  # (which way each edge leaves each end)
        ends = np.array(list(self.base.edges()), dtype=np.int64)
        many = len(self.spot)
        name = np.concatenate([ends[:, 0] * many + ends[:, 1], ends[:, 1] * many + ends[:, 0]])
        order = np.argsort(name)
        u, v = (go[order[np.searchsorted(name[order], (self.faces * many + np.roll(self.faces, way, axis=1)).ravel())]]
                for way in (-1, 1))  # fmt: skip
        out = np.cross(u, v)
        flat = FLAT * np.linalg.norm(u, axis=1) * np.linalg.norm(v, axis=1)
        star = np.zeros(many, dtype=bool)
        star[self.corner[~surface.regular]] = True  # (towards a star point a side is no cubic: its patch says it)
        star = star[self.faces]
        for corner in np.nonzero((star | np.roll(star, 1, axis=1) | np.roll(star, -1, axis=1)).ravel())[0].tolist():
            f, k = divmod(corner, 4)
            p = surface.patch([[4 * f]]).poles
            u, v = ((p[1, 0] - p[0, 0], p[0, 1] - p[0, 0]), (p[-1, 0] - p[-2, 0], p[-1, 1] - p[-1, 0]),
                    (p[-1, -1] - p[-2, -1], p[-1, -1] - p[-1, -2]), (p[1, -1] - p[0, -1], p[0, -1] - p[0, -2]))[k]  # fmt: skip
            out[corner], flat[corner] = np.cross(u, v), FLAT * np.linalg.norm(u) * np.linalg.norm(v)
        # one face alone beside a crease that runs on smoothly: its two sides leave the point in opposite
        # directions and span nothing, but the smallest face there does
        thin = np.nonzero(np.linalg.norm(out, axis=1) <= flat)[0]
        block = 4 ** (self.deep - 1)
        small = self.fine.points[self.fine.quads[thin * block]]  # (four corners each)
        out[thin] = np.cross(small[:, 2] - small[:, 0], small[:, 3] - small[:, 1])
        size = np.linalg.norm(out, axis=1)
        if (size <= 1e-300).any():
            raise Folded(tr("A face of the form comes to a point without a direction."))
        return out / size[:, None]

    def _bends(self):
        """How each face bends at each of its corners: K of z = 1/2 (x, y) K (x, y) over the plane that touches
        it there, as a 3 x 3 matrix (nothing along the normal). Read from the 24 places of the quarter face
        round the corner, with the next terms let go free."""
        block = 4 ** (self.deep - 1)
        places = self.fine.points[self.fine.quads.reshape(len(self.corner), block, 4)].reshape(
            len(self.corner), -1, 3)  # fmt: skip
        n = self.normal
        x = np.cross(n, np.eye(3)[np.argmin(np.abs(n), axis=1)])
        x /= np.linalg.norm(x, axis=1)[:, None]
        y = np.cross(n, x)
        off = places - self.spot[self.corner][:, None]
        a, b, z = (np.einsum("kpc,kc->kp", off, way) for way in (x, y, n))
        wide = np.maximum(np.sqrt(a * a + b * b).max(axis=1), 1e-300)[:, None]
        a, b, z = a / wide, b / wide, z / wide
        rows = np.stack([a * a / 2, a * b, b * b / 2, a**3, a * a * b, a * b * b, b**3], axis=2)
        square = np.einsum("kpi,kpj->kij", rows, rows) + 1e-9 * np.eye(7)
        k = np.linalg.solve(square, np.einsum("kpi,kp->ki", rows, z)[..., None])[..., 0] / wide
        return (np.einsum("k,ki,kj->kij", k[:, 0], x, x) + np.einsum("k,ki,kj->kij", k[:, 2], y, y)
                + np.einsum("k,kij->kij", k[:, 1], np.einsum("ki,kj->kij", x, y) + np.einsum("ki,kj->kij", y, x)))  # fmt: skip

    def _sheets(self, bend):
        """A point on a crease belongs to two smooth pieces of the surface or more, any other to one. sheet: for
        each corner of each face its piece at that point; of_sheet: the point; out, bow: which way the piece
        looks there and how it bends; pairs: pieces next to one another along or across a face."""
        net = fs.Net.of(self.base)
        side = np.nonzero(~net.border)[0]
        across = net.next[net.twin[side]]  # (the same point's corner in the face over that side)
        name = np.arange(len(self.corner))
        while True:
            low = name.copy()
            np.minimum.at(low, side, name[across])
            np.minimum.at(low, across, name[side])
            if (low == name).all():
                break
            name = low
        first, self.sheet = np.unique(name, return_inverse=True)
        self.of_sheet = self.corner[first]
        many = np.bincount(self.sheet)
        out, bow = np.zeros((len(first), 3)), np.zeros((len(first), 3, 3))
        np.add.at(out, self.sheet, self.normal)
        np.add.at(bow, self.sheet, bend)
        self.out = out / np.linalg.norm(out, axis=1)[:, None]
        self.bow = bow / many[:, None, None]
        corner = self.sheet.reshape(-1, 4)
        self.pairs = _pairs(corner)
        self.creased = np.bincount(self.of_sheet, minlength=len(self.spot)) > 1
        self._lines()

    def _lines(self):
        """The points in the middle of a crease, which can slide along it (line; tangent: the way), and their
        neighbours on it, each both ways round (ends)."""
        count = len(self.spot)
        spread, whole = np.zeros((count, 3, 3)), np.zeros(count, dtype=np.int64)
        np.add.at(spread, self.of_sheet, np.einsum("ki,kj->kij", self.out, self.out))
        value, way = np.linalg.eigh(spread)
        sharp = np.array(list(self.base.creases), dtype=np.int64).reshape(-1, 2)
        np.add.at(whole, sharp.ravel(), 1)
        sheets = np.bincount(self.of_sheet, minlength=count)
        self.line = (whole == 2) & (sheets == 2) & (value[:, 0] < 1e-3) & (value[:, 1] > 1e-3)
        self.tangent = way[:, :, 0]
        ends = np.concatenate([sharp, sharp[:, ::-1]])
        self.ends = ends[self.line[ends[:, 0]] & self.creased[ends[:, 1]]]

    # ---------------------------------------------------------------- the places of the inside
    def _moved(self, depth, still):
        """Each point's place `depth` under every face round it. still: faces that stay in their plane (an
        opening): there the place slides along the plane."""
        flat = np.zeros(len(self.out), dtype=bool)
        flat[self.sheet[np.repeat(still, 4)]] = True
        want = np.where(flat, 0.0, -depth)
        move = self._settled(np.zeros_like(self.spot), want, flat, 12)
        if not self.creased.any():
            return self.spot + move
        for _ in range(3):
            move = self._settled(self._room(self._along(move)), want, flat, 8)
        return self.spot + self._settled(move, want, flat, 30)

    def _settled(self, move, want, flat, rounds):
        """`move` changed by as little as it takes to have each point at its distance from its faces."""
        count, mine = len(self.spot), self.of_sheet
        bow = np.where(flat[:, None, None], 0.0, self.bow)
        for turn in range(rounds):
            at = self.spot + move
            if turn % 4 == 0:
                near = self._nearest_sheet(at[mine])
            n, bend, d = self.out[near], bow[near], at[mine] - self.spot[mine[near]]
            z = np.einsum("ki,ki->k", d, n)
            along = d - z[:, None] * n
            # the distance from a face that bends away: exact for a ball and a cylinder
            here = np.eye(3) - z[:, None, None] * bend
            if (np.linalg.det(here) <= 1e-6).any():
                raise Folded(TIGHT)
            seen = np.linalg.solve(here, along[..., None])[..., 0]
            off = want - (z - 0.5 * np.einsum("ki,kij,kj->k", along, bend, seen))
            n = n - np.einsum("kij,kj->ki", bend, seen)
            n /= np.linalg.norm(n, axis=1)[:, None]
            square, total = np.zeros((count, 3, 3)), np.zeros((count, 3))
            np.add.at(square, mine, np.einsum("ki,kj->kij", n, n))
            np.add.at(total, mine, n * off[:, None])
            value, way = np.linalg.eigh(square)
            good = value > 1e-6 * value[:, 2:]
            part = np.einsum("kji,kj->ki", way, total)
            step = np.einsum("kij,kj->ki", way, np.where(good, part / np.where(good, value, 1.0), 0.0))
            move = move + step
            if np.abs(step).max() < 1e-13 * self.size:
                break
        return move

    def _nearest_sheet(self, places):
        """For each sheet's place the sheet of the same smooth piece whose point is nearest."""
        return _walk(self.pairs, self.spot[self.of_sheet], places, np.arange(len(self.out)))

    def _along(self, move):
        """The points on a crease go along with its ends, each like its two neighbours and less with every step
        away: where the sides lean, a short edge's ends slide a good way along it, and one moved over the middle."""
        a, b = self.ends.T
        if not len(a) or not (~self.line[b]).any():
            return move
        count = len(move)
        way = self.spot[b] - self.spot[a]
        step = np.maximum(np.linalg.norm(way, axis=1), 1e-300)
        way = way / step[:, None]
        slid = np.where(self.line[b], 0.0, np.einsum("ki,ki->k", move[b], way))[:, None] * way
        reach = ROOM * float(np.linalg.norm(slid, axis=1).max()) + 1e-9 * self.size
        share = 1.0 / step**2
        many = np.bincount(a, share + 1.0 / reach**2, minlength=count)
        inner = self.line[b]
        rest = np.stack([np.bincount(a, share * slid[:, k], minlength=count) for k in range(3)], 1)
        value = _spread(a[inner], b[inner], share[inner], many, rest)
        free = np.unique(a)
        t = self.tangent[free]
        out = move.copy()
        out[free] += np.einsum("ki,ki->k", value[free] - move[free], t)[:, None] * t
        return out

    def _room(self, move):
        """The points beside a crease go along with it, each like its neighbours and less with every step away:
        else those nearer to it than the wall is thick would end up behind it."""
        mine, held = self.of_sheet, self.creased[self.of_sheet]
        slide = move[mine] - np.einsum("ki,ki->k", move[mine], self.out)[:, None] * self.out
        a, b = self.pairs[~held[self.pairs[:, 0]]].T
        step = np.maximum(np.linalg.norm(self.spot[mine[a]] - self.spot[mine[b]], axis=1), 1e-9 * self.size)
        reach = ROOM * float(np.linalg.norm(slide[held], axis=1).max()) + 1e-9 * self.size
        # (a near neighbour counts for more: across a narrow strip the points spread evenly, however long its
        # faces are)
        share = 1.0 / step**2
        many = np.bincount(a, share + 1.0 / reach**2, minlength=len(mine))
        fast = held[b]
        rest = np.stack([np.bincount(a[fast], share[fast] * slide[b[fast], k], minlength=len(mine)) for k in range(3)], 1)
        value = np.where(held[:, None], slide, _spread(a[~fast], b[~fast], share[~fast], many, rest))
        value -= np.einsum("ki,ki->k", value, self.out)[:, None] * self.out
        out = move.copy()
        up = np.einsum("ki,ki->k", move[mine], self.out)[:, None] * self.out
        out[mine[~held]] = (up + value)[~held]
        return out

    def _cage(self, places):
        """The cage whose points stand on the surface at `places`: the sum turned round, by conjugate gradients
        on its square (some cages have a pattern of points that moves no place at all, a plain box's eight
        corners in and out by turns: it stays as it was)."""
        one, count = self.limit, len(places)

        def back(v):
            return np.stack([np.bincount(one.col, one.val * v[one.row, k], minlength=count) for k in range(3)], 1)

        points = self.base.points + places - self.spot
        off = places - one(points)
        way = down = back(off)
        length = float((down * down).sum())
        for _ in range(400):
            if np.abs(off).max() < 1e-13 * self.size or length == 0.0:
                break
            across = one(way)
            step = length / float((across * across).sum())
            points = points + step * way
            off = off - step * across
            down = back(off)
            length, before = float((down * down).sum()), length
            way = down + length / before * way
        if np.abs(places - one(points)).max() > 1e-9 * self.size:
            raise Folded(tr("No smooth inside was found for this form."))
        return self.base.copy(points)

    # ---------------------------------------------------------------- is it right
    def _lay(self, still):
        """The small faces under a wall and how they lie (_round): the same for every thickness, kept for one opening."""
        name = still.tobytes()
        if self._laid is None or self._laid[0] != name:
            quads = self.fine.quads[~still[self.fine.source]]
            self._laid = name, quads, _round(quads, len(self.fine.points))
        return self._laid[1:]

    def off(self, inner, depth, still, most=0):
        """How far the wall is from being `depth` thick, at the worst of places all over the inside (most: of
        about so many). The faces of an opening do not count. Raises Folded where the inside looks the other way."""
        made, points = self.fine, self.fine.places(inner.points)
        quads, lay = self._lay(still)
        a, b = (np.cross(p[quads[:, 2]] - p[quads[:, 0]], p[quads[:, 3]] - p[quads[:, 1]])
                for p in (made.points, points))  # fmt: skip
        turned = np.einsum("ij,ij->i", a, b) <= 0.05 * np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1)
        if turned.any():
            raise Folded(TIGHT)
        used = np.unique(quads)
        used = used[:: max(1, len(used) // most)] if most else used
        far, at = _nearest(made.points, lay, points[used], used)
        # (under the bottom of a sharp valley the wall is thicker, as in every sharp shell)
        smooth = far[~self.sharp[at]]
        self.span = float(far.min()), max(float(smooth.max(initial=0.0)), abs(depth))
        return max(abs(depth) - self.span[0], self.span[1] - abs(depth))

    def inside(self, depth, still):
        """The cage of the inside. Raises Folded."""
        return self._cage(self._moved(depth, still))


def _spread(a, b, share, many, rest):
    """The values v with many * v = rest + the sum of share * v[b] over the pairs (a, b), which are there both
    ways round: by conjugate gradients. many 0: 0."""
    count, there = len(many), many > 0
    scale = np.where(there, 1.0 / np.sqrt(np.where(there, many, 1.0)), 0.0)[:, None]
    weight = share * scale[a, 0] * scale[b, 0]
    value, off = np.zeros_like(rest), rest * scale
    way, length = off.copy(), float((off * off).sum())
    enough = 1e-20 * length
    for _ in range(500):
        if length <= enough:
            break
        across = way - np.stack([np.bincount(a, weight * way[b, k], minlength=count) for k in range(3)], 1)
        step = length / float((way * across).sum())
        value, off = value + step * way, off - step * across
        length, before = float((off * off).sum()), length
        way = off + length / before * way
    return value * scale


def _pairs(quads):
    """Which corners share a face: both ways round, in order, each once."""
    wide = int(quads.max()) + 1
    names = np.unique(np.concatenate([quads[:, i] * wide + quads[:, j] for i in range(4) for j in range(4) if i != j]))
    return np.stack([names // wide, names % wide], axis=1)


def _walk(pairs, points, places, start):
    """For each place the nearest of `points`: from the one `start` says to its nearest neighbour (pairs, both
    ways round and in order) as long as that is nearer."""
    first = np.searchsorted(pairs[:, 0], np.arange(len(points) + 1))
    table = np.repeat(np.arange(len(points))[:, None], int(np.diff(first).max()) + 1, axis=1)
    table[pairs[:, 0], np.arange(len(pairs)) - first[pairs[:, 0]] + 1] = pairs[:, 1]
    at, todo = start.copy(), np.arange(len(places))
    for _ in range(200):
        row = table[at[todo]]
        far = np.linalg.norm(points[row] - places[todo][:, None], axis=2)
        best = np.argmin(far, axis=1)
        on = best > 0
        at[todo[on]] = row[on, best[on]]
        todo = todo[on]
        if not len(todo):
            break
    return at


def _round(quads, count):
    """What _nearest asks of small faces: which corners share one, and the triangles round each point."""
    corner = np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]], quads[:, [1, 2, 3]], quads[:, [0, 1, 3]]])
    name = np.repeat(np.arange(len(corner)), 3)
    order = np.argsort(corner.ravel(), kind="stable")
    on, name = corner.ravel()[order], name[order]
    return _pairs(quads), corner, name, np.searchsorted(on, np.arange(count + 1))


def _nearest(points, lay, places, start):
    """(the distance of each place from the small faces, the point of theirs it is nearest to), looked for from
    the point `start` on. lay: _round of the faces."""
    pairs, corner, name, first = lay
    at = _walk(pairs, points, places, start)
    # the triangles round the point found
    many = first[at + 1] - first[at]
    who = np.repeat(np.arange(len(places)), many)
    which = name[np.repeat(first[at] - np.cumsum(many) + many, many) + np.arange(many.sum())]
    far = _to_triangles(places[who], points[corner[which]])
    out = np.full(len(places), np.inf)
    np.minimum.at(out, who, far)
    return out, at


def _to_triangles(place, corner):
    """The distance of each place from its triangle."""
    a, u, v = corner[:, 0], corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]

    def dot(x, y):
        return np.einsum("ij,ij->i", x, y)

    best = np.full(len(place), np.inf)
    for one, way in ((a, u), (a, v), (a + u, v - u)):  # its sides
        t = np.clip(dot(place - one, way) / np.maximum(dot(way, way), 1e-300), 0, 1)
        best = np.minimum(best, np.linalg.norm(place - one - t[:, None] * way, axis=1))
    normal = np.cross(u, v)
    whole = np.maximum(dot(normal, normal), 1e-300)
    x, y = dot(np.cross(place - a, v), normal) / whole, dot(np.cross(u, place - a), normal) / whole
    within = (x >= 0) & (y >= 0) & (x + y <= 1)
    return np.where(within, np.minimum(best, np.abs(dot(place - a, normal)) / np.sqrt(whole)), best)


class Walls:
    """The insides of one closed form, for any wall (a depth below 0: a form round it instead)."""

    def __init__(self, cage):
        self.cage, self._ready, self._made, self._spans = cage, [], {}, {}

    def outside(self, finer=0):
        while len(self._ready) <= finer:
            self._ready.append(Outside(self.cage, len(self._ready)))
        return self._ready[finer]

    def halved(self, faces):
        """Into how many a side of the form's faces is cut in an inside of so many faces."""
        return max(1, round((faces / len(self.outside(0).faces)) ** 0.5))

    def goes(self, depth, opening=()):
        """A quick look: does the inside fold? (How even the wall is stays open.)"""
        try:
            one = self.outside(1)
            still = np.isin(one.source, list(opening))
            one.off(one.inside(depth, still), depth, still, FEW)
            return True
        except Folded:
            return False

    def uneven(self, depth, opening=()):
        """(the thinnest, the thickest) of a wall inside() made that is not everywhere near enough, or None."""
        return self._spans.get((depth, frozenset(opening)))

    def inside(self, depth, opening=()):
        """(the inside's cage, the form's face under each of its faces) for a wall `depth` mm thick. opening:
        faces of the form that are flat and are taken away: their part of the inside lies in the same plane.
        Raises Folded."""
        key = (depth, frozenset(opening))
        if key not in self._made:
            try:
                answer = self._inside(depth, key[1])
            except Folded as exc:
                answer = exc
            self._made = {**dict(list(self._made.items())[-3:]), key: answer}
        if isinstance(self._made[key], Folded):
            raise self._made[key]
        return self._made[key]

    def _inside(self, depth, opening):
        near, fold, best, one = max(NEAR, SHARE * abs(depth)), None, None, None
        for finer in range(4):
            if finer and 4 * len(one.faces) > MOST:
                break
            one = self.outside(finer)
            still = np.isin(one.source, list(opening))
            try:
                inner = one.inside(depth, still)
                off = one.off(inner, depth, still, FEW)
                if off <= near:
                    off = one.off(inner, depth, still)
            except Folded as exc:  # (a coarse inside may wave where a finer one does not)
                if fold is not None:
                    raise
                fold = exc
                continue
            fold = None
            if best is None or off < best[0]:
                best = off, inner, one, still
            if off <= near:
                break
        if best is None:
            raise fold
        off, inner, one, still = best
        if off > near:  # (looked at in few places only)
            off = one.off(inner, depth, still)
        if off > max(2 * near, ROUGH * abs(depth)):
            raise Folded(tr("The wall would come out {distance} mm uneven.", distance="%.2g" % off))
        if off > 2 * near:
            self._spans[depth, opening] = one.span
        if form_check.note(inner):
            raise Folded(tr("The walls run into each other."))
        return inner, one.source
