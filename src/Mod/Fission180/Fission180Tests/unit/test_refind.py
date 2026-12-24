# SPDX-License-Identifier: LGPL-2.1-or-later
"""refind.py's rule for a face or edge FreeCAD lost the name of, without FreeCAD: the
element in the same place is it; the nearest alike one (relative to the part's box) only when
as many alike elements are new as were lost, it is clearly the nearest both ways round, near
enough and not another pick of the step; nothing like it left (a hole taken away) or no
telling which: not found (the step says "pick it again"). The parts are records (what
describe() saves), so the rule is checked here on its own; the real parts are in
Fission180Tests/headless/lost_references_check.py (test_lost_references_freecad.py)."""

import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import refind  # noqa: E402

LINE = "Part::GeomLineSegment"
CIRCLE = "Part::GeomCircle"
PLANE = "Part::GeomPlane"
WALL_X = [PLANE, [1.0, 0.0, 0.0]]
WALL_Y = [PLANE, [0.0, 1.0, 0.0]]


class FakePool(refind.Pool):
    """A part given as element records ({k, t, d, r, c, s, n}) and its box."""

    def __init__(self, box, elements):
        refind.Pool.__init__(self, None)
        self._box = list(box)
        self._elements = elements

    def items(self, kind):
        return [e for e in self._elements if e["k"] == kind]

    def shape_rec(self, kind, index):
        e = self.element(kind, index)
        return {k: v for k, v in e.items() if k in ("k", "t", "d", "r")} if e else {}

    def place_rec(self, kind, index):
        e = self.element(kind, index)
        return {k: v for k, v in e.items() if k in ("c", "s")} if e else {}

    def neighbours(self, kind, index):
        e = self.element(kind, index)
        return e.get("n") if e and kind == "Edge" else None


def upright(x, y, height=10.0):
    return {
        "k": "Edge",
        "t": LINE,
        "d": [0.0, 0.0, 1.0],
        "c": [x, y, height / 2.0],
        "s": height,
        "n": [WALL_X, WALL_Y],
    }


def circle(x, y, z=10.0, r=3.0):
    return {
        "k": "Edge",
        "t": CIRCLE,
        "d": [0.0, 0.0, 1.0],
        "r": r,
        "c": [x + r, y, z],
        "s": 2 * math.pi * r,
        "n": [[PLANE, [0.0, 0.0, 1.0]], ["Part::GeomCylinder", [0.0, 0.0, 1.0]]],
    }


def box_part(width=40.0, depth=30.0, height=10.0, extra=()):
    corners = [upright(x, y, height) for x in (0.0, width) for y in (0.0, depth)]
    return FakePool([0, 0, 0, width, depth, height], corners + list(extra))


def remembered(pool, name):
    rec = refind.describe(pool, name)
    assert rec is not None, name
    return rec


