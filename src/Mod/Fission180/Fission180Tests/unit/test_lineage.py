# SPDX-License-Identifier: LGPL-2.1-or-later
"""lineage.py: reading back FreeCAD's shortened element names (no FreeCAD needed).

The table is one FreeCAD 1.1.4 made for the outline of a pulley turned round (2026-12-23): the
number after the colon of a code belongs where the text has a place for it, and nowhere else."""

import unittest

from fission180 import lineage

TABLE = {
    0x3: "g8v1;SKT",
    0x10: "g6v2;SKT",
    0x13: "g;SKT",
    0x15: "#13:;:Hdef,E",
    0x1A: "#8;:Hdef,V",
    0x1E: "#10;:Hdef,V",
    0x23: "#1e:;:G;RVL;:Hdef:7,E",
    0x24: "#15:;:G;RVL;:Hdef:7,F",
    0x25: "Face;:Hdef,F",
}


class Text:
    IsHashed = IsBinary = False

    def __init__(self, data):
        self.Data = data


class Hasher:
    @staticmethod
    def getID(number, index):
        data = TABLE.get(number)
        if data is None:
            return None
        first, semi, rest = data.partition(";")  # (as FreeCAD writes it: always "10" for ten)
        return Text("%s%s%s%s" % (first, index or "", semi, rest))


class Shape:
    def __init__(self, name):
        self.name, self.Hasher = name, Hasher

    def getElementMappedName(self, _name):
        return self.name


class ReadTests(unittest.TestCase):
    def test_a_place_for_the_number(self):
        self.assertEqual(lineage._read(Hasher, 0x23, 10)[1], "#1e:a;:G;RVL;:Hdef:7,E")
        self.assertEqual(lineage._read(Hasher, 0x13, 11)[1], "g11;SKT")
        self.assertEqual(lineage._read(Hasher, 0x25, 12)[1], "Face12;:Hdef,F")

    def test_no_place_for_it(self):
        self.assertEqual(lineage._read(Hasher, 0x1E, 10)[1], "#10;:Hdef,V")
        self.assertEqual(lineage._read(Hasher, 0x3, 4)[1], "g8v1;SKT")

    def test_not_there(self):
        self.assertEqual(lineage._read(Hasher, 0x99, 1), (None, ""))

    def test_the_eleventh_curve(self):
        steps, began = lineage.history(Shape("#24:b;:M;CUT;:H7:7,F"), "Face1")
        self.assertEqual(began, "g11;SKT")
        self.assertEqual([kind for _tag, _did, kind in steps], ["F", "F", "E"])

    def test_from_a_corner(self):
        steps, began = lineage.history(Shape("#23:a;:G;FLT;:H8:7,F"), "Face1")
        self.assertEqual(began, "g6v2;SKT")
        self.assertEqual(steps[-1], (0xDEF, "", "V"))

    def test_root(self):
        self.assertEqual(lineage.root("Sketch1.g4/GXTR/GTHK"), "Sketch1.g4")
        self.assertEqual(lineage.sketch("Sketch1.g4/GXTR/GTHK"), "Sketch1")
        self.assertEqual(lineage.sketch("RevolveFace.Sketch1.g4+GXTR/GRVL"), "RevolveFace.Sketch1")


class MergedTests(unittest.TestCase):
    """Flush faces that FreeCAD made one: called after one of them, all of them are its origin."""

    ONE, OTHER = "Sketch1.g1/FAC", "Sketch3.g1/FAC"
    WALL, FAR = "Sketch1.g2/GXTR", "Sketch3.g2/GXTR"

    def test_the_names_in_a_code(self):
        self.assertEqual(lineage._several("(#45:1;:M#43;FUS|#5;:L(a|b);RVL)"),
                         ["#45:1;:M#43;FUS", "#5;:L(a|b);RVL"])  # fmt: skip
        self.assertEqual(lineage._several("#45:1;FAC"), ["#45:1;FAC"])

    def test_a_merged_face_is_the_same_face(self):
        self.assertTrue(lineage._SAME.match(";:M#b1;RFI") and lineage._SAME.match(";:M2#a7;FUS"))
        self.assertFalse(lineage._SAME.match(";:G;XTR"))

    def test_an_edge_beside_it(self):
        both = "%s|%s" % (self.ONE, self.OTHER)
        self.assertEqual(lineage.ways([both, self.WALL]),
                         [(self.ONE, self.WALL), tuple(sorted((self.OTHER, self.WALL)))])  # fmt: skip
        self.assertTrue(lineage.alike([both, self.WALL], [self.WALL, self.ONE]))
        self.assertFalse(lineage.alike([both, self.WALL], [self.ONE, self.FAR]))
        self.assertTrue(lineage.alike([self.ONE], ["Sketch1.g7/FAC"], lineage.sketch))
        self.assertFalse(lineage.alike([both, self.WALL], [self.ONE]))

    def test_a_step_after_it(self):
        both = "%s|%s" % (self.ONE, self.OTHER)
        self.assertEqual(lineage._after(both, [(7, ";:G;THK", "F")]),
                         "%s/GTHK|%s/GTHK" % (self.ONE, self.OTHER))  # fmt: skip


class CurveTests(unittest.TestCase):
    """The sketch curves an origin began with."""

    def test_was_it_there(self):
        self.assertTrue(lineage.was_there("Sketch1.g4/GXTR", {"Sketch1": 4}))
        self.assertFalse(lineage.was_there("Sketch1.g5/GXTR", {"Sketch1": 4}))
        self.assertTrue(lineage.was_there("Sketch1.g2&4/GFLT", {"Sketch1": 4}))
        self.assertFalse(lineage.was_there("Sketch1.g2&5/GFLT", {"Sketch1": 4}))

    def test_not_known(self):
        self.assertFalse(lineage.was_there("Sketch2.g1/GXTR", {"Sketch1": 4}))
        self.assertFalse(lineage.was_there("ImportedShape.f12", {"ImportedShape": 0}))

    def test_a_face_called_after_its_edge(self):
        steps = [(9, ";:L#4b;RFI", "F"), (9, ";:U;XTR", "E"), (9, "", "E")]
        self.assertEqual(lineage._after("s.g3", steps), "")


class ExtrudeTests(unittest.TestCase):
    """The start and the end of an extrude."""

    def test_one_area_of_a_sketch_is_a_start_as_the_whole_is(self):
        for area in (";", ";FAC"):
            start = [(9, area, "F"), (9, "", "E")]
            self.assertEqual(lineage._after("s.g1", start), "s.g1/FAC")
            self.assertEqual(lineage._after("s.g1", [(9, ";:G0;XTR", "F")] + start), "s.g1/FAC/G0XTR")

    def test_to_two_sides_it_begins_at_the_far_end(self):
        start, end = "s.g1/FAC", "s.g1/FAC/G0XTR"
        self.assertEqual(lineage._turned_round(start), end)
        self.assertEqual(lineage._turned_round(end), start)
        self.assertEqual(lineage._turned_round(end + "/GTHK"), start + "/GTHK")
        self.assertEqual(lineage._turned_round("s.g1/GXTR"), "s.g1/GXTR")


if __name__ == "__main__":
    unittest.main()
