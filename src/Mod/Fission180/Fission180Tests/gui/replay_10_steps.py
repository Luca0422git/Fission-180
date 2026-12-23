# SPDX-License-Identifier: LGPL-2.1-or-later
"""The steps of replay_10_fire_piston: the book's Project 10 "Fire Piston" (Mastering
Autodesk Fusion, 2nd ed., pp 112-123) as the book parity report lists it (lines 1644-1747),
in one design, by real input, with a user's defaults.

The book's own figures are not in the repository: the profiles are stand-ins drawn to the
numbers the report quotes from the book (the report's line is named at each step).

Kept outside scenarios/ because every file there is run as a scenario."""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import component_steps as cs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import replay_d_steps as r
from Fission180Tests.gui import timeline_input as t

V = App.Vector
IN = r.IN
S = r.S

# The Piston Body's half profile (inches; x along the piston, y the radius): a tube 4 long,
# d0.70 outside, bored d0.35, with a d25/64 hole 0.5 deep at its left end for the End Cap's
# 3/8-16 thread (report 1671: "polyline + dims (4, 0.5, 0.70/2, 25/64/2, 0.35/2)").
LENGTH, CAP_DEPTH = 4.0, 0.5
R_OUT, R_TAP, R_BORE = 0.70 / 2, 25.0 / 64 / 2, 0.35 / 2
BODY = [
    (0, R_TAP),
    (0, R_OUT),
    (LENGTH, R_OUT),
    (LENGTH, R_BORE),
    (CAP_DEPTH, R_BORE),
    (CAP_DEPTH, R_TAP),
]


def inch(where):
    """The design is still in inches (report 1648, bug 2: it went back to mm 5 times)."""
    from fission180 import browser_ui, design_units

    d = r.doc()
    ok = d.UnitSystem.startswith("Imperial decimal") and browser_ui.units(d) == "in"
    ok = ok and design_units.length_unit(d) == "in" and App.Units.getSchema() == 3
    return h.check("%s: the design is in inches" % where, ok, (d.UnitSystem, browser_ui.units(d)))


# == 1: inches =====================================================================================
def new_design():
    r.user_defaults()
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("FirePiston")
    h.fit()


def units_menu():
    # report 1645: Document Settings > Units, right-click > Change Active Units
    t.row_menu("Units: mm", "Change Active Units")


def _units_panel():
    from fission180 import browser_ui

    p = browser_ui.UnitsPanel.last
    return p if p is not None and not p._closed else None


units_menu.done = lambda: _units_panel() is not None
units_menu.done_what = "Change Active Units is open"


def units_inch():
    combo = _units_panel().form.findChild(QtWidgets.QComboBox, "Fission180UnitType")
    h.check("Inch chosen", r.choose(combo, "Inch"))
    r.ok()


def units_done():
    inch("Change Active Units")
    h.check("the browser row reads Units: in", "Units: in" in t.labels(), t.labels())


# == 2: Piston Body ================================================================================
def body_component():
    j.menu("New Component")


body_component.done = lambda: cs.new_component_panel() is not None
body_component.done_what = "the New Component dialog is open"


def body_component_name():
    cs.type_name("Piston Body")
    r.ok()


body_component_name.done = lambda: cs.new_component_panel() is None
body_component_name.done_what = "the dialog closed"


def body_component_made():
    h.check(
        "Piston Body is the active component", r.active_label() == "Piston Body", r.active_label()
    )
    # report 1689 / pattern 9: "had to be grounded by hand"; Fusion grounds the first component
    h.check("the first component is grounded by itself", r.grounded("Piston Body"))
    inch("New Component")


def create_sketch():
    h.ribbon("Create Sketch")


def sketch_on_xy():
    pl.click_square("XY_Plane")


sketch_on_xy.done = lambda: h.in_sketch() is not None
sketch_on_xy.done_what = "the sketch is open"


def body_polyline():
    from fission180 import components

    sketch = r.sk()
    S["body_sketch"] = sketch.Name
    owner = components.container_of(components.body_of(sketch) or sketch)
    h.check(
        "the sketch is in Piston Body", owner is not None and owner.Label == "Piston Body", owner
    )
    step = r.grid_pitch()
    S["pitch"] = step
    # report 1655: "the sketch grid/snap is still metric (points jumped to 10 mm / 100 mm)"
    whole = step / IN
    ok = min(abs(whole * k - round(whole * k)) for k in (1, 5, 10, 25, 50, 100)) < 1e-9
    h.check("the grid the pointer snaps to counts in inches", ok, step)
    # drawn by eye on the grid's crossings, a few steps each (the dimensions come next)
    pts = [(0, 2), (0, 4), (12, 4), (12, 1), (2, 1), (2, 2)]
    S["first"] = r.polyline([V(x * step, y * step, 0) for x, y in pts])


def body_drawn():
    sketch = r.sk()
    lines = [g for g in sketch.Geometry if g.TypeId == "Part::GeomLineSegment"]
    h.check("six lines", len(lines) == 6, len(sketch.Geometry))
    step = S["pitch"]
    ends = sorted((round(g.StartPoint.x / step, 6), round(g.StartPoint.y / step, 6)) for g in lines)
    h.check(
        "every corner on the grid crossing that was clicked",
        ends == sorted([(0, 2), (0, 4), (12, 4), (12, 1), (2, 1), (2, 2)]),
        ends,
    )
    kinds = [c.Type for c in sketch.Constraints]
    # the left side lies on the Y axis: its two ends are held ON the axis (which makes it
    # upright); the five other sides are Horizontal / Vertical
    held = kinds.count("Horizontal") + kinds.count("Vertical") + kinds.count("PointOnObject") // 2
    h.check(
        "closed, level and upright by themselves",
        kinds.count("Coincident") >= 6 and held == 6,
        kinds,
    )
    h.check("no dimension added by itself", not [k for k in kinds if k.startswith("Dist")], kinds)
    h.shot("10-body-polyline")


def _line(index):
    return S["first"] + index


def _beside(index, dx, dy):
    """A spot `dx`, `dy` grid steps beside the middle of line `index` (for a label)."""
    m = r.mid(_line(index))
    return V(m.x + dx * S["pitch_now"], m.y + dy * S["pitch_now"], 0)


def body_dim_length():
    S["pitch_now"] = S["pitch"]
    # the first dimension scales the whole sketch (Fusion's "Scale entire sketch at first
    # dimension", on by default): the 12-step line becomes 4 in, everything with it
    r.dimension([r.mid(_line(1))], _beside(1, 0, 1.5), "4")


def body_scaled():
    sketch = r.sk()
    top = sketch.Geometry[_line(1)]
    h.check("4 typed is 4 in", r.near(top.length(), 4 * IN), top.length())
    left = sketch.Geometry[_line(0)]
    h.check(
        "the first dimension scaled the whole sketch (the left side kept its 2 : 12)",
        r.near(left.length(), 4 * IN / 6.0, 1e-6),
        left.length(),
    )
    inch("the first dimension")
    h.fit(iso=False)
    S["pitch_now"] = 4 * IN / 12.0


def body_dim_depth():
    r.dimension([r.mid(_line(5))], _beside(5, 0, -0.5), "0.5")


def body_dim_bore():
    # a radius: the bore's line and the origin (report: "0.35/2")
    r.dimension([r.mid(_line(3)), V(0, 0, 0)], _beside(3, 1.0, -1.5), "0.35/2")


def body_dim_tap():
    r.dimension([r.mid(_line(5)), V(0, 0, 0)], _beside(5, -1.0, -0.6), "25/64/2")


def body_dim_outer():
    r.dimension([r.mid(_line(1)), V(0, 0, 0)], _beside(1, -2.0, 1.0), "0.70/2")


def body_dimensioned():
    sketch = r.sk()
    got = sorted(
        (round(g.StartPoint.x / IN, 5), round(g.StartPoint.y / IN, 5))
        for g in sketch.Geometry
        if g.TypeId == "Part::GeomLineSegment"
    )
    want = sorted((round(a, 5), round(b, 5)) for a, b in BODY)
    h.check("the profile has the book's numbers", got == want, got)
    r.fully_constrained("Piston Body")
    inch("the sketch dimensions")
    h.shot("10-body-sketch")


# == 3: Revolve, the cap's thread, chamfers ========================================================
def _search_popup():
    from fission180 import search_ui

    popup = QtWidgets.QApplication.activePopupWidget()
    return popup if isinstance(popup, search_ui.CommandSearchDialog) else None


def revolve_search():
    # report 1672: "Revolve about X (S search)"
    h.press("s")


revolve_search.done = lambda: _search_popup() is not None
revolve_search.done_what = "the command search"


def revolve_type():
    from PySide6 import QtCore, QtTest

    popup = _search_popup()
    QtTest.QTest.keyClicks(popup._edit, "revolve")
    QtWidgets.QApplication.processEvents()
    first = popup._list.item(0).text().split("    [")[0] if popup._list.count() else ""
    h.check("the search lists Revolve first", first.startswith("Revolve    (SOLID"), first)
    QtTest.QTest.keyClick(popup._edit, QtCore.Qt.Key_Return)


def _revolve():
    from fission180 import revolve_ui

    p = revolve_ui.RevolvePanel.last
    return p if p is not None and not p._closed else None


revolve_type.done = lambda: _revolve() is not None
revolve_type.done_what = "the Revolve dialog is open"


def revolve_axis():
    p = _revolve()
    # Fusion takes the only profile by itself and waits for the axis
    h.check("the one profile is taken by itself", len(p.profiles) == 1, p.profiles)
    h.check("Revolve waits for the axis", p.active == "axis", p.active)
    h.fit()
    h.click(V(-0.3 * IN, 0, 0))  # the X axis, where it sticks out of the profile


def revolve_ok():
    p = _revolve()
    axis = p.axis
    h.check(
        "the X axis is the axis",
        axis is not None and "X_Axis" in str(getattr(axis[0], "Role", axis)),
        axis,
    )
    h.check(
        "New Body (the component is empty)",
        p.options.get("operation") in ("new_body", "new"),
        p.options.get("operation"),
    )
    r.ok()


revolve_ok.done = lambda: _revolve() is None
revolve_ok.done_what = "the Revolve dialog closed"


def body_revolved():
    pts = [(a * IN, b * IN) for a, b in BODY]
    S["v_body"] = r.pappus(pts)
    r.check_volume("the tube, by Pappus", "Piston Body", S["v_body"], 1e-6)
    r.check_box(
        "4 in long, d0.70 in",
        "Piston Body",
        [0, -R_OUT * IN, -R_OUT * IN, 4 * IN, R_OUT * IN, R_OUT * IN],
    )
    h.check("one body in Piston Body", len(r.bodies_of("Piston Body")) == 1)
    inch("Revolve")
    r.timeline_ok("Revolve")
    h.shot("10-body-revolved")


def _thread():
    from Fission180Tests.gui import hole_steps as hs

    return hs.thread_panel()


def thread_open():
    Gui.Selection.clearSelection()
    r.menu("CREATE", "Thread")


thread_open.done = lambda: _thread() is not None
thread_open.done_what = "the Thread dialog is open"


def thread_face():
    p = _thread()
    # report 1673: "the Thread dialog defaults to ISO Metric in an inch design"
    h.check(
        "Thread starts with ANSI Unified in an inch design",
        p.standard.currentData() == "ansi",
        p.standard.currentText(),
    )
    # the wall of the d25/64 hole is seen through its mouth at the left end: turn the view
    App.Console.PrintMessage(
        "[Fission 180] replay: cube parts %s, looking %s\n" % (r.cube_names(), r.looking())
    )
    r.orbit(-260, 0)
    App.Console.PrintMessage("[Fission 180] replay: now looking %s\n" % (r.looking(),))
    shape = r.shape_of("Piston Body")
    wall = r.cylinders(shape, R_TAP * IN)
    h.check("the tap hole's wall", len(wall) == 1, len(wall))
    spot = r.seen_spot(wall[0], shape) if wall else None
    if h.check("a spot of the hole's wall is in view", spot is not None, r.looking()):
        h.click(spot)


def thread_set():
    p = _thread()
    if not h.check(
        "the hole's wall is picked",
        p is not None and len(p.faces) == 1,
        p and (p.faces, p.message.text()),
    ):
        return
    # report 1672: "Fission auto-suggests the size from the hole, ANSI Unified 3/8-16 UNC"
    h.check(
        "3/8-16 UNC is offered for the d25/64 hole",
        p.designation.currentText() == "3/8-16 UNC",
        p.designation.currentText(),
    )
    h.check(
        "the read-out is in inches",
        " in" in p.info.text() and "mm" not in p.info.text(),
        p.info.text(),
    )
    r.tick(p.modeled, True)


def thread_ok():
    p = _thread()
    h.check("Modeled", p.modeled.isChecked())
    h.check("no message", not p.message.text(), p.message.text())
    r.ok()


thread_ok.done = lambda: _thread() is None
thread_ok.done_what = "the Thread dialog closed"
thread_ok.timeout_s = 180


def _tube():
    return r.pappus([(a * IN, b * IN) for a, b in BODY])


def _radii(shape, x0, x1):
    """The distances from the X axis of the corners of `shape` between x0 and x1 (mm)."""
    return [
        math.hypot(v.Point.y, v.Point.z)
        for v in shape.Vertexes
        if x0 - 1e-6 <= v.Point.x <= x1 + 1e-6
    ]


def body_threaded():
    v = r.volume_of("Piston Body")
    shape = r.shape_of("Piston Body")
    h.check("one valid solid", shape.isValid() and len(shape.Solids) == 1)
    # Fusion makes the hole the thread's size: a 3/8-16 UNC nut thread has its crests at
    # d0.307 in (minor) and its roots at d0.375 in (major), in the d25/64 hole the book
    # draws: the hole is lined, so the tube gains a little (Autodesk help, Thread: "the
    # diameter of the face is changed to match the thread").
    inner = min(_radii(shape, 0.05 * IN, 0.45 * IN))
    h.check(
        "the thread's crests are at the d0.307 in minor diameter",
        abs(inner - 0.307 * IN / 2) < 0.2,
        inner,
    )
    h.check("the modeled thread changed the solid", abs(v - _tube()) > 1.0, (v, _tube()))
    helix = [
        f for f in shape.Faces if f.Surface.TypeId not in ("Part::GeomPlane", "Part::GeomCylinder")
    ]
    h.check("thread flanks are modeled", len(helix) >= 2, len(shape.Faces))
    h.check("Thread 1 is in the timeline", "Thread 1" in t.titles(), t.titles())
    inch("Thread")
    r.timeline_ok("Thread")
    r.cube_click("home")
    h.fit()
    h.shot("10-body-thread")


