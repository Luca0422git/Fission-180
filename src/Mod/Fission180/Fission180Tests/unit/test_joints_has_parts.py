# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ASSEMBLE commands grey themselves by counting parts only as far as they need
(fission180/joints_ui.has_parts, S07-05): the same answer as len(joints.parts(doc)) >= n, and the
count stops at the n-th part. Runs with a fake FreeCAD (no window)."""

import os
import random
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

from test_smoke_fake_freecad import FakeParams, _anything_module  # noqa: E402


class HasParts(unittest.TestCase):
    def setUp(self):
        self._saved = dict(sys.modules)
        fc = types.ModuleType("FreeCAD")
        fc.ActiveDocument = None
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
        from fission180 import joints, joints_motion_ui, joints_ui

        self.fc, self.joints, self.ui, self.motion = fc, joints, joints_ui, joints_motion_ui
        self.asked = []
        self._is_part = joints.is_part
        joints.is_part = lambda obj: self.asked.append(obj) or obj.part

    def tearDown(self):
        self.joints.is_part = self._is_part
        sys.path.remove(ROOT)
        for name in list(sys.modules):
            if name not in self._saved:
                del sys.modules[name]
        sys.modules.update(self._saved)

    def _doc(self, flags):
        objects = [types.SimpleNamespace(part=f) for f in flags]
        return types.SimpleNamespace(Objects=objects)

    def test_the_same_answer_counting_only_so_far(self):
        rng = random.Random(1)
        for _ in range(300):
            flags = [rng.random() < 0.1 for _i in range(rng.randint(0, 40))]
            doc = self._doc(flags)
            for at_least in (1, 2):
                self.asked = []
                got = self.ui.has_parts(doc, at_least)
                self.assertEqual(got, sum(flags) >= at_least)
                if got:  # stopped at the part that made the count
                    positions = [i for i, f in enumerate(flags) if f]
                    self.assertEqual(len(self.asked), positions[at_least - 1] + 1)
                else:
                    self.assertEqual(len(self.asked), len(flags))

    def test_the_commands_grey_as_before(self):
        for flags in ([], [True], [False, True], [True, False, True], [False] * 5):
            self.fc.ActiveDocument = self._doc(flags)
            parts = sum(flags)
            self.assertEqual(self.ui.JointCommand().IsActive(), parts >= 2)
            self.assertEqual(self.ui.AsBuiltJointCommand().IsActive(), parts >= 2)
            self.assertEqual(self.ui.RigidGroupCommand().IsActive(), parts >= 2)
            self.assertEqual(self.ui.JointOriginCommand().IsActive(), parts >= 1)
            self.assertEqual(self.motion.NewContactSetCommand().IsActive(), parts >= 2)
        self.fc.ActiveDocument = None
        self.assertFalse(self.ui.JointCommand().IsActive())
        self.assertFalse(self.ui.JointOriginCommand().IsActive())
        self.assertFalse(self.motion.NewContactSetCommand().IsActive())


if __name__ == "__main__":
    unittest.main()
