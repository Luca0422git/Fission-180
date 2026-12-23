# SPDX-License-Identifier: LGPL-2.1-or-later
"""Symmetry of a form: what happens on one side happens on the others, point by point."""

import math
import time
import unittest

import numpy as np

from fission180 import form_cage as fc, form_create as create, form_symmetry as symmetry, form_tools as ft

EVERY = {"length": True, "width": True, "height": True}


# small tools as the MODIFY ones are written, for the tests
def move(cage, picks, numbers):
    points, step = cage.points.copy(), np.array(numbers["by"], dtype=float)
    mine = {i for f in picks.get("faces", ()) for i in cage.faces[f]} | set(picks.get("points", ()))
    mine |= {i for e in picks.get("edges", ()) for i in e}
    points[sorted(mine - cage.frozen)] += step
    return cage.copy(points)


def crease(cage, picks, _numbers=None):
    out = cage.copy()
    out.creases |= set(picks["edges"])
    return out


def pull_out(cage, picks, numbers):
    """The picked faces drawn out by a direction, walls round them (Alt + drag)."""
    mine, part = set(picks["faces"]), {}
    beside_ = cage.edges()
    for start in picks["faces"]:  # (faces that only touch at a point are drawn out each on its own)
        todo = [start]
        while todo:
            f = todo.pop()
            if f in part:
                continue
            part[f] = start
            face = cage.faces[f]
            todo += [
                g
                for a, b in zip(face, face[1:] + face[:1])
                for g in beside_[fc.edge(a, b)]
                if g in mine
            ]
    new, points, faces = {}, cage.points.tolist(), []
    for f in picks["faces"]:
        for i in cage.faces[f]:
            if (part[f], i) not in new:
                new[part[f], i] = len(points)
                points.append((cage.points[i] + numbers["by"]).tolist())
    for f, face in enumerate(cage.faces):
        faces.append([new[part[f], i] for i in face] if f in mine else face)
    for (a, b), beside in cage.edges().items():
        inside = [f for f in beside if f in mine]
        if len(inside) == 1:
            face = cage.faces[inside[0]]
            p, q = (a, b) if face[(face.index(a) + 1) % len(face)] == b else (b, a)
            k = part[inside[0]]
            faces.append((p, q, new[k, q], new[k, p]))
    out = fc.Cage(points, faces, cage.creases, cage.corners, None, cage.frozen, cage.symmetry)
    gone = {e for e in out.creases if e not in out.edges()}
    out.creases -= gone
    small, names = fc.compact(out)
    return small, {"faces": list(picks["faces"])}


def split(cage, picks, numbers):
    """Each picked face cut in two at a part of its first side: another place on the partner that is
    counted from its other corner, as a plain tool would do it."""
    points, faces = cage.points.tolist(), list(cage.faces)
    for f in picks["faces"]:
        a, b, c, d = cage.faces[f]
        t = numbers["at"]
        p, q = len(points), len(points) + 1
        points.append(((1 - t) * cage.points[a] + t * cage.points[b]).tolist())
        points.append(((1 - t) * cage.points[d] + t * cage.points[c]).tolist())
        faces[f] = (a, p, q, d)
        faces.append((p, b, c, q))
        for (r, s), new in (((a, b), p), ((c, d), q)):
            for g, face in enumerate(faces):
                for k in range(len(face)):
                    if g != f and (face[k], face[(k + 1) % len(face)]) == (s, r):
                        faces[g] = face[: k + 1] + (new,) + face[k + 1 :]
                        break
    return fc.Cage(points, faces, symmetry=cage.symmetry)


def at(cage, place):
    far = np.linalg.norm(cage.points - np.array(place, dtype=float), axis=1)
    assert far.min() < 1e-6, (place, far.min())
    return int(far.argmin())


def face_at(cage, place):
    middles = np.array([cage.points[list(f)].mean(axis=0) for f in cage.faces])
    far = np.linalg.norm(middles - np.array(place, dtype=float), axis=1)
    return int(far.argmin())


