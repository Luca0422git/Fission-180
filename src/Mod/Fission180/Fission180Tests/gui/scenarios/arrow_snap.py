# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dragged arrow snaps to edges, corners, sketch points and faces in Press Pull, Shell, Offset
Plane and Extrude, and a click sends a pulled face level with what was clicked (drag_snap.py;
gaps G-18, G-19). Only real input; looks are taken while the button is still down.

A plate 50 x 30 x 10 (x 10..60) with a tower 10 x 30 up to z 40 at its left, and a shown sketch
with one line, at y -5, from (70, z 5) to (70, z 25).

P1  Q on the plate's top, the arrow dragged onto the tower's top EDGE (x 10): 30 exactly, the
    edge is marked, the dialog says it. Dragged on to the sketch line's top end: 15 exactly.
    Onto the middle of nothing (empty space): free again.
P2  Clicking the tower's top face now sends the face level with it: 30, still one picked face.
    OK: 60 x 30 x 40 = 72000. One undo: 27000 again.
P3  Q on the plate's top, nothing dragged: a click on the tower's top ADDS it (two faces).
    Then dragged, Ctrl+click on it drops it again (no snap).
O1  Offset Plane on the plate's top, dragged onto the sketch point: 15 exactly (z 25). OK.
S1  Shell without the tower's top, the inside arrow dragged onto a sketch point 3 mm in from
    the rim: 3 exactly.
E1  E on a square on the plate, dragged onto the tower's top edge: 30; onto the sketch point: 15.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import arrow_input as a
from Fission180Tests.gui import extrudeface_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import inspect_steps as ins

V = App.Vector
s = {}
PARTS = 27000.0
PLATE_TOP = V(45, 8, 10)
TOWER_TOP = V(5, 15, 40)
TOWER_EDGE = V(10, 15, 40)
POINT = V(70, -5, 25)


def pp():
    from fission180 import presspull_ui

    p = presspull_ui.PressPullPanel.last
    return p if p is not None and not p._closed else None


def shell():
    from fission180 import shell_ui

    p = shell_ui.ShellPanel.last
    return p if p is not None and not p._closed else None


def value_sketch(name, points):
    """A shown sketch in the plane y = -5 (x to the right, z up) with a line through `points`."""
    import Part

    sk = x.doc().addObject("Sketcher::SketchObject", name)
    sk.Placement = App.Placement(V(0, -5, 0), App.Rotation(V(1, 0, 0), 90))
    for (x0, z0), (x1, z1) in zip(points, points[1:]):
        sk.addGeometry(Part.LineSegment(V(x0, z0, 0), V(x1, z1, 0)), False)
    x.doc().recompute()
    return sk


def make_sketch():
    value_sketch("Ruler", [(70, 5), (70, 25)])
    h.fit()


def drag(key, handle, end, look):
    """Drag `handle` to the 3D point (or pixel) `end`; look() is kept while held."""
    if not h.check("%s an arrow to drag" % key, handle is not None):
        return
    held = s[key] = []
    start = h.screen_point(a.head_point(handle))
    end = end if isinstance(end, QtCore.QPoint) else h.screen_point(end)

    def sample(_index):
        got = look()
        if got is not None:
            held.append(dict(got, marks=len(x.snap_marks())))

    s[key + "_drag"] = moving = a.HeldDrag(start, end, moves=30, every_ms=20, sample=sample)
    moving.run()


def was(key, value, words):
    drag_ = s.get(key + "_drag")
    h.check(
        "%s the drag ran" % key,
        drag_ is not None and drag_.done and drag_.pressed_on == "3D view",
        drag_ and (drag_.error, drag_.pressed_on),
    )
    last = s.get(key, [])[-1:] or [None]
    last = last[0]
    if not h.check("%s looked while held" % key, last is not None):
        return
    h.check("%s held there: %g exactly" % (key, value), last["value"] == value, last)
    h.check("%s the dialog says so" % key, words in last["says"], last)
    h.check("%s what it is on is marked" % key, last["marks"] == 1, last)
    h.check("%s let go: no mark" % key, not x.snap_marks())


