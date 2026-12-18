# SPDX-License-Identifier: LGPL-2.1-or-later
"""A pinion and its rack on a plate, jointed with real input (shared by joints2_motion and
joints_motion_hunt; kept outside scenarios/ because every file there is run as a scenario).

Plate = 0..40 x 0..30 x 10, Pinion = 50..60 x 0..10 x 10 (a 10 mm "gear"), Rack = 50..90 x
20..25 x 5. J: the pinion's top onto the plate's top centre, Revolute (upright axis through
(20, 15)); J: the rack's top onto the midpoint of the plate's top front edge, Slider along X.
Nothing is grounded.
"""

import math

from PySide import QtWidgets

import FreeCAD as App

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j

V = App.Vector
state = {}
PINION = (50, 0, 60, 10)
RACK = (50, 20, 90, 25)
TURN = 2 * math.pi * 10.0  # one turn of the 10 mm pinion
TOL = 1e-3
LINK_TOL = 0.01  # the link's distance box keeps two decimals (62.83 mm)


def jm():
    return j.joints_module()


def doc():
    return App.ActiveDocument


def pinion():
    return s.bodies()[1]


def rack():
    return s.bodies()[2]


def by_label(label):
    for jt in j.joint_list():
        if jt.Label == label:
            return jt
    return None


def revolute():
    return by_label("Revolute 1")


def slider():
    return by_label("Slider 1")


def rack_x():
    return rack().Shape.BoundBox.XMin


def angle_now():
    jt = revolute()
    return jm().value(jt)[0] if jt is not None else None


def top_view():
    h.view().viewTop()
    h.view().fitAll()
    QtWidgets.QApplication.processEvents()


# -- the design --------------------------------------------------------------------------------
def design_steps(name):
    """New design, the plate, the pinion, the rack, the Revolute and the Slider."""
    steps = [s.new_design(name)]
    steps += s.box_steps("plate", j.PLATE, j.PLATE_HEIGHT, V(6, -6, 0))
    steps += pinion_steps() + rack_steps()
    steps += [rev_press, rev_first, rev_second, rev_type, rev_ok, rev_made]
    steps += [sli_press, sli_first, sli_second, sli_type, sli_axis, sli_ok, sli_made]
    return steps


def pinion_steps():
    return s.box_steps("pinion", PINION, 10, V(5, -3, 0), new_body=True)


def rack_steps():
    return s.box_steps("rack", RACK, 5, V(5, -3, 0), new_body=True)


def rev_press():
    j.press_j()


def rev_first():
    h.click(V(56, 4, 10))  # the pinion's top near its centre


def rev_second():
    h.click(V(21, 16, 10))  # the plate's top near its centre


def rev_type():
    p = j.panel()
    j.click_tab(p, "Motion")
    j.choose_type(p, "Revolute")


def rev_ok():
    j.ok()


def rev_made():
    j.no_dialog("Joint OK")
    h.check("Revolute 1 made", revolute() is not None)
    box = pinion().Shape.BoundBox
    h.check(
        "the pinion stands on the plate's centre",
        abs(box.Center.x - 20) < TOL and abs(box.Center.y - 15) < TOL,
        box,
    )
    j.box_is("the rack is where it was made", rack().Shape.BoundBox, [50, 20, 0, 90, 25, 5])
    h.shot("rev-made")


def sli_press():
    j.press_j()


def sli_first():
    from fission180 import joints_ui

    p = j.panel()
    h.check(
        "the Joint dialog is open (no prompt: nothing moved)",
        p is not None and p.title == "Joint" and joints_ui.prompt() is None,
        (p and p.title, joints_ui.prompt()),
    )
    h.click(V(70, 22, 5))  # the rack's top


def sli_second():
    p = j.panel()
    h.check(
        "the rack is component 1",
        p is not None and p.picks["comp1"] is not None and p.picks["comp1"].part is rack(),
        p and p.picks,
    )
    h.click(V(20, 2.5, 10))  # the plate's top, by the middle of its front edge


def sli_type():
    p = j.panel()
    h.check(
        "component 2 snapped to the front edge's middle",
        p.snaps["comp2"] is not None and p.snaps["comp2"]["kind"] == "midpoint",
        p.snaps["comp2"],
    )
    j.click_tab(p, "Motion")
    j.choose_type(p, "Slider")


def sli_axis():
    p = j.panel()
    b.choose(p.axis_boxes["Slide"][0], "X Axis")


def sli_ok():
    j.ok()


def sli_made():
    j.no_dialog("Joint OK")
    h.check("Slider 1 made", slider() is not None)
    box = rack().Shape.BoundBox
    h.check("the rack lies along X on the plate's front edge", abs(box.XLength - 40) < TOL, box)
    state["rack_x"] = rack_x()
    state["pinion"] = App.Placement(pinion().Placement)
