# SPDX-License-Identifier: LGPL-2.1-or-later
"""Mesh bodies in Measure: a corner of the mesh, and the whole mesh's distance to something. No
Qt code. A mesh has no edges and faces of a part: a click on it takes the corner of its
triangles nearest the click (Fusion's Measure picks points on a mesh: Autodesk forum "Using the
measuring tool with meshes"); with the Body filter the mesh is taken whole."""

import numpy as np

MOST = 5000  # triangles about equally near that are measured to a shape itself
STARTS = 8  # places they are looked at from
ROUNDS = 80
PAIRS = 400000  # pairs of groups of two meshes looked at together
TOO_MANY = (
    "The mesh has too many faces beside this one to measure to it whole. Pick a corner of the "
    "mesh (Selection Filter Face/Edge/Vertex), or Reduce the mesh."
)
TOO_MANY_BOTH = (
    "These meshes have too many faces beside each other to measure whole. Pick a corner on each "
    "(Selection Filter Face/Edge/Vertex)."
)


class TooMany(ValueError):
    pass


def placed(mesh, placement):
    """(corners (n, 3), faces (m, 3)) of a Mesh.Mesh put at `placement`, in full precision (a
    Mesh moves its corners in single precision: a cube of 1000 mm3 measured 1000.002)."""
    points, facets = mesh.Topology
    corners = np.array([(p.x, p.y, p.z) for p in points], dtype=float).reshape(-1, 3)
    m = placement.toMatrix()
    turn = np.array([[m.A11, m.A12, m.A13], [m.A21, m.A22, m.A23], [m.A31, m.A32, m.A33]])
    corners = corners @ turn.T + np.array([m.A14, m.A24, m.A34])
    return corners, np.array(facets, dtype=int).reshape(-1, 3)


def area(tris):
    cross = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    return float(0.5 * np.sqrt((cross * cross).sum(axis=1)).sum())


def volume(tris):
    """What a closed mesh holds."""
    if not len(tris):
        return 0.0
    t = tris - tris[0, 0]  # (near the mesh: no big numbers taken from each other)
    return abs(float((t[:, 0] * np.cross(t[:, 1], t[:, 2])).sum() / 6.0))


def mass_properties(tris):
    """{volume, area, center, inertia, box} of a closed mesh, as properties_core.combine wants
    them (inertia: 3 x 3 rows of volume times mm^2 about the centre). Each triangle makes a
    tetrahedron with one corner of the mesh; what lies outside counts away again."""
    base = tris[0, 0]
    t = tris - base
    six = (t[:, 0] * np.cross(t[:, 1], t[:, 2])).sum(axis=1)
    total = six.sum() / 6.0
    if abs(total) < 1e-9:
        return None
    if total < 0:  # (its faces point inward)
        six, total = -six, -total
    s = t.sum(axis=1)
    centre = (six[:, None] * s).sum(axis=0) / 24.0 / total
    second = np.einsum("i,ij,ik->jk", six, s, s)
    second = (second + np.einsum("i,inj,ink->jk", six, t, t)) / 120.0
    second -= total * np.outer(centre, centre)
    inertia = np.trace(second) * np.eye(3) - second
    points = tris.reshape(-1, 3)
    return {
        "volume": float(total),
        "area": area(tris),
        "center": tuple(float(c) for c in centre + base),
        "inertia": [[float(v) for v in row] for row in inertia],
        "box": tuple(float(c) for c in (*points.min(axis=0), *points.max(axis=0))),
    }


def to_plane(tris, origin, normal):
    """distance() to an endless plane."""
    n = np.array(tuple(normal), dtype=float)
    n /= np.sqrt((n * n).sum())
    p = tris.reshape(-1, 3)
    h = (p - np.array(tuple(origin))) @ n
    heights = h.reshape(-1, 3)
    across = np.where((heights.min(axis=1) <= 0) & (heights.max(axis=1) >= 0))[0]
    if len(across):
        t, k = tris[across[0]], heights[across[0]]
        lo, hi = int(np.argmin(k)), int(np.argmax(k))
        w = 0.0 if k[hi] == k[lo] else -k[lo] / (k[hi] - k[lo])
        met = tuple(t[lo] + (t[hi] - t[lo]) * w)
        return 0.0, (met, met)
    i = int(np.argmin(np.abs(h)))
    return float(abs(h[i])), (tuple(p[i]), tuple(p[i] - n * h[i]))


