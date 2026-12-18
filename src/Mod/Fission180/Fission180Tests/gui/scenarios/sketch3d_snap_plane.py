# SPDX-License-Identifier: LGPL-2.1-or-later
"""A 3D line snaps to every curve of the sketch in 3D whatever plane it draws on (Luca,
2026-12-18: "cursor snapping breaks when 3D sketching and selecting a different plane than
the original sketch plane. Makes finding the midpoint on the projected circle impossible").
Real input: the includes, the manipulator, the hovers and the clicks.

The part: a round base (radius 20, 10 high, round the origin) with a square post on it
(x -5..5, y -5..5, from z = 10 to 50). A sketch on XY (z = 0).

  A  CREATE > Include 3D Geometry: the base's top circle (z = 10: Included Curves), its
     bottom circle (in the sketch plane: the sketch's own reference curve; FreeCAD's tool
     takes it and leaves the arrow: the tool still runs), then the post's front right edge
     (5, -5, 10..50): at its place in space, not flattened; Esc
  B  3D Sketch on; L; a click on the manipulator's YZ plane: the 3D line draws on YZ, not
     the sketch's plane
  C  the pointer 2 pixels off the top circle's front quadrant (0, -20, 10): the point snaps
     there (a dot shows it); a click starts the line exactly there, tied to the circle
  D  the pointer on the top circle elsewhere: the point lies on the circle (in 3D)
  E  a click near the top circle's centre (0, 0, 10): the line ends exactly there
  F  a click near the post's top front right corner (5, -5, 50): the next line ends there
  G  a click near the bottom circle's front quadrant (0, -20, 0) (the sketch's reference
     circle): the next line ends exactly there; Esc
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s
EXACT = 1e-6
TOP_QUADRANT = V(0, -20, 10)
TOP_CENTRE = V(0, 0, 10)
POST_CORNER = V(5, -5, 50)
BOTTOM_QUADRANT = V(0, -20, 0)


def doc():
    return App.ActiveDocument


def included():
    from fission180 import sketch_include3d

    sk = s.get("sk")
    return sketch_include3d.curves_of(sk) if sk is not None else None


def layer():
    from fission180 import sketch3d_ui

    session = st.session()
    return sketch3d_ui.layer(session, create=False) if session is not None else None


def off(point, dx=2, dy=-2):
    """Widget pixel a hand's aim off the global point."""
    pos = h.screen_point(point)
    return QtCore.QPoint(pos.x() + dx, pos.y() + dy)


def hover(point, dx=2, dy=-2):
    """The pointer comes onto the global point as a hand does (a few pixels off it); the
    3D Line's snap there (sketch coordinates)."""
    h.uncover(point)
    for f in (3.0, 1.5, 0.5, 0.0):
        h.move(h.screen_point(point + V(1.0, 0.6, 0) * f))
    h.move(off(point, dx, dy))
    t = st.tool()
    return t.last if t is not None else None


def click_near(point, dx=2, dy=-2):
    hover(point, dx, dy)
    h.view_drawn()
    QtTest.QTest.mouseClick(
        h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, off(point, dx, dy)
    )
    QtWidgets.QApplication.processEvents()


def local(point):
    return s["sk"].getGlobalPlacement().inverse().multVec(point)


def chain():
    t = st.tool()
    return [p for p, _tie in t.chain] if t is not None else []


def dot():
    t = st.tool()
    return t.preview.drawn().get("dot", []) if t is not None else []


# -- setup --------------------------------------------------------------------------------------
def setup():
    from fission180 import components

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("Sketch3DSnapPlane")
    body = d.addObject("PartDesign::Body", "Body")
    xy = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    base_sk = body.newObject("Sketcher::SketchObject", "BaseSketch")
    base_sk.AttachmentSupport = [(xy, "")]
    base_sk.MapMode = "FlatFace"
    h.draw_circle(base_sk, 0, 0, 20)
    base = body.newObject("PartDesign::Pad", "Base")
    base.Profile = base_sk
    base.Length = 10
    d.recompute()
    post_sk = body.newObject("Sketcher::SketchObject", "PostSketch")
    post_sk.AttachmentSupport = [(xy, "")]
    post_sk.MapMode = "FlatFace"
    post_sk.AttachmentOffset = App.Placement(V(0, 0, 10), App.Rotation())
    h.draw_rectangle(post_sk, -5, -5, 5, 5)
    post = body.newObject("PartDesign::Pad", "Post")
    post.Profile = post_sk
    post.Length = 40
    d.recompute()
    base_sk.Visibility = False
    post_sk.Visibility = False
    components.activate_body(body)
    d.recompute()
    h.fit()


