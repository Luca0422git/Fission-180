# SPDX-License-Identifier: LGPL-2.1-or-later
"""mesh_near_core: the MESH tools' picking (the face under a line, a brush, a box, what is in
view, Grow, Shrink ...) without going through all faces of a big mesh. The same questions are
asked here face by face in plain Python, and the answers compared. Runs without FreeCAD."""

import unittest

import numpy as np

from fission180 import mesh_core as mc
from fission180 import mesh_fast_core as fast
from fission180 import mesh_near_core as near
from Fission180Tests.unit.test_mesh_core import box
from Fission180Tests.unit.test_mesh_edit_core import grid, top_facets
from Fission180Tests.unit.test_mesh_fast_core import ball, join

LOOK = np.array([-0.4, 0.7, -0.59])
LOOK = LOOK / np.linalg.norm(LOOK)


def scene():
    """A ball, a small one in front of it, a flat sheet across both and one large triangle: some
    faces hide others, and they are of all sizes."""
    sheet = grid(9, 30.0)
    points, faces = join(
        ball(17, 23),
        ball(9, 12, 3.0, tuple(-15.0 * LOOK)),
        (np.array(sheet[0], np.float32) - (15, 15, 4), np.array(sheet[1], np.int32)),
        (np.array([(-20, 0, 12), (9, -14, 10), (3, 18, 11)], np.float32), np.array([(0, 1, 2)])),
    )
    mixed = np.random.default_rng(3).permutation(len(faces))
    return points, faces[mixed]


# -- the same, asked of every face ----------------------------------------------------------------
def hits(points, faces, start, way):
    """How far along the line each face is met (inf: it is not)."""
    a, b, c = (points[faces[:, k]].astype(float) for k in range(3))
    out = np.cross(b - a, c - a)
    flat = out @ way
    with np.errstate(divide="ignore", invalid="ignore"):
        far = ((a - start) * out).sum(axis=1) / flat
    at = start + far[:, None] * way
    met = np.abs(flat) > 1e-12
    for p, q in ((a, b), (b, c), (c, a)):
        met &= (np.cross(q - p, at - p) * out).sum(axis=1) >= -1e-9
    return np.where(met & (far >= 0), far, np.inf)


def brush(points, faces, seed, radius):
    middle = points[faces].astype(float).mean(axis=1)
    edges = {}
    for i, f in enumerate(faces.tolist()):
        for u, v in zip(f, f[1:] + f[:1]):
            edges.setdefault((min(u, v), max(u, v)), []).append(i)
    found, todo = {seed}, [seed]
    while todo:
        f = faces[todo.pop()].tolist()
        for u, v in zip(f, f[1:] + f[:1]):
            for g in edges[(min(u, v), max(u, v))]:
                if g not in found and np.linalg.norm(middle[g] - middle[seed]) <= radius:
                    found.add(g)
                    todo.append(g)
    return sorted(found)


class Picking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.points, cls.faces = scene()
        cls.near = near.Near(cls.points, cls.faces)

    def test_the_face_under_a_line(self):
        rng = np.random.default_rng(5)
        side = np.cross(LOOK, (0, 0, 1.0))
        met = 0
        for _ in range(60):
            at = rng.uniform(-14, 14, 2)
            start = at[0] * side + at[1] * np.cross(side, LOOK) - 60 * LOOK
            fars = hits(self.points, self.faces, start, LOOK)
            found = self.near.hit(start, LOOK)
            if not np.isfinite(fars).any():
                self.assertIsNone(found)
                continue
            met += 1
            self.assertAlmostEqual(found[1], fars.min(), 6)
            self.assertEqual(found[0], np.argmin(fars))
        self.assertGreater(met, 30)

    def test_a_line_through_a_corner_slips_through_nowhere(self):
        points, faces = ball(30, 40)
        one = near.Near(points, faces)
        for corner in points[::50].astype(float):
            way = -corner / np.linalg.norm(corner)
            face, far, where = one.hit(corner - 40 * way, way)
            self.assertAlmostEqual(far, 40.0, 4)
            self.assertLess(np.linalg.norm(np.array(where) - corner), 1e-4)
            self.assertIn(True, [np.allclose(points[i], corner) for i in faces[face]])

    def test_the_brush(self):
        for seed in range(0, len(self.faces), 97):
            for radius in (0.0, 2.0, 5.0, 100.0):
                found = self.near.around(seed, radius).tolist()
                self.assertEqual(found, brush(self.points, self.faces, seed, radius))

    def test_box_and_lasso(self):
        matrix = np.eye(4) * 0.05
        matrix[3, 3] = 1.0
        screen = (self.points[:, :2].astype(float) * 0.05 + 1.0) * 0.5 * (800, 600)
        lasso = [(200, 150), (620, 180), (430, 300), (640, 480), (180, 420)]
        for polygon in (lasso, [(300, 200), (500, 200), (500, 400), (300, 400)]):
            inside = [mc.point_in_polygon_2d(tuple(p), polygon) for p in screen.tolist()]
            for crossing, rule in ((False, all), (True, any)):
                want = [i for i, f in enumerate(self.faces) if rule(inside[k] for k in f)]
                self.assertGreater(len(want), 5)
                found = self.near.in_polygon(matrix, 800, 600, polygon, crossing)
                self.assertEqual(found.tolist(), want)

    def test_facing_and_in_view(self):
        """In view: nothing lies on the line of sight to the face's centre, in front of it."""
        every = np.arange(len(self.faces))
        middle = self.points[self.faces].astype(float).mean(axis=1)
        for eye in (None, -45.0 * LOOK):
            facing = self.near.facing(every, LOOK, eye)
            for i in every[::7]:
                a, b, c = self.points[self.faces[i]].astype(float)
                way = LOOK if eye is None else middle[i] - eye
                self.assertEqual(i in facing, np.cross(b - a, c - a) @ way < 0)
            seen = self.near.in_view(facing, LOOK, eye)
            want = []
            for i in facing.tolist():
                way = LOOK if eye is None else (middle[i] - eye) / np.linalg.norm(middle[i] - eye)
                start = middle[i] - 200 * LOOK if eye is None else eye
                far = (middle[i] - start) @ way
                if hits(self.points, self.faces, start, way).min() >= far - 1e-4 * self.near.size():
                    want.append(i)
            self.assertEqual(seen.tolist(), want)
            self.assertLess(len(want), len(facing))
            self.assertGreater(len(want), 100)

    def test_in_view_can_be_stopped(self):
        class Stop(Exception):
            pass

        def tick(done):
            self.assertTrue(0.0 <= done <= 1.0)
            raise Stop

        with self.assertRaises(Stop):
            self.near.in_view(np.arange(len(self.faces)), LOOK, tick=tick)

    def test_grow_shrink_and_the_rest(self):
        faces = self.faces.tolist()
        picked = self.near.around(3, 4.0)
        corners = {p for i in picked for p in faces[i]}
        grown = [i for i, f in enumerate(faces) if corners & set(f)]
        self.assertEqual(self.near.grow(picked).tolist(), grown)
        outside = {p for i, f in enumerate(faces) if i not in set(grown) for p in f}
        rest = [i for i in grown if not outside & set(faces[i])]
        self.assertEqual(self.near.shrink(np.array(grown)).tolist(), rest)
        self.assertEqual(len(self.near.others(picked)), len(faces) - len(picked))
        whole = self.near.connected(picked[:1]).tolist()
        self.assertEqual(whole, brush(self.points, self.faces, int(picked[0]), 1e9))


