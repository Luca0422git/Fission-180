# SPDX-License-Identifier: LGPL-2.1-or-later
"""A 3D line drawn from a sketch corner follows the corner while the sketch is open (bug hunt
2026-12-17: a dimension moved the corner, the 3D line stayed drawn where the corner had been,
detached from it, until Finish Sketch). Real input only.

The steps of sketch2_3d A (3D lines from the origin) and I (a triangle on the sketch plane,
then a 3D line up from its corner (10, -20), tied to it), then:

  J  top view, D, a click on the corner, a click on an empty spot below: the horizontal
     distance from the origin (10); 4 typed: the corner goes to x = 4, and the 3D line's
     lower end is drawn there at once (its shape, not only its stored point); its upper end
     (not tied) stays; Ctrl+Z: the corner goes back to x = 10 and the 3D line with it
  K  Ctrl+Y: the corner at x = 4 again, and the 3D point's STORED place with it (in the
     same undo step); a click on the sketch line the 3D line is tied to, Delete: the line
     goes, the 3D line's end stays at x = 4 (it jumped back to x = 10, where it was first
     drawn); Ctrl+Z: the line is back, the end at 4; Ctrl+Z: the dimension's step, the end
     at 10 (stored too); Ctrl+Y, Ctrl+Y: the line deleted again, the end at 4
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import sweep_loft_steps as sw

V = App.Vector
s = st.s
TOL = 0.35  # mm: a point placed on a plane between grid lines lands within a pixel


def curves():
    from fission180 import sketch3d

    sk = s.get("sk3d")
    return sketch3d.curves_of(sk) if sk is not None else None


def points():
    from fission180 import sketch3d

    obj = curves()
    return sketch3d.resolved_points(obj, s["sk3d"]) if obj is not None else []


def vnear(p, q, tol=1e-6):
    return all(abs(p[i] - q[i]) <= tol for i in range(3))


def layer():
    from fission180 import sketch3d_ui

    return sketch3d_ui.layer(st.session(), create=False)


def click_global(point):
    """Hover, then click the global point (the sketch lies on XY: sketch = global)."""
    for f in (3.0, 1.5, 0.5, 0.0):
        h.move(h.screen_point(point + V(1.0, 0.6, 0) * f))
    h.view_drawn()
    pos = h.screen_point(point)
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
    QtWidgets.QApplication.processEvents()


def click_manipulator(plane):
    """Click the middle of one of the manipulator's planes."""
    t = st.tool()
    corners = t.manipulator.corners.get(plane) if t is not None else None
    if not corners:
        h.check("the manipulator shows its %s plane" % plane, False)
        return
    mid = V(*[sum(c[i] for c in corners) / 4.0 for i in range(3)])
    click_global(s["sk3d"].getGlobalPlacement().multVec(mid))


# -- setup -------------------------------------------------------------------------------------
def setup_view():
    from fission180 import grid_ui

    s["sk3d"] = s["sk"]
    grid_ui.put("Subdivisions", 10)
    grid_ui.apply_subdivisions()
    h.view().viewIsometric()
    cam = h.view().getCameraNode()
    try:
        cam.height.setValue(90.0)
    except Exception:
        pass
    h.view().getCameraNode().position.setValue(*(V(5, 0, 10) + V(1, -1, 1) * 100))
    QtWidgets.QApplication.processEvents()


def palette_3d():
    h.check("3D Sketch starts off", not st.session() or not layer() or not layer().on)
    si.palette_click("Fission180Palette_sketch3d")


def palette_3d_on():
    h.check("A the palette's 3D Sketch box turned 3D Sketch on", layer() is not None and layer().on)
    h.press("l")


# -- A ----------------------------------------------------------------------------------------
def a_origin():
    h.check("A L runs the 3D Line", st.tool_title() == "3D Line", st.tool_title())
    click_global(V(0, 0, 0))


def a_plane_zx():
    t = st.tool()
    h.check(
        "A the chain starts at the origin",
        t is not None and len(t.chain) == 1 and vnear(t.chain[0][0], (0, 0, 0)),
        t and t.chain,
    )
    h.shot("A-manipulator")
    click_manipulator("ZX")


def a_up():
    h.check("A the ZX plane is the drawing plane", layer().plane == "ZX", layer().plane)
    click_global(V(0, 0, 20))


def a_plane_xy():
    obj = curves()
    h.check(
        "A a 3D line was made", obj is not None and len(obj.Lines) == 2, obj and list(obj.Lines)
    )
    pts = points()
    h.check(
        "A from the origin straight up to 20",
        len(pts) == 2 and vnear(pts[0], (0, 0, 0)) and vnear(pts[1], (0, 0, 20), TOL),
        pts,
    )
    s["top"] = pts[1] if len(pts) > 1 else (0, 0, 20)
    click_manipulator("XY")


def a_along():
    h.check("A the XY plane is the drawing plane again", layer().plane == "XY", layer().plane)
    click_global(V(15, 0, s["top"][2]))


