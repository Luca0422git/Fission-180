# SPDX-License-Identifier: LGPL-2.1-or-later
"""simulation_extras_core: global loads as nodal forces, couplings and the bolt's beam."""

import math
import unittest

from fission180 import simulation_core as core
from fission180 import simulation_extras_core as x


def _tet10(corners):
    points = [tuple(float(c) for c in p) for p in corners]
    mids = [
        tuple((points[a][k] + points[b][k]) / 2.0 for k in range(3)) for a, b in core.TET10_EDGES
    ]
    return dict(enumerate(points + mids, 1))


class Fields(unittest.TestCase):
    def test_turning(self):
        field = x.turning_field((10, 0, 0), (0, 0, 2), 3.0, 5.0)
        # 2 mm outside the axis along x: out with 9 x 2, back (-y) with 5 x 2; nothing along z
        for got, want in zip(x.field_at(field, (12, 0, 7)), (18.0, -10.0, 0.0)):
            self.assertAlmostEqual(got, want)
        self.assertEqual([round(c, 9) for c in x.field_at(field, (10, 0, -4))], [0, 0, 0])

    def test_forces_of_a_field_on_one_element(self):
        nodes = _tet10([(0, 0, 0), (6, 0, 0), (0, 6, 0), (0, 0, 6)])
        field = x.turning_field((0, 0, 0), (0, 0, 1), 1.0, 0.0)  # f = (x, y, 0)
        for conn in (tuple(range(1, 5)), tuple(range(1, 11))):
            forces = x.field_forces(nodes, {1: conn}, {1: 2.0}, field)
            total = [sum(f[k] for f in forces.values()) for k in range(3)]
            # density 2 x volume 36 x the middle's (1.5, 1.5)
            for got, want in zip(total, (108.0, 108.0, 0.0)):
                self.assertAlmostEqual(got, want, 9)
            # the work on the movement u = x: density x integral of x2 = 2 x 6^5 / 60
            work = sum(f[0] * nodes[n][0] for n, f in forces.items())
            self.assertAlmostEqual(work, 2.0 * 6**5 / 60.0, 9)


class Couplings(unittest.TestCase):
    def test_average_of_a_rigid_movement(self):
        nodes = {1: (0, 0, 0), 2: (4, 0, 0), 3: (0, 4, 1), 4: (4, 4, 3)}
        at, shift, turn = (10, -3, 2), (0.1, 0.2, -0.3), (0.01, 0.02, -0.015)

        def move(p):
            r = [p[i] - at[i] for i in range(3)]
            return [s + c for s, c in zip(shift, core._cross(turn, r))]

        ids = sorted(nodes)
        moves, turns = x.average_terms(ids, [nodes[n] for n in ids], [1, 2, 1, 3], at)
        u = {n: move(p) for n, p in nodes.items()}
        value = lambda terms: sum(c * u[n][d - 1] for n, d, c in terms)  # noqa: E731
        for k in range(3):
            self.assertAlmostEqual(value(moves[k]), shift[k])
            self.assertAlmostEqual(value(turns[k]), turn[k])

    def test_rigid_equations(self):
        at, turn = (1, 2, 3), (0.01, -0.02, 0.03)
        u = {100: (0.5, 0.6, 0.7), 101: turn}
        points = [(5, (4, 2, 3)), (6, (1, 7, 9))]
        for n, p in points:
            r = [p[i] - at[i] for i in range(3)]
            u[n] = [a + c for a, c in zip(u[100], core._cross(turn, r))]
        rows, used = x.rigid_equations(100, at, 101, points, (0, 1, 2), {(5, 2)})
        self.assertEqual(len(rows), 5)  # (one direction is held by a constraint)
        self.assertNotIn((5, 2), used)
        for terms in rows:
            self.assertAlmostEqual(sum(c * u[n][d - 1] for n, d, c in terms), 0.0)


class Bolt(unittest.TestCase):
    def test_force(self):
        self.assertEqual(x.bolt_force({"preload": "none"}, 6), 0.0)
        self.assertEqual(x.bolt_force({"preload": "axial", "force": 900}, 6), 900.0)
        got = x.bolt_force({"preload": "torque", "torque": 6000, "friction": 0.2}, 6)
        self.assertAlmostEqual(got, 5000.0)

    def test_modes_leave_a_rigid_movement_alone(self):
        head = [(1, (3, 0, 0)), (2, (-3, 0, 0)), (3, (0, 3, 0)), (4, (0, -3, 0))]
        nut = [(n + 4, (p[0], p[1], 20)) for n, p in head]
        ends = [
            x.average_terms([n for n, _p in e], [p for _n, p in e], [1] * 4, at)
            for e, at in ((head, (0, 0, 0)), (nut, (0, 0, 20)))
        ]
        modes = x.bolt_modes(ends[0], ends[1], (0, 0, 1), 20.0)
        turn = (0.02, -0.01, 0.005)
        u = {n: [0.3 + c for c in core._cross(turn, p)] for n, p in head + nut}
        for terms in modes:
            self.assertAlmostEqual(sum(c * u[n][d - 1] for n, d, c in terms), 0.0)
        # stretched by 0.1 along the axis: the first only
        u = {n: [0, 0, 0.1 if n > 4 else 0] for n, _p in head + nut}
        got = [sum(c * u[n][d - 1] for n, d, c in terms) for terms in modes]
        for value, want in zip(got, (0.1, 0, 0, 0, 0, 0)):
            self.assertAlmostEqual(value, want)

    def test_moves_from_dat(self):
        text = """
 displacements (vx,vy,vz) for set SFBOLT and time  0.1000000E+01

        91  1.000000E-01  2.000000E-01  0.000000E+00

 displacements (vx,vy,vz) for set SFBOLT and time  0.2000000E+01

        91  5.000000E-01  0.000000E+00  1.000000E+00
"""
        self.assertEqual(x.moves_from_dat(text, "SFBOLT"), {91: [0.5, 0.0, 1.0]})
        both = x.moves_from_dat(text, "SFBOLT", 2)[91]
        for got, want in zip(both, (0.6, 0.2, 1.0)):
            self.assertAlmostEqual(got, want)


