# SPDX-License-Identifier: LGPL-2.1-or-later
"""Convert Mesh, Organic: the free-form areas of a mesh become smooth B-spline surfaces (no
FreeCAD: numpy only, unit tested; mesh_fit.py builds the faces). Fusion's Organic method (a
Fusion extension) fits a T-spline body to a scan; Fission 180 fits B-spline patches instead:
the flat and round areas are fitted as Prismatic does (planes, cylinders, cones, spheres,
tori), and what is left (the triangles no such surface fits) is cut into smooth patches:

  1. the left triangles joined across their edges where they meet at less than SOFT degrees;
  2. a patch must see all its triangles from one side (each facing within 78 degrees of the
     patch's mean direction: it is then a height field over its plane); one that does not is
     split in two by the way its triangles face, again until it does (or is too small);
  3. each patch: its points' heights over its plane fitted by a uniform cubic B-spline
     surface (least squares, a little smoothing), the control grid finer until every point
     lies within the tolerance (or the grid's limit: then the patch stays triangles).

A patch is a Model (mesh_fit_core) like the others, so the outlines, the edges between it
and its neighbours (curves through points on both) and the checks are the same."""

import math

import numpy as np

from . import mesh_fit_core as fc

SOFT = 45.0  # degrees between neighbouring triangles of one smooth patch
FACING = 78.0  # degrees: the most a patch's triangle may turn from the patch's direction
MIN_TRIANGLES = 12  # fewer left together stay triangles
MAX_SPANS = 40  # control grid of a patch, spans per direction at most
MARGIN = 0.03  # of the patch's size: how far the surface reaches past its points
SMOOTH = 1e-4  # smoothing weight (of the bending of the control grid), relative


def _cubic(t):
    """The four uniform cubic B-spline weights and their derivatives at t in [0, 1)."""
    t2, t3 = t * t, t * t * t
    w = np.stack(
        [(1 - t) ** 3, 3 * t3 - 6 * t2 + 4, -3 * t3 + 3 * t2 + 3 * t + 1, t3], axis=-1
    ) / 6.0
    d = np.stack([-3 * (1 - t) ** 2, 9 * t2 - 12 * t, -9 * t2 + 6 * t + 3, 3 * t2], axis=-1) / 6.0
    return w, d


class Patch(fc.Model):
    """A height field over a plane: origin, axes e1, e2 (in the plane), n (up); a uniform
    cubic B-spline over [u0, u0 + su * hu] x [v0, v0 + sv * hv] with (su + 3) x (sv + 3)
    control heights. distance(): the height difference over the slope (near the surface it
    is the distance); normal(): the surface's normal, facing up."""

    kind, rank = "bspline", 4

    def __init__(self, origin, e1, e2, n, u0, v0, hu, hv, heights):
        self.origin = np.asarray(origin, float)
        self.e1, self.e2, self.n = (np.asarray(x, float) for x in (e1, e2, n))
        self.u0, self.v0, self.hu, self.hv = float(u0), float(v0), float(hu), float(hv)
        self.heights = np.asarray(heights, float)

    @property
    def spans(self):
        return self.heights.shape[0] - 3, self.heights.shape[1] - 3

    def _local(self, X):
        rel = np.atleast_2d(X) - self.origin
        return rel @ self.e1, rel @ self.e2, rel @ self.n

    def _eval(self, u, v):
        su, sv = self.spans
        fu = np.clip((u - self.u0) / self.hu, 0.0, su - 1e-12)
        fv = np.clip((v - self.v0) / self.hv, 0.0, sv - 1e-12)
        iu, iv = np.floor(fu).astype(int), np.floor(fv).astype(int)
        wu, du = _cubic(fu - iu)
        wv, dv = _cubic(fv - iv)
        h = np.zeros(len(u))
        hu_ = np.zeros(len(u))
        hv_ = np.zeros(len(u))
        for a in range(4):
            for b in range(4):
                c = self.heights[iu + a, iv + b]
                h += wu[:, a] * wv[:, b] * c
                hu_ += du[:, a] * wv[:, b] * c
                hv_ += wu[:, a] * dv[:, b] * c
        return h, hu_ / self.hu, hv_ / self.hv

    def distance(self, X):
        u, v, z = self._local(X)
        h, gu, gv = self._eval(u, v)
        return (z - h) / np.sqrt(1.0 + gu * gu + gv * gv)

    def normal(self, X):
        u, v, _z = self._local(X)
        _h, gu, gv = self._eval(u, v)
        n = self.n[None, :] - gu[:, None] * self.e1[None, :] - gv[:, None] * self.e2[None, :]
        return n / np.linalg.norm(n, axis=1)[:, None]

    def poles(self):
        """The 3D control points (a grid, u first): the B-spline surface with uniform knots
        (each once) over the patch's rectangle is this height field exactly (a uniform cubic
        B-spline reproduces straight lines, so the in-plane positions are the control
        points' own, one span apart, starting a span before the rectangle)."""
        ku, kv = self.heights.shape
        out = np.empty((ku, kv, 3))
        for i in range(ku):
            for j in range(kv):
                u = self.u0 + (i - 1) * self.hu
                v = self.v0 + (j - 1) * self.hv
                out[i, j] = self.origin + u * self.e1 + v * self.e2 + self.heights[i, j] * self.n
        return out

    def knots(self):
        """(u knots, v knots): uniform, each once, three spans past each end."""
        ku, kv = self.heights.shape
        uk = [self.u0 + (i - 3) * self.hu for i in range(ku + 4)]
        vk = [self.v0 + (j - 3) * self.hv for j in range(kv + 4)]
        return uk, vk

    def describe(self):
        su, sv = self.spans
        return {"kind": "bspline", "spans": [su, sv], "origin": fc._plain(self.origin)}


