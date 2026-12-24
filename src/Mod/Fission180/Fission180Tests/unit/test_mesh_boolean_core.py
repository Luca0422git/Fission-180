# SPDX-License-Identifier: LGPL-2.1-or-later
"""The exact mesh booleans of MESH > Combine (fission180/mesh_boolean_core.py), without
FreeCAD: volumes worked out by hand (boxes) or from each other (Join + Intersect = both
bodies, Cut + Intersect = the target), every result closed. The cases that broke the ways
before it: faces in one plane (boxes side by side, stacked, identical, flush), a body resting
on an edge, big round bodies, surfaces that nearly coincide, bodies turned and rounded to
single precision (faces that are almost, not exactly, in one plane)."""

import math
import os
import random
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from Fission180Tests.headless import work_clock  # noqa: E402
from fission180 import mesh_boolean_core as mb  # noqa: E402

OPS = ("Join", "Cut", "Intersect")


def _weld(points, tris):
    points = np.asarray(points, dtype=float)
    _u, first, inverse = np.unique(
        np.round(points, 9), axis=0, return_index=True, return_inverse=True
    )
    return points[first], inverse.reshape(-1)[np.asarray(tris)]


def box(x, y, z, dx, dy, dz, n=1, flip=False):
    """A box of n x n squares a side (two triangles each, the diagonals one way or the
    other), facets counter-clockwise seen from outside."""
    points, tris = [], []

    def face(o, u, v):
        base = len(points)
        for j in range(n + 1):
            for i in range(n + 1):
                points.append(np.add(np.add(o, np.multiply(u, i / n)), np.multiply(v, j / n)))
        for j in range(n):
            for i in range(n):
                a = base + j * (n + 1) + i
                b, c = a + 1, a + n + 1
                d = c + 1
                if (i + j + flip) % 2:
                    tris.extend([(a, b, d), (a, d, c)])
                else:
                    tris.extend([(a, b, c), (b, d, c)])

    o = np.array([x, y, z], dtype=float)
    X, Y, Z = np.array([dx, 0, 0.0]), np.array([0, dy, 0.0]), np.array([0, 0, dz])
    face(o, Y, X)
    face(o + Z, X, Y)
    face(o, X, Z)
    face(o + Y, Z, X)
    face(o, Z, Y)
    face(o + X, Y, Z)
    return _weld(points, tris)


def sphere(cx, cy, cz, r, around, down):
    """A UV sphere: `around` points on each of `down - 1` rings and the two poles."""
    points = [(cx, cy, cz + r), (cx, cy, cz - r)]
    for j in range(1, down):
        t = math.pi * j / down
        for i in range(around):
            p = 2 * math.pi * i / around
            points.append(
                (cx + r * math.sin(t) * math.cos(p), cy + r * math.sin(t) * math.sin(p),
                 cz + r * math.cos(t))
            )

    def v(j, i):
        return 2 + (j - 1) * around + (i % around)

    tris = []
    for i in range(around):
        tris.append((0, v(1, i), v(1, i + 1)))
        tris.append((1, v(down - 1, i + 1), v(down - 1, i)))
    for j in range(1, down - 1):
        for i in range(around):
            a, b, c, d = v(j, i), v(j, i + 1), v(j + 1, i), v(j + 1, i + 1)
            tris.extend([(a, c, d), (a, d, b)])
    return np.array(points), np.array(tris)


def overlap(a, b):
    v = 1.0
    for k in range(3):
        v *= max(0.0, min(a[k] + a[k + 3], b[k] + b[k + 3]) - max(a[k], b[k]))
    return v


def rotation(rng):
    q = rng.normal(size=4)
    w, x, y, z = q / np.linalg.norm(q)
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


class Base(unittest.TestCase):
    def combine(self, a, b, op, **kw):
        points, facets = mb.boolean(a[0], a[1], b[0], b[1], op, **kw)
        self.assertTrue(mb.is_closed(facets), "%s is not closed" % op)
        return points, facets, mb.signed_volume(points, facets)

    def volumes(self, a, b, want, places=9):
        for op, v in zip(OPS, want):
            got = self.combine(a, b, op)[2]
            self.assertAlmostEqual(got, v, places=places, msg=op)


