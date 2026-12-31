# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Quest's shell (fission180/quest_shell_core.py): what the first Quest version leaves out
(and that it is everything of its kind, in every tab and menu that stays), the ≡ menu's Recent
page, the start card's place, the update and folder words; and the PC-side hooks they feed
(vr_menus_core's quick row, note and titled page; browser_core's DRAWINGS). What a phone or
tablet leaves out (PHONE: Simulation, Manufacture and DWG export only; drawings stay). Runs
without FreeCAD."""

import copy
import math
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import browser_core  # noqa: E402
from fission180 import quest_shell_core as core  # noqa: E402
from fission180 import ribbon_config as cfg  # noqa: E402
from fission180 import vr_math as m  # noqa: E402
from fission180 import vr_menus_core  # noqa: E402

# Every command of a kind the first Quest version leaves out (drawings, Simulation,
# Manufacture, video export, DWG; and VR's own command, VR being the only screen there):
# "Fission180_Camera..." are the 3D view's camera commands (modeling: they stay).
LEFT_OUT_KINDS = re.compile(
    r"^Fission180_(Drawing|NewDrawing|Sim|Gen(?=[A-Z])|Cam(?!era)|AnimPublishVideo$|VR$)"
)


# What a phone or tablet leaves out (no FEM, no CAM in the APK; a DWG needs a PC program): every
# Simulation and Manufacture command, Export DWG and Print (no printer). Drawings, video and the rest stay.
PHONE_KINDS = re.compile(r"^(Fission180_(Sim|Gen(?=[A-Z])|Cam(?!era)|DrawingExportDWG$|DrawingPrint$)|Std_AddonMgr$)")


def commands_in(items):
    for entry in items:
        if entry is cfg.SEP:
            continue
        if "submenu" in entry:
            yield from commands_in(entry["submenu"])
            continue
        command = entry.get("command")
        names = [] if command is None else ([command] if isinstance(command, str) else list(command))
        for name in names:
            yield entry["label"], name.partition("#")[0]


def flat_labels(items):
    return [label for label, _name in commands_in(items)]


class LeftOutTest(unittest.TestCase):
    def test_left_out_commands(self):
        for name in ("Fission180_NewDrawing", "Fission180_NewDrawingFromAnimation", "Fission180_VR",
                     "Fission180_AnimPublishVideo", "Fission180_DrawingExportDWG",
                     "Fission180_SelectOther"):
            self.assertTrue(core.left_out_command(name), name)
        for name in ("Fission180_Extrude", "Fission180_CameraPerspective", "Fission180_Export", "Std_Open", ""):
            self.assertFalse(core.left_out_command(name), name)
        self.assertTrue(core.left_out_command("Fission180_VR#2"))

    def test_an_entry_with_a_left_out_alternative_is_left_out(self):
        self.assertTrue(core.left_out_entry(cfg.item("New Drawing", ("Fission180_NewDrawing", "TechDraw_PageDefault"))))
        self.assertFalse(core.left_out_entry(cfg.item("Open", ("Fission180_Open", "Std_Open"))))
        self.assertFalse(core.left_out_entry(cfg.item("Later", None)))  # (greyed on the desktop: kept)
        self.assertFalse(core.left_out_entry(None))

    def test_a_submenu_with_nothing_left_is_left_out(self):
        gone = cfg.sub("Video", [cfg.item("Publish Video", "Fission180_AnimPublishVideo")])
        kept = cfg.sub("Mixed", [cfg.item("VR", "Fission180_VR"), cfg.item("Extrude", "Fission180_Extrude")])
        self.assertTrue(core.left_out_entry(gone))
        self.assertFalse(core.left_out_entry(kept))
        out = core.keep_items([gone, kept], cfg.SEP)
        self.assertEqual(len(out), 1)
        self.assertEqual(flat_labels(out), ["Extrude"])

    def test_file_menu_has_no_new_drawing_and_tidy_separators(self):
        before = copy.deepcopy(cfg.FILE_MENU)
        kept = core.keep_items(cfg.FILE_MENU, cfg.SEP)
        labels = flat_labels(kept)
        self.assertNotIn("New Drawing", labels)
        self.assertNotIn("New Drawing From Animation", labels)
        for label in ("Home", "New Design", "Open", "Save", "Export", "3D Print", "Insert STEP"):
            self.assertIn(label, labels)
        self.assertIsNot(kept[0], cfg.SEP)
        self.assertIsNot(kept[-1], cfg.SEP)
        self.assertFalse(any(a is cfg.SEP and b is cfg.SEP for a, b in zip(kept, kept[1:])))
        self.assertEqual(cfg.FILE_MENU, before)  # (the ribbon's own data is never changed)

    def test_the_tabs_left_out_are_the_drawing_simulation_manufacture_and_electronics_ones(self):
        ids = [t["id"] for t in cfg.TABS]
        for tab_id in core.LEFT_OUT_TABS:
            self.assertIn(tab_id, ids)
            self.assertTrue(core.left_out_tab(tab_id))
        for tab_id in ("solid", "surface", "mesh", "sheet_metal", "plastic", "utilities", "sketch", "flat_pattern"):
            self.assertFalse(core.left_out_tab(tab_id), tab_id)
        # a tab whose every command is of a left-out kind is a left-out tab
        for tab in cfg.TABS:
            names = [n for g in tab["groups"] for _l, n in commands_in(g["items"])]
            if names and all(LEFT_OUT_KINDS.match(n) for n in names):
                self.assertTrue(core.left_out_tab(tab["id"]), tab["id"])

    def test_nothing_of_a_left_out_kind_stays_in_a_tab_or_the_file_menu(self):
        # (a new entry of such a kind in a tab that stays shows here: add its command to
        # LEFT_OUT_COMMANDS)
        stays = [("FILE", cfg.FILE_MENU)]
        stays += [("%s/%s" % (t["id"], g["id"]), g["items"]) for t in cfg.TABS if not core.left_out_tab(t["id"])
                  for g in t["groups"]]
        found = [(where, label, name) for where, items in stays
                 for label, name in commands_in(core.keep_items(items, cfg.SEP)) if LEFT_OUT_KINDS.match(name)]
        self.assertEqual(found, [])

    def test_the_palette_loses_vr_and_publish_video_only(self):
        utility = core.keep_items(cfg.UTIL_UTILITY["items"], cfg.SEP)
        labels = flat_labels(utility)
        self.assertIn("VR (beta)", flat_labels(cfg.UTIL_UTILITY["items"]))  # (the PC's label)
        self.assertNotIn("VR (beta)", labels)
        self.assertIn("Preferences", labels)
        self.assertEqual(len(labels), len(flat_labels(cfg.UTIL_UTILITY["items"])) - 1)
        self.assertIsNot(utility[-1], cfg.SEP)  # (VR stood after a separator)
        self.assertEqual(core.keep_items(cfg.ANIM_PUBLISH["items"], cfg.SEP), [])  # (the group goes)
        for group in (cfg.SOLID_CREATE, cfg.SOLID_MODIFY, cfg.SKETCH_CREATE, cfg.UTIL_MAKE):
            boards = ("Create Associative PCB", "Create Independent PCB")  # (Electronics is on the PC)
            self.assertEqual(flat_labels(core.keep_items(group["items"], cfg.SEP)),
                             [label for label in flat_labels(group["items"]) if label not in boards], group["title"])

    def test_workspaces(self):
        self.assertTrue(core.left_out_workspace("simulation"))
        self.assertTrue(core.left_out_workspace("manufacture"))
        self.assertTrue(core.left_out_workspace("generative"))
        self.assertTrue(core.left_out_workspace("electronics"))
        for workspace in ("design", "render", "animation", "view"):
            self.assertFalse(core.left_out_workspace(workspace))

    def test_browser_menus_lose_create_drawing(self):
        for kind, entries in browser_core.MENUS.items():
            kept = core.keep_menu(entries)
            self.assertNotIn("Create Drawing", kept, kind)
            self.assertEqual([e for e in kept if e != "-"], [e for e in entries if e not in ("-", "Create Drawing")])
            self.assertFalse(kept and (kept[0] == "-" or kept[-1] == "-"), kind)
            self.assertFalse(any(a == b == "-" for a, b in zip(kept, kept[1:])), kind)

    def test_export_types_without_dwg(self):
        self.assertEqual(core.export_types(["STEP", "DWG", "DXF", "STL (Binary)"]), ["STEP", "DXF", "STL (Binary)"])


def every_command():
    """(where, label, name) of every command a ribbon entry runs: every tab, the File menu, the
    quick-access row, the navigation bar and every marking menu."""
    places = [("%s/%s" % (t["id"], g["id"]), g["items"]) for t in cfg.TABS for g in t["groups"]]
    places += [(name, getattr(cfg, name)) for name in dir(cfg)
               if name.endswith(("MARKING_MENU", "MARKING_LIST")) or name in ("FILE_MENU", "QUICK_ACCESS", "NAV_BAR")]
    return [(where, label, name) for where, items in places for label, name in commands_in(items)]


class PhoneTest(unittest.TestCase):
    """A phone or tablet (flat mode): only what the APK cannot do is left out."""

    phone = core.PHONE

    def test_workspaces(self):
        for workspace in ("simulation", "manufacture", "generative"):
            self.assertTrue(self.phone.left_out_workspace(workspace), workspace)
        for workspace in ("design", "animation", "view", "drawing"):
            self.assertFalse(self.phone.left_out_workspace(workspace), workspace)

    def test_the_command_that_enters_a_left_out_workspace_goes_with_it(self):
        # (the search finds a command that is in no tab too: "vibration" offered it on a phone, 2026-12-23)
        for device in (self.phone, core.QUEST):
            self.assertTrue(device.left_out_command("Fission180_SimulationWorkspace"))
            self.assertTrue(device.left_out_command("Fission180_GenWorkspace"))
        for name in ("Fission180_RenderWorkspace", "Fission180_DesignWorkspace"):
            self.assertFalse(self.phone.left_out_command(name), name)

    def test_tabs(self):
        ids = [t["id"] for t in cfg.TABS]
        for tab_id in ("sim_setup", "sim_results", "cam_milling", "gen_design"):
            self.assertIn(tab_id, ids)
            self.assertTrue(self.phone.left_out_tab(tab_id), tab_id)
        kept = [t for t in ids if not self.phone.left_out_tab(t)]
        self.assertEqual(kept, [t for t in ids if t not in ("sim_setup", "sim_results", "cam_milling", "gen_design")])
        self.assertIn("drawing", kept)  # (TechDraw is in the APK: drawings stay)
        self.assertIn("anim_animation", kept)

    def test_every_simulation_and_manufacture_command_and_only_those(self):
        # (wherever a ribbon entry runs it: a new command of either kind is left out by itself,
        # its tab being left out; one of another kind is never)
        found = every_command()
        self.assertTrue(found)
        wrong = [(where, label, name) for where, label, name in found
                 if bool(PHONE_KINDS.match(name)) != self.phone.left_out_command(name)]
        self.assertEqual(wrong, [])
        for name in ("Fission180_SimNewStudy", "Fission180_SimResultsFinish", "Fission180_CamNewSetup",
                     "Fission180_CamGenerate", "Fission180_GenGenerate", "Fission180_DrawingExportDWG", "Fission180_SimSolve#2"):
            self.assertTrue(self.phone.left_out_command(name), name)
        for name in ("Fission180_NewDrawing", "Fission180_NewDrawingFromAnimation", "Fission180_DrawingExportPDF",
                     "Fission180_AnimPublishVideo", "Fission180_CameraPerspective", "Fission180_Extrude",
                     "Std_Undo", "Fission180_Fit", ""):
            self.assertFalse(self.phone.left_out_command(name), name)

    def test_the_tabs_that_stay_lose_export_dwg_and_print_only(self):
        for tab in cfg.TABS:
            if self.phone.left_out_tab(tab["id"]):
                continue
            for group in tab["groups"]:
                kept = flat_labels(self.phone.keep_items(group["items"], cfg.SEP))
                whole = flat_labels(group["items"])
                if group is cfg.DRAWING_EXPORT:
                    self.assertEqual(kept, [label for label in whole if label not in ("Export DWG", "Print")])
                elif group is cfg.UTIL_ADDINS:  # (the APK has no Add-on Manager)
                    self.assertEqual(kept, [label for label in whole if label != "Add-on Manager"])
                else:
                    self.assertEqual(kept, whole, (tab["id"], group["id"]))
        # INSPECT and SELECT are in the left-out tabs too: they stay whole
        for group in (cfg.INSPECT, cfg.SELECT):
            self.assertEqual(self.phone.keep_items(group["items"], cfg.SEP), group["items"])

    def test_file_menu_and_browser_menus_stay(self):
        self.assertEqual(self.phone.keep_items(cfg.FILE_MENU, cfg.SEP),
                         [e for e in cfg.FILE_MENU if e is cfg.SEP or e["label"] != "Print"])
        for kind, entries in browser_core.MENUS.items():
            self.assertEqual(self.phone.keep_menu(entries), list(entries), kind)

    def test_export_types_without_dwg(self):
        self.assertEqual(self.phone.export_types(["STEP", "DXF", "DWG", "STL (Binary)"]),
                         ["STEP", "DXF", "STL (Binary)"])

    def test_words(self):
        self.assertEqual(self.phone.ON_THE_PC, "Simulation, Generative Design and Manufacture are on the PC")
        self.assertNotIn("Drawing", self.phone.ON_THE_PC)  # (drawings are on the phone)
        self.assertTrue(core.PHONE_REFUSED.startswith(self.phone.ON_THE_PC))
        self.assertIn("kept", core.PHONE_REFUSED)

    def test_tab_commands(self):
        tabs = [
            {"id": "a", "groups": [{"items": [cfg.item("One", "One"), cfg.SEP, cfg.item("Both", ("Both", "Both2#1")),
                                              cfg.sub("More", [cfg.item("Two", "Two#3")]),
                                              cfg.item("Later", None)]}]},
            {"id": "b", "groups": [{"items": [cfg.item("Both", "Both"), cfg.item("Three", "Three")]}]},
        ]
        self.assertEqual(core.tab_commands(tabs, ("a",)), frozenset(("One", "Both2", "Two")))
        self.assertEqual(core.tab_commands(tabs, ("b",)), frozenset(("Three",)))
        self.assertEqual(core.tab_commands(tabs, ()), frozenset())


class QuestUnchangedTest(unittest.TestCase):
    """The Quest's list is this module's LEFT_OUT_* names, and the module's own functions are its
    (vr_menus.LEAVE_OUT is the module): a phone's list changes nothing there."""

    def test_quest_is_the_modules_lists(self):
        quest = core.QUEST
        self.assertEqual(quest.ON_THE_PC, core.ON_THE_PC)
        self.assertEqual(quest.workspaces, core.LEFT_OUT_WORKSPACES)
        self.assertEqual(quest.tabs, core.LEFT_OUT_TABS)
        enter = {"Fission180_%sWorkspace" % name for name in ("Simulation", "Manufacture", "Electronics", "Gen")}  # (go with them)
        self.assertEqual(quest.command_names(), core.LEFT_OUT_COMMANDS | enter)
        self.assertEqual(quest.export_types_left_out, core.LEFT_OUT_EXPORT_TYPES)
        self.assertEqual(quest.browser, core.LEFT_OUT_BROWSER)
        self.assertEqual(core.ON_THE_PC, "Drawings, Simulation, Generative Design, Manufacture and Electronics are on the PC")
        for name in ("left_out_command", "left_out_entry", "left_out_workspace", "left_out_tab", "keep_items",
                     "keep_menu", "export_types"):
            self.assertIs(getattr(core, name).__self__, quest, name)

    def test_the_quest_still_leaves_out_drawings_and_the_phone_not(self):
        self.assertTrue(core.left_out_tab("drawing"))
        self.assertFalse(core.PHONE.left_out_tab("drawing"))
        self.assertTrue(core.left_out_command("Fission180_NewDrawing"))
        self.assertFalse(core.PHONE.left_out_command("Fission180_NewDrawing"))
        self.assertIn("Create Drawing", core.PHONE.keep_menu(["Rename", "-", "Create Drawing"]))
        self.assertNotIn("Create Drawing", core.keep_menu(["Rename", "-", "Create Drawing"]))


