# SPDX-License-Identifier: LGPL-2.1-or-later
"""The same part in millimetres and in a design in inches, in real FreeCAD without a window
(the inch walk, 2026-12-22):

- golden models: a few that have every kind of step together, built in a design in inches, saved,
  opened again, switched to millimetres and back, rebuilt each time
  (Fission180Tests/golden/runner.py, FISSION180_GOLDEN_INCH=ops; "keys": every setting of every
  step, "all": every model);
- AI tools: their documented examples with every length written as an inch text
  (Fission180Tests/headless/ai_inch_check.py; here a few tools, by hand all of them).

Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import json
import os
import re
import shlex
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
TOOLS = "create_sketch,extrude,hole,shell,primitive,rectangular_pattern,boss,flange,edit_step"


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


def _run(code, **env):
    code = "import sys; sys.path.insert(0, %r); %s" % (MODULE, code)
    run = subprocess.run(
        _command() + ["-c", code],
        capture_output=True,
        text=True,
        timeout=1800,
        env=dict(os.environ, **env),
    )
    return (run.stdout + run.stderr).replace("\r", "\n")


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class InchDesigns(unittest.TestCase):
    def test_golden_models(self):
        with tempfile.TemporaryDirectory(prefix="fission180-inch-") as folder:
            out = _run(
                "from Fission180Tests.golden import runner; runner.main()",
                FISSION180_GOLDEN_INCH="ops",
                FISSION180_GOLDEN_FILTER="",
                FISSION180_GOLDEN_OUT=folder,
            )
            path = os.path.join(folder, "golden-report.json")
            self.assertTrue(os.path.isfile(path), out[-3000:])
            with open(path, encoding="utf-8") as handle:
                results = json.load(handle)["results"]
        self.assertGreater(len(results), 60)
        wrong = {r["id"]: r["problems"] for r in results if r["status"] in ("fail", "error")}
        self.assertEqual(wrong, {})

    def test_ai_tools(self):
        out = _run(
            "from Fission180Tests.headless import ai_inch_check as c; c.main()",
            FISSION180_INCH_TOOLS=TOOLS,
            FISSION180_AI_NAMES="off",
        )
        done = re.search(r"ai inch check done (\d+)", out)
        self.assertIsNotNone(done, out[-3000:])
        self.assertGreater(int(done.group(1)), 8, out[-3000:])
        self.assertEqual(re.findall(r"ai inch check BAD (.*)", out), [])


if __name__ == "__main__":
    unittest.main()
