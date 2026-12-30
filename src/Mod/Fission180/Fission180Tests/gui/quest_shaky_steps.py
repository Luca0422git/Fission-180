# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quest mode: sketching with a hand that shakes (docs/fission180/dev/hunt-reports/vr-sketching.md).

The right hand trembles (8 to 12 Hz, 0.3 degrees) and jumps 0.8 degrees as the trigger is pulled
(vr_shake.py); VR's own smoothing at its default (Strong). On their own, in a minute or two:

    FISSION180_QUEST_ONLY=shaky tools/fission180/android/quest_mode_check.sh

VS1  The laser held still for two seconds: how much the drawn laser's end, the end of the line
     being drawn move (printed as "[Fission 180] shaky: ..."); the dot stays where it is.
VS2  The trigger pulled there: the point lands where the dot was seen, off the grid too.
VS3  Every tool that draws: each shape drawn with a steady hand and again with the shaking one is
     the same shape.
VS4  A rectangle's sizes typed on the number pad by the shaking hand.
VS5  Finish Sketch, Extrude 15, a sketch on the new top face, a circle on it, extruded.
VS6  A opens the marking menu and closes it, one press each, ten times.
VS7  3D Sketch: lines and an arc in space; the points land where they were seen.
"""

import math
import os
import statistics

import FreeCAD as App
import FreeCADGui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import quest_hunt_steps as qh
from Fission180Tests.gui import quest_journey_steps as qj

V = App.Vector
S = {"frames": None, "report": {}}
AIM = 40  # frames a person rests on the spot before pulling (half a second)
# The left hand, further out than the journey's (quest_journey_steps.LEFT). A new design is put in front of the
# head as it is THEN, and Monado's head sways: from 0.25 m the number pad on that hand came into the laser's way
# in one run of many, took it, as a panel should, and the click never reached the sketch.
LEFT = (-0.55, -0.3, -0.35)


# -- what is seen, frame by frame --------------------------------------------------------------------
def session():
    from fission180 import sketch_mode

    return sketch_mode.current()


def dot():
    """The end of the line being drawn, as it is drawn now (sketch coordinates), or None."""
    from fission180 import sketch_draw

    tool = sketch_draw.current_tool()
    curves = tool.preview.drawn().get("curves") if tool is not None else None
    return tuple(curves[-1][-1]) if curves else None


def laser_end():
    """Where the drawn laser meets the sketch plane (sketch coordinates), or None."""
    c = qj.ctx()
    laser, sk = c.laser, h.in_sketch()
    if laser.origin is None or sk is None or laser.claimed is not None:
        return None
    inverse = sk.getGlobalPlacement().inverse()
    o = inverse.multVec(V(*c.world.to_design(laser.origin)))
    d = inverse.Rotation.multVec(V(*c.world.dir_to_design(laser.direction)))
    if abs(d.z) < 1e-9:
        return None
    p = o - d * (o.z / d.z)
    return (p.x, p.y)


def watch():
    """Every frame from now on is written down (a list of (laser end, dot))."""
    hands = qj.hands()
    S["frames"] = []
    if getattr(hands, "watched", False):
        return
    hands.watched = True
    kind = type(hands)

    class Watched(kind):
        def __call__(self, frame_dict):
            if S["frames"] is not None:
                try:
                    S["frames"].append((laser_end(), dot() if session() is not None else None))
                except Exception:
                    S["frames"].append((None, None))
            return super().__call__(frame_dict)

    hands.__class__ = Watched


def seen():
    out, S["frames"] = S["frames"], None
    return out or []


def spread(points):
    """The largest distance between two of them."""
    points = [p for p in points if p is not None]
    return max((math.dist(p[:2], q[:2]) for p in points for q in points), default=0.0)


def hops(values, apart=1.0):
    """(how often a coordinate jumped, whether it ever came back to where it had been): it may leave
    a guide it was held on and settle on a grid line beside it, one after the other, as the laser
    comes to rest (two snaps whose reach ends near the same spot: run 8 of 10, 2026-12-23), but a
    dot that goes back flickers."""
    places = [[values[0]]] if values else []
    for a, b in zip(values, values[1:]):
        if abs(a - b) > apart:
            places.append([])
        places[-1].append(b)
    back = any(min(abs(p - q) for p in places[i] for q in places[j]) <= apart
               for i in range(len(places)) for j in range(i + 2, len(places)))
    return max(len(places) - 1, 0), back


def say(what, **numbers):
    S["report"][what] = numbers
    print("[Fission 180] shaky: %s: %s" % (what, ", ".join("%s %s" % kv for kv in numbers.items())))


# -- the hand ---------------------------------------------------------------------------------------
def shaking(step):
    """The hand shakes during this step only: the test waits for a quiet app between two steps."""
    def run():
        shake()
        try:
            step()
        finally:
            shake(False)
            qh.rest()

    run.__name__ = step.__name__
    return run


def slow_press(aimed, button="primary"):
    """quest_journey_steps.right_press at a person's pace (the pads' and dialogs' clicks too)."""
    down, up = (1.0, 0.0) if button == "trigger" else (True, False)
    qj.hands().then(AIM, right=aimed).then(9, right={button: down}).then(12, right={button: up})


