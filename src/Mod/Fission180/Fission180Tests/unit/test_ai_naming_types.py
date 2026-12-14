# SPDX-License-Identifier: LGPL-2.1-or-later
"""naming.snapshot / made_since find the bodies and sketches with FreeCAD's own type filter
(findObjects) instead of reading every object's type (sweep S02-09): the same objects as the
scan (_kind), a type FreeCAD has not loaded asks nothing (findObjects would load its module),
and without the filter the scan is used. Runs without FreeCAD (a stand-in FreeCAD module)."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180.ai import naming  # noqa: E402

# type -> its base types (what isDerivedFrom answers)
BASES = {
    "PartDesign::Body": {"PartDesign::Body"},
    "PartDesign::SubShapeBinderBody": {"PartDesign::SubShapeBinderBody", "PartDesign::Body"},
    "Sketcher::SketchObject": {"Sketcher::SketchObject"},
    "Sketcher::SketchObjectPython": {"Sketcher::SketchObjectPython", "Sketcher::SketchObject"},
    "PartDesign::Pad": {"PartDesign::Pad"},
}


class Obj:
    def __init__(self, name, type_id, ident):
        self.Name, self.Label, self.TypeId, self.ID = name, name, type_id, ident

    def isDerivedFrom(self, type_id):
        return type_id in BASES[self.TypeId]


class Doc:
    def __init__(self, objects, filter_too=True):
        self.Objects = objects
        self.asked = []
        if not filter_too:
            self.findObjects = None

    def findObjects(self, type_id):
        self.asked.append(type_id)
        return [o for o in self.Objects if o.isDerivedFrom(type_id)]


def fake_freecad(loaded):
    class TypeId:
        def __init__(self, name):
            self.name = name

        @staticmethod
        def fromName(name):
            return TypeId(name)

        def isBad(self):
            return self.name not in loaded

    module = types.ModuleType("FreeCAD")
    module.Base = types.SimpleNamespace(TypeId=TypeId)
    return module


class NamedKinds(unittest.TestCase):
    def setUp(self):
        self._saved = sys.modules.get("FreeCAD")

    def tearDown(self):
        if self._saved is None:
            sys.modules.pop("FreeCAD", None)
        else:
            sys.modules["FreeCAD"] = self._saved

    def objects(self):
        return [
            Obj("Pad", "PartDesign::Pad", 7),
            Obj("Sketch001", "Sketcher::SketchObjectPython", 5),
            Obj("Binder", "PartDesign::SubShapeBinderBody", 4),
            Obj("Body", "PartDesign::Body", 1),
            Obj("Sketch", "Sketcher::SketchObject", 2),
        ]

    def scan(self, objects):
        return {o.Name for o in objects if naming._kind(o)}

    def test_same_objects_as_reading_every_type(self):
        sys.modules["FreeCAD"] = fake_freecad(set(BASES))
        objects = self.objects()
        doc = Doc(objects)
        self.assertEqual(naming.snapshot(doc), self.scan(objects))
        self.assertEqual(naming.snapshot(doc), {"Body", "Sketch", "Sketch001"})
        made = naming.made_since(doc, {"Body"})
        self.assertEqual([o.Name for o in made], ["Sketch", "Sketch001"])  # oldest first
        self.assertTrue(doc.asked)

    def test_a_type_not_loaded_is_not_asked_for(self):
        sys.modules["FreeCAD"] = fake_freecad({"Sketcher::SketchObject"})
        objects = [Obj("Sketch", "Sketcher::SketchObject", 1)]
        doc = Doc(objects)
        self.assertEqual(naming.snapshot(doc), {"Sketch"})
        self.assertEqual(doc.asked, ["Sketcher::SketchObject"])

    def test_without_the_filter_every_object_is_read(self):
        sys.modules["FreeCAD"] = fake_freecad(set(BASES))
        objects = self.objects()
        doc = Doc(objects, filter_too=False)
        self.assertEqual(naming.snapshot(doc), self.scan(objects))


if __name__ == "__main__":
    unittest.main()
