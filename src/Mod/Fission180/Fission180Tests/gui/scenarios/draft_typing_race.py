# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft: a second angle typed right after a first one that does not fit (the race the Fillet /
Chamfer dialog had, fixed in 0.1.0-beta.4.4.2; Draft shares value_limits.LimitedValues with
Extrude, Shell, Primitives, Pipe, Thicken and Press Pull, with its own preview and its own end
of the search: draft_ui._limit_refuse / _limit_searched). Only real input.

A 40 x 30 box from z -5 to 5 (a symmetric extrude of 5 mm a side). Draft, Fixed Plane XY, the
front face (y = 0), Two Side: the face is split at the plane; above it the face turns by Angle,
below it by Angle 2, each about the plane, leaning into the part. A side's edge moves back by
5 tan(angle): it reaches the back face (30 mm) at atan(6) = 80.54 deg, so the steepest angle
that fits is 80.5 on each side, whatever the other side's angle. Draft looks for it in the
background, so a race is raced at each gap of limit_race_steps (before the first preview, the
search started, two builds in, the search ended). Each round: Draft, the plane, the face, Two
Side, the race, the checks, OK, Ctrl+Z.

  * Angle 85, Tab, Angle 2 5: Angle held at 80.5, Angle 2 5 as typed;
  * Angle 85, then Angle 2 85: both held at 80.5, one after the other;

every time: no red text, the note says what was held (naming each angle held that is not the
one typed last), OK is not greyed and makes the angles the dialog shows (the box less a wedge
of 40 x 5 x 5 tan(angle) / 2 a side)."""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import limit_race_steps as r
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
W, D, HALF = 40.0, 30.0, 5.0
BOX = W * D * 2.0 * HALF
FRONT = V(20, 0, 2.5)  # on the front face, above the plane
s = {}


def panel():
    return sd.draft_panel()


def extrude_panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


def drafted(angle, angle2):
    """The box with the front face's halves turned in by `angle` (above) and `angle2` (below):
    a wedge of W x HALF x HALF tan(a) / 2 each."""
    wedge = 0.5 * W * HALF * HALF
    return BOX - wedge * (math.tan(math.radians(angle)) + math.tan(math.radians(angle2)))


def steepest():
    """The steepest angle (at 0.1 deg) whose edge stays short of the back face."""
    return math.floor(math.degrees(math.atan(D / HALF)) * 10.0 + 1e-9) / 10.0


def limit(name, values):
    return steepest()  # (each side's own: the other side's angle does not change it)


# -- the box --------------------------------------------------------------------------------
def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("DraftTypingRace")
    h.fit()
    h.ribbon("Create Sketch")


def pick_xy():
    pl.click_square("XY_Plane")


def draw():
    sk = h.in_sketch()
    h.check("sketch open on XY", sk is not None)
    if sk:
        h.draw_rectangle(sk, 0, 0, W, D)


def finish_sketch():
    h.ribbon("Finish Sketch")


def extrude():
    h.fit()
    h.press("e")


extrude.done = lambda: extrude_panel() is not None
extrude.done_what = "the Extrude dialog is open"


def symmetric():
    p = extrude_panel()
    if p is not None:
        ui.choose(p.direction, "Symmetric")


def half():
    p = extrude_panel()
    if p is not None:
        ui.type_into(p.distance.widget, "%g" % HALF)


def extrude_ok():
    h.task_button("OK")


def box_made():
    h.check("the 40 x 30 box from z -5 to 5", sd.close(h.solid_volume(), BOX), h.solid_volume())
    bb = h.body().Shape.BoundBox if h.body() is not None else None
    h.check(
        "from z -5 to 5",
        bb is not None and sd.close(bb.ZMin, -HALF) and sd.close(bb.ZMax, HALF),
        bb and (bb.ZMin, bb.ZMax),
    )


# -- a round ------------------------------------------------------------------------------------
def opening(tag):
    def start():
        Gui.Selection.clearSelection()
        h.fit()
        sd.modify_menu("Draft")

    start.done = lambda: panel() is not None
    start.done_what = "the Draft dialog is open"

    def plane():
        h.fit()
        pl.click_square("XY_Plane")

    def front():
        h.fit()
        h.click(FRONT)

    def two_side():
        p = panel()
        h.check(
            "%s: the front face picked" % tag,
            p is not None and len(p.names()) == 1,
            p and p.names(),
        )
        if p is not None:
            sd.choose(p.sides, "Two Side")

    def ready():
        p = panel()
        if p is None:
            h.check("%s: the dialog" % tag, False)
            return
        a, a2 = p.options["angle"], p.options["angle2"]
        want = drafted(a, a2)
        h.check(
            "%s: Two Side, %g and %g before the race" % (tag, a, a2),
            p.options["sides"] == "two" and sd.close(h.solid_volume(), want),
            (p.options["sides"], h.solid_volume(), want),
        )
        h.check(
            "%s: no note, no red" % tag, r.note(p) == "" and r.red(p) == "", (r.note(p), r.red(p))
        )

    return [start, plane, front, two_side, ready]


def made(tag, shown):
    from fission180 import drafting

    body = h.body()
    tip = body.Tip if body is not None else None
    try:
        options = drafting.read(tip)[3]
    except Exception as exc:
        h.check("%s: the draft made" % tag, False, exc)
        return
    for name, value in shown.items():
        h.check(
            "%s: %s made as the dialog showed it" % (tag, name),
            abs(float(options[name]) - value) < 1e-9,
            (options[name], value),
        )
    want = drafted(shown.get("angle", options["angle"]), shown.get("angle2", options["angle2"]))
    v = h.solid_volume()
    h.check("%s: the volume of what was made" % tag, sd.close(v, want, 1e-5), (v, want))
    h.check("%s: valid solid" % tag, body.Shape.isValid())


def undone(tag):
    h.check("%s: Ctrl+Z: the box again" % tag, sd.close(h.solid_volume(), BOX), h.solid_volume())


def angle(p):
    return p.angle


def angle2(p):
    return p.angle2


CASES = [
    r.Case(
        "angle then angle 2",
        ("angle", "Angle", angle, "85", "deg"),
        ("angle2", "Angle 2", angle2, "5", "deg"),
        panel,
        limit,
        opening,
        made,
        undone,
    ),
    r.Case(
        "both angles",
        ("angle", "Angle", angle, "85", "deg"),
        ("angle2", "Angle 2", angle2, "85", "deg"),
        panel,
        limit,
        opening,
        made,
        undone,
    ),
]

steps = [new_design, pick_xy, draw, finish_sketch, extrude, symmetric, half, extrude_ok, box_made]
for _case in CASES:
    for _gap in _case.gaps:
        steps += r.case_round(_case, _gap)

h.run("draft_typing_race", steps, paced_by="state")
