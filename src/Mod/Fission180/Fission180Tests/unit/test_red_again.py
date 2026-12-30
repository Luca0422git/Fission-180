# SPDX-License-Identifier: LGPL-2.1-or-later
"""When only the red jobs run again on GitHub, a share of the window scenarios runs only what was red in it
(tools/fission180/red_again.py, run_tests.sh --red-of), and the whole share whenever that is not sure.

    cd src/Mod/Fission180 && python3 -m unittest Fission180Tests.unit.test_red_again
"""

import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5))
sys.path.insert(0, os.path.join(ROOT, "tools", "fission180"))
import red_again  # noqa: E402

RUN = os.path.join(ROOT, "tools", "fission180", "run_tests.sh")


class TheList(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = os.path.join(self.folder.name, "scenarios_red.json")

    def test_what_was_red(self):
        red_again.write(self.path, "commit program", "3/11", ["b", "a", "b"])
        self.assertEqual(red_again.read(self.path, "commit program", "3/11"), ["a", "b"])

    def test_the_whole_share_when_it_is_not_sure(self):
        self.assertEqual(red_again.read(self.path, "c p", "3/11"), [])  # (the job was cut off: no file)
        red_again.write(self.path, "c p", "3/11", ["a"])
        self.assertEqual(red_again.read(self.path, "c other", "3/11"), [])  # (built anew)
        self.assertEqual(red_again.read(self.path, "d p", "3/11"), [])
        self.assertEqual(red_again.read(self.path, "c p", "4/11"), [])
        red_again.write(self.path, "c p", "3/11", [])
        self.assertEqual(red_again.read(self.path, "c p", "3/11"), [])  # (red for another reason)
        for broken in ("", "[1]", "{", '{"key": "c p", "share": "3/11", "red": 5}'):
            with open(self.path, "w", encoding="utf-8") as handle:
                handle.write(broken)
            self.assertEqual(red_again.read(self.path, "c p", "3/11"), [], broken)


class TheWorkflows(unittest.TestCase):
    """Both workflows give the list of the same share on, and only from a run before."""

    def text(self, name):
        with open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8") as handle:
            return handle.read()

    def test_they_ask_for_the_last_list(self):
        for name in ("fission180-tests.yml", "fission180-build.yml"):
            text = self.text(name)
            self.assertIn("--red-of last-time/scenarios_red.json", text, name)
            self.assertIn("--dir last-time || true", text, name)
            self.assertIn("if: github.run_attempt != 1", text, name)

    def test_the_build_names_its_program(self):
        text = self.text("fission180-build.yml")
        self.assertLess(text.index("FISSION180_PROGRAM_ID=$(sha256sum"), text.index("--red-of last-time"))


@unittest.skipIf(sys.platform == "win32", "bash")
class TheRun(unittest.TestCase):
    def test_the_option_is_known(self):
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run(
                ["bash", RUN, "--red-of", "nothing.json", "--only", "nothing", "--out", folder],
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(done.returncode, 2)
            self.assertIn("--only must be", done.stderr)


if __name__ == "__main__":
    unittest.main()
