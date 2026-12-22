# SPDX-License-Identifier: LGPL-2.1-or-later
"""Unit tests for fission180/drawing_pack.py: views, balloons and the parts list on one sheet.

cd src/Mod/Fission180 && python3 -m unittest Fission180Tests.unit.test_drawing_pack"""

import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import drawing_core as core  # noqa: E402
from fission180 import drawing_pack as pack  # noqa: E402

FRAME = core.frame_rect("ISO", "A4")
WHOLE = (FRAME[0] + 5, FRAME[1] + 5, FRAME[2] - 5, FRAME[3] - 5)
TITLE = core.title_block_rect("ISO", "A4")
KINDS = ["", "Top", "Right", "FrontTopRight"]
WINCH = [(100, 84), (100, 82), (82, 84), (121, 103)]  # a small winch, mm at 1:1
SCALES = [a / float(b) for a, b in core.SCALES]


def rect(place, size, scale):
    w, h = size[0] * scale / 2.0, size[1] * scale / 2.0
    return place[0] - w, place[1] - h, place[0] + w, place[1] + h


class Pack(unittest.TestCase):
    def check(self, plan, sizes, table=None):
        rects = [rect(p, s, plan["scale"]) for p, s in zip(plan["places"], sizes)]
        if table:
            x, y = plan["table"]
            rects.append((x, y - table[1], x + table[0], y))
        for i, a in enumerate(rects):
            for b in rects[i + 1 :] + [TITLE]:
                self.assertFalse(core.rects_overlap(a, b), (a, b))
            inside = a[0] >= FRAME[0] and a[1] >= FRAME[1] and a[2] <= FRAME[2] and a[3] <= FRAME[3]
            self.assertTrue(inside, a)

    def test_a_winch_with_its_list_fits_an_a4_at_1_to_2(self):
        for projection in ("First angle", "Third angle"):
            plan = pack.pack(
                WINCH, KINDS, SCALES, projection, WHOLE, TITLE, table=(150, 49), balloons=(3, 6)
            )
            self.assertEqual(plan["scale"], 0.5, projection)
            self.check(plan, WINCH, (150, 49))
            base, top, right = plan["places"][:3]
            self.assertAlmostEqual(base[0], top[0])  # lined up
            self.assertAlmostEqual(base[1], right[1])
            above = top[1] > base[1]
            self.assertEqual(above, projection == "Third angle")

    def test_what_a_view_s_dimensions_need_is_kept_free(self):
        sizes = [(100, 40), (100, 30)]
        margins = {0: (0.0, 0.0, 45.0, 30.0)}
        plan = pack.pack(sizes, ["", "Top"], [1.0], "First angle", WHOLE, TITLE, margins=margins)
        box = rect(plan["places"][0], sizes[0], 1.0)
        self.assertLessEqual(box[2] + 45.0, WHOLE[2] + 1e-6)
        self.assertLessEqual(box[3] + 30.0, WHOLE[3] + 1e-6)

    def test_nothing_fits_is_told_soon(self):
        start = time.process_time()
        self.assertIsNone(pack.pack(WINCH, KINDS, [2.0, 1.0], "First angle", WHOLE, TITLE))
        for scale in (1.0, 0.75, 0.7, 0.65, 0.6):
            pack.pack(WINCH, KINDS, [scale], "First angle", WHOLE, TITLE, (150, 49), None, (3, 6))
        self.assertLess(time.process_time() - start, 20.0)

    def test_the_balloons_have_their_sides(self):
        self.assertEqual(pack.rings((50, 50), 0), [pack.NONE])
        for count in (1, 6, 12):
            self.assertTrue(pack.rings((60, 50), count))
        # (six beside a view 50 high: not on one side of it)
        self.assertNotIn((pack.RING, 0.0, 0.0, 0.0), pack.rings((60, 50), 6))


if __name__ == "__main__":
    unittest.main()
