# SPDX-License-Identifier: LGPL-2.1-or-later
"""Include 3D Geometry keeps faces and edges at their place in space, and a 3D line joins two
faces through them (Luca, 2026-12-17: "when I'm making a 3D sketch, it would be cool to be
able to project a surface that's outside the original sketch plane. That way I can connect
two faces together in a sketch"). Real clicks for the includes and the line.

Block A: 40 x 30, 10 high (x 0..40, y 0..30). Block B, a body of its own: 20 x 20, 25 high
(x 60..80, y 10..30).

  A  a sketch on XY; CREATE > Include 3D Geometry with 3D Sketch still off (it is not
     needed): a click on A's top face: its 4 edges come into the sketch's Included Curves at
     z = 10, not flattened (the sketch's own reference curves unchanged); a click on B's top
     face (another body): its 4 edges at z = 25; the same face again adds nothing; a click on
     A's bottom front edge (in the sketch plane): the sketch's own reference curve (no
     profile), as before; Esc
  B  SKETCH PALETTE > 3D Sketch; L: a click on B's top back right corner, then on A's top
     back right corner: a 3D line from (80, 30, 25) to (40, 30, 10), both ends tied to the
     included points; Esc
  C  Finish Sketch: the browser lists Included Curves under the sketch; no timeline step of
     their own; the sketch's eye hides and shows them
  D  A made 16 high: the included curves follow (A's top edges at z = 16) and the 3D line's
     end with them (40, 30, 16); B's stay at 25
  E  Ctrl+Z: A 10 high again, the curves and the line back with it
"""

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


def doc():
    return App.ActiveDocument


def included():
    from fission180 import sketch_include3d

    sk = s.get("sk")
    return sketch_include3d.curves_of(sk) if sk is not None else None


def curves3d():
    from fission180 import sketch3d

    sk = s.get("sk")
    return sketch3d.curves_of(sk) if sk is not None else None


def layer():
    from fission180 import sketch3d_ui

    session = st.session()
    return sketch3d_ui.layer(session, create=False) if session is not None else None


def edges_at(z):
    """The included edges (global coordinates) lying at height z."""
    obj = included()
    if obj is None:
        return []
    return [e for e in obj.Shape.Edges if all(abs(v.Point.z - z) < EXACT for v in e.Vertexes)]


def outline(edges, x0, y0, x1, y1, z):
    """The edges are the rectangle (x0, y0)-(x1, y1) at height z."""
    want = {
        (round(x, 6), round(y, 6), round(z, 6)) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    }
    got = {tuple(round(c, 6) for c in v.Point) for e in edges for v in e.Vertexes}
    return len(edges) == 4 and got == want, sorted(got)


def click_point(point):
    """Come to the global point as a hand does, then click it (the 3D Line's picks)."""
    h.uncover(point)
    for f in (3.0, 1.5, 0.5, 0.0):
        h.move(h.screen_point(point + V(1.0, 0.6, 0) * f))
    h.view_drawn()
    QtTest.QTest.mouseClick(
        h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, h.screen_point(point)
    )
    QtWidgets.QApplication.processEvents()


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
    d = App.newDocument("Sketch3DInclude")
    body_a, s["a"] = _block(d, "BlockA", 0, 0, 40, 30, 10.0)
    _body_b, s["b"] = _block(d, "BlockB", 60, 10, 80, 30, 25.0)
    components.activate_body(body_a)  # Create Sketch goes into A's body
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
    if sk is None:
        return
    h.check(
        "A ...on XY at z = 0",
        abs(sk.getGlobalPlacement().Rotation.multVec(V(0, 0, 1)).z) > 0.999
        and abs(sk.getGlobalPlacement().Base.z) < EXACT,
    )
    h.check("A 3D Sketch is off", layer() is None or not layer().on)
    s["ext"] = len(sk.ExternalGeo)
    h.fit()
    si.menu_item("CREATE", "Include 3D Geometry")


def a_top():
    from fission180 import sketch_tools_ui

    tool = sketch_tools_ui.watched_tool()
    h.check(
        "A Include 3D Geometry runs (its Done panel)",
        tool is not None and tool.title == "Include 3D Geometry",
        tool and tool.title,
    )
    h.click(V(20, 15, 10))


def a_top_check():
    from fission180 import sketch_companions

    obj = included()
    h.check("A the sketch has Included Curves", obj is not None, [o.Label for o in doc().Objects])
    if obj is None:
        return
    h.check("A ...that belong to the sketch", sketch_companions.owner(obj) is s["sk"])
    ok, got = outline(edges_at(10.0), 0, 0, 40, 30, 10.0)
    h.check("A A's top face: its 4 edges at z = 10, where they are", ok, got)
    h.check(
        "A nothing flattened into the sketch",
        len(s["sk"].ExternalGeo) == s["ext"],
        len(s["sk"].ExternalGeo) - s["ext"],
    )
    h.shot("A-top-included")
    h.click(V(70, 20, 25))