class FindAgain(unittest.TestCase):
    def test_in_the_same_place(self):
        before = box_part()
        rec = remembered(before, "Edge3")
        found = refind.find_again(box_part(), rec)
        self.assertEqual((found.name, found.why), ("Edge3", "in the same place"))

    def test_a_corner_of_a_box_made_bigger_is_its_corner(self):
        rec = remembered(box_part(), "Edge4")  # (40, 30)
        after = box_part(60.0, 50.0, 25.0)
        found = refind.find_again(after, rec)
        self.assertEqual(found.name, "Edge4", found)
        self.assertEqual(after.place_rec("Edge", 4)["c"][:2], [60.0, 50.0])

    def test_renumbered_corners_are_followed(self):
        rec = remembered(box_part(), "Edge2")  # (0, 30)
        after = box_part(60.0)
        after._elements = list(reversed(after._elements))  # every number changed
        found = refind.find_again(after, rec)
        self.assertEqual(after.place_rec("Edge", int(found.name[4:]))["c"][:2], [0.0, 30.0])

    def test_a_hole_taken_away_is_gone_although_another_is_near(self):
        before = box_part(extra=[circle(16, 15), circle(24, 15)])
        rec = remembered(before, "Edge5")
        after = box_part(extra=[circle(24, 15)])
        found = refind.find_again(after, rec)
        self.assertIsNone(found.name)
        self.assertTrue(found.why.startswith("gone"), found)
        self.assertFalse(found.ambiguous)

    def test_two_alike_where_one_was_is_not_sure(self):
        rec = remembered(box_part(extra=[circle(20, 15)]), "Edge5")
        after = box_part(extra=[circle(12, 15), circle(28, 15)])
        found = refind.find_again(after, rec)
        self.assertIsNone(found.name)
        self.assertTrue(found.ambiguous, found)

    def test_a_hole_moved_a_little_is_found(self):
        rec = remembered(box_part(extra=[circle(20, 15)]), "Edge5")
        found = refind.find_again(box_part(extra=[circle(22, 15)]), rec)
        self.assertEqual(found.name, "Edge5", found)

    def test_too_far_is_gone(self):
        rec = remembered(box_part(extra=[circle(5, 15)]), "Edge5")
        found = refind.find_again(box_part(extra=[circle(35, 15)]), rec)
        self.assertIsNone(found.name)
        self.assertIn("near where it was", found.why)

    def test_another_pick_of_the_step_is_never_taken_twice(self):
        rec = remembered(box_part(), "Edge4")
        found = refind.find_again(box_part(), rec, taken={"Edge4"})
        self.assertIsNone(found.name)
        self.assertTrue(found.ambiguous, found)

    def test_a_much_bigger_radius_is_not_alike(self):
        rec = remembered(box_part(extra=[circle(20, 15, r=2)]), "Edge5")
        found = refind.find_again(box_part(extra=[circle(20, 15, r=5)]), rec)
        self.assertIsNone(found.name)

    def test_an_edge_between_other_faces_is_not_alike(self):
        """A hole's upright seam line is no corner of the box: a round face on its sides."""
        seam = upright(20, 15)
        seam["n"] = [["Part::GeomCylinder", [0.0, 0.0, 1.0]]]
        before = FakePool([0, 0, 0, 40, 30, 10], [upright(40, 0)])
        rec = remembered(before, "Edge1")
        found = refind.find_again(FakePool([0, 0, 0, 40, 30, 10], [seam]), rec)
        self.assertIsNone(found.name)

    def test_a_tilted_face_is_alike_up_to_30_degrees(self):
        def face(angle):
            a = math.radians(angle)
            n = [math.cos(a), 0.0, math.sin(a)]
            return {"k": "Face", "t": PLANE, "d": n, "c": [40.0, 15.0, 5.0], "s": 300.0}

        rec = remembered(FakePool([0, 0, 0, 40, 30, 10], [face(0)]), "Face1")
        rec["c"] = [39.0, 15.0, 5.0]  # (not in the same place)
        self.assertEqual(
            refind.find_again(FakePool([0, 0, 0, 40, 30, 10], [face(20)]), rec).name, "Face1"
        )
        self.assertIsNone(refind.find_again(FakePool([0, 0, 0, 40, 30, 10], [face(45)]), rec).name)
        self.assertIsNone(refind.find_again(FakePool([0, 0, 0, 40, 30, 10], [face(180)]), rec).name)

    def test_a_memory_from_before_is_read_as_only_or_clearly_nearest(self):
        rec = remembered(box_part(extra=[circle(20, 15)]), "Edge5")
        for key in ("o", "oc", "v", "n"):
            rec.pop(key, None)
        self.assertEqual(refind.find_again(box_part(extra=[circle(21, 15)]), rec).name, "Edge5")
        found = refind.find_again(box_part(extra=[circle(12, 15), circle(28, 15)]), rec)
        self.assertIsNone(found.name)
        self.assertTrue(found.ambiguous, found)

    def test_nothing_remembered(self):
        self.assertIsNone(refind.find_again(box_part(), {}).name)
        self.assertIsNone(refind.find_again(box_part(), None).name)


