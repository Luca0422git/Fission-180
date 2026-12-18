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
2. Pairs of triangles whose boxes meet are found on a grid (numpy), most are dropped by a
   plane-side test, and each pair left is intersected: a segment where the two cross, or,
   for triangles in one plane, the other's edges inside each. Every new point is an edge of
   one mesh meeting a plane (or a line) of the other: a fraction of integers, kept exact and
   looked up by its value, so the same point found from both sides (or found twice in a
   corner case) is one point.
3. Each triangle that was cut is split along its segments (a constrained triangulation in
   its own plane: points inserted, segments forced in by flipping edges), and each mesh edge
   gets the same new points on both of its triangles, so nothing opens between them.
4. The pieces of each mesh between cut lines are grouped; one generalized winding number
   per group says whether it is inside the other body. Pieces in a plane of the other body
   are kept once (same side) or dropped (opposite sides) as the operation needs.
5. The result is checked: every edge must have as many triangles going one way as the other
   (a closed body). Anything else raises BooleanError and Combine tries another way.

The surfaces away from the cut keep their triangles and points exactly; the new points are
rounded to the nearest float only at the end. Bodies that cut themselves are not supported
(BooleanError). Spec: docs/fission180/parity/mesh.md, Separate, Combine."""

import math
from collections import deque
from fractions import Fraction

import numpy as np

OPERATIONS = ("Join", "Cut", "Intersect")

OUT, IN, SAME, OPPOSITE = 0, 1, 2, 3
_KEEP = {
    # operation: ({labels kept from the target}, {labels kept from the tool}, tool reversed)
    "Join": ({OUT, SAME}, {OUT}, False),
    "Intersect": ({IN, SAME}, {IN}, False),
    "Cut": ({OUT, OPPOSITE}, {IN}, True),
}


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
        raise ValueError("unknown operation %r" % (operation,))
    return _Engine(points_a, facets_a, points_b, facets_b, operation, progress).run()


# ----------------------------------------------------------------------------- exact numbers
def _scale_exponent(values):
    """k such that every value times 2**k is a whole number."""
    v = np.asarray(values, dtype=float).reshape(-1)
    v = v[v != 0]
    if not v.size:
        return 0
    if not np.all(np.isfinite(v)):
        raise BooleanError("a body has a point at infinity")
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
    def __init__(self, pa, fa, pb, fb, operation, progress):
        pa = np.asarray(pa, dtype=float).reshape(-1, 3)
        pb = np.asarray(pb, dtype=float).reshape(-1, 3)
        fa = np.asarray(fa, dtype=np.int64).reshape(-1, 3)
        fb = np.asarray(fb, dtype=np.int64).reshape(-1, 3)
        if not len(fa) or not len(fb):
            raise BooleanError("a body has no faces")
        if not is_closed(fa) or not is_closed(fb):
            raise BooleanError("a body is not closed")
        # outward facing (a body turned inside out would swap inside and outside)
        if signed_volume(pa, fa) < 0:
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
        if not all(whole):
            keep = np.array(whole, dtype=bool)
            self.ma = int(keep[: self.ma].sum())
            self.F = self.F[keep]
            self.T = [t for t, w in zip(self.T, whole) if w]
            if not self.ma or self.ma == len(self.T):
                raise BooleanError("a body has no faces")
        if not is_closed(np.array(self.T, dtype=np.int64)):
            raise BooleanError("a body is not closed")
        self._planes = {}
        self.cons = {}  # triangle -> [(p, q)] segments to keep as edges
        self.copl = {}  # triangle -> [triangles of the other mesh in its plane]
        self.on_edge = {}  # (mesh, lo id, hi id) -> {point ids on that edge}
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
                raise BooleanError("a body has a facet of no area (its corners in a line)")
            found = (nx, ny, nz, nx * a[0] + ny * a[1] + nz * a[2])
            self._planes[t] = found
        return found

    # -- 1. pairs of triangles that may meet ---------------------------------------------
    def _pairs(self):
        P, F, ma = self.P, self.F, self.ma
        tri = P[F]  # (n, 3, 3)
        lo, hi = tri.min(axis=1), tri.max(axis=1)
        la, ha, lb, hb = lo[:ma], hi[:ma], lo[ma:], hi[ma:]
        glo = np.maximum(la.min(axis=0), lb.min(axis=0))
        ghi = np.minimum(ha.max(axis=0), hb.max(axis=0))
        if np.any(glo > ghi):
            return np.zeros(0, np.int64), np.zeros(0, np.int64)
        sa = np.nonzero(np.all(la <= ghi, axis=1) & np.all(ha >= glo, axis=1))[0]
        sb = np.nonzero(np.all(lb <= ghi, axis=1) & np.all(hb >= glo, axis=1))[0]
        if not len(sa) or not len(sb):
            return np.zeros(0, np.int64), np.zeros(0, np.int64)
        ext = np.concatenate([(ha[sa] - la[sa]).max(axis=1), (hb[sb] - lb[sb]).max(axis=1)])
        size = float(np.median(ext))
        span = float((ghi - glo).max())
        if size <= 0:
            size = span if span > 0 else 1.0
        size = max(size, span / 512.0) if span > 0 else size
        dims = np.maximum(1, np.floor((ghi - glo) / size).astype(np.int64) + 1)

        def cells(l, h):
            c0 = np.clip(np.floor((l - glo) / size).astype(np.int64), 0, dims - 1)
            c1 = np.clip(np.floor((h - glo) / size).astype(np.int64), 0, dims - 1)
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

        c0a, na = cells(la[sa], ha[sa])
        c0b, nb = cells(lb[sb], hb[sb])
        big_a = na.prod(axis=1) > 64
        big_b = nb.prod(axis=1) > 64
        ka, ta = expand(sa[~big_a], c0a[~big_a], na[~big_a])
        kb, tb = expand(sb[~big_b], c0b[~big_b], nb[~big_b])
        found_a, found_b = [], []
        if len(ka) and len(kb):
            order = np.argsort(kb, kind="stable")
            kb, tb = kb[order], tb[order]
            first = np.searchsorted(kb, ka, side="left")
            last = np.searchsorted(kb, ka, side="right")
            count = last - first
            owner = np.repeat(np.arange(len(ka)), count)
            idx = np.repeat(first, count) + (
                np.arange(int(count.sum())) - np.repeat(np.cumsum(count) - count, count)
            )
            found_a.append(ta[owner])
            found_b.append(tb[idx])
        # triangles over many cells: against every triangle of the other mesh
        for i in sa[big_a]:
            hit = np.nonzero(np.all(lb[sb] <= ha[i], axis=1) & np.all(hb[sb] >= la[i], axis=1))[0]
            found_a.append(np.full(len(hit), i))
            found_b.append(sb[hit])
        for j in sb[big_b]:
            hit = np.nonzero(np.all(la[sa] <= hb[j], axis=1) & np.all(ha[sa] >= lb[j], axis=1))[0]
            found_a.append(sa[hit])
            found_b.append(np.full(len(hit), j))
        if not found_a:
            return np.zeros(0, np.int64), np.zeros(0, np.int64)
        ia = np.concatenate(found_a).astype(np.int64)
        ib = np.concatenate(found_b).astype(np.int64)
        code = np.unique(ia * (len(lb) + 1) + ib)
        ia, ib = code // (len(lb) + 1), code % (len(lb) + 1)
        keep = np.all(la[ia] <= hb[ib], axis=1) & np.all(lb[ib] <= ha[ia], axis=1)
        ia, ib = ia[keep], ib[keep]
        # drop pairs where one triangle is wholly on one side of the other's plane (sure)
        if len(ia):
            ta3, tb3 = tri[ia], tri[ma + ib]
            off = np.zeros(len(ia), dtype=bool)
            for one, other in ((ta3, tb3), (tb3, ta3)):
                s = [_orient3d_sign(other[:, 0], other[:, 1], other[:, 2], one[:, k]) for k in range(3)]
                off |= ((s[0] > 0) & (s[1] > 0) & (s[2] > 0)) | ((s[0] < 0) & (s[1] < 0) & (s[2] < 0))
            ia, ib = ia[~off], ib[~off]
        return ia, ib + ma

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
        self.cons.setdefault(ta, []).append((lo, hi))
        self.cons.setdefault(tb, []).append((lo, hi))

    def _coplanar(self, ta, tb):
        self.copl.setdefault(ta, []).append(tb)
        self.copl.setdefault(tb, []).append(ta)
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
                    self.cons.setdefault(one, []).append((a, b))

    # -- 3. splitting the cut triangles ---------------------------------------------------
    def _register_edges(self):
        """Points of a triangle's segments on its edges go on the edge, for both of the edge's
        triangles."""
        for t, segs in self.cons.items():
            ids = self.T[t]
            frame = self._frame(t)
            m = self._mesh(t)
            for seg in segs:
                for p in seg:
                    if p in ids:
                        continue
                    for k in range(3):
                        a, b = ids[k], ids[(k + 1) % 3]
                        if frame.orient(a, b, p) == 0:
                            self.on_edge.setdefault((m, min(a, b), max(a, b)), set()).add(p)
                            break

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
            points.update(s)
        # every segment cut at the points on it, and each piece once
        pieces = set()
        for a, b in segs:
            inner = [r for r in points if r != a and r != b and frame.between(a, b, r)]
            if inner:
                chain = [a] + sorted(inner, key=lambda r: frame.param(a, b, r)) + [b]
            else:
                chain = [a, b]
            for u, v in zip(chain, chain[1:]):
                pieces.add((min(u, v), max(u, v)))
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
        intersection_edges.update(pieces)
        return tri.triangles()

    # -- 4. inside or outside --------------------------------------------------------------
    def _coplanar_label(self, t, piece):
        """SAME / OPPOSITE when the piece of t lies on a triangle of the other mesh in its
        plane, else None."""
        partners = self.copl.get(t)
        if not partners:
            return None
        frame = self._frame(t)
        cx, cy, w = frame.centroid(piece)
        n = self._plane(t)
        for o in partners:
            a, b, c = self.T[o]
            if frame.inside_point((cx, cy, w), a, b, c):
                m = self._plane(o)
                same = n[0] * m[0] + n[1] * m[1] + n[2] * m[2] > 0
                return SAME if same else OPPOSITE
        return None

    def run(self):
        self._tick(0.0)
        ia, ib = self._pairs()
        self._tick(0.1)
        n = len(ia)
        for k, (ta, tb) in enumerate(zip(ia.tolist(), ib.tolist())):
            self._intersect(ta, tb)
            if k % 500 == 499:
                self._tick(0.1 + 0.4 * k / n)
        self._tick(0.5)
        self._register_edges()
        touched = set(self.cons) | self._triangles_on_registered_edges()
        touched |= set(self.copl)
        intersection_edges = set()
        refined = [[], []]  # per mesh: (triangle ids, parent, coplanar label)
        n_touched = max(1, len(touched))
        for k, t in enumerate(sorted(touched)):
            m = self._mesh(t)
            for piece in self._split(t, intersection_edges):
                refined[m].append((piece, t, self._coplanar_label(t, piece)))
            if k % 200 == 199:
                self._tick(0.5 + 0.3 * k / n_touched)
        for t in range(len(self.T)):
            if t not in touched:
                refined[self._mesh(t)].append((self.T[t], t, None))
        self._tick(0.8)
        labels = [self._label(refined[m], m, intersection_edges) for m in (0, 1)]
        self._tick(0.95)
        keep_a, keep_b, reverse_b = _KEEP[self.operation]
        out = [tri for (tri, _t, _c), lab in zip(refined[0], labels[0]) if lab in keep_a]
        for (tri, _t, _c), lab in zip(refined[1], labels[1]):
            if lab in keep_b:
                out.append((tri[0], tri[2], tri[1]) if reverse_b else tri)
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

    def _label(self, pieces, m, intersection_edges):
        """OUT / IN / SAME / OPPOSITE of each piece of mesh m against the other mesh."""
        count = len(pieces)
        labels = [None] * count
        parent = list(range(count))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        # pieces meet along an edge that is no cut line: one group
        seen = {}
        directed = {}
        for i, (tri, _t, cop) in enumerate(pieces):
            for k in range(3):
                u, v = tri[k], tri[(k + 1) % 3]
                directed[(u, v)] = directed.get((u, v), 0) + 1
            if cop is not None:
                labels[i] = cop
                continue
            for k in range(3):
                u, v = tri[k], tri[(k + 1) % 3]
                key = (min(u, v), max(u, v))
                if key in intersection_edges:
                    continue
                other = seen.get(key)
                if other is None:
                    seen[key] = i
                else:
                    ra, rb = find(i), find(other)
                    if ra != rb:
                        parent[ra] = rb
        for (u, v), c in directed.items():
            if directed.get((v, u), 0) != c:
                raise BooleanError("splitting the faces left a gap (a body may cut itself)")
        groups = {}
        for i in range(count):
            if labels[i] is None:
                groups.setdefault(find(i), []).append(i)
        if not groups:
            return labels
        other = 1 - m
        lo, hi = (0, self.ma) if other == 0 else (self.ma, len(self.F))
        ov, of = self.P, self.F[lo:hi]
        fl = self._floats()
        queries, owners, candidates = [], [], {}
        for root, members in groups.items():
            tris = np.array([pieces[i][0] for i in members], dtype=np.int64)
            pts = fl[tris]
            area = np.linalg.norm(np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0]), axis=1)
            best = np.argsort(-area, kind="stable")[:3]
            candidates[root] = [tuple(tris[b]) for b in best.tolist()]
            for b in best.tolist():
                queries.append(pts[b].mean(axis=0))
                owners.append(root)
        wn, gap = _winding(np.array(queries), ov, of)
        # a query closer to the other body than this may be on the wrong side of it once
        # rounded to floats (two surfaces that nearly coincide): those go to the exact ray
        size = float(np.abs(self.P).max()) + float(np.ptp(self.P, axis=0).max())
        close = 1e-7 * size
        verdict = {}
        for root, w, g in zip(owners, wn.tolist(), gap.tolist()):
            near = abs(w - round(w)) if g > close else 1.0
            if root not in verdict or near < verdict[root][0]:
                verdict[root] = (near, w)
        for root, members in groups.items():
            near, w = verdict[root]
            if near < WINDING_SURE:
                inside = w > 0.5
            else:
                # too close to the other body's surface for floating point (a sliver between
                # two surfaces that nearly coincide): an exact ray decides
                inside = self._ray_inside(candidates[root], of)
            lab = IN if inside else OUT
            for i in members:
                labels[i] = lab
        return labels

    def _ray_inside(self, tris, facets):
        """Whether a piece (one of `tris`, tried in turn) is inside the closed mesh `facets`
        (input vertex numbers), by the parity of an exact ray's crossings."""
        other = [tuple(self.vid[i] for i in f) for f in facets.tolist()]
        corners = np.array(other, dtype=np.int64)
        for tri in tris:
            q = _centroid3(self.hom, tri)
            for d in _RAY_DIRECTIONS:
                count = _ray_crossings(self.hom, self._floats_scaled(), corners, other, q, d)
                if count is not None:
                    return count % 2 == 1
        raise BooleanError("a piece could not be told inside or outside")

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
        if not is_closed(f):
            raise BooleanError("the result is not closed")
        used, inverse = np.unique(f.reshape(-1), return_inverse=True)
        points = self._floats()[used]
        return points, inverse.reshape(-1, 3)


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


