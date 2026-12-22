# SPDX-License-Identifier: LGPL-2.1-or-later
"""No seam lines (known issue "Seam lines"): Fusion draws no line where a round face meets
itself, nor where two faces of one surface meet (the Saturn V's thruster: a circle split in
two and extruded with a taper is two half cones), and such a line is no edge: not hovered,
not picked, not projected. Only real input (the pointer, clicks, keys).

  B1  a cylinder: a circle of radius 10 about (0, -23), extruded 20 (its seam: the line at
      x = 10, y = -23 where FreeCAD's circle starts).
  B2  the "thruster": a circle of radius 10 about (0, 31) drawn as two half arcs, extruded
      20 with a taper of -10 degrees: two half cones meeting along two lines (at x = +-10
      at the bottom).
  (Off the origin, and clicked at different heights: a click lined up with the sketch's axes
  or with the line's first point is taken by that alignment, and nothing would be projected
  on the old code either.)

  A  Seen from the right (looking along -X, the seam and one join face the eye): the 3D
     view draws no line for B1's seam nor for B2's two joins; the round edges are drawn.
     On screen the pixel on the seam has the face's colour (a pixel beside it).
  B  The pointer on B1's seam and on B2's join: FreeCAD's preselection is the face, not an
     edge. The pointer on B1's top circle (an isometric view): the circle edge is lit (a
     real edge stays one).
  C  A sketch on the YZ plane (opened: it faces the eye from +X); L, a click right on B1's
     seam (7 mm up), a click right on B2's join (13 mm up), Esc: nothing projected (Auto
     project edges on reference projects edges it is clicked on; a seam is none).
  D  Visual Style "Shaded with Hidden Edges": the dashed hidden edges leave the seams out.
  E  A big part (a plate with 144 holes, 444 edges, a solid of its own): its seams are found
     a moment after it shows (not at every step of a drag), and then not drawn either.
  F  A click right at the spot a hidden line is shrunk to (its end, where it meets a round
     edge: the one place Coin can still pick it), for B1's seam and B2's two joins, from
     the isometric view: what gets selected is a real edge, face or corner of that body,
     never the invisible line (a click there selected the seam).
  G  Select Other (a long press) right on B1's seam spot: the list has no row for the seam.
  H  The guard: a seam selected anyway by a pick in the 3D view (FreeCAD's own, with the
     point clicked) is swapped for its face; one selected by a script stays.
  J  Mirror and Pattern of round bodies (a design of their own, built by the steps the AI
     tools use): the copies are new objects, and their seams are not drawn either.
  K  A design of two steps (a cylinder, a wider one on it) saved and opened again: the first
     step is hidden, nothing of it is worked out (opening a design of 210 steps was held 8 s
     by the seams of steps nobody saw); shown by its eye, its seam is not drawn.
  I  The YZ sketch open again; P (Project), a click on one of B2's half cones: the outline of
     the whole cone comes in (its circles), not the line where the halves meet (FreeCAD
     projects each half on its own, with the join as a line down its middle).
"""

import os
import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import selection_input as si

V = App.Vector
st = {}
R, HEIGHT, TAPER = 10.0, 20.0, -10.0
Y1, Y2 = -23.0, 31.0  # the centres of B1 and B2 (y)
SEAM = V(R, Y1, 7.0)  # a point of B1's seam
# a point of B2's join on the +X side: the side leans in by the taper
JOIN = V(R + 13.0 * math.tan(math.radians(TAPER)), Y2, 13.0)


def body(i):
    return s.bodies()[i]


def seam_view():
    from fission180 import seam_view as sv

    return sv


def edge_names(obj, test):
    """EdgeN of obj's shape whose edge passes `test`."""
    out = set()
    for n, edge in enumerate(obj.Shape.Edges, start=1):
        try:
            if test(edge):
                out.add(n)
        except Exception:
            continue
    return out


def through(point):
    """Edges that pass through `point` (within 1e-4 mm)."""
    import Part

    return lambda e: e.distToShape(Part.Vertex(point))[0] < 1e-4


def upright(edge):
    return not edge.Degenerated and edge.Vertexes[0].Point.z != edge.Vertexes[-1].Point.z


