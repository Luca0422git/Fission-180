# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extrude: a second value typed right after a first one that does not fit (the race the Fillet /
Chamfer dialog had, fixed in 0.1.0-beta.4.4.2; value_limits.LimitedValues is shared by Extrude,
Shell, Draft, Primitives, Pipe, Thicken and Press Pull). Only real input.

A 40 x 30 rectangle on XY. Extrude holds its tapers and wall thicknesses at the steepest (or
thickest) value that fits; a distance is never held (Fusion takes any distance; a distance that
stops fitting with a taper says the taper's limit instead, limits_extrude_other). Extrude looks
for the limit at once, inside its preview (its trials build in the document): so the gaps of
limit_race_steps are 0 (the second value typed before the first preview ran) and 3 (that
preview ran). Each round: E on the rectangle, the setup, the race, the checks, OK, Ctrl+Z.

  * Two Sides, 10 mm each: Taper Angle -60, Tab, side two's Taper Angle 5. The sides would meet
    at 10 tan 56.31 = 15 mm, half of 30: side one held at -56.3 deg, side two 5 as typed;
  * Two Sides: Taper Angle -60, then side two's -70: both held at -56.3, one after the other;
  * One Side: Taper Angle -60, then -70 in the same box: held at -56.3;
  * One Side, 10 mm: Distance 100, then Taper Angle -30: the distance is kept (never held), the
    taper held at the steepest that fits 100 mm (atan(15 / 100) = 8.53 deg: -8.5);

every time: no red text, the note says what was held (naming each value held that is not the
one typed last), OK is not greyed and makes the values the dialog shows (the volume of each
side worked out from its taper)."""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import limit_race_steps as r
from Fission180Tests.gui import plane_input as pl

s = {}
W, D = 40.0, 30.0  # the rectangle


def panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


def near(x, y, tol=1e-6):
    return abs(x - y) <= tol * max(1.0, abs(y))


def side_volume(distance, taper):
    """One side of the extrude: the rectangle grown (+) or shrunk (-) by distance tan(taper)
    a side over `distance` (a prismatoid: Simpson's rule is exact)."""
    k = math.tan(math.radians(taper))

    def area(z):
        return (W + 2.0 * z * k) * (D + 2.0 * z * k)

    d = abs(distance)
    return d / 6.0 * (area(0.0) + 4.0 * area(d / 2.0) + area(d))


def steepest(distance):
    """The steepest inward taper (at 0.1 deg) whose sides do not meet within `distance`: they
    meet when distance tan(t) reaches half of 30."""
    exact = math.degrees(math.atan(D / 2.0 / abs(distance)))
    return -math.floor(exact * 10.0 + 1e-9) / 10.0


def limit(name, values):
    if name in ("taper", "taper2"):
        distance = values.get("distance" if name == "taper" else "distance2", s["distance"])
        return steepest(distance if distance else s["distance"])
    return None  # a distance is never held


# -- the design -----------------------------------------------------------------------------
def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ExtrudeTypingRace")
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


def opening(two):
    def press_e(tag):
        def open_it():
            Gui.Selection.clearSelection()
            h.fit()
            h.press("e")

        open_it.done = lambda: panel() is not None
        open_it.done_what = "the Extrude dialog is open"
        return open_it

    def steps(tag):
        def distance():
            p = panel()
            h.check("%s: the rectangle is the profile" % tag, p is not None and p.profiles)
            if p is not None:
                ui.type_into(p.distance.widget, "10")

        def sides():
            p = panel()
            h.check(
                "%s: one side, 10 mm" % tag, near(h.solid_volume(), W * D * 10.0), h.solid_volume()
            )
            if p is not None and two:
                ui.choose(p.direction, "Two Sides")

        def distance2():
            p = panel()
            if p is not None and two:
                ui.type_into(p.distance2.widget, "10")

        def ready():
            p = panel()
            want = W * D * (20.0 if two else 10.0)
            h.check(
                "%s: the part before the race" % tag,
                near(h.solid_volume(), want),
                (h.solid_volume(), want),
            )
            s["distance"] = 10.0
            h.check(
                "%s: no note, no red" % tag,
                p is not None and r.note(p) == "" and r.red(p) == "",
                p and (r.note(p), r.red(p)),
            )

        return [press_e(tag), distance, sides, distance2, ready]

    return steps


def made(two):
    def check(tag, shown):
        from fission180 import extrude

        body = h.body()
        tip = body.Tip if body is not None else None
        try:
            options = extrude.read(tip)[1]
        except Exception as exc:
            h.check("%s: the extrude made" % tag, False, exc)
            return
        for name, value in shown.items():
            h.check(
                "%s: %s made as the dialog showed it" % (tag, name),
                abs(float(options[name]) - value) < 1e-9,
                (options[name], value),
            )
        taper = shown.get("taper", options["taper"])
        distance = shown.get("distance", options["distance"])
        want = side_volume(distance, taper)
        if two:
            want += side_volume(options["distance2"], shown.get("taper2", options["taper2"]))
        v = h.solid_volume()
        h.check("%s: the volume of what was made" % tag, near(v, want, 1e-5), (v, want))
        h.check("%s: valid solid" % tag, body.Shape.isValid())

    return check


def undone(tag):
    h.check(
        "%s: Ctrl+Z: the rectangle alone again" % tag, h.solid_volume() == 0.0, h.solid_volume()
    )


def taper(p):
    return p.taper


def taper2(p):
    return p.taper2


def distance(p):
    return p.distance


CASES = [
    r.Case(
        "taper then side two",
        ("taper", "Taper Angle", taper, "-60", "deg"),
        ("taper2", "Taper Angle (side two)", taper2, "5", "deg"),
        panel,
        limit,
        opening(True),
        made(True),
        undone,
        background=False,
    ),
    r.Case(
        "both tapers",
        ("taper", "Taper Angle", taper, "-60", "deg"),
        ("taper2", "Taper Angle (side two)", taper2, "-70", "deg"),
        panel,
        limit,
        opening(True),
        made(True),
        undone,
        background=False,
    ),
    r.Case(
        "taper twice",
        ("taper", "Taper Angle", taper, "-60", "deg"),
        ("taper", "Taper Angle", taper, "-70", "deg"),
        panel,
        limit,
        opening(False),
        made(False),
        undone,
        background=False,
    ),
    r.Case(
        "distance then taper",
        ("distance", "Distance", distance, "100", "mm"),
        ("taper", "Taper Angle", taper, "-30", "deg"),
        panel,
        limit,
        opening(False),
        made(False),
        undone,
        background=False,
    ),
]

steps = [new_design, pick_xy, draw, finish_sketch]
for _case in CASES:
    for _gap in _case.gaps:
        steps += r.case_round(_case, _gap)

h.run("extrude_typing_race", steps, paced_by="state")
