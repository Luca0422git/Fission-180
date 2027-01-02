# SPDX-License-Identifier: LGPL-2.1-or-later
"""The MESH tab without FreeCAD or Qt (unit tested): Fusion's choices and defaults, how a
dialog value becomes an algorithm's setting, and the mesh algorithms FreeCAD lacks: open
edges and holes, the region a plane cut leaves open (with islands and holes in it), face
groups by angle, splitting long edges without opening cracks, welding open edges (Repair's
stitch) and the voxel rebuild (Repair > Rebuild, Remesh Uniform).

A mesh here is two plain lists: points [(x, y, z)] and facets [(a, b, c)], each facet
counter-clockwise seen from outside (the STL / FreeCAD convention). Spec and sources:
docs/fission180/parity/mesh.md."""

import math

from . import mesh_fast_core as fast
from .i18n import tr, trn

# ----------------------------------------------------------------------------- choices
# Repair (PREPARE > Repair): least to most invasive, Fusion's order. Fusion's API starts at
# Stitch and Remove.
REPAIR_TYPES = [tr("Close Holes"), tr("Stitch and Remove"), tr("Wrap"), tr("Rebuild")]
DEFAULT_REPAIR = REPAIR_TYPES[1]
REBUILD_TYPES = [tr("Fast"), tr("Preserve Sharp Edges"), tr("Accurate"), tr("Blocky")]
DEFAULT_REBUILD = "Fast"
REBUILD_DENSITY = (8, 256, 128)  # (lowest, highest, Fusion's default): cells along the longest side

# Remesh: Density 0..1 (0.25), Shape Preservation 0..1 (0.5, Adaptive only).
REMESH_TYPES = [tr("Adaptive"), tr("Uniform")]
REMESH_DENSITY = 0.25
SHAPE_PRESERVATION = 0.5

# Reduce: the target, and how the faces are laid out (Proportion / Face Count only).
REDUCE_TARGETS = [tr("Tolerance"), tr("Proportion"), tr("Face Count")]
REDUCE_TYPES = [tr("Adaptive"), tr("Uniform")]
DEFAULT_TOLERANCE = 0.05  # mm (Fusion's API starts at 0, which reduces nothing: a guess)
DEFAULT_PROPORTION = 50.0  # percent (a guess)

# Smooth: Smoothness 0..1 (Fusion's API default is 0.02).
DEFAULT_SMOOTHNESS = 0.02

# Plane Cut
CUT_TYPES = [tr("Trim"), tr("Split Body"), tr("Split Faces")]
FILL_TYPES = [tr("No Fill"), tr("Uniform"), tr("Minimal")]
DEFAULT_FILL = "Uniform"  # (a guess: Fusion's page does not say)

# Separate, Combine, Erase and Fill, Generate Face Groups, Shell
SEPARATE_TYPES = [tr("Mesh Shells"), tr("All Face Groups"), tr("Select Face Groups")]
COMBINE_OPERATIONS = [tr("Join"), tr("Cut"), tr("Intersect"), tr("Merge")]
ERASE_FILL_TYPES = [tr("Uniform"), tr("Minimal")]
ERASE_DENSITY = 0.5
FACE_GROUP_METHODS = [tr("Fast"), tr("Accurate")]
ANGLE_THRESHOLD = math.degrees(0.436)  # Fusion's API default 0.436 rad = 25 degrees
MIN_GROUP_SIZE = 0.02  # fraction of the body's area
BOUNDARY_TOLERANCE = 0.001  # fraction of the body's largest size
SCALE_TYPES = [tr("Uniform"), tr("Non Uniform")]
SCALE_ABOUT = [tr("Middle of the body"), tr("Middle of its bottom"), tr("Origin")]  # what stays in place
DEFAULT_SHELL = 2.0  # mm (a guess)

# Tessellate: Fusion's refinement presets (the same as its Save As Mesh / 3D Print ones).
TESSELLATE_REFINEMENTS = [tr("Low"), tr("Medium"), tr("High"), tr("Custom", about="how fine a mesh is: own numbers")]

BIG_MESH = 250000  # facets: above this the dialogs say a step can take a while


class MeshError(ValueError):
    """Something the mesh or the values do not allow; the text says why and what to try."""


