# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > Utilities: Repair Body, Make Uniform, and a mesh turned into a form (no Qt, no FreeCAD:
numpy only). A solid's faces into a form: form_convert.py.

look(cage) says what is there, repair(cage) puts right what can be, uniform(cage) spreads the
points evenly without changing the surface more than it must, from_mesh(...) makes the cage whose
surface passes through a mesh's corners."""

import math

import numpy as np

from . import form_cage as fc, form_create, form_modify_base as base, form_subdiv as fs
from . import form_symmetry as symmetry

FormError = fc.FormError
MOST_FACES = 10000  # of a mesh that is turned into a form


# -------------------------------------------------------------------- what there is
def look(cage, crossings=True):
    """{"stars": points where other than four faces meet, "tees": T points, "error stars": points in
    which two parts of the body only touch, "error tees": T points that do not lie on their side,
    "free": open edges, "crossings": faces that go through another}. The first two are ordinary, the
    next two and the last keep a body from becoming a solid."""
    around, rim = cage.around(), {i for e in cage.rim() for i in e}
    tees = set(cage.tees)
    stars = [
        i for i, there in enumerate(around) if i not in rim and i not in tees and len(there) != 4
    ]
    # (a side's end with a T point on it has one face less there than it seems)
    ends = {i for side in cage.tees.values() for i in side}
    stars = [i for i in stars if i not in ends or len(around[i]) not in (3, 4)]
    stars += [i for i in rim - tees if len(around[i]) > 2]
    lost = []
    for p, (a, b) in cage.tees.items():
        side = cage.points[b] - cage.points[a]
        size = float(np.linalg.norm(side))
        t = float((cage.points[p] - cage.points[a]) @ side) / max(size * size, 1e-300)
        off = float(np.linalg.norm(cage.points[a] + t * side - cage.points[p]))
        if not 1e-6 < t < 1 - 1e-6 or off > 0.25 * size:
            lost.append(p)
    return {
        "stars": sorted(set(stars)),
        "tees": sorted(tees),
        "error stars": _touching(cage),
        "error tees": sorted(lost),
        "free": sorted(cage.rim()),
        "crossings": crossing(cage) if crossings else [],
    }


def _fans(cage, point, there, edges):
    """The faces at a point, as groups that go on into each other over an edge."""
    left, out = set(there), []
    while left:
        group, todo = set(), [min(left)]
        while todo:
            f = todo.pop()
            if f in group:
                continue
            group.add(f)
            face = cage.faces[f]
            k = face.index(point)
            for other in (face[k - 1], face[(k + 1) % len(face)]):
                todo += [g for g in edges[fc.edge(point, other)] if g in left and g not in group]
        left -= group
        out.append(sorted(group))
    return out


def _touching(cage):
    edges, busy = cage.edges(), {i for k, side in cage.tees.items() for i in (k, *side)}
    return [i for i, there in enumerate(cage.around())
            if i not in busy and len(there) > 1 and len(_fans(cage, i, there, edges)) > 1]  # fmt: skip


def crossing(cage, levels=None):
    """The faces of the cage whose smooth surface goes through that of another one."""
    if not cage.faces:
        return []
    if cage.tees:
        cage = base.without_tees(cage)
    levels = levels or (3 if len(cage.faces) < 60 else 2 if len(cage.faces) < 600 else 1)
    made = fs.Refined(cage, levels)
    q = made.quads
    corners = np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
    source = np.concatenate([made.source, made.source])
    one, two = _near_pairs(made.points[corners])
    apart = ~(corners[one][:, :, None] == corners[two][:, None, :]).any(axis=(1, 2))
    one, two = one[apart], two[apart]
    hit = _cut(made.points[corners], one, two) | _cut(made.points[corners], two, one)
    return sorted({int(f) for f in np.concatenate([source[one[hit]], source[two[hit]]])})