def shake(on=True):
    qj.hands().shake = bool(on)


def aim(point, frames=AIM):
    qj.hands().then(frames, right=qj._right_on_design(tuple(point)))
    h.wait_for(lambda: qj.hands().done(), "the laser rests there")


def pull(button="trigger"):
    """The trigger pulled for an eighth of a second, as a finger does."""
    down, up = (1.0, 0.0) if button == "trigger" else (True, False)
    qj.hands().then(9, right={button: down}).then(12, right={button: up})
    qh.rest()


def click(point, button="trigger"):
    aim(point)
    pull(button)


def sketch():
    """A sketch on XY, its square clicked from above (from the front the XZ square stands before it)."""
    was, qj.EYE = qj.EYE, V(30, 30, 300)
    try:
        qh.sketch()
    finally:
        qj.EYE = was
    h.check("VS the sketch lies on XY", h.in_sketch().getGlobalPlacement().Rotation.isIdentity())


def on_plane(x, y, z=0.0):
    return h.in_sketch().getGlobalPlacement().multVec(V(x, y, z))


def panels_on_the_way(point):
    """The panels the laser meets, aimed (from qj.EYE) at this point of the design: they take it. One behind the
    sketch's plane too: the plane is endless and unseen, the panel is what a person sees there."""
    from fission180 import vr_math, vr_panels, vr_panels_core

    c = qj.ctx()
    origin = c.world.to_room(tuple(qj.EYE))
    direction, found = vr_math.normalized(vr_math.sub(c.world.to_room(tuple(point)), origin)), []
    for panel in vr_panels.live():
        pose = vr_panels.room_pose(panel, c) if panel.visible else None
        hit = vr_panels_core.plane_hit(origin, direction, pose, panel.width_m, panel.height_m) if pose else None
        if hit is not None and vr_panels_core.inside(hit[1], hit[2]):
            found.append(panel.name)
    return found


# -- the steps ----------------------------------------------------------------------------------------
def vs_start():
    from fission180 import sketch_infer, vr_settings

    S["full"] = bool(sketch_infer.setting("GridSnapFull"))
    App.ParamGet(sketch_infer.PARAMS).SetBool("GridSnapFull", True)
    S["smoothing"] = vr_settings.smoothing()
    S["press"], qj.right_press = qj.right_press, slow_press
    vr_settings.set_smoothing("strong")
    qj.ctx().apply_settings()
    qj.J.setdefault("doc", None)
    qj.J["hands"] = None
    qj.hands().then(2, left=dict(at=LEFT))
    qh.new_design()
    sketch()


