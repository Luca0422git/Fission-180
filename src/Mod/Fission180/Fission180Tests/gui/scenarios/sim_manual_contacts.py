# SPDX-License-Identifier: LGPL-2.1-or-later
"""CONTACTS > Manual Contacts, with real clicks: two bodies picked in the 3D view.

A base with a block standing on it, and a lid 0.5 mm above the block.

A  Sliding: friction greyed; a click on the base's front, then on the block's: each fills its
   field; OK: that pair slides, the others are as before; one undo step.
B  Separation for the block and the lid: refused, they are 0.5 mm apart and it would do nothing.
   Offset Bonded instead: OK, and it is a contact of the study.
C  Only one body clicked: OK says what is missing; Esc changes nothing.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as s

state = {}


def setup():
    doc = App.newDocument("SimManualContacts")
    s.block(doc, "Base", (40, 20, 10), (0, 0, 0))
    s.block(doc, "Top", (20, 20, 10), (10, 0, 10))
    s.block(doc, "Lid", (20, 20, 10), (10, 0, 20.5))
    s.sim().create_study(doc)
    h.fit()


def enter():
    s.workspace("Simulation")


def panel():
    from fission180 import simulation_contact_ui

    p = simulation_contact_ui.ManualContactPanel.last
    return p if p is not None and not p._closed else None


def front(label):
    """The front (y 0) face of a block, in sight from the start view."""
    body = s.body(label)
    s.click_face(
        body,
        s.face_named(body, lambda f: abs(f.BoundBox.YMin) < 1e-6 and abs(f.BoundBox.YMax) < 1e-6),
    )


def kind(a, b):
    return s.sim().contact_options(s.active_study(), s.body(a), s.body(b))["type"]


def open_it():
    s.menu_item("CONTACTS", "Manual Contacts")


def a_choose():
    p = panel()
    if h.check("Manual Contacts opened", p is not None):
        ui.choose(p.kind, "Sliding")
        h.check("friction greyed for Sliding", not p.friction.isEnabled())
        front("Base")


def a_second():
    front("Top")


def a_ok():
    picked = [b.Label for b in panel().picks]
    h.check("both bodies picked", picked == ["Base", "Top"], picked)
    h.check("both light up", len(Gui.Selection.getSelectionEx()) == 2)
    h.check("nothing to complain about", panel().message.text() == "", panel().message.text())
    h.shot("manual_contact")
    s.ok()


def a_check():
    h.check("closed", panel() is None)
    h.check("the pair slides", kind("Base", "Top") == "sliding", kind("Base", "Top"))
    h.check("the other as before", kind("Top", "Lid") == "bonded", kind("Top", "Lid"))
    s.undo()


def a_undone():
    h.check("Undo: bonded again", kind("Base", "Top") == "bonded", kind("Base", "Top"))
    s.redo()


def b_choose():
    h.check("Redo: it slides", kind("Base", "Top") == "sliding")
    ui.choose(panel().kind, "Separation")
    h.check("friction for Separation", panel().friction.isEnabled())
    front("Top")


def b_second():
    front("Lid")


def b_refused():
    s.ok()
    p = panel()
    h.check("refused, still open", p is not None)
    text = p.message.text() if p is not None else ""
    h.check("it says they are apart", "0.5 mm apart" in text and "Offset Bonded" in text, text)
    ui.choose(p.kind, "Offset Bonded")


def b_ok():
    h.check("Offset Bonded reaches", panel().message.text() == "", panel().message.text())
    s.ok()


def b_check():
    found = {(a.Label, b.Label): k for a, b, k in s.sim().contacts(s.active_study())}
    h.check("glued across the gap", found.get(("Top", "Lid")) == "offset_bonded", found)


def c_one():
    front("Base")


def c_ok():
    s.ok()


def c_missing():
    p = panel()
    text = p.message.text() if p is not None else "closed"
    h.check("asks for the second body", "two bodies" in text, text)
    state["before"] = s.sim().study_data(s.active_study())
    s.esc()


def c_check():
    h.check("Esc closed it", panel() is None)
    h.check("nothing changed", s.sim().study_data(s.active_study()) == state["before"])


h.run(
    "sim_manual_contacts",
    [
        setup,
        enter,
        open_it,
        a_choose,
        a_second,
        a_ok,
        a_check,
        a_undone,
        open_it,
        b_choose,
        b_second,
        b_refused,
        b_ok,
        b_check,
        open_it,
        c_one,
        c_ok,
        c_missing,
        c_check,
    ],
    paced_by="state",
)