# == 4: chamfer sets (report 1675) =================================================================
C_IN, C_OUT = 3.0 / 32, 0.02


def _blend():
    from Fission180Tests.gui import blend_steps as b

    return b.blend_panel()


def chamfer_open():
    h.click_empty()
    h.ribbon("Chamfer")


chamfer_open.done = lambda: _blend() is not None
chamfer_open.done_what = "the Chamfer dialog is open"


def _rim(x_in, radius_in, degrees=-40.0):
    a = math.radians(degrees)
    return V(x_in * IN, radius_in * IN * math.cos(a), radius_in * IN * math.sin(a))


def chamfer_inner():
    h.fit()
    h.click_edge(_rim(LENGTH, R_BORE))  # the bore's rim at the open end


def chamfer_inner_size():
    p = _blend()
    h.check("set 1: the bore's rim", p is not None and len(p.refs) == 1, p and p.refs)
    r.type_field(p.distance.widget, "3/32")


def chamfer_plus():
    from Fission180Tests.gui import fillet2_steps as f2

    f2.press_plus(_blend())


def chamfer_set_2():
    """Set 2 the way a person makes it, without waiting in between: the outer rim clicked,
    the view turned, the left end FACE clicked, 0.02 typed. (The new set starts with set
    1's 3/32 in, which does not fit beside it on this wall: the dialog starts looking for
    the largest size that does. Nobody waits for that: the picks and the typed size must
    be taken while it looks.)"""
    p = _blend()
    h.check(
        "set 2 is the current one",
        p.active == 1 and p.rows.count() == 2,
        (p.active, p.rows.count()),
    )
    S["set2_t0"] = _now()
    h.click_edge(_rim(LENGTH, R_OUT))  # the outer rim at the open end
    h.wait_for(lambda: len(p.refs) == 1, "the outer rim to be picked")
    r.orbit(-260, 0)  # the left end comes into view
    shape = r.shape_of("Piston Body")
    left = [
        f
        for f in shape.Faces
        if f.Surface.TypeId == "Part::GeomPlane" and abs(f.CenterOfMass.x) < 1e-6
    ]
    h.check("the left end face", len(left) == 1, len(left))
    spot = r.seen_spot(left[0], shape)
    if not h.check("the left end face is in view", spot is not None, r.looking()):
        return
    h.click(spot)  # a FACE: all its edges
    h.wait_for(lambda: len(p.refs) == 2, "the face to be picked")
    S["face_t0"] = _now()
    r.type_field(p.distance.widget, "0.02")
    S["typed_t0"] = _now()
    App.Console.PrintMessage(
        "[Fission 180] replay: set 2: picks %.1f s, typing 0.02 %.1f s\n"
        % (S["face_t0"] - S["set2_t0"], S["typed_t0"] - S["face_t0"])
    )


chamfer_set_2.timeout_s = 400


def chamfer_outer_size():
    p = _blend()
    took = _now() - S["typed_t0"]
    App.Console.PrintMessage(
        "[Fission 180] replay: 0.02 typed, settled after %.1f s; refs %s; message %r\n"
        % (took, p.refs, _message(p))
    )
    faces = [ref for ref in p.refs if "Face" in str(ref)]
    h.check("set 2: the outer rim and the left FACE", len(p.refs) == 2 and len(faces) == 1, p.refs)
    h.speed_check(
        "the chamfer preview answered within 30 s of the typed size", took < 30.0 * h.SLOWDOWN, took
    )


def chamfer_ok():
    p = _blend()
    h.check("no message in the Chamfer dialog", not _message(p), _message(p))
    r.ok()


chamfer_ok.done = lambda: _blend() is None
chamfer_ok.done_what = "the Chamfer dialog closed"
chamfer_ok.timeout_s = 180


def _message(p):
    for name in ("message", "warning", "error_label"):
        label = getattr(p, name, None)
        if label is not None and hasattr(label, "text") and label.text():
            return label.text()
    return ""


def _ring(c, radius, outside):
    """What a chamfer `c` removes from a rim at `radius` (inches): Pappus, the triangle's
    centre is a third of c inside the material."""
    c, radius = c * IN, radius * IN
    return c * c / 2.0 * 2.0 * math.pi * (radius - c / 3.0 if outside else radius + c / 3.0)


def body_chamfered():
    shape = r.shape_of("Piston Body")
    h.check("one valid solid", shape.isValid() and len(shape.Solids) == 1)
    # the bore's mouth is 3/32 in wider at the end; both outer rims are cut by 0.02 in
    mouth = min(_radii(shape, (LENGTH - 0.001) * IN, LENGTH * IN))
    h.check(
        "3/32 typed is 3/32 in at the bore's mouth",
        abs(mouth - (R_BORE + C_IN) * IN) < 1e-4,
        mouth / IN,
    )
    right = max(_radii(shape, (LENGTH - 0.001) * IN, LENGTH * IN))
    left = max(_radii(shape, 0.0, 0.001 * IN))
    h.check(
        "0.02 typed is 0.02 in at the right rim",
        abs(right - (R_OUT - C_OUT) * IN) < 1e-4,
        right / IN,
    )
    h.check(
        "the left FACE chamfers its outer rim too",
        abs(left - (R_OUT - C_OUT) * IN) < 1e-4,
        left / IN,
    )
    # ...and the face's inner rim, the mouth of the threaded hole
    inner = min(_radii(shape, 0.0, 0.001 * IN))
    h.check(
        "the left FACE chamfers the threaded hole's mouth",
        inner > 0.307 * IN / 2 + 0.3 * C_OUT * IN,
        inner / IN,
    )
    r.check_box(
        "still 4 in long, d0.70 in",
        "Piston Body",
        [0, -R_OUT * IN, -R_OUT * IN, 4 * IN, R_OUT * IN, R_OUT * IN],
    )
    inch("Chamfer")
    r.timeline_ok("Chamfer")
    S["v_chamfer"] = shape.Volume
    r.cube_click("home")
    h.fit()
    h.shot("10-body-chamfer")


# == 5: the offset plane and the knurl (report 1676-1683) ===========================================
PLANE_IN, COIL_REVS, COIL_H, COIL_SECTION = 0.5, 1.5, 3.0, 0.02


def _construct():
    from Fission180Tests.gui import inspect_steps as ins

    return ins.construct_panel()


def plane_open():
    S["v_chamfer"] = r.volume_of("Piston Body")
    h.click_empty()
    r.menu("CONSTRUCT", "Offset Plane")


plane_open.done = lambda: _construct() is not None
plane_open.done_what = "the Offset Plane dialog is open"


def plane_turn():
    r.orbit(-260, 0)


def plane_face():
    shape = r.shape_of("Piston Body")
    left = [
        f
        for f in shape.Faces
        if f.Surface.TypeId == "Part::GeomPlane" and abs(f.CenterOfMass.x) < 1e-6
    ]
    spot = r.seen_spot(left[0], shape) if left else None
    if h.check("the left end face is in view", spot is not None, (len(left), r.looking())):
        h.click(spot)


def plane_distance():
    p = _construct()
    if h.check("the Offset Plane has its face", p is not None and p.datum is not None):
        r.type_field(p.distance.widget, "-0.5")


def plane_ok():
    r.ok()


plane_ok.done = lambda: _construct() is None
plane_ok.done_what = "the Offset Plane dialog closed"


def _planes():
    return [o for o in r.doc().Objects if o.TypeId == "PartDesign::Plane"]


def plane_made():
    planes = _planes()
    if not h.check("one construction plane", len(planes) == 1, [o.Label for o in planes]):
        return
    at = planes[0].getGlobalPlacement()
    # the face looks along -X; -0.5 goes into the body: the plane is at x = +0.5 in
    h.check(
        "-0.5 typed is 0.5 in INTO the body", abs(at.Base.x - PLANE_IN * IN) < 1e-6, at.Base.x / IN
    )
    normal = at.Rotation.multVec(V(0, 0, 1))
    h.check("parallel to the end face", abs(abs(normal.x) - 1.0) < 1e-9, normal)
    inch("Offset Plane")
    S["plane"] = planes[0].Name


def _coil():
    from Fission180Tests.gui import primitive_input as pi

    return pi.panel("CoilPanel")


def coil_open():
    h.click_empty()
    r.menu("CREATE", "Coil")


coil_open.done = lambda: _coil() is not None
coil_open.done_what = "the Coil dialog is open"


def coil_plane():
    p = _coil()
    h.check("Coil waits for a plane", p.state == "plane", p.state)
    plane = _planes()[0]
    body = r.shape_of("Piston Body")
    from fission180 import profile_pick

    # the plane's rectangle is as large as the part's box: its corners show beside the
    # round body (a person clicks one; the middle is inside the tube)
    look = h.view().getViewDirection()
    spot = None
    reach = 0.93 * R_OUT * IN
    for fy, fz in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        point = V(PLANE_IN * IN, fy * reach, fz * reach)
        if not profile_pick.hidden_by(body, point, look):
            spot = point
            break
    if h.check("a corner of the offset plane shows beside the body", spot is not None, r.looking()):
        h.click(spot)
    else:
        t.click_row(plane.Label)


def coil_centre():
    p = _coil()
    if h.check("the plane is taken: placing", p.state == "place", (p.state, p.message.text())):
        h.click(V(PLANE_IN * IN, 0, 0))  # the centre: the origin, seen on the plane


def coil_diameter():
    p = _coil()
    # report 1679: the book's "click-drag from the origin to the edge" is "click centre,
    # click edge or type Diameter" (Fusion's Coil also takes two clicks: centre, then size)
    h.check("the centre is taken", len(p.points) == 1, (p.state, p.points))
    r.type_field(p.diameter.widget, "0.70")


def coil_diameter_enter():
    from PySide6 import QtCore, QtTest

    p = _coil()
    if p.state == "place":  # a typed size is taken with Enter, as a click would be
        QtTest.QTest.keyClick(p.diameter.widget, QtCore.Qt.Key_Return)


coil_diameter_enter.done = lambda: _coil() is not None and _coil().state == "ready"
coil_diameter_enter.done_what = "the coil is placed"


def coil_revolutions():
    p = _coil()
    h.check(
        "Diameter 0.70 typed is 0.70 in", r.near(p.diameter.value(), 0.70 * IN), p.diameter.value()
    )
    r.type_field(p.revolutions.widget, "1.5")


def coil_height():
    r.type_field(_coil().height.widget, "-3")


def coil_section():
    h.check("Section Triangular (Internal)", r.choose(_coil().section, "Triangular (Internal)"))


def coil_position():
    p = _coil()
    if p.section_position.currentText() != "Inside":
        h.check("Section Position Inside", r.choose(p.section_position, "Inside"))


def coil_size():
    r.type_field(_coil().section_size.widget, "0.02")


def coil_ok():
    p = _coil()
    got = (p.diameter.value(), p.revolutions.value(), p.height.value(), p.section_size.value())
    want = (0.70 * IN, 1.5, -3 * IN, 0.02 * IN)
    h.check("the values are inches", all(r.near(a, b) for a, b in zip(got, want)), got)
    # report 1678: "Operation switched to Cut by itself"
    h.check(
        "Operation is Cut by itself", p.operation.currentText() == "Cut", p.operation.currentText()
    )
    h.check("no message", not p.message.text(), p.message.text())
    S["coil_t0"] = _now()
    r.ok()


coil_ok.done = lambda: _coil() is None
coil_ok.done_what = "the Coil dialog closed"
coil_ok.timeout_s = 240


def _now():
    import time

    return time.time()


def helpers_hidden(where):
    """No helper of a step is drawn: a coil's section (the triangle it sweeps) is the
    step's own, Fusion never shows it."""
    shown = [
        o.Label
        for o in r.doc().Objects
        if o.Label.endswith(" section") and o.ViewObject is not None and o.ViewObject.Visibility
    ]
    return h.check("%s: no coil section is drawn" % where, not shown, shown)


def coil_made():
    shape = r.shape_of("Piston Body")
    h.check("one valid solid", shape.isValid() and len(shape.Solids) == 1)
    cut = S.get("v_chamfer", shape.Volume + 1) - shape.Volume
    S["groove"] = cut
    # a triangle 0.02 in on a side, 1.5 turns round d0.70: about 0.111 mm2 x 84 mm
    h.check("one groove is cut (about 9 mm3)", 3.0 < cut < 20.0, cut)
    h.check("Coil 1 is in the timeline", "Coil 1" in t.titles(), t.titles())
    spans = [
        v.Point.x
        for v in shape.Vertexes
        if math.hypot(v.Point.y, v.Point.z) > (R_OUT - 0.021) * IN
        and 0.03 * IN < v.Point.x < 3.97 * IN
    ]
    if h.check("the groove's ends", bool(spans)):
        h.check(
            "it runs 3 in from the plane 0.5 in inside the body",
            abs(min(spans) - 0.5 * IN) < 0.6 and abs(max(spans) - 3.5 * IN) < 0.6,
            (min(spans) / IN, max(spans) / IN),
        )
    inch("Coil")
    r.timeline_ok("Coil")
    helpers_hidden("Coil")
    App.Console.PrintMessage(
        "[Fission 180] replay: Coil OK took %.1f s\n" % (_now() - S["coil_t0"])
    )
    r.cube_click("home")
    h.fit()
    h.shot("10-body-coil")


def _pattern():
    from Fission180Tests.gui import pattern_steps as ps

    return ps.panel()


def mirror_open():
    Gui.Selection.clearSelection()
    r.menu("CREATE", "Mirror")


mirror_open.done = lambda: _pattern() is not None
mirror_open.done_what = "the Mirror dialog is open"


def mirror_type():
    p = _pattern()
    App.Console.PrintMessage(
        "[Fission 180] replay: mirror fields %s type %s\n"
        % (sorted(p.fields), p.pattern_type.currentText())
    )
    if p.pattern_type.currentText() != "Features":
        h.check("Pattern Type Features", r.choose(p.pattern_type, "Features"))


