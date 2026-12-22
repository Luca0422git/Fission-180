# SPDX-License-Identifier: LGPL-2.1-or-later
"""SURFACE > Extrude: a taper from a slanted face, and Extent All following the timeline, with
real input (the sketches and boxes are made by the design's steps).

Path A: a wedge (a triangle 40 long and 20 high on XZ, 40 deep) and a line 20 long across its
        slanted face. Extrude the line 10, Start From Object: the slanted face: a wall of
        200 mm2. Taper Angle 20: the wall leans 20 degrees from there; its area is worked out
        from the plane. OK, undo, redo, edit: 20 reads back, 0 is straight again, Cancel.
Path B: a line 30 long and a box 20 high. Extrude, Extent All: 600 mm2, up to the box. The marker
        goes before the extrusion, a box 50 high is made there, the marker goes back: the wall
        is 50 high, 1500 mm2. Undo and Redo take it to 20 and back."""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import surface_steps as st
from Fission180Tests.gui import sweep_loft_steps as sl

V = App.Vector
s = {}


def design(name, steps):
    from Fission180Tests.golden.builder import Builder
    from fission180.ai.ops import step_rules

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument(name)
    s["builder"] = builder = Builder(doc)
    for step in steps:
        builder.run(step_rules.with_rules(step))
    doc.recompute()
    doc.clearUndos()
    h.fit()
    return builder


def wedge():
    builder = design(
        "Wedge",
        [
            {"op": "sf_curves", "id": "t", "plane": "XZ",
             "curves": [{"polyline": [[0, 0], [40, 0], [40, 20], [0, 0]]}]},
            {"op": "extrude", "id": "e", "profile": "t", "distance": 40},
            {"op": "sf_curves", "id": "l", "plane": "XY", "offset": 30,
             "curves": [{"line": [20, 10, 20, 30]}]},
        ],
    )
    builder.objects["l"].ViewObject.Visibility = True
    h.fit()


def extrude():
    h.click_empty()
    st.tab("SURFACE")
    st.menu("CREATE", "Extrude")


def click_line():
    h.fit()
    h.check("clicked the line", h.click_edge(V(20, 15, 30)))


def from_object():
    st.settle()
    st.choose("start", "From Object")


def click_face():
    st.settle()
    p = st.panel()
    h.check("the Start Object box waits", p is not None and p.active == "start_object", p and p.active)
    # the slanted face z = x / 2, seen from the front left and above
    Gui.activeDocument().activeView().viewTop()
    h.settle()
    h.click(V(8, 8, 4))


def type_ten():
    st.settle()
    h.check("a start object", len(st.panel().picks["start_object"]) == 1, st.panel().picks)
    st.type_field("distance", "10")


def straight():
    st.settle()
    body = st.step_body()
    h.check("a straight wall 20 x 10", st.near(st.area(body), 200.0), st.area(body))
    b = body.Shape.BoundBox
    h.check("from the slanted face at z 10", abs(b.ZMin - 10) < 1e-6 and abs(b.ZMax - 20) < 1e-6, b)
    st.type_field("taper", "20")


def leaning():
    st.settle()
    body = st.step_body()
    t = math.tan(math.radians(20))
    # the line runs along +y: its left, seen from above, is -x: z - 10 = 10 + (x - 20) / 2 with
    # x - 20 = -(z - 10) t
    rise = 10.0 / (1 + t / 2)
    want = 20 * rise / math.cos(math.radians(20))
    h.check("the wall leans 20 degrees", st.near(st.area(body), want, 1e-6), (st.area(body), want))
    h.check("no complaint", "\u26a0" not in st.message(), st.message())
    Gui.activeDocument().activeView().viewIsometric()
    h.shot("1-leaning")
    s["leaning"] = want
    st.ok()


def kept():
    h.check("dialog closed", st.panel() is None)
    areas = [st.area(b) for b in st.surface_bodies()]
    h.check("kept", len(areas) == 1 and st.near(areas[0], s["leaning"], 1e-6), areas)
    sl.ctrl("z")


def undone():
    h.check("one Undo takes it away", not st.surface_bodies(), st.surface_bodies())
    sl.ctrl("y")