def _near_pairs(triangles):
    """Pairs of triangles whose boxes overlap: a grid of cells as large as the larger triangles."""
    low, high = triangles.min(axis=1), triangles.max(axis=1)
    size = max(float(np.percentile((high - low).max(axis=1), 90)), 1e-9)
    start, stop = np.floor(low / size).astype(int), np.floor(high / size).astype(int)
    cells = {}
    for t, (a, b) in enumerate(zip(start.tolist(), stop.tolist())):
        if (b[0] - a[0] + 1) * (b[1] - a[1] + 1) * (b[2] - a[2] + 1) > 4096:
            b = [min(x, y + 15) for x, y in zip(b, a)]
        for x in range(a[0], b[0] + 1):
            for y in range(a[1], b[1] + 1):
                for z in range(a[2], b[2] + 1):
                    cells.setdefault((x, y, z), []).append(t)
    pairs = []
    for there in cells.values():
        if len(there) > 1:
            t = np.array(there)
            i, j = np.triu_indices(len(t), 1)
            pairs.append(np.column_stack([t[i], t[j]]))
    if not pairs:
        return np.zeros(0, int), np.zeros(0, int)
    pairs = np.unique(np.vstack(pairs), axis=0)
    a, b = pairs.T
    ok = ((low[a] <= high[b]) & (low[b] <= high[a])).all(axis=1)
    return a[ok], b[ok]


def _cut(triangles, one, two):
    """Whether a side of triangle one[i] goes through triangle two[i]."""
    a, b, c = (triangles[two][:, k] for k in range(3))
    normal = np.cross(b - a, c - a)
    out = np.zeros(len(one), dtype=bool)
    with np.errstate(divide="ignore", invalid="ignore"):
        for k in range(3):
            p, q = triangles[one][:, k], triangles[one][:, (k + 1) % 3]
            h1 = np.einsum("ij,ij->i", p - a, normal)
            h2 = np.einsum("ij,ij->i", q - a, normal)
            t = h1 / (h1 - h2)
            x = p + t[:, None] * (q - p)
            inside = h1 * h2 < 0
            for u, v in ((a, b), (b, c), (c, a)):
                inside &= np.einsum("ij,ij->i", np.cross(v - u, x - u), normal) > 0
            out |= inside
    return out


# -------------------------------------------------------------------- Repair Body
def repair(cage, tolerance=0.01):
    """(Cage, [plain sentences on what was done and what is left]). Doubled and empty faces go, open
    edges within the tolerance are welded, faces look the same way round, points where parts only
    touch are taken apart, T points come back to their side, and places where the surface goes
    through itself are smoothed until it does not (or said when that does not help)."""
    said = []
    out = _cleaned(cage, said)
    out, welds = form_create.welded(out, float(tolerance))
    if welds:
        said.append("%d open points were welded." % welds)
    if out.problems():
        turned = form_create._agree(out)
        if turned is None:
            said.append("More than two faces meet at an edge: delete one of them.")
        else:
            out = turned
            said.append("Faces that were inside out were turned.")
    apart = _touching(out)
    if apart and not out.problems():
        out = _taken_apart(out, apart)
        said.append("%d points where parts only touched were taken apart." % len(apart))
    lost = look(out, False)["error tees"] if out.tees else []
    if lost:
        points = out.points.copy()
        for side, on in out.split_sides().items():
            if set(on) & set(lost):
                for k, p in enumerate(on):
                    t = (k + 1) / (len(on) + 1)
                    points[p] = (1 - t) * points[side[0]] + t * points[side[1]]
        out = out.copy(points)
        said.append("%d T points were put back on their edge." % len(lost))
    if not out.problems():
        first = crossing(out)
        if first:
            out, left = _uncrossed(out, first)
            if len(left) < len(first):
                said.append("%d faces no longer cross another one." % (len(first) - len(left)))
            if left:
                said.append("%d faces still cross another one: move them apart." % len(left))
    if out.symmetry:
        out = symmetry.kept(out)
    return out, said or ["Nothing had to be repaired."]


def _cleaned(cage, said):
    faces, seen = [], set()
    for face in cage.faces:
        short = [i for k, i in enumerate(face) if i != face[k - 1]]
        if len(short) < 3 or len(set(short)) != len(short) or frozenset(short) in seen:
            continue
        seen.add(frozenset(short))
        faces.append(tuple(short))
    if len(faces) != len(cage.faces):
        said.append("%d empty or doubled faces were taken out." % (len(cage.faces) - len(faces)))
    if not faces:
        raise FormError("Nothing would be left of the form.")
    return base.rebuild(cage, faces)[0]


