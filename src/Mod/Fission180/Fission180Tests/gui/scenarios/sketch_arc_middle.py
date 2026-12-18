# SPDX-License-Identifier: LGPL-2.1-or-later
"""A point clicked on the middle of an arc is held at its middle, as Fusion's Midpoint
constraint does (known issue until 0.1.0-beta.4.5.x: "put on the arc but not held at its
middle", the Carabiner's slot end). fission180/sketch_arc_middle.py; real clicks and keys.

A sketch on XY with a half circle about the origin (radius 20, its middle (0, 20): a
slot's end, as the Carabiner's), a second (solid) arc about (60, 0) (radius 10, its middle
(60, 10)), a third about (-50, -30), a loose point, a fourth (solid) about (60, -40), and a
fifth about (0, -60) whose middle holds a point, an upright line crossing it.

A  Center to Center Slot from the arc's centre to 2 px off its middle (the triangle glyph),
   then the width: the slot's far end is exactly at the middle and held there (one group:
   two hidden helper lines; FreeCAD draws none of its constraints, Fission 180 draws
   Fusion's midpoint triangle beside the point).
B  The arc's end moved: the slot's end follows the arc's new middle.
C  A click on the triangle selects the midpoint (drawn in the selection colour), Del: the
   whole midpoint goes (no hidden line, no constraint of it left), in one step: Ctrl+Z
   brings all of it back, Ctrl+Y takes it again, Ctrl+Z back.
D  FreeCAD's Line tool (L) from 2 px off the second (solid) arc's middle: held there too,
   and the line ends where it was clicked (FreeCAD put its far end on the arc as well).
E  The Midpoint constraint tool: the loose point, then the third arc: held at its middle,
   no construction line shown.
F  The second arc clicked and deleted: its midpoint's helper and constraints go with it
   (no hidden line left over); Ctrl+Z back.
H  FreeCAD's Line tool from 2 px off the solid fourth arc's middle to a free point: the
   line ends where clicked (FreeCAD put its far end on the arc too, and the sketch could
   not be solved: sketch_infer._spurious_ties), its start held at the middle.
I  Trim (T) clicked on the fifth arc's end piece: the arc is cut, its middle moved, so the
   hold goes cleanly (no helper left), the point stays where it was, on the arc; Ctrl+Z
   brings the hold back.
G  Finish Sketch, save, close, open: the five midpoints are found again, FreeCAD drawing
   none of their constraints; the sketch solves cleanly.
J  A design saved before (fixtures/before_arc_midpoint.FCStd: a visible construction line
   and four constraints): its sketch opened for editing gets today's form, the point where
   it was, no construction line shown; Ctrl+Z brings the old form back.
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s
OFF = 2.0  # pixels off the middle, as a hand lands


def am():
    from fission180 import sketch_arc_middle

    return sketch_arc_middle


def sk():
    return st.sketch()


def middle(arc):
    g = sk().Geometry[arc]
    return g.value((g.FirstParameter + g.LastParameter) / 2.0)


def held(arc):
    return [g for g in am().groups(sk()) if g.arc == arc]


def hidden_lines():
    from fission180 import sketch_helpers

    return sorted(sketch_helpers.hidden(sk()))


def shown(group):
    return [i for i in group.constraints if not sk().Constraints[i].InVirtualSpace]


def off(point, dx=0.6, dy=0.8):
    px = si.mm_per_pixel(sk())
    n = math.hypot(dx, dy)
    return point + V(dx, dy, 0) * (OFF * px / n)


def reference():
    import Part
    import Sketcher

    sketch = sk()
    s["arc"] = sketch.addGeometry(
        Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 20), 0.0, math.pi)
    )
    # (solid: FreeCAD's Line tool started on its middle put the line's far end on it too,
    # wherever the second click was: sketch_infer._spurious_ties)
    s["arc2"] = sketch.addGeometry(
        Part.ArcOfCircle(
            Part.Circle(V(60, 0, 0), V(0, 0, 1), 10), math.radians(20), math.radians(160)
        )
    )
    s["arc3"] = sketch.addGeometry(
        Part.ArcOfCircle(
            Part.Circle(V(-50, -30, 0), V(0, 0, 1), 10), math.radians(200), math.radians(340)
        )
    )
    s["arc4"] = sketch.addGeometry(
        Part.ArcOfCircle(
            Part.Circle(V(60, -40, 0), V(0, 0, 1), 10), math.radians(20), math.radians(160)
        )
    )
    s["arc5"] = sketch.addGeometry(
        Part.ArcOfCircle(
            Part.Circle(V(0, -60, 0), V(0, 0, 1), 10), math.radians(20), math.radians(160)
        )
    )
    s["q"] = sketch.addGeometry(Part.Point(V(0, -50, 0)))
    s["wall"] = sketch.addGeometry(Part.LineSegment(V(5, -63, 0), V(5, -45, 0)))
    s["p"] = sketch.addGeometry(Part.Point(V(-30, -45, 0)))
    sketch.addConstraint(
        [
            Sketcher.Constraint("Coincident", s["arc"], 3, -1, 1),
            Sketcher.Constraint("DistanceX", s["arc2"], 3, 60.0),
            Sketcher.Constraint("DistanceY", s["arc2"], 3, 0.0),
            Sketcher.Constraint("DistanceX", s["arc5"], 3, 0.0),
            Sketcher.Constraint("DistanceY", s["arc5"], 3, -60.0),
            Sketcher.Constraint("Radius", s["arc5"], 10.0),
            Sketcher.Constraint("Block", s["wall"]),
        ]
    )
    App.ActiveDocument.recompute()
    am().hold(sketch, (s["q"], 1), s["arc5"])
    App.ActiveDocument.recompute()
    h.fit()


# == A: the slot's end on the arc's middle ===================================================
def a_tool():
    s["n"] = len(sk().Geometry)
    si.menu_item("CREATE", "Center to Center Slot")


def a_centre():
    h.check("Center to Center Slot runs", st.tool_title() == "Center to Center Slot")
    st.click(V(0, 0, 0))


def a_end():
    st.click(off(middle(s["arc"])))


def a_width():
    st.click(V(1.5, 10, 0))


def a_check():
    st.esc()
    found = held(s["arc"])
    h.check("A the slot's end is held at the arc's middle (one midpoint)", len(found) == 1, found)
    if not found:
        return
    group = found[0]
    s["slot_end"] = group.point
    p = sk().getPoint(*group.point)
    h.check(
        "A ...exactly there",
        (p - middle(s["arc"])).Length < 1e-7,
        (p, middle(s["arc"])),
    )
    h.check(
        "A ...the point is a slot end's centre",
        group.point[1] == 3 and group.point[0] >= s["n"],
        group.point,
    )
    h.check(
        "A the helper lines are hidden",
        set(group.helpers) <= set(hidden_lines()) and len(hidden_lines()) == 4,
        hidden_lines(),
    )
    h.check("A FreeCAD draws none of its constraints", shown(group) == [], shown(group))
    marks = st.session().right_angles
    glyph = [m for m in marks.middles if m[2] == "Constraint%d" % (group.shown + 1)]
    h.check("A Fission 180's midpoint triangle is there", len(glyph) == 1, marks.middles)
    if glyph:
        point, outward, _name = glyph[0]
        centre = am().glyph_centre(point, outward, si.mm_per_pixel(sk()))
        near = [
            poly
            for poly in marks.drawn
            if len(poly) == 4
            and math.hypot(
                sum(p[0] for p in poly[:3]) / 3 - centre[0],
                sum(p[1] for p in poly[:3]) / 3 - centre[1],
            )
            < 3 * si.mm_per_pixel(sk())
        ]
        h.check(
            "A ...drawn beside the point, away from the arc's centre", len(near) == 1, marks.drawn
        )
        s["glyph"] = centre
    st.sketch_ok("A")


# == B: the arc's end dragged ================================================================
def b_change():
    """The arc's end moved round and out, as a drag of it does (sketch.moveGeometry)."""
    doc = App.ActiveDocument
    doc.openTransaction("Drag")
    sk().moveGeometry(s["arc"], 2, V(-19.0, 4.0, 0), False)
    sk().solve()
    doc.commitTransaction()
    doc.recompute()


