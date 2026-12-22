# SPDX-License-Identifier: LGPL-2.1-or-later
"""Nothing silently older than the person thinks (never-lose-work, 2026-12-22).

  1. A recovery copy whose design was saved after it (a crash right after a save, another
     computer's save since): the window says so and does not tick it; recovered all the same,
     the next save asks before it goes over the newer file.
  2. A design with an inserted (linked) design and unsaved work, in another folder than the
     inserted one: recovered, the inserted design is found, also after save and reopen.
  3. Two folders hold a design of the same name: version 1 of the second, opened while version 1
     of the first is open, is the second's own.
  4. Save As Latest of an old version while the file on disk holds work that is no version yet
     (its version could not be recorded, another program saved it): that work becomes a version
     first.
"""

import json
import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import versions_input as vi

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
GONE = "%d-abc123" % (2**22 + 7)  # the session of a program that is not running
s = {}


def new_box(name, length=40):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = length, 10, 5
    doc.recompute()
    return doc


def close_all():
    for name in list(App.listDocuments()):
        if name not in App.listDocuments():
            continue
        gdoc = Gui.getDocument(name)
        if gdoc is not None:
            gdoc.Modified = False
        App.closeDocument(name)


def volume(doc):
    return sum(o.Shape.Volume for o in doc.Objects if o.TypeId == "PartDesign::Body")


def versions_of(path):
    from fission180 import versions_ui

    return versions_ui.store_of(path).versions()


