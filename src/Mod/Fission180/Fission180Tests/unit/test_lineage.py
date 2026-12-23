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


if __name__ == "__main__":
    unittest.main()
