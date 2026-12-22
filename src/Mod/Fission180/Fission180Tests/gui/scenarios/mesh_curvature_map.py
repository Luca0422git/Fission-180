# SPDX-License-Identifier: LGPL-2.1-or-later
"""INSPECT > Curvature Map Analysis on a mesh body (a ball r 10, 2208 triangles); only real input.

A  The dialog takes the mesh body on a click; the colours lie on its own triangles, one per point;
   every point bends 0.1 per mm, outwards both ways (the ball's radius).
B  Map Type Principal Maximum with Limit Radius 20: the ball bends tighter than that: all red;
   Limit Radius 2: not red. OK: "Curvature Map1".
C  MESH > Scale Mesh to the double: the map follows: 0.05 per mm. Ctrl+Z: 0.1 again.
D  Minimum Radius Analysis says why it takes no mesh body. Saved, opened: the map is there."""

import os

import FreeCAD as App

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import analysis_steps as a
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m
from Fission180Tests.gui import meshinspect2_steps as e

NAME = "ball"


def drawn():
    """(the Mesh drawn, its colours) of the first Curvature Map."""
    found = a.analyses("CurvatureMapAnalysis")
    parts = getattr(found[0].ViewObject.Proxy, "drawn", None) if found else None
    return (parts[0][2], parts[0][6]) if parts else (None, [])


def bends():
    mesh, _colors = drawn()
    k = [c for pair in (mesh.curvatures if mesh else []) for c in pair]
    return (min(k), max(k)) if k else (0.0, 0.0)


def a_open():
    h.fit()
    a.inspect("Curvature Map Analysis")


def a_pick():
    p = a.panel()
    h.check("Curvature Map dialog", p is not None and p.kind == "CurvatureMapAnalysis", p)
    h.click(e.on_sphere(0.1, 0.2))


def a_drawn():
    p = a.panel()
    h.check("the mesh body taken", [o for o, _n in p.entries] == [m.body(NAME)], p.entries)
    mesh, colors = drawn()
    h.check("on its 2208 triangles, a colour per point",
            mesh is not None and len(mesh.triangles) == 2208 and len(colors) == len(mesh.points),
            mesh and (len(mesh.triangles), len(colors)))
    low, high = bends()
    h.check("bends 0.1 per mm outwards", -0.115 < low and high < -0.09, (low, high))
    m.choose(p.field("MapType"), "Principal Maximum")


def b_limit(value):
    def step():
        m.type_field(a.panel().field("LimitRadius"), value)

    step.__name__ = "b_limit_" + value
    return step


def red():
    _mesh, colors = drawn()
    return sum(1 for c in colors if c[0] > 0.7 and c[1] < 0.45 and c[2] < 0.45), len(colors)


def b_red():
    h.check("Limit Radius 20: all of it red", red()[0] == red()[1] > 0, red())


def b_not_red():
    h.check("Limit Radius 2: none of it red", red()[0] == 0 and red()[1] > 0, red())
    h.task_button("OK")


def b_kept():
    h.check("Curvature Map1 kept", [o.Label for o in a.analyses("CurvatureMapAnalysis")]
            == ["Curvature Map1"])
    m.mesh_tab()
    s.click_browser_row(NAME)
    s.menu("MODIFY", "Scale Mesh")


def c_scale():
    m.set_spin(m.panel().factor, 2.0)
    h.task_button("OK")


def c_follows():
    low, high = bends()
    h.check("twice the size: 0.05 per mm", -0.058 < low and high < -0.045, (low, high))
    i.undo()


def c_undone():
    low, high = bends()
    h.check("Ctrl+Z: 0.1 again", -0.115 < low and high < -0.09, (low, high))
    a.inspect("Minimum Radius Analysis")


def d_refused():
    import fission180

    said = " | ".join(fission180.RECENT[-12:])
    h.check("Minimum Radius says why not", "Zebra and Curvature Map" in said, said[-400:])
    path = os.path.join(i.OUT, "mesh_curvature_map.FCStd")
    App.ActiveDocument.saveAs(path)
    App.closeDocument(App.ActiveDocument.Name)
    App.openDocument(path)
    h.fit()


def d_opened():
    h.check("opened: the map is drawn", len(drawn()[1]) > 0)
    h.shot("end")


h.run(
    "mesh_curvature_map",
    [i.new_design("MeshCurvature")]
    + m.insert_file(m.write_stl("ball.stl", m.sphere_triangles(10.0, 24)))
    + [a_open, a_pick, a_drawn, b_limit("20"), b_red, b_limit("2"), b_not_red, b_kept, c_scale,
       c_follows, c_undone, d_refused, d_opened],
    paced_by="state",
)