def b_check():
    a = sk().Geometry[s["arc"]]
    h.check(
        "B the arc's end moved",
        (a.EndPoint - V(-20, 0, 0)).Length > 1.0,
        a.EndPoint,
    )
    p = sk().getPoint(*s["slot_end"])
    h.check(
        "B the slot's end follows the arc's middle",
        (p - middle(s["arc"])).Length < 1e-6,
        (p, middle(s["arc"])),
    )
    st.sketch_ok("B")


# == C: Delete takes the whole midpoint, one undo step ======================================
def c_select():
    Gui.Selection.clearSelection()
    group = held(s["arc"])[0]
    s["c_before"] = (len(sk().Geometry), len(sk().Constraints))
    s["c_hidden"] = len(hidden_lines())
    s["c_name"] = "Constraint%d" % (group.shown + 1)
    # the triangle where it is drawn now (B moved the arc)
    glyph = [m for m in am().glyphs(sk()) if m[2] == s["c_name"]][0]
    centre = am().glyph_centre(glyph[0], glyph[1], si.mm_per_pixel(sk()))
    st.click(V(centre[0], centre[1], 0))


c_select.done = lambda: names() == [s.get("c_name")]
c_select.done_what = "the click on the triangle selected the midpoint"


def names():
    return [
        n.rsplit(".", 1)[-1] for sel in Gui.Selection.getSelectionEx() for n in sel.SubElementNames
    ]


