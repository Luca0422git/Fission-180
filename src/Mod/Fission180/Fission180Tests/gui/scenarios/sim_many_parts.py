# SPDX-License-Identifier: LGPL-2.1-or-later
"""A study in a design of many parts, with real clicks: 18 parts (two rails with 50 square holes each,
standoffs, screws, nuts). Making the study stopped the window for over three minutes until 2026-12-23.

A  Create Study: while Fission 180 looks at which parts touch its window is up; Cancel: New Study says that no
   study was made, there is none in the design and no undo step.
B  Create Study again, to the end: the study is there, no window is left, the Pre-check light shows.
C  Contact Manager: opens with every pair.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as s

state = {"seen": 0}


def setup():
    from fission180 import contact_progress
    from Fission180Tests.headless import body_gap_check as parts

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("ManyParts")
    doc.UndoMode = 1
    parts.put(doc, *[shape for _n, shape in parts.frame("c_channel_1x2x1x25_round", 5)][:18])
    state["after"], contact_progress.AFTER_MS = contact_progress.AFTER_MS, 0  # (whatever the computer)
    h.fit()


def enter():
    s.workspace("Simulation")


def _window():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == "Fission180ContactProgress" and w.isVisible():
            return w
    return None


def _create(at=None):
    """Create Study clicked; at: Cancel is pressed when so many pairs are looked at."""
    from fission180 import body_gap

    looked = body_gap.looked_at

    def watched(pairs):
        for k, pair in enumerate(looked(pairs)):
            window = _window()
            state["seen"] += window is not None
            if window is not None and k == at:
                window.cancel()
            yield pair

    body_gap.looked_at = watched
    try:
        s.click_widget(s.new_study_dialog().create_button)
    finally:
        body_gap.looked_at = looked


# -- A ------------------------------------------------------------------------------------------
def a_cancel():
    state["undos"] = s.doc().UndoCount
    _create(at=4)


def a_check():
    dialog = s.new_study_dialog()
    h.check("its window was up", state["seen"] > 0, state)
    if h.check("New Study is still open", dialog is not None):
        h.check("says that no study was made", "no study was made" in dialog.message.text(), dialog.message.text())
    h.check("no study in the design", not s.studies(), s.studies())
    h.check("no undo step", s.doc().UndoCount == state["undos"], s.doc().UndoNames)
    h.check("no window left", _window() is None)
    h.shot("cancelled")


# -- B ------------------------------------------------------------------------------------------
def b_create():
    _create()


def b_check():
    h.check("the study is made", len(s.studies()) == 1, s.studies())
    h.check("New Study closed", s.new_study_dialog() is None)
    h.check("no window left", _window() is None)
    h.check("the Pre-check light", s.light() in ("red", "yellow", "green"), s.light())


# -- C ------------------------------------------------------------------------------------------
def c_open():
    s.menu_item("CONTACTS", "Contact Manager")


def c_check():
    from fission180 import contact_progress, simulation_dialogs

    contact_progress.AFTER_MS = state["after"]
    manager = simulation_dialogs.ContactManager.last
    study = s.active_study()
    pairs = len(s.sim().contacts(study))
    if h.check("Contact Manager opened", manager is not None and manager.isVisible()):
        rows = manager.table.rowCount()
        h.check("a row for every pair", rows >= pairs > 15, (rows, pairs))
        manager.reject()


h.run(
    "sim_many_parts",
    [setup, enter, a_cancel, a_check, b_create, b_check, c_open, c_check],
    paced_by="state",
)