class Helpers(unittest.TestCase):
    def test_kind_of(self):
        self.assertEqual(refind.kind_of("?Edge4"), "Edge")
        self.assertEqual(refind.kind_of("Body.Pad.Face12"), "Face")
        self.assertEqual(refind.kind_of("Vertex3"), "Vertex")
        self.assertEqual(refind.kind_of("Edges"), "")
        self.assertEqual(refind.kind_of(None), "")

    def test_clear_best(self):
        self.assertEqual(refind.clear_best([(1.0, "a"), (3.0, "b")]), "a")
        self.assertIsNone(refind.clear_best([(1.0, "a"), (1.5, "b")]))
        self.assertEqual(refind.clear_best([(0.4, "only")]), "only")
        self.assertIsNone(refind.clear_best([]))

    def test_tell_says_not_found_once_per_open_document(self):
        said = []

        class Doc:
            Name = "Part1"

        class Step:
            Label = Name = "Fillet"
            Document = Doc()

        class Linked:
            Label = "Pad"

        saved = refind.log
        refind.log = said.append
        try:
            lost = refind.Found(None, "not sure: 2 like it, as near")
            refind.tell(Step(), Linked(), "Edge4", lost)
            refind.tell(Step(), Linked(), "Edge4", lost)
            self.assertEqual(len(said), 1, said)
            self.assertIn("pick it again", said[0])
            refind.forget("Part1")  # closed, opened again
            refind.tell(Step(), Linked(), "Edge4", lost)
            self.assertEqual(len(said), 2, said)
            refind.tell(Step(), Linked(), "Edge4", refind.Found("Edge7", "the only one like it"))
            self.assertIn("found again (Edge7, the only one like it)", said[-1])
        finally:
            refind.log = saved
            refind.forget("Part1")


def flat(x0, x1, z, depth=30.0):
    """A level face from x0 to x1."""
    side = math.sqrt((x1 - x0) * depth)
    d, c = [0.0, 0.0, 1.0], [(x0 + x1) / 2.0, depth / 2.0, z]
    return {"k": "Face", "t": PLANE, "d": d, "c": c, "s": side}


class Stayed(unittest.TestCase):
    """The only flat face in the same plane, or straight edge on the same line, is still that one
    however much its size changed (its middle is somewhere else then)."""

    def part(self, *faces, width=200.0):
        return FakePool([0, 0, 0, width, 30, 20], list(faces))

    def test_a_face_cut_to_a_quarter_stays_itself(self):
        rec = remembered(self.part(flat(0, 200, 20), flat(150, 200, 12)), "Face1")
        found = refind.find_again(self.part(flat(150, 200, 12), flat(0, 50, 20)), rec)
        self.assertEqual((found.name, found.why), ("Face2", refind.STAYED), found)
        self.assertIn(found.why, refind.SURE)

    def test_a_face_cut_in_two_is_not_sure(self):
        rec = remembered(self.part(flat(0, 200, 20)), "Face1")
        found = refind.find_again(self.part(flat(0, 60, 20), flat(140, 200, 20)), rec)
        self.assertNotIn(found.why, refind.SURE, found)

    def test_the_other_of_two_in_a_plane_is_not_taken_for_a_lost_one(self):
        rec = remembered(self.part(flat(0, 60, 20), flat(140, 200, 20)), "Face1")
        found = refind.find_again(self.part(flat(130, 200, 20)), rec)
        self.assertNotEqual(found.why, refind.STAYED, found)

    def test_an_edge_of_the_step_already_on_it_is_not_taken_twice(self):
        rec = remembered(self.part(flat(0, 200, 20)), "Face1")
        found = refind.find_again(self.part(flat(0, 50, 20)), rec, taken={"Face1"})
        self.assertNotEqual(found.name, "Face1", found)

    def test_a_longer_edge_on_the_same_line(self):
        rec = remembered(box_part(height=10.0), "Edge4")
        found = refind.find_again(box_part(height=50.0), rec)
        self.assertEqual((found.name, found.why), ("Edge4", refind.STAYED), found)


