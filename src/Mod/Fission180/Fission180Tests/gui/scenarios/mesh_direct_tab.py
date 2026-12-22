# SPDX-License-Identifier: LGPL-2.1-or-later
"""Direct Edit's contextual ribbon tab and Fusion's triad, on a box 20 x 20 x 10 whose sides are 4
x 4 grids; only real input.

A  Direct Edit: the ribbon shows and selects DIRECT MESH EDITING beside the other tabs.
B  Select Face Groups, a click on the top: 32 faces; Move on the tab: the triad, Free Move with
   its six fields; Z Distance 4, Y Angle 30: 5425.83 mm3 (worked out below); shown, no edit yet.
C  The triad's Z arrow is dragged: Z Distance follows, the body too; 4 typed again; Move Type
   Normal: the arrow; Free Move again; Apply Move: one edit.
D  Clear, a click on the top again, Delete on the tab: two edits, a hole; Finish Direct Editing on
   the tab: one step, the MESH tab is back in front and the contextual tab gone.
E  Ctrl+Z, Ctrl+Y; the step opened again: the tab is back, two edits; Esc: gone, nothing changed.

The volume in B: the turn is about Y through the top's middle (10, 10, 14), so every cut across Y
is the same: (0, 0), (20, 0), (20, 7.5), (10 + 10 c, 14 - 10 s), (10 - 10 c, 14 + 10 s), (0, 7.5)
with c, s of 30 degrees: 271.2917 mm2, over 20 mm: 5425.83 mm3."""

from PySide import QtCore, QtWidgets

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m
from Fission180Tests.gui import meshinspect2_steps as e

V = i.V
NAME = "gbox"
TILTED = 5425.833
state = {}


def body():
    return m.body(NAME)


def step():
    found = m.steps("MeshDirectEdit")
    return found[-1] if found else None


def tab():
    from fission180 import shell

    ribbon = shell.ribbon()
    return ribbon.current_tab(), ribbon.tab_buttons["mesh_direct"].isVisible()


def volume():
    return m.volume(step())


def a_groups():
    m.mesh_tab()
    h.fit()
    h.check("no contextual tab before", tab() == ("mesh", False), tab())
    s.click_browser_row(NAME)
    s.menu("PREPARE", "Generate Face Groups")


def a_ok():
    h.task_button("OK")


def a_open():
    s.click_browser_row(NAME)
    s.menu("MODIFY", "Direct Edit")


def a_tab():
    h.check("DIRECT MESH EDITING shown and in front", tab() == ("mesh_direct", True), tab())
    names = [b.objectName() for b in h.ribbon_buttons()]
    for label in ("Move", "Create_Face_Group", "Erase_And_Fill", "Delete", "Finish_Direct_Editing"):
        h.check("on the tab: %s" % label, "Fission180Big_" + label in names, names)
    e.choose(e.direct_panel(), "filter", "Face Groups")
    m.click_body(step(), V(9, 11, 10))


def b_move():
    p = e.direct_panel()
    h.check("the top picked: 32 faces", len(p.selected) == 32, len(p.selected))
    h.ribbon("Move")


def b_type():
    p = e.direct_panel()
    from fission180 import move_ui

    h.check("the triad", isinstance(p.move_handle, move_ui.Triad), p.move_handle)
    fields = [f.widget.isVisible() for f in p.free_fields.values()]
    h.check("six fields, no Distance", all(fields) and not p.distance.widget.isVisible(), fields)
    m.type_field(p.free_fields["move", 2], "4")
    m.type_field(p.free_fields["turn", 1], "30")


