# SPDX-License-Identifier: LGPL-2.1-or-later
"""Mesh bodies in Measure: a corner of the mesh, and the whole mesh's distance to something. No
Qt code. A mesh has no edges and faces of a part: a click on it takes the corner of its
triangles nearest the click (Fusion's Measure picks points on a mesh: Autodesk forum "Using the
measuring tool with meshes"); with the Body filter the mesh is taken whole."""

import numpy as np

CHUNK = 150  # triangles handed to OpenCASCADE at a time, nearest first
MOST = 6000  # triangles close enough to matter: past this the answer would take minutes
LOOK = 30000  # triangles whose own distance is looked at to leave the far ones out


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


def _gap(lo, hi, others):
    """For each box the distance to the nearest of the other boxes (never more than the
    distance of what is in them)."""
    best = np.full(len(lo), np.inf)
    for olo, ohi in others:
        d = np.maximum(np.maximum(olo - hi, lo - ohi), 0.0)
        best = np.minimum(best, np.sqrt((d * d).sum(axis=1)))
    return best


def _compound(tris):
    import FreeCAD as App
    import Part

    faces = []
    for t in tris:
        a, b, c = (App.Vector(*[float(x) for x in p]) for p in t)
        if (b - a).cross(c - a).Length > 1e-12:
            faces.append(Part.Face(Part.makePolygon([a, b, c, a])))
    return Part.makeCompound(faces) if faces else None


def distance(tris, other):
    """(distance, (point on the mesh, point on the other)) of a mesh's triangles and a Part
    shape. The triangles are tried nearest first; those whose box is farther away than what
    was found cannot be nearer."""
    if not len(tris):
        raise ValueError("the mesh has no faces")
    parts = other.Faces or other.Edges or other.Vertexes
    boxes = []
    for part in parts:
        b = part.BoundBox  # (never smaller than the part)
        b.enlarge(1e-6 + 0.01 * b.DiagonalLength)  # (once drawn: that of its triangles)
        boxes.append((np.array((b.XMin, b.YMin, b.ZMin)), np.array((b.XMax, b.YMax, b.ZMax))))
    low = _gap(tris.min(axis=1), tris.max(axis=1), boxes)
    best, pair = None, None
    if len(tris) > 4 * CHUNK:
        low, best = _sharper(tris, low, other)
    order = np.argsort(low, kind="stable")
    for start in range(0, len(order), CHUNK):
        take = order[start : start + CHUNK]
        if best is not None:
            take = take[low[take] <= best + 1e-9]
            if not len(take) or (pair and best <= 1e-9):
                break
        if start >= MOST:
            raise TooMany(
                "The mesh has too many faces beside this one to measure to it whole. Pick a "
                "corner of the mesh (Selection Filter Face/Edge/Vertex), or Reduce the mesh."
            )
        shape = _compound(tris[take])
        if shape is None:
            continue
        found, pairs, _info = shape.distToShape(other)
        if pairs and (pair is None or found < best):
            best, pair = found, (pairs[0][0], pairs[0][1])
    if pair is None:
        raise ValueError("the mesh has no faces")
    return float(best), pair


def _sharper(tris, low, other):
    """(low, a distance the answer is not longer than): how far every triangle may at least be,
    from the distance of its middle to the shape itself. A box says little beside a long
    slanted edge or a big face."""
    import FreeCAD as App
    import Part

    middle = tris.mean(axis=1)
    radius = np.sqrt(((tris - middle[:, None, :]) ** 2).sum(axis=2)).max(axis=1)
    low = low.copy()
    best = np.inf
    order = np.argsort(low, kind="stable")
    # a few spread over the mesh first: they leave out most of the rest
    first = order[:: max(1, len(order) // 200)]
    seen = np.zeros(len(tris), dtype=bool)
    looked = 0
    for k in np.concatenate([first, order]):
        if seen[k] or low[k] > best:
            continue
        looked += 1
        if looked > LOOK:
            raise TooMany(
                "The mesh has too many faces beside this one to measure to it whole. Pick a "
                "corner of the mesh (Selection Filter Face/Edge/Vertex), or Reduce the mesh."
            )
        seen[k] = True
        d = other.distToShape(Part.Vertex(App.Vector(*[float(c) for c in middle[k]])))[0]
        best = min(best, d)
        low[k] = max(low[k], d - radius[k])
    return low, best


def between(first, second):
    """distance() of two meshes' triangles: those of the second that can matter as a shape."""
    a, b = (first, second) if len(first) >= len(second) else (second, first)
    # a first idea of the distance: corners against corners, thinned out
    pa, pb = a.reshape(-1, 3), b.reshape(-1, 3)
    pa, pb = pa[:: max(1, len(pa) // 1500)], pb[:: max(1, len(pb) // 1500)]
    far = float(np.sqrt(((pa[:, None, :] - pb[None, :, :]) ** 2).sum(axis=2).min()))
    # (true corners of both: the answer is not longer)
    for _round in range(3):
        for swap in (False, True):
            x, y = (b, a) if not swap else (a, b)
            box = [(y.min(axis=(0, 1)), y.max(axis=(0, 1)))]
            x = x[_gap(x.min(axis=1), x.max(axis=1), box) <= far + 1e-9]
            a, b = (a, x) if not swap else (x, b)
    if len(b) > len(a):
        a, b = b, a
    if len(b) > 800:
        raise TooMany(
            "These meshes have too many faces beside each other to measure whole. Pick a corner "
            "on each (Selection Filter Face/Edge/Vertex)."
        )
    return distance(a, _compound(b))
