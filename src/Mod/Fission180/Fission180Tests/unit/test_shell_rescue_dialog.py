# SPDX-License-Identifier: LGPL-2.1-or-later
"""The shell rescue (fission180/shell_rescue.py) leaves alone the step an open Shell dialog
holds (units hunt): switched under it, the dialog's OK read the step that was gone ("Cannot
access attribute 'TypeId' of deleted object") and stayed open. Another broken FreeCAD shell
is still switched. Stand-ins for FreeCAD, the shell module and the dialog."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

_SAVED = {}
_NAMES = ("FreeCAD", "fission180.shell_rescue", "fission180.shell_ui", "fission180.shelling")


def setUpModule():
    for name in _NAMES:
        _SAVED[name] = sys.modules.pop(name, None)
    fake = types.ModuleType("FreeCAD")
    fake.GuiUp = False
    sys.modules["FreeCAD"] = fake


def tearDownModule():
    package = sys.modules.get("fission180")
    for name, module in _SAVED.items():
        if module is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module
        short = name.split(".", 1)[1] if name.startswith("fission180.") else None
        if package is not None and short:
            if module is None:
                package.__dict__.pop(short, None)
            else:
                setattr(package, short, module)


class Step:
    def __init__(self, name):
        self.Name = self.Label = name
        self.Base = (None, ["Face6"])


class Doc:
    Name = "Design"

    def __init__(self):
        self.recomputed = 0

    def recompute(self):
        self.recomputed += 1


class RescueAndDialog(unittest.TestCase):
    def setUp(self):
        import fission180

        shelling = types.ModuleType("fission180.shelling")
        self.switched = []
        shelling.read = lambda obj: (types.SimpleNamespace(Shape=object()), ["Face6"], {}, {})
        shelling.trial = lambda shape, names, options, explain=True: True
        shelling._replace = lambda old, *a: self.switched.append(old.Name) or Step(old.Name + "_new")
        sys.modules["fission180.shelling"] = shelling
        fission180.shelling = shelling
        shell_ui = types.ModuleType("fission180.shell_ui")
        shell_ui.ShellPanel = types.SimpleNamespace(last=None)
        sys.modules["fission180.shell_ui"] = shell_ui
        fission180.shell_ui = shell_ui
        sys.modules.pop("fission180.shell_rescue", None)
        from fission180 import shell_rescue

        self.rescue = shell_rescue
        shell_rescue.log = shell_rescue.warn = lambda text: None  # (no FreeCAD console here)
        self.ui = shell_ui
        self.held, self.other = Step("Thickness"), Step("Thickness001")
        shell_rescue.broken_native = lambda doc: [self.held, self.other]

    def test_the_held_step_is_left_to_its_dialog(self):
        self.ui.ShellPanel.last = types.SimpleNamespace(_closed=False, target=self.held, members=[])
        self.rescue.repair(Doc())
        self.assertEqual(self.switched, ["Thickness001"])

    def test_without_a_dialog_every_broken_step_is_switched(self):
        self.rescue.repair(Doc())
        self.assertEqual(self.switched, ["Thickness", "Thickness001"])

    def test_a_closed_dialog_holds_nothing(self):
        self.ui.ShellPanel.last = types.SimpleNamespace(_closed=True, target=self.held, members=[])
        self.rescue.repair(Doc())
        self.assertEqual(self.switched, ["Thickness", "Thickness001"])

    def test_between_two_steps_of_a_recompute_nothing_is_switched(self):
        """The look Qt queued runs there too: a switch computes the design itself."""
        doc = Doc()
        sys.modules["FreeCAD"].getDocument = lambda name: doc
        doc.openTransaction = doc.commitTransaction = doc.abortTransaction = lambda *a: None
        for busy in ("Recomputing", "piece", "operation", None):
            doc.Recomputing, doc.RedoCount, doc.HasPendingTransaction = busy == "Recomputing", 0, False
            self.rescue.in_pieces = types.SimpleNamespace(unfinished=lambda d, now=busy: now == "piece")
            self.rescue.picks = types.SimpleNamespace(operating=lambda d, now=busy: now == "operation")
            self.rescue._later("Design")
            self.assertEqual(self.switched, [] if busy else ["Thickness", "Thickness001"], busy)


if __name__ == "__main__":
    unittest.main()
