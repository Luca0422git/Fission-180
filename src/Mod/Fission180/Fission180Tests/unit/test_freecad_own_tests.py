# SPDX-License-Identifier: LGPL-2.1-or-later
"""tools/fission180/freecad_tests.py (run_tests.sh --only freecad): what counts as red when FreeCAD's own
tests run in the program we built. A program that ends in the middle must never read as "no failure". Without
FreeCAD: small Python programs stand for it."""

import importlib.util
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", ".."))
TOOL = os.path.join(ROOT, "tools", "fission180", "freecad_tests.py")
KNOWN = "FAIL: testOld (PartDesignTests.TestSome.TestSome.testOld)\n"
NEW = "FAIL: testUndo (Document.UndoRedoCases.testUndo)\n"
UNLOADED = "ERROR: TestNothing (unittest.loader._FailedTest.TestNothing)\n"


def load_tool():
    if not os.path.isfile(TOOL):
        raise unittest.SkipTest("tools/ is not here (an installed Fission 180)")
    spec = importlib.util.spec_from_file_location("freecad_tests", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Judge(unittest.TestCase):
    def setUp(self):
        self.tool = load_tool()
        self.tool.KNOWN = {("TestPartDesignApp", "testOld"): "why", ("TestPartDesignApp", "testOlder"): "why"}

    def bad(self, module, output, ended=0):
        return self.tool.judge(module, output, ended)["bad"]

    def test_all_good(self):
        self.assertEqual(self.bad("Document", "Ran 113 tests in 1.6s\n\nOK (skipped=1)\n"), [])

    def test_a_failure_we_know_is_not_red_and_one_that_passes_is_told(self):
        row = self.tool.judge("TestPartDesignApp", KNOWN + "Ran 168 tests in 24s\n\nFAILED (failures=1)\n", 1)
        self.assertEqual((row["bad"], row["known"]), ([], ["testOld"]))
        self.assertEqual(row["better"], ["testOlder"])

    def test_red(self):
        ran = "Ran 9 tests in 1s\n\nFAILED (failures=1)\n"
        self.assertEqual(len(self.bad("Document", NEW + ran, 1)), 1)
        self.assertEqual(len(self.bad("Document", KNOWN + ran, 1)), 1)  # (known in its own module only)
        self.assertEqual(len(self.bad("TestNothing", UNLOADED + ran, 1)), 1)
        self.assertEqual(len(self.bad("Document", "testOne ... ok\nSegmentation fault\n", -11)), 1)
        self.assertEqual(len(self.bad("Document", "Ran 0 tests in 0s\n\nOK\n")), 1)
        self.assertEqual(len(self.bad("Document", "testOne ... ok\n", None)), 1)

    def test_the_whole_run(self):
        program = "import sys; print({'Good': 'Ran 2 tests in 1s\\n\\nOK', 'Ends': 'testOne ... ok'}[sys.argv[-1]])"
        with tempfile.TemporaryDirectory() as folder:
            for modules, code in (("Good", 0), ("Good,Ends", 1)):
                got = self.tool.main(["--out", folder, "--only", modules, "--", sys.executable, "-c", program])
                self.assertEqual(got, code)
            with open(os.path.join(folder, "freecad-tests.json"), encoding="utf-8") as report:
                rows = json.load(report)["modules"]
        self.assertEqual([(row["module"], row["ran"], len(row["bad"])) for row in rows], [("Good", 2, 0), ("Ends", 0, 1)])


if __name__ == "__main__":
    unittest.main()
