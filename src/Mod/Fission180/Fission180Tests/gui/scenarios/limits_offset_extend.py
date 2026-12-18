# SPDX-License-Identifier: LGPL-2.1-or-later
"""SURFACE > Offset and Extend: a distance past what the surface can take stops at the
furthest one that works (Luca, 2026-10-21: "add the functionality to any tool that can give
that sort of error"; Fusion refuses it). Only real input in the dialogs.

Until 0.1.0-beta.4.5.x the parity notes said "Not held yet: Offset, Extend", and a Sharp
Offset of a round face towards its centre past its radius came out inside out without a word
(OpenCASCADE called it valid: a wall of radius 10 offset 50 inward gave one of radius 40).

A round wall: a circle of radius 10 on XY, surface-extruded 10 up. Offset, click the wall:
50 one way fits (outward: radius 60), the other way it is held just under 10 mm and the note
says "50 mm does not fit: limited to ..."; OK: a wall of that radius (the area says so).
A half round wall (built): an arc of radius 10 from 0 to 180 degrees, extruded 10 up. Extend, click
its straight edge at x 10: 50 would carry it round onto itself: held just under a half turn
(10 pi = 31.42 mm) with the note; OK: the wall goes nearly all the way round.
Extrude an arc of radius 10 20 mm with a taper of 60 degrees each way: one way widens it,
the other would take it past its centre (it used to come out flipped, on the other side):
held just under 26.57 degrees with the note.
Ruled from a circle of radius 10, 50 each way: out of the circle it fits, into it the band
would run through the centre and fold over itself (it used to): held just under 10 mm.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import surface_steps as st

V = App.Vector
s = {}
R, H = 10.0, 10.0


def note(p):
    return p.limit_label.text() if p is not None and p.limit_label.isVisible() else ""


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("LimitsOffsetExtend")
    h.fit()
    h.ribbon("Create Sketch")


def pick_xy():
    st.open_sketch_clicked(V(12, -8, 0))


def draw():
    sk = h.in_sketch()
    h.check("sketch open on XY", sk is not None)
    if sk:
        st.add_circle(sk, 0, 0, R)


def finish():
    h.ribbon("Finish Sketch")


# -- the walls -----------------------------------------------------------------------------------
def extrude_round():
    h.fit()
    h.click_empty()
    st.tab("SURFACE")
    st.menu("CREATE", "Extrude")


def click_circle():
    h.check("clicked the circle", h.click_edge(V(0, -R, 0)))


def round_distance():
    st.type_field("distance", "%g" % H)


def round_ok():
    st.settle()
    body = st.step_body()
    h.check("a round wall", body is not None and st.near(st.area(body), 2 * math.pi * R * H),
            st.area(body))
    s["round"] = body
    st.ok()


# -- Offset --------------------------------------------------------------------------------------
def offset_menu():
    h.check("round wall made", st.panel() is None)
    h.fit()
    h.click_empty()
    st.menu("CREATE", "Offset")


def click_round_wall():
    h.click(V(0, -R, 5))


def offset_plus():
    st.settle()
    p = st.panel()
    h.check("Offset with the wall picked", p is not None and len(p.picks["faces"]) == 1,
            p and p.picks.get("faces"))
    st.type_field("distance", "50")


def offset_minus():
    st.settle()
    p = st.panel()
    s["plus"] = (p.options["distance"], note(p), st.area(st.step_body()), st.message())
    st.type_field("distance", "-50")


def offset_held():
    st.settle()
    p = st.panel()
    s["minus"] = (p.options["distance"], note(p), st.area(st.step_body()), st.message())
    plus, minus = s["plus"], s["minus"]
    limited = [x for x in (plus, minus) if abs(abs(x[0]) - 50.0) > 1e-9]
    full = [x for x in (plus, minus) if abs(abs(x[0]) - 50.0) <= 1e-9]
    h.check("Offset: one way is held at a limit, the other fits",
            len(limited) == 1 and len(full) == 1, s)
    if len(limited) != 1 or len(full) != 1:
        return
    d, text, area, message = limited[0]
    s["d"] = d
    h.check("Offset: held just under 10 mm (the radius)", 9.0 < abs(d) < 10.0, d)
    typed = "50" if d > 0 else "-50"
    h.check("Offset: and said", text == "%s mm does not fit: limited to %.2f mm" % (typed, d),
            text)
    want = 2 * math.pi * (R - abs(d)) * H
    h.check("Offset: the held wall is the round wall shrunk by it (not turned inside out)",
            st.near(area, want, 1e-4), (area, want))
    h.check("Offset: the other way 50 fits (radius 60)",
            st.near(full[0][2], 2 * math.pi * (R + 50.0) * H, 1e-5), full[0])
    h.check("Offset: no error", "⚠" not in message, message)
    st.type_field("distance", typed)  # (back to the one held, for OK)


def offset_ok():
    st.settle()
    p = st.panel()
    h.check("Offset: held again", p is not None and abs(p.options["distance"] - s["d"]) < 1e-9,
            p and p.options["distance"])
    h.shot("1-offset-held")
    st.ok()


def offset_made():
    h.check("Offset: OK worked at once", st.panel() is None and not Gui.Control.activeDialog())
    want = 2 * math.pi * (R - abs(s.get("d", 0))) * H
    areas = [st.area(b) for b in st.surface_bodies()]
    h.check("Offset: a surface of the held radius", any(st.near(a, want, 1e-4) for a in areas),
            (areas, want))


# -- Extend --------------------------------------------------------------------------------------
def half_wall():
    """The half round wall, built (an arc about (40, 0) from 0 to 180 degrees, extruded 10
    up): what is tested is Extend's dialog."""
    from fission180 import bodies, surface

    from Fission180Tests.gui import surface4_steps as s4

    sk = s4.arc_sketch(40.0, 0.0, R, 0.0, 180.0, plane="XY_Plane")
    step = surface.build("extrude", {"refs": s4.edges(sk)}, {"distance": H})
    App.ActiveDocument.recompute()
    bodies.set_shown(sk, False)
    s["half"] = bodies.body_of(step)
    h.check("a half round wall", st.near(st.area(s["half"]), math.pi * R * H), st.area(s["half"]))
    h.fit()


