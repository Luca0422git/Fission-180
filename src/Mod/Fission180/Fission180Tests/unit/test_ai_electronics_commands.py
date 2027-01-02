# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every command of the ELECTRONICS ribbon tabs and every entry of the editors' menus has an AI call that does the same, or a reason
here why it has none. A new command fails this test until it is in one of the tables below."""

import ast
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fission180 import ribbon_config  # noqa: E402
from fission180.ai import catalog  # noqa: E402

DESIGN, FILES, EXPORT, INFO = "electronics_design", "electronics_library_files", "electronics_export", "electronics_info"
SCH, PCB, PART, LIB = "electronics_schematic", "electronics_board", "electronics_part", "electronics_library"
CHECK, SIM, TO3D, PICTURE, MINE = "electronics_check", "electronics_simulate", "electronics_to_design", "electronics_picture", "my_library"

# {the command without "Fission180_": the tool and the words of its operation or arguments}
DOES = {
    "NewElectronicsDesign": (DESIGN, "new"), "ElecImport": (DESIGN, "open"), "ElecExportKiCad": (EXPORT, "kicad"),
    "ElecLibrary": (LIB, "search"), "ElecLibUpdateAll": (PART, "update"), "Elec3DPCB": (TO3D,),
    # the schematic
    "ElecSchPlace": (SCH, "place"), "ElecSchMove": (SCH, "move"), "ElecSchNet": (SCH, "connect", "wire"), "ElecSchName": (SCH, "name_net"),
    "ElecSchLabel": (SCH, "label"), "ElecSchJunction": (SCH, "connect"), "ElecSchNoConnect": (SCH, "no_connect"),
    "ElecSchNetBreakout": (SCH, "breakout", "refs"), "ElecSchBus": (SCH, "bus"), "ElecSchBusBreakout": (SCH, "breakout", "at"),
    "ElecSchModule": (SCH, "sheet"), "ElecSchSheet": (SCH, "sheet"), "ElecSchPort": (SCH, "label", "kind"), "ElecSchRotate": (SCH, "move", "angle"),
    "ElecSchMirror": (SCH, "move", "mirror"), "ElecSchAlign": (SCH, "move", "at"), "ElecSchValue": (SCH, "set", "value"),
    "ElecSchAttribute": (SCH, "set", "fields"), "ElecSchReplace": (SCH, "replace"), "ElecSchPinSwap": (SCH, "swap"),
    "ElecSchGateSwap": (SCH, "swap"), "ElecSchMiter": (SCH, "miter"), "ElecSchSplit": (SCH, "split"), "ElecSchOptimize": (SCH, "optimize"),
    "ElecSchRenumber": (SCH, "number"), "ElecSchDelete": (SCH, "delete"), "ElecSchText": (SCH, "text"),
    "ElecSchLine": (SCH, "draw", "line"), "ElecSchArc": (SCH, "draw", "arc"), "ElecSchCircle": (SCH, "draw", "circle"),
    "ElecSchRectangle": (SCH, "draw", "rect"), "ElecSchPolygon": (SCH, "draw", "poly"), "ElecSchERC": (CHECK, "erc"),
    "ElecSchErrors": (CHECK, "erc"), "ElecSchClass": (PCB, "net_class"), "ElecSchScript": (SCH, "ops"), "ElecSchInfo": (INFO, "pins"),
    "ElecSchFind": (INFO, "refs", "nets"), "ElecSimModel": (SCH, "set", "fields"), "ElecSimSource": (SIM, "supplies"), "ElecSimulate": (SIM, "analysis"),
    "ElecSimVoltage": (SIM, "curves"), "ElecSimPhase": (SIM, "curves"),
    # the board
    "ElecPcbShape": (PCB, "outline", "cutout"), "ElecPcbMove": (PCB, "place"), "ElecPcbHole": (PCB, "hole"), "ElecPcbLock": (PCB, "lock"),
    "ElecPcbLockAll": (PCB, "lock", "everything"), "ElecPcbRoute": (PCB, "route", "points"), "ElecPcbPair": (PCB, "route_pair"),
    "ElecPcbMultiple": (PCB, "route", "points"), "ElecPcbVia": (PCB, "via"), "ElecPcbStitch": (PCB, "stitch"), "ElecPcbFanout": (PCB, "fanout", "refs"),
    "ElecPcbFanoutNet": (PCB, "fanout", "net"), "ElecPcbRatsnest": (INFO, "routing"), "ElecPcbQuickWire": (PCB, "route", "from"),
    "ElecPcbQuickNet": (PCB, "route", "net"), "ElecPcbQuickMany": (PCB, "autoroute", "nets"), "ElecPcbAuto": (PCB, "autoroute"),
    "ElecPcbRipup": (PCB, "delete", "at"), "ElecPcbRipupNet": (PCB, "unroute", "net"), "ElecPcbRipupPath": (PCB, "unroute", "at"),
    "ElecPcbRipupAll": (PCB, "unroute", "everything"), "ElecPcbPour": (PCB, "pour", "points"), "ElecPcbPourOutline": (PCB, "pour"),
    "ElecPcbKeepout": (PCB, "keepout"), "ElecPcbRotate": (PCB, "place", "angle"), "ElecPcbFlip": (PCB, "place", "side"),
    "ElecPcbAlignLeft": (PCB, "place", "at"), "ElecPcbAlignRight": (PCB, "place", "at"), "ElecPcbAlignTop": (PCB, "place", "at"),
    "ElecPcbAlignBottom": (PCB, "place", "at"), "ElecPcbAlignColumn": (PCB, "place", "at"), "ElecPcbAlignRow": (PCB, "place", "at"),
    "ElecPcbSpreadX": (PCB, "place", "at"), "ElecPcbSpreadY": (PCB, "place", "at"), "ElecPcbArray": (PCB, "hole", "via", "draw"),
    "ElecPcbName": (SCH, "set", "name"), "ElecPcbValue": (SCH, "set", "value"), "ElecPcbReplace": (PCB, "replace"), "ElecPcbMiter": (PCB, "miter"),
    "ElecPcbSplit": (PCB, "split"), "ElecPcbOptimize": (PCB, "optimize"), "ElecPcbSlice": (PCB, "slice"), "ElecPcbDelete": (PCB, "delete"),
    "ElecPcbLine": (PCB, "draw", "line"), "ElecPcbText": (PCB, "text"), "ElecPcbArc": (PCB, "draw", "arc"), "ElecPcbCircle": (PCB, "draw", "circle"),
    "ElecPcbRectangle": (PCB, "draw", "rect"), "ElecPcbPolygon": (PCB, "draw", "poly"), "ElecPcbDimension": (PCB, "dimension"),
    "ElecPcbRules": (PCB, "rules"), "ElecPcbDrc": (CHECK, "drc"), "ElecPcbErrors": (CHECK, "drc"), "ElecPcbClasses": (PCB, "net_class"),
    "ElecPcbStack": (PCB, "layers", "count", "thickness"), "ElecPcbInfo": (INFO, "board"), "ElecPcbShow": (PICTURE, "nets", "refs"),
    "ElecCamPreview": (PICTURE, "layers"), "ElecFabrication": (EXPORT, "gerber"), "ElecBom": (EXPORT, "bom"), "ElecPositions": (EXPORT, "positions"),
    # the board in 3D
    "ElecPush3DOptions": (TO3D, "show"), "Elec3DSettings": (TO3D, "show"), "ElecLinkOutline": (TO3D, "outline"), "ElecLinkAgain": (TO3D, "outline"),
    "ElecAssociativePCB": (TO3D, "outline"), "ElecIndependentPCB": (TO3D, "outline", "follow"), "ElecHole3D": (PCB, "hole"),
    "ElecEnclosure": (TO3D, "enclosure"), "ElecMovePart": (PCB, "place"), "ElecFlipPart": (PCB, "place", "side"),
    # the library
    "ElecLibComponent": (LIB, "make"), "ElecLibSymbol": (LIB, "make", "pins"), "ElecLibFootprint": (PART, "pads"), "ElecLibPackage": (PART, "model"),
    "ElecLibGenerator": (PART, "package"), "ElecLibPin": (PART, "pins"), "ElecLibPinArray": (PART, "pins"), "ElecLibPadSMD": (PART, "pads"),
    "ElecLibPadSMDArray": (PART, "pads"), "ElecLibPadPTH": (PART, "pads"), "ElecLibPadPTHArray": (PART, "pads"), "ElecLibHole": (PART, "pads"),
    "ElecLibAlign": (PART, "model", "turn"), "ElecLibConnect": (PART, "connect"), "ElecLibVariant": (PART, "variant"), "ElecLibPrefix": (PART, "prefix"),
    "ElecLibAttribute": (PART, "fields"),
    "MyLibrary": (MINE, "search"), "AddToMyLibrary": (MINE, "add"),
}
WINDOW = "shows another window or panel; the AI works in all of them at once"
VIEW = "how the person's window looks; the AI has pictures of its own (electronics_picture)"
MOUSE = "a way to click or choose; the AI names what it means"
JUDGE = "the person's own judgement: an AI that could silence a finding would hide its own mistakes"
CLIPBOARD = "the clipboard is the person's; the AI places or draws what it wants again"
NOT = {
    "ElecSwitchSchematic": WINDOW, "ElecSwitchPCB": WINDOW, "ElecPush2D": WINDOW,
    "ElecPcbUpdate": "the board has followed every AI call already (ecad/sync.py): there is nothing to push",
    "ElecSchSelect": MOUSE, "ElecPcbSelect": MOUSE, "ElecSchGrid": VIEW, "ElecSchLayers": VIEW, "ElecPcbGrid": VIEW, "ElecPcbLayers": VIEW,
    "ElecPcbBelow": VIEW, "ElecPcbMeasure": "electronics_info answers every place in mm: a distance is their difference",
}

# The menus: {file: the functions that make them}. An entry below is its words, or "file: words" where they mean something else there.
MENUS = {
    "electronics_sch_ui.py": ("_menu", "align", "class_entries", "fix_of"),
    "electronics_sch_panels.py": ("_menu", "entries"),
    "electronics_pcb_editor.py": ("menu_at",),
    "electronics_pcb_panels.py": ("entries",),
    "electronics_library_ui.py": ("_menu", "list_menu"),
    "electronics_browser.py": ("build_menu",),
    "electronics_my_library_ui.py": ("__init__",),
    "my_library_ui.py": ("_build", "_details"),
}
MENU_DOES = {
    "Value": (SCH, "set", "value"), "Name": (SCH, "set", "name"), "Unit": (SCH, "swap"), "Label": (SCH, "label"), "Class": (PCB, "net_class"),
    "Update Sheet Pins": (SCH, "label", "kind"), "Edit": (SCH, "set", "fields"), "Move": (SCH, "move"), "Rotate": (SCH, "move", "angle"),
    "Mirror": (SCH, "move", "mirror"), "Delete": (SCH, "delete"), "Place Component": (SCH, "place"), "Net": (SCH, "connect"),
    "Left": (SCH, "move"), "Middle": (SCH, "move"), "Right": (SCH, "move"), "Top": (SCH, "move"), "Centre": (SCH, "move"), "Bottom": (SCH, "move"),
    "To the Grid": (SCH, "move"), "New Class": (PCB, "net_class"), "Add Power Flag": (SCH, "place"), "Mark as Unused": (SCH, "no_connect"),
    "New Sheet": (SCH, "sheet"), "Rename": (SCH, "sheet", "name"), "Delete Sheet": (SCH, "delete", "sheet"),
    "Rotate 90\u00b0": (PCB, "place", "angle"), "Turn Over to the Other Side": (PCB, "place", "side"), "Replace": (PCB, "replace"),
    "Ripup": (PCB, "delete", "at"), "Ripup from Pad to Pad": (PCB, "unroute", "at"), "Ripup the Whole Net": (PCB, "unroute", "net"),
    "Split Here": (PCB, "split"), "Pour Settings": (PCB, "pour"), "Lock": (PCB, "lock"), "Unlock": (PCB, "lock", "on"), "Align": (PCB, "place", "at"),
    "Left Edges": (PCB, "place"), "Right Edges": (PCB, "place"), "Top Edges": (PCB, "place"), "Bottom Edges": (PCB, "place"),
    "Middles in a Column": (PCB, "place"), "Middles in a Row": (PCB, "place"), "Spread Evenly Across": (PCB, "place"),
    "Spread Evenly Down": (PCB, "place"), "Route Manual": (PCB, "route"),
    "Pin": (PART, "pins"), "Line": (PART, "draw_symbol", "line"), "Rectangle": (PART, "draw_symbol", "rect"), "Circle": (PART, "draw_symbol", "circle"),
    "Arc": (PART, "draw_symbol", "arc"), "Polygon Shape": (PART, "draw_symbol", "poly"), "Text": (PART, "draw_symbol", "draw_footprint", "text"),
    "SMD Pad": (PART, "pads"), "PTH Pad": (PART, "pads"), "Hole": (PART, "pads"), "Edit a Copy": (PART, "copy"), "New Variant": (PART, "variant"),
    "Delete from Library": (PART, "delete"), "Delete this Symbol": (PART, "delete"), "Delete this Footprint": (PART, "delete"), "Place in Schematic": (SCH, "place"), "Update Placed": (PART, "update", "parts"),
    "Update All from Libraries": (PART, "update"), "Import Library": (FILES, "import"), "Import Library Folder": (FILES, "import"),
    "Export as KiCad Library": (FILES, "export"), "Copy to My Library": (FILES, "keep"), "Libraries on This Computer": (FILES, "libraries"),
    "Add File": (MINE, "add"), "Add Folder": (FILES, "libraries", "path"), "Take Off the List": (FILES, "forget"), "Insert": (MINE, "insert"),
    "my_library_ui: Edit": (MINE, "edit"), "electronics_browser: Rename": (DESIGN, "rename"), "electronics_browser: Delete": (DESIGN, "delete"),
    "electronics_library_ui: Rename": (PART, "rename"), "electronics_library_ui: Move": (PART, "pins", "pads", "replace"),
    "electronics_library_ui: Rotate": (PART, "pads", "replace"), "electronics_library_ui: Mirror": (PART, "pads", "replace"),
    "electronics_library_ui: Delete": (PART, "pads", "replace"), "electronics_pcb_editor: Move": (PCB, "place"),
    "electronics_pcb_editor: Delete": (PCB, "delete"),
}
MENU_NOT = {
    "Approve": JUDGE, "Disapprove": JUDGE, "Approve All": JUDGE, "Accept This": JUDGE, "Not Accepted Any More": JUDGE,
    "Do Not Report": JUDGE, "Report It as a Warning": JUDGE, "Report It as an Error": JUDGE,
    "Go There": VIEW, "Show in Errors": VIEW, "Properties": WINDOW, "Open Sheet": WINDOW, "Leave Sheet": WINDOW, "Hide": VIEW,
    "View from Above": VIEW, "View from Below": VIEW, "Show in the Schematic": WINDOW, "Open Schematic": WINDOW, "Open 2D PCB": WINDOW,
    "Show 3D PCB": WINDOW, "Show on the Board": VIEW, "Open": WINDOW, "Show Folder": WINDOW, "Open the Folder": WINDOW,
    "Cut": CLIPBOARD, "Copy": CLIPBOARD, "Paste": CLIPBOARD,
    "Group": "things that move together under the mouse; the AI moves all it names", "Ungroup": "see Group",
    "Open Web Page": "the person's browser; the address is in what my_library search answers",
    "Change Folder": "where the person keeps their files", "Use the Standard Folder": "where the person keeps their files",
    "Remove": "takes the person's kept part away, and Undo cannot bring it back: the window asks first",
}


def words_of(tool):
    """Every choice and argument name of a tool."""
    found = set()

    def walk(node):
        found.update(one for one in node.get("enum") or () if isinstance(one, str))
        for name, inner in (node.get("properties") or {}).items():
            found.add(name)
            walk(inner)
        if isinstance(node.get("items"), dict):
            walk(node["items"])

    walk(catalog.tool(tool)["input_schema"])
    return found


def commands():
    """The names of the electronics commands: the ribbon's, and all that the window's files register."""
    found = set()
    for tab in ribbon_config.TABS:
        if str(tab["id"]).startswith("elec_"):
            for group in tab["groups"]:
                for one in group["items"]:
                    names = one.get("command") if isinstance(one, dict) else None
                    names = [names] if isinstance(names, str) else names or ()
                    found.update(name for name in names if re.match("Fission180_(Elec|NewElec)", name))
    for file in os.listdir(os.path.join(ROOT, "fission180")):
        if re.match(r"(electronics_.*|my_library)_ui\.py$", file):
            with open(os.path.join(ROOT, "fission180", file), encoding="utf-8") as handle:
                found.update(re.findall(r'"(Fission180_\w+)"\s*:', handle.read()))
    return {name[len("Fission180_"):] for name in found}


def plain(node):
    """The words of an entry: "Move\\tM" and "Name..." without what follows; None when they are not written there."""
    if isinstance(node, ast.IfExp):
        return plain(node.body) + plain(node.orelse)
    if isinstance(node, ast.BinOp):
        node = node.left
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and node.args:
        node = node.args[0]
    if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
        return []
    text = re.split(r"\t|\.\.\.| ?\"?(?:%s|\{\w+\})| \\\"", node.value)[0].strip()
    return [text] if re.search("[A-Za-z]", text) else []


def entries(file, functions):
    with open(os.path.join(ROOT, "fission180", file), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    found = set()
    for there in ast.walk(tree):
        if not (isinstance(there, ast.FunctionDef) and there.name in functions):
            continue
        given = {node.targets[0].id: node.value for node in ast.walk(there) if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
        for node in ast.walk(there):
            if isinstance(node, ast.Tuple) and len(node.elts) > 1:
                second = node.elts[1]
                if isinstance(node.elts[0], ast.Name) and isinstance(second, ast.Lambda):  # (words = tr(...), then its entry)
                    found.update(plain(given.get(node.elts[0].id)))
                if there.name == "__init__" and len(node.elts) == 4 and plain(second):
                    found.update(plain(second))  # (name, text, tip, run)
                elif isinstance(second, (ast.Lambda, ast.Attribute, ast.List, ast.ListComp, ast.Call, ast.Name)) or (isinstance(second, ast.Constant) and there.name == "align"):
                    found.update(plain(node.elts[0]))
                elif there.name == "build_menu" and isinstance(second, ast.Constant) and str(second.value).startswith("elec_"):
                    found.update(plain(node.elts[0]))
            elif isinstance(node, ast.Call) and node.args:
                name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                if name in ("add", "addAction", "_button", "QPushButton"):
                    found.update(plain(node.args[0]))
    return found


class EveryCommand(unittest.TestCase):
    def test_the_ribbon(self):
        there = commands()
        self.assertGreater(len(there), 130)
        self.assertEqual(sorted(there - set(DOES) - set(NOT)), [], "a new command: give an AI tool an operation for it, or say here why not")
        self.assertEqual(sorted((set(DOES) | set(NOT)) - there), [], "no command has this name any more")
        self.assertEqual(set(DOES) & set(NOT), set())

    def test_the_menus(self):
        known, there = set(MENU_DOES) | set(MENU_NOT), {}
        for file, functions in MENUS.items():
            found = entries(file, functions)
            self.assertTrue(found, file)
            own = {text: "%s: %s" % (file[:-3], text) for text in found}
            there.update({own[text] if own[text] in known else text: file for text in found})
        self.assertEqual({text: file for text, file in there.items() if text not in known}, {}, "a new entry: see test_the_ribbon")
        self.assertEqual(sorted(known - set(there)), [], "no menu has this entry any more")
        self.assertEqual(set(MENU_DOES) & set(MENU_NOT), set())

    def test_what_does_it_is_there(self):
        words = {}
        for table in (DOES, MENU_DOES):
            for name, (tool, *used) in table.items():
                have = words.setdefault(tool, words_of(tool))
                self.assertEqual([one for one in used if one not in have], [], "%s: %s" % (name, tool))


if __name__ == "__main__":
    unittest.main()