def a_check():
    obj = curves()
    pts = points()
    h.check(
        "A two lines joined at the top point",
        obj is not None and len(obj.Lines) == 4 and list(obj.Lines)[1] == list(obj.Lines)[2],
        obj and list(obj.Lines),
    )
    h.check(
        "A the second line runs 15 along X at that height",
        len(pts) == 3 and vnear(pts[2], (15, 0, s["top"][2]), TOL),
        pts,
    )
    h.check(
        "A the shape: two edges",
        obj is not None and len(obj.Shape.Edges) == 2,
        obj and len(obj.Shape.Edges),
    )
    from fission180 import sketch_companions

    h.check(
        "A the 3D curves belong to the sketch",
        obj is not None and sketch_companions.owner(obj) is s["sk3d"],
    )
    s["end"] = pts[2] if len(pts) > 2 else (15, 0, 20)
    h.shot("A-3d-lines")
    st.esc()


def i_line():
    s["count"] = len(s["sk3d"].Geometry)
    s["n3d"] = len(curves().Lines) if curves() is not None else 0
    h.press("l")


def i_plane():
    h.check("I L runs the 3D Line", st.tool_title() == "3D Line", st.tool_title())
    click_manipulator("XY")


def i_a():
    h.check("I the XY plane is the drawing plane", layer().plane == "XY", layer().plane)
    click_global(V(10, -20, 0))


def i_b():
    click_global(V(30, -20, 0))


def i_c():
    click_global(V(10, -30, 0))


def i_close():
    click_global(V(10, -20, 0))


def i_check():
    import Part

    sk = s["sk3d"]
    new = list(sk.Geometry)[s["count"] :]
    h.check(
        "I three sketch lines on the sketch plane",
        len(new) == 3 and all(g.TypeId == "Part::GeomLineSegment" for g in new),
        [g.TypeId for g in new],
    )
    h.check("I ...and no 3D line", len(curves().Lines) == s["n3d"], list(curves().Lines))
    want = [(V(10, -20, 0), V(30, -20, 0)), (V(30, -20, 0), V(10, -30, 0))]
    want.append((V(10, -30, 0), V(10, -20, 0)))
    h.check(
        "I ...where they were clicked",
        len(new) == 3
        and all(
            (g.StartPoint - a).Length < TOL and (g.EndPoint - b).Length < TOL
            for g, (a, b) in zip(new, want)
        ),
        [(g.StartPoint, g.EndPoint) for g in new],
    )
    first = s["count"]
    joined = 0
    for c in sk.Constraints:
        if c.Type == "Coincident" and min(c.First, c.Second) >= first:
            joined += 1
    h.check("I ...joined end to end (three Coincident)", joined == 3, joined)
    closed = False
    try:
        closed = Part.Wire(Part.__sortEdges__([g.toShape() for g in new])).isClosed()
    except Exception:
        pass
    h.check("I ...a closed triangle", closed)
    t = st.tool()
    h.check("I closed: the next click starts a new chain", t is not None and not t.chain)
    click_global(V(10, -20, 0))


def i_corner():
    t = st.tool()
    tie = t.chain[0][1] if t is not None and t.chain else ""
    h.check("I the new chain starts on the triangle's corner (tied)", tie.startswith("v:"), tie)
    click_manipulator("ZX")


def i_up():
    h.check("I the ZX plane is the drawing plane", layer().plane == "ZX", layer().plane)
    click_global(V(10, -20, 15))


def i_up_check():
    from fission180 import sketch3d

    obj = curves()
    lines = list(obj.Lines) if obj is not None else []
    h.check("I a 3D line was made", len(lines) == s["n3d"] + 2, lines)
    if len(lines) < s["n3d"] + 2:
        st.esc()
        return
    a, b = lines[-2], lines[-1]
    pts = points()
    ties = list(obj.PointTies)
    h.check(
        "I from the triangle's corner 15 up",
        vnear(pts[a], (10, -20, 0), TOL) and vnear(pts[b], (10, -20, 15), TOL),
        (pts[a], pts[b]),
    )
    h.check(
        "I ...tied to the corner",
        a < len(ties) and sketch3d.resolve(s["sk3d"], ties[a]) is not None,
        ties,
    )
    st.esc()


# -- E ----------------------------------------------------------------------------------------


from Fission180Tests.gui import x_input as x


def px(point):
    return h.screen_point(st.g(point))


def j_esc():
    st.esc()
    st.esc()
    Gui.Selection.clearSelection()
    h.view().viewTop()
    h.fit(iso=False)


def j_d():
    s["c0"] = len(s["sk3d"].Constraints)
    h.press("d")


def j_corner():
    x.click(px(V(10, -20, 0)))
    h.settle()


def j_place():
    x.click(px(V(5, -35, 0)))
    h.settle()


def j_type():
    k = s["sk3d"]
    added = [(c.Type, round(c.Value, 6)) for c in k.Constraints[s["c0"]:]]
    h.check("J D on the corner, then an empty spot: its distance from the origin", added == [("DistanceX", 10.0)], added)
    up = [p for p in points() if vnear(p[:2] + (0,), (10, -20, 0), 1e-6) and p[2] > 1]
    s["up"] = up[0][2] if up else 15.0
    si.type_text("4")


