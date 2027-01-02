# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI chat panel's 50 ms timer (S02-11) runs only while a worker thread runs or the
queues hold something: it does not start with the panel, a send or a model list starts it,
everything the worker handed over (a late "done", a tool call, the models) is still taken,
and it stops once all is done. Runs with a fake FreeCAD and Qt (no window)."""

import os
import queue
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


class FakeTimer:
    def __init__(self):
        self.active = False

    def isActive(self):
        return self.active

    def start(self):
        self.active = True

    def stop(self):
        self.active = False


class FakeThread:
    def __init__(self, alive=True):
        self.alive = alive

    def is_alive(self):
        return self.alive


class ChatTimer(unittest.TestCase):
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
        fc.getUserAppDataDir = lambda: "/nonexistent"
        gui = types.ModuleType("FreeCADGui")
        gui.ActiveDocument = None
        _purge_fission180()
        sys.modules.update({"FreeCAD": fc, "FreeCADGui": gui, "PySide": _anything_module("PySide")})
        for sub in ("QtCore", "QtGui", "QtWidgets"):
            sys.modules["PySide"].__dict__[sub] = _anything_module("PySide." + sub)
            sys.modules["PySide." + sub] = sys.modules["PySide"].__dict__[sub]
        from fission180.ai import chat_ui

        self.chat_ui = chat_ui
        # A panel without its widgets: only what the timer's work reads
        panel = chat_ui.ChatPanel.__new__(chat_ui.ChatPanel)
        panel.events, panel.calls = queue.Queue(), queue.Queue()
        panel.worker = panel._models_thread = None
        panel._live, panel._turn_shown = None, False
        panel.timer = FakeTimer()
        self.shown = []
        panel.say = lambda who, text, colour=None: self.shown.append((who, text))
        panel._models = lambda found: self.shown.append(("models", found))
        self.panel = panel

    def tearDown(self):
        # every module as it was before (the fission180 modules other tests imported too:
        # importing them again would give those tests' classes a second copy)
        for name in list(sys.modules):
            if name not in self._saved_modules:
                del sys.modules[name]
        sys.modules.update(self._saved_modules)

    def test_a_new_panel_does_not_start_it(self):
        started = []
        real = self.chat_ui.QtCore.QTimer

        class Timer(FakeTimer):
            def __init__(self, *args):
                super().__init__()
                started.append(self)

            def setInterval(self, ms):
                pass

            timeout = types.SimpleNamespace(connect=lambda fn: None)

        self.chat_ui.QtCore.QTimer = Timer
        panel = self.chat_ui.ChatPanel
        panel._restore = lambda self: None  # (the settings need real Qt widgets)
        try:
            panel()
        finally:
            self.chat_ui.QtCore.QTimer = real
            del panel._restore
        self.assertEqual(len(started), 1)
        self.assertFalse(started[0].active)

    def test_runs_while_the_worker_runs_and_takes_the_late_done(self):
        p = self.panel
        p.worker = FakeThread(alive=True)
        p._wake()
        self.assertTrue(p.timer.active)
        p._drain()  # nothing yet, the worker still runs
        self.assertTrue(p.timer.active)
        p.events.put(("error", {"text": "late"}))
        p.events.put(("done", {"ok": False, "reason": "max_tokens"}))
        p.worker.alive = False  # it ended right after handing them over
        p._drain()
        self.assertIn(("Fission 180:", "late"), self.shown)
        self.assertIn(("Fission 180:", "(The answer was cut off because it got too long.)"), self.shown)
        self.assertFalse(p.timer.active)

    def test_a_tool_call_is_run_before_it_stops(self):
        p = self.panel
        ran = []
        self.chat_ui.bridge.call = lambda name, args, from_chat=False: ran.append(name) or {
            "text": "ok"
        }
        job = {"name": "get_design", "args": {}, "done": __import__("threading").Event()}
        p.calls.put(job)
        p.worker = FakeThread(alive=False)
        p._wake()
        p._drain()
        self.assertEqual(ran, ["get_design"])
        self.assertTrue(job["done"].is_set())
        self.assertFalse(p.timer.active)

    def test_the_models_thread_keeps_it_running(self):
        p = self.panel
        p._models_thread = FakeThread(alive=True)
        p._wake()
        p._drain()
        self.assertTrue(p.timer.active)
        p.events.put(("models", {"models": ["m1"]}))
        p._models_thread.alive = False
        p._drain()
        self.assertIn(("models", ["m1"]), self.shown)
        self.assertFalse(p.timer.active)

    def test_more_than_one_tick_of_events_keeps_it_running(self):
        p = self.panel
        p.worker = FakeThread(alive=False)
        for _n in range(1500):
            p.events.put(("text_delta", {"text": ""}))
        p._wake()
        p._drain()  # 1,000 a tick: 500 still wait
        self.assertTrue(p.timer.active)
        p._drain()
        self.assertFalse(p.timer.active)


if __name__ == "__main__":
    unittest.main()
