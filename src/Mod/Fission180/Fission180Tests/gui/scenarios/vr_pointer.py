# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR pointer is the mouse (fission180/vr_pointer.py; the VR port's design, section 6.3), on
the real 3D view, without a headset: a vr_pointer.Pointer is driven with laser rays worked out
from known points of the design, as the right controller would send them, from a pretend
controller up, in front and to the right of the work (EYE). No real mouse input at all: the
screen's own pointer is parked outside the window first.

Design workspace, a box body 40 x 30 x 20 (x 0..40, y 0..30).

  A  the laser comes onto the top face: FreeCAD lights it (preselection), the pointer says how
     far along the laser it hit (the distance to the face); the pointer camera's ray IS the
     laser in FreeCAD's own maths (orthographic, then perspective); while a pointer event is
     handled the camera never tells Coin it changed (the desktop does not redraw for it) and a
     tool that fails inside the swap still gets the camera put back. Trigger (left button): the
     top face is selected. B (right button): Fission's marking menu opens round the laser's
     spot; closed again. With the desktop camera looking far off the design, the trigger held
     about a second on the top face: Select Other lists the top face (its timer picks with
     the camera the press was seen with, not the desktop's); a box drawn with the trigger
     held, from empty space across the box, finds it (looked into after the release, as the
     release saw it). Wheel steps reach the view (its navigation zooms the pointer camera,
     never the desktop's).
  B  M with the face selected: the Move tool takes the body; the laser on the X arrow lights it;
     trigger down, the laser along X by 8 mm in steps, up: X Distance 8, the body follows; OK.
  C  E on a rectangle sketch beside the box, the desktop zoomed 40 times further out (its arrow
     far bigger than the laser's): the laser on Extrude's arrow lights it and hits it at its
     head (the arrow is grabbed at the pointer's size), trigger down, the laser up by 6 mm in
     steps, up: the distance is 6. Halfway, the real mouse moves on the 3D view: the drag does
     not notice (the real mouse is kept out of the view while a VR button is held; it gets in
     again after). A small, slow drag of the arrow (the laser turned less than a trigger pull's
     jerk, within a click's time) moves it from the first move: a press that grabbed a handle
     is never held back as a click. The desktop zoomed far in (its arrow tiny), dragged again with the laser
     onto the box's top face: grabbed all the same, it snaps to that face's height, 20
     (Extrude looks under the pointer after the event, with the pointer camera put back:
     pointer.looking_as). Esc.
  D  a sketch on XY, the desktop camera looking far off it, L: four trigger clicks draw three
     lines joined end to end (the Line tool's chain clicks the last line's end as the pointer
     saw it, not on the desktop's picture), each ending where the laser met the sketch's
     plane; the chain goes on from the last end: a trigger press there, the laser dragged
     away, let go: a tangent arc (FreeCAD's Line tool takes a point on each press; a press and
     drag on the chain's end is Fusion's tangent arc), ending where the laser was let go; one
     more trigger click: a line from the arc's free end, joined to it (the Line tool went on
     from there, clicking it as the pointer saw it too). With no tool running, two quick trigger
     clicks on the first line (a double-click: the second press goes to the view as Qt's
     MouseButtonDblClick, timed by the pointer's clock, the VR frame's time in VR) select the
     whole chain of five curves (Fusion; the audit of 2026-12-14: VR sent no double-click).
  E  E with nothing selected: one trigger click on the box's top face makes it Extrude's profile,
     also when the laser jerks 1.2 degrees between press and release, as a trigger pulled with
     the whole hand does (Luca, 2026-12-12: "it takes two clicks to select a face": the jerk made
     the click a drag, a selection window that found nothing). Esc.
  Throughout: after every pointer call the desktop camera is exactly what it was before; at the
  end no VR button is held and pointer.global_pos() is the real mouse again. Two trigger presses
  are a double-click's time apart on the pointer's clock unless a step means a double-click.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import selection_input as si
from Fission180Tests.gui import sketch_input as ski

V = App.Vector
st = {"calls": 0, "camera_changed": [], "wheels": []}
CENTRE = V(20, 15, 10)
EYE = CENTRE + V(160, -215, 180)  # the pretend controller (design mm)
PICK = 1.0  # mm round the laser a pick reaches where it hits (0.2 mm a pointer pixel)
TOP = V(20, 15, 20)


# -- the pretend controller ------------------------------------------------------------------
def pointer():
    return st["pointer"]


def camera_key():
    """Every field the pointer camera swaps, exactly (no rounding)."""
    cam = h.view().getCameraNode()
    key = [cam.getTypeId().getName().__str__()]
    key += list(cam.position.getValue().getValue())
    key += list(cam.orientation.getValue().getValue())
    for name in ("nearDistance", "farDistance", "focalDistance", "height", "heightAngle"):
        field = getattr(cam, name, None)
        if field is not None:
            key.append(field.getValue())
    return tuple(key)


def vr(action, *args):
    """One Pointer call; the desktop camera must be exactly what it was before."""
    before = camera_key()
    result = getattr(pointer(), action)(*args)
    st["calls"] += 1
    after = camera_key()
    if after != before:
        st["camera_changed"].append((action, before, after))
    return result


def laser(target, origin=None):
    origin = EYE if origin is None else origin
    d = V(target) - V(origin)
    d.normalize()
    return (origin.x, origin.y, origin.z), (d.x, d.y, d.z)


def aim(target, origin=None):
    """The laser onto the 3D point; how far along it the pointer says it hits (mm)."""
    o, d = laser(target, origin)
    return vr("move", o, d, PICK)


def approach(target, towards=V(1.0, 0.6, 0.0), steps=(3.0, 2.0, 1.0, 0.0)):
    """The laser comes onto the point in a few steps, as a hand brings it."""
    hit = None
    for f in steps:
        hit = aim(V(target) + towards * f)
    return hit


def trigger(down, double=False):
    """The trigger down / up where the laser is. A press comes a double-click's time after the one
    before on the pointer's clock (a separate click, as a person's next one), unless `double`: the
    second press of a double-click."""
    if down:
        h.press_pace()  # (the app times the gap between two clicks in the view)
        if not double:
            later(QtWidgets.QApplication.doubleClickInterval() / 1000.0 + 0.05)  # (so does the pointer)
    vr("button", "left", down)


def click(target):
    approach(target)
    trigger(True)
    trigger(False)


def later(seconds):
    """The pointer's clock (the VR frame's time in VR) moves on: no waiting in real time."""
    st["t"] += seconds


def past_a_click():
    """Held as long as a click lasts at most (vr_pointer_core.CLICK_S): the laser's small turns
    after this drag (before it, a trigger pull's jerk is still a click)."""
    from fission180 import vr_pointer_core

    later(vr_pointer_core.CLICK_S + 0.05)


def drag(points):
    """Trigger down where the laser is, held a moment, the laser through `points`, trigger up.
    The app runs between two moves, as between two VR frames (the handles' polls look at the
    held button then: a drag Qt thinks has no button held would be ended there)."""
    trigger(True)
    h.settle()
    past_a_click()
    for point in points:
        aim(point)
        h.settle()
    trigger(False)


def desktop_away():
    """The desktop camera looks 5 m off the design (kept to be put back): what a tool picks
    with the desktop's camera finds nothing; VR's picks must use the pointer's own camera."""
    view = h.view()
    st["desktop"] = view.getCamera()
    cam = view.getCameraNode()
    x, y, z = cam.position.getValue().getValue()
    cam.position.setValue(x + 5000.0, y + 5000.0, z)
    h.view_still()


def desktop_back():
    h.view().setCamera(st.pop("desktop"))
    h.view_still()


def face_at_z(sub_name, z):
    """True when the element named (object, sub) is a flat face at height z."""
    if not sub_name:
        return False
    try:
        obj = App.ActiveDocument.getObject(sub_name[0])
        face = obj.getSubObject(sub_name[1])
        box = face.BoundBox
        return face.ShapeType == "Face" and abs(box.ZMin - z) < 1e-6 and abs(box.ZMax - z) < 1e-6
    except Exception:
        return False


def top_lit():
    return face_at_z(si.preselected(), 20.0)


def top_selected():
    return any(face_at_z((o.ObjectName, sub), 20.0) for o in Gui.Selection.getSelectionEx("", 0) for sub in o.SubElementNames)


def coin_pixel():
    return pointer().viewport().coin(*pointer().pixel)


def ray_is_laser(target, what):
    """Inside the swap, FreeCAD's own maths for the event's pixel give the laser: the point
    FreeCAD puts on the focal plane lies on it, and the laser's point lands on that pixel."""
    from fission180 import vr_pointer

    o, d = laser(target)
    o, d = V(*o), V(*d)
    view = h.view()
    with vr_pointer.swapped_camera(view, pointer().camera):
        focal = V(view.getPoint(coin_pixel()))
        back = view.getPointOnViewport(V(target))
    w = focal - o
    off = (w - d * w.dot(d)).Length
    h.check("%s: FreeCAD's ray through the event's pixel is the laser" % what, off < 0.01, off)
    px = coin_pixel()
    h.check(
        "%s: the laser's point is on the event's pixel" % what,
        abs(back[0] - px[0]) <= 1 and abs(back[1] - px[1]) <= 1,
        (back, px),
    )


# -- A: the box, hover, click, marking menu, wheel ------------------------------------------------
def setup():
    from fission180 import commands, extrude, sketch_ui, vr_pointer

    # the screen's own pointer away from the window: nothing here is real mouse input
    QtGui.QCursor.setPos(1915, 1195)
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("VrPointer")
    first = commands.ensure_body()
    planes = sketch_ui.origin_planes(first)
    sketch = sketch_ui.create_sketch(first, (planes["XY_Plane"], ""))
    h.draw_rectangle(sketch, 0, 0, 40, 30)
    extrude.make(first, sketch, {"distance": 20.0, "operation": "join"})
    App.ActiveDocument.recompute()
    Gui.Selection.clearSelection()
    h.fit()
    h.check("a box 40 x 30 x 20", s.close(s.volume(s.bodies()[0]), 24000.0), s.volume(s.bodies()[0]))
    st["pointer"] = vr_pointer.Pointer(h.view())
    st["t"] = 0.0
    st["pointer"].clock = lambda: st["t"]  # (VR gives it the frame's time; here the steps move it)


def a_hover():
    st["hit"] = approach(TOP)


a_hover.done = top_lit
a_hover.done_what = "the top face lit under the laser"


def a_hover_check():
    want = (TOP - EYE).Length
    hit = st.get("hit")
    h.check("A: the pointer says where the laser hits", hit is not None and abs(hit - want) < 0.05, (hit, want))
    h.check("A: one pointer pixel is 0.2 mm there (pick 1 mm, radius 5 px)",
            abs(pointer().camera.mm_per_px(pointer().viewport(), TOP) - 0.2) < 0.01)
    ray_is_laser(TOP, "A orthographic")


def a_no_redraw():
    """The swap is never told to Coin: a sensor on the camera does not fire for a move."""
    from pivy import coin

    fired = []
    sensor = coin.SoNodeSensor(lambda *_: fired.append(1), None)
    sensor.attach(h.view().getCameraNode())
    try:
        aim(TOP + V(0.4, 0.0, 0.0))
        aim(TOP)
        QtWidgets.QApplication.processEvents()
        coin.SoDB.getSensorManager().processDelayQueue(True)
    finally:
        sensor.detach()
    h.check("A: the desktop's camera never tells Coin of the swap", not fired, len(fired))


def a_raises():
    """A tool that fails while the pointer camera is in: the camera is put back anyway."""
    from fission180 import vr_pointer

    before = camera_key()
    try:
        with vr_pointer.swapped_camera(h.view(), pointer().camera):
            raise RuntimeError("a tool fails in the middle of a pointer event")
    except RuntimeError:
        pass
    h.check("A: the camera is put back when a tool raises inside the swap", camera_key() == before)


def a_perspective():
    h.view().setCameraType("Perspective")
    h.view_still()
    st["hit_p"] = approach(TOP + V(-6, -4, 0))


a_perspective.done = top_lit
a_perspective.done_what = "the top face lit under the laser (perspective)"


def a_perspective_check():
    want = (TOP + V(-6, -4, 0) - EYE).Length
    hit = st.get("hit_p")
    h.check("A perspective: the hit", hit is not None and abs(hit - want) < 0.05, (hit, want))
    ray_is_laser(TOP + V(-6, -4, 0), "A perspective")
    h.view().setCameraType("Orthographic")
    h.view_still()
    approach(TOP)


a_perspective_check.done = top_lit
a_perspective_check.done_what = "the top face lit again (orthographic)"


def a_click():
    Gui.Selection.clearSelection()
    trigger(True)
    trigger(False)


a_click.done = top_selected
a_click.done_what = "the top face selected by the trigger"


def a_marking():
    h.press_pace()
    later(QtWidgets.QApplication.doubleClickInterval() / 1000.0 + 0.05)  # (a click of its own)
    vr("button", "right", True)
    vr("button", "right", False)


a_marking.done = lambda: ski.marking_menu() is not None
a_marking.done_what = "Fission's marking menu open after B"


def a_marking_check():
    menu = ski.marking_menu()
    gl = pointer().widget()
    spot = gl.mapToGlobal(QtCore.QPoint(*pointer().pixel))
    size = menu.width()
    centre = menu.pos() + QtCore.QPoint(size // 2, size // 2)
    h.check("A: the marking menu is round the laser's spot", (centre - spot).manhattanLength() <= 2, (centre, spot))
    h.check("A: the top face stays selected", top_selected())
    menu.close()


a_marking_check.done = lambda: ski.marking_menu() is None
a_marking_check.done_what = "the marking menu closed"


def a_row():
    """Select Other in the right-click list, the desktop looking elsewhere: it is about what the
    laser was on, not what the desktop's camera sees there."""
    desktop_away()
    approach(TOP)
    a_marking()


a_row.done = lambda: ski.marking_menu() is not None
a_row.done_what = "the marking menu open, the desktop camera looking elsewhere"


def a_row_pick():
    rows = ski.marking_menu().list
    row = next(rows.item(i) for i in range(rows.count()) if rows.item(i).text() == "Select Other")
    rows.scrollToItem(row)
    QtTest.QTest.mouseClick(
        rows.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, rows.visualItemRect(row).center()
    )


a_row_pick.done = lambda: ski.marking_menu() is None
a_row_pick.done_what = "the row run, the marking menu closed"


def a_row_check():
    menu = other_menu()
    rows = [(r.obj, r.sub) for r in menu.rows] if menu is not None else []
    h.check("A: Select Other in the right-click list: the top face under the laser",
            any(face_at_z(r, 20.0) for r in rows), rows)
    if menu is not None:
        menu.close()
    desktop_back()


a_row_check.done = lambda: other_menu() is None
a_row_check.done_what = "Select Other's list closed"


def other_menu():
    from fission180 import selection_ui

    return selection_ui.select_other_menu()


def a_other():
    """The trigger held on the top face (the desktop looking elsewhere): Fusion's Select Other
    after about a second (selection_ui's long-press timer, after the press event)."""
    desktop_away()
    approach(TOP)
    trigger(True)


a_other.done = lambda: other_menu() is not None
a_other.done_what = "Select Other's list after a long trigger press (the desktop camera looking elsewhere)"
a_other.timeout_s = 15


def a_other_check():
    menu = other_menu()
    rows = [(r.obj, r.sub) for r in menu.rows]
    h.check("A: Select Other lists the top face under the laser", any(face_at_z(r, 20.0) for r in rows), rows)
    menu.close()
    trigger(False)


a_other_check.done = lambda: other_menu() is None and not pointer().held
a_other_check.done_what = "Select Other's list closed, the trigger let go"


def a_other_after():
    h.check("A: the top face stays selected after Select Other closed", top_selected())
    desktop_back()


def last_selection():
    from fission180 import selection_ui

    return selection_ui._state["last"] or {}


def a_box():
    """The trigger held on empty space beside the box, the laser swept across over it to
    the other side, let go (the desktop looking elsewhere): a crossing box, looked into
    after the release (a timer) as the release saw it."""
    desktop_away()
    Gui.Selection.clearSelection()
    start, end = V(70, 45, 20), V(-15, -10, 20)
    approach(start, towards=V(0.0, 0.0, 1.0))
    st["box_before"] = last_selection()
    drag([start + (end - start) * (k / 8.0) for k in range(1, 9)])


a_box.done = lambda: last_selection() is not st["box_before"] and last_selection().get("kind") == "box"
a_box.done_what = "a selection box drawn with the laser"


def a_box_check():
    last = last_selection()
    h.check("A: the box drawn with the laser finds the box under it", bool(last.get("found")), last)
    desktop_back()
    Gui.Selection.clearSelection()
    click(TOP)


a_box_check.done = top_selected
a_box_check.done_what = "the top face selected again by the trigger"


class _WheelTap(QtCore.QObject):
    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Wheel:
            st["wheels"].append((event.position().toPoint(), event.angleDelta().y()))
        return False


def a_wheel():
    tap = _WheelTap()
    gl = pointer().widget()
    gl.installEventFilter(tap)
    try:
        vr("wheel", 2)
        moved = pointer().camera_moved
    finally:
        gl.removeEventFilter(tap)
    spot = QtCore.QPoint(*pointer().pixel)
    h.check("A: the wheel steps reach the 3D view at the laser's spot", st["wheels"] == [(spot, 240)], st["wheels"])
    h.check("A: ...through FreeCAD's navigation (it zoomed the pointer camera)", moved)


# -- B: the Move tool's arrow ---------------------------------------------------------------------
def b_move():
    h.press("m")


b_move.done = lambda: s.panel() is not None and getattr(s.panel(), "triad", None) is not None
b_move.done_what = "the Move dialog with its arrows"


def b_onto_arrow():
    p = s.panel()
    h.check("B: the selected face's body is taken", p.options["bodies"] == [s.bodies()[0]], p.options)
    triad = p.triad
    centre = V(triad.center)
    aim(centre)  # the pointer camera round the middle first: its arrows' size there
    size = 96.0 * pointer().camera.mm_per_px(pointer().viewport(), centre)
    st["grab"] = centre + V(1, 0, 0) * (0.6 * size)
    approach(st["grab"], towards=V(0.0, 0.0, 0.8))


b_onto_arrow.done = lambda: s.panel().triad._hover == ("move", 0)
b_onto_arrow.done_what = "the X arrow lit under the laser"


def b_drag():
    grab = st["grab"]
    drag([grab + V(k, 0, 0) for k in range(1, 9)])


def b_moved():
    """(X Distance, the body's XMin): both 8 once the drag is let go. (0.01 mm: the camera's
    fields are 32-bit floats.)"""
    p = s.panel()
    dx = p.options["dx"] if p is not None else None
    st["b_seen"] = (dx, s.bodies()[0].Shape.BoundBox.XMin, getattr(p.triad, "_drag", "?") if p else None)
    return dx is not None and abs(dx - 8.0) < 0.01 and abs(st["b_seen"][1] - dx) < 1e-6


b_drag.done = b_moved
b_drag.done_what = "X Distance 8 and the body 8 mm along X (seen: X Distance, XMin, drag)"


def b_ok():
    h.task_button("OK")


b_ok.done = lambda: s.panel() is None
b_ok.done_what = "the Move dialog closed"


def b_check():
    box = s.bodies()[0].Shape.BoundBox
    h.check("B: the body moved 8 mm in X", abs(box.XMin - 8.0) < 0.01 and abs(box.XMax - box.XMin - 40.0) < 1e-6, (box.XMin, box.XMax))


# -- C: Extrude's arrow ---------------------------------------------------------------------------
def c_sketch():
    from fission180 import sketch_ui

    body = s.bodies()[0]
    planes = sketch_ui.origin_planes(body)
    sketch = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    st["profile"] = sketch
    place = sketch.getGlobalPlacement().inverse()
    lo, hi = place.multVec(V(70, 40, 0)), place.multVec(V(100, 60, 0))
    h.draw_rectangle(sketch, min(lo.x, hi.x), min(lo.y, hi.y), max(lo.x, hi.x), max(lo.y, hi.y))
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(sketch)
    h.press("e")


def c_open():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed and p.dragger is not None else None


c_sketch.done = lambda: c_open() is not None
c_sketch.done_what = "the Extrude dialog with its arrow"


def c_zoom_out():
    """The desktop zoomed 40 times further out: its arrows are sized for that zoom, far bigger
    than the laser's (0.2 mm a pointer pixel)."""
    cam = h.view().getCameraNode()
    st["c_height"] = cam.height.getValue()
    cam.height.setValue(st["c_height"] * 40.0)
    h.view_still()


def c_zoom_in():
    """The desktop zoomed far in (a fortieth of where it started): its arrows are tiny there,
    the laser must still grab Extrude's arrow at its own size."""
    h.view().getCameraNode().height.setValue(st["c_height"] / 40.0)
    h.view_still()


def vr_head(p):
    """A point on Extrude's arrow head as the laser sees it: the arrow's size in the pointer
    camera's pixels (the desktop's zoom plays no part in VR)."""
    from fission180 import handle_look_core as look

    d = p.dragger
    anchor = d.anchor()
    aim(anchor)  # the pointer camera round the arrow's foot first
    vp = pointer().viewport()
    per_px = pointer().camera.mm_per_px(vp, anchor) * vp.ratio
    return anchor + d.pointing() * (look.HEAD_AIM * look.ARROW_PX * per_px)


def c_onto_arrow():
    p = c_open()
    st["d0"] = p.distance.value()
    st["head"] = vr_head(p)
    st["arrow_hit"] = approach(st["head"], towards=V(0.6, 0.0, 0.0))


c_onto_arrow.done = lambda: c_open() is not None and c_open().dragger._hover
c_onto_arrow.done_what = "Extrude's arrow lit under the laser, as under the mouse"


class _MouseTap(QtCore.QObject):
    """An application filter (as the handles' release watchers are) that counts the real
    mouse's moves (not the VR pointer's) for the 3D view or its window."""

    def __init__(self, gl):
        super().__init__()
        self.moves = 0
        self.targets = (gl, gl.window().windowHandle())

    def eventFilter(self, obj, event):
        from fission180 import pointer as shared

        if event.type() == QtCore.QEvent.MouseMove and not shared.in_event() and any(obj is t for t in self.targets):
            self.moves += 1
        return False


def bare_spot(gl, nth=0):
    """A pixel of the 3D view's drawing widget with nothing over it (no overlay widget): the
    window hands a mouse event there to the drawing widget itself."""
    top = gl.window()
    w, h_ = gl.width(), gl.height()
    spots = [(30, 30), (w - 30, 30), (30, h_ - 30), (w - 30, h_ - 30), (w // 3, h_ // 3)]
    bare = [p for p in spots if top.childAt(gl.mapTo(top, QtCore.QPoint(*p))) is gl] or spots
    x, y = bare[min(nth, len(bare) - 1)]
    return x, y + 2 * nth


def real_move(gl, x, y):
    """The real mouse moves on the 3D view (no button: a hand resting on it), not sent by the
    VR pointer: as the window system hands it to Qt, to the top-level window, which passes it
    on to the 3D view's drawing widget under it."""
    top = gl.window()
    at = QtCore.QPointF(gl.mapTo(top, QtCore.QPoint(x, y)))
    event = QtGui.QMouseEvent(
        QtCore.QEvent.MouseMove, at, QtCore.QPointF(gl.mapToGlobal(QtCore.QPoint(x, y))),
        QtCore.Qt.NoButton, QtCore.Qt.NoButton, QtCore.Qt.NoModifier,
    )
    QtWidgets.QApplication.sendEvent(top.windowHandle(), event)
    QtWidgets.QApplication.processEvents()


def c_drag():
    head = st["head"]
    h.check("C: the laser hits Extrude's arrow at its head (the desktop zoomed far out)",
            st["arrow_hit"] is not None and abs(st["arrow_hit"] - (head - EYE).Length) < 2.0,
            (st["arrow_hit"], (head - EYE).Length))
    gl = pointer().widget()
    tap = _MouseTap(gl)
    app = QtWidgets.QApplication.instance()
    app.installEventFilter(tap)  # (before the press: the guard is put in front of it then)
    try:
        trigger(True)
        h.settle()
        past_a_click()
        for k in range(1, 4):
            aim(head + V(0, 0, k))
            h.settle()
        before = c_open().dragger.distance()
        real_move(gl, *bare_spot(gl))
        h.settle()
        during = (before, c_open().dragger.distance(), tap.moves)
        for k in range(4, 7):
            aim(head + V(0, 0, k))
            h.settle()
        trigger(False)
        h.settle()
        moves = tap.moves
        real_move(gl, *bare_spot(gl, 1))
        st["c_real"] = during + (tap.moves - moves,)
    finally:
        app.removeEventFilter(tap)


c_drag.done = lambda: c_open() is not None and abs(c_open().distance.value() - (st["d0"] + 6.0)) < 0.3
c_drag.done_what = "Extrude's distance 6 mm more after the drag"


def c_real_check():
    before, after, seen, later = st["c_real"]
    h.check("C: a real mouse move during the VR drag does not move the arrow", abs(after - before) < 1e-9, (before, after))
    h.check("C: ...it never reached the 3D view nor its window while the trigger was held", seen == 0, seen)
    h.check("C: the real mouse reaches the 3D view again once the trigger is let go", later >= 1, later)


def c_small_drag():
    """A small, slow drag of Extrude's arrow (review, 2026-12-12): trigger down on the arrow's
    head, the laser up by 1.5 mm three times, 0.05 s apart: in all it turns less than a trigger
    pull's jerk (vr_pointer_core.CLICK_DEG) and well within a click's time (CLICK_S). The arrow
    follows from the first move (it froze for CLICK_S, then jumped): a press that grabbed a
    handle is a drag from the start. No real time passes while the trigger is held (the app
    handles what is waiting with processEvents)."""
    app = QtWidgets.QApplication.instance()
    p = c_open()
    head = vr_head(p)
    approach(head, towards=V(0.6, 0.0, 0.0))
    before = p.dragger.distance()
    trigger(True)
    start = st["t"]  # (the press's time on the pointer's clock)
    app.processEvents()
    steps = []
    for k in (1, 2, 3):
        later(0.05)
        aim(head + V(0, 0, 1.5 * k))
        app.processEvents()
        steps.append(p.dragger.distance() - before)
    held = st["t"] - start
    trigger(False)
    app.processEvents()
    a, b = laser(head)[1], laser(head + V(0, 0, 4.5))[1]
    turned = math.degrees(math.acos(min(1.0, sum(x * y for x, y in zip(a, b)))))
    st["c_small"] = (steps, turned, held)


c_small_drag.done = lambda: c_open() is not None and not c_open().dragger.box_active()
c_small_drag.done_what = "the small drag of Extrude's arrow let go"


def c_small_check():
    from fission180 import vr_pointer_core

    steps, turned, held = st["c_small"]
    h.check("C: the small drag turned the laser less than a trigger pull's jerk (%.2f degrees) within a "
            "click's time (%.2f s)" % (turned, held),
            turned < vr_pointer_core.CLICK_DEG and held < vr_pointer_core.CLICK_S, (turned, held))
    h.check("C: Extrude's arrow follows a small slow drag from the first move (a handle's press is a drag "
            "at once, never held back as a click)",
            len(steps) == 3 and steps[0] > 0.5 and steps[1] > steps[0] + 0.5 and abs(steps[2] - 4.5) < 0.5,
            steps)


def c_snap():
    """Dragged with the laser onto the box's top (the desktop zoomed far in): the arrow snaps
    to that face's height (the snap looks under the remembered pointer spot after the event:
    pointer.looking_as)."""
    p = c_open()
    head = vr_head(p)
    approach(head, towards=V(0.6, 0.0, 0.0))
    top = s.bodies()[0].Shape.BoundBox.XMin + 20.0
    goal = V(top, 15.0, 20.0)
    drag([head + (goal - head) * (k / 6.0) for k in range(1, 7)])


c_snap.done = lambda: c_open() is not None and abs(c_open().distance.value() - 20.0) < 1e-6
c_snap.done_what = "Extrude's distance snapped to the box's top (20) where the laser let go"


def c_close():
    h.press(QtCore.Qt.Key_Escape)
    h.view().getCameraNode().height.setValue(st["c_height"])
    h.view_still()


c_close.done = lambda: c_open() is None
c_close.done_what = "the Extrude dialog closed"


# -- D: sketch lines -------------------------------------------------------------------------------
def d_sketch():
    from fission180 import sketch_ui

    body = s.bodies()[0]
    planes = sketch_ui.origin_planes(body)
    sketch = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    st["sk"] = sketch
    sketch_ui.open_sketch(sketch)


d_sketch.done = lambda: h.in_sketch() is not None
d_sketch.done_what = "the sketch open"


def g(x, y):
    return st["sk"].getGlobalPlacement().multVec(V(x, y, 0))


def local(point):
    return st["sk"].getGlobalPlacement().inverse().multVec(point)


CHAIN = [(50, -20), (80, -20), (80, -40), (100, -40)]  # the four clicks: three joined lines
ARC_END = (115, -25)
AFTER_ARC = (130, -25)  # one more click after the tangent arc: a line from the arc's end


def d_view():
    """The desktop camera looks far off the sketch: the Line tool's chain must click the last
    line's end as the pointer saw it (it used the desktop's picture, and stopped there)."""
    view = h.view()
    view.viewTop()
    cam = view.getCameraNode()
    cam.height.setValue(160.0)
    centre = g(70, -10)
    cam.position.setValue(centre.x, centre.y, 100.0)
    h.view_still()
    desktop_away()
    st["n0"] = len(st["sk"].Geometry)
    h.press("l")


d_view.done = lambda: ski.drawing()
d_view.done_what = "the Line tool running"


def d_click(i):
    def step():
        click(g(*CHAIN[i]))

    step.__name__ = "d_click_%d" % (i + 1)
    if i:
        step.done = lambda: len(st["sk"].Geometry) == st["n0"] + i
        step.done_what = "%d line(s) after %d trigger clicks" % (i, i + 1)
    return step


def d_line_check():
    sk = st["sk"]
    lines = sk.Geometry[st["n0"]: st["n0"] + 3]
    for i, line in enumerate(lines):
        a_, b_ = line.StartPoint, line.EndPoint
        h.check(
            "D: line %d runs between the two spots the laser clicked" % (i + 1),
            (a_ - V(*CHAIN[i], 0)).Length < 0.01 and (b_ - V(*CHAIN[i + 1], 0)).Length < 0.01,
            (a_, b_),
        )
    joined = []
    for i in range(2):
        first, second = st["n0"] + i, st["n0"] + i + 1
        joined.append(any(
            c.Type == "Coincident" and {(c.First, c.FirstPos), (c.Second, c.SecondPos)} == {(first, 2), (second, 1)}
            for c in sk.Constraints
        ))
    h.check("D: the three lines are one chain (each starts on the last one's end)", all(joined), joined)


def d_arc():
    last = g(*CHAIN[-1])
    approach(last, towards=V(0.0, -0.6, 0.0))
    st["arc_end"] = g(*ARC_END)
    end = st["arc_end"]
    drag([last + (end - last) * (k / 8.0) for k in range(1, 9)])


d_arc.done = lambda: len(st["sk"].Geometry) == st["n0"] + 4
d_arc.done_what = "a tangent arc after the trigger was pressed, dragged and let go"


def d_arc_check():
    arc = st["sk"].Geometry[st["n0"] + 3]
    h.check("D: the press-drag-release drew an arc", arc.TypeId == "Part::GeomArcOfCircle", arc.TypeId)
    ends = [arc.StartPoint, arc.EndPoint]
    want = local(st["arc_end"])
    h.check(
        "D: ...from the last line's end to where the laser was let go",
        min((p - V(*CHAIN[-1], 0)).Length for p in ends) < 0.01 and min((p - want).Length for p in ends) < 0.01,
        (ends, want),
    )
    st["arc_free"] = min(ends, key=lambda p: (p - want).Length)


def d_after_arc():
    """One more trigger click: the Line tool went on from the arc's free end (it clicked that
    end as the laser saw it, not on the desktop's picture), so a line runs from there."""
    click(g(*AFTER_ARC))


d_after_arc.done = lambda: len(st["sk"].Geometry) == st["n0"] + 5
d_after_arc.done_what = "a line after the tangent arc and one more trigger click"


def d_after_arc_check():
    sk = st["sk"]
    arc_i, line_i = st["n0"] + 3, st["n0"] + 4
    line = sk.Geometry[line_i]
    free = st["arc_free"]
    h.check(
        "D: the click after the arc draws a line from the arc's free end",
        line.TypeId == "Part::GeomLineSegment" and (line.StartPoint - free).Length < 0.01
        and (line.EndPoint - V(*AFTER_ARC, 0)).Length < 0.01,
        (line.TypeId, getattr(line, "StartPoint", None), getattr(line, "EndPoint", None), free),
    )
    h.check(
        "D: ...joined to it (the chain goes on through the arc)",
        any(
            c.Type == "Coincident" and (line_i, 1) in {(c.First, c.FirstPos), (c.Second, c.SecondPos)}
            and arc_i in (c.First, c.Second)
            for c in sk.Constraints
        ),
        [(c.Type, c.First, c.FirstPos, c.Second, c.SecondPos) for c in sk.Constraints if line_i in (c.First, c.Second)],
    )
    h.press(QtCore.Qt.Key_Escape)
    h.press(QtCore.Qt.Key_Escape)
    desktop_back()


def d_chain_open():
    """(The sketch open again if the Esc's closed it.)"""
    from fission180 import sketch_ui

    st["chain_reopened"] = h.in_sketch() is None
    if st["chain_reopened"]:
        sketch_ui.open_sketch(st["sk"])


d_chain_open.done = lambda: h.in_sketch() is not None and not ski.drawing()
d_chain_open.done_what = "the sketch open, no tool running"


def chain_names():
    return {"Edge%d" % (i + 1) for i in range(st["n0"], st["n0"] + 5)}


def sketch_selected():
    return {n for o in Gui.Selection.getSelectionEx() if o.ObjectName == st["sk"].Name for n in o.SubElementNames}


def d_chain():
    """A double trigger click on the first line, no tool running: Fusion selects its chain."""
    Gui.Selection.clearSelection()
    approach(g(65, -20), towards=V(0.0, -0.6, 0.0))
    trigger(True)
    trigger(False)
    trigger(True, double=True)
    trigger(False)


d_chain.done = lambda: chain_names() <= sketch_selected()
d_chain.done_what = "the chain of five curves selected after a double trigger click on its first line"


def d_chain_check():
    h.check("D: the double trigger click selected the whole chain, nothing else",
            sketch_selected() == chain_names(), (sorted(sketch_selected()), sorted(chain_names())))
    Gui.Selection.clearSelection()
    st["chain_close"] = st.pop("chain_reopened", False)
    if st["chain_close"]:
        Gui.ActiveDocument.resetEdit()


d_chain_check.done = lambda: not st.get("chain_close") or h.in_sketch() is None
d_chain_check.done_what = "the sketch as it was"


# -- E: Extrude takes a face with one jerky trigger click ---------------------------------------------
def extrude_open():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


def top_profile():
    p = extrude_open()
    return p is not None and any(face_at_z((obj.Name, sub), 20.0) for obj, sub in p.profiles)


def x_extrude():
    Gui.Selection.clearSelection()
    h.press("e")


x_extrude.done = lambda: extrude_open() is not None
x_extrude.done_what = "Extrude's dialog, nothing picked"


def x_onto_top():
    h.check("E: Extrude starts with no profile", not extrude_open().profiles, extrude_open().profiles)
    approach(TOP)


x_onto_top.done = top_lit
x_onto_top.done_what = "the top face lit under the laser"


def x_jerky_click():
    """Trigger down, the laser turned 1.2 degrees about the controller, trigger up, a click's
    time in all (0.1 s of VR frames). The app handles what is waiting between them but no real
    time passes: a press held for real (settling the app) opens Select Other, a long press."""
    app = QtWidgets.QApplication.instance()
    trigger(True)
    later(0.04)
    app.processEvents()
    d = TOP - EYE
    side = V(-d.y, d.x, 0.0)
    side.normalize()
    aim(TOP - side * (d.Length * math.tan(math.radians(1.2))))
    later(0.06)
    app.processEvents()
    trigger(False)


x_jerky_click.done = top_profile
x_jerky_click.done_what = "the top face Extrude's profile after one jerky trigger click"
x_jerky_click.timeout_s = 8


def x_close():
    h.press(QtCore.Qt.Key_Escape)


x_close.done = lambda: extrude_open() is None
x_close.done_what = "the Extrude dialog closed"


# -- the end -------------------------------------------------------------------------------------
def e_leave():
    from fission180 import pointer as shared

    vr("leave")
    h.check(
        "every pointer call left the desktop camera exactly as it was (%d calls)" % st["calls"],
        not st["camera_changed"],
        st["camera_changed"][:2],
    )
    h.check("no VR button held at the end", shared.buttons() == QtCore.Qt.NoButton and not pointer().held)
    h.check("pointer.global_pos() is the real mouse again", shared.global_pos() == QtGui.QCursor.pos())
    h.check("the drag handles look at the real mouse again (pointer.recent)", shared.recent(h.view()) is None)
    h.check("the real mouse is let into the 3D view again", pointer().guard.widget is None)


def done():
    h.check("vr_pointer ran to the end", True)


h.run(
    "vr_pointer",
    [
        setup,
        a_hover,
        a_hover_check,
        a_no_redraw,
        a_raises,
        a_perspective,
        a_perspective_check,
        a_click,
        a_marking,
        a_marking_check,
        a_row,
        a_row_pick,
        a_row_check,
        a_other,
        a_other_check,
        a_other_after,
        a_box,
        a_box_check,
        a_wheel,
        b_move,
        b_onto_arrow,
        b_drag,
        b_ok,
        b_check,
        c_sketch,
        c_zoom_out,
        c_onto_arrow,
        c_drag,
        c_real_check,
        c_small_drag,
        c_small_check,
        c_zoom_in,
        c_snap,
        c_close,
        d_sketch,
        d_view,
        d_click(0),
        d_click(1),
        d_click(2),
        d_click(3),
        d_line_check,
        d_arc,
        d_arc_check,
        d_after_arc,
        d_after_arc_check,
        d_chain_open,
        d_chain,
        d_chain_check,
        x_extrude,
        x_onto_top,
        x_jerky_click,
        x_close,
        e_leave,
        done,
    ],
    paced_by="state",
)
