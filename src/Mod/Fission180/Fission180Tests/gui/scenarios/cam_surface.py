# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE > 3D > Scallop, Pencil, Spiral and Radial with their dialogs.

A plate 60 x 40 x 8 with a round boss of 24 mm, 8 high, at (22, 20).
A  Scallop: the 6 mm ball; the Cusp Height sets the Stepover and the other way round; a flat end
   mill has no Cusp Height. OK makes its toolpath.
B  Pencil: the Stepover shows with a Number of Stepovers only; the path goes round the boss.
C  Spiral: Center Point: a click on the boss's top is its middle (22, 20), the X puts it back; the
   path begins there.
D  Radial: the cut direction shows without Both Ways only. Edited from the browser: twice the
   angular step, about half the way. One Undo brings the first back.
E  Saved, closed, opened again: the same.
F  In a design in inches: the ball of 1/4 in starts with whole in/min and tidy steps, and the
   Tolerance can be read (0.0004 in)."""

import math
import os
import re
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import cam_steps as cam
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st

METRIC = "Fission 180 Samples (Metric)"
INCH = "Fission 180 Samples (Inch)"
WIDEST = 374  # px: what the panel gives a dialog
state = {}


def build(name):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    body.Label = "Knob"
    st._box(body, "Additive", "Plate", (60, 40, 8), (0, 0, 0))
    boss = body.newObject("PartDesign::AdditiveCylinder", "Boss")
    boss.Radius, boss.Height = 12, 16
    boss.Placement = App.Placement(App.Vector(22, 20, 0), App.Rotation())
    body.Tip = boss
    doc.recompute()
    return doc


def new_part():
    Gui.activateWorkbench("Fission180Workbench")
    build("CamSurface")
    h.fit()


def knob():
    return cam.body("Knob")


def boss_top():
    shape = knob().Shape
    return next(
        "Face%d" % (i + 1)
        for i, face in enumerate(shape.Faces)
        if abs(face.CenterOfMass.z - 16.0) < 1e-6
    )


def shown(key):
    return not cam.panel().rows[key][1].isHidden()


def points(label):
    """[(x, y, z)] of the feed moves of an operation, setup coordinates."""
    return [p for m in moves(label) for p in m["points"]]


def moves(label):
    return [m for m in cam.cam().segments(cam.op(label)) if m["kind"] in ("cut", "lead")]


def length(label):
    return cam.stats(label)["cut_length"]


def fits():
    width = cam.panel().form.sizeHint().width()
    h.check("the dialog fits the panel", width <= WIDEST, width)


def opens(command, before=None):
    def step():
        if before is not None:
            before()
        h.check("3D > %s" % command, cam.menu_item("3D", command))

    step.__name__ = "open_" + command.lower()
    step.done = lambda: cam.panel() is not None
    step.done_what = "the %s dialog is open" % command
    return step


def closes(step):
    step.done = lambda: cam.panel() is None and cam.generated()
    step.done_what = "the toolpath is made"
    step.timeout_s = 120
    return step


def enter():
    cam.cam().create_setup(cam.doc(), {})
    h.check("Manufacture", cam.enter())


# -- A ------------------------------------------------------------------------------------------
def a_flat():
    h.check("a flat end mill", cam.select_tool("6 mm flat end mill", METRIC))
    cam.tab("Passes")
    h.check("leaves steps: no Cusp Height", not shown("cusp_height") and shown("stepover"))


def a_ball():
    h.check("the 6 mm ball", cam.select_tool("6 mm ball end mill", METRIC))
    cam.tab("Passes")
    h.check("it has a Cusp Height", shown("cusp_height"))
    fits()
    cam.type_number("cusp_height", "0")


def a_none():
    h.check("a Cusp Height of 0 is refused", "Cusp Height" in cam.message(), cam.message())
    h.check("and stays as it was typed", cam.value("cusp_height") == 0.0, cam.value("cusp_height"))
    cam.type_number("cusp_height", "0.05")


def a_cusp():
    from fission180 import manufacture_core as core

    want = core.stepover_of_cusp(cam.panel().tool, 0.05)
    h.check("sets the Stepover", abs(cam.value("stepover") - want) < 0.006, cam.value("stepover"))
    cam.type_number("stepover", "2")


def a_stepover():
    from fission180 import manufacture_core as core

    want = core.cusp_of(cam.panel().tool, 2.0)
    h.check("and the other way round", abs(cam.value("cusp_height") - want) < 0.006, want)
    h.check("nothing is missing", cam.message() == "", cam.message())
    h.shot("cam_scallop_dialog")
    cam.ok()


def a_made():
    h.check("Scallop1 is made", cam.state("Scallop1") == "valid", cam.cam().result(cam.op("Scallop1")))
    low = min(z for _x, _y, z in points("Scallop1"))
    h.check("over the boss and the plate", low < -7.9, low)
    h.check("its slopes count as cuts", not [m for m in moves("Scallop1") if m["kind"] == "lead"])


# -- B ------------------------------------------------------------------------------------------
def b_rows():
    h.check("the ball that was picked last", "ball" in cam.panel().tool_button.text())
    cam.tab("Passes")
    h.check("no Stepover for one pass", not shown("stepover"))
    cam.type_number("pencil_stepovers", "1")


def b_more():
    h.check("with a Number of Stepovers there is one", shown("stepover"))
    fits()
    h.shot("cam_pencil_dialog")
    cam.type_number("pencil_stepovers", "0")


def b_ok():
    h.check("none again", not shown("stepover"))
    cam.ok()


def b_made():
    h.check("Pencil1 is made", cam.state("Pencil1") == "valid", cam.cam().result(cam.op("Pencil1")))
    frame = cam.cam().frame(cam.setup())
    h.check("the setup's middle is the stock's", frame is not None)
    found = [p for p in points("Pencil1") if p[2] < -7.9]
    # (the origin is the stock's top middle: the boss stands at (-8, 0) from there)
    away = [math.hypot(x + 8.0, y) for x, y, _z in found]
    h.check(
        "it goes round the boss, the ball touching it and the plate",
        away and max(abs(d - 15.0) for d in away) < 0.05,
        (min(away or [0]), max(away or [0])),
    )
    way = sum(math.dist(a[:2], b[:2]) for a, b in zip(found, found[1:]))
    h.check("once round", abs(way - 2 * math.pi * 15.0) < 0.5, way)


# -- C ------------------------------------------------------------------------------------------
def c_center():
    cam.tab("Geometry")
    h.check("no center picked yet", "middle" in cam.box_text("center"), cam.box_text("center"))
    cam.click_box("center")
    h.check("the boss's top is clicked", cam.click_face(knob(), boss_top()))


def c_picked():
    text = cam.box_text("center")
    h.check("its middle is the Center Point", re.findall(r"[-\d.]+", text)[:2] == ["22", "20"], text)
    h.shot("cam_spiral_center")
    from PySide import QtWidgets

    from Fission180Tests.gui import widget_input as w

    w.click(cam.field("center_clear", QtWidgets.QToolButton))


def c_cleared():
    h.check("the X puts it back", "middle" in cam.box_text("center"), cam.box_text("center"))
    cam.click_box("center")
    h.check("clicked again", cam.click_face(knob(), boss_top()))


def c_ok():
    h.check("picked again", cam.panel().center_points != [], cam.panel().center_points)
    fits()
    cam.ok()


def c_made():
    h.check("Spiral1 is made", cam.state("Spiral1") == "valid", cam.cam().result(cam.op("Spiral1")))
    x, y, _z = points("Spiral1")[0]
    h.check("it begins in the boss's middle", math.hypot(x + 8.0, y) < 0.05, (x, y))


# -- D ------------------------------------------------------------------------------------------
def d_rows():
    cam.tab("Passes")
    h.check("Both Ways: no direction to choose", cam.value("both_ways") and not shown("direction"))
    h.check("one way", cam.tick("both_ways", False))
    h.check("climb or conventional", shown("direction"))
    h.check("both ways again", cam.tick("both_ways", True))
    cam.type_number("angular_step", "4")
    fits()
    h.shot("cam_radial_dialog")


def d_ok():
    cam.ok()


def d_made():
    h.check("Radial1 is made", cam.state("Radial1") == "valid", cam.cam().result(cam.op("Radial1")))
    state["radial"] = length("Radial1")
    h.check("double-click in the browser", cam.double_click_row("Radial1"))


d_made.done = lambda: cam.panel() is not None
d_made.done_what = "the dialog is open to edit it"


def d_edit():
    h.check("its angular step was kept", cam.value("angular_step") == 4.0, cam.value("angular_step"))
    cam.tab("Passes")
    cam.type_number("angular_step", "8")


def d_edited():
    part = length("Radial1") / state["radial"]
    h.check("twice the step, about half the way", 0.4 < part < 0.65, part)
    cam.undo()


d_edited.done = lambda: options("Radial1")["passes"]["angular_step"] == 4.0
d_edited.done_what = "one Undo brings the first step back"


def options(label):
    return cam.cam().op_data(cam.op(label))["options"]


# -- E ------------------------------------------------------------------------------------------
def e_save():
    state["scallop"] = length("Scallop1")
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_cam_"), "surface.FCStd")
    cam.doc().saveAs(path)
    App.closeDocument(cam.doc().Name)
    App.openDocument(path)


def e_opened():
    for label in ("Scallop1", "Pencil1", "Spiral1"):
        h.check("%s is up to date" % label, cam.state(label) == "valid", cam.state(label))
    h.check("as long as it was", length("Scallop1") == state["scallop"], length("Scallop1"))
    center = options("Spiral1")["geometry"]["center"]
    h.check("the Center Point is kept", [round(c, 3) for c in center[0]][:2] == [22, 20], center)


# -- F ------------------------------------------------------------------------------------------
def f_part():
    from fission180 import design_units

    doc = build("CamSurfaceInch")
    design_units.set_units(doc, 3)
    h.fit()


def f_setup():
    cam.cam().create_setup(cam.doc(), {})
    side = cam.cam().setup_options(cam.setup())["stock"]["side"]
    h.check("the stock starts at 0.04 in", abs(side / 25.4 - 0.04) < 1e-6, side)
    h.check("Manufacture", cam.enter())


def f_tool():
    h.check("the 1/4 in ball", cam.select_tool("0.25 in ball end mill", INCH))
    feeds = {key: cam.value("feed_" + key) / 25.4 for key in ("cutting_feed", "plunge_feed")}
    h.check("whole in/min", feeds and all(abs(v - round(v)) < 1e-6 for v in feeds.values()), feeds)
    cam.tab("Heights")
    offset = cam.value("offset_clearance") / 25.4
    h.check("the Clearance Height starts at 1/2 in", abs(offset - 0.5) < 1e-6, offset)
    cam.tab("Passes")
    step = cam.value("stepover") / 25.4
    h.check("a Stepover of 0.1 in", abs(step - 0.1) < 1e-6, step)
    text = cam.field("tolerance").property("text")
    h.check("the Tolerance can be read", "0.0004" in str(text), text)
    h.shot("cam_scallop_inch")
    cam.ok()


def f_made():
    result = cam.cam().result(cam.op("Scallop1"))
    h.check("made in inches", cam.state("Scallop1") == "valid", result)
    kept = options("Scallop1")["feeds"]["cutting_feed"] / 25.4
    h.check("its feed is kept as it was shown", abs(kept - round(kept)) < 1e-6, kept)


for _step in (a_stepover, b_ok, c_ok, d_ok, f_tool):
    closes(_step)


def d_edit_ok():
    cam.ok()


closes(d_edit_ok)

h.run(
    "cam_surface",
    [
        new_part,
        enter,
        opens("Scallop"),
        a_flat,
        a_ball,
        a_none,
        a_cusp,
        a_stepover,
        a_made,
        opens("Pencil"),
        b_rows,
        b_more,
        b_ok,
        b_made,
        opens("Spiral"),
        c_center,
        c_picked,
        c_cleared,
        c_ok,
        c_made,
        opens("Radial"),
        d_rows,
        d_ok,
        d_made,
        d_edit,
        d_edit_ok,
        d_edited,
        e_save,
        e_opened,
        f_part,
        f_setup,
        opens("Scallop"),
        f_tool,
        f_made,
    ],
    paced_by="state",
)
