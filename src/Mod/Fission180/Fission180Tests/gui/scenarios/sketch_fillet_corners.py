# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketch Fillet: several corners at once, and a corner shows when the pointer is on it
(Luca, 2026-11-02: "sketching a fillet does not let me select multiple edges. also, corners
dont give any physical feedback to tell the user that the corner is being hovered over.
there should be a snap point and the corner should be highlighted").

A 40 x 30 rectangle with its corners at (0, 0), (40, 0), (40, 30), (0, 30).

A  MODIFY > Fillet, the pointer on the corner (40, 0): both of its sides light up with the
   arc it would get, and the snap dot sits on the corner. Off the corners, on a side: only
   that side lights up, no dot.
B  A click on the corner (0, 0), then on (40, 0) and (40, 30): three corners picked (the
   FILLET panel since 2026-11-10: the pointer never sizes the radius); the radius starts at
   a guess (a fifth of the shortest side: 6); type 5, Enter (OK): three arcs of radius 5, one
   Radius dimension 5 and the other two Equal to the first; the sketch solves; the Fillet
   ends. Ctrl+Z takes all three back in one step; Ctrl+Y brings them again.
C  The Radius dimension set to 3: all three arcs follow (they stay equal).
D  A second rectangle 40 x 30 at x = 60: its corners (60, 0) and (100, 0) share the
   bottom side; type 25, Tab: held at 20 (each fillet alone could be 30; together they use
   the 40 mm side up: 2026-12-15, it kept 1 % back before, 19.8, and left a stub), the
   panel says so; Enter: two arcs of 20 meeting at (80, 0), the used-up side gone (no
   stub, no construction line), and the pointer says so.
E  Luca's tab (the verifier, 2026-12-16), fully dimensioned at x 120-140, y -60 to -26: its
   4 mm tab's four corners clicked as a person reads them (top left, top right, bottom left,
   bottom right), 2, Tab, Enter (as the verifier did): four arcs of exactly R2, one Radius 2
   that drives and the other three Equal to it; the tab's three 4 mm dimensions (its sides,
   used up) are references now, and the pointer says so; nothing redundant (OK left the
   Radius redundant), no construction line.
   The radius arrow stands on the first corner's arc and points down across the tab, over
   the bottom right corner (checked: the arrow's own hit test takes that corner's pixel).
   On that corner the corner wins (2026-12-16; before, the click grabbed the arrow and the
   corner could not be picked): it lights up with its arc, the dot sits on it, the arrow
   stays unlit, and the click picks it. Further along the arrow, off the corners, the arrow
   still lights up and a press there grabs it.