def _taken_apart(cage, points):
    """Every group of faces at these points gets a point of its own there."""
    places, faces, creases = cage.points.tolist(), [list(f) for f in cage.faces], set(cage.creases)
    corners, frozen = set(cage.corners), set(cage.frozen)
    edges, around = cage.edges(), cage.around()
    for p in points:
        for group in _fans(cage, p, around[p], edges)[1:]:
            new = len(places)
            places.append(places[p])
            corners |= {new} if p in corners else set()
            frozen |= {new} if p in frozen else set()
            for f in group:
                k = faces[f].index(p)
                for other in (cage.faces[f][k - 1], cage.faces[f][(k + 1) % len(faces[f])]):
                    if fc.edge(p, other) in creases:
                        creases.add(fc.edge(new, other))
                faces[f][k] = new
    out = fc.Cage(places, faces, (), corners, cage.tees, frozen, cage.symmetry, cage.knots)
    out.creases = {e for e in creases if e in out.edges()}
    return out


def _uncrossed(cage, faces, rounds=30):
    """Points of the crossing faces drawn to the middle of their neighbours, a little each round."""
    best, left = cage, faces
    now, near = cage, cage.neighbours()
    for _ in range(rounds):
        mine = {i for f in faces for i in now.faces[f]} - cage.frozen
        points = now.points.copy()
        for i in mine:
            points[i] = 0.5 * now.points[i] + 0.5 * now.points[list(near[i])].mean(axis=0)
        now = now.copy(points)
        if now.symmetry:
            now = symmetry.kept(now)
        faces = crossing(now)
        if len(faces) < len(left):
            best, left = now, faces
        if not faces:
            break
        faces = sorted(set(faces) | set(left))
    return best, left


# -------------------------------------------------------------------- Make Uniform
def uniform(cage, faces=(), convert_tees=False, rounds=60):
    """The points of the picked bodies (one face of each; none: all) spread evenly over the surface
    there is: each goes to the middle of its faces and back to the surface. Open edges, creases,
    held and frozen points stay. convert_tees: lines that end at a T point go on to the far side."""
    if convert_tees and cage.tees:
        cage = without_tees(cage)
    flat = base.without_tees(cage)
    whole = [set(piece) for piece in cage.bodies() if not faces or set(piece) & set(faces)]
    mine = {i for piece in whole for f in piece for i in cage.faces[f]}
    stay = set(cage.corners) | set(cage.frozen) | {i for e in cage.creases for i in e}
    stay |= {i for e in cage.rim() for i in e} | set(cage.tees)
    free = np.array(sorted(mine - stay), dtype=int)
    if not len(free):
        return cage
    skin = _Skin(fs.Refined(flat, 3 if len(flat.faces) < 150 else 2))
    made, points = fs.Refined(flat, 1), cage.points.copy()
    around = [np.array(there) for there in flat.around()]
    corner = np.array([i for f in flat.faces for i in f])
    owner = np.array([k for k, f in enumerate(flat.faces) for _ in f])
    count, after = np.bincount(owner), np.array([i for f in flat.faces for i in (*f[1:], f[0])])
    small = 1e-4 * float(np.ptp(points, axis=0).max())
    for turn in range(rounds + 4):  # (the last four only back onto the surface)
        if turn < rounds:
            middles = np.column_stack(
                [np.bincount(owner, points[corner, d]) / count for d in range(3)]
            )
            a, b = points[corner] - middles[owner], points[after] - middles[owner]
            area = np.bincount(
                owner, np.linalg.norm(np.cross(a, b), axis=1)
            )  # (large faces pull more)
            want = np.array(
                [area[around[i]] @ middles[around[i]] / area[around[i]].sum() for i in free]
            )
            before = points[free]
            points[free] += 0.5 * (want - before)
        on = made.places(points)[free]
        points[free] += skin.nearest(on) - on
        if turn < rounds and abs(points[free] - before).max() < small:
            break
    out = cage.copy(points)
    return symmetry.kept(out) if out.symmetry else out


