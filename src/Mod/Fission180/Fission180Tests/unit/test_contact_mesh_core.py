# SPDX-License-Identifier: LGPL-2.1-or-later
"""contact_mesh: where parts of a big design touch, by their triangles. Boxes turned every way are
compared with the exact answer (two boxes are apart when one of 15 directions tells them apart), balls
with their radii. Runs without FreeCAD."""

import itertools
import unittest
from unittest import mock

try:
    import numpy as np

    from fission180 import contact_mesh as cm
except ImportError:  # (numpy comes with FreeCAD, not with every Python)
    np = cm = None

LONG, POST = (20.0, 8.0, 8.0), (6.0, 6.0, 30.0)


def box(size):
    """A box from (0, 0, 0) to `size`: two triangles a side."""
    corners, faces = [], []
    for axis, side in itertools.product(range(3), (0, 1)):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        four = np.zeros((4, 3))
        four[:, axis] = size[axis] * side
        four[1:3, u], four[2:, v] = size[u], size[v]
        if not side:
            four = four[::-1]
        corners += [four[[0, 1, 2]], four[[0, 2, 3]]]
        faces += [2 * axis + side] * 2
    return cm.Net(np.array(corners), np.array(faces), [True] * 6, [True] * 6)


def ball(radius, n=24):
    """One curved face; no triangle is farther from the real ball than it says."""
    down, round_ = np.linspace(0, np.pi, n + 1), np.linspace(0, 2 * np.pi, 2 * n + 1)[:-1]
    at = radius * np.stack(
        [np.outer(np.sin(down), np.cos(round_)), np.outer(np.sin(down), np.sin(round_)),
         np.outer(np.cos(down), np.ones(2 * n))], axis=2,
    )  # fmt: skip
    corners = []
    for i, j in itertools.product(range(n), range(2 * n)):
        a, b, c, d = at[i, j], at[i + 1, j], at[i + 1, (j + 1) % (2 * n)], at[i, (j + 1) % (2 * n)]
        corners += [(a, b, c), (a, c, d)]
    return cm.Net(np.array(corners), np.zeros(len(corners), dtype=int), [False], [False])


def at(place, turn=np.eye(3)):
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = turn, place
    return m


def turned(rng):
    q = rng.normal(size=4)
    w, x, y, z = q / np.linalg.norm(q)
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


def overlap(m, one, other):
    """How deep two boxes are in each other (below 0: at least that far apart)."""
    turn = m[:3, :3]
    axes = [*np.eye(3), *turn.T, *(np.cross(a, b) for a in np.eye(3) for b in turn.T)]
    first = np.array(list(itertools.product(*[(0, s) for s in one])))
    second = np.array(list(itertools.product(*[(0, s) for s in other]))) @ turn.T + m[:3, 3]
    deep = []
    for axis in axes:
        size = np.linalg.norm(axis)
        if size > 1e-9:
            p, q = first @ axis / size, second @ axis / size
            deep.append(min(p.max() - q.min(), q.max() - p.min()))
    return min(deep)


def said(one, other, m, near=0.3):
    """(the least room of two parts, whether they cross with no way out known)."""
    spots, _far = cm.spots([(one, other, m)], near)[0]
    return min([s.room for s in spots], default=near), any(s.lost for s in spots)