F  A D drawn the natural way (the verifier, 2026-12-16), fully dimensioned at x 160-176: the
   line (160,-8) up to (160,8), the arc (centre (166,0), R10) round to the right, stored from
   (160,-8): the two start together and end together. Its top corner first: hovered, it
   lights up with its arc there (not at the bottom); clicked, 2, Tab, Enter: one arc of exactly
   R2 at the top, tangent to both, the line's own Height (16) kept, nothing redundant, the
   degrees of freedom not more, the tool ended without "the sketch did not take the fillet"
   (FreeCAD's fillet only rounded the corner where they start; it was refused until then).
   Ctrl+Z takes it back in one step, Ctrl+Y brings it again. Then the bottom corner the same
   way: two R2 arcs, the D's line and arc where they were.
G  The same D at x 190-206, the other order and in one go: its bottom corner clicked, then
   its top one, 2, Tab, Enter: two R2 arcs (one Radius, the other Equal), both tangent, its
   Height kept, nothing redundant; Ctrl+Z takes both back in one step, Ctrl+Y again.
H  A D at x 230-246 tied at its top corner (where the line and the arc end, so FreeCAD's
   fillet needs one start moved off the joint) to a blocked point there (Coincident); free to
   grow round it (1 degree of freedom). Its top corner clicked, 2, Tab, Enter, in the open
   sketch: one R2 arc there, nothing redundant, the degrees of freedom as before (2 more: the
   tie was lost, 2026-12-16), the old corner point still Coincident with the blocked point;
   its bottom corner dragged 3 mm down: the D grows, the old corner stays on the blocked
   point and the line and the arc still run through it.
"""

import FreeCAD as App

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s


def rectangle(x0, y0, w, hh):
    import Part
    import Sketcher

    sk = st.sketch()
    p = [V(x0, y0, 0), V(x0 + w, y0, 0), V(x0 + w, y0 + hh, 0), V(x0, y0 + hh, 0)]
    geos = [sk.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4])) for i in range(4)]
    for i in range(4):
        sk.addConstraint(Sketcher.Constraint("Coincident", geos[i], 2, geos[(i + 1) % 4], 1))
    sk.addConstraint(Sketcher.Constraint("Horizontal", geos[0]))
    sk.addConstraint(Sketcher.Constraint("Horizontal", geos[2]))
    sk.addConstraint(Sketcher.Constraint("Vertical", geos[1]))
    sk.addConstraint(Sketcher.Constraint("Vertical", geos[3]))
    sk.addConstraint(Sketcher.Constraint("DistanceX", geos[0], 1, geos[0], 2, w))
    sk.addConstraint(Sketcher.Constraint("DistanceY", geos[1], 1, geos[1], 2, hh))
    sk.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, geos[0], 1, x0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, geos[0], 1, y0))
    return geos


def shapes():
    s["r1"] = rectangle(0.0, 0.0, 40.0, 30.0)
    s["r2"] = rectangle(60.0, 0.0, 40.0, 30.0)
    App.ActiveDocument.recompute()
    st.sketch().solve()
    h.fit(iso=False)


def arcs():
    sk = st.sketch()
    return [(i, g) for i, g in enumerate(sk.Geometry) if g.TypeId == "Part::GeomArcOfCircle"]


def tool_dot():
    t = st.tool()
    dot = t.preview.drawn().get("dot") if t is not None else []
    return dot[0] if dot else None


def told():
    """What was said by the pointer last (a note once the tool has ended)."""
    from fission180 import commands

    return commands._TOLD["msg"] or ""


def panel_note():
    import FreeCADGui as Gui
    from PySide import QtWidgets

    w = Gui.getMainWindow().findChild(QtWidgets.QLabel, "Fission180SketchFilletPanelMessage")
    return w.text() if w is not None and w.isVisible() else ""


# == A ==================================================================================
def a_fillet():
    si.menu_item("MODIFY", "Fillet")


def a_hover():
    h.check("A Fission 180's Fillet runs", st.tool_title() == "Fillet", st.tool_title())
    st.hover(V(40.3, 0.4, 0))


def a_hover_check():
    drawn = st.preview()
    marks = drawn.get("marks", [])  # (lit, not picked: nothing is picked by hovering)
    h.check("A both sides and the arc light up", len(marks) == 3, len(marks))
    h.check("A ...with the arc it would get", any(len(m) > 2 for m in marks), marks)
    h.check("A nothing picked by hovering", not drawn.get("picked") and not drawn.get("curves"), drawn)
    dot = tool_dot()
    h.check(
        "A the dot on the corner",
        dot is not None and abs(dot[0] - 40) < 1e-6 and abs(dot[1]) < 1e-6,
        dot,
    )
    h.shot("A-corner-hover")
    st.hover(V(20, 0.3, 0))


def a_side_check():
    drawn = st.preview()
    h.check("A on a side: only that side lights up", len(drawn.get("marks", [])) == 1, drawn)
    h.check("A ...no arc", not drawn.get("curves"), drawn.get("curves"))
    h.check("A ...no dot", tool_dot() is None, tool_dot())


# == B ==================================================================================
def b_first():
    s["n"] = len(st.sketch().Geometry)
    st.click(V(0, 0, 0), towards=V(-1.0, -0.6, 0))


def b_second():
    t = st.tool()
    h.check("B the first corner picked", t is not None and len(t.corners) == 1)
    st.click(V(40, 0, 0), towards=V(1.0, -0.6, 0))


def b_third():
    t = st.tool()
    h.check(
        "B the second corner is added", t is not None and len(t.corners) == 2, t and t.corners
    )
    st.click(V(40, 30, 0), towards=V(1.0, 0.6, 0))


def b_away():
    t = st.tool()
    h.check("B three corners picked", t is not None and len(t.corners) == 3, t and t.corners)
    st.hover(V(20, 15, 0))  # into the middle: the pointer no longer sizes them


def b_type():
    f = st.field("radius")
    shown = f.value if f is not None else None
    h.check(
        "B the radius holds wherever the pointer is (a fifth of 30: 6)", st.near(shown, 6.0), shown
    )
    h.shot("B-three-corners")
    st.keys("5\n")


def b_check():
    found = arcs()
    h.check("B three arcs", len(found) == 3, found)
    h.check(
        "B all of radius 5",
        all(st.near(g.Radius, 5.0) for _i, g in found),
        [g.Radius for _i, g in found],
    )
    sk = st.sketch()
    radius = [c for c in sk.Constraints if c.Type == "Radius"]
    equal = [c for c in sk.Constraints if c.Type == "Equal"]
    h.check(
        "B one Radius dimension of 5", len(radius) == 1 and st.near(radius[0].Value, 5.0), radius
    )
    h.check("B the other two Equal to it", len(equal) == 2, equal)
    st.sketch_ok("B")
    h.check("B Enter (OK) ended the Fillet", st.tool() is None, st.tool_title())
    s["dim"] = [i for i, c in enumerate(sk.Constraints) if c.Type == "Radius"]
    st.esc()
    st.undo()


def b_undone():
    h.check("B Ctrl+Z takes the three back in one step", len(arcs()) == 0, arcs())
    st.redo()


def b_redone():
    h.check("B Ctrl+Y brings them again", len(arcs()) == 3, arcs())


# == C ==================================================================================
def c_change():
    sk = st.sketch()
    index = [i for i, c in enumerate(sk.Constraints) if c.Type == "Radius"][0]
    App.ActiveDocument.openTransaction("radius 3")
    sk.setDatum(index, App.Units.Quantity("3 mm"))
    App.ActiveDocument.commitTransaction()
    App.ActiveDocument.recompute()


def c_check():
    found = arcs()
    h.check(
        "C all three follow the dimension (3)",
        len(found) == 3 and all(st.near(g.Radius, 3.0) for _i, g in found),
        [g.Radius for _i, g in found],
    )
    st.sketch_ok("C")


# == D ==================================================================================
def d_fillet():
    si.menu_item("MODIFY", "Fillet")


def d_first():
    s["before"] = len(arcs())
    st.click(V(60, 0, 0), towards=V(-1.0, -0.6, 0))


def d_second():
    st.click(V(100, 0, 0), towards=V(1.0, -0.6, 0))


def d_type():
    t = st.tool()
    h.check("D two corners sharing the bottom side", t is not None and len(t.corners) == 2)
    st.keys("25\t")


def d_held():
    t = st.tool()
    h.check("D 25 is held at 20 exactly", t is not None and t.held() == 20.0, t and t.held())
    h.check("D ...the panel says so", "limited to 20" in panel_note(), panel_note())
    st.enter()


def d_check():
    new = arcs()[s["before"] :]
    h.check("D two arcs", len(new) == 2, new)
    h.check(
        "D held at 20 (they use the 40 mm side up and meet in its middle)",
        len(new) == 2 and all(abs(g.Radius - 20.0) < 1e-9 for _i, g in new),
        [g.Radius for _i, g in new],
    )
    ends = [p for _i, g in new for p in (g.StartPoint, g.EndPoint)]
    h.check("D ...at (80, 0)", sum(1 for p in ends if st.vnear(p, V(80, 0, 0), 1e-9)) == 2, ends)
    sk = st.sketch()
    lines = [(i, g) for i, g in enumerate(sk.Geometry) if g.TypeId == "Part::GeomLineSegment"]
    bottom = [
        i
        for i, g in lines
        if abs(g.StartPoint.y) < 1e-9 and abs(g.EndPoint.y) < 1e-9 and g.StartPoint.x > 59
    ]
    legs = [i for i, _g in lines if sk.getConstruction(i)]
    h.check(
        "D the used-up side is gone: no stub, no construction line",
        not bottom and not legs,
        (bottom, legs),
    )
    h.settle("the note")
    h.check("D ...and the pointer says so", "limited to 20" in told(), told())
    st.sketch_ok("D")
    h.check("D no redundant constraint", not sk.RedundantConstraints, list(sk.RedundantConstraints))
    st.esc()


# == E ==================================================================================
TAB = [(120, -60), (140, -60), (140, -30), (132, -30), (132, -26), (128, -26), (128, -30), (120, -30)]


def e_tab():
    """Luca's tab, as the verifier drew it: 8 lines, joined, level / upright, its first corner
    placed from the origin, the lengths of lines 0-5 (degrees of freedom 0)."""
    import Part
    import Sketcher

    sk = st.sketch()
    first = len(sk.Geometry)
    n = len(TAB)
    for k in range(n):
        a, b = TAB[k], TAB[(k + 1) % n]
        sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    cons = [Sketcher.Constraint("Coincident", first + k, 2, first + (k + 1) % n, 1) for k in range(n)]
    for k in range(n):
        a, b = TAB[k], TAB[(k + 1) % n]
        cons.append(Sketcher.Constraint("Horizontal" if a[1] == b[1] else "Vertical", first + k))
    cons.append(Sketcher.Constraint("DistanceX", -1, 1, first, 1, 120.0))
    cons.append(Sketcher.Constraint("DistanceY", -1, 1, first, 1, -60.0))
    for k in range(6):
        a, b = TAB[k], TAB[(k + 1) % n]
        kind = "DistanceX" if a[1] == b[1] else "DistanceY"
        value = float(b[0] - a[0]) if a[1] == b[1] else float(b[1] - a[1])
        cons.append(Sketcher.Constraint(kind, first + k, value))
    sk.addConstraint(cons)
    App.ActiveDocument.recompute()
    s["tab_before"] = len(arcs())
    h.fit(iso=False)


e_tab.done = lambda: st.sketch().solve() == 0
e_tab.done_what = "the tab to solve"


def e_fillet():
    si.menu_item("MODIFY", "Fillet")


def radius_arrow():
    t = st.tool()
    if t is None or t.arrows is None:
        return None
    a = t.arrows.items.get("radius")
    return a if a is not None and a.attached else None


def on_arrow(point):
    """The name of the arrow whose grab zone covers the sketch point's pixel (the tool's own
    hit test, in the arrows' pixels), or None."""
    t, a = st.tool(), radius_arrow()
    if t is None or a is None:
        return None
    return t.arrows.at(a._screen(point))


def e_first():  # (the tab's corners as a person reads them: top left first)
    st.click(V(128, -26, 0), towards=V(-1.0, 0.6, 0))


def e_second():
    t = st.tool()
    h.check("E the first tab corner picked", t is not None and len(t.corners) == 1, t and t.corners)
    st.click(V(132, -26, 0), towards=V(1.0, 0.6, 0))


def e_third():
    t = st.tool()
    h.check("E the second tab corner picked", t is not None and len(t.corners) == 2, t and t.corners)
    st.click(V(128, -30, 0), towards=V(-1.0, 0.3, 0))


def e_under_arrow():
    t = st.tool()
    h.check("E the third tab corner picked", t is not None and len(t.corners) == 3, t and t.corners)
    a = radius_arrow()
    h.check(
        "E the radius arrow lies over the bottom right corner (132, -30)",
        on_arrow(V(132, -30, 0)) == "radius",
        a and (a.foot, a.tip(), a._screen((132, -30))),
    )
    st.hover(V(132, -30, 0), towards=V(1.0, 0.3, 0))


def e_corner_wins():
    t = st.tool()
    hover = t.hover if t is not None else None
    h.check(
        "E on it, the corner wins: it is what a click takes",
        hover is not None and hover[0] == "corner" and st.near(hover[3][0], 132) and st.near(hover[3][1], -30),
        hover,
    )
    marks = st.preview().get("marks", [])
    h.check("E ...its two sides and its arc light up", len(marks) == 3, len(marks))
    dot = tool_dot()
    h.check(
        "E ...the dot sits on it",
        dot is not None and st.near(dot[0], 132) and st.near(dot[1], -30),
        dot,
    )
    a = radius_arrow()
    h.check("E ...and the arrow stays unlit", a is not None and not a.hot, a and a.hot)
    h.shot("E-corner-under-arrow")
    st.click(V(132, -30, 0), towards=V(1.0, 0.3, 0))


def e_arrow_elsewhere():
    t = st.tool()
    h.check(
        "E the corner under the arrow is picked (the click did not grab the arrow)",
        t is not None and len(t.corners) == 4 and t._grab is None,
        t and (t.corners, t._grab),
    )
    a = radius_arrow()
    if not h.check("E the arrow is still there", a is not None):
        return
    # the point on the arrow farthest from every corner on the screen (the whole 4 mm tab is
    # under 20 px wide at this zoom): there no corner snaps, so the arrow is what a press takes
    from fission180 import sketch_infer

    reach = sketch_infer.snap_pixels() + 2.0

    def farthest():
        a = radius_arrow()
        corners = [a._screen(c) for c in TAB]
        foot, tip = a.foot, a.tip()
        best = (0.0, None, None)
        for n in range(10, 91):
            share = n / 100.0
            p = (foot[0] + share * (tip[0] - foot[0]), foot[1] + share * (tip[1] - foot[1]))
            q = a._screen(p)
            gap = min(((q[0] - c[0]) ** 2 + (q[1] - c[1]) ** 2) ** 0.5 for c in corners)
            if gap > best[0]:
                best = (gap, V(p[0], p[1], 0), q)
        return best, corners

    best, corners = farthest()
    for _ in range(3):
        if best[0] > reach:
            break
        # 2026-12-18: at the fitted zoom the whole tab is about 14 px wide and the arrow's
        # farthest point from its corners was 9.9 px, short of the 10 px reach (snap 8 + 2),
        # so the check failed every run; zoomed in on the tab (the arrow keeps its size on the
        # screen, the corners spread out) a point of the arrow away from them exists
        cam = h.view().getCameraNode()
        centre = st.g(V(130, -28, 0))
        at = cam.position.getValue()
        cam.position.setValue(centre.x, centre.y, at[2])
        cam.height.setValue(cam.height.getValue() * 0.6)
        h.view_still()
        best, corners = farthest()
    a = radius_arrow()
    foot, tip = a.foot, a.tip()
    s["off"] = best[1] if best[0] > reach else None
    if not h.check(
        "E a point on the arrow away from the corners",
        s["off"] is not None and t.arrows.at(best[2]) == "radius",
        (best, reach, a._screen(foot), a._screen(tip), corners),
    ):
        return
    st.hover(s["off"], towards=V(0.0, -1.0, 0))


def e_arrow_lit():
    if s.get("off") is None:
        return  # (no such point: said in e_arrow_elsewhere)
    t = st.tool()
    a = radius_arrow()
    h.check("E ...there the arrow lights up (it is grabbed there)", a is not None and a.hot, a and a.hot)
    h.check("E ...and no corner is lit", t is not None and t.hover is None, t and t.hover)
    pos = st.press(s["off"])
    t = st.tool()
    h.check("E ...and a press there grabs it", t is not None and t._grab is not None, t and t._grab)
    st.release(pos)  # (not moved: the radius stays)
    st.hover(V(130, -40, 0))  # off the arrow again


def e_type():
    t = st.tool()
    h.check(
        "E the four tab corners picked",
        t is not None and len(t.corners) == 4,
        t and (t.corners, t.pending, t.prompt()),
    )
    st.keys("2\t")


def e_held():
    t = st.tool()
    h.check("E R2 is made as asked (exactly)", t is not None and t.held() == 2.0, t and t.held())
    st.enter()


def e_check():
    sk = st.sketch()
    new = arcs()[s["tab_before"] :]
    h.check("E four arcs", len(new) == 4, new)
    h.check(
        "E all exactly R2", all(abs(g.Radius - 2.0) < 1e-9 for _i, g in new), [g.Radius for _i, g in new]
    )
    mine = {i for i, _g in new}
    radius = [c for c in sk.Constraints if c.Type == "Radius" and c.First in mine]
    equal = [c for c in sk.Constraints if c.Type == "Equal" and {c.First, c.Second} <= mine]
    h.check(
        "E one Radius 2, and it drives (the radius asked for)",
        len(radius) == 1 and radius[0].Driving and st.near(radius[0].Value, 2.0),
        [(c.Value, c.Driving) for c in radius],
    )
    h.check("E the other three Equal to it", len(equal) == 3 and all(c.Driving for c in equal), equal)
    refs = [c for c in sk.Constraints if c.Type in ("DistanceX", "DistanceY") and not c.Driving]
    h.check(
        "E the tab's three 4 mm dimensions are references (the radius sets them)",
        len(refs) == 3 and all(st.near(abs(c.Value), 4.0) for c in refs),
        [(c.Type, c.Value) for c in refs],
    )
    st.sketch_ok("E")
    h.check(
        "E nothing partly redundant",
        not list(getattr(sk, "PartiallyRedundantConstraints", []) or []),
    )
    legs = [
        i
        for i, g in enumerate(sk.Geometry)
        if g.TypeId == "Part::GeomLineSegment" and sk.getConstruction(i) and g.StartPoint.y < -20
    ]
    h.check("E no construction line left on the tab", not legs, legs)
    h.settle("the note")
    h.check("E ...and the pointer says which are references", "references" in told(), told())
    st.esc()


# == F, G ===============================================================================
def dee_points(x0):
    """The D at x0: its top and bottom corners, and where the R2 arcs' centres go."""
    top, bottom = V(x0, 8, 0), V(x0, -8, 0)
    centres = {"top": V(x0 + 2, 48 ** 0.5, 0), "bottom": V(x0 + 2, -(48 ** 0.5), 0)}
    return top, bottom, centres


def dee_shape(x0, name):
    """The verifier's D at x0: the line (x0,-8)-(x0,8), the arc about (x0 + 6, 0), R10, from
    (x0,-8) anticlockwise round to (x0,8) (the two start together and end together); upright,
    its own Height 16 (named `name`), the arc's centre and radius dimensioned (degrees of
    freedom 0). Returns (line, arc)."""
    import math

    import Part
    import Sketcher

    top, bottom, _c = dee_points(x0)
    sk = st.sketch()
    line = sk.addGeometry(Part.LineSegment(bottom, top))
    circle = Part.Circle(V(x0 + 6, 0, 0), V(0, 0, 1), 10.0)
    arc = sk.addGeometry(
        Part.ArcOfCircle(circle, math.atan2(-8, -6), math.atan2(8, -6) + 2 * math.pi)
    )
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", arc, 1, line, 1),
            Sketcher.Constraint("Coincident", arc, 2, line, 2),
            Sketcher.Constraint("Vertical", line),
            Sketcher.Constraint("Radius", arc, 10.0),
            Sketcher.Constraint("DistanceX", -1, 1, arc, 3, x0 + 6.0),
            Sketcher.Constraint("DistanceY", -1, 1, arc, 3, 0.0),
        ]
    )
    index = sk.addConstraint(Sketcher.Constraint("DistanceY", line, 16.0))
    sk.renameConstraint(index, name)
    App.ActiveDocument.recompute()
    return line, arc


