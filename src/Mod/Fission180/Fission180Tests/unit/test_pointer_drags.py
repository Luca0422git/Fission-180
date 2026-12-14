# SPDX-License-Identifier: LGPL-2.1-or-later
"""Qt drags while VR's laser is the mouse (fission180/pointer.py drags_work / drags_follow_vr; the
finish audit's "Appearance and Material lists start Qt drags"): on the Quest, and on a PC while
VR runs, a list that drags things (a look onto a face, a material onto a body) only clicks: a Qt
drag runs an event loop of its own that a real mouse ends, and its drop target (the 3D view) is
out of the laser's reach. On the desktop without VR, nothing changes. Runs without FreeCAD and
Qt (the VR and Quest modules are stand-ins; the Quest GUI check presses a real list)."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import pointer  # noqa: E402

QUEST = "fission180.quest_mode"
VR = "fission180.vr_view"


class View:
    """An item view's drag switch."""

    def __init__(self, on):
        self.on = on
        self.sets = 0

    def dragEnabled(self):
        return self.on

    def setDragEnabled(self, on):
        self.on = on
        self.sets += 1


class Drags(unittest.TestCase):
    def setUp(self):
        self.saved = {name: sys.modules.get(name) for name in (QUEST, VR)}

    def tearDown(self):
        for name, module in self.saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

    def modules(self, quest=None, vr=None):
        for name, value in ((QUEST, quest), (VR, vr)):
            if value is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value

    def test_the_desktop_without_vr(self):
        self.modules()
        self.assertTrue(pointer.drags_work(), "VR never loaded: drags as always")
        self.modules(quest=types.SimpleNamespace(active=lambda: False),
                     vr=types.SimpleNamespace(running=lambda: False))
        self.assertTrue(pointer.drags_work(), "VR loaded but off: drags as always")

    def test_while_vr_runs(self):
        self.modules(vr=types.SimpleNamespace(running=lambda: True))
        self.assertFalse(pointer.drags_work())

    def test_on_the_quest(self):
        self.modules(quest=types.SimpleNamespace(active=lambda: True))
        self.assertFalse(pointer.drags_work())

    def test_never_raises(self):
        def boom():
            raise RuntimeError("no")

        self.modules(quest=types.SimpleNamespace(active=boom))
        self.assertTrue(pointer.drags_work(), "when it cannot tell: the desktop's way")

    def test_a_list_follows_before_each_press(self):
        view = View(True)
        self.modules(vr=types.SimpleNamespace(running=lambda: True))
        pointer.drags_follow_vr(view)
        self.assertFalse(view.on, "VR runs: no drag starts from this press")
        self.modules(vr=types.SimpleNamespace(running=lambda: False))
        pointer.drags_follow_vr(view)
        self.assertTrue(view.on, "VR ended: dragging on again")
        pointer.drags_follow_vr(view)
        self.assertEqual(view.sets, 2, "set only when it changes")

    def test_a_broken_view_is_left_alone(self):
        class Broken:
            def dragEnabled(self):
                raise RuntimeError("Internal C++ object already deleted.")

        pointer.drags_follow_vr(Broken())  # (never raises)


if __name__ == "__main__":
    unittest.main()
