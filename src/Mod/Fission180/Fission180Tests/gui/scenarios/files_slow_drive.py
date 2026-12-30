# SPDX-License-Identifier: LGPL-2.1-or-later
"""Saving to a slow network drive (files bug hunt, 2026-12-21; Luca's designs are 60 MB on S:).

The project folder counts as a network drive here (locations_ui.REMOTE); the copying is held by
the test, not by time: the worker waits until the progress window is up.

  1. The first save and a second one: a window says "Saving ... x of y MB" with Stop, the
     design arrives whole, its version is made from the copy on this computer, nothing is left
     on this computer or beside the design. The main window cannot be closed meanwhile. A
     change made while it was copied stays marked as not saved.
  2. Stop: the design on the drive stays as it was, a window says it was not saved, the work
     is kept as a recovery copy.
  3. The drive hangs (a write never returns): Stop gives the window back; when the write comes
     back later, the design on the drive still is as it was.
  4. A design with another one inserted, saved there for the first time: the link is kept
     relative to the design, and opens again.
  5. Opening a big design says so in a window while FreeCAD reads it.
"""

import os
import re
import shutil
import tempfile
import threading

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import versions_input as vi

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
s = {"seen": []}


def new_box(name, length=40):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = length, 10, 5
    doc.recompute()
    return doc


def heavy(doc, points=60000):
    import random

    rnd = random.Random(3)
    feature = doc.addObject("Part::Feature", "Heavy")
    feature.Shape = Part.Compound(
        [Part.Vertex(rnd.random(), rnd.random(), rnd.random()) for _ in range(points)]
    )
    doc.recompute()


def sha(path):
    from fission180 import versions

    return versions.file_sha1(path)


def store(path):
    from fission180 import versions_ui

    return versions_ui.store_of(path)


def leftovers():
    """What a save left on this computer and beside the design."""
    from fission180 import versions_ui

    scratch = os.path.join(versions_ui.user_dir(), "Fission180", "saving")
    here = os.listdir(scratch) if os.path.isdir(scratch) else []
    there = [n for n in os.listdir(s["project"]) if ".FCStd." in n or n.startswith(".fission180-")]
    return here + there


def hold(until):
    """Every piece of a copy waits for the event `until`."""
    from fission180 import design_save

    real = s.setdefault("copy", design_save.copy_in_pieces)

    def held(source, target, report=None, stopped=None):
        def wait(done, total):
            if report is not None:
                report(done, total)
            until.wait(60)
            if s.get("until_stopped"):
                while not stopped():  # (Stop was pressed: the window's thread passes it on)
                    threading.Event().wait(0.01)

        return real(source, target, wait, stopped)

    design_save.copy_in_pieces = held


def let_go():
    from fission180 import design_save, save_progress

    design_save.copy_in_pieces = s["copy"]
    save_progress.ON_SHOW = None


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import design_save, locations_ui, save_progress, versions_ui

    s["project"] = tempfile.mkdtemp(prefix="fission180-slow-")
    s["path"] = os.path.join(s["project"], "Turbine.FCStd")
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    App.ParamGet(PREFS).SetBool("AskDescription", False)
    App.ParamGet(PREFS).SetBool("UseGit", False)
    locations_ui.REMOTE = lambda path: s["project"] in str(path)
    doc = new_box("Turbine")
    heavy(doc)
    s["doc"] = doc.Name
    design_save.CHUNK = 1 << 18
    up = threading.Event()

    def shown(dialog):
        s["title"] = dialog.objectName()
        s["closed"] = Gui.getMainWindow().close()
        doc.getObject("Box").Height = 7  # (an AI changes it while it is copied)
        versions_ui.set_modified(doc, True)
        up.set()

    save_progress.ON_SHOW = shown
    save_progress.STATE["labels"] = []
    hold(up)
    s["ok"] = versions_ui._first_save(doc.Name, s["path"])
    s["labels"] = list(save_progress.STATE["labels"])
    let_go()


setup.done = lambda: len(store(s["path"]).versions()) == 1
setup.done_what = "v1"