def dee_fillets(x0):
    """The R2 arcs at the corners of the D at x0: {"top" / "bottom": (index, arc)}."""
    _t, _b, centres = dee_points(x0)
    out = {}
    for i, g in arcs():
        for name, centre in centres.items():
            if abs(g.Radius - 2.0) < 1e-9 and st.vnear(g.Center, centre, 1e-6):
                out[name] = (i, g)
    return out


def dee_ends(d):
    sk = st.sketch()
    return [p for i in d for p in (sk.Geometry[i].StartPoint, sk.Geometry[i].EndPoint)]


def dee_tangent(arc, d):
    """The arc is tangent, at each end, to the D's line or its R10 arc (`d`: their indices),
    whichever ends there."""
    sk = st.sketch()
    ok = True
    for p in (arc.StartPoint, arc.EndPoint):
        radial = p - arc.Center
        for i in d:
            g = sk.Geometry[i]
            if min((p - g.StartPoint).Length, (p - g.EndPoint).Length) > 1e-9:
                continue
            if g.TypeId == "Part::GeomLineSegment":
                t = g.EndPoint - g.StartPoint
            else:
                q = p - g.Center
                t = V(-q.y, q.x, 0)
            ok = ok and abs(t.dot(radial)) <= 1e-9 * t.Length * radial.Length
            break
        else:
            ok = False
    return ok


