# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD commands that crash FreeCAD when asked whether they can run (search_core.NEVER_ASK):
FreeCAD 1.1.4's Std_Expressions reads its drop-down's actions in isActive(), and Fission 180
never builds FreeCAD's menus, so the question was a segmentation fault. Found by asking every
command in every workspace, inside an open sketch and inside each command dialog.

commands.make_way_for (what the ribbon, the keys and the command search run first) refuses
them in words without asking them anything; the search never lists them. Runs without FreeCAD:
stand-ins for FreeCAD, FreeCADGui and Qt."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import search_core  # noqa: E402


class _Command:
    asked = []

    def __init__(self, name):
        self.name = name

    def isActive(self):
        _Command.asked.append(self.name)
        if self.name in search_core.NEVER_ASK:
            raise AssertionError("asked %s: FreeCAD would crash" % self.name)
        return True

    def getInfo(self):
        return {"name": self.name, "menuText": self.name}


NAMES = ("FreeCAD", "FreeCADGui", "fission180.compat", "fission180.commands")


def _stand_ins():
    gui = types.ModuleType("FreeCADGui")
    gui.Command = types.SimpleNamespace(get=_Command)
    gui.listCommands = lambda: []
    gui.ActiveDocument = None
    gui.Control = types.SimpleNamespace(activeDialog=lambda: None)
    app = types.ModuleType("FreeCAD")
    app.ActiveDocument = None
    app.Console = types.SimpleNamespace(PrintMessage=lambda text: None, PrintWarning=lambda text: None)
    compat = types.ModuleType("fission180.compat")
    compat.QtWidgets = types.SimpleNamespace(
        QApplication=types.SimpleNamespace(processEvents=lambda: None)
    )
    compat.QtCore = compat.QtGui = types.SimpleNamespace()
    return {"FreeCAD": app, "FreeCADGui": gui, "fission180.compat": compat}


class NeverAsk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """fission180.commands over stand-ins, kept while the tests run (its functions import
        fission180.compat when called); everything put back afterwards."""
        import fission180

        cls.saved = {name: sys.modules.get(name) for name in NAMES}
        cls.had = {attr: hasattr(fission180, attr) for attr in ("compat", "commands")}
        sys.modules.update(_stand_ins())
        sys.modules.pop("fission180.commands", None)
        import fission180.commands as module

        cls.commands = module

    @classmethod
    def tearDownClass(cls):
        import fission180

        for name, old in cls.saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old
        for attr, had in cls.had.items():
            if not had and hasattr(fission180, attr):
                delattr(fission180, attr)

    def setUp(self):
        _Command.asked = []
        self.told = []
        self.commands.tell = self.told.append

    def test_the_crashing_command_is_known(self):
        self.assertIn("Std_Expressions", search_core.NEVER_ASK)

    def test_refused_in_words_without_asking(self):
        for name in search_core.NEVER_ASK:
            self.assertFalse(self.commands.make_way_for(name))
            self.assertNotIn(name, _Command.asked)
        self.assertTrue(self.told and "cannot run in Fission 180" in self.told[-1], self.told)

    def test_other_commands_are_still_asked(self):
        self.assertTrue(self.commands.make_way_for("Fission180_Extrude"))
        self.assertIn("Fission180_Extrude", _Command.asked)
        self.assertEqual(self.told, [])

    def test_the_search_never_lists_them(self):
        entries = [{"name": name, "text": name, "shortcut": ""} for name in search_core.NEVER_ASK]
        for workspace in search_core.WORKSPACE_TABS:
            self.assertEqual(search_core.for_workspace(entries, workspace), [])


if __name__ == "__main__":
    unittest.main()