class Boxes(Base):
    def test_crossing(self):
        self.volumes(box(0, 0, 0, 10, 10, 10), box(5, 2, 2, 10, 6, 6), (1180, 820, 180))

    def test_flush_with_a_side(self):
        self.volumes(box(0, 0, 0, 10, 10, 10, 3), box(5, 0, 2, 10, 6, 6, 2), (1180, 820, 180))

    def test_stacked(self):
        self.volumes(box(0, 0, 0, 10, 10, 10, 4), box(3, 3, 10, 10, 10, 5, 3), (1500, 1000, 0))

    def test_identical_with_other_diagonals(self):
        a, b = box(0, 0, 0, 10, 10, 10, 3), box(0, 0, 0, 10, 10, 10, 3, True)
        self.volumes(a, b, (1000, 0, 1000))

    def test_side_by_side_share_a_face_and_join_into_one(self):
        a, b = box(0, 0, 0, 10, 10, 10, 12), box(10, 0, 0, 10, 10, 10, 17, True)
        self.assertGreater(len(a[1]) + len(b[1]), 5000)
        points, facets, volume = self.combine(a, b, "Join")
        self.assertAlmostEqual(volume, 2000.0, places=9)
        # no wall left inside: no point inside the shared face
        x10 = (np.abs(points[:, 0] - 10) < 1e-12) & np.all(
            (points[:, 1:] > 1e-9) & (points[:, 1:] < 10 - 1e-9), axis=1
        )
        self.assertFalse(np.any(x10))
        self.volumes(a, b, (2000, 1000, 0))

    def test_resting_on_an_edge(self):
        a = box(0, 0, 0, 10, 10, 10)
        p, f = box(-2.5, -2.5, -2.5, 5, 5, 5)
        c, s = math.cos(math.pi / 4), math.sin(math.pi / 4)
        p = p @ np.array([[1, 0, 0], [0, c, -s], [0, s, c]]).T
        p = p + np.array([5, 5, 10 + 2.5 * math.sqrt(2)])
        # (the rotation is not exact: the edge may sink a hair into the box or float above)
        for op, want in zip(OPS, (1125, 1000, 0)):
            self.assertAlmostEqual(self.combine(a, (p, f), op)[2], want, places=6)

    def test_apart(self):
        self.volumes(box(0, 0, 0, 1, 1, 1), box(5, 5, 5, 1, 1, 1), (2, 1, 0))

    def test_random_boxes_on_a_grid(self):
        # (many faces, edges and corners exactly on each other)
        rng = random.Random(7)
        for _ in range(60):
            a = [rng.randint(0, 4) for _ in range(3)] + [rng.randint(1, 4) for _ in range(3)]
            b = [rng.randint(0, 4) for _ in range(3)] + [rng.randint(1, 4) for _ in range(3)]
            ma = box(*a, n=rng.randint(1, 3), flip=rng.random() < 0.5)
            mb_ = box(*b, n=rng.randint(1, 3), flip=rng.random() < 0.5)
            va, vb, vi = a[3] * a[4] * a[5], b[3] * b[4] * b[5], overlap(a, b)
            self.volumes(ma, mb_, (va + vb - vi, va - vi, vi))

    def test_turned_and_rounded_to_single_precision(self):
        # faces that were in one plane are now only almost: they cross at tiny angles
        rng = np.random.default_rng(11)
        pick = random.Random(11)
        for _ in range(25):
            a = [pick.randint(0, 4) for _ in range(3)] + [pick.randint(1, 4) for _ in range(3)]
            b = [pick.randint(0, 4) for _ in range(3)] + [pick.randint(1, 4) for _ in range(3)]
            turn, scale, shift = rotation(rng), rng.uniform(0.1, 100), rng.uniform(-50, 50, 3)

            def moved(m):
                return ((m[0] @ turn.T) * scale + shift).astype(np.float32).astype(float), m[1]

            ma, mb_ = moved(box(*a, n=2)), moved(box(*b, n=pick.randint(1, 3), flip=True))
            va, vb, vi = a[3] * a[4] * a[5], b[3] * b[4] * b[5], overlap(a, b)
            for op, want in zip(OPS, (va + vb - vi, va - vi, vi)):
                got = self.combine(ma, mb_, op)[2] / scale**3
                self.assertLess(abs(got - want), 1e-4 * max(va, vb), op)


