# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > Symmetry: what is done to one part of a form happens to its partners (numpy only).

A cage's `symmetry` is a list of plain entries, in the form's own coordinates:
    {"kind": "mirror", "origin": [x, y, z], "normal": [x, y, z]}
    {"kind": "circular", "origin": [x, y, z], "axis": [x, y, z], "count": n}
with "on": [[x, y, z], ...], a point of each body it belongs to (the point nearest to it tells the body:
a visit's cage holds several, each with a symmetry of its own), and, on the first of a body's,
"isolated": [[x, y, z], ...]: the places of the points Isolate Symmetry took out. No point numbers are kept, since every tool may number the points anew: which point is
whose partner is read from the cage itself (Partners), face by face, so that two points at the
same place on both sides of an unwelded edge are not mixed up.

apply(tool, cage, picks, numbers) is what makes a tool symmetrical:
* A tool that moves points, creases, holds or freezes: it is run once, on what was picked, and what
  it did is done to every partner, turned or mirrored.
* A tool that makes new points or faces: it is run on the picks and all their partners at once. When
  a number of it is a direction or a place it is run once for each partner with that number turned,
  and each point is taken from the run it belongs to.
Points on the mirror itself (or on the axis) stay on it."""

import itertools
import math

import numpy as np

from . import form_cage as fc, form_create
from .i18n import tr

FormError = fc.FormError


class Uneven(FormError):
    """A tool's answer that cannot be made the same way on every side."""
NEAR = 1e-6  # of the form's size: partners' places differ by less
MOST = 400  # alike parts in all


# -------------------------------------------------------------------- the moves
def mirror(origin, normal):
    n = form_create._unit(normal)
    out = np.eye(4)
    out[:3, :3] -= 2.0 * np.outer(n, n)
    out[:3, 3] = 2.0 * float(np.asarray(origin, dtype=float) @ n) * n
    return out


def turn(origin, axis, angle):
    out, origin = np.eye(4), np.asarray(origin, dtype=float)
    out[:3, :3] = form_create.turn_about(axis, angle)
    out[:3, 3] = origin - out[:3, :3] @ origin
    return out


def moves(symmetry):
    """All moves that take the form to itself, as 4 x 4 matrices, the first one doing nothing."""
    ways = []
    for entry in symmetry:
        if entry.get("kind") == "mirror":
            ways.append(mirror(entry["origin"], entry["normal"]))
        elif entry.get("kind") == "circular":
            ways.append(turn(entry["origin"], entry["axis"], 2 * math.pi / int(entry["count"])))
    out, seen, todo = [np.eye(4)], {_key(np.eye(4))}, [np.eye(4)]
    while todo:
        one = todo.pop(0)
        for way in ways:
            new = way @ one
            if _key(new) not in seen:
                seen.add(_key(new))
                out.append(new)
                todo.append(new)
                if len(out) > MOST:
                    raise FormError(tr("These symmetries do not fit together: clear one of them."))
    return out


def _key(matrix):
    return tuple((np.round(matrix[:3], 5) + 0.0).ravel().tolist())


def moved(matrix, points):
    return np.asarray(points, dtype=float) @ matrix[:3, :3].T + matrix[:3, 3]


def _tolerance(cage):
    return NEAR * max(float(np.ptp(cage.points, axis=0).max()) if len(cage.points) else 0.0, 1e-3)


class Cluster:
    """The bodies that share symmetries: entries (their numbers in cage.symmetry), points, faces."""

    def __init__(self, cage, entries, points, faces):
        self.entries, self.points, self.faces = sorted(entries), points, faces
        self.group = moves([cage.symmetry[k] for k in self.entries])

    def others(self, cage):
        return set(range(len(cage.points))) - self.points


def clusters(cage):
    """[Cluster]: a form without symmetry has none; bodies without one are in none."""
    if not cage.symmetry or not cage.faces:
        return []
    pieces = cage.bodies()
    corners = [{i for f in piece for i in cage.faces[f]} for piece in pieces]
    if len(pieces) == 1:
        whole = corners[0] | set(cage.tees)
        return [Cluster(cage, _its_own(cage), whole, set(pieces[0]))]
    home = {i: k for k, there in enumerate(corners) for i in there}
    groups = []
    for number, entry in enumerate(cage.symmetry):
        mine = set(range(len(pieces)))
        if entry.get("on"):
            places = np.array(entry["on"], dtype=float)
            far = ((cage.points[None] - places[:, None]) ** 2).sum(axis=2)
            mine = {home[int(i)] for i in far.argmin(axis=1) if int(i) in home}
        entries = {number}
        for other in [g for g in groups if g[1] & mine]:
            groups.remove(other)
            entries |= other[0]
            mine |= other[1]
        groups.append((entries, mine))
    return [Cluster(cage, entries, set().union(*(corners[k] for k in mine)),
                    {f for k in mine for f in pieces[k]}) for entries, mine in groups if mine]  # fmt: skip


def _its_own(cage):
    """The entries of a form that is one body: a body taken out of a visit may still bring those of the
    others along (form_tools.part). Its own are noted with a point of it, or else fit it."""
    every = list(range(len(cage.symmetry)))
    noted = [k for k in every if cage.symmetry[k].get("on")]
    if len(every) == 1 or not noted:
        return every
    near = 0.01 * _tolerance(cage)
    here = [k for k in noted if (np.linalg.norm(
        cage.points[:, None] - np.array(cage.symmetry[k]["on"], dtype=float)[None], axis=2) < near).any()]  # fmt: skip
    if here:
        return here + [k for k in every if k not in noted]
    whole = [set(range(len(cage.points))), set(range(len(cage.faces)))]
    fit = [k for k in every if not _alone(cage, Cluster(cage, [k], *whole))]
    return fit or every


def settled(start, cage):
    """`cage` is `start` with other places for its points (a drag): the symmetries' notes of which body
    they belong to go along."""
    if start.symmetry and len(start.symmetry) == len(cage.symmetry):
        cage = cage.copy()
        for old, new in zip(start.symmetry, cage.symmetry):
            if old.get("on"):
                places = np.array(old["on"], dtype=float)
                far = ((start.points[None] - places[:, None]) ** 2).sum(axis=2)
                new["on"] = cage.points[far.argmin(axis=1)].tolist()
    return cage


def _settle(cage, old=None, cluster=None):
    """Notes a point of each body on its symmetries (changes `cage`). old, cluster: the form before a
    tool that changed its faces: its bodies are those that kept most of its points."""
    if old is None:
        for one in clusters(cage):
            on = [cage.points[min(i for f in piece for i in cage.faces[f])].tolist()
                  for piece in cage.bodies() if set(piece) & one.faces]  # fmt: skip
            for k in one.entries:
                cage.symmetry[k]["on"] = on
        return cage
    there = {tuple(p) for p in np.round(old.points[sorted(cluster.points)], 6).tolist()}
    rest = {tuple(p) for p in np.round(old.points[sorted(cluster.others(old))], 6).tolist()}
    on = []
    for piece in cage.bodies():
        spots = sorted({i for f in piece for i in cage.faces[f]})
        keys = [tuple(p) for p in np.round(cage.points[spots], 6).tolist()]
        mine = [k in there for k in keys]
        if any(mine) or not any(k in rest for k in keys):
            on.append(cage.points[spots[mine.index(True) if any(mine) else 0]].tolist())
    for k in cluster.entries:
        if on and k < len(cage.symmetry):
            cage.symmetry[k]["on"] = on
    return cage


def isolated(cage, near=None, entries=None):
    """The numbers of the points taken out of the symmetry."""
    places = [p for k, entry in enumerate(cage.symmetry) if entries is None or k in entries
              for p in entry.get("isolated", ())]  # fmt: skip
    if not places or not len(cage.points):
        return set()
    far = np.linalg.norm(cage.points[None] - np.array(places, dtype=float)[:, None], axis=2)
    return {int(i) for i in np.nonzero((far < (near or _tolerance(cage))).any(axis=0))[0]}


# -------------------------------------------------------------------- who is whose partner
class Partners:
    """points[g][i], faces[g][f]: the partner of a point and of a face under move g (-1: none)."""

    def __init__(self, cage, cluster=None, near=None, places=None, out=None):
        """cluster: which bodies' symmetry (else the only one's). places: one array of places for each
        move (what apply's runs gave); else the cage's own. out: points left out."""
        if cluster is None:
            found = clusters(cage)
            if len(found) > 1:
                raise ValueError("several bodies with a symmetry: name one")  # no-tr
            cluster = found[0] if found else Cluster(cage, (), set(range(len(cage.points))), set())
        self.cage, self.cluster, self.moves = cage, cluster, cluster.group
        near = near or _tolerance(cage)
        out = isolated(cage, near, cluster.entries) | cluster.others(cage) if out is None else out
        self.isolated = out
        base = cage.points if places is None else places[0]
        n, m = len(base), len(cage.faces)
        self.points = np.full((len(self.moves), n), -1, dtype=np.int64)
        self.faces = np.full((len(self.moves), m), -1, dtype=np.int64)
        self.points[0], self.faces[0] = np.arange(n), np.arange(m)
        for g in range(1, len(self.moves)):
            self._match(g, moved(self.moves[g], base), base if places is None else places[g], near)
        if out:
            gone = np.array(sorted(out))
            self.points[1:, gone] = -1
            self.points[1:][np.isin(self.points[1:], gone)] = -1

    def _match(self, g, want, have, near):
        spot, there = _spots(have, near)
        target = _nearest(want, there, near)  # (the spot each point goes to)
        back = np.linalg.det(self.moves[g][:3, :3]) < 0
        at = {}
        for f, face in enumerate(self.cage.faces):
            at.setdefault(_ring([int(spot[i]) for i in face])[0], []).append(f)
        points, faces = self.points[g], self.faces[g]
        for f, face in enumerate(self.cage.faces):
            goes = [int(target[i]) for i in face]
            if min(goes) < 0:
                continue
            way = face[::-1] if back else face
            key, shift = _ring(goes[::-1] if back else goes)
            for other in at.get(key, ()):
                there_, shift2 = self.cage.faces[other], 0
                shift2 = _ring([int(spot[i]) for i in there_])[1]
                faces[f] = other
                k = len(face)
                for i in range(k):
                    points[way[(i + shift) % k]] = there_[(i + shift2) % k]
                break
        # points whose faces have no partner (a neighbour was changed): by their place alone
        first = {}
        for i in range(len(have)):
            first.setdefault(int(spot[i]), []).append(i)
        for i in np.nonzero(points < 0)[0]:
            same = first.get(int(target[i]), ())
            if len(same) == 1:
                points[i] = same[0]

    def alone(self):
        """The points without a partner under some move, the isolated ones left out."""
        return {int(i) for i in np.nonzero((self.points < 0).any(axis=0))[0]} - self.isolated

    def picks(self, picks):
        """The picks and all their partners, in the picks' own order, each once."""
        n = len(self.moves)
        points = lambda i: [i] + [int(self.points[g][i]) for g in range(1, n)]  # noqa: E731
        out = {}
        for kind, picked in (picks or {}).items():
            if kind == "points":
                rows = [points(int(i)) for i in picked]
            elif kind == "faces":
                rows = []
                for f in picked:
                    held = set(self.cage.faces[f]) <= self.isolated
                    rows.append(
                        [f] + ([] if held else [int(self.faces[g][f]) for g in range(1, n)])
                    )
            elif kind == "bodies":
                out[kind] = list(picked)
                whole = {f: tuple(sorted(piece)) for piece in self.cage.bodies() for f in piece}
                seen = {whole[body[0]] for body in picked if len(body)}
                for g in range(1, n):
                    for body in picked:
                        f = int(self.faces[g][body[0]]) if len(body) else -1
                        if f >= 0 and whole[f] not in seen:
                            seen.add(whole[f])
                            out[kind].append(list(whole[f]))
                continue
            elif kind == "edges":
                rows = []
                for a, b in picked:
                    pairs = zip(points(int(a)), points(int(b)))
                    rows.append([fc.edge(p, q) if p >= 0 and q >= 0 else -1 for p, q in pairs])
            else:
                out[kind] = picked
                continue
            seen, new = set(), []
            for g in range(n):
                for row in rows:
                    if g < len(row) and row[g] != -1 and row[g] not in seen:
                        seen.add(row[g])
                        new.append(row[g])
            out[kind] = new
        return out


def _ring(numbers):
    """(the ring of numbers begun at its smallest, where that was): the same for every start."""
    k = len(numbers)
    best = min(range(k), key=lambda s: numbers[s:] + numbers[:s])
    return tuple(numbers[best:] + numbers[:best]), best


def _spots(points, near):
    """(for each point the number of its spot, the spots): points nearer than `near` share one."""
    n = len(points)
    spot, there = np.full(n, -1, dtype=np.int64), []
    cells = {}
    size = near * 4.0
    for i, p in enumerate(points.tolist()):
        key = tuple(math.floor(x / size) for x in p)
        for step in _AROUND:
            for s in cells.get((key[0] + step[0], key[1] + step[1], key[2] + step[2]), ()):
                q = there[s]
                if abs(q[0] - p[0]) < near and abs(q[1] - p[1]) < near and abs(q[2] - p[2]) < near:
                    spot[i] = s
                    break
            if spot[i] >= 0:
                break
        else:
            spot[i] = len(there)
            cells.setdefault(key, []).append(len(there))
            there.append(p)
    return spot, np.array(there, dtype=float).reshape(-1, 3)


_AROUND = sorted(itertools.product((-1, 0, 1), repeat=3), key=lambda s: sum(map(abs, s)))


def _nearest(points, there, near):
    """For each point the nearest of `there` within `near`, or -1."""
    out = np.empty(len(points), dtype=np.int64)
    for k in range(0, len(points), 512):
        part = points[k : k + 512]
        far = ((part[:, None] - there[None]) ** 2).sum(axis=2)
        best = far.argmin(axis=1)
        out[k : k + 512] = np.where(far[np.arange(len(part)), best] < near * near * 4, best, -1)
    return out


def _inward(cage, points):
    """The points a little nearer to their neighbours: tells apart points at one place on the mirror or
    the axis that belong to different sides."""
    total, count = np.zeros_like(points), np.zeros(len(points))
    pairs = np.array(list(cage.edges()), dtype=np.int64).reshape(-1, 2)
    for a, b in (pairs.T, pairs.T[::-1]):
        np.add.at(total, a, points[b])
        np.add.at(count, a, 1)
    count = np.maximum(count, 1)[:, None]
    return 0.9 * points + 0.1 * total / count


# -------------------------------------------------------------------- points that move
class Drag:
    """Partners worked out once: places(points) gives the whole form's places when the person's own
    points have moved to `points` (every point of the cage, in its order). Quick: a drag calls it.
    """

    def __init__(self, cage, partners=None):
        self.partners = partners or Partners(cage)
        self.start, self.group = cage.points, self.partners.moves
        self.stood = _inward(cage, cage.points)
        self.near = _tolerance(cage) * 1e-3
        table = self.partners.points
        self.back = []  # table of the partner under the move that undoes move g
        inverses = [np.linalg.inv(g) for g in self.group]
        keys = {_key(g): i for i, g in enumerate(self.group)}
        self.undo = [keys.get(_key(m), 0) for m in inverses]
        self.table = table

    def places(self, points, leader=None):
        """leader: a point (number) of the side that leads where both sides were moved."""
        points = np.asarray(points, dtype=float)
        if len(self.group) == 1:
            return points.copy()
        change = points - self.start
        mine = (abs(change) > self.near).any(axis=1)
        if not mine.any():
            return points.copy()
        n = len(points)
        if leader is None:
            leader = int(np.argmax(np.abs(change).max(axis=1)))
        middle = self.stood[leader]
        # the candidates for point i: what its partner p = back(i) under g did, taken over by g
        cost = np.full((len(self.group), n), np.inf)
        made = np.zeros((len(self.group), n, 3))
        for g, way in enumerate(self.group):
            source = self.table[self.undo[g]] if g else np.arange(n)
            ok = source >= 0
            ok[ok] &= mine[source[ok]]
            if not ok.any():
                continue
            p = source[ok]
            cost[g, ok] = np.linalg.norm(self.stood[p] - middle, axis=1)
            made[g, ok] = change[p] @ way[:3, :3].T
        least = cost.min(axis=0)
        slack = 1e-6 * (1.0 + float(np.ptp(self.start, axis=0).max()))
        best = (cost <= least + slack) & np.isfinite(cost)
        count = best.sum(axis=0)
        total = (made * best[:, :, None]).sum(axis=0)
        some = count > 0
        out = self.start.copy()
        out[some] += total[some] / count[some, None]
        return out


def level(cage, partners=None):
    """The cage with every partner exactly where its partner's move puts it (the mean of all)."""
    partners = partners or Partners(cage)
    if len(partners.moves) == 1:
        return cage
    total, count = cage.points.copy(), np.ones(len(cage.points))
    for g in range(1, len(partners.moves)):
        there = partners.points[g]
        ok = there >= 0
        back = np.linalg.inv(partners.moves[g])
        total[ok] += moved(back, cage.points[there[ok]])
        count[ok] += 1
    return cage.copy(total / count[:, None])


# -------------------------------------------------------------------- tools on every partner
def _result(made):
    return made if isinstance(made, tuple) else (made, None)


def _turned_numbers(numbers, matrix, vectors, places, matrices):
    if not isinstance(numbers, dict):
        return numbers
    out = dict(numbers)
    for name in vectors:
        if out.get(name) is not None:
            out[name] = (np.asarray(out[name], dtype=float) @ matrix[:3, :3].T).tolist()
    for name in places:
        if out.get(name) is not None:
            out[name] = moved(matrix, out[name]).tolist()
    for name in matrices:
        if out.get(name) is not None:
            out[name] = (
                matrix @ np.asarray(out[name], dtype=float) @ np.linalg.inv(matrix)
            ).tolist()
    return out


def apply(tool, cage, picks, numbers=None, vectors=(), places=(), matrices=()):
    """(Cage, picks after) of `tool(cage, picks, numbers) -> Cage or (Cage, picks)` done to the picks
    and to all their partners. vectors, places, matrices: the names in `numbers` (a dict) that are a
    direction, a place, a 4 x 4 move: they are turned with the partner. The picks after are those of
    the person's own part and its partners'."""
    found = clusters(cage)
    if not found:
        return _result(tool(cage, picks, numbers))
    first, after = _result(tool(cage, picks, numbers))
    if first.faces == cage.faces and len(first.points) == len(cage.points):
        cleared = len(first.symmetry) != len(cage.symmetry)
        for one in () if cleared else found:
            first = _same_faces(cage, first, Partners(cage, one), picks)
        return first, after
    touched = [one for one in found if _touches(cage, picks, one)]
    if not touched:
        return first, after
    if len(touched) == 1:
        return _new_faces(tool, cage, Partners(cage, touched[0]), picks, numbers,
                          vectors, places, matrices)  # fmt: skip
    # bodies with different symmetries in one go: what still is alike afterwards keeps its own
    for one in touched:
        picks = Partners(cage, one).picks(picks)
    made, after = _result(tool(cage, picks, numbers))
    made = made.copy()
    for one in touched:
        _settle(made, cage, one)
    kept = {k for one in clusters(made) if not _alone(made, one) for k in one.entries}
    made.symmetry = [s for k, s in enumerate(made.symmetry) if k in kept]
    return made, after


def _alone(cage, cluster):
    try:
        return Partners(cage, cluster).alone()
    except FormError:
        return {0}


def _touches(cage, picks, cluster):
    picks = picks or {}
    return bool(set(picks.get("points", ())) & cluster.points
                or {i for e in picks.get("edges", ()) for i in e} & cluster.points
                or set(picks.get("faces", ())) & cluster.faces
                or {f for body in picks.get("bodies", ()) for f in body} & cluster.faces)  # fmt: skip


def _same_faces(cage, first, partners, picks):
    group, table = partners.moves, partners.points
    leader = _leader(cage, picks, partners.cluster.points)
    out = first.copy(Drag(cage, partners).places(first.points, leader))
    for name in ("corners", "frozen"):
        old, new = getattr(cage, name), getattr(first, name)
        for i in old ^ new:
            for g in range(1, len(group)):
                j = int(table[g][i])
                if j >= 0:
                    (getattr(out, name).add if i in new else getattr(out, name).discard)(j)
    for a, b in cage.creases ^ first.creases:
        for g in range(1, len(group)):
            p, q = int(table[g][a]), int(table[g][b])
            if p >= 0 and q >= 0:
                (out.creases.add if (a, b) in first.creases else out.creases.discard)(fc.edge(p, q))
    _isolate(out, partners.isolated & partners.cluster.points, partners.cluster.entries)
    out = level(out, Partners(out, partners.cluster, out=partners.isolated))
    return _settle(out, *(() if len(cage.bodies()) == 1 else (_Now(cage, out), partners.cluster)))


class _Now:
    """The old form's joining-up with the new places, for _settle: the points kept their numbers."""

    def __init__(self, cage, out):
        self.points, self.faces = out.points, cage.faces


def _leader(cage, picks, mine):
    """The point the person's own side is known by: a corner of what was picked first."""
    picks = picks or {}
    for kind in ("points", "edges", "faces"):
        for one in picks.get(kind, ()) or ():
            corners = (
                [int(one)]
                if kind == "points"
                else list(one if kind == "edges" else cage.faces[one])
            )
            if corners[0] not in mine:
                continue
            middle = cage.points[corners].mean(axis=0)
            best = [i for i in corners if i in mine]
            return min(best, key=lambda i: float(np.linalg.norm(cage.points[i] - middle)))
    return None


def _centre(cage, picks):
    """The middle of what was picked first; None without picks."""
    picks = picks or {}
    for kind in ("points", "edges", "faces"):
        for one in picks.get(kind, ()) or ():
            if kind == "points":
                return cage.points[int(one)]
            return cage.points[list(one if kind == "edges" else cage.faces[one])].mean(axis=0)
    return None


def _new_faces(tool, cage, partners, picks, numbers, vectors, places, matrices):
    group, all_picks = partners.moves, partners.picks(picks)
    turns = isinstance(numbers, dict) and any(
        numbers.get(k) is not None for k in (*vectors, *places, *matrices))  # fmt: skip
    first, after = _result(tool(cage, all_picks, numbers))
    runs, straight = [first.points] * len(group), True
    if turns:
        runs = [first.points]
        for way in group[1:]:
            made, _ = _result(tool(cage, all_picks, _turned_numbers(
                numbers, way, vectors, places, matrices)))  # fmt: skip
            if made.faces != first.faces or len(made.points) != len(first.points):
                straight = False
                break
            runs.append(made.points)
    kept = cage.points[sorted(partners.isolated)] if partners.isolated else np.zeros((0, 3))
    middle = _centre(cage, picks)
    if straight:
        out = set()
        if len(kept):
            far = np.linalg.norm(first.points[:, None] - kept[None], axis=2)
            out = {int(i) for i in np.nonzero((far < _tolerance(cage)).any(axis=1))[0]}
        found = Partners(first, partners.cluster, places=runs, out=out)
        lone = found.alone()
        found.isolated = out
        if out and lone:  # (new points beside isolated ones: they are on their own as well)
            out |= lone
            found, lone = Partners(first, partners.cluster, places=runs, out=out), set()
        if len(lone) <= len(partners.alone()):
            points = _from_runs(first, runs, group, middle) if turns else first.points
            points = points.copy()
            points[sorted(out)] = runs[0][sorted(out)]
            made = _alike(first.copy(points), found)
            _isolate(made, out - _others(made, cage, partners.cluster), partners.cluster.entries)
            return _settle(level(made, found), cage, partners.cluster), after
    made, away = None, _others(first, cage, partners.cluster)
    if not away and not len(kept):
        made = _from_one_side(first, group, middle, _tolerance(cage))
    elif len(kept) and len(kept) == len(
        partners.cluster.others(cage)
    ):  # (only other bodies left out)
        mine = [f for f, face in enumerate(first.faces) if face[0] not in away]
        rest = [f for f, face in enumerate(first.faces) if face[0] in away]
        entries = [first.symmetry[k] for k in partners.cluster.entries]
        one, two = _part(first, mine), _part(first, rest)
        one.symmetry = [dict(s) for s in entries]
        two.symmetry = [dict(s) for s in first.symmetry if s not in entries]
        made = _from_one_side(one, group, middle, _tolerance(cage))
        made = made and form_create.added(made, two)[0]
    if made is None:
        raise Uneven(tr("This cannot be done the same way on every side. Clear the symmetry first, or "
                     "pick something that lies on one side only."))  # fmt: skip
    return made, None


def _others(made, cage, cluster):
    """The points of the new form that belong to bodies outside the cluster."""
    others = sorted(cluster.others(cage))
    if not others:
        return set()
    far = _nearest(made.points, cage.points[others], _tolerance(cage))
    out = set()
    for piece in made.bodies():
        spots = {i for f in piece for i in made.faces[f]}
        if any(far[i] >= 0 for i in spots):
            out |= spots
    return out


def _alike(cage, found):
    """Creases, held and frozen points of one partner on all of them."""
    out = cage.copy()
    for g in range(1, len(found.moves)):
        table = found.points[g]
        for name in ("corners", "frozen"):
            getattr(out, name).update(int(table[i]) for i in getattr(cage, name) if table[i] >= 0)
        for a, b in cage.creases:
            if table[a] >= 0 and table[b] >= 0:
                out.creases.add(fc.edge(int(table[a]), int(table[b])))
    return out


def _from_runs(cage, runs, group, middle):
    """Each point from the run of the partner it is nearest to. Where a point stood before the move is
    the mean of all runs: what the turned directions add up to leaves its side as it was."""
    if middle is None:
        return runs[0]
    stood = _inward(cage, np.mean(runs, axis=0))
    far = np.array([np.linalg.norm(stood - moved(way, middle), axis=1) for way in group])
    slack = 1e-6 * (1.0 + float(np.ptp(stood, axis=0).max()))
    best = far <= far.min(axis=0) + slack
    return (np.array(runs) * best[:, :, None]).sum(axis=0) / best.sum(axis=0)[:, None]


def _from_one_side(cage, group, middle, near):
    """The form made anew from the faces on the person's own side (a tool that treats the two ends of
    an edge differently gives one side right and the others wrong), or None where that cannot be."""
    if middle is None:
        return None
    points = cage.points
    spots = np.array([moved(way, middle) for way in group])

    def side(places):
        far = np.linalg.norm(np.asarray(places)[:, None] - spots[None], axis=2)
        return far <= far.min(axis=1, keepdims=True) + near

    sides = side(points)
    mine = sides[:, 0]  # (also what lies on the mirror)
    only = mine & (sides.sum(axis=1) == 1)
    new, faces, number = [], [], {}

    def at(place):
        key = tuple(np.round(place / (near * 50)).astype(int).tolist())
        for step in _AROUND:
            i = number.get((key[0] + step[0], key[1] + step[1], key[2] + step[2]))
            if i is not None and np.abs(new[i] - place).max() < near * 50:
                return i
        number[key] = len(new)
        new.append(place)
        return len(new) - 1

    seen, creases, corners, frozen = set(), set(), set(), set()
    mirrors = [g for g, way in enumerate(group) if g and np.linalg.det(way[:3, :3]) < 0]
    for face in cage.faces:
        inside = [i for i in face if mine[i]]
        if not any(only[i] for i in face):
            continue
        ring = [points[i] for i in face]
        if len(inside) < len(
            face
        ):  # it lies across the mirror: my half of it and that half mirrored
            k = len(face)
            starts = [j for j in range(k) if mine[face[j]] and not mine[face[j - 1]]]
            if len(starts) != 1 or len(inside) * 2 != k or not mirrors:
                if side(np.mean(ring, axis=0)[None])[0][0]:
                    return None
                continue
            half = [points[face[(starts[0] + j) % k]] for j in range(len(inside))]
            other = np.mean([points[i] for i in face if not mine[i]], axis=0)
            g = min(mirrors, key=lambda g: float(np.linalg.norm(
                moved(group[g], np.mean(half, axis=0)) - other)))  # fmt: skip
            ring = half + [moved(group[g], p) for p in half[::-1]]
        for way in group:
            turned = [at(moved(way, p)) for p in ring]
            if np.linalg.det(way[:3, :3]) < 0:
                turned = turned[::-1]
            if len(set(turned)) != len(turned):
                return None
            key = _ring(turned)[0]
            if key not in seen:
                seen.add(key)
                faces.append(turned)
    for way in group:
        for name, there in ((cage.corners, corners), (cage.frozen, frozen)):
            there.update(at(moved(way, points[i])) for i in name if mine[i])
        for a, b in cage.creases:
            if mine[a] and mine[b]:
                creases.add(fc.edge(at(moved(way, points[a])), at(moved(way, points[b]))))
    out = fc.Cage(np.array(new).reshape(-1, 3), faces, (), corners, None, frozen, cage.symmetry)
    out.creases = {e for e in creases if e in out.edges()}
    out = _settle(fc.compact(out)[0])
    if cage.tees or cage.knots or out.problems() or (cage.is_closed() and not out.is_closed()):
        return None
    return level(out)


def kept(cage):
    """The cage levelled on each of its symmetries; one that no longer fits it is dropped."""
    good = set()
    for one in clusters(cage):
        found = Partners(cage, one, near=1e3 * _tolerance(cage))
        if not found.alone():
            cage = level(cage, found)
            good.update(one.entries)
    out = cage.copy()
    out.symmetry = [s for k, s in enumerate(out.symmetry) if k in good]
    return _settle(out)


# -------------------------------------------------------------------- the commands
def check(cage):
    """Raises when the cage is not alike on all sides of its symmetry."""
    alone = set().union(*(Partners(cage, one).alone() for one in clusters(cage)))
    if alone:
        raise FormError(tr("The form is not the same on every side: {count} of its {points} points have no partner.", count=len(alone), points=len(cage.points)))  # fmt: skip


def clear(cage, faces=()):
    """Clear Symmetry: the shape stays, its parts no longer follow each other. faces: one of each body
    meant (none: all)."""
    out = cage.copy()
    if not cage.symmetry:
        raise FormError(tr("The form has no symmetry."))
    gone = {k for one in clusters(cage) if not faces or one.faces & set(faces) for k in one.entries}
    if not gone:
        raise FormError(tr("This body has no symmetry."))
    out.symmetry = [s for k, s in enumerate(out.symmetry) if k not in gone]
    return out


def _isolate(cage, points, entries):
    """Notes the points as taken out, by their places (changes `cage`)."""
    for k in entries:
        cage.symmetry[k].pop("isolated", None)
    if points:
        cage.symmetry[min(entries)]["isolated"] = cage.points[sorted(points)].tolist()


def isolate(cage, picks):
    """Isolate Symmetry: the picked faces, edges and points no longer follow their partners, nor
    their partners them. The rest does."""
    if not cage.symmetry:
        raise FormError(tr("The form has no symmetry."))
    points = {int(i) for i in picks.get("points", ())}
    points.update(int(i) for e in picks.get("edges", ()) for i in e)
    points.update(i for f in picks.get("faces", ()) for i in cage.faces[f])
    if not points:
        raise FormError(tr("Pick the faces, edges or points to leave out of the symmetry."))
    out, done = cage.copy(), False
    for one in clusters(cage):
        mine = points & one.points
        if mine:
            table, done = Partners(cage, one).points, True
            mine |= {int(j) for i in mine for j in table[:, i] if j >= 0}
            _isolate(out, mine | isolated(cage, entries=one.entries), one.entries)
    if not done:
        raise FormError(tr("This body has no symmetry."))
    return out


def mirror_internal(cage, one, two, edges=None):
    """Mirror - Internal: face `one` leads, face `two` is its image (the same face: the mirror runs
    through it). The body must be joined up the same way on both sides; the second side takes the
    first one's shape. edges: (an edge of one, its image) where the faces alone leave a choice.
    Returns the Cage; its symmetry says where the mirror lies."""
    ways = _isomorphisms(cage, one, two, True, edges)
    best = None
    for table in ways:
        if any(table[table[i]] != i for i in table):
            continue
        a = np.array(sorted(table))
        b = np.array([table[i] for i in a])
        if (a == b).all():
            continue
        origin, normal = _mirror_through(cage.points[a], cage.points[b])
        off = float(np.linalg.norm(moved(mirror(origin, normal), cage.points[a]) - cage.points[b],
                                   axis=1).max())  # fmt: skip
        if best is None or off < best[0]:
            best = (off, table, origin, normal)
    if best is None:
        raise FormError(tr("The form is not joined up the same way on both sides of these faces."))
    _off, table, origin, normal = best
    way, points = mirror(origin, normal), cage.points.copy()
    leads = cage.points[list(cage.faces[one])].mean(axis=0) - origin
    side = 1.0 if float(leads @ normal) >= 0 else -1.0
    for a, b in table.items():
        if a == b:
            points[a] = (points[a] + moved(way, points[a])) / 2.0
    # which of a pair leads: the one on the first face's side of the mirror in the joining-up
    lead = _leading_side(cage, table, one)
    for a, b in table.items():
        if a != b:
            first = a if a in lead else b if b in lead else None
            if first is None:
                first = a if side * float((cage.points[a] - origin) @ normal) >= 0 else b
            if a == first:
                points[b] = moved(way, cage.points[a])
    out = cage.copy(points)
    return _with_entry(out, table, {"kind": "mirror", "origin": origin.tolist(),
                                    "normal": normal.tolist()})  # fmt: skip


def _leading_side(cage, table, one):
    """The points reached from face `one` without crossing the mirror."""
    seen, todo, far = set(), [i for i in cage.faces[one] if table.get(i) != i], cage.neighbours()
    if any(table.get(i) in cage.faces[one] for i in todo):
        half = todo[:1]  # (the mirror runs through the face: the side of its first corner)
        half += [
            i
            for i in todo[1:]
            if i in far[todo[0]] and table[i] not in half and i != table[todo[0]]
        ]
        todo = half
    while todo:
        i = todo.pop()
        if i in seen or table.get(i) in seen or table.get(i, i) == i:
            continue
        seen.add(i)
        todo += [j for j in far[i] if j != table[i]]
    return seen


def _with_entry(cage, table, entry):
    """The cage with one more symmetry; creases, held and frozen points on both sides."""
    out = cage.copy()
    for a, b in list(cage.creases):
        if a in table and b in table:
            out.creases.add(fc.edge(table[a], table[b]))
    out.corners.update(table[i] for i in cage.corners if i in table)
    out.frozen.update(table[i] for i in cage.frozen if i in table)
    entry["on"] = [out.points[min(table)].tolist()]
    out.symmetry.append(entry)
    for _ in range(4):
        one = next(c for c in clusters(out) if len(out.symmetry) - 1 in c.entries)
        found = Partners(out, one)
        if not found.alone() & set(table):
            return _settle(level(out, found))
        out = level(out, found)
    raise FormError(tr("This symmetry does not fit the one the form has: clear that one first."))


def _mirror_through(a, b):
    """(origin, normal) of the plane that mirrors places a to b as well as possible."""
    steps, normal, weight = b - a, None, np.ones(len(a))
    for _ in range(
        30
    ):  # (most of the pairs decide, not the few that were moved: least absolute rest)
        normal = np.linalg.svd(steps * weight[:, None], full_matrices=False)[2][0]
        where = np.average((a + b) @ normal / 2.0, weights=weight)
        rest = np.linalg.norm(steps - np.outer(steps @ normal, normal), axis=1)
        rest += abs((a + b) @ normal / 2.0 - where)
        weight = 1.0 / np.maximum(rest, 1e-9 * (1.0 + abs(steps).max()))
        weight /= weight.max()
    normal = normal * np.sign(normal[int(np.argmax(abs(normal)))])
    for axis in np.eye(3):
        if abs(float(normal @ axis)) > 1 - 1e-9:
            normal = axis
    middles = (a + b) / 2.0
    where = float(np.average(middles @ normal, weights=weight))
    centre = middles.mean(axis=0)
    return centre - (float(centre @ normal) - where) * normal, normal


def _isomorphisms(cage, one, two, back, edges=None):
    """Every way to lay the body on itself with face `one` on face `two`: {point: point}. back: turned
    inside out, as a mirror does."""
    if not (0 <= one < len(cage.faces) and 0 <= two < len(cage.faces)):
        raise FormError(tr("That face is not there."))
    a, b = cage.faces[one], cage.faces[two]
    if len(a) != len(b):
        return []
    around, out = {}, []
    for f, face in enumerate(cage.faces):
        for p, q in zip(face, face[1:] + face[:1]):
            around[(p, q)] = f
    for shift in range(len(b)):
        goes = b[::-1] if back else b
        goes = goes[shift:] + goes[:shift]
        table = dict(zip(a, goes))
        if edges is not None:
            (p, q), (r, s) = edges
            if {table.get(p), table.get(q)} != {r, s}:
                continue
        table = _spread(cage, around, one, two, table, back)
        if table is not None:
            out.append(table)
    return out


def _spread(cage, around, one, two, table, back):
    seen, todo = {one: two}, [(one, two)]
    while todo:
        f, g = todo.pop()
        face = cage.faces[f]
        for p, q in zip(face, face[1:] + face[:1]):
            near = around.get((q, p))
            r, s = table[p], table[q]
            far = around.get((r, s) if back else (s, r))
            if (near is None) != (far is None):
                return None
            if near is None or near in seen:
                if near is not None and seen[near] != far:
                    return None
                continue
            n1, n2 = cage.faces[near], cage.faces[far]
            if len(n1) != len(n2):
                return None
            i, j = n1.index(p), n2.index(r)
            k = len(n1)
            for step in range(k):
                x, y = n1[(i + step) % k], n2[(j - step) % k if back else (j + step) % k]
                if table.setdefault(x, y) != y:
                    return None
            seen[near] = far
            todo.append((near, far))
    if len(set(table.values())) != len(table):
        return None
    for a, b in cage.tees.items():
        if a in table and fc.edge(table.get(b[0], -1), table.get(b[1], -1)) != cage.tees.get(
            table[a]
        ):
            return None
    return table


def circular_internal(cage, one, two, edges=None):
    """Circular - Internal: face `two` is the next one alike after face `one` round the axis. How many
    there are, and where the axis lies, follows from the body. (Cage, how many)."""
    if one == two:
        raise FormError(tr("Pick two different faces that look alike."))
    best = None
    for table in _isomorphisms(cage, one, two, False, edges):
        count, now = 1, dict(table)
        while any(now[i] != i for i in now) and count <= MOST:
            now = {i: table[now[i]] for i in now}
            count += 1
        if count < 2 or count > MOST:
            continue
        a = np.array(sorted(table))
        b = np.array([table[i] for i in a])
        places = cage.points[a]
        orbit, there = np.zeros_like(places), a.copy()
        for _ in range(count):
            orbit += cage.points[there]
            there = np.array([table[i] for i in there])
        orbit /= count
        origin = orbit.mean(axis=0)
        axis = np.cross(places - orbit, cage.points[b] - orbit).sum(axis=0)
        spread = orbit - origin
        if count == 2 or np.linalg.norm(axis) < 1e-9 * float((places**2).sum() + 1e-12):
            _u, s, v = np.linalg.svd(spread, full_matrices=False)
            if s[0] < 1e-9:
                continue
            axis = v[0]
        axis = form_create._unit(axis)
        for way in np.eye(3):
            if abs(float(axis @ way)) > 1 - 1e-9:
                axis = way * (1.0 if float(axis @ way) > 0 else -1.0)
        for step in range(1, count):
            if math.gcd(step, count) != 1:
                continue
            way = turn(origin, axis, 2 * math.pi * step / count)
            off = float(np.linalg.norm(moved(way, places) - cage.points[b], axis=1).max())
            if best is None or off < best[0] * (1 - 1e-9) - 1e-12:
                best = (off, table, count, origin, axis, step)
    if best is None:
        raise FormError(tr("The form is not joined up the same way round an axis at these faces."))
    _off, table, count, origin, axis, step = best
    points, done = cage.points.copy(), set()
    order = _by_distance(cage, one)
    for i in order:
        if i in done or i not in table:
            continue
        j, k, ring = i, 0, []
        while not ring or j != i:
            ring.append(j)
            j = table[j]
        share = count // len(ring)
        if share > 1:  # (it turns onto itself: it lies on the axis)
            same = [moved(turn(origin, axis, 2 * math.pi * step * len(ring) * s / count), cage.points[i])
                    for s in range(share)]  # fmt: skip
            points[i] = np.mean(same, axis=0)
        for k, j in enumerate(ring):
            points[j] = moved(turn(origin, axis, 2 * math.pi * step * k / count), points[i])
            done.add(j)
    entry = {"kind": "circular", "origin": origin.tolist(), "axis": axis.tolist(), "count": count}
    return _with_entry(cage.copy(points), table, entry), count


def _by_distance(cage, face):
    """The points in the order they are reached from a face."""
    far, out, seen = cage.neighbours(), list(cage.faces[face]), set(cage.faces[face])
    for i in out:
        for j in sorted(far[i]):
            if j not in seen:
                seen.add(j)
                out.append(j)
    return out


def _copies(cage, faces, group, entry, weld, tolerance):
    """The picked bodies (faces of them; all when none) and their copies under every move. A symmetry
    they have stays when it fits the new one."""
    pieces = cage.bodies()
    picked = [p for p in pieces if not faces or set(p) & set(faces)]
    mine = [f for p in picked for f in p]
    rest = sorted(set(range(len(cage.faces))) - set(mine))
    one = _part(cage, mine)
    if weld:  # (points on the mirror or the axis: exactly there, so that both sides meet)
        points, rim = one.points.copy(), {i for e in one.rim() for i in e}
        for i in rim:
            same = [q for q in (moved(way, points[i]) for way in group)
                    if np.linalg.norm(q - one.points[i]) <= tolerance * (1 + 1e-6)]  # fmt: skip
            points[i] = np.mean(same, axis=0)
        one = one.copy(points)
    out, joints = one, 0
    for way in group[1:]:
        out = form_create.added(out, form_create.place(one, way))[0]
    if weld:
        out, joints = _weld_copies(out, tolerance)
    if rest:
        out = form_create.added(out, _part(cage, rest))[0]
    count = len(one.faces) * len(group)
    entry["on"] = [out.points[out.faces[piece[0]][0]].tolist() for piece in out.bodies()
                   if piece[0] < count]  # fmt: skip
    had = [s for s in one.symmetry if "isolated" not in s]
    out.symmetry = [dict(s) for s in cage.symmetry if s not in one.symmetry]
    for old in (had, []):
        whole = out.copy()
        whole.symmetry += [dict(s, on=entry["on"]) for s in old] + [entry]
        try:
            for part in clusters(whole):
                found = Partners(whole, part)
                if found.alone():
                    raise FormError("They do not fit.")  # no-tr
                whole = level(whole, found)
            return _settle(whole), joints
        except FormError:
            continue
    raise FormError(tr("The copies do not come out alike."))


def _weld_copies(cage, tolerance):
    """Rim points at one place become one point, however many copies meet there."""
    rim = sorted({i for e in cage.rim() for i in e})
    if not rim:
        return cage, 0
    spot, there = _spots(cage.points[rim], max(tolerance, 1e-9))
    same, first = {}, {}
    for i, s in zip(rim, spot.tolist()):
        if s in first:
            same[i] = first[s]
        else:
            first[s] = i
    if not same:
        return cage, 0
    out = form_create.merged(cage, same)
    if out.problems():
        raise FormError(tr("The copies cannot be welded: more than two faces would meet at an edge."))
    return out, len(same)


def _part(cage, faces):
    mine = {k for one in clusters(cage) if one.faces <= set(faces) for k in one.entries}
    out = fc.Cage(cage.points, [cage.faces[f] for f in faces], (), cage.corners, None, cage.frozen,
                  [s for k, s in enumerate(cage.symmetry) if k in mine], cage.knots)  # fmt: skip
    there = out.edges()
    out.creases = {e for e in cage.creases if e in there}
    used = {i for f in out.faces for i in f}
    out.tees = {k: e for k, e in cage.tees.items() if k in used and e in there}
    return fc.compact(out)[0]


def mirror_duplicate(cage, origin, normal, faces=(), weld=True, tolerance=0.1):
    """Mirror - Duplicate: a mirrored copy of the picked bodies (one face of each; none: all). Open
    edges within `tolerance` of the mirror are welded to their image. The copies keep following each
    other until Clear Symmetry. (Cage, points welded)."""
    entry = {"kind": "mirror", "origin": [float(x) for x in origin],
             "normal": form_create._unit(normal).tolist()}  # fmt: skip
    return _copies(cage, faces, [np.eye(4), mirror(origin, normal)], entry, weld, tolerance)


def circular_duplicate(cage, origin, axis, count, faces=(), weld=True, tolerance=0.1):
    """Circular - Duplicate: `count` alike bodies round an axis, the picked one among them. (Cage,
    points welded)."""
    count = int(count)
    if not 2 <= count <= MOST:
        raise FormError(tr("Quantity must be from 2 to {most}.", most=MOST))
    entry = {"kind": "circular", "origin": [float(x) for x in origin],
             "axis": form_create._unit(axis).tolist(), "count": count}  # fmt: skip
    group = [turn(origin, axis, 2 * math.pi * k / count) for k in range(count)]
    return _copies(cage, faces, group, entry, weld, tolerance)
