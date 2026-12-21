# SPDX-License-Identifier: LGPL-2.1-or-later
"""A double-click on a placed sketch dimension's value edits it (sketch_mode.SketchSession.
double_clicked), also with the VR laser in Quest mode (the Quest journey's QJ4b).

FreeCAD gives a dimension label its clickable area only when the 3D view draws it, and in Quest
mode the 3D view never draws: the laser on the value lights nothing. During a VR laser event in
Quest mode (sketch_mode.labels_unlit) the dimension is then found by where its text is
(sketch_dimension_tool.dimension_at). The desktop, PC VR and Quest mode without a laser event
(a later timer, flat mode's touch) are as before: nothing lit, nothing edited.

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


class Constraint:
    def __init__(self, kind="DistanceX", driving=True):
        self.Type = kind
        self.Driving = driving


class NothingLit:
    """FreeCAD's preselection with nothing under the pointer: its Object raises."""

    ObjectName = ""
    SubElementNames = ("",)

    @property
    def Object(self):
        raise RuntimeError("Object already deleted")


class DoubleClickDimension(unittest.TestCase):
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
        fc.__getattr__ = lambda name: (lambda *a, **k: None)
        gui = types.ModuleType("FreeCADGui")
        self.lit = NothingLit()
        gui.Selection = types.SimpleNamespace(getPreselection=lambda: self.lit)
        _purge_fission180()
        sys.modules.update({"FreeCAD": fc, "FreeCADGui": gui, "PySide": _anything_module("PySide")})
        for sub in ("QtCore", "QtGui", "QtWidgets"):
            sys.modules["PySide"].__dict__[sub] = _anything_module("PySide." + sub)
            sys.modules["PySide." + sub] = sys.modules["PySide"].__dict__[sub]
        import fission180
        from fission180 import pointer, quest_mode, sketch_mode

        self.sm, self.pointer, self.quest = sketch_mode, pointer, quest_mode
        # (a timer's call made at once)
        sketch_mode.QtCore = types.SimpleNamespace(
            QTimer=types.SimpleNamespace(singleShot=lambda ms, fn: fn())
        )
        self.asked = []
        self.at_text = 0  # the dimension whose text is at the double-click (None: none)
        tool = types.ModuleType("fission180.sketch_dimension_tool")
        tool.dimension_at = lambda session, pos: self.asked.append(pos) or self.at_text
        sys.modules["fission180.sketch_dimension_tool"] = tool
        fission180.sketch_dimension_tool = tool
        self.edited = []
        self.sketch = types.SimpleNamespace(
            Constraints=[Constraint(), Constraint("Distance")],
            Name="Sketch",
            Document=types.SimpleNamespace(Name="Design"),
        )
        self.session = types.SimpleNamespace(
            sketch=self.sketch, edit_dimension=lambda index, pos: self.edited.append((index, pos))
        )
        self.quest_mode(None)

    def tearDown(self):
        for name in list(sys.modules):
            if name not in self._saved_modules:
                del sys.modules[name]
        sys.modules.update(self._saved_modules)

    def quest_mode(self, mode):
        """None: a PC; "fake": Quest mode (as quest_mode_core.mode() answers)."""
        self.quest.STATE["mode"], self.quest.STATE["checked"] = mode, True

    def double_click(self, laser):
        """The double-click at view pixel "pos": during a VR laser event when laser."""
        if not laser:
            return self.sm.SketchSession.double_clicked(self.session, "pos")
        with self.pointer.at("global pos", spot=lambda: None):
            return self.sm.SketchSession.double_clicked(self.session, "pos")

    def test_desktop_nothing_lit_edits_nothing(self):
        self.assertFalse(self.sm.labels_unlit())
        self.assertFalse(self.double_click(laser=False))
        self.assertEqual(self.asked, [])
        self.assertEqual(self.edited, [])

    def test_pc_vr_laser_nothing_lit_edits_nothing(self):
        # (PC VR: the 3D view draws its labels, so a lit one is found the usual way)
        self.assertFalse(self.double_click(laser=True))
        self.assertEqual(self.asked, [])
        self.assertEqual(self.edited, [])

    def test_quest_laser_finds_the_dimension_by_its_text(self):
        self.quest_mode("fake")
        self.assertTrue(self.double_click(laser=True))
        self.assertEqual(self.asked, ["pos"])
        self.assertEqual(self.edited, [(0, "pos")])

    def test_quest_laser_over_something_else_lit(self):
        # (a face of the solid behind the dimension's text lights, not the text)
        self.quest_mode("fake")
        self.lit = types.SimpleNamespace(Object=object(), SubElementNames=["Face3"])
        self.at_text = 1
        self.assertTrue(self.double_click(laser=True))
        self.assertEqual(self.edited, [(1, "pos")])

    def test_quest_without_a_laser_event_edits_nothing(self):
        # (a later timer, flat mode's touch: the view's camera is not the laser's)
        self.quest_mode("fake")
        self.assertFalse(self.sm.labels_unlit())
        self.assertFalse(self.double_click(laser=False))
        self.assertEqual(self.asked, [])
        self.assertEqual(self.edited, [])

    def test_quest_laser_no_dimension_there(self):
        self.quest_mode("fake")
        self.at_text = None
        self.assertFalse(self.double_click(laser=True))
        self.assertEqual(self.edited, [])

    def test_quest_laser_driven_dimension_not_edited(self):
        self.quest_mode("fake")
        self.sketch.Constraints[0].Driving = False
        self.assertFalse(self.double_click(laser=True))
        self.assertEqual(self.edited, [])

    def test_lit_dimension_edited_as_before(self):
        # (the desktop's way: the dimension's text lit under the mouse)
        self.lit = types.SimpleNamespace(
            DocumentName="Design", ObjectName="Body", SubElementNames=["Sketch.Constraint2"]
        )
        self.assertTrue(self.double_click(laser=False))
        self.assertEqual(self.asked, [])
        self.assertEqual(self.edited, [(1, "pos")])

    def test_lit_in_a_moved_component(self):
        # (FreeCAD names what it lit through the component the sketch is edited in)
        self.lit = types.SimpleNamespace(
            DocumentName="Design", ObjectName="Lid", SubElementNames=["Body.Sketch.Constraint1"]
        )
        self.assertTrue(self.double_click(laser=False))
        self.assertEqual(self.edited, [(0, "pos")])

    def test_another_sketchs_dimension_is_not_edited(self):
        self.lit = types.SimpleNamespace(
            DocumentName="Design", ObjectName="Lid", SubElementNames=["Body.Sketch2.Constraint1"]
        )
        self.assertFalse(self.double_click(laser=False))
        self.assertEqual(self.edited, [])

    def test_labels_unlit_never_raises(self):
        self.quest_mode("fake")
        self.quest.active = None  # (broken: not callable)
        with self.pointer.at("global pos", spot=lambda: None):
            self.assertFalse(self.sm.labels_unlit())


if __name__ == "__main__":
    unittest.main()