class RoundBodies(Base):
    def test_two_spheres_of_10000_faces(self):
        a = sphere(0, 0, 0, 10, 100, 51)
        b = sphere(7, 1, 0.5, 10, 100, 51)
        self.assertEqual((len(a[1]), len(b[1])), (10000, 10000))
        va = mb.signed_volume(*a)
        start = work_clock.start()
        got = {op: self.combine(a, b, op) for op in OPS}
        took = work_clock.since(start)
        self.assertLess(took, 60.0)  # (about 1 s here; generous for slow machines)
        vj, vc, vi = (got[op][2] for op in OPS)
        self.assertAlmostEqual(vj + vi, 2 * va, places=6)
        self.assertAlmostEqual(vc + vi, va, places=6)
        d = math.sqrt(7 * 7 + 1 + 0.25)
        lens = math.pi * (40 + d) * (20 - d) ** 2 / 12
        self.assertLess(abs(vi - lens) / lens, 0.005)
        # the target's points away from the cut are kept exactly
        far = a[0][a[0][:, 0] < -5]
        kept = {tuple(p) for p in got["Join"][0].tolist()}
        self.assertTrue(all(tuple(p) in kept for p in far.tolist()))

    def test_inside_touching_at_the_top(self):
        a, b = sphere(0, 0, 0, 10, 40, 21), sphere(0, 0, 5, 5, 40, 21)
        va, vb = mb.signed_volume(*a), mb.signed_volume(*b)
        _p, _f, vj = self.combine(a, b, "Join")
        _p, _f, vi = self.combine(a, b, "Intersect")
        self.assertAlmostEqual(vj + vi, va + vb, places=6)
        self.assertLess(vi, vb + 1e-9)

    def test_one_sphere_two_ways(self):
        # the same points, the quads split along the other diagonals: the surfaces nearly
        # coincide (pieces thinner than floating point can tell: the exact ray decides)
        a = sphere(0, 0, 0, 10, 8, 5)
        b = (a[0][:, [1, 0, 2]], a[1][:, ::-1])
        va = mb.signed_volume(*a)
        self.assertAlmostEqual(self.combine(a, b, "Join")[2], va, places=6)
        self.assertAlmostEqual(self.combine(a, b, "Intersect")[2], va, places=6)

    def test_random_bodies_agree_with_each_other(self):
        rng = np.random.default_rng(5)
        for _ in range(25):
            shapes = []
            for _k in range(2):
                if rng.random() < 0.5:
                    p, f = sphere(0, 0, 0, rng.uniform(1, 5), int(rng.integers(5, 25)),
                                  int(rng.integers(3, 12)))
                else:
                    p, f = box(0, 0, 0, *rng.uniform(1, 6, 3), n=int(rng.integers(1, 4)))
                p = p @ rotation(rng).T + rng.uniform(-3, 3, 3)
                shapes.append((p.astype(np.float32).astype(float), f))
            a, b = shapes
            va, vb = mb.signed_volume(*a), mb.signed_volume(*b)
            vj, vc, vi = (self.combine(a, b, op)[2] for op in OPS)
            size = max(va, vb)
            self.assertLess(abs(vj + vi - va - vb), 1e-6 * size)
            self.assertLess(abs(vc + vi - va), 1e-6 * size)
            self.assertGreater(vi, -1e-9 * size)


def _together(*meshes):
    """Several meshes as one body (its shells may cross or touch: a body that cuts itself)."""
    points, facets, offset = [], [], 0
    for p, f in meshes:
        points.append(p)
        facets.append(np.asarray(f) + offset)
        offset += len(p)
    return np.vstack(points), np.vstack(facets)


def _with_flat_facet(mesh, near):
    """The mesh with a facet of no area: the facet nearest the point `near` has the
    midpoint m of its first edge u-v, it is split there, and (u, v, m) closes the gap (its
    corners in a line)."""
    p, f = mesh
    f = [tuple(t) for t in np.asarray(f).tolist()]
    centres = np.array([p[list(t)].mean(axis=0) for t in f])
    k = int(np.argmin(np.linalg.norm(centres - np.asarray(near, dtype=float), axis=1)))
    f[0], f[k] = f[k], f[0]
    u, v, w = f[0]
    m = len(p)
    p = np.vstack([p, (p[u] + p[v]) / 2.0])
    f = [(u, m, w), (m, v, w), (u, v, m)] + f[1:]
    return p, np.array(f)