def create_sketch():
    h.ribbon("Create Sketch")


def pick_xy():
    pl.click_square("XY_Plane")


def a_include():
    sk = h.in_sketch()
    s["sk"] = sk
    h.check("A a sketch is open on XY", sk is not None)
    if sk is None:
        return
    s["ext"] = len(sk.ExternalGeo)
    h.fit()
    si.menu_item("CREATE", "Include 3D Geometry")


def a_top():
    r = 20 / math.sqrt(2)
    h.check("A clicked the base's top circle", h.click_edge(V(r, -r, 10)))


def a_bottom():
    obj = included()
    h.check(
        "A the top circle came in at z = 10 (Included Curves)",
        obj is not None and any(abs(e.Vertexes[0].Point.z - 10) < EXACT for e in obj.Shape.Edges),
        obj and [e.Vertexes[0].Point for e in obj.Shape.Edges],
    )
    r = 20 / math.sqrt(2)
    h.check("A clicked the base's bottom circle", h.click_edge(V(r, -r, 0)))


def a_post():
    from fission180 import sketch_tools_ui

    added = len(s["sk"].ExternalGeo) - s["ext"]
    h.check("A the bottom circle: the sketch's own reference curve", added == 1, added)
    # FreeCAD's tool took that one and left the arrow on the view: the tool still runs
    # (the arrow closed the Done panel and Include 3D Geometry's own clicks until
    # 2026-12-18, so the post's edge below came in flattened)
    h.wait_for(
        lambda: st.session() is not None and st.session().drawing_cursor(),
        "the tool's pointer back on the view",
    )
    h.check("A ...Include 3D Geometry still runs", sketch_tools_ui.watched_tool() is not None)
    h.check("A clicked the post's front right edge", h.click_edge(V(5, -5, 30)))


def a_done():
    obj = included()
    h.check(
        "A the post's edge came in where it is (5, -5, 10..50)",
        obj is not None
        and any(
            {tuple(round(c, 6) for c in v.Point) for v in e.Vertexes}
            == {(5.0, -5.0, 10.0), (5.0, -5.0, 50.0)}
            for e in obj.Shape.Edges
        ),
        obj
        and [[tuple(round(c, 3) for c in v.Point) for v in e.Vertexes] for e in obj.Shape.Edges],
    )
    added = len(s["sk"].ExternalGeo) - s["ext"]
    h.check("A ...not flattened into the sketch", added == 1, added)
    h.press(QtCore.Qt.Key_Escape)


# -- B ------------------------------------------------------------------------------------------
def b_3d_on():
    from fission180 import sketch_tools_ui

    h.check("B Include 3D Geometry ended", sketch_tools_ui.watched_tool() is None)
    si.palette_click("Fission180Palette_sketch3d")


def b_line():
    h.check("B 3D Sketch is on", layer() is not None and layer().on)
    h.press("l")


def b_yz():
    h.check("B L runs the 3D Line", st.tool_title() == "3D Line", st.tool_title())
    t = st.tool()
    corners = t.manipulator.corners.get("YZ") if t is not None else None
    if not corners:
        h.check("B the manipulator shows its YZ plane", False)
        return
    mid = V(*[sum(c[i] for c in corners) / 4.0 for i in range(3)])
    point = s["sk"].getGlobalPlacement().multVec(mid)
    pos = h.screen_point(point)
    h.move(QtCore.QPoint(pos.x() + 6, pos.y() + 6))
    h.move(pos)
    h.view_drawn()
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
    QtWidgets.QApplication.processEvents()