def hold(what, x, y):
    """Two seconds of the laser resting on (x, y): what moves."""
    aim(on_plane(x, y))
    qh.rest(30)
    watch()
    qh.rest(144)
    found = seen()
    ends = [e for e, _d in found if e is not None]
    dots = [d for _e, d in found if d is not None]
    changes = sum(1 for a, b in zip(dots, dots[1:]) if math.dist(a[:2], b[:2]) > 1e-6)
    # (its tremble alone: how far it goes to and fro within a fifth of a second)
    tremble = statistics.mean(spread(ends[k:k + 15]) for k in range(0, len(ends) - 15, 7))
    say(what, laser_mm=round(spread(ends), 3), tremble_mm=round(tremble, 3), dot_mm=round(spread(dots), 3), dot_changes=changes,
        frames=len(found), with_dot=len(dots))
    return tremble, dots, changes


@shaking
def vs1_still():
    qh.tool("Midpoint Line")
    # in the middle between two grid lines (the worst place), then near a line, then on the end of a
    # line drawn before
    click(on_plane(20, 10))
    for what, x, y in (("between grid lines", 45.0, 25.0), ("near a grid line", 51.0, 29.0)):
        laser, dots, changes = hold(what, x, y)
        h.check("VS1 %s: the line is drawn" % what, bool(dots))
        h.check("VS1 %s: its end holds still" % what, changes == 0, (changes, sorted(set(dots))[:4]))
        h.check("VS1 %s: the laser's end trembles under 0.5 mm" % what, laser < 0.5, laser)


@shaking
def vs2_lands():
    from fission180 import sketch_infer

    lines = lambda: [g for g in h.in_sketch().Geometry if g.TypeId == "Part::GeomLineSegment"]
    was = len(lines())
    before = dot()
    pull()
    made = lines()[-1] if len(lines()) == was + 1 else None
    h.check("VS2 the line's end is where it was seen", made is not None and before is not None
            and min(math.dist((p.x, p.y), before[:2]) for p in (made.StartPoint, made.EndPoint)) < 1e-6,
            (before, made))
    # with a grid that only pulls near its lines (not every point to a crossing): what the pull itself moves
    App.ParamGet(sketch_infer.PARAMS).SetBool("GridSnapFull", False)
    off, jumps, story, taken = [], [], [], []
    for x, y in ((63, 47), (34, 52), (12, 41), (-17, 33), (-33, 12), (-24, -13)):
        click(on_plane(x - 21, y + 13))  # (the middle; its end is what is measured)
        aim(on_plane(x, y))
        taken += [((x, y), name) for name in panels_on_the_way(on_plane(x, y))]  # (the number pad is there by now)
        watch()
        qh.rest(72)  # (one second; a guide's reach ends near some of these spots)
        pull()
        dots = [d[:2] for _e, d in seen() if d is not None]  # (up to the click, which takes it away)
        got = lines()[-1]
        off.append(min(math.dist((p.x, p.y), dots[-1]) for p in (got.StartPoint, got.EndPoint)))
        jumps.append([hops([d[i] for d in dots]) for i in (0, 1)])
        if off[-1] >= 0.3 or any(n > 2 or back for n, back in jumps[-1]):
            story.append(((x, y), dots[-90::9], tuple(got.StartPoint)[:2], tuple(got.EndPoint)[:2]))
    App.ParamGet(sketch_infer.PARAMS).SetBool("GridSnapFull", True)
    h.check("VS2 no panel lies in the laser's way", not taken, taken)
    say("off the grid", landed_off_mm_mean=round(statistics.mean(off), 3), worst=round(max(off), 3))
    h.check("VS2 off the grid: it lands within 0.3 mm of where it was seen", max(off) < 0.3, (off, story))
    h.check("VS2 off the grid: at rest it leaves a guide and settles on a line once at most, never to and fro",
            all(n <= 2 and not back for spot in jumps for n, back in spot), (jumps, story))
    qh.tap_b()
    qh.tap_b()


