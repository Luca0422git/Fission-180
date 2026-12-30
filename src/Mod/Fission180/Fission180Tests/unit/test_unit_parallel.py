# SPDX-License-Identifier: LGPL-2.1-or-later
"""The unit tests run several files at a time (tools/fission180/unit_parallel.py): a file that
fails, crashes, hangs or runs nothing must make the run red, and say why.

    cd src/Mod/Fission180 && python3 -m unittest Fission180Tests.unit.test_unit_parallel
"""

import contextlib
import io
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5))
sys.path.insert(0, os.path.join(ROOT, "tools", "fission180"))
import unit_parallel as up  # noqa: E402

HEAD = "import os, sys, time, unittest\n\n\nclass T(unittest.TestCase):\n    def test_it(self):\n        "
FILES = {
    "test_good.py": HEAD + "self.assertTrue(True)\n",
    "test_bad.py": HEAD + "self.assertEqual(1, 2, 'one is not two')\n",
    "test_crash.py": HEAD + "print('last words', flush=True); os._exit(3)\n",
    "test_hang.py": HEAD + "time.sleep(60)\n",
    "test_empty.py": "import unittest\n",
    "test_broken.py": "import not_a_module\n",
    "test_skips.py": HEAD + "self.skipTest('no FreeCAD')\n",
    "test_alone.py": "ALONE = True\n" + HEAD + "self.assertTrue(True)\n",
    "test_patient.py": HEAD + "import subprocess; self.assertTrue(hasattr(subprocess.run, '__wrapped__'))\n",
    "test_plain.py": "import pytest\n\n\n@pytest.mark.parametrize('n', (1, 2))\ndef test_it(n):\n    assert n\n\n\n"
    "@pytest.mark.skipif(True, reason='x')\ndef test_not():\n    pass\n",
    "test_plain_bad.py": "def test_good():\n    pass\n\n\ndef test_it():\n    assert 1 == 2, 'one is not two'\n",
    "test_plain_crash.py": "import os\n\n\ndef test_it():\n    os.write(1, b'last words')\n    os._exit(3)\n",
    "test_plain_broken.py": "import not_a_module\n\n\ndef test_it():\n    pass\n",
}


