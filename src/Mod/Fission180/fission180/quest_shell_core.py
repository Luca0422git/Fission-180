# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of the Quest's "shell": what Fission shows around the design when it runs on a Meta
Quest (Quest mode, fission180/quest_mode.py). fission180/quest_shell.py puts them in place, on the
Quest only (a PC never changes); fission180/vr_start_card.py draws the start card. Pure Python:
unit tested in Fission180Tests/unit/test_quest_shell_core.py (no FreeCAD, no Qt).

Luca's choices for the first Quest version (2026-12-14): a proper modeling program; drawings,
Simulation, Manufacture, DWG and video export stay on the PC (and Electronics, 2026-12-24: its
schematic and board are flat pages, like a drawing). The finish audit's should-fix
items (.fission180-cache/quest-native/finish-audit/audit.json) this answers:

- Start screen: with no design in front VR's world was empty, with no hint. A small card in
  front of you says where to start (START_CARD), and the ≡ menu's quick-access row has Recent
  where Home was (QUICK: Home is a tab VR cannot show); its Recent page lists Home's recent
  designs (recent_rows), so they open from VR.
- What the first Quest version leaves out is not offered: the Simulation, Manufacture, Electronics and Generative
  Design workspaces, the drawing, simulation, manufacture, electronics and generative toolbar tabs, New Drawing, Publish Video,
  the palette's VR item (VR is already on and cannot be ended there), DWG export (left_out_*,
  keep_items). One line says where they are (ON_THE_PC). A design that has a drawing, a study,
  a setup or a circuit board still opens, and keeps them: they are only not listed.
- Updates: the Quest app is updated by installing its new .apk in the headset: the update check offers
  a newer release's .apk and the browser downloads it (fission180/android_update.py); UPDATES_TEXT
  says how to do it by hand when no browser opens.
- Folders: the Quest has no file browser to open, so "Open the folder afterwards" is unticked
  and hidden, 3D Print saves a file only, and "Show in Folder" says where the file is instead
  (where_text).

The same APK on a phone or tablet (flat mode, fission180/flat_mode.py) leaves out less: only
what it cannot do, Simulation, Generative Design, Manufacture and DWG export (PHONE, one LeaveOut as the Quest's
QUEST is; ON_THE_PHONE). fission180/quest_shell.py install_phone puts that in place.
"""

import math
import os

from . import vr_math as m

# -- what the first Quest version leaves out ------------------------------------------------------
ON_THE_PC = "Drawings, Simulation, Generative Design, Manufacture and Electronics are on the PC"
# ribbon_ui.WORKSPACES' ids not offered
LEFT_OUT_WORKSPACES = ("simulation", "manufacture", "electronics", "generative")  # (generative: no SciPy, no solver)
# ribbon_config.TABS' ids not offered (their workspace, or a drawing sheet, brings them)
LEFT_OUT_TABS = ("drawing", "sim_setup", "sim_results", "cam_milling", "gen_design",
                 "elec_schematic", "elec_pcb", "elec_pcb3d", "elec_library")
# commands not offered wherever an entry runs them (the tabs above hold the rest of their kind)
LEFT_OUT_COMMANDS = frozenset((
    "Fission180_NewDrawing",  # File > New Drawing, the browser's Create Drawing
    "Fission180_NewDrawingFromAnimation",
    "Fission180_NewDrawingTemplate",
    "Fission180_DrawingExportDWG",
    "Fission180_DrawingPrint",  # (no printer there: Export PDF)
    "Fission180_AnimPublishVideo",  # (and the 3D view renders no frames on the Quest anyway)
    "Fission180_VR",  # VR is the only screen: it is on and cannot be ended (quest_mode)
    "Fission180_Sim",  # (the workspaces' own entry commands)
    "Fission180_Cam",
    "Fission180_NewElectronicsDesign",  # (its pages are flat windows beside the 3D view, which VR does not show)
    "Fission180_ElecAssociativePCB",
    "Fission180_ElecIndependentPCB",
    "Std_AddonMgr",  # (FreeCAD's Add-on Manager is not in the APK)
    "Fission180_SelectOther",  # what is under the laser: picked from the palette, that is the palette
))
LEFT_OUT_EXPORT_TYPES = ("DWG",)  # (the Export dialog's Type list: a DWG needs a PC program)
LEFT_OUT_BROWSER = ("Create Drawing",)  # the browser's right-click entries
SEPARATOR = "-"  # (browser_core's menus)


ENTRY_COMMANDS = {"generative": "Fission180_GenWorkspace"}  # (a workspace's entry command not named after its id)


def _names(command):
    """The command names an entry's command slot may run ("Name", "Name#2", ("A", "B"), None)."""
    if command is None:
        return []
    names = [command] if isinstance(command, str) else list(command)
    return [str(name).partition("#")[0] for name in names]