class Alike(unittest.TestCase):
    def alike(self, cage, near=1e-9):
        """Every point has its partner, exactly there; faces and creases too."""
        self.assertEqual(cage.problems(), [])
        found = symmetry.Partners(cage)
        self.assertEqual(found.alone(), set())
        for g, way in enumerate(found.moves):
            far = cage.points[found.points[g]] - symmetry.moved(way, cage.points)
            self.assertLess(abs(far).max(), near)
            self.assertEqual(sorted(found.faces[g]), list(range(len(cage.faces))))
            self.assertEqual(
                {fc.edge(*map(int, found.points[g][list(e)])) for e in cage.creases}, cage.creases
            )
        return cage


class Moves(Alike):
    def test_a_point_and_its_mirror_image(self):
        cage = create.box(20, 20, 20, (4, 4, 4), symmetry={"length": True})
        i, j = (int(np.lexsort(cage.points.T)[k]) for k in (0, 4))
        self.assertAlmostEqual(cage.points[i][0], -cage.points[j][0])
        out, _ = symmetry.apply(move, cage, {"points": [i]}, {"by": (-3, 1, 2)}, vectors=("by",))
        self.alike(out)
        self.assertLess(abs(out.points[i] - cage.points[i] - (-3, 1, 2)).max(), 1e-12)
        self.assertLess(abs(out.points[j] - cage.points[j] - (3, 1, 2)).max(), 1e-12)
        self.assertEqual(int((abs(out.points - cage.points).max(axis=1) > 1e-12).sum()), 2)

    def test_on_the_mirror_it_stays_on_it(self):
        cage = create.box(20, 20, 20, symmetry={"length": True})
        i = at(cage, (0, 0, 20))
        out, _ = symmetry.apply(move, cage, {"points": [i]}, {"by": (5, 1, 2)}, vectors=("by",))
        self.assertLess(abs(out.points[i] - (0, 1, 22)).max(), 1e-12)
        self.alike(out)

    def test_both_sides_picked(self):
        """The side picked first leads."""
        cage = create.box(20, 20, 20, symmetry={"length": True})
        i, j = at(cage, (10, 0, 10)), at(cage, (-10, 0, 10))
        out, _ = symmetry.apply(move, cage, {"points": [i, j]}, {"by": (5, 0, 0)}, vectors=("by",))
        self.assertAlmostEqual(out.points[i][0], 15)
        self.assertAlmostEqual(out.points[j][0], -15)

    def test_round_an_axis(self):
        cage = create.cylinder(20, 30, (8, 2), symmetry={"circular": 4})
        i = int(np.argmax(cage.points[:, 0] + cage.points[:, 2]))
        out, _ = symmetry.apply(move, cage, {"points": [i]}, {"by": (3, 0, 0)}, vectors=("by",))
        self.alike(out)
        moved = np.nonzero(abs(out.points - cage.points).max(axis=1) > 1e-12)[0]
        self.assertEqual(len(moved), 4)
        self.assertLess(
            abs(np.linalg.norm((out.points - cage.points)[moved], axis=1) - 3).max(), 1e-9
        )

    def test_creases_and_held_points(self):
        cage = create.box(20, 20, 20, symmetry=EVERY)
        e = fc.edge(at(cage, (10, 10, 20)), at(cage, (0, 10, 20)))
        out, _ = symmetry.apply(crease, cage, {"edges": [e]})
        self.alike(out)
        self.assertEqual(len(out.creases), 8)

    def test_quick_enough_to_drag(self):
        cage = create.box(20, 20, 20, (10, 10, 10), symmetry=EVERY)
        drag = symmetry.Drag(cage)
        points = cage.points.copy()
        points[at(cage, (10, 10, 20))] += (1, 1, 1)
        began = time.perf_counter()
        for _ in range(5):
            out = drag.places(points)
        self.assertLess((time.perf_counter() - began) / 5, 0.03)  # (0.5 ms on a free machine)
        self.alike(cage.copy(out))


