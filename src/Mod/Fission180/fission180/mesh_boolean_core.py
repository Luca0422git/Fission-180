# SPDX-License-Identifier: LGPL-2.1-or-later
"""Join / Cut / Intersect of two closed triangle meshes, exactly (MESH > Combine).

No FreeCAD, no Qt: numpy and the standard library only (unit tested without FreeCAD,
test_mesh_boolean_core.py). FreeCAD's own mesh booleans (MeshCore) crash on faces that lie
in one plane and leave holes on big round bodies; the solids way (OpenCASCADE) is exact but
takes 21 s at 18,000 faces. This one is exact and takes seconds:

1. Every coordinate is turned into a whole number (the meshes' points are binary fractions:
   multiplied by one power of two they all become integers, nothing is rounded), so every
   test below ("which side of this plane", "which way round") is computed exactly with
   Python's integers. Ordinary floating point decides first and the exact sum is only done
   when the floating-point answer is too close to call.
2. Facets of no area (corners in a line) are taken out first: the facet across their
   longest side is split at their middle corner, so the body stays closed.
3. Pairs of triangles whose boxes meet are found on a grid (numpy): one of each body, and two
   of one body that share no edge (a body that cuts itself, or two shells that touch); most
   are dropped by plane-side and view tests, and each pair left is intersected: a segment
   where the two cross, or, for triangles in one plane, the other's edges inside each. Every
   new point is an edge meeting a plane (or a line): a fraction of integers, kept exact and
   looked up by its value, so the same point found from both sides is one point. Where two
   cut lines cross inside a triangle (three surfaces meet) that point is made too and goes
   into the three triangles.
4. Each triangle that was cut is split along its segments (a constrained triangulation in
   its own plane: points inserted, segments forced in by flipping edges, then Delaunay flips
   against slivers), and each mesh edge gets the same new points on both of its triangles,
   so nothing opens between them.
5. Every piece lies between two places; what matters is each body's winding number in front
   of it and behind it (the "stack": the piece's own triangle and those of either body in
   its plane over it; behind = in front + how many of each body it crosses, facing which
   way). A place is inside a body where its winding number is above 0, so a body that
   overlaps itself counts once and its inner walls go. A piece is kept where the result is
   inside on one side only (facing out), once per stack. Pieces between cut lines (where
   surfaces cross) with the same stack are one group, decided once: by generalized winding
   numbers when there are few groups and the point is clearly away from every surface,
   else by exact rays (signed crossings), all groups at once through a grid of the
   triangles seen along the ray.
6. The result is checked: every edge must have as many triangles going one way as the other
   (a closed body). Anything else raises BooleanError and Combine tries another way.

The surfaces away from the cut keep their triangles and points exactly; the new points are
rounded to the nearest float only at the end. Spec: docs/fission180/parity/mesh.md, Separate, Combine."""

import math
from collections import deque
from fractions import Fraction

import numpy as np
from .i18n import tr

OPERATIONS = ("Join", "Cut", "Intersect")

WINDING_GROUPS = 64  # more groups of pieces than this are told inside or outside by rays


def _inside(operation, winding):
    """Whether a place with these winding numbers (target, tool) is inside the result: a
    place is inside a body where its winding number is above 0 (a body that overlaps itself
    counts once)."""
    a, b = winding[0] > 0, winding[1] > 0
    if operation == "Join":
        return a or b
    if operation == "Intersect":
        return a and b
    return a and not b


class BooleanError(Exception):
    """This way cannot combine these bodies (the caller tries another); the text says why."""


class Cancelled(Exception):
    """Cancel was pressed while the bodies were being combined."""


def signed_volume(points, facets):
    p = np.asarray(points, dtype=float).reshape(-1, 3)
    f = np.asarray(facets, dtype=np.int64).reshape(-1, 3)
    if not len(f):
        return 0.0
    centre = p.mean(axis=0)
    a, b, c = p[f[:, 0]] - centre, p[f[:, 1]] - centre, p[f[:, 2]] - centre
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def is_closed(facets):
    """Every edge has as many facets going one way as the other (closed, maybe touching
    itself along an edge, as two boxes joined along an edge do)."""
    f = np.asarray(facets, dtype=np.int64).reshape(-1, 3)
    if not len(f):
        return True
    u = f.reshape(-1)
    v = np.roll(f, -1, axis=1).reshape(-1)
    big = int(max(u.max(), v.max())) + 1
    forward = np.minimum(u, v) * big + np.maximum(u, v)
    way = np.where(u < v, 1, -1)
    order = np.argsort(forward, kind="stable")
    keys, starts = np.unique(forward[order], return_index=True)
    sums = np.add.reduceat(way[order], starts)
    return bool(np.all(sums == 0)) and not bool(np.any(u == v))


def boolean(points_a, facets_a, points_b, facets_b, operation, progress=None):
    """Join / Cut / Intersect of closed mesh A (the target) with closed mesh B (the tool):
    (points, facets), facets counter-clockwise seen from outside. `progress(fraction)` is
    called now and then; it may raise Cancelled. Raises BooleanError when this way cannot."""
    if operation not in OPERATIONS:
        raise ValueError(tr("unknown operation {operation}", operation="%r" % (operation,),))
    return _Engine(points_a, facets_a, points_b, facets_b, operation, progress).run()


def cut_part(points, facets, points_b, facets_b, winding, progress=None):
    """Cut where A is only a part of a big closed mesh: the triangles near the tool and all their
    neighbours, facing out. `winding(points)`: how often the whole of A goes round each of some points on the
    tool (whole numbers), and for each whether that is sure. (points, facets), open at the same edges as the part
    was. Raises BooleanError also where the part cuts itself."""
    return _Engine(points, facets, points_b, facets_b, "Cut", progress, winding).run()


def untangle(points, facets, progress=None):
    """A closed mesh that cuts itself (shells that cross or touch, a surface through
    itself) as the one body it encloses: (points, facets) of its outer surface, or None
    when it does not cut itself (nothing to change). Raises BooleanError when this way
    cannot."""
    p = np.asarray(points, dtype=float).reshape(-1, 3)
    if not len(p):
        raise BooleanError(tr("a body has no faces"))
    lo, hi = p.min(axis=0), p.max(axis=0)
    span = float((hi - lo).max()) or 1.0
    # a small tetrahedron well away from the body, joined: the body's own crossings are
    # worked out on the way, and the tetrahedron is taken off again
    step = 2.0 ** math.ceil(math.log2(span))
    corner = np.floor(hi / step) * step + 4 * step
    tetra = corner + step * np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=float)
    tetra_facets = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]
    engine = _Engine(p, facets, tetra, tetra_facets, "Join", progress)
    out_points, out_facets = engine.run()
    if not engine.crossed[0]:
        return None
    far = np.all(out_points >= corner - 0.5 * step, axis=1)
    keep = ~np.all(far[out_facets], axis=1)
    out_facets = out_facets[keep]
    used, inverse = np.unique(out_facets.reshape(-1), return_inverse=True)
    return out_points[used], inverse.reshape(-1, 3)


# ----------------------------------------------------------------------------- exact numbers
def _scale_exponent(values):
    """k such that every value times 2**k is a whole number."""
    v = np.asarray(values, dtype=float).reshape(-1)
    v = v[v != 0]
    if not v.size:
        return 0
    if not np.all(np.isfinite(v)):
        raise BooleanError(tr("a body has a point at infinity"))
    mant, expo = np.frexp(np.abs(v))
    whole = (mant * 2.0**53).astype(np.int64)  # exact: 53 bits
    low = whole & -whole
    zeros = np.round(np.log2(low.astype(float))).astype(np.int64)
    return max(0, int(np.max(53 - expo.astype(np.int64) - zeros)))


def _norm(x, y, z, w):
    """A point x/w, y/w, z/w (integers) in its one exact form (w > 0, no common factor)."""
    if w < 0:
        x, y, z, w = -x, -y, -z, -w
    g = math.gcd(math.gcd(x, y), math.gcd(z, w))
    if g > 1:
        x, y, z, w = x // g, y // g, z // g, w // g
    return (x, y, z, w)


_EPS = 2.0**-52


