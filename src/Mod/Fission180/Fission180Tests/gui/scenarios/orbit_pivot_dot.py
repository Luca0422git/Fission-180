# SPDX-License-Identifier: LGPL-2.1-or-later
"""The green dot at the point the view turns about (Luca, 2026-12-28: "In Fusion, it shows a
green dot when you rotate your model. it shows where you are pivoting from"), with real input.

A block 40 x 30 x 10 standing 200 mm away from the origin. Checked, while the button is down:
  * Shift + middle-drag: from the first movement one dot, at the middle of the block; it stays on
    the same pixel for the whole drag, nothing jumps when the turn starts, and the button let
    go takes it away. In both projections, constrained and free, and in the SolidWorks preset.
  * What is painted: a round dot in its colour, as large after zooming in as before, in the
    light, the dark and the Neon Lights look, over the block.
  * Zoomed in until the block leaves the window: the dot is at the point under the pointer;
    with nothing under the pointer still on the screen.
  * Not in the design's own scene (what Capture Image, videos, previews and the headset
    draw), not in a saved picture, not in a Fit; the block's drawing is not kept anew for it.
  * Which objects a turn looks at: none (Coin's kept boxes only).
  * With Set Orbit Center the dot is there, and its mark stays after the turn.
  * The ViewCube turned another way up (Set Current View as Front): the same dot, no jump.
  * The ViewCube's drag, two fingers on a touchpad with Shift, one finger on a touchscreen.
  * Shift let go in the middle of the drag (FreeCAD pans then): no dot while it pans.
  * A sketch being drawn in an empty design, and a form (neither is a body yet)."""
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps
from Fission180Tests.gui import viewcube_input as vc

V = App.Vector
MIDDLE = QtCore.Qt.MiddleButton
NONE = QtCore.Qt.NoModifier
SHIFT = QtCore.Qt.ShiftModifier
AWAY = V(200, 150, 40)
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Preferences"
st = {"looks": {}}


def orbit_ui():
    from fission180 import orbit_ui

    return orbit_ui


def gl():
    return h.gl_widget()


