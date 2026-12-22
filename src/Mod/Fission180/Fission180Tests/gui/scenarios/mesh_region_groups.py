# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reduce and Remesh on picked face groups, and Display Mesh Face Groups (Shift+F), on a box
20 x 20 x 10 whose sides are 8 x 8 grids (768 triangles, 128 a side); only real input.

A  Insert, Generate Face Groups, OK: six groups, in colours. Shift+F: plain; Shift+F: colours.
B  Reduce with the body picked first: the Face Groups box waits; a click on the top: "1 face
   group", the top lit; Face Count starts at half its faces (64); Tolerance with Preview: the top is
   30 triangles (its rim of 4 x 8 corners stays: 32 - 2), 670 in all, closed, 4000 mm3. OK.
C  Ctrl+Z, Ctrl+Y. Timeline double-click: the same dialog with the face group; a second group
   (the right side) is clicked: "2 face groups"; Cancel: as it was.
D  Remesh the front side only, Uniform, Density 0.5, OK: the other sides keep their shape.
E  Shift+F, colours off: a new step is plain too; saved with the colours off, opened
   with them on: in colours."""

import os

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m
from Fission180Tests.gui import meshinspect2_steps as e

V = i.V
NAME = "gbox"
TOP, RIGHT, FRONT = V(10, 10, 10), V(20, 10, 5), V(10, 0, 5)
state = {}


def body():
    return m.body(NAME)


def step(kind):
    found = m.steps(kind)
    return found[-1] if found else None


def coloured(obj=None):
    return bool((obj or body()).ViewObject.Coloring)


def shift_f():
    h.press(QtCore.Qt.Key_F, QtCore.Qt.ShiftModifier)


def of_group(obj, group):
    return list(obj.FaceGroups).count(group)


def areas(obj):
    """{face group: its area}."""
    found = {}
    for facet, group in zip(obj.Mesh.Facets, obj.FaceGroups):
        found[group] = found.get(group, 0.0) + facet.Area
    return found


def group_at(obj, z):
    points, facets = obj.Mesh.Topology
    for n, f in enumerate(facets):
        if all(abs(points[k].z - z) < 1e-4 for k in f):
            return obj.FaceGroups[n]
    return None


def a_groups():
    m.mesh_tab()
    h.fit()
    s.click_browser_row(NAME)
    s.menu("PREPARE", "Generate Face Groups")


def a_ok():
    h.task_button("OK")


def a_done():
    h.check("768 faces, six face groups", m.facets(body()) == 768 and len(set(body().FaceGroups)) == 6)
    h.check("in colours", coloured())
    shift_f()


def a_plain():
    h.check("Shift+F: plain", not coloured())
    shift_f()


def a_back():
    h.check("Shift+F again: colours", coloured())
    s.click_browser_row(NAME)
    h.ribbon("Reduce")


def b_dialog():
    p = m.panel()
    h.check("Reduce, the Face Groups box waits", p is not None and p.active == "groups", p and p.active)
    m.click_body(body(), TOP)


def b_picked():
    p = m.panel()
    h.check("it is the top", p.groups == [group_at(p.body, 10.0)], p.groups)
    h.check("the top is lit: 128 faces", p.group_marks is not None
            and p.group_marks.faces.numVertices.getNum() == 128)
    h.check("Face Count starts at half its faces", int(p.face_count.value()) == 64, p.face_count.value())
    m.tick(p.preview, True)


def b_preview():
    st = step("MeshReduce")
    h.check("the top to 30 faces, 670 in all", m.facets(st) == 670, m.facets(st))
    h.check("closed, 4000 mm3", m.closed(st) and abs(m.volume(st) - 4000.0) < 0.01, m.volume(st))
    h.check("the marks make place for the preview",
            m.panel().group_marks.faces.numVertices.getNum() == 0)
    h.check("the dialog says so", "128 -> 30" in m.panel().info.text(), m.panel().info.text())
    h.task_button("OK")


def b_done():
    h.check("dialog closed", m.panel() is None)
    h.check("timeline: Reduce 1", m.timeline_title(body()) == "Reduce 1", m.timeline_title(body()))
    h.check("still six face groups, in colours", len(set(body().FaceGroups)) == 6 and coloured())
    i.undo()


def c_undone():
    h.check("Ctrl+Z: 768 faces", m.facets(body()) == 768, m.facets(body()))
    i.redo()


def c_redone():
    h.check("Ctrl+Y: 670 faces", m.facets(body()) == 670, m.facets(body()))
    s.timeline_double_click(step("MeshReduce"))


def c_edit():
    p = m.panel()
    h.check("the dialog has its face group", p is not None and len(p.groups) == 1, p and p.groups)
    m.click_body(body(), RIGHT)


def c_two():
    h.check("two face groups", len(m.panel().groups) == 2, m.panel().groups)
    h.task_button("Cancel")


def c_cancelled():
    h.check("Cancel: one face group, 670 faces",
            len(step("MeshReduce").Groups) == 1 and m.facets(body()) == 670, m.facets(body()))
    s.click_browser_row(NAME)
    h.ribbon("Remesh")


def d_pick():
    m.click_body(body(), FRONT)


def d_values():
    p = m.panel()
    h.check("Remesh: one face group", p.title == "Remesh" and len(p.groups) == 1, p.groups)
    state["front"] = p.groups[0]
    m.choose(p.remesh_type, "Uniform")
    m.set_spin(p.density, 0.5)
    h.task_button("OK")


def d_done():
    b = body()
    h.check("the body is the Remesh step", b.Fission180Type == "MeshRemesh", b.Name)
    before = b.Source
    others = {g: area for g, area in areas(before).items() if g != state["front"]}
    after = areas(b)
    h.check("every other side keeps its area",
            all(abs(after[g] - area) < 1e-2 for g, area in others.items()), (others, after))
    same = [g for g in others if of_group(b, g) == of_group(before, g)]
    # (the four sides along the front are cut where its edges are, into its smaller pieces)
    h.check("the back, which does not touch it, keeps its triangles: 128 of 200 mm2",
            [(of_group(b, g), round(after[g], 1)) for g in same] == [(128, 200.0)], same)
    h.check("the front has its own new faces", of_group(b, state["front"]) > 1000, b.StepInfo)
    h.check("closed, 4000 mm3", m.closed(b) and abs(m.volume(b) - 4000.0) < 0.05, m.volume(b))
    shift_f()


def e_plain():
    h.check("colours off", not coloured())
    s.click_browser_row(NAME)
    s.menu("MODIFY", "Reverse Normal")


def e_ok():
    h.task_button("OK")


def e_new():
    h.check("a new step is plain too", body().Fission180Type == "MeshReverseNormal" and not coloured())
    path = os.path.join(i.OUT, "mesh_region_groups.FCStd")
    App.ActiveDocument.saveAs(path)
    App.closeDocument(App.ActiveDocument.Name)
    from fission180 import mesh_groups_ui

    mesh_groups_ui.show_groups(True)  # (as Shift+F in another design would)
    App.openDocument(path)
    h.fit()


def e_opened():
    h.check("opened with the colours on: in colours", coloured())
    h.check("Remesh kept its face group", list(step("MeshRemesh").Groups) == [state["front"]])
    h.shot("end")


h.run(
    "mesh_region_groups",
    [i.new_design("MeshRegion")]
    + m.insert_file(m.write_stl("gbox.stl", e.grid_box_triangles(n=8)))
    + [a_groups, a_ok, a_done, a_plain, a_back, b_dialog, b_picked, b_preview, b_done, c_undone,
       c_redone, c_edit, c_two, c_cancelled, d_pick, d_values, d_done, e_plain, e_ok, e_new, e_opened],
    paced_by="state",
)
