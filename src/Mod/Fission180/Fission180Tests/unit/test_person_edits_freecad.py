# SPDX-License-Identifier: LGPL-2.1-or-later
"""Things people make, their first sketch changed as a person changes it: every later step stays on its face
and edge or says that it is gone (gaps G-01, G-04), and so does what hangs on the design besides its timeline: looks, decals,
loads, sets, sections, milling, joints, dimensions. Runs a few of the edits of
Fission180Tests/headless/person_edits.py, linked_edits.py (a body from another design file) and hanging_check.py without a window, two FreeCADs side by side; those
files say how to run all of them. Skipped when FreeCAD is not found (FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
RUNS = [  # (the check, what it is told)
    ("person_edits", {"FISSION180_PERSON_QUICK": "1"}),
    ("person_edits", {"FISSION180_PERSON_PLANE": "1", "FISSION180_PERSON": "motor_mount,pipe_flange"}),
    ("linked_edits", {"FISSION180_LINKED": "shelf_bracket", "FISSION180_LINKED_EDITS": "corner_gone"}),
    # (ids that give the slope, and the face a sketch is on, a name that ends with more digits than FreeCAD can count)
    ("linked_edits", {"FISSION180_LINKED": "shelf_bracket", "FISSION180_LINKED_EDITS": "corner_gone",
                      "FISSION180_LINKED_ID": "c91752a3"}),
    ("linked_edits", {"FISSION180_LINKED": "shelf_bracket", "FISSION180_LINKED_EDITS": "corner_gone",
                      "FISSION180_LINKED_ID": "076f3787"}),
    ("linked_edits", {"FISSION180_LINKED": "motor_mount"}),
    ("hanging_check", {"FISSION180_HANGING": "enclosure", "FISSION180_HANGING_EDITS": "arc"}),
    ("hanging_check", {"FISSION180_HANGING": "shelf_bracket", "FISSION180_HANGING_EDITS": "hole,drag,drag_top,middle"}),
    ("hanging_check", {"FISSION180_HANGING": "shelf_bracket", "FISSION180_HANGING_EDITS": "drag",
                       "FISSION180_HANGING_OLD": "1"}),
    ("hanging_check", {"FISSION180_HANGING": "motor_mount", "FISSION180_HANGING_EDITS": "drag"}),
]


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class PersonEdits(unittest.TestCase):
    maxDiff = None  # (what happens once in a hundred runs is to be told whole the first time)

    @classmethod
    def setUpClass(cls):
        def run(what):
            name, env = what
            code = (
                "import sys; sys.path.insert(0, %r); "
                "from Fission180Tests.headless import %s as h; h.main()" % (MODULE, name)
            )
            done = subprocess.run(
                _command() + ["-c", code], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                env=dict(os.environ, **env), timeout=900, text=True, errors="replace"
            )  # fmt: skip
            return done.stdout.replace("\r", "\n")

        with ThreadPoolExecutor(2) as pool:
            cls.outputs = list(pool.map(run, RUNS))

    def test_every_run_ended(self):
        for (name, env), text in zip(RUNS, self.outputs):
            done = r"hard done parts [1-9]" if name != "hanging_check" else r"hanging done [1-9]\d\d"
            self.assertTrue(re.search(done, text), "%s %s: %s" % (name, env, text[-2000:]))

    def test_everything_is_on_its_own_face(self):
        bad = [line for text in self.outputs for line in re.findall(r"(?:hard|hanging) BAD .*", text)]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
