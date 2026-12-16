# SPDX-License-Identifier: LGPL-2.1-or-later
"""Torus: a second size typed right after a first one that does not fit (the race the Fillet /
Chamfer dialog had, fixed in 0.1.0-beta.4.4.2; the Primitives share value_limits.LimitedValues
with Extrude, Shell, Draft, Pipe, Thicken and Press Pull). Only real input.

A torus on XY, centre on the origin, a point at (20, 0): Inner Diameter 40, On Center. Its two
sizes hang together: the ring closes up in the middle once the Torus Diameter reaches the Inner
Diameter, so the largest Torus Diameter that fits is the Inner Diameter less 0.01 mm. The
limit is looked for in the background, so a race is raced at each gap of limit_race_steps
(before the first preview, the search started, two builds in, the search ended). Each round:
Torus, the plane, the centre, the circle, the race, the checks, OK, Ctrl+Z.

  * Torus Diameter 50, Tab, Inner Diameter 45: the Torus Diameter held at 44.99 (the largest
    that fits the Inner Diameter as it is now); typed after the first one was held (39.99,
    with 40), it stays there: it fits 45 too;
  * Torus Diameter 50, then 60 in the same box: held at 39.99;

every time: no red text, the note says what was held (naming it when it is not the size typed
last), OK is not greyed and makes the torus the dialog shows (2 pi^2 R r^2).

And a Gear (XY, centre on the origin: a spur gear of 24 teeth, module 2): Hole Diameter 60,
Tab, Number of Teeth 30. A whole number of teeth is never held at a limit; the hole may reach
the root circle less a module, 2 (teeth - 2.5) - 2 = 2 (teeth - 3.5): 41 mm with 24 teeth, 53
with 30. The hole is held at 53 (the teeth as they are now); typed after it was held (41, with
24 teeth), it stays at 41 (it fits 30 teeth too). OK makes that gear (its face's area, 10 mm
thick)."""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import limit_race_steps as r
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import primitive_input as pi

V = App.Vector
s = {}


def panel():
    p = pi.panel("TorusPanel")
    return p if p is not None and not getattr(p, "_closed", False) else None


def torus(inner, tube):
    """On Center: the ring's radius is half the Inner Diameter."""
    return 2.0 * math.pi**2 * (inner / 2.0) * (tube / 2.0) ** 2


def limit(name, values):
    if name == "torus_diameter":
        return round(values.get("inner_diameter", 40.0) - 0.01, 2)
    return None  # (a larger Inner Diameter always fits)


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("PrimitivesTypingRace")
    h.fit()


def opening(tag):
    def start():
        Gui.Selection.clearSelection()
        h.fit()
        pi.menu("Torus")

    start.done = lambda: panel() is not None
    start.done_what = "the Torus dialog is open"

    def xy():
        pl.click_square("XY_Plane")

    def centre():
        pl.click_on_plane(V(0, 0, 0))

    def circle():
        pl.click_on_plane(V(20, 0, 0))

    def ready():
        p = panel()
        h.check(
            "%s: Inner Diameter 40, On Center" % tag,
            p is not None and pi.near(p.inner.value(), 40.0) and p.state == "ready",
            p and (p.inner.value(), p.state),
        )
        if p is not None:
            want = torus(40.0, p.options["torus_diameter"])
            h.check(
                "%s: the torus before the race" % tag,
                pi.near(pi.total_volume(), want, 1e-5),
                (pi.total_volume(), want),
            )
            h.check(
                "%s: no note, no red" % tag,
                r.note(p) == "" and r.red(p) == "",
                (r.note(p), r.red(p)),
            )

    return [start, xy, centre, circle, ready]


def made(tag, shown):
    from fission180 import primitives

    bodies = pi.bodies()
    tip = bodies[-1].Tip if bodies else None
    try:
        options = primitives.read(tip)[2]
    except Exception as exc:
        h.check("%s: the torus made" % tag, False, exc)
        return
    for name, value in shown.items():
        h.check(
            "%s: %s made as the dialog showed it" % (tag, name),
            abs(float(options[name]) - value) < 1e-9,
            (options[name], value),
        )
    inner = shown.get("inner_diameter", options["inner_diameter"])
    want = torus(inner, shown.get("torus_diameter", options["torus_diameter"]))
    v = pi.total_volume()
    h.check("%s: the volume of what was made" % tag, pi.near(v, want, 1e-5), (v, want))