def nearest_corner(points, point):
    """(number of the corner, its place) nearest `point`."""
    k = int(np.argmin(((points - np.array(tuple(point))) ** 2).sum(axis=1)))
    return k, tuple(float(c) for c in points[k])


class _Tree:
    """Boxes round ever smaller groups of a mesh's triangles, so that whole parts of a big mesh
    are left out at once. level[0] is one box round everything; the last holds LEAF triangles a
    box. order: the triangles as the boxes take them (neighbours beside each other)."""

    LEAF = 4

    def __init__(self, tris):
        low, high = tris.min(axis=1), tris.max(axis=1)
        middle = (low + high) / 2.0
        size = max(float((middle.max(axis=0) - middle.min(axis=0)).max()), 1e-12)
        cell = ((middle - middle.min(axis=0)) / size * 1023.0).astype(np.int64)
        code = np.zeros(len(tris), dtype=np.int64)
        for bit in range(10):  # (the bits of x, y and z in turn: near places, near numbers)
            for axis in range(3):
                code |= ((cell[:, axis] >> bit) & 1) << (3 * bit + axis)
        order = np.argsort(code, kind="stable")
        leaves = 1
        while leaves * self.LEAF < len(tris):
            leaves *= 2
        # (the last triangle again and again fills it up)
        self.order = order[np.minimum(np.arange(leaves * self.LEAF), len(tris) - 1)]
        low = low[self.order].reshape(leaves, self.LEAF, 3).min(axis=1)
        high = high[self.order].reshape(leaves, self.LEAF, 3).max(axis=1)
        self.level = [(low, high)]
        while len(low) > 1:
            low = np.minimum(low[::2], low[1::2])
            high = np.maximum(high[::2], high[1::2])
            self.level.insert(0, (low, high))


def _drawn(shape, step):
    """A Part shape as triangles no farther than about `step` from it (an edge: triangles with
    two corners in one place; a point: with all three)."""
    if shape.Faces:
        points, faces = shape.tessellate(step)
        if faces:
            return np.array([(p.x, p.y, p.z) for p in points])[np.array(faces, dtype=int)]
    if shape.Edges:
        found = []
        for edge in shape.Edges:
            p = np.array([tuple(q) for q in edge.discretize(Deflection=step)])
            found.append(np.stack([p[:-1], p[1:], p[1:]], axis=1))
        return np.concatenate(found)
    return np.array([[tuple(v.Point)] * 3 for v in shape.Vertexes])


def distance(tris, other):
    """(distance, (point on the mesh, point on the other)) of a mesh's triangles and a Part
    shape. The shape's own triangles say which of the mesh can be nearest; those are measured to
    the shape itself."""
    import FreeCAD as App
    import Part

    if not len(tris):
        raise ValueError("the mesh has no faces")
    if other.Solids:  # (all of the mesh inside a solid: 0, as for a body inside a body)
        corner = tuple(float(c) for c in tris[0, 0])
        if other.distToShape(Part.Vertex(App.Vector(*corner)))[0] <= 1e-9:
            return 0.0, (corner, corner)
    size = max(other.BoundBox.DiagonalLength, 1e-3)
    step = size / 1000.0
    drawn = _drawn(other, step)
    ta, tb = _Tree(tris), _Tree(drawn)
    a, b, gap, guess, _pair = _near(tris, drawn, ta, tb, 4.0 * step, TOO_MANY)
    count = _Tree.LEAF
    one, two = np.divmod(np.arange(count * count), count)
    low = np.full(len(tris), np.inf)
    places = tris.mean(axis=1)  # where each comes nearest to the drawn shape
    order = np.argsort(gap, kind="stable")
    for start in range(0, len(order), 2000):
        take = order[start : start + 2000]
        take = take[gap[take] <= guess + 4.0 * step]
        if not len(take):
            break
        i = ta.order[(a[take][:, None] * count + one).ravel()]
        j = tb.order[(b[take][:, None] * count + two).ravel()]
        found, p, _q = _pairs(tris[i], drawn[j])
        np.minimum.at(low, i, found)
        nearest = found <= low[i]
        places[i[nearest]] = p[nearest]
        guess = min(guess, float(found.min()))
    order = np.nonzero(low <= guess + 4.0 * step)[0]
    order = order[np.argsort(low[order], kind="stable")][:MOST]
    return _settled(tris[order], places[order], other, size / 50.0)


