# SPDX-License-Identifier: LGPL-2.1-or-later
"""viewcube_ui's 25-a-second timer stops while the VIEW workspace holds the cubes and starts
again when the last hold lets go (S16-10), but never while Fission 180's interface is off.
Runs with a fake FreeCAD and Qt (no window)."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
from test_smoke_fake_freecad import (  # noqa: E402
    FakeParams,
    _anything_module,
    _purge_fission180,
)


class FakeTimer:
    def __init__(self):
        self.active = False
        self.starts = 0

    def isActive(self):
        return self.active

    def start(self):
        self.active = True
        self.starts += 1

    def stop(self):
        self.active = False


class ViewCubeHoldTimer(unittest.TestCase):
    def setUp(self):
        self._saved_modules = dict(sys.modules)
        params = {}
        fc = types.ModuleType("FreeCAD")
        fc.Console = types.SimpleNamespace(
            PrintMessage=lambda m: None,
            PrintWarning=lambda m: None,
            PrintError=lambda m: None,
            PrintLog=lambda m: None,
        )
        fc.ParamGet = lambda path: params.setdefault(path, FakeParams())
        fc.ActiveDocument = None
        gui = types.ModuleType("FreeCADGui")
        gui.activeView = lambda: None  # no 3D view: _tick looks and does nothing
        gui.ActiveDocument = None
        _purge_fission180()
        sys.modules.update({"FreeCAD": fc, "FreeCADGui": gui, "PySide": _anything_module("PySide")})
        for sub in ("QtCore", "QtGui", "QtWidgets"):
            sys.modules["PySide"].__dict__[sub] = _anything_module("PySide." + sub)
            sys.modules["PySide." + sub] = sys.modules["PySide"].__dict__[sub]
        from fission180 import viewcube_ui

        self.ui = viewcube_ui
        self.timer = FakeTimer()
        viewcube_ui._state.update({"on": False, "timer": self.timer, "held": set()})
        viewcube_ui._cubes = lambda: []

    def tearDown(self):
        # every module as it was before (the fission180 modules other tests imported too:
        # importing them again would give those tests' classes a second copy)
        for name in list(sys.modules):
            if name not in self._saved_modules:
                del sys.modules[name]
        sys.modules.update(self._saved_modules)

    def test_hold_stops_and_release_restarts(self):
        self.ui.enable()
        self.assertTrue(self.timer.active)
        self.ui.hold("view", True)
        self.assertFalse(self.timer.active)
        self.ui.hold("view", False)
        self.assertTrue(self.timer.active)

    def test_two_reasons_wait_for_the_last(self):
        self.ui.enable()
        self.ui.hold("a", True)
        self.ui.hold("b", True)
        self.ui.hold("a", False)
        self.assertFalse(self.timer.active)
        self.ui.hold("b", False)
        self.assertTrue(self.timer.active)

    def test_enable_while_held_waits_for_the_release(self):
        self.ui.hold("view", True)
        self.ui.enable()
        self.assertFalse(self.timer.active)
        self.ui.hold("view", False)
        self.assertTrue(self.timer.active)

    def test_release_after_disable_keeps_it_off(self):
        self.ui.enable()
        self.ui.hold("view", True)
        self.ui.disable()
        self.ui.hold("view", False)
        self.assertFalse(self.timer.active)

    def test_no_timer_yet(self):
        self.ui._state["timer"] = None
        self.ui.hold("view", True)  # View before Fission's interface: nothing to stop
        self.ui.hold("view", False)
        self.assertIsNone(self.ui._state["timer"])


if __name__ == "__main__":
    unittest.main()
