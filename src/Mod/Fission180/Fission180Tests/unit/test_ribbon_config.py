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


def _text(node):
    """A menu entry's words: a string, or one put together with %."""
    import ast

    return isinstance(getattr(node, "left", node), ast.Constant) and isinstance(getattr(node, "left", node).value, str)


def _plain_no(node):
    """An expression that can only be True or False: a comparison, not, bool(...), False."""
    import ast

    return (isinstance(node, (ast.Compare,)) or isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not)
            or isinstance(node, ast.Constant) and node.value is False
            or isinstance(node, ast.Call) and getattr(node.func, "id", "") == "bool")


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

    def test_a_grey_electronics_entry_says_why(self):
        """What does not work is grey with its reason: one or two plain sentences, and what to use instead."""
        bad, seen = [], 0
        for tab in cfg.TABS:
            for part in tab["groups"]:
                for entry in cfg.iter_items(part["items"]):
                    names = entry.get("command")
                    names = [names] if isinstance(names, str) else list(names or ())
                    if not (tab["id"].startswith("elec_") or any("_Elec" in name for name in names)):
                        continue
                    seen += 1
                    note = entry.get("note") or ""
                    if not names and not (20 <= len(note) <= 160 and note.endswith(".") and note[0].isupper()):
                        bad.append("%s > %s > %s: %r" % (tab["id"], part["title"], entry["label"], note))
        self.assertGreater(seen, 100)
        self.assertEqual(bad, [], "grey for good without a reason")

    def test_electronics_menus_say_why_an_entry_is_grey(self):
        """The editors' own menus (electronics_canvas.fill_menu): the third value is True or a reason, never a plain False."""
        import ast
        import glob

        bad = []
        for path in glob.glob(os.path.join(ROOT, "fission180", "electronics_*.py")):
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Tuple) and len(node.elts) in (3, 4) and _text(node.elts[0])):
                    continue
                run, may = node.elts[1], node.elts[2]
                if isinstance(run, (ast.Lambda, ast.Attribute)) and _plain_no(may):
                    bad.append("%s:%d" % (os.path.basename(path), node.lineno))
        self.assertEqual(bad, [], "a grey menu entry without a reason")

    def test_press_pull_is_listed_with_q(self):
        modify = cfg.SOLID_MODIFY
        entry = cfg.find(modify, "Press Pull")
        self.assertEqual(entry["key"], "Q")
        self.assertEqual(modify["items"][0], entry, "Press Pull is first in Fusion's MODIFY menu")


if __name__ == "__main__":
    unittest.main()
