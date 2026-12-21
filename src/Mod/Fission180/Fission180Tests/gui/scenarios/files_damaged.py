# SPDX-License-Identifier: LGPL-2.1-or-later
"""Opening a damaged design (files bug hunt, 2026-12-21). FreeCAD opens a file that was cut off
(a copy that broke off, a sync app, a stick pulled out) without a word, the parts it could not
read empty; the next save, or the automatic version on close, then put that over the file.

  1. A design cut off after two thirds: a window says it is damaged; its version history is one
     click away.
  2. Changed and closed: the file is not touched, the close asks.
  3. Save asks for a new name; the new design is a normal one, the damaged file still there.
  4. An empty file, and a file that is no design: said in plain words, no design is left open.
  5. A whole design opens without any such window.
"""

import os
import re
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import versions_input as vi

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
s = {}


def sha(path):
    from fission180 import versions

    return versions.file_sha1(path)


def close_all():
    for name in list(App.listDocuments()):
        Gui.getDocument(name).Modified = False
        App.closeDocument(name)


def checked(name):
    """The look over the design's file is done."""
    from fission180 import versions_ui

    return "what" in versions_ui._health.get(name, {})


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import versions_ui

    s["project"] = tempfile.mkdtemp(prefix="fission180-damaged-")
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    App.ParamGet(PREFS).SetBool("AskDescription", False)
    App.ParamGet(PREFS).SetBool("UseGit", False)
    doc = App.newDocument("Lamp")
    for i in range(3):
        part = doc.addObject("Part::Feature", "Imported%d" % i)
        part.Shape = Part.makeSphere(5 + i)
    doc.recompute()
    s["path"] = os.path.join(s["project"], "Lamp.FCStd")
    versions_ui._first_save(doc.Name, s["path"])


setup.done = lambda: vi_versions() == 1
setup.done_what = "v1"


def vi_versions():
    from fission180 import versions_ui

    return len(versions_ui.store_of(s["path"]).versions())


def open_whole():
    from fission180 import versions_ui

    close_all()
    s["whole"] = versions_ui.open_design(s["path"]).Name


open_whole.done = lambda: checked(s["whole"])
open_whole.done_what = "the whole design to be looked over"


def cut_and_open():
    from fission180 import versions_ui

    h.check("5 a whole design opens without a word", vi.dialog("Fission180DamagedDialog") is None)
    close_all()
    with open(s["path"], "rb") as handle:
        data = handle.read()
    with open(s["path"], "wb") as handle:
        handle.write(data[: len(data) * 2 // 3])
    s["sha"] = sha(s["path"])
    s["doc"] = versions_ui.open_design(s["path"]).Name


cut_and_open.done = lambda: vi.dialog("Fission180DamagedDialog") is not None
cut_and_open.done_what = "the window that says it is damaged"


def said():
    d = vi.dialog("Fission180DamagedDialog")
    h.shot("damaged")
    h.check("1 its versions are offered", d.history is not None)
    if d.history is not None:
        d.history.click()


said.done = lambda: vi.dialog("Fission180HistoryDialog") is not None
said.done_what = "the version history"


def change_and_close():
    from fission180 import versions_ui

    vi.dialog("Fission180HistoryDialog").reject()
    doc = App.getDocument(s["doc"])
    doc.addObject("Part::Box", "More")
    doc.recompute()
    versions_ui.set_modified(doc, True)
    h.check("2 the close asks", versions_ui.closing(doc) is False)
    h.check("2 the damaged file is not touched", sha(s["path"]) == s["sha"])
    versions_ui.save_design(doc)


change_and_close.done = lambda: vi.dialog("Fission180SaveDialog") is not None
change_and_close.done_what = "the Save dialog to ask for a new name"


def save_as_new():
    d = vi.dialog("Fission180SaveDialog")
    d.name.setText("Lamp rescued")
    d.accept()


save_as_new.done = lambda: os.path.isfile(os.path.join(s["project"], "Lamp rescued.FCStd"))
save_as_new.done_what = "the new design"


def rescued():
    from fission180 import design_save, versions_ui

    doc = App.getDocument(s["doc"])
    h.check("3 the new file is whole", design_save.damage(doc.FileName) == "", doc.FileName)
    h.check("3 the damaged one is still there", sha(s["path"]) == s["sha"])
    h.check("3 it saves as usual now", versions_ui.must_ask(doc) == "", versions_ui.must_ask(doc))
    close_all()


def bad_file(name, data):
    from fission180 import versions_ui

    path = os.path.join(s["project"], name)
    with open(path, "wb") as handle:
        handle.write(data)
    h.check("4 %s: not opened" % name, versions_ui.open_design(path) is None)
    d = vi.dialog("Fission180DamagedDialog")
    h.check("4 %s: said in a window" % name, d is not None, h.popups())
    if d is not None:
        d.reject()
    h.check("4 %s: nothing left open" % name, not App.listDocuments(), list(App.listDocuments()))


def empty_file():
    bad_file("Empty.FCStd", b"")


def no_design():
    bad_file("Letter.FCStd", b"Dear Luca, ...")
    App.newDocument("Scratch")
    shutil.rmtree(s["project"], ignore_errors=True)


# (the damage made here on purpose warns in the log; FreeCAD's own words on it)
h.IGNORED_ERRORS += (
    re.compile(r"is damaged: "),
    re.compile(r"Failed to load|Invalid project file|Exception opening file|compression file"),
    re.compile(r"GuiDocument.xml|Exception message is:|invalid document structure"),
)

h.run(
    "files_damaged",
    [setup, open_whole, cut_and_open, said, change_and_close, save_as_new, rescued, empty_file, no_design],
    paced_by="state",
)