def dee_height(name):
    """(type, value, driving, what it measures) of the D's Height dimension `name`."""
    sk = st.sketch()
    found = [c for c in sk.Constraints if c.Name == name]
    if len(found) != 1:
        return None
    c = found[0]
    a, b = sk.getPoint(c.First, int(c.FirstPos)), sk.getPoint(c.Second, int(c.SecondPos))
    return c.Type, c.Value, bool(c.Driving), b.y - a.y


def dee_fillet():
    sk = st.sketch()
    sk.solve()
    s["d_dof"] = sk.DoF
    si.menu_item("MODIFY", "Fillet")


def dee_type():
    t = st.tool()
    h.check(
        "%s the D's corner(s) picked" % s["d_tag"],
        t is not None and len(t.corners) == s["d_count"],
        t and t.corners,
    )
    st.keys("2\t")


def dee_enter():
    t = st.tool()
    h.check("%s R2 as asked" % s["d_tag"], t is not None and t.held() == 2.0, t and t.held())
    st.enter()


def dee_made(tag, x0, d, name, want):
    """After the fillet(s) on the D at x0: the R2 arcs `want` ({"top", ...}), each tangent;
    the corners rounded, the others still sharp; the Height still measuring 16; the sketch
    clean; not more degrees of freedom; the tool ended and the fillet taken."""
    sk = st.sketch()
    found = dee_fillets(x0)
    h.check(
        "%s arcs of exactly R2 at %s only" % (tag, sorted(want)), set(found) == set(want), found
    )
    h.check(
        "%s ...tangent to the line and the arc" % tag,
        all(dee_tangent(g, d) for _i, g in found.values()),
    )
    top, bottom, _c = dee_points(x0)
    ends = dee_ends(d)
    for which, corner in (("top", top), ("bottom", bottom)):
        sharp = any(st.vnear(p, corner) for p in ends)
        h.check(
            "%s the %s corner %s" % (tag, which, "rounded" if which in want else "still sharp"),
            sharp == (which not in want),
            ends,
        )
    height = dee_height(name)
    h.check(
        "%s %s kept: 16, driving, measuring 16" % (tag, name),
        height is not None and height[1] == 16.0 and height[2] and st.near(height[3], 16.0, 1e-9),
        height,
    )
    st.sketch_ok(tag)
    sk.solve()
    h.check("%s degrees of freedom not more" % tag, sk.DoF <= s["d_dof"], (s["d_dof"], sk.DoF))
    h.check("%s Enter (OK) ended the Fillet" % tag, st.tool() is None, st.tool_title())
    h.check("%s ...and it was taken" % tag, "did not take" not in told(), told())