class Checks(unittest.TestCase):
    def test_roles_and_numbers(self):
        edge, plane = ("edges", None), ("faces", "plane")
        bolt = lambda opts, picks, roles: core.check(  # noqa: E731
            "constraint", "bolt_connector", core.options("constraint", "bolt_connector", opts), picks, roles
        )
        self.assertEqual(bolt({}, [edge, edge], ["head", "nut"]), [])
        self.assertIn("nut", bolt({}, [edge], ["head"])[0])
        self.assertIn("threaded", bolt({"subtype": "threaded"}, [edge, plane], ["head", "nut"])[0])
        self.assertIn("torque", bolt({"preload": "torque", "torque": 0}, [edge, edge], ["head", "nut"])[0])
        auto = lambda picks, roles: core.check("load", "point_mass_auto", {}, picks, roles)  # noqa: E731
        self.assertEqual(auto([("bodies", None), plane], ["body", "to"]), [])
        self.assertTrue(auto([plane], ["to"]))
        opts = core.options("load", "angular_global", {"velocity": 0.0})
        self.assertIn("velocity", core.check("load", "angular_global", opts, [])[0])
        opts = core.options("load", "linear_global", {"direction": "normal"})
        self.assertIn("pick one", core.check("load", "linear_global", opts, [])[0])


class SmallSums(unittest.TestCase):
    """small_sums: many short equations that allow just the movements the long ones allow."""

    def _check(self, count, blocked=(), tails=None):
        import random

        import numpy as np

        rng = random.Random(count)
        nodes = [7 * k + 3 for k in range(count)]
        points = [(rng.uniform(0, 30), rng.uniform(0, 20), rng.uniform(0, 1)) for _n in nodes]
        weights = [rng.uniform(0.1, 1.0) for _n in nodes]
        moves, turns = x.average_terms(nodes, points, weights, (5.0, 60.0, 9.0))
        rows = moves + ([] if tails else turns)
        extra, found, used = x.small_sums(nodes, points, rows, set(blocked), 10000, tails)
        self.assertLess(max(len(terms) for terms in found), 50)
        firsts = [terms[0][:2] for terms in found]
        self.assertEqual(len(set(firsts)), len(found))  # (each worked out once)
        self.assertFalse(used & set(blocked))
        keys = [(n, d) for n in nodes for d in (1, 2, 3)]
        more = [(n, d) for n in sorted({n for n, _p in extra} | ({5} if tails else set()))
                for d in (1, 2, 3)]
        column = {key: c for c, key in enumerate(keys + more)}
        a = np.zeros((len(found), len(column)))
        for r, terms in enumerate(found):
            for node, dof, coef in terms:
                a[r, column[(node, dof)]] += coef
        _u, sizes, vt = np.linalg.svd(a)
        self.assertGreater(sizes.min(), 1e-6)
        allowed = vt[len(found) :]  # (every movement the short ones allow)
        long = np.zeros((len(rows), len(column)))
        for r, terms in enumerate(rows):
            for node, dof, coef in list(terms) + list(tails[r] if tails else ()):
                long[r, column[(node, dof)]] += coef
        long /= np.abs(long).max(axis=1, keepdims=True)
        self.assertLess(np.abs(long @ allowed.T).max(), 1e-9)
        # (and none too few: what is free of the mesh's own nodes)
        self.assertEqual(len(found), len(rows) + len({(n, d) for t in found for n, d, _c in t
                                                      if n >= 10000}))

    def test_as_the_long_ones(self):
        self._check(160)
        self._check(900)

    def test_held_corners_are_left_alone(self):
        nodes = [7 * k + 3 for k in range(200)]
        self._check(200, [(n, 3) for n in nodes[::3]])

    def test_a_point_mass_goes_along(self):
        self._check(300, tails=[[(5, k + 1, -1.0)] for k in range(3)])

    def test_nothing_free(self):
        nodes = list(range(1, 41))
        points = [(n % 7, n // 7, 0.0) for n in nodes]
        moves, _turns = x.average_terms(nodes, points, [1.0] * 40, (0, 0, 0))
        blocked = {(n, d) for n in nodes for d in (1, 2, 3)}
        self.assertIsNone(x.small_sums(nodes, points, moves, blocked, 100))

if __name__ == "__main__":
    unittest.main()
