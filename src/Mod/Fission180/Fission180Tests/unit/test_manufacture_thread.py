# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE > Thread, the numbers (manufacture_thread, manufacture_core), by hand:
M10 x 1.5: H = 0.8660 x 1.5 = 1.2990, minor 10 - 1.0825 x 1.5 = 8.3762, tap drill 8.5."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import manufacture_core as core  # noqa: E402
from fission180 import manufacture_thread as mt  # noqa: E402


def freecad_tip(major, minor, internal):
    """Where FreeCAD's ThreadMilling.threadRadii puts a sharp tool's tip."""
    height = (major - minor) / 2.0 * 1.6
    return major / 2.0 + height / 8.0 if internal else minor / 2.0 - height / 4.0


class Detect(unittest.TestCase):
    def test_holes_by_their_tap_drill(self):
        for diameter, label in (
            (8.5, "M10x1.5"),
            (8.8, "M10x1.25"),
            (5.0, "M6x1"),
            (6.8, "M8x1.25"),
        ):
            self.assertEqual(mt.detect(diameter, True).label, label)

    def test_bosses_by_their_own_diameter(self):
        self.assertEqual(mt.detect(10.0, False).label, "M10x1.5")
        self.assertEqual(mt.detect(6.35, False).label, "1/4-20 UNC")

    def test_nothing_fits(self):
        self.assertIsNone(mt.detect(9.7, True))
        with self.assertRaises(mt.ThreadError) as said:
            mt.cut({"thread": "auto"}, 9.7, True)
        self.assertIn("tap drill", str(said.exception))


class Depth(unittest.TestCase):
    def test_hole(self):
        # the sharp corner: 5 + 1.2990 / 8 = 5.1624, the hole's wall at 4.25: 0.9124 deep
        found = mt.cut({"thread": "auto"}, 8.5, True)
        self.assertAlmostEqual(found["depth"], 0.9124, 4)
        self.assertEqual(found["pitch"], 1.5)
        # a tip 0.1875 (pitch / 8) wide ends at the major diameter itself: 5 - 4.25
        self.assertAlmostEqual(mt.cut({"thread": "auto"}, 8.5, True, 0.1875)["depth"], 0.75, 9)

    def test_boss(self):
        # minor 8.3762 / 2 - 1.2990 / 4 = 3.8633: 1.1367 into the 5 mm radius
        found = mt.cut({"thread": "M10x1.5"}, 10.0, False)
        self.assertAlmostEqual(found["depth"], 1.1367, 4)
        # a tip pitch / 4 wide ends at the minor diameter: 5 - 4.1881
        self.assertAlmostEqual(
            mt.cut({"thread": "M10x1.5"}, 10.0, False, 0.375)["depth"], 0.8119, 4
        )

    def test_custom_is_half_the_offset(self):
        options = {"thread": "custom", "thread_pitch": 2.0, "pitch_diameter_offset": 2.4}
        found = mt.cut(options, 20.0, True)
        self.assertEqual((found["pitch"], found["depth"]), (2.0, 1.2))
        for key in ("thread_pitch", "pitch_diameter_offset"):
            with self.assertRaises(mt.ThreadError):
                mt.cut(dict(options, **{key: 0.0}), 20.0, True)

    def test_a_hole_of_the_wrong_size(self):
        for hole in (10.0, 7.0):
            with self.assertRaises(mt.ThreadError) as said:
                mt.cut({"thread": "M10x1.5"}, hole, True)
            self.assertIn("8.5 mm", str(said.exception))

    def test_a_blunt_tip(self):
        with self.assertRaises(mt.ThreadError) as said:
            mt.cut({"thread": "M6x1"}, 5.0, True, 0.2)
        self.assertIn("0.125", str(said.exception))

    def test_freecad_ends_where_asked(self):
        for diameter, depth, internal in (
            (8.5, 0.9124, True),
            (10.0, 1.1367, False),
            (30, 2, True),
        ):
            major, minor = mt.freecad_diameters(diameter, depth, internal)
            self.assertEqual(minor if internal else major, diameter)
            want = diameter / 2.0 + (depth if internal else -depth)
            self.assertAlmostEqual(freecad_tip(major, minor, internal), want, 9)


class Tools(unittest.TestCase):
    def test_problems(self):
        found = mt.cut({"thread": "auto"}, 8.5, True)
        good = core.make_tool("thread", 6.0)
        self.assertEqual(core.tool_problems(good), [])
        self.assertEqual(mt.problems(found, good, 8.5, 15.0), [])
        say = lambda **more: " ".join(  # noqa: E731
            mt.problems(found, core.make_tool("thread", 6.0, **more), 8.5, 15.0)
        )
        self.assertIn("neck", say(neck_diameter=5.0))
        self.assertIn("pitch of 1 mm only", say(pitch=1.0))
        self.assertIn("reaches only 10 mm", say(shoulder_length=10.0))
        big = mt.problems(found, core.make_tool("thread", 9.0), 8.5, 15.0)
        self.assertIn("does not fit", big[0])

    def test_tool_file_and_back(self):
        t = core.make_tool("thread", 6.0, pitch=1.5)
        data = core.to_fctb(t)
        self.assertEqual(data["shape-type"], "ThreadMill")
        self.assertEqual(data["parameter"]["Crest"], "0.0000 mm")  # (Fission 180 allows for it)
        back = core.from_fctb(data)
        for key in ("type", "diameter", "neck_diameter", "tip_width", "pitch"):
            self.assertEqual(back[key], t[key])
        freecad = core.from_fctb(
            {
                "shape-type": "ThreadMill",
                "parameter": {
                    "Crest": "0.10 mm",
                    "Diameter": "5.00 mm",
                    "NeckDiameter": "3.00 mm",
                    "NeckLength": "20.00 mm",
                    "ShankDiameter": "5.00 mm",
                },
            }
        )
        got = [freecad[k] for k in ("type", "tip_width", "neck_diameter", "shoulder_length")]
        self.assertEqual(got, ["thread", 0.1, 3.0, 20.0])


class Choices(unittest.TestCase):
    def test_every_choice_is_known(self):
        keys = [k for k, _t in mt.choices()]
        self.assertEqual(keys[:2], ["auto", "custom"])
        self.assertEqual(len(keys), len(set(keys)))
        for key in ("M3x0.5", "M10x1.5", "1/4-20 UNC"):
            self.assertIn(key, keys)
        self.assertTrue(all(mt.named(k) for k in keys[2:]))


if __name__ == "__main__":
    unittest.main()
