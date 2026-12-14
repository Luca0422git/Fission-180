# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sheet metal dialogs keep the answer of their edge / face tests while open (S11-02:
sheetmetal_bend_panel.SmPanel.measured): FreeCAD asks the dialog again at every pointer move over
an element it refuses, and each answer measured the whole sheet. The kept answer is given only
for the very same shape (isEqual), element and thickness; a refusal is raised again as before; any
other error is not kept. Runs with a fake FreeCAD (no window)."""

import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

from test_smoke_fake_freecad import FakeParams, _anything_module  # noqa: E402


class Shape:
    """A shape wrapper: a new one for every read of obj.Shape, equal by what it wraps."""

    def __init__(self, tshape, code=None):
        self.tshape, self.code = tshape, code

    def hashCode(self):
        return self.code if self.code is not None else id(self.tshape) % 97

    def isEqual(self, other):
        return self.tshape is other.tshape


class Measured(unittest.TestCase):
    def setUp(self):
        self._saved = dict(sys.modules)
        fc = types.ModuleType("FreeCAD")
        fc.GuiUp = False
        params = {}
        fc.ParamGet = lambda path: params.setdefault(path, FakeParams())
        fc.Vector = lambda *a: a
        fc.getUserAppDataDir = lambda: "/nonexistent"
        fc.Console = types.SimpleNamespace(
            PrintMessage=lambda *a: None, PrintWarning=lambda *a: None, PrintError=lambda *a: None
        )
        gui = types.ModuleType("FreeCADGui")
        sys.modules.update({"FreeCAD": fc, "FreeCADGui": gui, "PySide": _anything_module("PySide")})
        for sub in ("QtCore", "QtGui", "QtWidgets"):
            sys.modules["PySide"].__dict__[sub] = _anything_module("PySide." + sub)
            sys.modules["PySide." + sub] = sys.modules["PySide"].__dict__[sub]
        for name in list(sys.modules):
            if name == "fission180" or name.startswith("fission180."):
                del sys.modules[name]
        sys.path.insert(0, ROOT)
        from fission180 import sheetmetal_bend as sb
        from fission180 import sheetmetal_bend_panel as smp
        from fission180 import sheetmetal_hem_ui as hem

        self.sb, self.smp, self.hem = sb, smp, hem
        self.panel = types.SimpleNamespace(_measured={})
        self.calls = []

    def tearDown(self):
        sys.path.remove(ROOT)
        for name in list(sys.modules):
            if name not in self._saved:
                del sys.modules[name]
        sys.modules.update(self._saved)

    def measured(self, *args):
        return self.smp.SmPanel.measured(self.panel, *args)

    def check(self, shape, sub, thickness):
        self.calls.append((sub, thickness))
        if sub.startswith("Bad"):
            raise self.sb.SheetMetalError(
                "Pick an edge between a top or bottom face and a side face."
            )
        if sub.startswith("Broken"):
            raise ValueError("no such element")
        return {"edge": sub, "thickness": thickness}

    def test_kept_for_the_same_shape_element_and_thickness(self):
        sheet = object()
        first = self.measured(self.check, Shape(sheet), "Edge3", 2.0)
        again = self.measured(self.check, Shape(sheet), "Edge3", 2.0)  # a new wrapper, same shape
        self.assertEqual(first, {"edge": "Edge3", "thickness": 2.0})
        self.assertIs(again, first)
        self.assertEqual(len(self.calls), 1)
        self.measured(self.check, Shape(sheet), "Edge4", 2.0)
        self.measured(self.check, Shape(sheet), "Edge3", 3.0)
        self.measured(self.check, Shape(object(), code=Shape(sheet).hashCode()), "Edge3", 2.0)
        self.assertEqual(len(self.calls), 4)  # another element, thickness, shape (same code)

    def test_a_refusal_is_raised_again_and_other_errors_are_not_kept(self):
        sheet = object()
        for _ in range(3):
            with self.assertRaises(self.sb.SheetMetalError) as raised:
                self.measured(self.check, Shape(sheet), "Bad7", 2.0)
            self.assertIn("top or bottom face", str(raised.exception))
        self.assertEqual(len(self.calls), 1)
        for _ in range(2):
            with self.assertRaises(ValueError):
                self.measured(self.check, Shape(sheet), "Broken1", 2.0)
        self.assertEqual(len(self.calls), 3)

    def test_at_most_512_kept(self):
        sheet = object()
        for i in range(600):
            self.measured(self.check, Shape(sheet), "Edge%d" % i, 2.0)
        self.assertLessEqual(len(self.panel._measured), 512)

    def test_hem_asks_once_for_an_edge_the_pointer_stays_on(self):
        sheet = object()

        class Base:
            Shape = property(lambda _self: Shape(sheet))  # a new wrapper at every read

        base = Base()
        frames = []

        def edge_frame(shape, name, thickness):
            frames.append(name)
            if name == "Edge9":
                raise self.sb.SheetMetalError("Pick a straight edge.")
            return {}

        self.sb.edge_frame = edge_frame
        self.sb.rule_values = lambda body: (2.0, 1.0, 0.44, {})
        panel = self.hem.HemPanel.__new__(self.hem.HemPanel)
        panel._measured, panel.base, panel.body = {}, base, object()
        for _ in range(50):
            self.assertFalse(panel.accept_pick("edges", base, "Edge9"))
            self.assertTrue(panel.accept_pick("edges", base, "Edge2"))
            self.assertFalse(panel.accept_pick("edges", object(), "Edge2"))  # not the sheet
            self.assertFalse(panel.accept_pick("edges", base, "Face1"))
        self.assertEqual(frames, ["Edge9", "Edge2"])


if __name__ == "__main__":
    unittest.main()
