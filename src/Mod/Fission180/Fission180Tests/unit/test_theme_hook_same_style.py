# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's setStyleSheet hook (theme._install_hook, E8-04): a style sheet set again with
the same text (in the colours of the look in use) does not reach Qt, which would re-style and
repaint a shown widget on every call; any other text does, exactly as before. Runs with a
fake FreeCAD and a fake PySide whose QWidget records what reaches Qt (no window)."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
from test_smoke_fake_freecad import FakeParams  # noqa: E402

ACTIVE = "QPushButton { background: #1f6fbf; color: white; border: 1px solid #5aa0e6; }"
PLAIN = "font-weight: bold;"


class FakeQWidget:
    """What Qt keeps for a widget: its style sheet and properties. setStyleSheet is Qt's own
    (the hook replaces the class attribute and calls this one)."""

    def __init__(self):
        self.sheet, self.props, self.reached = "", {}, []

    def styleSheet(self):
        return self.sheet

    def property(self, name):
        return self.props.get(name)

    def setProperty(self, name, value):
        self.props[name] = value

    def setStyleSheet(self, text):
        self.reached.append(text)
        self.sheet = text


class HookSkipsTheSameStyle(unittest.TestCase):
    def setUp(self):
        self.groups = {}
        fake = types.ModuleType("FreeCAD")
        fake.ParamGet = lambda path: self.groups.setdefault(path, FakeParams())
        fake.Console = types.SimpleNamespace(
            PrintMessage=lambda t: None,
            PrintWarning=lambda t: None,
            PrintError=lambda t: None,
            PrintLog=lambda t: None,
        )
        pyside = types.ModuleType("PySide")
        pyside.QtWidgets = types.SimpleNamespace(QWidget=FakeQWidget)
        self._qt_set = FakeQWidget.setStyleSheet
        self._saved = {name: sys.modules.get(name) for name in ("FreeCAD", "PySide")}
        sys.modules["FreeCAD"] = fake
        sys.modules["PySide"] = pyside
        from fission180 import theme

        self.theme = theme
        self._hook = theme._state["hook"]
        self._listeners = theme.LISTENERS
        theme.LISTENERS = ()  # no window here
        theme._state["hook"] = None
        theme._use("dark")
        theme._install_hook()

    def tearDown(self):
        FakeQWidget.setStyleSheet = self._qt_set
        self.theme._state["hook"] = self._hook
        self.theme.LISTENERS = self._listeners
        self.theme._use("dark")
        for name, module in self._saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

    def test_the_hook_is_installed(self):
        self.assertIsNot(FakeQWidget.setStyleSheet, self._qt_set)

    def test_the_same_text_is_left_out(self):
        widget = FakeQWidget()
        widget.setStyleSheet(ACTIVE)
        widget.setStyleSheet(ACTIVE)
        widget.setStyleSheet(ACTIVE)
        self.assertEqual(widget.reached, [self.theme.translate(ACTIVE)])
        self.assertEqual(widget.property("fission180Qss"), ACTIVE)

    def test_a_change_reaches_qt_in_order(self):
        widget = FakeQWidget()
        for text in (ACTIVE, "", "", ACTIVE, PLAIN, PLAIN, ""):
            widget.setStyleSheet(text)
        self.assertEqual(widget.reached, [ACTIVE, "", ACTIVE, PLAIN, ""])
        self.assertEqual(widget.styleSheet(), "")

    def test_an_empty_style_on_a_new_widget_is_left_out(self):
        widget = FakeQWidget()
        widget.setStyleSheet("")
        self.assertEqual(widget.reached, [])

    def test_compared_in_the_colours_of_the_look_in_use(self):
        self.theme._use("light")
        widget = FakeQWidget()
        widget.setStyleSheet(ACTIVE)
        self.assertNotEqual(widget.styleSheet(), ACTIVE)  # (translated)
        widget.setStyleSheet(ACTIVE)
        self.assertEqual(widget.reached, [self.theme.translate(ACTIVE)])

    def test_a_widget_with_the_dark_colours_follows_a_switch(self):
        widget = FakeQWidget()
        widget.setStyleSheet(ACTIVE)
        self.theme._use("light")  # the widget still has the dark colours
        widget.setStyleSheet(ACTIVE)
        self.assertEqual(widget.reached, [ACTIVE, self.theme.translate(ACTIVE)])
        self.assertNotEqual(widget.reached[0], widget.reached[1])

    def test_the_original_is_kept_even_when_left_out(self):
        # Two dark originals with the same colours in the light look: the second one is kept
        # for a later switch, as before, though nothing reaches Qt.
        self.theme._use("light")
        widget = FakeQWidget()
        other = ACTIVE + " "
        widget.setStyleSheet(ACTIVE)
        widget.sheet = self.theme.translate(other)
        widget.setStyleSheet(other)
        self.assertEqual(widget.property("fission180Qss"), other)
        self.assertEqual(len(widget.reached), 1)

    def test_a_widget_that_fails_to_answer_is_still_set(self):
        class Broken(FakeQWidget):
            def styleSheet(self):
                raise RuntimeError("gone")

        widget = Broken()
        widget.setStyleSheet(ACTIVE)
        widget.setStyleSheet(ACTIVE)
        self.assertEqual(len(widget.reached), 2)

    def test_qt_errors_still_reach_the_caller(self):
        class Deleted(FakeQWidget):
            def styleSheet(self):
                raise RuntimeError("Internal C++ object already deleted.")

            def setProperty(self, name, value):
                raise RuntimeError("Internal C++ object already deleted.")

        def qt_refuses(widget, text):
            raise RuntimeError("Internal C++ object already deleted.")

        self.theme._state["hook"] = None
        FakeQWidget.setStyleSheet = qt_refuses
        self.theme._install_hook()
        with self.assertRaises(RuntimeError):
            Deleted().setStyleSheet(ACTIVE)

    def test_set_style_and_the_hook_together(self):
        widget = FakeQWidget()
        self.theme.set_style(widget, ACTIVE)
        self.theme.set_style(widget, ACTIVE)
        widget.setStyleSheet(ACTIVE)
        self.assertEqual(widget.reached, [ACTIVE])


if __name__ == "__main__":
    unittest.main()
