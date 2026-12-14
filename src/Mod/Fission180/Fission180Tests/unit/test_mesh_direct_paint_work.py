# SPDX-License-Identifier: LGPL-2.1-or-later
"""Direct Edit's paint brush reads the body's mesh once per mouse move (S08-04): each read
of DirectEditPanel.work() sums the area of every facet for its stamp, and a move read it 3
or 4 times. A Move applied on the way (the mesh changes) is still read again, and draw_marks
then shows the new mesh, as before. Runs with a fake FreeCAD and Qt (no window)."""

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
        ui.mesh.global_mesh = lambda step: ("shown", step.Mesh.tag)
        ui.mesh.edit_state = lambda shown, groups: types.SimpleNamespace(
            points=[(0, 0, 0)] * 4, facets=[(0, 1, 2)] * 4, groups=[0] * 4, made_from=shown[1]
        )
        ui.core.facet_neighbours = lambda facets: {}
        ui.core.facets_near = lambda points, facets, seed, radius, near: [seed, seed + 1]
        ui._view_for = lambda gl: None
        panel = ui.DirectEditPanel.__new__(ui.DirectEditPanel)
        panel.step = types.SimpleNamespace(Mesh=FakeMesh("before"), FaceGroups=[])
        panel._work = None
        panel._hold_work = False
        panel._move_on = False
        panel.selected = []
        panel.brush = types.SimpleNamespace(value=lambda: 1.0)
        panel.back_faces = types.SimpleNamespace(isChecked=lambda: True)
        panel.select_filter = types.SimpleNamespace(currentText=lambda: "Face Groups")
        panel.faces_field = types.SimpleNamespace(set_text=lambda text: None)
        panel.view = object()
        self.shown_marks = []
        panel.marks = types.SimpleNamespace(
            show=lambda points, facets, selected: self.shown_marks.append(list(selected))
        )
        self.seen_work = []

        def facet_under(gl, pos, work=None):
            work = panel.work() if work is None else work
            self.seen_work.append(work[0].made_from)
            return 0

        panel._facet_under = facet_under
        ui.ec.expand_to_groups = lambda groups, found: list(found)
        self.panel = panel

    def tearDown(self):
        # every module as it was before (the fission180 modules other tests imported too:
        # importing them again would give those tests' classes a second copy)
        for name in list(sys.modules):
            if name not in self._saved_modules:
                del sys.modules[name]
        sys.modules.update(self._saved_modules)

    def test_one_area_sum_per_move(self):
        mesh = self.panel.step.Mesh
        self.assertTrue(self.panel.paint_at(None, None, False))
        # (before: _facet_under, paint_at, _take with Face Groups and draw_marks: 4)
        self.assertEqual(mesh.area_reads, 1)
        self.assertEqual(self.shown_marks, [[0, 1]])
        self.assertFalse(self.panel._hold_work)
        self.assertTrue(self.panel.paint_at(None, None, False))
        self.assertEqual(mesh.area_reads, 2)  # the next move reads it again

    def test_a_move_applied_on_the_way_is_read_again(self):
        panel = self.panel
        panel._move_on = True

        def commit_move():  # (Apply Move: the step's mesh changes, _work is dropped)
            panel._move_on = False
            panel.step.Mesh = FakeMesh("after")
            panel._work = None

        panel.commit_move = commit_move
        panel.paint_at(None, None, False)
        self.assertEqual(self.seen_work, ["before"])
        self.assertEqual(panel._work[1].made_from, "after")
        self.assertEqual(panel.step.Mesh.area_reads, 1)

    def test_the_hold_ends_when_the_move_fails(self):
        def broken(gl, pos, work=None):
            raise RuntimeError("no view")

        self.panel._facet_under = broken
        with self.assertRaises(RuntimeError):
            self.panel.paint_at(None, None, False)
        self.assertFalse(self.panel._hold_work)


if __name__ == "__main__":
    unittest.main()