def extend_menu():
    h.click_empty()
    st.menu("MODIFY", "Extend")


def click_straight_edge():
    h.check("clicked the half wall's straight edge", h.click_edge(V(40 + R, 0, H / 2)))


def extend_type():
    st.settle()
    p = st.panel()
    h.check("Extend with the edge picked", p is not None and len(p.picks["edges"]) == 1,
            p and p.picks.get("edges"))
    st.type_field("distance", "50")


def extend_held():
    st.settle()
    p = st.panel()
    d = p.options["distance"] if p else 0
    half_turn = math.pi * R
    h.check("Extend: held just under a half turn (10 pi)", half_turn - 0.5 < d < half_turn, d)
    h.check("Extend: and said", note(p) == "50 mm does not fit: limited to %.2f mm" % d, note(p))
    h.check("Extend: no error", "⚠" not in st.message(), st.message())
    body = st.step_body()
    want = (math.pi * R + d) * H
    h.check("Extend: the wall carried on round by it", st.near(st.area(body), want, 1e-4),
            (st.area(body), want))
    s["e"] = d
    h.shot("2-extend-held")
    st.ok()


def extend_made():
    h.check("Extend: OK worked at once", st.panel() is None and not Gui.Control.activeDialog())
    want = (math.pi * R + s.get("e", 0)) * H
    h.check("Extend: the half wall nearly all the way round",
            st.near(st.area(s.get("half")), want, 1e-4), (st.area(s.get("half")), want))


# -- Extrude's taper -----------------------------------------------------------------------------
def taper_arc():
    """A fresh arc (radius 10, about (0, 40)) to extrude with a taper."""
    from Fission180Tests.gui import surface4_steps as s4

    s["arc"] = s4.arc_sketch(0.0, 40.0, R, 0.0, 180.0, plane="XY_Plane")
    h.fit()
    h.click_empty()
    st.menu("CREATE", "Extrude")


def taper_click():
    h.check("clicked the arc", h.click_edge(V(0, 40 + R, 0)))


def taper_distance():
    st.type_field("distance", "20")


def taper_plus():
    st.settle()
    st.type_field("taper", "60")


