# SPDX-License-Identifier: LGPL-2.1-or-later
"""fission180.main_window() keeps the main window's Python wrapper (E5-06): FreeCAD 1.1.4 keeps
144 bytes for every Gui.getMainWindow() call, and timers ask about 10 times a second. The kept
wrapper is given while the window behind it exists and FreeCADGui.getMainWindow is the same
function: a test that puts a fake there gets its fake, a deleted window is asked for anew.
Runs without FreeCAD."""

import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Window:
    def __init__(self):
        self.alive = True


class MainWindowKept(unittest.TestCase):
    def setUp(self):
        self._saved = dict(sys.modules)
        self.asked = 0
        gui = types.ModuleType("FreeCADGui")
        self.window = Window()

        def get_main_window():
            self.asked += 1
            return self.window

        gui.getMainWindow = get_main_window
        shiboken = types.ModuleType("shiboken6")
        shiboken.isValid = lambda w: bool(getattr(w, "alive", False))
        sys.modules.update({"FreeCADGui": gui, "shiboken6": shiboken})
        for name in list(sys.modules):
            if name == "fission180" or name.startswith("fission180."):
                del sys.modules[name]
        sys.path.insert(0, ROOT)
        import fission180

        self.f, self.gui = fission180, gui

    def tearDown(self):
        sys.path.remove(ROOT)
        for name in list(sys.modules):
            if name not in self._saved:
                del sys.modules[name]
        sys.modules.update(self._saved)

    def test_asked_once_while_the_window_lives(self):
        for _ in range(100):
            self.assertIs(self.f.main_window(), self.window)
        self.assertEqual(self.asked, 1)

    def test_a_deleted_window_is_asked_for_anew(self):
        self.f.main_window()
        self.window.alive = False
        self.window = Window()
        self.assertIs(self.f.main_window(), self.window)
        self.assertEqual(self.asked, 2)

    def test_a_replaced_getmainwindow_gets_its_own_answer(self):
        self.f.main_window()
        fake = Window()
        self.gui.getMainWindow = lambda: fake
        self.assertIs(self.f.main_window(), fake)

    def test_not_a_qt_object_is_never_kept(self):
        del sys.modules["shiboken6"]
        sys.modules["shiboken6"] = None  # (no shiboken: import fails)
        for _ in range(3):
            self.f.main_window()
        self.assertEqual(self.asked, 3)

    def test_no_window_yet(self):
        self.window = None
        self.assertIsNone(self.f.main_window())
        self.assertIsNone(self.f.main_window())
        self.assertEqual(self.asked, 2)


if __name__ == "__main__":
    unittest.main()
