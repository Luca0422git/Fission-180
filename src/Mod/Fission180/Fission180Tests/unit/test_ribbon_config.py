# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ribbon layout data. Runs without FreeCAD."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import config, construct, cooling_core, ribbon_config as cfg, ui_icon_path  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
# Every command name FreeCAD 1.1.4 registers (with all workbench GUIs loaded).
with open(os.path.join(HERE, "freecad_1_1_4_commands.txt"), encoding="utf-8") as handle:
    FREECAD_COMMANDS = {line.strip() for line in handle if line.strip()}
FISSION180_COMMANDS = {
    "Fission180_NewDesign",
    "Fission180_NewSketch",
    "Fission180_CommandSearch",
    "Fission180_ToggleTimeline",
    "Fission180_ResetShortcuts",
    "Fission180_Diagnostics",
    "Fission180_VR",
    "Fission180_PressPull",
    "Fission180_Extrude",
    "Fission180_ChangeParameters",
    "Fission180_3DPrint",
} | {"Fission180_Construct_" + key for key in construct.PRESETS}


def _module_commands():
    """Names in the COMMANDS = {...} table of every fission180/*_ui.py (auto-registered)."""
    import ast

    names = set()
    package = os.path.join(ROOT, "fission180")
    for filename in os.listdir(package):
        if not filename.endswith("_ui.py"):
            continue
        with open(os.path.join(package, filename), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        for node in tree.body:
            if (
                isinstance(node, ast.Assign)
                and any(getattr(t, "id", "") == "COMMANDS" for t in node.targets)
                and isinstance(node.value, ast.Dict)
            ):
                names |= {k.value for k in node.value.keys if isinstance(k, ast.Constant)}
    return names


FISSION180_COMMANDS |= _module_commands()
FISSION180_COMMANDS |= set(cooling_core.setup_commands(object)) | set(cooling_core.results_commands(object))


def all_groups():
    seen = []
    for tab in cfg.TABS:
        for grp in tab["groups"]:
            if all(grp is not g for g in seen):
                seen.append(grp)
    return seen


class RibbonConfigTests(unittest.TestCase):
    def test_every_icon_exists(self):
        missing = sorted(
            {
                i["icon"]
                for i in cfg.all_items()
                if i.get("icon") and not os.path.isfile(ui_icon_path(i["icon"]))
            }
        )
        for grp in all_groups():
            for entry in grp["items"]:
                if entry and entry.get("submenu") is not None and entry.get("icon"):
                    if not os.path.isfile(ui_icon_path(entry["icon"])):
                        missing.append(entry["icon"])
        self.assertEqual(missing, [], "run tools/fission180/make_icons.py or fix the names")

    def test_big_buttons_exist_in_their_menu(self):
        for grp in all_groups():
            for label in grp["big"]:
                self.assertIsNotNone(cfg.find(grp, label), "%s: %s" % (grp["title"], label))

    def test_mapped_commands_exist_in_freecad_1_1_4(self):
        known = FREECAD_COMMANDS | FISSION180_COMMANDS | {"__menu__"}
        wrong = []
        for entry in cfg.all_items():
            names = cfg.command_names(entry["command"])
            if names and not any(n in known for n in names):
                wrong.append("%s -> %s" % (entry["label"], "/".join(names)))
        self.assertEqual(wrong, [])

    def test_shortcut_targets_exist(self):
        known = FREECAD_COMMANDS | FISSION180_COMMANDS
        self.assertEqual([n for n in config.SHORTCUTS if n not in known], [])

    def test_no_duplicate_shortcut_keys(self):
        keys = list(config.SHORTCUTS.values())
        self.assertEqual(len(keys), len(set(keys)))

    def test_sketch_tab_is_contextual(self):
        sketch = [t for t in cfg.TABS if t["id"] == "sketch"][0]
        self.assertTrue(sketch.get("contextual"))
        self.assertIn("FINISH SKETCH", [g["title"] for g in sketch["groups"]])

    def test_solid_tab_matches_fusion_group_order(self):
        solid = [t for t in cfg.TABS if t["id"] == "solid"][0]
        titles = [g["title"] for g in solid["groups"]]
        # (wave 7) Fusion: CREATE, (AUTOMATE), MODIFY, ASSEMBLE, CONFIGURE, CONSTRUCT,
        # INSPECT, INSERT, SELECT; ASSEMBLE stood after INSERT (book parity report)
        self.assertEqual(
            titles,
            [
                "CREATE",
                "MODIFY",
                "ASSEMBLE",
                "CONFIGURE",
                "CONSTRUCT",
                "INSPECT",
                "INSERT",
                "SELECT",
            ],
        )

    def test_sketch_modify_ends_with_change_parameters(self):
        labels = [e["label"] for e in cfg.SKETCH_MODIFY["items"] if e]
        self.assertEqual(labels[-1], "Change Parameters")
        self.assertIs(
            cfg.SKETCH_MODIFY["items"][-1], cfg.find(cfg.SOLID_MODIFY, "Change Parameters")
        )

    def test_press_pull_is_listed_with_q(self):
        modify = cfg.SOLID_MODIFY
        entry = cfg.find(modify, "Press Pull")
        self.assertEqual(entry["key"], "Q")
        self.assertEqual(modify["items"][0], entry, "Press Pull is first in Fusion's MODIFY menu")


if __name__ == "__main__":
    unittest.main()