def c_selected():
    h.check("C the click on the triangle selects the midpoint", names() == [s["c_name"]], names())
    marks = st.session().right_angles
    h.check(
        "C ...drawn in the selection colour", len(marks.selected_drawn) == 1, marks.selected_drawn
    )


def c_delete():
    h.press(QtCore.Qt.Key_Delete)


def c_deleted():
    h.check("C Del: no midpoint left on the arc", held(s["arc"]) == [], held(s["arc"]))
    h.check(
        "C ...its two hidden helper lines went",
        len(hidden_lines()) == s["c_hidden"] - 2,
        hidden_lines(),
    )
    geos, cons = s["c_before"]
    h.check(
        "C ...the two helpers and the six constraints went",
        (len(sk().Geometry), len(sk().Constraints)) == (geos - 2, cons - 6),
        (len(sk().Geometry), len(sk().Constraints), s["c_before"]),
    )
    st.sketch_ok("C")


def c_undo():
    st.undo()


def c_undone():
    h.check("C Ctrl+Z: the whole midpoint is back", len(held(s["arc"])) == 1)
    h.check(
        "C ...as it was",
        (len(sk().Geometry), len(sk().Constraints)) == s["c_before"],
        (len(sk().Geometry), len(sk().Constraints), s["c_before"]),
    )


def c_redo():
    st.redo()


def c_redone():
    h.check(
        "C Ctrl+Y: deleted again",
        held(s["arc"]) == [] and len(hidden_lines()) == s["c_hidden"] - 2,
    )


def c_undo_again():
    st.undo()


def c_back():
    h.check("C Ctrl+Z: back", len(held(s["arc"])) == 1)
    st.sketch_ok("C back")


# == D: FreeCAD's Line tool from the second arc's middle =====================================
def d_key():
    Gui.Selection.clearSelection()
    s["n"] = len(sk().Geometry)
    h.press("l")


def d_first():
    st.click(off(middle(s["arc2"])))


def d_second():
    st.click(V(75, 30, 0))


def d_check():
    st.esc()
    found = held(s["arc2"])
    h.check("D the line's start is held at the second arc's middle", len(found) == 1, found)
    if not found:
        return
    group = found[0]
    g = sk().Geometry[group.point[0]]
    h.check(
        "D ...it is the new line's start",
        g.TypeId == "Part::GeomLineSegment" and group.point[1] == 1 and group.point[0] >= s["n"],
        (g.TypeId, group.point),
    )
    h.check(
        "D ...exactly there",
        (sk().getPoint(*group.point) - middle(s["arc2"])).Length < 1e-7,
    )
    a2 = sk().Geometry[s["arc2"]]
    h.check(
        "D ...the arc is as it was (radius 10, 20 to 160 degrees)",
        abs(a2.Radius - 10) < 1e-7
        and abs(math.degrees(a2.FirstParameter) - 20) < 1e-6
        and abs(math.degrees(a2.LastParameter) - 160) < 1e-6,
        (a2.Radius, math.degrees(a2.FirstParameter), math.degrees(a2.LastParameter)),
    )
    h.check(
        "D ...the line ends where it was clicked, not on the arc",
        (g.EndPoint - V(75, 30, 0)).Length < 3 * si.mm_per_pixel(sk())
        and abs((g.EndPoint - V(60, 0, 0)).Length - 10) > 1.0,
        g.EndPoint,
    )
    h.check("D FreeCAD draws none of its constraints", shown(group) == [], shown(group))
    st.sketch_ok("D")


# == E: the Midpoint tool on the third arc ===================================================
def visible_construction():
    hidden = hidden_lines()
    return [i for i in range(len(sk().Geometry)) if sk().getConstruction(i) and i not in hidden]


def e_open():
    s["e_seen"] = visible_construction()
    si.menu_item("CONSTRAINTS", "Midpoint")


