import os
import sys
import unittest

# The module root (src/Mod/Fission180) holds the fission180 package.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import search_core  # noqa: E402

ENTRIES = [
    {"name": "PartDesign_Fillet", "text": "Fillet", "shortcut": ""},
    {"name": "PartDesign_Pad", "text": "Pad", "shortcut": ""},
    {"name": "Sketcher_CreateFillet", "text": "Sketch fillet", "shortcut": ""},
    {"name": "Std_ViewFitAll", "text": "Fit all", "shortcut": ""},
    {"name": "PartDesign_Chamfer", "text": "Chamfer", "shortcut": ""},
]


class SearchTests(unittest.TestCase):
    def names(self, query):
        return [e["name"] for e in search_core.rank(query, ENTRIES)]

    def test_exact_prefix_wins(self):
        self.assertEqual(self.names("fillet")[0], "PartDesign_Fillet")

    def test_subsequence_match(self):
        self.assertIn("PartDesign_Fillet", self.names("flt"))

    def test_all_tokens_must_match(self):
        self.assertEqual(self.names("sketch fillet"), ["Sketcher_CreateFillet"])

    def test_no_match(self):
        self.assertEqual(self.names("zzzz"), [])

    def test_empty_query_is_alphabetical(self):
        texts = [e["text"] for e in search_core.rank("", ENTRIES)]
        self.assertEqual(texts, sorted(texts, key=str.lower))

    def test_the_menu_name_typed_in_full_comes_first(self):
        # Luca, 2026-11-04: "Control Point Spline" ran FreeCAD's pole weight toggle
        entries = [
            {"name": "Sketcher_BSplinePoleWeight", "text": "Toggle B-Spline Control Point Weight", "shortcut": ""},
            {"name": "Sketcher_CreateBSpline", "text": "B-spline by control points", "shortcut": ""},
            {"name": "Sketcher_CreateBSpline", "text": "Control Point Spline", "shortcut": "", "ribbon": True},
        ]
        first = search_core.rank("Control Point Spline", entries)[0]
        self.assertEqual((first["name"], first["text"]), ("Sketcher_CreateBSpline", "Control Point Spline"))
        self.assertEqual(search_core.rank("control point", entries)[0]["text"], "Control Point Spline")

    def test_letters_in_order_only_when_nothing_has_the_word(self):
        entries = [
            {"name": "Fission180_EnvWarmLight", "text": "Warm Light with Haze Tint"},
            {"name": "Fission180_Properties", "text": "Properties", "words": "weight, mass"},
        ]
        self.assertEqual([e["text"] for e in search_core.rank("weight", entries)], ["Properties"])
        self.assertEqual([e["text"] for e in search_core.rank("whz", entries)], ["Warm Light with Haze Tint"])

    def test_limit(self):
        self.assertEqual(len(search_core.rank("", ENTRIES, limit=2)), 2)


def entry(name, text, workspaces=None, note=""):
    """A row as search_ui builds it: a menu entry (workspaces given) or a command under its
    own name."""
    if workspaces is None:
        return {"name": name, "text": text, "shortcut": ""}
    return {"name": name, "text": text, "shortcut": "", "ribbon": True, "note": note,
            "workspaces": set(workspaces)}


WORKSPACE_ENTRIES = [
    entry("Fission180_SimStudyMaterials", "Study Materials", ["simulation"]),
    entry("Fission180_SimStudyMaterials", "Study Materials"),  # (its own name, FreeCAD's list)
    entry("Fission180_CamPostProcess", "Post Process", ["manufacture"]),
    entry("Fission180_CamPostProcess", "Post Process"),
    entry("Fission180_Extrude", "Extrude", ["design"]),
    entry("Fission180_Measure", "Measure", ["design", "simulation", "manufacture", "drawing"]),
    entry("Fission180_DrawingTable", "Parts List", []),  # (none given: every workspace)
    entry("Std_ViewFitAll", "Fit all"),
    entry("Fission180_UpdateDerives", "Update Derives"),
    entry("PartDesign_Pad", "Pad"),
    entry("Sketcher_CreateCircle", "Create circle"),
    entry("TechDraw_View", "Insert View"),
    entry("Std_Expressions", "Expression actions"),
]