def setup():
    import Part
    import Sketcher

    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("SeamLines")
    first = commands.ensure_body()
    planes = sketch_ui.origin_planes(first)
    sketch = sketch_ui.create_sketch(first, (planes["XY_Plane"], ""))
    h.draw_circle(sketch, 0, Y1, R)
    extrude.make(first, sketch, {"distance": HEIGHT, "operation": "join"})
    App.ActiveDocument.recompute()
    sketch = sketch_ui.create_sketch(first, (planes["XY_Plane"], ""))
    circle = Part.Circle(V(0, Y2, 0), V(0, 0, 1), R)
    sketch.addGeometry(Part.ArcOfCircle(circle, 0.0, math.pi))
    sketch.addGeometry(Part.ArcOfCircle(circle, math.pi, 2 * math.pi))
    sketch.addConstraint(Sketcher.Constraint("Coincident", 0, 2, 1, 1))
    sketch.addConstraint(Sketcher.Constraint("Coincident", 1, 2, 0, 1))
    App.ActiveDocument.recompute()
    options = {"distance": HEIGHT, "operation": "new_body", "taper": TAPER}
    extrude.make(first, sketch, options)
    App.ActiveDocument.recompute()
    Gui.Selection.clearSelection()
    b1, b2 = body(0), body(1)
    h.check("two bodies", len(s.bodies()) == 2, len(s.bodies()))
    cones = [f for f in b2.Shape.Faces if f.Surface.TypeId == "Part::GeomCone"]
    h.check("B2 is two half cones", len(cones) == 2, [f.Surface.TypeId for f in b2.Shape.Faces])
    st["seam"] = edge_names(b1, lambda e: upright(e) and through(SEAM)(e))
    st["joins"] = edge_names(b2, upright)
    st["circles"] = edge_names(b1, lambda e: e.Curve.TypeId == "Part::GeomCircle")
    h.check("B1 has one seam (through x = 10, y = -23)", len(st["seam"]) == 1, st["seam"])
    h.check("B2 has two joins", len(st["joins"]) == 2, st["joins"])
    view = h.view()
    view.viewRight()
    view.fitAll()
    h.view_still()


# -- A: not drawn --------------------------------------------------------------------------------
def colour_at(pos):
    gl = h.gl_widget()
    screen = QtGui.QGuiApplication.primaryScreen()
    image = screen.grabWindow(0).toImage()
    ratio = image.width() / float(max(screen.geometry().width(), 1))
    at = gl.mapToGlobal(pos)
    x = min(max(int(at.x() * ratio), 0), image.width() - 1)
    y = min(max(int(at.y() * ratio), 0), image.height() - 1)
    c = image.pixelColor(x, y)
    return (c.red(), c.green(), c.blue())


def a_drawn():
    b1, b2 = body(0), body(1)
    hidden1, hidden2 = seam_view().hidden_lines(b1), seam_view().hidden_lines(b2)
    h.check("A B1's seam is not drawn", st["seam"] <= hidden1, (st["seam"], hidden1))
    h.check("A ...its round edges are", not (st["circles"] & hidden1), (st["circles"], hidden1))
    h.check("A B2's two joins are not drawn", st["joins"] <= hidden2, (st["joins"], hidden2))
    h.check("A ...nothing else of B2 is hidden", hidden2 == st["joins"], (hidden2, st["joins"]))
    h.view_drawn()
    for name, point in (("B1's seam", SEAM), ("B2's join", JOIN)):
        pos = h.screen_point(point)
        on = colour_at(pos)
        beside = colour_at(QtCore.QPoint(pos.x() - 4, pos.y()))
        h.check(
            "A on screen %s has the face's colour (no dark line)" % name,
            max(abs(a - b) for a, b in zip(on, beside)) <= 30,
            (on, beside),
        )
    h.shot("A-right-view-no-seams")


# -- B: not hovered ------------------------------------------------------------------------------
def hover(point):
    pos = h.screen_point(point)
    h.move(QtCore.QPoint(pos.x() + 3, pos.y() + 2))
    h.move(pos)
    h.view_drawn()


def element(pre):
    """The element of a preselection ("Face1" of "Extrude.Face1"), or ""."""
    return pre[1].rsplit(".", 1)[-1] if pre else ""


def b_seam():
    hover(SEAM)


def b_seam_face():
    pre = si.preselected()
    h.check(
        "B the pointer on B1's seam lights its round face, not an edge",
        element(pre).startswith("Face"),
        pre,
    )
    hover(JOIN)


def b_join_face():
    pre = si.preselected()
    h.check(
        "B the pointer on B2's join lights a half cone, not an edge",
        element(pre).startswith("Face"),
        pre,
    )
    h.fit()