def mirror_coil():
    from Fission180Tests.gui import pattern_steps as ps

    ps.timeline_click("Coil 1")  # report 1681: "Coil picked in the timeline"


def mirror_plane_box():
    from Fission180Tests.gui import pattern_steps as ps

    p = _pattern()
    h.check("the Coil is picked", len(p.options["objects"]) == 1, p.options["objects"])
    ps.click_box("plane")


def mirror_plane():
    pl.click_square("XZ_Plane")


def mirror_ok():
    p = _pattern()
    plane = p.options.get("plane")
    h.check(
        "the XZ plane is the mirror plane",
        plane is not None and "XZ" in str(getattr(plane[0], "Role", plane)),
        plane,
    )
    S["mirror_t0"] = _now()
    r.ok()


mirror_ok.done = lambda: _pattern() is None
mirror_ok.done_what = "the Mirror dialog closed"
mirror_ok.timeout_s = 300


def mirror_made():
    shape = r.shape_of("Piston Body")
    h.check("one valid solid", shape.isValid() and len(shape.Solids) == 1)
    cut = S.get("v_chamfer", 0) - shape.Volume
    one = S.get("groove", 9.0)
    # the mirrored groove crosses the first one three times: a little less than twice
    h.check("a second, crossing groove", 1.6 * one < cut < 2.0 * one + 1e-6, (cut, one))
    h.check("Mirror 1 is in the timeline", t.titles()[-1] == "Mirror 1", t.titles())
    inch("Mirror")
    r.timeline_ok("Mirror")
    helpers_hidden("Mirror")
    App.Console.PrintMessage(
        "[Fission 180] replay: Mirror OK took %.1f s\n" % (_now() - S["mirror_t0"])
    )
    S["v_pair"] = shape.Volume
    S["pair"] = cut


def knurl_open():
    Gui.Selection.clearSelection()
    S["knurl_t0"] = _now()
    r.menu("CREATE", "Circular Pattern")


knurl_open.done = lambda: _pattern() is not None
knurl_open.done_what = "the Circular Pattern dialog is open"


def knurl_type():
    p = _pattern()
    if p.pattern_type.currentText() != "Features":
        h.check("Pattern Type Features", r.choose(p.pattern_type, "Features"))


def knurl_coil():
    from Fission180Tests.gui import pattern_steps as ps

    ps.timeline_click("Coil 1")


def knurl_mirror():
    from Fission180Tests.gui import pattern_steps as ps

    ps.timeline_click("Mirror 1")


def knurl_axis_box():
    from Fission180Tests.gui import pattern_steps as ps

    p = _pattern()
    h.check("Coil and Mirror are picked", len(p.options["objects"]) == 2, p.options["objects"])
    ps.click_box("axis")


def knurl_axis():
    h.fit()
    pl.click_on_plane(V(4.3 * IN, 0, 0))  # the X axis where it leaves the body


def knurl_quantity():
    from Fission180Tests.gui import pattern_steps as ps

    p = _pattern()
    axis = p.options.get("axis")
    h.check("the X axis", axis is not None and getattr(axis[0], "Role", "") == "X_Axis", axis)
    S["typed"] = _now()
    ps.type_quantity(p.quantity, 6)


def knurl_ok():
    p = _pattern()
    took = _now() - S["typed"]
    h.check("Quantity 6", p.options["quantity"] == 6, p.options["quantity"])
    # report 1682: "the live preview of the pattern kept the app busy for > 30 s"
    h.speed_check("the dialog answered the typed 6 within 8 s", took < 8.0 * h.SLOWDOWN, took)
    App.Console.PrintMessage(
        "[Fission 180] replay: pattern preview after %.1f s: %s\n" % (took, p.info.text())
    )
    S["knurl_ok"] = _now()
    r.ok()


knurl_ok.done = lambda: _pattern() is None
knurl_ok.done_what = "the Circular Pattern dialog closed"
knurl_ok.timeout_s = 600


def knurl_made():
    took = _now() - S["knurl_ok"]
    shape = r.shape_of("Piston Body")
    h.check("one valid solid", shape.isValid() and len(shape.Solids) == 1)
    removed = S.get("v_chamfer", 0) - shape.Volume
    pair = S.get("pair", 17.0)
    # six pairs of long grooves cross each other often: far less than six times a pair
    h.check("the knurl: six pairs of grooves", 2.0 * pair < removed < 6.0 * pair, (removed, pair))
    h.check(
        "the timeline ends with the pattern",
        t.titles()[-1].startswith("Circular Pattern"),
        t.titles(),
    )
    inch("Circular Pattern")
    r.timeline_ok("Circular Pattern")
    helpers_hidden("Circular Pattern")
    r.check_box(
        "still 4 in long, d0.70 in",
        "Piston Body",
        [0, -R_OUT * IN, -R_OUT * IN, 4 * IN, R_OUT * IN, R_OUT * IN],
    )
    App.Console.PrintMessage("[Fission 180] replay: Circular Pattern OK took %.1f s\n" % took)
    h.fit()
    h.shot("10-body-knurl")


# == 6: the look, the design's row, the timeline group (report 1684-1688) ==========================
def _looks():
    from Fission180Tests.gui import looks_steps as k

    return k


def look_open():
    _looks().open_appearance()


look_open.done = lambda: _looks().panel() is not None
look_open.done_what = "the Appearance dialog is open"


def look_search():
    from Fission180Tests.gui import widget_input as w

    # report 1684: "Search Anodized in Appearance: no search box"
    p = _looks().panel()
    w.click(p.search)
    w.type_text(p.search, "Anodized")


def look_drop(label, component, shot):
    def step():
        k = _looks()
        names = k.library_labels()
        h.check("the search lists the looks asked for", label in names, names)
        h.fit()
        spot = r.seen_face_spot(r.shape_of(component))
        if h.check("a face of %s is in view" % component, spot is not None):
            h.check("the look is dragged onto the body", k.drop_look(label, spot))

    return r.named(step, "look_drop_" + shot)


def look_ok():
    r.ok()


look_ok.done = r.dialog_closed
look_ok.done_what = "the Appearance dialog closed"


def look_is(label, component, where):
    """The body of `component` has the look `label`: stored, and shown in the 3D view."""
    k = _looks()
    body = r.bodies_of(component)[0]
    got = k.body_look_label(body)
    ok = h.check("%s: %s has the look %s" % (where, component, label), got == label, got)
    from fission180 import appearance

    look = appearance.effective(body)
    want = tuple(look["color"][:3]) if look else None
    shown = tuple(body.ViewObject.ShapeColor[:3]) if not _tip_colour(body) else _tip_colour(body)
    near = want is not None and all(abs(a - b) < 0.02 for a, b in zip(shown, want))
    return h.check("%s: ...and it is drawn in that colour" % where, near, (shown, want)) and ok


def _tip_colour(body):
    """The colour the body's solid is drawn in (its last step shows it)."""
    try:
        tip = body.Tip
        view = tip.ViewObject if tip is not None else None
        if view is not None and view.Visibility:
            return tuple(view.ShapeColor[:3])
    except Exception:
        pass
    return None


def body_look():
    look_is("Aluminium, anodized blue", "Piston Body", "Appearance")
    inch("Appearance")
    h.shot("10-body-blue")


def root_activate():
    # report 1686: "Root dot activates the root"
    r.click_radio(r.doc().Label)


root_activate.done = lambda: r.active_label() == ""
root_activate.done_what = "the design's row is active"


def group_first():
    S["titles"] = t.titles()
    h.check(
        "with the design active the timeline shows every step", len(S["titles"]) >= 9, S["titles"]
    )
    t.click(S["titles"][0])


def group_last():
    from PySide6 import QtCore

    t.click(S["titles"][-1], QtCore.Qt.ShiftModifier)


def group_create():
    # report 1687: "right-click > Group Features (book: Create Group)": Fusion's name
    entries = [e[0] for e in t.menu_entries(S["titles"][-1])]
    h.check("the menu offers Create Group", "Create Group" in entries, entries)
    t.menu(S["titles"][-1], "Create Group")


def _groups():
    found = {}
    for item in t.tl().items():
        if item.group:
            found.setdefault(item.group_name, []).append(item.display)
    return found


def _group_header(name):
    for widget, _left, _right in t.tl()._slots:
        if widget.objectName().startswith("Fission180Group_") and widget.name == name:
            return widget
    return None


GROUPS = ("Piston Body", "End Cap", "O-rings", "Piston End", "Piston")


def group_rename(new):
    def step():
        from Fission180Tests.gui import widget_input as w

        fresh = [name for name in _groups() if name not in GROUPS]
        if not h.check("the steps are one new group", len(fresh) == 1, _groups()):
            return
        header = _group_header(fresh[0])
        if h.check("the group's folder is shown", header is not None):
            w.right_click(header, w.center(header), "Rename")

    step.done = lambda: t.rename_field() is not None
    step.done_what = "the group's name box"
    return r.named(step, "group_rename_" + new.replace(" ", "_"))


def group_name(new):
    def step():
        from PySide6 import QtCore, QtTest

        field = t.rename_field()
        field.selectAll()
        QtTest.QTest.keyClicks(field, new)
        QtTest.QTest.keyClick(field, QtCore.Qt.Key_Return)

    return r.named(step, "group_name_" + new.replace(" ", "_"))


def body_grouped():
    groups = _groups()
    h.check("the group is called Piston Body", "Piston Body" in groups, groups)
    h.check(
        "every step of the body is in it",
        len(groups.get("Piston Body", [])) == len(S["titles"]),
        groups,
    )
    r.timeline_ok("Create Group")
    inch("Create Group")
    look_is("Aluminium, anodized blue", "Piston Body", "the group")
    h.shot("10-body-group")


# == 7: End Cap (report 1689-1699) =================================================================
# A stand-in to the report's numbers: a d0.70 x 0.25 head and a d3/8 x 0.5 shank (the 3/8-16
# thread), the corner under the head rounded R0.04 (the seat of the O-ring), drawn 1 in to
# the left of the Piston Body's end (the joint brings it home, report 1722).
CAP_HEAD, CAP_SHANK, CAP_R, CAP_FILLET, CAP_GAP = 0.25, 0.5, 3.0 / 8 / 2, 0.04, 1.0
CAP_X0 = -(CAP_GAP + CAP_HEAD)  # the head's outer face
CAP_X1 = -CAP_GAP  # under the head
CAP_X2 = -CAP_GAP + CAP_SHANK  # the shank's end


def component_steps(name, key):
    """ASSEMBLE > New Component, the name typed, OK."""

    def open_dialog():
        S["grounded_before"] = [p.Label for p in _parts() if r.grounded(p.Label)]
        j.menu("New Component")

    open_dialog.done = lambda: cs.new_component_panel() is not None
    open_dialog.done_what = "the New Component dialog is open"

    def type_name():
        p = cs.new_component_panel()
        # report 1725 (bug 9): steps still selected in the timeline ticked From Bodies and
        # MOVED the body into the new component
        h.check("From Bodies is not ticked", not p.from_bodies.isChecked(), p.bodies_label.text())
        cs.type_name(name)
        r.ok()

    type_name.done = lambda: cs.new_component_panel() is None
    type_name.done_what = "the dialog closed"

    def made():
        h.check("%s is the active component" % name, r.active_label() == name, r.active_label())
        h.check("%s is empty" % name, not r.bodies_of(name), [b.Label for b in r.bodies_of(name)])
        # report 1689: "Piston Body had to be grounded by hand again"
        now = [p.Label for p in _parts() if r.grounded(p.Label)]
        h.check(
            "Piston Body is still grounded, %s is free to move" % name,
            "Piston Body" in now and name not in now,
            (S["grounded_before"], now),
        )
        owner = _owner(name)
        h.check("%s is at the top level" % name, owner == "", owner)
        inch("New Component " + name)

    return [
        r.named(open_dialog, key + "_component"),
        r.named(type_name, key + "_component_name"),
        r.named(made, key + "_component_made"),
    ]


def _parts():
    from fission180 import components

    return components.list_components(r.doc())


def _owner(label):
    from fission180 import components

    owner = components.container_of(r.part(label))
    return owner.Label if owner is not None else ""


CAP_GRID = [(-6, 0), (-6, 2), (-5, 2), (-5, 1), (-3, 1), (-3, 0)]


def cap_polyline():
    sketch = r.sk()
    step = r.grid_pitch()
    S["pitch"] = step
    S["first"] = r.polyline([V(x * step, y * step, 0) for x, y in CAP_GRID])
    S["cap_sketch"] = sketch.Name


def cap_drawn():
    sketch = r.sk()
    lines = [g for g in sketch.Geometry[S["first"] :] if g.TypeId == "Part::GeomLineSegment"]
    h.check("six lines", len(lines) == 6, len(lines))
    step = S["pitch"]
    ends = sorted((round(g.StartPoint.x / step, 6), round(g.StartPoint.y / step, 6)) for g in lines)
    h.check("every corner on the grid crossing that was clicked", ends == sorted(CAP_GRID), ends)
    from fission180 import components

    owner = components.container_of(components.body_of(sketch) or sketch)
    h.check("the sketch is in End Cap", owner is not None and owner.Label == "End Cap", owner)
    S["pitch_now"] = step
    h.shot("10-cap-polyline")


def cap_dim_head():
    # the first dimension scales the whole sketch: one grid step becomes 0.25 in
    r.dimension([r.mid(_line(1))], _beside(1, 0, 1.0), "0.25")


def cap_scaled():
    sketch = r.sk()
    h.check("0.25 typed is 0.25 in", r.near(sketch.Geometry[_line(1)].length(), 0.25 * IN))
    h.check(
        "the whole sketch was scaled with it",
        r.near(sketch.Geometry[_line(3)].length(), 0.5 * IN, 1e-6),
        sketch.Geometry[_line(3)].length() / IN,
    )
    S["pitch_now"] = 0.25 * IN
    r.bring_into_view([V(-7 * 0.25 * IN, -0.3 * IN, 0), V(0, 0.8 * IN, 0)])


def cap_dim_shank():
    r.dimension([r.mid(_line(3))], _beside(3, 0, 0.8), "0.5")


