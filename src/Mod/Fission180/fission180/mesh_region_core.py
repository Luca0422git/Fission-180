# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reduce and Remesh of a part of a mesh body (the face groups picked), its rim kept.

No FreeCAD, no Qt: numpy only (unit tested, test_mesh_region_core.py). FreeCAD's decimation
and smoothing work on whole meshes and move an open rim, so a region changed with them no
longer fits the faces around it. Here every corner has a freedom:

* FREE: may move and be merged away;
* SEAM: on a line that must stay a line (between two picked face groups, on the body's own
  open edge, on a sharp edge to preserve): merged only along that line;
* LOCKED: the region's rim (a face outside touches it), a seam's end or crossing, a corner on an
  edge of more than two faces: never moves, never goes.

Edges are merged many at a time, cheapest first (Garland and Heckbert's quadrics: how far the
merged corner lies from the planes of the faces it stands for), never two that share a face,
never one that turns a face over or ties the surface into a knot. Remesh splits long edges,
merges short ones, turns edges for evener corners, and slides the free corners along the
surface."""

import math

import numpy as np

FREE, SEAM, LOCKED = 0, 1, 2


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def _normals(p, f):
    """Each face's normal, as long as twice its area."""
    return np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])


def edges_of(f, n):
    """(keys, a, b, faces on it, the edge number of each face's side (m, 3)): each edge once,
    a < b, side k from corner k to corner k + 1."""
    u, v = f.reshape(-1), np.roll(f, -1, axis=1).reshape(-1)
    key = np.minimum(u, v) * n + np.maximum(u, v)
    keys, side, count = np.unique(key, return_inverse=True, return_counts=True)
    return keys, keys // n, keys % n, count, side.reshape(-1, 3)


def _runs(start, count):
    """The indices start[i] .. start[i] + count[i] - 1 of every i, one after another."""
    total = int(count.sum())
    return np.repeat(start - (np.cumsum(count) - count), count) + np.arange(total)


class Region:
    """The faces picked of a mesh as a mesh of their own, with each corner's freedom."""

    def __init__(self, points, facets, inside, tags=None, sharp=False, keep_open=False,
                 sharp_angle=30.0):
        points = np.asarray(points, dtype=float).reshape(-1, 3)
        facets = np.asarray(facets, dtype=np.int64).reshape(-1, 3)
        inside = np.asarray(inside, dtype=bool)
        tags = np.zeros(len(facets), np.int64) if tags is None else np.asarray(tags, np.int64)
        whole = (facets[:, 0] != facets[:, 1]) & (facets[:, 1] != facets[:, 2]) & (
            facets[:, 0] != facets[:, 2])
        inside = inside & whole
        self.outer_points, self.outer = points, facets[~inside]
        self.outer_tags = tags[~inside]
        picked = facets[inside]
        self.ids, local = np.unique(picked, return_inverse=True)
        self.f = local.reshape(-1, 3)
        self.tags = tags[inside]
        self.middle = points[self.ids].mean(axis=0) if len(self.ids) else np.zeros(3)
        self.p = points[self.ids] - self.middle
        self.outer_id = self.ids.copy()  # the body's own corner (-1: a new one)
        self._freedom(sharp, keep_open, sharp_angle)

    def _freedom(self, sharp, keep_open, sharp_angle):
        n = len(self.p)
        self.kind = np.zeros(n, dtype=np.int8)
        used = np.zeros(len(self.outer_points), dtype=bool)
        used[self.outer.reshape(-1)] = True
        rim = used[self.ids]
        keys, a, b, count, side = edges_of(self.f, n)
        seam = count == 1
        crowded = count > 2
        two = np.flatnonzero(count == 2)
        order = np.argsort(side.reshape(-1), kind="stable")
        first = np.searchsorted(side.reshape(-1)[order], two)
        one, other = order[first] // 3, order[first + 1] // 3
        seam[two] |= self.tags[one] != self.tags[other]
        if sharp:
            normal = _normals(self.p, self.f)
            normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-300)[:, None]
            seam[two] |= _dot(normal[one], normal[other]) < math.cos(math.radians(sharp_angle))
        degree = np.bincount(a[seam], minlength=n) + np.bincount(b[seam], minlength=n)
        self.kind[degree > 0] = SEAM
        self.kind[(degree > 0) & (degree != 2)] = LOCKED
        # a corner of the seam itself (a square's corner) stays a corner
        self._lock_turns(a[seam], b[seam])
        if keep_open:
            alone = count == 1
            self.kind[a[alone]] = LOCKED
            self.kind[b[alone]] = LOCKED
        self.kind[a[crowded]] = LOCKED
        self.kind[b[crowded]] = LOCKED
        self.kind[rim] = LOCKED
        self.seam_pairs = np.column_stack([a[seam], b[seam]])
        self.q = None  # the corners' quadrics, kept from one merge_edges to the next (in_tiles)

    def _lock_turns(self, a, b, angle=40.0):
        """Seam corners where the line turns more than `angle` degrees are locked."""
        n = len(self.p)
        total = np.zeros((n, 3))
        d = self.p[b] - self.p[a]
        d /= np.maximum(np.linalg.norm(d, axis=1), 1e-300)[:, None]
        for k in range(3):
            total[:, k] = np.bincount(a, d[:, k], n) - np.bincount(b, d[:, k], n)
        # (two unit directions away from the corner: opposite ones add up to nothing)
        turned = np.linalg.norm(total, axis=1) > 2.0 * math.sin(math.radians(angle) / 2.0)
        self.kind[turned & (self.kind == SEAM)] = LOCKED

    def seam_keys(self):
        n = len(self.p)
        pairs = self.seam_pairs
        return np.sort(np.minimum(pairs[:, 0], pairs[:, 1]) * n + np.maximum(pairs[:, 0], pairs[:, 1]))

    def result(self):
        """(points, facets, tags) of the whole body with the region as it is now: the faces
        outside first, exactly as they were."""
        fresh = self.outer_id < 0
        ids = self.outer_id.copy()
        base = len(self.outer_points)
        ids[fresh] = base + np.arange(int(fresh.sum()))
        points = np.vstack([self.outer_points, (self.p + self.middle)[fresh]])
        old = ~fresh & (self.kind != LOCKED)
        points[ids[old]] = (self.p + self.middle)[old]
        facets = np.vstack([self.outer, ids[self.f]]) if len(self.f) else self.outer
        tags = np.concatenate([self.outer_tags, self.tags])
        used, compact = np.unique(facets, return_inverse=True)
        return points[used], compact.reshape(-1, 3), tags

    def triangles(self):
        return self.p[self.f]

    def area(self):
        return 0.5 * float(np.linalg.norm(_normals(self.p, self.f), axis=1).sum())


