# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 killed at fifteen moments, and what a person finds afterwards (never-lose-work,
2026-12-22).

For each moment a second Fission 180 (Fission180Tests/gui/lose_kill_child.py) saves Bracket 40
long (volume 40 x 10 x 5 = 2000), makes it 50 long (2500), and is killed (SIGKILL) at that place
in its work. Then, for every one of them, with its profile and its folder:

  - the design on the disk opens, whole: the one saved before or the new one, never in between;
  - every version in its history is whole, and 40 is one of them;
  - the newest work (50) is there: in the file, or offered as unsaved work;
  - nothing of the broken-off save is left beside the design;
  - the next save goes, and no version is missing afterwards.
"""

import json
import os
import re
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
AT_ONCE = 3
# moment -> (volumes the file may hold, the unsaved work offered, volumes in the history)
MOMENTS = {
    "stage_half": (2000, [2500], [2000]),
    "stage_whole": (2000, [2500], [2000]),
    "between_names": (2000, [2500], [2000]),
    "not_packed": (2000, [2500], [2000]),
    "saved_no_version": (2500, [], [2000]),
    "version_half": (2500, [], [2000]),
    "version_no_index": (2500, [], [2000]),
    "recovery_half": (2000, [2500], [2000]),
    "recovery_not_packed": (2000, [2500], [2000]),
    "in_a_dialog": (2000, [2500], [2000]),
    "in_a_sketch": (2000, [2500], [2000]),
    "in_a_recompute": (2000, [2500], [2000]),
    # (Bracket's 2500 and the inserted Wheel's 1500: as both were in the window. Wheel's file still says 1000)
    "linked_open": (2000, [1500, 4000], [2000]),
    "network_half": (2000, [2500], [2000]),
    "moving": (3500, [], [2000, 3500]),
}
s = {"waiting": list(MOMENTS), "running": {}, "gone": {}}


def program():
    folders = [os.path.join(os.environ["PREFIX"], "bin")] if os.environ.get("PREFIX") else []
    folders.append(os.path.join(App.getHomePath(), "bin"))
    for folder in folders:
        for name in ("Fission180", "fission180", "FreeCAD", "freecad"):
            path = os.path.join(folder, name)
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
    return None


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    App.ParamGet(PREFS).SetBool("AskDescription", False)
    App.ParamGet(PREFS).SetBool("UseGit", False)
    s["program"] = program()
    h.check("the program is found", s["program"] is not None)
    s["out"] = os.environ.get("FISSION180_SMOKE_OUT") or tempfile.mkdtemp()
    own = os.environ.get("FREECAD_USER_HOME") or os.path.dirname(App.getUserAppDataDir().rstrip("/"))
    App.saveParameter()
    from fission180 import crashlog_core, versions_ui

    s["profile"] = tempfile.mkdtemp(prefix="fission180-kill-profile-")
    shutil.copytree(own, s["profile"], dirs_exist_ok=True)
    for folder in (versions_ui.recovery().folder, crashlog_core.folder_in(App.getUserAppDataDir())):
        shutil.rmtree(os.path.join(s["profile"], os.path.relpath(folder, own)), ignore_errors=True)


def start(moment):
    root = tempfile.mkdtemp(prefix="fission180-kill-%s-" % moment)
    profile = tempfile.mkdtemp(prefix="fission180-kill-user-")
    shutil.copytree(s["profile"], profile, dirs_exist_ok=True)
    env = QtCore.QProcessEnvironment.systemEnvironment()
    for key, value in (
        ("FREECAD_USER_HOME", profile),
        ("FISSION180_SCENARIO", "lose_kill_child"),
        ("FISSION180_SCENARIO_FILE", os.path.join(HERE, "lose_kill_child.py")),
        ("LOSE_ROOT", root),
        ("LOSE_MOMENT", moment),
    ):
        env.insert(key, value)
    process = QtCore.QProcess()
    process.setProcessEnvironment(env)
    process.setProcessChannelMode(QtCore.QProcess.MergedChannels)
    process.setStandardOutputFile(os.path.join(s["out"], "lose_kill-%s.log" % moment))
    process.start(s["program"], [os.path.join(HERE, "scenario_launcher.py")])
    return process, root, profile


def kill_them():
    pass


def all_gone():
    for moment, (process, root, profile) in list(s["running"].items()):
        if process.state() == QtCore.QProcess.NotRunning:
            s["gone"][moment] = (root, profile)
            del s["running"][moment]
    while s["waiting"] and len(s["running"]) < AT_ONCE:
        moment = s["waiting"].pop(0)
        s["running"][moment] = start(moment)
    return not s["running"] and not s["waiting"]


kill_them.done = all_gone
kill_them.done_what = "every one of them to be killed"
kill_them.timeout_s = 400


def volume(path):
    """The volume in a design file (read from a copy: nothing here opens the file itself)."""
    from fission180 import versions_ui

    folder = tempfile.mkdtemp(prefix="fission180-kill-look-")
    try:
        copy = os.path.join(folder, "Look.FCStd")
        shutil.copyfile(path, copy)
        got = versions_ui.volume_of_file(copy)
        return None if got is None else round(got, 6)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def close_all():
    for name in list(App.listDocuments()):
        if name in App.listDocuments():
            Gui.getDocument(name).Modified = False
            App.closeDocument(name)


def recovered(entry):
    """The design of a recovery copy, opened, and what the person was told."""
    from fission180 import commands, versions_ui

    said, tell = [], commands.tell
    commands.tell = lambda msg: (said.append(msg), tell(msg))
    try:
        return versions_ui.recover_entry(entry), " ".join(said)
    finally:
        commands.tell = tell


def look(moment):
    """What is left of the Fission 180 killed at `moment`, looked at as the next start does."""
    from fission180 import design_save, versions, versions_ui

    in_file, offered, history = MOMENTS[moment]
    root, profile = s["gone"][moment]
    path = os.path.join(root, "Bracket.FCStd")
    facts = os.path.join(root, "facts.json")
    failed = os.path.join(root, "failed.txt")
    why = open(failed, encoding="utf-8").read() if os.path.exists(failed) else "no facts"
    if not h.check("%s: it was killed there" % moment, os.path.exists(facts), why[-700:]):
        return
    with open(facts, encoding="utf-8") as handle:
        user = json.load(handle)["user"]
    was = versions_ui.user_dir
    versions_ui.user_dir = lambda: user
    try:
        h.check("%s: the design is whole" % moment, design_save.damage(path) == "", design_save.damage(path))
        h.check("%s: it holds %d" % (moment, in_file), volume(path) == in_file, volume(path))
        kept = [versions_ui.store_of(path).path_of(v) for v in versions_ui.store_of(path).versions()]
        h.check("%s: its history" % moment, [volume(p) for p in kept] == history, [volume(p) for p in kept])
        versions_ui.take_broken_off_saves()
        rec = versions_ui.Recovery()
        entries = rec.crashed()
        found = sorted(volume(e["copy"]) for e in entries)
        h.check("%s: the unsaved work offered" % moment, found == offered, found)
        h.check("%s: ... all ticked" % moment, not any(e["newer"] for e in entries), entries)
        left = [n for n in os.listdir(root) if n.startswith((".fission180-save-", ".sf-"))]
        h.check("%s: nothing half-done left beside it" % moment, left == [], left)
        # -- the person goes on: recovers what is offered, changes something, saves
        for entry in entries:
            if entry["label"] == "Bracket":
                doc, said = recovered(entry)
                break
        else:
            doc = App.openDocument(path)
        if moment == "in_a_sketch":
            sketch = doc.getObject("Sketch")
            lines = sketch.GeometryCount if sketch is not None else None
            h.check("in_a_sketch: the line drawn is there", lines == 1, lines)
        if moment == "linked_open":
            from fission180 import design_insert

            h.check("linked_open: the other design is found", design_insert.broken(doc) == [])
            # Only Bracket is recovered: its Wheel is the one of Wheel.FCStd, from the first moment and not without a
            # word. (It was that a moment later; a save before kept the 1500 until the next opening.)
            copies = [c for w in design_insert.linked_components(doc) for c in design_insert.copy_features(w)]
            wheel = sum(copy.Shape.Volume for copy in copies)
            h.check("linked_open: Bracket shows the Wheel that is saved", round(wheel, 6) == 1000, wheel)
            h.check("linked_open: and says so",
                    "recovered" in said and "last saved in its own design: Wheel" in said, said)
        doc.getObject("Box").Height = 6
        doc.recompute()
        versions_ui.set_modified(doc, True)
        if not h.check("%s: the next save goes" % moment, versions_ui.save_version_now(doc, "on")):
            return
        close_all()
        now = [volume(versions_ui.store_of(path).path_of(v)) for v in versions_ui.store_of(path).versions()]
        more = 1000.0 if moment in ("linked_open", "moving") else 0.0
        want = sorted(set(history + [in_file])) + [3000.0 + more]
        h.check("%s: no version is missing" % moment, now == want, (now, want))
    finally:
        versions_ui.user_dir = was
        close_all()
        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(profile, ignore_errors=True)


def step_for(moment):
    def step():
        look(moment)

    step.__name__ = "after_" + moment
    return step


# (volume() reads a design away from the ones it inserts; "moving": killed before Bracket was told
# where its Wheel went)
h.IGNORED_ERRORS += (
    re.compile(r"fission180-kill-look-[^/]*/(Parts/)?Wheel\.FCStd"),
    re.compile(r"fission180-kill-moving-[^/]*/Wheel\.FCStd"),
)


def finish():
    App.newDocument("Scratch")
    shutil.rmtree(s["profile"], ignore_errors=True)


h.run("lose_kill_moments", [setup, kill_them] + [step_for(m) for m in MOMENTS] + [finish], paced_by="state")