def saved_with_progress():
    from fission180 import design_save, versions_ui

    h.check("1 saved", s["ok"] is True, s["ok"])
    h.check("1 a progress window showed", s.get("title") == "Fission180SaveProgress", s.get("title"))
    h.check("1 it counts the megabytes", any("MB" in t for t in s["labels"]), s["labels"][-3:])
    h.check("1 the main window does not close under it", s.get("closed") is False, s.get("closed"))
    h.check("1 the design is whole", design_save.whole(s["path"]))
    info = store(s["path"]).versions()[-1]
    h.check("1 its version is the same file", sha(store(s["path"]).path_of(info)) == sha(s["path"]))
    h.check("1 nothing left behind", leftovers() == [], leftovers())
    h.check(
        "1 a change made meanwhile stays marked", versions_ui.is_modified(App.getDocument(s["doc"]))
    )


def save_again():
    from fission180 import versions_ui

    s["ok"] = versions_ui._save_version(s["doc"], "second")


save_again.done = lambda: len(store(s["path"]).versions()) == 2
save_again.done_what = "v2"


def saved_again():
    from fission180 import locations_ui, versions, versions_ui

    doc = App.getDocument(s["doc"])
    h.check("1 the second save has the change", '"7' in versions.read_design_xml(s["path"]))
    h.check("1 nothing left to save", not versions_ui.is_modified(doc))
    h.check("1 the file counts as ours", not locations_ui.changed_elsewhere(doc))


# -- 2 ----
def stop_it():
    from fission180 import save_progress, versions_ui

    doc = App.getDocument(s["doc"])
    s["sha"] = sha(s["path"])
    doc.getObject("Box").Height = 8
    doc.recompute()
    versions_ui.set_modified(doc, True)
    up = threading.Event()

    def shown(dialog):
        QtTest.QTest.keyClick(dialog, QtCore.Qt.Key_Escape)  # (as a person stops it)
        up.set()

    save_progress.ON_SHOW = shown
    s["until_stopped"] = True
    hold(up)
    s["ok"] = versions_ui._save_version(s["doc"], "stopped")
    s["until_stopped"] = False
    let_go()


def stopped():
    from fission180 import versions, versions_ui

    h.check("2 not saved", s["ok"] is False, s["ok"])
    h.check("2 the design on the drive is as it was", sha(s["path"]) == s["sha"])
    h.check("2 the work stays marked", versions_ui.is_modified(App.getDocument(s["doc"])))
    d = vi.dialog("Fission180SaveFailedDialog")
    h.check("2 a window says so", d is not None, h.popups())
    h.shot("stopped")
    if d is not None:
        d.reject()
    kept = versions.list_recovery(versions_ui.recovery().folder)
    h.check(
        "2 a recovery copy has the change",
        len(kept) == 1 and '"8' in versions.read_design_xml(kept[0]["copy"]),
        kept,
    )
    h.check("2 nothing left behind", leftovers() == [], leftovers())


# -- 3 ----
def drive_hangs():
    from fission180 import save_progress, versions_ui

    s["back"] = threading.Event()
    doc = App.getDocument(s["doc"])
    versions_ui.set_modified(doc, False)

    def shown(dialog):
        doc.getObject("Box").Width = 9  # (an AI changes it while it is copied, and the save comes to nothing)
        versions_ui.set_modified(doc, True)
        dialog.cancel()

    save_progress.ON_SHOW = shown
    real, now = save_progress.clock, [0.0]

    def clock():
        now[0] += 0.5  # (the test's clock: the wait after Stop is over in a few looks)
        return now[0]

    save_progress.clock = clock
    hold(s["back"])
    try:
        s["ok"] = versions_ui._save_version(s["doc"], "hangs")
    finally:
        save_progress.clock = real
    let_go()
    s["workers"] = [t for t in threading.enumerate() if t.name == "Fission180Save"]
    h.check("3 the window is back while the drive still hangs", len(s["workers"]) == 1, s["workers"])
    s["back"].set()


drive_hangs.done = lambda: not any(t.is_alive() for t in s["workers"])
drive_hangs.done_what = "the write that hung to come back"