def drawn_ends():
    obj = curves()
    return [tuple(round(c, 4) for c in v.Point) for v in obj.Shape.Vertexes] if obj else []


def corner():
    return s["sk3d"].Geometry[s["count"]].StartPoint


def j_check():
    k = s["sk3d"]
    added = [(c.Type, round(c.Value, 6)) for c in k.Constraints[s["c0"]:]]
    h.check("J the dimension is 4 now", added == [("DistanceX", 4.0)], added)
    c = corner()
    h.check("J the corner moved to x = 4", vnear((c.x, c.y, 0), (4, -20, 0), 1e-6), c)
    pts = points()
    h.check("J the tied 3D point follows the corner", any(vnear(p, (4, -20, 0), 1e-6) for p in pts), pts)
    h.check(
        "J ...and the 3D line is drawn from there at once",
        any(vnear(v, (4, -20, 0), 1e-4) for v in drawn_ends()),
        drawn_ends(),
    )
    h.check(
        "J ...its upper end (not tied) stayed",
        any(vnear(v, (10, -20, s["up"]), 0.35) for v in drawn_ends()),
        drawn_ends(),
    )
    st.esc()
    st.undo()


def j_undone():
    c = corner()
    h.check("J Ctrl+Z puts the corner back at x = 10", vnear((c.x, c.y, 0), (10, -20, 0), 1e-6), c)
    h.check(
        "J ...and the 3D line with it",
        any(vnear(v, (10, -20, 0), 1e-4) for v in drawn_ends())
        and not any(vnear(v, (4, -20, 0), 1e-4) for v in drawn_ends()),
        drawn_ends(),
    )


def tied_index():
    obj = curves()
    for i, t in enumerate(obj.PointTies):
        if t.startswith("v:") and t != "v:-1:1":  # (not the point on the origin: tied too)
            return i, t
    return None, ""


def stored():
    obj = curves()
    i, _t = tied_index()
    p = obj.Points[i]
    return (p.x, p.y, p.z)


def k_redo():
    st.redo()


def k_redone():
    c = corner()
    h.check("K Ctrl+Y: the corner at x = 4 again", vnear((c.x, c.y, 0), (4, -20, 0), 1e-6), c)
    h.check("K ...the 3D point's stored place too", vnear(stored(), (4, -20, 0), 1e-6), stored())
    from fission180 import sketch3d

    _i, tie = tied_index()
    geo = sketch3d.geo_index(s["sk3d"], int(tie.split(":")[1]))
    s["tied_geo"] = geo
    g = s["sk3d"].Geometry[geo]
    s["tied_mid"] = (g.StartPoint + g.EndPoint) * 0.5
    s["geo_count"] = s["sk3d"].GeometryCount
    Gui.Selection.clearSelection()
    st.click(s["tied_mid"])


def k_delete():
    sel = Gui.Selection.getSelectionEx()
    names = [n for o in sel for n in o.SubElementNames]
    h.check("K the tied sketch line is selected", "Edge%d" % (s["tied_geo"] + 1) in names, names)
    QtTest.QTest.keyClick(h.gl_widget(), QtCore.Qt.Key_Delete)
    QtWidgets.QApplication.processEvents()


def end_at(where, x):
    h.check("%s: the 3D end is stored at x = %g" % (where, x), vnear(stored(), (x, -20, 0), 1e-6), stored())
    h.check(
        "%s: ...and drawn there" % where,
        any(vnear(v, (x, -20, 0), 1e-4) for v in drawn_ends()),
        drawn_ends(),
    )


def k_deleted():
    h.check("K the line is gone", s["sk3d"].GeometryCount == s["geo_count"] - 1, s["sk3d"].GeometryCount)
    end_at("K after the delete", 4)
    st.undo()


def k_undo1():
    h.check("K Ctrl+Z: the line is back", s["sk3d"].GeometryCount == s["geo_count"], s["sk3d"].GeometryCount)
    end_at("K after Ctrl+Z", 4)
    st.undo()


def k_undo2():
    c = corner()
    h.check("K Ctrl+Z again: the corner at x = 10", vnear((c.x, c.y, 0), (10, -20, 0), 1e-6), c)
    end_at("K after the second Ctrl+Z", 10)
    st.redo()


def k_redo1():
    end_at("K Ctrl+Y", 4)
    st.redo()


def k_redo2():
    h.check("K Ctrl+Y again: the line deleted", s["sk3d"].GeometryCount == s["geo_count"] - 1)
    end_at("K the second Ctrl+Y", 4)


def done():
    h.ribbon("Finish Sketch")


h.run(
    "sketch3d_follow",
    st.start_steps("Sketch3DFollow")
    + [setup_view, palette_3d, palette_3d_on, a_origin, a_plane_zx, a_up, a_plane_xy, a_along, a_check,
       i_line, i_plane, i_a, i_b, i_c, i_close, i_check, i_corner, i_up, i_up_check,
       j_esc, j_d, j_corner, j_place, j_type, j_check, j_undone,
       k_redo, k_redone, k_delete, k_deleted, k_undo1, k_undo2, k_redo1, k_redo2, done],
    paced_by="state",
)