class BrowserHookTest(unittest.TestCase):
    """browser_core.DRAWINGS: the PC lists drawings and offers Create Drawing; the Quest not."""

    OBJECTS = [
        {"name": "Body", "label": "Body", "type_id": "PartDesign::Body", "visible": True, "body": None, "role": None},
        {"name": "Page", "label": "Drawing 1", "type_id": "TechDraw::DrawPage", "visible": True, "body": None,
         "role": None},
    ]

    def tearDown(self):
        browser_core.DRAWINGS = True

    def labels(self):
        return [c["label"] for c in browser_core.build("Design", self.OBJECTS)["children"]]

    def test_pc(self):
        self.assertTrue(browser_core.DRAWINGS)
        self.assertIn("Drawings", self.labels())
        self.assertIn("Create Drawing", browser_core.menu_for({"kind": "document", "visible": None}))

    def test_quest(self):
        browser_core.DRAWINGS = False
        self.assertNotIn("Drawings", self.labels())
        menu = browser_core.menu_for({"kind": "document", "visible": None})
        self.assertNotIn("Create Drawing", menu)
        self.assertFalse(any(a == b == "-" for a, b in zip(menu, menu[1:])), menu)
        self.assertIn("Rename", menu)


class RecentTest(unittest.TestCase):
    def test_quick_row_has_recent_in_homes_place(self):
        self.assertEqual(len(core.QUICK), len(vr_menus_core.QUICK))
        self.assertEqual(core.QUICK[0], core.RECENT)
        self.assertEqual(vr_menus_core.QUICK[0], "Home")
        self.assertEqual(core.QUICK[1:], vr_menus_core.QUICK[1:])
        self.assertEqual(core.RECENT, vr_menus_core.RECENT)

    def test_rows(self):
        entries = [{"name": "A%d" % i, "path": "/d/A%d.FCStd" % i} for i in range(20)]
        rows = core.recent_rows(entries, lambda e: e["path"], lambda p: not p.endswith("3.FCStd"))
        self.assertEqual(len(rows), core.RECENT_MAX)
        self.assertEqual(rows[0], ("A0", "/d/A0.FCStd", True))
        self.assertEqual(rows[3], ("A3", "/d/A3.FCStd", False))  # (not found: greyed)

    def test_rows_once_each_names_and_bad_entries(self):
        entries = [
            {"name": "", "path": "/d/Arm.FCStd"},
            {"name": "Arm again", "path": "/d/Arm.FCStd"},  # (the same design twice: once)
            {"name": "Odd", "path": "/elsewhere/Odd.FCStd"},
            {"name": "Nothing", "path": ""},
        ]

        def resolve(entry):
            if entry["name"] == "Odd":
                raise OSError("place not here")
            return entry["path"]

        def exists(path):
            raise OSError("no card")

        rows = core.recent_rows(entries, resolve, exists)
        self.assertEqual(rows, [("Arm", "/d/Arm.FCStd", False), ("Odd", "/elsewhere/Odd.FCStd", False)])

    def test_menu_quick_row_and_note(self):
        pc = vr_menus_core.Menu(["Box"], 0, [("design", "Design")], "design", [("solid", "SOLID")], "solid")
        quest = vr_menus_core.Menu(["Box"], 0, [("design", "Design")], "design", [("solid", "SOLID")], "solid",
                                   quick=core.QUICK, note=core.ON_THE_PC)
        self.assertIsNotNone(pc.find(("quick", "Home")))
        self.assertIsNone(pc.find(("recent_page",)))
        self.assertEqual(pc.notes, [])
        self.assertIsNone(quest.find(("quick", "Home")))
        button = quest.find(("recent_page",))
        self.assertEqual((button.label, button.kind), (core.RECENT, "quick"))
        self.assertEqual([text for _rect, text in quest.notes], [core.ON_THE_PC])
        self.assertAlmostEqual(quest.height, pc.height)  # (the note is beside WORKSPACE)
        # the note sits over the workspaces, over no button
        (x, y, w, h), _text = quest.notes[0]
        self.assertLessEqual(y + h, quest.find(("workspace", "design")).rect[1] + 1e-9)
        self.assertGreater(quest.find(("tab", "solid")).rect[1], y + h - 1e-9)
        for b in quest.buttons:
            bx, by, bw, bh = b.rect
            self.assertTrue(by + bh <= y + 1e-9 or by >= y + h - 1e-9, b)

    def test_recent_page(self):
        page = vr_menus_core.FileMenu([("Arm", True), ("Gone", False)], title="RECENT", action="recent")
        self.assertEqual([h[1] for h in page.headers], ["RECENT"])
        self.assertEqual([(b.action, b.enabled) for b in page.buttons if b.kind == "file"],
                         [(("recent", 0), True), (("recent", 1), False)])
        empty = vr_menus_core.FileMenu([], title="RECENT", action="recent", note=core.NO_RECENT)
        self.assertEqual([text for _rect, text in empty.notes], [core.NO_RECENT])
        plain = vr_menus_core.FileMenu([("Open", True)])
        self.assertEqual(plain.buttons[1].action, ("file", 0))
        self.assertEqual([h[1] for h in plain.headers], ["FILE"])
        self.assertEqual(plain.notes, [])
        self.assertGreater(empty.height, vr_menus_core.FileMenu([], title="RECENT", action="recent").height)


