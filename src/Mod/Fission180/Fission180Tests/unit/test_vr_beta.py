"""VR (beta) (fission180/vr_beta.py): its name where VR is offered and the box before the first
start say plainly what has been tested. No FreeCAD: the texts only (the scenario vr_beta shows
the box)."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import ribbon_config, vr_beta  # noqa: E402


class Texts(unittest.TestCase):
    def test_the_label(self):
        self.assertEqual(vr_beta.LABEL, "VR (beta)")
        self.assertEqual(vr_beta.TITLE, "VR (beta)")

    def test_the_box_says_beta_and_the_tested_setup(self):
        text = vr_beta.TEXT
        self.assertIn("It is a beta", text)
        self.assertIn("Tested: a Meta Quest 3 through Virtual Desktop on Windows", text)
        for untested in ("SteamVR", "Quest Link", "Windows Mixed Reality"):
            self.assertIn(untested, text.split("Not tested yet:")[1].split("\n")[0])
        self.assertIn("Linux: only an X11 desktop works, not Wayland.", text)
        self.assertIn(vr_beta.START, text)  # (it says which button starts it)
        self.assertNotIn("xperimental", text)

    def test_the_tooltip(self):
        for word in ("beta", "Meta Quest 3", "Virtual Desktop", "Windows"):
            self.assertIn(word, vr_beta.TIP)

    def test_utilities_offers_vr_beta(self):
        found = [i for i in ribbon_config.UTIL_UTILITY["items"] if i and i.get("command") == "Fission180_VR"]
        self.assertEqual([i["label"] for i in found], [vr_beta.LABEL])
        self.assertIn(vr_beta.LABEL, ribbon_config.UTIL_UTILITY["big"])
        self.assertIn("beta", found[0]["note"])

    def test_no_freecad_at_import(self):
        # (imported by commands.py for its texts; FreeCAD and Qt only inside the functions)
        source = open(vr_beta.__file__, encoding="utf-8").read()
        top = [line for line in source.splitlines() if line.startswith(("import ", "from "))]
        self.assertEqual(top, ["import sys", "from .i18n import tr"])


if __name__ == "__main__":
    unittest.main()
