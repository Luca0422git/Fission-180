# SPDX-License-Identifier: LGPL-2.1-or-later
"""Two dozen real parts changed at an early step: every later step stays on the face and the edge it
had, and the part is the one built from the start with the new sizes (gaps G-01, G-04). Runs a few of
the edits of Fission180Tests/headless/hard_edits.py without a window, three FreeCADs side by side:
sizes and outlines on all the parts; on a few of them steps switched off and on again crosswise,
steps deleted, a step put in before others, Extrudes made of clicked areas, and the
first sketch put on another plane. All of them, and the long random walks, are run by
hand (that file says how). Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
SHARES = 3
ATONCE = int(
    os.environ.get("FISSION180_HARD_ATONCE", SHARES)
)  # (1 on a machine others work on too)
PARTS, EDITS = 27, 72  # (of the shares together)
MORE = [  # (what it runs, its parts and edits)
    ({"_CROSSED": "1", "": "bracket,duct,flush", "_EDITS": "e1,sf,e2"}, 3, 7),
    ({"_DELETED": "1", "": "clamp,imported,base"}, 3, 10),
    ({"_BETWEEN": "7", "": "chassis,tray"}, 2, 4),
    ({"_AREAS": "1", "": "plate,framed", "_EDITS": "two_wide,both,corner_cut", "_UNDO": "0"}, 2, 3),
    ({"_TURNED": "1", "": "box,base,cap"}, 3, 4),
]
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
        given = [
            {"_QUICK": "1", "_UNDO": "0", "_PART": "%d/%d" % (share, SHARES)}
            for share in range(1, SHARES + 1)
        ]

        def run(env):
            env = dict(os.environ, **{"FISSION180_HARD" + k: v for k, v in env.items()})
            done = subprocess.run(
                _command() + ["-c", code], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                env=env, timeout=900, text=True, errors="replace"
            )  # fmt: skip
            return done.stdout.replace("\r", "\n")

        with ThreadPoolExecutor(ATONCE) as pool:
            cls.outputs = list(pool.map(run, given + [env for env, _parts, _edits in MORE]))

    def test_every_edit_ran(self):
        done = []
        for said in self.outputs:
            found = re.search(DONE, said)
            self.assertIsNotNone(found, said[-3000:])
            done.append(tuple(int(n) for n in found.groups()))
        shares, more = done[:SHARES], done[SHARES:]
        self.assertEqual((sum(p for p, _e in shares), sum(e for _p, e in shares)), (PARTS, EDITS))
        self.assertEqual(more, [(parts, edits) for _env, parts, edits in MORE])

    def test_nothing_was_lost_or_silently_wrong(self):
        self.assertEqual(re.findall(r"hard BAD (.*)", "\n".join(self.outputs)), [])


if __name__ == "__main__":
    unittest.main()
