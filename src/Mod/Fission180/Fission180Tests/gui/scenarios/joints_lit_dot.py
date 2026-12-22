# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dot that is lit is the one a click takes, with the edge or face it belongs to.

In a drilled hole seen at a slant the hover lights a dot of what is under the pointer (the
cone of the drill's tip), while the same click can select the small edge a few pixels further
on (always where the pointer is on the cone's invisible seam line). A joint dialog took the lit
dot and remembered it on that edge ("the centre of Edge18"): the joint's zero then stood at
another height, and the first limit or Flip moved the part there (the Tesla Turbine's side
wall, 3.8 mm off after OK, when the pointer rested where it clicked). Here the pointer comes
straight to spots all over the cone and clicks, without moving again:

  A  As-built Joint, Slider: at every spot the lit dot is taken with its own element and the
     joint reads 0 where the parts stand.
  B  Joint Origin: it stands on the lit dot.
  C  Align: From takes the lit dot.
  A  again at the worst spot: Minimum, Rest and Flip move nothing, and after OK the part
     stands where it was made.
  D  Minimum ticked while Preview Motion plays starts where the part stands, not where the
     swing has it.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import book_joints_steps as bj
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import replay_e_steps as r

V = App.Vector
S = {}
WIDE, TIP, STEP, TOP = 8.0, 1.7, 15.0, 22.0  # the drill's radius, the opening at its tip


def design():
    from fission180 import components

    bj.new_design("JointsLitDot")
    bj.box("Base", (60, 60, 10), at=V(-30, -30, 0))
    d = bj.doc()
    body = d.addObject("PartDesign::Body", "WallBody")
    block = d.addObject("PartDesign::AdditiveBox", "WallBox")
    body.addObject(block)
    block.Length, block.Width, block.Height = 60, 60, 12
    block.Placement.Base = V(-30, -30, 10)
    drill = d.addObject("PartDesign::SubtractiveCylinder", "Drill")
    body.addObject(drill)
    drill.Radius, drill.Height = WIDE, TOP - STEP
    drill.Placement.Base = V(0, 0, STEP)
    tip = d.addObject("PartDesign::SubtractiveCone", "Tip")
    body.addObject(tip)
    tip.Radius1, tip.Radius2, tip.Height = TIP, WIDE, STEP - 10
    tip.Placement.Base = V(0, 0, 10)
    d.recompute()
    components.from_bodies(d, [body], label="Wall")
    d.recompute()
    Gui.updateGui()


def spots():
    """Pixels of the 3D view on the cone: along its seam near the small edge at its tip (the
    seam is at 0 degrees, on the far side here), and all round it."""
    out = []
    places = [(0, 0.05 * k) for k in range(1, 13)]
    places += [(d, up) for up in (0.3, 0.6, 1.0, 2.0, 3.0) for d in (0, 180, 90, 270)]
    for degrees, up in places:
        radius = TIP + (WIDE - TIP) * up / (STEP - 10)
        p = h.screen_point(bj.rim((0, 0), radius, 10 + up, degrees))
        if p not in out:
            out.append(p)
    return out


def aim(pixel, hover_of):
    """Bring the pointer to `pixel`: {the lit dot, the element it is on}, None when none is."""
    h.move(pixel)
    h.settle("the hover to look under the pointer")
    hov = hover_of()
    S["last"] = hov and (hov.pick, hov.hot and hov.hot["kind"], hov.held() is not None, pixel)
    if hov is None or hov.pick is None or hov.hot is None or hov.held() is not None:
        return None
    if hov.pick.obj.Name not in ("WallBody", "Tip"):
        return None  # (the Base's top, seen through the hole)
    return {
        "pixel": pixel,
        "point": App.Vector(hov.hot["point"]),
        "kind": hov.hot["kind"],
        "lit": hov.pick.element,
    }


def click_still(spot):
    """Press and release where the pointer rests; the dialog has taken the pick after it."""
    QtTest.QTest.mouseClick(
        h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot["pixel"]
    )
    h.settle("the dialog to take the click")


def noted(panel, name):
    """The elements the clicks from now on give the dialog, as they come in."""
    seen, real = [], getattr(panel, name)

    def spy(*args):
        seen.append(str(args[1] or "").rsplit(".", 1)[-1])
        return real(*args)

    setattr(panel, name, spy)
    return seen


# -- A ------------------------------------------------------------------------------------------
def a_open():
    h.click_empty()
    S.setdefault("spots", spots())
    S["home"] = bj.place(bj.part("Wall"))
    j.menu("As-built Joint")


a_open.done = lambda: j.panel() is not None
a_open.done_what = "the As-built Joint dialog is open"


def a_parts():
    h.click(V(22, -22, TOP))
    h.settle()
    h.click(V(-30, 22, 5))


def a_type():
    p = j.panel()
    h.check("both parts are in", [x.Label for x in p.parts] == ["Wall", "Base"], p.parts)
    j.choose_type(p, "Slider")


def a_click(spot):
    """One spot: {the lit dot..., the element the click gave}; checks what was taken."""
    p = j.panel()
    lit = aim(spot, lambda: bj.hover_of(p))
    if lit is None:
        return
    del S["seen"][:]
    click_still(lit)
    h.caught_up(p)
    lit["clicked"] = S["seen"][-1] if S["seen"] else ""
    snap, pick = p.position_snap, p.position_pick
    good = (
        snap is not None
        and (snap["point"] - lit["point"]).Length < 1e-6
        and pick.element == lit["lit"]
        and abs(bj.jm().value(p.joint)[1]) < 1e-9
    )
    S["tried"].append(lit)
    if not good:
        now = bj.jm().value(p.joint) if p.joint is not None else None
        S["wrong"].append((lit, pick and pick.element, now))


def worst(lit):
    """The click itself was on another edge than the dot's: the joint's zero went there."""
    if lit["clicked"] == lit["lit"] or not lit["clicked"].startswith("Edge"):
        return False
    curve = bj.doc().getObject("WallBody").Shape.getElement(lit["clicked"]).Curve
    return (V(curve.Center) - lit["point"]).Length > 0.5


def a_spots():
    p = j.panel()
    S.update(seen=noted(p, "picked_raw"), tried=[], wrong=[])
    for spot in S["spots"]:
        a_click(spot)
    h.check("spots with a lit dot", len(S["tried"]) >= 6, len(S["tried"]))
    h.check("at every spot the lit dot was taken, on its own element", not S["wrong"], S["wrong"])
    bad = [x for x in S["tried"] if worst(x)]
    h.check(
        "at some the click itself was on the edge further on",
        bool(bad),
        [(x["kind"], x["lit"], x["clicked"], round(x["point"].z, 3)) for x in S["tried"]],
    )
    S["worst"] = bad[0]["pixel"] if bad else S["spots"][0]
    j.cancel()  # (a joint's symbol would stand in front of the hole)


a_spots.timeout_s = 240


def a_worst():
    S.update(seen=noted(j.panel(), "picked_raw"), wrong=[])
    a_click(S["worst"])
    h.check("the worst spot again", not S["wrong"], S["wrong"])


def a_limits():
    p = j.panel()
    rows = p.slide_limits.rows
    s.toggle(rows["min"][0])
    s.toggle(rows["rest"][0])
    h.caught_up(p)
    h.check("Minimum starts at 0", abs(rows["min"][1].value()) < 1e-9, rows["min"][1].value())
    at_home("with Minimum and Rest")


def at_home(when):
    now = bj.place(bj.part("Wall"))
    h.check("the Wall stands where it was made, %s" % when, not bj.moved(now, S["home"]), now)


def a_flip():
    from Fission180Tests.gui import widget_input as w

    p = j.panel()
    w.click(p.slide_limits.flip)
    h.caught_up(p)
    at_home("after Flip")
    j.ok()


def a_made():
    j.no_dialog("OK")
    made = bj.jm().joints(bj.doc())
    h.check("one joint", len(made) == 1, made)
    at_home("after OK")
    bj.doc().recompute()
    at_home("after a recompute")
    h.check("the joint reads 0", bool(made) and abs(bj.jm().value(made[0])[1]) < 1e-9)


# -- B ------------------------------------------------------------------------------------------
def b_open():
    h.click_empty()
    j.menu("Joint Origin")


b_open.done = lambda: j.panel() is not None
b_open.done_what = "the Joint Origin dialog is open"


def b_spot():
    p = j.panel()
    lit = aim(S["worst"], lambda: bj.hover_of(p))
    if not h.check("a lit dot", lit is not None, S["last"]):
        return
    click_still(lit)
    h.caught_up(p)
    if not h.check("the Joint Origin is there", p.origin is not None, p.message.text()):
        return
    at = p.origin.getGlobalPlacement().Base
    h.check("it stands on the lit dot", (at - lit["point"]).Length < 1e-6, (at, lit))
    j.cancel()


# -- C ------------------------------------------------------------------------------------------
def c_open():
    j.no_dialog("Joint Origin Cancel")
    h.click_empty()
    s.menu("MODIFY", "Align")


c_open.done = lambda: j.panel() is not None
c_open.done_what = "the Align dialog is open"


def c_spots():
    p = j.panel()
    seen = noted(p, "picked")
    tried, wrong = [], []
    for spot in S["spots"]:
        lit = aim(spot, lambda: getattr(p, "snaps", None))
        if lit is None:
            continue
        p.activate("from")
        del seen[:]
        click_still(lit)
        h.caught_up(p)
        frame = p.options.get("from_frame")
        lit["clicked"] = seen[-1] if seen else ""
        tried.append((lit["kind"], lit["lit"], lit["clicked"]))
        if frame is None or (V(*frame["point"]) - lit["point"]).Length > 1e-6:
            wrong.append((lit, frame and frame["point"]))
    h.check("Align: spots with a lit dot", bool(tried), tried)
    h.check("Align: at every spot From is the lit dot", not wrong, (wrong, tried))
    S["align"] = tried
    print("[Fission 180] joints_lit_dot: Align's spots %s" % (tried,), flush=True)
    j.cancel()


c_spots.timeout_s = 240


def c_done():
    j.no_dialog("Align Cancel")
    at_home("after Align's Cancel")


# -- D ------------------------------------------------------------------------------------------
def d_open():
    from Fission180Tests.gui import timeline_input as t

    t.row_menu("Slider 1", "Edit Joint Limits")


d_open.done = lambda: j.panel() is not None
d_open.done_what = "the Edit Joint Limits dialog is open"


def d_play():
    from Fission180Tests.gui import widget_input as w
    from Fission180Tests.gui.film import Film

    p = j.panel()
    rows = p.slide_limits.rows
    for key in ("min", "max", "rest"):
        if rows[key][0].isChecked():
            s.toggle(rows[key][0])
    h.caught_up(p)
    w.click(p.slide_limits.preview)
    if not h.check("Preview Motion plays", p.animator is not None and p.animator.running):
        return
    film = Film(0.25)  # a quarter of the cycle: as far out as it goes
    film.follow(p.animator)
    h.wait_for(film.over, "the preview to be at its far end")
    h.check(
        "in the middle of the swing", abs(bj.jm().value(p.joint)[1]) > 1.0, bj.jm().value(p.joint)
    )
    s.toggle(rows["min"][0])
    h.caught_up(p)
    h.check("Minimum starts at 0", abs(rows["min"][1].value()) < 1e-9, rows["min"][1].value())
    at_home("with Minimum ticked in the middle of the swing")
    j.ok()


def d_done():
    j.no_dialog("Edit Joint Limits OK")
    at_home("after OK")


opened = [a_open, a_parts, a_type]
steps = [design, r.view_from(-0.4, -0.02, 1, "slanted")] + opened + [a_spots, b_open, b_spot]
steps += [c_open, c_spots, c_done] + opened + [a_worst, a_limits, a_flip, a_made]
steps += [d_open, d_play, d_done]
h.run("joints_lit_dot", steps, paced_by="state")
