# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step's hidden helpers are hidden again when a design is opened (fission180/
hidden_helpers.py), but never a body's end: the hidden steps a step drives in a body (a
multi-body Join's merge, a Snap Fit's or Lip's groove in the other body) carry the same
marks (a Fission180Role, no browser row) and are often their body's Tip; hiding one hid the
whole joined body after reopening (CI on develop, scenario modeling2_bodies). Stand-in
objects and a stand-in FreeCAD module (no FreeCAD needed)."""

import importlib
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

_SAVED = {}


def setUpModule():
    for name in ("FreeCAD", "fission180.hidden_helpers"):
        _SAVED[name] = sys.modules.pop(name, None)
    fake = types.ModuleType("FreeCAD")
    fake.GuiUp = False
    fake.Console = types.SimpleNamespace(
        PrintMessage=lambda text: None,
        PrintWarning=lambda text: None,
        PrintError=lambda text: None,
        PrintLog=lambda text: None,
    )
    sys.modules["FreeCAD"] = fake


def tearDownModule():
    for name, module in _SAVED.items():
        if module is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module
    package = sys.modules.get("fission180")
    if package is not None:
        module = _SAVED.get("fission180.hidden_helpers")
        if module is None:
            package.__dict__.pop("hidden_helpers", None)
        else:
            package.hidden_helpers = module


class View:
    def __init__(self, in_tree):
        self.PropertiesList = ["Visibility", "ShowInTree"]
        self.ShowInTree = in_tree
        self.Visibility = True


class Obj:
    def __init__(self, name, role="", in_tree=True, type_id="PartDesign::FeaturePython"):
        self.Name, self.TypeId = name, type_id
        if role:
            self.Fission180Role = role
        self.ViewObject = View(in_tree)
        self.Visibility = True
        self.InList = []


class Doc:
    Label = "Design"
    Name = "Design"

    def __init__(self, objects):
        self.Objects = objects


class HiddenHelpers(unittest.TestCase):
    def setUp(self):
        self.hh = importlib.import_module("fission180.hidden_helpers")
        self.section = Obj("CoilSection", "CoilSection", in_tree=False, type_id="Part::Feature")
        self.body = Obj("Body", type_id="PartDesign::Body")
        self.merge = Obj("ExtrudeMerge", "ExtrudeFollower", in_tree=False)
        self.earlier = Obj("ExtrudeFollower", "ExtrudeFollower", in_tree=False)
        self.body.Tip = self.merge
        self.merge.InList = [self.body]
        self.earlier.InList = [self.body]
        self.plain = Obj("Extrude")
        self.doc = Doc([self.section, self.body, self.merge, self.earlier, self.plain])

    def test_a_helper_is_one(self):
        self.assertTrue(self.hh.is_hidden_helper(self.section))
        self.assertFalse(self.hh.is_hidden_helper(self.plain))  # (no role, in the browser)

    def test_a_body_end_is_not_one(self):
        self.assertFalse(self.hh.is_hidden_helper(self.merge))  # the joined body's end
        self.assertTrue(self.hh.is_hidden_helper(self.earlier))  # an earlier hidden step

    def test_reopened_the_body_still_shows(self):
        self.assertEqual(self.hh.hide_again(self.doc), 2)
        self.assertFalse(self.section.ViewObject.Visibility)
        self.assertFalse(self.earlier.ViewObject.Visibility)
        self.assertTrue(self.merge.ViewObject.Visibility and self.merge.Visibility)
        self.assertEqual(self.hh.hide_again(self.doc), 0)


if __name__ == "__main__":
    unittest.main()