def b_circle():
    # the top circle of B1 on the side facing the isometric eye (+X, -Y, +Z), clear of the seam
    a = math.radians(-60)
    st["rim"] = V(R * math.cos(a), Y1 + R * math.sin(a), HEIGHT)
    hover(st["rim"])


def b_circle_lit():
    pre = si.preselected()
    edge = None
    if element(pre).startswith("Edge"):
        edge = body(0).Shape.getElement(element(pre))
    h.check(
        "B the pointer on B1's top circle lights that round edge",
        edge is not None and edge.Curve.TypeId == "Part::GeomCircle",
        pre,
    )
    # (the seam is Edge1: an edge drawn after a hidden one must keep its own name, not the
    # name of the edge before it. A line shrunk to ONE point is not counted by Coin, and the
    # bottom circle was named for the top one: the Saturn V's Extrude then took no face)
    import Part

    h.check(
        "B ...the TOP circle itself, under the pointer (its name is its own)",
        edge is not None and edge.distToShape(Part.Vertex(st["rim"]))[0] < 0.01,
        (pre, edge and [round(v.Point.z, 3) for v in edge.Vertexes]),
    )
    off = QtCore.QPoint(10, h.gl_widget().height() - 10)
    h.move(off)


# -- C: not projected ----------------------------------------------------------------------------
def c_sketch():
    from fission180 import sketch_ui

    first = body(0)
    planes = sketch_ui.origin_planes(first)
    st["sk"] = sketch_ui.create_sketch(first, (planes["YZ_Plane"], ""))
    App.ActiveDocument.recompute()
    Gui.ActiveDocument.setEdit(st["sk"].Name)


c_sketch.done = lambda: h.in_sketch() is not None
c_sketch.done_what = "the sketch on the YZ plane to open"


def externals():
    return len(list(st["sk"].ExternalGeo)) - 2


def c_view():
    st["ext"] = externals()
    view = h.view()
    view.viewRight()
    view.fitAll()
    h.view_still()
    h.press("l")


def click(point):
    hover(point)
    pos = h.screen_point(point)
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
    QtWidgets.QApplication.processEvents()


def c_on_seam():
    click(SEAM)


def c_on_join():
    click(JOIN)


def c_done():
    h.press(QtCore.Qt.Key_Escape)
    h.press(QtCore.Qt.Key_Escape)


def c_check():
    h.check(
        "C clicks on the seam and on the join projected nothing",
        externals() == st["ext"],
        [g.TypeId for g in list(st["sk"].ExternalGeo)[2:]],
    )
    Gui.ActiveDocument.resetEdit()


c_check.done = lambda: h.in_sketch() is None
c_check.done_what = "the sketch to close"


# -- D: hidden edges style -----------------------------------------------------------------------
def d_style():
    from fission180 import display_ui

    st["style"] = display_ui.get("VisualStyle")
    display_ui.put("VisualStyle", "Shaded with Hidden Edges")
    display_ui.draw(App.ActiveDocument)


def d_check():
    from fission180 import display_ui

    node = display_ui._STATE["nodes"].get(App.ActiveDocument.Name)
    drawn = []
    if node is not None:
        from pivy import coin

        search = coin.SoSearchAction()
        search.setType(coin.SoIndexedLineSet.getClassTypeId())
        search.setInterest(coin.SoSearchAction.ALL)
        search.apply(node)
        paths = search.getPaths()
        for i in range(paths.getLength()):
            # (lines that draw something: a seam in the body's own set has no length)
            lines, line = 0, set()
            for index in paths[i].getTail().coordIndex.getValues():
                if index >= 0:
                    line.add(index)
                else:
                    lines, line = lines + (len(line) > 1), set()
            drawn.append(lines)
    # (counted from the geometry found in setup, not from the code under test)
    want = [
        len(body(0).Shape.Edges) - len(st["seam"]),
        len(body(1).Shape.Edges) - len(st["joins"]),
    ]
    h.check(
        "D the dashed hidden edges leave the seam and the joins out",
        sorted(drawn) == sorted(want),
        (drawn, want),
    )
    display_ui.put("VisualStyle", st["style"])
    display_ui.draw(App.ActiveDocument)