def _ray_crossings(hom, fs, corners, tris, q, d):
    """How many triangles the ray from exact point q along the whole-number direction d
    crosses (exact), or None when it passes through an edge or a corner, or q lies in a
    triangle's plane (try another)."""
    qf = np.array([q[0] / q[3], q[1] / q[3], q[2] / q[3]])
    D = np.array(d, dtype=float)
    a, b, c = fs[corners[:, 0]] - qf, fs[corners[:, 1]] - qf, fs[corners[:, 2]] - qf
    big = max(float(np.abs(fs).max()), float(np.abs(qf).max()))
    slack = 4.0 * big * 2.0**-52  # q and the points are off by up to one rounding each
    dl = float(np.abs(D).sum())
    n = np.cross(b - a, c - a)
    # error bounds: floating-point rounding (1e-14 of the sizes) plus the inputs' own
    # rounding (slack on each coordinate) carried through
    nd = n @ D
    side = np.einsum("ij,ij->i", n, a)  # n.(a - q)
    la, lb, lc = np.abs(a).sum(axis=1), np.abs(b).sum(axis=1), np.abs(c).sum(axis=1)
    lab, lca = np.abs(b - a).sum(axis=1), np.abs(a - c).sum(axis=1)
    nl = np.abs(n).sum(axis=1)
    dn = 8.0 * slack * (lab + lca + slack)  # how far off n can be
    e_nd = 1e-14 * nl * dl + dn * dl + 1e-300
    e_side = 1e-14 * (nl + lab * lca) * la + dn * (la + slack) + 2.0 * slack * nl + 1e-300
    eab = np.cross(a, b) @ D
    ebc = np.cross(b, c) @ D
    eca = np.cross(c, a) @ D

    def edge_bound(l1, l2):
        return 1e-14 * dl * l1 * l2 + 4.0 * dl * slack * (l1 + l2 + slack) + 1e-300

    f_ab, f_bc, f_ca = edge_bound(la, lb), edge_bound(lb, lc), edge_bound(lc, la)

    def sure(v, e):
        return np.where(v > e, 1, np.where(v < -e, -1, 0))

    S, N = sure(side, e_side), sure(nd, e_nd)
    E1, E2, E3 = sure(eab, f_ab), sure(ebc, f_bc), sure(eca, f_ca)
    # the ray meets the plane ahead when q's side (sign of n.(q - a) = -S) and the
    # direction (N) point opposite ways: S and N of one sign
    ahead = S * N > 0
    apart = S * N < 0  # the plane is behind q
    apart |= (E1 * E2 < 0) | (E2 * E3 < 0) | (E1 * E3 < 0)
    cross = ahead & (E1 * E2 > 0) & (E2 * E3 > 0)
    count = int(np.count_nonzero(cross & ~apart))
    Q = q[:3]
    W = q[3]
    for k in np.nonzero(~apart & ~cross)[0].tolist():
        A, B, C = (hom[p] for p in tris[k])
        u = (A[0] * W - Q[0], A[1] * W - Q[1], A[2] * W - Q[2])  # (a - q) * W
        v = (B[0] * W - Q[0], B[1] * W - Q[1], B[2] * W - Q[2])
        w = (C[0] * W - Q[0], C[1] * W - Q[1], C[2] * W - Q[2])
        nn = _cross3(_sub3(v, u), _sub3(w, u))
        sd = _sgn(_dot3(nn, u))  # sign of n.(a - q)
        sn = _sgn(_dot3(nn, d))
        if sd == 0:
            return None  # q in the triangle's plane
        if sn == 0 or sd != sn:
            continue  # parallel, or the plane is behind
        y1 = _sgn(_dot3(_cross3(u, v), d))
        y2 = _sgn(_dot3(_cross3(v, w), d))
        y3 = _sgn(_dot3(_cross3(w, u), d))
        if (y1 and y2 and y1 != y2) or (y2 and y3 and y2 != y3) or (y1 and y3 and y1 != y3):
            continue
        if y1 == 0 or y2 == 0 or y3 == 0:
            return None  # through an edge or a corner
        count += 1
    return count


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
        raise BooleanError("a point fell outside its triangle")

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
                raise BooleanError("a point lies on a cut line it was not split at")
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
            raise BooleanError("a cut line could not be put in")
        guard = 0
        limit = 50 * (len(crossing) + 4) ** 2
        f = self.f
        while crossing:
            guard += 1
            if guard > limit:
                raise BooleanError("cut lines cross each other (a body may cut itself)")
            u, v = crossing.popleft()
            k1, k2 = self.edge.get((u, v)), self.edge.get((v, u))
            if k1 is None or k2 is None:
                raise BooleanError("cut lines cross each other (a body may cut itself)")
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
def _winding(queries, points, facets, chunk=16):
    """Generalized winding numbers of closed mesh (points, facets) at the query points
    (about 1 inside, 0 outside), and for each a lower bound of its distance to the mesh."""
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
        out[s : s + chunk] = np.arctan2(det, den).sum(axis=1) / (2.0 * math.pi)
        plane = np.abs(np.einsum("qtk,tk->qt", a, N)) / nn[None]
        ball = np.linalg.norm(mid[None] - qq, axis=2) - radius[None]
        near[s : s + chunk] = np.maximum(plane, ball).min(axis=1)
    return out, near