def cap_dim_shank_radius():
    r.dimension([r.mid(_line(4))], _beside(4, 0.8, 0), "3/8/2")


def cap_dim_head_radius():
    r.dimension([r.mid(_line(0))], _beside(0, -0.8, 0), "0.70/2")


def cap_dim_gap():
    # the shank's end is 0.5 in from the origin (the Piston Body's end)
    end = r.sk().Geometry[_line(5)].StartPoint
    r.dimension([V(end), V(0, 0, 0)], V(end.x / 2.0, -0.6 * S["pitch_now"], 0), "0.5")


def cap_dimensioned():
    sketch = r.sk()
    got = sorted(
        (round(g.StartPoint.x / IN, 5), round(g.StartPoint.y / IN, 5))
        for g in sketch.Geometry[S["first"] :]
        if g.TypeId == "Part::GeomLineSegment"
    )
    want = [
        (CAP_X0, 0),
        (CAP_X0, R_OUT),
        (CAP_X1, R_OUT),
        (CAP_X1, CAP_R),
        (CAP_X2, CAP_R),
        (CAP_X2, 0),
    ]
    want = sorted((round(a, 5), round(b, 5)) for a, b in want)
    h.check("the End Cap's profile has its numbers", got == want, got)
    r.fully_constrained("End Cap before the fillet")
    inch("the End Cap's dimensions")


def cap_fillet():
    r.menu("MODIFY", "Fillet")


def cap_fillet_corner():
    from Fission180Tests.gui import sketch_tools_steps as st

    h.check("the sketch Fillet runs", st.tool_title() == "Fillet", st.tool_title())
    r.click(V(CAP_X1 * IN, CAP_R * IN, 0))  # the corner under the head


def cap_fillet_radius():
    from Fission180Tests.gui import sketch_tools_steps as st

    h.check("the corner is picked", len(st.tool().corners) == 1, st.tool().corners)
    # report 1692: "the Fillet's typed radius (0.04) was not used (0.0317 kept)"
    st.keys("0.04\n")


def cap_filleted():
    sketch = r.sk()
    arcs = [g for g in sketch.Geometry if g.TypeId == "Part::GeomArcOfCircle"]
    h.check(
        "0.04 typed is the arc's radius: 0.04 in",
        len(arcs) == 1 and r.near(arcs[0].Radius, CAP_FILLET * IN, 1e-9),
        [a.Radius / IN for a in arcs],
    )
    kinds = [c.Type for c in sketch.Constraints]
    h.check(
        "two Tangents and an R dimension",
        kinds.count("Tangent") == 2 and kinds.count("Radius") == 1,
        kinds,
    )
    r.fully_constrained("End Cap")
    xs = sorted(
        {
            round(p.x / IN, 5)
            for i, g in enumerate(sketch.Geometry)
            if g.TypeId == "Part::GeomLineSegment" and not sketch.getConstruction(i)
            for p in (g.StartPoint, g.EndPoint)
        }
    )
    # the dimensions still measure to the corner the fillet replaced
    h.check("the shank is still 0.5 in long", round(CAP_X2, 5) in xs and round(CAP_X0, 5) in xs, xs)
    inch("the sketch Fillet")
    h.shot("10-cap-sketch")


def _cap_profile():
    """The End Cap's half profile (inches), the fillet's arc as short chords."""
    pts = [(CAP_X0, 0.0), (CAP_X0, R_OUT), (CAP_X1, R_OUT), (CAP_X1, CAP_R + CAP_FILLET)]
    cx, cy = CAP_X1 + CAP_FILLET, CAP_R + CAP_FILLET
    n = 64
    for i in range(1, n):
        a = math.pi + (math.pi / 2.0) * i / n
        pts.append((cx + CAP_FILLET * math.cos(a), cy + CAP_FILLET * math.sin(a)))
    pts += [(CAP_X1 + CAP_FILLET, CAP_R), (CAP_X2, CAP_R), (CAP_X2, 0.0)]
    return pts


def cap_revolve_open():
    r.menu("CREATE", "Revolve")


cap_revolve_open.done = lambda: _revolve() is not None
cap_revolve_open.done_what = "the Revolve dialog is open"


def cap_revolve_axis():
    p = _revolve()
    h.check("the one profile is taken by itself", len(p.profiles) == 1, p.profiles)
    h.fit()
    h.click(V(-1.6 * IN, 0, 0))  # the X axis, left of the cap


def cap_revolve_ok():
    p = _revolve()
    axis = p.axis
    ok = axis is not None and "X_Axis" in str(getattr(axis[0], "Role", axis))
    h.check("the X axis is the axis", ok, axis)
    # report pattern 3: "a new component's first extrude defaults to Cut"
    operation = p.options.get("operation")
    h.check("New Body: the End Cap is empty", operation in ("new_body", "new"), operation)
    r.ok()


cap_revolve_ok.done = lambda: _revolve() is None
cap_revolve_ok.done_what = "the Revolve dialog closed"


def cap_revolved():
    want = r.pappus([(a * IN, b * IN) for a, b in _cap_profile()])
    r.check_volume("the End Cap, by Pappus", "End Cap", want, 2e-4)
    box = [CAP_X0 * IN, -R_OUT * IN, -R_OUT * IN, CAP_X2 * IN, R_OUT * IN, R_OUT * IN]
    r.check_box("the End Cap 1 in left of the body", "End Cap", box)
    h.check(
        "one body in End Cap, one in Piston Body",
        len(r.bodies_of("End Cap")) == 1 and len(r.bodies_of("Piston Body")) == 1,
    )
    # report bugs 5-10: the new solid went into (or cut) another component's body
    look_is("Aluminium, anodized blue", "Piston Body", "the End Cap's Revolve")
    inch("the End Cap's Revolve")
    r.timeline_ok("the End Cap's Revolve")
    h.shot("10-cap-revolved")


# == 8: the End Cap's chamfers, cosmetic thread, look, group; drag and undo (1697-1701) =============
def _cam_rim(x_in, radius_in):
    """A point of the circle at x on the side the home view looks at (front, top)."""
    return _rim(x_in, radius_in, 135.0)


def cap_chamfer_head():
    r.cube_click("home")
    h.fit()
    r.click_rim(r.rim_points(CAP_X0 * IN, R_OUT * IN))  # the head's outer rim


def cap_chamfer_head_size():
    p = _blend()
    h.check("set 1: the head's outer rim", p is not None and len(p.refs) == 1, p and p.refs)
    r.type_field(p.distance.widget, "0.05")


def cap_chamfer_set_2():
    p = _blend()
    h.check("set 2 is the current one", p.active == 1 and p.rows.count() == 2, p.active)
    r.click_rim(r.rim_points(CAP_X1 * IN, R_OUT * IN))  # the rim under the head
    h.wait_for(lambda: len(p.refs) == 1, "the rim under the head to be picked")
    # (the set's value box now floats beside that rim: the next rim is clicked clear of it)
    r.click_rim(r.rim_points(CAP_X2 * IN, CAP_R * IN))  # the shank's end
    h.wait_for(lambda: len(p.refs) == 2, "the shank's end to be picked")
    r.type_field(p.distance.widget, "0.02")


def cap_chamfer_ok():
    p = _blend()
    h.check("set 2: two rims", len(p.refs) == 2, p.refs)
    h.check("no message in the Chamfer dialog", not _message(p), _message(p))
    r.ok()


cap_chamfer_ok.done = lambda: _blend() is None
cap_chamfer_ok.done_what = "the Chamfer dialog closed"
cap_chamfer_ok.timeout_s = 120


def _cap_volume():
    plain = r.pappus([(a * IN, b * IN) for a, b in _cap_profile()])
    return plain - _ring(0.05, R_OUT, True) - _ring(0.02, R_OUT, True) - _ring(0.02, CAP_R, True)


def cap_chamfered():
    r.check_volume(
        "0.05 and 0.02 (twice) are inches: the volume by Pappus", "End Cap", _cap_volume(), 2e-4
    )
    inch("the End Cap's chamfers")
    r.timeline_ok("the End Cap's chamfers")


def cap_thread_face():
    p = _thread()
    h.check(
        "Thread remembers ANSI Unified",
        p.standard.currentData() == "ansi",
        p.standard.currentText(),
    )
    shape = r.shape_of("End Cap")
    shank = r.cylinders(shape, CAP_R * IN)
    spot = r.seen_spot(shank[0]) if shank else None
    if h.check("the shank is in view", spot is not None, len(shank)):
        h.click(spot)


def cap_thread_ok():
    p = _thread()
    if not h.check(
        "the shank is picked", p is not None and len(p.faces) == 1, p and p.message.text()
    ):
        return
    h.check(
        "3/8-16 UNC is offered for the d3/8 shank",
        p.designation.currentText() == "3/8-16 UNC",
        p.designation.currentText(),
    )
    # report 1698: "cosmetic thread (Modeled off)"; the last thread was modeled
    r.tick(p.modeled, False)
    h.caught_up(p)
    h.check("Modeled is off", not p.modeled.isChecked())
    r.ok()


cap_thread_ok.done = lambda: _thread() is None
cap_thread_ok.done_what = "the Thread dialog closed"


def cap_threaded():
    from fission180 import thread

    r.check_volume("a cosmetic thread cuts nothing", "End Cap", _cap_volume(), 2e-4)
    made = [o for o in r.doc().Objects if thread.is_thread(o)]
    h.check("two Thread steps (the body's, the cap's)", len(made) == 2, [o.Label for o in made])
    cosmetic = [o for o in made if not o.Modeled]
    h.check("the cap's is cosmetic", len(cosmetic) == 1)
    inch("the cosmetic Thread")
    r.timeline_ok("the cosmetic Thread")


def look_search_brass():
    from Fission180Tests.gui import widget_input as w

    p = _looks().panel()
    w.click(p.search)
    w.type_text(p.search, "Brass")


def cap_look():
    look_is("Brass", "End Cap", "Appearance")
    look_is("Aluminium, anodized blue", "Piston Body", "the End Cap's look")
    h.shot("10-cap-brass")


def _loose_titles():
    """The steps the timeline shows outside every group."""
    return [i.display for i in t.tl().items() if not i.group]


def group_loose_first():
    S["loose"] = _loose_titles()
    h.check("the new part's steps are outside the first group", len(S["loose"]) >= 4, S["loose"])
    t.click(S["loose"][0])


def group_loose_last():
    from PySide6 import QtCore

    t.click(S["loose"][-1], QtCore.Qt.ShiftModifier)


def group_loose_create():
    t.menu(S["loose"][-1], "Create Group")


def grouped(name):
    def step():
        groups = _groups()
        h.check("the group is called %s" % name, name in groups, sorted(groups))
        h.check(
            "the steps of %s are in it" % name, groups.get(name) == S["loose"], groups.get(name)
        )
        r.timeline_ok("the group " + name)
        inch("the group " + name)

    return r.named(step, "grouped_" + name.replace(" ", "_"))


def _place(label):
    p = r.part(label).Placement
    return [round(v, 4) for v in (p.Base.x, p.Base.y, p.Base.z)] + [
        round(a, 6) for a in p.Rotation.Q
    ]


def cap_drag():
    # report 1700: "Dragging the ungrounded End Cap moves it; Ctrl+Z puts it back (and
    # switches units to mm). Friction: the drag + undo froze the app for ~80 s."
    h.fit()
    S["cap_at"], S["body_at"] = _place("End Cap"), _place("Piston Body")
    spot = r.seen_face_spot(r.shape_of("End Cap"))
    if h.check("the End Cap is in view", spot is not None):
        S["drag_t0"] = _now()
        h.drag(h.screen_point(spot), h.screen_point(spot + V(0, 0, 0.6 * IN)), steps=10)


def cap_dragged():
    took = _now() - S["drag_t0"]
    moved = _place("End Cap")
    h.check("the End Cap moved with the mouse", moved != S["cap_at"], moved)
    h.check("the grounded Piston Body stayed", _place("Piston Body") == S["body_at"])
    h.speed_check("the drag took less than 20 s", took < 20.0 * h.SLOWDOWN, took)
    App.Console.PrintMessage("[Fission 180] replay: dragging the End Cap took %.1f s\n" % took)
    inch("the drag")
    S["undo_t0"] = _now()
    t.ctrl("z")


def cap_drag_undone():
    took = _now() - S["undo_t0"]
    h.check("Ctrl+Z puts the End Cap back", _place("End Cap") == S["cap_at"], _place("End Cap"))
    box = [CAP_X0 * IN, -R_OUT * IN, -R_OUT * IN, CAP_X2 * IN, R_OUT * IN, R_OUT * IN]
    r.check_box("...exactly where it was", "End Cap", box)
    inch("Ctrl+Z of the drag")  # report 1648 (bug 2): the units went back to mm here
    h.check(
        "the groups are still there",
        sorted(_groups()) == ["End Cap", "Piston Body"],
        sorted(_groups()),
    )
    look_is("Brass", "End Cap", "Ctrl+Z of the drag")
    h.speed_check("the undo took less than 20 s", took < 20.0 * h.SLOWDOWN, took)
    App.Console.PrintMessage("[Fission 180] replay: undoing the drag took %.1f s\n" % took)
    r.timeline_ok("Ctrl+Z of the drag")


# == 9: the O-rings (report 1702-1721) =============================================================
# The book inserts McMaster-Carr parts (out of scope); INSERT > Hardware has the same standard
# O-rings by their AS568 dash numbers. -012 (0.364 x 0.070) goes on the End Cap's d3/8 shank.
ORING_CAP = "O-Ring AS568-012"
ORING_CS = 0.070


def _bh():
    from Fission180Tests.gui import book_hardware_steps as bh

    return bh


def _c2():
    from Fission180Tests.gui import component2_steps as c2

    return c2


def hardware_open():
    _bh().open_hardware()


hardware_open.done = lambda: _bh().is_open()
hardware_open.done_what = "the Hardware dialog is open"


def hardware_search(text, want):
    def search():
        _bh().search(text)

    def pick():
        bh = _bh()
        h.check("Search offers %s" % want, bh.results()[:1] == [want], bh.results()[:3])
        bh.click_result(0)

    key = text.replace(" ", "_").replace("-", "_")
    return [r.named(search, "hardware_search_" + key), r.named(pick, "hardware_pick_" + key)]