class NewFaces(Alike):
    def test_drawn_out_sideways(self):
        cage = create.box(20, 20, 20, (4, 4, 4), symmetry={"length": True})
        f = face_at(cage, (7.5, 2.5, 20))
        out, _ = symmetry.apply(pull_out, cage, {"faces": [f]}, {"by": (30, 1, 5)}, vectors=("by",))
        self.alike(out)
        self.assertEqual(len(out.faces), len(cage.faces) + 8)
        for x in (1, -1):
            at(out, (x * 40, 6, 25))
            at(out, (x * 35, 1, 25))

    def test_a_far_pull_across_the_mirror(self):
        cage = create.box(20, 20, 20, (4, 4, 4), symmetry={"length": True})
        f = face_at(cage, (7.5, 2.5, 20))
        out, _ = symmetry.apply(
            pull_out, cage, {"faces": [f]}, {"by": (-30, 0, 5)}, vectors=("by",)
        )
        self.alike(out)
        at(out, (-20, 0, 25))
        at(out, (20, 0, 25))

    def test_beside_the_mirror_no_wall(self):
        """The two faces beside the mirror are drawn out as one: nothing stands between them."""
        cage = create.box(20, 20, 20, (4, 4, 4), symmetry={"length": True})
        f = face_at(cage, (2.5, 2.5, 20))
        out, _ = symmetry.apply(pull_out, cage, {"faces": [f]}, {"by": (4, 0, 5)}, vectors=("by",))
        self.alike(out)
        self.assertEqual(len(out.faces), len(cage.faces) + 6)
        at(out, (0, 0, 25))
        at(out, (9, 0, 25))
        self.assertTrue(out.is_closed())

    def test_round_an_axis(self):
        cage = create.cylinder(20, 30, (12, 3), symmetry={"circular": 6})
        out, _ = symmetry.apply(pull_out, cage, {"faces": [5]}, {"by": (9, 2, 1)}, vectors=("by",))
        self.alike(out)
        self.assertEqual(len(out.faces), len(cage.faces) + 6 * 4)

    def test_a_tool_that_counts_from_one_corner(self):
        """At 0.25 of a side: the partner counts from its other corner, and still comes out alike."""
        for shape in (create.box(20, 20, 20, (4, 4, 4), symmetry={"length": True}),
                      create.box(20, 20, 20, (5, 3, 3), symmetry={"length": True})):  # fmt: skip
            for f in range(0, len(shape.faces), 7):
                face = shape.points[list(shape.faces[f])]
                if face[0][0] * face[1][0] < -1e-6:  # (the mirror runs between the cut's two sides)
                    with self.assertRaisesRegex(fc.FormError, "same way on every side"):
                        symmetry.apply(split, shape, {"faces": [f]}, {"at": 0.25})
                    continue
                out, _ = symmetry.apply(split, shape, {"faces": [f]}, {"at": 0.25})
                self.alike(out)
                self.assertGreater(len(out.faces), len(shape.faces))

    def test_a_line_beside_the_middle(self):
        """Insert Edge on an edge in the mirror: one side only is refused with what to do, Both works."""
        cage = create.box(100, 60, 30, (2, 2, 1), symmetry={"length": True})
        middle = [e for e in cage.edges() if all(abs(cage.points[p][0]) < 1e-9 for p in e)
                  and all(cage.points[p][2] > 0 for p in e)]  # fmt: skip
        tool, picks = ft.TOOLS["InsertEdge"], {"edges": middle[:1]}
        with self.assertRaisesRegex(fc.FormError, "Insertion Side to Both"):
            tool(cage, picks)
        out, _ = tool(cage, picks, {"side": "Both"})
        self.alike(out)
        self.assertGreater(len(out.faces), len(cage.faces))

    def test_ten_in_a_row(self):
        """The same ten tools, chance picks: alike after each, on four kinds of symmetry."""
        for name, cage in (
            ("mirror", create.box(20, 20, 20, (4, 4, 4), symmetry={"length": True})),
            ("three mirrors", create.box(20, 20, 20, (4, 4, 4), symmetry=EVERY)),
            ("odd", create.box(20, 20, 20, (5, 3, 3), symmetry={"length": True, "width": True})),
            ("circular", create.sphere(30, (12, 8), {"circular": 4})),
        ):
            chance = np.random.default_rng(3)
            for turn in range(10):
                with self.subTest(name, turn=turn):
                    f = int(chance.integers(len(cage.faces)))
                    by = {"by": chance.uniform(-1.5, 1.5, 3).tolist()}
                    if turn % 3 == 1:
                        cage, _ = symmetry.apply(
                            pull_out, cage, {"faces": [f]}, by, vectors=("by",)
                        )
                    elif turn % 3 == 2:
                        e = fc.edge(*cage.faces[f][:2])
                        cage, _ = symmetry.apply(crease, cage, {"edges": [e]})
                    else:
                        cage, _ = symmetry.apply(move, cage, {"faces": [f]}, by, vectors=("by",))
                    self.alike(cage)


