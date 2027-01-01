# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which commands leave a sketch's running tool on (fission180/beside_tool.py): none that makes, changes or picks."""
import unittest

from fission180 import beside_tool, ribbon_config


def names(groups):
    for group in groups:
        for entry in ribbon_config.iter_items(group["items"]):
            found = entry["command"]
            for name in found if isinstance(found, (tuple, list)) else (found,):
                if name:
                    yield name


class BesideTool(unittest.TestCase):
    def test_what_ends_the_running_tool(self):
        for name in ("Fission180_Measure", "Fission180_ChangeParameters", "Fission180_Properties", "Fission180_MyLibrary",
                     "Fission180_Select", "Fission180_SelectWindow", "Fission180_SelectPaint", "Fission180_InvertSelection",
                     "Std_SelectAll", "Std_Measure", "Fission180_SketchLine", "Fission180_SketchOffset",
                     "Sketcher_CreateRectangle", "Fission180_Extrude", "Fission180_SketchDimension", "Fission180_Made_Up"):
            self.assertFalse(beside_tool.stays(name), name)

    def test_what_only_looks_goes_beside_it(self):
        for name in ("Std_ViewFitAll", "Std_ViewTop", "Fission180_LookAt", "Fission180_Pan", "Fission180_ZoomWindow",
                     "Fission180_OrbitFree", "Fission180_StyleWireframe", "Fission180_ShowProfile", "Fission180_ToggleBrowser",
                     "Fission180_SelectFilterEdges", "Fission180_SelectOther", "Fission180_Save", "Std_Save",
                     "Fission180_FinishSketch"):  # (it is OK for the tool that runs: a spline being drawn is made)
            self.assertTrue(beside_tool.stays(name), name)

    def test_no_tool_of_the_sketch_tab_stays(self):
        tab = next(one for one in ribbon_config.TABS if one["id"] == "sketch")
        groups = [one for one in tab["groups"] if one["title"] in ("CREATE", "MODIFY", "CONSTRAINTS", "INSPECT", "INSERT")]
        self.assertGreater(len(groups), 2, [one["title"] for one in tab["groups"]])
        looks = {"Fission180_ComponentColors", "Fission180_ComponentColorSwatch", "Fission180_MeshShowFaceGroups",
                 "Sketcher_ToggleConstruction", "Std_ToggleClipPlane"}
        for name in set(names(groups)) - looks:
            self.assertFalse(beside_tool.stays(name), name)

    def test_what_ends_a_panel_is_a_command(self):
        listed = {name for tab in ribbon_config.TABS for name in names(tab["groups"])}
        self.assertEqual(set(), beside_tool.ENDS_PANEL - listed)


if __name__ == "__main__":
    unittest.main()
