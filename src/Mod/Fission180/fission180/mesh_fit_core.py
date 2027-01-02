# SPDX-License-Identifier: LGPL-2.1-or-later
"""Convert Mesh, Prismatic: the round areas of a mesh fitted with true surfaces (patch
0.1.0-beta.4.5.1, known issue "Convert Mesh (Prismatic) merges flat faces only"). No FreeCAD
(numpy only), unit tested; insert.solid_from_mesh turns the answer into a solid.

Fusion's Prismatic conversion gives a hole one cylindrical face, a countersink one cone, a dome
one sphere. Before this the triangles of a round area stayed many thin flat faces. Here:

  1. atoms: the triangles that lie exactly in one plane, joined (mesh_convert_core's planar
     regions; on a scanned, noisy mesh mostly single triangles);
  2. the noise of the mesh is measured (how far each point is from the smooth surface its
     neighbours describe), and the fitting tolerance follows it: tight on a CAD export (its
     points lie on the true surfaces), looser on a scan, always relative to the mesh size;
  3. regions grow from seed atoms, biggest first: around the seed a patch of neighbours
     (across soft edges only) is fitted with a plane, a cylinder, a cone, a sphere and a torus
     (least squares, then a geometric refinement); the model that explains the most of the
     patch wins, the simplest one on a near tie; the region then takes every neighbouring atom
     whose points lie on the model within the tolerance and whose triangles face its way,
     refitting as it grows;
  4. neighbouring regions that one model explains together are merged (a hole split in two
     halves becomes one); loose triangles inside a region join it;
  5. the models are tidied: an axis within a small angle of a plane's normal or of another axis
     is made exactly parallel, axes that nearly coincide are made one, a cylinder that nearly
     touches a flat face (a fillet) is made to touch it exactly;
  6. the outlines: each region's loops are cut into chains, one per neighbour; between two
     fitted surfaces a chain becomes their exact intersection (a line, a circle, or a curve
     through points worked out on both surfaces), its ends the points where the surfaces meet.

What cannot be fitted well stays as before: flat faces (a region of one exact plane) or single
triangles. The result's validity, closedness and volume are checked by the builder, which falls
back to the flat-faces conversion when anything is wrong."""

import math
import time

import numpy as np

from . import mesh_convert_core as convert

SOFT = 40.0  # degrees: two atoms meeting at less than this may belong to one round surface
NORMAL_LIMIT = 50.0  # degrees: a triangle facing further than this from its surface is not on it
SIMPLER = 0.9  # a model must explain this share of what a more general one explains to win
MIN_CURVED_POINTS = 8  # a round region has at least this many points
PATCH_POINTS = 120  # points the seed patch gathers (at most, a little more)
PATCH_DEPTH = 12
FIT_SAMPLE = 2500  # points a refit uses at most
KINDS = ("plane", "cylinder", "cone", "sphere", "torus")
MERGE_SAMPLE = 600  # points a merge's trial fit uses
MERGE_ITERATIONS = 60  # its refinement steps (the full fit follows only when it holds)
ISLAND_SHARE = 0.05  # of a region's area: unfitted islands inside it up to this size join it
FOLD_SHARE = 0.01  # of a typical triangle's area: a triangle moved to less is squeezed flat
CREASE = 15.0  # degrees: neighbours meeting this sharply are on two surfaces (see _start)
LM_GAIN = 1e-9  # a refinement stops when a step lowers the squared distances by less than this
LM_TRIES = 8  # damped steps tried per refinement step before it stops
SEED_ITERATIONS = 12  # Organic: refinement steps of a seed's first fit (refitted as it grows)
QUICK = 50.0  # a merge's quick fit further off than this many tolerances is not refined
SNAP_ANGLE = 0.5  # degrees: directions this close are made one
SMALL_SHARE = 0.05  # of the mesh's area: a round region this small may be free-form (below)
EXACT_FIT = 0.1  # Organic: the same, for the surfaces it keeps
TRUE_FIT = 0.4  # a round region's points off its surface (rms) at most this share of the tolerance


class Cancelled(Exception):
    """The person stopped the fitting (the progress window's Cancel)."""


