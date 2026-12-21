"""Fusion-style single-key shortcuts while the Fission 180 interface is on.

FreeCAD only honours a command's shortcut when the command sits in a visible
menu or toolbar. Fission 180's commands live in the ribbon and the menu bar is
hidden, so the keys are bound here with Qt shortcuts on the main window:

  * every FreeCAD command bound to one of these keys is "parked" (shortcut
    cleared) so no key is bound twice, which would make Qt ignore both;
  * the key runs the command through Gui.runCommand;
  * typing in a text field still types: Qt gives the field the key first.

restore() deletes the shortcuts and gives the parked keys back.
Per-machine overrides: <user data>/Fission180/shortcuts.json, {"Command_Name": "Key"}.
"""

import copy
import json
import os
import stat

from . import config, log, warn

_bound = {}  # normalised key -> (command name, QShortcut)
REPEATING = ("Std_Undo", "Std_Redo")  # the only keys that go on while held
_parked = {}  # FreeCAD command -> the shortcut it had before
# QActions of FreeCAD's that hold one of Fission 180's keys without being a command with a
# shortcut of its own (Freeze View's Shift+F is an entry of the Std_FreezeViews group): two
# owners of a key make Qt ignore both, so they are parked too: [(action, its key)].
_parked_actions = []

# A shortcut set from Python goes into FreeCAD's preferences, and FreeCAD saves those when
# it quits: after quitting with Fission 180 on, FreeCAD's own keys (L, C, D...) were saved
# empty and never came back. The parked keys are kept here too, until they are given back.
PARKED = "User parameter:BaseApp/Preferences/Mod/Fission180/ParkedShortcuts"
SHORTCUT_PREFS = "User parameter:BaseApp/Preferences/Shortcut"  # FreeCAD's own


# FreeCAD commands whose keys are taken away while Fission 180 is on, whatever Fission 180's own
# keys are: Ctrl+Left / Right / Up / Down put that side's panels into FreeCAD's see-through
# overlay, the browser with them (Luca, 2026-11-10: "the browser is transparent until you move
# your mouse into it"; it then also stayed over the Home tab). Given back with the others.
PARKED_ALWAYS = (
    "Std_DockOverlayToggleLeft",
    "Std_DockOverlayToggleRight",
    "Std_DockOverlayToggleTop",
    "Std_DockOverlayToggleBottom",
)


def _kept():
    import FreeCAD

    return FreeCAD.ParamGet(PARKED)


# shortcuts.json as last read, with the file's stamp (time, size, file number): building the
# ribbon asks for the keys of every entry, 1,200 times, and each time the file was opened and
# read again (E1-12). It is read again when the stamp changes, or after forget_overrides()
# (Change Keyboard Shortcut writes the file).
_READ = {"stamp": None, "data": None}


def forget_overrides():
    """Read shortcuts.json again at the next look (it was just written)."""
    _READ["stamp"] = _READ["data"] = None


def _overrides():
    try:
        import FreeCAD

        path = os.path.join(FreeCAD.getUserAppDataDir(), "Fission180", "shortcuts.json")
        try:
            info = os.stat(path)
        except (OSError, ValueError):
            return {}  # (no file: as os.path.isfile says)
        if not stat.S_ISREG(info.st_mode):
            return {}
        stamp = (path, info.st_mtime_ns, info.st_ctime_ns, info.st_size, info.st_ino)
        if _READ["stamp"] != stamp:
            forget_overrides()
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            _READ["stamp"], _READ["data"] = stamp, data
        return copy.copy(_READ["data"])  # (a copy: the caller may change it)
    except Exception as exc:
        warn("could not read shortcuts.json: %s" % exc)
    return {}


def current_map():
    merged = dict(config.SHORTCUTS)
    merged.update(_overrides())
    return merged


def normalise(key):
    """Comparable form of a key: "Del" and "Delete", "ctrl+z" and "Ctrl+Z" are the same key."""
    text = (key or "").replace(" ", "")
    try:
        from .compat import QtGui

        portable = QtGui.QKeySequence(text).toString(QtGui.QKeySequence.PortableText)
        if isinstance(portable, str) and portable:
            text = portable
    except Exception:
        pass
    return text.upper()


def bound_keys():
    """{key: command name} currently active (for tests and diagnostics)."""
    return {key: name for key, (name, _) in _bound.items()}


HELD_S = 0.6  # the same tool key again this soon: the key still held (see held_again)
_last_run = {"name": None, "at": None}


def held_again(name, now, last=None, dialog_open=True):
    """True when this press of `name`'s key is the key still held: the same tool key again
    within HELD_S of its last press while the dialog it opened is still open (each one held
    off keeps the hold going; E, Esc, E opens Extrude again at once). Qt marks a held
    key's repeats and setAutoRepeat(False) drops them, but on a slow machine Qt sometimes cannot
    tell them from new presses (CI's X server, hunt_undo 2026-12-21: Extrude opened again and
    lost the face picked for it). Undo and Redo go on while held."""
    last = _last_run if last is None else last
    again = (
        dialog_open
        and name not in REPEATING
        and last.get("name") == name
        and last.get("at") is not None
        and 0.0 <= now - last["at"] < HELD_S
    )
    last["name"], last["at"] = name, now
    return again


