# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the parts of a planned assembly stand (fission180.partdown.placing); the places here were
worked out by hand."""

import os
import unittest

from fission180.partdown import files, placing, plan

STAND = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures", "partdown", "pen_stand")
PEG = """partdown 2
part "Peg" {
  sketch round on xy(5) { a = circle(d: 6) }
  body = extrude(round, 10)
  frame up = place(z: [0, 0, 1], origin: [1, 2, 3])
  frame aside = place(x: [0, 0, 1], z: [1, 0, 0], origin: [4, 0, 0])
  frame lid = place(body.top, at: [7, 8])
  frame rod = axis(body, at: body.top)
}
"""


def stand(joints, uses=('use a = part("peg.part")', 'use b = part("peg.part")'), more=None):
    """{use: matrix} of an assembly of pegs."""
    made = {"peg.part": PEG, "all.asm": 'partdown 2\nassembly "All" {\n%s\n}\n' % "\n".join(uses + (joints,))}
    made.update(more or {})
    result = plan.make(made, "all.asm")
    if result["findings"]:
        raise AssertionError(result["findings"][0]["reason"])
    return placing.places(result)


class Places(unittest.TestCase):
    def goes(self, matrix, point, wanted):
        rows = [matrix[0:4], matrix[4:8], matrix[8:12]]
        for got, value in zip(placing.carried(rows, point), wanted):
            self.assertAlmostEqual(got, value, 9)

    def test_the_first_stands_still_and_frames_meet_face_to_face(self):
        found = stand("joint j = fixed(a.up, b.up)")
        self.assertEqual(found["a"], [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0])
        self.goes(found["b"], [1, 2, 3], [1, 2, 3])
        self.goes(found["b"], [2, 2, 3], [2, 2, 3])  # (x the same way)
        self.goes(found["b"], [1, 2, 13], [1, 2, -7])  # (z against each other)

    def test_the_same_way(self):
        found = stand("joint j = fixed(a.aside, b.up, same_way: true)")
        self.goes(found["b"], [1, 2, 13], [14, 0, 0])
        self.goes(found["b"], [2, 2, 3], [4, 0, 1])

    def test_a_turn_and_a_slide_along_the_first_frame(self):
        found = stand("joint j = revolute(a.up, b.up, at: 90 deg, same_way: true)")
        self.goes(found["b"], [2, 2, 3], [1, 3, 3])
        found = stand("joint j = prismatic(a.aside, b.up, at: 6)")
        self.goes(found["b"], [1, 2, 3], [10, 0, 0])
        found = stand("joint j = planar(a.up, b.up, at_x: 5, at_y: -2, same_way: true)")
        self.goes(found["b"], [1, 2, 3], [6, 0, 3])

    def test_joints_name_the_parts_in_any_order(self):
        there, back = stand("joint j = fixed(a.up, b.aside)"), stand("joint j = fixed(b.aside, a.up)")
        for a, b in zip(there["b"], back["b"]):
            self.assertAlmostEqual(a, b, 12)

    def test_an_offset_counts_from_its_frame(self):
        moved = "offset_a: place(z: [0, 0, 1], origin: [0, 0, 5])"
        found = stand("joint j = fixed(a.aside, b.up, same_way: true, %s)" % moved)
        self.goes(found["b"], [1, 2, 3], [9, 0, 0])

    def test_the_first_part_on_the_world(self):
        found = stand("joint j = fixed(world, a.up, same_way: true)\njoint k = fixed(a.up, b.up, same_way: true)")
        for name in "ab":
            self.goes(found[name], [1, 2, 3], [0, 0, 0])

    def test_another_part_on_the_world(self):
        """The first part stands at the origin all the same, and what hangs on it with it."""
        uses = tuple('use %s = part("peg.part")' % name for name in "abc")
        found = stand("joint j = fixed(world, b.up, same_way: true)\njoint k = fixed(a.aside, c.up, same_way: true)", uses)
        self.goes(found["a"], [1, 2, 3], [1, 2, 3])
        self.goes(found["b"], [1, 2, 3], [0, 0, 0])
        self.goes(found["c"], [1, 2, 13], [14, 0, 0])

    def test_a_mirror_image(self):
        uses = ('use a = part("peg.part")', 'use b = part("peg.part", mirror: yz)')
        found = stand("joint j = fixed(a.up, b.up, same_way: true)", uses)
        self.goes(found["b"], [1, 2, 3], [1, 2, 3])
        self.goes(found["b"], [2, 2, 3], [0, 2, 3])  # (the file's +x points to -x now)
        self.goes(found["b"], [1, 3, 4], [1, 3, 4])

    def test_a_frame_on_the_end_of_an_extrude(self):
        found = stand("joint j = fixed(a.lid, b.up, same_way: true)")
        self.goes(found["b"], [1, 2, 3], [7, 8, 15])

    def test_what_only_the_built_part_knows(self):
        uses = tuple('use %s = part("peg.part")' % n for n in "abcd")
        found = stand("joint j = fixed(a.rod, b.up)\njoint k = fixed(b.up, c.up)\njoint l = fixed(a.up, d.up)", uses)
        self.assertEqual((found["b"], found["c"]), (None, None))
        self.assertIsNotNone(found["d"])

    def test_the_built_part_may_tell(self):
        asked = []

        def built(part, step):
            asked.append((part, step["id"]))
            return [[0, 1, 0, 0], [-1, 0, 0, 0], [0, 0, 1, 15]]  # (the rod's end; its x is not the file's to say)

        for mirror, wanted in (("", [2, 0, 15]), (", mirror: yz", [2, 0, 15])):
            peg = 'use a = part("peg.part"%s)' % mirror
            made = {"peg.part": PEG, "all.asm": 'partdown 2\nassembly "All" {\n%s\nuse b = part("peg.part")\n' % peg}
            made["all.asm"] += "joint j = fixed(a.rod, b.up, same_way: true)\n}\n"
            result = plan.make(made, "all.asm")
            self.assertIsNone(placing.places(result)["b"])
            found = placing.places(result, built)
            self.goes(found["b"], [1, 2, 3], [0, 0, 15])
            self.goes(found["b"], [3, 2, 3], wanted)
        self.assertEqual(set(asked), {("peg.part", "rod")})
        self.assertIsNone(placing.places(result, lambda part, step: None)["b"])

    def test_the_formulas_of_an_origin(self):
        text = PEG.replace("  sketch", "  param h: length = 10\n  param off: length = 5\n  sketch", 1)
        text = text.replace("xy(5)", "xy(off)").replace("(round, 10)", "(round, h)").replace("[1, 2, 3]", "[1, h, 3]")
        text = text.replace("at: [7, 8]", "at: [7, h / 5]")
        (peg,) = plan.make({"peg.part": text})["parts"]
        steps = {s["id"]: s for s in peg["steps"]}
        self.assertEqual(placing.origin_nums(steps["up"], peg), [1, {"value": 10, "formula": "h"}, 3])
        self.assertEqual(
            placing.origin_nums(steps["lid"], peg),
            [7, {"value": 2, "formula": "h / 5"}, {"value": 15, "formula": "off + h"}],
        )
        self.assertIsNone(placing.origin_nums(steps["rod"], peg))

    def test_the_origins_on_every_end_of_an_extrude(self):
        # (the y of a face is its z cross its x: up on a wall, to the front on the bottom)
        for plane, more, face, wanted in (
            ("xz(2)", "", "end", [3, -12, 4]),
            ("xz(2)", "", "start", [-3, -2, 4]),
            ("xz(2)", ", down: true", "end", [-3, 8, 4]),
            ("yz(1)", ", both: true", "right", [6, 3, 4]),
            ("yz(1)", ", both: true", "left", [-4, -3, 4]),
            ("xy(1)", ", from: 2", "bottom", [3, -4, 3]),
        ):
            body = "sketch s on %s { a = rect(20, 20) }\nb = extrude(s, 10%s)\nframe f = place(b.%s, at: [3, 4])"
            made = plan.make({"a.part": 'partdown 2\npart "A" {\n%s\n}\n' % (body % (plane, more, face))})
            self.assertEqual(made["findings"], [])
            (part,) = made["parts"]
            self.assertEqual(placing.origin_nums(part["steps"][-1], part), wanted, (plane, more, face))

    def test_an_assembly_in_an_assembly(self):
        pair = (
            'partdown 2\nassembly "Pair" {\nuse left = part("peg.part")\nuse right = part("peg.part")\n'
            "joint j = fixed(left.aside, right.up, same_way: true)\n}\n"
        )
        uses = ('use base = part("peg.part")', 'use pair = assembly("pair.asm")')
        found = stand("joint j = fixed(base.up, pair.right.up, same_way: true)", uses, {"pair.asm": pair})
        self.assertEqual(sorted(found), ["base", "pair.left", "pair.right"])
        self.goes(found["pair.right"], [1, 2, 3], [1, 2, 3])
        self.goes(found["pair.right"], [2, 2, 3], [2, 2, 3])
        self.goes(found["pair.left"], [4, 0, 0], [1, 2, 3])  # (its frame lies on that of the other one)
        self.goes(found["pair.left"], [4, 0, 1], [2, 2, 3])

    def test_the_pen_stand(self):
        found = placing.places(plan.make(files.read(STAND)))
        self.goes(found["sign"], [5, 6, 7], [5, 6, 7])
        self.goes(found["foot_right"], [0, 0, -4], [22, 8, -4])
        self.goes(found["foot_left"], [1, 0, 0], [-23, 8, 0])
        self.goes(found["back_foot"], [0, 0, -7], [0, 27, -7])

    def test_a_part_alone(self):
        self.assertEqual(placing.places(plan.make({"peg.part": PEG})), {})


if __name__ == "__main__":
    unittest.main()