F_X, G_X = 160.0, 190.0


def f_shape():
    s["f"] = dee_shape(F_X, "Height")
    h.fit(iso=False)


f_shape.done = lambda: st.sketch().solve() == 0
f_shape.done_what = "the D to solve"


def f_hover_top():
    h.check("F Fission 180's Fillet runs", st.tool_title() == "Fillet", st.tool_title())
    s["d_tag"], s["d_count"] = "F", 1
    st.hover(dee_points(F_X)[0], towards=V(-1.0, 0.6, 0))


def f_top():
    top, bottom, _c = dee_points(F_X)
    t = st.tool()
    hover = t.hover if t is not None else None
    h.check(
        "F the D's top corner lights up as a corner",
        hover is not None and hover[0] == "corner" and st.vnear(V(*hover[3], 0), top),
        hover,
    )
    marks = st.preview().get("marks", [])

    def by(corner):  # lit polylines lying wholly within 4 mm of the corner: its arc
        return [
            m
            for m in marks
            if len(m) > 2
            and all(((x - corner.x) ** 2 + (y - corner.y) ** 2) ** 0.5 < 4 for x, y in m)
        ]

    h.check(
        "F ...with its arc at the top corner (not the bottom one)",
        len(by(top)) == 1 and not by(bottom),
        [(m[0], m[-1]) for m in marks],
    )
    st.click(top, towards=V(-1.0, 0.6, 0))