class SeveralBodies(unittest.TestCase):
    """A visit's cage holds all its bodies: each has a symmetry of its own."""

    def setUp(self):
        one = create.box(20, 20, 20, (4, 4, 4), symmetry={"length": True})
        two = create.place(create.cylinder(20, 30, (8, 2), symmetry={"circular": 4}),
                           create.turned_matrix((50, 7, 0), (1, 0, 0), (0, 0, 1)))  # fmt: skip
        plain = create.place(
            create.sphere(10), create.turned_matrix((0, 40, 0), (1, 0, 0), (0, 0, 1))
        )
        self.cage = create.added(create.added(one, two)[0], plain)[0]
        self.first = {"one": len(one.points), "two": len(one.points) + len(two.points)}

    def moved(self, before, after):
        far = abs(after.points - before.points).max(axis=1) > 1e-9
        a, b = self.first["one"], self.first["two"]
        return int(far[:a].sum()), int(far[a:b].sum()), int(far[b:].sum())

    def test_each_on_its_own(self):
        symmetry.check(self.cage)
        a, b = self.first["one"], self.first["two"]
        for pick, want in ((0, (2, 0, 0)), (a, (0, 4, 0)), (b, (0, 0, 1))):
            out, _ = symmetry.apply(
                move, self.cage, {"points": [pick]}, {"by": (1, 2, 3)}, vectors=("by",)
            )
            self.assertEqual(self.moved(self.cage, out), want)
            symmetry.check(out)
        out, _ = symmetry.apply(
            move, self.cage, {"points": [0, a, b]}, {"by": (1, 2, 3)}, vectors=("by",)
        )
        self.assertEqual(self.moved(self.cage, out), (2, 4, 1))

    def test_a_body_moved_far_keeps_its_own(self):
        """The noted point of a body goes along with it, past the others."""
        cage = self.cage
        a, b = self.first["one"], self.first["two"]
        for _ in range(4):
            cage, _ = symmetry.apply(
                move, cage, {"points": list(range(a))}, {"by": (0, 30, 0)}, vectors=("by",)
            )
            self.assertEqual([len(c.points) for c in symmetry.clusters(cage)], [a, b - a])
        out, _ = symmetry.apply(move, cage, {"points": [0]}, {"by": (1, 0, 0)}, vectors=("by",))
        self.assertEqual(self.moved(cage, out), (2, 0, 0))

    def test_new_faces_beside_other_bodies(self):
        n = len(self.cage.faces)
        for f, more in ((0, 8), (100, 16), (n - 1, 3)):  # (the last: three corners, at a pole)
            out, _ = symmetry.apply(
                pull_out, self.cage, {"faces": [f]}, {"by": (1, 2, 3)}, vectors=("by",)
            )
            self.assertEqual((out.problems(), len(out.faces), len(out.bodies())), ([], n + more, 3))
            symmetry.check(out)
            self.assertEqual(len(symmetry.clusters(out)), 2)
            self.assertNotIn("isolated", out.to_text())
        out, _ = symmetry.apply(
            split, self.cage, {"faces": [77]}, {"at": 0.25}
        )  # (made from one side)
        self.assertEqual(
            (out.problems(), len(out.bodies()), len(symmetry.clusters(out))), ([], 3, 2)
        )
        symmetry.check(out)
        # faces of two bodies in one go
        out, _ = symmetry.apply(pull_out, self.cage, {"faces": [0, 100]}, {"by": (0, 0, 0)})
        self.assertEqual((len(out.faces), len(out.symmetry)), (n + 24, 2))

    def test_a_body_taken_out_and_dragged(self):
        """A body alone, as Finish Form writes it, with the other body's symmetry still noted."""
        n = self.first["one"]
        box = [f for f, face in enumerate(self.cage.faces) if max(face) < n]
        alone = fc.compact(
            fc.Cage(
                self.cage.points, [self.cage.faces[f] for f in box], symmetry=self.cage.symmetry
            )
        )[0]
        found = symmetry.clusters(alone)
        self.assertEqual([len(c.group) for c in found], [2])
        symmetry.check(alone)
        far = symmetry.settled(self.cage, self.cage.copy(self.cage.points + (0, 60, 0)))
        self.assertEqual([len(c.points) for c in symmetry.clusters(far)],
                         [len(c.points) for c in symmetry.clusters(self.cage)])  # fmt: skip

    def test_clear_one(self):
        out = symmetry.clear(self.cage, [0])
        self.assertEqual([s["kind"] for s in out.symmetry], ["circular"])
        with self.assertRaisesRegex(fc.FormError, "no symmetry"):
            symmetry.clear(out, [0])

    def test_copies_of_one(self):
        out, _ = symmetry.mirror_duplicate(
            self.cage, (0, 80, 0), (0, 1, 0), [len(self.cage.faces) - 1]
        )
        self.assertEqual((len(out.bodies()), len(out.symmetry)), (4, 3))
        symmetry.check(out)
        # a body with a symmetry of its own keeps it when it fits the copies'
        out, _ = symmetry.mirror_duplicate(self.cage, (0, 80, 0), (0, 1, 0), [0])
        self.assertEqual((len(out.bodies()), len(out.symmetry)), (4, 3))
        symmetry.check(out)
        out, _ = symmetry.apply(
            move, out, {"points": [at(out, (10, 10, 20))]}, {"by": (1, 0, 0)}, vectors=("by",)
        )
        for place in ((11, 10, 20), (-11, 10, 20), (11, 150, 20), (-11, 150, 20)):
            at(out, place)


