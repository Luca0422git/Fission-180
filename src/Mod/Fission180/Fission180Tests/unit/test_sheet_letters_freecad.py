# SPDX-License-Identifier: LGPL-2.1-or-later
"""Chinese, Japanese, Korean, Hindi and Arabic in a drawing's PDF made without the window: runs
Fission180Tests/headless/sheet_letters_check.py in real FreeCAD, with this computer's fonts and with DejaVu Sans only.
Skipped when FreeCAD is not found (run_tests.sh gives its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
CMD = shlex.split(os.environ.get("FISSION180_FC_CMD", "").strip())
CODE = "import sys; sys.path.insert(0, %r); from Fission180Tests.headless import sheet_letters_check as c; c.main()" % MODULE


@unittest.skipUnless(CMD, "FreeCAD not given (FISSION180_FC_CMD)")
class Letters(unittest.TestCase):
    def check(self, env):
        run = subprocess.run(CMD + ["-c", CODE], capture_output=True, timeout=600, env=dict(env, FISSION180_LANGUAGE="en"))
        said = (run.stdout + run.stderr).decode("utf-8", "replace").replace("\r", "\n")
        done = re.search(r"letters check done (\d+)", said)
        self.assertIsNotNone(done, said[-3000:])
        self.assertGreaterEqual(int(done.group(1)), 15)
        self.assertEqual(re.findall(r"letters check BAD (.*)", said), [])
        return said

    def test_with_the_fonts_of_this_computer(self):
        env = dict(os.environ)
        env.pop("FONTCONFIG_FILE", None)  # (run_tests.sh: one font for the pictures of the window)
        self.check(env)

    def test_with_hardly_any_font(self):
        with tempfile.TemporaryDirectory() as folder:
            os.mkdir(os.path.join(folder, "fonts"))
            os.symlink(os.path.join(MODULE, "fission180", "fonts", "DejaVuSans.ttf"), os.path.join(folder, "fonts", "DejaVuSans.ttf"))
            conf = os.path.join(folder, "fonts.conf")
            with open(conf, "w") as handle:
                handle.write(
                    '<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig>'
                    "<dir>%s/fonts</dir><cachedir>%s/cache</cachedir></fontconfig>" % (folder, folder)
                )
            said = self.check(dict(os.environ, FONTCONFIG_FILE=conf))
        self.assertIn("letters check: fonts here for hi, ar\n", said)


if __name__ == "__main__":
    unittest.main()