def _settled(tris, places, other, apart):
    """distance() for the few triangles left: from a place on the mesh to the nearest one on the
    shape, from there to the nearest on the mesh, until it stays; from several places."""
    import FreeCAD as App
    import Part

    starts = [places[0]]
    for place in places[1:]:
        if len(starts) >= STARTS:
            break
        if min(np.abs(place - s).max() for s in starts) > apart:
            starts.append(place)
    best, pair = np.inf, None
    for place in starts:
        q, path, still = place, [], 0
        for _round in range(ROUNDS):
            found, p, _q = _pairs(tris, np.broadcast_to(q, tris.shape))
            p = p[int(np.argmin(found))]
            d, points, _info = other.distToShape(Part.Vertex(App.Vector(*[float(c) for c in p])))
            q = np.array(tuple(points[0][0]))
            still = still + 1 if d > best - 1e-10 else 0
            if d < best:
                best, pair = d, (tuple(float(c) for c in p), tuple(float(c) for c in q))
            if still >= 6 or d <= 1e-10:
                break
            path.append(q)
            if len(path) == 4:  # (small even steps: go on to where they lead)
                one, two = path[2] - path[1], path[3] - path[2]
                ratio = float(np.sqrt((two @ two) / max(one @ one, 1e-300)))
                if 0.05 < ratio < 0.999:
                    q = q + two * (ratio / (1.0 - ratio))
                path = []
    return 0.0 if best < 1e-7 else float(best), pair


def between(first, second):
    """distance() of two meshes' triangles."""
    ta, tb = _Tree(first), _Tree(second)
    a, b, gap, best, pair = _near(first, second, ta, tb, 0.0, TOO_MANY_BOTH)
    order = np.argsort(gap, kind="stable")
    count = _Tree.LEAF
    one, two = np.divmod(np.arange(count * count), count)
    for start in range(0, len(order), 2000):
        take = order[start : start + 2000]
        take = take[gap[take] < best * (1 - 1e-9)]
        if not len(take):
            break
        x = first[ta.order[(a[take][:, None] * count + one).ravel()]]
        y = second[tb.order[(b[take][:, None] * count + two).ravel()]]
        found, p, q = _pairs(x, y)
        k = int(np.argmin(found))
        if found[k] < best:
            best, pair = float(found[k]), (p[k], q[k])
    return best, pair


