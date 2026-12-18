# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's everyday part, start to finish, with real input through the X server (bug hunt
2026-12-17: the sequence checked end to end, found right; kept so it stays right).

  R, two clicks: a rectangle; D on its top line, 50; D on its left line, 30; MODIFY > Fillet
  on the top right corner, 5, Enter; C, two clicks: a circle; D on it, 8 (a diameter); the
  sketch solves cleanly after every step; Finish Sketch; E, a click in the ring between the
  rectangle and the circle, 10, OK; the sketch opened again from the timeline, a
  double-click on the 30, 40 typed: Finish Sketch, the part is 10 x 50 x 10 bigger; Ctrl+Z
  puts the 30 back, Ctrl+Y the 40; save, close, reopen: the same part, nothing in error.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import arrow_input as arrows
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import x_input as x

V = App.Vector
s = st.s


def sk():
    return s["sk"]


def px(point):
    return h.screen_point(st.g(point))


def click(point):
    x.click(px(point))
    h.settle()


def show(label):
    k = sk()
    geo = []
    for i, g in enumerate(k.Geometry):
        t = g.TypeId.split("::Geom")[-1]
        if hasattr(g, "StartPoint") and hasattr(g, "EndPoint"):
            geo.append("%d %s%s (%.2f,%.2f)-(%.2f,%.2f)" % (
                i, t, "*" if k.getConstruction(i) else "", g.StartPoint.x, g.StartPoint.y,
                g.EndPoint.x, g.EndPoint.y))
        else:
            geo.append("%d %s%s" % (i, t, "*" if k.getConstruction(i) else ""))
    cons = ["%s(%d,%d,%d,%d)%s" % (c.Type, c.First, c.FirstPos, c.Second, c.SecondPos,
                                   ("=%.3f" % c.Value) if c.Type in ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle") else "")
            for c in k.Constraints]
    print("[Fission 180] everyday part: %s: solve=%s conflicting=%s redundant=%s\n  geo=%s\n  cons=%s" % (
        label, k.solve(), k.ConflictingConstraints, k.RedundantConstraints, geo, cons), flush=True)


def esc3():
    st.esc()
    st.esc()
    st.esc()
    Gui.Selection.clearSelection()


def view():
    view = h.view()
    view.viewTop()
    cam = view.getCameraNode()
    cam.height.setValue(115.0)
    cam.position.setValue((0, 0, 100))
    h.view_still()


def rect_key():
    h.press("r")


def rect_1():
    click(V(-20, -10, 0))


def rect_2():
    click(V(20, 15, 0))


def rect_done():
    esc3()
    show("after rectangle")


def dim_key():
    h.press("d")


def dim_top():
    click(V(0, 15, 0))


def dim_place():
    click(V(3, 25, 0))


def dim_type():
    si.type_text("50")


def dim_check():
    show("after first dim")
    esc3()


def dim2_key():
    h.press("d")


def dim2_left():
    k = sk()
    # left line: find it now (the first dimension may have moved things)
    xs = [g for g in si.lines(k)]
    left = min((g for _i, g in xs), key=lambda g: g.StartPoint.x + g.EndPoint.x)
    s["left_mid"] = (left.StartPoint + left.EndPoint) * 0.5
    click(s["left_mid"])


def dim2_place():
    click(s["left_mid"] + V(-10, 2, 0))


def dim2_type():
    si.type_text("30")


def dim2_check():
    show("after second dim")
    esc3()
    st.sketch_ok("two dims")


def fillet_open():
    si.menu_item("MODIFY", "Fillet")


def fillet_corner():
    k = sk()
    # the top-right corner of the rectangle now
    pts = [p for _i, g in si.lines(k) for p in (g.StartPoint, g.EndPoint)]
    corner = max(pts, key=lambda p: p.x + p.y)
    s["corner"] = corner
    click(corner)


def fillet_value():
    st.keys("5\t")


def fillet_ok():
    st.enter()


def fillet_check():
    esc3()
    show("after fillet")
    st.sketch_ok("fillet")


def circle_key():
    h.press("c")


def circle_c():
    click(V(-8, 2, 0))


def circle_r():
    click(V(-3, 2, 0))


def circle_done():
    esc3()
    show("after circle")


def cdim_key():
    h.press("d")


def cdim_pick():
    click(V(-3, 2, 0))


def cdim_place():
    click(V(-12, 10, 0))


def cdim_type():
    si.type_text("8")


def cdim_done():
    esc3()
    show("after circle dim")
    st.sketch_ok("circle dim")


def finish():
    h.ribbon("Finish Sketch")


def extrude():
    h.check("left the sketch", h.in_sketch() is None)
    s["sketch_name"] = sk().Name
    h.press("e")


def extrude_pick():
    # the area right of the crossing line, away from the circle
    click(V(12, 0, 0))


def extrude_ok():
    arrows.type_distance("10")
    h.task_button("OK")


def extrude_check():
    v = h.solid_volume()
    print("[Fission 180] everyday part: volume after extrude %s" % v, flush=True)
    s["v1"] = v


def edit_sketch():
    view_top()
    si.timeline_double_click("Sketch 1")


def edit_open():
    h.check("sketch reopened", h.in_sketch() is not None)
    show("sketch reopened")


def edit_dim():
    k = sk()
    idx = [i for i, c in enumerate(k.Constraints) if c.Type == "Distance" and abs(c.Value - 30) < 1e-6]
    s["dim50"] = idx[0] if idx else None
    h.check("the 30 dimension is there", len(idx) == 1, idx)
    point = si.dimension_label(k, idx[0])
    h.move(h.screen_point(point + V(2, 1, 0)))
    h.move(h.screen_point(point))
    h.double_click(point)


def edit_type():
    from fission180 import sketch_mode

    session = sketch_mode.current()
    h.check("a double-click on the 30 opens the value box", session and session.editor is not None)
    si.type_text("40")


def edit_done():
    show("after 40")
    st.sketch_ok("40")
    h.ribbon("Finish Sketch")


def edit_check():
    v = h.solid_volume()
    print("[Fission 180] everyday part: volume after 40 %s (was %s)" % (v, s["v1"]), flush=True)
    h.check("the part got bigger: 10 x 50 x 10 more", abs(v - s["v1"] - 5000) < 1e-3, (v, s["v1"]))


def undo_edit():
    st.undo()


def undo_check():
    v = h.solid_volume()
    print("[Fission 180] everyday part: volume after undo %s" % v, flush=True)
    h.check("Ctrl+Z after the sketch edit puts the 30 back", abs(v - s["v1"]) < 1e-3, (v, s["v1"]))


def redo_edit():
    st.redo()


def redo_check():
    v = h.solid_volume()
    h.check("Ctrl+Y gives the 40 again", abs(v - s["v1"] - 5000) < 1e-3, (v, s["v1"]))


def save_reopen():
    import os
    import tempfile

    doc = App.ActiveDocument
    path = os.path.join(tempfile.mkdtemp(), "everyday_part.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    App.openDocument(path)
    h.settle()


def reopened():
    doc = App.ActiveDocument
    doc.recompute()
    v = h.solid_volume()
    h.check("reopened: same volume", abs(v - s["v1"] - 5000) < 1e-3, v)
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    h.check("reopened: nothing in error", not bad, bad)


def view_top():
    view = h.view()
    view.viewTop()
    cam = view.getCameraNode()
    cam.height.setValue(115.0)
    cam.position.setValue((0, 0, 100))
    h.view_still()


h.run(
    "sketch_everyday_part",
    st.start_steps("EverydayPart")
    + [
        view,
        rect_key, rect_1, rect_2, rect_done,
        dim_key, dim_top, dim_place, dim_type, dim_check,
        dim2_key, dim2_left, dim2_place, dim2_type, dim2_check,
        fillet_open, fillet_corner, fillet_value, fillet_ok, fillet_check,
        circle_key, circle_c, circle_r, circle_done,
        cdim_key, cdim_pick, cdim_place, cdim_type, cdim_done,
        finish, extrude, extrude_pick, extrude_ok, extrude_check,
        edit_sketch, edit_open, edit_dim, edit_type, edit_done, edit_check,
        undo_edit, undo_check, redo_edit, redo_check,
        save_reopen, reopened,
    ],
    paced_by="state",
)