# -- the models ------------------------------------------------------------------------------
def _unit(v):
    v = np.asarray(v, dtype=float)
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def _basis(a):
    """Two unit vectors perpendicular to a and to each other."""
    a = _unit(a)
    helper = np.array([1.0, 0.0, 0.0]) if abs(a[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    e1 = _unit(np.cross(a, helper))
    return e1, np.cross(a, e1)


class Model:
    """A fitted surface. distance(X): signed distance of points (positive on the side the
    surface's own normal points to); normal(X): that normal at the points' feet."""

    kind = ""
    rank = 0

    def distance(self, X):
        raise NotImplementedError

    def normal(self, X):
        raise NotImplementedError

    def project(self, X):
        X = np.atleast_2d(X)
        return X - self.distance(X)[:, None] * self.normal(X)

    def describe(self):
        return dict(kind=self.kind, **{k: _plain(v) for k, v in self.__dict__.items()})


def _plain(v):
    if isinstance(v, np.ndarray):
        return [float(x) for x in v]
    return float(v)


class Plane(Model):
    kind, rank = "plane", 0

    def __init__(self, point, normal):
        self.point = np.asarray(point, float)
        self.normal_ = _unit(normal)

    def distance(self, X):
        return (np.atleast_2d(X) - self.point) @ self.normal_

    def normal(self, X):
        return np.broadcast_to(self.normal_, np.atleast_2d(X).shape)

    def describe(self):
        return {"kind": "plane", "point": _plain(self.point), "normal": _plain(self.normal_)}


class Cylinder(Model):
    kind, rank = "cylinder", 1

    def __init__(self, center, axis, radius):
        self.center = np.asarray(center, float)
        self.axis = _unit(axis)
        self.radius = float(radius)

    def _radial(self, X):
        v = np.atleast_2d(X) - self.center
        h = v @ self.axis
        radial = v - h[:, None] * self.axis
        return radial, np.linalg.norm(radial, axis=1)

    def distance(self, X):
        _radial, rho = self._radial(X)
        return rho - self.radius

    def normal(self, X):
        radial, rho = self._radial(X)
        return radial / np.maximum(rho, 1e-300)[:, None]


class Cone(Model):
    """apex, axis (from the apex into the cone), half angle (radians)."""

    kind, rank = "cone", 2

    def __init__(self, apex, axis, angle):
        self.apex = np.asarray(apex, float)
        self.axis = _unit(axis)
        self.angle = float(angle)

    def _parts(self, X):
        v = np.atleast_2d(X) - self.apex
        h = v @ self.axis
        radial = v - h[:, None] * self.axis
        rho = np.linalg.norm(radial, axis=1)
        return h, radial, rho

    def distance(self, X):
        h, _radial, rho = self._parts(X)
        c, s = math.cos(self.angle), math.sin(self.angle)
        d = rho * c - h * s
        # (beyond the apex the nearest point is the apex itself)
        behind = h * c + rho * s < 0
        if np.any(behind):
            d = np.where(behind, np.sqrt(h * h + rho * rho), d)
        return d

    def normal(self, X):
        _h, radial, rho = self._parts(X)
        u = radial / np.maximum(rho, 1e-300)[:, None]
        return math.cos(self.angle) * u - math.sin(self.angle) * self.axis

    def radius_at(self, h):
        return h * math.tan(self.angle)


class Sphere(Model):
    kind, rank = "sphere", 2

    def __init__(self, center, radius):
        self.center = np.asarray(center, float)
        self.radius = float(radius)

    def distance(self, X):
        return np.linalg.norm(np.atleast_2d(X) - self.center, axis=1) - self.radius

    def normal(self, X):
        v = np.atleast_2d(X) - self.center
        return v / np.maximum(np.linalg.norm(v, axis=1), 1e-300)[:, None]


class Torus(Model):
    """center, axis, major radius (centre to tube centre), minor radius (the tube's)."""

    kind, rank = "torus", 3

    def __init__(self, center, axis, major, minor):
        self.center = np.asarray(center, float)
        self.axis = _unit(axis)
        self.major = float(major)
        self.minor = float(minor)

    def _w(self, X):
        v = np.atleast_2d(X) - self.center
        h = v @ self.axis
        radial = v - h[:, None] * self.axis
        rho = np.linalg.norm(radial, axis=1)
        u = radial / np.maximum(rho, 1e-300)[:, None]
        return v - self.major * u

    def distance(self, X):
        return np.linalg.norm(self._w(X), axis=1) - self.minor

    def normal(self, X):
        w = self._w(X)
        return w / np.maximum(np.linalg.norm(w, axis=1), 1e-300)[:, None]


def axis_of(model):
    """(point, direction) of a surface of revolution's axis, or None (a plane)."""
    if isinstance(model, Cylinder):
        return model.center, model.axis
    if isinstance(model, Cone):
        return model.apex, model.axis
    if isinstance(model, Torus):
        return model.center, model.axis
    return None


# -- fitting ---------------------------------------------------------------------------------
def _lm(residual, x0, iterations=60, batch=None):
    """Levenberg-Marquardt on a few parameters (numeric Jacobian). Returns the parameters.
    batch: the residuals of several parameter sets at once ((k, p) -> (k, m)): the Jacobian's
    columns then come from one array evaluation instead of one call each (the fits on a few
    dozen points spent most of their time in those calls)."""
    x = np.asarray(x0, float).copy()
    if batch is not None:

        def residual(v, _batch=batch):
            return _batch(np.asarray(v, float)[None, :])[0]

    try:
        r = residual(x)
    except Exception:
        return x
    if not np.all(np.isfinite(r)):
        return x
    cost = float(r @ r)
    lam = 1e-3
    for _ in range(iterations):
        steps = 1e-7 * np.maximum(1.0, np.abs(x))
        if batch is not None:
            shifted = x[None, :] + np.diag(steps)
            J = ((batch(shifted) - r[None, :]) / steps[:, None]).T
        else:
            J = np.empty((r.size, x.size))
            for k in range(x.size):
                xs = x.copy()
                xs[k] += steps[k]
                J[:, k] = (residual(xs) - r) / steps[k]
        g = J.T @ r
        H = J.T @ J
        diag = np.diag(H).copy() + 1e-12
        improved = False
        tries = 0
        while lam < 1e12 and tries < LM_TRIES:
            tries += 1
            try:
                dx = np.linalg.solve(H + lam * np.diag(diag), -g)
            except np.linalg.LinAlgError:
                lam *= 10
                continue
            r2 = residual(x + dx)
            c2 = float(r2 @ r2)
            if np.all(np.isfinite(r2)) and c2 < cost:
                x = x + dx
                # (on until a step gains less than LM_GAIN of the cost: far below anything the
                # tolerance can see, and most of the fitting time was spent on such steps)
                improved = cost - c2 > LM_GAIN * max(cost, 1e-30) and np.linalg.norm(dx) > 1e-13 * (
                    1.0 + np.linalg.norm(x)
                )
                r, cost = r2, c2
                lam = max(lam * 0.3, 1e-12)
                break
            lam *= 10
        if not improved:
            break
    return x


def _axis_rows(Pa):
    return Pa / np.linalg.norm(Pa, axis=1)[:, None]


def _batch_cylinder(X):
    def res(Ps):
        a = _axis_rows(Ps[:, 3:6])
        V = X[None, :, :] - Ps[:, None, 0:3]
        h = np.einsum("kmi,ki->km", V, a)
        return np.linalg.norm(V - h[:, :, None] * a[:, None, :], axis=2) - Ps[:, 6:7]

    return res


def _batch_circle(U):
    def res(Ps):
        return np.hypot(U[None, :, 0] - Ps[:, 0:1], U[None, :, 1] - Ps[:, 1:2]) - Ps[:, 2:3]

    return res


def _batch_sphere(X):
    def res(Ps):
        return np.linalg.norm(X[None, :, :] - Ps[:, None, 0:3], axis=2) - Ps[:, 3:4]

    return res


def _batch_cone(X):
    def res(Ps):
        a = _axis_rows(Ps[:, 3:6])
        V = X[None, :, :] - Ps[:, None, 0:3]
        h = np.einsum("kmi,ki->km", V, a)
        rho = np.linalg.norm(V - h[:, :, None] * a[:, None, :], axis=2)
        c, s_ = np.cos(Ps[:, 6:7]), np.sin(Ps[:, 6:7])
        d = rho * c - h * s_
        behind = h * c + rho * s_ < 0
        return np.where(behind, np.sqrt(h * h + rho * rho), d)

    return res


def _batch_torus(X):
    def res(Ps):
        a = _axis_rows(Ps[:, 3:6])
        V = X[None, :, :] - Ps[:, None, 0:3]
        h = np.einsum("kmi,ki->km", V, a)
        radial = V - h[:, :, None] * a[:, None, :]
        rho = np.linalg.norm(radial, axis=2)
        u = radial / np.maximum(rho, 1e-300)[:, :, None]
        W = V - Ps[:, None, 6:7] * u
        return np.linalg.norm(W, axis=2) - Ps[:, 7:8]

    return res


def _sample(X, N=None, limit=FIT_SAMPLE):
    if len(X) <= limit:
        return X, N
    step = int(math.ceil(len(X) / float(limit)))
    return X[::step], (N[::step] if N is not None else None)


def fit_plane(X, N):
    c = X.mean(axis=0)
    _w, v = np.linalg.eigh(np.cov((X - c).T) if len(X) > 1 else np.eye(3))
    n = v[:, 0]
    if N is not None and len(N) and (N.sum(axis=0) @ n) < 0:
        n = -n
    return Plane(c, n)


def _circle_2d(U):
    """Kasa's algebraic circle fit of 2D points: (centre, radius) or None."""
    A = np.column_stack([2 * U[:, 0], 2 * U[:, 1], np.ones(len(U))])
    b = (U * U).sum(axis=1)
    try:
        sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    except np.linalg.LinAlgError:
        return None
    r2 = sol[2] + sol[0] ** 2 + sol[1] ** 2
    if not np.isfinite(r2) or r2 <= 0:
        return None
    return sol[:2], math.sqrt(r2)


def fit_cylinder(X, N, axis=None, iterations=40):
    if axis is None:
        if N is None or len(N) < 2:
            return None
        _w, v = np.linalg.eigh(N.T @ N)
        a0 = v[:, 0]
    else:
        a0 = _unit(axis)
    e1, e2 = _basis(a0)
    U = np.column_stack([X @ e1, X @ e2])
    circle = _circle_2d(U)
    if circle is None:
        return None
    (cx, cy), r = circle
    c0 = cx * e1 + cy * e2
    if axis is not None:

        p = _lm(None, [cx, cy, r], iterations, _batch_circle(U))
        return Cylinder(p[0] * e1 + p[1] * e2, a0, abs(p[2]))

    p = _lm(None, np.concatenate([c0, a0, [r]]), iterations, _batch_cylinder(X))
    return Cylinder(p[0:3], p[3:6], abs(p[6]))


def _revolution_axis(N, C):
    """The axis line every normal line meets (a surface of revolution's): Pluecker
    coordinates, least squares. (point on it, unit direction) or None."""
    M = np.cross(C, N)
    try:
        pinv = np.linalg.pinv(N)
    except np.linalg.LinAlgError:
        return None
    B = M - N @ (pinv @ M)
    _w, v = np.linalg.eigh(B.T @ B)
    a = _unit(v[:, 0])
    abar = -(pinv @ (M @ a))
    return np.cross(a, abar), a


def fit_cone(X, N, C, iterations=40):
    """C: the points the normals N stand on (facet centres: on the facets' planes). The axis
    from the normal lines, the profile (distance from the axis against height) a line."""
    if N is None or len(N) < 3:
        return None
    found = _revolution_axis(N, C)
    if found is None:
        return None
    q, a = found
    h = (X - q) @ a
    rho = np.linalg.norm((X - q) - h[:, None] * a, axis=1)
    A = np.column_stack([h, np.ones(len(h))])
    try:
        (k, b), *_ = np.linalg.lstsq(A, rho, rcond=None)
    except np.linalg.LinAlgError:
        return None
    if abs(k) < 1e-6:
        return None  # a cylinder
    if k < 0:  # the cone opens the other way along the axis
        a, h, k = -a, -h, -k
        b = b
    apex = q + (-b / k) * a
    angle = math.atan(k)

    p = _lm(None, np.concatenate([apex, a, [angle]]), iterations, _batch_cone(X))
    angle = float(p[6])
    if not (math.radians(0.5) < angle < math.radians(89.5)):
        return None
    return Cone(p[0:3], p[3:6], angle)


def fit_sphere(X, N=None, iterations=40):
    A = np.column_stack([2 * X, np.ones(len(X))])
    b = (X * X).sum(axis=1)
    try:
        sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    except np.linalg.LinAlgError:
        return None
    r2 = sol[3] + sol[:3] @ sol[:3]
    if not np.isfinite(r2) or r2 <= 0:
        return None

    p = _lm(None, np.concatenate([sol[:3], [math.sqrt(r2)]]), iterations, _batch_sphere(X))
    return Sphere(p[0:3], abs(p[3]))


def fit_torus(X, N, C, iterations=40):
    """The axis from the normal lines (on a surface of revolution every normal line meets the
    axis: Pluecker coordinates, least squares), the tube's circle fitted in the (distance
    from the axis, height) plane, then all refined together."""
    if N is None or len(X) < 12 or len(N) < 12:
        return None
    found = _revolution_axis(N, C)
    if found is None:
        return None
    q, a = found
    h = (X - q) @ a
    rho = np.linalg.norm((X - q) - h[:, None] * a, axis=1)
    circle = _circle_2d(np.column_stack([rho, h]))
    if circle is None:
        return None
    (R, h0), r = circle
    center = q + h0 * a

    p = _lm(None, np.concatenate([center, a, [R, r]]), iterations, _batch_torus(X))
    if p[6] <= 0 or p[7] <= 0:
        return None
    return Torus(p[0:3], p[3:6], p[6], p[7])


def fit(kind, X, N, C=None, iterations=40):
    """kind's model of points X; N: triangle normals, C: their centres."""
    X, _none = _sample(X)
    if N is not None:
        N, C = _sample(N, C)
    try:
        if kind == "plane":
            return fit_plane(X, N)
        if kind == "cylinder":
            return fit_cylinder(X, N, iterations=iterations)
        if kind == "cone":
            return fit_cone(X, N, C, iterations)
        if kind == "sphere":
            return fit_sphere(X, N, iterations=iterations)
        if kind == "torus":
            return fit_torus(X, N, C, iterations)
    except (np.linalg.LinAlgError, ValueError, FloatingPointError):
        return None
    return None


# -- the mesh as arrays ----------------------------------------------------------------------
class Mesh:
    """Points, facets, their normals, areas, centroids, the edges' facets and the atoms."""

    def __init__(self, points, facets, atoms=None, tolerance=1e-4):
        self.P = np.asarray(points, float).reshape(-1, 3)
        self.F = np.asarray(facets, int).reshape(-1, 3)
        a, b, c = self.P[self.F[:, 0]], self.P[self.F[:, 1]], self.P[self.F[:, 2]]
        cross = np.cross(b - a, c - a)
        size = np.linalg.norm(cross, axis=1)
        self.area = size / 2.0
        self.normal = cross / np.maximum(size, 1e-300)[:, None]
        self.centroid = (a + b + c) / 3.0
        self.diag = float(np.linalg.norm(self.P.max(axis=0) - self.P.min(axis=0))) if len(
            self.P
        ) else 0.0
        self._edge_facets = None
        self.free_form = 0.0  # (segment: the share of the area free_form_atoms finds)
        self.atom = (
            atoms
            if atoms is not None
            else convert.planar_regions(self.P.tolist(), self.F.tolist(), tolerance)
        )
        self.atom = np.unique(np.asarray(self.atom, int), return_inverse=True)[1].reshape(-1)
        count = int(self.atom.max()) + 1 if len(self.atom) else 0
        order = np.argsort(self.atom, kind="stable")
        self.atoms = _parts(order, self.atom[order], count)
        # (each atom's points once, in order; asked atom by atom: 20 s for a million)
        both = np.unique(np.repeat(self.atom, 3) * max(len(self.P), 1) + self.F.reshape(-1))
        self.atom_points = _parts(both % max(len(self.P), 1), both // max(len(self.P), 1), count)
        self.atom_area = np.bincount(self.atom, self.area, count)
        for k in np.flatnonzero(np.bincount(self.atom, minlength=count) > 7).tolist():
            self.atom_area[k] = self.area[self.atoms[k]].sum()
        # atom neighbours: {atom: {neighbour: smallest angle (degrees) across their edges}}
        self.neighbours = [dict() for _ in self.atoms]
        f, g, _u, _v = convert.core.facet_pairs(self.F, len(self.P))
        self.facet_neighbours = [[] for _ in range(len(self.F))]
        for x, y in zip(f.tolist(), g.tolist()):
            self.facet_neighbours[x].append(y)
            self.facet_neighbours[y].append(x)
        apart = self.atom[f] != self.atom[g]
        f, g = f[apart], g[apart]
        cosine = np.clip((self.normal[f] * self.normal[g]).sum(axis=1), -1.0, 1.0)
        angles = [math.degrees(math.acos(c)) for c in cosine.tolist()]
        for ra, rb, angle in zip(self.atom[f].tolist(), self.atom[g].tolist(), angles):
            for x, y in ((ra, rb), (rb, ra)):
                old = self.neighbours[x].get(y)
                if old is None or angle < old:
                    self.neighbours[x][y] = angle

    @property
    def edge_facets(self):
        if self._edge_facets is None:
            self._edge_facets = convert.core.edge_facets([tuple(f) for f in self.F.tolist()])
        return self._edge_facets


def _parts(values, owner, count):
    """[values of owner 0, of owner 1, ...] (`owner` in order)."""
    ends = np.cumsum(np.bincount(owner, minlength=count))
    return np.split(values, ends[:-1]) if count else []


def noise(mesh):
    """How rough the mesh is (mm): for each point, the height of the point over its
    neighbours' average along its normal, less the same for its neighbours (a smooth curved
    surface gives the same height everywhere, noise does not); the median, scaled to a
    standard deviation."""
    P, F = mesh.P, mesh.F
    n = len(P)
    if n < 4 or len(F) < 4:
        return 0.0
    acc = np.zeros((n, 3))
    count = np.zeros(n)
    vn = np.zeros((n, 3))
    edges = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    np.add.at(acc, edges[:, 0], P[edges[:, 1]])
    np.add.at(count, edges[:, 0], 1)
    weighted = mesh.normal * mesh.area[:, None]
    for k in range(3):
        np.add.at(vn, F[:, k], weighted)
    vn = vn / np.maximum(np.linalg.norm(vn, axis=1), 1e-300)[:, None]
    lap = acc / np.maximum(count, 1)[:, None] - P
    h = (lap * vn).sum(axis=1)
    acc_h = np.zeros(n)
    np.add.at(acc_h, edges[:, 0], h[edges[:, 1]])
    mean_h = acc_h / np.maximum(count, 1)
    # only smooth points: every triangle round them within 25 degrees of their normal (a CAD
    # export's points lie mostly on sharp edges, where the height says nothing about noise)
    lowest = np.ones(n)
    for k in range(3):
        np.minimum.at(lowest, F[:, k], (mesh.normal * vn[F[:, k]]).sum(axis=1))
    smooth = (count > 0) & (lowest > math.cos(math.radians(25.0)))
    rough = np.abs(h - mean_h)[smooth]
    if not len(rough):
        return 0.0
    return float(np.median(rough)) * 1.4826 / 1.2


def fit_tolerance(mesh, tolerance=None):
    """The distance (mm) a point may lie from its fitted surface: from the noise, at least a
    small share of the mesh size (an STL's single precision), at most 0.5 % of it."""
    floor = max(float(tolerance or 0.0), 5e-5 * mesh.diag, 1e-6)
    cap = max(5e-3 * mesh.diag, floor)
    return float(min(max(4.0 * noise(mesh), floor), cap))


# -- growing regions -------------------------------------------------------------------------
class Grower:
    def __init__(self, mesh, tol, progress=None):
        self.m = mesh
        self.tol = tol
        self.cos_limit = math.cos(math.radians(NORMAL_LIMIT))
        # how much the noise tilts a triangle: the tolerance over a typical edge
        F = mesh.F
        edge = np.linalg.norm(mesh.P[F[:, 0]] - mesh.P[F[:, 1]], axis=1) if len(F) else [1.0]
        typical = max(float(np.median(edge)), 1e-9)
        self.noise_angle = min(math.degrees(math.atan(1.5 * tol / typical)), NORMAL_LIMIT)
        # per triangle: the noise tilts a thin one (a sliver) more
        if len(F):
            P = mesh.P
            longest = np.maximum.reduce(
                [np.linalg.norm(P[F[:, i]] - P[F[:, (i + 1) % 3]], axis=1) for i in range(3)]
            )
            height = 2.0 * mesh.area / np.maximum(longest, 1e-300)
            self.facet_noise = np.minimum(
                np.degrees(np.arctan(1.5 * tol / np.maximum(height, 1e-300))), NORMAL_LIMIT
            )
        else:
            self.facet_noise = np.zeros(0)
        self.owner = np.full(len(mesh.atoms), -1, int)
        self.regions = []  # [{"atoms": set, "model": Model or None, "sense": +-1}]
        self.progress = progress
        self._ticked = 0.0
        self.organic = False

    def _tick(self, done):
        now = time.monotonic()  # (by time: one try of a merge can take as long as 50 others)
        if self.progress is not None and now - self._ticked > 0.1:
            self._ticked = now
            if self.progress(done) is False:
                raise Cancelled("Convert Mesh was cancelled")  # no-tr

    # points and normals of atoms
    def _data(self, atoms):
        m = self.m
        pts = np.unique(np.concatenate([m.atom_points[a] for a in atoms]))
        facets = np.concatenate([m.atoms[a] for a in atoms])
        return m.P[pts], m.normal[facets], m.centroid[facets], facets

    def _sense(self, model, facets):
        d = (self.m.normal[facets] * model.normal(self.m.centroid[facets])).sum(axis=1)
        s = float((d * self.m.area[facets]).sum())
        return 1.0 if s >= 0 else -1.0

    def _ok_atoms(self, model, sense, atoms, slack=1.0, loose=False):
        """Which of `atoms` lie on the model (points within the tolerance, triangles facing
        its way): a boolean array."""
        if not len(atoms):
            return np.zeros(0, bool)
        m = self.m
        pts = [m.atom_points[a] for a in atoms]
        fcs = [m.atoms[a] for a in atoms]
        allp = np.concatenate(pts)
        allf = np.concatenate(fcs)
        d = np.abs(model.distance(m.P[allp]))
        cosang = (m.normal[allf] * model.normal(m.centroid[allf])).sum(axis=1) * sense
        pstart = np.cumsum([0] + [len(p) for p in pts[:-1]])
        fstart = np.cumsum([0] + [len(f) for f in fcs[:-1]])
        # a triangle's normal may differ from its surface's (at its centre) by about half the
        # turn of the surface's normal across it, plus what the noise tilts it
        tri = m.F[allf]
        n0, n1, n2 = (model.normal(m.P[tri[:, k]]) for k in range(3))
        turn = np.minimum.reduce(
            [(n0 * n1).sum(axis=1), (n1 * n2).sum(axis=1), (n0 * n2).sum(axis=1)]
        )
        turn = np.degrees(np.arccos(np.clip(turn, -1.0, 1.0)))
        allowed = np.minimum(0.6 * turn + self.facet_noise[allf] * slack + 1.0, NORMAL_LIMIT)
        if loose:  # (a sliver's normal says little on a noisy mesh: not facing away is enough)
            allowed = np.full_like(allowed, 89.0)
            # (the flat top of a knob touches the round at its rim with every corner it has:
            # its corners alone would call it part of the round, so the middles of its edges
            # must lie as near the surface as its turn between their ends explains)
            for i, j, one, two in ((0, 1, n0, n1), (1, 2, n1, n2), (2, 0, n2, n0)):
                p, q = m.P[tri[:, i]], m.P[tri[:, j]]
                bend = np.linalg.norm(np.cross(one, two), axis=1)
                bend = np.where((one * two).sum(axis=1) > 0, bend, 1.0)
                reach = 2.0 * self.tol * slack + 0.5 * bend * np.linalg.norm(q - p, axis=1)
                off = np.abs(model.distance((p + q) / 2.0)) > reach
                cosang = np.where(off, -1.0, cosang)
        bad = cosang < np.cos(np.radians(allowed))
        dmax = np.maximum.reduceat(d, pstart)
        worst = np.maximum.reduceat(bad.astype(np.int8), fstart)
        return (dmax <= self.tol * slack) & (worst == 0)

    def _patch(self, seed):
        """The seed and its neighbours across soft edges, breadth first: a list of layers."""
        m = self.m
        seen = {seed}
        layers = [[seed]]
        points = len(m.atom_points[seed])
        for _depth in range(PATCH_DEPTH):
            nxt = []
            for a in layers[-1]:
                for b, angle in m.neighbours[a].items():
                    if b in seen or angle > SOFT or self.owner[b] >= 0:
                        continue
                    seen.add(b)
                    nxt.append(b)
            if not nxt:
                break
            layers.append(nxt)
            points += sum(len(m.atom_points[b]) for b in nxt)
            if points >= PATCH_POINTS:
                break
        return layers

    def flat_seed(self, atom):
        """An atom of three or more triangles in one plane that is not a thin strip (a round
        surface's exact planar pieces are strips along it): a flat face, never a round one."""
        m = self.m
        if len(m.atoms[atom]) < 3:
            return False
        X = m.P[m.atom_points[atom]]
        w = np.linalg.eigvalsh(np.cov((X - X.mean(axis=0)).T))
        return w[1] > 0.1 * w[2]

    @property
    def smooth_failure(self):
        """The last seed tried had no crease near it (set by _best)."""
        return getattr(self, "_smooth", False)

    def _best(self, seed, layers):
        """The models of the seed's patch: [(kind, model, sense, inlier atoms, score)], the
        one to use first. Each model is fitted first to the seed's nearest neighbours, then
        to what of the whole patch lies on it (a patch may run past the surface's edge)."""
        patch = [a for layer in layers for a in layer]
        patch_arr = np.array(patch)
        points_of = np.array([len(self.m.atom_points[a]) for a in patch])
        near = []
        for layer in layers:
            near.extend(layer)
            if sum(len(self.m.atom_points[a]) for a in near) >= 20 and len(near) > 2:
                break
        X, N, C, _facets = self._data(near)
        self._smooth = not self._crease_near(seed, near)
        found = []
        if self.flat_seed(seed) or len(X) < MIN_CURVED_POINTS:
            kinds = ("plane",)
        else:
            kinds = KINDS
        for kind in kinds:
            if kind == "torus" and len(X) < 16:
                continue
            if kind == "plane":  # through the seed (an atom is flat)
                Xs, Ns, Cs, fs = self._data([seed])
                model = fit(kind, Xs, Ns, Cs)
                sense = self._sense(model, fs) if model is not None else 1.0
            else:
                model, sense = self._start(kind, seed, near)
            if model is None or not self._sane(model):
                continue
            ok = self._ok_atoms(model, sense, patch_arr)
            for _round in range(3):
                if ok.sum() < 2 or ok.all() and _round:
                    break
                X2, N2, C2, f2 = self._data(patch_arr[ok])
                again = fit(kind, X2, N2, C2)
                if again is None or not self._sane(again):
                    break
                sense2 = self._sense(again, f2)
                ok2 = self._ok_atoms(again, sense2, patch_arr)
                if points_of[ok2].sum() < points_of[ok].sum() or not ok2[0]:
                    break
                grew = points_of[ok2].sum() > points_of[ok].sum()
                model, sense, ok = again, sense2, ok2
                if not grew:
                    break
            if not ok[0]:
                continue  # it must hold the seed
            if kind != "plane" and self.is_flat(patch_arr[ok]):
                continue  # a round surface so big it is flat here: the plane says it
            if kind != "plane" and not self.even(model, patch_arr[ok]):
                continue  # a wide flat face and the edges of the rounds beside it
            found.append((kind, model, sense, patch_arr[ok], int(points_of[ok].sum())))
        if not found:
            return []
        best = max(score for *_x, score in found)
        # the simplest model that explains nearly as much as the best
        found.sort(key=lambda f: (KINDS.index(f[0])))
        return [f for f in found if f[4] >= SIMPLER * best]

    def _start(self, kind, seed, near):
        """A first fit of the seed and its nearest neighbours, (model, sense) or (None, 0):
        all of them when they lie on one surface; else the seed with the two neighbours whose
        quick fit (no refinement) holds the most of the others (a strip of a cylinder also
        touches the surfaces at its two ends)."""
        need = 16 if kind == "torus" else 6
        group = np.array(near)

        def attempt(members, iterations):
            X, N, C, facets = self._data(members)
            if len(X) < need:
                return None, 0.0, None
            if iterations and self.organic:
                # a quick (algebraic) fit first: one far off is not worth refining (a free-form
                # area: most of the time is spent there otherwise). Organic only: a cone's
                # quick fit from three flat strips is far off and its refinement finds it
                quick = fit(kind, X, N, C, 0)
                if quick is None or np.abs(quick.distance(X)).max() > QUICK * self.tol:
                    return None, 0.0, None
            model = fit(kind, X, N, C, iterations)
            if model is None or not self._sane(model):
                return None, 0.0, None
            sense = self._sense(model, facets)
            return model, sense, self._ok_atoms(model, sense, group)

        model, sense, ok = attempt(list(near), SEED_ITERATIONS if self.organic else 40)
        if ok is not None and ok.all():
            return model, sense
        if self.organic:
            # (Organic keeps only surfaces the points lie exactly on: a seed among them has
            # neighbours on it too, so the slow search over pairs is not needed)
            return None, 0.0
        if not self._crease_near(seed, near):
            # the search over pairs is for a seed beside an edge (a strip touching the faces at
            # its ends): where its neighbourhood turns smoothly all round, a surface that does
            # not hold all of it holds no pair either (a free-form area spent most time here)
            return None, 0.0
        others = list(near[1:7])  # (the nearest six: fifteen pairs at most)
        best = None
        for i in range(len(others)):
            for j in range(i + 1, len(others)):
                m2, s2, ok2 = attempt([seed, others[i], others[j]], 0)
                if ok2 is None or not ok2[0]:
                    continue
                count = int(ok2.sum())
                if best is None or count > best[0]:
                    best = (count, ok2)
        if best is None:
            return None, 0.0
        model, sense, ok = attempt(group[best[1]].tolist(), SEED_ITERATIONS if self.organic else 40)
        if ok is None or not ok[0]:
            return None, 0.0
        return model, sense

    def even(self, model, atoms):
        """The atoms each cover a similar turn of the surface (a mesher cuts a round surface
        into even strips or triangles): no atom turns more than three times the typical one
        and 2 degrees. A wide flat face with the first strips of two rounds beside it fits a
        huge cylinder too; its face turns 8 degrees of it, the strips a tenth of one."""
        if len(atoms) < 3:
            return True
        turns = []
        for a in atoms:
            n = model.normal(self.m.P[self.m.atom_points[a]])
            mean = _unit(n.mean(axis=0))
            turns.append(2.0 * math.degrees(math.acos(min(1.0, float((n @ mean).min())))))
        turns = np.array(turns)
        return turns.max() <= 3.0 * float(np.median(turns)) + 2.0

    def is_flat(self, atoms):
        """The atoms' points lie in one plane within the tolerance."""
        X, N, C, _f = self._data(list(atoms))
        plane = fit_plane(X, N)
        return float(np.abs(plane.distance(X)).max()) <= self.tol

    def _crease_near(self, seed, near):
        """Some two of the seed's near atoms meet at CREASE degrees or more."""
        inside = set(near)
        for a in near:
            for b, angle in self.m.neighbours[a].items():
                if b in inside and angle >= CREASE:
                    return True
        return False

    def _sane(self, model):
        big = 50.0 * max(self.m.diag, 1e-9)
        if isinstance(model, (Cylinder, Sphere)):
            return 0 < model.radius < big
        if isinstance(model, Torus):
            # a ring torus only: one whose tube is wider than its ring (a spindle) has points
            # where it meets itself, and OpenCASCADE's face fixer crashes on those (seen on a
            # torus fitted to a free-form bump)
            return 0 < model.minor < 0.98 * model.major < big
        if isinstance(model, Cone):
            return np.linalg.norm(model.apex) < 1e3 * big
        return True

    def grow(self, seed):
        choices = self._best(seed, self._patch(seed))
        if not choices:
            return None
        kind, model, sense, start, _score = choices[0]
        start = [a for a in start.tolist() if self.owner[a] < 0]
        if kind != "plane" and len(start) < 2:
            return None
        number = len(self.regions)
        region = set(start)
        for a in region:
            self.owner[a] = number
        model, sense = self._extend(region, kind, model, sense, number)
        if kind == "plane" and len(region) == 1 and len(self.m.atoms[seed]) < 2:
            # a flat atom nothing joined: left alone (a loose triangle may still join a
            # neighbour; else it is a flat face of its own)
            for a in region:
                self.owner[a] = -1
            return None
        X, _N, _A, _f = self._data(sorted(region))
        if kind != "plane" and len(X) < MIN_CURVED_POINTS:
            for a in region:
                self.owner[a] = -1
            return None
        self.regions.append({"atoms": region, "model": model, "sense": sense, "kind": kind})
        return number

    def _extend(self, region, kind, model, sense, number):
        m = self.m
        fitted_points = sum(len(m.atom_points[a]) for a in region)
        points = fitted_points
        rejected = set()
        frontier = set()
        for a in region:
            frontier.update(b for b in m.neighbours[a] if self.owner[b] < 0)
        stalls = 0
        while True:
            cand = [b for b in frontier if self.owner[b] < 0 and b not in rejected]
            if not cand:
                # stuck: refit to all it holds now and look again at what was turned away
                stalls += 1
                if stalls > 25 or not rejected:
                    break
                better = self._refit(kind, region, model)
                if better is None:
                    break
                model, sense = better
                fitted_points = points
                again = np.array([b for b in rejected if self.owner[b] < 0])
                rejected = set()
                if not len(again):
                    break
                ok = self._ok_atoms(model, sense, again)
                if not ok.any():
                    break
                rejected.update(again[~ok].tolist())
                cand = again[ok].tolist()
                frontier = set(cand)
                continue
            arr = np.array(cand)
            ok = self._ok_atoms(model, sense, arr)
            self._tick(0)
            took = arr[ok].tolist()
            rejected.update(arr[~ok].tolist())
            frontier = set()
            for a in took:
                self.owner[a] = number
                region.add(a)
                points += len(m.atom_points[a])
                frontier.update(b for b in m.neighbours[a] if self.owner[b] < 0)
            if points > 1.5 * fitted_points:
                better = self._refit(kind, region, model)
                if better is not None:
                    model, sense = better
                    fitted_points = points
        return model, sense

    def _refit(self, kind, region, old):
        """A new fit of the region's points when it still holds all of them."""
        X, N, C, facets = self._data(sorted(region))
        model = fit(kind, X, N, C)
        if model is None or not self._sane(model):
            return None
        d = np.abs(model.distance(X))
        if d.max() > self.tol * 2.0 or np.mean(d > self.tol) > 0.02:
            return None
        return model, self._sense(model, facets)


def _region_adjacency(mesh, owner):
    """{region: {neighbour region: smallest angle across their edges}}."""
    out = {}
    for a, nbrs in enumerate(mesh.neighbours):
        ra = owner[a]
        for b, angle in nbrs.items():
            rb = owner[b]
            if ra == rb:
                continue
            d = out.setdefault(ra, {})
            if rb not in d or angle < d[rb]:
                d[rb] = angle
    return out


def _loose_share(grower, reg):
    """The share of a region's outline (atom borders) that runs smoothly into atoms no region
    holds."""
    m = grower.m
    total = loose = 0
    for a in reg["atoms"]:
        for b, angle in m.neighbours[a].items():
            if b in reg["atoms"]:
                continue
            total += 1
            if grower.owner[b] < 0 and angle < SOFT:
                loose += 1
    return loose / float(total) if total else 0.0


def _merge_regions(grower):
    """Neighbouring regions one model explains together become one (a hole grown from two
    seeds, a plane split by a loose triangle)."""
    m = grower.m
    changed = True
    rounds = 0
    failed = set()
    while changed and rounds < 8:
        changed = False
        rounds += 1
        adjacency = _region_adjacency(m, grower.owner)
        order = sorted(
            (r for r, reg in enumerate(grower.regions) if reg is not None),
            key=lambda r: -sum(m.atom_area[a] for a in grower.regions[r]["atoms"]),
        )
        for ra in order:
            A = grower.regions[ra]
            if A is None:
                continue
            for rb, angle in sorted(adjacency.get(ra, {}).items(), key=lambda kv: kv[1]):
                if rb < 0 or rb == ra or angle > SOFT:
                    continue
                B = grower.regions[rb]
                if B is None:
                    continue
                key = (min(ra, rb), max(ra, rb), len(A["atoms"]) + len(B["atoms"]))
                if key in failed:
                    continue  # tried as they are now
                merged = _try_merge(grower, A, B)
                if merged is None:
                    failed.add(key)
                if merged is not None:
                    model, sense, kind = merged
                    A.update(atoms=A["atoms"] | B["atoms"], model=model, sense=sense, kind=kind)
                    for a in B["atoms"]:
                        grower.owner[a] = ra
                    grower.regions[rb] = None
                    changed = True
                grower._tick(0)
            # (adjacency of merged regions is stale: the next round recomputes it)
        if changed:
            continue


def _merge_kinds(ka, kb):
    """The kinds worth trying for two neighbouring regions together, simplest first: each
    one's own, a cylinder or a cone for two flat ones (strips of a noisy round face), a cone
    for two cylinders or a cylinder and a cone (a cone grown as strips of cylinders), a torus
    for pieces of round surfaces of different kinds."""
    kinds = {ka, kb}
    if kinds == {"plane"}:
        kinds |= {"cylinder", "cone"}  # (flat strips a noisy round face was taken for)
    if kinds <= {"cylinder", "cone"}:
        kinds.add("cone")
    if kinds & {"sphere", "torus"} or (len(kinds) > 1 and "plane" not in kinds):
        kinds.add("torus")  # (pieces of a fillet's torus taken for spheres or cones)
    return sorted(kinds, key=KINDS.index)


def _try_merge(grower, A, B):
    """(model, sense, kind) of one surface holding both regions, or None. Held means as a
    region is held while it grows: every point within twice the tolerance, at most 2 % of
    them beyond it, and nearly every triangle facing its way."""
    tol = grower.tol
    atoms = np.array(sorted(A["atoms"] | B["atoms"]))
    X, N, C, facets = grower._data(atoms.tolist())
    Xs, _n = _sample(X, None, MERGE_SAMPLE)  # (tried on a sample, refitted on all when it holds)
    Ns, Cs = _sample(N, C, MERGE_SAMPLE)
    for kind in _merge_kinds(A["kind"], B["kind"]):
        quick = fit(kind, Xs, Ns, Cs, 0)
        if quick is None or np.abs(quick.distance(Xs)).max() > QUICK * tol:
            continue  # (a quick fit far off: refining it would not bring it within the tolerance)
        trial = fit(kind, Xs, Ns, Cs, MERGE_ITERATIONS)
        if trial is None or not grower._sane(trial):
            continue
        d = np.abs(trial.distance(X))
        if d.max() > 3.0 * tol or np.mean(d > tol) > 0.05:
            continue
        model = fit(kind, X, N, C)
        if model is None or not grower._sane(model):
            continue
        d = np.abs(model.distance(X))
        if d.max() > 2.0 * tol or np.mean(d > tol) > 0.02:
            continue
        sense = grower._sense(model, facets)
        ok = grower._ok_atoms(model, sense, atoms, 1.0, True)
        area = grower.m.atom_area[atoms]
        if np.mean(ok) < 0.97 or area[~ok].sum() > 0.03 * area.sum():
            continue  # (counted by area too: a knob's flat top is one piece of thousands)
        return model, sense, kind
    return None


def _refine_borders(grower, rounds=3):
    """Atoms on the border between two regions go to the surface they lie closer to, and the
    regions are refitted (a noisy fillet that took a band of the flat faces it touches came
    out too big: its points pull it back to its true radius)."""
    m = grower.m
    for _round in range(rounds):
        moves = {}
        for a in range(len(m.atoms)):
            ra = grower.owner[a]
            if ra < 0 or grower.regions[ra] is None:
                continue
            others = {grower.owner[b] for b in m.neighbours[a]} - {ra, -1}
            if not others:
                continue
            X = m.P[m.atom_points[a]]
            own = grower.regions[ra]
            if len(own["atoms"]) <= 1:
                continue
            here = float(np.sqrt(np.mean(own["model"].distance(X) ** 2)))
            best, best_d = None, here
            for rb in others:
                reg = grower.regions[rb]
                if reg is None:
                    continue
                d = float(np.sqrt(np.mean(reg["model"].distance(X) ** 2)))
                if d < 0.5 * best_d and grower._ok_atoms(reg["model"], reg["sense"], np.array([a]))[0]:
                    best, best_d = rb, d
            if best is not None:
                moves[a] = best
        if not moves:
            break
        touched = set()
        for a, rb in moves.items():
            ra = grower.owner[a]
            grower.regions[ra]["atoms"].discard(a)
            grower.regions[rb]["atoms"].add(a)
            grower.owner[a] = rb
            touched.update((ra, rb))
        for r in touched:
            reg = grower.regions[r]
            if not reg["atoms"]:
                grower.regions[r] = None
                continue
            X, N, C, facets = grower._data(sorted(reg["atoms"]))
            if len(X) < (3 if reg["kind"] == "plane" else MIN_CURVED_POINTS):
                continue
            model = fit(reg["kind"], X, N, C)
            if model is not None and grower._sane(model):
                d_new = np.abs(model.distance(X))
                d_old = np.abs(reg["model"].distance(X))
                if float(np.mean(d_new**2)) <= float(np.mean(d_old**2)):
                    reg["model"] = model
                    reg["sense"] = grower._sense(model, facets)
        grower._tick(0)


def _fill_islands(grower, share=ISLAND_SHARE):
    """A small group of atoms no region holds, surrounded by one region alone, joins it: on a
    noisy scan a few triangles in a cone's middle fit nothing within the tolerance, and as
    holes in the cone they made a face OpenCASCADE could not build."""
    m = grower.m
    seen = set()
    for start in np.nonzero(grower.owner < 0)[0].tolist():
        if start in seen:
            continue
        group, around = [start], set()
        seen.add(start)
        todo = [start]
        while todo:
            a = todo.pop()
            for b in m.neighbours[a]:
                if grower.owner[b] >= 0:
                    around.add(int(grower.owner[b]))
                elif b not in seen:
                    seen.add(b)
                    group.append(b)
                    todo.append(b)
        if len(around) != 1:
            continue
        r = around.pop()
        reg = grower.regions[r]
        if reg is None:
            continue
        area = float(sum(m.atom_area[a] for a in group))
        if area > share * float(sum(m.atom_area[a] for a in reg["atoms"])):
            continue
        for a in group:
            grower.owner[a] = r
            reg["atoms"].add(a)


def _absorb_loose(grower):
    """Atoms left over (single triangles on a scan) that lie on a neighbouring region's
    surface within twice the tolerance join it."""
    m = grower.m
    for _round in range(3):
        moved = 0
        for a in np.nonzero(grower.owner < 0)[0].tolist():
            best = None
            for b in m.neighbours[a]:
                r = grower.owner[b]
                if r < 0 or grower.regions[r] is None:
                    continue
                reg = grower.regions[r]
                if grower._ok_atoms(reg["model"], reg["sense"], np.array([a]), 2.0, True)[0]:
                    best = r
                    break
            if best is not None:
                grower.owner[a] = best
                grower.regions[best]["atoms"].add(a)
                moved += 1
        if not moved:
            break


def _absorb_folds(grower, few=4, small=1e-3):
    """On a noisy mesh the triangles folded over at a sharp edge (the rim of a scanned hole)
    face anywhere and stay alone, or two of them lie in one plane by chance: slivers round the
    rim that no valid solid closes over. Each joins the neighbouring round or flat surface its
    corners lie nearest to (within twice the tolerance, which follows the noise)."""
    m = grower.m
    if grower.organic or grower.tol < 4.0 * max(5e-5 * m.diag, 1e-6):
        return  # (a CAD export: a small face is a small face)
    whole = float(m.area.sum())
    for r, reg in enumerate(grower.regions):
        if reg is None or reg["kind"] != "plane":
            continue
        if (
            sum(len(m.atoms[a]) for a in reg["atoms"]) <= few
            and sum(m.atom_area[a] for a in reg["atoms"]) < small * whole
        ):
            for a in reg["atoms"]:
                grower.owner[a] = -1
            grower.regions[r] = None
    for _round in range(6):
        moved = 0
        for a in np.nonzero(grower.owner < 0)[0].tolist():
            if len(m.atoms[a]) > few or m.atom_area[a] > small * whole:
                continue
            X = m.P[m.atom_points[a]]
            best = None
            for b in m.neighbours[a]:
                r = int(grower.owner[b])
                if r < 0 or grower.regions[r] is None or grower.regions[r]["kind"] == "bspline":
                    continue
                off = float(np.abs(grower.regions[r]["model"].distance(X)).max())
                if off <= 2.0 * grower.tol and (best is None or off < best[0]):
                    best = (off, r)
            if best is not None:
                grower.owner[a] = best[1]
                grower.regions[best[1]]["atoms"].add(a)
                moved += 1
        if not moved:
            break


FREE_FROM = 1500  # atoms: a smooth piece of a mesh this big is tried at a few places first
FREE_TRIES = 40
FREE_COVERED = 0.15  # surfaces grown there cover less than this share of it: a free form


def free_form_atoms(mesh, tol, progress=None):
    """Which atoms belong to a free-form piece, where looking for planes, cylinders, cones...
    only costs time (a head of 16,000 triangles: two minutes, then one face per triangle all
    the same). The mesh is taken apart along its sharp edges; in each big piece surfaces are
    grown from FREE_TRIES places taken at random by area: a machined piece is mostly covered
    by them (64 % and more in every one tried, noisy scans too), a free form is not (1 %). A
    hole drilled into it is a piece of its own, so it is still looked for."""
    out = np.zeros(len(mesh.atoms), bool)
    if len(mesh.atoms) < FREE_FROM:
        return out
    piece = np.full(len(mesh.atoms), -1, int)
    pieces = []
    for start in range(len(mesh.atoms)):
        if piece[start] >= 0:
            continue
        piece[start] = len(pieces)
        members = [start]
        for a in members:
            for b, angle in mesh.neighbours[a].items():
                if piece[b] < 0 and angle <= SOFT:
                    piece[b] = len(pieces)
                    members.append(b)
        pieces.append(np.array(members))
    rng = np.random.default_rng(1)  # (the same places each time: the same answer)
    for members in pieces:
        if len(members) < FREE_FROM:
            continue
        weight = mesh.atom_area[members]
        whole = float(weight.sum())
        if not whole > 0 or np.count_nonzero(weight) < FREE_TRIES:
            continue
        trial = Grower(mesh, tol, progress)
        for seed in rng.choice(members, FREE_TRIES, replace=False, p=weight / whole):
            if trial.owner[seed] < 0:
                trial.grow(int(seed))
            if progress is not None and progress(0.0) is False:
                raise Cancelled("Convert Mesh was cancelled")  # no-tr
        covered = float(mesh.atom_area[members[trial.owner[members] >= 0]].sum())
        if covered < FREE_COVERED * whole:
            out[members] = True
    return out


def segment(points, facets, tolerance=None, progress=None, atoms=None, organic=False):
    """The mesh's regions: (region per facet, [model or None per region], tol). A region
    with a model is one fitted surface (plane, cylinder, cone, sphere, torus); a region
    without one is a single facet or an exact plane atom (both flat faces as before).
    progress(fraction) is called now and then; it returns False to stop (Cancelled)."""
    mesh = points if isinstance(points, Mesh) else Mesh(points, facets, atoms, tolerance or 1e-4)
    tol = fit_tolerance(mesh, tolerance)
    grower = Grower(mesh, tol, progress)
    grower.organic = organic
    order = sorted(range(len(mesh.atoms)), key=lambda a: (-mesh.atom_area[a], a))
    total = float(max(len(order), 1))
    skip = np.zeros(len(mesh.atoms), bool)
    if not organic:
        skip |= free_form_atoms(mesh, tol, progress)
        whole = float(mesh.atom_area.sum())
        mesh.free_form = float(mesh.atom_area[skip].sum()) / whole if whole > 0 else 0.0
    for k, seed in enumerate(order):
        if grower.owner[seed] >= 0 or skip[seed]:
            continue
        if progress is not None and k % 20 == 0 and progress(0.8 * k / total) is False:
            raise Cancelled("Convert Mesh was cancelled")  # no-tr
        if grower.grow(seed) is None and (organic or grower.smooth_failure):
            # a seed nothing fits, in a neighbourhood that turns smoothly all round (Organic:
            # any), is in a free-form area: its neighbours are not tried as seeds (a surface
            # that fits reaches them by growing). A seed that fails beside an edge keeps its
            # neighbours as seeds (the faces on either side of the edge)
            for b in mesh.neighbours[seed]:
                skip[b] = True
    # round surfaces the points only just fit go before the merging (_final would drop them
    # after it: no time is spent joining them; Organic: flat ones too; its exact test comes
    # after the merging, in _final)
    # (Prismatic: only those that also run smoothly into unfitted triangles along most of
    # their outline, a free-form area's signature: pieces of a cone first fitted as cylinders
    # fit loosely too, but they border each other and are joined by the merging)
    for r, reg in enumerate(grower.regions):
        if reg is None or (reg["kind"] == "plane" and not organic):
            continue
        X, _N, _C, _f = grower._data(sorted(reg["atoms"]))
        if float(np.sqrt(np.mean(reg["model"].distance(X) ** 2))) > TRUE_FIT * tol and (
            organic or _loose_share(grower, reg) > 0.5
        ):
            for a in reg["atoms"]:
                grower.owner[a] = -1
            grower.regions[r] = None
    _merge_regions(grower)
    _absorb_loose(grower)
    _fill_islands(grower)
    _absorb_folds(grower)
    _refine_borders(grower)
    if progress is not None and progress(0.85) is False:
        raise Cancelled("Convert Mesh was cancelled")  # no-tr
    # the answer: fitted regions; atoms left alone keep their own (flat) region
    region_of_atom = np.full(len(mesh.atoms), -1, int)
    models = []
    for r, reg in enumerate(grower.regions):
        if reg is None:
            continue
        final = _final(grower, reg)
        if final is None:
            continue  # (its atoms are left alone below)
        number = len(models)
        for a in reg["atoms"]:
            region_of_atom[a] = number
        models.append(final)
    for a in np.nonzero(region_of_atom < 0)[0].tolist():
        region_of_atom[a] = len(models)
        models.append(None)
    region = region_of_atom[mesh.atom]
    region, models = _drop_free_form(mesh, region, models, organic=organic)
    return region, models, tol, mesh


def _drop_free_form(mesh, region, models, share=0.5, organic=False):
    """Round regions that run smoothly into triangles nothing was fitted to, along more than
    `share` of their outline, are given back as their atoms: a real fillet, hole or dome
    meets other fitted faces (or a sharp edge); a piece of a free-form surface that a small
    cylinder or sphere happens to pass near is surrounded by more of that surface."""
    region = np.asarray(region).copy()
    models = list(models)
    limit = math.cos(math.radians(SOFT))
    areas = np.bincount(region, weights=mesh.area, minlength=len(models))
    small = SMALL_SHARE * float(mesh.area.sum())
    # Prismatic: once, small ones only (dropping one must not make its neighbours look loose:
    # a noisy part's real cylinder would follow); Organic: until none is left, any size, flat
    # ones too (what is dropped becomes smooth B-spline faces, not triangles)
    for _round in range(8 if organic else 1):
        border = {}
        loose = {}
        for owners in mesh.edge_facets.values():
            if len(owners) != 2:
                continue
            f, g = owners
            ra, rb = int(region[f]), int(region[g])
            if ra == rb:
                continue
            smooth = float(mesh.normal[f] @ mesh.normal[g]) >= limit
            for r, other in ((ra, rb), (rb, ra)):
                border[r] = border.get(r, 0) + 1
                if smooth and models[other] is None:
                    loose[r] = loose.get(r, 0) + 1
        drop = [
            r
            for r, info in enumerate(models)
            if info is not None
            and (organic or info["kind"] != "plane")
            and border.get(r)
            and loose.get(r, 0) > share * border[r]
            and (organic or areas[r] <= small)
        ]
        if not drop:
            break
        for r in drop:
            facets = np.nonzero(region == r)[0]
            models[r] = None
            for a in np.unique(mesh.atom[facets]).tolist():
                region[facets[mesh.atom[facets] == a]] = len(models)
                models.append(None)
    return region, models


def _final(grower, reg):
    """The region's model as fitted last; a round one whose points all lie in one plane
    within the tolerance is that plane (a cylinder of a huge radius is a flat face)."""
    model = reg["model"]
    sense = reg["sense"]
    atoms = sorted(reg["atoms"])
    if model.kind != "plane" and grower.is_flat(atoms):
        X, N, _C, facets = grower._data(atoms)
        model = fit_plane(X, N)
        sense = grower._sense(model, facets)
    elif model.kind != "plane" or grower.organic:
        # a true round surface fits its points far better than the tolerance (a CAD export's
        # points lie on it; a scan's within its noise, a quarter of the tolerance); one that
        # only just fits is a free-form area it happens to pass near: left as triangles.
        # Organic keeps only surfaces the points lie exactly on (a CAD export's), flat ones
        # too: the rest becomes smooth B-spline faces, as Fusion's Organic makes all of it
        X, _N, _C, _f = grower._data(atoms)
        rms = float(np.sqrt(np.mean(model.distance(X) ** 2)))
        if rms > (EXACT_FIT if grower.organic else TRUE_FIT) * grower.tol:
            return None
    if model.kind == "plane" and not grower.organic:
        own = _own_plane(grower, atoms)
        if own is not None:
            return {"model": own[0], "sense": own[1], "kind": "plane", "own": True}
    return {"model": model, "sense": sense, "kind": model.kind}


def _own_plane(grower, atoms):
    """(plane, sense) of a flat region's flat face, when one atom (triangles exactly in one
    plane) is most of the region, else None. The first strips of a round beside it lie within the tolerance
    too: with their points in the fit a 60 mm plate came out 59.9977 long (2026-12-22)."""
    if len(atoms) < 2:
        return None
    areas = [float(grower.m.area[np.asarray(grower.m.atoms[a])].sum()) for a in atoms]
    k = int(np.argmax(areas))
    if areas[k] < 0.8 * sum(areas):
        return None
    X, N, _C, facets = grower._data([atoms[k]])
    own = fit_plane(X, N)
    return own, grower._sense(own, facets)


# -- tidying the models ----------------------------------------------------------------------
def _region_points(mesh, region, r):
    facets = np.nonzero(region == r)[0]
    return mesh.P[np.unique(mesh.F[facets].ravel())], facets


def tidy(mesh, region, models, tol):
    """Directions within SNAP_ANGLE of each other (plane normals, axes) are made one, axes
    that nearly coincide are made one line, a sphere's centre within the tolerance of an axis
    goes on it; each model is refitted with what was fixed and kept only when its points still
    lie on it. (A scan's hole is then exactly square to its face: the edge where they meet is
    a circle.)"""
    dirs = []  # (region, direction, weight, how far it may be turned: cos)
    for r, info in enumerate(models):
        if info is None:
            continue
        model = info["model"]
        weight = float(mesh.area[region == r].sum())
        X, _f = _region_points(mesh, region, r)
        if isinstance(model, Plane):
            d = model.normal_
            extent = math.sqrt(max(weight, 1e-18))
        elif axis_of(model) is not None:
            d = axis_of(model)[1]
            extent = float(np.ptp(X @ d)) if len(X) else 0.0
        else:
            continue
        # a short or small surface's direction is known only roughly on a noisy mesh: it may
        # be turned as far as its tolerance over its size allows (5 degrees at most)
        angle = min(max(SNAP_ANGLE, math.degrees(math.atan(2.0 * tol / max(extent, 1e-9)))), 5.0)
        dirs.append((r, d, weight, math.cos(math.radians(angle))))
    if not dirs:
        return models
    # clusters of directions (sign ignored), the heaviest first
    clusters = []
    for r, d, w, limit in sorted(dirs, key=lambda x: -x[2]):
        for cl in clusters:
            if abs(float(cl["dir"] @ d)) >= limit:
                cl["members"].append((r, d, w))
                break
        else:
            clusters.append({"dir": np.array(d, float), "members": [(r, d, w)]})
    for cl in clusters:
        ref = cl["dir"]
        total = np.zeros(3)
        # (its flat faces say it best: with two holes' axes averaged in, a CAD export's plate
        # came out 0.0006 degrees askew, and no base was read from it)
        flat = [x for x in cl["members"] if isinstance(models[x[0]]["model"], Plane)]
        if sum(x[2] for x in flat) < 0.2 * sum(x[2] for x in cl["members"]):
            flat = cl["members"]
        for _r, d, w in flat:
            total += w * (d if float(d @ ref) >= 0 else -d)
        cl["dir"] = _unit(total)
    _right_angles(clusters)
    target = {}
    for cl in clusters:
        for r, d, _w in cl["members"]:
            target[r] = cl["dir"] if float(d @ cl["dir"]) >= 0 else -cl["dir"]
    out = list(models)
    for r, direction in target.items():
        info = models[r]
        model = info["model"]
        X, _facets = _region_points(mesh, region, r)
        # (a flat face with strips of a round beside it is turned about its own middle)
        new = _with_axis(model, direction, X[:0] if info.get("own") else X)
        if new is not None and _ring_ok(new) and np.abs(new.distance(X)).max() <= max(
            tol, float(np.abs(model.distance(X)).max()) * 1.5
        ):
            out[r] = dict(info, model=new)
    _square(mesh, region, out, tol)
    _coaxial(mesh, region, out, tol)
    _tangent(mesh, region, out, tol)
    return out


def _right_angles(clusters):
    """Directions within SNAP_ANGLE of square to a heavier one are made exactly square to it
    (a scanned bracket's faces came out 0.05 degrees off, and a fillet between two of them
    could then touch neither along a line). tidy() keeps a surface turned by it only when its
    points still lie on it, so a true small angle stays."""
    limit = math.sin(math.radians(SNAP_ANGLE))
    fixed = []
    for cl in sorted(clusters, key=lambda c: -sum(w for _r, _d, w in c["members"])):
        d = cl["dir"]
        near = [f for f in fixed if abs(float(d @ f)) < limit]
        for _round in range(60):
            for f in near:
                d = _unit(d - float(d @ f) * f)
        cl["dir"] = d
        fixed.append(d)


def _neighbour_regions(mesh, region):
    """{region: set of regions sharing an edge with it}."""
    out = {}
    for owners in mesh.edge_facets.values():
        if len(owners) != 2:
            continue
        ra, rb = int(region[owners[0]]), int(region[owners[1]])
        if ra != rb:
            out.setdefault(ra, set()).add(rb)
            out.setdefault(rb, set()).add(ra)
    return out


def _square(mesh, region, models, tol):
    """An axis within SNAP_ANGLE of lying in a neighbouring flat face's plane is laid in it
    (a fillet along a plate's edge runs exactly along the plate's faces)."""
    near = _neighbour_regions(mesh, region)
    limit = math.sin(math.radians(SNAP_ANGLE))
    for r, info in enumerate(models):
        if info is None or not isinstance(info["model"], Cylinder):
            continue
        model = info["model"]
        a = model.axis
        for _round in range(60):  # (to and fro: laying it in one face turns it out of another)
            before = a
            for q in sorted(near.get(r, ())):
                other = models[q] if q < len(models) else None
                if other is None or not isinstance(other["model"], Plane):
                    continue
                n = other["model"].normal_
                if 1e-15 < abs(float(a @ n)) < limit:
                    a = _unit(a - (a @ n) * n)
            if np.abs(a - before).max() < 1e-15:
                break
        if a is model.axis:
            continue
        X, _f = _region_points(mesh, region, r)
        new = fit_cylinder(_sample(X)[0], None, axis=a)
        if new is not None and _ring_ok(new) and np.abs(new.distance(X)).max() <= max(
            tol, float(np.abs(model.distance(X)).max()) * 1.5
        ):
            models[r] = dict(info, model=new)


def _tangent(mesh, region, models, tol):
    """A cylinder lying along neighbouring flat faces and within the tolerance of touching
    them (a fillet between two faces, a slot's round end) is moved to touch them exactly:
    the edge between them is then a straight line where they touch."""
    near = _neighbour_regions(mesh, region)
    for r, info in enumerate(models):
        if info is None or not isinstance(info["model"], Cylinder):
            continue
        model = info["model"]
        a = model.axis
        planes = []
        for q in sorted(near.get(r, ())):
            other = models[q] if q < len(models) else None
            if other is None or not isinstance(other["model"], Plane):
                continue
            n = other["model"].normal_
            if abs(float(a @ n)) > 1e-9:
                continue
            gap = float(abs((model.center - other["model"].point) @ n)) - model.radius
            if abs(gap) <= tol:
                planes.append(other["model"])
        if not planes:
            continue
        # the axis point: at the radius from each touched plane, on the side it is on now
        # (moved along each plane's normal in turn: alternating projections, exact at once
        # for planes square to each other)
        if len(planes) > 1 and abs(float(planes[0].normal_ @ planes[1].normal_)) > 0.999:
            planes = planes[:1]  # two parallel planes (a slot's end): the first sets it
        centre = model.center.copy()
        for _round in range(60):
            for plane in planes[:2]:
                n = plane.normal_
                off = float((centre - plane.point) @ n)
                side = 1.0 if off >= 0 else -1.0
                centre = centre - (off - side * model.radius) * n
        new = Cylinder(centre, a, model.radius)
        X, _f = _region_points(mesh, region, r)
        if np.abs(new.distance(X)).max() <= max(tol, float(np.abs(model.distance(X)).max()) * 1.5):
            models[r] = dict(info, model=new)


def _ring_ok(model):
    """Not a spindle torus (see Grower._sane)."""
    return not isinstance(model, Torus) or 0 < model.minor < 0.98 * model.major


def _with_axis(model, a, X):
    a = _unit(a)
    if isinstance(model, Plane):
        return Plane(model.point if len(X) == 0 else X.mean(axis=0), a)
    if isinstance(model, Cylinder):
        new = fit_cylinder(_sample(X)[0], None, axis=a)
        return new
    if isinstance(model, Cone):
        Xs = _sample(X)[0]

        def res(p):
            return Cone(p[0:3], a, p[3]).distance(Xs)

        p = _lm(res, np.concatenate([model.apex, [model.angle]]))
        return Cone(p[0:3], a, p[3])
    if isinstance(model, Torus):
        Xs = _sample(X)[0]

        def res(p):
            return Torus(p[0:3], a, p[3], p[4]).distance(Xs)

        p = _lm(res, np.concatenate([model.center, [model.major, model.minor]]))
        return Torus(p[0:3], a, p[3], p[4])
    return None


def _coaxial(mesh, region, models, tol):
    """Axes along one direction that pass within the tolerance of each other become one line
    (the heaviest region's); spheres whose centre lies within it go on it."""
    lines = []
    for r, info in enumerate(models):
        if info is None:
            continue
        found = axis_of(info["model"])
        if found is None:
            continue
        point, d = found
        weight = float(mesh.area[region == r].sum())
        lines.append((weight, r, np.asarray(point), d))
    lines.sort(key=lambda x: -x[0])
    chosen = []  # (point, direction)
    for _w, r, point, d in lines:
        home = None
        for q, e in chosen:
            if abs(float(d @ e)) < math.cos(math.radians(0.01)):
                continue
            off = (point - q) - ((point - q) @ e) * e
            if np.linalg.norm(off) <= tol:
                home = (q, e)
                break
        if home is None:
            chosen.append((point, d))
            continue
        q, e = home
        info = models[r]
        model = info["model"]
        X, _facets = _region_points(mesh, region, r)
        new = _on_line(model, q, e, X)
        if new is not None and _ring_ok(new) and np.abs(new.distance(X)).max() <= max(
            tol, float(np.abs(model.distance(X)).max()) * 1.5
        ):
            models[r] = dict(info, model=new)
    for r, info in enumerate(models):
        if info is None or not isinstance(info["model"], Sphere):
            continue
        c = info["model"].center
        for q, e in chosen:
            foot = q + ((c - q) @ e) * e
            if np.linalg.norm(c - foot) <= tol:
                X, _f = _region_points(mesh, region, r)
                new = Sphere(foot, float(np.linalg.norm(X - foot, axis=1).mean()))
                if np.abs(new.distance(X)).max() <= max(tol, np.abs(info["model"].distance(X)).max() * 1.5):
                    models[r] = dict(info, model=new)
                break


def _on_line(model, q, e, X):
    """The model with its axis on the line (q, e), its other sizes refitted."""
    e = _unit(e)
    d = axis_of(model)[1]
    if float(d @ e) < 0:
        e = -e
    Xs = _sample(X)[0]
    if isinstance(model, Cylinder):
        rho = np.linalg.norm((Xs - q) - ((Xs - q) @ e)[:, None] * e, axis=1)
        return Cylinder(q, e, float(rho.mean()))
    if isinstance(model, Cone):
        h0 = float((model.apex - q) @ e)

        def res(p):
            return Cone(q + p[0] * e, e, p[1]).distance(Xs)

        p = _lm(res, [h0, model.angle])
        return Cone(q + p[0] * e, e, p[1])
    if isinstance(model, Torus):
        h0 = float((model.center - q) @ e)

        def res(p):
            return Torus(q + p[0] * e, e, p[1], p[2]).distance(Xs)

        p = _lm(res, [h0, model.major, model.minor])
        return Torus(q + p[0] * e, e, p[1], p[2])
    return None


# -- the outlines: where the faces meet --------------------------------------------------------
class OutlineError(Exception):
    """The outlines could not be traced (the builder falls back to flat faces)."""


def settle(models, X0, iterations=40):
    """Points moved onto all of `models` at once (least squares, each from its start X0: on
    one surface its foot, on two the nearest point of their meeting line, on three their
    corner)."""
    X0 = np.atleast_2d(np.asarray(X0, float))
    x = X0.copy()
    mu = 1e-9
    eye = np.eye(3)
    for _ in range(iterations):
        A = np.broadcast_to(mu * eye, (len(x), 3, 3)).copy()
        b = -mu * (x - X0)
        for m in models:
            d = m.distance(x)
            g = m.normal(x)
            A += g[:, :, None] * g[:, None, :]
            b -= g * d[:, None]
        try:
            dx = np.linalg.solve(A, b[:, :, None])[:, :, 0]
        except np.linalg.LinAlgError:
            break
        x = x + dx
        if np.abs(dx).max() < 1e-13 * (1.0 + np.abs(x).max()):
            break
    return x


def _invariant_line(mA, mB):
    """The direction both surfaces run along unchanged (two planes, a plane along a
    cylinder's axis, two parallel cylinders), or None."""
    dirs = []
    for m in (mA, mB):
        if isinstance(m, Plane):
            dirs.append(("n", m.normal_))
        elif isinstance(m, Cylinder):
            dirs.append(("a", m.axis))
        else:
            return None
    (ka, a), (kb, b) = dirs
    if ka == "n" and kb == "n":
        e = np.cross(a, b)
        return _unit(e) if np.linalg.norm(e) > 1e-6 else None
    if ka == "a" and kb == "a":
        return a if abs(float(a @ b)) > math.cos(math.radians(0.02)) else None
    axis, normal = (a, b) if ka == "a" else (b, a)
    return axis if abs(float(axis @ normal)) < math.sin(math.radians(0.02)) else None


def _common_axis(mA, mB, tol):
    """The axis both surfaces turn about (q, e), or None: coaxial cylinders, cones, tori,
    spheres centred on it, planes square to it."""

    def info(m):
        if isinstance(m, Plane):
            return ("plane", m)
        if isinstance(m, Sphere):
            return ("sphere", m)
        return ("axis", axis_of(m))

    ka, ia = info(mA)
    kb, ib = info(mB)
    if (ka == "axis" and ia is None) or (kb == "axis" and ib is None):
        return None  # (a free-form patch turns about no axis)
    near = 0.02 * tol + 1e-9
    if ka == "plane" and kb == "plane":
        return None
    if ka == "plane" or kb == "plane":
        plane = ia if ka == "plane" else ib
        other, ko = (ib, kb) if ka == "plane" else (ia, ka)
        if ko == "sphere":
            return other.center, plane.normal_
        q, e = other
        if abs(float(e @ plane.normal_)) > math.cos(math.radians(0.02)):
            return q, e
        return None
    if ka == "sphere" and kb == "sphere":
        d = ib.center - ia.center
        if np.linalg.norm(d) < near:
            return None
        return ia.center, _unit(d)
    if ka == "sphere" or kb == "sphere":
        sphere = ia if ka == "sphere" else ib
        q, e = ib if ka == "sphere" else ia
        off = (sphere.center - q) - ((sphere.center - q) @ e) * e
        return (q, e) if np.linalg.norm(off) <= near else None
    (qa, ea), (qb, eb) = ia, ib
    if abs(float(ea @ eb)) < math.cos(math.radians(0.02)):
        return None
    off = (qb - qa) - ((qb - qa) @ ea) * ea
    return (qa, ea) if np.linalg.norm(off) <= near else None


def _solve_2d(mA, mB, origin, u, v, start):
    """(s, t) with both surfaces through origin + s u + t v, from `start` (least squares)."""

    def res(p):
        x = origin + p[0] * u + p[1] * v
        return np.array([mA.distance(x)[0], mB.distance(x)[0]])

    p = _lm(res, np.asarray(start, float), 80)
    # then Newton with the surfaces' own normals (exact where they cross, not just close)
    for _ in range(20):
        x = origin + p[0] * u + p[1] * v
        r = res(p)
        na, nb = mA.normal(x)[0], mB.normal(x)[0]
        J = np.array([[na @ u, na @ v], [nb @ u, nb @ v]])
        if abs(np.linalg.det(J)) < 1e-10:
            break
        step = np.linalg.solve(J, -r)
        p = p + step
        if np.abs(step).max() < 1e-15 * (1.0 + np.abs(p).max()):
            break
    return p, float(np.abs(res(p)).max())


def _profile_turned(m, q, e, u):
    """The model's cut by the half plane (rho along u, h along e) of an axis it turns about:
    ("line", point, direction) or ("circle", centre, radius) in (rho, h), or None."""
    if isinstance(m, Plane):
        return ("line", np.array([0.0, float((m.point - q) @ e)]), np.array([1.0, 0.0]))
    if isinstance(m, Cylinder):
        return ("line", np.array([m.radius, 0.0]), np.array([0.0, 1.0]))
    if isinstance(m, Cone):
        s = 1.0 if float(m.axis @ e) >= 0 else -1.0
        apex = np.array([0.0, float((m.apex - q) @ e)])
        return ("line", apex, np.array([math.sin(m.angle), s * math.cos(m.angle)]))
    if isinstance(m, Sphere):
        return ("circle", np.array([0.0, float((m.center - q) @ e)]), m.radius)
    if isinstance(m, Torus):
        return ("circle", np.array([m.major, float((m.center - q) @ e)]), m.minor)
    return None


def _profile_straight(m, o, u, v):
    """The model's cross-section in the plane (o, u, v) square to the direction it runs
    along unchanged: ("line", point, direction) or ("circle", centre, radius)."""
    if isinstance(m, Plane):
        p = m.point - o
        n2 = np.array([float(m.normal_ @ u), float(m.normal_ @ v)])
        return ("line", np.array([float(p @ u), float(p @ v)]), np.array([-n2[1], n2[0]]))
    if isinstance(m, Cylinder):
        c = m.center - o
        return ("circle", np.array([float(c @ u), float(c @ v)]), m.radius)
    return None


def _meet_2d(A, B, start, tol):
    """Where two profiles (lines, circles) meet nearest `start`; a near touch (within tol)
    counts as touching at the point between them. The point or None."""
    cands = []
    if A[0] == "circle" and B[0] == "line":
        A, B = B, A
    if A[0] == "line" and B[0] == "line":
        p, d = A[1], _unit(A[2])
        r, f = B[1], _unit(B[2])
        det = d[0] * (-f[1]) - d[1] * (-f[0])
        if abs(det) < 1e-12:
            return None
        t = ((r[0] - p[0]) * (-f[1]) - (r[1] - p[1]) * (-f[0])) / det
        return p + t * d
    if A[0] == "line" and B[0] == "circle":
        p, d = A[1], _unit(A[2])
        c, rad = B[1], B[2]
        foot = p + float((c - p) @ d) * d
        dist = float(np.linalg.norm(c - foot))
        if abs(dist - rad) <= tol:
            return foot  # touching (a fillet's edge)
        if dist > rad:
            return None
        half = math.sqrt(rad * rad - dist * dist)
        cands = [foot + half * d, foot - half * d]
    else:
        (c1, r1), (c2, r2) = (A[1], A[2]), (B[1], B[2])
        dvec = c2 - c1
        dist = float(np.linalg.norm(dvec))
        if dist < 1e-12:
            return None
        w = dvec / dist
        if abs(dist - (r1 + r2)) <= tol or abs(dist - abs(r1 - r2)) <= tol:
            side = 1.0 if (abs(dist - (r1 + r2)) <= tol or r1 >= r2) else -1.0
            return c1 + side * r1 * w
        a = (r1 * r1 - r2 * r2 + dist * dist) / (2.0 * dist)
        h2 = r1 * r1 - a * a
        if h2 < 0:
            return None
        mid = c1 + a * w
        perp = np.array([-w[1], w[0]])
        cands = [mid + math.sqrt(h2) * perp, mid - math.sqrt(h2) * perp]
    return min(cands, key=lambda x: float(np.linalg.norm(x - start)))


def special_curve(mA, mB, X, tol):
    """The line or circle two fitted surfaces meet along near the points X (on both), or
    None when it is neither (then a curve through points on both is used). Worked out in a
    cross-section, where each surface is a line or a circle: exact where they cross, and
    where they touch (a fillet) the touching point."""
    centre = X.mean(axis=0)
    e = _invariant_line(mA, mB)
    if e is not None:
        u, v = _basis(e)
        A, B = _profile_straight(mA, centre, u, v), _profile_straight(mB, centre, u, v)
        p = _meet_2d(A, B, np.zeros(2), tol) if A is not None and B is not None else None
        if p is not None:
            point = centre + p[0] * u + p[1] * v
            off = (X - point) - ((X - point) @ e)[:, None] * e
            if np.linalg.norm(off, axis=1).max() <= 2.0 * tol:
                return {"kind": "line", "point": point, "dir": e}
    found = _common_axis(mA, mB, tol)
    if found is not None:
        q, e = found
        e = _unit(e)
        rel = X - q
        h = rel @ e
        radial = rel - h[:, None] * e
        rho = np.linalg.norm(radial, axis=1)
        k = int(np.argmax(rho))
        if rho[k] <= 1e-12:
            return None
        u = radial[k] / rho[k]
        A, B = _profile_turned(mA, q, e, u), _profile_turned(mB, q, e, u)
        start = np.array([float(rho.mean()), float(h.mean())])
        p = _meet_2d(A, B, start, tol) if A is not None and B is not None else None
        if p is not None and p[0] > 1e-9:
            radius, height = float(p[0]), float(p[1])
            dist = np.hypot(rho - radius, h - height)
            if dist.max() <= 2.0 * tol:
                return {
                    "kind": "circle",
                    "center": q + height * e,
                    "normal": e,
                    "radius": radius,
                }
    return None


def _pinch_points(flist, members):
    """The points where a set of facets' outline passes twice (two of its loops touch)."""
    directed = set()
    for i in members:
        a, b, c = flist[i]
        directed.update(((a, b), (b, c), (c, a)))
    starts = {}
    for a, b in directed:
        if (b, a) not in directed:
            starts[a] = starts.get(a, 0) + 1
    return {p for p, n in starts.items() if n > 1}


def outline(mesh, region, models, tol):
    """outline_once, again without the regions it finds squeezed to nothing: a thin strip
    between two surfaces whose edges both settle on the line where those meet (its
    triangles join the neighbour it shares the most edges with)."""
    region = np.asarray(region).copy()
    for _round in range(8):
        found = _outline_once(mesh, region, models, tol)
        flat = _squeezed(found, mesh)
        flat.update(_folded(found, mesh))
        if not flat:
            return found
        region = found["region"].copy()
        for r, into in flat.items():
            region[region == r] = into
    return found


def _folded(found, mesh):
    """{region: neighbour region} of the single triangles (left as triangles) that the moving
    of their corners onto fitted surfaces folded over or squeezed to almost nothing: on a
    noisy scan a sliver beside a fitted face can be thinner than the noise, and as it is it
    crosses that face (OpenCASCADE then finds the solid not valid). Each joins the neighbour
    it shares its longest edge with (a fitted face first): that face covers it."""
    out = {}
    pos = found["points"]
    F = mesh.F
    region = found["region"]
    typical = float(np.median(mesh.area)) if len(mesh.area) else 0.0
    for r, f in found["faces"].items():
        if f["exact"]:
            continue
        facets = np.nonzero(region == r)[0]
        if len(facets) != 1:
            continue
        i = int(facets[0])
        a, b, c = (pos[k] for k in F[i])
        cross = np.cross(b - a, c - a)
        area = 0.5 * float(np.linalg.norm(cross))
        flipped = float(cross @ mesh.normal[i]) < 0.0
        if not flipped and area > FOLD_SHARE * typical:
            continue
        best, best_len = None, -1.0
        for items in f["loops"]:
            for ch_id, _fwd in items:
                ch = found["chains"][ch_id]
                other = ch["faces"][1] if ch["faces"][0] == r else ch["faces"][0]
                if other == r:
                    continue
                length = float(np.linalg.norm(pos[ch["ids"][0]] - pos[ch["ids"][-1]]))
                exact = 1 if found["faces"][other]["exact"] else 0
                if (exact, length) > (1 if best is not None and found["faces"][best]["exact"] else 0, best_len):
                    best, best_len = other, length
        if best is not None:
            out[r] = best
    return out


def _squeezed(found, mesh):
    """{region: neighbour region} of the faces whose outline has no area: every loop made of
    straight chains between fewer than three distinct corners."""
    out = {}
    pos = found["points"]
    size = 1e-7 * max(mesh.diag, 1e-9)
    for r, f in found["faces"].items():
        bad = True
        for items in f["loops"]:
            corners = []
            for c, _fwd in items:
                ch = found["chains"][c]
                if ch["kind"] not in ("line",) and not (ch["kind"] == "poly" and len(ch["ids"]) == 2):
                    bad = False
                    break
                for p in (ch["ids"][0], ch["ids"][-1]):
                    if all(np.linalg.norm(pos[p] - q) > size for q in corners):
                        corners.append(pos[p])
            if not bad or len(corners) >= 3:
                bad = False
                break
        if not bad:
            continue
        shared = {}
        for items in f["loops"]:
            for c, _fwd in items:
                ch = found["chains"][c]
                other = ch["faces"][1] if ch["faces"][0] == r else ch["faces"][0]
                shared[other] = shared.get(other, 0) + len(ch["edges"])
        shared.pop(r, None)
        if shared:
            out[r] = max(shared, key=shared.get)
    return out


def _outline_once(mesh, region, models, tol):
    """The solid's faces and the edges between them, worked out from the regions:
    {"faces": [...], "chains": [...], "points": positions, "stats": {...}}. A face:
    {"model", "sense", "exact", "loops": [[(chain, forward), ...], ...]} (the first loop
    the outer one for a flat face). A chain: the edge between two faces, from one corner to
    the next (or a closed loop): "line", "circle" (an arc between its ends, or whole), "spline"
    (through points on both surfaces) or "poly" (straight pieces along the mesh's edges, where
    a face is a single triangle)."""
    F = mesh.F
    flist = [tuple(f) for f in F.tolist()]
    region = np.asarray(region).copy()
    models = list(models)
    # every region gets a surface: a flat atom left alone its own plane (exact when it is more
    # than one triangle: a CAD mesh's flat face), a single triangle stays a triangle
    rounds = 0
    while True:
        members = {}
        for i, r in enumerate(region.tolist()):
            members.setdefault(r, []).append(i)
        loops_of = {}
        broken = []
        for r, ms in members.items():
            loops = convert.region_loops(flist, ms) if len(ms) > 1 else [list(flist[ms[0]])]
            if loops is None or not loops:
                broken.append(r)
            loops_of[r] = loops
        if not broken:
            break
        # a region whose outline touches itself at a point: the triangles of that region round
        # the point become triangles of their own (all of them when that does not help)
        for r in broken:
            pinch = _pinch_points(flist, members[r])
            split = [i for i in members[r] if pinch & set(flist[i])] if pinch else []
            if not split or len(split) == len(members[r]) or rounds > 4:
                split = members[r]
            for i in split:
                region[i] = len(models)
                models.append(None)
        rounds += 1
    faces = {}
    for r, ms in members.items():
        info = models[r] if r < len(models) else None
        if info is not None:
            faces[r] = {"model": info["model"], "sense": info["sense"], "exact": True}
        else:
            pts = mesh.P[np.unique(F[ms].ravel())]
            plane = fit_plane(pts, mesh.normal[ms])
            faces[r] = {"model": plane, "sense": 1.0, "exact": len(ms) >= 2}
    # which facet has each directed edge
    owner = {}
    for i, (a, b, c) in enumerate(flist):
        owner[(a, b)] = i
        owner[(b, c)] = i
        owner[(c, a)] = i
    exact_regions_at = {}
    loose_points = set()  # points of single triangles (left as triangles)
    for i, (a, b, c) in enumerate(flist):
        r = int(region[i])
        if faces[r]["exact"]:
            for p in (a, b, c):
                exact_regions_at.setdefault(p, set()).add(r)
        if not faces[r]["exact"] or faces[r]["model"].kind == "bspline":
            # (a free-form patch's outline stays on the mesh's points: two patches of one
            # smooth surface meet nearly tangent, and points pushed onto both wander)
            loose_points.update((a, b, c))
    chains = []
    chain_of = {}  # directed edge -> (chain, forward)
    for r in sorted(members):
        face_loops = []
        for loop in loops_of[r]:
            n = len(loop)
            try:
                nb = [int(region[owner[(loop[(k + 1) % n], loop[k])]]) for k in range(n)]
            except KeyError:
                raise OutlineError("the mesh is not closed")  # no-tr
            corners = [k for k in range(n) if nb[k - 1] != nb[k]]
            runs = []
            if not corners:
                runs.append((0, n, True))
            else:
                for j, k in enumerate(corners):
                    nxt = corners[(j + 1) % len(corners)]
                    length = (nxt - k) % n or n
                    runs.append((k, length, False))
            items = []
            for k, length, closed in runs:
                edges = [(loop[(k + i) % n], loop[(k + i + 1) % n]) for i in range(length)]
                rev = (edges[0][1], edges[0][0])
                if rev in chain_of:
                    c, fwd = chain_of[rev]
                    ch = chains[c]
                    if len(ch["edges"]) != len(edges) or any(
                        chain_of.get((b, a)) != (c, fwd) for a, b in edges
                    ):
                        raise OutlineError("two faces see their shared edge differently")  # no-tr
                    items.append((c, not fwd))
                    continue
                c = len(chains)
                chains.append(
                    {
                        "faces": (r, nb[k]),
                        "edges": edges,
                        "ids": [a for a, _b in edges] + ([] if closed else [edges[-1][1]]),
                        "closed": closed,
                    }
                )
                for e in edges:
                    chain_of[e] = (c, True)
                items.append((c, True))
            face_loops.append(items)
        faces[r]["loops"] = face_loops
        faces[r]["outline"] = loops_of[r]
    # where the outline's points go: onto every fitted surface they lie on
    pos = mesh.P.copy()
    groups = {}
    for p, rs in exact_regions_at.items():
        if p in loose_points and (len(rs) > 1 or any(faces[r]["model"].kind == "bspline" for r in rs)):
            # a triangle's corner where two fitted surfaces meet stays where the mesh has it:
            # moved onto their meeting line, the triangles round it would fold to nothing
            continue
        groups.setdefault(tuple(sorted(rs)), []).append(p)
    # (a point does not go further than a few tolerances or a triangle's size: where two
    # surfaces meet almost tangent their meeting point is ill-defined along the touch, and a
    # noisy scan's corner was once moved 7 m off, spoiling a whole loop of edges)
    reach = max(5.0 * tol, 2.0 * math.sqrt(2.0 * float(np.median(mesh.area)))) if len(mesh.area) else 5.0 * tol
    for rs, pts in groups.items():
        idx = np.array(pts)
        moved = settle([faces[r]["model"] for r in rs], mesh.P[idx])
        far = np.linalg.norm(moved - mesh.P[idx], axis=1) > reach
        if far.any() and len(rs) > 1:
            # onto the one surface nearest instead (its foot is always near)
            for k in np.nonzero(far)[0]:
                best = min(rs, key=lambda r: abs(float(faces[r]["model"].distance(mesh.P[idx[k]][None])[0])))
                moved[k] = settle([faces[best]["model"]], mesh.P[idx[k]])[0]
            far = np.linalg.norm(moved - mesh.P[idx], axis=1) > reach
        moved[far] = mesh.P[idx][far]
        pos[idx] = moved
    stats = {"lines": 0, "circles": 0, "splines": 0, "poly": 0, "loose": 0}
    for ch in chains:
        ra, rb = ch["faces"]
        ids = ch["ids"]
        X = pos[ids]
        free_form = "bspline" in (faces[ra]["model"].kind, faces[rb]["model"].kind)
        if faces[ra]["exact"] and faces[rb]["exact"] and not free_form:
            mA, mB = faces[ra]["model"], faces[rb]["model"]
            curve = special_curve(mA, mB, X, tol)
            miss = max(
                float(np.abs(mA.distance(X)).max()), float(np.abs(mB.distance(X)).max())
            )
            if curve is not None:
                ch.update(curve)
                stats["lines" if curve["kind"] == "line" else "circles"] += 1
            elif miss <= tol:
                ch["kind"] = "spline"
                stats["splines"] += 1
            else:
                ch["kind"] = "poly"
                stats["loose"] += 1
        else:
            ch["kind"] = "poly"
            stats["poly"] += 1
        ch["points"] = X
    _corners_on_curves(chains, pos, loose_points)
    for ch in chains:
        ch["points"] = pos[ch["ids"]]
    stats["faces"] = len(faces)
    stats["exact_faces"] = sum(1 for f in faces.values() if f["exact"])
    return {"faces": faces, "chains": chains, "points": pos, "stats": stats, "region": region}


def _on_curve(ch, p):
    if ch["kind"] == "line":
        d = ch["dir"]
        return ch["point"] + float((p - ch["point"]) @ d) * d
    c, n = ch["center"], ch["normal"]
    v = (p - c) - float((p - c) @ n) * n
    size = np.linalg.norm(v)
    if size <= 1e-300:
        return p
    return c + ch["radius"] * v / size


def _corners_on_curves(chains, pos, keep=()):
    """Each corner moved onto the lines and circles that end there (their crossing point:
    alternating projections), so a line and an arc meet exactly at their common end."""
    ends = {}
    for ch in chains:
        if ch.get("kind") not in ("line", "circle") or ch["closed"]:
            continue
        for p in (ch["ids"][0], ch["ids"][-1]):
            ends.setdefault(p, []).append(ch)
    for p, curves in ends.items():
        if p in keep:
            continue
        x = pos[p].copy()
        for _ in range(200):
            nxt = np.mean([_on_curve(ch, x) for ch in curves], axis=0)
            step = float(np.linalg.norm(nxt - x))
            x = nxt
            if step < 1e-13 * (1.0 + float(np.abs(x).max())):
                break
        pos[p] = x


def volume_allowance(mesh, found, tol, volume):
    """How far (mm^3) the fitted solid's volume may be from the mesh's: each round face's
    triangles cut inside (or stand outside) the true surface by up to their sag (the
    furthest a triangle's centre or edge middle is from the surface), over its area; a noisy
    mesh's faces lie within the tolerance of their surfaces; plus a ten-thousandth."""
    F, P = mesh.F, mesh.P
    region = found["region"]
    total = 1e-4 * abs(volume) + 1e-9
    total += 0.25 * tol * float(mesh.area.sum())
    for r, face in found["faces"].items():
        model = face["model"]
        if isinstance(model, Plane) or not face["exact"]:
            continue
        facets = np.nonzero(region == r)[0]
        if not len(facets):
            continue
        tri = F[facets]
        probes = [mesh.centroid[facets]] + [
            (P[tri[:, i]] + P[tri[:, (i + 1) % 3]]) / 2.0 for i in range(3)
        ]
        sag = max(float(np.abs(model.distance(x)).max()) for x in probes)
        total += 1.5 * sag * float(mesh.area[facets].sum())
    return total


def demote(region, models, bad):
    """The regions `bad` given back as their triangles (each its own flat face): (region,
    models). The other regions keep their fitted surfaces; outline() then joins the
    triangles to them along edges whose ends lie on those surfaces."""
    region = np.asarray(region).copy()
    models = list(models)
    for r in bad:
        for i in np.nonzero(region == r)[0].tolist():
            region[i] = len(models)
            models.append(None)
        if r < len(models):
            models[r] = None
    return region, models


def volume_suspects(mesh, found):
    """The round regions, the one whose fitted surface lies furthest (in volume) from its
    triangles first: sum of area times the signed distance of each triangle's centre."""
    region = found["region"]
    out = []
    for r, face in found["faces"].items():
        model = face["model"]
        if isinstance(model, Plane) or not face["exact"]:
            continue
        facets = np.nonzero(region == r)[0]
        if not len(facets):
            continue
        d = model.distance(mesh.centroid[facets]) * face["sense"]
        out.append((abs(float((d * mesh.area[facets]).sum())), r))
    return [r for _v, r in sorted(out, reverse=True)]


def outline_shift(mesh, found):
    """{region: the area (mm2) its outline swept from where the mesh has it to the curve the
    two surfaces meet along}. A noisy scan leaves the border of a fillet anywhere in the band
    where it runs into the flat face; the true line lies up to a millimetre off, and the
    faces on both sides are that much bigger or smaller than their triangles."""
    out = {}
    for ch in found["chains"]:
        if ch.get("kind") not in ("line", "circle"):
            continue
        X = mesh.P[ch["ids"]]
        off = np.array([np.linalg.norm(_on_curve(ch, x) - x) for x in X])
        ring = np.vstack([X, X[:1]]) if ch["closed"] else X
        on = np.array([_on_curve(ch, x) for x in ring])
        swept = float(off.mean()) * float(np.linalg.norm(np.diff(on, axis=0), axis=1).sum())
        for r in ch["faces"]:
            out[r] = out.get(r, 0.0) + swept
    return out


def region_areas(mesh, found):
    """{region: the area of its triangles}."""
    region = found["region"]
    sums = np.bincount(region, weights=mesh.area, minlength=int(region.max()) + 1)
    return {r: float(sums[r]) for r in found["faces"] if r < len(sums)}


def roughness(points, facets):
    """How rough (noisy) a mesh is, 0 (a CAD export) to 1 (a scan whose noise is a fiftieth
    of its edges) and more (fine triangles: from 4.2 Convert Mesh cleans it first,
    mesh_ai_core.is_scan): noise() over the typical edge. Quick (no regions are worked out):
    the AI's time estimate of a conversion uses it."""
    P = np.asarray(points, float).reshape(-1, 3)
    F = np.asarray(facets, int).reshape(-1, 3)
    if len(F) < 4:
        return 0.0
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    cross = np.cross(b - a, c - a)
    size = np.linalg.norm(cross, axis=1)

    class _Light:
        pass

    light = _Light()
    light.P, light.F = P, F
    light.area = size / 2.0
    light.normal = cross / np.maximum(size, 1e-300)[:, None]
    edge = float(np.median(np.linalg.norm(b - a, axis=1)))
    if edge <= 0:
        return 0.0
    return float(noise(light) / edge / 0.02)


def chord_slack(found):
    """{region: area}: how much a face's true area may differ from its triangles' along its
    round edges (each mesh edge a chord of the circle: the sliver between chord and arc,
    two thirds of chord times sag). A hole's floor meshed with ten edges is 5 % short."""
    out = {}
    pos = found["points"]
    for ch in found["chains"]:
        if ch.get("kind") != "circle":
            continue
        r = float(ch["radius"])
        ids = list(ch["ids"]) + ([ch["ids"][0]] if ch["closed"] else [])
        total = 0.0
        for a, b in zip(ids, ids[1:]):
            c = float(np.linalg.norm(pos[a] - pos[b]))
            if c < 2 * r:
                total += (2.0 / 3.0) * c * (r - math.sqrt(r * r - c * c / 4.0))
        for face in ch["faces"]:
            out[face] = out.get(face, 0.0) + total
    return out