def oring_ok():
    bh = _bh()
    shown = bh.shown()
    h.check("an inch O-ring by its dash number", shown[:2] == ("Inch", "O-ring"), shown)
    h.check(
        "nothing clicked: OK puts it at the origin",
        "origin" in bh.panel().hint.text(),
        bh.panel().hint.text(),
    )
    r.ok()


oring_ok.done = lambda: _c2().component_panel() is not None
oring_ok.done_what = "the Move dialog opens on the O-ring"


def oring_move(dx_text):
    def step():
        c2 = _c2()
        p = c2.component_panel()
        # report 1713: "Move with Y Angle 90 and X Distance, like the book's placement step"
        c2.type_value(p, "ry", "90")
        c2.type_value(p, "dx", dx_text)

    return r.named(step, "oring_move_" + dx_text.replace("-", "m").replace(".", "_"))


def move_ok():
    r.ok()


move_ok.done = lambda: _c2().component_panel() is None
move_ok.done_what = "the Move dialog closed"


def _ring_box(label):
    from fission180 import components

    part = r.part(label)
    bodies = components.bodies_in(r.doc(), part, recursive=True)
    from fission180 import bodies as bodies_module

    shape = bodies_module.global_shape(bodies[0])
    b = shape.optimalBoundingBox(False, False)
    return [round(v, 4) for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)]


def oring_placed(label, x_in, inside_in):
    def step():
        h.check(
            "%s is a component at the top level" % label,
            r.part(label) is not None and _owner(label) == "",
            [p.Label for p in _parts()],
        )
        box = _ring_box(label)
        out = (inside_in + 2 * ORING_CS) * IN / 2.0
        # (the part's own origin is on the face it lies on, not in its middle)
        want = [x_in * IN, -out, -out, (x_in + ORING_CS) * IN, out, out]
        # typed -2 is -2 in; turned 90 degrees about Y the ring stands across the X axis
        h.check(
            "the O-ring stands across the X axis at x = %g in" % x_in,
            all(abs(a - b) < 1e-3 for a, b in zip(box, want)),
            (box, want),
        )
        h.check("an inserted part is not grounded", not r.grounded(label))
        h.check(
            "the active component is still the design", r.active_label() == "", r.active_label()
        )
        inch("the O-ring's Move")
        r.timeline_ok("Hardware")

    return r.named(step, "oring_placed_" + label[-3:])


def hide_construction():
    """The Piston Body's offset plane is drawn as large as the whole part (FreeCAD sizes a
    plane to its body; Fusion to the face it was made from), so from the home view it lies
    in front of the End Cap's shank, see-through, and a Joint takes the plane there. Its
    folder's eye is clicked, as a person hides what is in the way (the report's tester hid
    parts for the picks too, line 1720). Listed in the session log as a hitch not fixed."""
    S["plane_shown"] = t.shown(_planes()[0])
    t.click_eye("Construction")


def construction_hidden():
    h.check(
        "the offset plane was shown, and is hidden now",
        S["plane_shown"] and not t.shown(_planes()[0]),
    )


def joint_start():
    j.press_j()


joint_start.done = lambda: j.joint_panel() is not None
joint_start.done_what = "the Joint dialog is open"


def _torus_spot(label):
    from fission180 import bodies as bodies_module
    from fission180 import components

    body = components.bodies_in(r.doc(), r.part(label), recursive=True)[0]
    shape = bodies_module.global_shape(body)
    return r.seen_face_spot(shape)


def joint_pick_ring(label, centre_in):
    def step():
        from Fission180Tests.gui import book_joints_steps as bj

        h.fit()
        spot = _torus_spot(label)
        if not h.check("the O-ring is in view", spot is not None):
            return
        bj.hover_point(spot)
        p = j.joint_panel()
        hot = bj.hot(p)
        # report 1716: "clicking a round surface snaps to the nearest snap point, usually an
        # EDGE MIDPOINT, so the O-ring landed off-axis"
        App.Console.PrintMessage(
            "[Fission 180] replay: ring snaps %s hot %s\n"
            % (bj.kinds(p), hot and (hot["kind"], hot["point"]))
        )
        h.check(
            "the O-ring's only snap is its centre, on its axis",
            hot is not None and (hot["point"] - V(centre_in * IN, 0, 0)).Length < 1e-4,
            hot and (hot["kind"], hot["point"]),
        )
        h.click(spot)

    return r.named(step, "joint_pick_ring_" + label[-3:])


def joint_pick_cap_end():
    from Fission180Tests.gui import book_joints_steps as bj

    p = j.joint_panel()
    snap = p.snaps["comp1"]
    h.check(
        "the O-ring is component 1, by its centre",
        snap is not None and p.active == "comp2",
        (snap and snap["kind"], p.active),
    )
    shape = r.shape_of("End Cap")
    end = [
        f
        for f in shape.Faces
        if f.Surface.TypeId == "Part::GeomPlane" and abs(f.CenterOfMass.x - CAP_X2 * IN) < 1e-6
    ]
    spot = r.seen_spot(end[0]) if end else None
    if not h.check("the flat end of the shank is in view", spot is not None, len(end)):
        return
    bj.hover_point(spot)
    hot = bj.hot(p)
    App.Console.PrintMessage(
        "[Fission 180] replay: shank end snaps %s hot %s\n"
        % (bj.kinds(p), hot and (hot["kind"], hot["point"]))
    )
    h.check(
        "the lit snap of the round end face is its centre",
        hot is not None and (hot["point"] - V(CAP_X2 * IN, 0, 0)).Length < 1e-4,
        hot and (hot["kind"], hot["point"]),
    )
    h.click(spot)


def joint_ring_offset():
    p = j.joint_panel()
    h.check(
        "both sides are picked",
        p.snaps["comp1"] is not None and p.snaps["comp2"] is not None,
        p.active,
    )
    box = _ring_box(ORING_CAP)
    h.check(
        "the O-ring jumped onto the shank's end, on the axis",
        abs((box[0] + box[3]) / 2 - CAP_X2 * IN) < 1e-3
        and abs(box[1] + box[4]) < 1e-3
        and abs(box[2] + box[5]) < 1e-3,
        box,
    )
    # report 1719: "then Offset Z -0.465 in (end cap) to slide the O-ring into place"
    r.type_field(p.offset_fields["z"].widget, "-0.465")


def joint_ring_ok():
    p = j.joint_panel()
    h.check("no problem shown", p.message.text() == "", p.message.text())
    r.ok()


joint_ring_ok.done = lambda: j.joint_panel() is None
joint_ring_ok.done_what = "the Joint dialog closed"


def joint_ring_made():
    box = _ring_box(ORING_CAP)
    seat = (CAP_X1 + ORING_CS / 2) * IN  # against the head, in the rounded corner
    h.check(
        "-0.465 typed is 0.465 in along the shank: the O-ring sits under the head",
        abs((box[0] + box[3]) / 2 - seat) < 1e-3,
        ((box[0] + box[3]) / 2 / IN, seat / IN),
    )
    h.check("still on the axis", abs(box[1] + box[4]) < 1e-3 and abs(box[2] + box[5]) < 1e-3, box)
    made = j.joint_list()
    kinds = [x.Label for x in made]
    h.check("one Rigid joint", len([k for k in kinds if k.startswith("Rigid")]) == 1, kinds)
    box_cap = [CAP_X0 * IN, -R_OUT * IN, -R_OUT * IN, CAP_X2 * IN, R_OUT * IN, R_OUT * IN]
    r.check_box("the End Cap did not move (the O-ring came to it)", "End Cap", box_cap)
    inch("Joint")
    r.timeline_ok("Joint")
    h.shot("10-oring-cap")


# == 10: the End Cap joined to the Piston Body; Isolate (report 1722-1724) =========================
def _plane_face(label, x_in):
    shape = r.shape_of(label)
    found = [
        f
        for f in shape.Faces
        if f.Surface.TypeId == "Part::GeomPlane" and abs(f.CenterOfMass.x - x_in * IN) < 0.05
    ]
    return max(found, key=lambda f: f.Area) if found else None


def joint_pick_cap_head():
    from Fission180Tests.gui import book_joints_steps as bj

    r.cube_click("home")
    h.fit()
    face = _plane_face("End Cap", CAP_X1)
    spot = r.seen_spot(face) if face is not None else None
    if not h.check("the face under the End Cap's head is in view", spot is not None):
        return
    bj.hover_point(spot)
    hot = bj.hot(j.joint_panel())
    h.check(
        "its lit snap is on the axis, under the head",
        hot is not None and (hot["point"] - V(CAP_X1 * IN, 0, 0)).Length < 1e-4,
        hot and (hot["kind"], hot["point"]),
    )
    h.click(spot)


def joint_pick_body_end():
    from Fission180Tests.gui import book_joints_steps as bj

    p = j.joint_panel()
    h.check("the End Cap is component 1", p.snaps["comp1"] is not None and p.active == "comp2")
    r.orbit(-260, 0)  # the Piston Body's end face comes into view
    face = _plane_face("Piston Body", 0.0)
    spot = r.seen_spot(face) if face is not None else None
    if not h.check("the Piston Body's end face is in view", spot is not None, r.looking()):
        return
    bj.hover_point(spot)
    hot = bj.hot(p)
    # (the threaded hole's mouth is not round any more: its centre must still be the axis)
    h.check(
        "its lit snap is on the axis, at the body's end",
        hot is not None and (hot["point"] - V(0, 0, 0)).Length < 1e-4,
        hot and (hot["kind"], hot["point"]),
    )
    h.click(spot)


def joint_cap_ok():
    p = j.joint_panel()
    h.check("both sides are picked", p.snaps["comp1"] is not None and p.snaps["comp2"] is not None)
    h.check("no problem shown", p.message.text() == "", p.message.text())
    r.ok()


joint_cap_ok.done = lambda: j.joint_panel() is None
joint_cap_ok.done_what = "the Joint dialog closed"

CAP_HOME = [-CAP_HEAD * IN, -R_OUT * IN, -R_OUT * IN, CAP_SHANK * IN, R_OUT * IN, R_OUT * IN]


def cap_joined():
    # report 1722: "it moved 1 in and the O-ring (rigidly joined) moved with it"
    r.check_box(
        "the End Cap moved 1 in: its head on the body's end, the shank inside", "End Cap", CAP_HOME
    )
    box = _ring_box(ORING_CAP)
    seat = ORING_CS / 2 * IN
    h.check(
        "the O-ring came with it",
        abs((box[0] + box[3]) / 2 - seat) < 1e-3 and abs(box[1] + box[4]) < 1e-3,
        box,
    )
    r.check_box(
        "the grounded Piston Body stayed",
        "Piston Body",
        [0, -R_OUT * IN, -R_OUT * IN, 4 * IN, R_OUT * IN, R_OUT * IN],
    )
    rigid = [x.Label for x in j.joint_list() if x.Label.startswith("Rigid")]
    h.check("two Rigid joints", len(rigid) == 2, [x.Label for x in j.joint_list()])
    inch("the End Cap's Joint")
    r.timeline_ok("the End Cap's Joint")
    r.cube_click("home")
    h.fit()
    h.shot("10-cap-joined")


def _shown(label):
    return all(t.shown(b) for b in r.bodies_of(label)) and t.shown(r.part(label))


def isolate_cap():
    S["menu"] = [e[0] for e in t.row_menu_entries("End Cap")]
    t.row_menu("End Cap", "Isolate")


def isolated_cap():
    h.check("the menu offers Isolate", "Isolate" in S["menu"], S["menu"])
    h.check(
        "only the End Cap is shown",
        _shown("End Cap") and not _shown("Piston Body") and not t.shown(r.part(ORING_CAP)),
    )
    S["menu"] = [e[0] for e in t.row_menu_entries("End Cap")]
    h.shot("10-isolated")
    # (the book: Unisolate; the same entry under Fission 180's own name)
    t.row_menu("End Cap", "Exit Isolate")


def unisolated():
    h.check("the isolated row offers Exit Isolate", "Exit Isolate" in S["menu"], S["menu"])
    h.check(
        "everything is shown again",
        _shown("End Cap") and _shown("Piston Body") and t.shown(r.part(ORING_CAP)),
    )
    look_is("Aluminium, anodized blue", "Piston Body", "Exit Isolate")  # report 1744
    look_is("Brass", "End Cap", "Exit Isolate")
    inch("Isolate")


# == 11: Piston End and Piston (report 1725-1733) ===================================================
# Stand-ins: the knob "Piston End" d0.70 x 0.75 at the body's open end (x 4 to 4.75), and the
# "Piston" rod d5/16 from x 1 to 4.5 with the O-ring's groove 0.09 wide, its middle 5/32 from
# the tip, its floor d0.208 (AS568-009).
KNOB_X0, KNOB_T = 4.0, 0.75
ROD_X0, ROD_LEN, R_ROD, R_GROOVE, GROOVE_W = 1.0, 3.5, 5.0 / 16 / 2, 0.208 / 2, 0.09
ROD_LAND = 5.0 / 32 - GROOVE_W / 2
KNOB_GRID = [(11, 0), (11, 1), (13, 1), (13, 0)]
ROD_GRID = [(9, 0), (9, 2), (10, 2), (10, 1), (11, 1), (11, 2), (18, 2), (18, 0)]


def draw(grid, key):
    def step():
        pitch = r.grid_pitch()
        S["pitch"] = S["pitch_now"] = pitch
        S["first"] = r.polyline([V(x * pitch, y * pitch, 0) for x, y in grid])
        lines = [g for g in r.sk().Geometry[S["first"] :] if g.TypeId == "Part::GeomLineSegment"]
        ends = sorted(
            (round(g.StartPoint.x / pitch, 6), round(g.StartPoint.y / pitch, 6)) for g in lines
        )
        h.check("every corner on the grid crossing that was clicked", ends == sorted(grid), ends)

    return r.named(step, key + "_polyline")


def _corner(index):
    """Where line `index` of the polyline starts (a sketch point)."""
    return V(r.sk().Geometry[_line(index)].StartPoint)


def knob_dim_radius():
    r.dimension([r.mid(_line(0))], _beside(0, -1.0, 0), "0.70/2")


