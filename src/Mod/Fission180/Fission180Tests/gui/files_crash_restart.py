# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 started again after a real crash, for the scenario files_crash_recover (which
killed the first Fission 180, files_crash_child.py, with SIGKILL, then starts this one with
the same profile). Only real input. Its result (files_crash_restart-result.json) is read by
files_crash_recover.

  - "Recover unsaved work?" comes up by itself, listing the four designs, all ticked;
    Home shows its banner about unsaved work.
  - Open (Recover) opens both: Lost Work exactly as it was (its objects, volume, faces), never
    saved; Bracket under its own file, shown as changed, with the change made after its save
    (50 long) while the file on disk is as it was saved (40 long: the same bytes).
    Half Sketch, killed while its sketch was open: the three lines drawn since are in it, and
    the sketch opens for editing.
Not a scenario of its own (it needs the crash before it)."""

import json
import os

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import versions_input as vi

FACTS = os.environ.get("FISSION180_CRASH_FACTS", "")
s = {}


def facts(doc):
    from fission180 import electronics

    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    return {
        "label": doc.Label,
        "volume": sum(b.Shape.Volume for b in bodies),
        "faces": sum(len(b.Shape.Faces) for b in bodies),
        "objects": sorted(o.Label for o in doc.Objects),
        "circuits": [electronics.texts_of(one) for one in electronics.designs(doc)],
        "lines": sum(o.GeometryCount for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"),
    }


def by_label(label):
    for doc in App.listDocuments().values():
        if doc.Label == label:
            return doc
    return None


def wait_offer():
    with open(FACTS, encoding="utf-8") as handle:
        s["facts"] = json.load(handle)


wait_offer.done = lambda: vi.recover_dialog() is not None
wait_offer.done_what = "'Recover unsaved work?' to come up by itself at the start"


def offered():
    d = vi.recover_dialog()
    h.check("'Recover unsaved work?' comes up by itself", d is not None)
    entries = vi.recover_entries()
    for label in ("Lost Work", "Bracket", "Half Sketch", "Lamp"):
        h.check("it lists %s" % label, any(e.startswith(label) for e in entries), entries)
    lst = vi.child(d, "Fission180RecoverList") if d is not None else None
    from PySide import QtCore

    ticked = lst is not None and all(
        lst.item(i).checkState() == QtCore.Qt.Checked for i in range(lst.count())
    )
    h.check("all ticked", ticked)
    from fission180 import home_ui

    view = home_ui.view()
    banner = view.findChild(object, "Fission180HomeRecovery") if view is not None else None
    h.check("Home shows its banner about unsaved work", banner is not None and banner.isVisible())
    h.shot("offered")
    h.check("Open clicked", vi.recover_button("Open"))


def recovered():
    want = s["facts"]
    lost, bracket = by_label("Lost Work"), by_label("Bracket")
    half, lamp = by_label("Half Sketch"), by_label("Lamp")
    h.check("Half Sketch is open again", half is not None, list(App.listDocuments()))
    h.check("its sketch was open when it was killed", want["sketch_open"])
    h.check("Lost Work is open again", lost is not None, list(App.listDocuments()))
    h.check("Bracket is open again", bracket is not None, list(App.listDocuments()))
    for doc, key in ((lost, "lost"), (bracket, "bracket"), (half, "half"), (lamp, "lamp")):
        if doc is None:
            continue
        got, exp = facts(doc), want[key]
        h.check("%s: the same objects" % exp["label"], got["objects"] == exp["objects"], got["objects"])
        h.check(
            "%s: exactly its volume" % exp["label"],
            abs(got["volume"] - exp["volume"]) < 1e-9,
            (got["volume"], exp["volume"]),
        )
        h.check("%s: the same faces" % exp["label"], got["faces"] == exp["faces"], got["faces"])
        h.check("%s: the electronics" % exp["label"], got["circuits"] == exp["circuits"], len(got["circuits"]))
        h.check("%s: the sketch lines" % exp["label"], got["lines"] == exp["lines"], got["lines"])
        h.check("%s: shown as changed (to be saved)" % exp["label"], Gui.getDocument(doc.Name).Modified)
    if lost is not None:
        h.check("Lost Work: still never saved (no file)", lost.FileName == "", lost.FileName)
    if bracket is not None:
        h.check(
            "Bracket: under its own file",
            os.path.normcase(bracket.FileName) == os.path.normcase(want["bracket"]["file"]),
            bracket.FileName,
        )
        h.check("Bracket: the change after its save (50 long)", abs(want["bracket"]["volume"] - 2500.0) < 1e-6)
        from fission180 import versions

        # (read as bytes: versions_ui.volume_of_file reads the open design for its path)
        same = versions.file_sha1(want["bracket"]["file"]) == os.environ.get("FISSION180_CRASH_FILE_SHA")
        h.check("the file on disk is as it was saved (recovering does not write it)", same)
    h.check("Lamp is open again", lamp is not None, list(App.listDocuments()))
    if lamp is not None:
        from fission180 import electronics, electronics_board3d

        obj = electronics.designs(lamp)[0]
        h.check("Lamp: the last change on its board", "Unsaved" in str(electronics.texts_of(obj)))
        board = electronics_board3d.component(obj)
        h.check("Lamp: its 3D board is its own", board is not None and len(electronics_board3d.parts_in(board)) == 2)
    h.shot("recovered")
    if half is not None:
        h.check("Half Sketch: the three lines", facts(half)["lines"] == 3, facts(half)["lines"])
        App.setActiveDocument(half.Name)
        s["half"] = Gui.getDocument(half.Name)
        h.check("no sketch is open by itself", s["half"].getInEdit() is None)
        s["half"].setEdit(half.getObject("Sketch").Name)


recovered.done = lambda: s.get("half") is None or s["half"].getInEdit() is not None
recovered.done_what = "the half drawn sketch to open"


def sketch_open():
    if s.get("half") is not None:
        h.shot("half-sketch")
        s["half"].resetEdit()


h.run("files_crash_restart", [wait_offer, offered, recovered, sketch_open], paced_by="state")