class Small(unittest.TestCase):
    def test_grow_and_shrink_a_sheet(self):
        points, faces = grid(6)
        one = near.Near(points, faces)
        grown = one.grow([30])
        self.assertGreater(len(grown), 3)
        self.assertEqual(one.shrink(grown).tolist(), [30])
        everything = list(range(len(faces)))
        self.assertEqual(one.shrink(everything).tolist(), everything)  # no face outside

    def test_the_top_of_a_box(self):
        points, faces = box()
        one = near.Near(points, faces)
        top = top_facets(points, faces, 5.0)
        self.assertEqual(one.facing(range(len(faces)), (0.0, 0.0, -1.0)).tolist(), top)
        self.assertEqual(one.mean_normal(top), (0.0, 0.0, 1.0))
        self.assertAlmostEqual(one.centre_of(top)[2], 5.0)
        self.assertIsNone(one.mean_normal(range(len(faces))))

    def test_whole_groups(self):
        self.assertEqual(near.of_groups([0] * 3 + [1] * 3, [4]).tolist(), [3, 4, 5])
        self.assertEqual(near.of_groups([], [4, 2]).tolist(), [2, 4])

    def test_picked_faces_read_like_a_list(self):
        some = near.Faces([5, 2, 2])
        self.assertEqual(some, [2, 5])
        self.assertFalse(near.Faces())
        self.assertEqual(near.Faces(), [])
        self.assertNotEqual(some, [])
        self.assertEqual(some.joined(np.array([3])), [2, 3, 5])
        self.assertIs(some.joined(np.array([5])), some)
        self.assertEqual(some.joined(np.array([5, 9]), remove=True), [2])
        self.assertIs(some.joined(np.array([9]), remove=True), some)


class WorkDone(unittest.TestCase):
    """How many faces are looked at, not how long it takes."""

    def test_a_click_and_a_brush_look_at_few_faces(self):
        points, faces = ball(300, 340)  # 204,000 faces
        faces = faces[np.random.default_rng(2).permutation(len(faces))]
        one = near.Near(points, faces)
        face, _far, _at = one.hit((0.3, 0.2, 30.0), (0.0, 0.0, -1.0))
        self.assertLess(one.looked, len(faces) // 20)
        one.looked = 0
        self.assertGreater(len(one.around(face, 0.5)), 50)
        self.assertLess(one.looked, len(faces) // 10)

    def test_what_is_in_view_is_asked_of_the_faces_over_it(self):
        """Not every picked face of every face: a ray through all of them for each picked face
        did not end within 8 minutes for a window on a million faces."""
        points, faces = ball(120, 170)
        one = near.Near(points, faces)
        look = (0.0, 0.0, -1.0)
        picked = one.facing(np.arange(len(faces)), look)
        self.assertGreater(len(picked), 20000)
        self.assertEqual(len(one.in_view(picked, look)), len(picked))
        self.assertLess(one.looked, 300 * len(picked))  # (all pairs: 40,800 for each)

    def test_a_given_order_is_used(self):
        points, faces = ball()
        order = fast.near_order(points, faces)
        one = near.Near(points, faces, order)
        self.assertEqual(len(one.around(0, 100.0)), len(faces))
        self.assertIs(one._order, order)


if __name__ == "__main__":
    unittest.main()
