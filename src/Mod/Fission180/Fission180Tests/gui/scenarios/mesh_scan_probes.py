# SPDX-License-Identifier: LGPL-2.1-or-later
"""MESH tools on a scan (a 44,700-triangle ball of radius 20 with a rough surface, as a 3D
scan is), through the dialogs; only real input. Added in the 2026-12-18 MESH hunt for what
the other scenarios did not drive: Remesh's preview on a big body, Plane Cut's angle handle
dragged, Create Mesh Section Sketch on a scan.

A  Insert Mesh scan.stl: one body, 44,700 triangles, closed.
B  MESH > Remesh, the scan picked in the browser: Preview off at first, nothing computed; Preview
   on: a Remesh step with other faces, closed, the volume within 4 %; Density 0.1: the preview
   follows (fewer faces); Uniform: it follows again; Cancel: no Remesh step, the scan as it was.
C  MESH > Plane Cut, the scan clicked, the XY square: the cut through the middle keeps the half
   below (closed, about half the volume: before 2026-12-18 the cut stayed open here, the plane
   running through a ring of the scan's own points); the X Angle handle's ball dragged: X Angle follows
   (not 0) and the cut tilts (its top no longer flat); Cancel: no Plane Cut step.
D  CREATE > Create Mesh Section Sketch, the scan, the XY square: one closed section line about
   2 pi x 20 long (within 1 %); OK: a sketch "Mesh Section scan"; Ctrl+Z: gone; Ctrl+Y: back.
"""

import math
import os

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m

V = App.Vector
NAME = "scan"
R = 20.0
state = {}


def scan_file():
    """A ball of radius 20 whose points are moved in and out by up to 0.05 mm (a fixed
    pattern: the same file every run)."""
    import Mesh

    ball = Mesh.createSphere(R, 150)
    points, facets = ball.Topology
    rough = []
    for k, p in enumerate(points):
        wobble = 0.05 * math.sin(12.9898 * k) * math.cos(78.233 * k)
        rough.append(p * (1.0 + wobble / R))
    path = os.path.join(i.OUT, "scan.stl")
    Mesh.Mesh((rough, facets)).write(path)
    return path


def scan():
    return m.body(NAME)


def steps(kind):
    return m.steps(kind)


# -- A ----------------------------------------------------------------------------------------
def a_check():
    b = scan()
    h.check("one scan body", b is not None, m.browser_labels())
    h.check("44,700 triangles", m.facets(b) == 44700, m.facets(b))
    h.check("closed", m.closed(b))
    state["volume"] = m.volume(b)
    state["faces"] = m.facets(b)


# -- B ----------------------------------------------------------------------------------------
def b_open():
    m.mesh_tab()
    h.fit()
    s.click_browser_row(NAME)
    s.menu("MODIFY", "Remesh")


def b_preview_on():
    p = m.panel()
    h.check("Remesh dialog", p is not None and p.title == "Remesh", p)
    if p is None:
        return
    h.check("Preview off at first", not p.preview.isChecked())
    st = steps("MeshRemesh")
    h.check("not computed yet: the step holds the scan as it was",
            bool(st) and m.facets(st[0]) == state["faces"], st and m.facets(st[0]))
    m.tick(p.preview, True)


def b_previewed():
    st = steps("MeshRemesh")[0]
    state["remesh_faces"] = m.facets(st)
    h.check("Preview: other faces", m.facets(st) != state["faces"], m.facets(st))
    h.check("Preview: closed", m.closed(st), m.analysis(st))
    # (FreeCAD's remesher moves points up to 0.3 mm in on this ball and its fewer, flatter
    # triangles cut under the curve: 2.7 % less at Density 0.25; open finding of the hunt)
    h.check("Preview: the volume within 4 %",
            abs(m.volume(st) - state["volume"]) <= 0.04 * state["volume"], m.volume(st))
    m.set_spin(m.panel().density, 0.1)


def b_density():
    st = steps("MeshRemesh")[0]
    h.check("Density 0.1: the preview follows (fewer faces)",
            m.facets(st) < state["remesh_faces"], (m.facets(st), state["remesh_faces"]))
    h.check("still closed", m.closed(st))
    state["remesh_faces"] = m.facets(st)
    m.choose(m.panel().remesh_type, "Uniform")


def b_uniform():
    st = steps("MeshRemesh")[0]
    h.check("Uniform: the preview follows", m.facets(st) != state["remesh_faces"], m.facets(st))
    h.check("Uniform: closed", m.closed(st))
    h.task_button("Cancel")