def _item_names(items):
    """Every command name the entries of a menu run (submenus too; separators skipped)."""
    for entry in items:
        if not isinstance(entry, dict):
            continue
        if "submenu" in entry:
            yield from _item_names(entry["submenu"])
        else:
            yield from _names(entry.get("command"))


def tab_commands(tabs, tab_ids):
    """The commands only the tabs `tab_ids` of `tabs` (ribbon_config.TABS) offer: in a group of
    theirs and in no group of another tab (INSPECT and SELECT, which every tab has, stay)."""
    inside, outside = set(), set()
    for tab in tabs:
        names = inside if tab.get("id") in tab_ids else outside
        for group in tab.get("groups", ()):
            names.update(_item_names(group.get("items", ())))
    return frozenset(inside - outside)


class LeaveOut:
    """What Fission leaves out on one kind of device, and the one line that says where it is
    (ON_THE_PC): the Quest's (QUEST: this module's LEFT_OUT_* names, and its functions below) and
    a phone's or tablet's (PHONE). The hooks that use it (vr_menus, ribbon_ui, search_ui...) take
    one of these, or this module (the Quest's). The ribbon's own data is never changed.

    workspaces: ribbon_ui.WORKSPACES ids; tabs: ribbon_config.TABS ids; commands: names;
    of_tabs: True to leave out, too, every command only the left-out tabs offer (tab_commands,
    from ribbon_config.TABS the first time it is asked); export_types: the Export dialog's Type
    names; browser: the browser's right-click entries."""

    def __init__(self, on_the_pc, workspaces=(), tabs=(), commands=(), of_tabs=False, export_types=(),
                 browser=()):
        self.ON_THE_PC = on_the_pc
        self.workspaces = tuple(workspaces)
        self.tabs = tuple(tabs)
        self.commands = frozenset(commands)
        # (the command that enters a workspace goes with it: the search finds it from everywhere)
        self.workspace_commands = frozenset(ENTRY_COMMANDS.get(w, "Fission180_%sWorkspace" % w.capitalize()) for w in self.workspaces)
        self.of_tabs = bool(of_tabs)
        self.export_types_left_out = tuple(export_types)
        self.browser = tuple(browser)
        self._tabs_commands = None

    def command_names(self):
        """Every command left out."""
        named = self.commands | self.workspace_commands
        if not self.of_tabs:
            return named
        if self._tabs_commands is None:
            from . import ribbon_config

            self._tabs_commands = tab_commands(ribbon_config.TABS, self.tabs)
        return named | self._tabs_commands

    def left_out_command(self, name):
        return str(name or "").partition("#")[0] in self.command_names()

    def left_out_entry(self, entry):
        """A ribbon entry (ribbon_config.item) left out: one that runs a left-out command (any of
        its alternatives); a submenu whose entries are all left out."""
        if not isinstance(entry, dict):
            return False
        if "submenu" in entry:
            return not self.keep_items(entry["submenu"])
        return any(self.left_out_command(name) for name in _names(entry.get("command")))

    def left_out_workspace(self, workspace_id):
        return workspace_id in self.workspaces

    def left_out_tab(self, tab_id):
        return tab_id in self.tabs

    def keep_items(self, items, separator=None):
        """A menu's entries (ribbon_config's: dicts, `separator` between parts; a submenu is kept
        with its own entries kept) without the left-out ones; no separator first, last or twice
        in a row. A new list: the ribbon's own data is never changed."""
        out = []
        for entry in items:
            if entry is separator:
                if out and out[-1] is not separator:
                    out.append(separator)
                continue
            if isinstance(entry, dict) and "submenu" in entry:
                kept = self.keep_items(entry["submenu"], separator)
                if kept:
                    copy = dict(entry)
                    copy["submenu"] = kept
                    out.append(copy)
                continue
            if not self.left_out_entry(entry):
                out.append(entry)
        while out and out[-1] is separator:
            out.pop()
        return out

    def keep_menu(self, entries, left_out=None, separator=SEPARATOR):
        """A right-click menu's labels (browser_core.MENUS: "-" between parts) without the
        left-out ones (`left_out`, default this device's browser entries), tidied as keep_items."""
        left_out = self.browser if left_out is None else left_out
        out = []
        for label in entries:
            if label == separator:
                if out and out[-1] != separator:
                    out.append(separator)
            elif label not in left_out:
                out.append(label)
        while out and out[-1] == separator:
            out.pop()
        return out

    def export_types(self, names):
        """The Export dialog's Type names offered (DWG left out)."""
        return [name for name in names if name not in self.export_types_left_out]


