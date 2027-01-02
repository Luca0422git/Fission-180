# SPDX-License-Identifier: LGPL-2.1-or-later
"""The files of Fission 180 that run as a program of their own (started by their path, beside the window) start:
"from . import ..." at their top ends them at once, unseen, and the window does their work itself or not at all."""

import os
import re
import subprocess
import sys
import tempfile
import unittest

PACKAGE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "fission180")
# (with FreeCAD's Python in the program; manufacture_engine.py needs FreeCAD for its first line)
PROGRAMS = (
    "busy_box.py", "code_worker.py", "configurations_worker.py", "kernel_worker.py", "own_process.py", "pattern_worker.py",
    "ai/cli.py", "ai/fission180_mcp.py", "ai/nurse.py", "ai/worker.py",
)  # fmt: skip
WITH_FREECAD = ("manufacture_engine.py",)


def sources():
    for folder, _dirs, files in os.walk(PACKAGE):
        for name in files:
            if name.endswith(".py"):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as handle:
                    yield os.path.relpath(path, PACKAGE).replace(os.sep, "/"), handle.read()


class OwnPrograms(unittest.TestCase):
    def test_they_start_without_the_package(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FISSION180_") and k != "PYTHONPATH"}
        for name in PROGRAMS:
            with self.subTest(program=name), tempfile.TemporaryDirectory() as folder:
                done = subprocess.run(
                    [sys.executable, os.path.join(PACKAGE, *name.split("/"))],
                    env=env, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, timeout=120,
                )  # fmt: skip
                said = done.stderr.decode("utf-8", "replace")  # (without its job it may well complain, but of that)
                self.assertNotRegex(said, "ImportError|ModuleNotFoundError|SyntaxError|NameError")

    def test_the_list_is_whole(self):
        """Every file of ours that another one starts by its path is tested above."""
        named = set()
        for rel, text in sources():
            for found in re.findall(r'(?:abspath\(__file__\)\)|_HERE|here), "(\w+\.py)"\)', text):
                near = os.path.join(os.path.dirname(rel), found).replace(os.sep, "/")
                if os.path.isfile(os.path.join(PACKAGE, near)):
                    named.add(near)
        self.assertGreater(len(named), 5)
        self.assertEqual(named - set(PROGRAMS) - set(WITH_FREECAD), set())


if __name__ == "__main__":
    unittest.main()
