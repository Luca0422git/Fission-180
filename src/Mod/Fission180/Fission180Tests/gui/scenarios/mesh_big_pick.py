# SPDX-License-Identifier: LGPL-2.1-or-later
"""Picking faces of a big mesh body (a ring of 100,000 triangles) in the MESH tools: a click or a
move looks at the faces near the pointer, not at all of them. The bounds are counts, not
seconds; only real input.

A  Direct Edit: a click paints, a stroke of 14 moves paints on: the mesh is read once, each
   move looks at under a tenth of its faces, no list of every face is ever made, and the
   dialog's Before / After comes from the background check.
B  Selection Window: a box takes faces that face the viewer only. Del, then Remove Last Edit:
   the ring as it was (the very same triangles). Finish.
C  Erase and Fill: a click picks the faces under the brush, the hole they leave is closed.
D  Create Face Group: a click; OK: two groups. Undo twice: the ring again.
"""

import math

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m
from Fission180Tests.gui import meshinspect2_steps as e

V = App.Vector
NAME = "bigring"
state = {}
calls = {"topology": 0, "read": 0, "analyze": 0}


def ring_file():
    import os

    import numpy as np

    u, v = 400, 125
    a, b = np.meshgrid(2 * np.pi * np.arange(u) / u, 2 * np.pi * np.arange(v) / v, indexing="ij")
    r = 15.0 * (1 + 0.02 * np.sin(9 * a) * np.sin(6 * b))
    p = np.stack([(40 + r * np.cos(b)) * np.cos(a), (40 + r * np.cos(b)) * np.sin(a), r * np.sin(b)], -1)
    q = [np.roll(np.roll(p, -x, 0), -y, 1).reshape(-1, 3) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    corners = np.concatenate([np.stack([q[0], q[1], q[2]], 1), np.stack([q[0], q[2], q[3]], 1)])
    rows = np.zeros(len(corners), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rows["v"] = corners
    path = os.path.join(m.OUT, NAME + ".stl")
    with open(path, "wb") as handle:
        handle.write(b"\0" * 80 + np.uint32(len(rows)).tobytes() + rows.tobytes())
    return path


def top(degrees):
    """The point on top of the ring's tube at an angle round it."""
    return V(40 * math.cos(math.radians(degrees)), 40 * math.sin(math.radians(degrees)), 15.0)


def count_calls():
    """Counts what is asked of all the faces from now on."""
    from fission180 import mesh, mesh_near

    for owner, name in ((mesh, "topology"), (mesh_near, "_read"), (mesh, "analyze")):
        real = getattr(owner, name)

        def counted(*args, _real=real, _name=name.strip("_"), **kwargs):
            calls[_name] += 1
            return _real(*args, **kwargs)

        setattr(owner, name, counted)


def looked():
    """Faces looked at since the last question."""
    near = e.direct_panel().work()
    was, state["looked"] = state.get("looked", 0), near.looked
    return near.looked - was


def body():
    return m.body(NAME)


# -- A ----------------------------------------------------------------------------------------
def a_open():
    count_calls()
    m.mesh_tab()
    h.fit()
    state["faces"] = m.facets(body())
    state["undo"] = App.ActiveDocument.UndoCount
    s.click_browser_row(NAME)
    s.menu("MODIFY", "Direct Edit")


def a_brush():
    m.type_field(e.direct_panel().brush, "6")


def a_click():
    h.click(top(-90))


def a_clicked():
    p = e.direct_panel()
    state["click"] = len(p.selected)
    h.check("the click paints faces", 20 < state["click"] < 2000, state["click"])
    near = p.work()
    far = max((V(*c) - top(-90)).Length for c in near.centres(p.selected.array))
    h.check("all of them under the brush", far < 7.0, far)
    seen = looked()
    h.check("a click looks at few of the faces", 0 < seen < 0.2 * state["faces"], seen)


def a_stroke():
    e.drag_screen(top(-90), top(-60), steps=14)


def a_painted():
    p = e.direct_panel()
    h.check("the stroke paints on", len(p.selected) > state["click"] + 20, len(p.selected))
    seen = looked()
    h.check("a move looks at under a tenth of the faces", 0 < seen < 1.6 * state["faces"], seen)
    h.check("the mesh was read once, no list of all its faces", calls["read"] == 1
            and calls["topology"] == 0, calls)
    h.check("Before / After from the background check", calls["analyze"] == 0
            and "100,000" in p.info.text().replace("100000", "100,000"), (calls, p.info.text()))


# -- B ----------------------------------------------------------------------------------------
def b_window():
    p = e.direct_panel()
    e.press_button(p, "clear")
    e.choose(p, "selection", "Window")


def b_box():
    e.drag_box(top(-90), 30)


def b_boxed():
    p = e.direct_panel()
    state["box"] = len(p.selected)
    h.check("the box takes faces", state["box"] > 20, state["box"])
    h.check("only faces facing you", e.facing_all(p, list(p.selected)[:200]))
    state["mesh"] = p.step.Mesh.copy()
    from PySide import QtCore

    e.key(QtCore.Qt.Key_Delete)


def b_deleted():
    p = e.direct_panel()
    h.check("Del took them off", m.facets(p.step) == state["faces"] - state["box"],
            (m.facets(p.step), state["box"]))
    h.check("nothing picked now", len(p.selected) == 0)
    e.press_button(p, "remove_last")


def b_back():
    import numpy as np

    from fission180 import mesh

    p = e.direct_panel()
    now, was = mesh._arrays(p.step.Mesh), mesh._arrays(state.pop("mesh"))
    h.check("Remove Last Edit: the very same triangles",
            np.array_equal(now[0], was[0]) and np.array_equal(now[1], was[1]))
    h.check("still no list of all the faces", calls["topology"] == 0, calls)
    h.task_button("Cancel")


# -- C ----------------------------------------------------------------------------------------
def c_open():
    h.check("Cancel leaves nothing", m.panel() is None and not m.steps("MeshDirectEdit")
            and App.ActiveDocument.UndoCount == state["undo"], App.ActiveDocument.UndoNames)
    from fission180 import mesh_near

    h.check("the picked body's faces are let go", not mesh_near._KEPT)
    calls["read"] = 0
    s.click_browser_row(NAME)
    s.menu("MODIFY", "Erase and Fill")


def c_click():
    h.click(top(-90))


def c_clicked():
    p = m.panel()
    h.check("Erase and Fill picks faces", 0 < len(p.picked_faces) < 5000, len(p.picked_faces))
    h.check("read once, no list of all the faces", calls["read"] == 1 and calls["topology"] == 0,
            calls)
    h.task_button("OK")


def c_done():
    h.check("the gap is closed", body().Fission180Type == "MeshEraseFill" and m.closed(body()),
            body().Name)
    i.undo()


# -- D ----------------------------------------------------------------------------------------
def d_open():
    h.check("Undo: the ring again", m.facets(body()) == state["faces"] and
            App.ActiveDocument.UndoCount == state["undo"], m.facets(body()))
    calls["topology"] = 0  # (the test's own question whether the gap is closed made one)
    s.click_browser_row(NAME)
    s.menu("PREPARE", "Create Face Group")


def d_click():
    h.click(top(-90))


def d_ok():
    h.check("faces picked", len(m.panel().picked_faces) > 0)
    h.task_button("OK")


def d_done():
    h.check("two face groups", len(set(body().FaceGroups)) == 2, len(set(body().FaceGroups)))
    h.check("no list of all the faces", calls["topology"] == 0, calls)
    h.shot("end")
    i.undo()


def d_undone():
    h.check("Undo: the ring as it was", m.facets(body()) == state["faces"]
            and not m.steps("MeshCreateFaceGroup"))


h.run(
    "mesh_big_pick",
    [i.new_design("MeshBigPick")]
    + m.insert_file(ring_file())
    + [a_open, a_brush, a_click, a_clicked, a_stroke, a_painted, b_window, b_box, b_boxed, b_deleted,
       b_back, c_open, c_click, c_clicked, c_done, d_open, d_click, d_ok, d_done, d_undone],
    paced_by="state",
)