class SelfCrossing(Base):
    """Bodies that cut themselves (two shells crossing, or touching face to face, in one
    body): the old engine kept both shells whole (inner walls left, volume counted twice)."""

    def test_two_crossing_spheres_in_one_body(self):
        s1, s2 = sphere(0, 0, 0, 5, 30, 16), sphere(4, 0.3, 0.2, 5, 30, 16)
        body = _together(s1, s2)
        union = self.combine(s1, s2, "Join")[:2]
        slab = box(-2, -10, -10, 4, 20, 20)
        for op in OPS:
            got = self.combine(body, slab, op)[2]
            want = self.combine(union, slab, op)[2]
            self.assertAlmostEqual(got, want, places=6, msg=op)

    def test_two_boxes_crossing_in_one_body(self):
        body = _together(box(0, 0, 0, 10, 10, 10, 2), box(5, 5, 5, 10, 10, 10, 3))
        far = box(50, 50, 50, 1, 1, 1)
        self.assertAlmostEqual(self.combine(body, far, "Join")[2], 1875 + 1, places=6)

    def test_cubes_stacked_in_one_body_lose_their_inner_wall(self):
        body = _together(box(0, 0, 0, 10, 10, 10, 3), box(0, 0, 10, 10, 10, 10, 4, True))
        tool = box(5, 5, 5, 10, 10, 10, 2)
        for op, want in zip(OPS, (2750, 1750, 250)):
            points, _f, volume = self.combine(body, tool, op)
            self.assertAlmostEqual(volume, want, places=6, msg=op)
            wall = (np.abs(points[:, 2] - 10) < 1e-9) & np.all(
                (points[:, :2] > 1e-9) & (points[:, :2] < 5 - 1e-9), axis=1
            )
            self.assertFalse(np.any(wall), op)

    def test_three_surfaces_meeting_at_a_point(self):
        # the slab's faces cross the spheres' circle of contact: cut lines cross inside
        # triangles there
        s1, s2 = sphere(0, 0, 0, 5, 24, 13), sphere(3, 0, 0, 5, 24, 13)
        body = _together(s1, s2)
        slab = box(1.5 - 0.25, -8, -8, 0.5, 16, 16)
        union = self.combine(s1, s2, "Join")[:2]
        self.assertAlmostEqual(
            self.combine(body, slab, "Intersect")[2], self.combine(union, slab, "Intersect")[2],
            places=6,
        )


class Untangle(Base):
    """mesh_boolean_core.untangle (Convert Mesh, Shell): a closed mesh that cuts itself as
    the body it encloses."""

    def test_two_crossing_spheres_in_one_body(self):
        s1, s2 = sphere(0, 0, 0, 5, 30, 16), sphere(4, 0.3, 0.2, 5, 30, 16)
        points, facets = mb.untangle(*_together(s1, s2))
        self.assertTrue(mb.is_closed(facets))
        want = self.combine(s1, s2, "Join")[2]
        self.assertAlmostEqual(mb.signed_volume(points, facets), want, places=6)

    def test_a_clean_body_is_left_alone(self):
        self.assertIsNone(mb.untangle(*sphere(0, 0, 0, 5, 20, 11)))


class FlatFacets(Base):
    """Facets of no area (corners in a line): the old engine stepped aside for them."""

    def test_a_flat_facet_is_taken_out(self):
        # (the flat facet on the face the bar goes through, at x = 10)
        cube = _with_flat_facet(box(0, 0, 0, 10, 10, 10), (10, 5, 5))
        bar = box(5, 2, 2, 10, 6, 6)
        self.volumes(cube, bar, (1180, 820, 180))
        fine = _with_flat_facet(box(0, 0, 0, 10, 10, 10, 2), (10, 5, 5))
        self.volumes(bar, fine, (1180, 180, 180))


class NearlyCoincident(Base):
    def test_one_sphere_two_ways_at_10000_faces_in_seconds(self):
        # every sliver between the surfaces is a group; the old engine took 19 s here
        a = sphere(0, 0, 0, 10, 100, 51)
        b = (a[0][:, [1, 0, 2]], a[1][:, ::-1])
        va = mb.signed_volume(*a)
        start = work_clock.start()
        volume = self.combine(a, b, "Join")[2]
        took = work_clock.since(start)
        self.assertAlmostEqual(volume, va, places=6)
        self.assertLess(took, 15.0)  # (about 5 s here)