def fit_patch(X, up, tol, max_spans=MAX_SPANS):
    """The Patch of points X seen from `up` within tol (mm) of all of them, or None."""
    X = np.asarray(X, float)
    if len(X) < 16:
        return None
    n = fc._unit(up)
    e1, e2 = fc._basis(n)
    origin = X.mean(axis=0)
    rel = X - origin
    u, v, z = rel @ e1, rel @ e2, rel @ n
    # a margin round the points: the face's edges, moved onto its neighbours' surfaces, may
    # lie a little outside the points, and must still be on the surface
    pad = MARGIN * (np.ptp(u) + np.ptp(v)) + 1e-9
    umin, vmin = u.min() - pad, v.min() - pad
    width, height = np.ptp(u) + 2 * pad, np.ptp(v) + 2 * pad
    base = max(2, int(math.sqrt(len(X) / 12.0)))
    spans = base
    while True:
        aspect = width / max(height, 1e-12)
        su = int(min(max_spans, max(1, round(spans * math.sqrt(aspect)))))
        sv = int(min(max_spans, max(1, round(spans / math.sqrt(aspect)))))
        patch = _solve(u, v, z, umin, vmin, width / su, height / sv, su, sv)
        if patch is not None:
            p = Patch(origin, e1, e2, n, patch[0], patch[1], patch[2], patch[3], patch[4])
            worst = float(np.abs(p.distance(X)).max())
            if worst <= tol:
                return p
        if su >= max_spans and sv >= max_spans:
            return None
        if su * sv * 16 > len(X) * 4:
            return None  # (more control points than the points can hold)
        spans = int(spans * 1.5) + 1


def _solve(u, v, z, u0, v0, hu, hv, su, sv):
    """Least squares control heights: (u0, v0, hu, hv, heights) or None."""
    ku, kv = su + 3, sv + 3
    fu = np.clip((u - u0) / hu, 0.0, su - 1e-12)
    fv = np.clip((v - v0) / hv, 0.0, sv - 1e-12)
    iu, iv = np.floor(fu).astype(int), np.floor(fv).astype(int)
    wu, _ = _cubic(fu - iu)
    wv, _ = _cubic(fv - iv)
    size = ku * kv
    M = np.zeros((size, size))
    rhs = np.zeros(size)
    idx = np.empty((len(u), 16), int)
    w = np.empty((len(u), 16))
    k = 0
    for a in range(4):
        for b in range(4):
            idx[:, k] = (iu + a) * kv + (iv + b)
            w[:, k] = wu[:, a] * wv[:, b]
            k += 1
    for start in range(0, len(u), 20000):
        I = idx[start : start + 20000]
        W = w[start : start + 20000]
        np.add.at(M, (I[:, :, None], I[:, None, :]), W[:, :, None] * W[:, None, :])
        np.add.at(rhs, I, W * z[start : start + 20000, None])
    # a little smoothing: second differences of the control grid along u and v
    lam = SMOOTH * max(len(u), 1) / size
    D = []
    for i in range(ku):
        for j in range(kv):
            if 0 < i < ku - 1:
                D.append(((i - 1) * kv + j, i * kv + j, (i + 1) * kv + j))
            if 0 < j < kv - 1:
                D.append((i * kv + j - 1, i * kv + j, i * kv + j + 1))
    for a, b, c in D:
        for p, wp in ((a, 1.0), (b, -2.0), (c, 1.0)):
            for q, wq in ((a, 1.0), (b, -2.0), (c, 1.0)):
                M[p, q] += lam * wp * wq
    M[np.diag_indices(size)] += 1e-12 * (np.trace(M) / size + 1.0)
    try:
        heights = np.linalg.solve(M, rhs)
    except np.linalg.LinAlgError:
        return None
    return u0, v0, hu, hv, heights.reshape(ku, kv)


