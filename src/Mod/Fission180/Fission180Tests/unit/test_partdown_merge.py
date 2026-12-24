# SPDX-License-Identifier: LGPL-2.1-or-later
"""A changed Partdown file against the design that was made from the older one and worked on by
hand since (fission180.partdown.merge), with the made-up pen stand of the fixtures."""

import json
import os
import time
import unittest

from fission180.partdown import files, merge, plan

STAND = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures", "partdown", "pen_stand")
TEXTS = files.read(STAND)["files"]
BEFORE = plan.make(TEXTS)
THICK = ("thick: length = 12", "thick: length = 14")
FOOT = "  soft_foot = chamfer(edges(plate.bottom, plate.sides), 0.6)\n"


def edited(*changes, name="base.part"):
    """The plan of the stand with (old text, new text) put into one of its files."""
    texts = dict(TEXTS)
    for old, new in changes:
        if old not in texts[name]:
            raise AssertionError("not in the fixture: %s" % old)
        texts[name] = texts[name].replace(old, new)
    return plan.make(texts)


def base(key, path=None, held=None, **more):
    """What the design says about one line of base.part."""
    out = dict(more)
    if path:
        out["values"] = {path: held}
    return {"base.part#" + key: out}


class Compare(unittest.TestCase):
    def changes(self, new, now=None):
        found = merge.compare(BEFORE, new, now)
        json.dumps(found)
        for change in found:
            self.assertIn("(%s, line %d)" % (change["file"], change["line"]), change["say"])
            if change["do"] == "conflict" or change["do"] == "keep" and change["says"] is not None:  # (a person is asked: what it is of, and what both sides have)
                self.assertTrue(change["called"] and change["held"] and change["says"], change)
        return found

    def one(self, new, now=None):
        found = self.changes(new, now)
        self.assertEqual(len(found), 1, [c["say"] for c in found])
        return found[0]

    def is_change(self, change, do, key, path=None, **more):
        self.assertEqual((change["do"], change["key"], change["path"]), (do, "base.part#" + key, path), change["say"])
        for name, value in more.items():
            self.assertEqual(change[name], value)

    # ---- the file changed

    def test_the_same_file_changes_nothing(self):
        self.assertEqual(self.changes(plan.make(TEXTS)), [])

    def test_lines_that_only_moved_down_change_nothing(self):
        self.assertEqual(self.changes(edited(("partdown 2\n", "partdown 2\n\n\n// (reworded)\n"))), [])

    def test_a_param_and_not_all_that_follows_from_it(self):
        change = self.one(edited(THICK))
        self.is_change(change, "set", "thick", "value", before=12, new=14, now=12, line=10)
        self.assertIn("14 mm instead of 12 mm", change["say"])

    def test_a_number_of_a_step(self):
        change = self.one(edited(("depth: 100", "depth: 90")))
        self.is_change(change, "set", "front_lean", "depth", before=100, new=90)

    def test_another_formula_with_the_same_value(self):
        change = self.one(edited(("depth: thick - 1.5", "depth: thick * 0.875")))
        self.is_change(change, "set", "pen_holes", "depth")
        self.assertEqual(change["new"], {"value": 10.5, "formula": "thick * 0.875"})

    def test_one_point_of_a_spline_and_one_end_of_a_line(self):
        change = self.one(edited(("[wide / 2 - 8, deep * 0.9]", "[wide / 2 - 9, deep * 0.9]")))
        self.is_change(change, "set", "footprint", "shapes.right_side.pieces.2.points.1")
        change = self.one(edited(("line([wide / 2, deep * 0.6])", "line([wide / 2, deep * 0.5])")))
        self.is_change(change, "set", "footprint", "shapes.right_side.pieces.1.to")  # (once, not for both lines)

    def test_a_new_line_says_where_it_goes(self):
        change = self.one(edited((FOOT, "  top_soft = fillet(edges(plate.top), 0.4)\n" + FOOT)))
        self.is_change(change, "add", "top_soft", after="base.part#cable_way")

    def test_a_line_that_is_gone(self):
        self.is_change(self.one(edited((FOOT, ""))), "remove", "soft_foot")

    def test_other_faces_are_more_than_a_number(self):
        change = self.one(edited(("edges(plate.bottom, plate.sides), 0.6", "edges(plate.bottom), 0.6")))
        self.is_change(change, "remake", "soft_foot", what=["edges"])

    def test_a_shape_more_in_a_sketch(self):
        found = self.one(edited(("slot(from: [20, 0]", "circle(d: 1) + slot(from: [20, 0]")))
        self.is_change(found, "remake", "cable")
        self.assertIn("how its shapes are joined", found["what"])

    def test_lines_in_another_order(self):
        new = edited((FOOT, ""), ("  // Three pens in a row", FOOT + "  // Three pens in a row"))
        self.is_change(self.one(new), "move", "soft_foot", after="base.part#plate")

    def test_notes_and_switches(self):
        self.is_change(self.one(edited(("// Room for the sign, 0.2", "// Room for it, 0.2"))), "set", "sign_slot", "note")
        change = self.one(edited(("  soft_foot =", "  //off soft_foot =")))
        self.is_change(change, "set", "soft_foot", "off", before=False, new=True)

    def test_colors_and_joints(self):
        found = self.one(edited(("#3b6ea5", "#aa3322")))
        self.assertEqual((found["key"], found["path"], found["new"]), ("base.part", "color", "#aa3322"))
        found = self.one(edited(("limit: -80..20 deg", "limit: -70..20 deg"), name="main.asm"))
        self.assertEqual((found["key"], found["path"], found["new"]), ("main.asm#fold", "limits.turn", [-70, 20]))

    def test_a_whole_part_comes_and_goes(self):
        gone = TEXTS["main.asm"][TEXTS["main.asm"].index("  use back_foot") : TEXTS["main.asm"].rindex("}")]
        found = self.changes(edited((gone, ""), name="main.asm"))
        self.assertEqual(
            [(c["do"], c["key"]) for c in found],
            [("remove", "main.asm#back_foot"), ("remove", "main.asm#back_foot_place"), ("remove", "foot.part@back_foot")],
        )
        back = merge.compare(edited((gone, ""), name="main.asm"), BEFORE)
        self.assertEqual({(c["do"], c["key"]) for c in back}, {("add", c["key"]) for c in found})

    # ---- the hand changed

    def test_what_a_hand_changed_stays(self):
        change = self.one(plan.make(TEXTS), base("thick", "value", 13))
        self.is_change(change, "keep", "thick", "value", now=13)

    def test_what_follows_from_a_param_that_a_hand_changed_is_no_hand_change(self):
        now = base("wide", "value", 64)
        now.update(base("footprint", "shapes.right_side.pieces.0.to", [32, 0]))
        now.update(base("pitch", "value", 64 / 3.0))
        now.update(base("pens", "shapes.holes.at.0", [-64 / 3.0, 20]))
        self.is_change(self.one(plan.make(TEXTS), now), "keep", "wide", "value")
        moved = base("wide", "value", 64)
        moved.update(base("footprint", "shapes.right_side.pieces.0.to", [30, 0]))  # (held where it was)
        self.assertEqual([c["do"] for c in self.changes(plan.make(TEXTS), moved)], ["keep", "keep"])

    def test_the_file_and_the_hand_on_different_things(self):
        found = self.changes(edited(THICK), base("soft_foot", "size", 1))
        self.assertEqual([(c["do"], c["path"]) for c in found], [("set", "value"), ("keep", "size")])

    def test_both_changed_the_same_number(self):
        change = self.one(edited(THICK), base("thick", "value", 13))
        self.is_change(change, "conflict", "thick", "value", before=12, new=14, now=13)
        for said in ("12 mm", "13 mm", "14 mm"):
            self.assertIn(said, change["say"])

    def test_both_changed_it_to_the_same(self):
        self.assertEqual(self.changes(edited(THICK), base("thick", "value", 14.0000001)), [])

    def test_a_hand_removed_it(self):
        now = base("soft_foot", there=False)
        self.is_change(self.one(plan.make(TEXTS), now), "keep", "soft_foot")
        self.is_change(self.one(edited(("sides), 0.6", "sides), 0.7")), now), "conflict", "soft_foot")
        self.assertEqual(self.changes(edited((FOOT, "")), now), [])

    def test_a_hand_changed_what_the_file_leaves_out(self):
        change = self.one(edited((FOOT, "")), base("soft_foot", "size", 1))
        self.is_change(change, "conflict", "soft_foot", "size", now=1)

    def test_a_choice_shows_what_it_is_of_and_both_sides(self):
        change = self.one(edited(THICK), base("thick", "value", 13))
        self.assertEqual((change["called"], change["held"], change["says"]), ('"How thick the plate is"', "13 mm", "14 mm"))
        change = self.one(edited(("sides), 0.6", "sides), 0.7")), base("soft_foot", "size", 1))
        self.assertEqual((change["held"], change["says"]), ("1 mm", "0.7 mm"))
        self.assertTrue(change["called"].startswith('"Soft foot": '), change["called"])

    def test_a_hand_changed_what_is_made_again(self):
        found = self.changes(edited(("edges(plate.bottom, plate.sides)", "edges(plate.bottom)")), base("soft_foot", "size", 1))
        self.assertEqual([(c["do"], c["path"]) for c in found], [("remake", None), ("keep", "size")])

    def test_switched_off_by_hand(self):
        self.is_change(self.one(plan.make(TEXTS), base("soft_foot", off=True)), "keep", "soft_foot", "off")

    # ---- what cannot be done

    def test_something_made_by_hand_stands_on_a_line_that_is_gone(self):
        change = self.one(edited((FOOT, "")), base("soft_foot", stood_on_by=["Fillet 3"]))
        self.is_change(change, "blocked", "soft_foot", stands=["Fillet 3"])
        self.assertIn("Fillet 3", change["say"])

    def test_what_goes_as_well_holds_nothing_back(self):
        cable = TEXTS["base.part"][TEXTS["base.part"].index("  // A cable") : TEXTS["base.part"].index(FOOT)]
        found = self.changes(edited((cable, "")), base("cable", stood_on_by=["base.part#cable_way"]))
        self.assertEqual([c["do"] for c in found], ["remove", "remove"])

    def test_a_line_that_cannot_be_read_leaves_the_old_one_alone(self):
        change = self.one(edited(("soft_foot = chamfer", "soft_foot = chamferr")))
        self.is_change(change, "blocked", "soft_foot")
        self.assertIn('Did you mean "chamfer"?', change["say"])
        new = edited(("  // Three pens in a row", "  odd = frobnicate(plate)\n  late = shell(wall: 1)\n  // Three pens in a row"))
        self.assertEqual([(c["do"], c["key"][10:]) for c in self.changes(new)], [("blocked", "odd"), ("blocked", "late")])

    def test_what_stood_behind_a_line_that_is_gone_is_tried_again(self):
        late = "  late = shell(wall: 1)\n"
        odd, other = "  odd = frobnicate(plate)\n", "  odd = frobnicate(plate, 2)\n"
        old, still, freed = (edited(("  // Three pens", text + late + "  // Three pens")) for text in (odd, odd, ""))
        self.assertEqual(merge.compare(old, still), [])
        found = merge.compare(old, freed)
        self.assertEqual([(c["do"], c["key"][10:]) for c in found][:1], [("add", "late")])
        self.assertIn("tried again", found[0]["say"])
        found = merge.compare(old, edited(("  // Three pens", other + late + "  // Three pens")))
        self.assertNotIn("add", {c["do"] for c in found})

    def test_a_file_that_cannot_be_read_removes_nothing(self):
        self.assertEqual({c["do"] for c in self.changes(edited(("partdown 2", "partdown 7"), name="main.asm"))}, {"blocked"})
        found = self.changes(edited(("partdown 2", "partdown 7"), name="foot.part"))
        self.assertEqual({c["do"] for c in found}, {"blocked"})

    def test_a_large_file_is_compared_quickly(self):
        lines = ["let a%d = %d" % (i, i) for i in range(4000)]
        old, new = (
            plan.make({"a.part": 'partdown 2\npart "A" {\n%s\n}\n' % "\n".join(rows)}) for rows in (lines, lines[::-1])
        )
        start = time.monotonic()
        merge.compare(old, new)
        self.assertLess(time.monotonic() - start, 20.0)


class Paths(unittest.TestCase):
    def test_ids_with_dots(self):
        step = {"shapes": [{"id": "rim"}, {"id": "rim.1"}]}
        self.assertEqual(merge.shape_of("shapes.rim.1.at", step), ("rim.1", ["at"]))
        self.assertEqual(merge.shape_of("shapes.rim.center", step), ("rim", ["center"]))
        self.assertEqual(merge.shape_of("height", step), (None, ["height"]))

    def test_all_numbers_of_a_step_once(self):
        part = next(p for p in BEFORE["parts"] if p["id"] == "base.part")
        steps = {s["id"]: s for s in part["steps"]}
        self.assertEqual(sorted(merge.values_of(steps["plate"])), ["height"])
        self.assertEqual(
            sorted(merge.values_of(steps["footprint"])),
            ["plane.at", "shapes.right_side.pieces.0.from", "shapes.right_side.pieces.0.to"]
            + ["shapes.right_side.pieces.1.to"]
            + ["shapes.right_side.pieces.2.points.%d" % i for i in (1, 2)]
            + ["shapes.whole.1.at"],
        )
        self.assertEqual(sorted(merge.values_of(steps["hinge"])), ["place.origin", "place.x", "place.z"])


if __name__ == "__main__":
    unittest.main()
