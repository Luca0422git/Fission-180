# SPDX-License-Identifier: LGPL-2.1-or-later
"""Two dozen real parts changed at an early step: every later step stays on the face and the edge it
had, and the part is the one built from the start with the new sizes (gaps G-01, G-04). Runs a few of
the edits of Fission180Tests/headless/hard_edits.py without a window, in three shares side by side, and
beside them steps switched off and on again crosswise; all of them, and the long random walks, are run
by hand (that file says how). Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
SHARES = 3
PARTS, EDITS = 24, 66
CROSSED = {"FISSION180_HARD": "bracket,duct,flush", "FISSION180_HARD_EDITS": "e1,sf,e2"}
CROSSINGS = (3, 6)  # parts, steps switched
DONE = r"hard done parts (\d+) edits (\d+)"


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class HardEdits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import hard_edits as h; h.main()" % MODULE
        )
        quick = dict(os.environ, FISSION180_HARD_QUICK="1", FISSION180_HARD_UNDO="0")
        given = [
            dict(quick, FISSION180_HARD_PART="%d/%d" % (share, SHARES))
            for share in range(1, SHARES + 1)
        ]
        given.append(dict(os.environ, FISSION180_HARD_CROSSED="1", **CROSSED))
        # (into files: a pipe nobody reads yet would stop the others)
        said = [tempfile.TemporaryFile("w+", errors="replace") for _env in given]
        runs = [
            subprocess.Popen(
                _command() + ["-c", code], stdout=out, stderr=subprocess.STDOUT, env=env
            )
            for out, env in zip(said, given)
        ]
        try:
            for run in runs:
                run.wait(timeout=900)
        finally:
            cls.output = ""
            for run, out in zip(runs, said):
                if run.poll() is None:
                    run.kill()
                out.seek(0)
                cls.output += out.read().replace("\r", "\n") + "\n"
                out.close()

    def test_every_edit_ran(self):
        done = [(int(p), int(e)) for p, e in re.findall(DONE, self.output)]
        self.assertEqual(len(done), SHARES + 1, self.output[-3000:])
        shares, crossed = done[:SHARES], done[SHARES]
        self.assertEqual((sum(p for p, _e in shares), sum(e for _p, e in shares)), (PARTS, EDITS))
        self.assertEqual(crossed, CROSSINGS)

    def test_nothing_was_lost_or_silently_wrong(self):
        self.assertEqual(re.findall(r"hard BAD (.*)", self.output), [])


if __name__ == "__main__":
    unittest.main()
