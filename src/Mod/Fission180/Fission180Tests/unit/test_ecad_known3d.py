# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's own 3D shapes for the footprints of other programs (ecad/parts/known3d.py). No FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180.ecad import model  # noqa: E402
from fission180.ecad.parts import known3d, packages, packages3d  # noqa: E402

MM = 1_000_000


def pads(name, places, **more):
    """A footprint with pads at mm places, y down: {number: (x, y)} or [(number, x, y)]."""
    rows = [(n, x, y) for n, (x, y) in places.items()] if isinstance(places, dict) else places
    return model.Footprint(name=name, pads=[model.Pad(number=n, x=round(x * MM), y=round(y * MM), width=MM // 2, height=MM // 2) for n, x, y in rows], **more)


class Names(unittest.TestCase):
    def sizes(self, name, *keys, reference=""):
        kind, values = known3d.recipe(name, reference)
        return (kind, *(values.get(key) for key in keys))

    def test_chips(self):
        for name, wanted in {
            "R_0402_1005Metric": ("resistor", 1.0, 0.5), "Capacitor_SMD:C_1206_3216Metric": ("capacitor", 3.2, 1.6), "LED_0603_1608Metric": ("led", 1.6, 0.8),
            "R_1206_3216Metric_Pad1.30x1.75mm_HandSolder": ("resistor", 3.2, 1.6), "L_0805_2012Metric": ("inductor", 2.0, 1.25), "RESC3216X65N": ("resistor", 3.2, 1.6),
            "CAPC1005X55N": ("capacitor", 1.0, 0.5), "0201_C": ("capacitor", 0.6, 0.3), "C_0402_HandSolder": ("capacitor", 1.0, 0.5),
        }.items():  # fmt: skip
            self.assertEqual(self.sizes(name, "type", "length", "width"), ("chip", *wanted), name)
        self.assertEqual(self.sizes("CAPC1005X55N", "height"), ("chip", 0.55))

    def test_a_size_alone_asks_the_part(self):
        self.assertEqual(self.sizes("GSG-0402", "type", reference="C12"), ("chip", "capacitor"))
        self.assertEqual(self.sizes("GSG-0402", "type", reference="R3"), ("chip", "resistor"))
        self.assertIsNone(known3d.recipe("GSG-0402", "U3"))

    def test_leads(self):
        self.assertEqual(self.sizes("SOIC-8_3.9x4.9mm_P1.27mm", "pins", "width", "length", "pitch", "span"), ("soic", 8, 3.9, 4.9, 1.27, 6.0))
        self.assertEqual(self.sizes("TSSOP-14_4.4x5mm_P0.65mm", "pins", "width", "length", "span"), ("soic", 14, 4.4, 5.0, 6.4))
        self.assertEqual(self.sizes("SOP65P640X120-24N", "pins", "pitch", "width", "span", "height"), ("soic", 24, 0.65, 4.4, 6.4, 1.2))
        self.assertEqual(self.sizes("SOT-23", "pins", "length"), ("sot23", 3, 2.9))
        self.assertEqual(self.sizes("SOT-23-5", "pins"), ("sot23", 5))
        self.assertEqual(self.sizes("SOT95P240X110-3N", "pins", "height"), ("sot23", 3, 1.1))
        self.assertEqual(self.sizes("SOT-363_SC-70-6", "pins", "pitch"), ("sot23", 6, 0.65))
        self.assertEqual(self.sizes("TQFP-100_14x14mm_P0.5mm", "pins", "width", "span"), ("qfp", 100, 14.0, 16.0))

    def test_without_leads(self):
        got = self.sizes("VQFN-24-1EP_4x4mm_P0.5mm_EP2.45x2.45mm", "pins", "width", "thermal_width")
        self.assertEqual(got, ("qfn", 24, 4.0, 2.45))
        self.assertEqual(self.sizes("QFN50P700X700X90-45N-S530", "pins", "pitch", "height", "thermal_width"), ("qfn", 44, 0.5, 0.9, 5.3))
        self.assertEqual(self.sizes("WSON-8-1EP_6x5mm_P1.27mm_EP3.4x4mm", "pins", "width", "length"), ("dfn", 8, 6.0, 5.0))
        self.assertEqual(self.sizes("BGA-256_14.0x14.0mm_Layout16x16_P0.8mm_Ball0.45mm_Pad0.32mm_NSMD", "columns", "rows", "ball"), ("bga", 16, 16, 0.45))

    def test_through_the_board(self):
        self.assertEqual(self.sizes("PinHeader_2x05_P2.54mm_Vertical", "rows", "pins"), ("header", 2, 10))
        self.assertIsNone(known3d.recipe("PinHeader_2x05_P1.27mm_Vertical_SMD"))
        self.assertIsNone(known3d.recipe("PinHeader_1x05_P2.54mm_Horizontal"))
        self.assertEqual(self.sizes("DIP-8_W7.62mm_LongPads", "pins", "row"), ("dip", 8, 7.62))
        self.assertEqual(self.sizes("R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "type", "length", "pitch"), ("axial", "resistor", 6.3, 10.16))

    def test_every_one_can_be_made(self):
        for name in ("R_01005_0402Metric", "D_SOD-882", "SODFL1608X65N", "D_SMA", "SOT-223-3_TabPin2", "SOT-563", "MSOP-10_3x3mm_P0.5mm", "CP_Elec_5x3.9",
                     "CP_Radial_D8.0mm_P5.00mm", "C_Disc_D5.0mm_W2.5mm_P5.00mm", "Crystal_SMD_3225-4Pin_3.2x2.5mm", "CP_EIA-3528-21_Kemet-B", "LED_D5.0mm",
                     "JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical", "R_MiniMELF_MMA-0204", "D_DO-35_SOD27_P7.62mm_Horizontal", "TO-252-3_TabPin2"):  # fmt: skip
            kind, values = known3d.recipe(name)
            fp = packages.FAMILIES[kind].make(values)
            self.assertTrue(packages3d.solids(fp.models[0].path), name)

    def test_nothing_is_guessed(self):
        for name in ("Kailh_socket_MX", "Potentiometer_Alps_RK09K_Single_Vertical", "XTAL-2520", ""):
            self.assertIsNone(known3d.recipe(name), name)
        for name in ("TestPoint:TestPoint_Pad_D1.0mm", "MountingHole_3.2mm_M3", "SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", "Fiducial_1mm_Mask2mm"):
            self.assertTrue(known3d.bare(name), name)
        self.assertFalse(known3d.bare("SOIC-8_3.9x4.9mm_P1.27mm"))


class Places(unittest.TestCase):
    def test_the_origin_does_not_matter(self):
        got = known3d.model(pads("PinHeader_1x02_P2.54mm_Vertical", {"1": (0, 0), "2": (0, 2.54)}))
        self.assertEqual((got.offset, got.rotate), ([0.0, -1.27, 0.0], [0.0, 0.0, 0.0]))  # (its middle, y up)

    def test_turned(self):
        ours = packages.FAMILIES["chip"].make({})
        x = abs(ours.pads[0].x) / MM
        got = known3d.model(pads("R_0805_2012Metric", {"1": (3, x), "2": (3, -x)}))  # pad 1 below, as the board is seen
        self.assertEqual(got.offset, [3.0, 0.0, 0.0])
        self.assertEqual(got.rotate, [0.0, 0.0, 270.0])  # (a quarter to the left: pad 1 from the left to below)

    def test_the_back_is_stored_turned_over(self):
        front = pads("SOIC-8_3.9x4.9mm_P1.27mm", {str(n + 1): (-2.475 if n < 4 else 2.475, (n if n < 4 else 7 - n) * 1.27 - 1.905) for n in range(8)})
        back = model.BoardFootprint(name=front.name, pads=[pad.copy() for pad in front.pads], side="back")
        for pad in back.pads:
            pad.y = -pad.y
        self.assertEqual(known3d.model(front).rotate, known3d.model(back).rotate)
        self.assertEqual(known3d.model(front).offset, known3d.model(back).offset)

    def test_pads_called_by_letters(self):
        x = abs(packages.FAMILIES["chip"].make({}).pads[0].x) / MM
        self.assertIsNotNone(known3d.model(pads("D_0805_2012Metric", {"K": (-x, 0), "A": (x, 0)})))

    def test_what_does_not_fit_is_not_shown(self):
        self.assertIsNone(known3d.model(pads("SOIC-8_3.9x4.9mm_P1.27mm", {"1": (0, 0), "2": (9, 0), "3": (0, 9), "4": (9, 9)})))
        self.assertIsNone(known3d.model(pads("R_0402_1005Metric", {"1": (-3, 0), "2": (3, 0)})))

    def test_a_ball_grid_is_counted_from_its_pads(self):
        rows = [("%s%d" % (letter, n + 1), n * 0.4 - 0.4, m * 0.4 - 0.2) for m, letter in enumerate("AB") for n in range(3)]
        got = known3d.model(pads("WLCSP-6_1.4x1.0mm_P0.4mm", rows))
        self.assertIn("columns=3", got.path)
        self.assertIn("rows=2", got.path)


if __name__ == "__main__":
    unittest.main()
