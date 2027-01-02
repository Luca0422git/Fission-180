# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission's Android side, for Quest mode (fission180/quest_mode.py calls it; on a PC nothing calls
it). The logic is in quest_android_core.py (unit tested); this module does the work:

- The status screen: when VR cannot start (a phone has no VR runtime; on the Quest, VR starts that
  keep failing), plain Android text over Qt's empty view says which start steps were reached, why
  VR could not start, where designs go and where the logs are. It is shown through the app's
  built-in module _f180android.show_status (tools/fission180/android/app/native/f180_android.cpp
  -> FissionActivity.showStatus, which changes the views on Android's UI thread) and hidden when
  VR starts. The same text goes to <F180_RESULTS_DIR>/status-screen.txt (adb pull) and, one line,
  to the log. On a device that is not a VR headset it shows the start as it goes; on the Quest
  with VR running it never appears.
- The designs folder: Luca's choice is the shared Documents folder (<Documents>/Fission 180
  Designs: survives an uninstall, shows over USB and in the Quest's Files app), used when the
  person gave Fission 180 all-files access and the folder can be written; otherwise the app's own
  folder as before, with one [Fission 180] line and a notice on the status screen and, once VR
  runs, through commands.tell (VR's message line shows it). versions_ui.QUEST_DESIGNS_FOLDER is
  the hook: Save, Open, the Data Panel, Home and the file dialogs all start from
  versions_ui.project_folder(). Recovery copies and settings stay in the app's private folder.
  Applied on Android, and in a PC test that sets F180_SHARED_DOCUMENTS (quest_mode_check.sh).

Never raises into its callers: every entry point catches and says so once.
"""

import os

from . import log, warn
from . import quest_android_core as core
from .i18n import shown

BRIDGE = None  # tests: a function(text) -> bool standing in for _f180android.show_status

STATE = {
    "screen": None,  # quest_android_core.StatusScreen
    "sent": None,  # the text last sent to the screen ("" = hidden; None = never sent)
    "shown": [],  # every text sent, in order (tests; the last 20)
    "bridge": None,  # "android", "test" or "none": where the last text went
    "designs": None,  # quest_android_core.designs_place's answer, once applied
    "folder": None,  # the folder designs go to
    "notices": [],  # notices for the person (the designs folder)
    "told": False,  # the notices were told through commands.tell (VR's message line)
    "warned": set(),
}


def _warn_once(what, exc):
    key = "%s: %s" % (what, exc)
    if key in STATE["warned"]:
        return
    STATE["warned"].add(key)
    warn("Quest mode: %s" % key)


def on_android():
    """True when Fission runs on Android (the Quest or a phone)."""
    from . import quest_mode_core

    return quest_mode_core.android_api_level() is not None


# -- the status screen -------------------------------------------------------------------------------
def screen():
    """The status screen's state (made at the first use)."""
    if STATE["screen"] is None:
        made = core.StatusScreen()
        try:
            from . import __version__

            made.version = __version__
        except Exception:
            pass
        made.results = os.environ.get("F180_RESULTS_DIR") or None
        made.step("Python")  # (this code runs in FreeCAD's Python: both are up)
        made.step("FreeCAD")
        STATE["screen"] = made
    return STATE["screen"]


def _bridge():
    if BRIDGE is not None:
        return BRIDGE, "test"
    try:
        import _f180android  # built into the app (native/f180_android.cpp); not on a PC

        show = getattr(_f180android, "show_status", None)
        if show is not None:
            return show, "android"
    except Exception:
        pass
    return None, "none"


def _write_file(text):
    results = os.environ.get("F180_RESULTS_DIR")
    if not results:
        return
    path = os.path.join(results, core.STATUS_FILE)
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as handle:
            handle.write(text if text else "(hidden: VR is running)\n")  # no-tr
        os.replace(path + ".tmp", path)
    except Exception as exc:
        _warn_once("writing %s" % path, exc)  # no-tr


def _send(text):
    """Shows TEXT on the status screen ("" hides it), writes it to the status file, logs it."""
    if text == STATE["sent"]:
        return
    STATE["sent"] = text
    STATE["shown"].append(text)
    del STATE["shown"][:-20]
    _write_file(text)
    show, where = _bridge()
    STATE["bridge"] = where
    if show is not None:
        try:
            show(shown(text))
        except Exception as exc:
            _warn_once("the status screen", exc)  # no-tr
    if not text:
        log("Quest mode: the status screen is hidden (%s)" % ("Fission's window is up" if STATE.get("window_up") else "VR runs"))
        return
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    problem = [line for line in lines if line.startswith("VR could not start")]
    log("Quest mode: the status screen%s shows: %s" % (
        "" if where != "none" else " (Android only)", (problem or lines or ["?"])[0]))


def _refresh():
    """The screen again after a step or a notice: Python's words replace what showed before."""
    if STATE.get("window_up"):
        return  # (a phone's flat window is on the screen: the status screen stays away)
    current = screen()
    if current.problem is not None and current.shown:
        _send(current.text())
        return
    text = current.starting(core.is_headset(os.environ))
    if text is not None:
        _send(text)


def step(name):
    """A start step was reached ("Fission": Init.py; "Quest mode": its window start). Never raises."""
    try:
        screen().step(name)
        _refresh()
    except Exception as exc:
        _warn_once("the status screen (%s)" % name, exc)  # no-tr


def vr_failed(message):
    """VR did not start (MESSAGE: VR's own words). The screen appears when that is reason enough
    (quest_android_core.StatusScreen). Never raises."""
    try:
        text = screen().failed(message, core.is_headset(os.environ))
        if text is not None:
            _send(text)
    except Exception as exc:
        _warn_once("the status screen (VR did not start)", exc)  # no-tr


def vr_started():
    """VR runs: the screen goes; the designs notice is told once in VR (commands.tell, which VR's
    message line shows). Never raises."""
    try:
        if screen().started() or STATE["sent"]:
            _send("")
        if STATE["notices"] and not STATE["told"]:
            STATE["told"] = True
            from . import commands

            for text in STATE["notices"]:
                commands.tell(text)
    except Exception as exc:
        _warn_once("the status screen (VR started)", exc)  # no-tr


def window_up():
    """A phone or tablet: Fission's own window is on the screen (flat mode), so the status screen
    goes and the designs notice is told there (commands.tell). Never raises."""
    try:
        STATE["window_up"] = True
        screen().started()
        _send("")
        if STATE["notices"] and not STATE["told"]:
            STATE["told"] = True
            from . import commands

            for text in STATE["notices"]:
                commands.tell(text)
        return STATE["bridge"]
    except Exception as exc:
        _warn_once("the status screen (the window is up)", exc)  # no-tr
        return None


def status():
    """What the Android side did (tests, diagnostics)."""
    current = STATE["screen"]
    return {
        "sent": STATE["sent"],
        "shown": list(STATE["shown"]),
        "bridge": STATE["bridge"],
        "failures": current.failures if current is not None else 0,
        "steps": list(current.steps) if current is not None else [],
        "designs": dict(STATE["designs"]) if STATE["designs"] else None,
        "folder": STATE["folder"],
        "notices": list(STATE["notices"]),
    }


# -- where designs go --------------------------------------------------------------------------------
def _writable(folder):
    """True when FOLDER exists (made if need be) and a file can be written in it; raises why not."""
    os.makedirs(folder, exist_ok=True)
    probe = os.path.join(folder, ".fission180-write-check")
    with open(probe, "w", encoding="utf-8") as handle:
        handle.write("Fission 180 checks it may write here; this file is removed at once.\n")  # no-tr
    os.remove(probe)
    return True


def _notice(text):
    if text and text not in STATE["notices"]:
        STATE["notices"].append(text)
    screen().notice(text)


def apply_designs_folder(environ=None):
    """Quest mode, at its window start: designs are saved to and opened from the shared Documents
    folder when Fission may use it, else the app's own folder (with a notice). Sets
    versions_ui.QUEST_DESIGNS_FOLDER (None: the folder as before). The folder designs go to, or
    None when nothing was decided (a PC test without F180_SHARED_DOCUMENTS)."""
    environ = os.environ if environ is None else environ
    if not on_android() and not environ.get("F180_SHARED_DOCUMENTS"):
        return None
    from . import versions_ui

    place = core.designs_place(environ, _writable)
    STATE["designs"] = place
    versions_ui.QUEST_DESIGNS_FOLDER = place["folder"] if place["shared"] else None
    folder = versions_ui.project_folder()  # (a folder the person chose in the settings still wins)
    STATE["folder"] = folder
    current = screen()
    current.designs = folder
    if place["shared"]:
        log("Quest mode: designs are saved in the shared Documents folder: %s" % folder)
        try:
            app_folder = versions_ui.standard_designs_folder()
            if os.path.isdir(app_folder) and not os.path.samefile(app_folder, place["folder"]):
                _notice(core.designs_left_behind(app_folder, os.listdir(app_folder)))
        except Exception as exc:
            _warn_once("looking for designs left in the app's own folder", exc)  # no-tr
    else:
        warn("Quest mode: designs are saved in the app's own folder %s, not in the shared Documents "
             "folder (%s): %s" % (folder, place["why"], core.GRANT_IN_SETTINGS))
        _notice(place["notice"])
    _refresh()
    return folder