class _Skin:
    """The nearest place on a surface: at the nearest of its points, on the small faces round it."""

    def __init__(self, made):
        q = made.quads
        self.points = made.points
        self.triangles = np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
        corners = self.triangles.ravel()
        order = np.argsort(corners, kind="stable")
        begin = np.searchsorted(corners[order], np.arange(len(self.points) + 1))
        most = int(np.diff(begin).max())
        slot = np.minimum(begin[:-1, None] + np.arange(most), begin[1:, None] - 1)
        self.at = order[slot] // 3  # (point, its triangles; the last one again where it has fewer)
        self.square = (self.points**2).sum(axis=1)

    def nearest(self, places):
        out = np.empty_like(places)
        for k in range(0, len(places), 256):
            part = places[k : k + 256]
            i = (self.square - 2.0 * part @ self.points.T).argmin(axis=1)
            spots = _on_triangles(part[:, None], self.points[self.triangles[self.at[i]]])
            best = ((spots - part[:, None]) ** 2).sum(axis=2).argmin(axis=1)
            out[k : k + 256] = spots[np.arange(len(part)), best]
        return out


def _dot(a, b):
    return (a * b).sum(axis=-1)


def _on_triangles(p, triangles):
    """The place of each triangle (..., 3 corners, 3) nearest to p (..., 3)."""
    a, b, c = (triangles[..., k, :] for k in range(3))
    normal = np.cross(b - a, c - a)
    size = np.maximum(_dot(normal, normal), 1e-300)
    foot = p - normal * (_dot(p - a, normal) / size)[..., None]
    inside, spot, least = np.ones(size.shape, dtype=bool), None, None
    for u, v in ((a, b), (b, c), (c, a)):
        way = v - u
        inside &= _dot(np.cross(way, foot - u), normal) >= 0
        t = np.clip(_dot(p - u, way) / np.maximum(_dot(way, way), 1e-300), 0, 1)
        on = u + t[..., None] * way
        far = _dot(on - p, on - p)
        if spot is None:
            spot, least = on, far
        else:
            spot, least = np.where((far < least)[..., None], on, spot), np.minimum(far, least)
    return np.where(inside[..., None], foot, spot)


def without_tees(cage):
    """The cage with every line that ends at a T point drawn on across the faces ahead, until it meets
    another one, an open edge or a face without an opposite side."""
    now = cage
    for _ in range(20 * len(cage.tees) + 20 * len(cage.faces)):
        if not now.tees:
            break
        now = _one_on(now)
    return now


def _one_on(cage):
    """One T point's line drawn on over the face it ends at."""
    sides, edges = cage.split_sides(), cage.edges()
    p = min(cage.tees)
    a, b = cage.tees[p]
    f = edges[(a, b)][0]
    face, points, tees = cage.faces[f], cage.points, dict(cage.tees)
    k = next(i for i in range(len(face)) if fc.edge(face[i], face[(i + 1) % len(face)]) == (a, b))
    face = face[k:] + face[:k]
    a, b = face[0], face[1]  # (as the face runs)
    creases, faces, new = set(cage.creases), list(cage.faces), points.tolist()

    def cut(side, spot):
        """The side's crease and other T points go to its two halves."""
        if side in creases:
            creases.update((fc.edge(side[0], spot), fc.edge(spot, side[1])))
        for q in sides.get(side, ()):
            if q != spot and q in tees:
                before = np.linalg.norm(points[q] - points[side[0]])
                here = np.linalg.norm(np.array(new[spot]) - points[side[0]])
                tees[q] = fc.edge(side[0], spot) if before < here else fc.edge(spot, side[1])

    del tees[p]
    if len(face) != 4:  # (no opposite side: the face takes the point as a corner)
        cut(fc.edge(a, b), p)
        faces[f] = (a, p, *face[1:])
    else:
        c, d = face[2], face[3]
        far, there = fc.edge(c, d), sides.get(fc.edge(c, d), [])
        part = np.linalg.norm(points[p] - points[a]) / np.linalg.norm(points[b] - points[a])
        place = points[d] + part * (points[c] - points[d])
        width = np.linalg.norm(points[c] - points[d])
        near = [q for q in there if np.linalg.norm(points[q] - place) < 0.3 * width]
        if near:
            q = min(near, key=lambda i: float(np.linalg.norm(points[i] - place)))
            del tees[q]
        else:
            q = len(new)
            new.append(place.tolist())
            big = next((s for s, on in sides.items() if s != far and _between(s, on, far)), None)
            if len(edges[far]) == 2:
                tees[q] = far
            elif big is not None:
                tees[q] = big
        cut(fc.edge(a, b), p)
        cut(far, q)
        faces[f] = (a, p, q, d)
        faces.append((p, b, c, q))
    out = fc.Cage(new, faces, (), cage.corners, None, cage.frozen, cage.symmetry)
    there = out.edges()
    out.creases = {e for e in creases if e in there}
    out.tees = {k: v for k, v in tees.items() if v in there}
    return out