def f_check_top():
    dee_made("F (top)", F_X, s["f"], "Height", {"top"})
    h.shot("F-D-top-corner")
    st.esc()
    st.undo()


def f_undone():
    h.check("F Ctrl+Z takes it back in one step", not dee_fillets(F_X), dee_fillets(F_X))
    top, bottom, _c = dee_points(F_X)
    ends = dee_ends(s["f"])
    h.check(
        "F ...both corners sharp again",
        sum(1 for p in ends if st.vnear(p, top) or st.vnear(p, bottom)) == 4,
        ends,
    )
    st.redo()


def f_redone():
    h.check("F Ctrl+Y brings it again", set(dee_fillets(F_X)) == {"top"}, dee_fillets(F_X))


def f_bottom():
    h.check("F Fission 180's Fillet runs again", st.tool_title() == "Fillet", st.tool_title())
    st.click(dee_points(F_X)[1], towards=V(-1.0, -0.6, 0))


def f_check_both():
    dee_made("F (both)", F_X, s["f"], "Height", {"top", "bottom"})
    sk = st.sketch()
    line, big = (sk.Geometry[i] for i in s["f"])
    h.check(
        "F the D's line and arc stay where they were",
        abs(line.StartPoint.x - F_X) < 1e-9
        and abs(line.EndPoint.x - F_X) < 1e-9
        and st.vnear(big.Center, V(F_X + 6, 0, 0), 1e-9)
        and abs(big.Radius - 10) < 1e-9,
        (line.StartPoint, line.EndPoint, big.Center, big.Radius),
    )
    h.shot("F-D-both-corners")
    st.esc()