def e_pick():
    h.check("Midpoint runs", st.tool_title() == "Midpoint", st.tool_title())
    st.click(V(-30, -45, 0))  # the loose point
    a = sk().Geometry[s["arc3"]]
    st.click(a.value(a.FirstParameter + 0.2 * (a.LastParameter - a.FirstParameter)))


def e_check():
    st.esc()
    found = held(s["arc3"])
    h.check("E the point is held at the third arc's middle", len(found) == 1, found)
    if not found:
        return
    h.check("E ...it is the loose point", found[0].point == (s["p"], 1), found[0].point)
    h.check(
        "E ...exactly there",
        (sk().getPoint(s["p"], 1) - middle(s["arc3"])).Length < 1e-7,
    )
    h.check(
        "E no construction line shown for it",
        visible_construction() == s["e_seen"],
        (visible_construction(), s["e_seen"]),
    )
    h.check("E FreeCAD draws none of its constraints", shown(found[0]) == [])
    st.sketch_ok("E")


# == F: the arc deleted takes its midpoint along =============================================
def f_select():
    Gui.Selection.clearSelection()
    s["f_before"] = len(hidden_lines())
    a = sk().Geometry[s["arc2"]]
    st.click(a.value(a.FirstParameter + 0.15 * (a.LastParameter - a.FirstParameter)))


def f_selected():
    names = [
        n.rsplit(".", 1)[-1] for sel in Gui.Selection.getSelectionEx() for n in sel.SubElementNames
    ]
    h.check("F the second arc is selected", names == ["Edge%d" % (s["arc2"] + 1)], names)


def f_delete():
    h.press(QtCore.Qt.Key_Delete)


def f_deleted():
    arcs = [g for g in sk().Geometry if g.TypeId == "Part::GeomArcOfCircle"]
    h.check(
        "F the arc is gone",
        not any((g.Center - V(60, 0, 0)).Length < 1e-6 and abs(g.Radius - 10) < 1e-6 for g in arcs),
    )
    h.check(
        "F ...and its midpoint's helper line with it",
        len(hidden_lines()) == s["f_before"] - 2,
        (hidden_lines(), s["f_before"]),
    )
    h.check("F three midpoints left", len(am().groups(sk())) == 3, am().groups(sk()))
    st.sketch_ok("F")


def f_undo():
    st.undo()


def f_undone():
    h.check("F Ctrl+Z: four midpoints again", len(am().groups(sk())) == 4, am().groups(sk()))


# == H: FreeCAD's Line tool from a solid arc's middle ============================================
def h_key():
    Gui.Selection.clearSelection()
    s["n"] = len(sk().Geometry)
    h.press("l")


def h_first():
    st.click(off(middle(s["arc4"])))


def h_second():
    # (from the arc's top, 15 right and 20 up: where FreeCAD 1.1.4 put the far end on the arc)
    st.click(V(75, -10, 0))


def h_check():
    st.esc()
    found = held(s["arc4"])
    h.check("H the line's start is held at the solid arc's middle", len(found) == 1, found)
    lines = [
        i
        for i in range(s["n"], len(sk().Geometry))
        if sk().Geometry[i].TypeId == "Part::GeomLineSegment" and i not in hidden_lines()
    ]
    h.check("H one line drawn", len(lines) == 1, lines)
    if lines:
        g = sk().Geometry[lines[0]]
        h.check(
            "H ...it ends where it was clicked, not on the arc",
            (g.EndPoint - V(75, -10, 0)).Length < 1.5 * si.mm_per_pixel(sk()),
            g.EndPoint,
        )
        h.check(
            "H ...from the arc's middle",
            (g.StartPoint - middle(s["arc4"])).Length < 1e-7,
            g.StartPoint,
        )
    st.sketch_ok("H")


# == I: Trim cuts the held arc ===================================================================
def i_key():
    Gui.Selection.clearSelection()
    s["i_point"] = sk().getPoint(s["q"], 1)
    s["i_hidden"] = len(hidden_lines())
    h.press("t")


def i_click():
    h.check("Trim runs", st.tool_title() == "Trim", st.tool_title())
    a = math.radians(40)
    st.click(V(10 * math.cos(a), -60 + 10 * math.sin(a), 0))


def i_check():
    st.esc()
    a = sk().Geometry[s["arc5"]]
    h.check(
        "I the arc's end piece went",
        abs(math.degrees(a.FirstParameter) - 60.0) < 1e-6,
        (math.degrees(a.FirstParameter), math.degrees(a.LastParameter)),
    )
    h.check("I the hold went with the cut", held(s["arc5"]) == [], held(s["arc5"]))
    h.check(
        "I ...its helpers too",
        len(hidden_lines()) == s["i_hidden"] - 2,
        (hidden_lines(), s["i_hidden"]),
    )
    h.check(
        "I ...the point stays where it was",
        (sk().getPoint(s["q"], 1) - s["i_point"]).Length < 1e-7,
        sk().getPoint(s["q"], 1),
    )
    st.sketch_ok("I")