# -- Press Pull ---------------------------------------------------------------------------------
def start_q():
    h.click_empty()
    h.fit()
    h.press("q")


def pick_top():
    h.click(PLATE_TOP)


def look_pp():
    p = pp()
    return p and {"value": p.field.value(), "says": p.message.text(), "error": p.error}


def p1_edge():
    h.check("P1 one face picked", pp() is not None and len(pp().names) == 1, pp() and pp().names)
    drag("P1", pp().dragger, TOWER_EDGE, look_pp)


def p1_edge_checks():
    was("P1", 30.0, "Up to the edge: 30 mm")
    p = pp()
    h.check("P1 let go: 30 stays", p.field.value() == 30.0, p.field.value())
    h.check("P1 the arrow stands there", x.near(p.dragger.distance(), 30.0), p.dragger.distance())
    h.check("P1 the part follows", x.near(x.total(), 72000.0), x.total())
    h.shot("P1")


def p1_point():
    h.fit()
    drag("P1b", pp().dragger, POINT, look_pp)


def p1_point_checks():
    was("P1b", 15.0, "Up to the sketch point: 15 mm")
    h.check("P1b let go: 15 stays", pp().field.value() == 15.0, pp().field.value())


def p1_free():
    h.fit()
    head = h.screen_point(a.head_point(pp().dragger))
    drag("P1c", pp().dragger, QtCore.QPoint(head.x() + 3, head.y() - 45), look_pp)


def p1_free_checks():
    last = (s.get("P1c") or [{}])[-1]
    h.check("P1c over nothing: no mark, no words", last.get("marks") == 0 and not last["says"], last)
    value = pp().field.value()
    h.check("P1c a free drag: two decimals", value == round(value, 2) and value > 15.5, value)


def p2_click():
    h.fit()
    h.click(TOWER_TOP)


def p2_checks():
    p = pp()
    h.check("P2 a click sends it level: 30", p.field.value() == 30.0, p.field.value())
    h.check("P2 still one face", len(p.names) == 1, p.names)
    h.check("P2 the dialog says so", "Up to the face: 30 mm" in p.message.text(), p.message.text())
    h.check("P2 the arrow stands there", x.near(p.dragger.distance(), 30.0), p.dragger.distance())
    h.task_button("OK")


def p2_done():
    h.check("P2 60 x 30 x 40", x.near(x.total(), 72000.0), x.total())
    h.check("P2 no mark left", not x.snap_marks())
    h.press("z", QtCore.Qt.ControlModifier)


def p2_undone():
    h.check("P2 one undo takes it back", x.near(x.total(), PARTS), x.total())


def p3_add():
    h.click(TOWER_TOP)


def p3_added():
    p = pp()
    h.check("P3 nothing dragged: a click adds the face", len(p.names) == 2, p.names)
    head = h.screen_point(a.head_point(p.dragger))
    drag("P3", p.dragger, QtCore.QPoint(head.x() + 3, head.y() - 30), look_pp)


def p3_ctrl():
    p = pp()
    s["p3"] = p.field.value()
    h.check("P3 dragged", s["p3"] > 0.5, s["p3"])
    h.fit()
    top = App.Vector(5, 15, 40 + s["p3"])  # the tower's top moved with it
    h.click(top, QtCore.Qt.ControlModifier)


def p3_checks():
    p = pp()
    h.check("P3 Ctrl+click drops it", len(p.names) == 1, p.names)
    h.check("P3 and snaps to nothing", p.field.value() == s["p3"], p.field.value())
    h.press(QtCore.Qt.Key_Escape)


def p3_done():
    h.check("P3 Esc: nothing made", pp() is None and x.near(x.total(), PARTS), x.total())


# -- Offset Plane -------------------------------------------------------------------------------
def o1_open():
    h.click_empty()
    h.fit()
    ins.menu("CONSTRUCT", "Offset Plane")


def o1_pick():
    h.click(PLATE_TOP)


def look_plane():
    p = ins.construct_panel()
    return p and {"value": p.values["distance"], "says": p.message.text()}


def o1_drag():
    p = ins.construct_panel()
    drag("O1", p and p.handle, POINT, look_plane)


