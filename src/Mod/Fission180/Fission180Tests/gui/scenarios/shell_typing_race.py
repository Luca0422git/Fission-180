# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shell: a second wall typed right after a first one that does not fit (the race the Fillet /
Chamfer dialog had, fixed in 0.1.0-beta.4.4.2; Shell shares value_limits.LimitedValues with
Extrude, Draft, Primitives, Pipe, Thicken and Press Pull). Only real input.

A 40 x 30 x 10 box, its top taken away. Shell looks for the thickest wall that fits in the
background (one trial per turn of the event loop), so a race is raced at each gap of
limit_race_steps: before the first preview, the search started, two builds in, the search
ended. Each round: Shell, the top, the setup, the race, the checks, OK, Ctrl+Z.

  * Both: Inside Thickness 50, Tab, Outside Thickness 2. The inside wall can fill the 10 mm
    bottom (the outside wall still makes it a shell) but no more: held at 10.00, the outside
    wall 2 as typed;
  * Inside: 50, then 40 in the same box: held at 9.99 (a wall of 10 would leave the box as it
    was: no shell);

every time: no red text, the note says what was held (naming the value held when it is not
the one typed last), OK is not greyed and makes the walls the dialog shows (the volume of an
inside wall t and an outside wall r on the open box: shell_draft_steps).

