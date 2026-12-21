# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design is never lost by a save (files bug hunt, 2026-12-21).

  1. The disk fills up while a design is saved (a limit on the size of the files this program
     may write, put on for the save alone): the file on disk stays the whole design saved
     before, the design stays marked as changed, no version is recorded, and a window says it
     was not saved. FreeCAD's own save put the cut-off file in the design's place and said
     nothing.
  2. The same while a recovery copy is written: the older, whole copy stays.
  3. Save again with room: v2, whole, with the change.
  4. Save As to a place that cannot be written: the design keeps its own file and name (the
     next Ctrl+S went to the place that had just failed).
  5. Somebody else saves the file, then this window writes a recovery copy: the next save
     still asks "Changed since you opened it" (the copy made Fission 180 take their file for
     its own).
  6. The same, and the design is closed: their work is not overwritten by the automatic
     version, the close asks.
  7. A design opened read-only (open on another computer) and changed is closed: its file is
     not touched.
  8. Another Fission 180 window that still runs: its recovery copies are not offered as a
     crash's (and not ticked for Delete).
"""

import contextlib
import glob
import os
import re
import resource
import shutil
import signal
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import versions_input as vi

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
s = {}


@contextlib.contextmanager
def full_disk(size):
    """No file can grow past `size` bytes: to a program, a disk that is full half-way."""
    old = resource.getrlimit(resource.RLIMIT_FSIZE)
    was = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, old[1]))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, old)
        signal.signal(signal.SIGXFSZ, was)


def sha(path):
    from fission180 import versions

    return versions.file_sha1(path)


def whole(path):
    from fission180 import versions

    return versions.complete_save(path)


def heavy(doc, points=40000):
    """Something that takes over a megabyte in the file."""
    import random

    rnd = random.Random(3)
    feature = doc.addObject("Part::Feature", "Heavy")
    feature.Shape = Part.Compound(
        [Part.Vertex(rnd.random(), rnd.random(), rnd.random()) for _ in range(points)]
    )
    doc.recompute()


def new_box(name, length=40):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = length, 10, 5
    doc.recompute()
    return doc


def versions_of(path):
    from fission180 import versions_ui

    return len(versions_ui.store_of(path).versions())


def close_all():
    for name in list(App.listDocuments()):
        gdoc = Gui.getDocument(name)
        if gdoc is not None:
            gdoc.Modified = False
        App.closeDocument(name)


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import versions_ui

    s["project"] = tempfile.mkdtemp(prefix="fission180-safe-")
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    App.ParamGet(PREFS).SetBool("AskDescription", False)
    App.ParamGet(PREFS).SetBool("UseGit", False)
    s["path"] = os.path.join(s["project"], "Good.FCStd")
    doc = new_box("Good")
    s["doc"] = doc.Name
    versions_ui._first_save(doc.Name, s["path"])


setup.done = lambda: versions_of(s["path"]) == 1
setup.done_what = "the first save to be recorded as v1"


# -- 1 ----
def save_on_a_full_disk():
    from fission180 import versions_ui

    doc = App.getDocument(s["doc"])
    s["sha"] = sha(s["path"])
    versions_ui.recovery().save_all(forced=True)
    s["copy"] = glob.glob(os.path.join(versions_ui.recovery().folder, "*.FCStd"))
    s["copy_sha"] = [sha(p) for p in s["copy"]]
    heavy(doc)
    versions_ui.set_modified(doc, True)
    # -- 2: the recovery copy first (the save below could write one of its own)
    with full_disk(200000):
        s["count"] = versions_ui.recovery().save_all()
    h.check("2 the recovery copy says it was not written", s["count"] == 0, s["count"])
    h.check("2 there was a copy", len(s["copy"]) == 1, s["copy"])
    h.check("2 the older, whole copy stays", [sha(p) for p in s["copy"]] == s["copy_sha"])
    with full_disk(200000):
        versions_ui._save_version(doc.Name, "too big")


def not_lost():
    from fission180 import versions_ui

    doc = App.getDocument(s["doc"])
    h.check("1 the design on disk is whole", whole(s["path"]), os.path.getsize(s["path"]))
    h.check("1 ... and the one saved before", sha(s["path"]) == s["sha"])
    h.check("1 it is still marked as changed", versions_ui.is_modified(doc))
    h.check("1 no version of it was recorded", versions_of(s["path"]) == 1, versions_of(s["path"]))
    d = vi.dialog("Fission180SaveFailedDialog")
    h.check("1 a window says it was not saved", d is not None, h.popups())
    h.shot("not_saved")
    if d is not None:
        d.reject()
    left = [n for n in os.listdir(s["project"]) if ".FCStd." in n or n.startswith(".fission180-")]
    h.check("1 nothing half-written is left beside it", left == [], left)


# -- 3 ----
def save_with_room():
    from fission180 import versions_ui

    versions_ui._save_version(s["doc"], "room again")


save_with_room.done = lambda: versions_of(s["path"]) == 2
save_with_room.done_what = "v2"


def saved_whole():
    from fission180 import versions, versions_ui

    h.check("3 the design is whole", whole(s["path"]))
    h.check("3 the change is in it", 'name="Heavy"' in versions.read_design_xml(s["path"]))
    h.check("3 it is saved", not versions_ui.is_modified(App.getDocument(s["doc"])))


# -- 4 ----
def save_as_fails():
    from fission180 import versions_ui

    doc = App.getDocument(s["doc"])
    bad = os.path.join(s["project"], "Good.FCStd", "sub", "Elsewhere.FCStd")
    versions_ui._first_save(doc.Name, bad, save_as=True)


def still_its_own():
    doc = App.getDocument(s["doc"])
    h.check("4 it keeps its own file", doc.FileName == s["path"], doc.FileName)
    h.check("4 it keeps its name", doc.Label == "Good", doc.Label)
    d = vi.dialog("Fission180SaveFailedDialog")
    h.check("4 a window says it was not saved", d is not None, h.popups())
    if d is not None:
        d.reject()
    close_all()


# -- 5 ----
def somebody_saves(path, length):
    """Another computer's save of the design (made here in a file of its own, copied over)."""
    from fission180 import versions

    folder = tempfile.mkdtemp(prefix="fission180-theirs-")
    try:
        xml = versions.read_design_xml(path)
        theirs = os.path.join(folder, "theirs.FCStd")
        shutil.copyfile(path, theirs)
        assert '<Float value="40' in xml
        versions.write_design_xml(theirs, xml.replace('<Float value="40', '<Float value="%d' % length, 1))
        shutil.copyfile(theirs, path)
        stamp = os.path.getmtime(path) + 5
        os.utime(path, (stamp, stamp))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def theirs_before_our_copy():
    from fission180 import versions_ui

    s["shared"] = os.path.join(s["project"], "Shared.FCStd")
    doc = new_box("Shared")
    versions_ui._first_save(doc.Name, s["shared"])
    s["doc"] = doc.Name