def a_b_check():
    ok, got = outline(edges_at(25.0), 60, 10, 80, 30, 25.0)
    h.check("A B's top face (another body): its 4 edges at z = 25", ok, got)
    s["links"] = len(included().Elements) if included() is not None else 0
    s["edges"] = len(included().Shape.Edges) if included() is not None else 0
    h.click(V(20, 15, 10))


def a_again_check():
    obj = included()
    h.check(
        "A the same face again adds nothing",
        obj is not None and len(obj.Shape.Edges) == s["edges"],
        obj and len(obj.Shape.Edges),
    )
    h.check("A the sketch's own reference curves still unchanged", len(s["sk"].ExternalGeo) == s["ext"])
    h.check("A clicked A's bottom front edge (in the sketch plane)", h.click_edge(V(20, 0, 0)))


def a_flat_check():
    import Sketcher

    sk = s["sk"]
    added = len(sk.ExternalGeo) - s["ext"]
    h.check("A an edge in the sketch plane: the sketch's own reference curve", added == 1, added)
    if added >= 1:
        g = sk.ExternalGeo[-1]
        facade = Sketcher.ExternalGeometryFacade(g)
        h.check("A ...that makes no profile", not facade.testFlag("Defining"))
        ends = sorted(
            [
                (round(g.StartPoint.x, 6), round(g.StartPoint.y, 6)),
                (round(g.EndPoint.x, 6), round(g.EndPoint.y, 6)),
            ]
        )
        h.check("A ...the front bottom edge", ends == [(0.0, 0.0), (40.0, 0.0)], ends)
    obj = included()
    h.check(
        "A ...and not one of the Included Curves",
        obj is not None and len(obj.Shape.Edges) == s["edges"],
        obj and len(obj.Shape.Edges),
    )
    h.press(QtCore.Qt.Key_Escape)


# -- B ------------------------------------------------------------------------------------------
def b_3d_on():
    from fission180 import sketch_tools_ui

    h.check("B Include 3D Geometry ended", sketch_tools_ui.watched_tool() is None)
    si.palette_click("Fission180Palette_sketch3d")


def b_line():
    h.check("B the palette's 3D Sketch box turned 3D Sketch on", layer() is not None and layer().on)
    h.press("l")


def b_first():
    h.check("B L runs the 3D Line", st.tool_title() == "3D Line", st.tool_title())
    click_point(V(80, 30, 25))


def b_second():
    t = st.tool()
    chain = t.chain if t is not None else []
    h.check(
        "B the line starts on B's included corner",
        len(chain) == 1 and st.vnear(V(*chain[0][0]), V(80, 30, 25)),
        chain,
    )
    from fission180 import sketch3d_core

    h.check(
        "B ...tied to it",
        len(chain) == 1 and sketch3d_core.is_include_tie(chain[0][1]),
        chain,
    )
    click_point(V(40, 30, 10))


def b_check():
    from fission180 import sketch3d, sketch3d_core

    obj = curves3d()
    h.check("B a 3D line was made", obj is not None and len(obj.Lines) == 2, obj and list(obj.Lines))
    if obj is None:
        return
    pts = sketch3d.resolved_points(obj, s["sk"])
    h.check(
        "B from B's top corner to A's top corner (two faces joined)",
        len(pts) == 2
        and st.vnear(V(*pts[0]), V(80, 30, 25))
        and st.vnear(V(*pts[1]), V(40, 30, 10)),
        pts,
    )
    ties = list(obj.PointTies)
    h.check(
        "B both ends tied to the included points",
        len(ties) == 2 and all(sketch3d_core.is_include_tie(t) for t in ties),
        ties,
    )
    h.check(
        "B the 3D curves follow the Included Curves",
        list(getattr(obj, sketch3d.TIED, [])) == [included()],
    )
    h.shot("B-3d-line")
    st.esc()


# -- C ------------------------------------------------------------------------------------------
def c_finish():
    h.check("C the 3D Line ended", st.tool() is None, st.tool_title())
    h.ribbon("Finish Sketch")


def c_browser():
    from fission180 import browser_ui, timeline_ops

    h.check("C left the sketch", h.in_sketch() is None)
    obj = included()
    tree = browser_ui.widget()
    tree.refresh(force=True)
    item = tree.row(obj.Label) if obj is not None else None
    parent = item.parent() if item is not None else None
    node = parent.data(1, browser_ui.ROLE_NODE) if parent is not None else {}
    h.check("C the browser lists the Included Curves", item is not None, tree.labels())
    h.check(
        "C ...under their sketch",
        node.get("object") == s["sk"].Name,
        (tree.labels(), node.get("object")),
    )
    names = timeline_ops.timeline(doc()).names()
    h.check("C no timeline step of their own", obj is not None and obj.Name not in names, names)
    s["sk"].ViewObject.Visibility = False


