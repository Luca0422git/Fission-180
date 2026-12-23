# SPDX-License-Identifier: LGPL-2.1-or-later
"""The surface of a form as few large B-spline patches (form_patches), without FreeCAD: the patches
lie on the surface form_subdiv works out in its own way, and the regions fit together."""

import unittest

import numpy as np

from fission180 import form_cage as fc, form_patches as fp, form_subdiv as fs
from Fission180Tests import form_shapes


def spline(poles, knots, x):
    """de Boor by the book: the cubic spline with these distinct knots at x."""
    t = np.concatenate(([knots[0]] * 3, knots, [knots[-1]] * 3))
    k = min(max(int(np.searchsorted(t, x, side="right")) - 1, 3), len(t) - 5)
    d = [np.array(poles[j + k - 3], dtype=float) for j in range(4)]
    for r in range(1, 4):
        for j in range(3, r - 1, -1):
            low = t[j + k - 3]
            a = (x - low) / (t[j + 1 + k - r] - low)
            d[j] = (1 - a) * d[j - 1] + a * d[j]
    return d[3]


def value(patch, u, v):
    return spline(np.array([spline(row, patch.v, v) for row in patch.poles]), patch.u, u)


def spans(knots):
    """A cubic spline's values and slopes at six Gauss places in each stretch: (rows of values, of
    slopes, the places' weights). Six are exact for the volume under a bicubic patch (degree 11)."""
    places, weights = np.polynomial.legendre.leggauss(6)
    half = 0.5 * np.diff(knots)
    x = (np.asarray(knots)[:-1, None] + half[:, None] * (1 + places)).ravel()
    one = np.eye(len(knots) + 2)
    value_ = np.array([spline(one, knots, p) for p in x])
    t = np.concatenate(([knots[0]] * 3, knots, [knots[-1]] * 3))
    slope = np.zeros_like(value_)
    for i, p in enumerate(x):  # the slope of a spline is the one of its poles' differences
        k = int(np.searchsorted(t, p, side="right")) - 1
        two = np.zeros(len(one) + 1)
        d = {k: 1.0}
        for r in range(1, 3):
            new = {}
            for j in range(k - r, k + 1):
                left = d.get(j, 0.0) * ((p - t[j]) / (t[j + r] - t[j]) if t[j + r] > t[j] else 0.0)
                right = d.get(j + 1, 0.0) * ((t[j + r + 1] - p) / (t[j + r + 1] - t[j + 1])
                                             if t[j + r + 1] > t[j + 1] else 0.0)  # fmt: skip
                new[j] = left + right
            d = new
        for j, w in d.items():
            two[j] = w
        for j in range(len(one)):
            up = 3.0 * two[j] / (t[j + 3] - t[j]) if t[j + 3] > t[j] else 0.0
            down = 3.0 * two[j + 1] / (t[j + 4] - t[j + 1]) if t[j + 4] > t[j + 1] else 0.0
            slope[i, j] = up - down
    return value_, slope, (half[:, None] * weights).ravel()


def volume(cage):
    """What the patches and planes of a closed cage hold, by the divergence theorem, exactly."""
    surface = fp.Surface(cage)
    layout, whole = fp.Layout(surface), 0.0
    for region, loops in zip(layout.regions, layout.loops):
        if region[0] == "patch":
            patch = surface.patch(region[1])
            (vu, du, wu), (vv, dv, wv) = spans(patch.u), spans(patch.v)
            at, u, v = (np.einsum("ai,bj,ijc->abc", a, b, patch.poles)
                        for a, b in ((vu, vv), (du, vv), (vu, dv)))  # fmt: skip
            whole += np.einsum("a,b,abc,abc->", wu, wv, at, np.cross(u, v)) / 3.0
        else:
            _kind, _faces, origin, normal = region
            for chain, along in loops[0]:
                poles, knots = surface.curve(layout.chains[chain])
                value_, slope, weights = spans(knots)
                area = np.einsum("a,ac,c->", weights, np.cross(value_ @ poles - origin, slope @ poles), normal)
                whole += (0.5 if along else -0.5) * area * (origin @ normal) / 3.0
    return whole