def knob_scaled():
    sketch = r.sk()
    App.Console.PrintMessage(
        "[Fission 180] replay: knob sketch external %d constraints %s expressions %s\n"
        % (
            len(sketch.ExternalGeo),
            [(c.Type, c.First, c.Second) for c in sketch.Constraints],
            sketch.ExpressionEngine,
        )
    )
    h.check("0.70/2 typed is 0.35 in", r.near(sketch.Geometry[_line(0)].length(), R_OUT * IN))
    h.check(
        "the whole sketch was scaled with it",
        r.near(sketch.Geometry[_line(1)].length(), 2 * R_OUT * IN, 1e-6),
    )
    S["pitch_now"] = R_OUT * IN
    h.fit(iso=False)


def knob_dim_thick():
    r.dimension([r.mid(_line(1))], _beside(1, 0, 0.7), "0.75")


def knob_dim_place():
    # the knob's inner face is 4 in from the origin: that side's line, then the origin
    at = r.mid(_line(0))
    r.dimension([at, V(0, 0, 0)], V(at.x / 2.0, -0.8 * S["pitch_now"], 0), "4")


def _profile_is(points, where):
    sketch = r.sk()
    got = sorted(
        (round(g.StartPoint.x / IN, 5), round(g.StartPoint.y / IN, 5))
        for g in sketch.Geometry[S["first"] :]
        if g.TypeId == "Part::GeomLineSegment"
    )
    want = sorted((round(a, 5), round(b, 5)) for a, b in points)
    h.check("%s: the profile has its numbers" % where, got == want, got)
    r.fully_constrained(where)
    inch(where + "'s dimensions")


KNOB = [(KNOB_X0, 0), (KNOB_X0, R_OUT), (KNOB_X0 + KNOB_T, R_OUT), (KNOB_X0 + KNOB_T, 0)]


def knob_dimensioned():
    _profile_is(KNOB, "Piston End")
    h.shot("10-knob-sketch")


def revolve_axis_at(x_in):
    def step():
        p = _revolve()
        h.check("the one profile is taken by itself", len(p.profiles) == 1, p.profiles)
        h.fit()
        h.click(V(x_in * IN, 0, 0))  # the X axis where it sticks out of the parts

    return r.named(step, "revolve_axis")


def revolve_new_body():
    p = _revolve()
    axis = p.axis
    ok = axis is not None and "X_Axis" in str(getattr(axis[0], "Role", axis))
    h.check("the X axis is the axis", ok, axis)
    # report 1727: "the next Revolve then JOINED the piston rod into it"; pattern 3: "a new
    # component's first extrude defaults to Cut"
    operation = p.options.get("operation")
    h.check(
        "New Body by itself: the component is empty", operation in ("new_body", "new"), operation
    )
    r.ok()


revolve_new_body.done = lambda: _revolve() is None
revolve_new_body.done_what = "the Revolve dialog closed"


def knob_revolved():
    r.check_volume(
        "the knob, by Pappus", "Piston End", r.pappus([(a * IN, b * IN) for a, b in KNOB]), 1e-6
    )
    box = [KNOB_X0 * IN, -R_OUT * IN, -R_OUT * IN, (KNOB_X0 + KNOB_T) * IN, R_OUT * IN, R_OUT * IN]
    r.check_box("the knob at the body's open end", "Piston End", box)
    r.check_box("the End Cap is where the joint put it", "End Cap", CAP_HOME)
    inch("the knob's Revolve")
    r.timeline_ok("the knob's Revolve")


def rod_dim_land():
    r.dimension([r.mid(_line(1))], _beside(1, 0, 1.0), "5/32-0.09/2")


def rod_scaled():
    sketch = r.sk()
    h.check(
        "5/32-0.09/2 typed is 0.11125 in",
        r.near(sketch.Geometry[_line(1)].length(), ROD_LAND * IN, 1e-9),
        sketch.Geometry[_line(1)].length() / IN,
    )
    S["pitch_now"] = ROD_LAND * IN
    h.fit(iso=False)


def rod_dim_groove():
    App.Console.PrintMessage(
        "[Fission 180] replay: rod tip after scale x=%.4f in\n" % (r.mid(_line(0)).x / IN)
    )
    r.dimension([r.mid(_line(3))], _beside(3, 0, -1.5), "0.09")


def rod_dim_radius():
    r.dimension([r.mid(_line(0))], _beside(0, -1.5, 0), "5/16/2")


def rod_dim_floor():
    r.dimension([r.mid(_line(3)), V(0, 0, 0)], _beside(3, 1.5, -3.0), "0.208/2")


def rod_dim_length():
    # tip to end: the two upright end lines
    a, b = r.mid(_line(0)), r.mid(_line(6))
    r.dimension([a, b], V((a.x + b.x) / 2.0, -2.0 * S["pitch_now"], 0), "3.5")


def rod_dim_place():
    # the tip is tied to the origin first (1 in from it), so that the dimensions after it
    # move the rest of the profile and not the tip
    at = r.mid(_line(0))
    r.dimension([at, V(0, 0, 0)], V(at.x / 2.0, -3.5 * S["pitch_now"], 0), "1")


def _rod():
    x0, x1, x2, x3 = ROD_X0, ROD_X0 + ROD_LAND, ROD_X0 + ROD_LAND + GROOVE_W, ROD_X0 + ROD_LEN
    return [
        (x0, 0),
        (x0, R_ROD),
        (x1, R_ROD),
        (x1, R_GROOVE),
        (x2, R_GROOVE),
        (x2, R_ROD),
        (x3, R_ROD),
        (x3, 0),
    ]


def rod_dimensioned():
    sketch = r.sk()
    App.Console.PrintMessage(
        "[Fission 180] replay: rod first %s constraints %s\n"
        % (
            S["first"],
            [
                (c.Type, c.First, c.FirstPos, c.Second, c.SecondPos, round(c.Value / IN, 4))
                for c in sketch.Constraints
                if c.Type.startswith("Dist")
            ],
        )
    )
    _profile_is(_rod(), "Piston")
    h.shot("10-rod-sketch")


def rod_revolved():
    want = r.pappus([(a * IN, b * IN) for a, b in _rod()])
    S["v_rod"] = want
    r.check_volume("the rod with its groove, by Pappus", "Piston", want, 1e-6)
    # report 1725-1730 (bug 9): the Piston End's body was MOVED into Piston and the rod joined it
    h.check(
        "one body in Piston, one in Piston End",
        len(r.bodies_of("Piston")) == 1 and len(r.bodies_of("Piston End")) == 1,
    )
    r.check_volume(
        "the knob is as it was (nothing joined it)",
        "Piston End",
        r.pappus([(a * IN, b * IN) for a, b in KNOB]),
        1e-6,
    )
    box = [ROD_X0 * IN, -R_ROD * IN, -R_ROD * IN, (ROD_X0 + ROD_LEN) * IN, R_ROD * IN, R_ROD * IN]
    r.check_box("the rod inside the Piston Body's bore", "Piston", box)
    look_is("Aluminium, anodized blue", "Piston Body", "the rod's Revolve")
    inch("the rod's Revolve")
    r.timeline_ok("the rod's Revolve")
    h.shot("10-rod-revolved")


# == 12: the holes, the tip's chamfer (report 1731-1733) ===========================================
def _hs():
    from Fission180Tests.gui import hole_steps as hs

    return hs


def isolate(label):
    def step():
        t.row_menu(label, "Isolate")

    return r.named(step, "isolate_" + label.replace(" ", "_"))


def exit_isolate(label):
    def step():
        t.row_menu(label, "Exit Isolate")

    return r.named(step, "exit_isolate_" + label.replace(" ", "_"))


def look_from_left():
    r.cube_click("home")
    r.orbit(-260, 0)


def hole_open():
    Gui.Selection.clearSelection()
    h.ribbon("Hole")


hole_open.done = lambda: _hs().hole_panel() is not None
hole_open.done_what = "the Hole dialog is open"


def hole_click_tip():
    h.check("only the Piston is shown", _shown("Piston") and not _shown("Piston Body"))
    # beside the middle of the tip (the dot is dragged to the middle next, as the book does)
    h.click(V(ROD_X0 * IN, 0.45 * R_ROD * IN, -0.3 * R_ROD * IN))


def hole_drag_to_centre():
    p = _hs().hole_panel()
    dot = p.draggers.get("centre") if p is not None else None
    if not h.check(
        "the hole is on the tip, with its blue dot", dot is not None, p and p.message.text()
    ):
        return
    # report 1731: "drag the blue dot to the centre (snaps, X/Y = 0)"
    h.drag(h.screen_point(dot.point()), h.screen_point(V(ROD_X0 * IN, 0, 0)), steps=14)


def hole_countersink():
    hs = _hs()
    p = hs.hole_panel()
    centre = hs.centre_of(p.target) if p.target is not None else None
    h.check(
        "the dragged dot snapped onto the tip's centre",
        centre is not None and (centre - V(ROD_X0 * IN, 0, 0)).Length < 1e-6,
        centre,
    )
    h.check(
        "X and Y read 0",
        abs(p.pos_x.value()) < 1e-9 and abs(p.pos_y.value()) < 1e-9,
        (p.pos_x.value(), p.pos_y.value()),
    )
    h.check("Countersink", r.choose(p.hole_type, "Countersink"))


def hole_countersink_sizes():
    p = _hs().hole_panel()
    r.type_field(p.csink_diameter.widget, "0.25")
    r.type_field(p.depth.widget, "3/16")
    r.type_field(p.diameter.widget, "1/8")


def hole_ok():
    p = _hs().hole_panel()
    S["drill_point"] = p.drill_point.currentText()
    S["csink_angle"] = p.csink_angle.value()
    h.check("no message", not _hs().message(p), _hs().message(p))
    r.ok()


hole_ok.done = lambda: _hs().hole_panel() is None
hole_ok.done_what = "the Hole dialog closed"


def tip_hole_made():
    hs = _hs()
    removed = hs.countersink(IN / 8, 0.25 * IN, 3 * IN / 16, S["csink_angle"])
    if S["drill_point"] == "Angle":
        removed += hs.tip_cone(IN / 8)
    S["v_rod"] = r.pappus([(a * IN, b * IN) for a, b in _rod()]) - removed
    r.check_volume(
        "0.25, 3/16 and 1/8 are inches: the countersunk hole's volume", "Piston", S["v_rod"], 1e-5
    )
    h.check("the Hole is a step of the Piston", "Hole 1" in t.titles(), t.titles())
    inch("Hole")
    r.timeline_ok("Hole")


def tip_chamfer_rim():
    # the tip's outer rim (the countersink's rim is 0.03 in inside it)
    h.check("the tip's outer rim is clicked", r.click_circle(ROD_X0 * IN, R_ROD * IN, first=200.0))


def tip_chamfer_size():
    p = _blend()
    h.check("the tip's rim is picked", p is not None and len(p.refs) == 1, p and p.refs)
    r.type_field(p.distance.widget, "0.02")


def tip_chamfer_ok():
    p = _blend()
    App.Console.PrintMessage(
        "[Fission 180] replay: tip chamfer refs %s distance %s note %r\n"
        % (p.refs, p.distance.value(), p.limit_label.text())
    )
    h.check(
        "0.02 in is taken as typed (not held at a smaller size)",
        r.near(p.distance.value(), 0.02 * IN) and not p.limit_label.text(),
        (p.distance.value() / IN, p.limit_label.text()),
    )
    h.check("no message", not _message(_blend()), _message(_blend()))
    r.ok()


tip_chamfer_ok.done = lambda: _blend() is None
tip_chamfer_ok.done_what = "the Chamfer dialog closed"


def tip_chamfered():
    S["v_rod"] = S.get("v_rod", 0) - _ring(0.02, R_ROD, True)
    r.check_volume("0.02 on the tip", "Piston", S["v_rod"], 1e-5)
    inch("the tip's chamfer")
    r.timeline_ok("the tip's chamfer")
    h.shot("10-piston-tip")


def activate(label):
    def step():
        r.click_radio(label)

    step.done = lambda: r.active_label() == label
    step.done_what = "%s is active" % label
    return r.named(step, "activate_" + label.replace(" ", "_"))


def knob_hole_click():
    p = _hs().hole_panel()
    # report 1733: "the dialog remembers the last hole's settings (like Fusion)"
    h.check(
        "the dialog remembers Countersink",
        p.hole_type.currentText() == "Countersink",
        p.hole_type.currentText(),
    )
    h.check("...and its 1/8 in", r.near(p.diameter.value(), IN / 8), p.diameter.value())
    face = _plane_face("Piston End", KNOB_X0)
    spot = r.seen_spot(face) if face is not None else None
    if h.check("the knob's inner face is in view", spot is not None, r.looking()):
        h.click(spot)


def knob_hole_drag():
    p = _hs().hole_panel()
    dot = p.draggers.get("centre") if p is not None else None
    if h.check(
        "the hole is on the knob, with its blue dot", dot is not None, p and p.message.text()
    ):
        h.drag(h.screen_point(dot.point()), h.screen_point(V(KNOB_X0 * IN, 0, 0)), steps=14)


def knob_hole_type():
    p = _hs().hole_panel()
    h.check("Simple", r.choose(p.hole_type, "Simple"))


def knob_hole_tapped():
    p = _hs().hole_panel()
    h.check("Tapped", r.choose(p.tap_type, "Tapped"))


def knob_hole_thread():
    p = _hs().hole_panel()
    if p.standard.currentText() != "ANSI Unified Screw Threads":
        App.Console.PrintMessage(
            "[Fission 180] replay: hole thread types %s\n"
            % [p.standard.itemText(i) for i in range(p.standard.count())]
        )
        ansi = [
            p.standard.itemText(i)
            for i in range(p.standard.count())
            if "ANSI Unified" in p.standard.itemText(i)
        ]
        h.check(
            "ANSI Unified", bool(ansi) and r.choose(p.standard, ansi[0]), p.standard.currentText()
        )


def knob_hole_size():
    p = _hs().hole_panel()
    sizes = [p.size.itemText(i) for i in range(p.size.count())]
    want = [s for s in sizes if s.startswith("5/16")]
    if h.check("a 5/16 size is listed", bool(want), sizes[:12]):
        if p.size.currentText() != want[0]:
            h.check("5/16", r.choose(p.size, want[0]))