class WorkspaceTests(unittest.TestCase):
    """The search lists the commands of the workspace shown, as Fusion's (in Manufacture,
    S > "Study Materials" was listed and did nothing)."""

    def listed(self, workspace):
        return [(e["text"], bool(e.get("ribbon"))) for e in search_core.for_workspace(WORKSPACE_ENTRIES, workspace)]

    def test_the_workspace_shown_from_the_ribbon_tabs(self):
        design = ["solid", "surface", "mesh", "sheet_metal", "plastic", "utilities"]
        self.assertEqual(search_core.shown_workspace(design), "design")
        self.assertEqual(search_core.shown_workspace(design + ["sketch"]), "design")
        self.assertEqual(search_core.shown_workspace(["flat_pattern"]), "design")
        self.assertEqual(search_core.shown_workspace(["cam_milling"]), "manufacture")
        self.assertEqual(search_core.shown_workspace(["sim_setup"]), "simulation")
        self.assertEqual(search_core.shown_workspace(["sim_results"]), "simulation")
        self.assertEqual(search_core.shown_workspace(["anim_animation"]), "animation")
        self.assertEqual(search_core.shown_workspace(["drawing"]), "drawing")
        self.assertEqual(search_core.shown_workspace([]), "design")

    def test_every_ribbon_tab_belongs_to_a_workspace(self):
        from fission180 import ribbon_config as cfg

        for tab in cfg.TABS:
            self.assertIsNotNone(search_core.tab_workspace(tab["id"]), tab["id"])

    def test_manufacture_lists_no_simulation_command(self):
        listed = self.listed("manufacture")
        self.assertNotIn(("Study Materials", True), listed)
        self.assertNotIn(("Study Materials", False), listed)  # (nor under its own name)
        self.assertIn(("Post Process", True), listed)
        self.assertIn(("Measure", True), listed)
        self.assertNotIn(("Extrude", True), listed)

    def test_simulation_lists_its_own(self):
        listed = self.listed("simulation")
        self.assertIn(("Study Materials", True), listed)
        self.assertNotIn(("Post Process", True), listed)
        self.assertNotIn(("Post Process", False), listed)

    def test_freecads_own_commands_in_their_workspace(self):
        design, manufacture, drawing = self.listed("design"), self.listed("manufacture"), self.listed("drawing")
        self.assertIn(("Pad", False), design)
        self.assertIn(("Create circle", False), design)
        self.assertNotIn(("Pad", False), manufacture)  # (a modelling command: Design only)
        self.assertNotIn(("Create circle", False), drawing)
        self.assertIn(("Insert View", False), drawing)
        self.assertNotIn(("Insert View", False), design)
        for listed in (design, manufacture, drawing):
            self.assertIn(("Fit all", False), listed)  # FreeCAD's general ones: everywhere
            self.assertIn(("Update Derives", False), listed)  # Fission 180's off the ribbon
            self.assertIn(("Parts List", True), listed)  # a menu entry of no tab: everywhere

    def test_never_the_command_that_crashes_freecad(self):
        for workspace in search_core.WORKSPACE_TABS:
            self.assertNotIn(("Expression actions", False), self.listed(workspace))

    def test_the_real_menus(self):
        """With the real ribbon (every command there): in Manufacture no SIMULATION, DRAWING or
        ANIMATION entry is listed, in Design none of the other workspaces'."""
        from fission180 import ribbon_config as cfg

        entries, seen = [], {}
        for tab in cfg.TABS:
            workspace = search_core.tab_workspace(tab["id"])
            for group in tab["groups"]:
                for item in cfg.iter_items(group["items"]):
                    names = cfg.command_names(item.get("command"))
                    if not names or names[0].startswith("__"):
                        continue
                    key = (item["label"], names[0])
                    if key not in seen:
                        seen[key] = entry(names[0], item["label"], [])
                        entries.append(seen[key])
                    seen[key]["workspaces"].add(workspace)
        own = {}
        for e in entries:
            for workspace in e["workspaces"]:
                own.setdefault(workspace, set()).add(e["name"])
        for workspace in search_core.WORKSPACE_TABS:
            listed = {e["name"] for e in search_core.for_workspace(entries, workspace)}
            self.assertEqual(listed, own[workspace], workspace)
        manufacture = {e["text"] for e in search_core.for_workspace(entries, "manufacture")}
        self.assertNotIn("Study Materials", manufacture)
        self.assertIn("Post Process", manufacture)


