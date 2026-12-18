# SPDX-License-Identifier: LGPL-2.1-or-later
"""Transform Components' plane handles (Fusion's squares between the arrows), with real input.

At 2 s the Knob is picked by its browser row and Transform Components opened: the
manipulator has three plane squares. Dragging the square of the XY plane moves the Knob in
that plane: X and Y Distance both change, Z stays 0, the preview follows; OK records one
action. Design's own Move keeps its manipulator without the squares."""

import FreeCAD as App

from Fission180Tests.gui import animation_steps as a
from Fission180Tests.gui import harness as h

V = App.Vector
s = {}


def enter():
    a.enter()


def to_two():
    if a.ui_module().recording():
        h.ribbon("View")  # (no View action from the drag's view changes)
    a.click_time(2.0)
    a.click_row("Knob")


def open_transform():
    h.check("the Knob is picked", a.selected_labels() == ["Knob"], a.selected_labels())
    h.ribbon("Transform Components")


open_transform.done = lambda: a.panel() is not None and a.panel().triad is not None
open_transform.done_what = "Transform Components with its manipulator"


def drag_square():
    triad = a.panel().triad
    h.check("the manipulator has plane squares", ("plane", 2) in triad.materials)
    corners = triad.square_corners(2)
    middle = triad.center + (corners[0] + corners[2]) * 0.5
    h.check(
        "the middle of the XY square is grabbed as that square",
        triad.handle_at(a.view_module().view_of(a.doc()).getPointOnViewport(middle))
        == ("plane", 2),
    )
    s["start"] = a.shown("Knob")
    h.drag(h.screen_point(middle), h.screen_point(middle + V(12, 8, 0)))


def dragged():
    p = a.panel()
    dx, dy, dz = (f.value() for f in p.distance_fields)
    h.check("X Distance about 12", abs(dx - 12) < 2.5, (dx, dy, dz))
    h.check("Y Distance about 8", abs(dy - 8) < 2.5, (dx, dy, dz))
    h.check("Z stays 0", dz == 0, dz)
    now = a.shown("Knob")
    h.check(
        "the preview follows the drag",
        a.close((now[0] - s["start"][0], now[1] - s["start"][1]), (dx, dy), 0.05),
        (now, s["start"]),
    )
    a.ok()


dragged.done = a.panel_closed
dragged.done_what = "the dialog closed"


def recorded():
    h.check("one action of the Knob, 0 to 2 s", a.spans("transform", "Knob") == [(0.0, 2.0)], a.spans())
    act = a.actions("transform", "Knob")[0]
    h.check(
        "a move in the XY plane",
        abs(act["move"][0]) > 9 and abs(act["move"][1]) > 5 and act["move"][2] == 0,
        act["move"],
    )


h.run(
    "book_animation_plane_handle",
    [a.new_assembly("AnimPlanes"), enter, to_two, open_transform, drag_square, dragged, recorded],
    paced_by="state",
)