def knob_hole_designation():
    p = _hs().hole_panel()
    if p.designation.currentText() != "5/16-18 UNC":
        h.check(
            "5/16-18 UNC",
            r.choose(p.designation, "5/16-18 UNC"),
            [p.designation.itemText(i) for i in range(p.designation.count())],
        )


def knob_hole_depth():
    p = _hs().hole_panel()
    r.type_field(p.depth.widget, "0.5")
    r.tick(p.modeled, True)


def knob_hole_ok():
    p = _hs().hole_panel()
    centre = _hs().centre_of(p.target) if p.target is not None else None
    h.check(
        "the hole is on the knob's axis",
        centre is not None and (centre - V(KNOB_X0 * IN, 0, 0)).Length < 1e-6,
        centre,
    )
    h.check(
        "5/16-18 UNC, 0.5 in deep, modeled",
        p.designation.currentText() == "5/16-18 UNC"
        and r.near(p.depth.value(), 0.5 * IN)
        and p.modeled.isChecked(),
        (p.designation.currentText(), p.depth.value()),
    )
    h.check("no message", not _hs().message(p), _hs().message(p))
    r.ok()


knob_hole_ok.done = lambda: _hs().hole_panel() is None
knob_hole_ok.done_what = "the Hole dialog closed"
knob_hole_ok.timeout_s = 180


def knob_hole_made():
    shape = r.shape_of("Piston End")
    h.check("one valid solid", shape.isValid() and len(shape.Solids) == 1)
    full = r.pappus([(a * IN, b * IN) for a, b in KNOB])
    removed = full - shape.Volume
    # a 5/16-18 tap hole 0.5 in deep: between the tap drill (d0.257) and the full d5/16
    low = math.pi * (0.257 * IN / 2) ** 2 * 0.5 * IN
    high = math.pi * (0.3125 * IN / 2) ** 2 * 0.5 * IN * 1.25
    h.check(
        "a threaded hole 0.5 in deep is cut into the knob",
        low * 0.9 < removed < high,
        (removed, low, high),
    )
    deep = max(
        v.Point.x
        for v in shape.Vertexes
        if math.hypot(v.Point.y, v.Point.z) < 0.2 * IN
        and v.Point.x < (KNOB_X0 + KNOB_T - 0.01) * IN
    )
    h.check(
        "0.5 typed is 0.5 in deep (its drill point beyond)",
        (KNOB_X0 + 0.49) * IN < deep < (KNOB_X0 + 0.62) * IN,
        deep / IN,
    )
    r.check_volume("the Piston is not cut by the knob's hole", "Piston", S["v_rod"], 1e-5)
    h.check(
        "the hole is a step of Piston End",
        any(x.startswith("Hole") for x in t.titles()),
        t.titles(),
    )
    inch("the tapped Hole")
    r.timeline_ok("the tapped Hole")
    h.shot("10-knob-hole")


# == 13: the piston's O-ring (report 1719: "Offset ... -0.15625 in (piston groove)") ===============
ORING_ROD = "O-Ring AS568-009"  # 0.208 x 0.070: the groove's floor


def eye(label):
    def step():
        t.click_eye(label)

    return r.named(step, "eye_" + label.replace(" ", "_"))


def joint_pick_tip():
    p = j.joint_panel()
    h.check("the O-ring is component 1", p.snaps["comp1"] is not None and p.active == "comp2")
    look_from_left()
    # the tip's flat is a ring a hair wide round the countersink: its round rim is clicked
    # (Fusion: a round edge gives its centre)
    rim = (R_ROD - 0.02) * IN
    h.check(
        "the rim of the piston's tip is clicked (the Piston Body is hidden)",
        r.click_circle(ROD_X0 * IN, rim, first=200.0),
        r.looking(),
    )


def joint_groove_offset():
    p = j.joint_panel()
    snap = p.snaps["comp2"]
    h.check(
        "the rim's snap is its centre, on the axis",
        snap is not None and (snap["point"] - V(ROD_X0 * IN, 0, 0)).Length < 1e-4,
        snap and (snap["kind"], snap["point"]),
    )
    # negative: into the part, along the rod, to the middle of the groove
    r.type_field(p.offset_fields["z"].widget, "-5/32")


def joint_groove_made():
    box = _ring_box(ORING_ROD)
    middle = (ROD_X0 + 5.0 / 32) * IN
    h.check(
        "-5/32 typed: the O-ring sits in the middle of the groove",
        abs((box[0] + box[3]) / 2 - middle) < 1e-3,
        ((box[0] + box[3]) / 2 / IN, middle / IN),
    )
    h.check("on the axis", abs(box[1] + box[4]) < 1e-3 and abs(box[2] + box[5]) < 1e-3, box)
    floor = (0.208 / 2) * IN
    h.check(
        "its inside on the groove's floor (d0.208)",
        abs((box[4] - box[1]) / 2 - (floor + ORING_CS * IN)) < 1e-3,
        box,
    )
    box_rod = [
        ROD_X0 * IN,
        -R_ROD * IN,
        -R_ROD * IN,
        (ROD_X0 + ROD_LEN) * IN,
        R_ROD * IN,
        R_ROD * IN,
    ]
    r.check_box("the Piston did not move (the O-ring came to it)", "Piston", box_rod)
    rigid = [x.Label for x in j.joint_list() if x.Label.startswith("Rigid")]
    h.check("three Rigid joints", len(rigid) == 3, [x.Label for x in j.joint_list()])
    inch("the piston O-ring's Joint")
    r.timeline_ok("the piston O-ring's Joint")
    h.shot("10-oring-piston")


def body_shown_again():
    h.check("the Piston Body is shown again", _shown("Piston Body"))
    look_is("Aluminium, anodized blue", "Piston Body", "hide and show")  # report 1744
    r.cube_click("home")
    h.fit()


# == 14: As-built joints, the slider and its limits (report 1734-1742) ==============================
def _asbuilt():
    from fission180 import joints_ui

    p = j.panel()
    return p if isinstance(p, joints_ui.AsBuiltPanel) else None


def asbuilt_open():
    h.click_empty()
    j.menu("As-built Joint")


asbuilt_open.done = lambda: _asbuilt() is not None
asbuilt_open.done_what = "the As-built Joint dialog is open"


def row(label):
    """A click on a component's row in the browser (the rod is hidden inside the body and
    the knob: Fusion's As-built Joint takes components from the browser too)."""

    def step():
        t.click_row(label)

    return r.named(step, "row_" + label.replace(" ", "_"))


def asbuilt_rigid_ok():
    p = _asbuilt()
    h.check(
        "Piston and Piston End are taken",
        [x.Label for x in p.parts] == ["Piston", "Piston End"],
        [x.Label for x in p.parts],
    )
    h.check("Type starts as Rigid", p.type_box.currentText() == "Rigid", p.type_box.currentText())
    r.ok()


asbuilt_rigid_ok.done = lambda: _asbuilt() is None
asbuilt_rigid_ok.done_what = "the As-built Joint dialog closed"


def _joint_labels():
    return [x.Label for x in j.joint_list()]


def asbuilt_rigid_made():
    rigid = [k for k in _joint_labels() if k.startswith("Rigid")]
    h.check("a fourth Rigid joint", len(rigid) == 4, _joint_labels())
    r.check_box(
        "nothing moved",
        "Piston End",
        [KNOB_X0 * IN, -R_OUT * IN, -R_OUT * IN, (KNOB_X0 + KNOB_T) * IN, R_OUT * IN, R_OUT * IN],
    )
    inch("As-built Joint")


def slider_type():
    p = _asbuilt()
    h.check(
        "Piston End and Piston Body are taken",
        [x.Label for x in p.parts] == ["Piston End", "Piston Body"],
        [x.Label for x in p.parts],
    )
    h.check("Slider", j.choose_type(p, "Slider"))


def slider_ok_too_early():
    # report 1735 (bug): "Type Slider but no axis picked: OK silently created a RIGID joint"
    S["joints"] = _joint_labels()
    r.ok()


def slider_position():
    p = _asbuilt()
    if not h.check("OK without a position keeps the dialog open", p is not None):
        return
    h.check("...says what is missing", "position" in p.message.text().lower(), p.message.text())
    h.check("...and makes no joint", _joint_labels() == S["joints"], _joint_labels())
    r.cube_click("home")
    h.fit()
    # the knob's outer rim: a round edge gives its centre, and its axis is the slide
    ok = r.click_circle((KNOB_X0 + KNOB_T) * IN, R_OUT * IN)
    h.check("the knob's outer rim is clicked", ok)


def slider_ok():
    p = _asbuilt()
    snap = p.position_snap
    h.check(
        "the position is the rim's centre", snap is not None and snap.get("kind") == "circle", snap
    )
    h.check("no problem shown", p.message.text() == "", p.message.text())
    r.ok()


slider_ok.done = lambda: _asbuilt() is None
slider_ok.done_what = "the As-built Joint dialog closed"


def _slider():
    for x in j.joint_list():
        if x.Label.startswith("Slider"):
            return x
    return None


def _slide():
    return j.joints_module().value(_slider())[1]


def _knob_x():
    return r.box_of("Piston End")[0]


def slider_made():
    h.check(
        "Slider 1 is made (not a Rigid)",
        _slider() is not None and len([k for k in _joint_labels() if k.startswith("Rigid")]) == 4,
        _joint_labels(),
    )
    h.check("it stands at 0", abs(_slide()) < 1e-6, _slide())
    inch("the Slider")
    r.timeline_ok("the Slider")
    S["rod_x"] = r.box_of("Piston")[0]


def _knob_spot():
    shape = r.shape_of("Piston End")
    side = r.cylinders(shape, R_OUT * IN)
    return r.seen_spot(side[0]) if side else None


def drag_knob(inches, key):
    def step():
        h.fit()
        spot = _knob_spot()
        if h.check("the knob's side is in view", spot is not None):
            S["drag_t0"] = _now()
            h.drag(h.screen_point(spot), h.screen_point(spot + V(inches * IN, 0, 0)), steps=14)

    return r.named(step, "drag_knob_" + key)


def slid_out():
    took = _now() - S["drag_t0"]
    x = _knob_x() / IN
    S["out"] = _slide()
    # report 1737: "dragging the Piston End slides the piston along X"
    h.check("the knob followed the pointer along X", 0.7 < x - KNOB_X0 < 1.3, x)
    box = r.box_of("Piston End")
    h.check(
        "only along X", abs(box[1] + R_OUT * IN) < 1e-3 and abs(box[2] + R_OUT * IN) < 1e-3, box
    )
    moved = (r.box_of("Piston")[0] - S["rod_x"]) / IN
    h.check("the Piston came with it (rigid)", abs(moved - (x - KNOB_X0)) < 1e-4, moved)
    ring = (_ring_box(ORING_ROD)[0] + _ring_box(ORING_ROD)[3]) / 2 / IN
    h.check("...and its O-ring", abs(ring - (ROD_X0 + 5.0 / 32 + moved)) < 1e-4, ring)
    r.check_box(
        "the Piston Body stayed",
        "Piston Body",
        [0, -R_OUT * IN, -R_OUT * IN, 4 * IN, R_OUT * IN, R_OUT * IN],
    )
    h.speed_check("the drag took less than 20 s", took < 20.0 * h.SLOWDOWN, took)
    App.Console.PrintMessage(
        "[Fission 180] replay: sliding the knob took %.1f s; the slide reads %.4f in\n"
        % (took, S["out"] / IN)
    )


def limits_open():
    j.browser_menu(_slider().Label, "Edit Joint Limits")


limits_open.done = lambda: j.panel() is not None
limits_open.done_what = "the limits dialog is open"


def _rows():
    return j.panel().slide_limits.rows


def _toggle(box):
    from Fission180Tests.gui import bodies_steps as bs

    bs.toggle(box)


def limits_minimum():
    _toggle(_rows()["min"][0])


def limits_minimum_value():
    # report 1740: "ticking Minimum took the CURRENT slide (1.22 in) although the box first
    # showed 0.00 in": the box shows the joint's value now, as Fusion's does
    got = _rows()["min"][1].value()
    # (the box shows the slide to its two decimals: 0.9971 in reads 1.00 in)
    h.check("Minimum shows the slide now", abs(got - S["out"]) <= 0.005 * IN, (got, S["out"]))
    r.type_field(_rows()["min"][1].widget, "0")


def limits_maximum():
    _toggle(_rows()["max"][0])


def limits_maximum_value():
    r.type_field(_rows()["max"][1].widget, "3")


def limits_flip():
    """Out of the body is the way the knob was just pulled: when the slide counts that way
    as negative, 0 .. 3 in lets the piston INTO the body, and Flip turns the range over
    (report 1739: "no Preview Limits button, no Flip")."""
    from Fission180Tests.gui import widget_input as w

    p = j.panel()
    h.check("Flip can be pressed", p.slide_limits.flip.isEnabled())
    S["flipped"] = S["out"] < 0
    if S["flipped"]:
        w.click(p.slide_limits.flip)


def limits_rest():
    rows = _rows()
    got = (rows["min"][1].value() / IN, rows["max"][1].value() / IN)
    want = (-3.0, 0.0) if S["flipped"] else (0.0, 3.0)
    h.check(
        "the range is 3 in out of the body", all(abs(a - b) < 1e-6 for a, b in zip(got, want)), got
    )
    _toggle(rows["rest"][0])


def limits_rest_value():
    r.type_field(_rows()["rest"][1].widget, "0")


def limits_preview():
    from Fission180Tests.gui import widget_input as w

    w.click(j.panel().slide_limits.preview)


limits_preview.while_busy = True


def limits_previewing():
    from Fission180Tests.gui import widget_input as w

    p = j.panel()
    h.check("Preview Motion is down", p.slide_limits.preview.isChecked())
    seen = []
    h.wait_for(
        lambda: seen.append(_knob_x()) or max(seen) - min(seen) > 0.5 * IN,
        "the knob to move in the preview",
        60,
    )
    h.check(
        "the preview slides the knob between the limits",
        max(seen) - min(seen) > 0.5 * IN,
        (min(seen) / IN, max(seen) / IN),
    )
    h.check("...never into the body", min(seen) > KNOB_X0 * IN - 1e-3, min(seen) / IN)
    w.click(p.slide_limits.preview)