class Behaviour(Base):
    def test_progress_and_cancel(self):
        a, b = sphere(0, 0, 0, 10, 40, 21), sphere(5, 1, 0, 10, 40, 21)
        seen = []
        self.combine(a, b, "Join", progress=seen.append)
        self.assertGreaterEqual(len(seen), 3)
        self.assertEqual(seen, sorted(seen))
        self.assertEqual(seen[0], 0.0)

        def cancel(fraction):
            if fraction > 0:
                raise mb.Cancelled()

        with self.assertRaises(mb.Cancelled):
            mb.boolean(a[0], a[1], b[0], b[1], "Cut", progress=cancel)

    def test_an_open_body_is_refused(self):
        p, f = box(0, 0, 0, 1, 1, 1)
        with self.assertRaises(mb.BooleanError):
            mb.boolean(p, f[1:], *box(0.5, 0, 0, 1, 1, 1), "Join")

    def test_inside_out_bodies_are_turned_round(self):
        p, f = box(0, 0, 0, 10, 10, 10)
        q, g = box(5, 2, 2, 10, 6, 6)
        _p, _f, v = (lambda r: (r[0], r[1], mb.signed_volume(*r)))(
            mb.boolean(p, f[:, ::-1], q, g[:, ::-1], "Cut")
        )
        self.assertAlmostEqual(v, 820.0, places=9)

    def test_unknown_operation(self):
        with self.assertRaises(ValueError):
            mb.boolean(*box(0, 0, 0, 1, 1, 1), *box(0, 0, 0, 1, 1, 1), "Merge")


class Portions(unittest.TestCase):
    """The pairs of triangles that may meet are looked at in portions: all at once took 6 GB of
    memory for a mesh of a million triangles."""

    def test_small_portions_same_pairs(self):
        def wave(z):  # a sheet of 2 x 20 x 20 triangles closed below by a point
            n, points, facets = 21, [], []
            for i in range(n):
                for j in range(n):
                    points.append((i, j, z + 0.4 * ((i * 7 + j * 3) % 5) / 5.0))
            for i in range(n - 1):
                for j in range(n - 1):
                    a, b, c, d = i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1
                    facets += [(a, b, c), (a, c, d)]
            edge = {}
            for f in facets:
                for k in range(3):
                    edge[f[k], f[(k + 1) % 3]] = True
            points.append((10.0, 10.0, z - 30.0))
            facets += [(v, u, len(points) - 1) for u, v in edge if (v, u) not in edge]
            return np.array(points, dtype=float), np.array(facets)

        (pa, fa), (pb, fb) = wave(0.0), wave(0.2)

        def pairs():
            sizes = []
            real = mb._Engine._meeting

            def meeting(engine, tri, ia, ib):
                sizes.append(len(ia))
                return real(engine, tri, ia, ib)

            mb._Engine._meeting = meeting
            try:
                ia, ib = mb._Engine(pa, fa, pb, fb, "Join", None)._pairs()
            finally:
                mb._Engine._meeting = real
            return ia.tolist(), ib.tolist(), sizes

        whole = pairs()
        most, mb.PAIRS_AT_ONCE = mb.PAIRS_AT_ONCE, 50
        try:
            portions = pairs()
        finally:
            mb.PAIRS_AT_ONCE = most
        self.assertGreater(len(whole[0]), 100)
        self.assertEqual(portions[:2], whole[:2])
        self.assertLessEqual(max(portions[2]), 50)
        self.assertGreater(len(portions[2]), 10)



def _box_pairs_before(lo, hi, sa, sb, same):
    """mesh_boolean_core._box_pairs as it was until 2026-12-24 (a triangle over many cells was held against every other one):
    kept as what the faster one must agree with, pair for pair."""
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
    found_a, found_b = [], []
    if len(ka) and len(kb):
        order = np.argsort(kb, kind="stable")
        kb, tb = kb[order], tb[order]
        first = np.searchsorted(kb, ka, side="left")
        last = np.searchsorted(kb, ka, side="right")
        count = last - first
        # (in portions, only the pairs whose boxes meet kept of each: all at once took 6 GB for
        # a mesh of a million triangles)
        total = np.cumsum(count)
        cuts = np.searchsorted(total, np.arange(0, int(total[-1]), mb.PAIRS_AT_ONCE)[1:], "right")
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
    # triangles over many cells: against every triangle of the other set
    for i in sa[big_a]:
        hit = np.nonzero(np.all(lo[sb] <= hi[i], axis=1) & np.all(hi[sb] >= lo[i], axis=1))[0]
        found_a.append(np.full(len(hit), i))
        found_b.append(sb[hit])
    for j in sb[big_b]:
        hit = np.nonzero(np.all(lo[sa] <= hi[j], axis=1) & np.all(hi[sa] >= lo[j], axis=1))[0]
        found_a.append(sa[hit])
        found_b.append(np.full(len(hit), j))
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