def b_cancelled():
    h.check("dialog closed", m.panel() is None)
    h.check("no Remesh step", not steps("MeshRemesh"), steps("MeshRemesh"))
    h.check("the scan as it was", m.facets(scan()) == state["faces"], m.facets(scan()))


# -- C ----------------------------------------------------------------------------------------
def c_open():
    s.menu("MODIFY", "Plane Cut")


def c_body():
    p = m.panel()
    h.check("Plane Cut dialog", p is not None and p.title == "Plane Cut", p)
    m.click_body(scan(), V(0, 0, R))


def c_plane():
    p = m.panel()
    h.check("the Plane box waits", p is not None and p.active == "plane", p and p.active)
    h.click(p.squares.point_on("XY", 0.9, 0.9))


def c_cut():
    p = m.panel()
    st = steps("MeshPlaneCut")
    h.check("a Plane Cut step", bool(st))
    if not st:
        return
    half = 0.5 * state["volume"]
    h.check("the half below kept", abs(m.volume(st[0]) - half) <= 0.01 * half, m.volume(st[0]))
    h.check("closed", m.closed(st[0]), m.analysis(st[0]))
    top = st[0].Mesh.BoundBox.ZMax
    h.check("cut flat at z = 0", abs(top) < 1e-3, top)
    handle = p.handles.get("x")
    if not h.check("the X Angle handle", handle is not None, list(p.handles)):
        return
    state["angle_before"] = p.angle_x.value()
    ball = handle.center + handle.radius * (
        math.cos(math.radians(handle._value)) * handle.zero
        + math.sin(math.radians(handle._value)) * handle.side
    )
    turned = math.radians(handle._value + 25.0)
    target = handle.center + handle.radius * (
        math.cos(turned) * handle.zero + math.sin(turned) * handle.side
    )
    h.drag(h.screen_point(ball), h.screen_point(target))


def c_turned():
    p = m.panel()
    value = p.angle_x.value()
    h.check("X Angle followed the drag", abs(value - state["angle_before"]) > 5.0,
            (state["angle_before"], value))
    st = steps("MeshPlaneCut")[0]
    top = st.Mesh.BoundBox.ZMax
    h.check("the cut tilted (its top no longer at z = 0)", top > 1.0, top)
    h.check("still closed", m.closed(st))
    h.task_button("Cancel")


def c_cancelled():
    h.check("dialog closed", m.panel() is None)
    h.check("no Plane Cut step", not steps("MeshPlaneCut"), steps("MeshPlaneCut"))


# -- D ----------------------------------------------------------------------------------------
def sketches():
    return [o for o in m.doc().Objects if o.TypeId == "Sketcher::SketchObject"]


def d_open():
    state["sketches"] = len(sketches())
    s.menu("CREATE", "Create Mesh Section Sketch")


def d_body():
    p = m.panel()
    h.check("Create Mesh Section Sketch dialog",
            p is not None and p.title == "Create Mesh Section Sketch", p)
    m.click_body(scan(), V(0, 0, R))


def d_plane():
    p = m.panel()
    h.click(p.squares.point_on("XY", 0.9, 0.9))


def d_section():
    p = m.panel()
    h.check("one section line", p.lines is not None and len(p.lines) == 1, p.lines and len(p.lines))
    if p.lines:
        line = p.lines[0]
        length = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
        closed = math.dist(line[0], line[-1]) < 1e-6
        if not closed:
            length += math.dist(line[0], line[-1])
        want = 2 * math.pi * R
        h.check("about 2 pi x 20 long (within 1 %)", abs(length - want) <= 0.01 * want, length)
    h.task_button("OK")


def d_done():
    h.check("dialog closed", m.panel() is None)
    made = sketches()
    h.check("a new sketch", len(made) == state["sketches"] + 1, [x.Label for x in made])
    h.check("named Mesh Section scan", bool(made) and made[-1].Label == "Mesh Section scan",
            made and made[-1].Label)
    i.undo()


def d_undone():
    h.check("Ctrl+Z: the sketch gone", len(sketches()) == state["sketches"], len(sketches()))
    i.redo()


def d_redone():
    h.check("Ctrl+Y: back", len(sketches()) == state["sketches"] + 1, len(sketches()))
    h.shot("end")


h.run(
    "mesh_scan_probes",
    [i.new_design("MeshScan")]
    + m.insert_file(scan_file())
    + [a_check, b_open, b_preview_on, b_previewed, b_density, b_uniform, b_cancelled]
    + [c_open, c_body, c_plane, c_cut, c_turned, c_cancelled]
    + [d_open, d_body, d_plane, d_section, d_done, d_undone, d_redone],
    paced_by="state",
)
