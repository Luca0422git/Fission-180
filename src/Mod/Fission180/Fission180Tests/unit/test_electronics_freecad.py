# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Electronics workspace's document side and 3D board in real FreeCAD without a window: runs the checks of
Fission180Tests/headless named here. Skipped when FreeCAD is not found (run_tests.sh gives its command in
FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CHECKS = {  # what it calls itself: (module, how many checks)
    "ai": ("elec_ai_check", 194),
    "document": ("elec_document_check", 51),
    "board3d": ("elec_board3d_check", 87),
    "files": ("elec_files_check", 16),
    "kept": ("elec_kept_check", 55),
    "library": ("elec_library_check", 25),
    "my_library": ("elec_my_library_check", 34),
    "outline": ("elec_outline_check", 39),
    "enclosure": ("elec_enclosure_check", 137),
    "thin_path": ("elec_thin_path", 10),
}


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class Electronics(unittest.TestCase):
    def run_check(self, words):
        module, count = CHECKS[words]
        code = "import sys; sys.path.insert(0, %r); from Fission180Tests.headless import %s as c; c.main()" % (
            MODULE,
            module,
        )
        run = subprocess.run(_command() + ["-c", code], capture_output=True, text=True, timeout=1200)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        self.assertEqual(re.findall(r"electronics %s BAD (.*)" % words, output), [])
        done = re.search(r"electronics %s done (\d+)" % words, output)
        self.assertIsNotNone(done, output[-2000:])
        self.assertEqual(int(done.group(1)), count, output[-2000:])


def _test(words):
    def test(self):
        self.run_check(words)

    test.__name__ = "test_" + words
    return test


for _words in CHECKS:
    setattr(Electronics, "test_" + _words, _test(_words))


if __name__ == "__main__":
    unittest.main()
