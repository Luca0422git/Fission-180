# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does a solid run through itself (place)? And is it what a boolean should have given (common_of)?

Faces thickened by more than a gap between them is wide give a solid whose walls run through each other. OpenCASCADE
calls it valid, and its own check for it (shape.check(True)) takes up to a second and more, and finds faces that only
touch as well. Here the solid is meshed coarsely, and most have no two triangles that cross each other: done, for less
than it took to make the solid. For the others it is counted, on a fine mesh and round some of those places, how many
times the skin goes round a point: once inside and never outside, and only where the solid runs through itself twice or
less than never."""

COARSE = (8.0, 0.6)  # the first mesh is off by this part of the thickness at most, its angle in radians
FINE = (20.0, 0.25)
FINER = 5.0  # and one so much finer has the last word
SPOTS = 12  # crossings looked at, at most
POINTS = 64  # places looked at round each
SHARE = 0.03  # of these places: fewer are the meshes' roughness
PLACES = 1200  # common_of() looks at so many
MISSED = 0.005  # and so large a share of them may be wrong
AT_ONCE = 60000  # pairs of an edge and a triangle looked at in one go, about
SMOOTH = ("Part::GeomPlane", "Part::GeomCylinder", "Part::GeomCone", "Part::GeomSphere")


def cannot(piece):
    """Is `piece` one face whose walls never meet, short of its centre? (surface_geom.folds_at looks at that.)"""
    return len(piece.Faces) == 1 and piece.Faces[0].Surface.TypeId in SMOOTH


def place(solid, thick):
    """A point where `solid`, of walls about `thick` mm, runs through itself, or None."""
    thick = abs(thick)
    points, faces = _mesh(solid, thick / COARSE[0], COARSE[1])
    if not len(crossings(points, faces)):
        return None
    size = max(thick / FINE[0], min(thick / 4.0, _across(points) / 4000.0))
    if not len(crossings(*_mesh(solid, size, FINE[1]))):
        return None  # (two round faces close together, or one that lies along another: the coarse mesh was off)
    return _place(solid, size / FINER, FINE[1] / 2.0)


def _across(points):
    return float(((points.max(axis=0) - points.min(axis=0)) ** 2).sum() ** 0.5)


def _mesh(solid, size, angle):
    """(tessellate alone asks for 6 degrees from one triangle to the next.)"""
    import MeshPart
    import numpy as np

    solid = solid.copy(False)
    MeshPart.meshFromShape(Shape=solid, LinearDeflection=size, AngularDeflection=angle, Relative=False)
    points, faces = solid.tessellate(size)  # (what is there now)
    points, faces = np.array([tuple(p) for p in points]), np.array(faces)
    a, b, c = faces.T
    return points, faces[(a != b) & (b != c) & (a != c)]


def _place(solid, size, angle):
    """(What runs less than about two hundredths of the thickness into itself is not seen.)"""
    import numpy as np

    points, faces = _mesh(solid, size, angle)
    found = crossings(points, faces)
    if not len(found):
        return None
    way = 1 if solid.Volume > 0 else -1
    worst, where = SHARE, None
    for at in found[:: -(-len(found) // SPOTS)]:
        times = way * windings(points, faces, at + 4.0 * size * _round_it())
        share = np.mean((times < 0) | (times > 1))
        if share > worst:
            worst, where = share, tuple(float(x) for x in at)
    return where


def common_of(sharp, parts, solid, reach):
    """Is `solid` what `sharp` and the `parts` together, about `reach` mm thick, have in common? (OpenCASCADE's boolean has
    left a sliver of it, or lost a third of one wall, and called it valid.) Asked at PLACES places in `sharp`, the same
    ones each time: in the meshes, and exactly where those say no."""
    import numpy as np

    if not solid.Solids:
        return False
    size, made, places = reach / COARSE[0], np.random.default_rng(2), []
    meshes = [_mesh(part, size, COARSE[1]) for part in parts]
    for points, _faces in meshes:  # each part gets its share: the bar along a corner is small beside the walls
        low, high = points.min(axis=0), points.max(axis=0)
        some = made.uniform(low, high, (max(20, PLACES // len(parts)), 3))
        places.append(some)
    places = np.concatenate(places)
    places = places[_in(sharp, _mesh(sharp, size, COARSE[1]), places)]
    wanted = np.zeros(len(places), bool)
    for part, mesh in zip(parts, meshes):
        wanted |= _in(part, mesh, places)
    wrong = places[wanted != _in(solid, _mesh(solid, size, COARSE[1]), places)]
    if len(wrong) <= MISSED * len(places):
        return True
    import FreeCAD as App

    asked, bad = [App.Vector(*map(float, at)) for at in wrong[:: -(-len(wrong) // SPOTS)]], 0
    for at in asked:
        want = any(part.BoundBox.isInside(at) and part.isInside(at, 1e-3, True) for part in parts)
        bad += sharp.isInside(at, 1e-3, True) and want != solid.isInside(at, 1e-3, True)
    return bad * len(wrong) <= MISSED * len(places) * len(asked)


def _in(solid, mesh, places):
    """Which of `places` are in `solid`, by its mesh."""
    import numpy as np

    points, faces = mesh
    near = ((places >= points.min(axis=0)) & (places <= points.max(axis=0))).all(axis=1)
    found = np.zeros(len(places), bool)
    if near.any():
        found[near] = windings(points, faces, places[near]) * (1 if solid.Volume > 0 else -1) > 0
    return found


# -- triangles that cross -------------------------------------------------------------------------------
def crossings(points, faces):
    """Where edges of the triangles go through the inside of others."""
    import numpy as np

    edges = np.unique(np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1), axis=0)
    corners, ends = points[faces], points[edges]
    boxes = corners.min(axis=1), corners.max(axis=1), ends.min(axis=1), ends.max(axis=1)
    found = []
    _meeting(boxes, np.arange(len(faces)), np.arange(len(edges)), found, 0)
    if not found:
        return np.zeros((0, 3))
    t, e = (np.concatenate(part) for part in zip(*found))
    apart = (edges[e][:, :, None] != faces[t][:, None, :]).all(axis=(1, 2))
    t, e = t[apart], e[apart]
    p, q, a = ends[e, 0], ends[e, 1], corners[t, 0]
    normal = np.cross(corners[t, 1] - a, corners[t, 2] - a)
    size = np.linalg.norm(normal, axis=1)
    normal /= np.where(size > 1e-12, size, 1.0)[:, None]
    u, v = np.einsum("nk,nk->n", p - a, normal), np.einsum("nk,nk->n", q - a, normal)
    keep = (size > 1e-12) & (u * v < 0) & (np.minimum(abs(u), abs(v)) > 1e-6)
    t, p, q, normal, u, v = (x[keep] for x in (t, p, q, normal, u, v))
    at = p + (q - p) * (u / (u - v))[:, None]
    inside = np.ones(len(at), bool)
    for k in range(3):
        begin, side = corners[t, k], corners[t, (k + 1) % 3] - corners[t, k]
        over = np.einsum("nk,nk->n", np.cross(side, at - begin), normal)
        inside &= over > 1e-7 * np.linalg.norm(side, axis=1)
    return at[inside]


def _meeting(boxes, t, e, found, depth):
    """Puts (triangles, edges) whose boxes meet into `found`: halved where that leaves less to compare."""
    import numpy as np

    if not len(t) or not len(e):
        return
    low, high, low_e, high_e = boxes
    if len(t) * len(e) > AT_ONCE and depth < 40:
        best = None
        for k in range(3):
            middle = np.median(low[t, k] + high[t, k]) / 2.0
            parts = low[t, k] <= middle, low_e[e, k] <= middle, high[t, k] >= middle, high_e[e, k] >= middle
            many = [int(part.sum()) for part in parts]
            cost = many[0] * many[1] + many[2] * many[3]
            if best is None or cost < best[0]:
                best = cost, parts
        cost, parts = best
        if cost < 0.8 * len(t) * len(e):
            _meeting(boxes, t[parts[0]], e[parts[1]], found, depth + 1)
            _meeting(boxes, t[parts[2]], e[parts[3]], found, depth + 1)
            return
    for some in np.array_split(e, 1 + len(t) * len(e) // (20 * AT_ONCE)):
        meet = np.ones((len(some), len(t)), bool)
        for k in range(3):
            meet &= (low_e[some, k][:, None] <= high[t, k]) & (high_e[some, k][:, None] >= low[t, k])
        i, j = np.nonzero(meet)
        found.append((t[j], some[i]))


# -- how many times the skin goes round a point -----------------------------------------------------------
def windings(points, faces, places):
    """How many times the closed skin goes round each of `places` (counted along a ray)."""
    import numpy as np

    turn = _turn()
    corners, places = (points @ turn)[faces], places @ turn
    low, high = corners.min(axis=1), corners.max(axis=1)
    near = (low[:, :2] <= places[:, :2].max(axis=0)).all(axis=1) & (high[:, :2] >= places[:, :2].min(axis=0)).all(axis=1)
    a, b, c = np.moveaxis(corners[near & (high[:, 2] >= places[:, 2].min())], 1, 0)
    x, y, z = (places[:, None, k] for k in range(3))

    def side(p, q):
        return (q[:, 0] - p[:, 0]) * (y - p[:, 1]) - (q[:, 1] - p[:, 1]) * (x - p[:, 0])

    sides = np.stack([side(b, c), side(c, a), side(a, b)])
    total = sides.sum(axis=0)
    height = (sides[0] * a[:, 2] + sides[1] * b[:, 2] + sides[2] * c[:, 2]) / np.where(total == 0, 1.0, total)
    above = height > z
    return ((sides > 0).all(axis=0) & above).sum(axis=1) - ((sides < 0).all(axis=0) & above).sum(axis=1)


_made = {}


def _turn():
    """A turn that puts no edge of a usual part along the ray."""
    if "turn" not in _made:
        import numpy as np

        _made["turn"] = np.linalg.qr(np.array([[0.31, 0.77, 0.55], [0.82, -0.23, 0.41], [0.13, 0.62, -0.71]]))[0]
    return _made["turn"]


def _round_it():
    """POINTS places in a ball of radius 1, the same ones each time."""
    if "ball" not in _made:
        import numpy as np

        made = np.random.default_rng(1)
        ball = made.normal(0.0, 1.0, (POINTS, 3))
        far = made.uniform(0.1, 1.0, (POINTS, 1)) ** (1.0 / 3.0)
        _made["ball"] = ball * far / np.linalg.norm(ball, axis=1, keepdims=True)
    return _made["ball"]
