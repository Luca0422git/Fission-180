# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every tool that takes a plane takes a construction plane clicked where it is drawn, also
where it lies in front of the part (CI, 2026-12-18). Since a plane made on a face is drawn
about the size of that face (plane_size.py) and tools that do not take planes let a click
through it (selection_ui._behind_glyphs, planes_aside), the tools that do take planes must
still get the plane: the click is on the plane, in front of the face behind it.

Setup (in code): a box 40 x 30 x 10 and an Offset Plane 15 above its top (z = 25), drawn over
the top face (x -4..44, y -4..34): at (20, 15, 25) it is the first thing under the pointer, in
front of the top face. Then only real input, a click there in each tool:
  A  Measure (I): Selection 1 is the plane.            B  Section Analysis: cut along it.
  C  Mirror's Mirror Plane box: the plane.             D  Split Body's Splitting Tool: the plane.
  E  Offset Plane: made from it (z = 35).               F  Create Sketch: a sketch on it.
(Draft's Pull Direction: construction_click_through_draft. Joint and Joint Origin take no
construction planes: construction_click_through.)
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import bodies_steps as bs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import inspect_steps as s
from Fission180Tests.gui import pattern_steps as ps

V = App.Vector
SPOT = V(20, 15, 25)  # on the plane, in front of the box top
st = {}


def doc():
    return App.ActiveDocument


def plane():
    return doc().getObject(st["plane"])


def _panel(module, cls):
    import importlib

    from fission180 import taskui

    p = taskui.current()
    found = getattr(importlib.import_module("fission180." + module), cls)
    return p if isinstance(p, found) else None


def setup():
    from fission180 import construct, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("PlanesTaken")
    body = doc().addObject("PartDesign::Body", "Body")
    xy = (sketch_ui.origin_planes(body)["XY_Plane"], "")
    sk = sketch_ui.create_sketch(body, xy)
    h.draw_rectangle(sk, 0, 0, 40, 30)
    doc().recompute()
    extrude.make(body, sk, {"distance": 10.0})
    doc().recompute()
    pad = body.Tip
    st["pad"] = pad.Name
    top = next("Face%d" % (i + 1) for i, f in enumerate(pad.Shape.Faces) if abs(f.CenterOfMass.z - 10) < 1e-6)
    st["plane"] = construct.make(body, "OffsetPlane", [(pad, top)], {"distance": 15.0}).Name
    doc().recompute()
    Gui.Selection.clearSelection()
    h.fit()
    spot = tuple(int(round(c)) for c in h.view().getPointOnViewport(SPOT))
    hits = [i.get("Object") for i in (h.view().getObjectsInfo(spot) or [])]
    h.check("the plane is drawn there, in front of the top face", hits[:1] == [st["plane"]] and st["pad"] in hits, hits)


# -- A: Measure ----------------------------------------------------------------------------------
def a_open():
    h.click_empty()
    h.press("i")


def a_click():
    h.check("A Measure open", _panel("measure_ui", "MeasurePanel") is not None)
    h.click(SPOT)


def a_taken():
    p = _panel("measure_ui", "MeasurePanel")
    first = p.entities[0] if p is not None and p.entities else None
    h.check("A Measure: Selection 1 is the plane", first is not None and first.kind == "plane" and first.obj is plane(),
            first and (first.kind, first.label))
    s.press_escape()


# -- B: Section Analysis ---------------------------------------------------------------------------
def b_open():
    h.check("A closed", _panel("measure_ui", "MeasurePanel") is None)
    h.click_empty()
    h.ribbon("Section Analysis")


def b_click():
    h.check("B Section Analysis open", _panel("section_ui", "SectionPanel") is not None)
    h.click(SPOT)


def b_taken():
    p = _panel("section_ui", "SectionPanel")
    h.check("B Section Analysis: cut along the plane", p is not None and p.analysis is not None,
            p and p.message.text())
    h.check("B its box names the plane", p is not None and plane().Label in p.box.button.text(),
            p and p.box.button.text())
    h.task_button("Cancel")


# -- C: Mirror -------------------------------------------------------------------------------------
def c_open():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.ribbon("Mirror")


def c_objects():
    ps.timeline_click(s.timeline_title_of(doc().getObject(st["pad"])))


def c_plane_box():
    p = ps.panel()
    h.check("C Mirror: the extrude picked", p is not None and len(p.options["objects"]) == 1, p and p.options)
    ps.click_box("plane")


def c_click():
    h.click(SPOT)


def c_taken():
    p = ps.panel()
    chosen = p.options.get("plane") if p is not None else None
    h.check("C Mirror Plane: the plane", chosen is not None and chosen[0] is plane(), chosen)
    h.task_button("Cancel")


# -- D: Split Body ---------------------------------------------------------------------------------
def d_open():
    h.click_empty()
    h.ribbon("Split Body")


def d_body():
    h.click(V(20, 0, 5))  # the box's front face (the plane is not in front of it there)


def d_click():
    p = bs.panel()
    h.check("D Split Body: the box picked", p is not None and p.options.get("body") is not None, p and p.options)
    h.click(SPOT)


def d_taken():
    p = bs.panel()
    tool = p.options.get("tool") if p is not None else None
    target = tool[0] if isinstance(tool, (tuple, list)) and tool else tool
    h.check("D Splitting Tool: the plane", target is plane(), tool)
    h.task_button("Cancel")


# -- E: Offset Plane -------------------------------------------------------------------------------
def e_open():
    h.click_empty()
    s.menu("CONSTRUCT", "Offset Plane")


def e_click():
    h.check("E Offset Plane open", s.construct_panel() is not None)
    h.click(SPOT)


def e_taken():
    p = s.construct_panel()
    d = p.datum if p is not None else None
    z = d.getGlobalPlacement().Base.z if d is not None else None
    h.check("E Offset Plane: made from the plane (z = 35)", z is not None and abs(z - 35.0) < 1e-6, z)
    h.task_button("Cancel")


# -- F: Create Sketch ------------------------------------------------------------------------------
def f_open():
    h.check("E cancelled: one plane", len(s.datums("PartDesign::Plane")) == 1, s.datums("PartDesign::Plane"))
    h.click_empty()
    h.ribbon("Create Sketch")


def f_click():
    h.click(SPOT)


def f_taken():
    sk = h.in_sketch()
    z = sk.getGlobalPlacement().Base.z if sk is not None else None
    h.check("F Create Sketch: a sketch on the plane (z = 25)", z is not None and abs(z - 25.0) < 1e-6, z)


h.run(
    "construction_planes_taken",
    [
        setup,
        a_open, a_click, a_taken,
        b_open, b_click, b_taken,
        c_open, c_objects, c_plane_box, c_click, c_taken,
        d_open, d_body, d_click, d_taken,
        e_open, e_click, e_taken,
        f_open, f_click, f_taken,
    ],
    paced_by="state",
)
