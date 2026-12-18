# SPDX-License-Identifier: LGPL-2.1-or-later
"""The glyph of a sketch pattern or mirror (fission180/sketch_pattern_glyphs.py): its shape,
where it stands and what a click on it takes. Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import sketch_pattern_glyphs as g  # noqa: E402


class Glyphs(unittest.TestCase):
    def test_each_kind_has_its_own_picture_in_a_frame(self):
        shapes = {kind: g.glyph_lines(kind) for kind in ("rectangular", "circular", "mirror")}
        for kind, lines in shapes.items():
            self.assertGreater(len(lines), 1, kind)
            self.assertEqual(lines[0], g.glyph_lines("rectangular")[0])  # the frame
            for poly in lines:
                for x, y in poly:
                    self.assertLessEqual(abs(x), 0.5)
                    self.assertLessEqual(abs(y), 0.5)
        self.assertEqual(len({len(v) for v in shapes.values()}), 3)

    def test_it_keeps_its_size_on_the_screen(self):
        small = g.placed("rectangular", (0.0, 0.0), 0.1)
        big = g.placed("rectangular", (0.0, 0.0), 0.2)
        side = lambda lines: max(p[0] for p in lines[0]) - min(p[0] for p in lines[0])  # noqa
        self.assertAlmostEqual(side(small), g.GLYPH_PX * 0.1)
        self.assertAlmostEqual(side(big), g.GLYPH_PX * 0.2)

    def test_where_it_stands(self):
        base, offset = g.anchor("rectangular", box=(10, 20, 30, 40))
        self.assertEqual(base, (10, 20))
        self.assertTrue(offset[0] < 0 and offset[1] < 0)  # below left of the originals
        base, offset = g.anchor("circular", centre=(5, 6))
        self.assertEqual(base, (5, 6))
        base, offset = g.anchor("mirror", box=(-30, 0, -20, 10), line=((0, -50), (0, 50)))
        self.assertAlmostEqual(base[0], 0.0)  # on the line, across from the originals
        self.assertAlmostEqual(base[1], 5.0)
        self.assertAlmostEqual(offset[0], 0.0)  # (moved along it, off the Symmetric glyphs)
        self.assertIsNone(g.anchor("circular"))

    def test_a_click_takes_it_within_reach(self):
        mm = 0.5
        centre = g.centre_of((0, 0), (-14, -14), mm)
        self.assertEqual(centre, (-7.0, -7.0))
        self.assertTrue(g.hit((-7.0, -7.0), centre, mm))
        edge = (g.GLYPH_PX / 2 + g.REACH_PX) * mm
        self.assertTrue(g.hit((-7.0 + edge - 0.01, -7.0), centre, mm))
        self.assertFalse(g.hit((-7.0 + edge + 0.01, -7.0), centre, mm))


if __name__ == "__main__":
    unittest.main()
