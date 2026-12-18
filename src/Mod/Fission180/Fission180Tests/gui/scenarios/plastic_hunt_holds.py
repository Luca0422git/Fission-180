# SPDX-License-Identifier: LGPL-2.1-or-later
"""Boss and Snap Fit values past what fits stop at the largest (smallest) that fits, with the
usual note (Luca's rule, value_limits; bug hunt round 2, 2026-12-18: they were refused),
real input only.

Boss on the enclosure of plastic_boss (its points' row clicked):
  B1 Side 1 Hole Diameter 20 (wider than the counterbore and the boss): held at the largest
     that fits (no refusal, the note says "20 mm does not fit: limited to ..."), the boss
     built; that value fits and 0.01 more does not.
  B2 Side 2 Root Radius 30 (wider than the wall it stands on): held the same way.
  B3 the blue Offset Position arrow dragged far up, out of the lid: it stops at the largest
     offset that fits ("Largest that fits here"), no refusal. Esc.
Snap Fit on the enclosure of plastic2_snap (its points' row clicked):
  S1 Beam Length 1 (shorter than the catch): held at the smallest that fits.
  S2 Catch Length 0.1 (shorter than its lead-in ramp): held at the smallest that fits.
  S3 the Beam Length arrow dragged back to nearly nothing: it stops there too. OK: built.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plastic2_steps as p2
from Fission180Tests.gui import plastic_steps as ps

V = App.Vector
s = {}
STEP = 0.01


# -- the Boss -----------------------------------------------------------------------------------
def boss_setup():
    doc, bottom, lid, sk = ps.enclosure("HoldBoss")
    s["bottom"], s["lid"] = bottom.Name, lid.Name
    ps.plastic_tab()


def boss_start():
    Gui.Selection.clearSelection()
    h.ribbon("Boss")


def boss_points():
    h.check("clicked the points' row", ps.click_row("Boss Points"))


def boss_side1():
    p = ps.boss_panel()
    ps.settle(p)
    if h.check("B: the boss previewed", p is not None and p.steps and not p.error, p and p.error):
        ps.tab_of(p, "Side 1")


def b1_type():
    p = ps.boss_panel()
    ps.type_into(p.side_widgets[1]["hole_diameter"].widget, "20")


def _held_check(p, path, typed, what):
    value = p._value_at(path)
    h.check("%s: no refusal" % what, "⚠" not in p.message.text(), p.message.text())
    h.check("%s: held below %g" % (what, typed), value < typed - 1e-9, value)
    h.check("%s: the held value fits" % what, p._fits(p._with(path, value)), value)
    h.check(
        "%s: and 0.01 more does not (the largest)" % what,
        not p._fits(p._with(path, round(value + STEP, 6))),
        value,
    )
    note = p.limit_note.text()
    h.check(
        "%s: the note says so" % what,
        "%g mm does not fit: limited to" % typed in note and p.limit_note.isVisible(),
        note,
    )
    h.check(
        "%s: the box shows the held value" % what,
        abs(p.side_widgets[int(path[0][-1])][path[1]].value() - value) < 1e-9
        if len(path) == 2 and path[1] in p.side_widgets[int(path[0][-1])]
        else True,
    )


def b1_held():
    p = ps.boss_panel()
    ps.settle(p)
    _held_check(p, ("side1", "hole_diameter"), 20, "B1 Hole Diameter")
    h.check("B1: the boss is built", p.steps and not any(_failed(st) for st in p.steps))
    ps.tab_of(p, "Side 2")


def _failed(step):
    from fission180 import preview

    return bool(preview.failure(step))


def b2_type():
    p = ps.boss_panel()
    ps.type_into(p.side_widgets[2]["root_radius"].widget, "30")


def b2_held():
    p = ps.boss_panel()
    ps.settle(p)
    value = p._value_at(("side2", "root_radius"))
    h.check("B2: no refusal", "⚠" not in p.message.text(), p.message.text())
    h.check("B2: Root Radius held below 30", value < 30 - 1e-9, value)
    h.check("B2: the held value fits", p._fits(p._with(("side2", "root_radius"), value)), value)
    note = p.limit_note.text()
    h.check("B2: the note says so", "30 mm does not fit: limited to" in note, note)


def b3_drag():
    p = ps.boss_panel()
    if not h.check("B3: the Offset Position arrow", p is not None and p.arrow is not None):
        return
    holder = type("Holder", (), {"arrows": {"offset": p.arrow}})()
    p2.drag_arrow(holder, "offset", 60.0)


def b3_held():
    p = ps.boss_panel()
    ps.settle(p)
    value = p.options["offset"]
    h.check("B3: no refusal", "⚠" not in p.message.text(), p.message.text())
    h.check("B3: the offset stopped below 60", value < 60 - 1e-9, value)
    h.check("B3: the held offset fits", p._fits(p._with(("offset",), value)), value)
    note = p.limit_note.text()
    h.check("B3: Largest that fits here", "Largest that fits here" in note, note)


def boss_esc():
    ps.esc()


def boss_closed():
    h.check("Esc closed the Boss", ps.boss_panel() is None)
    App.closeDocument(App.ActiveDocument.Name)


# -- the Snap Fit -------------------------------------------------------------------------------
def snap_setup():
    base, lid = p2.enclosure("HoldSnap", lid="plate")
    p2.points_sketch(base, [(58, 20)])
    h.fit()
    p2.plastic_tab()


def snap_open():
    Gui.Selection.clearSelection()
    h.ribbon("Snap Fit")


def snap_points():
    p2.click_row("SnapPoints")


def s1_type():
    p = p2.snap_panel()
    p2.settle(p2.snap_panel)
    if h.check("S: the snap fit previewed", p is not None and p.target is not None and not p.error, p and p.error):
        p2.type_field(p, "length", "1")


def _snap_fits(p, key, value):
    from fission180 import plastic_snap_core as core

    return not core.validate(dict(p.options, **{key: value}))


def _snap_held(key, typed, what):
    p = p2.snap_panel()
    p2.settle(p2.snap_panel)
    value = p.options[key]
    h.check("%s: no refusal" % what, "⚠" not in p.message.text(), p.message.text())
    h.check("%s: held above %g" % (what, typed), value > typed + 1e-9, value)
    h.check("%s: the held value fits" % what, _snap_fits(p, key, value), value)
    h.check(
        "%s: and 0.01 less does not (the smallest)" % what,
        not _snap_fits(p, key, round(value - STEP, 6)),
        value,
    )
    note = p.limit_note.text()
    h.check("%s: the note says so" % what, "%g mm does not fit: limited to" % typed in note, note)
    return p


def s1_held():
    _snap_held("length", 1, "S1 Beam Length")
    p2.type_field(p2.snap_panel(), "length", "12")


def s2_type():
    p2.settle(p2.snap_panel)
    p2.type_field(p2.snap_panel(), "catch_length", "0.1")


def s2_held():
    _snap_held("catch_length", 0.1, "S2 Catch Length")


def s3_drag():
    p = p2.snap_panel()
    p2.drag_arrow(p, "length", 0.5)


def s3_held():
    p = p2.snap_panel()
    p2.settle(p2.snap_panel)
    value = p.options["length"]
    h.check("S3: no refusal", "⚠" not in p.message.text(), p.message.text())
    h.check("S3: the held length fits", _snap_fits(p, "length", value), value)
    h.check("S3: and 0.01 less does not", not _snap_fits(p, "length", round(value - STEP, 6)), value)
    note = p.limit_note.text()
    h.check("S3: Smallest that fits here", "Smallest that fits here" in note, note)


def snap_ok():
    p2.ok()


def snap_done():
    h.check("OK: the Snap Fit made", p2.snap_panel() is None and len(p2.snap_steps()) == 1, p2.snap_steps())


h.run(
    "plastic_hunt_holds",
    [
        boss_setup,
        boss_start,
        boss_points,
        boss_side1,
        b1_type,
        b1_held,
        b2_type,
        b2_held,
        b3_drag,
        b3_held,
        boss_esc,
        boss_closed,
        snap_setup,
        snap_open,
        snap_points,
        s1_type,
        s1_held,
        s2_type,
        s2_held,
        s3_drag,
        s3_held,
        snap_ok,
        snap_done,
    ],
    paced_by="state",
)
