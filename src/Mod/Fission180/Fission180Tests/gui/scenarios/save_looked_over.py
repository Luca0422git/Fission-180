# SPDX-License-Identifier: LGPL-2.1-or-later
"""A save is no damage (2026-12-24). A design that was just made or opened is looked over on a worker thread
(versions_ui._check_health). When that fell into its first save to a slow drive, a window said it is damaged, "it is
not there any more", and its next save asked for a new name: it has its file's name by then, and the file is still on
its way. The test holds the copy until the look has been taken, so this happens at every run.

  1. A design is made and saved to a slow drive in one go (as an AI app does it): not damaged, and its next save is
     an ordinary one.
  2. A design is opened from a folder whose files cannot be renamed and saved at once: a piece of the file is there when
     it is looked at (or nothing yet). Not damaged.

A damaged file is still said, and never saved over: files_damaged."""

import os
import tempfile
import threading

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import versions_input as vi

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
s = {}


def make(name):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    body.newObject("PartDesign::AdditiveBox", "Box").Length = 40
    doc.recompute()
    return doc


def looks():
    return [t for t in threading.enumerate() if t.name == "Fission180Health"]


def hold_copies():
    """A copy to the drive waits, with its first piece written, until the design has been looked over."""
    from fission180 import design_save, doc_opened

    asked = threading.Event()
    doc_opened.on_opened(asked_for := lambda doc: asked.set() if design_save.saving() else None)
    s["asked_for"] = asked_for
    real = s["copy"] = design_save.copy_in_pieces

    def held(source, target, report=None, stopped=None):
        def wait(done, total):
            if report is not None:
                report(done, total)
            if s.get("wait_for_look"):
                s["wait_for_look"] = False
                s["asked"] = asked.wait(20) if s["first"] else True
                if "go" in s:
                    s["go"].set()  # (now the file is looked at: its first piece is there)
                for thread in looks():
                    thread.join(20)

        return real(source, target, wait, stopped)

    design_save.copy_in_pieces = held


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import locations_ui

    s["project"] = tempfile.mkdtemp(prefix="fission180-looked-")
    s["path"] = os.path.join(s["project"], "Turbine.FCStd")
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    App.ParamGet(PREFS).SetBool("AskDescription", False)
    App.ParamGet(PREFS).SetBool("UseGit", False)
    locations_ui.REMOTE = lambda path: s["project"] in str(path)
    hold_copies()


# -- 1 ----
def first_save():
    from fission180 import versions_ui

    s["first"] = s["wait_for_look"] = True
    doc = make("Turbine")
    s["doc"] = doc.Name
    s["ok"] = versions_ui._first_save(doc.Name, s["path"])


def versions():
    from fission180 import versions_ui

    return len(versions_ui.store_of(s["path"]).versions())


first_save.done = lambda: versions() == 1 and known()
first_save.done_what = "version 1, and the design looked over"


def known():
    """Nothing is being looked at, and what was seen has been taken in."""
    from fission180 import versions_ui

    check = versions_ui._health.get(s["doc"])
    return not looks() and (check is None or "what" in check and check.get("taken", True))


def not_damaged(what):
    from fission180 import versions_ui

    doc = App.getDocument(s["doc"])
    h.check("%s: not damaged" % what, s["doc"] not in versions_ui._damaged, versions_ui._damaged)
    h.check("%s: no window says so" % what, vi.dialog("Fission180DamagedDialog") is None, h.popups())
    h.check("%s: the next save asks nothing" % what, versions_ui.must_ask(doc) == "", versions_ui.must_ask(doc))


def after_first():
    h.check("1 saved", s["ok"] is True, s["ok"])
    h.check("1 the design was looked at while its file was on the way", s.get("asked") is True, s.get("asked"))
    not_damaged("1")


def save_again():
    from fission180 import versions_ui

    doc = App.getDocument(s["doc"])
    doc.getObject("Box").Height = 7
    doc.recompute()
    versions_ui.set_modified(doc, True)
    versions_ui.save_design(doc)


save_again.done = lambda: versions() == 2
save_again.done_what = "version 2"


def close():
    App.closeDocument(s["doc"])


# -- 2 ----
def open_it():
    from fission180 import design_save, locations_ui, versions_ui

    locations_ui.REMOTE = lambda path: False
    versions_ui._direct.add(versions_ui._folder_key(s["path"]))  # (a folder that refuses renames)
    design_save.CHUNK = 1 << 10
    real, go = design_save.damage, threading.Event()

    def damage(path, full=True):
        go.wait(20)
        return real(path, full)

    design_save.damage = damage
    s["go"], s["damage"] = go, real
    s["doc"] = App.openDocument(s["path"]).Name


open_it.done = lambda: bool(looks())
open_it.done_what = "the design is being looked over"


def save_what_was_just_opened():
    from fission180 import design_save, versions_ui

    s["first"], s["wait_for_look"], s["looked"] = False, True, bool(looks())
    doc = App.getDocument(s["doc"])
    doc.getObject("Box").Height = 9
    doc.recompute()
    s["ok"] = versions_ui._save_version(doc.Name, "at once")
    design_save.damage = s["damage"]


save_what_was_just_opened.done = lambda: versions() == 3 and known()
save_what_was_just_opened.done_what = "version 3, and the design looked over"


def after_opened():
    from fission180 import versions as core

    h.check("2 saved", s["ok"] is True, s["ok"])
    h.check("2 it was being looked over when the save began", s["looked"])
    h.check("2 the file has the change", '"9' in core.read_design_xml(s["path"]))
    not_damaged("2")


h.run(
    "save_looked_over",
    [setup, first_save, after_first, save_again, close, open_it, save_what_was_just_opened, after_opened, close],
    paced_by="state",
)
