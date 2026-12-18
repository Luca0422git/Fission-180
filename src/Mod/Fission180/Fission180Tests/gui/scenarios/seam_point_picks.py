# SPDX-License-Identifier: LGPL-2.1-or-later
"""A click on a circle right at its seam point picks the circle, in every command and outside
them (one shared rule: selection_ui.seam_curve). Only real input.

FreeCAD gives every closed curve one point: a sketch circle at 0 degrees, a cylinder's round
edge where its face's (hidden) seam meets it. Fusion's circles have no point. A click right
there selected the point: SURFACE > Ruled refused it ("Edges takes sketch curves", the surface
bug hunt, 2026-12-18), and a click on a cylinder's rim there selected a corner nobody sees.

A cylinder (a circle of radius 10 on XY, E, 10). A sketch circle of radius 15 about (60, 0).
  A  no command: a click on the top rim's seam point selects the rim (an edge)
  B  MODIFY > Fillet: a click on the top rim's seam point picks the rim
  C  MODIFY > Chamfer: a click on the bottom rim's seam point picks it
  D  CREATE > Pipe: a click on the sketch circle's seam point takes the circle as the path
  E  a click on the cylinder's side face away from the rims still selects the face (the rule
     changes only a click on a seam point)
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import primitive_input as pi
from Fission180Tests.gui import surface_steps as st

V = App.Vector
s = {}
R, H = 10.0, 10.0


def circle(sk):
    st.add_circle(sk, 0, 0, R)


def selected():
    out = []
    for sel in Gui.Selection.getSelectionEx():
        out.extend(n.rsplit(".", 1)[-1] for n in sel.SubElementNames)
    return out


def _body():
    for obj in App.ActiveDocument.Objects:
        if obj.TypeId == "PartDesign::Body" and obj.Shape.Solids:
            return obj
    return None


def seam_point(z):
    """The cylinder's vertex at height z (its rim's seam point), from the part itself."""
    body = _body()
    found = [v.Point for v in body.Shape.Vertexes if abs(v.Point.z - z) < 1e-6] if body else []
    return found[0] if found else None


def rim_edge_count(z):
    body = _body()
    return len([e for e in body.Shape.Edges if e.isClosed() and abs(e.BoundBox.ZMin - z) < 1e-6
                and abs(e.BoundBox.ZMax - z) < 1e-6]) if body else 0


def setup():
    h.check("a cylinder", st.near(h.solid_volume(), 3.141592653589793 * R * R * H, 1e-6),
            h.solid_volume())
    top, bottom = seam_point(H), seam_point(0.0)
    h.check("its rims have a seam point each", top is not None and bottom is not None,
            (top, bottom))
    h.check("one round edge at each rim", rim_edge_count(H) == 1 and rim_edge_count(0.0) == 1)
    s["top"], s["bottom"] = top, bottom


# -- A: no command ---------------------------------------------------------------------------------
def a_click():
    Gui.Selection.clearSelection()
    h.click(s["top"])


def a_check():
    got = selected()
    h.check("A a click on the seam point selects the rim (an edge)",
            len(got) == 1 and got[0].startswith("Edge"), got)
    Gui.Selection.clearSelection()


# -- B: Fillet -------------------------------------------------------------------------------------
def b_fillet():
    h.ribbon("Fillet")


def b_click():
    p = b.blend_panel()
    h.check("Fillet open", p is not None)
    h.click(s["top"])


def b_check():
    p = b.blend_panel()
    refs = list(p.refs) if p is not None else []
    h.check("B Fillet takes the rim from a click on its seam point",
            len(refs) == 1 and "Edge" in str(refs[0]), refs)
    st.esc()


# -- C: Chamfer ------------------------------------------------------------------------------------
def c_chamfer():
    h.check("Fillet closed", b.blend_panel() is None)
    h.ribbon("Chamfer")


def c_click():
    p = b.blend_panel()
    h.check("Chamfer open", p is not None and p.title == "Chamfer")
    h.click(s["bottom"])


def c_check():
    p = b.blend_panel()
    refs = list(p.refs) if p is not None else []
    h.check("C Chamfer takes the rim from a click on its seam point",
            len(refs) == 1 and "Edge" in str(refs[0]), refs)
    st.esc()


# -- D: Pipe ---------------------------------------------------------------------------------------
def d_sketch():
    h.check("Chamfer closed", b.blend_panel() is None)
    from fission180 import commands, sketch_ui

    from Fission180Tests.gui import surface4_steps as s4

    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    sk.addGeometry(Part.Circle(V(60, 0, 0), V(0, 0, 1), 15.0))
    s4._leave()
    App.ActiveDocument.recompute()
    s["path"] = sk
    h.fit()
    Gui.Selection.clearSelection()
    pi.menu("Pipe")


def d_click():
    p = pi.pipe_panel()
    h.check("Pipe open, waiting for the path", p is not None and not p.path, p and p.path)
    h.click(V(75, 0, 0))  # the sketch circle's seam point (0 degrees)


def d_check():
    p = pi.pipe_panel()
    path = list(p.path) if p is not None else []
    h.check("D Pipe takes the circle as its path from a click on its seam point",
            len(path) == 1 and "Edge" in str(path[0]), path)
    st.esc()


# -- E: a face is still a face ----------------------------------------------------------------------
def e_click():
    h.check("Pipe closed", pi.pipe_panel() is None)
    Gui.Selection.clearSelection()
    h.click(V(-R, 0, H / 2))


def e_check():
    got = selected()
    h.check("E a click on the side face selects the face",
            len(got) == 1 and got[0].startswith("Face"), got)
    Gui.Selection.clearSelection()


h.run(
    "seam_point_picks",
    b.box_steps("SeamPointPicks", height=H, profile=circle)
    + [
        setup,
        a_click,
        a_check,
        b_fillet,
        b_click,
        b_check,
        c_chamfer,
        c_click,
        c_check,
        d_sketch,
        d_click,
        d_check,
        e_click,
        e_check,
    ],
    paced_by="state",
)
