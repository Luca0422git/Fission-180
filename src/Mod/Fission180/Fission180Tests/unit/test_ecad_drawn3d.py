# SPDX-License-Identifier: LGPL-2.1-or-later
"""The simple bodies of parts without a 3D shape (ecad/parts/drawn3d.py). No FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180.ecad import model  # noqa: E402
from fission180.ecad.parts import drawn3d, packages3d  # noqa: E402

MM = 1_000_000


def graphic(kind, layer, *points):
    return model.Graphic(kind=kind, layer=layer, points=[(round(x * MM), round(y * MM)) for x, y in points])


def part(name, reference="", graphics=(), pads=((-1, 0), (1, 0)), side="front"):
    made = [model.Pad(number=str(n + 1), x=round(x * MM), y=round(y * MM), width=MM // 2, height=MM // 2) for n, (x, y) in enumerate(pads)]
    return model.BoardFootprint(name=name, fields=[model.Field(name="Reference", value=reference)], side=side, pads=made, graphics=list(graphics))


def size(one):
    xs, ys = [p[0] for p in one.points], [p[1] for p in one.points]
    return round(max(xs) - min(xs), 3), round(max(ys) - min(ys), 3), one.height


class Drawn(unittest.TestCase):
    def test_the_outline_of_the_part_is_its_body(self):
        lines = [((-1.5, -1), (1.5, -1)), ((1.5, -1), (1.5, 1)), ((1.5, 1), (-1.5, 1)), ((-1.5, 1), (-1.5, -1))]
        made = drawn3d.solids(part("XAL3020", "L1", [graphic("line", "F.Fab", *one) for one in lines]))
        self.assertEqual([size(one) for one in made], [(3.0, 2.0, 1.0)])
        self.assertEqual(made[0].color, drawn3d.DARK)

    def test_y_is_up_and_the_back_is_turned_over_already(self):
        shape = [graphic("poly", "F.Fab", (-1, -1), (1, -1), (0, 2))]
        self.assertEqual(max(y for _x, y in drawn3d.solids(part("X", "U1", shape))[0].points), 1)
        shape = [graphic("poly", "B.Fab", (-1, -1), (1, -1), (0, 2))]
        self.assertEqual(max(y for _x, y in drawn3d.solids(part("X", "U1", shape, side="back"))[0].points), 2)

    def test_a_round_part_is_round(self):
        made = drawn3d.solids(part("CAPPRB254-500X840", "C1", [graphic("circle", "F.Fab", (0, 0), (2.5, 0))]))
        self.assertEqual([(one.shape, one.radius, one.height) for one in made], [("cylinder", 2.5, 8.4)])

    def test_a_drawing_with_gaps_counts_as_far_as_it_reaches(self):
        made = drawn3d.solids(part("Thing", "J1", [graphic("line", "F.Fab", (-3, -2), (3, -2)), graphic("line", "F.Fab", (-3, 2), (3, 2))]))
        self.assertEqual(size(made[0])[:2], (6.0, 4.0))

    def test_a_closed_print_or_the_name_when_there_is_no_drawing(self):
        made = drawn3d.solids(part("Thing", "U1", [graphic("rect", "F.SilkS", (-2, -1), (2, 1))]))
        self.assertEqual(size(made[0])[:2], (4.0, 2.0))
        made = drawn3d.solids(part("BGA-6_1.4x1.0mm_P0.4mm", "U1", pads=((-0.2, 0.4), (0.2, 0.4), (-0.2, -0.4), (0.2, -0.4))))
        self.assertEqual(size(made[0])[:2], (1.0, 1.4))  # (the pads say which way it lies)

    def test_nothing_known_is_nothing_shown(self):
        self.assertIsNone(drawn3d.solids(part("Thing", "U1")))
        self.assertIsNone(drawn3d.solids(part("Thing", "U1", [graphic("rect", "F.Fab", (-0.1, -0.1), (0.1, 0.1))])))

    def test_heights_and_colours_go_by_the_kind(self):
        for name, reference, wide, long, want in (
            ("USB_A_Molex_67643", "J1", 14, 14, 7.0), ("BGA-256_14.0x14.0mm", "U1", 14, 14, 1.2), ("X_3.2x2.5x1.1mm", "U1", 3.2, 2.5, 1.1),
            ("FSUSB42", "U2", 1.4, 1.8, 0.35), ("R_Array_4x0402", "RN1", 2, 1, 0.5), ("SOP65P640X120-24N", "U1", 4.4, 7.8, 1.2),
        ):  # fmt: skip
            self.assertAlmostEqual(drawn3d.height(name, wide, long, drawn3d.kind(name, reference)[0]), want, msg=name)
        self.assertEqual(drawn3d.kind("USB_A_Molex_67643", "J1")[1], packages3d.TIN)

    def test_a_button_has_a_button_and_a_chip_a_mark(self):
        square = [graphic("rect", "F.Fab", (-3, -3), (3, 3))]
        self.assertEqual([one.name for one in drawn3d.solids(part("SW_PUSH", "SW1", square))], ["body", "button"])
        made = drawn3d.solids(part("QFN-weird", "U1", square, pads=((-2.9, -2.9), (2.9, -2.9), (2.9, 2.9), (-2.9, 2.9))))
        self.assertEqual(len(made), 2)
        self.assertLess(made[1].at[0], -2)
        self.assertGreater(made[1].at[1], 2)


if __name__ == "__main__":
    unittest.main()
