# SPDX-License-Identifier: LGPL-2.1-or-later
"""The MESH tools used carelessly (bug hunt 2026-12-21); only real input.

A  INSERT > Insert Mesh with an STL that was cut short (a download that broke off): the whole
   triangles in it come in and the dialog says the file is cut short; Esc: nothing stays.
B  An STL of two boxes 0.02 and 0.01 big (made in metres): the dialog says it is very small;
   Unit Type Meter: 40 mm long and the hint is gone. OK.
C  Every tool that takes one body, opened, the body clicked, Preview ticked, then Esc: no step
   stays, the body is shown and as it was.
D  Convert Mesh of the two boxes in one file: a valid solid of two parts, no message; OK, then
   Ctrl+Z.
E  Plane Cut > Split Body, OK; the step suppressed in the timeline: the browser lists the body
   once (no empty halves); unsuppressed: both halves again.
F  Insert Mesh edited after that to Unit Type Centimeter: the plane now lies off the small
   body, the browser lists it once and whole; Ctrl+Z: both halves again.
G  Ctrl+Z back to the whole body; MESH > MODIFY > Scale Mesh, the body clicked, Scale Factor 2:
   twice as long, 24000 mm3; Non Uniform with X Scale 0.5: 1500 mm3. OK; "Scale 1" in the
   timeline.
H  SOLID > Move/Copy, the mesh body clicked: the mesh body's own Move/Copy, the body in it; Esc. The body
   selected, then SOLID > MODIFY > Scale: the Scale Mesh dialog, with the body in it; Esc.
"""

import os
import struct

from PySide import QtCore

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m
from Fission180Tests.gui import timeline_input as tl

NAME = "two_boxes"
state = {}


def broken_off_stl():
    path = os.path.join(m.OUT, "broken_off.stl")
    tris = m.box_triangles()
    data = b"\0" * 80 + struct.pack("<I", 5000)
    for t in tris:
        data += struct.pack("<3f", 0, 0, 0) + b"".join(struct.pack("<3f", *p) for p in t) + b"\0\0"
    with open(path, "wb") as handle:
        handle.write(data[:-20])
    return path


def two_boxes_stl():
    """Boxes of 20 x 10 x 10 and 10 x 10 x 10 mm, in metres, 40 mm long together."""
    tris = m.box_triangles(0, 0, 0, 0.02, 0.01, 0.01) + m.box_triangles(0.03, 0, 0, 0.04, 0.01, 0.01)
    return m.write_stl(NAME + ".stl", tris)


def body():
    return m.body(NAME)


def shown_volumes():
    return sorted(round(m.volume(b)) for b in m.bodies() if m.shown(b))


def rows():
    return [x for x in m.browser_labels() if x.startswith(NAME)]


# -- A ----------------------------------------------------------------------------------------
def a_open():
    i.use_file(broken_off_stl())
    h.ribbon("Insert Mesh")


def a_check():
    p = m.panel()
    if not h.check("a cut short STL opens the dialog", p is not None and p.title == "Insert Mesh", p):
        return
    h.check("it says so", "cut short" in p.info.text() and "11 triangles" in p.info.text(),
            p.info.text())
    h.press(QtCore.Qt.Key_Escape)


def a_gone():
    h.check("Esc: no dialog", m.panel() is None)
    h.check("no mesh body stays", not m.mesh_objects(), m.mesh_objects())


# -- B ----------------------------------------------------------------------------------------
def b_open():
    i.use_file(two_boxes_stl())
    h.ribbon("Insert Mesh")


def b_small():
    p = m.panel()
    h.check("a tiny mesh: the Unit Type is asked about", "very small" in p.info.text(), p.info.text())
    m.choose(p.unit, "Meter")


def b_meter():
    p = m.panel()
    box = body().Mesh.BoundBox
    h.check("in metres: 40 mm long", abs(box.XLength - 40) < 1e-3, box.XLength)
    h.check("no hint any more", "very" not in p.info.text(), p.info.text())
    h.task_button("OK")
    i.no_file()