# The tools of SKETCH > CREATE, their clicks (sketch mm; "A" at the end: A > OK is not needed, B ends)
SHAPES = (
    ("Midpoint Line", ((0, 0), (30, 20))),
    ("2-Point Rectangle", ((-20, -20), (30, 10))),
    ("3-Point Rectangle", ((-30, 0), (20, 0), (20, 30))),
    ("Center Rectangle", ((0, 0), (30, 20))),
    ("Center Diameter Circle", ((0, 10), (30, 10))),
    ("2-Point Circle", ((-20, 0), (20, 0))),
    ("3-Point Circle", ((-20, 0), (20, 0), (0, 20))),
    ("3-Point Arc", ((-20, 0), (20, 0), (0, 20))),
    ("Center Point Arc", ((0, 0), (30, 0), (0, 30))),
    ("Circumscribed Polygon", ((0, 0), (0, 30))),
    ("Inscribed Polygon", ((0, 0), (0, 30))),
    ("Edge Polygon", ((-10, 0), (20, 0), (0, 40))),
    ("Ellipse", ((0, 0), (40, 0), (0, 20))),
    ("Center to Center Slot", ((-20, 0), (20, 0), (20, 10))),
    ("Overall Slot", ((-30, 0), (30, 0), (0, 10))),
    ("Center Point Slot", ((0, 0), (30, 0), (30, 10))),
    ("Three Point Arc Slot", ((-30, 0), (30, 0), (0, 30), (0, 40))),
    ("Center Point Arc Slot", ((0, 0), (40, 0), (0, 40), (0, 50))),
    ("Line", ((-20, 0), (20, 0), (20, 30))),
    ("2-Tangent Circle", ((-20, 0), (0, 20), (20, 20)), ("x", "y")),
    ("3-Tangent Circle", ((-20, 0), (0, 20), (-20, 40), (-20, 20)), ("x", "y", "top")),
    ("Tangent Arc", ((30, 0), (50, 20)), ("x",)),
    ("Fit Point Spline", ((-30, 0), (0, 20), (30, 0))),
    ("Control Point Spline", ((-30, 0), (-10, 30), (10, 30), (30, 0))),
    ("Conic Curve", ((-30, 0), (30, 0), (0, 40), (0, 20))),
    ("Point", ((20, 30),)),
)


def shape():
    """The sketch's curves as numbers (what two drawings are compared by)."""
    out = []
    for geo in h.in_sketch().Geometry:
        edge = geo.toShape()
        box = edge.BoundBox
        out.append((geo.TypeId,) + tuple(round(v, 3) + 0.0 for v in (
            getattr(edge, "Length", 0.0), box.XMin, box.YMin, box.XMax, box.YMax)))
    return sorted(out)


def clear():
    sk = h.in_sketch()
    doc = sk.Document
    doc.openTransaction("clear")
    sk.deleteAllGeometry()
    doc.commitTransaction()
    sk.solve()
    qh.rest()


BASE = {"x": ((-40, 0), (30, 0)), "y": ((0, -10), (0, 45)), "top": ((-40, 40), (30, 40))}


def what_the_tool_has():
    """Where the laser is and what FreeCAD's tool has made of it (told when a shape comes out wrong)."""
    from PySide import QtGui, QtWidgets

    laser, end, found = qj.ctx().laser, laser_end(), {}
    try:
        view = session().view
        gl = view.graphicsView().viewport()
        boxes = [w for w in gl.parent().findChildren(QtWidgets.QAbstractSpinBox) if w.isVisible()]
        infer, pointer = session().infer, qj.slot("pointer").pointer
        found = {
            "hit": pointer.hit and tuple(round(c, 2) for c in pointer.hit),
            "depth and reach": (pointer.depth, pointer.ray and pointer.ray[2]),
            "pixel": (pointer.pixel, float(view.getViewer().getPickRadius())),
            "lit": FreeCADGui.Selection.getPreselection().SubElementNames,
            "axes": _axis_lines(view),
            "laser": end and tuple(round(c, 2) for c in end),
            "taken by": laser.claimed,
            "values": [(w.text(), "focus" if w.hasFocus() else "") for w in boxes],
            "preview": [[(round(a, 1), round(b, 1)) for a, b in (line[0], line[-1])] for line in infer._polylines() if line],
            "snapped": infer.last and tuple(round(c, 2) for c in infer.last.point),
            "tool": (infer.kind, infer.last_step),
            "keys": str(QtGui.QGuiApplication.keyboardModifiers()),
            "focus": type(QtWidgets.QApplication.focusWidget()).__name__,
            "undo": list(session().sketch.Document.UndoNames)[:2],
            "curves": session().sketch.GeometryCount,
        }
    except Exception as exc:
        found["error"] = str(exc)
    return found


