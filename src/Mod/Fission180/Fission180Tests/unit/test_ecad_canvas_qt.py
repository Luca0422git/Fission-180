# SPDX-License-Identifier: LGPL-2.1-or-later
"""The electronics editors' drawing surface and tools without a screen: runs Fission180Tests/headless/elec_*_check.py with
FreeCAD's own Python (it has Qt). Skipped where FreeCAD is not found (FISSION180_FC_CMD of run_tests.sh, or the folder of
tools/fission180/get_freecad.sh)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(MODULE)))
# (FreeCAD's own end, in a Python that is not FreeCAD, ends with 1 whatever the tests said: it is left out)
RUN = """import os, sys, unittest
done = unittest.main(module=sys.argv[1], argv=["check"], exit=False).result.wasSuccessful()
sys.stdout.flush()
sys.stderr.flush()
os._exit(0 if done else 1)
"""
CHECKS = ("elec_canvas_check", "elec_sch_check", "elec_pcb_check", "elec_lib_check", "elec_shelf_check")


def _root():
    """The folder with usr/bin/python and usr/Ext in it."""
    words = shlex.split(os.environ.get("FISSION180_FC_CMD", ""))
    places = [os.path.join(REPO, ".fission180-cache", "freecad", "squashfs-root")]
    found = re.match(r"(.*)/\.claude/worktrees/", REPO + "/")
    if found:
        places.append(os.path.join(found.group(1), ".fission180-cache", "freecad", "squashfs-root"))
    for word in words:
        while len(word) > 1 and "/" in word:
            places.append(word)
            word = os.path.dirname(word)
    for place in places:
        if os.path.exists(os.path.join(place, "usr", "bin", "python")) and os.path.isdir(os.path.join(place, "usr", "Ext", "PySide")):
            return place
    return None


ROOT = _root()


@unittest.skipUnless(ROOT, "FreeCAD's Python not found")
class WithoutAScreen(unittest.TestCase):
    def test_checks(self):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=os.pathsep.join([MODULE, os.path.join(ROOT, "usr", "Ext")]))
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        for name in CHECKS:
            if not os.path.exists(os.path.join(MODULE, "Fission180Tests", "headless", name + ".py")):
                continue
            with self.subTest(name):
                run = subprocess.run(
                    [os.path.join(ROOT, "usr", "bin", "python"), "-c", RUN, "Fission180Tests.headless." + name],
                    capture_output=True, text=True, timeout=300, env=env, cwd=MODULE,
                )
                self.assertEqual(run.returncode, 0, (run.stdout + run.stderr)[-4000:])


if __name__ == "__main__":
    unittest.main()
