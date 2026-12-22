# SPDX-License-Identifier: LGPL-2.1-or-later
"""Direct Edit of a mesh body, Create / Combine Face Groups (fission180/mesh_edit_core.py).
Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import mesh_core as mc  # noqa: E402
from fission180 import mesh_edit_core as ec  # noqa: E402
from fission180 import mesh_near_core as near  # noqa: E402
from Fission180Tests.unit.test_mesh_core import box, closed, sphere  # noqa: E402


def grid(n=6, size=10.0):
    """A flat open sheet of n x n squares (2 triangles each) at z = 0, facing +Z."""
    step = size / n
    pts = [(i * step, j * step, 0.0) for j in range(n + 1) for i in range(n + 1)]
    facets = []
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            b, c, d = a + 1, a + n + 2, a + n + 1
            facets += [(a, b, c), (a, c, d)]
    return pts, facets


def top_facets(points, facets, z):
    return [i for i, f in enumerate(facets) if all(abs(points[p][2] - z) < 1e-9 for p in f)]


class EditTextTests(unittest.TestCase):
    def test_round_trip_and_description(self):
        edit = ec.make_edit("move", [(1.0, 2.0, 3.0)], vector=(0.0, 0.0, 2.5))
        back = ec.decode(ec.encode(edit))
        self.assertEqual(back["op"], "move")
        self.assertEqual(back["picks"], [(1.0, 2.0, 3.0)])
        self.assertEqual(back["vector"], [0.0, 0.0, 2.5])
        self.assertEqual(ec.describe(back), "Move: 1 face, 0, 0, 2.5 mm")
        fill = ec.make_edit("erase_fill", [(0, 0, 0), (1, 1, 1)], fill="Sideways")
        self.assertEqual(fill["fill"], "Uniform")
        self.assertEqual(ec.describe(fill), "Erase and Fill: 2 faces, Uniform")

    def test_unreadable_text_is_none(self):
        self.assertIsNone(ec.decode("not json"))
        self.assertIsNone(ec.decode('{"op": "explode", "picks": []}'))
        self.assertIsNone(ec.decode("[1, 2]"))
        with self.assertRaises(mc.MeshError):
            ec.make_edit("explode", [])

    def test_palette_choices(self):
        self.assertEqual(ec.SELECTION_TYPES, ["Paint", "Window", "Free Form"])
        self.assertEqual(ec.DEFAULT_SELECTION, "Paint")
        self.assertEqual(ec.SELECT_FILTERS, ["Faces", "Face Groups"])
        self.assertAlmostEqual(ec.DEFAULT_SMOOTHNESS, 0.02)


class OperationTests(unittest.TestCase):
    def test_delete_leaves_a_hole(self):
        pts, facets = box()
        state = ec.EditState(pts, facets)
        ec.delete_facets(state, [2, 3])  # the two triangles of the top
        self.assertEqual(len(state.facets), 10)
        self.assertEqual(len(mc.boundary_loops(state.facets)), 1)
        self.assertEqual(len(state.groups), 10)
        with self.assertRaises(mc.MeshError):
            ec.delete_facets(state, range(len(state.facets)))

    def test_erase_and_fill_closes_the_gap(self):
        pts, facets = sphere(10.0, 12)
        state = ec.EditState(pts, facets)
        top = [i for i, f in enumerate(facets) if 0 in f]  # the faces round the north pole
        before = mc.signed_volume(state.points, state.facets)
        ec.erase_and_fill(state, top, "Minimal")
        self.assertTrue(closed(state.facets))
        self.assertLess(len(state.facets), len(facets))
        after = mc.signed_volume(state.points, state.facets)
        self.assertGreater(after, 0.0)
        self.assertAlmostEqual(after, before, delta=0.05 * before)
        uniform = ec.EditState(pts, facets)
        ec.erase_and_fill(uniform, top, "Uniform", 1.0)
        self.assertTrue(closed(uniform.facets))
        self.assertGreater(len(uniform.facets), len(state.facets))

    def test_erase_keeps_old_holes_and_groups(self):
        pts, facets = grid(6)
        state = ec.EditState(pts, facets, [0] * 36 + [1] * 36)
        middle = [i for i, f in enumerate(facets) if all(2.0 < pts[p][0] < 8.0 for p in f)]
        middle = [i for i in middle if all(2.0 < pts[p][1] < 8.0 for p in facets[i])]
        ec.erase_and_fill(state, middle, "Minimal")
        # the sheet's own rim is still open, the erased hole is closed
        self.assertEqual(len(mc.boundary_loops(state.facets)), 1)
        self.assertEqual(len(state.groups), len(state.facets))

    def test_erase_next_to_turned_faces(self):
        """Faces turned over with Reverse Normal next to the erased ones: the gap's rim does
        not run one way all round, and is still found and filled."""
        pts, facets = sphere(10.0, 12)
        state = ec.EditState(pts, facets)
        top = [i for i, f in enumerate(facets) if 0 in f]
        ring = [i for i in near.Near(pts, facets).grow(top).tolist() if i not in top][:6]
        ec.reverse_facets(state, ring)
        self.assertEqual(
            mc.boundary_loops([f for i, f in enumerate(state.facets) if i not in top]), []
        )
        ec.erase_and_fill(state, top, "Minimal")
        self.assertEqual(mc.boundary_edges(state.facets), [])
        self.assertEqual(len(ec.rim_loops(state.facets)), 0)

    def test_rim_loops_like_boundary_loops(self):
        pts, facets = grid(4)
        loops = ec.rim_loops(facets)
        self.assertEqual(len(loops), 1)
        self.assertEqual(sorted(loops[0]), sorted(mc.boundary_loops(facets)[0]))
        # the same way round as the faces wind it
        first = mc.boundary_loops(facets)[0]
        a, b = loops[0][0], loops[0][1]
        i = first.index(a)
        self.assertEqual(first[(i + 1) % len(first)], b)

    def test_reverse_and_group(self):
        pts, facets = box()
        state = ec.EditState(pts, facets)
        ec.reverse_facets(state, [0])
        self.assertEqual(state.facets[0], (facets[0][0], facets[0][2], facets[0][1]))
        number = ec.new_group(state, [0, 1])
        self.assertEqual(number, 1)
        self.assertEqual(state.groups[:3], [1, 1, 0])
        self.assertEqual(mc.group_count(state.result_groups()), 2)
        again = ec.new_group(state, [4])
        self.assertEqual(again, 2)
        self.assertEqual(ec.EditState(pts, facets).result_groups(), [])

    def test_move_stretches_the_neighbours(self):
        pts, facets = box()
        state = ec.EditState(pts, facets)
        top = top_facets(pts, facets, 5.0)
        ec.move_facets(state, top, (0.0, 0.0, 2.0))
        zs = sorted({round(p[2], 9) for p in state.points})
        self.assertEqual(zs, [0.0, 7.0])
        self.assertTrue(closed(state.facets))
        self.assertAlmostEqual(mc.signed_volume(state.points, state.facets), 20 * 10 * 7)

    def test_move_turns_too(self):
        # the top of a 20 x 10 x 5 box turned 180 degrees about its middle upwards: the same
        # corners, each now above the opposite one; turned 90 about Z: x and y swapped about it
        pts, facets = box()
        top = top_facets(pts, facets, 5.0)
        centre = ec.centre_of(pts, facets, top)
        state = ec.EditState(pts, facets)
        edit = ec.make_edit("move", state.centres(top), vector=(0, 0, 2), turn=(0, 0, 90),
                            centre=centre)
        self.assertEqual(ec.apply(state, ec.decode(ec.encode(edit))), 0)
        high = sorted((round(x, 6), round(y, 6)) for x, y, z in state.points if abs(z - 7) < 1e-9)
        self.assertEqual(high, [(5.0, -5.0), (5.0, 15.0), (15.0, -5.0), (15.0, 15.0)])
        self.assertIn("turned 90 deg", ec.describe(edit))
        # its component moved: turned a quarter about X and 1 mm along
        there = ec.moved(edit, lambda p: (p[0] + 1, -p[2], p[1]), lambda v: (v[0], -v[2], v[1]))
        self.assertEqual([round(c, 9) for c in there["turn"]], [0, -90, 0])
        self.assertEqual([round(c, 9) for c in there["centre"]], [11, -5, 5])

    def test_three_turns_as_one(self):
        self.assertEqual(ec.one_turn(0, 0, 0), (0.0, 0.0, 0.0))
        for given, want in (((0, 0, 40), (0, 0, 40)), ((-25, 0, 0), (-25, 0, 0)),
                            # a quarter about X then a quarter about Z: 120 about (1, 1, 1)
                            ((90, 0, 90), tuple(120 / 3 ** 0.5 for _ in range(3)))):
            for a, b in zip(ec.one_turn(*given), want):
                self.assertAlmostEqual(a, b, places=9)

    def test_smooth_region_keeps_its_rim(self):
        pts, facets = grid(8)
        bumped = list(pts)
        centre = 4 * 9 + 4  # the middle point
        bumped[centre] = (bumped[centre][0], bumped[centre][1], 3.0)
        state = ec.EditState(bumped, facets)
        region = [i for i, f in enumerate(facets) if any(p == centre for p in f)]
        region = near.Near(pts, facets).grow(region).tolist()
        rim = ec.boundary_points(facets, region)
        before = {i: state.points[i] for i in rim}
        moved = ec.smooth_facets(state, region, 0.5)
        self.assertGreater(moved, 0)
        self.assertLess(state.points[centre][2], 1.0)
        for i, p in before.items():
            self.assertEqual(state.points[i], p)
        with self.assertRaises(mc.MeshError):
            ec.smooth_facets(ec.EditState(pts, facets), [0], 0.5)

    def test_replay_finds_picks_and_reports_lost(self):
        pts, facets = box()
        state = ec.EditState(pts, facets)
        top = top_facets(pts, facets, 5.0)
        edits = [
            ec.make_edit("move", state.centres(top), vector=(0.0, 0.0, 1.0)),
            ec.make_edit("group", ec.EditState(pts, facets).centres(top)),  # pre-move centres
        ]
        lost, skipped = ec.replay(state, edits)
        self.assertEqual(skipped, [])
        self.assertEqual(lost, 2)  # the moved faces are no longer where the 2nd edit looks
        self.assertEqual(max(p[2] for p in state.points), 6.0)


class MoveTests(unittest.TestCase):
    def test_move_vector(self):
        self.assertEqual(ec.move_vector("Z", 2.0), (0.0, 0.0, 2.0))
        self.assertEqual(ec.move_vector("X", -1.0), (-1.0, 0.0, 0.0))
        normal = ec.move_vector("Normal", 3.0, (0.0, 0.0, 2.0))
        self.assertAlmostEqual(normal[2], 3.0)
        with self.assertRaises(mc.MeshError):
            ec.move_vector("Normal", 1.0, None)
        pts, facets = box()
        top = top_facets(pts, facets, 5.0)
        self.assertEqual(ec.mean_normal(pts, facets, top), (0.0, 0.0, 1.0))
        centre = ec.centre_of(pts, facets, top)
        self.assertAlmostEqual(centre[2], 5.0)


class AtSize(unittest.TestCase):
    """On big meshes the slow parts run in numpy: the same answers."""

    def both(self, work):
        size = mc.MANY_FACETS
        try:
            mc.MANY_FACETS = 10**9
            one = work()
            mc.MANY_FACETS = 1
            return one, work()
        finally:
            mc.MANY_FACETS = size

    def test_erase_and_fill(self):
        import numpy as np

        from Fission180Tests.unit.test_mesh_region_core import ball

        p, f = ball(3)
        points, facets = list(map(tuple, p.tolist())), list(map(tuple, f.tolist()))
        groups = [0 if c > 0 else 1 for c in p[f].mean(axis=1)[:, 0].tolist()]
        which = np.flatnonzero(p[f].mean(axis=1)[:, 2] > 8.5).tolist()
        for fill in ("Uniform", "Minimal"):

            def work():
                state = ec.EditState(points, facets, groups)
                ec.erase_and_fill(state, which, fill, 0.7)
                return state

            one, many = self.both(work)
            self.assertEqual(one.facets, list(map(tuple, many.facets.tolist())))
            self.assertEqual(one.groups, many.groups.tolist())
            self.assertTrue(np.allclose(one.points, many.points, atol=1e-12))
            self.assertTrue(closed(one.facets))

    def test_groups_that_touch(self):
        pts, facets = box()
        three = facets + [(facets[0][0], facets[0][1], len(pts))]  # an edge on three faces
        for some in (facets, three, facets[:-3]):
            groups = [i // 2 for i in range(len(some))]
            one, many = self.both(lambda: ec.group_adjacency(some, groups))
            self.assertEqual(one, many)

    def body(self, open_too=True):
        """A ball of 512 faces, three of them missing, one turned over, its faces mixed."""
        import numpy as np

        from Fission180Tests.unit.test_mesh_region_core import ball

        p, f = ball(3)
        f = f[np.random.default_rng(4).permutation(len(f))]
        if open_too:
            f = np.vstack([f[:100], f[103:200], f[200:201][:, ::-1], f[201:]])
        middle = p[f].mean(axis=1)
        groups = [0 if x > 0 else 1 for x in middle[:, 0].tolist()]
        top = np.flatnonzero(middle[:, 2] > 7.0).tolist()
        return list(map(tuple, p.tolist())), list(map(tuple, f.tolist())), groups, top

    def played(self, edits, many, open_too=True):
        points, facets, groups, _top = self.body(open_too)
        size = mc.MANY_FACETS
        mc.MANY_FACETS = 1 if many else 10**9
        try:
            state = ec.EditState(points, facets, groups)
            self.assertEqual(state.many(), many)
            lost, skipped = ec.replay(state, edits)
            return [list(map(tuple, map(list, x))) for x in (state.points, state.facets)] + [
                state.result_groups(), lost, skipped]
        finally:
            mc.MANY_FACETS = size

    def test_every_edit(self):
        """In arrays and in lists: the same faces, points and groups."""
        import numpy as np

        points, facets, groups, top = self.body()
        state = ec.EditState(points, facets, groups)
        picks = state.centres(top)
        away = [(50.0, 0.0, 0.0)]
        make = ec.make_edit
        for edits in (
            [make("delete", picks)],
            [make("delete", picks + away), make("reverse", state.centres([3, 9])),
             make("group", state.centres([3, 9, 11]))],
            [make("move", picks, vector=(0.0, 0.0, 2.0)), make("smooth", picks)],
            [make("move", picks, vector=(1.0, 0.0, 2.0), turn=(10.0, 20.0, 5.0),
                  centre=(0.0, 0.0, 7.0))],
            [make("smooth", picks, smoothness=0.3)],
            [make("smooth", picks[:1]), make("delete", state.centres(range(len(facets))))],
            [make("erase_fill", picks)],
            [make("erase_fill", picks, fill="Minimal"), make("group", away)],
        ):
            one, many = self.played(edits, False), self.played(edits, True)
            self.assertEqual(one[1:], many[1:])
            self.assertTrue(np.allclose(one[0], many[0], atol=1e-12), edits[0]["op"])

    def test_a_copy_shares_and_an_edit_replaces(self):
        """No edit writes into the arrays, so a copy of a big mesh costs nothing."""
        points, facets, groups, top = self.body()
        size = mc.MANY_FACETS
        mc.MANY_FACETS = 1
        try:
            state = ec.EditState(points, facets, groups)
            held = [getattr(state, n) for n in ("points", "facets", "groups")]
            was = [h.copy() for h in held]
            for op in ec.OPS:
                twin = state.copy()
                self.assertTrue(twin.points is state.points and twin.facets is state.facets)
                ec.apply(twin, ec.make_edit(op, state.centres(top), vector=(0.0, 0.0, 1.0)))
            for h, w in zip(held, was):
                self.assertTrue((h == w).all())
        finally:
            mc.MANY_FACETS = size

    def test_combine_and_renumber(self):
        import numpy as np

        points, facets, _groups, _top = self.body()
        groups = [7 if x > 3 else 2 if x > -3 else 5 for x in
                  (mc.centroid(points, f)[0] for f in facets)]
        for work in (lambda g: ec.combine_groups(facets, g, [2, 5]), ec.renumber):
            one, many = self.both(lambda: list(work(groups)))
            self.assertEqual(one, many)
            self.assertEqual(one, work(np.array(groups)).tolist())


class FaceGroupTests(unittest.TestCase):
    def test_combine_touching_groups(self):
        pts, facets = box()
        groups = [0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
        joined = ec.combine_groups(facets, groups, [2, 3])  # the front and the right side
        self.assertEqual(joined.count(2), 4)
        self.assertNotIn(3, joined)
        with self.assertRaises(mc.MeshError):  # the front and the back do not touch
            ec.combine_groups(facets, groups, [2, 4])
        three = ec.combine_groups(facets, groups, [2, 4, 3])  # joined through the right side
        self.assertEqual(three.count(2), 6)
        self.assertEqual(ec.renumber([5, 5, 2, 7, 2]), [0, 0, 1, 2, 1])

    def test_combine_refuses_with_reasons(self):
        pts, facets = box()
        far = [(a + 8, b + 8, c + 8) for a, b, c in facets]
        both = facets + far
        groups = [0] * 12 + [1] * 12
        with self.assertRaises(mc.MeshError) as ctx:
            ec.combine_groups(both, groups, [0, 1])
        self.assertIn("do not touch", str(ctx.exception))
        with self.assertRaises(mc.MeshError) as ctx:
            ec.combine_groups(both, groups, [0])
        self.assertIn("two or more", str(ctx.exception))
        with self.assertRaises(mc.MeshError):
            ec.combine_groups(both, groups, [0, 9])


if __name__ == "__main__":
    unittest.main()