def _axis_lines(view):
    """(the ends of the open sketch's level and upright axis lines, how many each line has)."""
    from fission180.sketch_mode import find_node

    root = view.getSceneGraph()
    points = find_node(root, "RootCrossCoordinate")[0].point
    return ([tuple(float("%.4g" % c) for c in points[i].getValue()) for i in range(points.getNum())],
            list(find_node(root, "RootCrossLineSet")[0].numVertices.getValues(0)))


def draw(label, points, base=()):
    import Part
    from PySide import QtCore

    clear()
    for name in base:  # (what the tangent tools touch, put in directly)
        a, b = BASE[name]
        h.in_sketch().addGeometry(Part.LineSegment(V(*a), V(*b)))
    if base:
        h.in_sketch().Document.recompute()
        qh.rest()
    qh.tool(label)
    S["clicks"] = []
    for x, y in points:
        aim(on_plane(x, y))
        told = {"for": (x, y), "resting": what_the_tool_has()}
        S["clicks"].append(told)
        pull()
        told["clicked"] = what_the_tool_has()
    if label.endswith("Point Spline"):
        h.keyboard(QtCore.Qt.Key_Return)  # (as the number pad's Enter: the spline is done)
        qh.rest()
    qh.tap_b()
    qh.tap_b()
    return shape()


def _alike(one, other, loose):
    """The same curves, whatever their order (the lists are sorted by length, and a hair's
    difference swaps two)."""
    left = list(other)
    for a in one:
        match = next((b for b in left if a[0] == b[0]
                      and all(abs(p - q) <= loose for p, q in zip(a[1:], b[1:]))), None)
        if match is None:
            return False
        left.remove(match)
    return not left


def _lit_at(x, y):
    """What FreeCAD lights up with the laser resting at (x, y) of the empty sketch."""
    aim(on_plane(12, 9))
    aim(on_plane(x, y))
    return FreeCADGui.Selection.getPreselection().SubElementNames


def vs3_axes():
    """The sketch's two axis lines, whose ends FreeCAD sets only when the desktop's camera moves
    (it stands still in VR): they ran wherever the memory after their one point said, and a click
    on the upright axis became one at the origin (an arc of no angle, an ellipse of no height)."""
    from fission180.sketch_mode import find_node

    clear()
    view, world = session().view, qj.ctx().world
    reach = 300.0 / world.scale  # (as far as the grid, 30 cm of the room each way)
    ends, count = _axis_lines(view)
    h.check("VS3 the axis lines run as far as the grid", list(count) == [2, 2] and len(ends) == 4
            and ends[0][0] <= -reach and ends[1][0] >= reach and ends[2][1] <= -reach and ends[3][1] >= reach
            and all(e[1] == 0.0 for e in ends[:2]) and all(e[0] == 0.0 for e in ends[2:]), (ends, count, world.scale))
    lit = _lit_at(0, 30), _lit_at(40, 0)
    h.check("VS3 on the upright axis that one lights up, on the level one the other", lit == (("V_Axis",), ("H_Axis",)), lit)
    # what the memory held one time in eight: the level line up the upright axis
    points = find_node(view.getSceneGraph(), "RootCrossCoordinate")[0].point
    z = ends[0][2]
    points.setValues(0, 4, [(0.0, 0.0, z), (0.0, 1e4, z), (0.0, 0.0, z), (0.0, 0.0, z)])
    lit = _lit_at(0, 30)
    h.check("VS3 lines that run elsewhere are put right at once", lit == ("V_Axis",) and _axis_lines(view)[0] == ends,
            (lit, _axis_lines(view), ends))