def c_hidden():
    h.check("C the sketch hidden: its included curves too", not included().ViewObject.Visibility)
    s["sk"].ViewObject.Visibility = True


def c_shown():
    h.check("C shown with it again", included().ViewObject.Visibility)
    h.move(QtCore.QPoint(8, 8))  # (away from the part: nothing lit up under the pointer)
    h.view_drawn("the 3D view to draw with nothing under the pointer")


def _purple_near(point, reach=4):
    """Widget pixels near the 3D point drawn in the included curves' purple."""
    from fission180 import sketch_include3d

    widget = h.gl_widget()
    image = widget.grab().toImage()  # (a QOpenGLWidget: grab() reads its framebuffer)
    ratio = widget.devicePixelRatioF() or 1.0
    want = [int(round(c * 255)) for c in sketch_include3d.PURPLE]
    centre = h.screen_point(point)
    found = []
    for dx in range(-reach, reach + 1):
        for dy in range(-reach, reach + 1):
            x, y = int((centre.x() + dx) * ratio), int((centre.y() + dy) * ratio)
            if not (0 <= x < image.width() and 0 <= y < image.height()):
                continue
            rgb = image.pixelColor(x, y).getRgb()[:3]
            if all(abs(rgb[i] - want[i]) <= 40 for i in range(3)):
                found.append(rgb)
    return found


def c_look():
    # an included curve lies exactly on the part's edge: FreeCAD drew the black edge over it
    # (the same depth) until the curves were drawn a hair nearer (sketch_include3d._over_edges)
    for label, point in (("A's top front edge", V(20, 0, 10)), ("B's top front edge", V(70, 10, 25))):
        found = _purple_near(point)
        h.check("C %s shows the included curve's purple over it" % label, bool(found), found[:3])


# -- D ------------------------------------------------------------------------------------------
def d_taller():
    doc().openTransaction("taller")
    s["a"].Length = 16
    doc().commitTransaction()
    doc().recompute()


def d_check():
    from fission180 import sketch3d

    ok, got = outline(edges_at(16.0), 0, 0, 40, 30, 16.0)
    h.check("D A made 16 high: its included top edges followed (z = 16)", ok, got)
    ok, got = outline(edges_at(25.0), 60, 10, 80, 30, 25.0)
    h.check("D ...B's stayed at 25", ok, got)
    pts = sketch3d.resolved_points(curves3d(), s["sk"])
    h.check(
        "D the 3D line's end followed A's corner (40, 30, 16)",
        len(pts) == 2 and st.vnear(V(*pts[1]), V(40, 30, 16)) and st.vnear(V(*pts[0]), V(80, 30, 25)),
        pts,
    )
    edge = curves3d().Shape.Edges[0] if curves3d().Shape.Edges else None
    h.check(
        "D ...and its shape with it",
        edge is not None
        and {tuple(round(c, 6) for c in v.Point) for v in edge.Vertexes}
        == {(80.0, 30.0, 25.0), (40.0, 30.0, 16.0)},
        edge and [v.Point for v in edge.Vertexes],
    )
    h.check("D the design is fine", not [o.Label for o in doc().Objects if "Invalid" in o.State])
    st.undo()


# -- E ------------------------------------------------------------------------------------------
def e_check():
    from fission180 import sketch3d

    h.check("E Ctrl+Z: A 10 high again", abs(s["a"].Length.Value - 10.0) < EXACT, s["a"].Length)
    ok, got = outline(edges_at(10.0), 0, 0, 40, 30, 10.0)
    h.check("E the included top edges back at z = 10", ok, got)
    pts = sketch3d.resolved_points(curves3d(), s["sk"])
    h.check(
        "E the 3D line's end back at (40, 30, 10)",
        len(pts) == 2 and st.vnear(V(*pts[1]), V(40, 30, 10)),
        pts,
    )


h.run(
    "sketch3d_include",
    si.watched(
        [
            setup,
            create_sketch,
            pick_xy,
            include_start,
            a_top,
            a_top_check,
            a_b_check,
            a_again_check,
            a_flat_check,
            b_3d_on,
            b_line,
            b_first,
            b_second,
            b_check,
            c_finish,
            c_browser,
            c_hidden,
            c_shown,
            c_look,
            d_taller,
            d_check,
            e_check,
        ]
    ),
    paced_by="state",
)
