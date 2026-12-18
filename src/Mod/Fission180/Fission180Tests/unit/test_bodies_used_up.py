# SPDX-License-Identifier: LGPL-2.1-or-later
"""Bodies a step uses up (a Combine without Keep Tools) are not in the design, as in Fusion
(known issue "Combine leaves the bodies it used up in the browser, hidden"):
fission180/bodies.py unlisted, present_bodies, solid_bodies, keep_hidden and pause. Stand-in
objects and a stand-in FreeCAD module (no window, no FreeCAD needed); the same rules in real
FreeCAD: test_combine_used_up_freecad.py, and with real clicks: the scenario
combine_used_up_browser."""

import importlib
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

BODY = "PartDesign::Body"
KIND = "TestCombine"  # a Combine stand-in, registered in bodies.CONSUMERS
_SAVED = {}


def setUpModule():
    for name in ("FreeCAD", "fission180.bodies", "fission180.body_visibility", "fission180.components"):
        _SAVED[name] = sys.modules.pop(name, None)
    fake = types.ModuleType("FreeCAD")
    fake.GuiUp = False
    sys.modules["FreeCAD"] = fake


def tearDownModule():
    for name, module in _SAVED.items():
        if module is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module
    package = sys.modules.get("fission180")
    for short in ("bodies", "body_visibility", "components"):  # the package's attributes as they were
        module = _SAVED.get("fission180." + short)
        if package is not None:
            if module is None:
                package.__dict__.pop(short, None)
            else:
                setattr(package, short, module)


class Shape:
    def __init__(self, solid=True):
        self.Solids = [object()] if solid else []

    def isNull(self):
        return not self.Solids


class Obj:
    def __init__(self, name, ident, type_id="PartDesign::Feature", kind=""):
        self.Name, self.Label, self.ID, self.TypeId = name, name, ident, type_id
        self.Document = None
        self.Visibility = True
        self.ViewObject = None
        self.Fission180Type = kind
        self.parent = None
        self.uses = []
        self.Shape = Shape()

    def isAttachedToDocument(self):
        return True

    def getParentGeoFeatureGroup(self):
        return self.parent


class Body(Obj):
    def __init__(self, name, ident):
        super().__init__(name, ident, BODY)
        self.Group = []
        self.Tip = None

    def add(self, obj, tip=True):
        obj.parent = self
        self.Group.append(obj)
        if tip:
            self.Tip = obj
        return obj


class Doc:
    Name = "UsedUp"

    def __init__(self):
        self.Objects = []

    def findObjects(self, type_id):
        return [o for o in self.Objects if o.TypeId == type_id]

    def getObject(self, name):
        return next((o for o in self.Objects if o.Name == name), None)

    def attach(self, objects):
        self.Objects = list(objects)
        for obj in self.Objects:
            obj.Document = self