def o1_checks():
    was("O1", 15.0, "Up to the sketch point: 15 mm")
    h.shot("O1")
    h.task_button("OK")


def o1_done():
    planes = ins.datums()
    z = planes[-1].getGlobalPlacement().Base.z if planes else None
    h.check("O1 the plane is at z 25", z is not None and x.near(z, 25.0), z)
    for plane in planes:
        plane.ViewObject.Visibility = False


# -- Shell --------------------------------------------------------------------------------------
def s1_open():
    h.click_empty()
    h.fit()
    ins.menu("MODIFY", "Shell")


def s1_pick():
    h.click(TOWER_TOP)


def s1_point():
    """A sketch point 3 mm in along the arrow, drawn 6 mm above the rim (clear of the part)."""
    p = shell()
    if not h.check("S1 Shell's arrow", p is not None and p.arrows, p and len(p.arrows)):
        return
    arrow = p.arrows[0][0]
    at = arrow.origin + arrow.direction * 3.0
    s["s1_at"] = V(at.x, at.y, 46.0)
    import Part

    sk = x.doc().addObject("Sketcher::SketchObject", "Depth")
    sk.Placement = App.Placement(V(at.x, at.y, 0), App.Rotation(V(1, 0, 0), 90))
    sk.addGeometry(Part.LineSegment(V(0, 46, 0), V(0, 50, 0)), False)
    sk.recompute()
    h.fit()


def look_shell():
    p = shell()
    return p and {"value": p.options["inside"], "says": p.message.text()}


def s1_drag():
    p = shell()
    drag("S1", p.arrows[0][0], s["s1_at"], look_shell)


def s1_checks():
    was("S1", 3.0, "Up to the sketch point: 3 mm")
    p = shell()
    h.check("S1 let go: 3 stays", p.options["inside"] == 3.0, p.options["inside"])
    h.shot("S1")
    h.press(QtCore.Qt.Key_Escape)


# -- Extrude ------------------------------------------------------------------------------------
def look_e():
    p = x.panel()
    return p and {"value": p.distance.value(), "says": p.info.text()}


def e1_edge():
    p = x.panel()
    h.check("E1 Extrude on the square", p is not None and len(p.profiles) == 1)
    h.fit()
    drag("E1", p and p.dragger, TOWER_EDGE, look_e)


def e1_edge_checks():
    was("E1", 30.0, "Up to the edge: 30 mm")
    h.fit()
    drag("E1b", x.panel().dragger, POINT, look_e)


def e1_checks():
    was("E1b", 15.0, "Up to the sketch point: 15 mm")
    h.check("E1b let go: 15 stays", x.panel().distance.value() == 15.0, x.panel().distance.value())
    h.task_button("OK")


def e1_done():
    h.check("E1 a boss 10 x 10 x 15", x.near(x.total(), PARTS + 1500.0), x.total())
    h.check("E1 no dialog, no mark", not Gui.Control.activeDialog() and not x.snap_marks())


h.run(
    "arrow_snap",
    [
        x.new_design("ArrowSnap"),
        *x.xy_block("plate", (10, 0, 60, 30), 10, 15000.0),
        *x.xy_block("tower", (0, 0, 10, 30), 40, PARTS),
        make_sketch,
        start_q,
        pick_top,
        p1_edge,
        p1_edge_checks,
        p1_point,
        p1_point_checks,
        p1_free,
        p1_free_checks,
        p2_click,
        p2_checks,
        p2_done,
        p2_undone,
        start_q,
        pick_top,
        p3_add,
        p3_added,
        p3_ctrl,
        p3_checks,
        p3_done,
        o1_open,
        o1_pick,
        o1_drag,
        o1_checks,
        o1_done,
        s1_open,
        s1_pick,
        s1_point,
        s1_drag,
        s1_checks,
        *x.face_sketch("square", V(50, 26, 10), (30, 10, 40, 20)),
        x.press_e("e1_e"),
        e1_edge,
        e1_edge_checks,
        e1_checks,
        e1_done,
    ],
    paced_by="state",
)