def undone(tag):
    h.check("%s: Ctrl+Z: no torus" % tag, pi.total_volume() == 0.0, pi.total_volume())


def gear_panel():
    p = pi.panel("GearPanel")
    return p if p is not None and not getattr(p, "_closed", False) else None


def gear_volume(options):
    from fission180 import gear_core

    return gear_core.area(options) * abs(float(options["thickness"]))


def gear_limit(name, values):
    if name == "hole":
        return 2.0 * (values.get("teeth", 24.0) - 3.5)  # (module 2: the root circle less 2)
    return None  # (a number of teeth is never held)


def gear_opening(tag):
    def start():
        Gui.Selection.clearSelection()
        h.fit()
        pi.menu("Gear")

    start.done = lambda: gear_panel() is not None
    start.done_what = "the Gear dialog is open"

    def plane():
        pl.click_on_plane(V(15, -15, 0))

    def centre():
        pl.click_on_plane(V(0, 0, 0))

    def hole_10():
        # (the dialog starts with the last gear made: the hole first, it fits any teeth here)
        p = gear_panel()
        if p is not None:
            ui.type_into(p.hole.widget, "10")

    def teeth_24():
        p = gear_panel()
        if p is not None:
            ui.type_into(p.teeth.widget, "24")

    def ready():
        p = gear_panel()
        if p is None:
            h.check("%s: the dialog" % tag, False)
            return
        o = p.options
        h.check(
            "%s: a spur gear of 24 teeth, module 2, hole 10" % tag,
            o["type"] == "spur"
            and int(o["teeth"]) == 24
            and float(o["module"]) == 2.0
            and float(o["hole"]) == 10.0,
            (o["type"], o["teeth"], o["module"], o["hole"]),
        )
        want = gear_volume(o)
        h.check(
            "%s: the gear before the race" % tag,
            pi.near(pi.total_volume(), want, 1e-5),
            (pi.total_volume(), want),
        )
        h.check(
            "%s: no note, no red" % tag, r.note(p) == "" and r.red(p) == "", (r.note(p), r.red(p))
        )

    return [start, plane, centre, hole_10, teeth_24, ready]


def gear_made(tag, shown):
    from fission180 import gear

    bodies = pi.bodies()
    tip = bodies[-1].Tip if bodies else None
    try:
        options = gear.read(tip)[1]
    except Exception as exc:
        h.check("%s: the gear made" % tag, False, exc)
        return
    for name, value in shown.items():
        h.check(
            "%s: %s made as the dialog showed it" % (tag, name),
            abs(float(options[name]) - value) < 1e-9,
            (options[name], value),
        )
    want = gear_volume(options)
    v = pi.total_volume()
    h.check("%s: the volume of what was made" % tag, pi.near(v, want, 1e-5), (v, want))


def undone_gear(tag):
    h.check("%s: Ctrl+Z: no gear" % tag, pi.total_volume() == 0.0, pi.total_volume())


def tube(p):
    return p.tube


def inner(p):
    return p.inner


CASES = [
    r.Case(
        "tube then inner",
        ("torus_diameter", "Torus Diameter", tube, "50", "mm"),
        ("inner_diameter", "Inner Diameter", inner, "45", "mm"),
        panel,
        limit,
        opening,
        made,
        undone,
    ),
    r.Case(
        "gear hole then teeth",
        ("hole", "Hole Diameter", lambda p: p.hole, "60", "mm"),
        ("teeth", "Number of Teeth", lambda p: p.teeth, "30", ""),
        gear_panel,
        gear_limit,
        gear_opening,
        gear_made,
        undone_gear,
    ),
    r.Case(
        "tube twice",
        ("torus_diameter", "Torus Diameter", tube, "50", "mm"),
        ("torus_diameter", "Torus Diameter", tube, "60", "mm"),
        panel,
        limit,
        opening,
        made,
        undone,
    ),
]

steps = [new_design]
for _case in CASES:
    for _gap in _case.gaps:
        steps += r.case_round(_case, _gap)

h.run("primitives_typing_race", steps, paced_by="state")