@unittest.skipUnless(np, "numpy")
class ContactMesh(unittest.TestCase):
    def test_boxes_every_way(self):
        rng = np.random.default_rng(5)
        one, other = box(LONG), box(POST)
        for want in (0.14, 0.05, 0.005, -0.003, -0.05):  # mm in each other
            for n in range(40):
                turn = turned(rng) if n % 3 else np.eye(3)
                way = rng.normal(size=3)
                way /= np.linalg.norm(way)
                start = np.array(LONG) / 2 - turn @ (np.array(POST) / 2)
                low, high = 0.0, 60.0
                for _ in range(50):
                    half = 0.5 * (low + high)
                    if overlap(at(start + way * half, turn), LONG, POST) > want:
                        low = half
                    else:
                        high = half
                room, lost = said(one, other, at(start + way * low, turn))
                if want > 0:
                    self.assertTrue(lost or room < -1e-3, (want, n, room))
                else:
                    self.assertFalse(lost, (want, n))
                    self.assertGreaterEqual(room, -want - 1e-4, (want, n))

    def test_side_by_side_is_not_in_each_other(self):
        """Blocks that lie flush, their edges and corners anywhere along each other."""
        rng = np.random.default_rng(6)
        one, other = box(LONG), box(POST)
        for n in range(80):
            place = np.array([rng.uniform(-b, a) for a, b in zip(LONG, POST)])
            for k in range(3):
                if rng.random() < 0.4:
                    ends = 0.0, LONG[k] - POST[k], LONG[k] - 0.2, 0.1 - POST[k], 0.05
                    place[k] = rng.choice(ends)
            axis = n % 3
            place[axis] = LONG[axis] if n % 2 else -POST[axis]
            room, lost = said(one, other, at(place))
            self.assertFalse(lost, place)
            self.assertGreaterEqual(room, -1e-6, place)

    def test_balls_are_right_to_what_is_promised(self):
        one = ball(1.0)
        for gap in (0.2, 0.05, 0.0, -0.05, -0.1):
            spots, _far = cm.spots([(one, one, at((0.6 * (2 + gap), 0, 0.8 * (2 + gap))))], 0.5)[0]
            self.assertEqual(len(spots), 1)
            self.assertAlmostEqual(spots[0].loose, 2 * cm.FINE)
            self.assertLessEqual(abs(spots[0].room - gap), 2 * cm.FINE, gap)
            _p, _q, way = spots[0].points[0]
            self.assertGreater(0.6 * way[0] + 0.8 * way[2], 0.99)

    def test_the_room_of_parts_that_are_not_near(self):
        """It was hardly more than was asked for, and they were looked at again at each small step."""
        one = ball(1.0)
        for gap in (0.35, 0.6, 1.5, 5.0):
            found, room = cm.spots([(one, one, at((0.6 * (2 + gap), 0, 0.8 * (2 + gap))))], 0.3)[0]
            self.assertEqual(found, [])
            self.assertGreaterEqual(room, min(gap, 2.0) - 1e-3, gap)
            if gap < 2.0:
                self.assertLessEqual(room, gap + 2 * cm.FINE)

    def test_parts_that_hardly_move_are_not_searched_again(self):
        """What is near is kept from look to look, and every look says what the first one there would."""
        rng = np.random.default_rng(7)
        for one, other, place in ((box(LONG), box(POST), (3, 1, 8.1)), (ball(3.0), ball(3.0), (0, 0, 6.1))):
            searched, close = [], cm._close
            for n in range(30):
                small = np.eye(3) + 2e-3 * np.cross(np.eye(3), rng.normal(size=3))
                turn = np.linalg.qr(small)[0]
                turn = turn * np.sign(np.diag(turn))
                m = at(np.array(place) + rng.uniform(-0.05, 0.05, 3), turn)
                fresh = [cm.Net(x.corners, x.faces, x.flat, x.straight) for x in (one, other)]
                alone = cm.spots([(*fresh, m)], 0.3)[0][0]
                with mock.patch.object(cm, "_close", lambda *a: searched.append(n) or close(*a)):
                    again = cm.spots([(one, other, m)], 0.3)[0][0]
                first, second = ([(s.i, s.k, s.lost) for s in x] for x in (alone, again))
                self.assertTrue(first)
                self.assertEqual(first, second)
                for a, b in zip(alone, again):
                    self.assertAlmostEqual(a.room, b.room, 9)
            self.assertLessEqual(len(searched), 3, searched)

    def test_many_at_once_say_what_each_says_alone(self):
        one, other = box(LONG), box(POST)
        asked = [(one, other, at((3, 1, 8 + g))) for g in (0.1, -0.05, 3.0)]
        asked += [(other, one, at((40, 0, 0))), (one, one, at((20.0, 8.0, 0.0)))]
        for alone, together in zip(asked, cm.spots(asked, 0.3)):
            single = cm.spots([alone], 0.3)[0]
            self.assertAlmostEqual(single[1], together[1])
            first, second = ([(s.i, s.k, s.room) for s in x[0]] for x in (single, together))
            self.assertEqual(first, second)

    def test_any_number_of_triangles(self):
        """The tree's lowest boxes are not all full, some hold nothing at all."""
        whole = box(LONG)
        for n in range(1, 13):
            some = cm.Net(whole.corners[:n], whole.faces[:n], [True] * 6, [True] * 6)
            for place in ((0, 0, 0), (0, 0, 8.1), (20, 8, 8), (500, 0, 0)):
                for one, other in ((some, whole), (whole, some), (some, some)):
                    self.assertEqual(len(cm.spots([(one, other, at(place))], 0.3)[0]), 2)
                    cm.drawn(one, other, at(place))
        # small ones spread wide: boxes that meet, with nothing in them that does
        rng = np.random.default_rng(1)
        for _ in range(400):
            one, other = (
                cm.Net(
                    rng.uniform(0, 10, (n, 1, 3)) + rng.uniform(0, 0.5, (n, 3, 3)),
                    np.arange(n), [True] * n, [True] * n,
                )
                for n in rng.integers(9, 14, 2)
            )  # fmt: skip
            self.assertEqual(len(cm.spots([(one, other, at(rng.uniform(-6, 6, 3)))], 0.1)[0]), 2)

    def test_drawn_deep_into_each_other(self):
        one, other = box(LONG), box(POST)
        self.assertTrue(cm.drawn(one, other, at((5, 1, -10))))
        self.assertFalse(cm.drawn(one, other, at((5, 1, 8))))
        self.assertFalse(cm.drawn(one, other, at((5, 1, 50))))


if __name__ == "__main__":
    unittest.main()