def g_shape():
    s["g"] = dee_shape(G_X, "Height2")
    h.fit(iso=False)


g_shape.done = lambda: st.sketch().solve() == 0
g_shape.done_what = "the second D to solve"


def g_bottom():
    h.check("G Fission 180's Fillet runs", st.tool_title() == "Fillet", st.tool_title())
    s["d_tag"], s["d_count"] = "G", 2
    st.click(dee_points(G_X)[1], towards=V(-1.0, -0.6, 0))


def g_top():
    t = st.tool()
    h.check(
        "G the bottom corner picked first", t is not None and len(t.corners) == 1, t and t.corners
    )
    st.click(dee_points(G_X)[0], towards=V(-1.0, 0.6, 0))


def g_check():
    dee_made("G", G_X, s["g"], "Height2", {"top", "bottom"})
    sk = st.sketch()
    mine = {i for i, _g in dee_fillets(G_X).values()}
    radius = [c for c in sk.Constraints if c.Type == "Radius" and c.First in mine]
    equal = [c for c in sk.Constraints if c.Type == "Equal" and {c.First, c.Second} <= mine]
    h.check(
        "G one Radius 2 and the other arc Equal to it",
        len(radius) == 1 and st.near(radius[0].Value, 2.0) and len(equal) == 1,
        (radius, equal),
    )
    st.esc()
    st.undo()


def g_undone():
    h.check("G Ctrl+Z takes both back in one step", not dee_fillets(G_X), dee_fillets(G_X))
    st.redo()


def g_redone():
    found = dee_fillets(G_X)
    h.check("G Ctrl+Y brings both again", set(found) == {"top", "bottom"}, found)


# == H ==================================================================================
H_X = 230.0


def h_shape():
    """The D at H_X, its top corner Coincident with a blocked construction point there; upright,
    R10, nothing else (it can grow round the pinned corner)."""
    import math

    import Part
    import Sketcher

    top, bottom, _c = dee_points(H_X)
    sk = st.sketch()
    anchor = sk.addGeometry(Part.Point(top), True)
    sk.addConstraint(Sketcher.Constraint("Block", anchor))
    line = sk.addGeometry(Part.LineSegment(bottom, top))
    circle = Part.Circle(V(H_X + 6, 0, 0), V(0, 0, 1), 10.0)
    arc = sk.addGeometry(
        Part.ArcOfCircle(circle, math.atan2(-8, -6), math.atan2(8, -6) + 2 * math.pi)
    )
    sk.addConstraint(
        [
            Sketcher.Constraint("Coincident", arc, 1, line, 1),
            Sketcher.Constraint("Coincident", arc, 2, line, 2),
            Sketcher.Constraint("Vertical", line),
            Sketcher.Constraint("Radius", arc, 10.0),
            Sketcher.Constraint("Coincident", line, 2, anchor, 1),
        ]
    )
    App.ActiveDocument.recompute()
    s["h"] = (line, arc, anchor)
    h.fit(iso=False)


