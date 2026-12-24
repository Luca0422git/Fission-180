# SPDX-License-Identifier: LGPL-2.1-or-later
"""simulation_meeting.Meeting is mixed into simulation_nonlinear.Steps: a method of the same name in Steps
would hide the one there, and every study with a contact would fail. (Read as text: needs no FreeCAD.)"""

import ast
import os
import unittest

CODE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "fission180")


def methods(module, name):
    with open(os.path.join(CODE, module + ".py"), encoding="utf-8") as handle:
        for node in ast.parse(handle.read()).body:
            if isinstance(node, ast.ClassDef) and node.name == name:
                return {n.name for n in node.body if isinstance(n, ast.FunctionDef)}
    raise AssertionError("no class %s in %s" % (name, module))


class Names(unittest.TestCase):
    def test_steps_hides_nothing_of_meeting(self):
        shared = methods("simulation_meeting", "Meeting")
        self.assertTrue(shared)
        self.assertEqual(shared & methods("simulation_nonlinear", "Steps"), set())


if __name__ == "__main__":
    unittest.main()
