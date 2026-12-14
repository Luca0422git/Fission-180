# SPDX-License-Identifier: LGPL-2.1-or-later
"""theme.set_style (S13-15): a style sheet is set again only when the widget would change:
not when it already has the same text (in the colours of the look in use, with the same
original kept for a switch). Move/Copy's and Mirror's panels refresh on every drag step.
Runs with a fake FreeCAD and a fake widget (no window)."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
from test_smoke_fake_freecad import FakeParams  # noqa: E402

ACTIVE = "QPushButton { background: #1f6fbf; color: white; border: 1px solid #5aa0e6; }"


class FakeWidget:
    """A QWidget's style sheet and properties; setStyleSheet does what Fission's hook does
    when `hooked` (theme._install_hook)."""

    def __init__(self, theme, hooked):
        self.theme, self.hooked = theme, hooked
        self.sheet, self.props, self.calls = "", {}, 0

    def styleSheet(self):
        return self.sheet

    def property(self, name):
        return self.props.get(name)

    def setProperty(self, name, value):
        self.props[name] = value

    def setStyleSheet(self, text):
        self.calls += 1
        if self.hooked and text and "#" in text:
            self.props["fission180Qss"] = text
            text = self.theme.translate(text)
        self.sheet = text


class SetStyle(unittest.TestCase):
    def setUp(self):
        self.groups = {}
        fake = types.ModuleType("FreeCAD")
        fake.ParamGet = lambda path: self.groups.setdefault(path, FakeParams())
        fake.Console = types.SimpleNamespace(
            PrintMessage=lambda t: None, PrintWarning=lambda t: None, PrintError=lambda t: None,
            PrintLog=lambda t: None,
        )
        self._saved = sys.modules.get("FreeCAD")
        sys.modules["FreeCAD"] = fake
        from fission180 import theme

        self.theme = theme
        self._hook = theme._state["hook"]
        self._listeners = theme.LISTENERS
        theme.LISTENERS = ()  # no window here
        theme._use("dark")

    def tearDown(self):
        self.theme._use("dark")
        self.theme._state["hook"] = self._hook
        self.theme.LISTENERS = self._listeners
        if self._saved is None:
            sys.modules.pop("FreeCAD", None)
        else:
            sys.modules["FreeCAD"] = self._saved

    def _sequence(self, widget):
        set_style = self.theme.set_style
        set_style(widget, ACTIVE)
        self.assertEqual(widget.calls, 1)
        set_style(widget, ACTIVE)
        self.assertEqual(widget.calls, 1)  # the same: left out
        set_style(widget, "")
        self.assertEqual((widget.calls, widget.sheet), (2, ""))
        set_style(widget, "")
        self.assertEqual(widget.calls, 2)
        set_style(widget, ACTIVE)
        self.assertEqual(widget.calls, 3)

    def test_without_the_hook(self):
        self.theme._state["hook"] = None
        widget = FakeWidget(self.theme, hooked=False)
        self._sequence(widget)
        self.assertEqual(widget.sheet, ACTIVE)

    def test_with_the_hook_in_the_light_look(self):
        self.theme._state["hook"] = object()
        self.theme._use("light")
        widget = FakeWidget(self.theme, hooked=True)
        self._sequence(widget)
        self.assertEqual(widget.sheet, self.theme.translate(ACTIVE))
        self.assertNotEqual(widget.sheet, ACTIVE)
        self.assertEqual(widget.property("fission180Qss"), ACTIVE)

    def test_a_switch_of_look_is_followed(self):
        self.theme._state["hook"] = object()
        widget = FakeWidget(self.theme, hooked=True)
        self.theme.set_style(widget, ACTIVE)
        self.theme._use("light")  # the widget still has the dark colours
        self.theme.set_style(widget, ACTIVE)
        self.assertEqual(widget.calls, 2)
        self.assertEqual(widget.sheet, self.theme.translate(ACTIVE))

    def test_a_button_restyled_by_a_switch_is_cleared_again(self):
        # A switch re-applies the kept original even to a button set to "" since
        # (theme._restyle_widgets): the next refresh must clear it, as before.
        self.theme._state["hook"] = object()
        widget = FakeWidget(self.theme, hooked=True)
        self.theme.set_style(widget, ACTIVE)
        self.theme.set_style(widget, "")
        widget.sheet = self.theme.translate(ACTIVE)  # what the switch does
        self.theme.set_style(widget, "")
        self.assertEqual((widget.calls, widget.sheet), (3, ""))

    def test_a_widget_that_fails_is_still_set(self):
        class Broken(FakeWidget):
            def styleSheet(self):
                raise RuntimeError("gone")

        widget = Broken(self.theme, hooked=False)
        self.theme.set_style(widget, ACTIVE)
        self.assertEqual(widget.calls, 1)


if __name__ == "__main__":
    unittest.main()
