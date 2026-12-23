# SPDX-License-Identifier: LGPL-2.1-or-later
"""The screen a window is on (fission180/screens.py), and nobody asking a widget for it: PySide
then lets Python's collector delete Qt's only QScreen (the crash of parameters_csv, 2026-12-23)."""

import ast
import pathlib
import unittest

from fission180 import screens

ROOT = pathlib.Path(__file__).resolve().parents[2]
# quest_android.screen() is a page of Fission 180's own, no QScreen
OWN = ("quest_android",)


def asked(source, own=()):
    """Lines where something is asked for its screen: `x.screen()` without arguments."""
    if ".screen(" not in source:
        return []  # (reading 1,900 files as Python takes 17 s)
    return [
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "screen"
        and not node.args
        and not (isinstance(node.func.value, ast.Name) and node.func.value.id in own)
    ]


class Nearest(unittest.TestCase):
    TWO = [(0, 0, 1920, 1080), (1920, 0, 2560, 1440)]

    def test_inside(self):
        self.assertEqual(screens.nearest(self.TWO, (1919, 5)), 0)
        self.assertEqual(screens.nearest(self.TWO, (1920, 5)), 1)

    def test_outside_goes_to_the_nearest(self):
        self.assertEqual(screens.nearest(self.TWO, (-500, 300)), 0)
        self.assertEqual(screens.nearest(self.TWO, (9000, 300)), 1)
        self.assertEqual(screens.nearest(self.TWO, (1000, 1300)), 0)

    def test_none(self):
        self.assertIsNone(screens.nearest([], (0, 0)))


class NobodyAsksAWidget(unittest.TestCase):
    def test_the_look_finds_it(self):
        self.assertEqual(asked("a = 1\nb = self.window().screen().geometry()"), [2])
        self.assertEqual(asked("w.screen()\nself.screen()"), [1, 2])

    def test_fission(self):
        found = []
        for path in sorted((ROOT / "fission180").rglob("*.py")) + sorted(
            (ROOT / "Fission180Tests" / "gui").rglob("*.py")
        ):
            for line in asked(path.read_text(encoding="utf-8"), OWN):
                found.append("%s:%d" % (path.relative_to(ROOT), line))
        self.assertEqual(found, [], "use fission180/screens.py: screens.of(widget)")


if __name__ == "__main__":
    unittest.main()