# -- E: a big part ------------------------------------------------------------------------------
def e_plate():
    import Part

    st["later"] = seam_view().COUNTS["later"]
    plate = Part.makeBox(100, 100, 5, V(60, -50, 0))
    holes = [
        Part.makeCylinder(1.5, 7, V(65 + 7.5 * i, -45 + 7.5 * j, -1))
        for i in range(12)
        for j in range(12)
    ]
    doc = App.ActiveDocument
    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape = plate.cut(Part.makeCompound(holes))
    doc.recompute()
    st["plate"] = obj
    st["plate_seams"] = edge_names(obj, lambda e: upright(e) and inside(e.Vertexes[0].Point))


def inside(p):
    """In the plate, clear of its sides (the holes' seams, not the plate's corners)."""
    return 60 + 1 < p.x < 160 - 1 and -50 + 1 < p.y < 50 - 1


e_plate.done = lambda: len(seam_view().hidden_lines(st["plate"])) >= 144
e_plate.done_what = "the plate's seams to be cut out of its drawn lines"


def e_check():
    obj = st["plate"]
    h.check("E the plate has 444 edges", len(obj.Shape.Edges) == 444, len(obj.Shape.Edges))
    hidden = seam_view().hidden_lines(obj)
    h.check(
        "E its 144 seams are not drawn, its round edges are",
        hidden == st["plate_seams"] and len(hidden) == 144,
        (len(hidden), len(st["plate_seams"])),
    )
    h.check(
        "E they were found a moment later",
        seam_view().COUNTS["later"] > st["later"],
        seam_view().COUNTS["later"],
    )


# -- F: a click where a hidden line was shrunk to ------------------------------------------------
def shrunk_spots(obj):
    """{N: global point} of the spot each hidden line of obj ("EdgeN") is shrunk to."""
    node = seam_view().line_set(obj.ViewObject)
    coords = None
    root = obj.ViewObject.RootNode
    for i in range(root.getNumChildren()):
        child = root.getChild(i)
        if child.getTypeId().getName().getString() == "Coordinate3":
            coords = child
            break
    from fission180 import seam_edges

    lines = seam_edges.polylines(list(node.coordIndex.getValues()))
    place = obj.getGlobalPlacement()
    out = {}
    for k, line in enumerate(lines):
        if line and seam_edges.shrunk(line):
            p = coords.point[line[0]].getValue()
            out[k + 1] = place.multVec(V(p[0], p[1], p[2]))
    return out


def selected_elements():
    """(object, element) of everything selected, the element without its path."""
    out = []
    for sel in Gui.Selection.getSelectionEx("", 0):
        for sub in sel.SubElementNames:
            out.append((sel.Object, sub.rsplit(".", 1)[-1]))
    return out


def f_spots():
    h.fit()
    st["spots"] = []
    for i in (0, 1):
        for n, point in sorted(shrunk_spots(body(i)).items()):
            st["spots"].append((i, n, point))
    h.check(
        "F the spots of B1's seam and B2's joins are known",
        len(st["spots"]) == 3,
        [(i, n) for i, n, _p in st["spots"]],
    )


def f_click(k):
    def click():
        Gui.Selection.clearSelection()
        if k < len(st.get("spots", [])):
            h.click(st["spots"][k][2])

    def check():
        if k >= len(st.get("spots", [])):
            return
        i, n, point = st["spots"][k]
        from fission180 import seam_edges

        got = selected_elements()
        tip = body(i).Tip
        hidden = [e for o, e in got if seam_edges.is_hidden(tip, e)]
        h.check(
            "F a click at the end of B%d's hidden Edge%d selects no invisible line" % (i + 1, n),
            not hidden,
            (got, h.state.get("last_click")),
        )
        h.check(
            "F ...but something real of B%d there (an edge, face or corner)" % (i + 1),
            len(got) == 1 and got[0][1].startswith(("Edge", "Face", "Vertex")),
            (got, h.state.get("last_click")),
        )
        Gui.Selection.clearSelection()

    click.__name__ = "f_click_%d" % k
    check.__name__ = "f_check_%d" % k
    return [click, check]


# -- G: Select Other ----------------------------------------------------------------------------
def g_hold():
    from Fission180Tests.gui import selection_input as sel

    Gui.Selection.clearSelection()
    _i, n, point = st["spots"][0]
    st["g_seam"] = n
    st["g_pos"] = sel.hold(point)


def g_list():
    from Fission180Tests.gui import selection_input as sel
    from fission180 import selection_core

    menu = sel.select_other_menu()
    rows = sel.rows(menu) if menu is not None else []
    h.check("G the Select Other list opens on B1's seam spot", menu is not None, rows)
    seam = selection_core.pretty_element("Edge%d" % st["g_seam"])
    h.check(
        "G ...with no row for the seam (Edge%d)" % st["g_seam"],
        rows and not any(r.startswith(seam + " ") for r in rows),
        rows,
    )
    sel.let_go(st["g_pos"])
    if menu is not None:
        QtTest.QTest.keyClick(menu, QtCore.Qt.Key_Escape)


