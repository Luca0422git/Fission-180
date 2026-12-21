# SPDX-License-Identifier: LGPL-2.1-or-later
"""Mesh bodies in a component that was moved (bug hunt 2026-12-21). The tools took the body where
the component had not moved: nothing could be picked or cut, and it was exported in the
wrong place.

A  A component active: INSERT > Insert Mesh puts the box (20 x 10 x 5) into it.
B  The component stands 30 mm to the right and 20 up: MESH > Plane Cut, the box clicked, the XY
   square, Distance 22 (typed): 2 mm of the box are left, 400 mm3.
C  The component moved 10 further up: the cut opened again in the timeline has its plane at
   32, still on the body: 400 mm3. OK.
D  MESH > Delete Faces, a face clicked: the face is picked and goes.
E  Convert Mesh of a second box in it: the solid stands where the box stood.
"""

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m
from Fission180Tests.gui import replay_e_steps as replay

V = App.Vector
NAME = "box_20x10x5"
state = {}


def move_to(x, y, z):
    """The component moved (its placement, as Move leaves it)."""
    doc = m.doc()
    doc.openTransaction("Move")
    state["part"].Placement = App.Placement(V(x, y, z), App.Rotation())
    doc.commitTransaction()
    doc.recompute()
    h.fit()


def cut():
    return m.steps("MeshPlaneCut")[0]


def box_of(obj):
    from fission180 import mesh

    b = mesh.global_mesh(obj).BoundBox
    return tuple(round(v, 2) for v in (b.XMin, b.XMax, b.ZMin, b.ZMax))


# -- A ----------------------------------------------------------------------------------------
def a_component():
    state["part"] = [o for o in m.doc().Objects if o.TypeId == "App::Part" and o.Label == "Holder"][0]


def a_check():
    body = m.body(NAME)
    h.check("the mesh body is in the active component", body in state["part"].Group, body)
    move_to(30, 0, 20)
    m.mesh_tab()


# -- B ----------------------------------------------------------------------------------------
def b_open():
    h.ribbon("Plane Cut")


def b_body():
    m.click_body(m.body(NAME), V(40, 5, 25))


def b_plane():
    p = m.panel()
    h.check("the box is picked in the 3D view", p.body is not None, p.body)
    h.click(p.squares.point_on("XY", -0.7, -0.7))


def b_distance():
    m.type_field(m.panel().distance, "22")


def b_check():
    h.check("2 mm left: 400 mm3", i.close(m.volume(cut()), 400, 1e-4), m.volume(cut()))
    h.check("where the component stands", box_of(cut()) == (30, 50, 20, 22), box_of(cut()))
    h.task_button("OK")


# -- C ----------------------------------------------------------------------------------------
def c_move():
    h.check("dialog closed", m.panel() is None)
    move_to(30, 0, 30)


def c_edit():
    s.timeline_double_click(cut())


def c_check():
    p = m.panel()
    if h.check("the cut opens again", p is not None and "Plane Cut" in p.title, p):
        z = p.cut_frame().Base.z
        h.check("its plane went with the component", abs(z - 32) < 1e-6, z)
        h.check("no message", p.message.text() == "", p.message.text())
    h.check("the same cut", box_of(cut()) == (30, 50, 30, 32), box_of(cut()))
    h.task_button("OK")


# -- D ----------------------------------------------------------------------------------------
def d_open():
    s.menu("MODIFY", "Delete Faces")


def d_body():
    m.click_body(cut(), V(33, 2, 32))


def d_face():
    h.click(V(33, 2, 32))


def d_check():
    p = m.panel()
    count = len(getattr(p, "picked_faces", []))
    h.check("faces picked under the mouse", count > 0, count)
    step = m.steps("MeshDeleteFaces")
    h.check("and gone from the body", step and m.facets(step[0]) == m.facets(cut()) - count,
            step and (m.facets(step[0]), m.facets(cut()), count))
    h.press(h.QtCore.Qt.Key_Escape)


# -- E ----------------------------------------------------------------------------------------
def e_open():
    h.check("dialog closed", m.panel() is None)
    h.ribbon("Convert Mesh")


def e_body():
    m.click_body(cut(), V(40, 5, 32))


def e_check():
    from fission180 import bodies

    p = m.panel()
    body = p.body
    h.check("in the mesh's component", body in state["part"].Group, body)
    b = bodies.global_shape(body).BoundBox
    got = tuple(round(v, 2) for v in (b.XMin, b.XMax, b.ZMin, b.ZMax))
    h.check("the solid stands where the mesh stood", got == (30, 50, 30, 32), got)
    h.shot("end")
    h.task_button("OK")


h.run(
    "mesh_in_component",
    [i.new_design("MeshInComponent")]
    + replay.new_component("Holder")
    + [a_component]
    + m.insert_file(i.fixture("box_20x10x5.stl"))
    + [a_check, b_open, b_body, b_plane, b_distance, b_check, c_move, c_edit, c_check, d_open,
       d_body, d_face, d_check, e_open, e_body, e_check],
    paced_by="state",
)
