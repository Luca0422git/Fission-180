# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion commands that were missing until December 2026 stay where Fusion has them (read from
Fission 180's own menus, as tools/fission180/parity.py reads them)."""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(MODULE)))
TOOLS = os.path.join(REPO, "tools", "fission180")

PLACES = {
    "browser:document": ["Show All Components", "Physical Material", "Appearance", "Properties"],
    "browser:component": ["Cut", "Save Copy As", "Edit In Place", "Ground to Parent", "Rigid Group"],
    "browser:body": ["Cut"],
    "browser:sketch": ["Redefine Sketch Plane", "Show Profile", "Show Dimensions"],
    "browser:joint": ["Lock"],
    "file": [
        "Save As Latest",
        "Upload",
        "New Drawing Template",
        "Show Browser",
        "Show Timeline",
        "Show Navigation Bar",
        "Show ViewCube",
        "Show Data Panel",
        "Show Text Commands",
        "Reset to Default Layout",
    ],
    "nav": ["Enter Full Screen"],
    "viewcube": ["Set Current View as Front", "Reset Front"],
    "marking": ["Find in Browser", "Find in Window"],
    "sketch-marking": ["Fix/Unfix"],
    "timeline:settings": ["Component Color Swatch"],
    "tab:solid": [
        "Select Component Priority",
        "Components",
        "Joint Origins",
        "Canvases",
        "Decals",
        "Invert Selection",
        "Select By Size",
        "Select By Boundary",
    ],
}


@unittest.skipUnless(os.path.isfile(os.path.join(TOOLS, "parity.py")), "only in the repository")
class FusionPlaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, TOOLS)
        try:
            import parity
        finally:
            sys.path.remove(TOOLS)
        cls.found = {}
        for entry in parity.fission180_catalogue(REPO):
            cls.found.setdefault(entry.scope, {})[entry.label] = entry.available

    def test_each_is_in_its_menu(self):
        for scope, labels in PLACES.items():
            for label in labels:
                with self.subTest(scope=scope, label=label):
                    self.assertTrue(self.found.get(scope, {}).get(label), "missing or greyed out")

    def test_the_browser_does_something_for_each(self):
        with open(os.path.join(MODULE, "fission180", "browser_ui.py"), encoding="utf-8") as file:
            handled = set(re.findall(r'^            "([^"]+)": ', file.read(), re.M))
        for scope, labels in PLACES.items():
            if scope.startswith("browser:"):
                self.assertEqual(set(labels) - handled, set(), scope)


if __name__ == "__main__":
    unittest.main()
