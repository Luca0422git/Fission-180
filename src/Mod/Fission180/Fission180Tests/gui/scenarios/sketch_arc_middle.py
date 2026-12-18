# SPDX-License-Identifier: LGPL-2.1-or-later
"""A point clicked on the middle of an arc is held at its middle, as Fusion's Midpoint
constraint does (known issue until 0.1.0-beta.4.5.x: "put on the arc but not held at its
middle", the Carabiner's slot end). fission180/sketch_arc_middle.py; real clicks and keys.

A sketch on XY with a half circle about the origin (radius 20, its middle (0, 20): a
slot's end, as the Carabiner's), a second arc about (60, 0) (radius 10, its middle (60, 10);
construction), a third about (-50, -30) and a loose point.

A  Center to Center Slot from the arc's centre to 2 px off its middle (the triangle glyph),
   then the width: the slot's far end is exactly at the middle and held there (one group:
   two hidden helper lines, one constraint shown, the point on the arc).
B  The arc's end dragged with the mouse: the slot's end follows the arc's new middle.
C  The shown constraint selected, Del: the whole midpoint goes (no hidden line, no
   constraint of it left), in one step: Ctrl+Z brings all of it back, Ctrl+Y takes it again,
   Ctrl+Z back.
D  FreeCAD's Line tool (L) from 2 px off the second arc's middle: held there too.
E  The Midpoint constraint tool: the loose point, then the third arc: held at its middle,
   no construction line shown.
F  The second arc clicked and deleted: its midpoint's helper and constraints go with it
   (no hidden line left over); Ctrl+Z back.
G  Finish Sketch, save, close, open: the three midpoints are found again, each with one
   constraint shown; the sketch solves cleanly.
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
    # (construction, as sketch_snaps D: FreeCAD's Line tool started on a solid arc's
    # middle may make the line tangent to it on its own)
    s["arc2"] = sketch.addGeometry(
        Part.ArcOfCircle(
            Part.Circle(V(60, 0, 0), V(0, 0, 1), 10), math.radians(20), math.radians(160)
        ),
        True,
    )
    s["arc3"] = sketch.addGeometry(
        Part.ArcOfCircle(
            Part.Circle(V(-50, -30, 0), V(0, 0, 1), 10), math.radians(200), math.radians(340)
        )
    )
    s["p"] = sketch.addGeometry(Part.Point(V(-30, -45, 0)))
    sketch.addConstraint(
        [
            Sketcher.Constraint("Coincident", s["arc"], 3, -1, 1),
            Sketcher.Constraint("DistanceX", s["arc2"], 3, 60.0),
            Sketcher.Constraint("DistanceY", s["arc2"], 3, 0.0),
        ]
    )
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
        "A the helper lines are hidden", hidden_lines() == sorted(group.helpers), hidden_lines()
    )
    h.check(
        "A one constraint shown, the point on the arc",
        shown(group) == [group.shown] and sk().Constraints[group.shown].Type == "PointOnObject",
        shown(group),
    )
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
    Gui.Selection.addSelection(
        App.ActiveDocument.Name, sk().Name, "Constraint%d" % (group.shown + 1)
    )


def c_delete():
    h.press(QtCore.Qt.Key_Delete)


def c_deleted():
    h.check("C Del: no midpoint left on the arc", held(s["arc"]) == [], held(s["arc"]))
    h.check("C ...no hidden helper line left", hidden_lines() == [], hidden_lines())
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
    h.check("C Ctrl+Y: deleted again", held(s["arc"]) == [] and hidden_lines() == [])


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
    st.click(V(52, 24, 0))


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
    h.check("D one constraint shown", len(shown(group)) == 1, shown(group))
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
    h.check("E one constraint shown", len(shown(found[0])) == 1)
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
    h.check("F two midpoints left", len(am().groups(sk())) == 2, am().groups(sk()))
    st.sketch_ok("F")


def f_undo():
    st.undo()


def f_undone():
    h.check("F Ctrl+Z: three midpoints again", len(am().groups(sk())) == 3, am().groups(sk()))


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
    h.check("G reopened: the three midpoints are found again", len(found) == 3, found)
    h.check(
        "G ...each with one constraint shown",
        all(len(shown(g)) == 1 for g in found),
        [shown(g) for g in found],
    )
    for g in found:
        p = sketch.getPoint(*g.point)
        h.check("G ...each point at its arc's middle", (p - middle(g.arc)).Length < 1e-6)
    st.sketch_ok("G")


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
            g_finish,
            g_save,
            g_reopen,
            g_reopened,
        ]
    ),
    paced_by="state",
)
