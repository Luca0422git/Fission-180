# SPDX-License-Identifier: LGPL-2.1-or-later
"""The right controller's B in VR (fission180/vr_buttons.py; Luca, 2026-12-14): a TAP is the Esc
key, HELD while clicking it is Shift (vr_input.Tap / shift, test_vr_input.py). Here: the layer
sends Esc once per tap and never for a hold used as Shift, and which field VR is typing into
gets it. Runs without FreeCAD and Qt (the Esc itself is a fake; the GUI checks send real ones:
the vr_controls scenario, quest_mode_gui.py)."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_buttons as vb  # noqa: E402
from fission180 import vr_input as vi  # noqa: E402

GRIP = (0.1, 1.0, -0.3, 0, 0, 0, 1)


class Driver:
    def __init__(self):
        self.layer = vb.Layer()
        self.escapes = []
        self.layer.escape = lambda ctx: self.escapes.append(ctx.frame.time)
        self.previous = None
        self.time = 0.0

    def frame(self, dt=1.0 / 72.0, **right):
        self.time += dt
        self.previous = vi.read(vi.frame_dict(self.time, right=vi.hand_dict(grip=GRIP, aim=GRIP, **right)),
                                self.previous)
        self.layer.update(types.SimpleNamespace(frame=self.previous, slots=[], view=None))


class Taps(unittest.TestCase):
    def test_a_tap_sends_esc_once(self):
        drv = Driver()
        drv.frame()
        for _ in range(5):
            drv.frame(secondary=True)
        drv.frame()
        drv.frame()
        self.assertEqual(len(drv.escapes), 1)
        self.assertEqual(drv.layer.taps, 1)

    def test_held_while_clicking_sends_none(self):
        drv = Driver()
        drv.frame()
        drv.frame(secondary=True)
        drv.frame(secondary=True, trigger=1.0)
        drv.frame(secondary=True)
        drv.frame()
        self.assertEqual(drv.escapes, [], "a Shift-click is never also an Esc")

    def test_held_long_sends_none(self):
        drv = Driver()
        drv.frame()
        for _ in range(60):  # (most of a second)
            drv.frame(secondary=True)
        drv.frame()
        self.assertEqual(drv.escapes, [])

    def test_never_raises(self):
        drv = Driver()

        def boom(ctx):
            raise RuntimeError("no window")

        drv.layer.escape = boom
        warned = []
        vb.warn, saved = (lambda text: warned.append(text)), vb.warn
        try:
            drv.frame()
            drv.frame(secondary=True)
            drv.frame()
        finally:
            vb.warn = saved
        self.assertEqual(len(warned), 1)
        self.assertIn("VR buttons", warned[0])

    def test_layer_function(self):
        layer = vb.layer(None)
        self.assertEqual(layer.name, "buttons")
        layer.close()


class Widget:
    """A stand-in for a live Qt widget (objectName answers)."""

    def objectName(self):
        return "w"


class Gone:
    def objectName(self):
        raise RuntimeError("Internal C++ object already deleted.")


class Typing:
    def __init__(self, shown, field, target=None):
        self.shown = shown
        self.field = field
        self.target = target

    def visible(self):
        return self.shown


def ctx_with(**layers):
    slots = [types.SimpleNamespace(name=name, layer=layer) for name, layer in layers.items()]
    return types.SimpleNamespace(slots=slots)


class TypedField(unittest.TestCase):
    """B's Esc goes to the field VR types into: the keyboard's (where its keys go), else the
    number pad's (its key target: the field's editor, or the 3D view for a sketch tool's box)."""

    def test_the_keyboards_field(self):
        field, target = Widget(), Widget()
        self.assertIs(vb.typed_field(ctx_with(keyboard=Typing(True, field, target))), target)
        self.assertIs(vb.typed_field(ctx_with(keyboard=Typing(True, field))), field)

    def test_the_pads_target(self):
        field, target = Widget(), Widget()
        self.assertIs(vb.typed_field(ctx_with(keypad=Typing(True, field, target))), target)

    def test_a_hidden_or_gone_one_is_none(self):
        self.assertIsNone(vb.typed_field(ctx_with(keyboard=Typing(False, Widget()))))
        self.assertIsNone(vb.typed_field(ctx_with(keyboard=Typing(True, Gone()))))
        self.assertIsNone(vb.typed_field(ctx_with(keypad=Typing(True, Widget(), Gone()))))
        self.assertIsNone(vb.typed_field(ctx_with()))
        self.assertIsNone(vb.typed_field(types.SimpleNamespace()))

    def test_the_keyboard_first(self):
        kb, pad = Widget(), Widget()
        found = vb.typed_field(ctx_with(keypad=Typing(True, Widget(), pad), keyboard=Typing(True, kb)))
        self.assertIs(found, kb)


if __name__ == "__main__":
    unittest.main()
