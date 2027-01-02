# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Quest's shell: what Quest mode changes in the program around the design (the rules and
why: fission180/quest_shell_core.py; Luca's choices for the first Quest version, 2026-12-14: a
proper modeling program, with Simulation, DWG and video export left on the PC; Home, drawings and
Electronics are on the Quest since 2026-12-31, as screens in the room (vr_home), and Manufacture too,
FreeCAD's CAM module being in the APK). quest_mode.at_gui_init calls install(); on a PC nothing here ever runs, and every module it
adjusts keeps its PC behaviour (its QUEST HOOK's default).

What it puts in place, each one when its module is imported (quest_mode_core.AfterImport: nothing
is loaded early for this), or at once when it already is:

- VR (vr_view): the start card is one of VR's layers (vr_start_card: "≡ › Home, New or Open"
  while nothing at all is in front, Home's tab closed too);
- the ≡ menu and the Y palette (vr_menus): the workspaces and toolbar tabs the Quest leaves out
  (quest_shell_core), Publish Video, Print and the palette's VR item not offered; one line says which are on
  the PC;
- the Home page (home_ui): without AI control, + Add an AI and + Connect a cloud or NAS (HOME_LEFT_OUT: no
  other AI app and no cloud program runs in the headset); Open AI panel, its chat with your own key, stays;
- the marking menus (A) and the command search (a keyboard's S): the same left out; simulation_ui,
  generative_ui, render_ui: entering one of these workspaces by a route that is left (the AI)
  only says where they are (quest_shell_core.QUEST_REFUSED), and Ctrl+] passes them by (ribbon_ui);
- updates (update_ui): the check looks for a newer release's .apk instead of the PC's files
  (fission180/android_update.py): at start (once a day) and on Check for Updates a box "Fission 180
  X is out." [Update now] [Later]; Update now has the headset's browser download the .apk, which
  installs over this app; when no browser opens, how to install it by hand (UPDATES_TEXT);
- folders (export_ui): the "Open the folder" boxes unticked and hidden, 3D Print and Save As Mesh
  save a file only, no DWG in the Export dialog; Post Process and Setup Sheet without "Open ... when
  done" (on a phone too: Android has no editor for it); "Show in Folder" (versions_ui, home_ui) and
  Scripts and Add-Ins' "Open File Location" (scripts_ui) say where the file is instead of opening
  a folder window (the Quest has none).

On a phone or tablet (flat mode: the same APK, Fission's normal window on the screen) only
install_phone runs, from flat_mode.at_gui_init: what the phone cannot do is not offered
(quest_shell_core.PHONE: no FEM in the APK, DWG export needs a PC program):

- the ribbon (ribbon_ui): no Simulation, Generative Design or Render in the workspace menu, one line there says
  "Simulation, Generative Design and Render are on the PC"; their tabs are never made; Export DWG not in the
  DRAWING tab's EXPORT menu (nor as a pinned icon);
- the command search (search_ui) and Preferences' keyboard shortcuts (preferences_ui): none of
  their commands, nor Export DWG; the Export dialog (export_ui): no DWG;
- updates (update_ui): the same check as on the Quest (a newer .apk offered, the browser downloads
  it; PHONE_UPDATES_TEXT when no browser opens);
- simulation_ui / generative_ui / render_ui: entering one of these workspaces, by whatever route is left (an old
  shortcut, the AI), only says where they are (quest_shell_core.PHONE_REFUSED). A design with a
  study or scene settings opens and keeps them; drawings stay.

Every wrapper keeps the original as __wrapped__. Never lets an exception out: one log line, the
rest still goes in.
"""

import os
import sys

from . import log
from . import quest_mode_core
from . import quest_shell_core as core

START_CARD = "vr_start_card"

STATE = {
    "installed": False,
    "finder": None,  # the AfterImport finder in sys.meta_path
    "phone": False,  # install_phone ran (a phone or tablet)
    "phone_finder": None,
    "who": "Quest shell",  # (what the log lines say: "Flat mode" on a phone)  # no-tr
    "done": [],  # "module: what" put in place
    "missing": [],  # what could not be put in place (renamed?)
    "told": set(),
}


def _once(key, text):
    if key not in STATE["told"]:
        STATE["told"].add(key)
        log(text)


def _done(what):
    if what not in STATE["done"]:
        STATE["done"].append(what)


def _missing(what):
    if what not in STATE["missing"]:
        STATE["missing"].append(what)
        log("%s: %s is not there (renamed?): the PC's behaviour stays there" % (STATE["who"], what))


def _hook(module, name, value):
    """module.NAME = value (a QUEST HOOK the module has)."""
    label = "%s.%s" % (_short(module), name)
    if not hasattr(module, name):
        _missing(label)
        return
    setattr(module, name, value)
    _done(label)


def _short(module):
    return getattr(module, "__name__", "?").rsplit(".", 1)[-1]


def _wrap(module, name, make):
    """module.name = make(original), the original kept as __wrapped__; once."""
    label = "%s:%s" % (_short(module), name)
    original = getattr(module, name, None)
    if original is None or not callable(original):
        _missing(label)
        return
    if getattr(original, "_quest_shell", False):
        return
    wrapper = make(original)
    wrapper.__wrapped__ = original
    wrapper._quest_shell = True
    setattr(module, name, wrapper)
    _done(label)


def _tell(text):
    """A short message (commands.tell: what the person sees) and the log."""
    log(text)
    try:
        from . import commands

        commands.tell(text)
    except Exception as exc:
        _once("tell", "Quest shell: a message could not be shown (%s)" % exc)  # no-tr


# -- VR: the start card ---------------------------------------------------------------------------
def _vr_view(module):
    layers = getattr(module, "LAYER_MODULES", None)
    if not isinstance(layers, list):
        _missing("vr_view.LAYER_MODULES")
        return
    if START_CARD not in layers:  # (before the panels: the card is a panel the laser stops on)
        at = layers.index("vr_panels") if "vr_panels" in layers else len(layers)
        layers.insert(at, START_CARD)
    _done("vr_view: the start card")  # no-tr


# -- the ≡ menu and the palette -------------------------------------------------------------------
def _vr_menus(module):
    _hook(module, "LEAVE_OUT", core)
    _hook(module, "LEAVE_OUT_VIEW", core.CAMERA)


def _marking(module):
    _hook(module, "LEAVE_OUT", core.MARKING)


def _search(module):
    _hook(module, "LEAVE_OUT", core.SEARCH)


def _view_fit(module):
    _hook(module, "IN_VR", _fit_in_vr)


def _fit_in_vr(box):
    """view_fit's Fit: the headset's world, not the 3D view's camera."""
    vr_view = sys.modules.get("fission180.vr_view")
    ctx = vr_view.context() if vr_view is not None else None
    if ctx is not None:
        ctx.fit_world(((box.XMin, box.YMin, box.ZMin), (box.XMax, box.YMax, box.ZMax)))


# -- updates --------------------------------------------------------------------------------------
def _android_updates(fallback):
    """update_ui's check on Android (fission180/android_update.py: a newer release's .apk offered,
    the browser downloads it); ``fallback``: what to say when no browser opens."""

    def hook(module):
        from . import android_update

        android_update.setup(fallback, core.AUTO_CHECK_OFF)

        def make_due(original):
            def _start_if_due():
                """Android: the automatic check looks for a newer .apk (android_update)."""
                android_update.start_if_due()

            return _start_if_due

        def make_start(original):
            def start_check(manual=False, install=False):
                """Android: GitHub is asked for a newer .apk (android_update), never for the PC's
                files; a check a person asked for always answers."""
                return android_update.start_check(manual=bool(manual or install))

            return start_check

        def make_install(original):
            def install_now():
                """Android: Update now asks for the newest .apk, then offers it (android_update)."""
                android_update.install_now()

            return install_now

        _wrap(module, "_start_if_due", make_due)
        _wrap(module, "start_check", make_start)
        _wrap(module, "install_now", make_install)

    return hook


_update_ui = _android_updates(core.UPDATES_TEXT)


# -- folders --------------------------------------------------------------------------------------
def _export_ui(module):
    _hook(module, "DESKTOP", False)


def _post_ui(module):
    _hook(module, "EDITOR", False)


def _where(path, is_folder=False):
    folder = path if is_folder or os.path.isdir(path or "") else os.path.dirname(path or "")
    _tell(core.where_text(folder))
    return False


def _versions_ui(module):
    def make(original):
        def _show_in_folder(path):
            """Quest mode: no folder window opens: says where the design is."""
            _where(path)

        return _show_in_folder

    _wrap(module, "_show_in_folder", make)


def _home_ui(module):
    def make(original):
        def _open_folder(folder):
            """Quest mode: no folder window opens: says where the folder is."""
            _where(folder, is_folder=True)

        return _open_folder

    _wrap(module, "_open_folder", make)
    _hook(module, "LEAVE_OUT", core.HOME_LEFT_OUT)
    _hook(module, "HERE", "headset")


def _scripts_ui(module):
    def make(original):
        def open_location(entry):
            """Quest mode: no folder window opens: says where the script or add-in is."""
            return _where((entry or {}).get("path", ""))

        return open_location

    _wrap(module, "open_location", make)


# -- workspaces that are on the PC -------------------------------------------------------------------
def _no_workspace(refused):
    """enter_workspace of a workspace that is not on this device: says so (`refused`)."""

    def hook(module):
        def make(original):
            def enter_workspace(*_args, **_kwargs):
                """The Quest, a phone or tablet: this workspace is on the PC (the APK has no FEM
                and no renderer); says so, and the design stays where it is."""
                try:
                    from . import commands

                    commands.tell(refused)  # (it logs it too)
                except Exception as exc:
                    log(refused)
                    _once("tell", "%s: a message could not be shown (%s)" % (STATE["who"], exc))  # no-tr
                return False

            return enter_workspace

        _wrap(module, "enter_workspace", make)

    return hook


def _ribbon_ui(module):
    _hook(module, "ELSEWHERE", core.QUEST)  # (Ctrl+] passes them by)


_quest_no_workspace = _no_workspace(core.QUEST_REFUSED)
_phone_no_workspace = _no_workspace(core.PHONE_REFUSED)


# module name -> what goes in when it is imported (or at once if it already is)
HOOKS = {
    "fission180.vr_view": _vr_view,
    "fission180.vr_menus": _vr_menus,
    "fission180.marking_menu": _marking,
    "fission180.sketch_marking": _marking,
    "fission180.ribbon_ui": _ribbon_ui,
    "fission180.search_ui": _search,
    "fission180.simulation_ui": _quest_no_workspace,
    "fission180.generative_ui": _quest_no_workspace,
    "fission180.render_ui": _quest_no_workspace,
    "fission180.view_fit": _view_fit,
    "fission180.update_ui": _update_ui,
    "fission180.export_ui": _export_ui,
    "fission180.manufacture_post_ui": _post_ui,
    "fission180.versions_ui": _versions_ui,
    "fission180.home_ui": _home_ui,
    "fission180.scripts_ui": _scripts_ui,
}


def _safely(fn, name):
    def call(module):
        try:
            fn(module)
        except Exception as exc:
            _once("hook " + name, "%s: %s: %s (the PC's behaviour stays there)" % (STATE["who"], name, exc))  # no-tr

    return call


def _put_in(table, finder_key):
    """table's hooks ({module name: fn(module)}): modules already imported now, the others as they
    are imported (one AfterImport finder, kept in STATE[finder_key])."""
    hooks = {name: _safely(fn, name) for name, fn in table.items()}
    if STATE[finder_key] is None:
        finder = quest_mode_core.AfterImport(hooks)
        sys.meta_path.insert(0, finder)
        STATE[finder_key] = finder
    for name, call in hooks.items():
        module = sys.modules.get(name)
        if module is not None:
            call(module)


def install():
    """Everything above: modules already imported now, the others as they are imported. From
    quest_mode.at_gui_init, Quest mode only."""
    _put_in(HOOKS, "finder")
    STATE["installed"] = True
    log("Quest mode: the Quest's shell: %s, DWG and video export too; updates as a new .apk; no folder windows"
        % core.ON_THE_PC)


# -- a phone or tablet (flat mode): what it cannot do is not offered ---------------------------------
def _phone_leave_out(module):
    _hook(module, "LEAVE_OUT", core.PHONE)  # (a PHONE HOOK the module has: None on a PC)


def _phone_home(module):
    _hook(module, "HERE", "device")


# module name -> what goes in on a phone or tablet
PHONE_HOOKS = {
    "fission180.ribbon_ui": _phone_leave_out,
    "fission180.search_ui": _phone_leave_out,
    "fission180.preferences_ui": _phone_leave_out,
    "fission180.export_ui": _phone_leave_out,
    "fission180.home_ui": _phone_home,
    "fission180.manufacture_post_ui": _post_ui,
    "fission180.update_ui": _android_updates(core.PHONE_UPDATES_TEXT),
    "fission180.simulation_ui": _phone_no_workspace,
    "fission180.generative_ui": _phone_no_workspace,
    "fission180.render_ui": _phone_no_workspace,
}


def install_phone():
    """What a phone or tablet leaves out (quest_shell_core.PHONE), as install() does: modules
    already imported now, the others as they are imported. From flat_mode.at_gui_init, flat mode
    only (the Quest's install() never runs there)."""
    STATE["who"] = "Flat mode"  # no-tr
    _put_in(PHONE_HOOKS, "phone_finder")
    STATE["phone"] = True
    log("Flat mode: %s (no FEM and no renderer in the app); DWG export too (it needs a program on a PC)"
        % core.ON_THE_PHONE)


def status():
    """What was put in place (tests, diagnostics)."""
    return {"installed": STATE["installed"], "phone": STATE["phone"], "done": list(STATE["done"]),
            "missing": list(STATE["missing"])}
