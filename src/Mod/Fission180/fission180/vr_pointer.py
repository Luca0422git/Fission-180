# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR pointer: the right controller's laser is the mouse of the 3D view (the VR port's
contract C6; design section 6.3, Luca: "the right trigger should be the LEFT click of the mouse").

Pointer(view) drives one FreeCAD 3D view with a laser given in the design's millimetres:
  move(origin_mm, direction, pick_mm)  the laser moved; answers how far along it (mm) the
                                       design is hit, or None
  button("left" | "right", down)       a mouse button goes down / up where the laser is
  wheel(steps)                         mouse wheel steps (+ away from you)
  leave()                              the laser left the 3D scene (onto a panel, or gone)

The trick (vr_pointer_core explains the maths): for each event the view's camera fields are
set to a POINTER CAMERA whose ray through one pixel of the view is exactly the laser, the Qt
mouse event is sent to the view's drawing widget at that pixel, and the camera is put back
before anything draws (in a `finally`, whatever the event's handlers do; with Coin's
notifications held, so the desktop does not even redraw for it). The event takes the path a
real mouse's takes: Fission's event filters, Quarter, FreeCAD's navigation and selection, the
sketcher, the drag handles. pointer.global_pos() answers the event's spot meanwhile, and
pointer.buttons() includes the held VR buttons until they are let go.

