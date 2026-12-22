# SPDX-License-Identifier: LGPL-2.1-or-later
"""edit_step's "No change" check measures the step's own shape only when it has to
(efficiency sweep S01-03): its Volume and Area (about 0.8 s on a 3,000-face part, before and
after every edit) are worked out only when the options, formulas and solids are all the
same, and faces and edges are counted, not listed. The decision must be the one the old
check made, also when a measure fails (that side's shape then counts as None). Stand-in
shapes, no FreeCAD needed."""

import importlib
import os
import random
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


class Box:
    def __init__(self, values):
        self.XMin, self.YMin, self.ZMin, self.XMax, self.YMax, self.ZMax = values


class Shape:
    measured = 0

    def __init__(
        self, volume=1.0, area=2.0, length=3.0, faces=6, edges=12, box=(0, 0, 0, 1, 1, 1), fails=()
    ):
        self.values = dict(Volume=volume, Area=area, Length=length)
        self.faces, self.edges, self.box, self.fails = faces, edges, box, set(fails)

    def _get(self, name):
        if name in self.fails:
            raise RuntimeError("shape is invalid")
        return self.values[name]

    @property
    def Volume(self):
        Shape.measured += 1
        return self._get("Volume")

    @property
    def Area(self):
        Shape.measured += 1
        return self._get("Area")

    @property
    def Length(self):
        return self._get("Length")

    @property
    def BoundBox(self):
        if "BoundBox" in self.fails:
            raise RuntimeError("no box")
        return Box(self.box)

    @property
    def Faces(self):
        return [None] * self.faces

    @property
    def Edges(self):
        return [None] * self.edges

    def countSubElements(self, kind):
        return {"Face": self.faces, "Edge": self.edges}[kind]


class Obj:
    def __init__(self, shape, formulas):
        self.Shape = shape
        self.ExpressionEngine = formulas


def old_edit_state(t, doc, obj, kind):
    """_edit_state as it was before (everything measured at once)."""
    try:
        definition = t.json_result(t._read(obj, kind))["text"] if kind else None
    except Exception:
        definition = None
    try:
        shape = obj.Shape
        box = shape.BoundBox
        own = (
            round(shape.Volume, 6),
            round(shape.Area, 6),
            round(shape.Length, 6),
            len(shape.Faces),
            len(shape.Edges),
            tuple(
                round(v, 6) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
            ),
        )
    except Exception:
        own = None
    try:
        formulas = sorted(obj.ExpressionEngine)
    except Exception:
        formulas = None
    return definition, own, formulas, t.executor.shape_signature(doc)


def _sync_package():
    """Point the fission180 package's submodule names at what sys.modules holds again."""
    for package_name in ("fission180", "fission180.ai", "fission180.ai.actions"):
        package = sys.modules.get(package_name)
        if package is None:
            continue
        for name, value in list(vars(package).items()):
            if isinstance(value, types.ModuleType) and value.__name__ == package_name + "." + name:
                current = sys.modules.get(value.__name__)
                if current is None:
                    delattr(package, name)
                elif current is not value:
                    setattr(package, name, current)


class EditState(unittest.TestCase):
    def setUp(self):
        self._saved = {
            name: sys.modules.get(name)
            for name in ("FreeCAD", "fission180.ai.actions.timeline_actions")
        }
        self._before = set(sys.modules)
        if self._saved["FreeCAD"] is None:
            app = types.ModuleType("FreeCAD")
            app.__getattr__ = lambda name: (lambda *a, **k: None)
            sys.modules["FreeCAD"] = app
        sys.modules.pop("fission180.ai.actions.timeline_actions", None)
        t = importlib.import_module("fission180.ai.actions.timeline_actions")
        self.t = t
        self.definitions = {}
        self.signatures = {}
        t._read = lambda obj, kind: self.definitions[id(obj)]
        t.json_result = lambda value: {"text": value}
        self._signature = t.executor.shape_signature
        t.executor.shape_signature = lambda doc: self.signatures[doc]

    def tearDown(self):
        self.t.executor.shape_signature = self._signature
        for name in set(sys.modules) - self._before:
            # (ours only: numpy, for one, cannot be loaded twice in one process)
            if name.split(".")[0] == "fission180":
                del sys.modules[name]
        for name, module in self._saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        _sync_package()

    def state_pair(self, obj, doc, before, after, make):
        """(state before, state after) the edit, made with `make`."""
        self.definitions[id(obj)], obj.Shape, obj.ExpressionEngine = (
            before["definition"],
            before["shape"],
            before["formulas"],
        )
        self.signatures[doc] = before["signature"]
        first = (
            make(self.t, doc, obj, "extrude")
            if make is old_edit_state
            else make(doc, obj, "extrude")
        )
        self.definitions[id(obj)], obj.Shape, obj.ExpressionEngine = (
            after["definition"],
            after["shape"],
            after["formulas"],
        )
        self.signatures[doc] = after["signature"]
        second = (
            make(self.t, doc, obj, "extrude")
            if make is old_edit_state
            else make(doc, obj, "extrude")
        )
        return first, second

    def test_same_decisions_as_before(self):
        rnd = random.Random(3)
        decisions = {True: 0, False: 0}
        for case in range(600):
            sides = []
            for _side in range(2):
                fails = set(
                    rnd.sample(
                        ("Volume", "Area", "Length", "BoundBox"), rnd.choice((0, 0, 0, 1, 2))
                    )
                )
                shape = Shape(
                    volume=rnd.choice((1.0, 1.0000001, 2.0)),
                    area=rnd.choice((2.0, 2.5)),
                    length=rnd.choice((3.0, 3.0)),
                    faces=rnd.choice((6, 6, 7)),
                    edges=12,
                    box=rnd.choice(((0, 0, 0, 1, 1, 1), (0, 0, 0, 1, 1, 1), (0, 0, 0, 2, 1, 1))),
                    fails=fails,
                )
                sides.append(
                    {
                        "definition": rnd.choice(("a", "a", "b")),
                        "formulas": rnd.choice(([], [], [("Length", "2*x")])),
                        "signature": rnd.choice(("s", "s", "t")),
                        "shape": shape,
                    }
                )
            obj, doc = Obj(None, []), "Doc%d" % case
            old = self.state_pair(obj, doc, sides[0], sides[1], old_edit_state)
            new = self.state_pair(obj, doc, sides[0], sides[1], self.t._edit_state)
            want = old[0] == old[1]
            self.assertEqual(new[1] == new[0], want, case)
            self.assertEqual(new[0] != new[1], not want, case)
            decisions[want] += 1
        self.assertGreater(decisions[True], 20)
        self.assertGreater(decisions[False], 20)

    def test_changed_options_measure_no_volume(self):
        same = Shape()
        obj, doc = Obj(None, []), "Doc"
        before = {"definition": "Distance 10", "formulas": [], "signature": "s", "shape": same}
        after = dict(before, definition="Distance 12", shape=Shape(volume=1.2))
        Shape.measured = 0
        first, second = self.state_pair(obj, doc, before, after, self.t._edit_state)
        self.assertFalse(second == first)
        self.assertEqual(Shape.measured, 0)
        # all else equal: both shapes are measured, once each
        after = dict(before, shape=Shape())
        first, second = self.state_pair(obj, doc, before, after, self.t._edit_state)
        self.assertTrue(second == first)
        self.assertEqual(Shape.measured, 4)


if __name__ == "__main__":
    unittest.main()
