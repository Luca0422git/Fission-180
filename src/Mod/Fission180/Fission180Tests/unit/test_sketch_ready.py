# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the first sketch needs is made ready in small pieces (fission180/sketch_ready.py)."""

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

from fission180 import sketch_ready

HERE = Path(sketch_ready.__file__).parent


class GetReady(unittest.TestCase):
    def setUp(self):
        self.did, self.clock = [], [0.0]
        commands = {"Sketcher_Line": "Line", "Sketcher_Arc": "Arc", "Sketcher_NoIcon": "", "Std_Undo": "undo"}
        gui = types.SimpleNamespace(
            listCommands=lambda: list(commands),
            Command=types.SimpleNamespace(get=lambda n: types.SimpleNamespace(getInfo=lambda: {"pixmap": commands[n]})),
            getIcon=lambda name: self.took(name),
        )
        for patch in (
            mock.patch.dict(sketch_ready._state, {"pieces": None, "done": False}),
            mock.patch.dict(sys.modules, {"FreeCADGui": gui}),
            mock.patch.object(sketch_ready, "_load", self.took),
            mock.patch.object(sketch_ready, "perf_counter", lambda: self.clock[0]),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def took(self, name):
        self.did.append(name)
        self.clock[0] += 0.002
        if name in ("Profiles", "Line"):
            raise RuntimeError("not there")

    def test_a_few_pieces_at_a_time(self):
        self.assertTrue(sketch_ready.get_ready(0.005))
        self.assertEqual(self.did, list(sketch_ready.THEIRS)[:3])
        self.assertTrue(sketch_ready.get_ready(0))  # (one at least)
        self.assertEqual(len(self.did), 4)

    def test_all_of_it_once_and_what_fails_is_left_out(self):
        calls = 1
        while sketch_ready.get_ready():
            calls += 1
        ours = ["fission180." + name for name in sketch_ready.OURS]
        self.assertEqual(self.did, list(sketch_ready.THEIRS) + ours + ["Line", "Arc"])
        self.assertGreater(calls, 5)
        self.assertFalse(sketch_ready.get_ready())
        self.assertEqual(len(self.did), len(ours) + 6)

    def test_our_files_are_there(self):
        self.assertEqual([n for n in sketch_ready.OURS if not (HERE / (n + ".py")).exists()], [])


if __name__ == "__main__":
    unittest.main()
