# SPDX-License-Identifier: LGPL-2.1-or-later
"""After a recompute of a design with a drawing, drawing_ui.refresh_drawings looks at the
drawing at once, then again when TechDraw has drawn the views, once more after 1.5 s, and
the section depths after 3 s (S05-11). Several recomputes in a row (a dragged view) still
get their first look each, but only the newest one's later looks: an older one's are left
out. One recompute alone is looked at exactly as before. Runs with a fake FreeCAD and Qt and
a clock the test drives (no window, no waiting)."""

import contextlib
import heapq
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


class Clock:
    """_later's timers on a clock the test moves."""

    def __init__(self):
        self.now, self.seq, self.queue = 0, 0, []

    def later(self, fn, *args, ms=0):
        self.seq += 1
        heapq.heappush(self.queue, (self.now + ms, self.seq, fn, args))

    def run_until(self, when):
        while self.queue and self.queue[0][0] <= when:
            at, _seq, fn, args = heapq.heappop(self.queue)
            self.now = at
            fn(*args)
        self.now = when


class RefreshCoalesce(unittest.TestCase):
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
        doc = types.SimpleNamespace(Name="D", Restoring=False, Recomputing=False)
        fc.listDocuments = lambda: {"D": doc}
        fc.getDocument = lambda name: doc
        fc.GuiUp = True
        gui = types.ModuleType("FreeCADGui")
        _purge_fission180()
        sys.modules.update({"FreeCAD": fc, "FreeCADGui": gui, "PySide": _anything_module("PySide")})
        for sub in ("QtCore", "QtGui", "QtWidgets"):
            sys.modules["PySide"].__dict__[sub] = _anything_module("PySide." + sub)
            sys.modules["PySide." + sub] = sys.modules["PySide"].__dict__[sub]
        from fission180 import drawing_ui

        self.ui = ui = drawing_ui
        self.clock = Clock()
        ui._later = self.clock.later
        self.busy = False
        ui.hlr_busy = lambda: self.busy
        self.passes, self.depth_looks = [], []
        self.sections = []
        ui.drawing = types.SimpleNamespace(
            all_pages=lambda d: [types.SimpleNamespace(Document=doc, Name="Page", Label="Page")],
            refresh=lambda page: self.passes.append(self.clock.now),
            keep_aligned=lambda page: None,
            all_views=self.all_views,
            SECTION="TechDraw::DrawViewSection",
            refresh_depth=lambda view: None,
        )
        ui.apply_view_looks = lambda page: None
        ui.drawing_exploded = types.SimpleNamespace(STALE=set())
        ui.drawing_late.follows = lambda page: True  # (the sheet is in sight)
        ui.drawing_late.mark_kept = lambda doc: contextlib.nullcontext()

    def tearDown(self):
        # every module as it was before (the fission180 modules other tests imported too:
        # importing them again would give those tests' classes a second copy)
        for name in list(sys.modules):
            if name not in self._saved_modules:
                del sys.modules[name]
        sys.modules.update(self._saved_modules)

    def all_views(self, _page):
        if sys._getframe(1).f_code.co_name == "_watch_depth":
            self.depth_looks.append(self.clock.now)
        return self.sections

    def recompute(self):
        """What the observer does after a recompute: the first look 30 ms later."""
        self.clock.later(self.ui.refresh_drawings, "D", ms=30)

    def test_one_recompute_as_before(self):
        self.recompute()
        self.clock.run_until(20000)
        # the first look, the look once drawn (TechDraw idle at once), the late look
        self.assertEqual(self.passes, [30, 130, 1530])
        # a depth look 3 s after each of the two later looks (no section: no more)
        self.assertEqual(self.depth_looks, [3130, 4530])

    def test_one_recompute_with_a_section(self):
        doc = types.SimpleNamespace(Name="D")
        self.sections = [types.SimpleNamespace(TypeId="TechDraw::DrawViewSection", Document=doc, Name="Section")]
        self.recompute()
        self.clock.run_until(30000)
        self.assertEqual(self.passes, [30, 130, 1530])
        # two chains of looks at 3, 6 and 12 s, as before
        self.assertEqual(self.depth_looks, [3130, 4530, 6130, 7530, 12130, 13530])

    def test_one_recompute_waits_for_techdraw(self):
        self.busy = True
        self.recompute()
        self.clock.run_until(1000)
        self.assertEqual(self.passes, [30])
        self.busy = False
        self.clock.run_until(20000)
        self.assertEqual(self.passes, [30, 1030, 1530])

    def test_a_drag_keeps_every_first_look_and_the_last_ones_later_looks(self):
        self.busy = True  # TechDraw draws all along the drag
        for _n in range(20):  # 20 recomputes, 100 ms apart
            self.recompute()
            self.clock.run_until(self.clock.now + 100)
        last = self.clock.now - 100  # when the last recompute came
        self.busy = False
        self.clock.run_until(last + 30000)
        firsts = [last - 100 * k + 30 for k in range(19, -1, -1)]
        # every first look stays (the drawing follows the drag); of the later looks only
        # the last recompute's: once drawn, after 1.5 s, and its depth looks
        self.assertEqual(self.passes[:20], firsts)
        self.assertEqual(self.passes[20:], [last + 130, last + 1530])
        self.assertEqual(self.depth_looks, [last + 3130, last + 4530])

    def test_an_older_later_look_does_nothing(self):
        self.recompute()
        self.clock.run_until(50)
        self.recompute()
        self.clock.run_until(100)
        self.assertEqual(len(self.passes), 2)
        self.ui.refresh_drawings("D", False, 1)  # the first recompute's late look
        self.ui._watch_depth("D", 0, 1)
        self.assertEqual(len(self.passes), 2)
        self.assertEqual(self.depth_looks, [])


if __name__ == "__main__":
    unittest.main()
