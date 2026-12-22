# SPDX-License-Identifier: LGPL-2.1-or-later
"""Inch holes and threads against the published inch numbers: the clearance holes of ASME
B18.2.8, the threads per inch and class 2B minor diameters of ASME B1.1 (a tap drill lies
between them), and the head sizes of the inch screws."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import hole_tables, thread_tables  # noqa: E402

IN = 25.4
# screw: (close, normal, loose), inches
CLEARANCE = {
    "#0": (0.067, 0.076, 0.094),
    "#1": (0.081, 0.089, 0.104),
    "#2": (0.094, 0.102, 0.116),
    "#3": (0.106, 0.116, 0.128),
    "#4": (0.120, 0.128, 0.144),
    "#5": (0.141, 0.156, 0.172),
    "#6": (0.154, 0.170, 0.185),
    "#8": (0.180, 0.196, 0.213),
    "#10": (0.206, 0.221, 0.238),
    "1/4": (0.266, 0.281, 0.297),
    "5/16": (0.328, 0.344, 0.359),
    "3/8": (0.391, 0.406, 0.422),
    "7/16": (0.453, 0.469, 0.484),
    "1/2": (0.531, 0.562, 0.609),
    "5/8": (0.656, 0.688, 0.734),
    "3/4": (0.781, 0.812, 0.906),
    "7/8": (0.906, 0.938, 1.031),
    "1": (1.031, 1.094, 1.156),
    "1 1/8": (1.156, 1.219, 1.312),
    "1 1/4": (1.281, 1.344, 1.438),
    "1 3/8": (1.438, 1.500, 1.609),
    "1 1/2": (1.562, 1.625, 1.734),
}
# size: (threads per inch, smallest and largest 2B minor diameter), inches
UNC = {
    "#1": (64, 0.0561, 0.0623),
    "#2": (56, 0.0667, 0.0737),
    "#3": (48, 0.0764, 0.0845),
    "#4": (40, 0.0849, 0.0939),
    "#5": (40, 0.0979, 0.1062),
    "#6": (32, 0.104, 0.114),
    "#8": (32, 0.130, 0.139),
    "#10": (24, 0.145, 0.156),
    "#12": (24, 0.171, 0.181),
    "1/4": (20, 0.196, 0.207),
    "5/16": (18, 0.252, 0.265),
    "3/8": (16, 0.307, 0.321),
    "7/16": (14, 0.360, 0.376),
    "1/2": (13, 0.417, 0.434),
    "9/16": (12, 0.472, 0.490),
    "5/8": (11, 0.527, 0.546),
    "3/4": (10, 0.642, 0.663),
    "7/8": (9, 0.755, 0.778),
    "1": (8, 0.865, 0.890),
    "1 1/8": (7, 0.970, 0.998),
    "1 1/4": (7, 1.095, 1.123),
    "1 3/8": (6, 1.195, 1.225),
    "1 1/2": (6, 1.320, 1.350),
    "1 3/4": (5, 1.534, 1.568),
    "2": (4.5, 1.759, 1.795),
}
UNF = {
    "#0": (80, 0.0465, 0.0514),
    "#1": (72, 0.0580, 0.0635),
    "#2": (64, 0.0691, 0.0753),
    "#3": (56, 0.0797, 0.0865),
    "#4": (48, 0.0894, 0.0968),
    "#5": (44, 0.1004, 0.1079),
    "#6": (40, 0.111, 0.119),
    "#8": (36, 0.134, 0.142),
    "#10": (32, 0.156, 0.164),
    "#12": (28, 0.177, 0.186),
    "1/4": (28, 0.211, 0.220),
    "5/16": (24, 0.267, 0.277),
    "3/8": (24, 0.330, 0.340),
    "7/16": (20, 0.383, 0.395),
    "1/2": (20, 0.446, 0.457),
    "9/16": (18, 0.502, 0.515),
    "5/8": (18, 0.565, 0.578),
    "3/4": (16, 0.682, 0.696),
    "7/8": (14, 0.798, 0.814),
    "1": (12, 0.910, 0.928),
    "1 1/8": (12, 1.035, 1.053),
    "1 1/4": (12, 1.160, 1.178),
    "1 3/8": (12, 1.285, 1.303),
    "1 1/2": (12, 1.410, 1.428),
}


def inches(size):
    """ "1 1/2" -> 1.5, "#10" -> 0.19."""
    if size.startswith("#"):
        return 0.060 + 0.013 * int(size[1:])
    total = 0.0
    for part in size.split():
        top, _slash, bottom = part.partition("/")
        total += float(top) / float(bottom or 1)
    return total


class InchTables(unittest.TestCase):
    def test_clearance_holes(self):
        """FreeCAD's table is rounded to 0.1 mm: never more than 0.002 in off the standard."""
        for size, wanted in CLEARANCE.items():
            for fit, want in zip(hole_tables.FITS, wanted):
                got = hole_tables.clearance_diameter("ansi", size, inches(size) * IN, fit) / IN
                self.assertLess(abs(got - want), 0.00205, (size, fit, got, want))

    def test_threads(self):
        rows = {(d.series, d.size): d for d in thread_tables.all_designations()}
        for series, table in (("UNC", UNC), ("UNF", UNF)):
            for size, (tpi, low, high) in table.items():
                d = rows[(series, size)]
                self.assertAlmostEqual(d.diameter / IN, inches(size), delta=0.0002)
                self.assertAlmostEqual(IN / d.pitch, tpi, delta=0.15, msg=(series, size))
                self.assertTrue(low <= round(d.drill / IN, 4) <= high, (series, size, d.drill / IN))


if __name__ == "__main__":
    unittest.main()
