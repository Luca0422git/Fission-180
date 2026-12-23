# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Gerber and drill file reader (ecad/gerber_read.py), against sizes and areas worked out by hand.

cd src/Mod/Fission180 && python3 -m pytest -p no:cacheprovider Fission180Tests/unit/test_ecad_gerber_read.py
"""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.ecad import gerber_read, poly  # noqa: E402

MM = gerber_read.MM
HEAD = "%FSLAX46Y46*%\n%MOMM*%\n%LPD*%\nG01*\nG75*\n"


def read(body, head=HEAD, end="M02*\n"):
    return gerber_read.read(head + body + end)


def mm2(layer):
    """The area of all of it, drawn one after the other, in mm2."""
    shape = []
    for item in layer.items:
        both = poly.union if item.dark else poly.difference
        shape = both(shape, item.polygons())
    return poly.area(shape) / MM**2


class Apertures(unittest.TestCase):
    def area(self, definition, near):
        layer = read("%%AD%s*%%\nD10*\nX0Y0D03*\n" % definition)
        self.assertEqual(layer.problems, [])
        self.assertAlmostEqual(mm2(layer) / near, 1, delta=0.002)
        return layer

    def test_circle(self):
        layer = self.area("D10C,2.0", math.pi)
        self.assertEqual(layer.apertures[10].diameter, 2 * MM)

    def test_circle_with_a_hole(self):
        layer = self.area("D10C,2.0X1.0", math.pi * 0.75)
        self.assertIsNone(layer.apertures[10].diameter)

    def test_rectangle_is_exact(self):
        layer = self.area("D10R,2.0X1.0", 2)
        self.assertEqual(poly.bounds(layer.items[0].polygons()), (-MM, -MM // 2, MM, MM // 2))

    def test_obround_both_ways(self):
        for size in ("3.0X1.0", "1.0X3.0"):
            self.area("D10O," + size, 2 + math.pi / 4)

    def test_polygon(self):
        self.area("D10P,2.0X6", 1.5 * math.sqrt(3))
        layer = read("%ADD10P,2.0X4X45*%\nD10*\nX0Y0D03*\n")
        self.assertAlmostEqual(poly.bounds(layer.items[0].polygons())[2] / MM, math.sqrt(0.5), places=5)

    def test_nothing_has_no_area(self):
        self.assertEqual(read("%ADD10C,0*%\nD10*\nX0Y0D02*\nX1000000D01*\n").items[0].polygons(), [])

    def test_inches(self):
        layer = gerber_read.read("%FSLAX24Y24*%%MOIN*%%ADD10R,0.1X0.1*%D10*X10000Y-5000D03*M02*")
        self.assertEqual((layer.items[0].x, layer.items[0].y), (25_400_000, -12_700_000))
        self.assertAlmostEqual(mm2(layer), 2.54**2)


class Macros(unittest.TestCase):
    def area(self, lines, values=""):
        layer = read("%%AMX*%s*%%\n%%ADD10X%s*%%\nD10*\nX0Y0D03*\n" % ("*".join(lines), values))
        self.assertEqual(layer.problems, [])
        return mm2(layer)

    def test_expressions(self):
        self.assertEqual(gerber_read.evaluate("$1+2x$2", {1: 1.0, 2: 3.0}), 7)
        self.assertEqual(gerber_read.evaluate("-($1-4)/2", {1: 1.0}), 1.5)
        self.assertEqual(gerber_read.evaluate("1-2-3", {}), -4)
        self.assertEqual(gerber_read.evaluate("8/2/2", {}), 2)
        self.assertEqual(gerber_read.evaluate("$9+.5", {}), 0.5)  # what is not given counts as nothing
        for wrong in ("1+", "a", "(1", "1 2"):
            with self.assertRaises(ValueError):
                gerber_read.evaluate(wrong, {})

    def test_variables(self):
        self.assertAlmostEqual(self.area(["0 a remark", "$3=$1x2", "21,1,$3,$2,0,0,0"], ",1.5X2"), 6)

    def test_lines_and_boxes(self):
        self.assertAlmostEqual(self.area(["20,1,0.5,0,0,4,0,0"]), 2)
        self.assertAlmostEqual(self.area(["2,1,0.5,0,0,3,4,30"]), 2.5, places=5)
        self.assertAlmostEqual(self.area(["21,1,2,1,5,5,45"]), 2, places=5)
        self.assertAlmostEqual(self.area(["22,1,2,1,5,5,10"]), 2, places=5)

    def test_outline_that_runs_either_way(self):
        self.assertAlmostEqual(self.area(["4,1,3,0,0,2,0,0,2,0,0,0"]), 2)
        self.assertAlmostEqual(self.area(["4,1,3,0,0,0,2,2,0,0,0,0"]), 2)

    def test_turning_goes_round_the_origin(self):
        layer = read("%AMX*1,1,1,2,0,90*%\n%ADD10X*%\nD10*\nX0Y0D03*\n")
        x1, y1, x2, y2 = poly.bounds(layer.items[0].polygons())
        self.assertEqual(((x1 + x2) // 2, (y1 + y2) // 2), (0, 2 * MM))

    def test_off_takes_away_from_what_came_before_only(self):
        square, hole = "21,1,4,4,0,0,0", "21,0,2,2,0,0,0"
        self.assertAlmostEqual(self.area([square, hole]), 12)
        self.assertAlmostEqual(self.area([hole, square]), 16)
        self.assertAlmostEqual(self.area([square, hole, "21,1,1,1,0,0,0"]), 13)

    def test_a_hole_in_a_macro_leaves_the_board_under_it(self):
        layer = read("%AMX*21,1,4,4,0,0,0*21,0,2,2,0,0,0*%\n%ADD10X*%\n%ADD11R,1X1*%\n"
                     "D11*\nX0Y0D03*\nD10*\nX0Y0D03*\n")  # fmt: skip
        self.assertAlmostEqual(mm2(layer), 13)

    def test_thermal(self):
        # A ring from 2 to 4 wide less a cross 0.5 wide: by summing thin strips.
        steps, cross = 20000, 0.0
        for n in range(steps):
            x = 2 * (n + 0.5) / steps
            outer, inner = math.sqrt(4 - x * x), math.sqrt(max(0, 1 - x * x))
            cross += max(0, outer - max(inner, 0.25)) * (2 / steps) if x > 0.25 else 0
        self.assertAlmostEqual(self.area(["7,0,0,4,2,0.5,0"]), 4 * cross, delta=0.01)
        self.assertAlmostEqual(self.area(["7,1,1,4,2,0.5,45"]), 4 * cross, delta=0.01)

    def test_target(self):
        rings = math.pi / 4 * (6**2 - 5**2 + 4**2 - 3**2)
        self.assertAlmostEqual(self.area(["6,0,0,6,0.5,0.5,2,0,0,0"]), rings, delta=0.03)

    def test_rounded_rectangle_as_kicad_writes_it(self):
        lines = ["4,1,4,$2,$3,$4,$5,$6,$7,$8,$9,$2,$3,0"]
        lines += ["1,1,$1+$1,$%d,$%d" % (n, n + 1) for n in (2, 4, 6, 8)]
        lines += ["20,1,$1+$1,$2,$3,$4,$5,0", "20,1,$1+$1,$4,$5,$6,$7,0",
                  "20,1,$1+$1,$6,$7,$8,$9,0", "20,1,$1+$1,$8,$9,$2,$3,0"]  # fmt: skip
        found = self.area(lines, ",0.25X-1X-0.5X1X-0.5X1X0.5X-1X0.5X0")
        self.assertAlmostEqual(found, 2.5 * 1.5 - (4 - math.pi) * 0.25**2, delta=0.002)


class Drawing(unittest.TestCase):
    def test_a_line(self):
        layer = read("%ADD10C,0.5*%\nD10*\nX0Y0D02*\nX3000000Y4000000D01*\n")
        stroke = layer.items[0]
        self.assertEqual((stroke.start, stroke.end, stroke.width), ((0, 0), (3 * MM, 4 * MM), MM // 2))
        self.assertAlmostEqual(mm2(layer), 2.5 + math.pi / 16, delta=0.002)

    def test_a_line_of_no_length_is_a_dot(self):
        layer = read("%ADD10C,2*%\nD10*\nX1000000Y0D02*\nX1000000Y0D01*\n")
        self.assertAlmostEqual(mm2(layer), math.pi, delta=0.005)

    def test_a_line_with_a_square(self):
        layer = read("%ADD10R,1X1*%\nD10*\nX0Y0D02*\nX3000000Y3000000D01*\n")
        self.assertIsNone(layer.items[0].width)
        self.assertAlmostEqual(mm2(layer), 1 + 6)

    def test_a_coordinate_left_out_stays(self):
        layer = read("%ADD10C,1*%\nD10*\nX1000000Y2000000D02*\nX5000000D01*\nY0D01*\n")
        self.assertEqual([i.end for i in layer.items], [(5 * MM, 2 * MM), (5 * MM, 0)])

    def test_an_operation_left_out_is_the_last_one(self):
        layer = read("%ADD10C,1*%\nD10*\nX0Y0D02*\nX1000000D01*\nX2000000*\n")
        self.assertEqual(len(layer.items), 2)

    def test_arcs(self):
        quarter = "%ADD10C,0.2*%\nD10*\nX5000000Y0D02*\nG03X0Y5000000I-5000000J0D01*\n"
        layer = read(quarter)
        self.assertAlmostEqual(mm2(layer), math.pi / 2 * 5 * 0.2 + math.pi * 0.01, delta=0.003)
        self.assertEqual(poly.bounds(layer.items[0].polygons())[:2], (-MM // 10, -MM // 10))
        # the other way round it is three quarters
        layer = read(quarter.replace("G03", "G02"))
        self.assertAlmostEqual(mm2(layer), 1.5 * math.pi * 5 * 0.2 + math.pi * 0.01, delta=0.003)

    def test_all_the_way_round(self):
        layer = read("%ADD10C,0.2*%\nD10*\nX5000000Y0D02*\nG02X5000000Y0I-5000000J0D01*\n")
        self.assertAlmostEqual(mm2(layer), 2 * math.pi * 5 * 0.2, delta=0.003)

    def test_an_arc_narrower_than_its_line(self):
        layer = read("%ADD10C,2*%\nD10*\nX500000Y0D02*\nG03X-500000Y0I-500000J0D01*\n")
        found = mm2(layer)
        self.assertGreater(found, math.pi + 0.9)
        self.assertLess(found, math.pi * 1.5**2)

    def test_the_old_quarter_arcs(self):
        layer = read("G74*\n%ADD10C,0.2*%\nD10*\nX5000000Y0D02*\nG03X0Y5000000I5000000J0D01*\n")
        self.assertEqual(layer.items[0].center, (0, 0))

    def test_clear_takes_away_and_dark_puts_back(self):
        layer = read("%ADD10R,4X4*%\n%ADD11R,2X2*%\n%ADD12R,1X1*%\n"
                     "D10*\nX0Y0D03*\n%LPC*%\nD11*\nX0Y0D03*\n%LPD*%\nD12*\nX0Y0D03*\n")  # fmt: skip
        self.assertEqual([i.dark for i in layer.items], [True, False, True])
        self.assertAlmostEqual(mm2(layer), 13)

    def test_mirror_turn_scale(self):
        start = "%AMX*21,1,2,1,1,0,0*%\n%ADD10X*%\nD10*\n"
        for command, box in (("LMX", (-2, -0.5, 0, 0.5)), ("LR90", (-0.5, 0, 0.5, 2)), ("LS2", (0, -1, 4, 1))):
            layer = read(start + "%" + command + "*%\nX0Y0D03*\n")
            self.assertEqual(poly.bounds(layer.items[0].polygons()), tuple(round(v * MM) for v in box), command)

    def test_first_mirrored_then_turned(self):
        layer = read("%AMX*21,1,2,1,1,0,0*%\n%ADD10X*%\nD10*\n%LMX*%\n%LR90*%\nX0Y0D03*\n")
        self.assertEqual(poly.bounds(layer.items[0].polygons()), (-MM // 2, -2 * MM, MM // 2, 0))


class Regions(unittest.TestCase):
    def test_a_region_with_an_arc(self):
        layer = read("G36*\nX0Y0D02*\nX2000000D01*\nG03X0Y0I-1000000J0D01*\nG37*\n")
        self.assertAlmostEqual(mm2(layer), math.pi / 2, delta=0.002)

    def test_a_hole_by_a_cut_of_no_width(self):
        way = [(0, 0), (4, 0), (4, 4), (0, 4), (0, 1), (1, 1), (1, 3), (3, 3), (3, 1), (0, 1), (0, 0)]
        body = "G36*\n" + "".join("X%dY%dD%02d*\n" % (x * MM, y * MM, 1 if n else 2) for n, (x, y) in enumerate(way))
        self.assertAlmostEqual(mm2(read(body + "G37*\n")), 12)

    def test_two_outlines_are_one_region(self):
        square = "X%dY0D02*\nX%dY0D01*\nX%dY1000000D01*\nX%dY1000000D01*\nX%dY0D01*\n"
        places = [(a, a + 1, a + 1, a, a) for a in (0, 5)]
        body = "G36*\n" + "".join(square % tuple(v * MM for v in p) for p in places) + "G37*\n"
        layer = read(body)
        self.assertEqual((len(layer.items), len(layer.items[0].contours)), (1, 2))
        self.assertAlmostEqual(mm2(layer), 2)


class Copies(unittest.TestCase):
    def test_step_and_repeat(self):
        layer = read("%ADD10R,1X1*%\nD10*\n%SRX3Y2I5.0J4.0*%\nX0Y0D03*\n%SR*%\nX50000000Y0D03*\n")
        places = sorted((i.x // MM, i.y // MM) for i in layer.items)
        self.assertEqual(places, [(0, 0), (0, 4), (5, 0), (5, 4), (10, 0), (10, 4), (50, 0)])

    def test_a_block(self):
        body = ("%ADD10R,2X2*%\n%ADD11R,1X1*%\n%ABD12*%\nD10*\nX0Y0D03*\n%LPC*%\nD11*\nX0Y0D03*\n%LPD*%\n%AB*%\n"
                "D12*\nX10000000Y0D03*\n%LMX*%\nX20000000Y0D03*\n")  # fmt: skip
        layer = read(body)
        self.assertEqual(layer.problems, [])
        self.assertAlmostEqual(mm2(layer), 6)
        self.assertEqual(layer.bounds(), (9 * MM, -MM, 21 * MM, MM))


class Attributes(unittest.TestCase):
    def test_files_apertures_and_objects(self):
        layer = read("%TF.FileFunction,Copper,L1,Top*%\n%TA.AperFunction,ViaPad*%\n%ADD10C,1*%\n%TD*%\n%ADD11C,1*%\n"
                     "D10*\n%TO.N,GND*%\n%TO.P,R1,1*%\nX0Y0D03*\n%TO.N,A\\u002CB*%\nX1Y0D03*\n%TD.P*%\nX2Y0D03*\n"
                     "%TD*%\nX3Y0D03*\n")  # fmt: skip
        self.assertEqual(layer.function, "Copper,L1,Top")
        self.assertEqual(layer.apertures[10].attributes, {".AperFunction": ["ViaPad"]})
        self.assertEqual(layer.apertures[11].attributes, {})
        self.assertEqual([i.attributes.get(".N") for i in layer.items], [["GND"], ["A,B"], ["A,B"], None])
        self.assertEqual([".P" in i.attributes for i in layer.items], [True, True, False, False])

    def test_as_remarks(self):
        self.assertEqual(read("G04 #@! TF.FileFunction,Profile,NP*\n").function, "Profile,NP")


class Damaged(unittest.TestCase):
    def test_it_goes_on_and_says_so(self):
        layer = read("%ADD10C,x*%\n%ADD11NoMacro,1*%\nD12*\nX0Y0D03*\n%ZZ*%\n%ADD13C,1*%\nD13*\nX0Y0D03*\n", end="")
        self.assertEqual(len(layer.items), 1)
        said = " ".join(layer.problems)
        for word in ("NoMacro", "D12", "ZZ", "no end"):
            self.assertIn(word, said)

    def test_something_else(self):
        for text in ("", "hello", "(kicad_pcb (version 4))"):
            with self.assertRaises(gerber_read.NotGerber):
                gerber_read.read(text)

    def test_cut_off_anywhere(self):
        whole = HEAD + ("%AMX*21,1,$1,1,0,0,0*%\n%ADD10X,2*%\nD10*\nX0Y0D03*\nG36*\nX0Y0D02*\nG03X5Y5I1J1D01*\nG37*\n"
                        "%SRX2Y2I1J1*%\nX0Y0D03*\nM02*\n")  # fmt: skip
        for length in range(20, len(whole)):
            gerber_read.read(whole[:length])


class Drills(unittest.TestCase):
    def test_as_kicad_writes_them(self):
        layer = gerber_read.read(
            "M48\n; #@! TF.FileFunction,Plated,1,2,PTH\nFMAT,2\nMETRIC\n; #@! TA.AperFunction,Plated,PTH,ViaDrill\n"
            "T1C0.300\n; #@! TA.AperFunction,Plated,PTH,ComponentDrill\nT2C1.000\n%\nG90\nG05\n"
            "T1\nX10.5Y-20.25\nX11.0Y-20.25\nT2\nX5.0Y-5.0G85X7.0Y-5.0\nG05\nM30\n"
        )
        self.assertEqual((layer.kind, layer.function, layer.problems), ("excellon", "Plated,1,2,PTH", []))
        one, two, slot = layer.items
        self.assertEqual((one.x, one.y, one.aperture.diameter), (10_500_000, -20_250_000, 300_000))
        self.assertEqual(two.x, 11 * MM)
        self.assertEqual((slot.start, slot.end, slot.width), ((5 * MM, -5 * MM), (7 * MM, -5 * MM), MM))
        self.assertEqual(slot.aperture.attributes[".AperFunction"][-1], "ComponentDrill")

    def test_numbers_without_a_point(self):
        def place(header, line):
            hole = gerber_read.read("M48\n%s\nT1C0.03\n%%\nT1\n%s\nM30\n" % (header, line)).items[0]
            return hole.x, hole.y

        self.assertEqual(place("INCH,TZ", "X10000Y-5000"), (25_400_000, -12_700_000))
        self.assertEqual(place("INCH,LZ", "X01Y-005"), (25_400_000, -12_700_000))
        self.assertEqual(place("METRIC,TZ", "X10000Y-500"), (10 * MM, -MM // 2))
        self.assertEqual(place("METRIC,LZ,000.00", "X01Y-0005"), (10 * MM, -MM // 2))

    def test_milled_slots_and_rows_of_holes(self):
        layer = gerber_read.read(
            "M48\nMETRIC\nT1C1.0\n%\nT1\nG00X1.0Y1.0\nM15\nG01X4.0Y1.0\nG03X4.0Y3.0A1.0\nM16\nG05\nX0.0Y0.0\nR3X2.0\nM30\n"
        )
        line, arc, *holes = layer.items
        self.assertEqual((line.start, line.end), ((MM, MM), (4 * MM, MM)))
        self.assertEqual(arc.center, (4 * MM, 2 * MM))
        self.assertEqual([h.x // MM for h in holes], [0, 2, 4, 6])


if __name__ == "__main__":
    unittest.main()
