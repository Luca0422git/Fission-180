# SPDX-License-Identifier: LGPL-2.1-or-later
"""SHEET METAL > Flange on an edge with Operation New Body (Fusion: one edge only), like a
Fusion user, only real input.

A 1 mm plate (base flange of a 50 x 30 sketch). Flange, click the 30 mm edge: Operation is
shown and starts at Join (Fusion's default for an edge flange; New Component is not offered),
the plate gets its flange (golden sheetmetal_edge_flange_l_bracket). Bend Position Adjacent,
Operation New Body: the flange is a sheet metal body of its own and the plate is left as it is.
A second edge is refused (New Body takes one edge); clicked again it is dropped. OK; the new
body is in the timeline's design, Ctrl+Z takes it away, Ctrl+Y brings it back.

Hand-derived (Steel (mm): T 1, bend radius 1): the plate 50 x 30 x 1 = 1500. Adjacent, the
bend starts at the plate's edge: a quarter ring of radii 1 and 2, 30 long = 22.5 pi, and the
wall 9 x 1 x 30 = 270 (height 10 to the inner face less the bend radius): 270 + 22.5 pi
(golden sheetmetal_edge_flange_new_body).
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sheetmetal_steps as sm
from Fission180Tests.gui import surface_steps as st

V = App.Vector
s = {}
NEW_BODY = 270.0 + 22.5 * math.pi


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("SheetNewBody")
    h.fit()


def create_sketch():
    h.ribbon("Create Sketch")


def pick_xy():
    st.open_sketch_clicked(V(12, -8, 0))


def draw_rect():
    sm.rect_sketch(0, 0, 50, 30)


def finish_sketch():
    h.ribbon("Finish Sketch")


def flange():
    h.fit()
    h.click_empty()
    sm.tab()
    h.ribbon("Flange")


def click_profile():
    h.fit()
    h.click(V(25, 15, 0))


def ok_plate():
    sm.settle()
    s["body"] = sm.target_body()
    sm.ok()


def flange_edge():
    h.check("a 1 mm plate", sm.near(sm.volume(s["body"]), 1500.0))
    h.fit()
    h.ribbon("Flange")


def click_edge():
    h.fit()
    h.check("clicked the 30 mm edge", h.click_edge(V(50, 15, 1)))


def joined():
    sm.settle()
    p = sm.panel()
    h.check("Operation shown for an edge flange", sm.shown("operation"))
    box = sm.widget("operation")
    h.check("it starts at Join", box is not None and box.currentData() == "join", box and box.currentText())
    h.check(
        "New Component is not offered for an edge flange",
        box is not None and not box.model().item(1).isEnabled(),
    )
    h.check("one sheet metal body", len(sm.sheet_bodies()) == 1, sm.sheet_bodies())
    h.check("the plate has its flange", sm.near(sm.volume(s["body"]), sm.L_BRACKET), sm.volume(s["body"]))
    h.check("no message", p is not None and p.message.text() == "", p and p.message.text())
    sm.choose("position", "Adjacent")


def adjacent():
    sm.settle()
    s["joined"] = sm.volume(s["body"])
    sm.choose("operation", "New Body")


def new_body():
    sm.settle()
    bodies = sm.sheet_bodies()
    h.check("two sheet metal bodies", len(bodies) == 2, [b.Label for b in bodies])
    h.check("the plate is left as it is", sm.near(sm.volume(s["body"]), 1500.0), sm.volume(s["body"]))
    others = [b for b in bodies if b is not s["body"]]
    s["new"] = others[0] if others else None
    v = sm.volume(s["new"]) if s["new"] else None
    h.check("the new body is the flange: 270 + 22.5 pi", v is not None and sm.near(v, NEW_BODY), v)
    h.check(
        "both bodies together are the joined part",
        v is not None and sm.near(v + 1500.0, s["joined"]),
        (v, s["joined"]),
    )
    h.check("click a second edge", h.click_edge(V(25, 30, 1)))


def second_refused():
    sm.settle()
    h.check("New Body takes one edge: said", "one edge" in sm.message(), sm.message())
    h.check("click it again", h.click_edge(V(25, 30, 1)))


def second_dropped():
    sm.settle()
    p = sm.panel()
    h.check("one edge again", p is not None and len(p.refs) == 1, p and p.refs)
    h.check("message gone", sm.message() == "", sm.message())
    v = sm.volume(s["new"]) if s["new"] else None
    h.check("the new body again", v is not None and sm.near(v, NEW_BODY), v)
    sm.ok()


def kept():
    h.check("dialog closed", sm.panel() is None)
    bodies = sm.sheet_bodies()
    h.check("two sheet metal bodies after OK", len(bodies) == 2, [b.Label for b in bodies])
    s["new"] = ([b for b in bodies if b is not s["body"]] or [None])[0]
    v = sm.volume(s["new"]) if s["new"] else None
    h.check("the new body kept", v is not None and sm.near(v, NEW_BODY), v)
    sm.undo()


def undone():
    h.check("Ctrl+Z: one body again", len(sm.sheet_bodies()) == 1, sm.sheet_bodies())
    h.check("the plate", sm.near(sm.volume(s["body"]), 1500.0), sm.volume(s["body"]))
    sm.redo()


def redone():
    bodies = sm.sheet_bodies()
    h.check("Ctrl+Y: the new body is back", len(bodies) == 2, [b.Label for b in bodies])
    new = [b for b in bodies if b is not s["body"]]
    v = sm.volume(new[0]) if new else None
    h.check("with its flange", v is not None and sm.near(v, NEW_BODY), v)


h.run(
    "sheetmetal_edge_new_body",
    [
        new_design,
        create_sketch,
        pick_xy,
        draw_rect,
        finish_sketch,
        flange,
        click_profile,
        ok_plate,
        flange_edge,
        click_edge,
        joined,
        adjacent,
        new_body,
        second_refused,
        second_dropped,
        kept,
        undone,
        redone,
    ],
    paced_by="state",
)
