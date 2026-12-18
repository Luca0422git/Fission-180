# SPDX-License-Identifier: LGPL-2.1-or-later
"""CREATE > Auxiliary View with real clicks (Fusion: "click an edge or line on the parent
view, drag away from the parent to set the direction, click to place it"; drawings bug hunt
2, 2026-12-18: Fission 180 had no auxiliary view).

The wedge (drawing_fixtures.wedge: a 70 x 40 x 8 plate, its corner chamfered 20 mm), ISO A3,
base view Top at 1:1: the chamfer is the slanted edge from (35, 0) to (15, 20) of the view.

A  CREATE > Auxiliary View; a click beside the plate is no edge (said); a click on the chamfer's
   edge, a move away from it and a click: a view square to the chamfer, showing its face
   at its true size (28.28 x 8), lined up with the base view along the edge. OK.
B  Undo: gone; Redo: back.
C  Double-click it: the Edit View dialog with Style and Scale; 2:1 makes it twice as big,
   OK; the base view moved (by script): it follows, still lined up.
D  The design changes (the chamfer 25 mm): its face is 35.36 long.
E  Saved, closed and opened again (by script): still there, from its parent.
"""

import math
import os

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import drawing_fixtures as fx
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h

BASE = (130.0, 200.0)
EDGE = ((35.0, 0.0), (15.0, 20.0))  # the chamfer in the Top view
OUT = os.path.join(d.OUT, "auxiliary")
state = {}


def doc():
    return App.ActiveDocument


def base():
    found = d.bases()
    return found[0] if found else None


def at(u, v):
    from fission180 import drawing

    return drawing.local_to_page(base(), (u, v))


def auxiliary():
    from fission180 import drawing

    found = [o for o in doc().Objects if drawing.is_auxiliary(o)]
    return found[0] if found else None


def lengths(view):
    from fission180 import drawing

    k = drawing.scale_of(view) or 1.0
    return sorted(round(e.Length / k, 3) for e in view.getVisibleEdges(True))


def lined_up():
    """The chamfer's two ends (on the base view) and points of the auxiliary view lie at
    the same places along the edge (projection lines square to it)."""
    from fission180 import drawing

    view = auxiliary()
    (x1, y1), (x2, y2) = EDGE
    length = math.hypot(x2 - x1, y2 - y1)
    t = ((x2 - x1) / length, (y2 - y1) / length)
    ends = [drawing.local_to_page(base(), p) for p in EDGE]
    ends = sorted(round(p[0] * t[0] + p[1] * t[1], 3) for p in ends)
    x, y = drawing.view_position(view)
    points = {
        round((x + v.Point.x) * t[0] + (y + v.Point.y) * t[1], 3)
        for e in view.getVisibleEdges(True)
        for v in e.Vertexes
    }
    ok = all(any(abs(a - b) < 5e-3 for b in points) for a in ends)
    return ok, (ends, sorted(points))


def new_design():
    s.new_design("Aux")()
    fx.wedge(doc())
    h.fit()


# -- A ------------------------------------------------------------------------------------------
def a_command():
    d.group_menu("CREATE", "Auxiliary View")


def a_beside():
    p = d.panel_of("AuxiliaryPanel")
    if h.check("the Auxiliary View dialog", p is not None, d.panel()):
        d.click_at(*at(0.0, 60.0))  # (empty paper above the plate)


def a_said():
    p = d.panel_of("AuxiliaryPanel")
    h.check(
        "a click on no edge is said",
        p is not None and "straight edge" in p.message.text() and p.parent is None,
        p.message.text() if p else None,
    )
    d.click_at(*at(25.0, 10.0))  # the chamfer's middle


def a_picked():
    p = d.panel_of("AuxiliaryPanel")
    h.check("the chamfer's edge is picked", p is not None and p.parent is not None, p.message.text())
    d.move_to(*at(40.0, 25.0))
    d.move_to(*at(50.0, 35.0))


