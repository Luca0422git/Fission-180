# SPDX-License-Identifier: LGPL-2.1-or-later
"""A scenario's steps keep what the harness reads from them when they go through `watched`.

sketch_input.watched and timeline_input.watched wrap each step to look at FreeCAD's messages after it. The wrappers
had the step's name and wait_ms only: `step.done = ...`, the proof that a step worked, was never asked for in the
scenarios that use them, and `ready`, `timeout_s` and `while_busy` had no effect either. FreeCAD, Qt and the harness
are stand-ins here."""

import importlib
import sys
import unittest
from unittest import mock

GUI = "Fission180Tests.gui."
STAND_INS = ("FreeCAD", "FreeCADGui", "PySide", "PySide6", GUI + "harness", GUI + "widget_input")
SAID = {
    "ready": lambda: True,
    "ready_what": "the box is there",
    "done": lambda: True,
    "done_what": "the sketch is open",
    "timeout_s": 120,
    "while_busy": True,
    "native_dialogs": True,
    "open_undo_step": True,
    "known": True,
    "wait_ms": 5,
}


class Watched(unittest.TestCase):
    def setUp(self):
        self.ran = []
        patch = mock.patch.dict(sys.modules, {name: mock.MagicMock() for name in STAND_INS})
        patch.start()
        self.addCleanup(patch.stop)
        for name in ("sketch_input", "timeline_input"):
            sys.modules.pop(GUI + name, None)
        import Fission180Tests.gui as package

        kept = {n: vars(package)[n] for n in ("harness", "widget_input", "sketch_input", "timeline_input") if n in vars(package)}
        self.addCleanup(vars(package).update, kept)
        package.harness, package.widget_input = (sys.modules[GUI + n] for n in ("harness", "widget_input"))

    def steps(self):
        def open_it():
            self.ran.append("open_it")

        def look():
            self.ran.append("look")

        vars(open_it).update(SAID)
        return [open_it, look]

    def keeps(self, name):
        importlib.import_module(GUI + "sketch_input").check_notifications = lambda *a: []
        module = importlib.import_module(GUI + name)
        if name == "timeline_input":
            module.report_problems = lambda *a: []
        first, second, _at_the_end = module.watched(self.steps())
        self.assertEqual({k: getattr(first, k, None) for k in SAID}, SAID)
        self.assertEqual([k for k in SAID if hasattr(second, k)], [])  # (each step its own)
        self.assertEqual([first.__name__, second.__name__], ["open_it", "look"])
        first(), second()
        self.assertEqual(self.ran, ["open_it", "look"])

    def test_sketch_input(self):
        self.keeps("sketch_input")

    def test_timeline_input(self):
        self.keeps("timeline_input")


if __name__ == "__main__":
    unittest.main()