class CardTest(unittest.TestCase):
    HEAD = ((0.3, 1.6, 0.2), m.axis_angle((0.0, 1.0, 0.0), math.radians(30.0)))

    def test_shown_with_no_design_in_front(self):
        self.assertTrue(core.card_shown(None))
        self.assertFalse(core.card_shown(object()))

    def test_in_front_level_facing_you(self):
        position, turn = core.card_pose(self.HEAD)
        head = self.HEAD[0]
        flat = (position[0] - head[0], 0.0, position[2] - head[2])
        self.assertAlmostEqual(m.length(flat), core.CARD_DISTANCE, places=6)
        self.assertAlmostEqual(position[1], head[1] - core.CARD_DROP, places=6)
        ahead = m.forward(self.HEAD[1])
        self.assertGreater(m.dot(m.normalized(flat), m.normalized((ahead[0], 0.0, ahead[2]))), 0.999)
        z = m.qrot(turn, (0.0, 0.0, 1.0))  # (the picture faces +Z: towards you, level)
        self.assertAlmostEqual(z[1], 0.0, places=6)
        self.assertGreater(m.dot(z, m.normalized((-flat[0], 0.0, -flat[2]))), 0.999)
        x = m.qrot(turn, (1.0, 0.0, 0.0))
        self.assertAlmostEqual(x[1], 0.0, places=6)  # (no roll)

    def test_a_tilted_head_still_puts_it_level_ahead(self):
        down = m.qmul(self.HEAD[1], m.axis_angle((1.0, 0.0, 0.0), math.radians(-60.0)))
        position, _turn = core.card_pose((self.HEAD[0], down))
        self.assertAlmostEqual(position[1], self.HEAD[0][1] - core.CARD_DROP, places=6)
        straight_down = ((0.0, 1.6, 0.0), m.axis_angle((1.0, 0.0, 0.0), math.radians(-90.0)))
        position, _turn = core.card_pose(straight_down)
        self.assertAlmostEqual(m.length((position[0], 0.0, position[2])), core.CARD_DISTANCE, places=3)

    def test_looked_away(self):
        position, _turn = core.card_pose(self.HEAD)
        self.assertFalse(core.looked_away(self.HEAD, position))
        behind = (self.HEAD[0], m.qmul(self.HEAD[1], m.axis_angle((0.0, 1.0, 0.0), math.pi)))
        self.assertTrue(core.looked_away(behind, position))
        self.assertFalse(core.looked_away(self.HEAD, self.HEAD[0]))  # (at the eye: never)

    def test_place_over_time(self):
        place = core.CardPlace(move_after=1.0)
        self.assertIsNone(place.update(None, 0.0))  # (no head pose yet)
        first = place.update(self.HEAD, 0.0)
        self.assertEqual(place.moves, 1)
        behind = (self.HEAD[0], m.qmul(self.HEAD[1], m.axis_angle((0.0, 1.0, 0.0), math.pi)))
        self.assertEqual(place.update(behind, 1.0), first)  # (just turned round: stays)
        self.assertEqual(place.update(behind, 1.9), first)
        self.assertEqual(place.update(self.HEAD, 2.0), first)  # (looked back in time: the clock starts again)
        place.update(behind, 3.0)
        moved = place.update(behind, 4.0)  # (away for 1 s: in front of you again)
        self.assertNotEqual(moved, first)
        self.assertEqual(place.moves, 2)
        self.assertFalse(core.looked_away(behind, moved[0]))
        place.hide()
        again = place.update(self.HEAD, 5.0)  # (it came back: in front of you at once)
        self.assertEqual(again, first)
        self.assertEqual(place.moves, 3)

    def test_card_words(self):
        first, second = core.START_CARD
        for word in ("≡", "New", "Open", "Recent"):
            self.assertIn(word, first)
        self.assertIn("left controller", second)


