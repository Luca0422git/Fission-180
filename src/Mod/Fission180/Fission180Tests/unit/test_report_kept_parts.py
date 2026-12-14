# SPDX-License-Identifier: LGPL-2.1-or-later
"""Report a Problem works out the computer's parts of a report once while its dialog is open
(S10-17): report_core.make is make_with + machine_parts (the same text), and report_ui.build,
given the dialog's kept dict, reads the crash log and redacts the log once per state of the crash
box, the same report at every key. Runs with a fake FreeCAD (no window)."""

import os
import random
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

from test_smoke_fake_freecad import _anything_module  # noqa: E402

HOME = "/home/luca"


def _parts(rng):
    log = [
        (
            "[Fission 180] opened %s/Documents/part%d.FCStd" % (HOME, i)
            if i % 3
            else "key sk-ant-%040d used by luca" % i
        )
        for i in range(rng.randint(0, 30))
    ]
    return {
        "version": "Fission 180 0.1.0-beta.4\nFreeCAD 1.1.4",
        "system": "Linux, %s/.config, Qt 6.8" % HOME,
        "diagnostics": "user luca, folder %s/Fission180\n" % HOME,
        "recent": log,
        "crash": ("s1", "%s/.local/crash-1.log" % HOME) if rng.random() < 0.7 else None,
    }


class KeptParts(unittest.TestCase):
    def setUp(self):
        self._saved = dict(sys.modules)
        fc = types.ModuleType("FreeCAD")
        fc.GuiUp = False
        fc.Console = types.SimpleNamespace(
            PrintMessage=lambda *a: None, PrintWarning=lambda *a: None, PrintError=lambda *a: None
        )
        gui = types.ModuleType("FreeCADGui")
        sys.modules.update({"FreeCAD": fc, "FreeCADGui": gui, "PySide": _anything_module("PySide")})
        for sub in ("QtCore", "QtGui", "QtWidgets"):
            sys.modules["PySide"].__dict__[sub] = _anything_module("PySide." + sub)
            sys.modules["PySide." + sub] = sys.modules["PySide"].__dict__[sub]
        for name in list(sys.modules):
            if name == "fission180" or name.startswith("fission180."):
                del sys.modules[name]
        sys.path.insert(0, ROOT)
        from fission180 import crashlog, report_core, report_ui

        self.core, self.ui = report_core, report_ui
        self.reads = []
        crashlog.tail = lambda path: self.reads.append(path) or (
            "Traceback in %s/.local/fission\nsk-ant-%040d" % (HOME, 7)
        )
        report_ui.IDENTITY = lambda: (HOME, "luca")

    def tearDown(self):
        sys.path.remove(ROOT)
        for name in list(sys.modules):
            if name not in self._saved:
                del sys.modules[name]
        sys.modules.update(self._saved)

    def test_make_is_make_with_machine_parts(self):
        rng = random.Random(2)
        for _ in range(50):
            p = _parts(rng)
            args = (p["version"], p["system"], p["diagnostics"], p["recent"])
            crash = (
                ("crash-1.log", "C:\\Users\\Luca\\x sk-ant-%040d" % 3) if p["crash"] else ("", "")
            )
            what = rng.choice(("", "It closed in %s/x" % HOME, "luca's key sk-ant-%040d" % 9))
            want = self.core.make(what, "it works", *args, *crash, HOME, "luca")
            machine = self.core.machine_parts(*args, *crash, HOME, "luca")
            self.assertEqual(self.core.make_with(what, "it works", machine, HOME, "luca"), want)

    def test_one_crash_log_read_and_the_same_report_at_every_key(self):
        rng = random.Random(4)
        for _ in range(30):
            p = _parts(rng)
            kept = {}
            typed = ""
            for key in "It crashed when I pressed Q":
                typed += key
                for crash_box in (True, False):
                    self.reads = []
                    want = self.ui.build(p, typed, "", crash_box)  # (no kept dict: as before)
                    self.reads = []
                    self.assertEqual(self.ui.build(p, typed, "", crash_box, kept), want)
            self.assertEqual(len(kept), 2 if p["crash"] else 1)
            self.reads = []
            self.ui.build(p, "more", "", True, kept)
            self.assertEqual(self.reads, [])  # read once, when the dialog first needed it

    def test_another_identity_is_redacted_anew(self):
        p = _parts(random.Random(1))
        kept = {}
        first = self.ui.build(p, "x", "", True, kept)
        self.ui.IDENTITY = lambda: ("/home/other", "other")
        second = self.ui.build(p, "x", "", True, kept)
        self.assertEqual(second, self.ui.build(p, "x", "", True))
        self.assertNotEqual(first["text"], second["text"])


if __name__ == "__main__":
    unittest.main()