def drawer(label, points, base=()):
    # (how full a conic is comes from the pointer itself, on no grid)
    loose = 1.5 if label == "Conic Curve" else 2e-3  # (rounded to 0.001: a hair decides which way)

    def step():
        shake(False)
        steady = draw(label, points, base)
        clicks = [S["clicks"]]
        shake(True)
        shaky = draw(label, points, base)
        clicks.append(S["clicks"])  # (asked for, the laser's end, the dot, what took the laser)
        shake(False)
        h.check("VS3 %s: a shape" % label, len(steady) > len(base), (steady, clicks))
        same = _alike(steady, shaky, loose)
        h.check("VS3 %s: the shaking hand draws the same" % label, same, (steady, shaky, clicks))

    step.__name__ = "vs3_" + label.lower().replace(" ", "_").replace("-", "_")
    return step


@shaking
def vs4_typed():
    from fission180 import vr_keypad_core as core

    clear()
    qh.tool("2-Point Rectangle")
    click(on_plane(0, 0))
    aim(on_plane(40, 20))
    qh.keys(qj.keypad(), ["4", "2", core.NEXT, "2", "1", core.ENTER])
    h.check("VS4 42 x 21 typed on the number pad", {(0.0, 0.0), (42.0, 21.0)} <= qh.corners(), qh.corners())
    qh.tap_b()
    qh.tap_b()


def extrude(what, typed, want):
    from fission180 import vr_keypad_core  # noqa: F401  (the pad's keys are its labels)

    qh.tool("Finish Sketch")
    h.wait_for(lambda: h.in_sketch() is None, "the sketch closed")
    qh.tool("Extrude")
    h.wait_for(lambda: qj.task_name() == "ExtrudePanel" and qj._pad_on_view_box(), "Extrude, its box on the number pad")
    panel = qj.task_panel()
    if not panel.profiles:
        click(S["area"])
    qh.keys(qj.keypad(), list(typed))
    qh.on_widget(qj.ok_button())
    h.wait_for(lambda: qj.task_panel() is None, "OK closed Extrude")
    h.check("VS5 %s" % what, abs(qj.volume() - want) < 1e-2 * want / 100, (qj.volume(), want))


@shaking
def vs5_extrude():
    extrude("extruded 15", "15", 42 * 21 * 15)


@shaking
def vs5_on_top():
    qh.tool("Create Sketch")
    h.wait_for(lambda: qj.picker() is not None, "Create Sketch's plane squares")
    click(V(31, 16, 15))
    h.wait_for(lambda: h.in_sketch() is not None, "a sketch on the new top face")
    place = h.in_sketch().getGlobalPlacement()
    h.check("VS5 it lies on the top face", abs(place.Base.z - 15) < 1e-6, place)
    qh.tool("Center Diameter Circle")
    inverse = place.inverse()
    middle, rim = inverse.multVec(V(20, 10, 15)), inverse.multVec(V(30, 10, 15))
    click(on_plane(middle.x, middle.y))
    click(on_plane(rim.x, rim.y))
    circles = [g for g in h.in_sketch().Geometry if g.TypeId == "Part::GeomCircle"]
    h.check("VS5 a circle there, radius 10", [round(g.Radius, 3) for g in circles] == [10.0], circles)
    qh.tap_b()
    qh.tap_b()
    S["area"] = V(20, 10, 15)


@shaking
def vs5_boss():
    extrude("the circle extruded 10 on top", "10", 42 * 21 * 15 + math.pi * 100 * 10)


