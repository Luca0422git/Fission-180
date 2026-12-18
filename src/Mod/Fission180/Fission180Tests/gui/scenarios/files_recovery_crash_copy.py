# SPDX-License-Identifier: LGPL-2.1-or-later
"""A crash's recovery copy is not overwritten by this session's own copies (files bug hunt,
2026-12-18).

A recovery copy is named after its design: its file, or "unsaved-<name>" for a design never
saved. After a crash, Home offers the copies; a person who chose Later (or did not notice)
and then made a new design called the same as the lost one (a new design is "Unnamed" every
time) had the crash's copy overwritten by the first autosave of the new one: the unsaved work
was gone. Only "clear when saved or closed" knew to keep another session's copy.

  A  A crash's copy of an unsaved "Unnamed" (a 10 mm cube, another session's sidecar).
  B  A new "Unnamed" here, a 20 mm cube; Ctrl+Shift+S writes the copies at once: the crash's
     copy is untouched (same bytes, still the other session's) and still offered; this
     design's own copy is written beside it.
  C  The new design closed without saving: its own copy goes, the crash's stays.
"""

import hashlib
import json
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h

s = {}
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"


def recovery():
    from fission180 import versions_ui

    return versions_ui.recovery()


def sha1(path):
    with open(path, "rb") as handle:
        return hashlib.sha1(handle.read()).hexdigest()


def make_box(document, size):
    body = document.addObject("PartDesign::Body", "Body")
    box = document.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length = box.Width = box.Height = size
    document.recompute()
    return body


def entries():
    from fission180 import versions

    return versions.list_recovery(recovery().folder)


def setup():
    from fission180 import versions

    Gui.activateWorkbench("Fission180Workbench")
    rec = recovery()
    h.check("recovery copies are on", rec is not None)
    for entry in entries():
        versions.discard_recovery(rec.folder, entry["key"])
    # A: what a crash leaves: this design's copy, made another session's
    d = App.newDocument("Unnamed")
    make_box(d, 10)
    h.check("A the copy is written", rec.save_copy(d))
    key = versions.recovery_key(d.Name, d.FileName)
    copy, side = versions.recovery_paths(rec.folder, key)
    data = json.load(open(side, encoding="utf-8"))
    data["session"] = "crashed-session"
    with open(side, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    s["key"], s["copy"], s["side"] = key, copy, side
    s["sha"] = sha1(copy)
    App.closeDocument(d.Name)  # (a crash never gets to clear it; closing here keeps it)
    h.check("A the crash's copy is there", os.path.isfile(copy) and sha1(copy) == s["sha"])


def b_new_design():
    d = App.newDocument("Unnamed")
    h.check("B the new design is called the same", d.Name == "Unnamed", d.Name)
    make_box(d, 20)
    h.fit()


def b_save_copies():
    h.press("s", QtCore.Qt.ControlModifier | QtCore.Qt.ShiftModifier)


def b_kept():
    from fission180 import versions

    h.check("B the crash's copy is untouched", sha1(s["copy"]) == s["sha"])
    h.check(
        "B it is still the other session's",
        versions.recovery_session(recovery().folder, s["key"]) == "crashed-session",
    )
    offered = [e["key"] for e in recovery().leftovers()]
    h.check("B it is still offered", s["key"] in offered, offered)
    own = [e for e in entries() if e["session"] == recovery().session]
    h.check("B this design's own copy is written beside it", len(own) == 1, own)
    s["own"] = own[0]["copy"] if own else None


def c_close():
    Gui.getDocument("Unnamed").Modified = False  # (closed without the "save?" question)
    App.closeDocument("Unnamed")


def c_after():
    h.check("C the closed design's own copy is gone", not (s["own"] and os.path.isfile(s["own"])))
    h.check("C the crash's copy stays", os.path.isfile(s["copy"]) and sha1(s["copy"]) == s["sha"])


def cleanup():
    from fission180 import versions

    versions.discard_recovery(recovery().folder, s["key"])


h.run(
    "files_recovery_crash_copy",
    [setup, b_new_design, b_save_copies, b_kept, c_close, c_after, cleanup],
    paced_by="state",
)