def b_fit():
    m.mesh_tab()
    h.fit()


# -- C ----------------------------------------------------------------------------------------
def top():
    return m.V(10, 5, 10)


MENUS = {"Make Closed Mesh": "MODIFY", "Smooth": "MODIFY", "Shell": "MODIFY",
         "Scale Mesh": "MODIFY",
         "Reverse Normal": "MODIFY", "Separate": "MODIFY"}


def careless(label, title=None):
    title = title or label

    def open_():
        state["names"] = sorted(o.Name for o in m.doc().Objects)
        group = MENUS.get(label)
        if group:
            s.menu(group, label)
        else:
            h.ribbon(label)

    def click():
        p = m.panel()
        if h.check("%s opens" % label, p is not None and p.title == title, p and p.title):
            m.click_body(body(), top())

    def preview():
        p = m.panel()
        if p is not None and p.preview is not None:
            m.tick(p.preview, True)

    def escape():
        h.press(QtCore.Qt.Key_Escape)

    def after():
        if m.panel() is not None:  # (Esc in a field only leaves the field)
            h.press(QtCore.Qt.Key_Escape)

    def check():
        h.check("%s: Esc closes it" % label, m.panel() is None, m.panel())
        names = sorted(o.Name for o in m.doc().Objects)
        h.check("%s: nothing stays" % label, names == state["names"], names)
        h.check("%s: the body is shown, as it was" % label, shown_volumes() == [3000], shown_volumes())

    steps = [open_, click, preview, escape, after, check]
    for fn in steps:
        fn.__name__ = "c_%s_%s" % (label.lower().replace(" ", "_"), fn.__name__)
    return steps


# -- D ----------------------------------------------------------------------------------------
def d_open():
    h.ribbon("Convert Mesh")


def d_click():
    m.click_body(body(), top())


def d_check():
    p = m.panel()
    step = p.step if p is not None else None
    shape = step.Shape if step is not None else None
    ok = shape is not None and shape.isValid() and len(shape.Solids) == 2
    h.check("Convert Mesh of two parts: valid, two solids, 3000 mm3",
            ok and i.close(shape.Volume, 3000, 1e-4), shape and (shape.isValid(), shape.Volume))
    h.check("no message", p is not None and p.message.text() == "", p and p.message.text())
    h.task_button("OK")


def d_ok():
    h.check("dialog closed", m.panel() is None)
    i.undo()


def d_undone():
    h.check("Ctrl+Z: the mesh body is back", shown_volumes() == [3000], shown_volumes())


# -- E ----------------------------------------------------------------------------------------
def e_open():
    h.ribbon("Plane Cut")


def e_body():
    m.click_body(body(), top())


def e_plane():
    p = m.panel()
    h.click(p.squares.point_on("XY", -0.7, -0.7))


def e_values():
    p = m.panel()
    m.choose(p.cut_type, "Split Body")
    m.type_field(p.distance, "4")


def e_ok():
    h.task_button("OK")


def e_check():
    h.check("two halves", shown_volumes() == [1200, 1800], shown_volumes())
    h.check("two rows", len(rows()) == 2, rows())


def e_suppress():
    tl.menu(s.timeline_title_of(m.steps("MeshPlaneCut")[0]), "Suppress Features")


def e_suppressed():
    h.check("suppressed: the whole body", shown_volumes() == [3000], shown_volumes())
    h.check("one row in the browser", len(rows()) == 1, rows())


def e_unsuppress():
    tl.menu(s.timeline_title_of(m.steps("MeshPlaneCut")[0]), "Unsuppress Features")


def e_unsuppressed():
    h.check("unsuppressed: the halves again", shown_volumes() == [1200, 1800], shown_volumes())
    h.check("two rows again", len(rows()) == 2, rows())


# -- F ----------------------------------------------------------------------------------------
def f_edit():
    s.timeline_double_click([o for o in m.mesh_objects() if o.TypeId == "Mesh::Feature"][0])