# -- C ------------------------------------------------------------------------------------------
def c_quadrant():
    h.check("B the 3D line draws on the YZ plane", layer() is not None and layer().plane == "YZ")
    h.check("B ...no point placed by that click", chain() == [], chain())
    snap = hover(TOP_QUADRANT)
    h.check(
        "C 2 px off the top circle's front quadrant: the point snaps onto it (in 3D)",
        snap is not None and st.vnear(V(*snap.point), local(TOP_QUADRANT)),
        snap,
    )
    h.check(
        "C ...a dot shows the snap",
        len(dot()) == 1 and st.vnear(V(*dot()[0]), local(TOP_QUADRANT)),
        dot(),
    )
    h.shot("C-quadrant-snap")
    click_near(TOP_QUADRANT)


def d_on_circle():
    from fission180 import sketch3d_core

    pts = chain()
    h.check(
        "C the click starts the line exactly on the quadrant",
        len(pts) == 1 and st.vnear(V(*pts[0]), local(TOP_QUADRANT)),
        pts,
    )
    ties = [tie for _p, tie in st.tool().chain] if st.tool() is not None else []
    h.check(
        "C ...tied to the included circle",
        len(ties) == 1 and sketch3d_core.is_include_tie(ties[0]),
        ties,
    )
    a = math.radians(-60)
    on = V(20 * math.cos(a), 20 * math.sin(a), 10)
    snap = hover(on, 1, 1)
    p = V(*snap.point) if snap is not None else None
    p = s["sk"].getGlobalPlacement().multVec(p) if p is not None else None
    h.check(
        "D the pointer on the top circle elsewhere: the point lies on it (in 3D)",
        p is not None
        and abs(math.hypot(p.x, p.y) - 20) < EXACT
        and abs(p.z - 10) < EXACT
        and (p - on).Length < 2.0,
        p,
    )
    h.check("D ...with its dot", len(dot()) == 1, dot())


def e_centre():
    snap = hover(TOP_CENTRE)
    h.check(
        "E near the top circle's centre: it snaps there",
        snap is not None and st.vnear(V(*snap.point), local(TOP_CENTRE)),
        snap,
    )
    click_near(TOP_CENTRE)


def f_corner():
    pts = chain()
    h.check(
        "E the line ends exactly at the centre",
        len(pts) == 2 and st.vnear(V(*pts[1]), local(TOP_CENTRE)),
        pts,
    )
    click_near(POST_CORNER)


def g_bottom():
    pts = chain()
    h.check(
        "F the next line ends exactly at the post's corner",
        len(pts) == 3 and st.vnear(V(*pts[2]), local(POST_CORNER)),
        pts,
    )
    h.check("G still on the YZ plane", layer() is not None and layer().plane == "YZ")
    snap = hover(BOTTOM_QUADRANT)
    h.check(
        "G near the bottom (reference) circle's front quadrant: it snaps there",
        snap is not None and st.vnear(V(*snap.point), local(BOTTOM_QUADRANT)),
        snap,
    )
    click_near(BOTTOM_QUADRANT)


def g_check():
    from fission180 import sketch3d

    pts = chain()
    h.check(
        "G the next line ends exactly on the quadrant",
        len(pts) == 4 and st.vnear(V(*pts[3]), local(BOTTOM_QUADRANT)),
        pts,
    )
    obj = sketch3d.curves_of(s["sk"])
    got = sketch3d.resolved_points(obj, s["sk"]) if obj is not None else []
    want = [local(p) for p in (TOP_QUADRANT, TOP_CENTRE, POST_CORNER, BOTTOM_QUADRANT)]
    h.check(
        "G three 3D lines through the snapped points",
        obj is not None
        and len(obj.Lines) == 6
        and all(any(st.vnear(V(*g), w) for g in got) for w in want),
        got,
    )
    h.shot("G-lines")
    st.esc()


def done():
    h.check("G the 3D Line ended", st.tool() is None, st.tool_title())


h.run(
    "sketch3d_snap_plane",
    si.watched(
        [
            setup,
            create_sketch,
            pick_xy,
            a_include,
            a_top,
            a_bottom,
            a_post,
            a_done,
            b_3d_on,
            b_line,
            b_yz,
            c_quadrant,
            d_on_circle,
            e_centre,
            f_corner,
            g_bottom,
            g_check,
            done,
        ]
    ),
    paced_by="state",
)