QUEST = LeaveOut(ON_THE_PC, LEFT_OUT_WORKSPACES, LEFT_OUT_TABS, LEFT_OUT_COMMANDS,
                 export_types=LEFT_OUT_EXPORT_TYPES, browser=LEFT_OUT_BROWSER)

# What only moves the 3D view's own camera, or splits that view: in VR nobody sees either (the grips
# turn, move and zoom the design). Orbit, Pan and Zoom even left a mode on in which the laser picked
# nothing. Fit stays: it works in VR (view_fit.IN_VR). Left out of the ≡ menu's navigation bar page
# and of the marking menus' lists.
CAMERA_COMMANDS = (
    "Fission180_OrbitConstrained", "Fission180_OrbitFree", "Fission180_LookAt", "Std_AlignToSelection",
    "Fission180_Pan", "Fission180_Zoom", "Fission180_ZoomWindow", "Fission180_SetOrbitCenter",
    "Fission180_ResetOrbitCenter", "Sketcher_ViewSketch", "Fission180_ViewportSingle",
    "Fission180_ViewportTwoHorizontal", "Fission180_ViewportTwoVertical", "Fission180_ViewportMultiple",
    "Fission180_FindInWindow", "Fission180_FullScreen")
CAMERA = LeaveOut("", commands=CAMERA_COMMANDS)

# the Quest's, as this module's own functions (vr_menus.LEAVE_OUT is this module; browser_core and
# export_ui call them)
left_out_command = QUEST.left_out_command
left_out_entry = QUEST.left_out_entry
left_out_workspace = QUEST.left_out_workspace
left_out_tab = QUEST.left_out_tab
keep_items = QUEST.keep_items
keep_menu = QUEST.keep_menu
export_types = QUEST.export_types


# -- what a phone or tablet leaves out ------------------------------------------------------------
# Flat mode (fission180/flat_mode.py: the APK on a phone or tablet, Fission's normal window on the
# screen). Luca, 2026-12-15: "Make sure that the phone has the correct workspaces." The APK has no
# FEM and no CAM module of FreeCAD's (its Mod folder: Assembly Draft Fission180 Import Material
# Measure Mesh MeshPart Part PartDesign Show Sketcher Spreadsheet TechDraw), so Simulation and
# Manufacture cannot work there, nor Generative Design (no SciPy, and its check is a simulation): their workspaces, their tabs and every command only their tabs
# offer are not offered (fission180/quest_shell.py install_phone; entering either says
# PHONE_REFUSED). Drawings stay (TechDraw is in the APK), without Print (Android's Qt reaches no
# printer: Export PDF, printed from the PDF app); DWG export needs a converter program on
# a PC, as on the Quest. A design that has a study or a setup still opens and keeps them.
ON_THE_PHONE = "Simulation, Generative Design and Manufacture are on the PC"
PHONE_REFUSED = ("Simulation, Generative Design and Manufacture are on the PC: open this design there to use them "
                 "(its studies and setups are kept)")
PHONE = LeaveOut(ON_THE_PHONE, workspaces=("simulation", "manufacture", "generative"),
                 tabs=("sim_setup", "sim_results", "cam_milling", "gen_design"),
                 commands=("Fission180_DrawingExportDWG", "Fission180_DrawingPrint", "Std_AddonMgr"),
                 of_tabs=True, export_types=("DWG",))


# -- the ≡ menu: Recent in Home's place -----------------------------------------------------------
RECENT = "Recent"
# vr_menus_core.QUICK with Recent where Home is (Home is a tab VR cannot show: it was an empty
# world; Recent is a page of the ≡ menu with Home's recent designs)
QUICK = (RECENT, "File", "New", "Open", "Save", "Undo", "Redo")
RECENT_MAX = 12  # designs on the Recent page (six rows of two)
NO_RECENT = "No recent designs yet: New or Open starts one"


def recent_rows(entries, resolve, exists, limit=RECENT_MAX):
    """The Recent page's rows from Home's recent list (home_core.ordered: pinned designs first,
    each group newest first): [(name, path, found)], at most `limit`, each design once.
    resolve(entry) -> its path on this machine; exists(path) -> found (a design not found is
    shown greyed: it may be on a card that is not in, or deleted)."""
    rows, seen = [], set()
    for entry in entries:
        if len(rows) >= limit:
            break
        try:
            path = resolve(entry)
        except Exception:
            path = entry.get("path") if isinstance(entry, dict) else None
        if not path or path in seen:
            continue
        seen.add(path)
        name = (entry.get("name") if isinstance(entry, dict) else "") or os.path.splitext(os.path.basename(path))[0]
        try:
            found = bool(exists(path))
        except Exception:
            found = False
        rows.append((str(name), path, found))
    return rows