h_shape.done = lambda: st.sketch().solve() == 0
h_shape.done_what = "the pinned D to solve"


def h_top():
    h.check("H Fission 180's Fillet runs", st.tool_title() == "Fillet", st.tool_title())
    s["d_tag"], s["d_count"] = "H", 1
    st.click(dee_points(H_X)[0], towards=V(-1.0, 0.6, 0))


def h_corner_point():
    """The construction point at the D's old top corner (not the blocked one), or None."""
    sk = st.sketch()
    line, arc, anchor = s["h"]
    top = dee_points(H_X)[0]
    found = [
        i
        for i, g in enumerate(sk.Geometry)
        if g.TypeId == "Part::GeomPoint"
        and i != anchor
        and sk.getConstruction(i)
        and st.vnear(V(g.X, g.Y, 0), top, 1e-7)
    ]
    return found[0] if len(found) == 1 else None


def h_check():
    sk = st.sketch()
    line, arc, anchor = s["h"]
    _t, _b, centres = dee_points(H_X)
    made = [i for i, g in arcs() if abs(g.Radius - 2.0) < 1e-9 and st.vnear(g.Center, centres["top"], 1e-6)]
    h.check("H one R2 arc at the D's top corner", len(made) == 1, made)
    st.sketch_ok("H")
    sk.solve()
    h.check(
        "H degrees of freedom as before (the tie kept)", sk.DoF == s["d_dof"], (s["d_dof"], sk.DoF)
    )
    point = h_corner_point()
    ties = [
        c
        for c in sk.Constraints
        if c.Type == "Coincident" and point is not None and {c.First, c.Second} == {point, anchor}
    ]
    on = [c.Second for c in sk.Constraints if c.Type == "PointOnObject" and c.First == point]
    h.check(
        "H the old corner point is on the line and the arc, Coincident with the blocked point",
        point is not None and len(ties) == 1 and line in on and arc in on,
        (point, ties, on),
    )
    h.check("H Enter (OK) ended the Fillet", st.tool() is None, st.tool_title())
    h.check("H ...and it was taken", "did not take" not in told(), told())
    h.shot("H-pinned-D-top-corner")
    # its bottom corner dragged 3 mm down (as sketch_mirror_dialog drags: the solver's move)
    p = sk.getPoint(line, 1)
    s["h_bottom"] = p
    doc = App.ActiveDocument
    doc.openTransaction("Drag")
    sk.moveGeometry(line, 1, V(p.x, p.y - 3.0, 0), False)
    sk.solve()
    doc.commitTransaction()


def h_dragged():
    sk = st.sketch()
    line, arc, anchor = s["h"]
    moved = (sk.getPoint(line, 1) - s["h_bottom"]).Length
    point = h_corner_point()
    off = None
    if point is not None:
        q = sk.Geometry[point]
        q = V(q.X, q.Y, 0)
        lg, ag = sk.Geometry[line], sk.Geometry[arc]
        d = lg.EndPoint - lg.StartPoint
        w = q - lg.StartPoint
        off = max(abs(d.x * w.y - d.y * w.x) / d.Length, abs((q - ag.Center).Length - ag.Radius))
    h.check(
        "H dragged, the D grew round its pinned corner: the old corner point stays on the "
        "blocked point, the line and the arc still run through it",
        moved > 1.0 and point is not None and off is not None and off < 1e-9,
        (moved, point, off),
    )
    st.sketch_ok("H (dragged)")


h.run(
    "sketch_fillet_corners",
    st.start_steps("FilletCorners")
    + [
        shapes,
        a_fillet,
        a_hover,
        a_hover_check,
        a_side_check,
        b_first,
        b_second,
        b_third,
        b_away,
        b_type,
        b_check,
        b_undone,
        b_redone,
        c_change,
        c_check,
        d_fillet,
        d_first,
        d_second,
        d_type,
        d_held,
        d_check,
        e_tab,
        e_fillet,
        e_first,
        e_second,
        e_third,
        e_under_arrow,
        e_corner_wins,
        e_arrow_elsewhere,
        e_arrow_lit,
        e_type,
        e_held,
        e_check,
        f_shape,
        dee_fillet,
        f_hover_top,
        f_top,
        dee_type,
        dee_enter,
        f_check_top,
        f_undone,
        f_redone,
        dee_fillet,
        f_bottom,
        dee_type,
        dee_enter,
        f_check_both,
        g_shape,
        dee_fillet,
        g_bottom,
        g_top,
        dee_type,
        dee_enter,
        g_check,
        g_undone,
        g_redone,
        h_shape,
        dee_fillet,
        h_top,
        dee_type,
        dee_enter,
        h_check,
        h_dragged,
    ],
    paced_by="state",
)
