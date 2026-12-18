# SPDX-License-Identifier: LGPL-2.1-or-later
"""The second Fission 180 window of the scenario files_two_windows (which holds the design
open and starts this one on a copy of its profile, the same project folder). Only real input.
Its result (files_two_windows_child-result.json) is read by files_two_windows.

  - Opening the design open in the other window asks first: "Open in another Fission 180
    window", saying so ("in another Fission 180 window on this computer"), Open read-only
    the default.
  - Open anyway: the design opens here; made 50 long and saved (no description asked).
  - The note the first window wrote is still the first window's (this one does not take it
    over, and closing here does not remove it).
Not a scenario of its own (it needs the first window)."""

import json
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import versions_input as vi
from Fission180Tests.gui import widget_input as wi

PATH = os.environ.get("FISSION180_TWO_WINDOWS_FILE", "")
FIRST = int(os.environ.get("FISSION180_TWO_WINDOWS_PID", "0") or 0)
s = {}


def dialog():
    return vi.dialog("Fission180OpenElsewhereDialog")


def note():
    from fission180 import locations_ui

    path = locations_ui._note_for(PATH)
    if path is None or not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def open_it():
    Gui.activateWorkbench("Fission180Workbench")
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fission180/Files").SetBool("AskDescription", False)
    App.openDocument(PATH)  # (what Home's tile and File > Open do)


open_it.done = lambda: dialog() is not None
open_it.done_what = "the question: the design is open in another Fission 180 window"


def asked():
    d = dialog()
    text = " ".join(label.text() for label in d.findChildren(QtWidgets.QLabel))
    h.check("the title says another window", d.windowTitle() == "Open in another Fission 180 window", d.windowTitle())
    h.check("it says where", "in another Fission 180 window on this computer" in text, text)
    read_only = vi.child(d, "Fission180OpenReadOnly")
    h.check("Open read-only is the default", read_only is not None and read_only.isDefault())
    h.shot("asked")
    wi.click(vi.child(d, "Fission180OpenAnyway"))


def change_and_save():
    doc = App.ActiveDocument
    h.check("opened here", doc is not None and doc.FileName == PATH, doc and doc.FileName)
    doc.getObject("Box").Length = 50
    doc.recompute()
    from fission180 import versions_ui

    versions_ui.save_design(doc)


change_and_save.done = lambda: not Gui.ActiveDocument.Modified
change_and_save.done_what = "the change saved"


def first_note_kept():
    n = note()
    h.check("the first window's note stays its own", n is not None and n.get("pid") == FIRST, n)
    doc = App.ActiveDocument
    App.closeDocument(doc.Name)


def closed():
    n = note()
    h.check("closing here leaves the first window's note", n is not None and n.get("pid") == FIRST, n)


h.run("files_two_windows_child", [open_it, asked, change_and_save, first_note_kept, closed], paced_by="state")