def _between(side, on, piece):
    chain = [side[0], *on, side[1]]
    return any(fc.edge(x, y) == piece for x, y in zip(chain, chain[1:]))


# -------------------------------------------------------------------- a mesh -> a form
def from_mesh(points, faces, crease_angle=None, near=None):
    """(Cage, how many faces have other than four corners): the form whose surface passes through the
    corners of a mesh. Pairs of triangles become four-cornered faces where that makes good ones.
    crease_angle: edges that bend more than this stay sharp (None: all are smoothed)."""
    points = np.asarray(points, dtype=float).reshape(-1, 3)
    if not len(faces):
        raise FormError("The mesh has no faces.")
    if len(faces) > MOST_FACES * (2 if len(faces[0]) == 3 else 1):
        raise FormError("The mesh has %d faces, a form at most %d. Reduce the mesh first."
                        % (len(faces), MOST_FACES))  # fmt: skip
    size = float(np.ptp(points, axis=0).max())
    spot, there = symmetry._spots(points, near or 1e-6 * max(size, 1e-6))
    rings = []
    for face in faces:
        ring = [int(spot[i]) for i in face]
        ring = [i for k, i in enumerate(ring) if i != ring[k - 1]]
        if len(ring) >= 3 and len(set(ring)) == len(ring):
            rings.append(tuple(ring))
    if not rings:
        raise FormError("The mesh has no faces.")
    cage = fc.compact(fc.Cage(there, rings))[0]
    if cage.problems():
        turned = form_create._agree(cage)
        if turned is None:
            raise FormError(
                "More than two faces of the mesh meet at an edge. Repair the mesh first."
            )
        cage = turned
    apart = _touching(cage)
    cage = _taken_apart(cage, apart) if apart else cage
    cage = paired(cage)
    if crease_angle is not None:
        cage.creases = _bends(cage, math.radians(float(crease_angle)))
    cage = form_create.outward(form_create.through(cage, cage.points))
    return cage, sum(len(f) != 4 for f in cage.faces)


def _normals(cage):
    out = np.zeros((len(cage.faces), 3))
    for f, face in enumerate(cage.faces):
        p = cage.points[list(face)]
        n = np.cross(p - p[0], np.roll(p, -1, axis=0) - p[0]).sum(axis=0)
        out[f] = n / max(np.linalg.norm(n), 1e-300)
    return out


def _bends(cage, angle):
    normals = _normals(cage)
    return {e for e, there in cage.edges().items()
            if len(there) == 2 and float(normals[there[0]] @ normals[there[1]]) < math.cos(angle)}  # fmt: skip


def paired(cage):
    """Triangles joined in pairs to four-cornered faces, the best pairs first (flat and square)."""
    normals, pairs = _normals(cage), []
    for (a, b), there in cage.edges().items():
        if len(there) != 2 or any(len(cage.faces[f]) != 3 for f in there):
            continue
        f, g = there
        face = cage.faces[f]
        k = next(i for i in range(3) if face[i] not in (a, b))
        c, one, two = face[k], face[(k + 1) % 3], face[(k + 2) % 3]
        d = next(i for i in cage.faces[g] if i not in (a, b))
        ring = (c, one, d, two)
        p = cage.points[list(ring)]
        ways = np.roll(p, -1, axis=0) - p
        ways /= np.maximum(np.linalg.norm(ways, axis=1), 1e-300)[:, None]
        square = abs(np.einsum("ij,ij->i", ways, np.roll(ways, -1, axis=0))).max()
        flat = 1.0 - float(normals[f] @ normals[g])
        if c != d and square < 0.9 and flat < 0.3:
            pairs.append((square + 2.0 * flat, f, g, ring))
    used, faces = set(), []
    for _cost, f, g, ring in sorted(pairs):
        if f not in used and g not in used:
            used.update((f, g))
            faces.append(ring)
    faces += [face for f, face in enumerate(cage.faces) if f not in used]
    return base.rebuild(cage, faces)[0]