def g_closed():
    from Fission180Tests.gui import selection_input as sel

    h.check("G the list closed", sel.select_other_menu() is None)
    Gui.Selection.clearSelection()


# -- H: the guard --------------------------------------------------------------------------------
def h_pick():
    b1 = body(0)
    n = min(st["seam"])
    st["h_sub"] = "%s.Edge%d" % (b1.Tip.Name, n)
    point = shrunk_spots(b1)[n]
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(b1, st["h_sub"], point.x, point.y, point.z)


def h_swapped():
    got = selected_elements()
    h.check(
        "H a seam picked in the 3D view is swapped for its round face",
        len(got) == 1 and got[0][1].startswith("Face"),
        got,
    )
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(body(0), st["h_sub"])  # (a script: no point)


def h_script():
    got = selected_elements()
    h.check(
        "H ...one a script selects stays (scripts may name any edge)",
        len(got) == 1 and got[0][1] == st["h_sub"].rsplit(".", 1)[-1],
        got,
    )
    Gui.Selection.clearSelection()


# -- I: Project of a half cone -------------------------------------------------------------------
def i_open():
    Gui.ActiveDocument.setEdit(st["sk"].Name)


i_open.done = lambda: h.in_sketch() is not None
i_open.done_what = "the sketch on the YZ plane to open again"


def i_project():
    st["i_ext"] = externals()
    view = h.view()
    view.viewRight()
    view.fitAll()
    h.view_still()
    h.press("p")


def i_click():
    # a point of the +Y half cone, 10 mm up (the radius there leans in by the taper)
    r = R + 10.0 * math.tan(math.radians(TAPER))
    a = math.radians(60)
    click(V(r * math.cos(a), Y2 + r * math.sin(a), 10.0))


def i_done():
    h.press(QtCore.Qt.Key_Escape)
    h.press(QtCore.Qt.Key_Escape)


def i_check():
    geos = list(st["sk"].ExternalGeo)[2 + st["i_ext"] :]
    middle = [
        g
        for g in geos
        if g.TypeId == "Part::GeomLineSegment"
        and abs(g.StartPoint.x - Y2) < 1e-3
        and abs(g.EndPoint.x - Y2) < 1e-3
        and (g.EndPoint - g.StartPoint).Length > 1.0
    ]
    h.check("I P on a half cone brought curves in", len(geos) > 0, len(geos))
    h.check(
        "I ...but no line where the halves meet (sketch x = %g)" % Y2,
        not middle,
        [
            (g.TypeId, tuple(g.StartPoint), tuple(g.EndPoint))
            for g in geos
            if hasattr(g, "StartPoint")
        ],
    )
    Gui.ActiveDocument.resetEdit()


i_check.done = lambda: h.in_sketch() is None
i_check.done_what = "the sketch to close"


# -- J: copies of round bodies ------------------------------------------------------------------
def _cylinder(i, x, y, new=True):
    return [
        {"op": "sketch", "id": "s%d" % i, "plane": "XY", "geometry": [{"circle": [x, y, 10]}]},
        {
            "op": "extrude",
            "id": "e%d" % i,
            "profile": "s%d" % i,
            "distance": 20,
            "operation": "new_body" if new else "join",
        },
    ]


def j_build():
    from fission180.ai.ops.core import Builder

    st["main_doc"] = App.ActiveDocument.Name
    doc = App.newDocument("SeamCopies")
    st["j_doc"] = doc.Name
    builder = Builder(doc)
    steps = (
        _cylinder(1, 40, 0, False)
        + [
            {
                "op": "fusion_mirror",
                "id": "m1",
                "body": True,
                "plane": "YZ",
                "operation": "new_body",
            }
        ]
        + _cylinder(2, 0, -60)
        + [
            {
                "op": "rectangular_pattern",
                "id": "p1",
                "body": True,
                "direction": "X",
                "quantity": 2,
                "distance": 30,
                "distribution": "spacing",
            }
        ]
    )
    for step in steps:
        builder.run(step)
    doc.recompute()
    h.fit()