# -- the start card -------------------------------------------------------------------------------
# (what it says: the ≡ button is on the left controller; the card is a hint, not a button)
START_CARD = ("≡  ›  New, Open or Recent", "≡ is the menu button on your left controller")
CARD_W = 0.40  # metres
CARD_H = 0.10
CARD_DISTANCE = 1.0  # in front of the eyes...
CARD_DROP = 0.12  # ... and this much lower (where a design would be)
CARD_AWAY_DEG = 45.0  # looked further away than this...
CARD_MOVE_AFTER_S = 1.5  # ... for this long: the card comes back in front of you


def card_shown(view):
    """The card is shown while no design is in front (VR's 3D view: None)."""
    return view is None


def card_pose(head, distance=CARD_DISTANCE, drop=CARD_DROP):
    """The card's pose in the room (its middle, facing you, level): `distance` ahead of the
    head along its heading (never tilted up or down with it), `drop` lower. head: (position,
    orientation) in room metres (OpenXR: +Y up, the head looks along -Z)."""
    fwd = m.forward(head[1])
    fwd = (fwd[0], 0.0, fwd[2])
    if m.length(fwd) < 1e-3:  # (looking straight up or down: the room's -Z)
        fwd = (0.0, 0.0, -1.0)
    fwd = m.normalized(fwd)
    position = m.add(m.add(head[0], m.mul(fwd, float(distance))), (0.0, -float(drop), 0.0))
    eye = (head[0][0], position[1], head[0][2])  # (level: it faces you, never tilts)
    return position, m.billboard(position, eye)


def looked_away(head, position, limit_deg=CARD_AWAY_DEG):
    """True when the card at `position` is more than limit_deg from where the head looks."""
    to_card = m.sub(position, head[0])
    if m.length(to_card) < 1e-6:
        return False
    cos = m.dot(m.normalized(m.forward(head[1])), m.normalized(to_card))
    return math.degrees(math.acos(max(-1.0, min(1.0, cos)))) > float(limit_deg)


class CardPlace:
    """Where the card stands, over time (the caller's clock, seconds): placed in front of you
    when it comes; moved in front of you again once you have looked away from it for
    CARD_MOVE_AFTER_S (you turned round). update(head, now) -> the pose to show, or None when
    there is no head pose yet. hide(): the card went (it comes back in front of you)."""

    def __init__(self, move_after=CARD_MOVE_AFTER_S, limit_deg=CARD_AWAY_DEG):
        self.move_after = float(move_after)
        self.limit_deg = float(limit_deg)
        self.pose = None
        self.away_since = None
        self.moves = 0  # times it was put in front of you

    def hide(self):
        self.pose = None
        self.away_since = None

    def update(self, head, now):
        if head is None:
            return self.pose
        if self.pose is None:
            self.pose = card_pose(head)
            self.moves += 1
            self.away_since = None
            return self.pose
        if looked_away(head, self.pose[0], self.limit_deg):
            if self.away_since is None:
                self.away_since = float(now)
            elif float(now) - self.away_since >= self.move_after:
                self.pose = card_pose(head)
                self.moves += 1
                self.away_since = None
        else:
            self.away_since = None
        return self.pose


# -- updates --------------------------------------------------------------------------------------
UPDATES_TITLE = "Check for Updates"
# (Luca installs the APK in the headset itself, never from a PC: 2026-12-21.) The update check
# (fission180/android_update.py) offers a newer release's .apk and has the browser download it;
# these are what to do by hand when no browser opens.
RELEASES_PAGE = "github.com/Luca0422git/Fission-180/releases"
UPDATES_TEXT = ("On the Quest, Fission 180 is updated with its new .apk: in the headset's browser open "
                "%s, download the newest .apk and open it to install it over this one. Your designs "
                "and settings stay." % RELEASES_PAGE)
PHONE_UPDATES_TEXT = ("Fission 180 is updated with its new .apk: in the browser open %s, download the "
                      "newest .apk and open it to install it over this app. Your designs and settings "
                      "stay." % RELEASES_PAGE)
AUTO_CHECK_OFF = ("update check: the automatic check is off (Preferences > General > Updates); Check for "
                  "Updates still looks for a new .apk")


# -- folders --------------------------------------------------------------------------------------
def where_text(folder):
    """What "Show in Folder" (and the like) says on the Quest, where no folder window opens."""
    return "On the Quest no folder window opens: it is in %s" % (folder or "?")


def saved_in_text(folder):
    """The log line when an export's "open the folder" is skipped on the Quest (the export's
    own message already names the folder)."""
    return "Quest: no folder window opens; the files are in %s" % (folder or "?")