def _near(first, second, ta, tb, more, too_many):
    """(groups of the first, groups of the second, how far their boxes are apart, a distance the
    answer is not longer than, its two points): the pairs of groups that can be as near as
    that, `more` added. Boxes too far apart are left out with all that is in them."""
    a, b = np.zeros(1, dtype=int), np.zeros(1, dtype=int)
    gap = np.zeros(1)
    la = lb = 0
    # a first idea: corners of both
    pa, pb = first.reshape(-1, 3), second.reshape(-1, 3)
    pa, pb = pa[:: max(1, len(pa) // 1000)], pb[:: max(1, len(pb) // 1000)]
    square = ((pa[:, None, :] - pb[None, :, :]) ** 2).sum(axis=2)
    i, j = np.unravel_index(int(np.argmin(square)), square.shape)
    best, pair = float(np.sqrt(square[i, j])), (pa[i], pb[j])
    while la < len(ta.level) - 1 or lb < len(tb.level) - 1:
        if la < len(ta.level) - 1:
            la += 1
            a, b = np.concatenate([2 * a, 2 * a + 1]), np.concatenate([b, b])
        if lb < len(tb.level) - 1:
            lb += 1
            a, b = np.concatenate([a, a]), np.concatenate([2 * b, 2 * b + 1])
        (alo, ahi), (blo, bhi) = ta.level[la], tb.level[lb]
        gap = np.maximum(np.maximum(blo[b] - ahi[a], alo[a] - bhi[b]), 0.0)
        gap = np.sqrt((gap * gap).sum(axis=1))
        keep = gap <= best * (1 - 1e-9) + more
        a, b, gap = a[keep], b[keep], gap[keep]
        if not len(a):
            break
        if len(a) > PAIRS:
            raise TooMany(too_many)
        # a corner in each of the nearest groups: a better idea
        nearest = np.argsort(gap)[:2000]
        ka = ta.order[a[nearest] * _Tree.LEAF << (len(ta.level) - 1 - la)]
        kb = tb.order[b[nearest] * _Tree.LEAF << (len(tb.level) - 1 - lb)]
        d = np.sqrt(((first[ka][:, 0] - second[kb][:, 0]) ** 2).sum(axis=1))
        k = int(np.argmin(d))
        if d[k] < best:
            best, pair = float(d[k]), (first[ka[k], 0], second[kb[k], 0])
    return a, b, gap, best, pair


def _pairs(x, y):
    """(distances, points on x, points on y) of triangle x[i] to triangle y[i]: the shortest of
    its corners to the other's face, of edge to edge, and 0 where an edge goes through."""
    best = np.full(len(x), np.inf)
    p, q = np.zeros((len(x), 3)), np.zeros((len(x), 3))

    def offer(d, u, v):
        nearer = d < best
        best[nearer], p[nearer], q[nearer] = d[nearer], u[nearer], v[nearer]

    for i in range(3):
        for j in range(3):
            offer(*_edges(x[:, i], x[:, (i + 1) % 3], y[:, j], y[:, (j + 1) % 3]))
    for one, two, swap in ((x, y, False), (y, x, True)):
        n = np.cross(two[:, 1] - two[:, 0], two[:, 2] - two[:, 0])
        size = np.sqrt((n * n).sum(axis=1))
        good = size > 1e-14
        n = n / np.where(good, size, 1.0)[:, None]
        high = [((one[:, i] - two[:, 0]) * n).sum(axis=1) for i in range(3)]
        for i in range(3):
            foot = one[:, i] - n * high[i][:, None]
            d = np.where(good & _inside(foot, two, n), np.abs(high[i]), np.inf)
            offer(*((d, foot, one[:, i]) if swap else (d, one[:, i], foot)))
            k = (i + 1) % 3  # an edge from one side of the face to the other
            apart = high[i] - high[k]
            cross = good & (high[i] * high[k] < 0)
            w = high[i] / np.where(cross, apart, 1.0)
            at = one[:, i] + (one[:, k] - one[:, i]) * w[:, None]
            offer(np.where(cross & _inside(at, two, n), 0.0, np.inf), at, at)
    return best, p, q


def _inside(point, tri, n):
    """Whether points in the planes of triangles lie in them."""
    ok = np.ones(len(point), dtype=bool)
    for i in range(3):
        side = np.cross(tri[:, (i + 1) % 3] - tri[:, i], point - tri[:, i])
        ok &= (side * n).sum(axis=1) >= 0.0
    return ok


def _edges(a, b, c, d):
    """(distances, points) of the lines a-b to the lines c-d."""
    u, v, w = b - a, d - c, a - c
    uu, vv, uv = (u * u).sum(axis=1), (v * v).sum(axis=1), (u * v).sum(axis=1)
    uw, vw = (u * w).sum(axis=1), (v * w).sum(axis=1)
    uu1, vv1 = np.where(uu > 0, uu, 1.0), np.where(vv > 0, vv, 1.0)
    full = uu * vv - uv * uv
    skew = full > 1e-14 * uu1 * vv1
    s = np.where(skew, np.clip((uv * vw - vv * uw) / np.where(skew, full, 1.0), 0, 1), 0.0)
    t = np.clip((uv * s + vw) / vv1, 0, 1)
    s = np.clip((uv * t - uw) / uu1, 0, 1)
    p, q = a + u * s[:, None], c + v * t[:, None]
    return np.sqrt(((p - q) ** 2).sum(axis=1)), p, q


def holds(tris, point):
    """Whether a closed mesh has a point inside: a ray from it leaves through an odd number of
    faces (a slanted ray, that runs along no edge)."""
    way = np.array((0.5377, 0.2391, 0.8086))
    e1, e2 = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    across = np.cross(way, e2)
    det = (e1 * across).sum(axis=1)
    good = np.abs(det) > 1e-14
    inv = 1.0 / np.where(good, det, 1.0)
    off = np.array(tuple(point), dtype=float) - tris[:, 0]
    u = (off * across).sum(axis=1) * inv
    side = np.cross(off, e1)
    v = (side * way).sum(axis=1) * inv
    far = (e2 * side).sum(axis=1) * inv
    return bool(int((good & (u >= 0) & (v >= 0) & (u + v <= 1) & (far > 0)).sum()) % 2)