theirs_before_our_copy.done = lambda: versions_of(s["shared"]) == 1
theirs_before_our_copy.done_what = "Shared v1"


def their_save_then_our_copy():
    from fission180 import versions_ui

    somebody_saves(s["shared"], 77)
    s["theirs"] = sha(s["shared"])
    doc = App.getDocument(s["doc"])
    doc.getObject("Box").Height = 6
    doc.recompute()
    versions_ui.set_modified(doc, True)
    h.check("5 a recovery copy is written", versions_ui.recovery().save_all() == 1)


def our_save():
    from fission180 import versions_ui

    versions_ui.save_design(App.getDocument(s["doc"]))


def asked():
    d = vi.dialog("Fission180ChangedDialog")
    h.check("5 the save asks: it changed since", d is not None, h.popups())
    h.check("5 their file is untouched", sha(s["shared"]) == s["theirs"])
    if d is not None:
        d.reject()


# -- 6 ----
def close_ours():
    from fission180 import versions_ui

    s["may_close"] = versions_ui.closing(App.getDocument(s["doc"]))


def close_asks():
    h.check("6 the close asks first", s["may_close"] is False, s["may_close"])
    h.check("6 their file is untouched", sha(s["shared"]) == s["theirs"])
    close_all()


# -- 7 ----
def read_only():
    from fission180 import locations_ui, versions_ui

    doc = App.openDocument(s["shared"])
    locations_ui._read_only.add(doc.Name)  # (what Open read-only does)
    doc.getObject("Box").Height = 9
    doc.recompute()
    versions_ui.set_modified(doc, True)
    s["may_close"] = versions_ui.closing(doc)


def read_only_kept():
    h.check("7 the close of a read-only design asks", s["may_close"] is False, s["may_close"])
    h.check("7 its file is untouched", sha(s["shared"]) == s["theirs"])
    other_window()


def other_window():
    """8: the recovery copy of another window that still runs (this program's parent stands in
    for it) and one of a program that is gone."""
    from fission180 import versions, versions_ui

    folder = versions_ui.recovery().folder
    for key, pid in (("unsaved-Running", os.getppid()), ("unsaved-Gone", 2**22 + 5)):
        copy, _side = versions.recovery_paths(folder, key)
        shutil.copyfile(s["path"], copy)
        versions.write_recovery_sidecar(folder, key, key, "", "%d-abc123" % pid)
    offered = [e["key"] for e in versions_ui.recovery().crashed()]
    h.check("8 only the crashed one is offered at the start", offered == ["unsaved-Gone"], offered)
    dialog = versions_ui.recover_documents()
    ticked = [e["key"] for e in dialog.ticked()]
    h.check("8 File > Recover Documents ticks only it", ticked == ["unsaved-Gone"], ticked)
    h.check("8 ... and lists both", dialog.list.count() == 2, dialog.list.count())
    dialog.reject()
    for key in ("unsaved-Running", "unsaved-Gone"):
        versions.discard_recovery(folder, key)
    close_all()
    App.newDocument("Scratch")
    shutil.rmtree(s["project"], ignore_errors=True)


# (the failures made here on purpose warn in the log)
h.IGNORED_ERRORS += (
    re.compile(r"recovery copy of Good failed: it could not be written whole"),
    re.compile(r"save failed: .*Good\.FCStd: it could not be written whole"),
    re.compile(r"save failed: .*Elsewhere\.FCStd: the folder is not there"),
)

h.run(
    "files_save_safe",
    [
        setup,
        save_on_a_full_disk,
        not_lost,
        save_with_room,
        saved_whole,
        save_as_fails,
        still_its_own,
        theirs_before_our_copy,
        their_save_then_our_copy,
        our_save,
        asked,
        close_ours,
        close_asks,
        read_only,
        read_only_kept,
    ],
    paced_by="state",
)