def unharmed():
    from fission180 import versions_ui

    h.check("3 not saved", s["ok"] is False, s["ok"])
    h.check("3 a change made meanwhile stays marked", versions_ui.is_modified(App.getDocument(s["doc"])))
    h.check("3 the design on the drive is as it was", sha(s["path"]) == s["sha"])
    d = vi.dialog("Fission180SaveFailedDialog")
    if d is not None:
        d.reject()
    there = [n for n in os.listdir(s["project"]) if ".FCStd." in n]
    h.check("3 nothing half-written beside it", there == [], there)


# -- 4 ----
def with_a_link():
    from fission180 import design_insert, versions_ui

    os.makedirs(os.path.join(s["project"], "Cars"))
    s["cart"] = os.path.join(s["project"], "Cars", "Cart.FCStd")
    doc = App.newDocument("Cart")
    s["cart_doc"] = doc.Name
    versions_ui._first_save(doc.Name, s["cart"])
    other = App.getDocument(s["doc"])
    comp = design_insert.insert_linked(doc, other, None)
    doc.recompute()
    s["comp"] = comp.Name
    versions_ui._save_version(doc.Name, "with the turbine")
    s["moved"] = os.path.join(s["project"], "Cart Copy.FCStd")
    versions_ui._first_save(doc.Name, s["moved"], save_as=True)


with_a_link.done = lambda: len(store(s["moved"]).versions()) == 1
with_a_link.done_what = "the design saved in another folder"


def link_kept():
    from fission180 import versions

    for path, relative in ((s["cart"], "../Turbine.FCStd"), (s["moved"], "Turbine.FCStd")):
        xml = versions.read_design_xml(path)
        found = {m.group(2) for m in versions._XLINK_FILE.finditer(xml) if m.group(2)}
        h.check("4 %s: the link is relative" % os.path.basename(path), found == {relative}, found)
    for name in list(App.listDocuments()):
        Gui.getDocument(name).Modified = False
        App.closeDocument(name)
    App.openDocument(s["moved"])


def open_big():
    """A big design says that it is being opened (here every design is big)."""
    from fission180 import save_progress, versions_ui

    for name in list(App.listDocuments()):
        Gui.getDocument(name).Modified = False
        App.closeDocument(name)
    big, save_progress.BIG = save_progress.BIG, 0
    seen = []
    buttons = []

    def shown(dialog):
        seen.append(dialog.labelText())
        buttons.extend(b.text() for b in dialog.findChildren(QtWidgets.QPushButton))

    save_progress.ON_SHOW = shown
    try:
        versions_ui.open_design(s["moved"])
    finally:
        save_progress.BIG = big
        save_progress.ON_SHOW = None
    h.check("5 a window says it is being opened", seen == ["Opening Cart Copy..."], seen)
    h.check("5 with no button (it cannot be stopped)", buttons == [], buttons)
    h.check("5 the window is gone", save_progress.STATE["open"] is None)
    h.check("5 the design is open", App.ActiveDocument.FileName == s["moved"])


def link_opens():
    from fission180 import design_insert

    doc = App.ActiveDocument
    comp = doc.getObject(s["comp"])
    copies = design_insert.copy_features(comp)
    h.check("4 the inserted design is found again", copies and copies[0].Source is not None)
    from fission180 import locations_ui

    locations_ui.REMOTE = None
    for name in list(App.listDocuments()):
        Gui.getDocument(name).Modified = False
        App.closeDocument(name)
    App.newDocument("Scratch")
    shutil.rmtree(s["project"], ignore_errors=True)


# (each failure made here on purpose warns once in the log)
h.IGNORED_ERRORS += (re.compile(r"save failed: .*Turbine\.FCStd: it was stopped"),)

h.run(
    "files_slow_drive",
    [
        setup,
        saved_with_progress,
        save_again,
        saved_again,
        stop_it,
        stopped,
        drive_hangs,
        unharmed,
        with_a_link,
        link_kept,
        open_big,
        link_opens,
    ],
    paced_by="state",
)