def _drawn_parts():
    """[(object, its seams, the lines its 3D view leaves out)] of the parts shown."""
    from fission180 import seam_edges

    out = []
    doc = App.getDocument(st["j_doc"])
    for obj in doc.Objects:
        vobj = getattr(obj, "ViewObject", None)
        if vobj is None or "LineColorArray" not in vobj.PropertiesList or not vobj.Visibility:
            continue
        if obj.TypeId.startswith("Sketcher::"):
            continue
        seams = seam_edges.hidden_of(obj)
        if seams:
            out.append((obj, seams, seam_view().hidden_lines(obj)))
    return out


j_build.done = lambda: all(seams <= drawn for _o, seams, drawn in _drawn_parts())
j_build.done_what = "the copies' seams to be cut out of their drawn lines"


def j_check():
    parts = _drawn_parts()
    names = [o.Name for o, _s, _d in parts]
    bodies = [o.Name for o, _s, _d in parts if o.TypeId == "PartDesign::Body"]
    h.check(
        "J the two cylinders and their mirrored and patterned copies show, seams found",
        len(bodies) >= 4,
        names,
    )
    h.check(
        "J ...and no seam of any shown part is drawn",
        all(seams <= drawn for _o, seams, drawn in parts),
        [(o.Name, sorted(sv), sorted(d)) for o, sv, d in parts],
    )
    App.closeDocument(st["j_doc"])


j_check.done = lambda: App.ActiveDocument is not None and App.ActiveDocument.Name == st["main_doc"]
j_check.done_what = "the first design to be in front again"


def k_open():
    import tempfile

    from fission180 import seam_edges, versions_ui

    doc = App.newDocument("Steps")
    part = doc.addObject("PartDesign::Body", "Body")
    for name, radius, z in (("First", 5, 0), ("Second", 8, 10)):
        step = doc.addObject("PartDesign::AdditiveCylinder", name)
        part.addObject(step)
        step.Radius, step.Height = radius, 10
        step.Placement.Base.z = z
        doc.recompute()
    doc.getObject("First").Visibility = False
    st["k_file"] = os.path.join(tempfile.mkdtemp(prefix="fission180-seams-"), "Steps.FCStd")
    versions_ui._first_save(doc.Name, st["k_file"])
    App.closeDocument(doc.Name)
    st["k_real"], st["k_asked"] = seam_edges.hidden_of, []

    def asked(obj, shape):
        st["k_asked"].append(obj.Name)
        return st["k_real"](obj, shape)

    seam_edges.hidden_of = asked
    st["k_doc"] = versions_ui.open_design(st["k_file"]).Name


k_open.done = lambda: "Second" in st["k_asked"] or "Body" in st["k_asked"]
k_open.done_what = "the seams of the part shown to be found"


def k_show():
    from fission180 import seam_edges, seam_view

    first = App.getDocument(st["k_doc"]).getObject("First")
    h.check("K the hidden step is not worked out", "First" not in st["k_asked"], st["k_asked"])
    seam_edges.hidden_of = st["k_real"]
    first.Visibility = True
    st["k_want"] = {int(n[4:]) if str(n).startswith("Edge") else n for n in seam_edges.hidden_of(first, first.Shape)}


k_show.done = lambda: _k_drawn() >= st["k_want"]
k_show.done_what = "the seam of the step shown again to be hidden"


def _k_drawn():
    from fission180 import seam_view

    return seam_view.hidden_lines(App.getDocument(st["k_doc"]).getObject("First"))


def k_check():
    h.check("K it has a seam", len(st["k_want"]) == 1, st["k_want"])
    h.check("K shown, its seam is not drawn", _k_drawn() == st["k_want"], _k_drawn())
    App.closeDocument(st["k_doc"])


k_check.done = lambda: App.ActiveDocument is not None and App.ActiveDocument.Name == st["main_doc"]
k_check.done_what = "the first design to be in front again"


h.run(
    "seam_lines",
    [
        setup,
        a_drawn,
        b_seam,
        b_seam_face,
        b_join_face,
        b_circle,
        b_circle_lit,
        c_sketch,
        c_view,
        c_on_seam,
        c_on_join,
        c_done,
        c_check,
        d_style,
        d_check,
        e_plate,
        e_check,
        f_spots,
    ]
    + f_click(0)
    + f_click(1)
    + f_click(2)
    + [g_hold, g_list, g_closed, h_pick, h_swapped, h_script]
    + [i_open, i_project, i_click, i_done, i_check]
    + [j_build, j_check, k_open, k_show, k_check],
    paced_by="state",
)
