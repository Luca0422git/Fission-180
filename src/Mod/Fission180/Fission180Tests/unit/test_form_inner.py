# SPDX-License-Identifier: LGPL-2.1-or-later
"""The inside of a form's wall (fission180/form_inner.py), without FreeCAD: how far it is from the outside is
measured again here, on the finest small faces of both and by brute force."""

import unittest

import numpy as np

from Fission180Tests.headless import form_solid_search as search
from fission180 import form_inner as fi
from fission180 import form_subdiv as fs
from fission180 import form_tools

form_tools.load()


def cage(*edits):
    made = search.replay(list(edits))
    return made[-1] if isinstance(made, tuple) else made


def distance(places, made, use):
    """The distance of each place from the surface's small faces."""
    quads = made.quads[use]
    corner = np.concatenate([made.points[quads[:, [0, 1, 2]]], made.points[quads[:, [0, 2, 3]]]])
    middle = corner.mean(axis=1)
    out = []
    for place in places:
        near = np.argsort(np.linalg.norm(middle - place, axis=1))[:60]
        out.append(fi._to_triangles(np.repeat(place[None], len(near), axis=0), corner[near]).min())
    return np.array(out)


def wall(form, depth, opening=()):
    """(thinnest, thickest) at 150 places of the inside, but not where a crease keeps it further away."""
    inner, _source = fi.Walls(form).inside(depth, opening)
    made = fs.Refined(form, 5)
    places = fs.Refined(inner, 2).points
    places = places[np.random.default_rng(5).permutation(len(places))[:150]]
    far = distance(places, made, ~np.isin(made.source, list(opening)))
    return far.min(), far.max(), inner


BOX = {"do": "box", "length": 50, "width": 40, "height": 20}
BALL = {"do": "sphere", "diameter": 40}


class Inside(unittest.TestCase):
    def test_ball(self):
        for depth in (0.8, 3.0, -2.0):
            low, high, _inner = wall(cage(BALL), depth)
            self.assertAlmostEqual(low, abs(depth), delta=0.03 * abs(depth))
            self.assertAlmostEqual(high, abs(depth), delta=0.03 * abs(depth))

    def test_sharp_box_is_exact(self):
        """A box with all its lines creased: its inside is the box 2 mm smaller all round, to the last figure."""
        inner, source = fi.Walls(cage(BOX, {"do": "crease", "pick": {"edges": "all"}})).inside(2.0)
        size = np.ptp(fs.limit(inner)(inner.points), axis=0)
        np.testing.assert_allclose(size, [46, 36, 16], atol=1e-9)
        self.assertEqual(len(source), len(inner.faces))

    def test_opening_stays_in_its_plane(self):
        form = cage(BOX, {"do": "crease", "pick": {"edges": "all"}})
        points = fs.limit(form)(form.points)
        top = {f for f, face in enumerate(form.faces) if np.ptp(points[list(face)][:, 2]) < 1e-9
               and points[face[0]][2] > points[:, 2].mean()}  # fmt: skip
        inner, _source = fi.Walls(form).inside(2.0, top)
        spots = fs.limit(inner)(inner.points)
        np.testing.assert_allclose(np.ptp(spots, axis=0), [46, 36, 18], atol=1e-9)
        self.assertAlmostEqual(spots[:, 2].max(), points[:, 2].max(), delta=1e-9)

    def test_crease_that_runs_out(self):
        """One line of a ball sharp: OpenCASCADE offsets no such part at all."""
        form = cage(BALL, {"do": "crease", "pick": {"edges": [[0, 0, 20]]}})
        self.assertEqual(len(form.creases), 1)
        low, high, _inner = wall(form, 1.5)
        self.assertAlmostEqual(low, 1.5, delta=0.05)
        self.assertAlmostEqual(high, 1.5, delta=0.05)

    def test_leaning_sides_make_room(self):
        """A thick sheet with leaning sides, sharp all round, and a hole in it (a face mask): the short edge at a
        corner slides along itself. It was refused as bent too tightly at every wall over 0.1 mm."""
        form = cage(
            {"do": "plane", "length": 180, "width": 140, "length_faces": 6, "width_faces": 6},
            {"do": "move", "pick": {"points": {"box": [-70, -50, -5, 70, 50, 5]}}, "by": [0, 0, 30]},
            {"do": "delete", "pick": {"faces": {"near": [45, 35, 20], "count": 1}}},
            {"do": "thicken", "thickness": 4})  # fmt: skip
        low, high, _inner = wall(form, 1.0)
        self.assertGreater(low, 0.94)
        self.assertLess(high, 1.06)

    def test_uneven_is_told(self):
        """Between two hundredths and a tenth of its thickness off, a wall is made and said to be."""
        walls = fi.Walls(cage(BALL))
        walls.inside(3.0)
        self.assertIsNone(walls.uneven(3.0))

    def test_spread(self):
        """Three places in a row between two held at 4 and 0: evenly between them."""
        a, b = np.array([0, 1, 1, 2]), np.array([1, 0, 2, 1])
        got = fi._spread(a, b, np.ones(4), np.array([2.0, 2.0, 2.0]), np.array([[4.0], [0.0], [0.0]]).repeat(3, 1))
        np.testing.assert_allclose(got[:, 0], [3, 2, 1], atol=1e-9)

    def test_too_thick_folds(self):
        walls = fi.Walls(cage({"do": "torus", "diameter_1": 60, "diameter_2": 16}))
        walls.inside(3.0)
        with self.assertRaises(fi.Folded):
            walls.inside(9.0)
        with self.assertRaises(fi.Folded):  # (asked again: the same answer)
            walls.inside(9.0)


if __name__ == "__main__":
    unittest.main()
