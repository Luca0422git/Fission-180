# SPDX-License-Identifier: LGPL-2.1-or-later
"""A round post drafted out until it runs into the upright wall behind it. FreeCAD's own Draft builds that without a
word, the wall and the cone through each other and what they share counted twice. The dialog must not take it: the two
are joined (drafting.crosses, then Fission 180's own draft), in the preview, after OK and after an edit back.

The volumes are those of a plate, a wall and a cone put together."""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import draft_perf_parts as parts
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
PART = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [-24, -18, 14, 18]}]},
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": -5},
    {"op": "sketch", "id": "s2", "plane": "XY", "geometry": [{"circle": [0, 0, 8]}]},
    {"op": "extrude", "id": "e2", "profile": "s2", "distance": 20},
    {"op": "sketch", "id": "s3", "plane": "XY", "geometry": [{"rect": [-20, -16, -12, 16]}]},
    {"op": "extrude", "id": "e3", "profile": "s3", "distance": 20},
]


def exact(angle):
    """The part with the post opened by -`angle` degrees from the plate up."""
    import Part

    wide = 8.0 + 20.0 * math.tan(math.radians(-angle))
    post = Part.makeCone(8, wide, 20)
    wall = Part.makeBox(8, 32, 20, V(-20, -16, 0))
    return 38 * 36 * 5 + post.Volume + wall.Volume - post.common(wall).Volume


def volume():
    return h.body().Shape.Volume


def near(value, want):
    return abs(value - want) <= 1e-5 * want


def build():
    doc = App.newDocument("DraftIntoWall")
    Gui.activateWorkbench("Fission180Workbench")
    parts.build(doc, PART)
    h.fit()


def ribbon_draft():
    Gui.Selection.clearSelection()
    sd.modify_menu("Draft")


def click_xy():
    h.fit()
    pl.click_square("XY_Plane")


def click_post():
    h.fit()
    h.click(V(8 * math.cos(math.radians(-60)), 8 * math.sin(math.radians(-60)), 12))


def picked():
    p = sd.draft_panel()
    h.check("the post's side is taken", p is not None and len(p.names()) == 1, p and p.names())
    sd.type_into(p.angle.widget, "-8")


def clear_of_it():
    from fission180 import drafting

    p = sd.draft_panel()
    h.check("clear of the wall it is FreeCAD's own Draft", not drafting.is_own(p.target), p.target.TypeId)
    h.check("and exact", near(volume(), exact(-8)), (volume(), exact(-8)))
    sd.type_into(p.angle.widget, "-20")


def into_it():
    from fission180 import drafting

    p = sd.draft_panel()
    h.check("no error", p.message.text() == "", p.message.text())
    h.check("the angle stays", abs(p.options.get("angle", 0.0) + 20.0) < 1e-6, p.options.get("angle"))
    h.check("the step is Fission 180's own", drafting.is_own(p.target), p.target and p.target.TypeId)
    h.check("the wall and the cone are joined", near(volume(), exact(-20)), (volume(), exact(-20)))
    h.shot("1-joined")
    h.task_button("OK")


def after_ok():
    h.check("the dialog is closed", not Gui.Control.activeDialog())
    h.check("one Draft step", len(sd.features(None, "Draft")) == 1, sd.features(None, "Draft"))
    h.check("OK keeps it", near(volume(), exact(-20)), (volume(), exact(-20)))


def edit():
    sd.timeline_double_click("Draft 1")


def back():
    p = sd.draft_panel()
    h.check("the dialog is open on the step", p is not None and p.editing)
    sd.type_into(p.angle.widget, "-8")


def clear_again():
    h.check("the post alone again", near(volume(), exact(-8)), (volume(), exact(-8)))
    h.task_button("OK")


def done():
    h.check("OK keeps that too", near(volume(), exact(-8)), (volume(), exact(-8)))
    h.check("no errors in the Report view", not sd.report_errors(), sd.report_errors())


h.run(
    "draft_into_wall",
    [
        build,
        ribbon_draft,
        click_xy,
        click_post,
        picked,
        clear_of_it,
        into_it,
        after_ok,
        edit,
        back,
        clear_again,
        done,
    ],
    paced_by="state",
)
