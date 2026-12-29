# SPDX-License-Identifier: LGPL-2.1-or-later
"""tools/fission180/compile_bundle.py: Python's bytecode for an unpacked Fission 180. Runs without FreeCAD."""

import contextlib
import importlib.util
import io
import os
import shutil
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOL = os.path.join(os.path.abspath(os.path.join(ROOT, "..", "..", "..")), "tools", "fission180", "compile_bundle.py")


@unittest.skipUnless(os.path.isfile(TOOL), "tools/ is not here (an installed Fission 180)")
class CompileBundle(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("compile_bundle", TOOL)
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="fission180-bundle-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.library = os.path.join(self.root, "bin", "Lib")
        for path in (
            "bin/Lib/os.py", "bin/Lib/test/test_os.py", "bin/Lib/site-packages/numpy/__init__.py",
            "bin/Lib/site-packages/other/__init__.py", "Mod/Draft/Draft.py", "Ext/freecad/__init__.py",
            "Mod/Fission180/InitGui.py", "Mod/Fission180/fission180/pi\u00e8ce.py",
            "Mod/Fission180/Fission180Tests/unit/test_x.py",
        ):  # fmt: skip
            self.write(path, "x = 1\n")
        # (one after the other in this process: the tool as a module of its own cannot be sent to others)
        self.tool.compile_all = lambda paths: [said for said in map(self.tool.compile_one, paths) if said]

    def path(self, name):
        return os.path.join(self.root, *name.split("/"))

    def write(self, name, text):
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        with open(self.path(name), "w", encoding="utf-8") as out:
            out.write(text)

    def run_it(self, *args, library=None):
        said = io.StringIO()
        with (
            mock.patch.object(self.tool.sysconfig, "get_path", lambda _name: library or self.library),
            contextlib.redirect_stdout(said),
        ):
            return self.tool.main([*args, self.root]), said.getvalue()

    def compiled(self):
        found = []
        for here, _folders, files in os.walk(self.root):
            found += [os.path.relpath(os.path.join(here, f), self.root).replace(os.sep, "/") for f in files]
        return sorted(one.split("/")[-1].split(".")[0] for one in found if one.endswith(".pyc"))

    def test_what_a_start_imports_is_compiled(self):
        code, said = self.run_it()
        self.assertEqual(code, 0, said)
        self.assertEqual(self.compiled(), ["Draft", "InitGui", "__init__", "__init__", "os", "pi\u00e8ce"])
        self.assertIn("6 Python files compiled, 0 left as source", said)
        self.assertEqual(self.run_it("--check")[0], 0)

    def test_an_older_one_is_found_and_made_again(self):
        self.assertEqual(self.run_it("--check")[0], 1, "nothing is compiled yet")
        self.run_it()
        self.write("Mod/Fission180/InitGui.py", "x = 22\n")  # (another size: a newer module over the old one)
        code, said = self.run_it("--check")
        self.assertEqual(code, 1)
        self.assertIn("1 of 2 of its files", said)
        self.assertIn("InitGui.py", said)
        self.assertEqual(self.run_it()[0], 0)
        self.assertEqual(self.run_it("--check")[0], 0)

    def test_a_file_that_does_not_compile(self):
        self.write("bin/Lib/later.py", "match x:\n  nothing\n")
        code, said = self.run_it()
        self.assertEqual(code, 0, "another's file stays source")
        self.assertIn("1 left as source", said)
        self.write("Mod/Fission180/fission180/broken.py", "def x(:\n")
        self.assertEqual(self.run_it()[0], 1, "our own has to compile")

    def test_only_with_its_own_python(self):
        code, said = self.run_it(library=os.path.dirname(os.__file__))
        self.assertEqual((code, self.compiled()), (2, []), said)
        shutil.rmtree(self.path("Mod/Fission180"))
        self.assertEqual(self.run_it()[0], 2, "no Fission 180 there")


if __name__ == "__main__":
    unittest.main()