class WordsTest(unittest.TestCase):
    def test_updates(self):
        # (installed in the headset, never from a PC: Luca, 2026-12-21)
        # (the fallback when no browser opens: the update check offers the .apk itself)
        for text in (core.UPDATES_TEXT, core.PHONE_UPDATES_TEXT):
            self.assertIn(".apk", text)
            self.assertIn(core.RELEASES_PAGE, text)
        self.assertNotIn("Quest", core.PHONE_UPDATES_TEXT)
        every = core.UPDATES_TEXT + core.PHONE_UPDATES_TEXT + core.AUTO_CHECK_OFF
        self.assertNotIn("adb", every)
        self.assertNotIn("PC", every)

    def test_folders(self):
        self.assertIn("/sdcard/Documents/Fission 180 Designs", core.where_text("/sdcard/Documents/Fission 180 Designs"))
        self.assertIn("/x", core.saved_in_text("/x"))

    def test_no_word_a_test_reads_as_a_problem(self):
        # (the GUI tests' report scan: harness._report_errors)
        texts = [core.AUTO_CHECK_OFF, core.UPDATES_TEXT, core.PHONE_UPDATES_TEXT, core.where_text("/x"), core.saved_in_text("/x"),
                 core.ON_THE_PC, core.NO_RECENT, core.ON_THE_PHONE, core.PHONE_REFUSED] + list(core.START_CARD)
        for text in texts:
            low = text.lower()
            for word in ("error", "exception", "traceback", "failed", "invalid"):
                self.assertNotIn(word, low, text)