def _run(name):
    import time

    import FreeCADGui as Gui

    try:
        dialog_open = Gui.Control.activeDialog()
    except Exception:
        dialog_open = False
    if held_again(name, time.monotonic(), dialog_open=bool(dialog_open)):
        return
    try:
        cmd = Gui.Command.get(name)
        from . import commands

        if not commands.make_way_for(name):  # the running command ends first (Fusion)
            return
        from . import recent

        label = name
        try:
            label = (cmd.getInfo().get("menuText") or name).replace("&", "")
        except Exception:
            pass
        recent.record(name, label)
        Gui.runCommand(name)
    except Exception as exc:
        warn("shortcut for %s failed: %s" % (name, exc))


def apply():
    import FreeCADGui as Gui

    from .compat import QtCore, QtGui

    if _bound:
        return
    mapping = current_map()
    keys = {normalise(k) for k in mapping.values() if k}
    # Park every FreeCAD shortcut on one of our keys (including on our target commands
    # themselves, e.g. the Sketcher's own "D"), so each key has exactly one owner.
    try:
        kept = _kept()
        stored = {name: kept.GetString(name) for name in kept.GetStrings()}
    except Exception as exc:  # the keys still work, only not kept across a quit
        warn("shortcuts: cannot keep FreeCAD's keys: %s" % exc)
        kept, stored = None, {}
    for name in Gui.listCommands():
        try:
            cmd = Gui.Command.get(name)
            current = cmd.getShortcut() if cmd else ""
            if name in stored:
                # parked in a session that ended with Fission 180 on: that key is the user's
                _parked[name] = stored[name]
                if current:
                    cmd.setShortcut("")
            elif current and (normalise(current) in keys or name in PARKED_ALWAYS):
                _parked[name] = current
                if kept is not None:
                    kept.SetString(name, current)
                cmd.setShortcut("")
        except Exception:
            pass
    main = Gui.getMainWindow()
    _park_actions(main, keys)
    available = set(Gui.listCommands())
    skipped = []
    for name, key in mapping.items():
        better = config.PREFERRED.get(name)
        if better in available:
            name = better
        if not key:
            continue  # no key for this command (Change Keyboard Shortcut: blank, or taken)
        if name not in available:
            skipped.append(name)
            continue
        shortcut = QtGui.QShortcut(QtGui.QKeySequence(key), main)
        shortcut.setContext(QtCore.Qt.WindowShortcut)
        # A key held a moment too long repeats (the keyboard's auto-repeat): E held opened
        # Extrude again and again, each time dropping the dialog before and with it the face
        # selected for it ("Pick a profile first", hunt_undo). A tool opens once per press;
        # only Undo and Redo go on while held, as everywhere.
        shortcut.setAutoRepeat(name in REPEATING)
        shortcut.activated.connect(lambda n=name: _run(n))
        _bound[normalise(key)] = (name, shortcut)
    log("shortcuts bound: %d, FreeCAD keys parked: %d" % (len(_bound), len(_parked)))
    if skipped:
        warn("no shortcut for (command not found): %s" % ", ".join(skipped))


def _park_actions(main, keys):
    """Take Fission 180's keys off FreeCAD's other actions (given back by restore())."""
    try:
        from .compat import QtGui

        for action in main.findChildren(QtGui.QAction):
            try:
                seq = action.shortcut()
                if seq.isEmpty():
                    continue
                text = seq.toString(QtGui.QKeySequence.PortableText)
                if normalise(text) in keys:
                    _parked_actions.append((action, text))
                    action.setShortcut(QtGui.QKeySequence())
            except RuntimeError:
                continue
    except Exception as exc:
        warn("shortcuts: FreeCAD's other keys not parked: %s" % exc)


def _give_back_actions():
    from .compat import QtGui

    for action, text in _parked_actions:
        try:
            action.setShortcut(QtGui.QKeySequence(text))
        except RuntimeError:
            pass  # the action is gone
    del _parked_actions[:]


def restore():
    _give_back_actions()
    for _, shortcut in _bound.values():
        try:
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        except Exception:
            pass
    _bound.clear()
    _give_back(dict(_parked))
    _parked.clear()


def _give_back(parked):
    """Give FreeCAD's own keys back: `parked` {command: key} plus any kept from a session
    that ended with Fission 180 on."""
    import FreeCAD
    import FreeCADGui as Gui

    try:
        kept = _kept()
        for name in kept.GetStrings():
            parked.setdefault(name, kept.GetString(name))
    except Exception as exc:
        warn("shortcuts: cannot read the kept keys: %s" % exc)
        kept = None
    for name, previous in parked.items():
        try:
            cmd = Gui.Command.get(name)
            if cmd is not None:
                cmd.setShortcut(previous)
            else:  # (its workbench is not loaded yet: FreeCAD reads it from here then)
                FreeCAD.ParamGet(SHORTCUT_PREFS).SetString(name, previous)
            if kept is not None:
                kept.RemString(name)
        except Exception as exc:
            warn("could not give back the key of %s: %s" % (name, exc))


def give_back_left_over():
    """Fission 180 is off: give back FreeCAD's keys a session that ended with Fission 180 on left
    parked (nothing to do when none are kept)."""
    if _bound:
        return
    try:
        _give_back({})
    except Exception as exc:
        warn("shortcuts: %s" % exc)
