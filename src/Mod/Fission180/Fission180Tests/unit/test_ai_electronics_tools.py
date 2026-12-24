# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ELECTRONICS AI tools' rules (ai/catalog/electronics_tools.py): each operation has what it needs, and the tables
name the operations the scripts know. What the tools do: headless/elec_ai_check.py."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fission180.ai import catalog  # noqa: E402
from fission180.ai.catalog import electronics_tools as tools  # noqa: E402
from fission180.ai.catalog import registry  # noqa: E402
from fission180.ecad import script_board, script_sch  # noqa: E402


class Rules(unittest.TestCase):
    def wrong(self, tool, *words, **args):
        problems = " | ".join(catalog.validate(tool, args))
        for word in words:
            self.assertIn(word, problems)

    def ops(self, tool, one, *words):
        self.wrong(tool, *words, ops=[{"do": "arrange"}, one])

    def test_the_tables_are_what_the_scripts_do(self):
        for table, script in ((tools.SCHEMATIC, script_sch.Script), (tools.BOARD, script_board.Script)):
            self.assertEqual(set(table), {name[3:] for name in dir(script) if name.startswith("do_")})
        for table, tool in ((tools.SCHEMATIC, "electronics_schematic"), (tools.BOARD, "electronics_board")):
            one = registry.BY_NAME[tool]["input_schema"]["properties"]["ops"]["items"]
            self.assertEqual(set(one["properties"]["do"]["enum"]), set(table))
            used = {key for needed, further in table.values() for group in (*needed, *further) for key in group.split("|")}
            self.assertEqual(used, set(one["properties"]) - {"do"})

    def test_examples_and_circuits_pass(self):
        self.assertEqual(catalog.validate("electronics_schematic", {"ops": tools.CIRCUIT}), [])
        for name, entry in registry.BY_NAME.items():
            if name.startswith("electronics_"):
                for one in entry.get("examples") or ():
                    self.assertEqual(catalog.validate(name, one["arguments"]), [], name)

    def test_what_an_operation_lacks_or_does_not_take(self):
        self.ops("electronics_schematic", {"do": "place"}, "ops[1] (place) needs part")
        self.ops("electronics_schematic", {"do": "connect", "pins": ["R1"]}, '"R1" is no pin')
        self.ops("electronics_schematic", {"do": "connect", "pins": ["R1.1"]}, "two pins")
        self.ops("electronics_schematic", {"do": "number", "refs": ["R1"]}, "does not take refs")
        self.ops("electronics_schematic", {"do": "move", "refs": ["R1", "R2"], "at": [1, 1]}, "for one part")
        self.ops("electronics_board", {"do": "slice", "points": [[1, 2], [3, 4], [5, 6]]}, "two points")
        self.ops("electronics_board", {"do": "miter", "at": [1, 2], "way": "horizontal"}, "does not go with miter")
        self.ops("electronics_board", {"do": "draw", "points": [[1, 2], [3, 4]]}, "needs shape")
        self.ops("electronics_board", {"do": "outline"}, "needs size or points or diameter")
        self.ops("electronics_board", {"do": "route", "from": "R1.1"}, "from a pad to a pad")
        self.ops("electronics_board", {"do": "route", "net": "GND", "points": [[1, 2], [3, 4, 5]]}, '"B.Cu"')
        self.ops("electronics_board", {"do": "keepout", "points": [[1, 2, "F.Cu"], [3, 4], [5, 6]]}, "[x, y]")

    def test_the_other_tools(self):
        self.wrong("electronics_library", "show needs part", action="show")
        self.wrong("electronics_library", "not both", action="make", name="X", package={"family": "SOIC"}, footprint="R_0805", symbol="R")
        self.wrong("electronics_design", "even", layers=3)
        self.wrong("electronics_design", "needs path", action="open")
        self.wrong("electronics_design", "needs design", action="delete")
        self.wrong("my_library", "needs part", action="edit", name="X")
        self.wrong("my_library", "what changes", action="edit", part="X")
        self.wrong("electronics_simulate", "tran <step> <end>", analysis="tran 1u")
        self.wrong("electronics_simulate", "op, tran, dc or ac", analysis="noise")
        self.assertEqual(catalog.validate("electronics_simulate", {"analysis": ".TRAN 1u 1m", "supplies": {"IN": 5, "+5V": None}}), [])


if __name__ == "__main__":
    unittest.main()