And with a kernel that fits no wall (Both, Inside 50 then Outside 2, raced while the inside
wall's search runs): the refusal stays and names the walls the boxes show, the walls are never
changed, OK is greyed with that reason as its tooltip and a click on it does nothing; a wall
typed gives OK back at once, and once the walls fit OK makes them."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import limit_race_steps as r
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
TOP = V(20, 15, 10)
s = {}


def panel():
    return sd.shell_panel()


def limit(name, values):
    if name == "inside":
        # (at the boxes' 0.01 mm) Inside: a wall that reaches the 10 mm bottom leaves the box
        # as it was; Both: the outside wall is there, the bottom can be filled, no more
        return 10.0 if s["direction"] == "Both" else 9.99
    return None  # an outside wall of an open box fits at any thickness


def opening(direction):
    def steps(tag):
        def start():
            s["direction"] = direction
            Gui.Selection.clearSelection()
            h.fit()
            h.ribbon("Shell")

        start.done = lambda: panel() is not None
        start.done_what = "the Shell dialog is open"

        def click_top():
            h.click(TOP)

        def setup():
            p = panel()
            h.check("%s: the top face taken away" % tag, p is not None and len(p.names()) == 1)
            if p is not None and direction != "Inside":
                ui.choose(p.direction, direction)

        def ready():
            p = panel()
            want = sd.open_top(1.0) + (sd.outside_sharp(1.0) if direction == "Both" else 0.0)
            h.check(
                "%s: 1 mm walls before the race" % tag,
                sd.close(h.solid_volume(), want),
                (h.solid_volume(), want),
            )
            h.check(
                "%s: no note, no red" % tag,
                p is not None and r.note(p) == "" and r.red(p) == "",
                p and (r.note(p), r.red(p)),
            )

        return [start, click_top, setup, ready]

    return steps


def made(direction):
    def check(tag, shown):
        from fission180 import shelling

        body = h.body()
        tip = body.Tip if body is not None else None
        try:
            options = shelling.read(tip)[2]
        except Exception as exc:
            h.check("%s: the shell made" % tag, False, exc)
            return
        for name, value in shown.items():
            h.check(
                "%s: %s made as the dialog showed it" % (tag, name),
                abs(float(options[name]) - value) < 1e-9,
                (options[name], value),
            )
        inside = shown.get("inside", options["inside"])
        want = sd.open_top(inside)
        if direction == "Both":
            want += sd.outside_sharp(shown.get("outside", options["outside"]))
        v = h.solid_volume()
        h.check("%s: the volume of what was made" % tag, sd.close(v, want, 1e-5), (v, want))
        h.check("%s: valid solid" % tag, body.Shape.isValid())

    return check


def undone(tag):
    h.check("%s: Ctrl+Z: the box again" % tag, sd.close(h.solid_volume(), sd.BOX), h.solid_volume())


def inside(p):
    return p.inside


def outside(p):
    return p.outside


CASES = [
    r.Case(
        "inside then outside",
        ("inside", "Inside Thickness", inside, "50", "mm"),
        ("outside", "Outside Thickness", outside, "2", "mm"),
        panel,
        limit,
        opening("Both"),
        made("Both"),
        undone,
    ),
    r.Case(
        "inside twice",
        ("inside", "Inside Thickness", inside, "50", "mm"),
        ("inside", "Inside Thickness", inside, "40", "mm"),
        panel,
        limit,
        opening("Inside"),
        made("Inside"),
        undone,
    ),
]


# -- a kernel that fits no wall: the refusal stays, OK is greyed with its reason ---------------
MESSAGE = (
    "Walls of %g mm inside and %g mm outside are too thick here (a test kernel that fits no wall)"
)


def fake_kernel(on):
    """Every shell refused as too thick, naming the walls it was given (the one thing here that
    is not real input)."""
    from fission180 import shelling

    if on and "real" not in s:
        s["real"] = shelling.trial

        def refuse(shape, names, options):
            raise shelling.ShellError(MESSAGE % (options["inside"], options["outside"]))

        shelling.trial = refuse
    elif not on and "real" in s:
        shelling.trial = s.pop("real")


def nothing_race():
    p = panel()
    if p is None:
        h.check("fits nothing: the dialog", False)
        return
    fake_kernel(True)
    r.type_now(p.inside.widget, "50")
    r.tab(p.inside.widget)
    if r.drive(p, 1, True, "fits nothing"):
        r.type_now(p.outside.widget, "2")


def nothing_refused():
    p = panel()
    if p is None:
        h.check("fits nothing: the dialog", False)
        return
    want = "⚠ " + MESSAGE % (50, 2)
    h.check("fits nothing: the refusal names the walls shown", r.red(p) == want, r.red(p))
    h.check(
        "fits nothing: the boxes keep 50 and 2",
        (p.inside.value(), p.outside.value()) == (50.0, 2.0),
        (p.inside.value(), p.outside.value()),
    )
    h.check("fits nothing: no blue note", r.note(p) == "", r.note(p))
    button = r.ok_button()
    h.check(
        "fits nothing: OK greyed, its tooltip says why",
        button is not None and not button.isEnabled() and button.toolTip() == want,
        button and (button.isEnabled(), button.toolTip()),
    )
    h.shot("race-fits-nothing")
    h.task_button("OK")  # a click on the greyed OK


def nothing_still():
    p = panel()
    h.check(
        "fits nothing: the click on OK did nothing (the dialog is open)",
        p is not None and bool(Gui.Control.activeDialog()),
    )
    if p is None:
        return
    h.check("fits nothing: the same refusal", r.red(p) == "⚠ " + MESSAGE % (50, 2), r.red(p))
    h.check(
        "fits nothing: the walls never changed",
        (p.options["inside"], p.options["outside"]) == (50.0, 2.0),
        (p.options["inside"], p.options["outside"]),
    )
    h.check("fits nothing: OK still greyed", not r.ok_enabled())
    fake_kernel(False)
    r.type_now(p.inside.widget, "3")
    h.check("fits nothing: a wall typed gives OK back at once", r.ok_enabled())


def nothing_fixed():
    p = panel()
    if p is None:
        h.check("fits nothing: the dialog", False)
        return
    h.check("fits nothing: 3 / 2 fits, no red", r.red(p) == "", r.red(p))
    h.check("fits nothing: OK not greyed", r.ok_enabled())
    QtTest.QTest.keyClick(p.inside.widget, QtCore.Qt.Key_Tab)
    h.task_button("OK")


def nothing_made():
    h.check("fits nothing: OK made it", panel() is None and not Gui.Control.activeDialog())
    v = h.solid_volume()
    want = sd.open_top(3.0) + sd.outside_sharp(2.0)
    h.check("fits nothing: walls of 3 and 2", sd.close(v, want, 1e-5), (v, want))
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def nothing_undone():
    fake_kernel(False)
    h.check("fits nothing: Ctrl+Z", sd.close(h.solid_volume(), sd.BOX), h.solid_volume())


steps = sd.box_steps("ShellTypingRace")
for _case in CASES:
    for _gap in _case.gaps:
        steps += r.case_round(_case, _gap)
steps += opening("Both")("fits nothing") + [
    nothing_race,
    nothing_refused,
    nothing_still,
    nothing_fixed,
    nothing_made,
    nothing_undone,
]

h.run("shell_typing_race", steps, paced_by="state")
