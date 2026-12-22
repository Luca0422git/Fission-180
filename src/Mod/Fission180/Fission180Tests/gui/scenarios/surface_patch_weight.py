# SPDX-License-Identifier: LGPL-2.1-or-later
"""SURFACE > Patch, Tangency Weight, with real input.

A cone's side from radius 15 at z 0 to radius 10 at z 5 (made by the design's steps: the walls
lean in 45 degrees). Patch, click the rim: flat, no weight box while Connected. Continuity
Tangent: a dome 5 high with the weight 0.5. Type 2: 10 x 4 / 5 = 8 high; 0.1: 10 x 0.2 / 1.2 =
1.667 high; 3: refused with the range, OK waits. 1: 6.667 high. Group Edges off: the edge has a
weight of its own, 1; stepped to 1.1: 10 x 2.2 / 3.2 = 6.875. OK, undo, redo, edit: 1.1 reads
back; Cancel."""

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import surface_steps as st
from Fission180Tests.gui import sweep_loft_steps as sl

V = App.Vector
s = {}


def setup():
    from Fission180Tests.golden.builder import Builder
    from fission180 import bodies

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("PatchWeight")
    builder = Builder(doc)
    builder.run({"op": "sf_curves", "id": "s", "plane": "XZ", "curves": [{"line": [15, 0, 10, 5]}]})
    wall = builder.run(
        {
            "op": "sf_surface",
            "id": "w",
            "kind": "revolve",
            "refs": [{"sketch": "s", "at": [12.5, 2.5]}],
            "refs2": [{"axis": "Z"}],
            "options": {"type": "full", "angle": 360},
        }
    )
    bodies.set_shown(builder.objects["s"], False)
    s["wall"] = bodies.body_of(wall)
    bodies.set_shown(s["wall"], True)
    doc.recompute()
    doc.clearUndos()
    h.fit()


def height():
    """How high the patch stands over the rim, in the middle."""
    if st.panel() is not None:
        s["patch"] = st.step_body()  # (a refused value and the next one: another preview)
    body = s.get("patch")
    if body is None or not body.Shape.Faces:
        return None
    found = Part.makeLine(V(0, 0, 4.9), V(0, 0, 40)).section(body.Shape).Vertexes
    return max(v.Z for v in found) - 5 if found else None


def is_high(what, want):
    got = height()
    h.check("%s: %.3f high" % (what, want), got is not None and abs(got - want) < 1e-3, got)


def patch():
    h.click_empty()
    st.tab("SURFACE")
    st.menu("CREATE", "Patch")


def rim():
    h.fit()
    h.check("clicked the rim", h.click_edge(V(7.0710678, -7.0710678, 5)))


def flat():
    st.settle()
    s["patch"] = st.step_body()
    is_high("Connected", 0.0)
    p = st.panel()
    h.check("no weight while Connected", not p.number_fields["weight"].widget.isVisible())
    st.choose("continuity", "Tangent")


def tangent():
    st.settle()
    is_high("Tangent, weight 0.5", 5.0)
    p = st.panel()
    h.check("the weight shows", p.number_fields["weight"].widget.isVisible())
    h.check("0.5 to start with", st.near(p.number_fields["weight"].value(), 0.5))
    st.type_field("weight", "2")


def full():
    st.settle()
    is_high("weight 2", 8.0)
    h.shot("1-weight-2")
    st.type_field("weight", "0.1")


def low():
    st.settle()
    is_high("weight 0.1", 10 * 0.2 / 1.2)
    st.type_field("weight", "3")


def too_much():
    st.settle()
    h.check("3 is refused with the range", "0.1 to 2.0" in st.message(), st.message())
    st.type_field("weight", "1")


def one():
    st.settle()
    is_high("weight 1", 10 * 2 / 3.0)
    h.check("no complaint left", "⚠" not in st.message(), st.message())
    st.toggle_check("group_edges")


def own_weight():
    st.settle()
    p = st.panel()
    h.check("one edge, its own weight", len(p.edge_weights) == 1, len(p.edge_weights))
    h.check("it starts with the group's", st.near(p.edge_weights[0].value(), 1.0))
    h.check("and can be changed", p.edge_weights[0].isEnabled())
    h.check("the group's weight is gone", not p.number_fields["weight"].widget.isVisible())
    ui.type_into(p.edge_weights[0], "1.1")


def changed():
    st.settle()
    is_high("its own weight 1.1", 10 * 2.2 / 3.2)
    h.shot("2-per-edge")
    st.ok()


def kept():
    h.check("dialog closed", st.panel() is None)
    is_high("kept", 10 * 2.2 / 3.2)
    sl.ctrl("z")


def undone():
    h.check("one Undo takes the patch away", len(st.surface_bodies()) == 1, st.surface_bodies())
    sl.ctrl("y")


def redone():
    h.check("Redo brings it back", len(st.surface_bodies()) == 2, st.surface_bodies())
    s["patch"] = [b for b in st.surface_bodies() if b.Name != s["wall"].Name][0]
    is_high("again", 10 * 2.2 / 3.2)
    st.double_click_timeline("Patch 1")


def editing():
    p = st.panel()
    h.check("the edit dialog", p is not None and p.editing)
    if p is None:
        return
    h.check("the edge's weight reads back", st.near(p.edge_weights[0].value(), 1.1))
    ui.type_into(p.edge_weights[0], "2")


def edit_cancel():
    st.settle()
    is_high("edited to 2", 8.0)
    st.cancel()


def cancelled():
    h.check("dialog closed", st.panel() is None)
    is_high("Cancel", 10 * 2.2 / 3.2)


h.run(
    "surface_patch_weight",
    [
        setup,
        patch,
        rim,
        flat,
        tangent,
        full,
        low,
        too_much,
        one,
        own_weight,
        changed,
        kept,
        undone,
        redone,
        editing,
        edit_cancel,
        cancelled,
    ],
    paced_by="state",
)
