# SPDX-License-Identifier: LGPL-2.1-or-later
"""Scripts and add-ins made of several files (scripts_core.own_files_first): a helper beside a
script is found, a changed one is read again, two add-ins keep their own utils.py, and none of
it stands in for Python's own modules afterwards. No FreeCAD."""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import scripts_core as core  # noqa: E402


class OwnFiles(unittest.TestCase):
    def setUp(self):
        self.path, self.modules = list(sys.path), set(sys.modules)
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        sys.path[:] = self.path
        for name in set(sys.modules) - self.modules:
            if name.startswith(("f180_", "json")):
                del sys.modules[name]

    def write(self, *parts):
        path = os.path.join(self.root, *parts[:-1])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as handle:
            handle.write(parts[-1])
        # (Python takes a file of the same second and size for the one it knows)
        os.utime(path, (os.path.getmtime(path) - len(parts[-1]) * 10,) * 2)
        return os.path.dirname(path)

    def run_in(self, folder, code):
        space = {}
        with core.own_files_first(folder, (self.root,)):
            exec(code, space)
        return space

    def test_a_helper_beside_the_script(self):
        folder = self.write("a", "f180_help.py", "SIZE = 5")
        self.assertEqual(self.run_in(folder, "import f180_help as h; got = h.SIZE")["got"], 5)

    def test_a_changed_helper_is_read_again(self):
        code = "import f180_help as h; got = h.SIZE"
        self.assertEqual(self.run_in(self.write("a", "f180_help.py", "SIZE = 5"), code)["got"], 5)
        folder = self.write("a", "f180_help.py", "SIZE = 1234")
        self.assertEqual(self.run_in(folder, code)["got"], 1234)

    def test_two_with_the_same_helper_name(self):
        code = "import f180_help as h; got = h.SIZE"
        one = self.write("a", "f180_help.py", "SIZE = 5")
        two = self.write("b", "f180_help.py", "SIZE = 66")
        self.assertEqual(self.run_in(one, code)["got"], 5)
        self.assertEqual(self.run_in(two, code)["got"], 66)

    def test_a_folder_of_helpers(self):
        self.write("a", "f180_pack", "__init__.py", "")
        folder = os.path.dirname(self.write("a", "f180_pack", "deep.py", "SIZE = 7"))
        code = "from f180_pack import deep; got = deep.SIZE"
        self.assertEqual(self.run_in(folder, code)["got"], 7)
        self.write("a", "f180_pack", "deep.py", "SIZE = 4321")
        self.assertEqual(self.run_in(folder, code)["got"], 4321)

    def test_the_programs_own_modules_stay(self):
        import json

        folder = self.write("a", "json.py", "dumps = None")
        self.run_in(folder, "x = 1")
        self.assertIs(sys.modules["json"], json)
        self.assertEqual(sys.path[-1], folder)
        self.assertEqual(sys.path.count(folder), 1)

    def test_an_error_leaves_the_path_right(self):
        folder = self.write("a", "f180_help.py", "")
        with self.assertRaises(ZeroDivisionError):
            self.run_in(folder, "1 / 0")
        self.assertEqual(sys.path[-1], folder)


if __name__ == "__main__":
    unittest.main()