# ----------------------------------------------------------------------------- vectors
def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def scale(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def length(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def unit(a):
    n = length(a)
    if n < 1e-300:
        raise MeshError(tr("A direction of zero length."))
    return (a[0] / n, a[1] / n, a[2] / n)


def facet_normal(points, facet):
    """Not normalised: its length is twice the facet's area."""
    a, b, c = (points[i] for i in facet)
    return cross(sub(b, a), sub(c, a))


def facet_area(points, facet):
    return 0.5 * length(facet_normal(points, facet))


def centroid(points, facet):
    a, b, c = (points[i] for i in facet)
    return ((a[0] + b[0] + c[0]) / 3.0, (a[1] + b[1] + c[1]) / 3.0, (a[2] + b[2] + c[2]) / 3.0)


def bounds(points):
    if hasattr(points, "dtype"):
        return tuple(points.min(axis=0).tolist()), tuple(points.max(axis=0).tolist())
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    zs = [p[2] for p in points]
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def diagonal(points):
    lo, hi = bounds(points)
    return length(sub(hi, lo))


def rotate(vector, axis, degrees):
    """Rodrigues' rotation of `vector` about the unit `axis`."""
    t = math.radians(degrees)
    c, s = math.cos(t), math.sin(t)
    k = unit(axis)
    kv = cross(k, vector)
    kd = dot(k, vector) * (1.0 - c)
    return (
        vector[0] * c + kv[0] * s + k[0] * kd,
        vector[1] * c + kv[1] * s + k[1] * kd,
        vector[2] * c + kv[2] * s + k[2] * kd,
    )


# ----------------------------------------------------------------------------- dialog values
def clamp(value, lo, hi):
    return max(lo, min(hi, value))


def reduce_target_count(current, target, proportion=DEFAULT_PROPORTION, face_count=None):
    """The number of faces Reduce aims for (None for Tolerance, which stops at a deviation).
    Fusion's Proportion is the percentage of faces kept."""
    if target == "Tolerance":
        return None
    if target == "Proportion":
        wanted = int(round(current * clamp(float(proportion), 0.0, 100.0) / 100.0))
    elif target == "Face Count":
        wanted = int(face_count if face_count is not None else current // 2)
    else:
        raise MeshError(tr("Unknown Reduce target: {target}", target=target))
    if wanted < 4:
        raise MeshError(tr("A closed mesh needs at least 4 faces: ask for more than {wanted}.", wanted="%d" % (wanted),))
    if wanted >= current:
        raise MeshError(
            tr("The body has {current} faces already: ask for fewer to reduce it (Remesh makes more).", current="%d" % (current),)
        )
    return wanted


def quadric_tolerance(deviation):
    """FreeCAD's decimation stops on a quadric error (about a squared distance): Fusion's
    Tolerance is a distance in mm."""
    deviation = float(deviation)
    if deviation <= 0:
        raise MeshError(tr("The tolerance must be more than 0 mm."))
    return deviation * deviation


def remesh_edge_length(diag, density):
    """Target edge length of Remesh. Density 0 is very coarse (a tenth of the body's
    diagonal), 1 very fine (a thousandth); Fusion's default 0.25 gives about 3 %."""
    density = clamp(float(density), 0.0, 1.0)
    return diag * 10.0 ** (-1.0 - 2.0 * density)


def remesh_face_count(area, edge):
    """About how many faces of side `edge` cover `area` (equilateral triangles)."""
    if edge <= 0:
        return 0
    return int(round(area / (0.4330127018922193 * edge * edge)))


def smooth_iterations(smoothness):
    """Smoothness 0..1 to rounds of Taubin smoothing (which keeps the volume, unlike plain
    Laplace): 0.02 (Fusion's default) gives a light 2, 1.0 a heavy 60."""
    smoothness = clamp(float(smoothness), 0.0, 1.0)
    if smoothness <= 0:
        return 0
    return max(1, int(round(1 + 59 * smoothness)))


TAUBIN_LAMBDA = 0.5
TAUBIN_MU = -0.53


def taubin_keep_volume(points, facets, rounds, lam=TAUBIN_LAMBDA, mu=TAUBIN_MU,
                       as_array=False, progress=None):
    """Taubin smoothing (each round: every point moved `lam` of the way to the middle of its
    neighbours, then `mu` back), then the volume it took put back: every point moved along its
    normal by (volume lost) / (area), twice. Points on an open edge stay where they are. Returns
    the new points (as tuples, or the numpy array)."""
    import numpy as np

    p = np.array(points, dtype=float).reshape(-1, 3)
    f = np.array(facets, dtype=np.int64).reshape(-1, 3)
    if not len(f) or rounds <= 0:
        return p if as_array else [tuple(q) for q in p.tolist()]
    centre = 0.5 * (p.min(axis=0) + p.max(axis=0))
    p = p - centre
    u = f.reshape(-1)
    v = np.roll(f, -1, axis=1).reshape(-1)
    key = np.minimum(u, v) * len(p) + np.maximum(u, v)
    _keys, counts = np.unique(key, return_counts=True)
    a, b = _keys // len(p), _keys % len(p)  # each edge once
    degree = np.bincount(np.concatenate([a, b]), minlength=len(p)).astype(float)
    degree[degree == 0] = 1.0
    # points on an open edge (an edge of one facet only) stay: the body's rim keeps its place
    open_keys = _keys[counts == 1]
    fixed = np.zeros(len(p), dtype=bool)
    if len(open_keys):
        fixed[open_keys // len(p)] = True
        fixed[open_keys % len(p)] = True

    def laplace(q):
        total = np.empty_like(q)
        for k in range(3):  # (bincount: np.add.at's sums, ten times as fast)
            total[:, k] = np.bincount(a, q[b, k], len(q)) + np.bincount(b, q[a, k], len(q))
        move = total / degree[:, None] - q
        move[fixed] = 0.0
        return move

    def measure(q):
        x, y, z = q[f[:, 0]], q[f[:, 1]], q[f[:, 2]]
        n = np.cross(y - x, z - x)
        vol = float(np.einsum("ij,ij->i", x, np.cross(y, z)).sum() / 6.0)
        return vol, n

    start = float((p.max(axis=0) - p.min(axis=0)).max())
    before, _n = measure(p)
    for turn in range(int(rounds)):
        if progress is not None:
            progress(turn / rounds)
        p = p + lam * laplace(p)
        p = p + mu * laplace(p)
    smoothed = p
    p = _put_volume_back(p, f, before, fixed)
    if not len(open_keys) and abs(measure(p)[0] - before) > 0.005 * abs(before):
        # a body of few, big faces shrinks to a crumb, which moving its faces out along their
        # normals blew up (a 10 mm cube at 0.5: 750,000,000,000 mm3): made bigger as it is
        p = _scaled_to_volume(smoothed, f, before, measure, start)
    if as_array:
        return p + centre
    return [tuple(q) for q in (p + centre).tolist()]


def _scaled_to_volume(p, f, before, measure, size):
    """The smoothed points made bigger about their middle until they enclose `before`
    (`size`: the body's longest side as it came)."""
    import numpy as np

    after = measure(p)[0]
    if after and before and after / before > 1e-9:
        middle = p[f.reshape(-1)].mean(axis=0)
        p = middle + (p - middle) * (before / after) ** (1.0 / 3.0)
        # (much longer than it was, it has become a needle or a flake)
        if (p.max(axis=0) - p.min(axis=0)).max() <= 2.0 * size:
            return p
    raise MeshError(
        tr("The body has too few faces to smooth this much: Remesh it first (finer faces), or "
        "use less Smoothness.")
    )


def keep_volume(points, facets, volume, rounds=2, as_array=False):
    """The points moved along their normals so the closed mesh encloses `volume` again
    (Smooth, Remesh). Points on an open edge stay."""
    import numpy as np

    p = np.array(points, dtype=float).reshape(-1, 3)
    f = np.array(facets, dtype=np.int64).reshape(-1, 3)
    if not len(f):
        return p if as_array else [tuple(q) for q in p.tolist()]
    centre = 0.5 * (p.min(axis=0) + p.max(axis=0))
    u = f.reshape(-1)
    v = np.roll(f, -1, axis=1).reshape(-1)
    key = np.minimum(u, v) * len(p) + np.maximum(u, v)
    keys, counts = np.unique(key, return_counts=True)
    fixed = np.zeros(len(p), dtype=bool)
    open_keys = keys[counts == 1]
    fixed[open_keys // len(p)] = True
    fixed[open_keys % len(p)] = True
    moved = _put_volume_back(p - centre, f, float(volume), fixed, rounds)
    if as_array:
        return moved + centre
    return [tuple(q) for q in (moved + centre).tolist()]


def _put_volume_back(p, f, before, fixed, rounds=2):
    """p (numpy, about the mesh's middle) moved along the normals by (volume missing) /
    (area), `rounds` times, so it encloses `before` again."""
    import numpy as np

    for _ in range(rounds):
        x, y, z = p[f[:, 0]], p[f[:, 1]], p[f[:, 2]]
        n = np.cross(y - x, z - x)
        after = float(np.einsum("ij,ij->i", x, np.cross(y, z)).sum() / 6.0)
        area = 0.5 * float(np.linalg.norm(n, axis=1).sum())
        if area <= 0:
            break
        normals = np.zeros_like(p)
        for k in range(3):
            for axis in range(3):
                normals[:, axis] += np.bincount(f[:, k], n[:, axis], len(p))
        length = np.linalg.norm(normals, axis=1)
        length[length == 0] = 1.0
        normals /= length[:, None]
        normals[fixed] = 0.0
        p = p + ((before - after) / area) * normals
    return p


def rebuild_cell(size, density):
    """Edge of a voxel cell: the body's longest side split into `density` cells (8..256)."""
    lo, hi, _default = REBUILD_DENSITY
    density = int(clamp(int(round(density)), lo, hi))
    if size <= 0:
        raise MeshError(tr("The body has no size."))
    return size / float(density)


def erase_fill_area(mean_area, density):
    """Largest triangle of an Erase and Fill (Uniform): Density 0..1 from 4 times the body's
    mean triangle (coarse) down to a sixteenth of it (fine)."""
    density = clamp(float(density), 0.0, 1.0)
    return mean_area * 4.0 * 64.0 ** (-density)


# ----------------------------------------------------------------------------- topology
def edge_facets(facets):
    """{(a, b) with a < b: [indices of the facets on it]}."""
    found = {}
    get = found.get
    for index, (a, b, c) in enumerate(facets):
        for u, v in ((a, b), (b, c), (c, a)):
            key = (u, v) if u < v else (v, u)
            entry = get(key)
            if entry is None:
                found[key] = [index]
            else:
                entry.append(index)
    return found


MANY_FACETS = 5000  # from here on the edges are counted with numpy (the same answers, faster)


def facet_pairs(f, n):
    """(f, g, u, v): the two facets on each edge that has just two (numpy; `n` points), f before g,
    in the order the edges are met going through the facets; (u, v) as facet f runs it."""
    import numpy as np

    u, v = f.reshape(-1), f[:, (1, 2, 0)].reshape(-1)
    key = np.minimum(u, v) * n + np.maximum(u, v)
    order = fast.order_of(key)
    key = key[order]
    begins = np.flatnonzero(np.concatenate([[True], key[1:] != key[:-1]])) if len(key) else order
    many = np.diff(np.concatenate([begins, [len(key)]]))
    pair = begins[many == 2]
    first, second = order[pair], order[pair + 1]
    turn = np.argsort(first, kind="stable")
    first, second = first[turn], second[turn]
    return first // 3, second // 3, u[first], v[first]


def _edge_counts(facets):
    """(corner, next corner, index of each edge's first place, how many facets are on it) of
    all the facets' edges, the edges in the order they are met."""
    import numpy as np

    f = np.asarray(facets, dtype=np.int64).reshape(-1, 3)
    u, v = f.reshape(-1), np.roll(f, -1, axis=1).reshape(-1)
    key = np.minimum(u, v) * (int(f.max()) + 1) + np.maximum(u, v)
    order = fast.order_of(key)
    key = key[order]
    begins = np.flatnonzero(np.concatenate([[True], key[1:] != key[:-1]]))
    counts = np.zeros(len(key), dtype=np.int64)  # (at each edge's first place)
    counts[order[begins]] = np.diff(np.append(begins, len(key)))
    first = np.flatnonzero(counts)
    return u, v, first, counts[first]


def open_places(facets):
    """The open edges of many facets (numpy) as places in their list of corners: 3 times the
    facet plus the corner the edge starts at, lowest first."""
    import numpy as np

    f = np.asarray(facets, dtype=np.int64).reshape(-1, 3)
    if not len(f):
        return np.zeros(0, dtype=np.int64)
    # Most meshes are closed, which needs no sorting: a number mixed out of each edge, added
    # where a facet runs it one way and taken off where one runs it the other, comes to nothing.
    n, left = np.uint64(int(f.max()) + 1), 0
    for start in range(0, len(f), fast.BLOCK):
        part = f[start : start + fast.BLOCK]
        u, v = part.reshape(-1), part[:, (1, 2, 0)].reshape(-1)
        h = np.minimum(u, v).astype(np.uint64) * n + np.maximum(u, v).astype(np.uint64)
        h = (h ^ (h >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        h = (h ^ (h >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        h ^= h >> np.uint64(31)
        left += int(h[u < v].sum()) - int(h[u > v].sum())
    if left % (1 << 64) == 0 and not (f == f[:, (1, 2, 0)]).any():
        return np.zeros(0, dtype=np.int64)
    _u, _v, first, counts = _edge_counts(f)
    return first[counts == 1]


def _open_and_crowded(facets):
    """open_and_non_manifold_edges with numpy."""
    import numpy as np

    u, v, first, counts = _edge_counts(facets)
    one, many = first[counts == 1], first[counts > 2]
    a, b = u[many], v[many]
    return (
        list(zip(u[one].tolist(), v[one].tolist())),
        list(zip(np.minimum(a, b).tolist(), np.maximum(a, b).tolist())),
    )


def boundary_edges(facets):
    """The open edges (on one facet only) as (u, v) in that facet's winding."""
    if len(facets) >= MANY_FACETS or hasattr(facets, "dtype"):
        return _open_and_crowded(facets)[0] if len(facets) else []
    count = {}
    directed = {}
    for a, b, c in facets:
        for u, v in ((a, b), (b, c), (c, a)):
            key = (u, v) if u < v else (v, u)
            count[key] = count.get(key, 0) + 1
            directed[key] = (u, v)
    return [directed[k] for k, n in count.items() if n == 1]


def open_and_non_manifold_edges(facets):
    """(boundary_edges(facets), non_manifold_edges(facets)) from one pass over the edges:
    the open edges in the same order and winding, the edges with more than two facets in
    the same order (mesh.analyze walked every edge three times for them)."""
    if len(facets) >= MANY_FACETS:
        return _open_and_crowded(facets)
    count = {}
    directed = {}
    for a, b, c in facets:
        for u, v in ((a, b), (b, c), (c, a)):
            key = (u, v) if u < v else (v, u)
            count[key] = count.get(key, 0) + 1
            directed[key] = (u, v)
    open_edges = [directed[k] for k, n in count.items() if n == 1]
    return open_edges, [k for k, n in count.items() if n > 2]


def boundary_loops(facets, open_edges=None):
    """The holes: closed loops of open edges (point indices, in the facets' winding). Where
    two loops touch at one point (a bow tie) each loop still closes on itself; a chain that
    does not close is left out. `open_edges`: boundary_edges(facets) when the caller has
    them already."""
    outgoing = {}
    for u, v in boundary_edges(facets) if open_edges is None else open_edges:
        outgoing.setdefault(u, []).append(v)
    loops = []
    while outgoing:
        start = next(iter(outgoing))
        path = [start]
        where = {start: 0}
        current = start
        while True:
            nexts = outgoing.get(current)
            if not nexts:
                break  # a chain that does not close
            nxt = nexts.pop()
            if not nexts:
                del outgoing[current]
            if nxt in where:
                i = where[nxt]
                loop = path[i:]
                if len(loop) >= 3:
                    loops.append(loop)
                for p in loop[1:]:
                    del where[p]
                del path[i + 1 :]
                current = nxt
                if i == 0 and not outgoing.get(start):
                    break
                continue
            where[nxt] = len(path)
            path.append(nxt)
            current = nxt
    return loops


def non_manifold_edges(facets):
    """Edges with more than two facets on them."""
    return [k for k, owners in edge_facets(facets).items() if len(owners) > 2]


def orientation_conflicts(facets):
    """Edges two facets run the same way (one of them is flipped)."""
    seen = {}
    bad = 0
    for a, b, c in facets:
        for u, v in ((a, b), (b, c), (c, a)):
            if (u, v) in seen:
                bad += 1
            seen[(u, v)] = True
    return bad


class _UnionFind:
    def __init__(self, n):
        self.parent = list(range(n))

    def find(self, i):
        parent = self.parent
        root = i
        while parent[root] != root:
            root = parent[root]
        while parent[i] != root:
            parent[i], i = root, parent[i]
        return root

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb


def components(facets):
    """Facet index lists of the pieces (facets joined by an edge), biggest first."""
    uf = _UnionFind(len(facets))
    for owners in edge_facets(facets).values():
        first = owners[0]
        for other in owners[1:]:
            uf.union(first, other)
    groups = {}
    for i in range(len(facets)):
        groups.setdefault(uf.find(i), []).append(i)
    return sorted(groups.values(), key=lambda g: (-len(g), g[0]))


class PointList:
    """A numpy array of points read, changed and added to one at a time as a list of tuples is (a
    cut's or a patch's few hundred), without making a tuple of each of a million."""

    def __init__(self, points):
        self.base, self.more, self.changed = points, [], {}

    def __len__(self):
        return len(self.base) + len(self.more)

    def __getitem__(self, i):
        if i >= len(self.base):
            return self.more[i - len(self.base)]
        found = self.changed.get(i)
        return tuple(self.base[i].tolist()) if found is None else found

    def __setitem__(self, i, point):
        if i >= len(self.base):
            self.more[i - len(self.base)] = point
        else:
            self.changed[i] = point

    def append(self, point):
        self.more.append(point)

    def array(self):
        import numpy as np

        out = np.vstack([self.base, np.array(self.more, dtype=float).reshape(-1, 3)])
        for i, point in self.changed.items():
            out[i] = point
        return out


def compact(points, facets):
    """(points, facets) with the points no facet uses left out (numpy arrays in: arrays out)."""
    arrays = hasattr(facets, "dtype")
    if len(facets) >= MANY_FACETS or (arrays and len(facets)):
        import numpy as np

        f = np.asarray(facets, dtype=np.int64)
        corners = f.reshape(-1)
        places = np.arange(len(corners))
        place = np.empty(len(points), dtype=np.int64)
        place[corners[::-1]] = places[::-1]  # (written last: where each point is used first)
        kept = corners[place[corners] == places]  # in the order the facets use them
        place[kept] = np.arange(len(kept))
        if arrays:
            return np.asarray(points)[kept], place[f]
        return [points[i] for i in kept.tolist()], list(map(tuple, place[f].tolist()))
    used = {}
    new_points = []
    new_facets = []
    for facet in facets:
        mapped = []
        for i in facet:
            j = used.get(i)
            if j is None:
                j = used[i] = len(new_points)
                new_points.append(points[i])
            mapped.append(j)
        new_facets.append(tuple(mapped))
    return new_points, new_facets


def _good_facets(f):
    """The indices of the facets (numpy, (n, 3)) that use three different points, the first
    of each set of doubles."""
    import numpy as np

    right = np.flatnonzero((f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2]))
    if not len(right):
        return right
    g = np.sort(f[right], axis=1)
    count = int(g.max()) + 1
    if count <= 1 << 21:  # (the three corners in one number; no doubles most often)
        line = (g[:, 0] << 42) | (g[:, 1] << 21) | g[:, 2]
        order = fast.order_of(line)
        line = line[order]
        new = np.concatenate([[True], line[1:] != line[:-1]])
        return right if new.all() else right[order[new]]
    _pairs, pair = np.unique(g[:, 0] * count + g[:, 1], return_inverse=True)
    _keys, first = np.unique(pair.reshape(-1) * count + g[:, 2], return_index=True)
    return right[first]


def drop_degenerate(facets):
    """Facets that use a point twice, and second copies of a facet, left out (a numpy array in: an
    array out)."""
    arrays = hasattr(facets, "dtype")
    if len(facets) >= MANY_FACETS or (arrays and len(facets)):
        import numpy as np

        f = np.asarray(facets, dtype=np.int64)
        kept = _good_facets(f)
        if arrays:
            return f[np.sort(kept)]
        if len(kept) == len(f) and isinstance(facets, list):
            return list(facets)
        return list(map(tuple, f[np.sort(kept)].tolist()))
    seen = set()
    out = []
    for a, b, c in facets:
        if a == b or b == c or a == c:
            continue
        key = tuple(sorted((a, b, c)))
        if key in seen:
            continue
        seen.add(key)
        out.append((a, b, c))
    return out


def flip(facets, which=None):
    """Facets turned over (all, or the indices in `which`)."""
    if hasattr(facets, "dtype"):
        turned = facets.copy()
        rows = slice(None) if which is None else which
        turned[rows] = facets[rows][:, (0, 2, 1)]
        return turned
    if which is None:
        return [(a, c, b) for a, b, c in facets]
    which = set(which)
    return [(a, c, b) if i in which else (a, b, c) for i, (a, b, c) in enumerate(facets)]


def signed_volume(points, facets):
    """Volume enclosed (negative when the facets face inwards)."""
    if len(facets) >= MANY_FACETS:
        import numpy as np

        p = np.asarray(points, dtype=float)
        f = np.asarray(facets, dtype=np.int64)
        a, b, c = p[f[:, 0]], p[f[:, 1]], p[f[:, 2]]
        return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)
    total = 0.0
    for a, b, c in facets:
        pa, pb, pc = points[a], points[b], points[c]
        total += dot(pa, cross(pb, pc))
    return total / 6.0


# ----------------------------------------------------------------------------- touching bodies
# FreeCAD's mesh booleans (MeshCore's SetOperations, computed in single precision) crash the
# whole program (a segfault in their Delaunay step) or give a wrong body when the two bodies
# touch: faces of both in one plane that overlap (a box and a cylinder standing on one
# floor), a corner or an edge lying on the other body's face (a cone resting on a box), one
# body flush with the other's face. Checked 2026-11-13 in freecadcmd with 10 such pairs x
# Join / Cut / Intersect: 4 crashes, 13 wrong bodies or false refusals; OpenCASCADE's solid
# booleans got all 30 right. So Combine looks for touching first (touching below) and
# combines touching bodies as solids (mesh.py _exact_boolean); see docs/fission180/parity/mesh.md.
# Since 2026-12-18 the exact mesh booleans (mesh_boolean_core.py) come first, at any size;
# touching and the ways above are used when they give no answer.
CONTACT_TOLERANCE = 1e-5  # of the two bodies' size (the diagonal of both together)
# A corner or an edge on the other's face counts within a tenth of that: on dense meshes
# (two spheres of 35,000 faces crossing) a corner lies that close to the other surface by
# chance, and only faces in one plane crash FreeCAD's mesh booleans.
CONTACT_TOUCH = 0.1
CONTACT_FAR = 1e-6  # of the farthest coordinate from the origin (single precision there)
CONTACT_GRID = 48  # cells along the longest side of the region both bodies share, at most


def contact_tolerance(diag, farthest):
    """How close counts as touching for Combine (mm): a little more than single precision
    rounds away, for bodies of this size this far from the origin."""
    return max(CONTACT_TOLERANCE * diag + CONTACT_FAR * farthest, 1e-9)


def _near_facets(points, facets, lo, hi):
    """(corners, unit normal, offset, (low, high)) of the facets whose bounding box meets the
    box lo..hi; facets of no area are left out (they touch nothing)."""
    found = []
    for f in facets:
        p0, p1, p2 = points[f[0]], points[f[1]], points[f[2]]
        flo = (min(p0[0], p1[0], p2[0]), min(p0[1], p1[1], p2[1]), min(p0[2], p1[2], p2[2]))
        fhi = (max(p0[0], p1[0], p2[0]), max(p0[1], p1[1], p2[1]), max(p0[2], p1[2], p2[2]))
        if (
            fhi[0] < lo[0]
            or fhi[1] < lo[1]
            or fhi[2] < lo[2]
            or flo[0] > hi[0]
            or flo[1] > hi[1]
            or flo[2] > hi[2]
        ):
            continue
        n = cross(sub(p1, p0), sub(p2, p0))
        size = length(n)
        if size < 1e-300:
            continue
        n = (n[0] / size, n[1] / size, n[2] / size)
        found.append(((p0, p1, p2), n, dot(n, p0), (flo, fhi)))
    return found


def _separated_2d(first, second, tolerance):
    """True when the convex point sets `first` and `second` (2D; a point, a segment or a
    triangle each) are more than `tolerance` apart (separating axes)."""
    for shape in (first, second):
        count = len(shape)
        for i in range(count if count > 2 else count - 1):
            a, b = shape[i], shape[(i + 1) % count]
            ax, ay = b[1] - a[1], a[0] - b[0]
            size = math.hypot(ax, ay)
            if size < 1e-300:
                continue
            ax, ay = ax / size, ay / size
            one = [p[0] * ax + p[1] * ay for p in first]
            two = [p[0] * ax + p[1] * ay for p in second]
            if max(one) < min(two) - tolerance or max(two) < min(one) - tolerance:
                return True
    return False


def _on_face(corners, gaps, face, normal, tolerance):
    """True when the corners of one facet that lie in another facet's plane (`gaps`: their
    distances from it) touch that facet: a corner on it, an edge across it, or overlap."""
    on = [corners[i] for i in range(3) if abs(gaps[i]) <= tolerance]
    if not on:
        return False
    u, v = plane_basis(normal)
    origin = face[0]
    flat = [to_2d(p, origin, u, v) for p in face]
    return not _separated_2d([to_2d(p, origin, u, v) for p in on], flat, tolerance)


def _pair_contact(first, second, tolerance):
    """None, "plane" (the two facets lie in one plane and overlap, within `tolerance`) or
    "touch" (a corner or an edge of one lies on the other, within CONTACT_TOUCH of it)."""
    ta, na, da, _box = first
    tb, nb, db, _box = second
    gaps_b = [dot(na, p) - da for p in tb]
    if min(gaps_b) > tolerance or max(gaps_b) < -tolerance:
        return None  # all of b on one side of a's plane
    gaps_a = [dot(nb, p) - db for p in ta]
    if min(gaps_a) > tolerance or max(gaps_a) < -tolerance:
        return None
    flat_b = all(abs(g) <= tolerance for g in gaps_b)
    if flat_b and all(abs(g) <= tolerance for g in gaps_a):
        return "plane" if _on_face(tb, gaps_b, ta, na, tolerance) else None
    near = tolerance * CONTACT_TOUCH
    if _on_face(tb, gaps_b, ta, na, near) or _on_face(ta, gaps_a, tb, nb, near):
        return "touch"
    return None


def touching(points_a, facets_a, points_b, facets_b, tolerance):
    """How two meshes touch, for Combine: "plane" when a facet of each lies in one plane
    (within `tolerance`) and they overlap, "touch" when a corner or an edge of one lies on a
    facet of the other (within CONTACT_TOUCH x `tolerance`), None when neither (crossing
    faces are not touching: the booleans handle those). Only the facets inside both bounding
    boxes are compared, through a grid, so bodies far apart cost almost nothing; "plane" is
    reported before "touch"."""
    if not facets_a or not facets_b:
        return None
    (alo, ahi), (blo, bhi) = bounds(points_a), bounds(points_b)
    lo = tuple(max(alo[i], blo[i]) - tolerance for i in range(3))
    hi = tuple(min(ahi[i], bhi[i]) + tolerance for i in range(3))
    if any(lo[i] > hi[i] for i in range(3)):
        return None
    near_a = _near_facets(points_a, facets_a, lo, hi)
    near_b = _near_facets(points_b, facets_b, lo, hi)
    if not near_a or not near_b:
        return None
    extent = max(hi[i] - lo[i] for i in range(3))
    cells = max(1, min(CONTACT_GRID, int(round(len(near_b) ** (1.0 / 3.0) * 2))))
    cell = max(extent / cells, tolerance * 4.0, 1e-12)
    top = tuple(max(0, int((hi[i] - lo[i]) / cell)) for i in range(3))

    def span(box):
        flo, fhi = box
        return [
            range(
                min(top[i], max(0, int((flo[i] - tolerance - lo[i]) / cell))),
                min(top[i], max(0, int((fhi[i] + tolerance - lo[i]) / cell))) + 1,
            )
            for i in range(3)
        ]

    grid = {}
    for index, facet in enumerate(near_b):
        xs, ys, zs = span(facet[3])
        for i in xs:
            for j in ys:
                for k in zs:
                    grid.setdefault((i, j, k), []).append(index)
    found = None
    for facet in near_a:
        flo, fhi = facet[3]
        seen = set()
        xs, ys, zs = span(facet[3])
        for i in xs:
            for j in ys:
                for k in zs:
                    for index in grid.get((i, j, k), ()):
                        if index in seen:
                            continue
                        seen.add(index)
                        other = near_b[index]
                        olo, ohi = other[3]
                        if (
                            ohi[0] < flo[0] - tolerance
                            or ohi[1] < flo[1] - tolerance
                            or ohi[2] < flo[2] - tolerance
                            or olo[0] > fhi[0] + tolerance
                            or olo[1] > fhi[1] + tolerance
                            or olo[2] > fhi[2] + tolerance
                        ):
                            continue
                        kind = _pair_contact(facet, other, tolerance)
                        if kind == "plane":
                            return kind
                        found = found or kind
    return found


def contact_words(kind):
    """The plain words for how two bodies touch (touching above)."""
    if kind == "plane":
        return tr("the bodies share a flat face")
    return tr("the bodies touch (a corner or an edge of one lies on the other)")


# ----------------------------------------------------------------------------- analysis
def analysis_lines(info):
    """What Repair's analysis says, one line per problem found (empty: nothing found).
    `info`: {"holes", "open_edges", "flipped", "non_manifold", "self_intersections",
    "shells", "degenerate", "duplicated", "inside_out"}."""
    lines = []

    def say(key, found, counted):
        value = info.get(key)
        if value is True:  # found, not counted (a big mesh)
            lines.append(found)
            return
        n = int(value or 0)
        if n:
            lines.append(counted(n))

    say("holes", tr("holes"), lambda n: trn("{n} hole", "{n} holes", n))
    say("flipped", tr("flipped faces"), lambda n: trn("{n} flipped face", "{n} flipped faces", n))
    say(
        "non_manifold",
        tr("edges with more than two faces"),
        lambda n: trn("{n} edge with more than two faces", "{n} edges with more than two faces", n),
    )
    say(
        "self_intersections",
        tr("places where the mesh crosses itself"),
        lambda n: trn("{n} place where the mesh crosses itself", "{n} places where the mesh crosses itself", n),
    )
    say("degenerate", tr("faces of no area"), lambda n: trn("{n} face of no area", "{n} faces of no area", n))
    say("duplicated", tr("doubled faces"), lambda n: trn("{n} doubled face", "{n} doubled faces", n))
    shells = int(info.get("shells") or 0) - int(info.get("hollows") or 0)
    if shells > 1:
        lines.append(trn("{n} separate shell", "{n} separate shells", shells))
    if info.get("inside_out"):
        lines.append(tr("inside out (the faces point inward)"))
    turned = int(info.get("inside_out_parts") or 0)
    if turned:
        lines.append(
            tr("{count} of the separate shells inside out (the faces point inward)", count="%d" % (turned),)
        )
    return lines


def repair_advice(info, repair_type):
    """The plain sentence a Repair result ends with: closed, or what to try next."""
    if info.get("flat"):
        return (
            tr("The mesh is closed but encloses no space: it is a flat sheet, not a solid part, so "
            "it cannot be printed or converted.")
        )
    if info.get("closed"):
        return tr("The mesh is closed (watertight): it can be printed or converted to a solid.")
    steps = REPAIR_TYPES.index(repair_type) if repair_type in REPAIR_TYPES else 0
    holes = int(info.get("holes") or 0)
    left = trn("{n} hole left", "{n} holes left", holes) if holes else tr("still open")
    if steps < REPAIR_TYPES.index("Wrap"):
        return tr("Not closed yet ({left}): try Wrap or Rebuild.", left=left)
    if steps < REPAIR_TYPES.index("Rebuild"):
        return tr("Not closed yet ({left}): try Rebuild.", left=left)
    return (
        tr("This mesh cannot be repaired into a closed body ({left}): it may be a surface with no "
        "inside. Try a higher Density, or Plane Cut away the broken part.", left=left)
    )


# ----------------------------------------------------------------------------- planes, 2D
def plane_basis(normal):
    """Two unit axes in the plane (u, v) with u x v = normal: always the same for a normal."""
    n = unit(normal)
    ax = (abs(n[0]), abs(n[1]), abs(n[2]))
    if ax[0] <= ax[1] and ax[0] <= ax[2]:
        helper = (1.0, 0.0, 0.0)
    elif ax[1] <= ax[2]:
        helper = (0.0, 1.0, 0.0)
    else:
        helper = (0.0, 0.0, 1.0)
    u = unit(cross(helper, n))
    v = cross(n, u)
    return u, v


def to_2d(point, origin, u, v):
    d = sub(point, origin)
    return (dot(d, u), dot(d, v))


def signed_area_2d(poly):
    total = 0.0
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        total += x0 * y1 - x1 * y0
    return 0.5 * total


def point_in_polygon_2d(point, poly):
    x, y = point
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            cross_x = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < cross_x:
                inside = not inside
        j = i
    return inside


def _inner_point(poly):
    """A point just inside a polygon (beside its first edge, on its inner side)."""
    area = signed_area_2d(poly)
    (x0, y0), (x1, y1) = poly[0], poly[1]
    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    dx, dy = x1 - x0, y1 - y0
    n = math.hypot(dx, dy) or 1.0
    # left normal points inside a counter-clockwise polygon
    nx, ny = -dy / n, dx / n
    if area < 0:
        nx, ny = -nx, -ny
    eps = n * 1e-3
    return (mx + nx * eps, my + ny * eps)


def nest_loops_2d(polys):
    """Regions of loops lying in one plane: [(outer index, [hole indices])]. A loop inside an
    odd number of others is a hole of the nearest one around it; one inside an even number
    (an island in a hole) starts a region of its own."""
    count = len(polys)
    probes = [_inner_point(p) if len(p) >= 3 else p[0] for p in polys]
    areas = [abs(signed_area_2d(p)) for p in polys]
    containers = []
    for i in range(count):
        around = [
            j
            for j in range(count)
            if j != i and areas[j] > areas[i] and point_in_polygon_2d(probes[i], polys[j])
        ]
        containers.append(around)
    depth = [len(c) for c in containers]
    regions = {}
    order = []
    for i in range(count):
        if depth[i] % 2 == 0:
            regions[i] = []
            order.append(i)
    for i in range(count):
        if depth[i] % 2 == 1:
            parents = [j for j in containers[i] if depth[j] == depth[i] - 1]
            if parents:
                parent = min(parents, key=lambda j: areas[j])
                regions.setdefault(parent, []).append(i)
    return [(i, regions[i]) for i in order]


def match_points_2d(targets, queries, tolerance):
    """{query index: target index} for each query point within `tolerance` of a target
    point (the nearest one): a mesher's output points found again among the cut's corners,
    whatever its rounding."""
    cell = max(float(tolerance), 1e-300)
    grid = {}
    for index, (x, y) in enumerate(targets):
        grid.setdefault((int(math.floor(x / cell)), int(math.floor(y / cell))), []).append(index)
    found = {}
    t2 = cell * cell
    for qi, (x, y) in enumerate(queries):
        gx, gy = int(math.floor(x / cell)), int(math.floor(y / cell))
        best, best_d = None, None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for ti in grid.get((gx + dx, gy + dy), ()):
                    tx, ty = targets[ti]
                    d = (tx - x) * (tx - x) + (ty - y) * (ty - y)
                    if d <= t2 and (best_d is None or d < best_d):
                        best, best_d = ti, d
        if best is not None:
            found[qi] = best
    return found


def segment_hits(points2d, segments, tolerance):
    """For each point lying on one of the segments (within `tolerance`, not at its ends):
    {segment index: [(t along it, point index)]} sorted by t. Used to split the facets of
    an open edge where a fill put extra points on it."""
    found = {}
    if not segments:
        return found
    cell = max(tolerance * 50.0, 1e-9)
    lengths = []
    for (ax, ay), (bx, by) in segments:
        lengths.append(math.hypot(bx - ax, by - ay))
    cell = max(cell, (sum(lengths) / len(lengths)) if lengths else cell)
    grid = {}
    for index, ((ax, ay), (bx, by)) in enumerate(segments):
        x0, x1 = sorted((ax, bx))
        y0, y1 = sorted((ay, by))
        for gx in range(
            int(math.floor((x0 - tolerance) / cell)), int(math.floor((x1 + tolerance) / cell)) + 1
        ):
            for gy in range(
                int(math.floor((y0 - tolerance) / cell)),
                int(math.floor((y1 + tolerance) / cell)) + 1,
            ):
                grid.setdefault((gx, gy), []).append(index)
    for pindex, (px, py) in enumerate(points2d):
        key = (int(math.floor(px / cell)), int(math.floor(py / cell)))
        for index in grid.get(key, ()):
            (ax, ay), (bx, by) = segments[index]
            dx, dy = bx - ax, by - ay
            l2 = dx * dx + dy * dy
            if l2 <= 0:
                continue
            t = ((px - ax) * dx + (py - ay) * dy) / l2
            if t <= 1e-9 or t >= 1.0 - 1e-9:
                continue
            qx, qy = ax + t * dx, ay + t * dy
            if math.hypot(px - qx, py - qy) <= tolerance:
                found.setdefault(index, []).append((t, pindex))
                break
    for entry in found.values():
        entry.sort()
    return found


def fan_split(facet, edge, extra):
    """Facets replacing `facet` once the points `extra` (in order from edge[0] to edge[1])
    are put on its edge: a fan from the corner across from that edge."""
    a, b, c = facet
    u, v = edge
    # rotate the facet so that its edge u -> v comes first
    for _ in range(3):
        if (a, b) == (u, v):
            break
        a, b, c = b, c, a
    else:
        if (a, b) != (u, v):
            raise MeshError(tr("The edge is not on that face."))
    chain = [a] + list(extra) + [b]
    return [(chain[i], chain[i + 1], c) for i in range(len(chain) - 1)]


# ----------------------------------------------------------------------------- offset
def offset_points(points, facets, distance):
    """Every point moved so that each face around it ends `distance` further out (negative:
    in), as a solid's offset does: on a flat face along its normal, at a box corner along
    the corner's diagonal by the right amount (moving along the averaged normal would make
    the walls of a hollowed box thinner than asked)."""
    if len(facets) >= MANY_FACETS:
        return _offset_many(points, facets, distance)
    around = [[] for _ in points]
    for facet in facets:
        n = facet_normal(points, facet)
        size = length(n)
        if size <= 1e-300:
            continue
        unit_n = (n[0] / size, n[1] / size, n[2] / size)
        for i in facet:
            around[i].append((unit_n, size))
    return [_offset_point(p, normals, distance) for p, normals in zip(points, around)]


def _offset_point(p, normals, distance):
    """offset_points for one point: `normals`, the (unit normal, twice the area) of the faces
    round it."""
    limit = 4.0 * abs(distance)
    if normals:
        total = sum(w for _n, w in normals)
        avg = (
            sum(n[0] * w for n, w in normals),
            sum(n[1] * w for n, w in normals),
            sum(n[2] * w for n, w in normals),
        )
        try:
            avg = unit(avg)
        except MeshError:
            return p
        reg = 1e-6 * total
        m = [[reg, 0.0, 0.0], [0.0, reg, 0.0], [0.0, 0.0, reg]]
        b = [reg * distance * avg[0], reg * distance * avg[1], reg * distance * avg[2]]
        # each direction once: many faces of one flat area must not outvote a corner's few
        seen = []
        for n, w in normals:
            if any(dot(n, s) > 0.9999 for s in seen):
                continue
            seen.append(n)
            for r in range(3):
                for c in range(3):
                    m[r][c] += total * n[r] * n[c]
                b[r] += total * n[r] * distance
        d = _solve3(m, b) or scale(avg, distance)
        size = length(d)
        if size > limit > 0:
            d = scale(d, limit / size)
        return add(p, d)
    return p


OFFSET_FACES = 12  # points with more faces round them are moved one by one (_offset_many)


def _offset_many(points, facets, distance):
    """offset_points with numpy, all the points of up to OFFSET_FACES faces at once."""
    import numpy as np

    p = np.asarray(points, dtype=float).reshape(-1, 3)
    f = np.asarray(facets, dtype=np.int64).reshape(-1, 3)
    n = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    size = np.linalg.norm(n, axis=1)
    good = size > 1e-300
    f, size = f[good], size[good]
    n = n[good] / size[:, None]
    corner = f.reshape(-1)
    order = np.argsort(corner, kind="stable")  # the faces round each point, in their order
    face = order // 3
    count = np.bincount(corner, minlength=len(p))
    start = np.cumsum(count) - count
    moved = p.copy()
    few = np.flatnonzero((count > 0) & (count <= OFFSET_FACES))
    total = np.bincount(corner, np.repeat(size, 3), len(p))[few]
    avg = np.stack(
        [np.bincount(corner, np.repeat(size * n[:, k], 3), len(p))[few] for k in range(3)], axis=1
    )
    long = np.linalg.norm(avg, axis=1)
    keep = long >= 1e-300
    few, total, avg = few[keep], total[keep], avg[keep] / long[keep][:, None]
    reg = 1e-6 * total
    m = reg[:, None, None] * np.eye(3)
    b = reg[:, None] * distance * avg
    normal = np.zeros((OFFSET_FACES, len(few), 3))
    used = np.zeros((OFFSET_FACES, len(few)), dtype=bool)
    for slot in range(int(count[few].max()) if len(few) else 0):
        here = np.flatnonzero(count[few] > slot)
        mine = n[face[start[few[here]] + slot]]
        # each direction once: many faces of one flat area must not outvote a corner's few
        new = np.ones(len(here), dtype=bool)
        for before in range(slot):
            same = np.einsum("ij,ij->i", mine, normal[before, here]) > 0.9999
            new &= ~(used[before, here] & same)
        here, mine = here[new], mine[new]
        normal[slot, here], used[slot, here] = mine, True
        m[here] += total[here][:, None, None] * mine[:, :, None] * mine[:, None, :]
        b[here] += (total[here] * distance)[:, None] * mine
    singular = np.abs(np.linalg.det(m)) < 1e-18
    m[singular] = np.eye(3)
    d = np.linalg.solve(m, b[:, :, None])[:, :, 0]
    d[singular] = avg[singular] * distance
    limit = 4.0 * abs(distance)
    size_d = np.linalg.norm(d, axis=1)
    far = size_d > limit
    d[far] *= (limit / size_d[far])[:, None]
    moved[few] = p[few] + d
    for i in np.flatnonzero(count > OFFSET_FACES).tolist():
        faces_i = face[start[i] : start[i] + count[i]]
        normals = list(zip(map(tuple, n[faces_i].tolist()), size[faces_i].tolist()))
        moved[i] = _offset_point(tuple(p[i].tolist()), normals, distance)
    return list(map(tuple, moved.tolist()))


# ----------------------------------------------------------------------------- filling a hole
def newell_normal(loop_points):
    """The best-fit normal of a closed 3D polygon (Newell's method): its length is twice the
    polygon's area, its direction follows the polygon's winding."""
    nx = ny = nz = 0.0
    count = len(loop_points)
    for i in range(count):
        x0, y0, z0 = loop_points[i]
        x1, y1, z1 = loop_points[(i + 1) % count]
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    return (nx, ny, nz)


def triangulate_polygon_2d(poly):
    """Ear clipping of a simple polygon (no holes): index triples into `poly`, wound like the
    polygon. Points that make no turn are cut off too, so a polygon with straight runs works."""
    count = len(poly)
    if count < 3:
        return []
    order = list(range(count))
    if signed_area_2d(poly) < 0:
        order.reverse()  # work counter-clockwise; the triangles are turned back at the end
        flipped = True
    else:
        flipped = False

    def is_convex(a, b, c):
        (ax, ay), (bx, by), (cx, cy) = poly[a], poly[b], poly[c]
        return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) > 1e-15

    def inside(p, a, b, c):
        px, py = poly[p]
        (ax, ay), (bx, by), (cx, cy) = poly[a], poly[b], poly[c]
        d1 = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
        d2 = (cx - bx) * (py - by) - (cy - by) * (px - bx)
        d3 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx)
        return d1 >= 0 and d2 >= 0 and d3 >= 0

    triangles = []
    guard = 0
    while len(order) > 3 and guard < 4 * count * count + 10:
        guard += 1
        clipped = False
        n = len(order)
        for k in range(n):
            a, b, c = order[(k - 1) % n], order[k], order[(k + 1) % n]
            if not is_convex(a, b, c):
                continue
            if any(inside(p, a, b, c) for p in order if p not in (a, b, c)):
                continue
            triangles.append((a, b, c))
            del order[k]
            clipped = True
            break
        if not clipped:
            # no ear (a self-crossing or degenerate polygon): cut the flattest corner
            best = min(
                range(n),
                key=lambda k: abs(_turn(poly, order[(k - 1) % n], order[k], order[(k + 1) % n])),
            )
            a, b, c = order[(best - 1) % n], order[best], order[(best + 1) % n]
            if _turn(poly, a, b, c) > 1e-15:
                triangles.append((a, b, c))
            del order[best]
    if len(order) == 3 and _turn(poly, *order) > 1e-15:
        triangles.append(tuple(order))
    if flipped:
        triangles = [(a, c, b) for a, b, c in triangles]
    return triangles


def _turn(poly, a, b, c):
    (ax, ay), (bx, by), (cx, cy) = poly[a], poly[b], poly[c]
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def fill_loop(points, loop):
    """Facets closing one hole (Minimal: no new points). `loop` runs the way the facets
    around it do (boundary_loops), so the patch runs it the other way and faces the same
    side as its neighbours."""
    if len(loop) < 3:
        return []
    loop_points = [points[i] for i in loop]
    normal = newell_normal(loop_points)
    if length(normal) < 1e-300:
        raise MeshError(tr("The hole has no area to fill."))
    u, v = plane_basis(normal)
    origin = loop_points[0]
    poly = [to_2d(p, origin, u, v) for p in loop_points]
    triangles = triangulate_polygon_2d(poly)
    # the loop runs with its neighbours' winding: the patch must run it backwards
    return [(loop[a], loop[c], loop[b]) for a, b, c in triangles]


def plane_section_segments(points, facets, origin, normal, eps):
    """Where the plane cuts the facets, as segments [(p, q)]. Points within `eps` of the plane
    count as on it. An edge lying in the plane comes once, and only where the surface really
    crosses or ends there: between faces on both sides, or at the rim of faces lying in the
    plane (a ring of corners on the plane is not doubled; a flat bottom gives its outline,
    not its triangles' diagonals; where the surface only touches the plane, nothing)."""
    n = unit(normal)
    dist = []
    for p in points:
        x = dot(sub(p, origin), n)
        dist.append(0.0 if abs(x) <= eps else x)
    segments = []
    in_plane = {}  # edge on the plane -> the side of each face it belongs to (0: in the plane)
    for a, b, c in facets:
        da, db, dc = dist[a], dist[b], dist[c]
        if (da > 0 and db > 0 and dc > 0) or (da < 0 and db < 0 and dc < 0):
            continue
        on = [v for v, dv in ((a, da), (b, db), (c, dc)) if dv == 0.0]
        if len(on) == 3:
            for u, v in ((a, b), (b, c), (c, a)):
                in_plane.setdefault((min(u, v), max(u, v)), []).append(0)
            continue
        if len(on) == 2:
            third = [v for v in (a, b, c) if v not in on][0]
            edge = (min(on), max(on))
            in_plane.setdefault(edge, []).append(1 if dist[third] > 0 else -1)
            continue
        cut = [points[v] for v in on]
        for u, v in ((a, b), (b, c), (c, a)):
            if u > v:
                u, v = v, u  # the same numbers for the face on the other side of the edge
            du, dv = dist[u], dist[v]
            if du * dv < 0:
                t = du / (du - dv)
                cut.append(add(points[u], scale(sub(points[v], points[u]), t)))
        if len(cut) == 2 and length(sub(cut[0], cut[1])) > eps:
            segments.append((cut[0], cut[1]))
    for (u, v), sides in in_plane.items():
        if len(set(sides)) > 1 or (len(sides) == 1 and sides[0] != 0):
            segments.append((points[u], points[v]))
    return segments


def chain_segments(segments, quantum):
    """Join segments sharing ends (within `quantum`) into polylines; a segment met twice
    counts once. Open lines first, then closed ones (which end where they start)."""

    def key(p):
        return (round(p[0] / quantum), round(p[1] / quantum), round(p[2] / quantum))

    where = {}
    edges = {}
    for p, q in segments:
        kp, kq = key(p), key(q)
        if kp == kq:
            continue
        where.setdefault(kp, p)
        where.setdefault(kq, q)
        edges.setdefault((min(kp, kq), max(kp, kq)), True)
    links = {}
    for kp, kq in edges:
        links.setdefault(kp, []).append(kq)
        links.setdefault(kq, []).append(kp)
    used = set()

    def walk(start):
        line = [start]
        here = start
        while True:
            step = None
            for other in links.get(here, []):
                edge = (min(here, other), max(here, other))
                if edge not in used:
                    step = other
                    used.add(edge)
                    break
            if step is None:
                return line
            line.append(step)
            here = step
            if here == start:
                return line

    lines = []
    starts = [k for k in links if len(links[k]) % 2 == 1] + list(links)
    for start in starts:
        while any((min(start, o), max(start, o)) not in used for o in links[start]):
            keys = walk(start)
            if len(keys) >= 2:
                lines.append([where[k] for k in keys])
    return lines


def simplify_polyline(points, tolerance, closed=False):
    """Douglas-Peucker: the fewest points keeping the line within `tolerance` of the original
    (a section of a dense mesh would otherwise put thousands of lines in a sketch)."""
    if len(points) < 3 or tolerance <= 0:
        return list(points)
    if closed:
        # split at the point farthest from the first one, simplify both halves
        far = max(range(len(points)), key=lambda i: length(sub(points[i], points[0])))
        first = simplify_polyline(points[: far + 1], tolerance)
        second = simplify_polyline(points[far:] + [points[0]], tolerance)
        return first[:-1] + second[:-1]
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        a, b = points[start], points[end]
        ab = sub(b, a)
        ab2 = dot(ab, ab)
        worst, where = -1.0, None
        for i in range(start + 1, end):
            ap = sub(points[i], a)
            if ab2 > 0:
                t = clamp(dot(ap, ab) / ab2, 0.0, 1.0)
                d = length(sub(ap, scale(ab, t)))
            else:
                d = length(ap)
            if d > worst:
                worst, where = d, i
        if where is not None and worst > tolerance:
            keep[where] = True
            stack.append((start, where))
            stack.append((where, end))
    return [p for p, k in zip(points, keep) if k]


# ----------------------------------------------------------------------------- picked faces
def centroid_key(point, quantum):
    return (
        int(round(point[0] / quantum)),
        int(round(point[1] / quantum)),
        int(round(point[2] / quantum)),
    )


def _find_many(points, facets, picks, quantum):
    """find_facets of many facets (numpy; the indices as an array): the centres near the picks
    written as one number each, x, y and z in 21 bits; None when the mesh is too far apart for
    that. (Looking at the centre of each of a million faces in turn took 5 s.)"""
    import numpy as np

    f, p = np.asarray(facets, dtype=np.int64), np.asarray(points, dtype=float)
    picks = np.asarray(picks, dtype=float).reshape(-1, 3)
    low = np.floor(picks.min(axis=0) / quantum) - 3
    if (np.ceil(picks.max(axis=0) / quantum) + 3 - low >= 1 << 21).any():
        return None
    centres = np.empty((len(f), 3))
    near = np.empty(len(f), dtype=bool)

    def block(first, last):
        part = f[first:last]
        at = centres[first:last]
        at[:] = np.rint((p[part[:, 0]] + p[part[:, 1]] + p[part[:, 2]]) / 3.0 / quantum) - low
        near[first:last] = ((at >= 0) & (at < 1 << 21)).all(axis=1)

    fast._blocks(len(f), block)

    def one(cells):
        cells = cells.astype(np.int64)
        return (cells[:, 0] << 42) | (cells[:, 1] << 21) | cells[:, 2]

    asked = np.rint(picks / quantum) - low
    wanted = one(asked)
    # only faces with a centre in a picked cell or beside one can be meant
    near = np.flatnonzero(near)
    near = near[(centres[near] <= asked.max(axis=0) + 1).all(axis=1)]
    table = one(centres[near])
    order = fast.order_of(table)
    table, near = table[order], near[order]
    new = np.concatenate([[True], table[1:] != table[:-1]]) if len(table) else order
    table, near = table[new], near[new]  # (of faces in one cell the first)
    if not len(table):
        return np.zeros(0, dtype=np.int64), len(picks)
    found = np.full(len(picks), -1, dtype=np.int64)
    beside = [(0, 0, 0)] + [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)]
    for x, y, z in beside:
        left = np.flatnonzero(found < 0)
        if not len(left):
            break
        key = wanted[left] + (x << 42) + (y << 21) + z
        at = np.minimum(np.searchsorted(table, key), len(table) - 1)
        there = table[at] == key
        found[left[there]] = near[at[there]]
    return np.unique(found[found >= 0]), int(np.count_nonzero(found < 0))


def find_facets(points, facets, picks, quantum):
    """The facets whose centres are the picked ones (each pick is a facet's centre, kept so
    the pick survives a change elsewhere in the mesh). Returns (indices, how many were lost)."""
    if len(facets) >= MANY_FACETS and len(picks):
        found = _find_many(points, facets, picks, quantum)
        if found is not None:
            return (found if hasattr(facets, "dtype") else (found[0].tolist(), found[1]))
    table = {}
    for index, facet in enumerate(facets):
        table.setdefault(centroid_key(centroid(points, facet), quantum), index)
    found = []
    lost = 0
    for pick in picks:
        key = centroid_key(pick, quantum)
        index = table.get(key)
        if index is None:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        index = table.get((key[0] + dx, key[1] + dy, key[2] + dz))
                        if index is not None:
                            break
                    if index is not None:
                        break
                if index is not None:
                    break
        if index is None:
            lost += 1
        else:
            found.append(index)
    return sorted(set(found)), lost


# ----------------------------------------------------------------------------- refinement
def _split_facet(facet, edge, mid):
    """The two halves of a facet split at the point `mid` of its edge."""
    a, b, c = facet
    for _ in range(3):
        if {a, b} == set(edge):
            break
        a, b, c = b, c, a
    return [(a, mid, c), (mid, b, c)]


def split_long_edges(
    points, facets, max_length, max_facets=4000000, passes=24, tags=None, only=None
):
    """Split every edge longer than `max_length` at its middle until none is left (or the
    mesh reaches `max_facets`). Both facets on an edge are split at the same new point, so a
    closed mesh stays closed. `tags`: one value per facet (a face group) that the halves
    keep; `only`: facet indices whose edges may be split (an Erase and Fill patch; a split
    edge still splits the facet on its other side). Returns (points, facets, done), plus the
    new tags when `tags` is given."""
    if len(facets) >= MANY_FACETS or hasattr(facets, "dtype"):
        found = _split_many(points, facets, max_length, max_facets, passes, tags, only)
        if not hasattr(facets, "dtype"):
            points, facets, done, tags = found
            points = list(map(tuple, points.tolist()))
            facets = list(map(tuple, facets.tolist()))
            found = points, facets, done, tags.tolist() if tags is not None else None
        return found if tags is not None else found[:3]
    points = list(points)
    facets = [tuple(f) for f in facets]
    tags = list(tags) if tags is not None else None
    marks = None
    if only is not None:
        chosen = set(only)
        marks = [i in chosen for i in range(len(facets))]
    limit2 = float(max_length) ** 2
    if limit2 <= 0:
        raise MeshError(tr("The edge length must be more than 0."))
    done = False
    for _round in range(passes):
        owners = edge_facets(facets)
        long_edges = []
        for (u, v), on in owners.items():
            if marks is not None and not any(marks[f] for f in on):
                continue
            pu, pv = points[u], points[v]
            dx, dy, dz = pu[0] - pv[0], pu[1] - pv[1], pu[2] - pv[2]
            l2 = dx * dx + dy * dy + dz * dz
            if l2 > limit2:
                long_edges.append((l2, (u, v)))
        if not long_edges:
            done = True
            break
        if len(facets) >= max_facets:
            break
        long_edges.sort(reverse=True)
        busy = {}
        for _l2, key in long_edges:
            on = owners[key]
            if any(f in busy for f in on):
                continue
            u, v = key
            pu, pv = points[u], points[v]
            mid = len(points)
            points.append(((pu[0] + pv[0]) / 2.0, (pu[1] + pv[1]) / 2.0, (pu[2] + pv[2]) / 2.0))
            for f in on:
                busy[f] = (key, mid)
        out = []
        out_tags = [] if tags is not None else None
        out_marks = [] if marks is not None else None
        for index, facet in enumerate(facets):
            entry = busy.get(index)
            if entry is None:
                out.append(facet)
                count = 1
            else:
                out += _split_facet(facet, *entry)
                count = 2
            if out_tags is not None:
                out_tags.extend([tags[index]] * count)
            if out_marks is not None:
                out_marks.extend([marks[index]] * count)
        facets = out
        tags = out_tags
        marks = out_marks
    if tags is not None:
        return points, facets, done, tags
    return points, facets, done


def _split_many(points, facets, max_length, max_facets, passes, tags, only):
    """split_long_edges of many facets (numpy arrays back; tags None when not given): the same
    splits in the same order. (One by one, the patch of an Erase and Fill on a mesh of a million
    faces took 11 s.)"""
    import numpy as np

    limit2 = float(max_length) ** 2
    if limit2 <= 0:
        raise MeshError(tr("The edge length must be more than 0."))
    p = np.array(points, dtype=float).reshape(-1, 3)
    f = np.array(facets, dtype=np.int64).reshape(-1, 3)
    tags = None if tags is None else np.array(tags)
    marks = None
    if only is not None:
        marks = np.zeros(len(f), dtype=bool)
        marks[np.asarray(only, dtype=np.int64)] = True
    done = False
    for _round in range(passes):
        if marks is None:
            rows = np.arange(len(f))
        else:  # the facets with an edge on a marked one
            on = np.zeros(len(p), dtype=bool)
            on[f[marks].reshape(-1)] = True
            rows = np.flatnonzero(on[f].sum(axis=1) > 1)
        g = f[rows]
        u, v = g.reshape(-1), g[:, (1, 2, 0)].reshape(-1)
        d = p[u] - p[v]
        l2 = d[:, 0] * d[:, 0] + d[:, 1] * d[:, 1] + d[:, 2] * d[:, 2]
        # (measured from the lower corner, as edge_facets names an edge: the same number)
        side = np.flatnonzero(l2 > limit2)
        key = np.minimum(u[side], v[side]) * len(p) + np.maximum(u[side], v[side])
        order = fast.order_of(key)
        side, key = side[order], key[order]
        begin = np.flatnonzero(np.concatenate([[True], key[1:] != key[:-1]])) if len(key) else order
        count = np.diff(np.append(begin, len(key)))
        owner = rows[side // 3]
        if marks is not None and len(begin):
            wanted = np.logical_or.reduceat(marks[owner], begin)
            begin, count = begin[wanted], count[wanted]
        if not len(begin):
            done = True
            break
        if len(f) >= max_facets:
            break
        # the longest first (of two as long the one with the higher corners), none that touches
        # a facet split already
        turn = np.lexsort((key[begin], l2[side[begin]]))[::-1]
        begin, count = begin[turn], count[turn]
        busy, chosen, owners = bytearray(len(f)), [], owner.tolist()
        for at, (first, many) in enumerate(zip(begin.tolist(), count.tolist())):
            if many == 2:
                one, two = owners[first], owners[first + 1]
                if busy[one] or busy[two]:
                    continue
                busy[one] = busy[two] = 1
            else:
                touched = owners[first : first + many]
                if any(busy[t] for t in touched):
                    continue
                for t in touched:
                    busy[t] = 1
            chosen.append(at)
        begin, count = begin[chosen], count[chosen]
        edge = key[begin]
        mids = len(p) + np.arange(len(edge))
        p = np.vstack([p, (p[edge // len(p)] + p[edge % len(p)]) / 2.0])
        # (each facet split: its place, the side it is split on, the new point)
        ends = np.cumsum(count)
        places = np.arange(ends[-1]) - np.repeat(ends - count, count) + np.repeat(begin, count)
        split, corner, mid = owner[places], side[places] % 3, np.repeat(mids, count)
        a, b, c = (f[split, (corner + k) % 3] for k in range(3))
        twice = np.ones(len(f), dtype=np.int64)
        twice[split] = 2
        start = np.cumsum(twice) - twice
        f = np.repeat(f, twice, axis=0)
        f[start[split]] = np.column_stack([a, mid, c])
        f[start[split] + 1] = np.column_stack([mid, b, c])
        tags = None if tags is None else np.repeat(tags, twice)
        marks = None if marks is None else np.repeat(marks, twice)
    return p, f, done, tags


def split_patch(points, facets, start, max_length):
    """split_long_edges of the facets from `start` on (the patch of an Erase and Fill; numpy
    arrays, arrays back) in a big mesh: only they and the facets beside them are looked at, the
    rest stays as it is and where it is in the list. Returns (points, facets, the facet each was a
    part of)."""
    import numpy as np

    patch = np.arange(start, len(facets))
    on = np.zeros(len(points), dtype=bool)
    on[facets[patch].reshape(-1)] = True
    beside = np.flatnonzero(on[facets[:start]].sum(axis=1) > 1)
    rows = np.concatenate([beside, patch])
    ids, local = np.unique(facets[rows], return_inverse=True)
    some, made, _done, origin = _split_many(
        points[ids], local.reshape(-1, 3), max_length, 4000000, 24, rows,
        np.arange(len(beside), len(rows)),
    )
    new = some[len(ids):]
    to = np.concatenate([ids, len(points) + np.arange(len(new))])
    rest = np.ones(len(facets), dtype=bool)
    rest[rows] = False
    out = np.vstack([facets[rest], to[made]])
    place = np.concatenate([np.flatnonzero(rest), origin])
    order = np.argsort(place, kind="stable")
    return np.vstack([points, new]), out[order], place[order]


# ----------------------------------------------------------------------------- welding
def weld_open_edges(points, facets, tolerance):
    """Repair's stitch: points on open edges closer than `tolerance` become one, so cracks
    between pieces that should touch close. Facets that collapse and doubled facets go.
    Returns (facets, merged point count)."""
    on_edge = set()
    for u, v in boundary_edges(facets):
        on_edge.add(u)
        on_edge.add(v)
    arrays = hasattr(facets, "dtype")
    if not on_edge or tolerance <= 0:
        return (facets if arrays else list(facets)), 0
    cell = float(tolerance)
    grid = {}
    for i in on_edge:
        p = points[i]
        grid.setdefault(
            (
                int(math.floor(p[0] / cell)),
                int(math.floor(p[1] / cell)),
                int(math.floor(p[2] / cell)),
            ),
            [],
        ).append(i)
    uf = _UnionFind(len(points))
    t2 = cell * cell
    for (gx, gy, gz), members in grid.items():
        near = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    near.extend(grid.get((gx + dx, gy + dy, gz + dz), ()))
        for i in members:
            pi = points[i]
            for j in near:
                if j <= i:
                    continue
                pj = points[j]
                ddx, ddy, ddz = pi[0] - pj[0], pi[1] - pj[1], pi[2] - pj[2]
                if ddx * ddx + ddy * ddy + ddz * ddz <= t2:
                    uf.union(i, j)
    merged = sum(1 for i in on_edge if uf.find(i) != i)
    if not merged:
        return (facets if arrays else list(facets)), 0
    if arrays:
        import numpy as np

        to = np.arange(len(points))
        some = list(on_edge)
        to[some] = [uf.find(i) for i in some]
        return drop_degenerate(to[facets]), merged
    remapped = [(uf.find(a), uf.find(b), uf.find(c)) for a, b, c in facets]
    return drop_degenerate(remapped), merged


# ----------------------------------------------------------------------------- face groups
def facet_normals_areas(points, facets):
    normals = []
    areas = []
    for facet in facets:
        n = facet_normal(points, facet)
        size = length(n)
        areas.append(0.5 * size)
        normals.append(
            (n[0] / size, n[1] / size, n[2] / size) if size > 1e-300 else (0.0, 0.0, 0.0)
        )
    return normals, areas


def face_groups(points, facets, angle=ANGLE_THRESHOLD, min_size=MIN_GROUP_SIZE):
    """Generate Face Groups (Fast): neighbouring faces whose normals differ by less than
    `angle` degrees share a group; groups smaller than `min_size` of the body's area join
    the neighbour they share the longest edge with. One group number per facet, the biggest
    group 0."""
    count = len(facets)
    if count == 0:
        return []
    if count >= MANY_FACETS:
        return _face_groups_many(points, facets, angle, min_size)
    normals, areas = facet_normals_areas(points, facets)
    limit = math.cos(math.radians(clamp(float(angle), 0.0, 90.0)))
    owners = edge_facets(facets)
    uf = _UnionFind(count)
    shared = []
    for (u, v), on in owners.items():
        if len(on) != 2:
            continue
        f, g = on
        nf, ng = normals[f], normals[g]
        if nf[0] * ng[0] + nf[1] * ng[1] + nf[2] * ng[2] >= limit:
            uf.union(f, g)
        else:
            pu, pv = points[u], points[v]
            shared.append((f, g, length(sub(pu, pv))))
    groups = [uf.find(i) for i in range(count)]
    total = sum(areas) or 1.0
    floor_area = clamp(float(min_size), 0.0, 1.0) * total
    for _round in range(64):
        size = {}
        for i, g in enumerate(groups):
            size[g] = size.get(g, 0.0) + areas[i]
        small = {g for g, a in size.items() if a < floor_area}
        if not small or len(size) == 1:
            break
        border = {}
        for f, g, edge_len in shared:
            gf, gg = groups[f], groups[g]
            if gf == gg:
                continue
            for a, b in ((gf, gg), (gg, gf)):
                if a in small:
                    border.setdefault(a, {})
                    border[a][b] = border[a].get(b, 0.0) + edge_len
        if not border:
            break
        # the smallest group first, into its longest-shared neighbour
        target = {}
        for g in sorted(border, key=lambda k: size[k]):
            if g in target or g in target.values():
                continue
            best = max(border[g].items(), key=lambda kv: (kv[1], size[kv[0]]))[0]
            target[g] = best
        if not target:
            break
        groups = [target.get(g, g) for g in groups]
    # renumber: biggest area first
    size = {}
    for i, g in enumerate(groups):
        size[g] = size.get(g, 0.0) + areas[i]
    order = sorted(size, key=lambda g: (-size[g], g))
    number = {g: n for n, g in enumerate(order)}
    return [number[g] for g in groups]


def _first_of_component(count, a, b):
    """For each of `count` things the lowest number of those it is joined to by the pairs (a, b),
    itself included (numpy)."""
    import numpy as np

    label = np.arange(count)
    while len(a):
        la, lb = label[a], label[b]
        apart = la != lb
        if not apart.any():
            break
        a, b, la, lb = a[apart], b[apart], la[apart], lb[apart]
        low, high = np.minimum(la, lb), np.maximum(la, lb)
        np.minimum.at(label, high, low)
        while True:  # (each points at its component's first)
            onward = label[label]
            if np.array_equal(onward, label):
                break
            label = onward
    return label


def _face_groups_many(points, facets, angle, min_size):
    """face_groups with numpy (a million faces: 11 s one by one). The same groups to the last
    number, equal sizes and lengths included (later steps know their groups by number), so every
    sum here runs in the order the one-by-one way takes."""
    import numpy as np

    def along(x, y):
        return x[:, 0] * y[:, 0] + x[:, 1] * y[:, 1] + x[:, 2] * y[:, 2]

    p = np.asarray(points, dtype=float).reshape(-1, 3)
    f = np.asarray(facets, dtype=np.int64).reshape(-1, 3)
    count = len(f)
    normal = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    size = np.sqrt(along(normal, normal))
    areas = 0.5 * size
    normal = np.where(size[:, None] > 1e-300, normal / np.maximum(size, 1e-300)[:, None], 0.0)
    limit = math.cos(math.radians(clamp(float(angle), 0.0, 90.0)))
    # (the edges as they are met first, as the one-by-one way sums them)
    a, b, u, v = facet_pairs(f, len(p))
    side = p[u] - p[v]
    length_ = np.sqrt(along(side, side))
    joined = along(normal[a], normal[b]) >= limit
    groups = _first_of_component(count, a[joined], b[joined])
    a, b, length_ = a[~joined], b[~joined], length_[~joined]
    floor_area = clamp(float(min_size), 0.0, 1.0) * (sum(areas.tolist()) or 1.0)
    for _round in range(64):
        area = np.bincount(groups, areas, count)
        there = np.bincount(groups, minlength=count) > 0
        small = there & (area < floor_area)
        if not small.any() or int(there.sum()) == 1:
            break
        ga, gb = groups[a], groups[b]
        apart = ga != gb
        ga, gb, shared = ga[apart], gb[apart], length_[apart]
        one = np.column_stack([ga, gb]).reshape(-1)
        other = np.column_stack([gb, ga]).reshape(-1)
        shared = np.repeat(shared, 2)
        on = small[one]
        if not on.any():
            break
        both = one[on] * count + other[on]
        pairs, met, back = np.unique(both, return_index=True, return_inverse=True)
        lengths = np.bincount(back, shared[on], len(pairs))
        one, other = pairs // count, pairs % count
        # each small group's neighbour with the longest shared edge (then the bigger one, then
        # the one met first)
        best = np.lexsort((met, -area[other], -lengths, one))
        first = np.concatenate([[True], one[best][1:] != one[best][:-1]])
        begin = np.minimum.reduceat(met[best], np.flatnonzero(first))
        one, other = one[best][first], other[best][first]
        by_size = np.lexsort((begin, area[one]))
        target, taken = {}, set()
        for g, t in zip(one[by_size].tolist(), other[by_size].tolist()):
            if g in target or g in taken:
                continue
            target[g] = t
            taken.add(t)
        if not target:
            break
        onto = np.arange(count)
        onto[list(target)] = list(target.values())
        groups = onto[groups]
    numbers, back = np.unique(groups, return_inverse=True)
    area = np.bincount(back, areas)
    rank = np.empty(len(numbers), dtype=np.int64)
    rank[np.lexsort((numbers, -area))] = np.arange(len(numbers))
    return rank[back].tolist()


def group_numbers(groups):
    """The face group numbers in use, lowest first (numpy arrays too)."""
    if hasattr(groups, "dtype"):
        import numpy as np

        return np.unique(groups).tolist()
    return sorted(set(groups))


def group_count(groups):
    if hasattr(groups, "dtype"):
        return len(group_numbers(groups))
    return len(set(groups)) if groups else 0


def group_colors(groups):
    """One colour per facet (r, g, b in 0..1): each face group its own, evenly spread hues,
    soft enough for the dark theme."""
    colours = {}
    for g in set(groups):
        hue = (g * 0.618033988749895) % 1.0
        colours[g] = _hsv(hue, 0.45, 0.92)
    return [colours[g] for g in groups]


def _hsv(h, s, v):
    i = int(h * 6.0) % 6
    f = h * 6.0 - int(h * 6.0)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    return [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][i]


# ----------------------------------------------------------------------------- the voxel rebuild
class Grid:
    """Cells of edge `cell` covering a box with an empty cell all round. Cell (i, j, k) has
    its centre at origin + (i + 0.5, j + 0.5, k + 0.5) * cell; flat index i + nx * (j + ny * k).
    The box's low corner is a cell corner, so the centres of a body whose sizes are whole
    cells never lie on its faces."""

    def __init__(self, lo, hi, cell):
        self.cell = float(cell)
        self.origin = tuple(lo[a] - self.cell for a in range(3))
        self.n = tuple(int(math.ceil((hi[a] - lo[a]) / self.cell - 1e-9)) + 2 for a in range(3))
        self.size = self.n[0] * self.n[1] * self.n[2]

    def index(self, i, j, k):
        return i + self.n[0] * (j + self.n[1] * k)

    def centre(self, axis, i):
        return self.origin[axis] + (i + 0.5) * self.cell


MAX_CELLS = 24000000
# Rays run a hair off the cell centres (fractions of a cell, irrational) so a ray never goes
# exactly through a mesh edge or corner, which would count that crossing twice or not at all.
RAY_SHIFT = (0.000173205, 0.000223607)


def _rays(points, facets, grid, axis):
    """Every facet a ray parallel to `axis` crosses, for the rays through the cell centres:
    {(i, j): [(position along the ray, +1 going in / -1 going out, facet index)]}. The way a
    facet faces tells in from out, so overlapping shells count as one."""
    a1, a2 = [a for a in range(3) if a != axis]
    n1, n2 = grid.n[a1], grid.n[a2]
    h = grid.cell
    o1 = grid.origin[a1] + RAY_SHIFT[0] * h
    o2 = grid.origin[a2] + RAY_SHIFT[1] * h
    flip_sense = axis == 1  # (x, z) is a left-handed pair seen along y
    columns = {}
    setdefault = columns.setdefault
    ceil, floor = math.ceil, math.floor
    for index, facet in enumerate(facets):
        p, q, r = points[facet[0]], points[facet[1]], points[facet[2]]
        x0, y0, x1, y1, x2, y2 = p[a1], p[a2], q[a1], q[a2], r[a1], r[a2]
        det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(det) < 1e-300:
            continue  # seen edge-on along this axis: no ray crosses it
        facing_up = (det > 0) != flip_sense
        step = -1 if facing_up else 1  # a facet facing +axis is where a ray leaves
        i_lo = max(0, int(ceil((min(x0, x1, x2) - o1) / h - 0.5)))
        i_hi = min(n1 - 1, int(floor((max(x0, x1, x2) - o1) / h - 0.5)))
        if i_lo > i_hi:
            continue
        j_lo = max(0, int(ceil((min(y0, y1, y2) - o2) / h - 0.5)))
        j_hi = min(n2 - 1, int(floor((max(y0, y1, y2) - o2) / h - 0.5)))
        if j_lo > j_hi:
            continue
        inv = 1.0 / det
        pa, qa, ra = p[axis], q[axis], r[axis]
        for i in range(i_lo, i_hi + 1):
            cx = o1 + (i + 0.5) * h
            for j in range(j_lo, j_hi + 1):
                cy = o2 + (j + 0.5) * h
                w1 = ((cx - x0) * (y2 - y0) - (x2 - x0) * (cy - y0)) * inv
                if w1 < 0:
                    continue
                w2 = ((x1 - x0) * (cy - y0) - (cx - x0) * (y1 - y0)) * inv
                if w2 < 0 or w1 + w2 > 1.0:
                    continue
                t = (1.0 - w1 - w2) * pa + w1 * qa + w2 * ra
                setdefault((i, j), []).append((t, step, index))
    return columns


def _fill(columns, grid, axis):
    """A bytearray of the cells these rays find inside (1 inside): a cell is inside where
    more shells were gone into than left (winding number not 0), so overlapping shells count
    as one and a mesh facing inwards everywhere still has its inside. A ray whose count does
    not come back to 0 (a flipped or doubled face on it) is read by parity instead: every
    crossing switches in and out."""
    inside = bytearray(grid.size)
    a1, a2 = [a for a in range(3) if a != axis]
    n = grid.n
    stride = (1, n[0], n[0] * n[1])
    step_along = stride[axis]
    h = grid.cell
    origin = grid.origin[axis]
    count = n[axis]
    ceil = math.ceil

    def cell(t):
        k = int(ceil((t - origin) / h - 0.5))  # first cell centre at or after t
        return 0 if k < 0 else (count if k > count else k)

    def run(base, start, end):
        if end > start:
            first = base + start * step_along
            last = base + (end - 1) * step_along
            inside[first : last + 1 : step_along] = b"\x01" * (end - start)

    for (i, j), hits in columns.items():
        hits.sort()
        base = i * stride[a1] + j * stride[a2]
        if sum(step for _t, step, _f in hits) != 0:
            for n_hit in range(0, len(hits) - 1, 2):  # parity
                run(base, cell(hits[n_hit][0]), cell(hits[n_hit + 1][0]))
            continue
        winding = 0
        start = None
        for t, step, _facet in hits:
            before = winding
            winding += step
            if before == 0 and winding != 0:
                start = cell(t)
            elif before != 0 and winding == 0 and start is not None:
                run(base, start, cell(t))
                start = None
    return inside


def solid_cells(points, facets, grid, keep_rays=False):
    """Cells inside the mesh: rays along x, y and z vote (two of three win), so a ray that
    slips through a small hole or a crack does not leave a streak. With `keep_rays`, the
    rays' crossings come back too (exact_crossings uses them)."""
    if grid.size > MAX_CELLS:
        raise MeshError(
            trn(
                "That Density makes {n} million cell: use a lower Density.",
                "That Density makes {n} million cells: use a lower Density.",
                grid.size // 1000000,
            )
        )
    votes = []
    rays = []
    for axis in (0, 1, 2):
        columns = _rays(points, facets, grid, axis)
        votes.append(_fill(columns, grid, axis))
        rays.append(columns if keep_rays else None)
    total = (
        int.from_bytes(votes[0], "little")
        + int.from_bytes(votes[1], "little")
        + int.from_bytes(votes[2], "little")
    ).to_bytes(grid.size, "little")
    table = bytes([0, 0, 1, 1] + [0] * 252)
    inside = bytearray(total.translate(table))
    return (inside, rays) if keep_rays else inside


def _xor(a, b):
    return (int.from_bytes(a, "little") ^ int.from_bytes(b, "little")).to_bytes(len(a), "little")


def _changes(inside, grid, axis):
    """Flat indices c of cells whose neighbour c + stride along `axis` is on the other side."""
    n = grid.n
    stride = (1, n[0], n[0] * n[1])[axis]
    diff = _xor(bytes(inside[:-stride]), bytes(inside[stride:]))
    found = []
    pos = diff.find(1)
    while pos >= 0:
        found.append(pos)
        pos = diff.find(1, pos + 1)
    if axis == 0:
        found = [c for c in found if c % n[0] != n[0] - 1]
    elif axis == 1:
        found = [c for c in found if (c // n[0]) % n[1] != n[1] - 1]
    return found


def _coords(c, n):
    i = c % n[0]
    j = (c // n[0]) % n[1]
    k = c // (n[0] * n[1])
    return i, j, k


def blocky_surface(inside, grid):
    """The cells' outer squares (two triangles each), facing out. Points are cell corners."""
    n = grid.n
    h = grid.cell
    ox, oy, oz = grid.origin
    corner_index = {}
    points = []

    def corner(i, j, k):
        key = (i, j, k)
        found = corner_index.get(key)
        if found is None:
            found = corner_index[key] = len(points)
            points.append((ox + i * h, oy + j * h, oz + k * h))
        return found

    facets = []
    for axis in (0, 1, 2):
        for c in _changes(inside, grid, axis):
            i, j, k = _coords(c, n)
            filled = inside[c] == 1  # the lower cell is the inside one: the square faces +axis
            if axis == 0:
                quad = [
                    corner(i + 1, j, k),
                    corner(i + 1, j + 1, k),
                    corner(i + 1, j + 1, k + 1),
                    corner(i + 1, j, k + 1),
                ]
            elif axis == 1:
                quad = [
                    corner(i, j + 1, k),
                    corner(i, j + 1, k + 1),
                    corner(i + 1, j + 1, k + 1),
                    corner(i + 1, j + 1, k),
                ]
            else:
                quad = [
                    corner(i, j, k + 1),
                    corner(i + 1, j, k + 1),
                    corner(i + 1, j + 1, k + 1),
                    corner(i, j + 1, k + 1),
                ]
            if not filled:
                quad.reverse()
            facets.append((quad[0], quad[1], quad[2]))
            facets.append((quad[0], quad[2], quad[3]))
    return points, facets


def dual_surface(inside, grid, crossings=None, normals=None, sharp=False):
    """A smooth surface between inside and outside cells (surface nets): one point per block
    of 2 x 2 x 2 cell centres that is partly inside, placed at the mean of where its edges
    cross the surface (the edge middle when the exact place is not known), or, with
    `sharp`, where the crossing faces' planes meet (dual contouring: corners stay corners).
    Every edge between an inside and an outside cell centre gives a square of four such
    points. `crossings`: {(cell, axis): position on that edge}; `normals`: {(cell, axis):
    the crossed facet's unit normal}."""
    n = grid.n
    h = grid.cell
    ox, oy, oz = grid.origin
    nx, nxy = n[0], n[0] * n[1]
    strides = (1, nx, nxy)
    crossings = crossings or {}
    normals = normals or {}
    vertex_of = {}
    points = []

    def edge_point(c, axis):
        exact = crossings.get((c, axis))
        i, j, k = _coords(c, n)
        base = [ox + (i + 0.5) * h, oy + (j + 0.5) * h, oz + (k + 0.5) * h]
        if exact is not None:
            base[axis] = exact
        else:
            base[axis] += 0.5 * h
        return tuple(base)

    def block_point(bi, bj, bk):
        key = (bi, bj, bk)
        found = vertex_of.get(key)
        if found is not None:
            return found
        # the block's 8 cell centres: (bi..bi+1, bj..bj+1, bk..bk+1)
        hits = []
        planes = []
        for axis in (0, 1, 2):
            others = [a for a in range(3) if a != axis]
            for d1 in (0, 1):
                for d2 in (0, 1):
                    idx = [bi, bj, bk]
                    idx[others[0]] += d1
                    idx[others[1]] += d2
                    c = idx[0] + nx * idx[1] + nxy * idx[2]
                    if inside[c] != inside[c + strides[axis]]:
                        p = edge_point(c, axis)
                        hits.append(p)
                        nrm = normals.get((c, axis))
                        if nrm is not None:
                            planes.append((p, nrm))
        if not hits:
            mass = (ox + (bi + 1.0) * h, oy + (bj + 1.0) * h, oz + (bk + 1.0) * h)
        else:
            mass = (
                sum(p[0] for p in hits) / len(hits),
                sum(p[1] for p in hits) / len(hits),
                sum(p[2] for p in hits) / len(hits),
            )
        point = mass
        if sharp and len(planes) >= 2:
            point = _qef_point(planes, mass, h)
            lo = (ox + (bi + 0.5) * h, oy + (bj + 0.5) * h, oz + (bk + 0.5) * h)
            if not all(lo[a] - 1e-9 <= point[a] <= lo[a] + h + 1e-9 for a in range(3)):
                point = mass
        found = vertex_of[key] = len(points)
        points.append(point)
        return found

    facets = []
    for axis in (0, 1, 2):
        a1, a2 = [a for a in range(3) if a != axis]
        for c in _changes(inside, grid, axis):
            idx = list(_coords(c, n))
            # the four blocks around the edge from cell c along `axis`
            quad = []
            for d1, d2 in ((0, 0), (1, 0), (1, 1), (0, 1)):
                b = list(idx)
                b[a1] -= 1 - d1
                b[a2] -= 1 - d2
                if min(b) < 0 or b[0] >= n[0] - 1 or b[1] >= n[1] - 1 or b[2] >= n[2] - 1:
                    quad = None
                    break
                quad.append(block_point(b[0], b[1], b[2]))
            if quad is None:
                continue
            lower_inside = inside[c] == 1
            # (a1, a2, axis) is right-handed for axis x and z, left-handed for y
            facing_up = lower_inside != (axis == 1)
            if not facing_up:
                quad.reverse()
            facets.append((quad[0], quad[1], quad[2]))
            facets.append((quad[0], quad[2], quad[3]))
    return points, facets


def _qef_point(planes, mass, h):
    """The point closest (least squares) to all the planes (p, n), pulled a little toward
    `mass` so flat spots stay put: dual contouring's vertex."""
    reg = 0.05
    ata = [[reg, 0.0, 0.0], [0.0, reg, 0.0], [0.0, 0.0, reg]]
    atb = [reg * mass[0], reg * mass[1], reg * mass[2]]
    for p, nrm in planes:
        d = dot(nrm, p)
        for r in range(3):
            for c in range(3):
                ata[r][c] += nrm[r] * nrm[c]
            atb[r] += nrm[r] * d
    solved = _solve3(ata, atb)
    return solved if solved is not None else mass


def _solve3(m, b):
    (a, bb, c), (d, e, f), (g, hh, i) = m
    det = a * (e * i - f * hh) - bb * (d * i - f * g) + c * (d * hh - e * g)
    if abs(det) < 1e-18:
        return None
    x = (b[0] * (e * i - f * hh) - bb * (b[1] * i - f * b[2]) + c * (b[1] * hh - e * b[2])) / det
    y = (a * (b[1] * i - f * b[2]) - b[0] * (d * i - f * g) + c * (d * b[2] - b[1] * g)) / det
    z = (a * (e * b[2] - b[1] * hh) - bb * (d * b[2] - b[1] * g) + b[0] * (d * hh - e * g)) / det
    return (x, y, z)


def exact_crossings(points, facets, grid, inside, rays):
    """Where the mesh crosses each edge between two cell centres that changed side
    ({(cell, axis): position}) and the crossed facet's unit normal: the rays of solid_cells
    run through the cell centres, so an edge along a ray is crossed exactly where a facet
    cuts that ray."""
    n = grid.n
    strides = (1, n[0], n[0] * n[1])
    h = grid.cell
    found = {}
    normals = {}
    for axis in (0, 1, 2):
        a1, a2 = [a for a in range(3) if a != axis]
        changed = set(_changes(inside, grid, axis))
        if not changed or not rays[axis]:
            continue
        origin = grid.origin[axis]
        for (i, j), hits in rays[axis].items():
            base = i * strides[a1] + j * strides[a2]
            for t, _step, facet in hits:
                k = int(math.floor((t - origin) / h - 0.5))
                if k < 0 or k >= n[axis] - 1:
                    continue
                c = base + k * strides[axis]
                if c in changed and (c, axis) not in found:
                    found[(c, axis)] = t
                    try:
                        normals[(c, axis)] = unit(facet_normal(points, facets[facet]))
                    except MeshError:
                        pass
    return found, normals


def rebuild(points, facets, density, kind="Fast", join=True):
    """Repair > Rebuild (and Remesh Uniform of a closed body): a new closed surface made from
    the cells inside the mesh. Fast: the surface between the cells (smoothed afterwards by
    the caller); Accurate: its points put where the old surface crosses; Preserve Sharp
    Edges: where the crossed faces' planes meet; Blocky: the cells' own squares. Returns
    (points, facets); raises MeshError when nothing is inside. `join`: cells that touch in a way
    that would leave the surface open are joined (Repair, where closed counts most); Remesh and
    Reduce take smaller cells instead."""
    facets = drop_degenerate(facets)  # a doubled face would be crossed twice
    if not facets:
        raise MeshError(tr("The body has no faces to rebuild from."))
    lo, hi = bounds(points)
    size = max(hi[a] - lo[a] for a in range(3))
    grid = Grid(lo, hi, rebuild_cell(size, density))
    # only Accurate and Preserve Sharp Edges read the rays' crossings: Fast and Blocky do not
    # keep them (a quarter of the peak memory; the same cells)
    exact = kind in ("Accurate", "Preserve Sharp Edges")
    if exact:
        inside, rays = solid_cells(points, facets, grid, keep_rays=True)
    else:
        inside, rays = solid_cells(points, facets, grid), None
    if inside.count(1) == 0:
        raise MeshError(
            tr("No inside could be found: the mesh is a surface with no volume (or far too thin "
            "for this Density). Try a higher Density.")
        )
    crossings, normals = ({}, {})
    if exact:
        crossings, normals = exact_crossings(points, facets, grid, inside, rays)

    def surface(cells):
        if kind == "Blocky":
            out = blocky_surface(cells, grid)
        else:
            out = dual_surface(cells, grid, crossings, normals, kind == "Preserve Sharp Edges")
        return split_shared_edges(out[0], out[1], 1e-4 * rebuild_cell(size, density))

    made = surface(inside)
    if join and any(open_and_non_manifold_edges(made[1])):
        # (many cells touching along edges round one place, in a torn scan: parting them there
        # left the body open. The cells between are filled instead: nothing touches so.)
        made = surface(join_diagonal_cells(inside, grid))
    return made


def join_diagonal_cells(inside, grid):
    """The cells with those added that part two inside cells touching only along an edge, until no
    two do."""
    import numpy as np

    nx, ny, nz = grid.n
    cells = np.frombuffer(bytes(inside), dtype=np.uint8).reshape(nz, ny, nx).astype(bool)
    changed = True
    while changed:
        changed = False
        for one, other in ((0, 1), (0, 2), (1, 2)):
            view = np.moveaxis(cells, (one, other), (0, 1))  # (a view: writing goes to cells)
            a, b, c, d = view[:-1, :-1], view[1:, :-1], view[:-1, 1:], view[1:, 1:]
            first = a & d & ~b & ~c
            if first.any():
                b |= first
                changed = True
            second = b & c & ~a & ~d
            if second.any():
                a |= second
                changed = True
    return bytearray(cells.astype(np.uint8).tobytes())


def split_shared_edges(points, facets, nudge):
    """A closed surface whose edges are each on exactly two faces: where two cells touch
    only along an edge (the rebuild's saddle case) four faces share that edge, and FreeCAD's
    mesh drops faces there (a rough scan's Make Closed Mesh came back with 8 open edges).
    Around such an edge each face is paired with the next face, turning towards its inside,
    so every solid wedge keeps its own two faces; the edge's points then get one copy per
    fan of faces joined this way, each copy moved `nudge` towards its own fan so nothing
    merges them again. Returns (points, facets)."""
    points = [tuple(p) for p in points]
    facets = [tuple(f) for f in facets]
    on_edge = {}
    for i, f in enumerate(facets):
        for k in range(3):
            key = (min(f[k], f[(k + 1) % 3]), max(f[k], f[(k + 1) % 3]))
            on_edge.setdefault(key, []).append(i)
    crowded = [e for e, faces in on_edge.items() if len(faces) > 2]
    if not crowded:
        return points, facets
    partner = {}
    for a, b in crowded:
        d = unit(sub(points[b], points[a]))
        x = None
        turns = []
        for i in on_edge[(a, b)]:
            c = next(v for v in facets[i] if v not in (a, b))
            r = sub(points[c], points[a])
            r = sub(r, scale(d, dot(r, d)))
            if x is None:
                x = unit(r)
                y = cross(d, x)
            angle = math.atan2(dot(r, y), dot(r, x))
            f = facets[i]
            normal = cross(sub(points[f[1]], points[f[0]]), sub(points[f[2]], points[f[0]]))
            # turning by increasing angle moves along cross(d, r): inside is -normal
            inward = -dot(normal, cross(d, unit(r)))
            turns.append((angle, i, 1 if inward > 0 else -1))
        turns.sort()
        n = len(turns)
        for k, (_, i, step) in enumerate(turns):
            partner[((a, b), i)] = turns[(k + step) % n][1]
    around = {}
    for i, f in enumerate(facets):
        for v in f:
            around.setdefault(v, []).append(i)
    for v in sorted({v for e in crowded for v in e}):
        faces = around.get(v, [])
        parent = {i: i for i in faces}

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        def join(i, j):
            if i in parent and j in parent:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[ri] = rj

        for i in faces:
            for w in facets[i]:
                if w == v:
                    continue
                key = (min(v, w), max(v, w))
                sharing = on_edge.get(key, [])
                if len(sharing) == 2:
                    join(*sharing)
                elif (key, i) in partner:
                    join(i, partner[(key, i)])
        fans = {}
        for i in faces:
            fans.setdefault(find(i), []).append(i)
        for members in list(fans.values())[1:]:
            centre = [0.0, 0.0, 0.0]
            corners = [w for i in members for w in facets[i] if w != v]
            for w in corners:
                for k in range(3):
                    centre[k] += points[w][k] / len(corners)
            towards = sub(tuple(centre), points[v])
            size = math.sqrt(dot(towards, towards)) or 1.0
            points.append(add(points[v], scale(towards, nudge / size)))
            copy = len(points) - 1
            for i in members:
                facets[i] = tuple(copy if w == v else w for w in facets[i])
    return points, facets


def without_flaps(facets):
    """Which facets (an n x 3 array) stay once the flaps are off, as a mask; None when there are
    none. A flap is two facets on the same three corners, one each way round, with an edge that
    only the two of them have: it encloses nothing and hangs on the body. (Two facets back to
    back in the wall between two bodies that touch have no such edge, and stay.)"""
    import numpy as np

    facets = np.asarray(facets, dtype=np.int64).reshape(-1, 3)
    if not len(facets):
        return None
    big = int(facets.max()) + 1
    low = np.sort(facets, axis=1)
    keep = np.ones(len(facets), dtype=bool)
    while True:
        at = np.flatnonzero(keep)
        order = at[np.lexsort((low[at, 2], low[at, 1], low[at, 0]))]
        same = np.flatnonzero((low[order[1:]] == low[order[:-1]]).all(axis=1))
        one, two = order[same], order[same + 1]
        # the way round: of two facets on the same corners, one has a's successor before a
        turned = facets[two, (np.argmax(facets[two] == facets[one, :1], axis=1) + 1) % 3]
        opposite = turned != facets[one, 1]
        one, two = one[opposite], two[opposite]
        if not len(one):
            break
        ends = facets[at][:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
        code, uses = np.unique(ends.min(axis=1) * big + ends.max(axis=1), return_counts=True)
        own = facets[one][:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
        own = uses[np.searchsorted(code, own.min(axis=1) * big + own.max(axis=1))].reshape(-1, 3)
        flap = (own == 2).any(axis=1)
        if not flap.any():
            break
        keep[one[flap]] = keep[two[flap]] = False
    return None if keep.all() or not keep.any() else keep