# -- which triangles make a patch ----------------------------------------------------------------
def _components(mesh, facets):
    """Connected groups of `facets` across edges where they meet at less than SOFT."""
    inside = set(int(f) for f in facets)
    limit = math.cos(math.radians(SOFT))
    seen = set()
    out = []
    for f in sorted(inside):
        if f in seen:
            continue
        group = [f]
        seen.add(f)
        todo = [f]
        while todo:
            g = todo.pop()
            for h in mesh.facet_neighbours[g]:
                if h in inside and h not in seen and float(mesh.normal[g] @ mesh.normal[h]) >= limit:
                    seen.add(h)
                    group.append(h)
                    todo.append(h)
        out.append(np.array(group))
    return out


def _split(mesh, group):
    """A group cut in two by the way its triangles face (two means), each part connected."""
    N = mesh.normal[group] * mesh.area[group][:, None]
    nn = mesh.normal[group]
    a = int(np.argmin(nn @ fc._unit(N.sum(axis=0))))
    b = int(np.argmin(nn @ nn[a]))
    ca, cb = nn[a].copy(), nn[b].copy()
    for _ in range(10):
        side = (nn @ ca) >= (nn @ cb)
        if side.all() or not side.any():
            return [group]
        ca = fc._unit((nn[side] * mesh.area[group][side][:, None]).sum(axis=0))
        cb = fc._unit((nn[~side] * mesh.area[group][~side][:, None]).sum(axis=0))
    parts = []
    for half in (group[side], group[~side]):
        parts.extend(_components(mesh, half))
    return parts


def _faces_one_way(mesh, group):
    up = fc._unit((mesh.normal[group] * mesh.area[group][:, None]).sum(axis=0))
    if not np.any(up):
        return None
    if float((mesh.normal[group] @ up).min()) < math.cos(math.radians(FACING)):
        return None
    return up


def patches(mesh, region, models, tol, progress=None):
    """Organic: the triangles no surface was fitted to (models None) become B-spline patches
    where they are smooth: (region, models), the patches added as regions with
    {"model": Patch, "sense": 1, "kind": "bspline"}."""
    region = np.asarray(region).copy()
    models = list(models)
    left = np.nonzero([models[r] is None for r in region.tolist()])[0]
    if not len(left):
        return region, models
    fit_tol = max(1.5 * tol, 1e-4 * mesh.diag)
    todo = [g for g in _components(mesh, left) if len(g) >= MIN_TRIANGLES]
    done = 0
    while todo:
        group = todo.pop()
        done += 1
        if progress is not None and done % 10 == 0 and progress(0.86) is False:
            raise fc.Cancelled("Convert Mesh was cancelled")  # no-tr
        up = _faces_one_way(mesh, group)
        patch = None
        if up is not None:
            pts = np.unique(mesh.F[group].ravel())
            patch = fit_patch(mesh.P[pts], up, fit_tol)
        if patch is None:
            parts = _split(mesh, group)
            if len(parts) > 1:
                todo.extend(p for p in parts if len(p) >= MIN_TRIANGLES)
            continue
        number = len(models)
        models.append({"model": patch, "sense": 1.0, "kind": "bspline"})
        region[group] = number
    return region, models
