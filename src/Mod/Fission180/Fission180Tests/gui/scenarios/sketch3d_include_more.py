# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch edited from the timeline shows the design as it was there, every body and
component (Fusion rolls the whole timeline back to it), and its Project to Surface and
Isoparametric curves go one at a time (2026-12-18). Real clicks, keys and menus.

In timeline order: Block A (a body: 40 x 30, 10 high); Early (a body: 20 x 20, 10 high, at
x 60); bodies Target and Tool; "OnTop", a sketch on Block A's top (a circle) -- the sketch
edited here; then made after it: the Boss (OnTop's circle 8 up), a construction point
LatePoint, a body Later (20 x 20 at x 100), a Chamfer on Early's top back edge, a Combine of
Tool into Target (Tool is used up: hidden), a component Comp with a body Inner, a sketch
LateSketch, a cylinder, and a sketch "Above" with Project to Surface curves (two lines landed
on Block A's top) and Isoparametric curves (three circles round the cylinder).

  A  OnTop double-clicked in the timeline: Early shows as it was (no Chamfer), Target too (no
     Combine), Tool is there again; Later, Comp, LatePoint, LateSketch, the cylinder and
     Above with its curves are not there; Include 3D
     Geometry: a click where Later stands brings nothing, a click on Early's front face
     brings it from Early's pad; Esc (the tool ends, the design stays as it was there);
     Ctrl+Z and Ctrl+Y (still as it was there); Finish Sketch: every object shows exactly as
     before
  B  OnTop again from the timeline; "Above" double-clicked in the browser: OnTop closes and
     Above opens, everything shows as before (Above is at the end of the timeline)
  C  in Above, a click on a Project to Surface line selects that curve;
     Delete: only it goes (one undo step); Ctrl+Z: back; Ctrl+Y: gone again
  D  a right-click on the middle Isoparametric circle: Break Link: it is the sketch's own 3D
     circle where it was, the other two stay (one undo step)
  E  Show Projected Geometries off: a click on the other projected line, or on an included
     edge (Early's front left upright edge, Include 3D Geometry), selects nothing (they are
     not drawn); on again; Finish Sketch
  F  Above opened once more: its 3D circle, included and projected curves are drawn while it
     is open (FreeCAD's edit hid everything that depends on the sketch: a sketch opened again
     showed none of them); Finish Sketch: all still shown
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import bodies_steps as bs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import text_input as ti

V = App.Vector
s = st.s
EXACT = 1e-6


def doc():
    return App.ActiveDocument


def obj(name):
    return doc().getObject(name)


def shown(name):
    o = obj(name)
    return bool(o is not None and o.ViewObject is not None and o.ViewObject.Visibility)


def visibility():
    return {
        o.Name: bool(o.ViewObject.Visibility)
        for o in doc().Objects
        if getattr(o, "ViewObject", None) is not None
    }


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

    sk = h.in_sketch()
    return [(o.Name, n) for o, n in sketch_curve_picks.selected_of(sk)] if sk else []


# -- setup --------------------------------------------------------------------------------------
def _block(d, name, x0, y0, x1, y1, height, pad=None):
    body = d.addObject("PartDesign::Body", name + "Body")
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    sk = body.newObject("Sketcher::SketchObject", name + "Sketch")
    sk.AttachmentSupport = [(plane, "")]
    sk.MapMode = "FlatFace"
    h.draw_rectangle(sk, x0, y0, x1, y1)
    made = body.newObject("PartDesign::Pad", pad or name)
    made.Profile = sk
    made.Length = height
    d.recompute()
    sk.Visibility = False
    return body, made


def _face(shape, test):
    for i, f in enumerate(shape.Faces, start=1):
        if test(f):
            return "Face%d" % i
    return None


def setup():
    from fission180 import components, sketch_include3d, sketch_project, surface_iso

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("Sketch3DIncludeMore")
    body_a, s["a"] = _block(d, "BlockA", 0, 0, 40, 30, 10.0)
    early, s["early"] = _block(d, "Early", 60, 0, 80, 20, 10.0)
    target, _pad = _block(d, "Target", 0, 80, 20, 100, 10.0)
    tool, _pad = _block(d, "Tool", 10, 90, 30, 110, 10.0)
    top = _face(s["a"].Shape, lambda f: all(abs(v.Point.z - 10) < 1e-6 for v in f.Vertexes))
    on_top = body_a.newObject("Sketcher::SketchObject", "OnTop")
    on_top.AttachmentSupport = [(s["a"], top)]
    on_top.MapMode = "FlatFace"
    d.recompute()
    centre = on_top.getGlobalPlacement().inverse().multVec(V(20, 15, 10))
    on_top.addGeometry(Part.Circle(V(centre.x, centre.y, 0), V(0, 0, 1), 5))
    d.recompute()
    s["on_top"] = on_top
    # -- made after OnTop --
    boss = body_a.newObject("PartDesign::Pad", "Boss")
    boss.Profile = on_top
    boss.Length = 8
    point = body_a.newObject("PartDesign::Point", "LatePoint")
    point.MapMode = "Deactivated"
    point.Placement = App.Placement(V(10, 40, 15), App.Rotation())
    body_a.Tip = boss
    d.recompute()
    on_top.Visibility = False
    _later, s["later"] = _block(d, "Later", 100, 0, 120, 20, 10.0)
    back = [
        "Edge%d" % (i + 1)
        for i, e in enumerate(s["early"].Shape.Edges)
        if all(abs(v.Point.y - 20) < 1e-6 and abs(v.Point.z - 10) < 1e-6 for v in e.Vertexes)
    ][0]
    chamfer = early.newObject("PartDesign::Chamfer", "Chamfer")
    chamfer.Base = (s["early"], [back])
    chamfer.Size = 3
    early.Tip = chamfer
    d.recompute()
    from fission180 import bodies, combine

    combine.build({"target": target, "tools": [tool]})  # (uses the body Tool up: hidden)
    d.recompute()
    bodies.sync_consumed(d)
    comp = d.addObject("App::Part", "Comp")
    inner, _pad = _block(d, "Inner", 0, -40, 10, -30, 5.0)
    comp.addObject(inner)
    late = d.addObject("Sketcher::SketchObject", "LateSketch")
    late.addGeometry(Part.LineSegment(V(0, -10, 0), V(30, -10, 0)))
    cyl = d.addObject("Part::Cylinder", "Cyl")
    cyl.Radius = 8
    cyl.Height = 12
    cyl.Placement = App.Placement(V(70, 50, 0), App.Rotation())
    above = d.addObject("Sketcher::SketchObject", "Above")
    above.Placement = App.Placement(V(0, 0, 40), App.Rotation())
    above.addGeometry(Part.LineSegment(V(5, 5, 0), V(35, 5, 0)))
    above.addGeometry(Part.LineSegment(V(5, 25, 0), V(35, 25, 0)))
    d.recompute()
    s["projected"] = sketch_project.make(
        above, [(s["a"], [top])], [(above, ["Edge1", "Edge2"])]
    ).Name
    side = _face(cyl.Shape, lambda f: f.Surface.__class__.__name__ == "Cylinder")
    s["iso"] = surface_iso.make(above, (cyl, side), "V", "Distributed", 0.0, 3).Name
    upright = [
        "Edge%d" % (i + 1)
        for i, e in enumerate(s["early"].Shape.Edges)
        if all(abs(v.Point.x - 60) < 1e-6 and abs(v.Point.y) < 1e-6 for v in e.Vertexes)
    ][0]
    sketch_include3d.include(above, s["early"], upright)  # (Early's front left upright edge)
    s["included"] = sketch_include3d.curves_of(above).Name
    components.activate_body(body_a)
    d.recompute()
    h.fit()


# -- A ------------------------------------------------------------------------------------------
LATER = ("Boss", "Later", "Chamfer", "Combine", "Comp", "LatePoint", "LateSketch", "Cyl", "Above")


def a_open():
    s["vis"] = visibility()
    h.check("A before: the body Tool is used up (hidden)", not shown("ToolBody"))
    h.check(
        "A before: the later objects are shown",
        all(shown(n) for n in LATER if n != "Boss"),
        {n: shown(n) for n in LATER},
    )
    bs.timeline_double_click(s["on_top"])


def a_rolled_back():
    h.check("A OnTop is open", h.in_sketch() is s["on_top"], h.in_sketch())
    hidden = {n: shown(n) for n in LATER}
    h.check("A made after OnTop: not there", not any(hidden.values()), hidden)
    h.check("A Early shows its pad as it was (no Chamfer yet)", shown("Early"))
    h.check("A Block A as it was (no Boss)", shown("BlockA"))
    h.check("A Target as it was (no Combine)", shown("Target"))
    h.check(
        "A the body Tool, used up by the later Combine, is there",
        shown("ToolBody") and shown("Tool"),
        (shown("ToolBody"), shown("Tool")),
    )
    h.wait_for(
        lambda: not shown(s["projected"]) and not shown(s["iso"]),
        "Above's curves to go with it",
    )
    h.fit()
    si.menu_item("CREATE", "Include 3D Geometry")


def a_click_later():
    h.click(V(110, 10, 10))  # (where Later's top is: nothing there now)


def a_click_early():
    from fission180 import sketch_include3d

    found = sketch_include3d.curves_of(s["on_top"])
    h.check(
        "A a click where Later stands brings nothing",
        found is None or not sketch_include3d.links(found),
        found and sketch_include3d.links(found),
    )
    h.click(V(70, 0, 5))


def a_included():
    from fission180 import sketch_include3d

    found = sketch_include3d.curves_of(s["on_top"])
    links = sketch_include3d.links(found) if found is not None else []
    h.check(
        "A Early's front face: from Early's pad, as it was there",
        len(links) == 1 and links[0][1] is s["early"] and len(found.Shape.Edges) == 4,
        [(o.Name, sub) for _k, o, sub in links],
    )
    st.esc()


def a_after_esc():
    from fission180 import sketch_tools_ui

    h.check("A Esc ended Include 3D Geometry", sketch_tools_ui.watched_tool() is None)
    h.check(
        "A ...the design still as it was at OnTop",
        not any(shown(n) for n in LATER) and shown("Early"),
        {n: shown(n) for n in LATER + ("Early",)},
    )
    st.undo()


def a_undone():
    from fission180 import sketch_include3d

    found = sketch_include3d.curves_of(s["on_top"])
    h.check(
        "A Ctrl+Z: the include undone",
        found is None or not sketch_include3d.links(found),
    )
    h.check(
        "A ...still as it was at OnTop",
        not any(shown(n) for n in LATER) and shown("Early"),
        {n: shown(n) for n in LATER + ("Early",)},
    )
    st.redo()


def a_redone():
    from fission180 import sketch_include3d

    found = sketch_include3d.curves_of(s["on_top"])
    h.check("A Ctrl+Y: included again", found is not None and len(found.Shape.Edges) == 4)
    h.check(
        "A ...still as it was at OnTop",
        not any(shown(n) for n in LATER) and shown("Early"),
        {n: shown(n) for n in LATER + ("Early",)},
    )
    h.ribbon("Finish Sketch")


def a_finished():
    h.check("A left the sketch", h.in_sketch() is None)
    now = visibility()
    changed = {n: (v, now.get(n)) for n, v in s["vis"].items() if now.get(n) != v}
    h.check("A Finish Sketch: every object shows exactly as before", not changed, changed)


# -- B ------------------------------------------------------------------------------------------
def b_open():
    bs.timeline_double_click(s["on_top"])


def b_switch():
    h.check("B OnTop open again", h.in_sketch() is s["on_top"])
    h.check("B ...as it was there again", not any(shown(n) for n in LATER))
    si.browser_double_click("Above")


def b_check():
    h.check("B Above is open, OnTop closed", h.in_sketch() is obj("Above"), h.in_sketch())
    h.wait_for(
        lambda: shown(s["projected"]) and shown(s["iso"]) and shown(s["included"]),
        "Above's curves to show",
    )
    now = visibility()
    # (FreeCAD hides an open sketch's own object: its curves are drawn in the sketch)
    changed = {n: (v, now.get(n)) for n, v in s["vis"].items() if now.get(n) != v and n != "Above"}
    h.check("B every other object shows exactly as before", not changed, changed)


# -- C ------------------------------------------------------------------------------------------
def c_click():
    h.fit()
    click_point(V(20, 5, 10))


def c_delete():
    picked = selected_kept()
    found = obj(s["projected"])
    name = picked[0][1] if picked else ""
    edge = found.Shape.getElement(name) if name.startswith("Edge") else None
    h.check(
        "C a click on a Project to Surface line selects that curve",
        len(picked) == 1
        and picked[0][0] == found.Name
        and edge is not None
        and abs(edge.BoundBox.Center.y - 5) < 1e-3,
        (picked, h.state.get("last_click")),
    )
    s["undo"] = len(doc().UndoNames)
    h.press(QtCore.Qt.Key_Delete)


def _ys(name):
    o = obj(name)
    return sorted(round(e.BoundBox.Center.y, 3) for e in o.Shape.Edges) if o is not None else None


def c_deleted():
    h.check("C Delete: only it went", _ys(s["projected"]) == [25.0], _ys(s["projected"]))
    h.check("C one undo step", len(doc().UndoNames) == s["undo"] + 1, doc().UndoNames[:2])
    h.check("C nothing left selected", not selected_kept(), selected_kept())
    st.undo()


def c_undone():
    h.check("C Ctrl+Z: back", _ys(s["projected"]) == [5.0, 25.0], _ys(s["projected"]))
    st.redo()


def c_redone():
    h.check("C Ctrl+Y: gone again", _ys(s["projected"]) == [25.0], _ys(s["projected"]))
    s["undo"] = len(doc().UndoNames)
    # the middle circle (height 6) on the cylinder's front
    click_point(V(70, 42, 6), QtCore.Qt.RightButton)


def d_menu():
    h.wait_for(lambda: si.marking_menu() is not None, "the marking menu to open")
    picked = selected_kept()
    h.check("D the right-click selected an Isoparametric circle", len(picked) == 1, picked)
    ti.marking_list_click("Break Link")


def d_check():
    from fission180 import sketch3d

    iso = obj(s["iso"])
    heights = sorted(round(e.BoundBox.Center.z, 3) for e in iso.Shape.Edges)
    h.check("D Break Link: the other two circles stay", heights == [3.0, 9.0], heights)
    cur = sketch3d.curves_of(obj("Above"))
    edges = [e for e, _owner in sketch3d.built(cur, obj("Above"))] if cur is not None else []
    h.check(
        "D ...the middle one is the sketch's own 3D circle where it was",
        len(edges) == 1
        and edges[0].Curve.__class__.__name__ == "Circle"
        and abs(edges[0].Curve.Radius - 8) < 1e-6
        and abs(edges[0].BoundBox.Center.z - 6) < 1e-6,
        [(e.Curve, e.BoundBox) for e in edges],
    )
    h.check("D one undo step", len(doc().UndoNames) == s["undo"] + 1, doc().UndoNames[:2])
    si.palette_click("Fission180Palette_projected")


# -- E ------------------------------------------------------------------------------------------
def e_hidden():
    h.check(
        "E Show Projected Geometries off: the curves are hidden",
        not shown(s["projected"]) and not shown(s["included"]),
    )
    Gui.Selection.clearSelection()
    click_point(V(20, 25, 10))


def e_included():
    h.check(
        "E a click where a hidden projected curve is selects nothing",
        not selected_kept(),
        selected_kept(),
    )
    click_point(V(60, 0, 5))


def e_check():
    h.check(
        "E a click where a hidden included curve is selects nothing",
        not selected_kept(),
        selected_kept(),
    )
    si.palette_click("Fission180Palette_projected")


def e_shown():
    h.check("E on again: shown", shown(s["projected"]))
    h.ribbon("Finish Sketch")


def e_done():
    h.check("E left the sketch", h.in_sketch() is None)
    bad = [o.Label for o in doc().Objects if "Invalid" in o.State]
    h.check("E the design is fine", not bad, bad)
    si.browser_double_click("Above")


def _curves_shown():
    from fission180 import sketch3d

    cur = sketch3d.curves_of(obj("Above"))
    names = [s["projected"], s["iso"], s["included"]] + ([cur.Name] if cur is not None else [])
    return {n: shown(n) for n in names}


def f_open():
    h.check("F Above open again", h.in_sketch() is obj("Above"), h.in_sketch())
    h.wait_for(lambda: all(_curves_shown().values()), "Above's curves to show")
    h.check(
        "F its 3D circle, included and projected curves drawn while it is open",
        len(_curves_shown()) == 4 and all(_curves_shown().values()),
        _curves_shown(),
    )
    h.ribbon("Finish Sketch")


def f_done():
    h.check("F left the sketch", h.in_sketch() is None)
    h.wait_for(lambda: all(_curves_shown().values()), "Above's curves to stay shown")
    h.check("F Above shown, its curves too", shown("Above") and all(_curves_shown().values()))


h.run(
    "sketch3d_include_more",
    si.watched(
        [
            setup,
            a_open,
            a_rolled_back,
            a_click_later,
            a_click_early,
            a_included,
            a_after_esc,
            a_undone,
            a_redone,
            a_finished,
            b_open,
            b_switch,
            b_check,
            c_click,
            c_delete,
            c_deleted,
            c_undone,
            c_redone,
            d_menu,
            d_check,
            e_hidden,
            e_included,
            e_check,
            e_shown,
            e_done,
            f_open,
            f_done,
        ]
    ),
    paced_by="state",
)
