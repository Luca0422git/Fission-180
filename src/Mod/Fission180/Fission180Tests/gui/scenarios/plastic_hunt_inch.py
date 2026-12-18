# SPDX-License-Identifier: LGPL-2.1-or-later
"""The PLASTIC dialogs in an inch design (bug hunt, 2026-12-18), real input only: their value
boxes show inches, so what they say about a size must be in inches too, not in millimetres.

The enclosure of plastic_boss (60 x 40 x 20 mm shelled 2, its lid, the boss points), the
design switched to inches. Boss: click the points' row, Side 1, Hole Diameter 1 (inch: wider
than the boss): held at the largest that fits, the note in inches (it was refused, the sizes
in mm, before 2026-12-18); Major Tip Radius 0.02 in on a counterbore drafted 5 degrees (no
radius fits there): the refusal's sizes in inches. Esc.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plastic_steps as ps

s = {}


def setup():
    from fission180 import design_units

    doc, bottom, lid, sk = ps.enclosure("PlasticInch")
    design_units.set_units(doc, 3)  # Imperial decimal (in)
    s["bottom"] = bottom.Name
    h.check("the design is in inches", design_units.length_unit(doc) == "in")
    ps.plastic_tab()


def start_boss():
    Gui.Selection.clearSelection()
    h.ribbon("Boss")


def click_sketch_row():
    h.check("clicked the sketch's row", ps.click_row("Boss Points"))


def side1_tab():
    p = ps.boss_panel()
    if h.check("Boss open with its points", p is not None and p.refs):
        ps.tab_of(p, "Side 1")


def huge_hole():
    p = ps.boss_panel()
    ps.type_into(p.side_widgets[1]["hole_diameter"].widget, "1")


def refused_in_inches():
    p = ps.boss_panel()
    ps.settle(p)
    note = p.limit_note.text() if p else ""
    h.check("too wide a hole: held, said in inches", "1 in does not fit: limited to" in note and " mm" not in note, note)
    ps.type_into(p.side_widgets[1]["hole_diameter"].widget, "0.134")
    ps.settle(p)
    ps.type_into(p.side_widgets[1]["major_draft"].widget, "5")
    ps.settle(p)
    ps.type_into(p.side_widgets[1]["major_tip_radius"].widget, "0.02")


def mouth_refused_in_inches():
    p = ps.boss_panel()
    ps.settle(p)
    text = p.message.text() if p else ""
    h.check("a rounded drafted mouth refused, said why", "Major Draft" in text, text)
    h.check("no millimetres in the dialog's words", " mm" not in text + p.limit_note.text(), text)


def esc():
    ps.esc()


def closed():
    h.check("Esc closed the Boss", ps.boss_panel() is None)


h.run(
    "plastic_hunt_inch",
    [
        setup,
        start_boss,
        click_sketch_row,
        side1_tab,
        huge_hole,
        refused_in_inches,
        mouth_refused_in_inches,
        esc,
        closed,
    ],
    paced_by="state",
)
