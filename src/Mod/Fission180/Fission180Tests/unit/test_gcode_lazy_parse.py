# SPDX-License-Identifier: LGPL-2.1-or-later
"""A toolpath's moves are read from the G-code as it is parsed (manufacture_core.iter_gcode),
not from a list of every parsed line first: the same commands, in the same order, and the
same moves (arcs, drilling cycles, repeated coordinates, comments) as parse_gcode gives
(efficiency sweep E5-05). Runs without FreeCAD."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import manufacture_core as core  # noqa: E402

PROGRAM = """(a comment)
%
N10 G0 X0 Y0 Z5
G1 Z-1 F100
X5 ; a line of coordinates alone
G2 X10 Y5 I0 J5 F80
G3 X5 Y10 R5
G98 G81 X2 Y2 Z-3 R2 F50
X4
G99 G83 X6 Y6 Z-8 R1 Q2
G80
G0 Z5
G1 X0 Y0 Z-2 F120
M3 S1000
G4 P0.5
G1 X1 Y1 Z-2
"""


class LazyParse(unittest.TestCase):
    def test_same_commands_in_the_same_order(self):
        lazy = core.iter_gcode(PROGRAM)
        self.assertIsInstance(lazy, types.GeneratorType)
        self.assertEqual(list(lazy), core.parse_gcode(PROGRAM))

    def test_same_moves(self):
        for scale in (1.0, 60.0):
            self.assertEqual(
                core.moves(core.iter_gcode(PROGRAM), feed_scale=scale),
                core.moves(core.parse_gcode(PROGRAM), feed_scale=scale),
            )

    def test_empty_and_comments_only(self):
        for text in ("", "(nothing)\n%\n", None):
            self.assertEqual(list(core.iter_gcode(text)), core.parse_gcode(text))


if __name__ == "__main__":
    unittest.main()