Layer is the VR app's layer (contract C4, name "pointer"): when no panel has the laser it turns
the laser into the design's millimetres (ctx.world), moves the Pointer, ends the drawn laser
where it hits, sends the right trigger as the left button and A as the right button (Luca,
2026-12-13: "I propose the A button to be the right click"), adds Shift to the events while B
is held (Luca, 2026-12-14: a click with B held adds to the selection, as Shift-click does on the
PC; a TAP of B is Esc: vr_buttons), and lets the right stick zoom the VR world about where the
laser hits (the desktop's camera is never zoomed from VR). A second trigger press within Qt's
double-click time and a few pixels of the first goes as a double click (Qt makes those only out
of a real mouse's presses: vr_pointer_core.DoubleClick): a placed sketch dimension is edited by
double-clicking it. A press while a pop-up window is open (a menu, the marking menu) only closes it,
as a real mouse click outside a menu does: the 3D view gets neither the press nor its release.
When the laser swept quickly from the design onto a panel (the number pad on the left hand),
the view gets one more move back where the laser rested before it is told the laser left: what
follows the pointer (a sketch tool's shape) stays where it was pointed at (vr_pointer_core.
rest_sample). A young press whose laser only jerked stays a click (vr_pointer_core.click_still),
unless the press grabbed a drag handle (handle_grabbed): that is a drag from the start, so a
slow, precise one moves the handle at once. Click or drag is judged by the HAND's own aim (the
right aim pose: Pointer.hand_ray, vr_pointer_core.press_holds), never by the drawn laser, which
has weight and may still be catching up with a hand that stopped dead and pressed: that press is
a click. The press itself lands where the drawn laser is. The events carry pointer.modifiers():
the keyboard's, and Shift while the left trigger is held as Shift (vr_view, the VR round 4); B
held adds Shift too (Pointer.shift). It never lets an exception out: one log line, VR goes on.
"""

import collections
import contextlib
import functools
import math
import sys
import time

from . import pointer as shared
from . import vr_input, vr_math, vr_scene
from . import vr_pointer_core as core
from . import log, warn

# metres of the room the pick reaches round the laser until it has hit something; then it goes by
# how far away that is (vr_pointer_core.pick_reach)
PICK_M = 0.006
# ... at most while a sketch tool places points: a snap reaches up to twice as far, and with PICK_M
# it pulled a point on one line of the sketch's grid onto the next (vr_grid draws them 1 cm apart)
DRAW_PICK_M = 0.004
# A laser held still sends no move (a move and a full pick of the scene every frame made VR
# stutter): still = its start moved less than STILL_M of the room and it turned less than
# STILL_DEG; it is sent anyway every REFRESH_S (the design may change under it) and before a
# button changes.
STILL_M = 0.0003
STILL_DEG = 0.05
REFRESH_S = 0.25
# A look that takes DEAR_S or more (a move with its picks; the quickest of the last three: a lattice of a
# million triangles took 28 ms) is made only as often as it costs a DEAR_PART of the time: the laser itself
# is drawn in every picture. A button's press, a release and a drag never wait.
DEAR_S = 0.015
DEAR_PART = 0.25
BUTTONS = ("left", "right")


# -- the camera node ---------------------------------------------------------------------------
def _is_perspective(node):
    from pivy import coin

    return node.isOfType(coin.SoPerspectiveCamera.getClassTypeId())


def _read_camera(node):
    """Every field of the camera node the pointer camera changes, as plain values."""
    values = {
        "position": tuple(node.position.getValue().getValue()),
        "orientation": tuple(node.orientation.getValue().getValue()),
        "nearDistance": float(node.nearDistance.getValue()),
        "farDistance": float(node.farDistance.getValue()),
        "focalDistance": float(node.focalDistance.getValue()),
    }
    if _is_perspective(node):
        values["heightAngle"] = float(node.heightAngle.getValue())
    else:
        values["height"] = float(node.height.getValue())
    return values


def _write_values(node, values):
    node.position.setValue(*values["position"])
    node.orientation.setValue(*values["orientation"])
    node.nearDistance.setValue(values["nearDistance"])
    node.farDistance.setValue(values["farDistance"])
    node.focalDistance.setValue(values["focalDistance"])
    if "heightAngle" in values:
        node.heightAngle.setValue(values["heightAngle"])
    if "height" in values:
        node.height.setValue(values["height"])


def _camera_values(camera):
    values = {
        "position": camera.position,
        "orientation": camera.orientation,
        "nearDistance": camera.near,
        "farDistance": camera.far,
        "focalDistance": camera.focal,
    }
    if camera.perspective:
        values["heightAngle"] = camera.height_angle()
    else:
        values["height"] = camera.height()
    return values


# The view whose light turn _light_rotation found last, and that SoRotation (held: ref()).
_LIGHT = {"view": None, "rotation": None}


def _light_rotation(view):
    """The SoRotation FreeCAD turns its fill light with: its rotation field is connected to the
    camera's orientation, so it changes with every camera swap and tells the design's root
    (src/Gui/View3DInventorViewer.cpp: lightRotation, the first child of the first
    SoTransformSeparator under the view's scene root; the same node for the view's life, only
    connected again when the camera's type changes). None when the scene is not laid out so
    (the swap then works as before). Looked up once per view."""
    if _LIGHT["view"] is view:
        return _LIGHT["rotation"]
    found = None
    try:
        from pivy import coin

        root = view.getSceneGraph()
        for i in range(root.getNumChildren() if root is not None else 0):
            child = root.getChild(i)
            if child.isOfType(coin.SoTransformSeparator.getClassTypeId()):
                if child.getNumChildren():
                    first = child.getChild(0)
                    if first.isOfType(coin.SoRotation.getClassTypeId()) and first.rotation.isConnected():
                        found = first
                break
    except Exception:
        found = None
    if found is not None:
        found.ref()  # (kept alive while it is kept here)
    old = _LIGHT["rotation"]
    _LIGHT["view"], _LIGHT["rotation"] = view, found
    if old is not None:
        try:
            old.unref()
        except Exception:
            pass
    return found


@contextlib.contextmanager
def swapped_camera(view, camera):
    """While the block runs, the view's camera node holds `camera` (a vr_pointer_core.Camera);
    afterwards it holds exactly what it held before, also when the block raised. Coin is not
    told of either change (notifications held), so nothing redraws for it: neither the camera's
    nor those of FreeCAD's light, which turns with the camera (_light_rotation; it reads the
    camera's own value again afterwards)."""
    node = view.getCameraNode()
    saved = _read_camera(node)
    light = _light_rotation(view)
    notify = node.enableNotify(False)
    light_notify = light.enableNotify(False) if light is not None else None
    try:
        _write_values(node, _camera_values(camera))
        yield node
    finally:
        try:
            _write_values(node, saved)
        finally:
            node.enableNotify(notify)
            if light is not None:
                light.enableNotify(light_notify)


# -- the real mouse, kept out while VR drags -----------------------------------------------------
class RealMouseGuard:
    """While a VR button is held in the 3D view, the real mouse is kept out of the view's
    drawing widget. A mouse resting on the desk still sends a move now and then: it reached
    FreeCAD between two VR events, seen with the desktop's camera, and moved the dragged
    arrow somewhere else or ended the drag. Only events sent while a VR pointer event is
    handled go through (pointer.in_event(): vr_pointer's own, and what their handlers send
    on); an event from the window system (spontaneous: the real mouse, also when an event
    loop runs inside a VR event's handling) never does.

    An application event filter, so it runs before the view's own filters and the handles'
    release watchers (application filters too); hold() puts it in front again on every VR
    event while a button is held. Qt hands the window system's mouse to the top-level window
    first and only then to the drawing widget, and application filters see both (the Move
    tool's release watcher ends a drag on a release anywhere): a real mouse event for the
    view's window is kept out too when it is over the view. Once no VR button is held it lets
    everything through and takes itself out (release(), also called when the button is let
    go or VR ends)."""

    KINDS = ("MouseMove", "MouseButtonPress", "MouseButtonRelease", "MouseButtonDblClick")

    def __init__(self):
        self.widget = None  # the view's drawing widget while guarded, else None
        self.window = None  # its top-level window (Qt's QWindow) while guarded, else None
        self.filter = None
        self.eaten = 0  # real mouse events kept out since the last hold began

    def hold(self, widget):
        """Keep the real mouse out of `widget` (again in front of filters put in since)."""
        try:
            from .compat import QtWidgets

            app = QtWidgets.QApplication.instance()
            if app is None or widget is None:
                return
            if self.filter is None:
                self.filter = _guard_filter(self)
            self.filter.guard = self  # (release() lets go of it)
            if self.widget is None:
                self.eaten = 0
            if self.widget is not widget:
                self.window = _window_of(widget)
            self.widget = widget
            app.installEventFilter(self.filter)
        except Exception as exc:
            warn("VR pointer: the real mouse cannot be kept out of the view: %s" % exc)

    def over(self, event):
        """True when the mouse event (for the view's window) is over the guarded view."""
        widget = self.widget
        if widget is None:
            return False
        pos = widget.mapFromGlobal(event.globalPosition().toPoint())
        return widget.rect().contains(pos)

    def _at_view(self, obj, event):
        """True when `event` goes to the guarded view: to its drawing widget, or to its window
        while over it."""
        if obj is self.widget:
            return True
        if obj is None or obj is not self.window:
            return False
        try:
            return bool(self.over(event))
        except Exception:
            return False

    def release(self):
        """Let the real mouse in again (safe to call when not holding). The filter lets go of
        this guard too (hold() gives it back): nothing of the filter's leads back here."""
        guarded, self.widget = self.widget, None
        self.window = None
        if self.filter is None:
            return
        try:
            from .compat import QtWidgets

            app = QtWidgets.QApplication.instance()
            if app is not None:
                app.removeEventFilter(self.filter)
        except Exception as exc:
            warn("VR pointer: %s" % exc)
        self.filter.guard = None
        if guarded is not None and self.eaten:
            from . import log

            log("VR pointer: the real mouse was kept out of the 3D view during the VR drag "
                "(%d events)" % self.eaten)
        self.eaten = 0

    def keeps_out(self, obj, event, kinds):
        """True when `event` for `obj` is the real mouse on the guarded view while a VR
        button is held (the filter then drops it)."""
        if self.widget is None or event.type() not in kinds:
            return False
        if not self._at_view(obj, event):
            return False
        if shared.in_event() and not event.spontaneous():
            return False  # sent by vr_pointer, or by what handles its event
        if not shared.vr_held():
            self.release()  # the VR button is up (VR ended): nothing to keep out any more
            return False
        self.eaten += 1
        return True


def _window_of(widget):
    """The top-level window (QWindow) Qt hands `widget`'s mouse events to first, or None."""
    try:
        return widget.window().windowHandle()
    except Exception:
        return None


_FILTER_CLASS = []  # the class of RealMouseGuard's Qt event filter, once made (_filter_class)
_KINDS = ()  # Qt's event kinds of RealMouseGuard.KINDS, read with it


def _filter_class():
    """The class of RealMouseGuard's Qt event filter: made the first time VR drags (Qt is
    imported only then) and kept here, one class for every guard. Each filter holds its guard
    as an attribute, which release() drops; the class itself uses no name of this function.
    (A class made per guard whose method used the guard that holds its filter was a loop of
    references PySide never frees: a guard and a Qt class kept for good per VR pointer,
    efficiency/qt-ui.md E8-01.) The event kinds are a value of this module, not of the class:
    read through a Qt object they cost a tenth of a microsecond more on every event."""
    global _KINDS
    if not _FILTER_CLASS:
        from .compat import QtCore

        _KINDS = tuple(getattr(QtCore.QEvent, name) for name in RealMouseGuard.KINDS)

        class Filter(QtCore.QObject):
            def __init__(self, guard):
                super().__init__()
                self.guard = guard  # (None once released: every event goes through)

            def eventFilter(self, obj, event):
                try:
                    guard = self.guard
                    return guard is not None and guard.keeps_out(obj, event, _KINDS)
                except Exception:
                    return False  # never an exception out of an event filter; let it through

        _FILTER_CLASS.append(Filter)
    return _FILTER_CLASS[0]


def _guard_filter(guard):
    """The Qt event filter of a RealMouseGuard (Qt is imported only when VR drags)."""
    return _filter_class()(guard)


def _qt_alive(obj):
    """True while the Qt object behind a wrapper exists (False without Qt: the unit tests'
    stand-ins are then asked for again each time, as before)."""
    try:
        shiboken6 = sys.modules.get("shiboken6")
        if shiboken6 is None:
            import shiboken6

        return bool(shiboken6.isValid(obj))
    except Exception:
        return False


def handle_grabbed():
    """True when the press just sent grabbed a drag handle: one of Fission's own that follows
    the mouse through the view's callbacks (a drag under way: handles3d.dragging(); Move's
    arrows, Revolve's angle disc, the primitives' handles) or a Coin dragger that became active
    at the press (a live handle's `dragger`, taskui.live_handles(): Extrude's arrow and angle
    disc, every dialog's distance arrow, Hole's point). (The viewer's event grabber is not
    seen from Python: it read None while Extrude's arrow was being dragged.) False when it
    cannot tell: the press then keeps a click's forgiveness. Never raises."""
    try:
        from . import handles3d

        if handles3d.dragging():
            return True
    except Exception:
        pass
    try:
        from . import taskui

        for handle in taskui.live_handles():
            dragger = getattr(handle, "dragger", None)
            try:
                if dragger is not None and bool(dragger.isActive.getValue()):
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


# -- the pointer -------------------------------------------------------------------------------
class Pointer:
    """One FreeCAD 3D view's mouse, driven by a laser in the design's millimetres."""

    _viewer = None  # the view's viewer, kept by widget()

    def __init__(self, view):
        self.view = view
        self.camera = None  # the pointer camera (vr_pointer_core.Camera) of the last event
        self.pixel = None  # the widget pixel the last event went to
        self.depth = None  # mm along the laser to the last hit
        self.hit = None  # the last hit point (mm), or None
        self.up = None  # the pointer camera's up (kept from event to event)
        self.held = []  # buttons down ("left", "right")
        self.frozen = None  # (camera, pixel) of the press while the laser holds still
        self.inside = False  # the view has had a move and no leave since
        self.busy = False  # an event is being handled (a VR frame inside it waits)
        self.blind = None  # why the last move found nothing without looking ("busy", "no view")
        self.sent = 0  # events sent (tests)
        self.camera_moved = False  # the last event's handlers changed the pointer camera
        self.guard = RealMouseGuard()  # the real mouse kept out while a button is held
        self.shift = False  # B held (vr_input.shift): every event carries Shift
        self.clicks = core.DoubleClick()  # which press makes a double click
        self.doubles = 0  # double clicks sent (tests)
        self.ray = None  # (origin mm, direction, pick mm) of the last move
        # (origin mm, direction) of the HAND's own aim this frame (hand_ray), or None: the drawn
        # laser's (the last move's). Click or drag is judged by it (vr_pointer_core.press_holds)
        self.hand = None
        # (time, origin, direction, on a handle) of the press that froze the laser: the hand's aim
        # then; on a handle: the press grabbed a drag handle (a drag from the start)
        self.pressed = None
        # what times a press (a click lasts at most vr_pointer_core.CLICK_S): the VR layer gives
        # it the VR frame's time (Layer.update), as everything else it times; tests a clock of
        # their own (no waiting in real time)
        self.clock = time.monotonic

    # -- what the view is like now ---------------------------------------------------------
    def widget(self):
        """The view's drawing widget (the one that gets the mouse), or None. The view's viewer
        is asked for once and kept while it exists (efficiency/memory.md E5-06: FreeCAD's
        view.graphicsView() makes its wrapper's bookkeeping again on every call, and FreeCAD
        1.1.4 keeps 144 bytes of it each time; this runs on every laser move over the view).
        The drawing widget is read from it each time (Qt's own call, nothing kept)."""
        try:
            viewer = self._viewer
            if viewer is None or not _qt_alive(viewer):
                viewer = self._viewer = self.view.graphicsView()
            return viewer.viewport()
        except Exception:
            self._viewer = None
            return None

    def viewport(self, widget=None):
        widget = widget if widget is not None else self.widget()
        if widget is None:
            return None
        size = self.view.getSize()
        return core.Viewport(
            size[0], size[1], widget.devicePixelRatioF() or 1.0, (widget.width(), widget.height())
        )

    def _camera(self, vp, origin, direction, pick_mm, depth, pixel):
        node = self.view.getCameraNode()
        kind = "perspective" if _is_perspective(node) else "orthographic"
        radius = float(self.view.getViewer().getPickRadius())
        aspect = float(node.aspectRatio.getValue())
        return core.camera_for(kind, origin, direction, pick_mm, radius, depth, vp, pixel, self.up, aspect)

    # -- the contract ------------------------------------------------------------------------
    def hand_ray(self, origin_mm, direction):
        """The hand's own aim this frame (the design's mm), given before move(): a press is judged
        click or drag by it, never by the drawn laser, which has weight and may still be catching
        up with a hand that stopped dead and pressed (vr_pointer_core.press_holds). The press
        itself lands where the drawn laser is. None (or never given): the drawn laser's."""
        if origin_mm is None or direction is None:
            self.hand = None
        else:
            self.hand = (tuple(float(c) for c in origin_mm), vr_math.normalized(direction))

    def move(self, origin_mm, direction, pick_mm):
        """The laser is now at origin_mm along direction (the design's mm); pick_mm: how far
        round it a pick reaches where it hits. Sends the view a mouse move. Answers how far
        along the laser (mm) it hits the design, or None."""
        gl = self.widget()
        vp = self.viewport(gl)
        if vp is None or self.busy:
            # (the layer's blind watch reads why the laser found nothing: Layer._watch_blind)
            self.blind = "busy" if self.busy else "no view"  # no-tr
            return None
        self.blind = None
        origin = tuple(float(c) for c in origin_mm)
        direction = vr_math.normalized(direction)
        depth = self.depth if self.depth is not None else core.default_depth(pick_mm)
        self.ray = (origin, direction, float(pick_mm))
        if self.frozen is not None:
            camera, pixel = self.frozen
            if self._holds(camera, vp, pixel, origin, direction, pick_mm, depth):
                self._send(gl, camera, pixel, self._mouse_event("move"))
                return self.depth if self.hit is not None else None
            self.frozen = None  # the hand really moved: the drag starts (where the drawn laser is)
        pixel = core.next_pixel(self.camera, vp, origin, direction, depth, held=bool(self.held))
        camera = self._camera(vp, origin, direction, pick_mm, depth, pixel)

        def refit(point):
            """The pick found the hit: a camera sized for that distance when it is far off."""
            hit = None
            if point is not None:
                along = vr_math.dot(vr_math.sub(point, origin), direction)
                hit = along if 0.0 < along < math.inf else None  # (an endless one: every later frame failed)
            self.hit = point if hit is not None else None
            if hit is None:
                return None
            self.depth = hit
            if abs(hit - depth) <= 0.25 * depth:
                return None
            return self._camera(vp, origin, direction, pick_mm, hit, pixel)

        camera = self._send(gl, camera, pixel, self._mouse_event("move"), refit=refit)
        self.camera, self.pixel = camera, pixel
        self.up = core.carry_up(self.up, direction)
        self.inside = True
        return self.depth if self.hit is not None else None

    def _holds(self, camera, vp, pixel, origin, direction, pick_mm, depth):
        """True while the press stays where it went (frozen): the hand's own aim (hand_ray; else
        the drawn laser, origin / direction) has not left it, vr_pointer_core.press_holds."""
        hand_origin, hand_direction = self.hand if self.hand is not None else (origin, direction)
        when, start, start_direction, on_handle = self.pressed or (self.clock(), None, None, False)
        return core.press_holds(camera, vp, pixel, start, start_direction, hand_origin, hand_direction, pick_mm,
                                depth, self.clock() - when, on_handle)

    def button(self, name, down):
        """Mouse button `name` ("left" or "right") goes down / up where the laser last was."""
        if name not in BUTTONS:
            raise ValueError("no mouse button %r" % name)  # no-tr
        if not down:
            if name not in self.held:
                return
            # let go first (whatever happens to the view): nothing stays held for the others
            self.held.remove(name)
            shared.set_held(self._qt_held())
            camera, pixel = self.frozen or (self.camera, self.pixel)
            if not self.held:
                self.frozen = None
                self.pressed = None
            try:
                gl = self.widget()
                if gl is not None and camera is not None:
                    self._send(gl, camera, pixel, self._mouse_event("release", name))
            finally:
                if not self.held:
                    self.guard.release()  # the real mouse gets in again
            return
        gl = self.widget()
        if gl is None or self.camera is None or name in self.held:
            return
        if name == "left" and not self.busy:
            # bodies that still show their old picture while a preview is computed: the press finds the new ones. (The
            # click's own filter does the same, but with the pointer's camera in the view: held_picture.py)
            held = sys.modules.get(__package__ + ".held_picture")
            if held is not None:
                held.finish_now()
        if not self.held:
            self.frozen = (self.camera, self.pixel)  # a click lands where it was pressed (the drawn laser)
            aim = self.hand if self.hand is not None else (self.ray[:2] if self.ray is not None else None)
            self.pressed = (self.clock(), aim[0], aim[1], False) if aim is not None else None
        camera, pixel = self.frozen or (self.camera, self.pixel)
        double = self._double(gl, name, camera, pixel)
        self.held.append(name)
        shared.set_held(self._qt_held())
        self.guard.hold(gl)  # from the press on, the real mouse stays out of the view
        if double:
            self.doubles += 1
        # (Qt's own way: the second press of a double click comes as the double-click event)
        self._send(gl, camera, pixel, self._mouse_event("double" if double else "press", name))
        pressed = self.pressed
        if pressed is not None and not pressed[3] and handle_grabbed():
            # the press took a drag handle: a slow, precise drag moves it at once (it is not a
            # trigger pull's jerk to forgive: vr_pointer_core.click_still)
            self.pressed = pressed[:3] + (True,)

    def _double(self, gl, name, camera, pixel):
        """True when this press of `name` (going to `pixel` with `camera`) is the second press of a
        double click: within Qt's double-click time (by the pointer's clock) and DOUBLE_PX of the
        first press, as the first press's camera sees the drawn laser now; or with the hand's own
        aim still where it was at the first press (vr_pointer_core.hand_still: a shaky hand)."""
        vp = self.viewport(gl)
        ray = self.ray
        depth = self.depth if self.depth is not None else (core.default_depth(ray[2]) if ray else None)
        aim = self.hand if self.hand is not None else (ray[:2] if ray is not None else None)
        pick_mm = ray[2] if ray is not None else 0.0

        def near(first):
            first_camera, first_pixel, first_aim = first
            if vp is not None and ray is not None and first_camera is not None and core.within_slop(
                    first_camera, vp, first_pixel, ray[0], ray[1], depth, core.DOUBLE_PX):
                return True
            return aim is not None and core.hand_still(first_aim, aim[0], aim[1], pick_mm)

        return self.clicks.press(self.clock(), name, _double_click_s(), (camera, pixel, aim), near)

    def wheel(self, steps):
        """Mouse wheel steps where the laser is (+: away from you, as a wheel turned forward)."""
        gl = self.widget()
        if gl is None or self.camera is None or not steps:
            return
        self._send(gl, self.camera, self.pixel, self._mouse_event("wheel", steps=int(steps)))

    def leave(self):
        """The laser left the 3D scene: buttons still held are let go there, the view is told
        the mouse left it, and nothing stays lit under the gone pointer."""
        try:
            for name in list(self.held):
                self.button(name, False)
        finally:
            self.held = []
            self.frozen = None
            self.pressed = None
            self.clicks.reset()  # (a press after the laser comes back is a single click)
            shared.set_held(None)
            shared.note_recent(None, None)  # the handles look at the real mouse again
            self.guard.release()
        if not self.inside:
            return
        self.inside = False
        try:
            from .compat import QtCore, QtWidgets

            gl = self.widget()
            if gl is not None:
                QtWidgets.QApplication.sendEvent(gl, QtCore.QEvent(QtCore.QEvent.Leave))
        finally:
            import FreeCADGui as Gui

            Gui.Selection.clearPreselection()

    # -- sending ----------------------------------------------------------------------------
    def _qt_held(self):
        from .compat import QtCore

        flags = QtCore.Qt.NoButton
        for name in self.held:
            flags = flags | _qt_button(name)
        return flags if self.held else None

    def _mouse_event(self, kind, name=None, steps=0):
        """A function (local QPointF, global QPointF) -> the Qt event to send."""
        from .compat import QtCore, QtGui

        held = QtCore.Qt.NoButton
        for other in self.held:
            held = held | _qt_button(other)
        modifiers = shared.modifiers()  # (the keyboard's, and VR's left trigger held as Shift)
        if self.shift:
            modifiers = modifiers | QtCore.Qt.ShiftModifier  # B held (Luca: Shift-click adds)

        def make(local, global_pos):
            if kind == "move":
                return QtGui.QMouseEvent(
                    QtCore.QEvent.MouseMove, local, global_pos, QtCore.Qt.NoButton, held, modifiers
                )
            if kind == "press":
                return QtGui.QMouseEvent(
                    QtCore.QEvent.MouseButtonPress, local, global_pos, _qt_button(name), held, modifiers
                )
            if kind == "release":
                return QtGui.QMouseEvent(
                    QtCore.QEvent.MouseButtonRelease, local, global_pos, _qt_button(name), held, modifiers
                )
            if kind == "double":
                return QtGui.QMouseEvent(
                    QtCore.QEvent.MouseButtonDblClick, local, global_pos, _qt_button(name), held, modifiers
                )
            return QtGui.QWheelEvent(
                local,
                global_pos,
                QtCore.QPoint(0, 0),
                QtCore.QPoint(0, 120 * steps),
                held,
                modifiers,
                QtCore.Qt.NoScrollPhase,
                False,
            )

        return make

    def _pick(self, coin_pixel):
        """The nearest point of anything drawn in the view (the design, a drag handle, a
        sketch's grid) on Coin pixel's ray with the camera in place now, or None. (FreeCAD's
        getObjectInfo answers only for the design's own objects: the laser went through the
        handles.)"""
        from pivy import coin

        viewer = self.view.getViewer()
        manager = viewer.getSoRenderManager()
        action = coin.SoRayPickAction(manager.getViewportRegion())
        action.setPoint(coin.SbVec2s(int(coin_pixel[0]), int(coin_pixel[1])))
        action.setRadius(float(viewer.getPickRadius()))
        action.apply(manager.getSceneGraph())
        picked = action.getPickedPoint()
        if picked is None:
            return None
        return tuple(float(c) for c in picked.getPoint().getValue())

    def _send(self, gl, camera, pixel, make, refit=None):
        """Send one event at widget `pixel` with the view's camera swapped for `camera`.
        refit(point): called with the nearest point the view picks there first (None: nothing);
        may answer a better camera for the same pixel. Returns the camera used."""
        from .compat import QtCore, QtWidgets

        if self.busy:
            return camera
        self.busy = True
        try:
            # (in VR the handles FreeCAD picks are at the size the headset drew them: vr_scene)
            with vr_scene.picking(self.view, self.ray), swapped_camera(self.view, camera) as node:
                if refit is not None:
                    vp = self.viewport(gl)
                    better = refit(self._pick(vp.coin(*pixel)))
                    if better is not None:
                        camera = better
                        _write_values(node, _camera_values(camera))
                local = QtCore.QPointF(float(pixel[0]), float(pixel[1]))
                global_point = gl.mapToGlobal(QtCore.QPoint(int(pixel[0]), int(pixel[1])))
                event = make(local, QtCore.QPointF(global_point))
                before = _read_camera(node)
                spot = functools.partial(swapped_camera, self.view, camera)
                # the handles that look at the mouse on their own timer (Coin's arrows: lit
                # under it, grabbed at its scale) look at this event until the next one
                shared.note_recent(self.view, (QtCore.QPoint(global_point), spot))
                with shared.at(global_point, spot):
                    QtWidgets.QApplication.sendEvent(gl, event)
                    if event.type() == QtCore.QEvent.Wheel:
                        _wheel_up(gl, event)
                self.sent += 1
                self.camera_moved = _read_camera(node) != before
        finally:
            self.busy = False
            if self.held:
                # in front again of filters the event's handlers put in (a handle's release
                # watcher): the real mouse must not reach them either
                self.guard.hold(gl)
        return camera


def _wheel_up(widget, event):
    """A wheel event nobody took goes on to the parent widgets, as Qt does for a real wheel.
    Qt 6 does not pass a sent (not spontaneous) wheel event on, and FreeCAD's 3D view reads
    the wheel on the parent of its drawing widget (Quarter's QuarterWidget)."""
    from .compat import QtGui, QtWidgets

    pos = event.position()
    while not event.isAccepted() and not widget.isWindow():
        parent = widget.parentWidget()
        if parent is None:
            return
        pos = pos + widget.pos()
        widget = parent
        event = QtGui.QWheelEvent(
            pos,
            event.globalPosition(),
            event.pixelDelta(),
            event.angleDelta(),
            event.buttons(),
            event.modifiers(),
            event.phase(),
            event.inverted(),
        )
        QtWidgets.QApplication.sendEvent(widget, event)


def _qt_button(name):
    from .compat import QtCore

    return QtCore.Qt.LeftButton if name == "left" else QtCore.Qt.RightButton


def _placing_points():
    """True while a sketch tool that draws waits for a point (not for a curve to pick)."""
    sketch_mode = sys.modules.get(__package__ + ".sketch_mode")
    session = sketch_mode.current() if sketch_mode is not None else None
    if session is None:
        return False
    try:
        from . import sketch_draw

        tool = sketch_draw.current_tool()
        if tool is None:
            return bool(session.infer.tool_on)  # (FreeCAD's own drawing tools)
        drawing = (".sketch_draw_tools", ".sketch3d_ui")  # (3D Line, 3D Spline, 3-Point Arc in space)
        kinds = type(tool).__mro__
        if any(k.__name__ == "Pick3D" for k in kinds):  # (it picks 3D curves, it draws nothing)
            return False
        return any(k.__module__.endswith(drawing) for k in kinds) and tool.step not in tool.pick_steps
    except Exception:
        return False


def _double_click_s():
    """Qt's double-click time in seconds (the system's; 0.4 when Qt does not say)."""
    try:
        from .compat import QtWidgets

        if QtWidgets.QApplication.instance() is None:
            return 0.4
        ms = QtWidgets.QApplication.doubleClickInterval()
        return ms / 1000.0 if ms and ms > 0 else 0.4
    except Exception:
        return 0.4


def open_popup():
    """The pop-up window open now (a QMenu, Fission's marking menu, a drop-down list), or None.
    Qt's activePopupWidget(), else an open pop-up that is off the screen: Qt 6.8 lists only the
    pop-ups whose window is on a screen, and in Quest mode none is (WA_DontShowOnScreen:
    quest_mode). A second A there never found the marking menu open, so each opened one more
    (Luca's Quest, 0.1.0-beta.4.5.2: a fan of a dozen). Never raises."""
    try:
        from .compat import QtWidgets

        if QtWidgets.QApplication.instance() is None:
            return None
        return QtWidgets.QApplication.activePopupWidget() or _off_screen_popup()
    except Exception:
        return None


def _off_screen_popup():
    """The newest visible off-screen pop-up window (WA_DontShowOnScreen), or None: one no other
    open pop-up came from (a submenu's menu, the menu under it), the last Qt lists of those."""
    from .compat import QtCore, QtWidgets

    found = []
    for widget in QtWidgets.QApplication.topLevelWidgets():
        try:
            if (widget.isWindow() and widget.windowType() == QtCore.Qt.Popup and widget.isVisible()
                    and widget.testAttribute(QtCore.Qt.WA_DontShowOnScreen)):
                found.append(widget)
        except RuntimeError:
            continue  # (deleted meanwhile)
    if not found:
        return None

    def came_from(child, widget):  # (isAncestorOf stops at a window's edge: a submenu is a window)
        parent, seen = child.parentWidget(), 0
        while parent is not None and seen < 50:
            if parent is widget:
                return True
            parent, seen = parent.parentWidget(), seen + 1
        return False

    top = [w for w in found if not any(o is not w and came_from(o, w) for o in found)]
    return (top or found)[-1]


BLIND_S = 2.0  # seconds of a laser on the design that finds nothing before it is said
BLIND_WHY = {
    "busy": "the 3D view is still handling a click: something it opened waits",  # no-tr
    "no view": "the pointer lost the 3D view's drawing widget",  # no-tr
    None: "the view's pick finds nothing there",  # no-tr
}


_BOX = {"key": None, "box": None, "left": None}  # the last box worked out, for (design, its change count); what is left
WAIT = "wait"  # _design_box(): not known yet
BOX_STEP, BOX_COST = 120, 20  # so many objects are looked at in one picture, one whose box is measured counting for 20


def _design_box():
    """(xmin, ymin, zmin, xmax, ymax, zmax) of the shown solids of the active design, or None.
    Worked out again only after the design changed (doc_epoch), a little in each picture, WAIT until it is done: a
    design of thousands of steps took 50 ms, a jerk in the headset after every change."""
    import FreeCAD as App

    doc = App.ActiveDocument
    if doc is None:
        return None
    try:
        from . import doc_epoch

        key = (doc.Name, doc_epoch.value()) if doc_epoch.installed() else None
    except Exception:
        key = None
    if key is None or _BOX["key"] != key:
        _BOX.update(key=key, box=None, left=iter(doc.Objects))
    room = BOX_STEP
    while _BOX["left"] is not None:
        if room <= 0 and key is not None:
            return WAIT
        obj = next(_BOX["left"], None)
        if obj is None:
            _BOX["left"] = None
            break
        this = _shown_box(obj)
        room -= 1 if this is None else BOX_COST
        box = _BOX["box"]
        if this is not None:
            _BOX["box"] = this if box is None else tuple(min(box[i], this[i]) for i in range(3)) + tuple(
                max(box[i], this[i]) for i in range(3, 6))
    return _BOX["box"]


def _shown_box(obj):
    """The box of an object's solids as _design_box gives it, None when it has none or is hidden."""
    try:
        shape = getattr(obj, "Shape", None)
        if shape is None or not getattr(getattr(obj, "ViewObject", None), "Visibility", False):
            return None
        if shape.isNull() or not shape.Solids:
            return None
        b = shape.BoundBox
        return (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)
    except Exception:
        return None


def plane_square_mm(view, origin, direction):
    """How far along the laser (mm) Create Sketch's lit plane square is, or None: the squares are
    never picked (they are drawn over the design), so the laser went on through them."""
    module = sys.modules.get("%s.sketch_ui" % __package__)
    if module is None:
        return None
    for picker in list(module.PlanePicker.LIVE):
        role = picker.plane_lit() if _same_view(picker.view, view) else None
        if role is None:
            continue
        base, normal, _u, _v = picker._frame(role)
        return vr_math.ray_plane(origin, direction, tuple(base), tuple(normal))
    return None


def blind_report(pointer, popup=None):
    """What the app is doing while the laser finds nothing (one line for the log): the windows
    that wait (a modal dialog, a pop-up, other windows shown), the keyboard's widget, what is
    in edit, and, while a click is still being handled, the Python stack under it."""
    parts = []
    try:
        from .compat import QtWidgets

        app = QtWidgets.QApplication.instance()
        if app is not None:
            modal = app.activeModalWidget()
            parts.append("modal: %s" % (_widget_name(modal) if modal is not None else "none"))  # no-tr
            try:
                open_one = (popup or open_popup)()
            except Exception:
                open_one = None
            parts.append("pop-up: %s" % (_widget_name(open_one) if open_one is not None else "none"))  # no-tr
            main = None
            try:
                import FreeCADGui as Gui

                main = Gui.getMainWindow()
            except Exception:
                pass
            shown = [_widget_name(w) for w in app.topLevelWidgets()
                     if w is not main and w.isVisible() and not w.objectName().startswith("Fission180VR")]
            parts.append("windows: %s" % (", ".join(shown[:8]) or "none"))  # no-tr
            focus = app.focusWidget()
            parts.append("keyboard: %s" % (_widget_name(focus) if focus is not None else "none"))  # no-tr
    except Exception as exc:
        parts.append("windows: %s" % exc)  # no-tr
    try:
        import FreeCADGui as Gui

        gdoc = Gui.ActiveDocument
        edit = gdoc.getInEdit() if gdoc is not None else None
        parts.append("in edit: %s" % (getattr(getattr(edit, "Object", None), "Name", None) or "nothing"))  # no-tr
    except Exception:
        pass
    if pointer is not None and getattr(pointer, "busy", False):
        import traceback

        frames = traceback.extract_stack(limit=14)[:-3]
        parts.append("under the click: %s" % " < ".join(  # no-tr
            "%s:%d %s" % (f.filename.rsplit("/", 1)[-1], f.lineno, f.name) for f in reversed(frames)))
    return "; ".join(parts)


def _widget_name(widget):
    try:
        title = widget.windowTitle() if widget.isWindow() else ""
        return "%s%s%s" % (type(widget).__name__, " " + widget.objectName() if widget.objectName() else "",
                           " '%s'" % title if title else "")
    except Exception:
        return "?"


def _same_view(a, b):
    """True when a and b are the same 3D view (FreeCAD may hand out a new Python wrapper of a
    view each time it is asked: equal, not the same object)."""
    if a is b:
        return True
    if a is None or b is None:
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


# -- the VR app's layer ------------------------------------------------------------------------
class Layer:
    """The VR app's pointer layer (contract C4): acts only while no panel has the laser."""

    name = "pointer"

    def __init__(self, make_pointer=None, popup=None, design_box=None, square=None):
        self._make = make_pointer or Pointer
        self._popup = popup or open_popup  # () -> the pop-up window open now, or None
        self._design_box = design_box or _design_box  # () -> the shown design's box (mm), or None
        self._square = square or plane_square_mm  # (view, origin, direction) -> mm to a lit plane square
        self._held_by = {"panel": None, "since": None, "told": False}  # _watch_panel
        self._blind = {"since": None, "told": False, "box": None, "box_at": None}
        self.pointer = None
        self.view = None
        self.inside = False  # the pointer has moved in the view and not left it since
        self.held = set()  # the buttons this layer pressed ("left", "right")
        self._zoom = None  # (target scale, scale it was set to) while the stick zooms
        self._error = None
        self._hit_m = None  # how far away (metres) the laser last hit the design (the pick's reach)
        self._sent = None  # (origin mm, direction, pick mm, time, hit mm) of the last move sent
        self.timer = time.perf_counter
        self._costs = collections.deque(maxlen=3)  # seconds the last moves took
        self._trail = collections.deque()  # (time, origin mm, direction, pick mm) in the view
        self._now = 0.0  # the VR frame's time (the pointer's clock: _frame_time)
        self._carry = {"world": None, "time": None, "at": None}  # _carried
        self._shift = False  # this frame's events carry Shift (B held: vr_input.shift)

    def _frame_time(self):
        return self._now

    def dragging(self):
        """True while a pointer button is held in the 3D scene."""
        return bool(self.held)

    def update(self, ctx):
        try:
            self._update(ctx)
        except Exception as exc:
            text = "VR pointer: %s" % exc  # no-tr
            if text != self._error:  # once, not once a frame
                self._error = text
                warn(text)
            try:
                self._let_go()
            except Exception:
                pass
            # made again next frame: what it remembers may be what failed, and then every frame
            # after it failed too (no snap cursor, the laser through everything, until VR ended)
            broken, self.pointer = self.pointer, None
            try:
                broken.guard.release()
            except Exception:
                pass  # (no pointer yet, or a test's without a guard)

    def close(self):
        """VR ends: no button stays held in the 3D view."""
        try:
            self._let_go()
        except Exception as exc:
            warn("VR pointer: closing: %s" % exc)
        finally:
            shared.set_held(None)
            shared.note_recent(None, None)
            shared.forget_last()
            guard = getattr(self.pointer, "guard", None)
            if guard is not None:
                try:
                    guard.release()  # the real mouse gets in again, whatever failed above
                except Exception as exc:
                    warn("VR pointer: closing: %s" % exc)
        self.pointer = None
        self.view = None

    def _update(self, ctx):
        laser = ctx.laser
        view = ctx.view
        if not _same_view(view, self.view):
            self._let_go()
            shared.forget_last()
            self.pointer = None
            self.view = view
        no_ray = laser is None or getattr(laser, "origin", None) is None or getattr(laser, "direction", None) is None
        if no_ray or laser.claimed is not None or view is None:
            if not no_ray and view is not None:
                self._back_where_it_rested()  # (onto a panel)
                self._watch_panel(ctx, laser)
            elif not no_ray and laser.claimed is None:
                # a flat page is in front (vr_home), the laser beside its screen: a press there closes an open menu
                right = ctx.frame.hands[1]
                if right.pressed("trigger") or right.pressed(vr_input.RIGHT_CLICK):
                    self._close_popup()
            self._let_go()
            self._zoom = None
            return
        self._held_by["panel"] = None
        if self.pointer is None:
            self.pointer = self._make(view)
            self.pointer.clock = self._frame_time
        world = ctx.world
        mm_per_m = world.mm_per_m()
        origin = world.to_design(laser.origin)
        direction = world.dir_to_design(laser.direction)
        reach_m = core.pick_reach(self._hit_m, PICK_M)
        placing = _placing_points()
        pick_mm = (min(reach_m, DRAW_PICK_M) if placing else reach_m) * mm_per_m
        right = ctx.frame.hands[1]
        self._hand_ray(world, right)
        changes = []  # (button, down) to send this frame
        for control, button in (("trigger", "left"), (vr_input.RIGHT_CLICK, "right")):
            if right.pressed(control) and button not in self.held:
                changes.append((button, True))
            elif not right.down(control) and button in self.held:
                changes.append((button, False))
        if any(down for _button, down in changes) and self._close_popup():
            # a click outside an open pop-up only closes it, as with a real mouse: the 3D view
            # gets neither the press nor (the button never held here) its release
            changes = [(button, down) for button, down in changes if not down]
        now = float(getattr(ctx.frame, "time", 0.0) or 0.0)
        self._now = now
        self._shift = vr_input.shift(right, self._shift, bool(self.held))
        self.pointer.shift = self._shift
        self._remember(now, origin, direction, pick_mm, mm_per_m)
        if self._carried(world, laser, now) and not (changes or self.held or placing):
            self._hold_look(ctx, right, laser)
            return
        if changes or not (self._still(origin, direction, pick_mm, mm_per_m, now) or self._too_soon(now)):
            began = self.timer()
            hit_mm = self.pointer.move(origin, direction, pick_mm)
            self._costs.append(self.timer() - began)
            square_mm = self._square(view, origin, direction)
            if square_mm is not None:
                hit_mm = square_mm  # (a click takes the lit square: the laser ends on it)
            self._sent = (origin, direction, pick_mm, now, hit_mm)
        else:
            hit_mm = self._sent[4]  # held still: the last hit stands
        self.inside = True
        self._watch_blind(now, origin, direction, hit_mm)
        hit_m = hit_mm / mm_per_m if hit_mm is not None else None
        if hit_m is not None:
            laser.distance = self._hit_m = hit_m
        for button, down in changes:
            if down:
                self.held.add(button)
            else:
                self.held.discard(button)
            self.pointer.button(button, down)
        self._stick_zoom(ctx, right, laser, hit_m)

    def _carried(self, world, laser, now):
        """The design is on its way (held by the grips, turned, zoomed) at more than a resting hand's pace, or was
        a moment ago: nobody points at anything then, and a look through a big design in every picture is what made
        it stutter. Not before the first look."""
        carry = self._carry
        before, then = carry["world"], carry["time"]
        carry["time"] = now
        if before is None or before.state() != world.state():
            carry["world"] = world.copy()
        if self._sent is None or not self.inside:
            carry["at"] = None
            return False
        if before is not None and 0.0 < now - then < 1.0:
            reach = self._hit_m if self._hit_m is not None else 1.0
            point = vr_math.add(laser.origin, vr_math.mul(laser.direction, reach))
            if core.carried(before, world, point, now - then):
                carry["at"] = now
        return carry["at"] is not None and 0.0 <= now - carry["at"] < core.CARRY_S

    def _hold_look(self, ctx, right, laser):
        """A picture without a look: the laser is as long as at the last one."""
        self._blind["since"] = None
        hit_m = self._hit_m if self._sent[4] is not None else None
        if hit_m is not None:
            laser.distance = hit_m
        self._stick_zoom(ctx, right, laser, hit_m)

    def _watch_blind(self, now, origin, direction, hit_mm):
        """The laser aimed at the design but hitting nothing for BLIND_S: said once, with what
        the app is doing (Luca on the Quest, 2026-12-21: after a click in a sketch on a big
        cylinder's top face "the pointer was going straight through" the faces and the plane
        squares; not seen on a PC). A pointer that lost its view is made again."""
        watch = self._blind
        reason = getattr(self.pointer, "blind", None)
        if hit_mm is not None:
            if watch["told"]:
                log("VR pointer: the laser hits the design again")
            watch["since"], watch["told"] = None, False
            return
        if reason is None and not self._aimed_at_design(now, origin, direction):
            watch["since"] = None  # aimed beside the design: nothing to hit is right
            return
        if watch["since"] is None:
            watch["since"] = now
            return
        if watch["told"] or not 0.0 <= now - watch["since"] >= BLIND_S:
            return
        watch["told"] = True
        warn("VR pointer: the laser has found nothing on the design for %.0f s (%s): %s" % (
            now - watch["since"], BLIND_WHY.get(reason, BLIND_WHY[None]), blind_report(self.pointer, self._popup)))
        if reason == "no view":
            self.pointer = None  # (made again for the view next frame)

    def _watch_panel(self, ctx, laser):
        """A panel has had the laser for BLIND_S while the design begins nearer along it: one line
        in the log with which panel (the blind watch does not run then). No warning: a dialog
        held inside a big solid is drawn over it and used just like that."""
        watch, name = self._held_by, getattr(laser, "panel", None) or laser.claimed
        now = float(getattr(ctx.frame, "time", 0.0) or 0.0)
        if watch["panel"] != name:
            watch.update(panel=name, since=now, told=False)
            return
        if watch["told"] or not 0.0 <= now - watch["since"] >= BLIND_S:
            return
        origin, direction = ctx.world.to_design(laser.origin), ctx.world.dir_to_design(laser.direction)
        reach = float(laser.distance) * ctx.world.mm_per_m()
        watch["since"] = now  # (looked at every BLIND_S, not every frame)
        if self._aimed_at_design(now, origin, direction, reach):
            watch["told"] = True
            log("VR pointer: the panel '%s', %.2f m away, has had the laser for %.0f s in front of or inside the "
                "design: %s" % (name, laser.distance, BLIND_S, blind_report(self.pointer, self._popup)))

    def _aimed_at_design(self, now, origin, direction, reach=None):
        """True when the laser's line goes through the shown design's box, within `reach` mm (read at most once a
        second: only while the laser finds nothing)."""
        watch = self._blind
        if watch["box_at"] is None or not 0.0 <= now - watch["box_at"] < 1.0:
            try:
                box = self._design_box()
            except Exception:
                box = None
            if box is not WAIT:  # (else the one before goes on, and it is asked again in the next picture)
                watch["box"], watch["box_at"] = box, now
        box = watch["box"]
        return box is not None and core.ray_meets_box(origin, direction, box, reach)

    def _hand_ray(self, world, right):
        """The pointer gets the hand's own aim this frame (the right aim pose, not the drawn
        laser), in the design's mm: it judges click or drag by it (Pointer.hand_ray). A pointer
        without hand_ray judges by the drawn laser."""
        give = getattr(self.pointer, "hand_ray", None)
        if give is None:
            return
        aim = getattr(right, "aim", None)
        if aim is None:
            give(None, None)
        else:
            give(world.to_design(aim[0]), world.dir_to_design(vr_math.forward(aim[1])))

    def _remember(self, now, origin, direction, pick_mm, mm_per_m):
        """The laser in the view this frame, for _back_where_it_rested (the last TRAIL_S)."""
        self._mm_per_m = mm_per_m
        trail = self._trail
        trail.append((now, origin, direction, pick_mm))
        while trail and not 0.0 <= now - trail[0][0] <= core.TRAIL_S:
            trail.popleft()

    def _back_where_it_rested(self):
        """The laser left the view for a panel: when it swept there quickly, the view gets one
        more move, back where it rested (no button held: a drag ends where it was let go)."""
        trail, self._trail = self._trail, collections.deque()
        if not self.inside or self.held or self.pointer is None or len(trail) < 2:
            return
        rest = core.rest_sample(list(trail), mm_per_m=getattr(self, "_mm_per_m", 1000.0))
        if rest is None or rest is trail[-1]:
            return
        _time, origin, direction, pick_mm = rest
        self.pointer.move(origin, direction, pick_mm)
        self._sent = None

    def _close_popup(self):
        """A press is about to go to the 3D view: an open pop-up window (a menu) is closed
        instead. True when there was one (the press then goes no further, even when the
        pop-up would not close: one log line)."""
        try:
            popup = self._popup()
        except Exception:
            return False
        if popup is None:
            return False
        clicks = getattr(self.pointer, "clicks", None)
        if clicks is not None:
            # (this press stands between the one before it and the next: those two are no double
            # click. A pressed three times quickly opened the menu, closed it, and then nothing)
            clicks.reset()
        try:
            popup.close()
        except Exception as exc:
            text = "VR pointer: closing the open menu: %s" % exc  # no-tr
            if text != self._error:
                self._error = text
                warn(text)
        return True

    def _still(self, origin, direction, pick_mm, mm_per_m, now):
        """True when the laser (in the design's mm) is where the last move sent put it, near
        enough, and that move is less than REFRESH_S old."""
        sent = self._sent
        if sent is None or not self.inside:
            return False
        last_origin, last_direction, last_pick, last_time, _hit = sent
        if not 0.0 <= now - last_time < REFRESH_S:
            return False
        if not last_pick / 3.0 < pick_mm < last_pick * 3.0:
            return False  # (a reach a little off, once the first hit said how far away it is, waits)
        if vr_math.length(vr_math.sub(origin, last_origin)) > STILL_M * mm_per_m:
            return False
        return vr_math.dot(direction, last_direction) >= math.cos(math.radians(STILL_DEG))

    def _too_soon(self, now):
        """True while the last look, a dear one, has not been paid for yet (DEAR_S)."""
        if self._sent is None or not self.inside or self.held or len(self._costs) < 3:
            return False
        cost = min(self._costs)
        return cost >= DEAR_S and 0.0 <= now - self._sent[3] < min(cost / DEAR_PART, REFRESH_S)

    def _stick_zoom(self, ctx, right, laser, hit_m):
        """The right stick zooms the VR world about the laser's hit (1 m along it with no hit).
        The wanted scale builds up from where the tilt started, so the snap to exactly 1:1
        holds near true size and lets go past it, as with the grips."""
        world = ctx.world
        factor = core.zoom_factor(right.stick[1], ctx.frame.dt)
        if factor is None:
            self._zoom = None
            return
        target, applied = self._zoom if self._zoom is not None else (world.scale, world.scale)
        if abs(world.scale - applied) > 1e-12:
            target = world.scale  # the grips zoomed it meanwhile: carry on from there
        target *= factor
        reach = hit_m if hit_m is not None else 1.0
        point = vr_math.add(laser.origin, vr_math.mul(laser.direction, reach))
        vr_math.zoom_about(world, point, target / world.scale)
        target = min(max(target, vr_math.WorldGrab.MIN_SCALE), vr_math.WorldGrab.MAX_SCALE)
        self._zoom = (target, world.scale)

    def _let_go(self):
        pointer = self.pointer
        held, self.held = self.held, set()
        inside, self.inside = self.inside, False
        self._sent = None
        self._trail.clear()
        if pointer is None:
            return
        for button in BUTTONS:
            if button in held:
                pointer.button(button, False)
        if inside:
            pointer.leave()


def layer(ctx):
    """The pointer's layer, for vr_view (it loads every VR module by its layer(ctx), contract C4)."""
    return Layer()