# ----------------------------------------------------------------------------- merging edges
_PAIRS = ((0, 0), (0, 1), (0, 2), (0, 3), (1, 1), (1, 2), (1, 3), (2, 2), (2, 3), (3, 3))


def _plane_quadrics(normal, on, weight):
    plane = np.column_stack([normal, -_dot(normal, on)])
    return np.column_stack([weight * plane[:, i] * plane[:, j] for i, j in _PAIRS])


def _quadrics(region, weighted):
    """Each corner's quadric: the sum of its faces' planes (by area when `weighted`), and for a
    seam the planes across it, so it keeps its line."""
    p, f = region.p, region.f
    n = len(p)
    normal = _normals(p, f)
    twice = np.linalg.norm(normal, axis=1)
    unit = normal / np.maximum(twice, 1e-300)[:, None]
    faces = _plane_quadrics(unit, p[f[:, 0]], twice / 6.0 if weighted else (twice > 0) * 1.0)
    q = np.zeros((n, 10))
    for column in range(10):
        for k in range(3):
            q[:, column] += np.bincount(f[:, k], faces[:, column], n)
    keys, a, b, _count, side = edges_of(f, n)
    seams = region.seam_keys()
    if len(seams):
        for k in range(3):
            on = np.isin(keys, seams)[side[:, k]]
            if not on.any():
                continue
            u, v = f[on, k], f[on, (k + 1) % 3]
            along = p[v] - p[u]
            across = np.cross(along, unit[on])
            length = np.linalg.norm(across, axis=1)
            across /= np.maximum(length, 1e-300)[:, None]
            weight = 10.0 * length * length if weighted else np.ones(len(u))
            line = _plane_quadrics(across, p[u], weight)
            for column in range(10):
                q[:, column] += np.bincount(u, line[:, column], n) + np.bincount(v, line[:, column], n)
    return q


def _error(q, x):
    a, b, c = x[:, 0], x[:, 1], x[:, 2]
    return np.maximum(
        q[:, 0] * a * a + q[:, 4] * b * b + q[:, 7] * c * c + q[:, 9]
        + 2.0 * (q[:, 1] * a * b + q[:, 2] * a * c + q[:, 3] * a
                 + q[:, 5] * b * c + q[:, 6] * b + q[:, 8] * c), 0.0)


def _best_place(q, pa, pb):
    """Where a free corner merged from pa and pb goes: the point nearest all its planes, when it
    lies near the edge, else the best of the ends and the middle. Returns (points, errors)."""
    middle = 0.5 * (pa + pb)
    place, error = middle.copy(), _error(q, middle)
    for other in (pa, pb):
        e = _error(q, other)
        better = e < error
        place[better], error[better] = other[better], e[better]
    m = q[:, [0, 1, 2, 1, 4, 5, 2, 5, 7]].reshape(-1, 3, 3)
    det = np.linalg.det(m)
    size = np.trace(m, axis1=1, axis2=2)
    good = np.flatnonzero(np.abs(det) > 1e-4 * np.maximum(size, 1e-300) ** 3 / 27.0)
    if len(good):
        x = np.linalg.solve(m[good], -q[good][:, [3, 6, 8]][:, :, None])[:, :, 0]
        near = np.linalg.norm(x - middle[good], axis=1) <= np.linalg.norm(
            pa[good] - pb[good], axis=1)
        e = _error(q[good], x)
        take = near & (e < error[good])
        place[good[take]], error[good[take]] = x[take], e[take]
    return place, error