class Patches(unittest.TestCase):
    def test_blossom_of_one_place_is_the_cubic(self):
        # at the start of a cell a uniform cubic weighs its points 1/6, 4/6, 1/6, 0
        at = fp.blossom(np.array([[0.0, 0.0, 0.0], [1.0, 1.0, 1.0], [0.0, 1.0, 2.0]]))
        np.testing.assert_allclose(at[0], [1 / 6, 4 / 6, 1 / 6, 0], atol=1e-15)
        np.testing.assert_allclose(at[1], [0, 1 / 6, 4 / 6, 1 / 6], atol=1e-15)
        np.testing.assert_allclose(at[2], [0, 0, 1, 0], atol=1e-15)  # (its three knots: a point)

    def test_a_cube_of_one_face_a_side(self):
        """The middle of a side of a cube of 2 mm, worked out by hand in test_form_core: the six
        patches carry it, and a patch each is all it takes."""
        surface = fp.Surface(fc.box(2, 2, 2, (1, 1, 1)))
        layout = fp.Layout(surface)
        self.assertEqual(len(layout.regions), 6)
        true = fs.Refined(fc.box(2, 2, 2, (1, 1, 1)), 1)
        for region in layout.regions:
            middle = value(surface.patch(region[1]), 0.5, 0.5)
            self.assertLess(np.linalg.norm(true.points - middle, axis=1).min(), 1e-14)
            self.assertAlmostEqual(np.sort(abs(middle))[1], 0.0, places=14)

    def test_patches_lie_on_the_surface(self):
        for name, cage in form_shapes.all_shapes().items():
            if len(cage.faces) > 200:
                continue
            surface = fp.Surface(cage)
            fine = fs.Refined(surface.base, 2).points
            worst = 0.0
            for region in fp.Layout(surface).regions:
                if region[0] != "patch":
                    continue
                patch = surface.patch(region[1])
                us, vs = ([*t, *(0.5 * (t[1:] + t[:-1]))] for t in (patch.across, patch.up))
                for u in us:
                    for v in vs:
                        if u in (0, max(us)) and v in (0, max(vs)):
                            continue  # (there the poles are moved a little)
                        off = np.linalg.norm(fine - value(patch, u, v), axis=1).min()
                        worst = max(worst, off)
            self.assertLess(worst, 1e-12, name)

    def test_the_volume_is_the_surface_s(self):
        """What the small faces hold, drawn out to no size at all from two finenesses, against the exact
        sum over the patches (FreeCAD's own sum is up to 1e-4 off on patches this large)."""
        shapes = form_shapes.all_shapes()
        for name in ("box 2 x 2 x 2", "mouse", "star of 5", "line part way", "line at 0.3",
                     "simple line", "line beside star points", "creases as a T"):  # fmt: skip
            a, b = (fs.Refined(shapes[name], n).volume() for n in (4, 5))
            self.assertLess(abs(volume(shapes[name]) / (b + (b - a) / 3) - 1), 1e-6, name)

    def test_star_points_hardly_move(self):
        """What makes the patches meet without an angle costs thousandths of the size of the body."""
        for name, n in (("star of 3", 3), ("star of 5", 5), ("star of 8", 8)):
            cage = form_shapes.star(n)
            surface = fp.Surface(cage)
            most = max(np.linalg.norm(m, axis=2).max() for m in surface.moves.values())
            self.assertLess(most, 0.025, name)
            self.assertGreater(most, 1e-7, name)

    def test_neighbours_share_their_line(self):
        cage = form_shapes.star(5)
        surface = fp.Surface(cage)
        layout = fp.Layout(surface)
        users = {}
        for number, loops in enumerate(layout.loops):
            for chain, along in loops[0]:
                users.setdefault(chain, []).append((number, along))
        self.assertEqual({len(u) for u in users.values()}, {2})
        self.assertEqual({u[0][1] != u[1][1] for u in users.values()}, {True})

    def test_how_many_faces(self):
        count = lambda c: len(fp.Layout(fp.Surface(c)).regions)  # noqa: E731
        self.assertEqual(count(fc.box(20, 20, 20, (2, 2, 2))), 6)
        self.assertEqual(count(form_shapes.ring()), 4)  # (two halves each way: no seams)
        self.assertEqual(count(form_shapes.dome()), 1)
        self.assertLessEqual(count(fc.box(20, 20, 20, (8, 8, 8))), 30)
        # (10 in a row are more than one patch may have: the kernel's volume would go wrong, LONGEST)
        regions = fp.Layout(fp.Surface(fc.box(20, 20, 20, (10, 10, 10)))).regions
        longest = max(max(r[1].shape) for r in regions if r[0] == "patch")
        self.assertEqual(longest, fp.LONGEST)
        self.assertEqual(sum(r[0] == "plane" for r in regions), 6)  # (8 x 8 flat faces a side)
        self.assertLessEqual(len(regions), 40)

    def test_star_points_only_at_corners(self):
        for name, cage in form_shapes.all_shapes().items():
            surface = fp.Surface(cage)
            seen = []
            for region in fp.Layout(surface).regions:
                if region[0] != "patch":
                    seen += region[1]
                    continue
                grid = region[1]
                seen += (grid // 4).ravel().tolist()
                for row in fp.Layout.around(grid):
                    for side in row[1:]:
                        self.assertTrue(surface.regular[side], name)
            self.assertEqual(sorted(seen), list(range(len(surface.quads.faces))), name)

    def test_faces_of_three_and_five_corners(self):
        # a pyramid on a square: four triangles; and a prism on a pentagon
        pyramid = fc.Cage([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0), (0, 0, 8)],
                          [(3, 2, 1, 0), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)])  # fmt: skip
        surface = fp.Surface(pyramid)
        self.assertEqual(len(surface.base.faces), 4 + 4 * 3)
        self.assertEqual(np.bincount(surface.source).tolist(), [4, 3, 3, 3, 3])
        self.assertEqual(len(fp.Layout(surface).loops), len(fp.Layout(surface).regions))


if __name__ == "__main__":
    unittest.main()