def f_unit():
    p = m.panel()
    if h.check("Insert Mesh opens again", p is not None and "Insert Mesh" in p.title, p and p.title):
        m.choose(p.unit, "Centimeter")


def f_ok():
    h.task_button("OK")


def f_check():
    vols = sorted(round(m.volume(b), 4) for b in m.bodies() if m.shown(b))
    h.check("the plane misses the small body: it stays whole", vols == [0.003], vols)
    h.check("one row", len(rows()) == 1, rows())
    i.undo()


def f_undone():
    h.check("Ctrl+Z: the halves again", shown_volumes() == [1200, 1800], shown_volumes())
    h.check("both rows", len(rows()) == 2, rows())
    i.undo()  # (the suppressing and unsuppressing: two undo steps, then the cut)


def g_undo_again():
    i.undo()


def g_undo_cut():
    if m.steps("MeshPlaneCut"):
        i.undo()


def g_open():
    h.check("the whole body again", shown_volumes() == [3000], shown_volumes())
    s.menu("MODIFY", "Scale Mesh")


def g_click():
    m.click_body(body(), top())


def g_factor():
    p = m.panel()
    m.set_spin(p.factor, 2.0)


def g_check():
    h.check("twice as big: 24000 mm3", shown_volumes() == [24000], shown_volumes())
    p = m.panel()
    m.choose(p.scale_type, "Non Uniform")
    m.set_spin(p.each[0], 0.5)


def g_check_x():
    h.check("half as long: 1500 mm3", shown_volumes() == [1500], shown_volumes())
    h.shot("scale")
    h.task_button("OK")


def g_done():
    step = m.steps("MeshScale")
    h.check("a step of its own", step and m.timeline_title(step[0]) == "Scale 1",
            step and m.timeline_title(step[0]))
    h.shot("end")


# -- H ----------------------------------------------------------------------------------------
def h_move():
    i.ribbon_tab("SOLID")
    s.menu("MODIFY", "Move/Copy")


def h_click():
    m.click_body(body(), m.V(12, 5, 10))


def h_said():
    h.wait_for(lambda: type(m.panel()).__name__ == "MeshMovePanel", "the mesh body's Move/Copy")
    h.check("Move/Copy takes the mesh body", m.panel() is not None and m.panel().body is not None)
    h.press(QtCore.Qt.Key_Escape)


def h_select():
    m.click_body(body(), m.V(12, 5, 10))


def h_scale():
    s.menu("MODIFY", "Scale")


def h_scaled():
    p = m.panel()
    ok = p is not None and p.title == "Scale Mesh" and p.body is not None
    h.check("Scale with a mesh body selected: Scale Mesh", ok, p and p.title)
    h.press(QtCore.Qt.Key_Escape)


def h_end():
    h.check("closed", m.panel() is None, m.panel())
    h.check("one Scale step still", len(m.steps("MeshScale")) == 1, m.steps("MeshScale"))


TOOLS = ["Repair", "Make Closed Mesh", "Remesh", "Reduce", "Smooth", "Scale Mesh", "Shell", "Reverse Normal",
         "Separate", "Generate Face Groups", "Plane Cut"]

h.run(
    "mesh_careless",
    [i.new_design("MeshCareless"), a_open, a_check, a_gone, b_open, b_small, b_meter, b_fit]
    + [fn for t in TOOLS for fn in careless(t, "Repair" if t == "Make Closed Mesh" else None)]
    + [d_open, d_click, d_check, d_ok, d_undone, e_open, e_body, e_plane, e_values, e_ok, e_check,
       e_suppress, e_suppressed, e_unsuppress, e_unsuppressed, f_edit, f_unit, f_ok, f_check,
       f_undone, g_undo_again, g_undo_cut, g_open, g_click, g_factor, g_check, g_check_x, g_done,
       h_move, h_click, h_said, h_select, h_scale, h_scaled, h_end],
    paced_by="state",
)