def _independent(rank, a, b, n, u, v, passes=4):
    """Which of the merges (a, b) may be done together: each in its turn by `rank` (0 first), none
    with an end on or beside another's. (u, v): every edge of the mesh."""
    chosen = np.zeros(len(a), dtype=bool)
    left = np.arange(len(a))
    blocked = np.zeros(n, dtype=bool)
    big = len(a) + 1
    for _ in range(passes):
        if not len(left):
            break
        low = np.full(n, big, dtype=np.int64)
        np.minimum.at(low, a[left], rank[left])
        np.minimum.at(low, b[left], rank[left])
        ring = low.copy()
        np.minimum.at(ring, u, low[v])
        np.minimum.at(ring, v, low[u])
        win = left[(ring[a[left]] == rank[left]) & (ring[b[left]] == rank[left])]
        chosen[win] = True
        ends = np.zeros(n, dtype=bool)
        ends[a[win]] = ends[b[win]] = True
        near = ends.copy()
        near[u[ends[v]]] = True
        near[v[ends[u]]] = True
        blocked |= near
        left = left[~(blocked[a[left]] | blocked[b[left]])]
    return chosen


def merge_edges(region, target=0, tolerance=None, uniform=False, shorter=None, longest=None,
                progress=None, keep_q=False):
    """Merge edges until the region has `target` faces, or no merge stays within `tolerance` (mm,
    each merged corner from the planes it stands for, on average). `uniform`: the shortest edge first instead
    of the flattest place. `shorter`: only edges below this length, none made longer than
    `longest` (Remesh)."""
    p, kind = region.p, region.kind
    n = len(p)
    f, tags = region.f, region.tags
    q = region.q if region.q is not None else _quadrics(region, weighted=tolerance is None)
    seams = region.seam_keys()
    outer_id = region.outer_id
    refused = np.zeros(0, dtype=np.int64)
    shuffle = np.random.default_rng(1)  # (the same every time)
    began = len(f)
    stale = 0
    while len(f) > max(target, 4):
        keys, a, b, count, _side = edges_of(f, n)
        is_seam = np.isin(keys, seams, assume_unique=True) if len(seams) else np.zeros(
            len(keys), dtype=bool)
        ka, kb = kind[a], kind[b]
        ok = (ka == FREE) | (kb == FREE) | (is_seam & ((ka == SEAM) | (kb == SEAM)))
        if len(refused):
            ok &= ~np.isin(keys, refused, assume_unique=True)
        length2 = _dot(p[a] - p[b], p[a] - p[b])
        if shorter is not None:
            ok &= length2 < shorter * shorter
        at = np.flatnonzero(ok)
        if not len(at):
            break
        u, v = a, b  # every edge, for the neighbours
        # the corner that stays: the less free one
        swap = kind[b[at]] > kind[a[at]]
        stay, go = np.where(swap, b[at], a[at]), np.where(swap, a[at], b[at])
        qq = q[stay] + q[go]
        place = p[stay].copy()
        error = _error(qq, place)
        both = kind[stay] == FREE
        if both.any():
            place[both], error[both] = _best_place(qq[both], p[stay[both]], p[go[both]])
        line = (kind[stay] == SEAM) & (kind[go] == SEAM)
        if line.any():
            other = _error(qq[line], p[go[line]])
            better = other < error[line]
            index = np.flatnonzero(line)[better]
            place[index], error[index] = p[go[index]], other[better]
        if tolerance is not None:
            # (the planes' mean square distance: their sum grew with the number of faces, so a
            # fine mesh kept ten times the faces it needed; the caller measures the result)
            planes = np.maximum(qq[:, 0] + qq[:, 4] + qq[:, 7], 1.0)
            fits = error <= tolerance * tolerance * planes
            at, stay, go, place, error, qq = (
                x[fits] for x in (at, stay, go, place, error, qq))
            if not len(at):
                break
        if uniform or shorter is not None:
            cost = length2[at]
        else:
            # (flat places: all the same nothing, so the shortest edge first)
            cost = error + 1e-6 * length2[at] * (q[stay, 0] + q[stay, 4] + q[stay, 7])
        need = max(1, (len(f) - target + 1) // 2)
        take = min(len(at), max(64, min(len(at) // 2 if len(at) > 2000 else len(at), 12 * need)))
        order = np.argpartition(cost, take - 1)[:take] if take < len(at) else np.arange(len(at))
        order = order[np.argsort(cost[order], kind="stable")]
        at, stay, go, place, qq = at[order], stay[order], go[order], place[order], qq[order]
        # (in turn by cost, loosely: strictly, the few lowest places kept every edge round them
        # waiting, 4 merges in 100 edges a round)
        turn = np.empty(len(at), dtype=np.int64)
        loose = np.arange(len(at)) + shuffle.random(len(at)) * 0.5 * len(at)
        turn[np.argsort(loose)] = np.arange(len(at))
        won = np.flatnonzero(_independent(turn, stay, go, n, u, v))[:need]
        good = _allowed(p, f, n, u, v, stay[won], go[won], place[won], count[at[won]], longest)
        bad = keys[at[won[~good]]]
        if len(bad):
            refused = np.union1d(refused, bad)
        won = won[good]
        if not len(won):
            stale += 1
            if stale > 40:
                break
            continue
        stale = 0
        stay, go = stay[won], go[won]
        p[stay] = place[won]
        q[stay] = qq[won]
        to = np.arange(n)
        to[go] = stay
        f = to[f]
        flat = (f[:, 0] == f[:, 1]) | (f[:, 1] == f[:, 2]) | (f[:, 0] == f[:, 2])
        f, tags = f[~flat], tags[~flat]
        if len(seams):
            x, y = to[seams // n], to[seams % n]
            seams = np.unique((np.minimum(x, y) * n + np.maximum(x, y))[x != y])
        if len(refused):
            # what was refused beside a change may do now
            touched = np.zeros(n, dtype=bool)
            touched[stay] = touched[go] = True
            touched[u[touched[v]]] = True
            refused = refused[~(touched[refused // n] | touched[refused % n])]
        if progress is not None:
            progress(min(1.0, (began - len(f)) / max(1.0, began - max(target, 4))))
    region.f, region.tags = f, tags
    region.p, region.kind, region.outer_id = p, kind, outer_id
    region.q = q if keep_q else None
    region.seam_pairs = np.column_stack([seams // n, seams % n])
    _drop_unused(region)
    return region


def _allowed(p, f, n, u, v, stay, go, place, count, longest):
    """Which merges keep the surface whole: the two ends share just the corners opposite the edge,
    no face round them turns over or becomes a needle, no edge gets longer than `longest`."""
    k = len(stay)
    good = np.ones(k, dtype=bool)
    if not k:
        return good
    which = np.full(n, -1, dtype=np.int64)
    which[stay] = which[go] = np.arange(k)
    # common neighbours
    owner = np.concatenate([which[u], which[v]])
    end, near = np.concatenate([u, v]), np.concatenate([v, u])
    on = (owner >= 0) & (which[near] != owner)
    pair = np.sort(owner[on] * n + near[on])
    twice = pair[1:][pair[1:] == pair[:-1]] // n
    good &= np.bincount(twice, minlength=k) == count
    # the faces round the two ends that stay
    owners = which[f]
    face = np.flatnonzero(owners.max(axis=1) >= 0)
    on = owners[face]
    mine = on.max(axis=1)
    keep = (on == mine[:, None]).sum(axis=1) == 1
    face, mine, on = face[keep], mine[keep], on[keep]
    corners = p[f[face]]
    before = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    moved = np.where((on == mine[:, None])[:, :, None], place[mine][:, None, :], corners)
    after = np.cross(moved[:, 1] - moved[:, 0], moved[:, 2] - moved[:, 0])
    size, new = np.linalg.norm(before, axis=1), np.linalg.norm(after, axis=1)
    sides = np.linalg.norm(moved - np.roll(moved, -1, axis=1), axis=2)
    turned = (_dot(before, after) < 0.35 * size * new) & (size > 0)
    needle = (new < 0.02 * sides.max(axis=1) ** 2) & (
        new / np.maximum(sides.max(axis=1), 1e-300) ** 2
        < 0.9 * size / np.maximum(
            np.linalg.norm(corners - np.roll(corners, -1, axis=1), axis=2).max(axis=1), 1e-300) ** 2)
    wrong = turned | needle | (new <= 0)
    if longest is not None:
        wrong |= sides.max(axis=1) > longest
    good &= np.bincount(mine[wrong], minlength=k) == 0
    return good


def _drop_unused(region):
    used, compact = np.unique(region.f, return_inverse=True)
    to = np.full(len(region.p), -1, dtype=np.int64)
    to[used] = np.arange(len(used))
    region.f = compact.reshape(-1, 3)
    region.p, region.kind = region.p[used], region.kind[used]
    region.outer_id = region.outer_id[used]
    if region.q is not None:
        region.q = region.q[used]
    pairs = to[region.seam_pairs] if len(region.seam_pairs) else np.zeros((0, 2), np.int64)
    region.seam_pairs = pairs[(pairs >= 0).all(axis=1)] if len(pairs) else pairs


# ----------------------------------------------------------------------------- big regions
TILE = 30000  # faces: about what a processor core keeps at hand


def _tiles(region, size):
    """The region's faces parted into pieces of at most `size` that lie together."""
    middle = region.p[region.f].mean(axis=1)
    todo, done = [np.arange(len(region.f))], []
    while todo:
        faces = todo.pop()
        if len(faces) <= size:
            done.append(faces)
            continue
        here = middle[faces]
        axis = int(np.argmax(here.max(axis=0) - here.min(axis=0)))
        half = len(faces) // 2
        order = np.argpartition(here[:, axis], half)
        todo += [faces[order[:half]], faces[order[half:]]]
    return done


def in_tiles(region, work, progress=None, share=0.9):
    """`work(tile, part)` on pieces of a big region one after another, each a Region of its own with
    the corners it shares with others held (part: its faces out of the region's). The whole region
    is left for the caller to go over once more, for the lines between the pieces: by then it is a
    small one. A piece fits in a processor core's own memory: twice as fast. (Several at a time
    were no faster: numpy's small steps wait for each other.)"""
    parts = _tiles(region, TILE)
    n = len(region.p)
    uses = np.zeros(n, dtype=np.int64)
    for faces in parts:
        uses[np.unique(region.f[faces])] += 1
    seams = region.seam_keys()
    done = [0]

    def one(faces):
        tile = Region.__new__(Region)
        ids, local = np.unique(region.f[faces], return_inverse=True)
        tile.f, tile.tags = local.reshape(-1, 3), region.tags[faces]
        tile.p, tile.outer_id = region.p[ids].copy(), ids
        tile.kind = np.where(uses[ids] > 1, LOCKED, region.kind[ids]).astype(np.int8)
        tile.q = None if region.q is None else region.q[ids].copy()
        keys = edges_of(region.f[faces], n)[0]
        keys = keys[np.isin(keys, seams)]
        tile.seam_pairs = np.searchsorted(ids, np.column_stack([keys // n, keys % n]))
        work(tile, len(faces) / len(region.f))
        done[0] += len(faces)
        if progress is not None:
            progress(share * done[0] / len(region.f))
        return tile

    if progress is not None:
        progress(0.0)
    tiles = [one(faces) for faces in parts]
    points, kinds, ids, faces, tags, pairs = [region.p.copy()], [region.kind], [region.outer_id], [], [], []
    q = None if region.q is None else region.q.copy()
    count = n
    for tile in tiles:
        to = tile.outer_id.copy()
        fresh = to < 0
        to[fresh] = count + np.arange(int(fresh.sum()))
        count += int(fresh.sum())
        old = ~fresh & (tile.kind != LOCKED)
        points[0][to[old]] = tile.p[old]
        points.append(tile.p[fresh])
        kinds.append(tile.kind[fresh])
        ids.append(np.full(int(fresh.sum()), -1, dtype=np.int64))
        faces.append(to[tile.f])
        tags.append(tile.tags)
        pairs.append(to[tile.seam_pairs].reshape(-1, 2))
        if q is not None:
            # (a held corner may have taken in others from more than one piece)
            q[to] += tile.q - region.q[to]
    region.p, region.kind, region.outer_id = np.vstack(points), np.concatenate(kinds), np.concatenate(ids)
    region.f, region.tags, region.q = np.vstack(faces), np.concatenate(tags), q
    region.seam_pairs = np.unique(np.sort(np.vstack(pairs), axis=1), axis=0)
    _drop_unused(region)
    return region


# ----------------------------------------------------------------------------- Remesh
def split_edges(region, length, most=6000000, passes=20, progress=None):
    """Split the region's edges longer than `length` at their middles (not the rim's, which the
    faces outside use) until none is left."""
    for _ in range(passes):
        p, f = region.p, region.f
        n = len(p)
        keys, a, b, count, side = edges_of(f, n)
        long_ = _dot(p[a] - p[b], p[a] - p[b]) > length * length
        # (an edge of the rim has a face outside: both ends locked and one face inside)
        long_ &= ~((count == 1) & (region.kind[a] == LOCKED) & (region.kind[b] == LOCKED))
        long_ &= count <= 2
        # beside a long edge that must stay whole each split halves the face on it, and never
        # makes its other sides short (20,000 faces of no area on a side of two triangles)
        size = np.sqrt(_dot(p[a] - p[b], p[a] - p[b]))[side]
        rows = np.arange(len(f))
        longest = np.argmax(size, axis=1)
        height = np.linalg.norm(_normals(p, f), axis=1) / np.maximum(size[rows, longest], 1e-300)
        low = height < length
        while True:  # (an edge kept for its neighbour is one that stays whole itself)
            held = low & ~long_[side[rows, longest]]
            now = long_ & (np.bincount(side[held].reshape(-1), minlength=len(keys)) == 0)
            if np.array_equal(now, long_):
                break
            long_ = now
        if not long_.any() or len(f) >= most:
            return region
        seams = region.seam_keys()
        on_seam = np.isin(keys, seams)
        number = np.full(len(keys), -1, dtype=np.int64)
        number[long_] = n + np.arange(int(long_.sum()))
        region.p = np.vstack([p, 0.5 * (p[a[long_]] + p[b[long_]])])
        region.kind = np.concatenate([region.kind, np.where(on_seam[long_], SEAM, FREE)]).astype(
            np.int8)
        region.outer_id = np.concatenate(
            [region.outer_id, np.full(int(long_.sum()), -1, dtype=np.int64)])
        cut = on_seam & long_
        whole = on_seam & ~long_
        region.seam_pairs = np.vstack([
            np.column_stack([a[whole], b[whole]]),
            np.column_stack([a[cut], number[cut]]),
            np.column_stack([number[cut], b[cut]]),
        ])
        region.f, region.tags = _split_faces(region.p, f, region.tags, number[side])
        if progress is not None:
            progress(None)
    return region


def split_rim(points, facets, inside, tags, length):
    """The edges between the faces `inside` and the others split into pieces of `length` when
    they are longer: also the face outside is cut there (into a fan: its shape stays), or the
    region's faces could never get small beside a long edge. Returns the four again."""
    from . import mesh_core as core

    n = len(points)
    keys, a, b, count, side = edges_of(facets, n)
    taken = np.bincount(side[inside].reshape(-1), minlength=len(keys))
    size = np.linalg.norm(points[a] - points[b], axis=1)
    cut = np.flatnonzero((count == 2) & (taken == 1) & (size > length * 4.0 / 3.0))
    if not len(cut):
        return points, facets, inside, tags
    extra, new = {}, []
    for k in cut.tolist():
        pieces = int(math.ceil(size[k] / length))
        at = np.arange(1, pieces)[:, None] / pieces
        extra[k] = list(range(n + len(new), n + len(new) + pieces - 1))
        new += (points[a[k]] + at * (points[b[k]] - points[a[k]])).tolist()
    touched = np.flatnonzero(np.isin(side, cut).any(axis=1))
    fans, owner = [], []
    for i in touched.tolist():
        parts = [tuple(facets[i].tolist())]
        for k in side[i].tolist():
            if k not in extra:
                continue
            ends = {int(a[k]), int(b[k])}
            for j, part in enumerate(parts):
                if ends <= set(part):
                    turn = next(t for t in range(3) if {part[t], part[(t + 1) % 3]} == ends)
                    edge = (part[turn], part[(turn + 1) % 3])
                    along = extra[k] if edge[0] == int(a[k]) else extra[k][::-1]
                    parts[j : j + 1] = core.fan_split(part, edge, along)
                    break
        fans += parts
        owner += [i] * len(parts)
    keep = np.ones(len(facets), dtype=bool)
    keep[touched] = False
    row = np.concatenate([np.flatnonzero(keep), np.array(owner, dtype=np.int64)])
    return (np.vstack([points, new]),
            np.vstack([facets[keep], np.array(fans, dtype=np.int64)]),
            inside[row], tags[row])


def _split_faces(p, f, tags, mid):
    """The faces with the new corners `mid` (m, 3: on side k, -1: none) put in."""
    marks = (mid >= 0).sum(axis=1)
    out, out_tags = [f[marks == 0]], [tags[marks == 0]]

    def turned(rows, turn):
        pick = (np.arange(3)[None, :] + turn[:, None]) % 3
        return np.take_along_axis(f[rows], pick, 1), np.take_along_axis(mid[rows], pick, 1)

    one = np.flatnonzero(marks == 1)
    if len(one):
        c, m = turned(one, np.argmax(mid[one] >= 0, axis=1))
        out += [np.column_stack([c[:, 0], m[:, 0], c[:, 2]]), np.column_stack([m[:, 0], c[:, 1], c[:, 2]])]
        out_tags += [tags[one]] * 2
    two = np.flatnonzero(marks == 2)
    if len(two):
        # the side not cut last: 0-1 and 1-2 are cut
        c, m = turned(two, (np.argmin(mid[two] >= 0, axis=1) + 1) % 3)
        out.append(np.column_stack([m[:, 0], c[:, 1], m[:, 1]]))
        short = (np.linalg.norm(p[c[:, 0]] - p[m[:, 1]], axis=1)
                 <= np.linalg.norm(p[m[:, 0]] - p[c[:, 2]], axis=1))
        out.append(np.where(short[:, None], np.column_stack([c[:, 0], m[:, 0], m[:, 1]]),
                            np.column_stack([c[:, 0], m[:, 0], c[:, 2]])))
        out.append(np.where(short[:, None], np.column_stack([c[:, 0], m[:, 1], c[:, 2]]),
                            np.column_stack([m[:, 0], m[:, 1], c[:, 2]])))
        out_tags += [tags[two]] * 3
    three = np.flatnonzero(marks == 3)
    if len(three):
        c, m = f[three], mid[three]
        out += [np.column_stack([c[:, 0], m[:, 0], m[:, 2]]), np.column_stack([m[:, 0], c[:, 1], m[:, 1]]),
                np.column_stack([m[:, 2], m[:, 1], c[:, 2]]), m]
        out_tags += [tags[three]] * 4
    return np.vstack(out), np.concatenate(out_tags)


def flip_edges(region, passes=3):
    """Turn the edge between two faces to their other corners where the corners then have a more
    even number of faces (six), the surface as flat as before."""
    for _ in range(passes):
        p, f = region.p, region.f
        n = len(p)
        keys, a, b, count, side = edges_of(f, n)
        flat = side.reshape(-1)
        order = np.argsort(flat, kind="stable")
        two = np.flatnonzero(count == 2)
        first = np.searchsorted(flat[order], two)
        h, g = order[first], order[first + 1]
        ok = ~np.isin(keys[two], region.seam_keys())
        f1, k1, f2, k2 = h // 3, h % 3, g // 3, g % 3
        u, v = f[f1, k1], f[f1, (k1 + 1) % 3]
        c, d = f[f1, (k1 + 2) % 3], f[f2, (k2 + 2) % 3]
        ok &= (f[f2, k2] == v) & (c != d)
        ok &= ~np.isin(np.minimum(c, d) * n + np.maximum(c, d), keys)
        valence = np.bincount(a, minlength=n) + np.bincount(b, minlength=n)
        want = np.where(region.kind == FREE, 6, np.maximum(valence, 4))
        off = valence - want

        def odd(x, change):
            return (off[x] + change) ** 2

        gain = (odd(u, 0) + odd(v, 0) + odd(c, 0) + odd(d, 0)
                - odd(u, -1) - odd(v, -1) - odd(c, 1) - odd(d, 1))
        ok &= gain > 0
        at = np.flatnonzero(ok)
        if not len(at):
            return region
        f1, f2, u, v, c, d, gain = (x[at] for x in (f1, f2, u, v, c, d, gain))
        n1 = np.cross(p[v] - p[u], p[c] - p[u])
        n2 = np.cross(p[u] - p[v], p[d] - p[v])
        m1 = np.cross(p[d] - p[u], p[c] - p[u])  # (u, d, c)
        m2 = np.cross(p[v] - p[d], p[c] - p[d])  # (d, v, c)
        old = n1 + n2
        size = np.linalg.norm(old, axis=1)
        even = 0.95 * size  # the two old faces must be nearly in one plane, so must the new
        flat_enough = (_dot(n1, n2) > 0.95 * np.linalg.norm(n1, axis=1) * np.linalg.norm(n2, axis=1))
        flat_enough &= _dot(m1, old) > even * np.linalg.norm(m1, axis=1)
        flat_enough &= _dot(m2, old) > even * np.linalg.norm(m2, axis=1)
        flat_enough &= np.minimum(np.linalg.norm(m1, axis=1), np.linalg.norm(m2, axis=1)) > 0.05 * size
        at = np.flatnonzero(flat_enough)
        if not len(at):
            return region
        at = at[np.argsort(-gain[at], kind="stable")]
        rank = np.arange(len(at))
        low = np.full(n, len(at), dtype=np.int64)
        quad = np.column_stack([u[at], v[at], c[at], d[at]])
        np.minimum.at(low, quad.reshape(-1), np.repeat(rank, 4))
        win = at[(low[quad] == rank[:, None]).all(axis=1)]
        f = f.copy()
        f[f1[win]] = np.column_stack([u[win], d[win], c[win]])
        f[f2[win]] = np.column_stack([d[win], v[win], c[win]])
        region.f = f
    return region


def relax(region, surface=None, reach=0.0, amount=0.7):
    """The free corners slid along the surface towards the middle of their neighbours, then put
    onto `surface` (mesh_distance_core.Nearest) where it is within `reach`."""
    p, f = region.p, region.f
    n = len(p)
    _keys, a, b, _count, _side = edges_of(f, n)
    degree = np.maximum(np.bincount(a, minlength=n) + np.bincount(b, minlength=n), 1)
    middle, normal = np.empty_like(p), np.zeros_like(p)
    faces = _normals(p, f)
    for k in range(3):
        middle[:, k] = (np.bincount(a, p[b, k], n) + np.bincount(b, p[a, k], n)) / degree
        for corner in range(3):
            normal[:, k] += np.bincount(f[:, corner], faces[:, k], n)
    normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-300)[:, None]
    move = middle - p
    move -= normal * _dot(move, normal)[:, None]
    move[region.kind != FREE] = 0.0
    trial = p + amount * move
    after = _normals(trial, f)
    bad = _dot(after, faces) <= 0.2 * np.linalg.norm(after, axis=1) * np.linalg.norm(faces, axis=1)
    held = np.zeros(n, dtype=bool)
    held[f[bad].reshape(-1)] = True
    trial[held] = p[held]
    if surface is not None:
        onto(region, trial, surface, reach)
    else:
        region.p = trial
    return region


def onto(region, points, surface, reach):
    """`points` as the region's corners, the free ones put on the nearest place of `surface`."""
    free = region.kind == FREE
    if free.any():
        points = points.copy()
        points[free] = surface(points[free], reach)
    region.p = points


def even_faces(region, edge, surface, rounds=5, progress=None):
    """Remesh Uniform: every edge about `edge` long."""
    if len(region.f) > 2 * TILE:
        # (a mesh much finer than wanted: the short edges first, piece by piece)
        in_tiles(region, lambda tile, part: merge_edges(
            tile, shorter=edge * 0.8, longest=edge * 4.0 / 3.0), progress, 0.5)
    for turn in range(rounds):
        split_edges(region, edge * 4.0 / 3.0)
        merge_edges(region, shorter=edge * 0.8, longest=edge * 4.0 / 3.0)
        flip_edges(region)
        relax(region, surface, edge)
        if progress is not None:
            progress((turn + 1.0) / rounds)
    return region


def _volume_under(p, f):
    return float(_dot(p[f[:, 0]], np.cross(p[f[:, 1]], p[f[:, 2]])).sum() / 6.0)


def keep_volume(region, before, rounds=2):
    """The free corners of the bent places moved along their normals until the region bounds the
    volume it did (new, bigger flat faces cut under a round surface). `before`: _volume_under of
    the region as it was. A flat place stays flat."""
    for _ in range(rounds):
        p, f = region.p, region.f
        n = len(p)
        faces = _normals(p, f)
        size = np.linalg.norm(faces, axis=1)
        normal, units, area = np.zeros_like(p), np.zeros_like(p), np.zeros(n)
        unit = faces / np.maximum(size, 1e-300)[:, None]
        for corner in range(3):
            area += np.bincount(f[:, corner], size / 6.0, n)
            for k in range(3):
                normal[:, k] += np.bincount(f[:, corner], faces[:, k], n)
        many = np.maximum(np.bincount(f.reshape(-1), minlength=n), 1)
        length = np.linalg.norm(normal, axis=1)
        for corner in range(3):
            for k in range(3):
                units[:, k] += np.bincount(f[:, corner], unit[:, k], n)
        bent = np.linalg.norm(units, axis=1) / many < 1.0 - 1e-6
        move = (region.kind == FREE) & bent & (length > 0)
        # a sharp corner has no one direction to move in
        move &= np.linalg.norm(units, axis=1) / many > 0.85
        total = area[move].sum()
        if total <= 0:
            return region
        step = (before - _volume_under(p, f)) / total
        reach = 0.2 * math.sqrt(4.0 / math.sqrt(3.0) * 0.5 * size.mean())
        step = max(-reach, min(reach, step))
        region.p = p + np.where(move, step, 0.0)[:, None] * normal / np.maximum(length, 1e-300)[:, None]
    return region


def reduce_region(points, facets, inside, tags=None, target=None, tolerance=None, uniform=False,
                  progress=None):
    """Reduce of the faces `inside`: to `target` faces, or within `tolerance` mm. Returns (points,
    facets, tags) of the whole body."""
    region = Region(points, facets, inside, tags)
    count = len(region.f)
    big, rest = count > 2 * TILE, progress
    if big and progress is not None:
        def rest(done):
            progress(0.7 + 0.3 * done)
    if tolerance is not None:
        if big:
            region.q = _quadrics(region, weighted=False)
            in_tiles(region, lambda tile, part: merge_edges(
                tile, tolerance=tolerance, keep_q=True), progress, 0.7)
        merge_edges(region, tolerance=tolerance, progress=rest)
    else:
        target = int(target)
        # (far down: the pieces part of the way, evenly, and the rest where it is flattest)
        if big and 3 * target < count:
            region.q = _quadrics(region, weighted=True)
            in_tiles(region, lambda tile, part: merge_edges(
                tile, target=int(2.5 * target * part), uniform=uniform, keep_q=True), progress, 0.7)
        elif big:
            rest = progress
        merge_edges(region, target=target, uniform=uniform, progress=rest)
    return region.result()


TRIES = 8  # at most, for a tolerance that is held (reduce_within)


def reduce_within(points, facets, inside, tags=None, tolerance=0.05, progress=None):
    """Reduce of the faces `inside`, and measured: the new faces' corners and middles lie within
    `tolerance` mm of the old surface and the old corners within it of the new one. How near the
    merges must stay for that is found on a small piece first (a sixth of the time on a big
    region: each miss was the whole region again)."""
    from . import mesh_distance_core as distance

    points = np.asarray(points, dtype=float).reshape(-1, 3)
    facets = np.asarray(facets, dtype=np.int64).reshape(-1, 3)
    inside = np.asarray(inside, dtype=bool)
    rest = int((~inside).sum())

    def holds(old, result, outside):
        tris = result[0][result[1][outside:]]
        corners = points[np.unique(facets[old])]
        corners = corners[:: max(1, len(corners) // 20000)]
        return not (old_surface.strays(tris.reshape(-1, 3)) or old_surface.strays(tris.mean(axis=1))
                    or distance.Surface(tris, tolerance).strays(corners))

    aim = tolerance
    picked = np.flatnonzero(inside)
    if len(picked) > 2 * TILE:
        whole = Region(points, facets, inside)
        pieces = _tiles(whole, TILE // 3)
        # (the region's own faces keep their order in it)
        for piece in (pieces[0], pieces[len(pieces) // 2]):
            some = np.zeros(len(facets), dtype=bool)
            some[picked[piece]] = True
            old_surface = distance.Surface(points[facets[some]], tolerance)
            for _ in range(TRIES):
                if progress is not None:
                    progress(0.0)
                small = facets[some]
                result = reduce_region(points, small, np.ones(len(small), bool), tolerance=aim)
                if holds(some, result, 0):
                    break
                aim *= 0.7
    old_surface = distance.Surface(points[facets[inside]], tolerance)
    for _ in range(TRIES):
        result = reduce_region(points, facets, inside, tags, tolerance=aim, progress=progress)
        if holds(inside, result, rest):
            return result
        aim *= 0.7
    tags = np.zeros(len(facets), np.int64) if tags is None else np.asarray(tags, np.int64)
    return points, facets, tags


def remesh_region(points, facets, inside, tags=None, edge=1.0, uniform=False, smooth_rounds=0,
                  sharp=False, keep_open=False, progress=None):
    """Remesh of the faces `inside` with edges about `edge` long: Uniform, or Adaptive (made even
    and finer first, then merged where the surface is flat). The faces outside stay as they are,
    but for those Uniform cuts at the rim (split_rim). Returns (points, facets, tags)."""

    def part(low, high):
        if progress is None:
            return None
        return lambda done: progress(low if done is None else low + (high - low) * done)

    from . import mesh_distance_core as distance

    if uniform:
        points, facets = np.asarray(points, float), np.asarray(facets, np.int64)
        tags = np.zeros(len(facets), np.int64) if tags is None else np.asarray(tags, np.int64)
        points, facets, inside, tags = split_rim(points, facets, np.asarray(inside, bool), tags, edge)
    region = Region(points, facets, inside, tags, sharp=sharp, keep_open=keep_open)
    surface = distance.Nearest(region.triangles())
    before = _volume_under(region.p, region.f)
    if uniform:
        even_faces(region, edge, surface, progress=part(0.0, 0.95))
    else:
        wanted = max(4, int(round(region.area() / (0.4330127018922193 * edge * edge))))
        even_faces(region, 0.55 * edge, surface, rounds=3, progress=part(0.0, 0.5))
        merge_edges(region, target=wanted, progress=part(0.5, 0.9))
        flip_edges(region, passes=1)
        for _ in range(int(smooth_rounds)):
            relax(region, surface, 0.5 * edge, amount=0.5)
    keep_volume(region, before)
    if progress is not None:
        progress(1.0)
    return region.result()
