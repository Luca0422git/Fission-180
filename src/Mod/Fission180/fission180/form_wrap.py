# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM > CREATE > Wrap Mesh: a form laid around a scan and pulled onto it (no Qt, no FreeCAD: numpy only).

It begins as a box or a ball round the mesh, or as faces laid over it: the space is cut into cubes, those with
their middle inside the mesh are kept, and their outside is a cage of four-cornered faces that goes through every
hole the mesh has. Then, over and over, each point of the cage takes the middle of the part of the scan it is nearest
to (so the points spread evenly and reach into corners: Lloyd's way), at last the cage that brings the
whole surface nearest to the scan is worked out by least squares (`_fit`). The distance is measured from the scan to
the form and from the form to the scan (`Distance`); where it is larger than the tolerance the faces are halved
and pulled again.

Fusion has Pull, point by point; this does it for a whole form. Spec: docs/fission180/dev/briefs/track-b2.md."""

import numpy as np

from . import form_cage as fc, form_check, form_create as create, form_subdiv as fs, mesh_distance_core
from . import form_tools as ft
from .form_tools import Need, Tool, check, choice, count, number
from .i18n import tr, trn

FACES, BOX, BALL = STARTS = (tr("Faces over the Mesh"), tr("Box"), tr("Ball"))
SAMPLES = 20000  # places on the scan that are looked at
LARGE = 60000  # triangles from which on a scan is asked another way
SPREAD = 12  # rounds in which the points find their places
FITS = 6  # rounds of least squares
MOST = 2500  # faces after which it is not made finer
AGAIN = 6  # how often it is made finer at most
FEW = 24  # so many faces are made finer by themselves, more of them with all the others
LITTLE = 0.12  # (or this part of the form)
CALM = 0.02  # how much the fit minds a bumpy cage


class Scan:
    """The mesh: places spread evenly over it with the way each looks, and the nearest place to any other."""

    def __init__(self, points, triangles):
        points = np.asarray(points, dtype=float).reshape(-1, 3)
        triangles = np.asarray(triangles, dtype=np.int64).reshape(-1, 3)
        if not len(triangles) or not np.isfinite(points).all():
            raise fc.FormError(tr("The mesh has no faces."))
        self.tris = points[triangles]
        a, b, c = self.tris[:, 0], self.tris[:, 1], self.tris[:, 2]
        flat = np.cross(b - a, c - a)
        size = np.linalg.norm(flat, axis=1)
        keep = size > 1e-12 * max(size.max(), 1e-300)
        self.tris, flat, size = self.tris[keep], flat[keep], size[keep]
        if not len(self.tris):
            raise fc.FormError(tr("The mesh has no surface."))
        self.area = float(size.sum() / 2)
        self.low, self.high = self.tris.min((0, 1)), self.tris.max((0, 1))
        self.size = float((self.high - self.low).max())
        # evenly by area, and always the same ones
        random = np.random.default_rng(1)
        many = min(SAMPLES, max(4000, 4 * len(self.tris)))
        at = (np.arange(many) + 0.5) / many * size.sum()
        tri = np.minimum(np.searchsorted(np.cumsum(size), at), len(size) - 1)
        u, v = random.random((2, many))
        over = u + v > 1
        u, v = np.where(over, 1 - u, u), np.where(over, 1 - v, v)
        a, b, c = (self.tris[tri, k] for k in range(3))
        self.spots = a + u[:, None] * (b - a) + v[:, None] * (c - a)
        self.ways = flat[tri] / size[tri, None]
        corners = np.unique(self.tris.reshape(-1, 3), axis=0)
        self.corners = corners[random.choice(len(corners), SAMPLES, False)] if len(corners) > SAMPLES else corners
        self._near, self._close = mesh_distance_core.Nearest(self.tris), None

    def nearest(self, places):
        """The nearest place on the mesh for each. A large scan is asked close by first, on a grid made once (its
        triangles are so small that looking for the size to look in takes ten times as long)."""
        places = np.asarray(places, dtype=float).reshape(-1, 3)
        if len(self.tris) <= LARGE:
            return self._far(places)
        if self._close is None:
            self._close = mesh_distance_core.Surface(self.tris, self.size / 60.0)
        out, found = self._close._closest_of(places)
        left = np.nonzero(~found)[0]
        if len(left):  # (further off: by the nearest of the places spread over it, near enough there)
            at = nearest_of(self.spots, places[left])
            off = ((places[left] - self.spots[at]) * self.ways[at]).sum(1)[:, None] * self.ways[at]
            flat = places[left] - off - self.spots[at]
            wide = np.linalg.norm(flat, axis=1)[:, None]
            step = (self.area / len(self.spots)) ** 0.5
            out[left] = self.spots[at] + flat * np.minimum(1.0, step / np.maximum(wide, 1e-300))
        return out

    def _far(self, places):
        return self._near(places, 4.0 * self.size + float(np.abs(places).max(initial=0.0)))

    def inside(self, places_xy, heights, axis):
        """For lines along `axis` at places_xy: which of `heights` lie inside the mesh (an odd number of its faces
        above). (lines, heights) of bool."""
        u, v = [k for k in range(3) if k != axis]
        a, b, c = (self.tris[:, k] for k in range(3))
        flat = (b[:, u] - a[:, u]) * (c[:, v] - a[:, v]) - (b[:, v] - a[:, v]) * (c[:, u] - a[:, u])
        keep = np.abs(flat) > 1e-14 * self.size**2
        a, b, c, flat = a[keep], b[keep], c[keep], flat[keep]
        out = np.zeros((len(places_xy), len(heights)), dtype=np.int64)
        for start in range(0, len(places_xy), 256):
            p = places_xy[start:start + 256]
            low, high = np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c)
            line, tri = np.nonzero((p[:, None, 0] >= low[None, :, u]) & (p[:, None, 0] < high[None, :, u])
                                   & (p[:, None, 1] >= low[None, :, v]) & (p[:, None, 1] < high[None, :, v]))  # fmt: skip
            if not len(line):
                continue
            x, y = p[line, 0] - a[tri, u], p[line, 1] - a[tri, v]
            s = (x * (c[tri, v] - a[tri, v]) - y * (c[tri, u] - a[tri, u])) / flat[tri]
            t = ((b[tri, u] - a[tri, u]) * y - (b[tri, v] - a[tri, v]) * x) / flat[tri]
            on = (s >= 0) & (t >= 0) & (s + t < 1)
            line, tri, s, t = line[on], tri[on], s[on], t[on]
            up = a[tri, axis] + s * (b[tri, axis] - a[tri, axis]) + t * (c[tri, axis] - a[tri, axis])
            slot = np.searchsorted(heights, up)  # (the heights below `slot` have this face above them)
            row = np.zeros((len(p), len(heights) + 1), dtype=np.int64)
            np.add.at(row, (line, slot), 1)
            out[start:start + 256] = np.cumsum(row[:, ::-1], axis=1)[:, ::-1][:, 1:]
        return out % 2 == 1


# -------------------------------------------------------------------- how it begins
def box_round(scan, faces):
    size = np.maximum(scan.high - scan.low, 0.02 * scan.size)
    share = (2 * (size[0] * size[1] + size[1] * size[2] + size[0] * size[2]) / faces) ** 0.5
    counts = [max(1, int(round(s / share))) for s in size]
    return fc.box(*size, counts, (scan.low + scan.high) / 2)


def ball_round(scan, faces):
    size = np.maximum(scan.high - scan.low, 0.02 * scan.size)
    cage = create.quadball(1.0, max(1, int(round((faces / 6.0) ** 0.5))))
    return cage.copy(cage.points * size + (scan.low + scan.high) / 2)


def faces_over(scan, faces):
    """The outside of the cubes whose middle is inside the mesh."""
    edge, made = (scan.area / faces) ** 0.5, None
    for _ in range(8):  # (the outside of cubes has up to half more faces than the mesh has room for)
        made = _cubes(scan, edge)
        if made is None:
            edge *= 0.7
            continue
        if 0.75 * faces <= len(made.faces) <= 1.3 * faces:
            break
        edge *= (len(made.faces) / faces) ** 0.5
    if made is None:
        raise fc.FormError(tr("The mesh has no inside: it is open or very thin. Close it first (MESH > Repair), or start "
                           "with Box or Ball."))  # fmt: skip
    return made


def _cubes(scan, edge):
    counts = np.maximum(np.ceil((scan.high - scan.low) / edge).astype(int), 1) + 2
    if counts.prod() > 4_000_000:
        return None
    first = (scan.low + scan.high) / 2 - counts * edge / 2
    middles = [first[k] + (np.arange(counts[k]) + 0.5) * edge for k in range(3)]
    votes = np.zeros(counts, dtype=int)
    for axis in range(3):  # (three ways: a small hole in the scan misleads one of them only)
        u, v = [k for k in range(3) if k != axis]
        # (a hair beside the middle: a line through the mesh's own corners counts them twice)
        lines = np.stack(np.meshgrid(middles[u] + 1.37e-4 * edge, middles[v] + 2.11e-4 * edge, indexing="ij"), -1).reshape(-1, 2)
        found = scan.inside(lines, middles[axis], axis).reshape(counts[u], counts[v], counts[axis])
        votes += np.moveaxis(found, 2, axis)
    full = _joined_well(votes >= 2)
    if not full.any():
        return None
    return _outside_of(full, first, edge)


def _joined_well(full):
    """Cubes that touch only along an edge or at a corner get another one beside them: else the outside
    would cross itself there."""
    full = full.copy()
    full[[0, -1]] = full[:, [0, -1]] = full[:, :, [0, -1]] = False
    for _ in range(200):
        more = np.zeros_like(full)
        for axis in range(3):
            f, m = np.moveaxis(full, axis, 2), np.moveaxis(more, axis, 2)
            a, b, c, d = f[:-1, :-1], f[1:, :-1], f[:-1, 1:], f[1:, 1:]
            m[1:, :-1] |= a & d & ~b & ~c
            m[:-1, :-1] |= b & c & ~a & ~d
        if not more.any():
            n = [k - 1 for k in full.shape]
            eight = [full[i:n[0] + i, j:n[1] + j, k:n[2] + k] for i in (0, 1) for j in (0, 1) for k in (0, 1)]
            many = sum(e.astype(int) for e in eight)
            for one in range(4):  # (the cube 0, j, k and the one across the corner from it)
                j, k = one >> 1, one & 1
                for x, y, z in np.argwhere((many == 2) & eight[one] & eight[7 - one]):
                    more[x + 1, y + j, z + k] = more[x + 1, y + 1 - j, z + k] = True
                for x, y, z in np.argwhere((many == 6) & ~eight[one] & ~eight[7 - one]):
                    more[x, y + j, z + k] = True
            if not more.any():
                return full
        more[[0, -1]] = more[:, [0, -1]] = more[:, :, [0, -1]] = False
        if not (more & ~full).any():
            return full
        full |= more
    return full


def _outside_of(full, first, edge):
    faces, wide = [], np.array(full.shape) + 1
    name = lambda p: p[:, 0] * wide[1] * wide[2] + p[:, 1] * wide[2] + p[:, 2]  # noqa: E731
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        f = np.moveaxis(full, axis, 0)
        for side, spots in ((1, np.argwhere(f[:-1] & ~f[1:])), (-1, np.argwhere(~f[:-1] & f[1:]))):
            at = np.zeros_like(spots)
            others = [k for k in range(3) if k != axis]
            at[:, axis], at[:, others[0]], at[:, others[1]] = spots[:, 0] + 1, spots[:, 1], spots[:, 2]
            ring = []
            for du, dv in ((0, 0), (1, 0), (1, 1), (0, 1))[::side]:
                corner = at.copy()
                corner[:, u] += du
                corner[:, v] += dv
                ring.append(name(corner))
            faces.append(np.stack(ring, 1))
    faces = np.concatenate(faces)
    used, faces = np.unique(faces, return_inverse=True)
    faces = faces.reshape(-1, 4)
    grid = np.stack([used // (wide[1] * wide[2]), used // wide[2] % wide[1], used % wide[2]], 1)
    return fc.Cage(first + grid * edge, faces.tolist())


# -------------------------------------------------------------------- pulling
class _Net:
    """What a cage's shape needs while its points move."""

    def __init__(self, cage):
        self.cage, self.count = cage, len(cage.points)
        self.fine = fs.Refined(cage, 1)
        self.row, self.col, self.val = self.fine.sums(np.arange(len(self.fine.points)))
        pairs = np.array(list(cage.edges()), dtype=np.int64)
        self.a, self.b = np.concatenate([pairs[:, 0], pairs[:, 1]]), np.concatenate([pairs[:, 1], pairs[:, 0]])
        self.many = np.maximum(np.bincount(self.a, minlength=self.count), 1)[:, None]

    def surface(self, points):
        return _sum(self.row, self.val[:, None] * points[self.col], len(self.fine.points))

    def back(self, moves):
        return _sum(self.col, self.val[:, None] * moves[self.row], self.count)

    def uneven(self, points):
        """How far each point lies from the middle of its neighbours."""
        return points - _sum(self.a, points[self.b], self.count) / self.many

    def uneven_back(self, moves):
        return moves - _sum(self.b, moves[self.a] / self.many[self.a], self.count)

    def normals(self, places):
        q = self.fine.quads
        a, b, c, d = (places[q[:, k]] for k in range(4))
        each = np.repeat(np.cross(c - a, d - b), 4, axis=0)
        out = _sum(q.ravel(), each, len(places))
        return out / np.maximum(np.linalg.norm(out, axis=1), 1e-300)[:, None]


def _sum(row, values, many):
    return np.stack([np.bincount(row, values[:, k], many) for k in range(3)], 1)


def nearest_of(points, places, ways=None, looks=None):
    """For each place the number of the nearest of `points`; with ways (of the places) and looks (of the points)
    only one that looks to the same side, -1 where none does among the nearest eight."""
    if ways is None:
        return _nearest(points, places, 1)[:, 0]
    few = _nearest(points, places, min(8, len(points)))
    same = np.einsum("ij,ikj->ik", ways, looks[few]) > 0
    return np.where(same.any(1), few[np.arange(len(few)), same.argmax(1)], -1)


def _nearest(points, places, count):
    """The numbers of the `count` nearest of `points` for each place, nearest first."""
    try:
        from scipy.spatial import cKDTree
    except ImportError:
        cKDTree = None  # (a headset has no SciPy: each with each)
    if cKDTree is not None and np.isfinite(places).all() and np.isfinite(points).all():
        return cKDTree(points).query(places, k=range(1, count + 1))[1]
    out = np.empty((len(places), count), dtype=np.int64)
    square = (points**2).sum(1)
    for k in range(0, len(places), 1024):
        far = square[None] - 2 * places[k:k + 1024] @ points.T
        few = np.argpartition(far, min(count, len(points) - 1), axis=1)[:, :count]
        order = np.argsort(np.take_along_axis(far, few, 1), axis=1, kind="stable")
        out[k:k + 1024] = np.take_along_axis(few, order, 1)
    return out


def _spread(net, scan, points, rounds, tick):
    """Each point of the surface over the cage's points to the middle of its part of the scan."""
    n = net.count
    for turn in range(rounds):
        tick()
        fine = net.surface(points)
        spots, looks = fine[:n], net.normals(fine)[:n]
        mine = nearest_of(spots, scan.spots, scan.ways, looks)
        ok = mine >= 0
        many = np.bincount(mine[ok], minlength=n)
        middle = _sum(mine[ok], scan.spots[ok], n) / np.maximum(many, 1)[:, None]
        want = np.where(many[:, None] > 0, middle, scan.nearest(spots))
        # a little of evenness, less and less, and back onto the scan
        want -= 0.5 * (1 - turn / rounds) * net.uneven(want)
        want = scan.nearest(want)
        for _ in range(6):
            points = points + (want - net.surface(points)[:n])
    return points


def _fit(net, scan, points, rounds, tick):
    """The cage whose whole surface lies nearest to the scan: Gauss-Newton with conjugate gradients. Out of the
    surface a distance counts in full, along it a tenth."""
    size = net.fine.quads
    share = np.bincount(size.ravel(), minlength=len(net.fine.points)).astype(float)
    share = share / share.mean()
    for _ in range(rounds):
        tick()
        fine = net.surface(points)
        ways = net.normals(fine)
        goal = scan.nearest(fine)
        off = goal - fine

        def weigh(v):
            out = (v * ways).sum(1)[:, None] * ways
            return share[:, None] * (out + 0.1 * (v - out))

        def whole(x):
            return net.back(weigh(net.surface(x))) + CALM * net.uneven_back(net.uneven(x))

        right = net.back(weigh(off)) - CALM * net.uneven_back(_only_tangent(net.uneven(points), ways[: net.count]))
        x, left = np.zeros_like(points), right
        way, long = left, float((left * left).sum())
        start = long
        for _k in range(60):
            if long <= 1e-10 * start or long == 0:
                break
            across = whole(way)
            step = long / float((way * across).sum())
            x, left = x + step * way, left - step * across
            long, before = float((left * left).sum()), long
            way = left + long / before * way
        points = points + x
    return points


def _only_tangent(v, ways):
    return v - (v * ways).sum(1)[:, None] * ways


# -------------------------------------------------------------------- how far it is
class Distance:
    """Both ways: from the scan to the form and from the form to the scan. average, largest (mm), at (where the
    largest is), face_far: for each face of the cage the largest there."""

    def __init__(self, cage, scan):
        self.fine = fs.Refined(cage, 3 if len(cage.faces) <= 300 else 2)
        q = self.fine.quads
        corner = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
        source = np.concatenate([self.fine.source, self.fine.source])
        from_scan = np.concatenate([scan.spots, scan.corners])
        near = mesh_distance_core.Nearest(self.fine.points[corner])(from_scan, 4.0 * scan.size)
        one = np.linalg.norm(near - from_scan, axis=1)
        self.off = np.linalg.norm(scan.nearest(self.fine.points) - self.fine.points, axis=1)  # (of the form's places)
        self.average = float((one[: len(scan.spots)].mean() + self.off.mean()) / 2)
        far = [one.max(), self.off.max()]
        self.largest = float(max(far))
        self.at = from_scan[one.argmax()] if far[0] >= far[1] else self.fine.points[self.off.argmax()]
        self.face_far = np.zeros(len(cage.faces))
        np.maximum.at(self.face_far, np.repeat(np.asarray(self.fine.source), 4), self.off[q.ravel()])
        middle = self.fine.points[corner].mean(1)
        worst = np.argsort(-one)[: max(200, len(one) // 20)]
        np.maximum.at(self.face_far, source[nearest_of(middle, near[worst])], one[worst])

    def words(self, tolerance=None):
        text = tr("The form lies {average} mm from the mesh on average, {largest} mm at most, near ({place}).",
            average=_mm(self.average), largest=_mm(self.largest), place=", ".join("%.4g" % (round(float(x), 2) + 0.0) for x in self.at))  # fmt: skip
        return text


def _mm(value):
    return "%.2g" % value if value < 1 else "%.3g" % value


# -------------------------------------------------------------------- the whole
def wrap(points, triangles, start=FACES, faces=200, tolerance=None, tick=None, scan=None):
    """(Cage, Distance): a closed form round the mesh. tolerance: made finer until the largest distance is within
    it (mm), or it has MOST faces. tick(0..1): called now and then; what it raises ends the work."""
    tick = tick or (lambda _share: None)
    scan = scan or Scan(points, triangles)
    tick(0.02)
    cage = {FACES: faces_over, BOX: box_round, BALL: ball_round}[start](scan, int(faces))
    tick(0.1)
    cage, turns = _pulled(cage, scan, SPREAD, lambda: tick(0.1)), AGAIN if tolerance else 0
    far = Distance(cage, scan)
    for turn in range(turns):
        tick(0.2 + 0.8 * turn / turns)
        if far.largest <= tolerance or len(cage.faces) >= MOST:
            break
        finer = _finer(cage, far, tolerance)
        if finer is None:
            break
        finer = _pulled(finer, scan, 0, lambda t=turn: tick(0.2 + 0.8 * (t + 0.5) / turns))
        now = Distance(finer, scan)
        if now.largest > 0.98 * far.largest and now.average > 0.98 * far.average:
            break  # (finer faces no longer help: the scan's own noise, or an edge)
        if form_check.note(finer):
            break  # (over a sharp edge fine faces fold: the form from before is sound)
        cage, far = finer, now
    tick(1.0)
    return cage, far


def _pulled(cage, scan, spread, tick):
    net = _Net(cage)
    points = cage.points
    if spread:
        points = _spread(net, scan, points, spread, tick)
    points = _fit(net, scan, points, FITS, tick)
    if not np.isfinite(points).all():
        raise fc.FormError(tr("The form could not be pulled onto this mesh. Take another number of faces."))
    return cage.copy(points)


def _finer(cage, far, tolerance):
    """The faces that lie too far off in four; all faces where that is many. (Simple: the shape is fitted anew at
    once, and Exact takes ten times as long.)"""
    from . import form_modify  # noqa: F401  (its tools are in the registry then)

    wrong = [int(f) for f in np.argsort(-far.face_far) if far.face_far[f] > tolerance]
    many = len(cage.faces)
    if not wrong:
        return None
    if len(wrong) > max(FEW, LITTLE * many) and not cage.tees and 4 * many <= MOST:
        out = fs.refine(cage)[0]
        return out.copy()
    wrong = wrong[: min(FEW * 2, (MOST - many) // 3)]
    if not wrong:
        return None
    try:
        out = ft.TOOLS["Subdivide"](cage, {"faces": sorted(wrong)}, {"mode": "Simple", "length": 2, "width": 2})[0]
        return None if out.problems() else out
    except fc.FormError:
        return None


# -------------------------------------------------------------------- the dialog's and the connector's
def _run(cage, picks, values, context):
    one = picks["models"][0]
    if not hasattr(one.shape, "Topology"):
        raise fc.FormError(
            tr("{body} is no mesh. Convert takes a solid's faces.", body=one.label) if one.label else
            tr("That body is no mesh. Convert takes a solid's faces."))
    kept = context.kept.setdefault("wrap", {})
    key = (one.name, one.shape.CountFacets, tuple(np.round(one.shape.BoundBox.Center, 6)), values["start"], values["faces"],
           values["fit"] and values["tolerance"])  # fmt: skip
    if kept.get("key") != key:
        if kept.get("mesh") != key[:3]:
            points, triangles = one.shape.Topology
            kept.update(mesh=key[:3], scan=Scan([tuple(p) for p in points], triangles))

        def work(tick):
            return wrap(None, None, values["start"], values["faces"], values["tolerance"] if values["fit"] else None,
                        tick, kept["scan"])  # fmt: skip

        bar = getattr(context, "tick", None)
        made = bar.run(work) if hasattr(bar, "run") else work(bar)
        kept.update(key=key, made=made)
    new, far = kept["made"]
    note = far.words()
    if values["start"] != FACES and far.largest > 0.05 * kept["scan"].size:
        note += " " + tr("A hole through the mesh? Start with Faces over the Mesh, which follows it.")
    elif values["fit"] and far.largest > 1.05 * values["tolerance"]:
        note += " " + (
            tr("Closer than that it does not come here: it has as many faces as a form should.")
            if len(new.faces) > 0.8 * MOST
            else tr("Closer than that it does not come here, as over sharp edges or noise.")
        )
    first, scan = len(cage.faces), kept["scan"]
    mine = list(range(first, first + len(new.faces)))

    def paint(places):
        """How far each place is, for the colours of the preview."""
        from . import form_analysis

        far_off = np.linalg.norm(scan.nearest(places) - places, axis=1)
        return form_analysis.colours(form_analysis.DISTANCE, far_off, values["tolerance"])

    return ft.join(cage, new), {"faces": mine, "paint": (paint, mine), "covers": [one.name], "note": trn("{n} face.", "{n} faces.", len(new.faces)) + " " + note}


def _begin(cage, picks, context):
    """A tolerance that suits the mesh's size: a three-hundredth of it, in round numbers."""
    box = getattr(picks["models"][0].shape, "BoundBox", None)
    if box is None:
        return {}
    size = max(box.XLength, box.YLength, box.ZLength) / 300.0
    return {"tolerance": max(0.001, float("%.1g" % size))}


ft.TOOLS["WrapMesh"] = Tool(tr("Wrap Mesh"), [Need("models", tr("Mesh"), "mesh", most=1, prompt=tr("Select a mesh body"))], [
    choice("start", tr("Start With"), STARTS, tip=tr("Faces over the Mesh follows holes through it; Box and Ball close them")),
    count("faces", tr("Faces"), 200, 6, 2000, tip=tr("About how many; few make a calm form")),
    check("fit", tr("Refine Where Far"), tip=tr("More faces where the form lies further from the mesh than the tolerance")),
    number("tolerance", tr("Tolerance"), 0.5, low=0.001, shown=lambda v: v["fit"]),
], _run, begin=_begin, needs_cage=False, symmetric=False, slow=tr("Laying a form around the mesh..."))  # fmt: skip