class CameraOnly(unittest.TestCase):
    """What only moves the 3D view's camera is not offered in VR on the Quest; Fit is."""

    def test_the_view_page(self):
        from fission180 import vr_menus_core

        entries = vr_menus_core.nav_entries(cfg.NAV_BAR, lambda entry, path: (True, False),
                                            left_out=core.CAMERA.left_out_entry)
        menu = vr_menus_core.ViewMenu(entries)
        labels = [button.label for button in menu.buttons]
        for gone in ("Constrained Orbit", "Look At", "Pan", "Zoom", "Zoom Window", "Multiple Views"):
            self.assertNotIn(gone, labels)
        for kept in ("Fit", "Display Settings", "Layout Grid", "Snap to Grid"):
            self.assertIn(kept, labels)
        fit = next(button for button in menu.buttons if button.label == "Fit")
        self.assertEqual(cfg.NAV_BAR[fit.action[1][0]]["label"], "Fit")  # (its place in the bar is kept)

    def test_the_marking_menu_s_list(self):
        labels = [entry["label"] for entry in core.CAMERA.keep_items(cfg.MARKING_LIST, cfg.SEP) if entry is not cfg.SEP]
        # (Select Other works in the headset too: vr_pointer's a_row)
        self.assertEqual(labels, ["Redo", "Fillet", "Measure", "Hide", "Show All", "Fit",
                                  "Find in Browser", "Select Other"])


if __name__ == "__main__":
    unittest.main()
