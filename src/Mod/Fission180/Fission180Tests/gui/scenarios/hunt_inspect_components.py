# SPDX-License-Identifier: LGPL-2.1-or-later
"""INSPECT with components hidden, undone and clicked twice (bug hunt 2026-12-21), real input.

drawing_fixtures.assembly: the Plate 80 x 50 x 8 (32000 mm3, centre (40, 25, 4)) and the Post
20 x 20 x 30 on it (12000 mm3, centre (40, 25, 23)), each the body of its own component, both
in Steel. By hand: together z = (32000 * 4 + 12000 * 23) / 44000 = 9.1818.

  A  INSPECT > Center of Mass, nothing clicked (every visible body): z = 9.182; OK
  B  the Post component's eye off in the browser: nothing of the Post is on the screen, the
     centre is the Plate's own, z = 4;
     the eye on again: 9.182
  C  Measure, Selection Filter Body: the Plate clicked (32000), clicked again: dropped, as an
     edge clicked again is; clicked once more: measured again
  D  Selection Filter Component: the Post clicked (12000), clicked again: dropped, clicked: back
  E  the last step (the Center of Mass) undone and redone while Measure stays open, as the AI
     does it (a person's Ctrl+Z ends Measure): the Post component stays measured (it went
     without a word), the Plate with it: two picks and their distance 0
"""

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import drawing_fixtures as fx
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import inspect_steps as ins

V = App.Vector
BOTH = (32000.0 * 4 + 12000.0 * 23) / 44000.0


def an():
    from fission180 import analysis

    return analysis


def new_design():
    s.new_design("InspectComponents")()
    fx.assembly(App.ActiveDocument)
    h.fit()


def com():
    found = an().of_kind(App.ActiveDocument, an().COM_KIND)
    return found[0] if found else None


def centre_is(z):
    def condition():
        obj = com()
        return obj is not None and (obj.Position - V(40, 25, z)).Length < 1e-6

    return condition


def values():
    p = b.active_panel()
    return p.values() if p is not None and hasattr(p, "values") else {}


# -- A, B ---------------------------------------------------------------------------------------
def a_start():
    h.click_empty()
    ins.menu("INSPECT", "Center of Mass")


def a_shown():
    p = b.active_panel()
    h.check("A the centre of both", p.coords["Z"].text() == "9.182 mm", p.coords["Z"].text())
    h.task_button("OK")


def b_hide():
    h.check("A kept", centre_is(BOTH)(), com() and com().Position)
    ins.eye("Post")


def b_hidden():
    h.check("B the Post hidden: the Plate's own centre", centre_is(4.0)(), com().Position)
    ins.eye("Post")


def b_back():
    h.check("B shown again: the centre of both", centre_is(BOTH)(), com().Position)


# -- C, D ---------------------------------------------------------------------------------------
def c_measure():
    h.click_empty()
    h.press("i")


def c_filter():
    h.check("C Body filter", di.choose(b.active_panel().filter, "Body"))
    h.fit()


def click_plate():
    h.click(V(10, 10, 8))


def click_post():
    h.click(V(40, 25, 38))


def is_volume(what, text):
    def check():
        got = values().get("Selection 1", {}).get("Volume")
        h.check(what, got == text and "Selection 2" not in values(), values())

    return check


def is_empty(what):
    def check():
        h.check(what, not values(), values())

    return check


def d_filter():
    h.check("D Component filter", di.choose(b.active_panel().filter, "Component"))


# -- E ------------------------------------------------------------------------------------------
def e_two(what):
    def check():
        v = values()
        h.check(
            "E %s: both components measured" % what,
            v.get("Selection 1", {}).get("Volume") == "12000.000 mm^3"
            and v.get("Selection 2", {}).get("Volume") == "32000.000 mm^3"
            and v.get("Results", {}).get("Distance") == "0.000 mm",
            v,
        )

    return check


def e_undo():
    App.ActiveDocument.undo()


def e_redo():
    h.check("E the last step undone", com() is None)
    App.ActiveDocument.redo()


def close():
    h.task_button("Close")


h.run(
    "hunt_inspect_components",
    [
        new_design,
        a_start,
        a_shown,
        b_hide,
        b_hidden,
        b_back,
        c_measure,
        c_filter,
        click_plate,
        is_volume("C the Plate's body", "32000.000 mm^3"),
        click_plate,
        is_empty("C clicked again: dropped"),
        click_plate,
        is_volume("C clicked once more: measured", "32000.000 mm^3"),
        d_filter,
        click_post,
        is_volume("D the Post component", "12000.000 mm^3"),
        click_post,
        is_empty("D clicked again: dropped"),
        click_post,
        is_volume("D clicked once more: measured", "12000.000 mm^3"),
        click_plate,
        e_two("before"),
        e_undo,
        e_two("undone"),
        e_redo,
        e_two("redone"),
        close,
    ],
    paced_by="state",
)