@shaking
def vs6_menu():
    aim(V(35, 4, 15))
    states = []
    for _ in range(10):
        pull("primary")
        states.append(len(qj._marking_menus()))
    h.check("VS6 A opens the menu and closes it, one press each", states == [1, 0] * 5, states)
    if qj._marking_menus():
        qh.tap_b()


def curves3d():
    from fission180 import sketch3d

    sk = h.in_sketch()
    obj = sketch3d.curves_of(sk)
    points = [tuple(round(c, 3) + 0.0 for c in p) for p in sketch3d.resolved_points(obj, sk)] if obj is not None else []
    return points, len(obj.Shape.Edges) if obj is not None else 0


def plane_square(plane):
    from fission180 import sketch_draw

    corners = sketch_draw.current_tool().manipulator.corners[plane]
    middle = [sum(c[i] for c in corners) / 4.0 for i in range(3)]
    return on_plane(*middle), math.dist(corners[0], corners[1])


def in_space(shaky):
    from fission180 import sketch3d_ui

    shake(False)
    qh.new_design()
    sketch()
    sketch3d_ui.set_on(session(), True)
    qh.rest()
    shake(shaky)
    qh.tool("Line")
    click(on_plane(0, 0))
    click(on_plane(30, 0))
    spot, side = plane_square("ZX")
    if shaky:
        say("the plane squares", side_mm=round(side, 2))
        h.check("VS7 the plane squares are big enough to hit (over 12 mm)", side > 12.0, side)
    click(spot)
    h.check("VS7 its ZX square picks that plane", sketch3d_ui.layer(session()).plane == "ZX",
            sketch3d_ui.layer(session()).plane)
    if shaky:
        aim(on_plane(30, 0, 40))
        qh.rest(20)
        watch()
        qh.rest(100)
        dots = [d for _e, d in seen() if d is not None]
        h.check("VS7 the line's end holds still", bool(dots) and spread(dots) < 1e-6, (len(dots), spread(dots)))
    click(on_plane(30, 0, 40))
    click(on_plane(60, 0, 40))
    qh.tap_b()
    qh.tap_b()
    qh.tool("3-Point Arc")
    click(on_plane(60, 0, 40))
    click(on_plane(60, 0, 0))
    click(on_plane(90, 0, 20))
    qh.tap_b()
    qh.tap_b()
    return curves3d()


@shaking
def vs7_space():
    steady = in_space(False)
    shaky = in_space(True)
    points = set(steady[0])
    h.check("VS7 two lines and an arc in space", {(30.0, 0.0, 0.0), (30.0, 0.0, 40.0), (60.0, 0.0, 40.0)} <= points and steady[1] == 3,
            steady)
    h.check("VS7 the shaking hand draws the same", shaky == steady, (steady, shaky))


def vs_end():
    from fission180 import sketch_infer, vr_input, vr_settings

    App.ParamGet(sketch_infer.PARAMS).SetBool("GridSnapFull", S.get("full", False))
    vr_settings.set_smoothing(S.get("smoothing") or "strong")
    qj.ctx().apply_settings()
    qj.right_press = S["press"]
    qj.hands().clear()
    qj.J["hands"] = None
    vr_input.TEST = None
    h.check("VS ran to the end, VR still on", qj.vv().running())


STEPS = [vs_start, vs1_still, vs2_lands, vs3_axes] + [drawer(*one) for one in SHAPES] + [
    vs4_typed, vs5_extrude, vs5_on_top, vs5_boss, vs6_menu, vs7_space, vs_end]
if os.environ.get("FISSION180_SHAKY_PART") == "new":
    STEPS = [vs_start] + [drawer(*one) for one in SHAPES[19:]] + [vs_end]
if os.environ.get("FISSION180_SHAKY_PART") == "lands":
    STEPS = [vs_start, vs1_still, vs2_lands, vs3_axes, vs_end]
if os.environ.get("FISSION180_SHAKY_PART") == "rest":  # (while working on them)
    STEPS = [vs_start, vs4_typed, vs5_extrude, vs5_on_top, vs5_boss, vs6_menu, vs7_space, vs_end]