def i_undo():
    st.undo()


def i_undone():
    h.check("I Ctrl+Z: the arc and its hold are back", len(held(s["arc5"])) == 1)


# == G: save and reopen ======================================================================
def g_finish():
    s["sk_name"] = sk().Name
    h.ribbon("Finish Sketch")


def g_save():
    h.check("G left the sketch", h.in_sketch() is None)
    doc = App.ActiveDocument
    path = os.path.join(tempfile.mkdtemp(prefix="f180-arc-middle-"), "arc_middle.FCStd")
    s["path"] = path
    doc.saveAs(path)
    App.closeDocument(doc.Name)


def g_reopen():
    App.openDocument(s["path"])


g_reopen.done = (
    lambda: App.ActiveDocument is not None
    and App.ActiveDocument.getObject(s.get("sk_name", "")) is not None
)
g_reopen.done_what = "the saved design is open"


def g_reopened():
    sketch = App.ActiveDocument.getObject(s["sk_name"])
    s["sk"] = sketch
    App.ActiveDocument.recompute()
    found = am().groups(sketch)
    h.check("G reopened: the five midpoints are found again", len(found) == 5, found)
    h.check(
        "G ...FreeCAD drawing none of their constraints",
        all(shown(g) == [] for g in found),
        [shown(g) for g in found],
    )
    for g in found:
        p = sketch.getPoint(*g.point)
        h.check("G ...each point at its arc's middle", (p - middle(g.arc)).Length < 1e-6)
    st.sketch_ok("G")


# == J: a design saved before ====================================================================
FIXTURE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "fixtures",
    "before_arc_midpoint.FCStd",
)


def j_open():
    import shutil

    path = os.path.join(tempfile.mkdtemp(prefix="f180-arc-old-"), "before_arc_midpoint.FCStd")
    shutil.copy(FIXTURE, path)
    App.openDocument(path)
    h.fit()


j_open.done = (
    lambda: App.ActiveDocument is not None
    and App.ActiveDocument.getObject("Sketch") is not None
    and "before_arc" in App.ActiveDocument.FileName
)
j_open.done_what = "the old design is open"


def j_old():
    sketch = App.ActiveDocument.getObject("Sketch")
    h.check("J saved before: the old form", len(am().old_groups(sketch)) == 1)
    s["j_point"] = sketch.getPoint(1, 1)


def j_edit():
    si.browser_double_click("Sketch")


j_edit.done = lambda: h.in_sketch() is not None and not am().old_groups(h.in_sketch())
j_edit.done_what = "the sketch open, its midpoint updated"


def j_updated():
    sketch = h.in_sketch()
    s["sk"] = sketch
    h.check("J opened for editing: today's form", len(am().groups(sketch)) == 1)
    h.check(
        "J ...the point where it was",
        (sketch.getPoint(1, 1) - s["j_point"]).Length < 1e-7,
        sketch.getPoint(1, 1),
    )
    seen = visible_construction()
    h.check("J ...no construction line shown", seen == [], seen)
    st.sketch_ok("J")


def j_undo():
    st.undo()


def j_undone():
    sketch = App.ActiveDocument.getObject("Sketch")
    h.check("J Ctrl+Z: the old form back (one step)", len(am().old_groups(sketch)) == 1)


h.run(
    "sketch_arc_middle",
    si.watched(
        st.start_steps("SketchArcMiddle")
        + [
            reference,
            a_tool,
            a_centre,
            a_end,
            a_width,
            a_check,
            b_change,
            b_check,
            c_select,
            c_selected,
            c_delete,
            c_deleted,
            c_undo,
            c_undone,
            c_redo,
            c_redone,
            c_undo_again,
            c_back,
            d_key,
            d_first,
            d_second,
            d_check,
            e_open,
            e_pick,
            e_check,
            f_select,
            f_selected,
            f_delete,
            f_deleted,
            f_undo,
            f_undone,
            h_key,
            h_first,
            h_second,
            h_check,
            i_key,
            i_click,
            i_check,
            i_undo,
            i_undone,
            g_finish,
            g_save,
            g_reopen,
            g_reopened,
            j_open,
            j_old,
            j_edit,
            j_updated,
            j_undo,
            j_undone,
        ]
    ),
    paced_by="state",
)