class PairsOfBoxes(unittest.TestCase):
    """The search for triangles whose boxes meet: the same pairs, in the same order, as the search before it."""

    def same(self, low, high, split=None):
        low, high = np.asarray(low, dtype=float).reshape(-1, 3), np.asarray(high, dtype=float).reshape(-1, 3)
        every = np.arange(len(low))
        half = len(low) // 2 if split is None else split
        found = 0
        for one, two, alike in ((every, every, True), (every[:half], every[half:], False)):
            was, now = _box_pairs_before(low, high, one, two, alike), mb._box_pairs(low, high, one, two, alike)
            for a, b in zip(was, now):
                self.assertEqual(a.dtype, b.dtype)
                np.testing.assert_array_equal(a, b)
            found += len(now[0])
        return found

    def test_random(self):
        rng, found = np.random.default_rng(5), 0
        for case in range(240):
            n = int(rng.integers(1, 200))
            low = rng.random((n, 3)) * 10.0 ** rng.integers(0, 3)
            size = np.exp(rng.normal(-3, rng.choice([0.1, 1.0, 2.5]), (n, 1))) * rng.random((n, 3))
            size *= rng.random((n, 3)) > 0.2  # (some are flat, or a line, or a point)
            if case % 3 == 0:  # (many just touch)
                low, size = np.round(low, 1), np.round(size, 1)
            if case % 4 == 1:  # (far from the origin, where little is left behind the point)
                low = low + np.array([1e6, -3e7, 2e5])
            found += self.same(low, low + size)
        self.assertGreater(found, 5000)  # (not a test of nothing: 6920 with this seed)

    def test_touching_only(self):
        corner = np.stack(np.meshgrid(*[np.arange(6.0)] * 3, indexing="ij"), axis=-1).reshape(-1, 3)
        # 6 x 6 x 6 cubes, each touching its neighbours at a side, an edge or a corner. Along one axis 6 pairs of a place with
        # itself and 2 x 5 with the next one; less each cube with itself, and each pair once
        low, high = corner, corner + 1.0
        now = mb._box_pairs(low, high, np.arange(216), np.arange(216), True)
        self.assertEqual(len(now[0]), ((6 + 2 * 5) ** 3 - 216) // 2)
        self.same(low, high)
        self.same(low + 1e7, high + 1e7)

    def test_one_over_the_whole_field(self):
        rng = np.random.default_rng(7)
        low = rng.random((3000, 3)) * 100
        high = low + 0.5
        for place in (0, 1500, 2999):
            low[place], high[place] = 0.0, 101.0
        self.assertGreater(self.same(low, high), 2 * 3 * 1400)
        low[[0, 1500, 2999], 2] = high[[0, 1500, 2999], 2] = 50.0  # (and flat ones)
        self.same(low, high)

    def test_nothing_there(self):
        self.assertEqual(self.same(np.zeros((0, 3)), np.zeros((0, 3))), 0)
        self.assertEqual(self.same([[0, 0, 0]], [[1, 1, 1]]), 0)
        self.assertEqual(self.same([[0, 0, 0], [5, 5, 5]], [[1, 1, 1], [6, 6, 6]]), 0)  # (two fields that do not meet)
        self.assertEqual(self.same(np.ones((4, 3)), np.ones((4, 3))), 6 + 4)  # (all in one point)

    def test_memory(self):
        """Large ones beside tiny ones, about what an optimized part has: not noticeably more memory than before."""
        import tracemalloc

        rng = np.random.default_rng(11)
        low = rng.random((20000, 3)) * 30
        high = low + np.where(rng.random((20000, 1)) < 0.1, 8.0, 0.4) * rng.random((20000, 3))
        every, peak = np.arange(len(low)), []
        for search in (_box_pairs_before, mb._box_pairs):
            tracemalloc.start()
            pairs = search(low, high, every, every, True)
            peak.append(tracemalloc.get_traced_memory()[1])
            tracemalloc.stop()
            self.assertGreater(len(pairs[0]), 10000)
        self.assertLess(peak[1], 1.3 * peak[0] + 5e6)


if __name__ == "__main__":
    unittest.main()