class WhyGreyedTests(unittest.TestCase):
    """A command listed that cannot run now: its row says why, in plain words."""

    def test_no_design(self):
        self.assertEqual(search_core.why_greyed("Fission180_Extrude", "", {"design": False}),
                         search_core.NO_DESIGN)

    def test_sketch_tools_outside_a_sketch(self):
        facts = {"design": True, "sketch": False}
        self.assertEqual(search_core.why_greyed("Sketcher_CreateCircle", "", facts), search_core.SKETCH_ONLY)
        self.assertEqual(search_core.why_greyed("Fission180_SketchFillet", "", facts), search_core.SKETCH_ONLY)
        inside = {"design": True, "sketch": True}
        self.assertEqual(search_core.why_greyed("Sketcher_CreateCircle", "", inside), search_core.GENERIC)

    def test_results_tools_before_a_solve(self):
        before = {"design": True, "results": False}
        self.assertEqual(search_core.why_greyed("Fission180_SimResultsProbes", "", before),
                         search_core.RESULTS_ONLY)
        # with results shown: the menu entry's note says when it works (the ribbon's tooltip)
        shown = {"design": True, "results": True}
        note = "Only for a study solved with adaptive mesh refinement (Settings)"
        self.assertEqual(search_core.why_greyed("Fission180_SimResultsConvergence", note, shown), note + ".")

    def test_commands_that_say_what_they_wait_for(self):
        facts = {"design": True}
        self.assertIn("joint", search_core.why_greyed("Fission180_DriveJoints", "", facts))
        self.assertIn("Rebuild", search_core.why_greyed("Fission180_FinishRebuild", "", facts))

    def test_a_note_that_only_describes_is_not_a_reason(self):
        facts = {"design": True}
        note = "Tie two joints: when one moves, the other follows by a ratio (gear and rack)."
        self.assertEqual(search_core.why_greyed("Fission180_Something", note, facts), search_core.GENERIC)


if __name__ == "__main__":
    unittest.main()


class FirstWordsTests(unittest.TestCase):
    """What a command says when it cannot start, or has nothing to work on yet."""

    def test_the_other_workspaces(self):
        why = search_core.why_greyed
        self.assertIn("New Drawing", why("Fission180_DrawingBaseView"))
        self.assertIn("SIMULATION", why("Fission180_SimLoads"))
        self.assertIn("Finish Results", why("Fission180_SimLoads", "", {"results": True}))
        self.assertIn("Direct Edit", why("Fission180_MeshDirectGrow"))

    def test_nothing_to_work_on_yet(self):
        from fission180 import ribbon_config

        there = {n for i in ribbon_config.all_items() if i["command"]
                 for n in ([i["command"]] if isinstance(i["command"], str) else i["command"])}
        self.assertEqual(sorted(set(search_core.NEEDS_FIRST) - there), [])
        self.assertIn("Make a body first", search_core.NEEDS_FIRST["Fission180_Move"])