def taper_minus():
    st.settle()
    p = st.panel()
    s["t+"] = (p.options["taper"], note(p), st.message())
    st.type_field("taper", "-60")


def taper_held():
    st.settle()
    p = st.panel()
    s["t-"] = (p.options["taper"], note(p), st.message())
    pair = (s["t+"], s["t-"])
    limited = [x for x in pair if abs(abs(x[0]) - 60.0) > 1e-9]
    full = [x for x in pair if abs(abs(x[0]) - 60.0) <= 1e-9]
    h.check("Taper: one way is held, the other fits (it widens the arc)",
            len(limited) == 1 and len(full) == 1, pair)
    if len(limited) != 1 or len(full) != 1:
        return
    t, text, message = limited[0]
    reach = math.degrees(math.atan(R / 20.0))  # in by the radius over 20 mm: 26.57 deg
    h.check("Taper: held just under the angle that takes the arc to its centre",
            reach - 1.0 < abs(t) < reach, (t, reach))
    h.check("Taper: and said", "does not fit: limited to" in text, text)
    h.check("Taper: no error", "⚠" not in message, message)
    h.check("Taper: the other way fits", "⚠" not in full[0][2], full[0])
    h.shot("3-taper-held")
    st.cancel()


# -- Ruled ---------------------------------------------------------------------------------------
def ruled_circle():
    """A circle of radius 10 about (0, -40) in a sketch of its own (shown), for Ruled."""
    import Part

    from fission180 import commands, sketch_ui

    from Fission180Tests.gui import surface4_steps as s4

    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    sk.addGeometry(Part.Circle(V(0, -40, 0), V(0, 0, 1), R))
    s4._leave()
    App.ActiveDocument.recompute()
    h.fit()
    h.click_empty()
    st.menu("CREATE", "Ruled")


def ruled_click():
    # right on the circle's seam point (FreeCAD's circles have one at 0 degrees; Fusion's have
    # none): the click means the circle (it was refused: "Edges takes sketch curves")
    h.check("clicked the circle at its seam point", h.click_edge(V(R, -40, 0)))
    st.settle()
    p = st.panel()
    picks = p.picks.get("edges") if p is not None else None
    h.check("Ruled: the click on the seam point picks the circle",
            bool(picks) and picks[0][1].startswith("Edge"), picks)


def ruled_plus():
    st.settle()
    st.type_field("distance", "50")


def ruled_minus():
    st.settle()
    p = st.panel()
    s["r+"] = (p.options["distance"], note(p), st.message())
    st.type_field("distance", "-50")


def ruled_held():
    st.settle()
    p = st.panel()
    s["r-"] = (p.options["distance"], note(p), st.message())
    pair = (s["r+"], s["r-"])
    limited = [x for x in pair if abs(abs(x[0]) - 50.0) > 1e-9]
    full = [x for x in pair if abs(abs(x[0]) - 50.0) <= 1e-9]
    h.check("Ruled: one way is held, the other fits (out of the circle)",
            len(limited) == 1 and len(full) == 1, pair)
    if len(limited) != 1 or len(full) != 1:
        return
    d, text, message = limited[0]
    h.check("Ruled: held just under the radius (into the circle)", 9.0 < abs(d) < R, d)
    typed = "50" if d > 0 else "-50"
    h.check("Ruled: and said", text == "%s mm does not fit: limited to %.2f mm" % (typed, d), text)
    h.check("Ruled: no error", "⚠" not in message, message)
    h.shot("4-ruled-held")
    st.cancel()


h.run(
    "limits_offset_extend",
    [
        new_design,
        pick_xy,
        draw,
        finish,
        extrude_round,
        click_circle,
        round_distance,
        round_ok,
        offset_menu,
        click_round_wall,
        offset_plus,
        offset_minus,
        offset_held,
        offset_ok,
        offset_made,
        half_wall,
        extend_menu,
        click_straight_edge,
        extend_type,
        extend_held,
        extend_made,
        taper_arc,
        taper_click,
        taper_distance,
        taper_plus,
        taper_minus,
        taper_held,
        ruled_circle,
        ruled_click,
        ruled_plus,
        ruled_minus,
        ruled_held,
    ],
    paced_by="state",
)