limits_previewing.while_busy = True
limits_previewing.done = lambda: not j.panel().slide_limits.preview.isChecked()
limits_previewing.done_what = "the preview stopped"


def limits_ok():
    r.ok()


limits_ok.done = lambda: j.panel() is None
limits_ok.done_what = "the limits dialog closed"


def limits_set():
    lim = j.joints_module().limits(_slider())["slide"]
    App.Console.PrintMessage("[Fission 180] replay: slide limits %s\n" % (lim,))
    low, high = sorted(v for v in (lim.get("min"), lim.get("max")) if v is not None)
    h.check("the limits are kept: 3 in of travel", abs(high - low - 3 * IN) < 1e-6, lim)
    h.check("Rest 0 is kept", lim.get("rest") is not None and abs(lim["rest"]) < 1e-9, lim)
    # report 1741: "after typing 0 the piston jumped to 0 on OK": it goes to its rest
    h.check(
        "the piston stands at its rest: the knob against the body",
        abs(_knob_x() - KNOB_X0 * IN) < 1e-3,
        _knob_x() / IN,
    )
    inch("Edit Joint Limits")
    r.timeline_ok("Edit Joint Limits")


def sprung_back():
    # report 1742: "Rest does nothing after a drag: released at 0.78 in it stays there
    # (Fusion springs back to Rest)"
    h.check(
        "let go, the piston springs back to its rest",
        abs(_knob_x() - KNOB_X0 * IN) < 1e-3,
        _knob_x() / IN,
    )
    h.check("the Piston with it", abs(r.box_of("Piston")[0] - S["rod_x"]) < 1e-3)


def not_pushed_in():
    # report 1741: "Minimum works (cannot push it into the body)"
    h.check(
        "the knob cannot be pushed into the body",
        abs(_knob_x() - KNOB_X0 * IN) < 1e-3,
        _knob_x() / IN,
    )
    inch("the drags")


# == 15: Opacity Control, the looks, Section Analysis (report 1743-1747) ============================
def opacity_60():
    from Fission180Tests.gui import widget_input as w

    tree, pos = t.row_point("Piston Body")
    result = w.right_click_sub(tree.viewport(), pos, "Opacity Control", "60%")
    S["opacity"] = result


def opacity_set():
    result = S["opacity"]
    texts = [x for x, _c in result.get("texts", [])]
    h.check(
        "Opacity Control: 100 / 80 / 60 / 40 / 20 % and Custom Opacity",
        result.get("ok") and texts == ["100%", "80%", "60%", "40%", "20%", "Custom Opacity..."],
        texts,
    )
    body = r.bodies_of("Piston Body")[0]
    seen = [(body.Label, body.ViewObject.Transparency)] + [
        (f.Label, f.ViewObject.Transparency)
        for f in body.Group
        if hasattr(f.ViewObject, "Transparency") and f.ViewObject.Visibility
    ]
    h.check("the Piston Body is 60 % opaque", all(abs(v - 40) <= 1 for _n, v in seen), seen)
    # report 1744: "the Piston Body's anodized blue look turned back to grey in the view"
    look_is("Aluminium, anodized blue", "Piston Body", "Opacity Control")
    look_is("Brass", "End Cap", "Opacity Control")
    h.shot("10-opacity")


def _section_panel():
    from fission180 import section_ui

    p = r.panel()
    return p if isinstance(p, section_ui.SectionPanel) else None


def section_open():
    Gui.Selection.clearSelection()
    h.ribbon("Section Analysis")


section_open.done = lambda: _section_panel() is not None
section_open.done_what = "the Section Analysis dialog is open"


def section_origin():
    from Fission180Tests.gui import inspect_steps as ins

    tree = t.tree()
    tree.scrollToItem(tree.row(r.doc().Label))
    ins.expand_folder("Origin")


def section_plane():
    h.check("the XY row", t.click_row("XY"), t.labels()[:12])


def section_ok():
    from fission180 import section

    made = section.sections(r.doc())
    h.check("one section, through the axis", len(made) == 1, [o.Label for o in made])
    h.shot("10-section")
    r.ok()


section_ok.done = lambda: _section_panel() is None
section_ok.done_what = "the Section Analysis dialog closed"


def finished():
    from fission180 import section

    h.check("the section is kept", len(section.sections(r.doc())) == 1)
    names = sorted(p.Label for p in _parts())
    want = sorted(["Piston Body", "End Cap", "Piston End", "Piston", ORING_CAP, ORING_ROD])
    h.check("six components", names == want, names)
    for label in ("Piston Body", "End Cap", "Piston End", "Piston"):
        h.check(
            "%s has one body" % label,
            len(r.bodies_of(label)) == 1,
            [b.Label for b in r.bodies_of(label)],
        )
    h.check("nothing at the design's root", not r.bodies_of(""), [b.Label for b in r.bodies_of("")])
    kinds = sorted(k.rstrip("0123456789 ") for k in _joint_labels())
    h.check("four Rigid joints and a Slider", kinds == ["Rigid"] * 4 + ["Slider"], _joint_labels())
    h.check(
        "Piston Body is the grounded one",
        [p.Label for p in _parts() if r.grounded(p.Label)] == ["Piston Body"],
    )
    r.check_box(
        "the Piston Body, as the book dimensions it",
        "Piston Body",
        [0, -R_OUT * IN, -R_OUT * IN, 4 * IN, R_OUT * IN, R_OUT * IN],
    )
    r.check_box("the End Cap on it", "End Cap", CAP_HOME)
    h.check(
        "the timeline's groups",
        sorted(_groups()) == sorted(["Piston Body", "End Cap", "Piston End"]),
        sorted(_groups()),
    )
    inch("the end")
    r.timeline_ok("the end")
    h.check("no undo step is left open", h.open_undo_step() == "", h.open_undo_step())


def steps():
    return r.stages(
        "replay_10",
        [
            ("units", [new_design, units_menu, units_inch, units_done]),
            (
                "body_sketch",
                [
                    body_component,
                    body_component_name,
                    body_component_made,
                    create_sketch,
                    sketch_on_xy,
                    body_polyline,
                    body_drawn,
                    body_dim_length,
                    body_scaled,
                    body_dim_depth,
                    body_dim_bore,
                    body_dim_tap,
                    body_dim_outer,
                    body_dimensioned,
                    r.finish_sketch,
                ],
            ),
            (
                "body_revolve",
                [
                    revolve_search,
                    revolve_type,
                    revolve_axis,
                    revolve_ok,
                    body_revolved,
                    thread_open,
                    thread_face,
                    thread_set,
                    thread_ok,
                    body_threaded,
                ],
            ),
            (
                "body_chamfer",
                [
                    chamfer_open,
                    chamfer_inner,
                    chamfer_inner_size,
                    chamfer_plus,
                    chamfer_set_2,
                    chamfer_outer_size,
                    chamfer_ok,
                    body_chamfered,
                ],
            ),
            (
                "body_knurl",
                [
                    plane_open,
                    plane_turn,
                    plane_face,
                    plane_distance,
                    plane_ok,
                    plane_made,
                    coil_open,
                    coil_plane,
                    coil_centre,
                    coil_diameter,
                    coil_diameter_enter,
                    coil_revolutions,
                    coil_height,
                    coil_section,
                    coil_position,
                    coil_size,
                    coil_ok,
                    coil_made,
                    mirror_open,
                    mirror_type,
                    mirror_coil,
                    mirror_plane_box,
                    mirror_plane,
                    mirror_ok,
                    mirror_made,
                    knurl_open,
                    knurl_type,
                    knurl_coil,
                    knurl_mirror,
                    knurl_axis_box,
                    knurl_axis,
                    knurl_quantity,
                    knurl_ok,
                    knurl_made,
                ],
            ),
            (
                "body_finish",
                [
                    look_open,
                    look_search,
                    look_drop("Aluminium, anodized blue", "Piston Body", "blue"),
                    look_ok,
                    body_look,
                    root_activate,
                    group_first,
                    group_last,
                    group_create,
                    group_rename("Piston Body"),
                    group_name("Piston Body"),
                    body_grouped,
                ],
            ),
            (
                "cap_sketch",
                component_steps("End Cap", "cap")
                + [
                    create_sketch,
                    sketch_on_xy,
                    cap_polyline,
                    cap_drawn,
                    cap_dim_head,
                    cap_scaled,
                    cap_dim_shank,
                    cap_dim_shank_radius,
                    cap_dim_head_radius,
                    cap_dim_gap,
                    cap_dimensioned,
                    cap_fillet,
                    cap_fillet_corner,
                    cap_fillet_radius,
                    cap_filleted,
                    r.finish_sketch,
                    cap_revolve_open,
                    cap_revolve_axis,
                    cap_revolve_ok,
                    cap_revolved,
                ],
            ),
            (
                "cap_finish",
                [
                    chamfer_open,
                    cap_chamfer_head,
                    cap_chamfer_head_size,
                    chamfer_plus,
                    cap_chamfer_set_2,
                    cap_chamfer_ok,
                    cap_chamfered,
                    thread_open,
                    cap_thread_face,
                    cap_thread_ok,
                    cap_threaded,
                    look_open,
                    look_search_brass,
                    look_drop("Brass", "End Cap", "brass"),
                    look_ok,
                    cap_look,
                    root_activate,
                    group_loose_first,
                    group_loose_last,
                    group_loose_create,
                    group_rename("End Cap"),
                    group_name("End Cap"),
                    grouped("End Cap"),
                    cap_drag,
                    cap_dragged,
                    cap_drag_undone,
                ],
            ),
            (
                "cap_oring",
                [hardware_open]
                + hardware_search("o-ring 012", ORING_CAP)
                + [
                    oring_ok,
                    oring_move("-2"),
                    move_ok,
                    oring_placed(ORING_CAP, -2.0, 0.364),
                    hide_construction,
                    construction_hidden,
                    joint_start,
                    joint_pick_ring(ORING_CAP, -2.0 + ORING_CS / 2),
                    joint_pick_cap_end,
                    joint_ring_offset,
                    joint_ring_ok,
                    joint_ring_made,
                ],
            ),
            (
                "assemble",
                [
                    joint_start,
                    joint_pick_cap_head,
                    joint_pick_body_end,
                    joint_cap_ok,
                    cap_joined,
                    isolate_cap,
                    isolated_cap,
                    unisolated,
                ],
            ),
            (
                "piston_end",
                component_steps("Piston End", "knob")
                + [
                    create_sketch,
                    sketch_on_xy,
                    draw(KNOB_GRID, "knob"),
                    knob_dim_radius,
                    knob_scaled,
                    knob_dim_thick,
                    knob_dim_place,
                    knob_dimensioned,
                    r.finish_sketch,
                    cap_revolve_open,
                    revolve_axis_at(5.3),
                    revolve_new_body,
                    knob_revolved,
                    root_activate,
                    group_loose_first,
                    group_loose_last,
                    group_loose_create,
                    group_rename("Piston End"),
                    group_name("Piston End"),
                    grouped("Piston End"),
                ],
            ),
            (
                "piston",
                component_steps("Piston", "rod")
                + [
                    create_sketch,
                    sketch_on_xy,
                    draw(ROD_GRID, "rod"),
                    rod_dim_land,
                    rod_scaled,
                    rod_dim_place,
                    rod_dim_groove,
                    rod_dim_radius,
                    rod_dim_floor,
                    rod_dim_length,
                    rod_dimensioned,
                    r.finish_sketch,
                    cap_revolve_open,
                    revolve_axis_at(5.3),
                    revolve_new_body,
                    rod_revolved,
                ],
            ),
            (
                "holes",
                [
                    isolate("Piston"),
                    look_from_left,
                    hole_open,
                    hole_click_tip,
                    hole_drag_to_centre,
                    hole_countersink,
                    hole_countersink_sizes,
                    hole_ok,
                    tip_hole_made,
                    chamfer_open,
                    tip_chamfer_rim,
                    tip_chamfer_size,
                    tip_chamfer_ok,
                    tip_chamfered,
                    exit_isolate("Piston"),
                    activate("Piston End"),
                    isolate("Piston End"),
                    look_from_left,
                    hole_open,
                    knob_hole_click,
                    knob_hole_drag,
                    knob_hole_type,
                    knob_hole_tapped,
                    knob_hole_thread,
                    knob_hole_size,
                    knob_hole_designation,
                    knob_hole_depth,
                    knob_hole_ok,
                    knob_hole_made,
                    exit_isolate("Piston End"),
                    root_activate,
                ],
            ),
            (
                "rod_oring",
                [hardware_open]
                + hardware_search("o-ring 009", ORING_ROD)
                + [
                    oring_ok,
                    oring_move("6"),
                    move_ok,
                    oring_placed(ORING_ROD, 6.0, 0.208),
                    eye("Piston Body"),
                    joint_start,
                    joint_pick_ring(ORING_ROD, 6.0 + ORING_CS / 2),
                    joint_pick_tip,
                    joint_groove_offset,
                    joint_ring_ok,
                    joint_groove_made,
                    eye("Piston Body"),
                    body_shown_again,
                ],
            ),
            (
                "motion",
                [
                    asbuilt_open,
                    row("Piston"),
                    row("Piston End"),
                    asbuilt_rigid_ok,
                    asbuilt_rigid_made,
                    asbuilt_open,
                    row("Piston End"),
                    row("Piston Body"),
                    slider_type,
                    slider_ok_too_early,
                    slider_position,
                    slider_ok,
                    slider_made,
                    drag_knob(1.0, "out"),
                    slid_out,
                    limits_open,
                    limits_minimum,
                    limits_minimum_value,
                    limits_maximum,
                    limits_maximum_value,
                    limits_flip,
                    limits_rest,
                    limits_rest_value,
                    limits_preview,
                    limits_previewing,
                    limits_ok,
                    limits_set,
                    drag_knob(1.0, "out_again"),
                    sprung_back,
                    drag_knob(-0.5, "in"),
                    not_pushed_in,
                ],
            ),
            (
                "finish",
                [
                    opacity_60,
                    opacity_set,
                    section_open,
                    section_origin,
                    section_plane,
                    section_ok,
                    finished,
                ],
            ),
        ],
    )


_ = math
