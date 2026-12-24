# SPDX-License-Identifier: LGPL-2.1-or-later
"""A real crash, and the unsaved work brought back (files bug hunt, 2026-12-18).

versions_recovery fakes a crash (a copy made to look like another session's). Here a second
Fission 180 really crashes: it is killed with SIGKILL while it has unsaved work, so nothing of
it gets to clean up, and a third one starts on the same profile, as a person starts again:

  1. Fission 180 (Fission180Tests/gui/files_crash_child.py), on a copy of this profile with
     the recovery copies written every 2 s: "Lost Work" never saved (10 x 20 x 30), and
     "Bracket" saved at 40 x 10 x 5, then made 50 long, "Half Sketch" with a sketch still open
     and three lines drawn in it, "Lamp" with a circuit, its board and its 3D board. Its recovery timer writes them all.
  2. Killed (SIGKILL): the copies are left in the recovery folder, Bracket's file on disk
     holds 40.
  3. Fission 180 started again (Fission180Tests/gui/files_crash_restart.py, only real input):
     "Recover unsaved work?" comes up by itself with all, Home shows its banner; Open brings
     them back exactly (objects, volume, faces), Bracket under its own file and changed.
     Its checks are this scenario's.
"""

import json
import os
import shutil
import signal
import tempfile

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import harness as h

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
s = {}


def _freecad():
    """The FreeCAD (or Fission 180) program this one is."""
    names = ("Fission180", "fission180", "FreeCAD", "freecad")
    folders = []
    if os.environ.get("PREFIX"):
        folders.append(os.path.join(os.environ["PREFIX"], "bin"))  # the AppImage's own
    folders.append(os.path.join(App.getHomePath(), "bin"))
    for folder in folders:
        for name in names:
            path = os.path.join(folder, name)
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
    return None


def _process(name, script, extra):
    env = QtCore.QProcessEnvironment.systemEnvironment()
    env.insert("FREECAD_USER_HOME", s["profile"])
    env.insert("FISSION180_SCENARIO", name)
    env.insert("FISSION180_SCENARIO_FILE", os.path.join(HERE, script))
    env.insert("FISSION180_SMOKE_OUT", s["out"])
    for key, value in extra.items():
        env.insert(key, value)
    process = QtCore.QProcess()
    process.setProcessEnvironment(env)
    process.setProcessChannelMode(QtCore.QProcess.MergedChannels)
    process.setStandardOutputFile(os.path.join(s["out"], "scenario-%s.log" % name))
    process.start(s["program"], [os.path.join(HERE, "scenario_launcher.py")])
    return process


def setup():
    s["program"] = _freecad()
    h.check("the FreeCAD program is found", s["program"] is not None, App.getHomePath())
    s["out"] = os.environ.get("FISSION180_SMOKE_OUT") or tempfile.mkdtemp()
    s["facts"] = os.path.join(s["out"], "files_crash_child-facts.json")
    s["result"] = os.path.join(s["out"], "files_crash_restart-result.json")
    for path in (s["facts"], s["result"]):
        if os.path.exists(path):
            os.remove(path)
    own = os.environ.get("FREECAD_USER_HOME") or os.path.dirname(App.getUserAppDataDir().rstrip("/"))
    # a copy of this profile, with the recovery copies every 2 s (read when Fission starts)
    App.ParamGet(PREFS).SetInt("AutosaveTestSeconds", 2)
    App.saveParameter()
    s["profile"] = tempfile.mkdtemp(prefix="fission180-crash-")
    shutil.copytree(own, s["profile"], dirs_exist_ok=True)
    App.ParamGet(PREFS).RemInt("AutosaveTestSeconds")
    App.saveParameter()
    from fission180 import crashlog_core, versions_ui

    # this session's recovery and crash folders, as they lie in the copy (nothing of this
    # session goes with it: no copies, no "running" marker)
    s["recovery"] = os.path.join(s["profile"], os.path.relpath(versions_ui.recovery().folder, own))
    crash = crashlog_core.folder_in(App.getUserAppDataDir())
    for folder in (s["recovery"], os.path.join(s["profile"], os.path.relpath(crash, own))):
        shutil.rmtree(folder, ignore_errors=True)
    s["file"] = os.path.join(tempfile.mkdtemp(prefix="fission180-crash-design-"), "Bracket.FCStd")


def crash_start():
    s["child"] = _process("files_crash_child", "files_crash_child.py", {"FISSION180_CRASH_FILE": s["file"]})


crash_start.done = lambda: os.path.isfile(s["facts"])
crash_start.done_what = "the first Fission 180 to have unsaved work with recovery copies written"
crash_start.timeout_s = 300


def crash_kill():
    with open(s["facts"], encoding="utf-8") as handle:
        s["made"] = json.load(handle)
    pid = int(s["made"]["pid"])
    h.check("it is the program started (its process)", pid == int(s["child"].processId()), pid)
    os.kill(pid, signal.SIGKILL)


crash_kill.done = lambda: s["child"].state() == QtCore.QProcess.NotRunning
crash_kill.done_what = "the killed Fission 180 to be gone"


def crash_left():
    from fission180 import versions, versions_ui

    left = versions.list_recovery(s["recovery"])
    labels = sorted(e["label"] for e in left)
    h.check("the crash left the four recovery copies", labels == ["Bracket", "Half Sketch", "Lamp", "Lost Work"], labels)
    h.check(
        "they are the killed session's",
        all(e["session"] == s["made"]["session"] for e in left),
        [e["session"] for e in left],
    )
    on_disk = versions_ui.volume_of_file(s["file"])
    h.check("Bracket's file holds the saved 40 x 10 x 5", abs(on_disk - 2000.0) < 1e-6, on_disk)
    s["sha"] = versions.file_sha1(s["file"])


def restart():
    s["again"] = _process(
        "files_crash_restart",
        "files_crash_restart.py",
        {"FISSION180_CRASH_FACTS": s["facts"], "FISSION180_CRASH_FILE_SHA": s["sha"]},
    )


restart.done = lambda: s["again"].state() == QtCore.QProcess.NotRunning
restart.done_what = "Fission 180 started again to recover the work and finish its checks"
restart.timeout_s = 600


def report():
    try:
        with open(s["result"], "r", encoding="utf-8") as handle:
            result = json.load(handle)
    except (OSError, ValueError) as exc:
        h.check("started again: its result", False, "%s (log: scenario-files_crash_restart.log)" % exc)
        return
    h.check("started again: finished", bool(result.get("finished")))
    for item in result.get("checks", []):
        h.check("[again] %s" % item.get("name"), item.get("ok"), item.get("detail", ""))
    shutil.rmtree(s["profile"], ignore_errors=True)


h.run(
    "files_crash_recover",
    [setup, crash_start, crash_kill, crash_left, restart, report],
    paced_by="state",
)
