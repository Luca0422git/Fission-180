# SPDX-License-Identifier: LGPL-2.1-or-later
"""Include 3D Geometry, second round: work points and axes, one included curve deleted, Break
Link, a sketch edited from the timeline (Luca's rule of 2026-12-17: every gap gets fixed).
Real clicks, keys and the right-click menu.

Block A (its own body): 40 x 30, 10 high, a sketch "OnTop" on its top face with a circle,
extruded 8 up ("Boss"); a construction point at (50, 0, 30) and a construction axis along X
through (20, 50, 40) in A's body (both clear of the faces clicked). Block B (a body of its own): 20 x 20, 25 high (x 60..80,
y 10..30).

  A  a sketch on XY; CREATE > Include 3D Geometry: a click on A's front face (4 edges), on
     B's top face (4 edges), on the construction point (a point at its place), on the axis
     (a line along it, across A's body); Esc
  B  3D Sketch, L: from A's front face's top right corner (40, 0, 10) to B's top front left
     corner (60, 10, 25), tied to both; Esc
  C  a click on A's front face's left upright edge selects that included curve; Delete:
     only it goes (A's face keeps 3 edges, linked one by one; the 3D line stays tied);
     Ctrl+Z: back; Ctrl+Y: gone again
  D  a right-click on B's top front edge: the menu offers Break Link: it becomes a 3D line
     of the sketch (B's other 3 edges stay included; the 3D line's end there, if it was tied
     to that edge, is now free and shared with the new line); Ctrl+Z, Ctrl+Y
  E  Finish Sketch; B made 30 high: its included edges follow, the broken line stays at 25;
     A made 16 high: A's edges follow, and the 3D line's end with them; the construction
     point moved: the included point follows
  F  "OnTop" edited again (the browser): only Block A shows (the Boss uses the sketch); a
     click on A's front face with Include 3D Geometry: included from Block A, not refused
  G  save, close, reopen: everything is there and still follows
  H  the sketch again: P on B's top face (4 flat projected curves); a click on the projected
     front edge and Delete: only it goes, the face's other 3 stay; a right-click on the
     projected right edge > Break Link: it is the sketch's own line where it was; Ctrl+Z
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import text_input as ti

V = App.Vector
s = st.s
EXACT = 1e-6


def doc():
    return App.ActiveDocument


def included(sk=None):
    from fission180 import sketch_include3d

    sk = sk or s.get("sk")
    return sketch_include3d.curves_of(sk) if sk is not None else None


def curves3d():
    from fission180 import sketch3d

    return sketch3d.curves_of(s["sk"])


def layer():
    from fission180 import sketch3d_ui

    session = st.session()
    return sketch3d_ui.layer(session, create=False) if session is not None else None


def edges_where(obj, test):
    return [e for e in obj.Shape.Edges if all(test(v.Point) for v in e.Vertexes)] if obj else []


def near(a, b, tol=EXACT):
    return (V(*a) - V(*b)).Length <= tol


def click_point(point, button=QtCore.Qt.LeftButton):
    """Come to the global point as a hand does, then click it."""
    h.uncover(point)
    for f in (3.0, 1.5, 0.5, 0.0):
        h.move(h.screen_point(point + V(1.0, 0.6, 0) * f))
    h.view_drawn()
    QtTest.QTest.mouseClick(h.gl_widget(), button, QtCore.Qt.NoModifier, h.screen_point(point))
    QtWidgets.QApplication.processEvents()


def selected_kept():
    from fission180 import sketch_curve_picks

    return [(o.Name, n) for o, n in sketch_curve_picks.selected_of(s["sk"])]


# -- setup --------------------------------------------------------------------------------------
def _block(d, name, x0, y0, x1, y1, height):
    body = d.addObject("PartDesign::Body", name + "Body")
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    sk = body.newObject("Sketcher::SketchObject", name + "Sketch")
    sk.AttachmentSupport = [(plane, "")]
    sk.MapMode = "FlatFace"
    h.draw_rectangle(sk, x0, y0, x1, y1)
    pad = body.newObject("PartDesign::Pad", name)
    pad.Profile = sk
    pad.Length = height
    d.recompute()
    sk.Visibility = False
    return body, pad


def setup():
    from fission180 import components

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("Sketch3DIncludeEdit")
    body_a, s["a"] = _block(d, "BlockA", 0, 0, 40, 30, 10.0)
    _body_b, s["b"] = _block(d, "BlockB", 60, 10, 80, 30, 25.0)
    top = [
        "Face%d" % (i + 1)
        for i, f in enumerate(s["a"].Shape.Faces)
        if all(abs(v.Point.z - 10) < 1e-6 for v in f.Vertexes)
    ][0]
    on_top = body_a.newObject("Sketcher::SketchObject", "OnTop")
    on_top.AttachmentSupport = [(s["a"], top)]
    on_top.MapMode = "FlatFace"
    d.recompute()
    centre = on_top.getGlobalPlacement().inverse().multVec(V(20, 15, 10))
    on_top.addGeometry(Part.Circle(V(centre.x, centre.y, 0), V(0, 0, 1), 5))
    boss = body_a.newObject("PartDesign::Pad", "Boss")
    boss.Profile = on_top
    boss.Length = 8
    d.recompute()
    on_top.Visibility = False
    s["on_top"] = on_top
    s["boss"] = boss
    point = body_a.newObject("PartDesign::Point", "WorkPoint")
    point.MapMode = "Deactivated"
    point.Placement = App.Placement(V(50, 0, 30), App.Rotation())
    axis = body_a.newObject("PartDesign::Line", "WorkAxis")
    axis.MapMode = "Deactivated"
    axis.Placement = App.Placement(V(20, 50, 40), App.Rotation(V(0, 1, 0), 90))
    body_a.Tip = boss
    s["point"], s["axis"] = point, axis
    components.activate_body(body_a)
    d.recompute()
    h.fit()


def create_sketch():
    h.ribbon("Create Sketch")


def pick_xy():
    pl.click_square("XY_Plane")


def include_start():
    sk = h.in_sketch()
    s["sk"] = sk
    h.check("A a sketch is open", sk is not None)
    s["ext"] = len(sk.ExternalGeo) if sk is not None else 0
    h.fit()
    si.menu_item("CREATE", "Include 3D Geometry")


def a_front():
    h.click(V(20, 0, 5))


def a_b_top():
    obj = included()
    h.check(
        "A A's front face: 4 edges",
        len(edges_where(obj, lambda p: abs(p.y) < EXACT)) == 4,
        obj and len(obj.Shape.Edges),
    )
    h.click(V(70, 20, 25))


def a_point():
    obj = included()
    h.check(
        "A B's top face: 4 edges at z = 25",
        len(edges_where(obj, lambda p: abs(p.z - 25) < EXACT)) == 4,
    )
    click_point(V(50, 0, 30))


def a_axis():
    from fission180 import sketch_include3d

    obj = included()
    links = sketch_include3d.links(obj) if obj is not None else []
    h.check(
        "A the construction point: included whole",
        any(o is s["point"] and sub == "" for _k, o, sub in links),
        [(o.Name, sub) for _k, o, sub in links],
    )
    h.check(
        "A ...a point at its place",
        obj is not None
        and any((v.Point - V(50, 0, 30)).Length < EXACT for v in obj.Shape.Vertexes),
    )
    click_point(V(20, 50, 40))


def a_check():
    from fission180 import sketch_include3d

    obj = included()
    links = sketch_include3d.links(obj) if obj is not None else []
    h.check(
        "A the construction axis: included whole",
        any(o is s["axis"] for _k, o, _sub in links),
        [(o.Name, sub) for _k, o, sub in links],
    )
    along = edges_where(obj, lambda p: abs(p.y - 50) < EXACT and abs(p.z - 40) < EXACT)
    xs = sorted(v.Point.x for v in along[0].Vertexes) if along else []
    # A's body (with its Boss) spans x 0..40: the line runs a tenth past each end
    h.check("A ...a line along it across A's body", xs and near((xs[0], xs[1], 0), (-4, 44, 0)), xs)
    h.check("A nothing flattened", len(s["sk"].ExternalGeo) == s["ext"])
    h.shot("A-included")
    h.press(QtCore.Qt.Key_Escape)


# -- B ------------------------------------------------------------------------------------------
def b_3d():
    from fission180 import sketch_tools_ui

    h.check("B Include 3D Geometry ended", sketch_tools_ui.watched_tool() is None)
    si.palette_click("Fission180Palette_sketch3d")


def b_line():
    h.check("B 3D Sketch on", layer() is not None and layer().on)
    h.press("l")


def b_first():
    click_point(V(40, 0, 10))


def b_second():
    click_point(V(60, 10, 25))


def b_check():
    from fission180 import sketch3d, sketch3d_core

    obj = curves3d()
    pts = sketch3d.resolved_points(obj, s["sk"]) if obj is not None else []
    h.check(
        "B a 3D line from A's corner to B's corner",
        len(pts) == 2 and near(pts[0], (40, 0, 10)) and near(pts[1], (60, 10, 25)),
        pts,
    )
    h.check(
        "B ...tied to both",
        obj is not None and all(sketch3d_core.is_include_tie(t) for t in obj.PointTies),
        obj and list(obj.PointTies),
    )
    st.esc()


# -- C ------------------------------------------------------------------------------------------
def c_pick():
    h.check("C the 3D Line ended", st.tool() is None, st.tool_title())
    click_point(V(0, 0, 5))


def c_delete():
    from fission180 import sketch_include3d

    obj = included()
    picked = selected_kept()
    name = picked[0][1] if picked else ""
    piece = sketch_include3d.piece_of(obj, name) if name else None
    edge = obj.Shape.getElement(name) if name.startswith("Edge") else None
    h.check(
        "C a click on A's front face's left upright edge selects that included curve",
        len(picked) == 1
        and picked[0][0] == obj.Name
        and edge is not None
        and all(abs(v.Point.x) < EXACT and abs(v.Point.y) < EXACT for v in edge.Vertexes),
        (picked, edge and [v.Point for v in edge.Vertexes]),
    )
    s["piece"] = piece
    s["edges"] = len(obj.Shape.Edges)
    s["undo"] = len(doc().UndoNames)
    h.press(QtCore.Qt.Key_Delete)


def c_check():
    from fission180 import sketch3d, sketch3d_core

    obj = included()
    front = edges_where(obj, lambda p: abs(p.y) < EXACT)
    h.check("C Delete: only that curve went", len(obj.Shape.Edges) == s["edges"] - 1)
    h.check(
        "C ...A's front face keeps 3 edges",
        len(front) == 3 and not any(all(abs(v.Point.x) < EXACT for v in e.Vertexes) for e in front),
        [[tuple(v.Point) for v in e.Vertexes] for e in front],
    )
    h.check("C one undo step", len(doc().UndoNames) == s["undo"] + 1, doc().UndoNames[:2])
    cur = curves3d()
    h.check(
        "C the 3D line is still tied to both",
        cur is not None and all(sketch3d_core.is_include_tie(t) for t in cur.PointTies),
        cur and list(cur.PointTies),
    )
    pts = sketch3d.resolved_points(cur, s["sk"])
    h.check("C ...where it was", near(pts[0], (40, 0, 10)) and near(pts[1], (60, 10, 25)), pts)
    h.check("C nothing left selected", not selected_kept(), selected_kept())
    st.undo()


def c_undone():
    obj = included()
    h.check("C Ctrl+Z: the curve is back", len(obj.Shape.Edges) == s["edges"], len(obj.Shape.Edges))
    st.redo()


def c_redone():
    obj = included()
    h.check("C Ctrl+Y: gone again", len(obj.Shape.Edges) == s["edges"] - 1)


# -- D ------------------------------------------------------------------------------------------
def d_right():
    s["lines"] = len(curves3d().Lines) // 2
    s["undo"] = len(doc().UndoNames)
    click_point(V(70, 10, 25), QtCore.Qt.RightButton)


def d_menu():
    h.wait_for(lambda: si.marking_menu() is not None, "the marking menu to open")
    picked = selected_kept()
    h.check("D the right-click selected B's top front edge", len(picked) == 1, picked)
    ti.marking_list_click("Break Link")


def d_check():
    from fission180 import sketch3d

    cur = curves3d()
    obj = included()
    h.check(
        "D Break Link: one more 3D line",
        len(cur.Lines) // 2 == s["lines"] + 1,
        list(cur.Lines),
    )
    pts = sketch3d.resolved_points(cur, s["sk"])
    a, b = cur.Lines[-2], cur.Lines[-1]
    h.check(
        "D ...where B's top front edge is",
        {tuple(round(c, 6) for c in pts[a]), tuple(round(c, 6) for c in pts[b])}
        == {(60.0, 10.0, 25.0), (80.0, 10.0, 25.0)},
        (pts[a], pts[b]),
    )
    h.check(
        "D B's other 3 edges stay included",
        len(edges_where(obj, lambda p: abs(p.z - 25) < EXACT)) == 3,
    )
    h.check("D one undo step", len(doc().UndoNames) == s["undo"] + 1, doc().UndoNames[:2])
    # the 3D line's end at B's corner (60, 10, 25): tied to the broken edge's end, it is now
    # free where it was and shared with the broken line (Fusion keeps the two joined);
    # tied to B's other edge there, it stays tied
    tie = list(cur.PointTies)[1]
    s["b_free"] = tie == ""
    h.check(
        "D the 3D line's end: free and shared with the broken line, or still tied",
        (tie == "" and 1 in (a, b)) or (tie != "" and 1 not in (a, b)),
        (tie, a, b),
    )
    st.undo()


def d_undone():
    cur, obj = curves3d(), included()
    h.check(
        "D Ctrl+Z: included again, no extra 3D line",
        len(edges_where(obj, lambda p: abs(p.z - 25) < EXACT)) == 4
        and len(cur.Lines) // 2 == s["lines"],
    )
    st.redo()


def d_redone():
    h.check("D Ctrl+Y: broken again", len(curves3d().Lines) // 2 == s["lines"] + 1)
    h.ribbon("Finish Sketch")


# -- E ------------------------------------------------------------------------------------------
def e_change():
    h.check("E left the sketch", h.in_sketch() is None)
    doc().openTransaction("changes")
    s["b"].Length = 30
    s["a"].Length = 16
    s["point"].Placement = App.Placement(V(52, -2, 32), App.Rotation())
    doc().commitTransaction()
    doc().recompute()


def e_check():
    from fission180 import sketch3d

    obj = included()
    cur = curves3d()
    h.check(
        "E B made 30 high: its 3 included edges follow",
        len(edges_where(obj, lambda p: abs(p.z - 30) < EXACT)) == 3,
    )
    broken = [
        e
        for e in cur.Shape.Edges
        if all(abs(v.Point.z - 25) < EXACT and abs(v.Point.y - 10) < EXACT for v in e.Vertexes)
    ]
    h.check("E ...the broken line stays at 25", len(broken) == 1)
    h.check(
        "E A made 16 high: its front face's top edge follows",
        len(edges_where(obj, lambda p: abs(p.y) < EXACT and abs(p.z - 16) < EXACT)) == 1,
    )
    pts = sketch3d.resolved_points(cur, s["sk"])
    b_end = (60, 10, 25) if s.get("b_free") else (60, 10, 30)
    h.check(
        "E the 3D line's end at A follows to 16; at B it stays with the broken line (25) "
        "or follows B (30) as it was tied",
        near(pts[0], (40, 0, 16)) and near(pts[1], b_end),
        (pts[:2], s.get("b_free")),
    )
    h.check(
        "E the construction point moved: the included point follows",
        any((v.Point - V(52, -2, 32)).Length < EXACT for v in obj.Shape.Vertexes),
    )
    h.check("E the design is fine", not [o.Label for o in doc().Objects if "Invalid" in o.State])


# -- F ------------------------------------------------------------------------------------------
def f_open():
    si.browser_double_click("OnTop")


def f_include():
    from fission180 import sketch_ui

    sk = h.in_sketch()
    h.check("F OnTop is open", sk is s["on_top"], sk and sk.Label)
    _body, step = sketch_ui.design_step(s["on_top"])
    h.check("F ...it shows the part where it is in the timeline: Block A", step is s["a"], step)
    h.check(
        "F ...not the Boss (it uses the sketch)",
        not s["boss"].ViewObject.Visibility,
    )
    h.fit()
    si.menu_item("CREATE", "Include 3D Geometry")


def f_click():
    h.click(V(20, 0, 8))


def f_check():
    from fission180 import sketch_include3d

    obj = included(s["on_top"])
    links = sketch_include3d.links(obj) if obj is not None else []
    h.check(
        "F A's front face: included from Block A, not refused",
        len(links) == 1 and links[0][1] is s["a"],
        [(o.Name, sub) for _k, o, sub in links],
    )
    h.press(QtCore.Qt.Key_Escape)


def f_finish():
    h.ribbon("Finish Sketch")


# -- G ------------------------------------------------------------------------------------------
def g_save():
    h.check("G left the sketch", h.in_sketch() is None)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-include-edit-"), "edit.FCStd")
    s["path"] = path
    s["names"] = (s["sk"].Name, included().Name, curves3d().Name, included(s["on_top"]).Name)
    s["counts"] = (len(included().Shape.Edges), len(curves3d().Shape.Edges))
    doc().saveAs(path)
    App.closeDocument(doc().Name)


def g_reopen():
    App.openDocument(s["path"])
    h.fit()


def g_check():
    from fission180 import sketch_companions

    d = doc()
    sk, inc, cur, top = (d.getObject(n) for n in s["names"])
    h.check(
        "G reopened: the included curves and 3D curves are the sketch's",
        inc is not None and cur is not None and sketch_companions.owner(inc) is sk,
    )
    h.check(
        "G ...as many as before",
        (len(inc.Shape.Edges), len(cur.Shape.Edges)) == s["counts"],
        ((len(inc.Shape.Edges), len(cur.Shape.Edges)), s["counts"]),
    )
    h.check("G OnTop's included face too", top is not None and len(top.Shape.Edges) == 4)
    d.openTransaction("taller")
    d.getObject("BlockB").Length = 33
    d.commitTransaction()
    d.recompute()
    h.check(
        "G B made 33 high: its included edges follow",
        len(edges_where(inc, lambda p: abs(p.z - 33) < EXACT)) == 3,
    )


# -- H ------------------------------------------------------------------------------------------
def h_open():
    sk = doc().getObject(s["names"][0])
    s["sk"] = sk
    si.browser_double_click(sk.Label)


def h_project():
    h.check("H the sketch is open again", h.in_sketch() is s["sk"])
    s["ext"] = len(s["sk"].ExternalGeo)
    h.fit()
    h.press("p")


def h_face():
    h.click(V(70, 20, 33))


def h_select():
    added = len(s["sk"].ExternalGeo) - s["ext"]
    h.check("H P: B's top face projected flat (4 curves)", added == 4, added)
    h.press(QtCore.Qt.Key_Escape)


def h_click():
    h.click(V(70, 10, 0))  # (FreeCAD's sketch selects its projected curve: "ExternalEdgeN")


def h_delete():
    from fission180 import sketch_select

    names = [n for n in sketch_select.selected_names(s["sk"]) if n.startswith("ExternalEdge")]
    h.check(
        "H a click on the projected front edge selects it",
        len(names) == 1,
        sketch_select.selected_names(s["sk"]),
    )
    s["undo"] = len(doc().UndoNames)
    h.press(QtCore.Qt.Key_Delete)


def _projected_ends():
    out = []
    for g in list(s["sk"].ExternalGeo)[2:]:
        if hasattr(g, "StartPoint"):
            out.append(
                tuple(sorted((round(p.x, 3), round(p.y, 3)) for p in (g.StartPoint, g.EndPoint)))
            )
    return out


def h_deleted():
    ends = _projected_ends()
    h.check(
        "H Delete: only that projected edge went, the face's other 3 stay",
        len(s["sk"].ExternalGeo) - s["ext"] == 3 and ((60.0, 10.0), (80.0, 10.0)) not in ends,
        ends,
    )
    h.check("H one undo step", len(doc().UndoNames) == s["undo"] + 1, doc().UndoNames[:2])
    s["geometry"] = len(s["sk"].Geometry)
    click_point(V(80, 20, 0), QtCore.Qt.RightButton)


def h_menu():
    h.wait_for(lambda: si.marking_menu() is not None, "the marking menu to open")
    ti.marking_list_click("Break Link")


def h_broken():
    sk = s["sk"]
    ends = _projected_ends()
    h.check(
        "H Break Link: the right edge is no longer projected",
        len(sk.ExternalGeo) - s["ext"] == 2 and ((80.0, 10.0), (80.0, 30.0)) not in ends,
        ends,
    )
    new = list(sk.Geometry)[s["geometry"] :]
    h.check(
        "H ...it is the sketch's own line where it was",
        len(new) == 1
        and sorted((round(p.x, 3), round(p.y, 3)) for p in (new[0].StartPoint, new[0].EndPoint))
        == [(80.0, 10.0), (80.0, 30.0)],
        new,
    )
    st.undo()


def h_undone():
    h.check(
        "H Ctrl+Z: projected again",
        len(s["sk"].ExternalGeo) - s["ext"] == 3 and len(s["sk"].Geometry) == s["geometry"],
    )
    h.ribbon("Finish Sketch")


h.run(
    "sketch3d_include_edit",
    si.watched(
        [
            setup,
            create_sketch,
            pick_xy,
            include_start,
            a_front,
            a_b_top,
            a_point,
            a_axis,
            a_check,
            b_3d,
            b_line,
            b_first,
            b_second,
            b_check,
            c_pick,
            c_delete,
            c_check,
            c_undone,
            c_redone,
            d_right,
            d_menu,
            d_check,
            d_undone,
            d_redone,
            e_change,
            e_check,
            f_open,
            f_include,
            f_click,
            f_check,
            f_finish,
            g_save,
            g_reopen,
            g_check,
            h_open,
            h_project,
            h_face,
            h_select,
            h_click,
            h_delete,
            h_deleted,
            h_menu,
            h_broken,
            h_undone,
        ]
    ),
    paced_by="state",
)