class UsedUp(unittest.TestCase):
    def setUp(self):
        self.bodies = importlib.import_module("fission180.bodies")
        self.bodies.CONSUMERS[KIND] = lambda step: list(step.uses)
        self.doc = doc = Doc()
        self.b1, self.b2, self.b3 = Body("Body1", 1), Body("Body2", 2), Body("Body3", 3)
        self.box1 = self.b1.add(Obj("Box1", 4))
        self.box2 = self.b2.add(Obj("Box2", 5))
        self.box3 = self.b3.add(Obj("Box3", 6))
        self.combine = self.b1.add(Obj("Combine", 7, kind=KIND))
        self.combine.uses = [self.b2]
        doc.attach([self.b1, self.b2, self.b3, self.box1, self.box2, self.box3, self.combine])

    def tearDown(self):
        self.bodies.CONSUMERS.pop(KIND, None)
        self.bodies.resume(self.doc)

    def names(self, found):
        return [b.Name for b in found]

    def test_a_used_up_body_is_not_in_the_design(self):
        b = self.bodies
        self.assertEqual(b.unlisted(self.doc), {"Body2"})
        self.assertEqual(self.names(b.present_bodies(self.doc)), ["Body1", "Body3"])
        self.assertEqual(self.names(b.solid_bodies(self.doc)), ["Body1", "Body3"])
        # every body is still in the file: the Combine links its step (Ctrl+Z, edits)
        self.assertEqual(self.names(b.list_bodies(self.doc)), ["Body1", "Body2", "Body3"])

    def test_back_when_the_combine_is_not_part_of_the_design(self):
        b = self.bodies
        self.b1.Tip = self.box1  # the history marker before the Combine
        self.assertEqual(b.unlisted(self.doc), set())
        self.assertEqual(self.names(b.solid_bodies(self.doc)), ["Body1", "Body2", "Body3"])
        self.b1.Tip = self.combine
        self.combine.Fission180Suppressed = True
        self.assertEqual(self.names(b.present_bodies(self.doc)), ["Body1", "Body2", "Body3"])
        self.combine.Fission180Suppressed = False
        self.combine.uses = []  # Keep Tools
        self.assertEqual(self.names(b.present_bodies(self.doc)), ["Body1", "Body2", "Body3"])

    def test_a_dialog_keeps_only_its_own_tools_listed(self):
        b = self.bodies
        b.pause(self.doc, own=lambda: [self.combine])  # the Combine edited
        self.assertEqual(b.unlisted(self.doc), set())
        b.pause(self.doc, own=lambda: [self.box3])  # another body tool (it was all of them)
        self.assertEqual(b.unlisted(self.doc), {"Body2"})
        b.pause(self.doc)  # a dialog that names no steps
        self.assertEqual(b.unlisted(self.doc), {"Body2"})

        def broken():
            raise AttributeError("not made yet")

        b.pause(self.doc, own=broken)  # (asked before the dialog has its steps)
        self.assertEqual(b.unlisted(self.doc), {"Body2"})
        b.resume(self.doc)
        self.assertEqual(b.unlisted(self.doc), {"Body2"})
        self.assertNotIn(self.doc.Name, b._OWN)

    def test_shown_again_it_is_hidden(self):
        b = self.bodies
        self.assertEqual(b.keep_hidden(self.doc), ["Body2"])  # (shown: Show All)
        self.assertFalse(self.b2.Visibility)
        self.assertEqual(b.keep_hidden(self.doc), [])
        self.assertTrue(self.b1.Visibility and self.b3.Visibility)

    def test_its_sketch_stays_shown(self):
        b = self.bodies
        sketch = self.b2.add(Obj("Sketch2", 8, "Sketcher::SketchObject"), tip=False)
        self.doc.Objects.append(sketch)
        self.assertEqual(b.keep_hidden(self.doc), ["Body2"])
        self.assertTrue(self.b2.Visibility and sketch.Visibility)  # Fusion keeps the sketch
        self.assertFalse(self.box2.Visibility)  # the solid goes

    def test_nothing_is_hidden_while_a_dialog_shows_it(self):
        b = self.bodies
        b.pause(self.doc, own=lambda: [self.combine])
        self.assertEqual(b.keep_hidden(self.doc), [])
        self.assertTrue(self.b2.Visibility)

    def test_a_copy_of_the_component_has_no_used_up_body_either(self):
        b = self.bodies
        made = []
        for source, ident in ((self.b1, 20), (self.b2, 22)):  # Paste New of their component
            feature = Obj("Copy%d" % ident, ident, "Part::FeaturePython", kind="InstanceCopy")
            feature.Source = source
            body = Body("CopyBody%d" % ident, ident + 1)
            body.BaseFeature = feature
            feature.InList = [body]
            self.doc.Objects += [feature, body]
            made.append(body)
        self.assertEqual(b.unlisted(self.doc), {"Body2", "CopyBody22"})
        self.assertEqual(self.names(b.present_bodies(self.doc)), ["Body1", "Body3", "CopyBody20"])
        self.b1.Tip = self.box1  # rolled back: both Body2s are back
        self.assertEqual(b.unlisted(self.doc), set())

    def test_a_used_up_body_is_found_only_to_edit_its_combine(self):
        b = self.bodies
        self.combine.Label = "Combine 1"
        found, why = b.named(self.doc, "Body2")
        self.assertEqual(found, [])
        self.assertIn("Combine 1 used it up", why)
        self.assertEqual(b.named(self.doc, "Body2", editing=self.combine)[0], [self.b2])
        self.assertEqual(b.named(self.doc, "Body3")[0], [self.b3])
        other = self.b3.add(Obj("Combine2", 9, kind=KIND))  # a second Combine uses Body1 up
        other.uses = [self.b1]
        self.doc.Objects.append(other)
        self.assertEqual(b.named(self.doc, "Body1", editing=self.combine)[0], [])
        self.assertEqual(b.named(self.doc, "Body1", editing=other)[0], [self.b1])
        self.assertIs(b.used_up_by(self.b2), self.combine)
        self.assertIsNone(b.used_up_by(self.b3))

    def test_a_body_hidden_by_hand_is_left_alone(self):
        b = self.bodies
        self.b3.Visibility = False
        self.combine.uses = []
        self.assertEqual(b.keep_hidden(self.doc), [])
        self.assertFalse(self.b3.Visibility)
        self.assertTrue(self.b2.Visibility)


if __name__ == "__main__":
    unittest.main()