def a_preview():
    view = auxiliary()
    h.check("a view follows the mouse", view is not None, [o.Label for o in d.views()])
    d.click_at(*at(50.0, 35.0))


def a_made():
    view = auxiliary()
    if not h.check("the auxiliary view", view is not None):
        return
    sizes = lengths(view)
    h.check(
        "it shows the chamfer's face at its true size (28.28 x 8)",
        28.284 in sizes and 8.0 in sizes and "Invalid" not in view.State,
        (sizes, view.State),
    )
    ok, detail = lined_up()
    h.check("lined up with the base view along the edge", ok, detail)
    h.shot("a-made")
    d.ok()


def a_closed():
    h.check("the dialog closed", d.panel() is None, d.panel())
    d.undo()


# -- B ------------------------------------------------------------------------------------------
def b_undone():
    h.check("undo: no auxiliary view", auxiliary() is None)
    d.redo()


def b_redone():
    h.check("redo: back", auxiliary() is not None)


# -- C ------------------------------------------------------------------------------------------
def c_open():
    from fission180 import drawing

    view = auxiliary()
    x, y = drawing.view_position(view)
    # (a point on one of its lines: a slanted view's box holds paper too)
    edge = max(view.getVisibleEdges(True), key=lambda e: e.Length)
    mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
    d.double_click_at(x + mid.x, y + mid.y)


def c_dialog():
    p = d.panel_of("EditViewPanel")
    if not h.check("the Edit View dialog", p is not None, d.panel()):
        return
    h.check("with Style and Scale", p.style is not None and p.scale is not None)
    d.set_combo_text(p.scale, "2:1")


def c_scaled():
    view = auxiliary()
    h.check("2:1: twice as big", view.Scale == 2.0 and base().Scale == 1.0, (view.Scale,))
    d.ok()


def c_move():
    base().X = base().X.Value + 15.0
    doc().recompute()


def c_followed():
    from fission180 import drawing

    drawing.keep_aligned(d.page())
    doc().recompute()
    view = auxiliary()
    ox, oy = view.Fission180Offset
    px, py = drawing.view_position(base())
    x, y = drawing.view_position(view)
    h.check(
        "the base view moved: it follows",
        abs(x - px - ox) < 1e-6 and abs(y - py - oy) < 1e-6,
        ((x, y), (px, py), (ox, oy)),
    )


# -- D ------------------------------------------------------------------------------------------
def d_change():
    doc().getObject("Chamfer").Size = 25.0
    doc().recompute()


def d_followed():
    sizes = lengths(auxiliary())
    h.check("the design changed: the face is 35.36 long", 35.355 in sizes, sizes)
    h.shot("d-followed")


# -- E ------------------------------------------------------------------------------------------
def e_save():
    os.makedirs(OUT, exist_ok=True)
    state["file"] = os.path.join(OUT, "Aux.FCStd")
    doc().saveAs(state["file"])
    App.closeDocument(doc().Name)


def e_open():
    App.openDocument(state["file"])
    doc().recompute()


def e_reopened():
    from fission180 import drawing

    view = auxiliary()
    if not h.check("still there", view is not None, [o.Label for o in doc().Objects]):
        return
    h.check(
        "from its parent, at 2:1, the 25 mm chamfer",
        drawing.parent_of(view) is not None and view.Scale == 2.0 and 35.355 in lengths(view),
        (drawing.parent_of(view), view.Scale, lengths(view)),
    )


h.run(
    "drawing_auxiliary",
    [new_design]
    + d.drawing_steps("sheet", base_at=BASE, scale="1:1", orientation="Top", style="Visible Edges")
    + [d.wait_geometry(1500)]
    + [a_command, a_beside, a_said, a_picked, a_preview, a_made, a_closed]
    + [b_undone, b_redone]
    + [c_open, c_dialog, c_scaled, c_move, c_followed]
    + [d_change, d_followed]
    + [e_save, e_open, e_reopened],
    paced_by="state",
)
