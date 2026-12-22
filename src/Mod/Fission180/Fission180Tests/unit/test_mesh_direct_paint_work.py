# SPDX-License-Identifier: LGPL-2.1-or-later
"""Direct Edit's paint brush reads the body's mesh once, not once per mouse move, and never sums
its area to see whether it changed (S08-04: a move did that 3 or 4 times). A Move applied on the
way (the mesh changes) is read again, and draw_marks then shows the new mesh. Runs with a fake
FreeCAD and Qt (no window)."""

import os
import sys
import types
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
from test_smoke_fake_freecad import (  # noqa: E402
    FakeParams,
    _anything_module,
    _purge_fission180,
)


class FakeMesh:
    """A step's Mesh: counts how often its area is summed."""

    def __init__(self, tag):
        self.tag, self.area_reads = tag, 0
        self.CountFacets, self.CountPoints = 4, 4
        self.BoundBox = types.SimpleNamespace(ZMax=1.0)

    @property
    def Area(self):
        self.area_reads += 1
        return 10.0 if self.tag == "before" else 12.0


class PaintWork(unittest.TestCase):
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
        fc.ActiveDocument = None
        fc.__getattr__ = lambda name: (lambda *a, **k: None)
        gui = types.ModuleType("FreeCADGui")
        _purge_fission180()
        sys.modules.update({"FreeCAD": fc, "FreeCADGui": gui, "PySide": _anything_module("PySide")})
        for sub in ("QtCore", "QtGui", "QtWidgets"):
            sys.modules["PySide"].__dict__[sub] = _anything_module("PySide." + sub)
            sys.modules["PySide." + sub] = sys.modules["PySide"].__dict__[sub]
        from fission180 import mesh_direct_ui as ui

        self.ui = ui
        self.reads = []

        class Near:
            """What mesh_near reads of a body."""

            def __init__(near, tag):
                near.made_from, near.faces = tag, [(0, 1, 2)] * 4

            def around(near, seed, radius):
                return np.array([seed, seed + 1])

        def read(step):
            self.reads.append(step.Mesh.tag)
            return Near(step.Mesh.tag)

        ui.mesh_near._read = read
        ui.mesh_near._place = lambda step: ()
        ui.mesh.mesh_stamp = lambda step: step.Mesh.tag
        ui.mesh.groups_stamp = lambda step: 0
        ui._view_for = lambda gl: None
        panel = ui.DirectEditPanel.__new__(ui.DirectEditPanel)
        panel.step = types.SimpleNamespace(
            Mesh=FakeMesh("before"), FaceGroups=[], Name="Step",
            Document=types.SimpleNamespace(Name="Doc"),
        )
        panel._move_on = False
        panel.selected = ui.Faces()
        panel.brush = types.SimpleNamespace(value=lambda: 1.0)
        panel.back_faces = types.SimpleNamespace(isChecked=lambda: True)
        panel.select_filter = types.SimpleNamespace(currentText=lambda: "Face Groups")
        panel.faces_field = types.SimpleNamespace(set_text=lambda text: None)
        panel.view = object()
        self.shown_marks = []
        panel.marks = types.SimpleNamespace(
            show=lambda near, selected: self.shown_marks.append((near.made_from, list(selected)))
        )
        panel._facet_under = lambda gl, pos: 0 if panel.work() is not None else None
        self.panel = panel

    def tearDown(self):
        # every module as it was before (the fission180 modules other tests imported too:
        # importing them again would give those tests' classes a second copy)
        for name in list(sys.modules):
            if name not in self._saved_modules:
                del sys.modules[name]
        sys.modules.update(self._saved_modules)

    def test_the_mesh_is_read_once_for_all_moves(self):
        for _move in range(5):
            self.assertTrue(self.panel.paint_at(None, None, False))
        self.assertEqual(self.reads, ["before"])
        self.assertEqual(self.panel.step.Mesh.area_reads, 0)
        # (nothing new after the first move: the marks are not drawn again)
        self.assertEqual(self.shown_marks, [("before", [0, 1])])

    def test_a_move_applied_on_the_way_is_read_again(self):
        panel = self.panel
        panel._move_on = True

        def commit_move():  # (Apply Move: the step's mesh changes)
            panel._move_on = False
            panel.step.Mesh = FakeMesh("after")

        panel.commit_move = commit_move
        panel.paint_at(None, None, False)
        self.assertEqual(self.reads, ["before", "after"])
        self.assertEqual(self.shown_marks, [("after", [0, 1])])


if __name__ == "__main__":
    unittest.main()