class MadePool(FakePool):
    """A part whose faces' origins are given (what lineage.py would read out of FreeCAD's names)."""

    def __init__(self, box, elements, origins, newest):
        FakePool.__init__(self, box, elements)
        self.owner, self.given, self.newest = object(), origins, newest

    def origins(self, kind, index):
        return [o for o in self.given[index - 1 : index] if o] if kind == "Face" else []

    def made_by(self, kind, rec):
        made = refind.origins_of(rec)
        return [i for i in range(1, self.count(kind) + 1) if made and self.origins(kind, i) == made]

    def newest_curves(self, origins):
        return {"s1": self.newest}

    def extruded_way(self, origins):
        return 0


class OnItsSide(unittest.TestCase):
    """The rim between a duct's slope and its top: is the edge there still that one (Pool._on_its_side)?"""

    TOP = [PLANE, [0.0, 0.0, 1.0]]
    SLOPE = [PLANE, [0.0, -0.968, 0.252]]
    SPLINE = ["Part::GeomBSplineSurface", None]

    def stays(self, was, now):
        pool = FakePool([0, 0, 0, 40, 40, 50], [dict(circle(0, 0), n=now)])
        pool._end_turned = lambda *_args: False
        return refind.Pool._on_its_side(pool, "Edge", 1, {"k": "Edge", "n": was})

    def test_a_slope_that_is_a_spline_at_another_width(self):
        # (a slope faces up a little, as the top does: it is not the top)
        self.assertTrue(self.stays([self.SPLINE, self.TOP], [self.SLOPE, self.TOP]))
        self.assertTrue(self.stays([self.SLOPE, self.TOP], [self.TOP, self.SPLINE]))

    def test_a_wall_that_faces_the_other_way_is_another(self):
        out, back = [PLANE, [0.0, -1.0, 0.0]], [PLANE, [0.0, 1.0, 0.0]]
        self.assertTrue(self.stays([out, self.TOP], [self.TOP, out]))
        self.assertFalse(self.stays([out, self.TOP], [back, self.TOP]))


class AnotherLine(unittest.TestCase):
    """A bracket's shelf (made by line 3 of its sketch) whose line is deleted: the only flat face like it now is
    the slope that line 2 makes, the end of the foot before."""

    def remembered(self):
        shelf = MadePool([0, 0, 0, 200, 30, 20], [flat(0, 200, 20)], ["s1.g3/GXTR"], 6)
        return remembered(shelf, "Face1")

    def found(self, origin):
        slope = dict(flat(0, 190, 18), d=[0.05, 0.0, math.sqrt(1 - 0.05**2)])
        part = MadePool([0, 0, 0, 200, 30, 20], [slope], [origin], 6)
        return refind.find_again(part, self.remembered())

    def test_the_face_of_a_line_that_was_there_is_another_one(self):
        self.assertIsNone(self.found("s1.g2/GXTR").name)

    def test_the_face_of_a_line_drawn_since_is_it(self):
        self.assertEqual(self.found("s1.g7/GXTR").name, "Face1")

    def test_a_face_nobody_knows_the_origin_of_is_taken_as_before(self):
        self.assertEqual(self.found("").name, "Face1")

    def test_a_face_of_another_sketch_is_another_one(self):
        self.assertIsNone(self.found("s2.g1/GXTR").name)


class SideRound(unittest.TestCase):
    """An upright edge whose one wall went from flat to round (a side swapped for an arc) stays the edge."""

    def on_its_side(self, was, now):
        pool = FakePool([0, 0, 0, 1, 1, 1], [dict(upright(0, 0), n=now)])
        return pool._on_its_side("Edge", 1, dict(upright(0, 0), n=was))

    def test_one_wall_round(self):
        round_ = ["Part::GeomCylinder", [0.0, 0.0, 1.0]]
        self.assertTrue(self.on_its_side([WALL_X, WALL_Y], [round_, WALL_Y]))

    def test_a_wall_that_faces_the_other_way(self):
        self.assertFalse(self.on_its_side([WALL_X, WALL_Y], [[PLANE, [-1.0, 0.0, 0.0]], WALL_Y]))

    def test_both_walls_other_ones(self):
        round_ = ["Part::GeomCylinder", [0.0, 0.0, 1.0]]
        self.assertFalse(self.on_its_side([WALL_X, WALL_Y], [round_, [PLANE, [0.0, -1.0, 0.0]]]))


if __name__ == "__main__":
    unittest.main()