def crash_copy(doc):
    """The recovery copy of `doc`, left by a program that is gone; the design is closed."""
    from fission180 import versions, versions_ui

    rec = versions_ui.recovery()
    versions_ui.set_modified(doc, True)
    key = rec.copy_key(doc)
    h.check("a recovery copy is written", rec.save_copy(doc))
    _copy, side = versions.recovery_paths(rec.folder, key)
    with open(side, encoding="utf-8") as handle:
        data = json.load(handle)
    keep = tempfile.mkdtemp(prefix="fission180-crash-copy-")
    data["session"] = GONE
    paths = versions.recovery_paths(rec.folder, key)
    for path in paths:
        shutil.copy2(path, keep)
    close_all()
    for path in paths:
        shutil.copy2(os.path.join(keep, os.path.basename(path)), path)
    with open(side, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    shutil.rmtree(keep, ignore_errors=True)


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import versions_ui

    s["project"] = tempfile.mkdtemp(prefix="fission180-lose-")
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    App.ParamGet(PREFS).SetBool("AskDescription", False)
    App.ParamGet(PREFS).SetBool("UseGit", False)
    s["path"] = os.path.join(s["project"], "Plate.FCStd")
    s["doc"] = new_box("Plate").Name
    versions_ui._first_save(s["doc"], s["path"])


setup.done = lambda: len(versions_of(s["path"])) == 1
setup.done_what = "Plate v1"


# -- 1 ----
def newer_file():
    from fission180 import versions, versions_ui

    doc = App.getDocument(s["doc"])
    doc.getObject("Box").Length = 50
    doc.recompute()
    crash_copy(doc)
    # the design saved after that copy: 80 long
    doc = App.openDocument(s["path"])
    doc.getObject("Box").Length = 80
    doc.recompute()
    doc.save()
    close_all()
    stamp = os.path.getmtime(s["path"]) + 60
    os.utime(s["path"], (stamp, stamp))
    s["sha"] = versions.file_sha1(s["path"])
    versions_ui.recover_documents()


newer_file.done = lambda: vi.recover_dialog() is not None
newer_file.done_what = "the window with the recovery copies"


def newer_said():
    d = vi.recover_dialog()
    rows = [d.list.item(i).text() for i in range(d.list.count())]
    h.check("1 the copy is listed", len(rows) == 1, rows)
    h.check("1 the row says the design was saved after it", "saved again after this copy" in rows[0], rows)
    h.check("1 it is not ticked", d.ticked() == [], d.ticked())
    h.shot("older_copy")
    from PySide import QtCore

    d.list.item(0).setCheckState(QtCore.Qt.Checked)
    d.accept()


newer_said.done = lambda: any(doc.Label == "Plate" for doc in App.listDocuments().values())
newer_said.done_what = "Plate recovered"


def save_older():
    from fission180 import versions_ui

    doc = [d for d in App.listDocuments().values() if d.Label == "Plate"][0]
    s["doc"] = doc.Name
    h.check("1 the copy's work is here (50 long)", abs(volume(doc) - 2500) < 1e-6, volume(doc))
    versions_ui.save_design(doc)


def older_asked():
    from fission180 import versions

    d = vi.dialog("Fission180ChangedDialog")
    h.check("1 saving it asks first", d is not None, h.popups())
    h.check("1 the newer file is untouched", versions.file_sha1(s["path"]) == s["sha"])
    if d is not None:
        d.reject()
    close_all()


# -- 2 ----
def linked():
    from fission180 import design_insert, versions_ui

    parts = os.path.join(s["project"], "Parts")
    works = os.path.join(s["project"], "Works", "Deep")
    os.makedirs(parts)
    os.makedirs(works)
    s["wheel"] = os.path.join(parts, "Wheel.FCStd")
    s["holder"] = os.path.join(works, "Holder.FCStd")
    wheel = new_box("Wheel", 20)
    wheel.saveAs(s["wheel"])
    holder = new_box("Holder", 40)
    s["doc"] = holder.Name
    versions_ui._first_save(holder.Name, s["holder"])


linked.done = lambda: len(versions_of(s["holder"])) >= 1
linked.done_what = "Holder v1"


def link_and_crash():
    from fission180 import design_insert

    holder = App.getDocument(s["doc"])
    wheel = [d for d in App.listDocuments().values() if d.FileName == s["wheel"]][0]
    design_insert.insert_linked(holder, wheel)
    holder.recompute()
    s["before"] = found(holder)
    h.check("2 the wheel is in the holder", len(s["before"]) == 1, s["before"])
    crash_copy(holder)
    from fission180 import versions_ui

    entries = [e for e in versions_ui.recovery().leftovers() if e["file_name"] == s["holder"]]
    h.check("2 one copy of Holder", len(entries) == 1, entries)
    versions_ui.recover_entry(entries[0])


def found(doc):
    from fission180 import design_insert

    comps = design_insert.linked_components(doc)
    return [
        (c.Label, design_insert.source_path(c), [round(design_insert._volume(design_insert.copy_body(f)), 3) for f in design_insert.copy_features(c)])
        for c in comps
    ]


def link_found():
    from fission180 import design_insert, versions_ui

    doc = [d for d in App.listDocuments().values() if d.Label == "Holder"][0]
    h.check("2 nothing is missing in the recovered design", design_insert.broken(doc) == [], design_insert.broken(doc))
    h.check("2 the inserted design is the same", found(doc) == s["before"], (found(doc), s["before"]))
    versions_ui.save_design(doc)
    s["doc"] = doc.Name


link_found.done = lambda: not Gui.getDocument(s["doc"]).Modified
link_found.done_what = "the recovered design saved"


def link_after_reopen():
    from fission180 import design_insert

    close_all()
    doc = App.openDocument(s["holder"])
    h.check("2 nothing is missing after save and reopen", design_insert.broken(doc) == [], design_insert.broken(doc))
    h.check("2 ... the inserted design is the same", found(doc) == s["before"], found(doc))
    close_all()


# -- 3 ----
def same_name():
    from fission180 import versions, versions_ui

    s["two"] = []
    for folder, length in (("Left", 11), ("Right", 22)):
        os.makedirs(os.path.join(s["project"], folder))
        path = os.path.join(s["project"], folder, "Arm.FCStd")
        doc = new_box("Arm", length)
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        versions_ui.store_of(path).record("")
        s["two"].append(path)
    for path, length in zip(s["two"], (11, 22)):
        doc = versions_ui.open_version(path, versions_of(path)[0])
        h.check(
            "3 version 1 of %s is its own" % os.path.basename(os.path.dirname(path)),
            doc is not None and abs(volume(doc) - length * 50) < 1e-6,
            doc and volume(doc),
        )
        h.check("3 ... and it is known as that design's", versions_ui.version_of(doc)[0] == path)
    from fission180 import locations_ui

    close_all()
    for path, length in zip(s["two"], (11, 22)):
        doc = locations_ui.open_read_only(path, "theirs")
        h.check("3 theirs of the same name: its own", abs(volume(doc) - length * 50) < 1e-6, volume(doc))
    close_all()


# -- 4 ----
def promote_over_unrecorded():
    from fission180 import versions_ui

    path = s["two"][0]
    doc = App.openDocument(path)
    doc.getObject("Box").Length = 33
    doc.recompute()
    doc.save()
    close_all()


def promote_now():
    from fission180 import versions_ui

    path = s["two"][0]
    # the newest work (33 long) is on the disk, and its version was never recorded
    store = versions_ui.store_of(path)
    data = store.read_index()
    first = data["versions"][0]
    for gone in data["versions"][1:]:
        if gone["file"] != first["file"] and os.path.exists(os.path.join(store.folder, gone["file"])):
            os.remove(os.path.join(store.folder, gone["file"]))
    data["versions"] = [first]
    store._write_index(data)
    versions_ui._promote_now(path, versions_of(path)[0], "back to the first")


def nothing_lost():
    from fission180 import versions_ui

    path = s["two"][0]
    volumes = []
    for info in versions_of(path):
        file = versions_ui.store_of(path).extract(info, s["project"], "look-%d.FCStd" % info.number)
        volumes.append(round(versions_ui.volume_of_file(file), 3))
    h.check("4 the newest is the old version again", volumes[-1] == 550.0, volumes)
    h.check("4 the work that was on the disk is a version", 1650.0 in volumes, volumes)
    close_all()
    App.newDocument("Scratch")
    shutil.rmtree(s["project"], ignore_errors=True)


h.run(
    "lose_recover_versions",
    [
        setup,
        newer_file,
        newer_said,
        save_older,
        older_asked,
        linked,
        link_and_crash,
        link_found,
        link_after_reopen,
        same_name,
        promote_over_unrecorded,
        promote_now,
        nothing_lost,
    ],
    paced_by="state",
)