class Runner(unittest.TestCase):
    def play(self, *names):
        """(exit code, what it printed) of a run over those files."""
        with tempfile.TemporaryDirectory() as folder:
            unit = os.path.join(folder, "Fission180Tests", "unit")
            os.makedirs(unit)
            for name in names:
                with open(os.path.join(unit, name), "w", encoding="utf-8") as handle:
                    handle.write(FILES[name])
            out = io.StringIO()
            with mock.patch.multiple(up, MODULE=folder, UNIT=unit, LIMIT=5):
                with contextlib.redirect_stdout(out):
                    code = up.main(["--jobs", "3", "--log", os.path.join(folder, "log")])
        return code, out.getvalue()

    def test_all_good(self):
        code, said = self.play("test_good.py", "test_skips.py", "test_alone.py")
        self.assertEqual(code, 0, said)
        self.assertIn("Ran 3 tests", said)
        self.assertIn("OK (skipped=1)", said)

    def test_files_of_plain_functions_run_with_pytest(self):
        """unittest passes over them: 43 files of the Electronics workspace "ran no test" (2026-12-24)."""
        code, said = self.play("test_good.py", "test_plain.py")
        self.assertEqual(code, 0, said)
        self.assertIn("Ran 4 tests", said)
        self.assertIn("OK (skipped=1)", said)

    def test_every_way_to_fail_is_red_and_says_why(self):
        for name, words in (
            ("test_bad.py", "one is not two"),
            ("test_crash.py", "last words"),
            ("test_hang.py", "took more than 5 s"),
            ("test_empty.py", "ran no test"),
            ("test_broken.py", "not_a_module"),
            ("test_plain_bad.py", "one is not two"),
            ("test_plain_crash.py", "last words"),
            ("test_plain_broken.py", "not_a_module"),
        ):
            with self.subTest(name):
                code, said = self.play("test_good.py", name)
                self.assertEqual(code, 1)
                self.assertIn(words, said)
                self.assertIn("FAILED: " + name, said)

    def test_the_real_files_are_found_and_the_slow_ones_go_first(self):
        paths = [os.path.join(up.UNIT, n) for n in os.listdir(up.UNIT) if n.startswith("test_")]
        first = os.path.basename(up.order(paths)[0])
        self.assertGreater(len(paths), 500)
        self.assertIn("freecad", first)

    def test_the_shares_together_are_every_file_once(self):
        paths = [os.path.join(up.UNIT, n) for n in os.listdir(up.UNIT) if n.startswith("test_") and n.endswith(".py")]
        shares = [up.share(paths, "%d/3" % k) for k in (1, 2, 3)]
        self.assertEqual(sorted(sum(shares, [])), sorted(paths))
        took = [sum(up.about(p, up.seconds()) for p in s) for s in shares]
        self.assertLess(max(took) - min(took), 0.1 * max(took))  # (none gets all the slow ones)
        for wrong in ("0/2", "3/2"):
            with self.assertRaises(ValueError):
                up.share(paths, wrong)

    def test_the_shares_take_about_as_long(self):
        """(a file that takes 20 minutes had three more of the five longest beside it, 2026-12-30)"""
        paths = [os.path.join(up.UNIT, n) for n in sorted(os.listdir(up.UNIT)) if n.startswith("test_")][:60]
        known = {up.short(p): 1200.0 if k < 5 else 10.0 for k, p in enumerate(paths)}
        halves = [up.share(paths, "%d/2" % k, known) for k in (1, 2)]
        self.assertEqual(sorted(sum(p in half for p in paths[:5]) for half in halves), [2, 3])
        self.assertGreater(abs(len(halves[0]) - len(halves[1])), 40)  # (the short ones are with the two)

    def test_the_seconds_are_learned_from_what_a_run_says(self):
        code, said = self.play("test_good.py")
        self.assertEqual(code, 0, said)
        self.assertIn("seconds of each: ", said)
        with tempfile.TemporaryDirectory() as folder:
            log, out = os.path.join(folder, "log"), os.path.join(folder, "seconds.json")
            with open(log, "w", encoding="utf-8") as handle:
                handle.write("2026-12-30T01:59:11.35Z seconds of each: cooling_freecad 1130, split_core 2\nOK\n")
            up.learn([log], out)
            self.assertEqual(up.seconds(out), {"cooling_freecad": 1130.0, "split_core": 2.0})
            self.assertEqual(up.seconds(os.path.join(folder, "none")), {})

    def test_the_diary_names_what_runs_and_the_memory_left(self):
        """GitHub took a machine away after 47 minutes and the page said nothing (2026-12-30)."""
        told, diary = [], up.Diary(every=0.0, say=lambda line, flush: told.append(line))
        with mock.patch.object(up, "run", lambda path, env: diary.line()):
            during = diary.run("somewhere/test_sim_event2_freecad.py")
        self.assertRegex(during, r"0 files done, (\d+|\?) MB of memory left; running: sim_event2_freecad 0 s")
        self.assertRegex(diary.line(), r"1 files done, .* running: nothing")
        self.assertEqual(told, [])  # (only while it is open)
        said = threading.Event()
        with up.Diary(every=0.0, say=lambda line, flush: said.set()):
            self.assertTrue(said.wait(30))
        self.assertIsNone(up.memory_left("/no/such/file"))

    def test_a_test_has_patience_with_the_programs_it_starts(self):
        """A limit of a minute or more is for a program that hangs, and is longer where the files run side by side."""
        import unit_one

        asked = []
        run = unit_one.patient(lambda *_a, timeout=None, **_k: asked.append(timeout), 3)
        for limit in (None, 0, 5, 60, 900):
            run(["x"], timeout=limit)
        run(["x"])
        self.assertEqual(asked, [None, 0, 5, 180, 2700, None])
        code, said = self.play("test_patient.py")
        self.assertEqual(code, 0, said)

    def test_side_by_side_the_solver_gets_one_processor(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("OMP_NUM_THREADS", None)
            self.assertEqual(up.surroundings(4)["OMP_NUM_THREADS"], "1")
            self.assertNotIn("OMP_NUM_THREADS", up.surroundings(1))
            os.environ["OMP_NUM_THREADS"] = "2"
            self.assertEqual(up.surroundings(4)["OMP_NUM_THREADS"], "2")


if __name__ == "__main__":
    unittest.main()