class WordsTests(unittest.TestCase):
    """What people type for what a command does (search_words)."""

    def setUp(self):
        from fission180 import ribbon_config, search_words

        self.words = search_words.WORDS
        items = [i for i in ribbon_config.all_items() if i["command"] and i["command"] != "__menu__"]
        self.names = {n for i in items for n in ([i["command"]] if isinstance(i["command"], str) else i["command"])}
        self.entries = search_core.once([
            {"name": n, "text": i["label"], "ribbon": True, "words": search_words.for_command(n)}
            for i in items
            for n in [i["command"] if isinstance(i["command"], str) else i["command"][0]]
        ])

    def test_every_command_exists(self):
        names = {n.replace("Fission180_", "") for n in self.names}
        names |= {"RenderWorkspace", "SimulationWorkspace"}  # (in the workspace menu, not in a ribbon tab)
        self.assertEqual(sorted(set(self.words) - names), [])

    def test_two_of_one_name_say_where_they_are(self):
        rows = [
            {"name": "Fission180_Box", "text": "Box", "ribbon": True, "place": "SOLID > CREATE"},
            {"name": "Fission180_FormBox", "text": "Box", "ribbon": True, "place": "FORM > CREATE"},
            {"name": "Fission180_Shell", "text": "Shell", "ribbon": True, "place": "SOLID > MODIFY"},
            {"name": "Std_Box", "text": "Box"},
        ]
        found = search_core.places(search_core.once(rows))
        self.assertEqual([(e["name"], e["where"]) for e in found],
                         [("Fission180_Box", "SOLID > CREATE"), ("Fission180_FormBox", "FORM > CREATE"),
                          ("Fission180_Shell", "")])  # fmt: skip

    def test_what_a_beginner_calls_the_new_things(self):
        from fission180 import search_words

        for word, command in (
            ("clay", "CreateForm"), ("sculpt", "CreateForm"), ("infill", "VolumetricLattice"),
            ("vibration", "SimulationWorkspace"), ("stress", "SimulationWorkspace"),
            ("realistic", "RenderWorkspace"), ("variants", "ConfigurationTable"),
            ("all sizes", "ExportConfigurations"), ("python", "Code"),
        ):  # fmt: skip
            self.assertIn(word, search_words.for_command("Fission180_" + command), command)

    def test_a_word_for_what_it_does_finds_it(self):
        for typed, wanted in (
            ("round", "Fillet"), ("bevel", "Chamfer"), ("subtract", "Combine"), ("union", "Combine"),
            ("cut", "Extrude"), ("hollow", "Shell"), ("weight", "Properties"), ("screw", "Hole"),
            ("spring", "Coil"), ("ruler", "Measure"), ("hinge", "Joint"), ("array", "Circular Pattern"),
            ("import", "Insert Mesh"), ("stl", "Export"), ("hexagon", "Inscribed Polygon"),
            ("push pull", "Press Pull"), ("variables", "Change Parameters"), ("copy", "Move/Copy"),
            ("color", "Appearance"), ("picture", "Canvas"), ("cube", "Box"), ("resize", "Scale"),
        ):
            found = [e["text"] for e in search_core.rank(typed, self.entries, 8)]
            self.assertIn(wanted, found, typed)

    def test_ours_before_freecads_own(self):
        entries = self.entries + [
            {"name": "Part_Box", "text": "Cube", "shortcut": ""},
            {"name": "Std_NaviCube", "text": "Movable Navigation Cube", "shortcut": ""},
        ]
        found = [e["text"] for e in search_core.rank("cube", entries)]
        self.assertEqual((found[0], "Cube" in found), ("Box", True), found)

    def test_the_name_still_comes_first(self):
        for typed in ("Pipe", "Text", "Delete", "Mirror", "Joint", "Save", "Move"):
            self.assertEqual(search_core.rank(typed, self.entries)[0]["text"].split("/")[0], typed)


class OtherLanguageTests(unittest.TestCase):
    """In another language a command is found by that language's words, and by the English ones still."""

    def test_both_are_found(self):
        from fission180 import i18n
        from fission180.i18n import pair

        i18n.use("es")
        self.addCleanup(i18n.use, None)
        entries = [
            {"name": "Fission180_Extrude", "text": pair("Extrude", "Extrusión"), "words": pair("pull up", "levantar")},
            {"name": "Fission180_Fillet", "text": pair("Fillet", "Empalme"), "words": pair("round", "redondear")},
        ]
        for typed, wanted in (
            ("Extrusión", "Extrude"),
            ("extrusion", "Extrude"),
            ("extrude", "Extrude"),
            ("levantar", "Extrude"),
            ("redondear", "Fillet"),
            ("round", "Fillet"),
        ):
            self.assertEqual([e["text"] for e in search_core.rank(typed, entries)], [wanted], typed)
        self.assertEqual([e["text"] for e in search_core.rank("", entries)], ["Fillet", "Extrude"])