def redone():
    areas = [st.area(b) for b in st.surface_bodies()]
    h.check("Redo brings it back", len(areas) == 1 and st.near(areas[0], s["leaning"], 1e-6), areas)
    s["titles"] = [t for t in st.timeline_titles() if t.startswith("Extrude")]
    st.double_click_timeline(s["titles"][-1])


def editing():
    p = st.panel()
    h.check("the edit dialog", p is not None and p.editing, s["titles"])
    if p is None:
        return
    h.check("From Object reads back", p.options["start"] == "object")
    h.check("the taper reads back", st.near(p.number_fields["taper"].value(), 20.0))
    st.type_field("taper", "0")


def edit_straight():
    st.settle()
    h.check("taper 0: straight again", st.near(st.area(st.step_body()), 200.0), st.area(st.step_body()))
    st.cancel()


def edit_cancelled():
    areas = [st.area(b) for b in st.surface_bodies()]
    h.check("Cancel keeps the lean", len(areas) == 1 and st.near(areas[0], s["leaning"], 1e-6), areas)
    App.closeDocument(App.ActiveDocument.Name)


# -- Extent All ----------------------------------------------------------------------------------
def boxes():
    builder = design(
        "All",
        [
            {"op": "sf_curves", "id": "l", "plane": "XY", "curves": [{"line": [0, -30, 30, -30]}]},
            {"op": "sf_primitive", "id": "b1", "kind": "box", "center": [0, 0], "length": 20,
             "width": 20, "height": 20, "operation": "new_body"},
        ],
    )
    builder.objects["l"].ViewObject.Visibility = True
    h.fit()


def click_edge():
    h.fit()
    h.check("clicked the line", h.click_edge(V(12, -30, 0)))


def extent_all():
    st.settle()
    st.choose("extent", "All")


def as_high():
    st.settle()
    body = st.step_body()
    h.check("All: as high as the box", st.near(st.area(body), 600.0), st.area(body))
    st.ok()


def put_in_before():
    h.check("dialog closed", st.panel() is None)
    s["wall"] = st.surface_bodies()[0]
    doc = App.ActiveDocument
    builder = s["builder"]
    builder.ops["w"] = "sf_surface"
    builder.objects["w"] = s["wall"].Tip
    from fission180 import transactions
    from fission180.ai.ops import step_rules

    before = doc.UndoCount
    builder.run({"op": "roll", "before": "w"})
    with transactions.undo_step(doc, "Box"):
        box = {"op": "sf_primitive", "id": "b2", "kind": "box", "center": [60, 0], "length": 10,
               "width": 10, "height": 50, "operation": "new_body"}
        builder.run(step_rules.with_rules(box))
    builder.run({"op": "roll", "end": True})
    s["steps"] = doc.UndoCount - before  # (the marker's moves are undo steps of their own)


def higher():
    h.check("All: the box put in before it counts", st.near(st.area(s["wall"]), 1500.0), st.area(s["wall"]))
    st.double_click_timeline([t for t in st.timeline_titles() if t.startswith("Extrude")][-1])


def all_editing():
    p = st.panel()
    h.check("the edit dialog", p is not None and p.editing)
    if p is not None:
        h.check("two bodies to go through", len(p.through_bodies()) == 2, p.through_bodies())
    st.cancel()


def all_undo():
    h.check("Cancel: 50 high", st.near(st.area(s["wall"]), 1500.0), st.area(s["wall"]))
    h.check("undo steps to take back", s["steps"] > 0, s["steps"])
    for _k in range(s["steps"]):
        sl.ctrl("z")
        h.settle()


def all_undone():
    h.check("Undo: 20 high again", st.near(st.area(s["wall"]), 600.0), st.area(s["wall"]))
    for _k in range(s["steps"]):
        sl.ctrl("y")
        h.settle()


def all_redone():
    h.check("Redo: 50 high", st.near(st.area(s["wall"]), 1500.0), st.area(s["wall"]))


h.run(
    "surface_extrude_starts",
    [
        wedge,
        extrude,
        click_line,
        from_object,
        click_face,
        type_ten,
        straight,
        leaning,
        kept,
        undone,
        redone,
        editing,
        edit_straight,
        edit_cancelled,
        boxes,
        extrude,
        click_edge,
        extent_all,
        as_high,
        put_in_before,
        higher,
        all_editing,
        all_undo,
        all_undone,
        all_redone,
    ],
    paced_by="state",
)