class _Engine:
    def __init__(self, pa, fa, pb, fb, operation, progress, around=None):
        pa = np.asarray(pa, dtype=float).reshape(-1, 3)
        pb = np.asarray(pb, dtype=float).reshape(-1, 3)
        fa = np.asarray(fa, dtype=np.int64).reshape(-1, 3)
        fb = np.asarray(fb, dtype=np.int64).reshape(-1, 3)
        if not len(fa) or not len(fb):
            raise BooleanError(tr("a body has no faces"))
        self.around = around  # (cut_part: A is open, this is the winding number of the whole of it)
        whole_a = around is None
        if (whole_a and not is_closed(fa)) or not is_closed(fb):
            raise BooleanError(tr("a body is not closed"))
        # outward facing (a body turned inside out would swap inside and outside)
        if whole_a and signed_volume(pa, fa) < 0:
            fa = fa[:, ::-1].copy()
        if signed_volume(pb, fb) < 0:
            fb = fb[:, ::-1].copy()
        self.operation = operation
        self.progress = progress
        self.ma = len(fa)
        self.P = np.vstack([pa, pb])
        self.F = np.vstack([fa, fb + len(pa)])
        self.k = _scale_exponent(self.P)
        # points: one id per exact point; originals first
        self.keys = {}
        self.hom = []  # id -> (X, Y, Z, W), W > 0
        scaled = np.ldexp(self.P, self.k)
        vid = []
        for x, y, z in scaled.tolist():
            vid.append(self._point((int(x), int(y), int(z), 1)))
        self.vid = vid  # input vertex -> point id
        self.T = [tuple(vid[i] for i in f) for f in self.F.tolist()]  # triangles by point id
        # a facet with two corners in one place (two points of one value) encloses nothing:
        # left out (the body stays closed without it)
        whole = [not (t[0] == t[1] or t[1] == t[2] or t[0] == t[2]) for t in self.T]
        parts = [
            [t for t, w in zip(self.T[: self.ma], whole[: self.ma]) if w],
            [t for t, w in zip(self.T[self.ma :], whole[self.ma :]) if w],
        ]
        for number, part in enumerate(parts):
            if not part or (whole_a or number) and not is_closed(np.array(part, dtype=np.int64)):
                raise BooleanError(tr("a body is not closed"))
        # facets of no area (corners in a line): the facet across their longest side is
        # split at the middle corner instead, so they go and the body stays closed
        parts = [self._unflatten(part) for part in parts]
        self.ma = len(parts[0])
        self.T = parts[0] + parts[1]
        if whole_a and not is_closed(np.array(self.T, dtype=np.int64)):
            raise BooleanError(tr("a body is not closed"))
        self.border = set() if whole_a else _open_edges(parts[0])
        self.F = np.array(self.T, dtype=np.int64)  # (point numbers from here on)
        self.P = self._floats()
        self._planes = {}
        self.cons = {}  # triangle -> [(p, q, cut)] segments to keep as edges (cut: where
        # two surfaces cross, not an edge of a triangle in the same plane)
        self.copl = {}  # triangle -> [triangles in its plane that overlap it]
        self.crossed = [False, False]  # a mesh cuts itself (or overlaps itself in a plane)
        self.on_edge = {}  # (mesh, lo id, hi id) -> {point ids on that edge}
        self.extra = {}  # triangle -> {points inside it where two of its cut lines cross}
        self._last = 0.0

    # -- bookkeeping --------------------------------------------------------------------
    def _tick(self, fraction):
        if self.progress is not None:
            self.progress(max(0.0, min(1.0, fraction)))

    def _point(self, h):
        key = _norm(*h)
        found = self.keys.get(key)
        if found is None:
            found = len(self.hom)
            self.keys[key] = found
            self.hom.append(key)
        return found

    def _mesh(self, t):
        return 0 if t < self.ma else 1

    def _plane(self, t):
        found = self._planes.get(t)
        if found is None:
            a, b, c = (self.hom[i] for i in self.T[t])
            ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            if nx == 0 and ny == 0 and nz == 0:
                raise BooleanError(tr("a body has a facet of no area (its corners in a line)"))
            found = (nx, ny, nz, nx * a[0] + ny * a[1] + nz * a[2])
            self._planes[t] = found
        return found

    def _flat(self, t):
        a, b, c = (self.hom[p] for p in t)
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        return uy * vz == uz * vy and uz * vx == ux * vz and ux * vy == uy * vx

    def _unflatten(self, tris):
        """The facets with their corners in a line removed: (x, y, m), m between x and y,
        and the facet across x-y, (y, x, w), become (y, m, w) and (m, x, w); the same edges
        are left open, nothing moves."""
        for _round in range(64):
            flat = [i for i, t in enumerate(tris) if self._flat(t)]
            if not flat:
                return tris
            tris = list(tris)
            alive = [True] * len(tris)
            edge = {}
            for i, t in enumerate(tris):
                for k in range(3):
                    edge[(t[k], t[(k + 1) % 3])] = i
            for i in flat:
                if not alive[i]:
                    continue
                x, y, mid = self._ends(tris[i])
                j = edge.get((y, x))
                if j is None or j == i or not alive[j]:
                    continue
                w = [p for p in tris[j] if p != x and p != y]
                if len(w) != 1:
                    continue
                alive[i] = alive[j] = False
                for new in ((y, mid, w[0]), (mid, x, w[0])):
                    if len(set(new)) == 3:
                        tris.append(new)
                        alive.append(True)
                        for k in range(3):
                            edge[(new[k], new[(k + 1) % 3])] = len(tris) - 1
            tris = [t for t, a in zip(tris, alive) if a]
        raise BooleanError(tr("a body has facets of no area that could not be taken out"))

    def _ends(self, t):
        """A facet with its corners in a line turned round to (end, end, middle)."""
        pts = [self.hom[p] for p in t]
        axis = max(range(3), key=lambda i: max(q[i] for q in pts) - min(q[i] for q in pts))
        order = sorted(range(3), key=lambda k: pts[k][axis])
        m = order[1]
        return t[(m + 1) % 3], t[(m + 2) % 3], t[m]

    # -- 1. pairs of triangles that may meet ---------------------------------------------
    def _pairs(self):
        """Pairs (i, j) of triangles that may share more than a point: one of each mesh,
        and two of one mesh that share no edge (a body that cuts itself)."""
        F, ma = self.F, self.ma
        tri = self.P[F]
        lo, hi = tri.min(axis=1), tri.max(axis=1)
        a, b = np.arange(ma), np.arange(ma, len(F))
        found = [_box_pairs(lo, hi, a, b, False)]
        found.append(_box_pairs(lo, hi, a, a, True))
        found.append(_box_pairs(lo, hi, b, b, True))
        ia = np.concatenate([f[0] for f in found])
        ib = np.concatenate([f[1] for f in found])
        if not len(ia):
            return ia, ib
        kept = []
        for begin in range(0, len(ia), PAIRS_AT_ONCE):
            self._tick(0.1 * begin / len(ia))
            part = slice(begin, begin + PAIRS_AT_ONCE)
            kept.append(self._meeting(tri, ia[part], ib[part]))
        return np.concatenate([k[0] for k in kept]), np.concatenate([k[1] for k in kept])

    def _meeting(self, tri, ia, ib):
        """_pairs' answer for some of the pairs whose boxes meet (each pair by itself)."""
        F, ma = self.F, self.ma

        def share(ia, ib):
            Fi, Fj = F[ia], F[ib]
            si = np.zeros(Fi.shape, dtype=bool)  # corner k of i is a corner of j
            sj = np.zeros(Fj.shape, dtype=bool)
            for k in range(3):
                for m in range(3):
                    eq = Fi[:, k] == Fj[:, m]
                    si[:, k] |= eq
                    sj[:, m] |= eq
            return si, sj

        same_mesh = (ia < ma) == (ib < ma)
        share_i, share_j = share(ia, ib)
        shared = share_i.sum(axis=1)
        keep = np.ones(len(ia), dtype=bool)
        # two of one mesh along an edge: neighbours, unless the second folds back onto the
        # first (in its plane, over it: an inner wall of two shells that touch, a face twice)
        pair = np.nonzero(same_mesh & (shared == 2))[0]
        if len(pair):
            ti, tj = tri[ia[pair]], tri[ib[pair]]
            rows = np.arange(len(pair))
            fj = tj[rows, np.argmin(share_j[pair], axis=1)]
            off = _orient3d_sign(ti[:, 0], ti[:, 1], ti[:, 2], fj) != 0
            apart = _apart_in_view(ti, tj, share_i[pair], share_j[pair])
            keep[pair[off | apart]] = False
        ia, ib, same_mesh = ia[keep], ib[keep], same_mesh[keep]
        share_i, share_j, shared = share_i[keep], share_j[keep], shared[keep]
        ti, tj = tri[ia], tri[ib]
        keep = np.ones(len(ia), dtype=bool)
        across = np.zeros(len(ia), dtype=bool)
        planes = []
        for one, other, sh in ((ti, tj, share_i), (tj, ti, share_j)):
            s = np.stack(
                [_orient3d_sign(other[:, 0], other[:, 1], other[:, 2], one[:, k]) for k in range(3)],
                axis=1,
            )
            planes.append(s)
            # wholly on one side of the other's plane, but for corners they share: no more
            # than a point in common
            nfree = (~sh).sum(axis=1)
            pos = np.all((s > 0) | sh, axis=1)
            neg = np.all((s < 0) | sh, axis=1)
            keep &= ~((shared <= 1) & (nfree >= 2) & (pos | neg))
            s2 = np.where(sh, 0, s)
            across |= np.any(s2 > 0, axis=1) & np.any(s2 < 0, axis=1)
        plane_i, plane_j = planes
        flat_pair = np.all(plane_i == 0, axis=1) & np.all(plane_j == 0, axis=1)
        # two of one mesh around one corner: only where one surely crosses the other's plane,
        # or both lie in one plane (as far as floating point tells) and overlap in view
        corner = np.nonzero(same_mesh & (shared == 1) & ~across & keep)[0]
        if len(corner):
            flat = np.all(np.where(share_i[corner], True, plane_i[corner] == 0), axis=1) & np.all(
                np.where(share_j[corner], True, plane_j[corner] == 0), axis=1
            )
            fold = np.zeros(len(corner), dtype=bool)
            if np.any(flat):
                at = corner[flat]
                fold[flat] = ~_apart_in_view(tri[ia[at]], tri[ib[at]], share_i[at], share_j[at])
            keep[corner[~fold]] = False
        ia, ib, same_mesh, flat_pair = ia[keep], ib[keep], same_mesh[keep], flat_pair[keep]
        # apart in the view along the first one's biggest axis (surely): apart; two of one
        # mesh in one plane that do not overlap (told exactly) need nothing either
        if len(ia):
            near = ~_apart_in_view(tri[ia], tri[ib])
            for k in np.nonzero(same_mesh & flat_pair & near)[0].tolist():
                i, j = int(ia[k]), int(ib[k])
                if not self._flat(self.T[i]) and not self._overlap(i, j):
                    near[k] = False
            ia, ib = ia[near], ib[near]
        return ia, ib

    # -- 2. what two triangles have in common ---------------------------------------------
    def _side(self, plane, p):
        h = self.hom[p]
        return plane[0] * h[0] + plane[1] * h[1] + plane[2] * h[2] - plane[3] * h[3]

    def _cross_point(self, p, q, sp, sq):
        """Where the segment of original points p, q (values sp, sq of opposite signs, of a
        linear function: a plane's or a line's side) has the value 0."""
        a, b = self.hom[p], self.hom[q]  # originals: w = 1
        return self._point(
            (sp * b[0] - sq * a[0], sp * b[1] - sq * a[1], sp * b[2] - sq * a[2], sp - sq)
        )

    def _on_plane(self, t, plane):
        """The points of triangle t on the plane (corners on it, edges across it)."""
        ids = self.T[t]
        s = [self._side(plane, p) for p in ids]
        if (s[0] > 0 and s[1] > 0 and s[2] > 0) or (s[0] < 0 and s[1] < 0 and s[2] < 0):
            return None, s
        found = []
        for k in range(3):
            if s[k] == 0:
                found.append(ids[k])
            j = (k + 1) % 3
            if (s[k] > 0 and s[j] < 0) or (s[k] < 0 and s[j] > 0):
                found.append(self._cross_point(ids[k], ids[j], s[k], s[j]))
        return found, s

    def _intersect(self, ta, tb):
        pb = self._plane(tb)
        on_a, sa = self._on_plane(ta, pb)
        if on_a is None:
            return
        if sa[0] == 0 and sa[1] == 0 and sa[2] == 0:
            self._coplanar(ta, tb)
            return
        pa = self._plane(ta)
        on_b, _sb = self._on_plane(tb, pa)
        if on_b is None:
            return
        # both sets lie on the line where the planes meet: order them along it
        lx = pa[1] * pb[2] - pa[2] * pb[1]
        ly = pa[2] * pb[0] - pa[0] * pb[2]
        lz = pa[0] * pb[1] - pa[1] * pb[0]
        axis = max(range(3), key=lambda i: abs((lx, ly, lz)[i]))

        def along(p):
            h = self.hom[p]
            return Fraction(h[axis], h[3])

        ra = sorted(set(on_a), key=along)
        rb = sorted(set(on_b), key=along)
        lo = ra[0] if along(ra[0]) >= along(rb[0]) else rb[0]
        hi = ra[-1] if along(ra[-1]) <= along(rb[-1]) else rb[-1]
        if lo == hi or along(lo) >= along(hi):
            return  # apart, or touching at one point
        self.cons.setdefault(ta, []).append((lo, hi, True, tb))
        self.cons.setdefault(tb, []).append((lo, hi, True, ta))
        if self._mesh(ta) == self._mesh(tb):
            self.crossed[self._mesh(ta)] = True

    def _coplanar(self, ta, tb):
        if self._overlap(ta, tb):
            self.copl.setdefault(ta, []).append(tb)
            self.copl.setdefault(tb, []).append(ta)
            if self._mesh(ta) == self._mesh(tb):
                self.crossed[self._mesh(ta)] = True
        for one, other in ((ta, tb), (tb, ta)):
            # the edges of `other` inside `one`, in the plane seen along its biggest axis
            n = self._plane(one)
            axis = max(range(3), key=lambda i: abs(n[i]))
            i, j = (axis + 1) % 3, (axis + 2) % 3
            turn = 1 if n[axis] > 0 else -1
            corners = [self.hom[p] for p in self.T[one]]

            def side(e, p):  # > 0: inside of edge e of `one` (orientation made positive)
                a, b = corners[e], corners[(e + 1) % 3]
                c = self.hom[p]
                return turn * ((b[i] - a[i]) * (c[j] - a[j]) - (b[j] - a[j]) * (c[i] - a[i]))

            ids = self.T[other]
            for k in range(3):
                p, q = ids[k], ids[(k + 1) % 3]
                t0, t1 = Fraction(0), Fraction(1)
                end0, end1 = p, q
                empty = False
                for e in range(3):
                    sp, sq = side(e, p), side(e, q)
                    if sp < 0 and sq < 0:
                        empty = True
                        break
                    if sp >= 0 and sq >= 0:
                        continue
                    t = Fraction(sp, sp - sq)
                    if sp < 0:  # entering
                        if t > t0:
                            t0, end0 = t, (p, q, sp, sq)
                    elif t < t1:  # leaving
                        t1, end1 = t, (p, q, sp, sq)
                if empty or t0 >= t1:
                    continue
                a = end0 if isinstance(end0, int) else self._cross_point(*end0)
                b = end1 if isinstance(end1, int) else self._cross_point(*end1)
                if a != b:
                    self.cons.setdefault(one, []).append((a, b, False, other))

    def _overlap(self, ta, tb):
        """Triangles in one plane cover some area together (not only an edge or a point):
        no edge of either has the other wholly on its outer side or on it (two convex
        shapes whose insides do not meet are parted by a line along one of their edges)."""
        n = self._plane(ta)
        axis = max(range(3), key=lambda i: abs(n[i]))
        i, j = (axis + 1) % 3, (axis + 2) % 3
        pa = [(self.hom[p][i], self.hom[p][j]) for p in self.T[ta]]
        pb = [(self.hom[p][i], self.hom[p][j]) for p in self.T[tb]]
        for one, other in ((pa, pb), (pb, pa)):
            (x0, y0), (x1, y1), (x2, y2) = one
            turn = 1 if (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0) > 0 else -1
            for e in range(3):
                (ax, ay), (bx, by) = one[e], one[(e + 1) % 3]
                if all(
                    turn * ((bx - ax) * (qy - ay) - (by - ay) * (qx - ax)) <= 0
                    for qx, qy in other
                ):
                    return False
        return True

    # -- 3. splitting the cut triangles ---------------------------------------------------
    def _register_edges(self):
        """Points of a triangle's segments on its edges go on the edge, for both of the edge's
        triangles."""
        for t, segs in self.cons.items():
            ids = self.T[t]
            frame = self._frame(t)
            m = self._mesh(t)
            for seg in segs:
                for p in seg[:2]:
                    if p in ids:
                        continue
                    for k in range(3):
                        a, b = ids[k], ids[(k + 1) % 3]
                        if frame.orient(a, b, p) == 0:
                            self.on_edge.setdefault((m, min(a, b), max(a, b)), set()).add(p)
                            break

    def _triple_points(self):
        """Where two cut lines in one triangle cross (three surfaces meet there: a body that
        cuts itself and the other body), the point is made and goes into the three
        triangles, so each splits its lines there."""
        for t, segs in list(self.cons.items()):
            if len(segs) < 2:
                continue
            frame = self._frame(t)
            lines = {}
            for a, b, _cut, partner in segs:
                if a != b:
                    lines.setdefault((min(a, b), max(a, b)), set()).add(partner)
            keys = list(lines)
            for x in range(len(keys)):
                a1, b1 = keys[x]
                for y in range(x + 1, len(keys)):
                    a2, b2 = keys[y]
                    if len({a1, b1, a2, b2}) < 4:
                        continue
                    o1, o2 = frame.orient(a1, b1, a2), frame.orient(a1, b1, b2)
                    if o1 * o2 >= 0:
                        continue
                    o3, o4 = frame.orient(a2, b2, a1), frame.orient(a2, b2, b1)
                    if o3 * o4 >= 0:
                        continue
                    point = self._meet(frame, a1, b1, a2, b2)
                    for u in {t} | lines[keys[x]] | lines[keys[y]]:
                        self._put(u, point)

    def _meet(self, frame, a1, b1, a2, b2):
        """The point where lines a1-b1 and a2-b2 of one plane cross (exact)."""
        def flat(p):
            h = self.hom[p]
            return Fraction(h[frame.i], h[3]), Fraction(h[frame.j], h[3])

        def space(p):
            h = self.hom[p]
            return [Fraction(h[k], h[3]) for k in range(3)]

        (px, py), (qx, qy) = flat(a2), flat(b2)

        def orient(r):
            rx, ry = r
            return (qx - px) * (ry - py) - (qy - py) * (rx - px)

        s1, s2 = orient(flat(a1)), orient(flat(b1))
        tau = s1 / (s1 - s2)
        A, B = space(a1), space(b1)
        X = [A[k] + tau * (B[k] - A[k]) for k in range(3)]
        w = 1
        for v in X:
            w = w * v.denominator // math.gcd(w, v.denominator)
        return self._point(tuple(v.numerator * (w // v.denominator) for v in X) + (w,))

    def _put(self, u, point):
        """A point of triangle u goes on the edge it lies on (for both of the edge's
        triangles), else inside u."""
        ids = self.T[u]
        if point in ids:
            return
        frame = self._frame(u)
        for k in range(3):
            a, b = ids[k], ids[(k + 1) % 3]
            if frame.orient(a, b, point) == 0:
                key = (self._mesh(u), min(a, b), max(a, b))
                self.on_edge.setdefault(key, set()).add(point)
                return
        self.extra.setdefault(u, set()).add(point)

    def _frame(self, t):
        n = self._plane(t)
        axis = max(range(3), key=lambda i: abs(n[i]))
        return _Plane2D(self.hom, axis, 1 if n[axis] > 0 else -1)

    def _split(self, t, intersection_edges):
        ids = self.T[t]
        m = self._mesh(t)
        frame = self._frame(t)
        on_edges = []
        for k in range(3):
            a, b = ids[k], ids[(k + 1) % 3]
            on_edges.append(self.on_edge.get((m, min(a, b), max(a, b)), ()))
        segs = [s for s in self.cons.get(t, ()) if s[0] != s[1]]
        points = set(ids)
        for group in on_edges:
            points.update(group)
        for s in segs:
            points.update(s[:2])
        points.update(self.extra.get(t, ()))
        # every segment cut at the points on it, and each piece once
        pieces = set()
        cuts = set()
        for a, b, cut, _partner in segs:
            inner = [r for r in points if r != a and r != b and frame.between(a, b, r)]
            if inner:
                chain = [a] + sorted(inner, key=lambda r: frame.param(a, b, r)) + [b]
            else:
                chain = [a, b]
            for u, v in zip(chain, chain[1:]):
                pieces.add((min(u, v), max(u, v)))
                if cut:
                    cuts.add((min(u, v), max(u, v)))
        tri = _Triangulation(frame, ids)
        for k in range(3):  # the points on the edges first (each on its edge)
            a, b = ids[k], ids[(k + 1) % 3]
            for r in sorted(on_edges[k], key=lambda r: frame.param(a, b, r)):
                tri.insert(r)
        for r in points:
            if r not in tri.vertices:
                tri.insert(r)
        for u, v in sorted(pieces):
            tri.force(u, v)
        if len(tri.tris) > 2:
            tri.improve(pieces, self._floats_scaled())
        intersection_edges.update(cuts)
        return tri.triangles()

    # -- 4. inside or outside --------------------------------------------------------------
    def _stack(self, t, piece):
        """The triangles a piece of t lies on: t and those in its plane that cover it."""
        partners = self.copl.get(t)
        if not partners:
            return (t,)
        frame = self._frame(t)
        q = frame.centroid(piece)
        found = [t]
        for o in partners:
            a, b, c = self.T[o]
            if frame.inside_point(q, a, b, c):
                found.append(o)
        return tuple(sorted(found))

    def _jumps(self, t, stack):
        """How much each mesh's winding number grows from the front of t (where its normal
        points) to its back, across the triangles of the stack."""
        if len(stack) == 1:
            return (1, 0) if t < self.ma else (0, 1)
        n = self._plane(t)
        jump = [0, 0]
        for o in stack:
            m = self._plane(o)
            jump[self._mesh(o)] += 1 if n[0] * m[0] + n[1] * m[1] + n[2] * m[2] > 0 else -1
        return tuple(jump)

    def run(self):
        self._tick(0.0)
        ia, ib = self._pairs()
        self._tick(0.1)
        n = len(ia)
        for k, (ta, tb) in enumerate(zip(ia.tolist(), ib.tolist())):
            self._intersect(ta, tb)
            if k % 500 == 499:
                self._tick(0.1 + 0.3 * k / n)
        self._tick(0.4)
        self._triple_points()
        self._register_edges()
        touched = set(self.cons) | self._triangles_on_registered_edges()
        touched |= set(self.copl)
        intersection_edges = set()
        pieces = []  # (triangle by point numbers, parent, stack)
        n_touched = max(1, len(touched))
        for k, t in enumerate(sorted(touched)):
            for piece in self._split(t, intersection_edges):
                pieces.append((piece, t, self._stack(t, piece)))
            if k % 200 == 199:
                self._tick(0.4 + 0.3 * k / n_touched)
        for t in range(len(self.T)):
            if t not in touched:
                pieces.append((self.T[t], t, (t,)))
        self._tick(0.7)
        sides = self._sides(pieces, intersection_edges)
        self._tick(0.95)
        out = []
        for (tri, t, stack), (front, back) in zip(pieces, sides):
            inside_front = _inside(self.operation, front)
            inside_back = _inside(self.operation, back)
            if inside_front == inside_back or t != stack[0]:
                continue  # no boundary here, or another triangle of the stack gives it
            out.append(tri if inside_back else (tri[0], tri[2], tri[1]))
        return self._result(out)

    def _triangles_on_registered_edges(self):
        if not self.on_edge:
            return set()
        wanted = {key for key, pts in self.on_edge.items() if pts}
        found = set()
        for t, ids in enumerate(self.T):
            m = self._mesh(t)
            for k in range(3):
                a, b = ids[k], ids[(k + 1) % 3]
                if (m, min(a, b), max(a, b)) in wanted:
                    found.add(t)
                    break
        return found

    def _sides(self, pieces, intersection_edges):
        """For each piece ((winding of A, of B) in front, (the same) behind)."""
        count = len(pieces)
        parent = list(range(count))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        jumps = [self._jumps(t, stack) for _tri, t, stack in pieces]
        # pieces of one mesh that meet along an edge where no surfaces cross, with the same
        # triangles on them (none, or as many of each mesh facing the same ways): one group
        # (an edge of a triangle lying in the same plane changes nothing)
        seen = {}
        directed = [{}, {}]
        for i, (tri, t, _stack) in enumerate(pieces):
            m = self._mesh(t)
            d = directed[m]
            for k in range(3):
                u, v = tri[k], tri[(k + 1) % 3]
                d[(u, v)] = d.get((u, v), 0) + 1
                key = (min(u, v), max(u, v))
                if key in intersection_edges:
                    continue
                other = seen.get((m, key))
                if other is None:
                    seen[(m, key)] = i
                elif jumps[other] == jumps[i]:
                    ra, rb = find(i), find(other)
                    if ra != rb:
                        parent[ra] = rb
        for d in directed:
            for (u, v), c in d.items():
                if d.get((v, u), 0) != c and (u, v) not in self.border:
                    raise BooleanError(tr("splitting the faces left a gap"))
        groups = {}
        for i in range(count):
            groups.setdefault(find(i), []).append(i)
        fl = self._floats()
        decided = {}
        # a group per query: few groups are decided by winding numbers (floating point,
        # sure only away from every surface), many (slivers between surfaces that nearly
        # coincide) by exact rays straight away, through an index
        use_winding = len(groups) <= WINDING_GROUPS
        candidates = {}
        for root, members in groups.items():
            if len(members) > 3:
                tris = np.array([pieces[i][0] for i in members], dtype=np.int64)
                pts = fl[tris]
                area = np.linalg.norm(
                    np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0]), axis=1
                )
                best = [members[b] for b in np.argsort(-area, kind="stable")[:3].tolist()]
            else:
                best = list(members)
            candidates[root] = best
        if self.around is not None and self.crossed[0]:
            raise BooleanError(tr("the body cuts itself here"))
        if use_winding or self.around is not None:
            self._sides_by_winding(pieces, jumps, candidates, decided)
        if self.around is not None and len(decided) < len(candidates):
            raise BooleanError(tr("a piece could not be told inside or outside"))
        self._sides_by_rays(pieces, jumps, candidates, decided)
        sides = [None] * count
        for root, members in groups.items():
            front = decided[root]
            for i in members:
                j = jumps[i]
                sides[i] = (front, (front[0] + j[0], front[1] + j[1]))
        return sides

    def _known_own(self, t, stack):
        """The winding number of t's own mesh in front of t when it is known without
        counting (a mesh that does not cut itself: 0), else None."""
        m = self._mesh(t)
        if not self.crossed[m] and all(self._mesh(o) != m or o == t for o in stack):
            return 0
        return None

    def _sides_by_winding(self, pieces, jumps, candidates, decided):
        fl = self._floats()
        size = float(np.abs(self.P).max()) + float(np.ptp(self.P, axis=0).max())
        close = 1e-7 * size
        asks = [[], []]  # per mesh: (root, candidate, point, excluded local triangles)
        for root, best in candidates.items():
            for i in best:
                tri, t, stack = pieces[i]
                q = fl[list(tri)].mean(axis=0)
                for m in (0, 1):
                    if m == self._mesh(t) and self._known_own(t, stack) is not None:
                        continue
                    offset = 0 if m == 0 else self.ma
                    asks[m].append((root, i, q, [o - offset for o in stack if self._mesh(o) == m]))
        values = {}
        for m in (0, 1):
            if not asks[m]:
                continue
            facets = self.F[: self.ma] if m == 0 else self.F[self.ma :]
            if m == 0 and self.around is not None:
                wn, sure = self.around(np.array([a[2] for a in asks[m]]))
                for (root, i, _q, _x), w, g in zip(asks[m], wn.tolist(), sure.tolist()):
                    values[(i, m)] = (w, math.inf if g and not jumps[i][m] else 0.0)
                continue
            wn, gap = _winding(
                np.array([a[2] for a in asks[m]]), self.P, facets, [a[3] for a in asks[m]]
            )
            for (root, i, _q, _x), w, g in zip(asks[m], wn.tolist(), gap.tolist()):
                values[(i, m)] = (w, g)
        for root, best in candidates.items():
            for i in best:
                tri, t, stack = pieces[i]
                front = []
                for m in (0, 1):
                    if m == self._mesh(t) and self._known_own(t, stack) is not None:
                        front.append(0)
                        continue
                    w, g = values[(i, m)]
                    w = w - jumps[i][m] / 2.0  # (the average of both sides, made the front's)
                    if g <= close or abs(w - round(w)) >= WINDING_SURE:
                        break
                    front.append(int(round(w)))
                if len(front) == 2:
                    decided[root] = tuple(front)
                    break

    def _sides_by_rays(self, pieces, jumps, candidates, decided):
        """The winding numbers in front of the groups not decided yet, counted exactly along
        rays from a piece's centroid (its stack left out), all groups at once; a ray through
        an edge or a corner is tried again along another direction, or from another piece."""
        known = {}  # (root, mesh) -> winding number in front
        points = {}
        for root, best in candidates.items():
            if root in decided:
                continue
            i = best[0]
            tri, t, stack = pieces[i]
            for m in (0, 1):
                if m == self._mesh(t) and self._known_own(t, stack) is not None:
                    known[(root, m)] = 0
        for c in range(3):
            for k, d in enumerate(_RAY_DIRECTIONS):
                for m in (0, 1):
                    asks = []
                    for root, best in candidates.items():
                        if root in decided or (root, m) in known or c >= len(best):
                            continue
                        i = best[c]
                        tri, t, stack = pieces[i]
                        n = self._plane(t)
                        facing = _sgn(n[0] * d[0] + n[1] * d[1] + n[2] * d[2])
                        if facing == 0:
                            continue  # (the ray would run in the piece's plane)
                        q = points.get(i)
                        if q is None:
                            q = points[i] = _centroid3(self.hom, tri)
                        asks.append((root, i, q, stack, facing))
                    if not asks:
                        continue
                    counts = self._index(m, k).windings(
                        [a[2] for a in asks], [a[3] for a in asks]
                    )
                    for (root, i, _q, _stack, facing), count in zip(asks, counts):
                        if count is not None:
                            # the ray counts the side it leaves by: the front or the back
                            known[(root, m)] = count if facing > 0 else count - jumps[i][m]
                for root in candidates:
                    if root not in decided and (root, 0) in known and (root, 1) in known:
                        decided[root] = (known[(root, 0)], known[(root, 1)])
        if any(root not in decided for root in candidates):
            raise BooleanError(tr("a piece could not be told inside or outside"))

    def _index(self, m, k):
        cache = self.__dict__.setdefault("_indexes", {})
        found = cache.get((m, k))
        if found is None:
            lo, hi = (0, self.ma) if m == 0 else (self.ma, len(self.T))
            found = _RayIndex(self.hom, self._floats_scaled(), self.F, lo, hi, _RAY_DIRECTIONS[k])
            cache[(m, k)] = found
        return found

    def _floats_scaled(self):
        """Every point as floats in the integer scale (x / w)."""
        if getattr(self, "_fs", None) is None or len(self._fs) != len(self.hom):
            self._fs = np.array([(x / w, y / w, z / w) for x, y, z, w in self.hom])
        return self._fs

    def _floats(self):
        if getattr(self, "_fl", None) is None or len(self._fl) != len(self.hom):
            scale = 2.0**-self.k
            self._fl = np.array(
                [(x / w * scale, y / w * scale, z / w * scale) for x, y, z, w in self.hom]
            )
        return self._fl

    def _result(self, tris):
        if not tris:
            return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
        f = np.array(tris, dtype=np.int64)
        if not is_closed(f) if self.around is None else _open_edges(tris) != self.border:
            raise BooleanError(tr("the result is not closed"))
        used, inverse = np.unique(f.reshape(-1), return_inverse=True)
        points = self._floats()[used]
        return points, inverse.reshape(-1, 3)


def _open_edges(tris):
    """The edges (from, to) of triangles that no other triangle has the other way round."""
    there = {(t[k], t[(k + 1) % 3]) for t in tris for k in range(3)}
    return {(u, v) for u, v in there if (v, u) not in there}


# ----------------------------------------------------------------------------- pairs
PAIRS_AT_ONCE = 2000000  # pairs of triangles looked at in one go (about 500 MB)


def _box_pairs(lo, hi, sa, sb, same):
    """Pairs (i, j) of triangles (from sa and sb; i < j when both are from one set) whose
    boxes meet, found on a grid of cells about one triangle big."""
    empty = (np.zeros(0, np.int64), np.zeros(0, np.int64))
    if not len(sa) or not len(sb):
        return empty
    la, ha, lb, hb = lo[sa], hi[sa], lo[sb], hi[sb]
    glo = np.maximum(la.min(axis=0), lb.min(axis=0))
    ghi = np.minimum(ha.max(axis=0), hb.max(axis=0))
    if np.any(glo > ghi):
        return empty
    ka_ = np.nonzero(np.all(la <= ghi, axis=1) & np.all(ha >= glo, axis=1))[0]
    kb_ = np.nonzero(np.all(lb <= ghi, axis=1) & np.all(hb >= glo, axis=1))[0]
    sa, sb = sa[ka_], sb[kb_]
    if not len(sa) or not len(sb):
        return empty
    ext = np.concatenate([(hi[sa] - lo[sa]).max(axis=1), (hi[sb] - lo[sb]).max(axis=1)])
    size = float(np.median(ext))
    span = float((ghi - glo).max())
    if size <= 0:
        size = span if span > 0 else 1.0
    size = max(size, span / 512.0) if span > 0 else size
    found_a, found_b = [], []
    # A triangle over many cells is looked for on a grid of bigger cells, and so on. (Each against every other one, as before
    # 2026-12-24, took five of the eight minutes of an optimized part with big flat faces beside a fine smooth surface.)
    todo, at_once = [(sa, sb, size, same)], PAIRS_AT_ONCE
    while todo:
        one, two, size, alike = todo.pop()
        big_one, big_two = _grid_pairs(lo, hi, one, two, glo, ghi, size, alike, at_once, found_a, found_b)
        at_once = max(1, PAIRS_AT_ONCE // 10)  # (many small ones in each bigger cell: no more memory for them than before)
        if big_one.any():
            todo.append((one[big_one], two, 4.0 * size, False))
        if big_two.any() and not alike:  # (alike: the same triangles again)
            todo.append((one[~big_one], two[big_two], 4.0 * size, False))
    if not found_a:
        return empty
    ia = np.concatenate(found_a).astype(np.int64)
    ib = np.concatenate(found_b).astype(np.int64)
    if same:
        ia, ib = np.minimum(ia, ib), np.maximum(ia, ib)
        keep = ia != ib
        ia, ib = ia[keep], ib[keep]
    big = int(len(lo)) + 1
    code = np.unique(ia * big + ib)
    ia, ib = code // big, code % big
    keep = np.all(lo[ia] <= hi[ib], axis=1) & np.all(lo[ib] <= hi[ia], axis=1)
    return ia[keep], ib[keep]


def _grid_pairs(lo, hi, sa, sb, glo, ghi, size, same, at_once, found_a, found_b):
    """Put the pairs whose boxes meet into found_a and found_b, but for triangles over more than 64 cells of `size`: which
    ones of sa and of sb those are comes back."""
    dims = np.maximum(1, np.floor((ghi - glo) / size).astype(np.int64) + 1)

    def cells(ids):
        c0 = np.clip(np.floor((lo[ids] - glo) / size).astype(np.int64), 0, dims - 1)
        c1 = np.clip(np.floor((hi[ids] - glo) / size).astype(np.int64), 0, dims - 1)
        return c0, c1 - c0 + 1

    def expand(ids, c0, n):
        count = n[:, 0] * n[:, 1] * n[:, 2]
        owner = np.repeat(np.arange(len(ids)), count)
        start = np.repeat(np.cumsum(count) - count, count)
        local = np.arange(int(count.sum())) - start
        nx, ny = n[owner, 0], n[owner, 1]
        dx = local % nx
        dy = (local // nx) % ny
        dz = local // (nx * ny)
        cx, cy, cz = c0[owner, 0] + dx, c0[owner, 1] + dy, c0[owner, 2] + dz
        return (cx + dims[0] * (cy + dims[1] * cz)), ids[owner]

    c0a, na = cells(sa)
    c0b, nb = cells(sb)
    big_a = na.prod(axis=1) > 64
    big_b = nb.prod(axis=1) > 64
    ka, ta = expand(sa[~big_a], c0a[~big_a], na[~big_a])
    kb, tb = expand(sb[~big_b], c0b[~big_b], nb[~big_b])
    if len(ka) and len(kb):
        order = np.argsort(kb, kind="stable")
        kb, tb = kb[order], tb[order]
        first = np.searchsorted(kb, ka, side="left")
        last = np.searchsorted(kb, ka, side="right")
        count = last - first
        # (in portions, only the pairs whose boxes meet kept of each: all at once took 6 GB for
        # a mesh of a million triangles)
        total = np.cumsum(count)
        cuts = np.searchsorted(total, np.arange(0, int(total[-1]), at_once)[1:], "right")
        for begin, end in zip([0] + cuts.tolist(), cuts.tolist() + [len(ka)]):
            many = count[begin:end]
            if not many.sum():
                continue
            one = np.repeat(ta[begin:end], many)
            two = tb[
                np.repeat(first[begin:end], many)
                + np.arange(int(many.sum()))
                - np.repeat(np.cumsum(many) - many, many)
            ]
            if same:  # (both ways round here: once is enough)
                once = one < two
                one, two = one[once], two[once]
            meet = np.all(lo[one] <= hi[two], axis=1) & np.all(lo[two] <= hi[one], axis=1)
            found_a.append(one[meet])
            found_b.append(two[meet])
    return big_a, big_b


def _apart_in_view(ti, tj, share_i=None, share_j=None):
    """Pairs of triangles (rows) surely apart seen along the biggest axis of the first one's
    normal: an edge of one has the other wholly, and clearly, on its outer side (corners they
    share, given by share_i / share_j, may lie on the edge's line)."""
    n = np.cross(ti[:, 1] - ti[:, 0], ti[:, 2] - ti[:, 0])
    axis = np.argmax(np.abs(n), axis=1)
    i, j = (axis + 1) % 3, (axis + 2) % 3
    rows = np.arange(len(ti))[:, None]
    ai = np.stack([ti[rows, [0, 1, 2], i[:, None]], ti[rows, [0, 1, 2], j[:, None]]], axis=2)
    bj = np.stack([tj[rows, [0, 1, 2], i[:, None]], tj[rows, [0, 1, 2], j[:, None]]], axis=2)
    big = np.maximum(np.abs(ai).max(axis=(1, 2)), np.abs(bj).max(axis=(1, 2)))
    apart = np.zeros(len(ti), dtype=bool)
    if share_j is None:
        share_i = share_j = np.zeros((len(ti), 3), dtype=bool)
    for one, other, other_shared in ((ai, bj, share_j), (bj, ai, share_i)):
        e1, e2 = one[:, 1] - one[:, 0], one[:, 2] - one[:, 0]
        turn = np.sign(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
        for e in range(3):
            a, b = one[:, e], one[:, (e + 1) % 3]
            d = b - a
            length = np.abs(d).sum(axis=1)
            side = turn[:, None] * (
                d[:, None, 0] * (other[:, :, 1] - a[:, None, 1])
                - d[:, None, 1] * (other[:, :, 0] - a[:, None, 0])
            )
            bound = 1e-12 * big * length + 1e-300
            # (a shared corner is on the line of the edges through it, and counts there)
            outer = (side < -bound[:, None]) | (other_shared & (np.abs(side) <= bound[:, None]))
            apart |= (turn != 0) & np.all(outer, axis=1)
    return apart


# ----------------------------------------------------------------------------- predicates
def _orient3d_sign(a, b, c, d):
    """Sign of det[a-d, b-d, c-d] for rows of float arrays; 0 where floating point is not
    sure (Shewchuk's error bound, with room to spare)."""
    ad, bd, cd = a - d, b - d, c - d
    m1 = bd[:, 1] * cd[:, 2]
    m2 = bd[:, 2] * cd[:, 1]
    m3 = bd[:, 2] * cd[:, 0]
    m4 = bd[:, 0] * cd[:, 2]
    m5 = bd[:, 0] * cd[:, 1]
    m6 = bd[:, 1] * cd[:, 0]
    det = ad[:, 0] * (m1 - m2) + ad[:, 1] * (m3 - m4) + ad[:, 2] * (m5 - m6)
    perm = (
        np.abs(ad[:, 0]) * (np.abs(m1) + np.abs(m2))
        + np.abs(ad[:, 1]) * (np.abs(m3) + np.abs(m4))
        + np.abs(ad[:, 2]) * (np.abs(m5) + np.abs(m6))
    )
    bound = 2e-15 * perm
    return np.where(det > bound, 1, np.where(det < -bound, -1, 0))


WINDING_SURE = 0.05  # a winding number this close to 0 or 1, far enough from the other
# body's surface, is taken; else the exact ray decides
_RAY_DIRECTIONS = (
    (1000003, 618034, 414214),
    (-577215, 1000033, 271828),
    (314159, -265358, 1000037),
    (-707107, -1000039, 223607),
    (173205, 1000081, -141421),
    (1000099, -316228, -264575),
)


def _centroid3(hom, tri):
    """The centroid of three points, as one exact point (X, Y, Z, W)."""
    xs = [Fraction(0), Fraction(0), Fraction(0)]
    for p in tri:
        h = hom[p]
        for k in range(3):
            xs[k] += Fraction(h[k], h[3])
    xs = [x / 3 for x in xs]
    w = 1
    for x in xs:
        w = w * x.denominator // math.gcd(w, x.denominator)
    return (xs[0].numerator * (w // xs[0].denominator), xs[1].numerator * (w // xs[1].denominator),
            xs[2].numerator * (w // xs[2].denominator), w)


def _sgn(x):
    return (x > 0) - (x < 0)


class _RayIndex:
    """The triangles of one mesh seen along one ray direction, on a grid: a ray from a point
    can only cross the triangles whose shadow (along the direction) covers the point's."""

    def __init__(self, hom, fs, facets, lo, hi, d):
        self.hom = hom
        self.fs = fs
        self.d = d
        self.ids = np.arange(lo, hi)
        self.corners = facets[lo:hi]
        D = np.array(d, dtype=float)
        D /= np.linalg.norm(D)
        e = np.zeros(3)
        e[int(np.argmin(np.abs(D)))] = 1.0
        u = np.cross(D, e)
        u /= np.linalg.norm(u)
        v = np.cross(D, u)
        self.u, self.v = u, v
        tri = fs[self.corners]
        pu, pv = tri @ u, tri @ v
        big = float(np.abs(fs).max()) if len(fs) else 1.0
        self.slack = 1e-12 * big
        self.lo = np.stack([pu.min(axis=1), pv.min(axis=1)], axis=1) - self.slack
        self.hi = np.stack([pu.max(axis=1), pv.max(axis=1)], axis=1) + self.slack
        glo, ghi = self.lo.min(axis=0), self.hi.max(axis=0)
        n = max(1, int(math.sqrt(len(self.corners))))
        self.glo = glo
        self.cell = np.maximum((ghi - glo) / n, 1e-300)
        self.n = n
        c0 = np.clip(((self.lo - glo) / self.cell).astype(np.int64), 0, n - 1)
        c1 = np.clip(((self.hi - glo) / self.cell).astype(np.int64), 0, n - 1)
        span = c1 - c0 + 1
        count = span[:, 0] * span[:, 1]
        wide = count > 64
        self.wide = np.nonzero(wide)[0]
        rows = np.nonzero(~wide)[0]
        count = count[rows]
        owner = np.repeat(rows, count)
        local = np.arange(int(count.sum())) - np.repeat(np.cumsum(count) - count, count)
        sx = span[owner, 0]
        cx = c0[owner, 0] + local % sx
        cy = c0[owner, 1] + local // sx
        keys = cx + n * cy
        order = np.argsort(keys, kind="stable")
        self.keys, self.owner = keys[order], owner[order]

    def windings(self, qs, leave_out):
        """The winding numbers at exact points qs, each counted along the ray (crossings
        out minus crossings in), the triangles of leave_out[k] (global numbers) left out for
        qs[k]; None for a point whose ray passes through an edge or a corner (try another
        direction). All rays at once: the candidates of every point from the grid, the
        floating-point test on all of them together, exact sums only where it is unsure."""
        count = len(qs)
        if not count:
            return []
        qf = np.array([(q[0] / q[3], q[1] / q[3], q[2] / q[3]) for q in qs])
        x, y = qf @ self.u, qf @ self.v
        cx = np.clip(((x - self.glo[0]) / self.cell[0]).astype(np.int64), 0, self.n - 1)
        cy = np.clip(((y - self.glo[1]) / self.cell[1]).astype(np.int64), 0, self.n - 1)
        key = cx + self.n * cy
        first = np.searchsorted(self.keys, key, side="left")
        last = np.searchsorted(self.keys, key, side="right")
        many = last - first
        who = np.repeat(np.arange(count), many)
        at = np.repeat(first, many) + (
            np.arange(int(many.sum())) - np.repeat(np.cumsum(many) - many, many)
        )
        rows = self.owner[at]
        if len(self.wide):
            who = np.concatenate([who, np.repeat(np.arange(count), len(self.wide))])
            rows = np.concatenate([rows, np.tile(self.wide, count)])
        inside = (
            (self.lo[rows, 0] <= x[who]) & (self.hi[rows, 0] >= x[who])
            & (self.lo[rows, 1] <= y[who]) & (self.hi[rows, 1] >= y[who])
        )
        who, rows = who[inside], rows[inside]
        skip = [(k, t) for k, out in enumerate(leave_out) for t in out]
        if skip and len(who):
            total = len(self.hom) + len(self.ids) + 1
            codes = np.array([k * total + (t - self.ids[0]) for k, t in skip], dtype=np.int64)
            gone = np.isin(who * total + rows, codes)
            who, rows = who[~gone], rows[~gone]
        result = np.zeros(count, dtype=np.int64)
        failed = np.zeros(count, dtype=bool)
        if len(who):
            sign, unsure = _crossing_signs(self.fs, self.corners[rows], qf[who], self.d)
            np.add.at(result, who, sign)
            for k in np.nonzero(unsure)[0].tolist():
                q = who[k]
                if failed[q]:
                    continue
                got = _exact_crossing(self.hom, self.corners[rows[k]].tolist(), qs[q], self.d)
                if got is None:
                    failed[q] = True
                else:
                    result[q] += got
        return [None if failed[k] else int(result[k]) for k in range(count)]


def _crossing_signs(fs, corners, qf, d):
    """For rows of (triangle, point): +1 / -1 where the ray from the point along d surely
    crosses the triangle (facing the ray's way / back), 0 where it surely does not, and
    whether floating point is unsure (then _exact_crossing decides)."""
    D = np.array(d, dtype=float)
    a = fs[corners[:, 0]] - qf
    b = fs[corners[:, 1]] - qf
    c = fs[corners[:, 2]] - qf
    big = max(float(np.abs(fs[corners]).max()), float(np.abs(qf).max()))
    slack = 4.0 * big * 2.0**-52  # the points are off by up to one rounding each
    dl = float(np.abs(D).sum())
    ba, ca = b - a, c - a
    n = _rows_cross(ba, ca)
    nd = n @ D
    side = (n * a).sum(axis=1)  # n.(a - q)
    la, lb, lc = np.abs(a).sum(axis=1), np.abs(b).sum(axis=1), np.abs(c).sum(axis=1)
    lab, lca = np.abs(ba).sum(axis=1), np.abs(ca).sum(axis=1)
    nl = np.abs(n).sum(axis=1)
    dn = 8.0 * slack * (lab + lca + slack)  # how far off n can be
    e_nd = 1e-14 * nl * dl + dn * dl + 1e-300
    e_side = 1e-14 * (nl + lab * lca) * la + dn * (la + slack) + 2.0 * slack * nl + 1e-300
    eab = _rows_cross(a, b) @ D
    ebc = _rows_cross(b, c) @ D
    eca = _rows_cross(c, a) @ D

    def edge_bound(l1, l2):
        return 1e-14 * dl * l1 * l2 + 4.0 * dl * slack * (l1 + l2 + slack) + 1e-300

    def sure(v, e):
        return np.where(v > e, 1, np.where(v < -e, -1, 0))

    S, N = sure(side, e_side), sure(nd, e_nd)
    E1, E2, E3 = sure(eab, edge_bound(la, lb)), sure(ebc, edge_bound(lb, lc)), sure(eca, edge_bound(lc, la))
    # the plane is ahead when q's side (sign of n.(q - a) = -S) and the direction (N) are
    # opposite: S and N of one sign
    apart = (S * N < 0) | (E1 * E2 < 0) | (E2 * E3 < 0) | (E1 * E3 < 0)
    cross = (S * N > 0) & (E1 * E2 > 0) & (E2 * E3 > 0) & ~apart
    return np.where(cross, N, 0), ~apart & ~cross


def _rows_cross(a, b):
    return np.stack(
        [a[:, 1] * b[:, 2] - a[:, 2] * b[:, 1], a[:, 2] * b[:, 0] - a[:, 0] * b[:, 2],
         a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]], axis=1)


def _exact_crossing(hom, tri, q, d):
    """+1 / -1 when the ray from exact point q along d crosses the triangle (facing the
    ray's way / back), 0 when not, None when it passes through its edge or corner."""
    Q, W = q[:3], q[3]
    A, B, C = (hom[p] for p in tri)
    u = (A[0] * W - Q[0] * A[3], A[1] * W - Q[1] * A[3], A[2] * W - Q[2] * A[3])
    v = (B[0] * W - Q[0] * B[3], B[1] * W - Q[1] * B[3], B[2] * W - Q[2] * B[3])
    w = (C[0] * W - Q[0] * C[3], C[1] * W - Q[1] * C[3], C[2] * W - Q[2] * C[3])
    nn = _cross3(_sub3(v, u), _sub3(w, u))
    sd = _sgn(_dot3(nn, u))  # sign of n.(a - q)
    sn = _sgn(_dot3(nn, d))
    if sd == 0 or sn == 0 or sd != sn:
        # q in the triangle's plane (the ray leaves it at once: q is on no triangle but
        # those left out), parallel, or the plane is behind
        return 0
    y1 = _sgn(_dot3(_cross3(u, v), d))
    y2 = _sgn(_dot3(_cross3(v, w), d))
    y3 = _sgn(_dot3(_cross3(w, u), d))
    if (y1 and y2 and y1 != y2) or (y2 and y3 and y2 != y3) or (y1 and y3 and y1 != y3):
        return 0
    if y1 == 0 or y2 == 0 or y3 == 0:
        return None  # through an edge or a corner
    return sn


def _sub3(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot3(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross3(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


class _Plane2D:
    """Exact tests on points of one triangle's plane, seen along an axis (i, j kept)."""

    def __init__(self, hom, axis, turn):
        self.hom = hom
        self.i, self.j = (axis + 1) % 3, (axis + 2) % 3
        self.turn = turn  # makes the triangle counter-clockwise
        self._f = {}

    def _float(self, p):
        found = self._f.get(p)
        if found is None:
            h = self.hom[p]
            found = (h[self.i] / h[3], h[self.j] / h[3])
            self._f[p] = found
        return found

    def orient(self, a, b, c):
        """+1 counter-clockwise (in the triangle's own turn), -1 clockwise, 0 in a line."""
        ax, ay = self._float(a)
        bx, by = self._float(b)
        cx, cy = self._float(c)
        dx1, dy1, dx2, dy2 = bx - ax, by - ay, cx - ax, cy - ay
        t1, t2 = dx1 * dy2, dy1 * dx2
        det = t1 - t2
        big = max(abs(ax), abs(ay), abs(bx), abs(by), abs(cx), abs(cy))
        bound = 5e-16 * big * (abs(dx1) + abs(dy1) + abs(dx2) + abs(dy2)) + 1e-15 * (
            abs(t1) + abs(t2)
        )
        if det > bound:
            return self.turn
        if det < -bound:
            return -self.turn
        i, j = self.i, self.j
        A, B, C = self.hom[a], self.hom[b], self.hom[c]
        exact = (
            A[i] * (B[j] * C[3] - B[3] * C[j])
            - A[j] * (B[i] * C[3] - B[3] * C[i])
            + A[3] * (B[i] * C[j] - B[j] * C[i])
        )
        return 0 if exact == 0 else (self.turn if exact > 0 else -self.turn)

    def param(self, a, b, r):
        """Where r is along a -> b (exact, for sorting points on a line)."""
        A, B, R = self.hom[a], self.hom[b], self.hom[r]
        i = self.i
        if Fraction(A[i], A[3]) == Fraction(B[i], B[3]):
            i = self.j
        return (Fraction(R[i], R[3]) - Fraction(A[i], A[3])) / (
            Fraction(B[i], B[3]) - Fraction(A[i], A[3])
        )

    def between(self, a, b, r):
        """r lies on the segment a-b, strictly between its ends."""
        if self.orient(a, b, r) != 0:
            return False
        t = self.param(a, b, r)
        return 0 < t < 1

    def centroid(self, tri):
        """The centroid of a triangle as (x, y, w) integers in this view."""
        x = y = Fraction(0)
        for p in tri:
            h = self.hom[p]
            x += Fraction(h[self.i], h[3])
            y += Fraction(h[self.j], h[3])
        x, y = x / 3, y / 3
        w = x.denominator * y.denominator // math.gcd(x.denominator, y.denominator)
        return (x.numerator * (w // x.denominator), y.numerator * (w // y.denominator), w)

    def inside_point(self, q, a, b, c):
        """The point q (x, y, w) strictly inside triangle a, b, c (either turn)."""

        def orient(p1, p2):
            A, B = self.hom[p1], self.hom[p2]
            i, j = self.i, self.j
            return (
                A[i] * (B[j] * q[2] - B[3] * q[1])
                - A[j] * (B[i] * q[2] - B[3] * q[0])
                + A[3] * (B[i] * q[1] - B[j] * q[0])
            )

        s1, s2, s3 = orient(a, b), orient(b, c), orient(c, a)
        return (s1 > 0 and s2 > 0 and s3 > 0) or (s1 < 0 and s2 < 0 and s3 < 0)


class _Triangulation:
    """A triangle split at points, with segments forced in as edges (Sloan's flips)."""

    def __init__(self, frame, corners):
        self.f = frame
        self.tris = {}
        self.edge = {}  # directed edge -> triangle key
        self.next = 0
        a, b, c = corners
        self._corners = (a, b, c)
        self.vertices = {a, b, c}
        self._add(a, b, c)

    def _add(self, a, b, c):
        k = self.next
        self.next += 1
        self.tris[k] = (a, b, c)
        self.edge[(a, b)] = k
        self.edge[(b, c)] = k
        self.edge[(c, a)] = k
        return k

    def _remove(self, k):
        a, b, c = self.tris.pop(k)
        for e in ((a, b), (b, c), (c, a)):
            if self.edge.get(e) == k:
                del self.edge[e]

    def insert(self, p):
        if p in self.vertices:
            return
        f = self.f
        for k, (a, b, c) in list(self.tris.items()):
            o1, o2, o3 = f.orient(a, b, p), f.orient(b, c, p), f.orient(c, a, p)
            if o1 < 0 or o2 < 0 or o3 < 0:
                continue
            self.vertices.add(p)
            if o1 > 0 and o2 > 0 and o3 > 0:
                self._remove(k)
                self._add(a, b, p)
                self._add(b, c, p)
                self._add(c, a, p)
                return
            u, v = (a, b) if o1 == 0 else ((b, c) if o2 == 0 else (c, a))
            self._split_edge(u, v, p)
            return
        raise BooleanError(tr("a point fell outside its triangle"))

    def _split_edge(self, u, v, p):
        for x, y in ((u, v), (v, u)):
            k = self.edge.get((x, y))
            if k is None:
                continue
            a, b, c = self.tris[k]
            w = c if (a, b) == (x, y) else (a if (b, c) == (x, y) else b)
            self._remove(k)
            self._add(x, p, w)
            self._add(p, y, w)

    def _crosses(self, a, b, u, v):
        f = self.f
        if u in (a, b) or v in (a, b):
            return False
        o1, o2 = f.orient(a, b, u), f.orient(a, b, v)
        if o1 * o2 >= 0:
            if (o1 == 0 and f.between(a, b, u)) or (o2 == 0 and f.between(a, b, v)):
                raise BooleanError(tr("a point lies on a cut line it was not split at"))
            return False
        return f.orient(u, v, a) * f.orient(u, v, b) < 0

    def force(self, a, b):
        if (a, b) in self.edge or (b, a) in self.edge:
            return
        crossing = deque()
        for (u, v) in list(self.edge):
            if u < v and self._crosses(a, b, u, v):
                crossing.append((u, v))
        if not crossing:
            raise BooleanError(tr("a cut line could not be put in"))
        guard = 0
        limit = 50 * (len(crossing) + 4) ** 2
        f = self.f
        while crossing:
            guard += 1
            if guard > limit:
                raise BooleanError(tr("cut lines cross each other (a body may cut itself)"))
            u, v = crossing.popleft()
            k1, k2 = self.edge.get((u, v)), self.edge.get((v, u))
            if k1 is None or k2 is None:
                raise BooleanError(tr("cut lines cross each other (a body may cut itself)"))
            t1, t2 = self.tris[k1], self.tris[k2]
            w = [p for p in t1 if p != u and p != v][0]
            x = [p for p in t2 if p != u and p != v][0]
            if f.orient(w, x, u) * f.orient(w, x, v) < 0:
                self._remove(k1)
                self._remove(k2)
                # (u, v, w) and (v, u, x) become (u, x, w) and (x, v, w)
                self._add(u, x, w)
                self._add(x, v, w)
                if {w, x} != {a, b} and self._crosses(a, b, w, x):
                    crossing.append((w, x))
            else:
                crossing.append((u, v))

    def improve(self, fixed, xyz):
        """Flip edges (not the cut lines) until no corner is inside the circle of the
        triangle across (Lawson's flips: a constrained Delaunay triangulation), so the pieces
        are as little like slivers as the cut lines allow. Only the shapes change: the flips
        stay in the plane, and one is made only where the two triangles form a convex corner
        (exact test). The circle test is in floats, in the plane's own axes."""
        corners = [k for k in self.vertices]
        pts = xyz[corners]
        a0, a1, a2 = (xyz[p] for p in self._corners)
        n = np.cross(a1 - a0, a2 - a0)
        nl = np.linalg.norm(n)
        ul = np.linalg.norm(a1 - a0)
        if nl == 0 or ul == 0:
            return
        ux = (a1 - a0) / ul
        vy = np.cross(n / nl, ux)
        rel = pts - a0
        flat = dict(zip(corners, zip((rel @ ux).tolist(), (rel @ vy).tolist())))
        span = float(np.ptp(rel @ ux) + np.ptp(rel @ vy)) or 1.0
        tol = 1e-12 * span**4
        f = self.f
        fixed = set(fixed)
        todo = [e for e in self.edge if e[0] < e[1] and (e[1], e[0]) in self.edge]
        budget = 30 * len(self.vertices) ** 2 + 100
        while todo and budget > 0:
            budget -= 1
            u, v = todo.pop()
            if (min(u, v), max(u, v)) in fixed:
                continue
            k1, k2 = self.edge.get((u, v)), self.edge.get((v, u))
            if k1 is None or k2 is None:
                continue
            w = [p for p in self.tris[k1] if p != u and p != v][0]
            x = [p for p in self.tris[k2] if p != u and p != v][0]
            if _incircle(flat[u], flat[v], flat[w], flat[x]) <= tol:
                continue
            if f.orient(w, x, u) * f.orient(w, x, v) >= 0:
                continue  # not convex: the flip would fold
            self._remove(k1)
            self._remove(k2)
            self._add(u, x, w)
            self._add(x, v, w)
            todo.extend([(u, x), (x, v), (v, w), (w, u)])

    def triangles(self):
        return list(self.tris.values())


def _incircle(a, b, c, d):
    """> 0 when d is inside the circle through a, b, c (counter-clockwise)."""
    adx, ady = a[0] - d[0], a[1] - d[1]
    bdx, bdy = b[0] - d[0], b[1] - d[1]
    cdx, cdy = c[0] - d[0], c[1] - d[1]
    return (
        (adx * adx + ady * ady) * (bdx * cdy - cdx * bdy)
        - (bdx * bdx + bdy * bdy) * (adx * cdy - cdx * ady)
        + (cdx * cdx + cdy * cdy) * (adx * bdy - bdx * ady)
    )


# ----------------------------------------------------------------------------- winding number
def _winding(queries, points, facets, leave_out=None, chunk=16):
    """Generalized winding numbers of closed mesh (points, facets) at the query points
    (about 1 inside, 0 outside), and for each a lower bound of its distance to the mesh.
    leave_out: for each query, the facets (numbers in `facets`) not counted."""
    q = np.asarray(queries, dtype=float).reshape(-1, 3)
    if not len(q):
        return np.zeros(0), np.zeros(0)
    centre = points[facets].reshape(-1, 3).mean(axis=0)
    A = points[facets[:, 0]] - centre
    B = points[facets[:, 1]] - centre
    C = points[facets[:, 2]] - centre
    N = np.cross(B - A, C - A)
    nn = np.linalg.norm(N, axis=1)
    nn[nn == 0] = 1.0
    mid = (A + B + C) / 3.0
    radius = np.max(
        [np.linalg.norm(A - mid, axis=1), np.linalg.norm(B - mid, axis=1),
         np.linalg.norm(C - mid, axis=1)], axis=0)
    q = q - centre
    out = np.empty(len(q))
    near = np.empty(len(q))
    for s in range(0, len(q), chunk):
        qq = q[s : s + chunk, None, :]
        a, b, c = A[None] - qq, B[None] - qq, C[None] - qq
        la = np.linalg.norm(a, axis=2)
        lb = np.linalg.norm(b, axis=2)
        lc = np.linalg.norm(c, axis=2)
        det = np.einsum("qtk,qtk->qt", a, np.cross(b, c))
        den = (
            la * lb * lc
            + np.einsum("qtk,qtk->qt", a, b) * lc
            + np.einsum("qtk,qtk->qt", b, c) * la
            + np.einsum("qtk,qtk->qt", c, a) * lb
        )
        angle = np.arctan2(det, den)
        plane = np.abs(np.einsum("qtk,tk->qt", a, N)) / nn[None]
        ball = np.linalg.norm(mid[None] - qq, axis=2) - radius[None]
        gap = np.maximum(plane, ball)
        if leave_out is not None:
            for r in range(qq.shape[0]):
                skip = leave_out[s + r]
                if skip:
                    angle[r, skip] = 0.0
                    gap[r, skip] = np.inf
        out[s : s + chunk] = angle.sum(axis=1) / (2.0 * math.pi)
        near[s : s + chunk] = gap.min(axis=1)
    return out, near