def b_check():
    h.check("moved 4 up and turned 30 about Y", abs(volume() - TILTED) < 0.05, volume())
    h.shot("triad")
    area = e.direct_panel().form
    while area is not None and not isinstance(area, QtWidgets.QScrollArea):
        area = area.parentWidget()
    bar = area.horizontalScrollBar() if area is not None else None
    edge = area.viewport().mapToGlobal(area.viewport().rect().topRight()).x() if area else 0
    past = [w.text() for w in e.direct_panel().form.findChildren(QtWidgets.QPushButton)
            if w.isVisible() and w.mapToGlobal(w.rect().topRight()).x() > edge + 1]
    h.check("every button is inside the panel", area is not None and not past,
            (past, bar and bar.maximum()))
    p = e.direct_panel()
    h.check("not an edit yet", e.edits(p) == 0, e.edits(p))
    h.check("the triad went along", (p.move_handle.center - V(10, 10, 14)).Length < 1e-6,
            p.move_handle.center)
    t = p.move_handle
    tip, middle = t.tip(2), t.center
    h.uncover(tip)
    grab = middle + (tip - middle) * 0.75
    h.drag(h.screen_point(grab), h.screen_point(grab + V(0, 0, 3)), steps=10)


def c_dragged():
    p = e.direct_panel()
    z = p.free_fields["move", 2].value()
    h.check("the Z arrow dragged: Z Distance about 7", 6.0 < z < 8.0, z)
    h.check("the angle stayed", abs(p.free_fields["turn", 1].value() - 30.0) < 1e-9)
    # (each mm up: 20 x 20 cos 30 across the top, more or less the bent walls)
    h.check("the body followed", volume() > TILTED + 500, volume())
    m.type_field(p.free_fields["move", 2], "4")


def c_types():
    h.check("4 typed again", abs(volume() - TILTED) < 0.05, volume())
    p = e.direct_panel()
    e.choose(p, "direction", "Normal")


def c_normal():
    p = e.direct_panel()
    from fission180 import handles3d

    h.check("Normal: one arrow, Distance", isinstance(p.move_handle, handles3d.LinearHandle)
            and p.distance.widget.isVisible())
    h.check("its Distance is 0: as it was", abs(volume() - 4000.0) < 0.01, volume())
    e.choose(p, "direction", "Free Move")


def c_free():
    h.check("Free Move again with its values", abs(volume() - TILTED) < 0.05, volume())
    e.press_button(e.direct_panel(), "apply_move")


def c_applied():
    p = e.direct_panel()
    h.check("one edit", e.edits(p) == 1 and "turned 30 deg" in p.edit_list.item(0).text(),
            e.edits(p))
    h.check("the triad is gone", p.move_handle is None)
    h.check("the same body", abs(volume() - TILTED) < 0.05, volume())
    h.check("the faces stay picked", len(p.selected) == 32, len(p.selected))
    h.ribbon("Delete")


def d_deleted():
    p = e.direct_panel()
    h.check("two edits, one hole", e.edits(p) == 2 and m.analysis(step())["holes"] == 1, e.edits(p))
    h.ribbon("Finish Direct Editing")


def d_done():
    h.check("dialog closed", m.panel() is None)
    h.check("one step", len(m.steps("MeshDirectEdit")) == 1)
    h.check("MESH is back, the contextual tab gone", tab() == ("mesh", False), tab())
    i.undo()


def e_undone():
    h.check("Ctrl+Z: no step", m.steps("MeshDirectEdit") == [] and m.facets(body()) == 192)
    i.redo()


def e_redone():
    h.check("Ctrl+Y: the step", m.facets(body()) == 160, m.facets(body()))
    s.timeline_double_click(step())


def e_again():
    p = e.direct_panel()
    h.check("opened again: two edits", p is not None and e.edits(p) == 2, p and e.edits(p))
    h.check("the tab too", tab() == ("mesh_direct", True), tab())
    h.press(QtCore.Qt.Key_Escape)


def e_end():
    h.check("Esc: closed, nothing changed", m.panel() is None and m.facets(body()) == 160)
    h.check("the tab is gone", tab() == ("mesh", False), tab())
    h.shot("end")


h.run(
    "mesh_direct_tab",
    [i.new_design("MeshDirectTab")]
    + m.insert_file(m.write_stl("gbox.stl", e.grid_box_triangles()))
    + [a_groups, a_ok, a_open, a_tab, b_move, b_type, b_check, c_dragged, c_types, c_normal, c_free,
       c_applied, d_deleted, d_done, e_undone, e_redone, e_again, e_end],
    paced_by="state",
)