def off(dx, dy):
    widget = gl()
    return QtCore.QPoint(widget.width() // 2 + dx, widget.height() // 2 + dy)


def dots():
    return orbit_ui().marker_points(h.view())


def exact(point):
    """The pixel of the drawing a 3D point falls on, not rounded to whole pixels."""
    from fission180 import orbit

    cam = h.view().getCameraNode()
    eye, turn = cam.position.getValue().getValue(), cam.orientation.getValue().getValue()
    x, y, z = orbit.in_camera(eye, turn, tuple(point))
    widget = gl()
    high = widget.height() * widget.devicePixelRatioF()
    if h.view().getCameraType() == "Orthographic":
        scale = high / cam.height.getValue()
    else:
        import math

        scale = high / (2.0 * -z * math.tan(cam.heightAngle.getValue() / 2.0))
    return x * scale, y * scale


def apart(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def orientation():
    return h.view().getCameraOrientation()


def turned(before):
    import math

    return math.degrees(before.inverted().multiply(orientation()).Angle)


def block_middle():
    return h.body().Shape.BoundBox.Center


# -- a drag that can be looked at while it goes on --------------------------------------------


def press(pos, modifiers=SHIFT):
    h.move(pos)
    QtTest.QTest.mousePress(gl(), MIDDLE, modifiers, pos)


def move(pos, modifiers=SHIFT, buttons=MIDDLE):
    widget = gl()
    event = QtGui.QMouseEvent(
        QtCore.QEvent.MouseMove,
        QtCore.QPointF(pos),
        QtCore.QPointF(widget.mapToGlobal(pos)),
        QtCore.Qt.NoButton,
        buttons,
        modifiers,
    )
    QtWidgets.QApplication.sendEvent(widget, event)
    QtWidgets.QApplication.processEvents()


def release(pos, modifiers=SHIFT):
    QtTest.QTest.mouseRelease(gl(), MIDDLE, modifiers, pos)
    QtWidgets.QApplication.processEvents()


def turn(what, start, want=None, modifiers=SHIFT, look=None, near=0.05):
    """A whole drag from the pixel `start`, looked at at every move. want: where the dot should
    be (None: anywhere). look: called while the button is still down."""
    start = QtCore.QPoint(start)
    before = orientation()
    h.check("%s: no dot before" % what, not orbit_ui().turning(), dots())
    press(start, modifiers)
    pixels, seen, first, wander = [], [], None, 0.0
    for i in range(1, 13):
        guess = exact(want) if want is not None else None
        move(QtCore.QPoint(start.x() + 9 * i, start.y() + 5 * i), modifiers)
        found = dots()
        seen.append(len(found))
        if found:
            if first is None:
                first = found[0]
                if guess is not None:
                    pixels.append(guess)  # (where the block's middle was before the turn began)
            pixels.append(exact(found[0]))
            wander = max(wander, (found[0] - first).Length)
    at_once = seen[0] >= 1 if modifiers == SHIFT else seen[2] >= 1
    h.check("%s: the dot is there from the first movement" % what, at_once and seen[-1] >= 1, seen)
    h.check("%s: it marks one point of the design" % what, wander < 1e-4, wander)
    spread = max((apart(p, pixels[0]) for p in pixels), default=999)
    h.check("%s: it stays on the same pixel" % what, spread < 0.3, (spread, pixels[:1], pixels[-1:]))
    h.check("%s: and the view turned" % what, turned(before) > 8, turned(before))
    if want is not None and first is not None:
        h.check("%s: the dot is where it should be" % what, (first - want).Length < near, (first, want))
    if look is not None:
        look()
    release(QtCore.QPoint(start.x() + 108, start.y() + 60), modifiers)
    h.check("%s: let go, the dot is gone" % what, not orbit_ui().turning())
    return first


def painted():
    """The pixels round the dot in the window that have its colour, and the colour wanted."""
    from fission180 import orbit

    h.view_drawn()
    image = gl().grab().toImage()
    ratio = image.width() / float(gl().width())
    spot = h.screen_point(dots()[0])
    want = tuple(int(round(255 * c)) for c in orbit.MARKER_COLOUR)
    cx, cy, reach = int(spot.x() * ratio), int(spot.y() * ratio), int(16 * ratio)
    found = []
    for y in range(cy - reach, cy + reach + 1):
        for x in range(cx - reach, cx + reach + 1):
            c = QtGui.QColor(image.pixel(x, y))
            if max(abs(a - b) for a, b in zip((c.red(), c.green(), c.blue()), want)) <= 6:
                found.append((x - cx, y - cy))
    return found, ratio


def look_painted(label):
    def look():
        found, ratio = painted()
        st["looks"][label] = len(found)
        wide = (max(x for x, _y in found) - min(x for x, _y in found) + 1) / ratio if found else 0
        high = (max(y for _x, y in found) - min(y for _x, y in found) + 1) / ratio if found else 0
        h.check("%s: a small round dot in its colour" % label, 5 <= wide <= 12 and 5 <= high <= 12,
                (wide, high, len(found)))
        if found:
            mx = sum(x for x, _y in found) / len(found)
            my = sum(y for _x, y in found) / len(found)
            h.check("%s: painted where the pivot is" % label, abs(mx) <= 1.5 and abs(my) <= 1.5, (mx, my))
        h.shot("dot-" + label.replace(" ", "-"))

    return look


# -- steps ------------------------------------------------------------------------------------


def setup():
    vc.setup("PivotDot")
    h.body().Placement.Base = AWAY
    App.ActiveDocument.recompute()
    h.fit()


def first_turn():
    h.check("the block is away from the middle of nothing", block_middle().Length > 200)
    # off the middle of the window, where FreeCAD would turn about
    cam = h.view().getCameraNode()
    cam.height.setValue(cam.height.getValue() * 1.5)
    h.pan(-160, 70)


def turn_dark():
    turn("dark", off(-120, 60), block_middle(), look=look_painted("dark"))
    turn("again", off(40, -60), block_middle())


def zoomed():
    cam = h.view().getCameraNode()
    cam.height.setValue(cam.height.getValue() * 2.5)
    turn("far away", off(-60, -60), block_middle(), look=look_painted("far away"))
    a, b = st["looks"].get("dark", 0), st["looks"].get("far away", -1)
    h.check("the dot is as large at every zoom", a > 20 and abs(a - b) <= 2, (a, b))
    h.fit()


def looked_at():
    """What a turn asks of the design: nothing of any object."""
    from fission180 import view_fit

    asked = []
    kept = {name: getattr(view_fit, name) for name in ("_contents", "object_box", "_shows")}
    for name in kept:
        setattr(view_fit, name, lambda *a, _n=name, **k: asked.append(_n) or kept[_n](*a, **k))
    scene, block = h.view().getSceneGraph(), h.body().ViewObject.RootNode

    def ids():
        return scene.getNodeId(), scene.getNumChildren(), block.getNodeId()

    before = ids()
    orbit_ui().begin_turn(h.view(), gl(), QtCore.QPointF(off(0, 0)))
    shown = len(dots()), ids()
    orbit_ui().end_turn()
    h.check("the dot shows", shown[0] == 1, shown)
    h.check(
        "no drawing kept of the design is made anew for it", before == shown[1] == ids(), (before, shown, ids())
    )
    try:
        turn("counted", off(-60, 40), block_middle())
    finally:
        for name, real in kept.items():
            setattr(view_fit, name, real)
    h.check("the start of a turn measures no object of the design", asked == [], asked)


def picture():
    """Capture Image while the button is down: the same picture as without the dot."""
    from fission180 import capture_ui

    folder = os.environ.get("FISSION180_SMOKE_OUT") or App.getUserCachePath()

    def look():
        path = os.path.join(folder, "pivot-dot-capture.png")
        capture_ui.save(path, 600, 400)
        image = QtGui.QImage(path)
        from fission180 import orbit

        want = [int(round(255 * c)) for c in orbit.MARKER_COLOUR]
        green = 0
        for y in range(image.height()):
            for x in range(image.width()):
                c = QtGui.QColor(image.pixel(x, y))
                green += max(abs(a - b) for a, b in zip((c.red(), c.green(), c.blue()), want)) <= 6
        h.check("Capture Image does not have the dot", not image.isNull() and green == 0, green)

    turn("captured", off(-60, 40), block_middle(), look=look)


def perspective():
    h.view().setCameraType("Perspective")
    h.fit()
    turn("perspective", off(-90, 50), block_middle(), look=look_painted("perspective"))
    h.view().setCameraType("Orthographic")
    h.fit()


def free():
    orbit_ui().set_mode("free")
    turn("free orbit", off(-90, 50), block_middle())
    turn("free orbit near the edge", off(-300, -200), block_middle())
    orbit_ui().set_mode("constrained")
    h.fit()


def another_front():
    """The ViewCube another way up: Constrained turns about the cube's own up axis."""
    from fission180 import viewcube_ui

    h.view().viewRight()
    h.view().redraw()
    viewcube_ui.set_front(h.view(), App.ActiveDocument, "top")
    h.fit()
    turn("another way up", off(-90, 50), block_middle())
    viewcube_ui.reset_front(App.ActiveDocument)
    h.fit()


def zoomed_in():
    cam = h.view().getCameraNode()
    cam.height.setValue(cam.height.getValue() * 0.12)
    h.view_drawn()
    start = off(-70, -20)
    under = orbit_ui()._picked_point(gl(), QtCore.QPointF(start))
    h.check("the block is under the pointer", under is not None)
    turn("zoomed in", start, under, look=look_painted("zoomed in"))
    # beside the block, a corner of it still in the window
    h.fit()
    cam.height.setValue(cam.height.getValue() * 0.6)
    h.pan(gl().width() // 2, 0)
    start = QtCore.QPoint(60, 60)
    h.check(
        "nothing under the pointer", orbit_ui()._picked_point(gl(), QtCore.QPointF(start)) is None
    )

    def look():
        spot = h.screen_point(dots()[0])
        h.check("beside the model: the dot is on the screen", gl().rect().contains(spot), spot)

    turn("beside the model", start, look=look)
    h.fit()


def fitted():
    """A Fit while the dot shows far from the block frames the block alone."""
    h.view().fitAll()
    alone = h.view().getCameraNode().height.getValue()
    marker = orbit_ui().PivotMarker()
    marker.show(h.view(), V(-3000, 0, 0))
    h.view().fitAll()
    with_dot = h.view().getCameraNode().height.getValue()
    marker.clear()
    h.check("Fit leaves the dot out", abs(alone - with_dot) < 1e-3 * alone, (alone, with_dot))


def own_centre():
    corner = h.body().Shape.BoundBox
    point = V(corner.XMax - 8, corner.YMax - 8, corner.ZMax)
    orbit_ui().set_pivot(point)
    turn("Set Orbit Center", off(-90, 50), point)
    h.check("its mark stays after the turn", len(dots()) == 1, dots())
    orbit_ui().clear_pivot()
    h.check("Reset takes the mark away", dots() == [], dots())
    h.fit()


def shift_let_go():
    start = off(-60, 40)
    press(start)
    for i in range(1, 6):
        move(QtCore.QPoint(start.x() + 9 * i, start.y()))
    h.check("turning: the dot", len(dots()) == 1, dots())
    move(QtCore.QPoint(start.x() + 54, start.y()), NONE)  # (FreeCAD still turns for this one)
    here = orientation()
    for i in range(7, 10):
        move(QtCore.QPoint(start.x() + 9 * i, start.y()), NONE)
    h.check("Shift let go: FreeCAD pans, no dot", dots() == [] and turned(here) < 1e-6,
            (dots(), turned(here)))
    release(QtCore.QPoint(start.x() + 81, start.y()), NONE)
    h.fit()


def solidworks():
    from fission180 import preferences_ui

    App.ParamGet(PREFS).SetString("MousePreset", "solidworks")
    preferences_ui.apply_viewer()


def solidworks_turn():
    turn("SolidWorks preset", off(-90, 50), block_middle(), modifiers=NONE)


def solidworks_off():
    from fission180 import preferences_ui

    App.ParamGet(PREFS).RemString("MousePreset")
    preferences_ui.apply_viewer()
    h.fit()


def cube():
    widget = vc.cube()
    pos = vc.hover("top")
    before = orientation()
    middle = exact(block_middle())
    QtTest.QTest.mousePress(widget, vc.LEFT, NONE, pos)
    seen, turns = [], set()
    for i in range(1, 9):
        vc._send_move(widget, QtCore.QPoint(pos.x() - 6 * i, pos.y() + 3 * i), vc.LEFT)
        seen.append(len(dots()))
        turns.add(orbit_ui()._state["turn"])
    turns.discard(None)
    h.check("one turn for the whole drag (the pivot is chosen once)", len(turns) == 1, len(turns))
    found = dots()
    h.check("the ViewCube's drag shows the dot", seen[-1] == 1 and 1 in seen[:3], seen)
    h.check("at the block's middle", bool(found) and (found[0] - block_middle()).Length < 0.05, found)
    h.check("which stays on its pixel", apart(exact(block_middle()), middle) < 0.3)
    h.check("and the view turned", turned(before) > 5, turned(before))
    QtTest.QTest.mouseRelease(widget, vc.LEFT, NONE, QtCore.QPoint(pos.x() - 48, pos.y() + 24))
    h.check("the cube let go: no dot", dots() == [], dots())
    vc.move_away()
    h.fit()


def touchpad():
    App.ParamGet(PREFS).SetString("Touchpad", "on")
    widget = gl()
    pos = off(-40, 30)
    before = orientation()
    for _ in range(4):
        QtWidgets.QApplication.sendEvent(
            widget,
            QtGui.QWheelEvent(
                QtCore.QPointF(pos),
                QtCore.QPointF(widget.mapToGlobal(pos)),
                QtCore.QPoint(24, 6),
                QtCore.QPoint(24, 6),
                QtCore.Qt.NoButton,
                SHIFT,
                QtCore.Qt.NoScrollPhase,
                False,
            ),
        )
    h.check("two fingers on a touchpad turn the view", turned(before) > 1, turned(before))
    h.check("and show the dot", len(dots()) == 1, dots())


def touchpad_rests():
    h.check("the fingers rest: the dot goes by itself", dots() == [], dots())
    App.ParamGet(PREFS).RemString("Touchpad")
    h.fit()


touchpad_rests.ready = lambda: not orbit_ui().turning()
touchpad_rests.ready_what = "the dot to go after the touchpad's last move"


def touchscreen():
    widget = gl()
    device = QtTest.QTest.createTouchDevice(QtGui.QInputDevice.DeviceType.TouchScreen)
    start = off(-60, 40)
    before = orientation()
    QtTest.QTest.touchEvent(widget, device).press(0, start, widget).commit()
    for i in range(1, 8):
        spot = QtCore.QPoint(start.x() + 12 * i, start.y())
        QtTest.QTest.touchEvent(widget, device).move(0, spot, widget).commit()
    h.check("a finger turns the view", turned(before) > 5, turned(before))
    found = dots()
    h.check("and shows the dot", len(found) == 1 and (found[0] - block_middle()).Length < 0.05, found)
    QtTest.QTest.touchEvent(widget, device).release(0, spot, widget).commit()
    h.check("the finger lifted: no dot", dots() == [], dots())
    h.fit()


def light():
    from fission180 import theme

    st["theme"] = theme.current() if hasattr(theme, "current") else "dark"
    theme.set_theme("light")


def light_turn():
    turn("light", off(-120, 60), block_middle(), look=look_painted("light"))


def neon():
    from fission180 import theme

    theme.set_theme("neon")


def neon_turn():
    turn("neon", off(-120, 60), block_middle(), look=look_painted("neon"))


def back():
    from fission180 import theme

    theme.set_theme("dark")


def empty_sketch():
    App.newDocument("PivotSketch")
    Gui.ActiveDocument.ActiveView.viewTop()
    sketch = App.ActiveDocument.addObject("Sketcher::SketchObject", "Sketch")
    App.ActiveDocument.recompute()
    import Part

    sketch.addGeometry(Part.Circle(V(50, 30, 0), V(0, 0, 1), 12))
    App.ActiveDocument.recompute()
    Gui.ActiveDocument.setEdit(sketch.Name)
    from fission180 import view_fit

    view_fit.fit()


def sketch_turn():
    first = turn("in a sketch", off(-60, 40), look=lambda: h.shot("dot-in-sketch"))
    h.check("about the middle of what is drawn", (first - V(50, 30, 0)).Length < 0.5, first)
    Gui.ActiveDocument.resetEdit()


def form_open():
    h.ribbon("Create Form")


def form_turn():
    points = f.cage().points
    low, high = points.min(axis=0), points.max(axis=0)
    middle = f.session().placement.multVec(V(*(float(x) for x in (low + high) / 2.0)))
    turn("a form", off(-90, 50), middle, look=lambda: h.shot("dot-form"), near=0.5)


h.run(
    "orbit_pivot_dot",
    [
        setup,
        first_turn,
        turn_dark,
        zoomed,
        looked_at,
        picture,
        perspective,
        free,
        another_front,
        zoomed_in,
        fitted,
        own_centre,
        shift_let_go,
        solidworks,
        solidworks_turn,
        solidworks_off,
        cube,
        touchpad,
        touchpad_rests,
        touchscreen,
        light,
        light_turn,
        neon,
        neon_turn,
        back,
        empty_sketch,
        sketch_turn,
        insert_steps.new_design("PivotForm"),
        form_open,
        *f.make("Box", f.CUBE),
        form_turn,
    ],
    paced_by="state",
)
