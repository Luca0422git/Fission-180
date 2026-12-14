# SPDX-License-Identifier: LGPL-2.1-or-later
"""view_fit.has_content: Fit asks only whether the design shows anything, so it stops at the
first shown object with a box instead of measuring every object (efficiency sweep S16-08:
17 ms per Fit with 120 parts). It must give the same answer as content_box(doc).isValid()
with the same filters. Stand-in FreeCAD objects, no FreeCAD needed."""

import importlib
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


class FakeBox:
    """App.BoundBox: invalid when empty, grows with add(point)."""

    def __init__(self, *corners):
        self.points = []
        if len(corners) == 6:
            self.points = [corners[:3], corners[3:]]

    def add(self, point):
        self.points.append(tuple(point))

    def isValid(self):
        return bool(self.points)

    def _axis(self, i, pick):
        return pick(p[i] for p in self.points)

    XMin = property(lambda self: self._axis(0, min))
    XMax = property(lambda self: self._axis(0, max))
    YMin = property(lambda self: self._axis(1, min))
    YMax = property(lambda self: self._axis(1, max))
    ZMin = property(lambda self: self._axis(2, min))
    ZMax = property(lambda self: self._axis(2, max))


class FakeObj:
    def __init__(self, name, type_id="Part::Feature", parent=None, shown=True, box=None):
        self.Name = name
        self.TypeId = type_id
        self.parent = parent
        self.shown = shown
        self.box = box if box is not None else FakeBox()

    def isDerivedFrom(self, type_id):
        return self.TypeId == type_id

    def getParentGeoFeatureGroup(self):
        return self.parent


class Broken(FakeObj):
    @property
    def TypeId(self):
        raise RuntimeError("deleted object")

    @TypeId.setter
    def TypeId(self, value):
        pass


class HasContent(unittest.TestCase):
    NAMES = ("FreeCAD", "FreeCADGui", "fission180.view_fit")

    def setUp(self):
        self._saved = {name: sys.modules.get(name) for name in self.NAMES}
        app = types.ModuleType("FreeCAD")
        app.BoundBox = FakeBox
        app.Vector = lambda x, y, z: (x, y, z)
        sys.modules["FreeCAD"] = app
        sys.modules["FreeCADGui"] = types.ModuleType("FreeCADGui")
        sys.modules.pop("fission180.view_fit", None)
        view_fit = importlib.import_module("fission180.view_fit")  # fresh, with the stand-ins

        self.vf = view_fit
        self.measured = []

        def object_box(obj):
            self.measured.append(obj.Name)
            return obj.box

        view_fit.object_box = object_box
        view_fit._shows = lambda obj: obj.shown

    def tearDown(self):
        for name, module in self._saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        package = sys.modules.get("fission180")
        if package is not None:
            if "fission180.view_fit" in sys.modules:
                package.view_fit = sys.modules["fission180.view_fit"]
            elif hasattr(package, "view_fit"):
                del package.view_fit

    def doc(self, objs):
        return types.SimpleNamespace(Objects=objs)

    def same(self, objs):
        doc = self.doc(objs)
        old = self.vf.content_box(doc).isValid()
        self.measured.clear()
        new = self.vf.has_content(doc)
        self.assertEqual(new, old)
        return new

    def test_no_design_and_empty_design(self):
        self.assertFalse(self.vf.has_content(None))
        self.assertFalse(self.same([]))

    def test_same_answer_as_the_union_of_boxes(self):
        box = FakeBox(0, 0, 0, 1, 1, 1)
        body = FakeObj("Body", "PartDesign::Body")
        cases = [
            [FakeObj("Empty")],
            [FakeObj("Hidden", shown=False, box=box)],
            [FakeObj("X_Axis", "App::Line", box=box), FakeObj("Origin", "App::Origin", box=box)],
            [
                FakeObj("Comp", "App::Part", box=box),
                FakeObj("Group", "App::DocumentObjectGroup", box=box),
            ],
            [FakeObj("Pad", "PartDesign::Pad", parent=body, box=box)],
            [FakeObj("Sketch", "Sketcher::SketchObject", parent=body, box=box)],
            [FakeObj("Empty"), FakeObj("Shown", box=box)],
            [Broken("Gone", box=box), FakeObj("Shown", box=box)],
            [Broken("Gone", box=box)],
        ]
        answers = [self.same(objs) for objs in cases]
        self.assertEqual(answers, [False, False, False, False, False, True, True, True, False])

    def test_stops_at_the_first_shown_box(self):
        box = FakeBox(0, 0, 0, 1, 1, 1)
        objs = [FakeObj("Empty"), FakeObj("First", box=box)]
        objs += [FakeObj("Part%d" % i, box=FakeBox(i, 0, 0, i + 1, 1, 1)) for i in range(50)]
        self.assertTrue(self.vf.has_content(self.doc(objs)))
        self.assertEqual(self.measured, ["Empty", "First"])

    def test_content_box_unchanged(self):
        objs = [
            FakeObj("A", box=FakeBox(0, 0, 0, 1, 2, 3)),
            FakeObj("Hidden", shown=False, box=FakeBox(-50, -50, -50, 50, 50, 50)),
            FakeObj("B", box=FakeBox(-1, 5, 0, 0, 6, 1)),
        ]
        total = self.vf.content_box(self.doc(objs))
        self.assertEqual(
            (total.XMin, total.YMin, total.ZMin, total.XMax, total.YMax, total.ZMax),
            (-1, 0, 0, 1, 6, 3),
        )


if __name__ == "__main__":
    unittest.main()