class Holes(Alike):
    def test_a_hole_that_no_reduced_star_fills_alike(self):
        """A round form alike six ways, open at its top: the sentence names what does work."""
        cage = create.cylinder(20, 30, (12, 2), symmetry={"circular": 6})
        self.assertEqual(cage.symmetry[0]["count"], 6)
        picks = {"edges": [e for e in cage.rim() if cage.points[list(e), 2].min() > 1][:1]}
        with self.assertRaisesRegex(fc.FormError, "Choose Fill Star or Collapse"):
            ft.load()["FillHole"](cage, picks)
        for mode in ("Fill Star", "Collapse"):
            out, _ = ft.load()["FillHole"](cage, picks, {"mode": mode})
            self.alike(out)
            self.assertEqual((len(cage.rim()), len(out.rim())), (24, 12))


class Commands(Alike):
    def test_clear(self):
        cage = create.box(20, 20, 20, symmetry=EVERY)
        out = symmetry.clear(cage)
        self.assertEqual((out.symmetry, len(cage.symmetry)), ([], 3))
        out, _ = symmetry.apply(move, out, {"points": [0]}, {"by": (1, 0, 0)}, vectors=("by",))
        self.assertEqual(int((abs(out.points - cage.points).max(axis=1) > 0).sum()), 1)

    def test_isolate(self):
        cage = create.box(20, 20, 20, (4, 4, 4), symmetry={"length": True})
        i, k = at(cage, (5, 5, 20)), at(cage, (5, 0, 20))
        j, m = at(cage, (-5, 5, 20)), at(cage, (-5, 0, 20))
        cage = symmetry.isolate(cage, {"points": [i]})
        cage, _ = symmetry.apply(move, cage, {"points": [i, k]}, {"by": (1, 0, 3)}, vectors=("by",))
        self.assertAlmostEqual(cage.points[i][2], 23)
        self.assertAlmostEqual(cage.points[j][2], 20)  # (taken out: its partner stays)
        self.assertAlmostEqual(cage.points[m][2], 23)  # (the rest still follows)
        # and it still is after another one, and after saving
        cage = fc.Cage.from_text(cage.to_text())
        cage, _ = symmetry.apply(move, cage, {"points": [i, k]}, {"by": (0, 0, 3)}, vectors=("by",))
        self.assertEqual([round(cage.points[n][2], 9) for n in (i, j, k, m)], [26, 20, 26, 26])
        self.assertEqual(symmetry.isolated(cage), {i, j})
        with self.assertRaisesRegex(fc.FormError, "no symmetry"):
            symmetry.isolate(symmetry.clear(cage), {"points": [0]})

    def test_mirror_internal(self):
        """A box pushed out of shape: the picked side's shape goes to the other."""
        cage = create.box(20, 20, 20, (4, 4, 4))
        i, j = at(cage, (10, 0, 10)), at(cage, (-10, 0, 10))
        one, two = face_at(cage, (10, 2.5, 12.5)), face_at(cage, (-10, 2.5, 12.5))
        cage.points[i] += (1, 0, 2)
        out = symmetry.mirror_internal(cage, one, two)
        self.alike(out)
        self.assertEqual(out.symmetry[0]["normal"], [1.0, 0.0, 0.0])
        self.assertAlmostEqual(out.points[j][2], 12)
        back = symmetry.mirror_internal(cage, two, one)
        self.assertAlmostEqual(back.points[i][2], 10)
        with self.assertRaisesRegex(fc.FormError, "same way on both sides"):
            symmetry.mirror_internal(create.box(20, 20, 20, (4, 3, 2)), 0, 20)

    def test_mirror_internal_through_a_face(self):
        cage = create.box(20, 20, 20, (3, 3, 3))
        f = face_at(cage, (0, 0, 20))
        edges = (fc.edge(at(cage, (10 / 3, 10 / 3, 20)), at(cage, (10 / 3, -10 / 3, 20))),
                 fc.edge(at(cage, (-10 / 3, 10 / 3, 20)), at(cage, (-10 / 3, -10 / 3, 20))))  # fmt: skip
        out = self.alike(symmetry.mirror_internal(cage, f, f, edges))
        self.assertAlmostEqual(abs(out.symmetry[0]["normal"][0]), 1)

    def test_circular_internal(self):
        cage = create.cylinder(20, 30, (8, 2))
        cage.points[0] += (1, 0, 0)
        out, count = symmetry.circular_internal(cage, 0, 2)
        self.assertEqual(count, 4)
        self.alike(out)
        self.assertAlmostEqual(abs(out.symmetry[0]["axis"][2]), 1, places=2)
        ball, count = symmetry.circular_internal(create.quadball(20, 2), 0, 1)
        self.alike(ball)
        self.assertGreaterEqual(count, 2)

    def test_mirror_duplicate(self):
        half = create.place(
            create.plane(20, 10), create.turned_matrix((10.05, 0, 0), (1, 0, 0), (0, 0, 1))
        )
        out, welds = symmetry.mirror_duplicate(half, (0, 0, 0), (1, 0, 0))
        self.alike(out)
        self.assertEqual((welds, len(out.points), len(out.bodies())), (3, 15, 1))
        apart, welds = symmetry.mirror_duplicate(half, (0, 0, 0), (1, 0, 0), tolerance=0.01)
        self.assertEqual((welds, len(apart.bodies())), (0, 2))
        self.alike(apart)
        # and the copy follows
        i = at(apart, (20.05, 5, 0))
        apart, _ = symmetry.apply(move, apart, {"points": [i]}, {"by": (1, 0, 4)}, vectors=("by",))
        at(apart, (-21.05, 5, 4))

    def test_circular_duplicate(self):
        a = math.radians(60)
        wedge = create.revolve(
            create.polyline([[5, 0, 0], [15, 0, 0]]), (0, 0, 0), (0, 0, 1), 60, 2, 2
        )
        out, welds = symmetry.circular_duplicate(wedge, (0, 0, 0), (0, 0, 1), 6)
        self.alike(out)
        self.assertEqual((len(out.faces), len(out.bodies()), welds), (24, 1, 18))
        self.assertEqual(len(out.rim()), 24)
        at(out, (15 * math.cos(a), 15 * math.sin(a), 0))
        ball = create.place(
            create.sphere(5), create.turned_matrix((20, 0, 0), (1, 0, 0), (0, 0, 1))
        )
        out, _ = symmetry.circular_duplicate(ball, (0, 0, 0), (0, 0, 1), 5)
        self.alike(out)
        self.assertEqual(len(out.bodies()), 5)


if __name__ == "__main__":
    unittest.main()
