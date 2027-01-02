# SPDX-License-Identifier: LGPL-2.1-or-later
"""Box, Cylinder, Sphere and Torus (SOLID > CREATE) with Fusion's way of placing them.

1. Pick a plane: the origin planes show as big squares (click one), or click a flat face
   of the part. A plane or flat face selected before the command is taken at once.
2. Place it with the mouse on that plane (the mouse ray meets the plane; a blue outline
   follows the mouse): the Box takes two corner clicks, Cylinder / Torus / Coil the
   centre and then a point on the circle, Sphere the centre.
3. The part appears with blue handles: drag the height arrow (Box, Cylinder), the size
   arrows, or type exact values in the dialog. Dragging into the part switches the
   operation to Cut, like Fusion, unless you picked one yourself. Operation Join / Cut /
   Intersect / New Body / New Component; a Join that touches nothing is a New Body.
4. Bodies to Cut (Join, Intersect) lists every body the shape passes through (a Join: also
   those it touches), following the drag: click the row, then a body, to leave it out or
   take it back (bodies_row_ui.py; the document side is primitive_bodies.py).

OK keeps it (one undo step), Cancel or Esc removes it, Enter is OK. Problems are said in
the dialog, which then stays open. Double-click the step in the timeline to edit it.

The dialog base (PlacedPanel), the placing tool (Placer) and the drag handle
(LinearHandle) are shared with the Coil dialog (coil_ui.py).
"""

import math
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, drag_guard, extrude_finish, handle_look, handles3d, log
from . import design_units
from . import bodies_row_ui, extrude_bodies, primitive_bodies
from . import extrude_bodies_core as bodies_core
from . import preview
from . import proposed_operation
from . import primitives
from . import profile_pick, taskui, ui_icon_path, value_limits, warn
from .compat import QtCore, QtGui, QtWidgets
from .primitives import PrimitiveError
from .primitives_core import nearest_snap, nearest_to_ray, nice_floor, ray_points, round_to
from .taskui import BoxCarrier, DistanceField, Panel, ValueBoxes
from .neon_scene_core import Live
from . import pointer
from .i18n import known_text, tfmt, tjoin, tr

OPERATION_LABELS = [
    (tr("Join"), "join"),
    (tr("Cut"), "cut"),
    (tr("Intersect"), "intersect"),
    (tr("New Body"), "new_body"),
    (tr("New Component"), "new_component"),
]
POSITION_LABELS = [(tr("Inside"), "inside"), (tr("On Center"), "center"), (tr("Outside"), "outside")]
ACTIVE_STYLE = "QPushButton { background: #1f6fbf; color: white; border: 1px solid #5aa0e6; }"  # no-tr
# The sizes in the line of formulas ("Height = gap * 2"): option -> its name, Coil's and Gear's too
FORMULA_NAMES = {
    "length": tr("Length"),
    "width": tr("Width"),
    "height": tr("Height"),
    "diameter": tr("Diameter"),
    "inner_diameter": tr("Inner diameter"),
    "torus_diameter": tr("Torus diameter"),
    "offset": tr("Offset"),
    "revolutions": tr("Revolutions"),
    "pitch": tr("Pitch"),
    "angle": tr("Angle"),
    "section_size": tr("Section size"),
    "module": tr("Module", about="gear: the size of its teeth"),
    "diametral_pitch": tr("Diametral pitch"),
    "teeth": tr("Teeth"),
    "rack_length": tr("Rack length"),
    "backlash": tr("Backlash"),
    "fillet": tr("Fillet"),
    "thickness": tr("Thickness"),
    "hole": tr("Hole"),
    "rim": tr("Rim"),
    "rack_height": tr("Rack height"),
}
HANDLE = Live((0.30, 0.62, 0.95), "arrow")  # Fusion's manipulator blue
HANDLE_ACTIVE = Live((0.55, 0.80, 1.0), "arrow_hot")
MIN_SIZE = 0.02  # mm: the smallest diameter (Box: side) an arrow gives
OUTLINE = Live((0.35, 0.70, 1.0), "pick_edge")
SNAP_PIXELS = 10.0  # a click this near the origin, a corner or a centre on the plane lands on it


def combo(pairs, current, name=""):
    box = QtWidgets.QComboBox()
    for label, value in pairs:
        box.addItem(label, value)
    set_combo(box, current)
    if name:
        box.setObjectName(name)
    return box


def set_combo(box, value):
    for i in range(box.count()):
        if box.itemData(i) == value:
            box.setCurrentIndex(i)
            return


def safe(method):
    """Dialog reactions (Qt slots, timers) never let an exception out: it would print a
    traceback in the Report view. It is logged and shown in the dialog."""
    import functools

    @functools.wraps(method)
    def wrapper(self, *args):
        try:
            return method(self, *args)
        except Exception as exc:
            warn("%s: %s" % (getattr(self, "title", "dialog"), exc))
            try:
                self.message.setText("⚠ " + str(exc))
            except Exception:
                pass
        return None

    return wrapper


class SelectionField:
    """Fusion's selection box: shows what is picked, blue while it waits for clicks in the
    3D view (click it to pick again), with an x to clear it."""

    def __init__(self, panel, name, empty):
        self.panel = panel
        self.name = name
        self.empty = empty
        self.widget = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(self.widget)
        row.setContentsMargins(0, 0, 0, 0)
        self.button = QtWidgets.QPushButton(empty)
        self.button.setCheckable(True)
        self.button.setObjectName("Fission180Primitive_" + name)
        self.button.clicked.connect(self._clicked)
        self.clear = QtWidgets.QToolButton()
        self.clear.setText("✕")
        self.clear.setToolTip(tr("Clear", about="empty a selection box"))
        self.clear.setObjectName("Fission180Primitive_clear_" + name)
        self.clear.clicked.connect(self._cleared)
        row.addWidget(self.button, 1)
        row.addWidget(self.clear)

    def _clicked(self, *_):
        try:
            self.panel.activate(self.name)
        except Exception as exc:
            warn("selection box: %s" % exc)

    def _cleared(self, *_):
        try:
            self.panel.clear_field(self.name)
        except Exception as exc:
            warn("selection box: %s" % exc)

    def set_active(self, active):
        self.button.setChecked(active)
        self.button.setStyleSheet(ACTIVE_STYLE if active else "")

    def set_text(self, text):
        self.button.setText(text or self.empty)


def view_scale(view, point):
    """World length of one pixel of the 3D view near `point` (global)."""
    try:
        x, y = view.getPointOnViewport(point)
        a = view.getPoint((int(x), int(y)))
        b = view.getPoint((int(x) + 10, int(y)))
        return max((a - b).Length / 10.0, 1e-6)
    except Exception:
        return 0.1


# Digits typed over the 3D view: taskui.TypeOverView (every dialog has it now; found here
# first by the primitives QA). While a shape is placed they go into typing_field(), after
# that into the value box of the handle used last (typing_box()).


class EnterTakesNumber(QtCore.QObject):
    """Enter in a value box after a negative number ("-5") is OK at once, like Fusion.
    FreeCAD's number box counts any text with a minus or another operator as a formula
    to tidy up first: its first Enter only rewrote "-5" as "-5.00 mm" and the dialog
    stayed open, so a negative Height needed Enter twice (found by the primitives QA).
    A plain number typed is set as the box's value (tidied text) just before the box
    sees the Enter, which then goes on to OK. Formulas keep FreeCAD's way."""

    def __init__(self, field):
        super().__init__(field.widget)
        self.field = field
        field.widget.installEventFilter(self)

    def eventFilter(self, obj, event):
        try:
            if event.type() != QtCore.QEvent.KeyPress:
                return False
            if event.key() not in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                return False
            field = self.field
            typed = field._bare()  # a plain number typed since the box was settled, or None
            edit = field.widget.findChild(QtWidgets.QLineEdit)
            text = edit.text() if edit is not None else ""
            if typed is None or not any(c in text for c in "+-*/"):
                return False
            before = float(field.widget.property("rawValue"))
            field.set_value(typed)  # the box's own tidy text: its Enter now goes on to OK
            if abs(before - typed) > 1e-12 and field._on_change is not None:
                field._on_change(typed)
        except Exception as exc:
            warn("value box Enter: %s" % exc)
        return False


class PlacingBox(taskui.ArrowValueBox):
    """Fusion's size boxes on the canvas while a shape is placed: after the first click a
    box sits on each side the next click would size (a Box: Length and Width; a Cylinder:
    Diameter). They follow the outline and show its size; a number typed with the mouse over
    the view goes into the first one, Tab takes it and moves to the next, Enter takes it
    and places the shape (the book: "click the origin corner, type 31.8, Tab, 15.8,
    Enter, 9.6": there was no box on the canvas, the numbers went into the dialog at the
    side, where nobody looks while placing). on_tab(forward) names the next box."""

    STAYS_ON_SCREEN = True  # (a side that runs off the screen still has its number to type)
    POINTER_ROOM = 24  # px around the mouse pointer no size box sits on (see _show_placing_boxes)

    def __init__(self, text, commit, on_tab=None, cancel=None):
        super().__init__(text, commit, cancel=cancel)
        self._on_tab = on_tab
        self.setMouseTracking(True)  # moves over the box reach the 3D view (mouseMoveEvent)

    def mouseMoveEvent(self, event):
        """The pointer passing over a size box still places the shape (fix-2: the box sits
        on the canvas where the outline is; a pointer that came to rest on it left the
        outline behind, so the next click gave the size from before: primitives_qa_paths
        P1 on GitHub, the Width 12 instead of 15). With no button down the move goes on to
        the 3D view underneath; the outline follows and the box makes room for the
        pointer. A press in the box still clicks into it to type."""
        super().mouseMoveEvent(event)
        try:
            if event.buttons() != QtCore.Qt.NoButton:
                return  # selecting text in the box
            parent = self.parentWidget()
            if parent is None:
                return
            local = event.position() if hasattr(event, "position") else QtCore.QPointF(event.pos())
            at = QtCore.QPointF(self.mapTo(parent, local.toPoint()))
            moved = QtGui.QMouseEvent(
                QtCore.QEvent.MouseMove,
                at,
                QtCore.QPointF(parent.mapToGlobal(at.toPoint())),
                QtCore.Qt.NoButton,
                QtCore.Qt.NoButton,
                event.modifiers(),
            )
            QtWidgets.QApplication.sendEvent(parent, moved)
        except RuntimeError:
            pass  # the box or the view went
        except Exception as exc:
            warn("size box: %s" % exc)

    def focusNextPrevChild(self, forward):
        # Tab: take what was typed and go on to the next size box on the canvas (Qt would
        # hand the keyboard to some field of the dialog).
        try:
            self._take()
            if self._on_tab is not None:
                self._on_tab(bool(forward))
        except Exception as exc:
            warn("size box: %s" % exc)
        return True


_GRAB = {"time": 0.0}  # when a handle last took a press (one press moves one handle)


# -- the drag handle ----------------------------------------------------------------------------
class LinearHandle(BoxCarrier):
    """Fusion's blue arrow you drag along a line, standing at origin + direction * value *
    scale and pointing the way the value goes (handle_look: the same size on the screen
    whatever the part or the zoom; `size`, its old size in mm, and `color` are no longer
    drawn). Drawn on top of the part, so it can be grabbed
    where the part is in front of it (a Coin dragger cannot); FreeCAD's mouse callbacks
    (view.addEventCallback, safe) only record the mouse, a Qt timer applies it (pivy
    dragger callbacks run Python without its lock and crash FreeCAD). It carries the
    dialog's value box when given one (taskui.BoxCarrier)."""

    POLL_MS = 30
    GRAB_PIXELS = 14.0

    def __init__(
        self,
        origin,
        direction,
        value,
        size,
        on_drag=None,
        on_release=None,
        scale=1.0,
        color=HANDLE,
        name="",
        lowest=None,
    ):
        from pivy import coin

        self.view = Gui.ActiveDocument.ActiveView
        self.origin = App.Vector(origin)
        self.direction = App.Vector(direction)
        self.direction.normalize()
        self.scale = float(scale)
        self.lowest = lowest  # (taskui.BoxCarrier.stopped)
        self.size_hint = float(size)
        self.color = color
        self.name = name
        self.on_drag = on_drag
        self.on_release = on_release
        self._value = float(value)
        self._shown = None
        self._pending = None
        self._released = False
        self._drag = False
        self._grab = 0.0
        self._last_pos = None
        self._last_event = 0.0
        self._hover = False
        self._painted = None
        self.root = handle_look.top_root(coin)  # over the part, never picked by Coin
        self.place = coin.SoTransform()
        self.root.addChild(self.place)
        self.flip = coin.SoRotationXYZ()
        self.flip.axis.setValue(coin.SoRotationXYZ.Z)
        self.root.addChild(self.flip)
        shape, self.paint = self._shape(coin)
        self.pixels = handle_look.PixelScale(coin, shape, self.view, self.position())
        self.root.addChild(self.pixels.node)
        self._paint()
        self._draw()
        self.view.getSceneGraph().addChild(self.root)
        self.callbacks = [
            ("SoMouseButtonEvent", self.view.addEventCallback("SoMouseButtonEvent", self._button)),
            ("SoLocation2Event", self.view.addEventCallback("SoLocation2Event", self._moved)),
        ]
        self._timer = QtCore.QTimer()
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._timer.start()
        self._move_poll = taskui.poll_on_move(self._poll)  # dragged: polled on every mouse move

    SHAPE = "arrow"  # or "ball" (a point slid along a path: pipe_ui.PathHandle)

    def _shape(self, coin):
        """The arrow along local +Y (or the ball), in pixels; (node, paint)."""
        if self.SHAPE == "ball":
            return handle_look.ball_shape(coin)
        return handle_look.arrow_shape(coin)

    @property
    def size(self):
        """The arrow's length (mm) at its place in the view now."""
        return handle_look.mm(self.view, self.position(), handle_look.core.ARROW_PX)

    def _width(self):
        half = handle_look.core.half_width_px(self.SHAPE)
        return handle_look.mm(self.view, self.position(), half)

    # -- geometry ---------------------------------------------------------------------------------
    def point_at(self, value):
        return self.origin + self.direction * (float(value) * self.scale)

    def position(self):
        return self.point_at(self._value)

    def tip(self):
        """The arrow's tip (the ball's centre for a ball)."""
        p = self.position()
        if self.SHAPE == "ball":
            return p
        sign = -1.0 if self._value * self.scale < 0 else 1.0
        return p + self.direction * (sign * self.size)

    def box_geometry(self):
        """The arrow from its foot (the handle's position) to its tip, turned round when
        the value is negative, as wide as its head (a ball: its centre and radius)."""
        p = self.position()
        tip = self.tip()
        return (p + tip) * 0.5, p, tip, self._width()

    def box_active(self):
        return bool(self._drag or self._hover)

    def value(self):
        return self._value

    def set_value(self, value):
        """Show the handle at this value (typed in the dialog)."""
        self._value = float(value)
        self._pending = None
        self._draw()

    def _draw(self):
        if self._shown is not None and abs(self._shown - self._value) < 1e-12:
            return
        self._shown = self._value
        p = self.position()
        self.place.translation.setValue(p.x, p.y, p.z)
        rotation = App.Rotation(App.Vector(0, 1, 0), self.direction)
        self.place.rotation.setValue(*rotation.Q)
        self.flip.angle.setValue(math.pi if self._value * self.scale < 0 else 0.0)

    def _paint(self):
        hot = self._hover or self._drag
        if self._painted == hot:
            return
        self._painted = hot
        self.paint.set(hot)

    # -- the mouse ----------------------------------------------------------------------------------
    def _screen(self, point):
        x, y = self.view.getPointOnViewport(point)
        return float(x), float(y)

    def hit(self, position):
        """True if the mouse at `position` (viewport pixels) is on the handle: its foot or
        anywhere along the arrow, a few pixels of slack round it."""
        try:
            bx, by = self._screen(self.position())
            tx, ty = self._screen(self.tip())
            reach = handle_look.reach_px(
                self.view,
                self.position(),
                handle_look.core.grab_px(self.SHAPE, at_least=self.GRAB_PIXELS),
            )
            mx, my = float(position[0]), float(position[1])
            return handle_look.core.segment_distance((mx, my), (bx, by), (tx, ty)) <= reach
        except Exception:
            return False

    def _along(self, position):
        """The handle value under the mouse: the point of the handle's line nearest the
        mouse ray. None when the line points at the viewer."""
        point, ray = profile_pick.mouse_ray(self.view, tuple(position))
        d = self.direction
        w0 = self.origin - point
        b = d.dot(ray)
        denom = 1.0 - b * b
        if denom < 0.02:  # the arrow points (almost) at the viewer
            return None
        t = (b * ray.dot(w0) - d.dot(w0)) / denom
        return t / self.scale

    def _incremental(self, position, current):
        if self._last_pos is None:
            return current
        x0, y0 = self._screen(self.point_at(current))
        x1, y1 = self._screen(self.point_at(current + 1.0))
        tx, ty = x1 - x0, y1 - y0
        length2 = tx * tx + ty * ty
        if length2 < 1e-6:
            return current
        dx = float(position[0]) - self._last_pos[0]
        dy = float(position[1]) - self._last_pos[1]
        return current + (dx * tx + dy * ty) / length2

    def _button(self, info):
        try:
            if info.get("Button") != "BUTTON1":
                return
            position = info["Position"]
            if info.get("State") == "DOWN":
                if self.hit(position) and time.time() - _GRAB["time"] > 0.05:
                    _GRAB["time"] = time.time()
                    self._drag = True
                    self._last_event = time.time()
                    self._last_pos = (float(position[0]), float(position[1]))
                    start = self._along(position)
                    self._grab = 0.0 if start is None else start - self._value
                    # FreeCAD's selection keeps the release when the drag ends over the
                    # part (the preview now follows the arrow, so it often does): Qt's
                    # release is watched too, or the arrow stayed stuck to the mouse.
                    handles3d.watch_release(self)
            elif self._drag:
                self._drag = False
                self._released = True
                self._last_event = time.time()
                handles3d.stop_watching(self)
        except Exception as exc:
            warn("handle: %s" % exc)

    def _moved(self, info):
        try:
            position = info["Position"]
            if not self._drag:
                self._hover = self.hit(position)
                return
            self._last_event = time.time()
            current = self._pending if self._pending is not None else self._value
            value = self._along(position)
            if value is None:
                value = self._incremental(position, current)
            else:
                value = self.snap(value - self._grab)
            self._last_pos = (float(position[0]), float(position[1]))
            self._pending = value
        except Exception as exc:
            warn("handle: %s" % exc)

    SNAP_PIXELS = 5.0

    def snap(self, value):
        """Fusion's arrows move in round steps that suit the zoom (about 5 pixels: 0.1,
        0.25, 0.5, 1 mm...), so a drag ends on a value a person would type (14.99 or 24.97
        before: the hand's pixel, found by the primitives QA)."""
        try:
            pixel = view_scale(self.view, self.position()) / max(abs(self.scale), 1e-9)
            step = nice_floor(self.SNAP_PIXELS * pixel)
            return round_to(value, step) if step > 0 else value
        except Exception:
            return value

    def dragging(self):
        return self._drag

    def busy(self, seconds=0.6, now=None):
        """True while dragging and just after (at `now`, a click's time): the click was the
        handle's, not a pick."""
        now = time.time() if now is None else now
        return self._drag or now - self._last_event < seconds

    def _poll(self):
        try:
            if Gui.ActiveDocument is None:
                self._timer.stop()
                return
            drag_guard.end_lost_drag(self, idle=False)  # its release never came (drag_guard)
            self._paint()
            self.pixels.update(self.view, self.position())
            pending = self._pending
            if pending is not None:
                pending = self.stopped(pending, self._value)
            if pending is not None and abs(pending - self._value) > 1e-9:
                self._value = pending
                self._draw()
                if self.on_drag:
                    self.on_drag(pending)
            if self._released and not self._drag:
                self._released = False
                self._pending = None
                if self.on_release:
                    self.on_release(self._value)
            self.follow_box()
        except Exception as exc:
            warn("handle drag: %s" % exc)

    def remove(self):
        try:
            self._timer.stop()
        except Exception:
            pass
        taskui.drop_poll_on_move(self)
        try:
            handles3d.stop_watching(self)
        except Exception:
            pass
        for kind, callback in getattr(self, "callbacks", []):
            try:
                self.view.removeEventCallback(kind, callback)
            except Exception:
                pass
        self.callbacks = []
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass
        self.drop_box()


# -- placing on the plane -------------------------------------------------------------------------------
class Placer:
    """Clicks on the picked plane: the mouse ray meets the plane, the point is rounded to a
    step that suits the zoom (or snapped onto the plane's origin), and a blue outline drawn
    by `outline(points, mouse)` follows the mouse. on_click(point) gets each click (plane
    coordinates, (x, y)); on_move(points, mouse) each move. A press on a handle or on
    something `blocked(position)` says is busy is not a click. Mouse events only record
    (FreeCAD's callbacks); a Qt timer draws and calls back."""

    POLL_MS = 25
    GATHER_S = 0.02  # how long one tick looks for points to snap to

    def __init__(self, view, frame, outline, on_click, on_move=None, blocked=None, spots=None):
        from pivy import coin

        self.view = view
        self.frame = frame  # global Placement of the plane
        self.spots = spots  # primitives.PlacingPoints: gathered while the mouse is on its way
        self._gathering = spots is not None
        self.snaps = [(0.0, 0.0)] if spots is None else spots.on  # (x, y) a click lands on
        self.off = [] if spots is None else spots.off  # points off the plane (global)
        self._rays = None  # self.off as nearest_to_ray wants it, and how many there were
        self.over = None  # the one the mouse is over: its foot on the plane is taken
        self.outline = outline
        self.on_click = on_click
        self.on_move = on_move
        self.blocked = blocked
        self.points = []
        self.mouse = None
        self._moved_to = None
        self._at = None  # where the mouse was last
        self._clicks = []
        self._drawn = None
        self.root = coin.SoAnnotation()
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        style = coin.SoDrawStyle()
        style.lineWidth.setValue(2.0)
        self.root.addChild(style)
        color = coin.SoBaseColor()
        color.rgb.setValue(*OUTLINE)
        self.root.addChild(color)
        self.coords = coin.SoCoordinate3()
        self.lines = coin.SoLineSet()
        self.lines.numVertices.setValue(0)
        self.root.addChild(self.coords)
        self.root.addChild(self.lines)
        view.getSceneGraph().addChild(self.root)
        self.callbacks = [
            ("SoMouseButtonEvent", view.addEventCallback("SoMouseButtonEvent", self._button)),
            ("SoLocation2Event", view.addEventCallback("SoLocation2Event", self._moved)),
        ]
        self._timer = QtCore.QTimer()
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._timer.start()

    def _hit(self, position):
        base = self.frame.Base
        normal = self.frame.Rotation.multVec(App.Vector(0, 0, 1))
        hit = profile_pick.ray_plane(self.view, tuple(position), base, normal)
        return None if hit is None else hit[0]

    def plane_point(self, position):
        """(x, y) on the plane under the mouse, rounded to a step of a few pixels (a plane
        seen at a slant counts its stretched pixels), or snapped onto the nearest snap
        point (the plane's origin, corners and centres on the plane) within SNAP_PIXELS."""
        point = self._hit(position)
        if point is None:
            return None
        local = self.frame.inverse().multVec(point)
        pixel = 0.0
        x, y = float(position[0]), float(position[1])
        for dx, dy in ((3, 0), (0, 3)):
            other = self._hit((x + dx, y + dy))
            if other is not None:
                pixel = max(pixel, (other - point).Length / 3.0)
        if pixel <= 0.0:
            pixel = view_scale(self.view, point)
        self.over = None
        snap = nearest_snap(local.x, local.y, self.snaps, SNAP_PIXELS * pixel)
        if snap is not None:
            return snap
        self.over = self._off_plane(position)
        if self.over is not None:
            foot = self.frame.inverse().multVec(self.over)
            return (round(foot.x, 9), round(foot.y, 9))
        step = nice_floor(6.0 * pixel)
        return (round_to(local.x, step), round_to(local.y, step))

    def _off_plane(self, position):
        """The corner, line end, middle or centre off the plane drawn within SNAP_PIXELS of the
        mouse with nothing in front of it, or None. The shape goes straight under (or over) it."""
        if not self.off:
            return None
        start, ray = profile_pick.mouse_ray(self.view, tuple(position))
        ray = App.Vector(ray).normalize()
        best = None
        if self._rays is None or len(self._rays) != len(self.off):
            self._rays = ray_points(self.off)
        for i in nearest_to_ray(self._rays, tuple(start), tuple(ray)):
            point = App.Vector(*self.off[i])
            x, y = self.view.getPointOnViewport(point)
            gap = math.hypot(x - position[0], y - position[1])
            if (
                gap <= SNAP_PIXELS
                and (best is None or gap < best[0])
                and self._seen(x, y, point, ray)
            ):
                best = (gap, point)
        return None if best is None else best[1]

    def _seen(self, x, y, point, ray):
        """True when the part does not hide `point` (drawn at pixel x, y)."""
        try:
            info = self.view.getObjectInfo((int(round(x)), int(round(y))))
        except Exception:
            return True
        if not info or "x" not in info:
            return True
        front = (point - App.Vector(info["x"], info["y"], info["z"])).dot(ray)
        return front <= 12.0 * view_scale(self.view, point)  # (a corner's own faces: a pixel off)

    def _button(self, info):
        try:
            if info.get("Button") != "BUTTON1" or info.get("State") != "DOWN":
                return
            position = tuple(info["Position"])
            if self.blocked is not None and self.blocked(position):
                return
            self._clicks.append(position)
        except Exception as exc:
            warn("placing: %s" % exc)

    def _moved(self, info):
        try:
            self._moved_to = tuple(info["Position"])
        except Exception as exc:
            warn("placing: %s" % exc)

    def gather(self, everything=False):
        """Some more of the points to snap to; all that are left for a click."""
        until = time.perf_counter() + self.GATHER_S
        while self._gathering and (everything or time.perf_counter() < until):
            self._gathering = self.spots.step()
            if not self._gathering and self._moved_to is None:
                self._moved_to = self._at  # (a mouse that rested meanwhile: over one of them?)

    def _poll(self):
        try:
            if Gui.ActiveDocument is None:
                self._timer.stop()
                return
            self.gather(everything=bool(self._clicks))
            if self._moved_to is not None:
                position, self._moved_to = self._moved_to, None
                self._at = position
                point = self.plane_point(position)
                if point is not None:
                    self.mouse = point
                    self.redraw()
                    if self.on_move:
                        self.on_move(list(self.points), point)
            while self._clicks:
                position = self._clicks.pop(0)
                point = self.plane_point(position)
                if point is None:
                    continue
                self.mouse = point
                self.on_click(point)
                self.redraw()
        except Exception as exc:
            warn("placing: %s" % exc)

    def redraw(self):
        try:
            polylines = self.outline(list(self.points), self.mouse) if self.mouse else []
        except Exception:
            polylines = []
        points, counts = [], []
        for line in polylines:
            if len(line) < 2:
                continue
            for x, y in line:
                p = self.frame.multVec(App.Vector(x, y, 0))
                points.append((p.x, p.y, p.z))
            counts.append(len(line))
        if self.over is not None and self.mouse:  # from the point off the plane to its foot
            foot = self.frame.multVec(App.Vector(self.mouse[0], self.mouse[1], 0))
            points += [tuple(self.over), tuple(foot)]
            counts.append(2)
        key = (tuple(points), tuple(counts))
        if key == self._drawn:
            return
        self._drawn = key
        self.coords.point.setNum(len(points))
        if points:
            self.coords.point.setValues(0, len(points), points)
        self.lines.numVertices.setNum(len(counts))
        if counts:
            self.lines.numVertices.setValues(0, len(counts), counts)

    def remove(self):
        try:
            self._timer.stop()
        except Exception:
            pass
        for kind, callback in self.callbacks:
            try:
                self.view.removeEventCallback(kind, callback)
            except Exception:
                pass
        self.callbacks = []
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass


def clear_selection_soon():
    """Drop the selection now and once the click that opened an edit has finished: the
    timeline's click selects the step being edited, and a click on that step's own edge or
    face then selected the whole body instead (FreeCAD climbs to the parent of an object
    that is selected already), so the pick said "pick an edge" (found by the primitives
    QA). Fusion edits a step with nothing selected."""
    for delay in (None, 0, 150):
        if delay is None:
            _clear_selection()
        else:
            QtCore.QTimer.singleShot(delay, _clear_selection)


def _clear_selection():
    try:
        Gui.Selection.clearSelection()
    except Exception:
        pass


def base_face_holding(base, face_global):
    """'FaceN' of `base` (the part before this step) in the same plane as the flat face
    `face_global` clicked on the step's result and holding it, or None. The step itself
    changed that face (a box joined on top leaves the top a square smaller), so it is no
    longer the same face: before, the click said "that face belongs to this box itself"
    (found by the primitives QA)."""
    from . import hole

    try:
        if face_global.Surface.TypeId != "Part::GeomPlane":
            return None
        point = primitives.point_on(face_global)
        if point is None:
            return None
        inverse = primitives.body_placement(base).inverse()
        local = inverse.multVec(point)
        normal = inverse.Rotation.multVec(hole.face_normal_at(face_global, point))
        name = hole.base_face_at(base, local, normal_hint=normal, loose=0.0)
        if name is None:
            return None
        other = base.Shape.getElement(name)
        if other.Surface.TypeId != "Part::GeomPlane":
            return None
        if hole.face_normal_at(other, local).dot(normal) < 1.0 - 1e-9:
            return None
        return name
    except Exception:
        return None


def design_plane_picker(view, body, on_pick):
    """The origin squares of Create Sketch (sketch_ui.PlanePicker) for the primitives: a
    click on anything of the part is the part's."""
    from . import sketch_ui

    class DesignPlanes(sketch_ui.PlanePicker):
        def _geometry_at(self, position):
            """Anything of the part under the mouse (an edge or a corner too, not only a
            face) is what the click is for: the selection takes it. Before, a click on
            an edge fell through to an origin square hidden behind the part, and the
            box went onto that plane (found by the primitives QA)."""
            info = self.view.getObjectInfo(tuple(position))
            return bool(info and info.get("Object"))

    return DesignPlanes(view, body, on_pick)


def circle_points(cx, cy, r, steps=72):
    return [
        (cx + r * math.cos(2 * math.pi * i / steps), cy + r * math.sin(2 * math.pi * i / steps))
        for i in range(steps + 1)
    ]


def cross_points(x, y, size):
    return [[(x - size, y), (x + size, y)], [(x, y - size), (x, y + size)]]


def on_circle(center, mouse, radius):
    """The point `radius` from `center` towards `mouse` (along +x when they coincide)."""
    (cx, cy), (mx, my) = center, mouse
    dx, dy = mx - cx, my - cy
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return (cx + radius, cy)
    return (cx + dx / length * radius, cy + dy / length * radius)


# -- the dialog base ----------------------------------------------------------------------------------------
class PlacedPanel(proposed_operation.Proposes, extrude_finish.SaysWhy, Panel, value_limits.LimitedValues):
    """A primitive placed on a plane with the mouse (Box, Cylinder, Sphere, Torus, Coil).

    A size dragged or typed past what the shape can take (a torus ring too thick for its
    diameter, coil turns that touch, a gear hole bigger than its root circle...) stops at
    the largest (or smallest) value that works and the dialog says so (Luca, 2026-10-21;
    Fusion refuses it: value_limits.py). A value from a formula is explained instead.

    Subclasses set: title, icon, kind, clicks (mouse clicks to place it) and implement
    _build_fields(form), _show_fields(), _collect(), _placed(points) (the clicks set the
    options), _outline(points, mouse), _wanted_handles() / _handle_specs(), _build(),
    _read(feature) and _auto(base)."""

    title = tr("Primitive")
    icon = "box"
    kind = "box"
    clicks = 2
    last = None
    MESSAGE_LINES = 3
    HINTS = (tr("Click to place it."),)
    # True for the dialogs whose new steps count Fusion's way on the Front plane (a positive
    # Height goes to +Y: primitives.front_turned). Gear (modify's) builds its own frame.
    COUNTS_FRONT = False
    BODIES_PROP = primitives.META  # the step's JSON property (its list of bodies is there)

    def __init__(self, doc, feature=None):
        super().__init__(doc, self.title if feature is None else tr("Edit {title}", title=self.title))
        type(self).last = self
        PlacedPanel.last = self
        try:
            primitives.drop_orphans(doc)  # helpers a timeline Delete left behind
        except Exception as exc:
            warn("could not tidy up helpers: %s" % exc)
        self.escape = preview.EscapeCancels(self)
        self.undo_guard = preview.UndoCancels(self)
        self.enter = preview.EnterFinishes(self)
        # A number typed over the view goes to the box of the handle used last, else to
        # the READY_KEY's (Height); while placing, to typing_field().
        self.value_boxes = ValueBoxes(self, default=self.READY_KEY)
        self.target = feature
        self.editing = feature is not None
        self.ref = None
        self.options = self._defaults()
        if feature is None and self.COUNTS_FRONT:
            self.options["front"] = True  # (a step being edited keeps what it was made with)
        if feature is None:
            self._defaults_for_new()
        self.user_picked_operation = feature is not None
        self.error = ""
        self.dirty = False
        self._solid = proposed_operation.TestSolid()  # what the change is tested with
        self.state = "plane"
        self.points = []
        self.handles = {}
        self.fields = {}  # option key -> DistanceField
        self.locked = {}  # sizes typed while placing: the clicks only give the rest
        self._last_handle = None
        self.planes = None
        self.placer = None
        self.observer = None
        self._quiet = False
        self._geometry_changed = False
        self.formula_error = ""
        self.body = None
        self.limit_init()  # sizes past what fits stop at the largest that works
        if feature is not None:
            self.body = primitives.owner_body(feature)
            try:
                self.ref, read = self._read(feature)
                self.options.update(read)
            except Exception as exc:
                warn("could not read %s: %s" % (feature.Label, exc))
        else:
            self.body = self._ensure_body()
        self._build_form()
        if feature is not None:
            try:
                # the bodies it was saved with (None: made before 2026-12-18, its own body)
                stored = primitive_bodies.stored(feature, self.BODIES_PROP)
                self.bodies_row.read(stored, feature)
            except Exception as exc:
                warn("%s bodies: %s" % (self.title, exc))
        self._show_fields()
        self._watch()
        if feature is not None:
            clear_selection_soon()  # the timeline's click selected the step being edited
            self.state = "ready"
            self.activate(None)
            self._show_plane()
            self._make_handles()
            self._start_bodies_row()
        else:
            self._start()

    # -- to override --------------------------------------------------------------------------------------
    def _defaults(self):
        start = primitives.with_defaults(self.kind, {})
        lengths = ("length", "width", "height", "diameter", "inner_diameter", "torus_diameter")
        return design_units.start_values(start, lengths, self.doc)

    def _defaults_for_new(self):
        """Options only a new step gets (a step being edited keeps what it was made with).
        Subclasses."""

    def _read(self, feature):
        kind, ref, options = primitives.read(feature)
        return ref, options

    def _build(self):
        return primitives.build(self.kind, self.ref, self.options, feature=self.target)

    def _tool(self):
        return primitives.tool_shape(self.kind, self.ref, self.options)

    def _auto(self, wanted):
        """The operation proposed, from the rule's (extrude_bodies_core.operation_into)."""
        return wanted

    def _build_fields(self, form):
        pass

    def _show_fields(self):
        pass

    def _collect(self):
        pass

    def _placed(self, points):
        pass

    def _outline(self, points, mouse):
        return []

    def _live(self, points, mouse):
        """The mouse moved while placing: show the values it would give (the fields)."""

    def _handle_specs(self):
        """[(name, origin, direction, value, scale, on_drag)] for the blue handles."""
        return []

    # -- form -------------------------------------------------------------------------------------------
    def _build_form(self):
        form = self.layout
        self.plane_field = SelectionField(self, "plane", tr("Select plane"))
        form.addRow(tr("Plane"), self.plane_field.widget)
        self.info = QtWidgets.QLabel("")  # what the dialog waits for (not a problem)
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color: #8cc4ff;")
        form.addRow(self.info)
        self._build_fields(form)
        if self.HAS_OFFSET:
            self._build_offset(form)
        self.operation = combo(OPERATION_LABELS, self.options["operation"], "Fission180Operation")
        form.addRow(tr("Operation"), self.operation)
        # Bodies to Cut: every body in the way (Fusion's Objects To Cut)
        self.bodies_active = False
        self.bodies_field = SelectionField(self, "bodies", tr("No bodies"))
        self.bodies_row = bodies_row_ui.BodiesRow(self, form, self.bodies_field, primitives.word(self.title))
        self._show_bodies_row()
        self.formulas = QtWidgets.QLabel("")
        self.formulas.setWordWrap(True)
        self.formulas.setStyleSheet("color: #b8c7d9;")
        form.addRow(self.formulas)
        self.finish_layout()
        self.limit_label = value_limits.note_label()  # "Largest that fits here: ..."
        form.addRow(self.limit_label)
        try:
            lines = self.message.fontMetrics().lineSpacing()
            self.message.setMinimumHeight(lines * self.MESSAGE_LINES + 4)
        except Exception:
            pass
        self.operation.activated.connect(self._operation_picked)

    # Box, Cylinder, Sphere, Torus: how far above (below 0: under) its plane the shape starts.
    # Its row shows once the shape is placed: the clicks are on the plane itself.
    HAS_OFFSET = False

    def _build_offset(self, form):
        self.offset, self.offset_label = self.distance_field(
            form, tr("Offset"), "offset", name="Fission180%s_offset" % self.title
        )
        tip = (
            tr("How far above its plane the {shape} starts. Below 0: under the plane.", shape=primitives.word(self.title))
        )
        self.offset.widget.setToolTip(tip)
        self._show_offset()

    def _show_offset(self):
        self.offset.set_value(float(self.options.get("offset") or 0.0))
        shown = self.state == "ready" or self.editing
        self.offset.widget.setVisible(shown)
        self.offset_label.setVisible(shown)

    def distance_field(self, form, label, key, unit="mm", name=""):
        field = DistanceField(
            self.options.get(key, 0.0),
            unit=unit,
            on_change=lambda value, key=key: self._typed(key, value),
        )
        if name:
            field.widget.setObjectName(name)
        field.enter_filter = EnterTakesNumber(field)
        caption = QtWidgets.QLabel(label)
        form.addRow(caption, field.widget)
        self.fields[key] = field
        self.field_labels = getattr(self, "field_labels", {})
        self.field_labels[key] = label  # what a note calls the value (limit_name)
        if self._formula_key(key):
            self.formula_inputs = getattr(self, "formula_inputs", [])
            self.formula_inputs.append(preview.FormulaInput(self, key, field))
            edit = field.widget.findChild(QtWidgets.QLineEdit)
            if edit is not None:
                edit.textEdited.connect(lambda text, key=key: self._text_edited(key, text))
        return field, caption

    FORMULA_KEYS = ()  # fields where a typed parameter / formula keeps driving the value
    # Fields never held at a limit: refused with the reason (Offset; whole numbers: a bisection
    # needs any value).
    NO_LIMIT_KEYS = ("offset",)
    # a diameter's arrow pulled in through the centre stops at MIN_SIZE, as Hole's does
    SIZES = ("diameter", "inner_diameter", "torus_diameter")
    # Where numbers typed over the 3D view go: while placing, the first of these not typed
    # yet; afterwards the field of the arrow dragged last, else READY_KEY.
    TYPE_ORDER = ()
    READY_KEY = ""

    def _formula_key(self, key):
        """True if a formula typed in this field stays linked (a parameter drives it)."""
        return key in self.FORMULA_KEYS

    def _text_edited(self, key, text):
        """A plain number typed over a formula (or over a typo) wins at once: the preview
        and OK use it without waiting for the field to be left (before, the preview kept
        the formula's value until Tab; found by the primitives QA, as by the hole QA)."""
        try:
            from . import parameters

            if self._closed or not text.strip() or not parameters.is_plain_number(text):
                return
            self.formula_error = ""
            if self.options.get("expressions", {}).pop(key, None) is not None:
                self.show_formulas()
                self._changed(new_geometry=True)
        except Exception as exc:
            warn("%s value: %s" % (self.title, exc))

    def _visible_field(self, key):
        field = self.fields.get(key)
        if field is None:
            return None
        try:
            return field if not field.widget.isHidden() else None
        except RuntimeError:
            return None

    def typing_field(self):
        """The value field a number typed over the 3D view goes to (Fusion's box next to the
        mouse), or None."""
        if self._closed:
            return None
        if self.state in ("plane", "place"):
            keys = [k for k in self.TYPE_ORDER if k not in self.locked] or list(self.TYPE_ORDER)
        elif self._just_placed():
            # (wave 7, the book replay: the Geocache's knob, "-8" typed right after Enter
            # placed the circle) the READY_KEY's box was off the screen (the Height arrow of
            # a tall first preview): the number went into the Diameter, the last size typed.
            # Right after placing the next number is the height, box shown or not (Fusion).
            keys = [self.READY_KEY, self._last_handle] + list(self.TYPE_ORDER)
        else:
            keys = [self._last_handle, self.READY_KEY] + list(self.TYPE_ORDER)
        for key in keys:
            field = self._visible_field(key) if key else None
            if field is not None:
                return field
        return None

    def activate(self, name):
        """The Plane box clicked: pick another plane (Fusion re-opens the selection). The
        Bodies to Cut box clicked: a click on a body leaves it out or takes it back."""
        if name == "plane" and self.state in ("ready", "place"):
            self.bodies_active = False
            self.bodies_field.set_active(False)
            self._wait_for_plane()
            return
        self.bodies_active = name == "bodies" and self.state == "ready"
        self.bodies_field.set_active(self.bodies_active)
        self.plane_field.set_active(name == "plane")
        self._show_bodies_row()

    def clear_field(self, name):
        if name == "plane" and self.state in ("ready", "place"):
            self._wait_for_plane()
        elif name == "bodies" and self.state == "ready":
            self.bodies_row.clear_all(self.options.get("operation"))
            self.activate("bodies")
            self._changed()

    # -- start ------------------------------------------------------------------------------------------
    def _ensure_body(self):
        """The body to work in: the active one, else the first one, else a new one (made
        inside this command's undo step, like Fusion's first primitive in a new design)."""
        body = commands.find_body()
        if body is not None:
            return body
        from . import bodies, components

        # (wave 7) in the ACTIVE component: with an empty component active the body was made
        # at the design's root, and the root became the active component
        home = components.active_component(self.doc)
        if home is not None:
            body = components.new_body_in(self.doc, home)
        else:
            body = bodies.new_body(self.doc)
        try:
            components.activate_body(body)
        except Exception as exc:
            warn("could not activate %s: %s" % (body.Label, exc))
        self.doc.recompute()
        return body

    def _start(self):
        from . import sketch_ui

        target = None
        try:
            target = sketch_ui.sketch_target()
        except Exception:
            target = None
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        if target is not None:
            self._set_plane(target)
        else:
            self._wait_for_plane()

    def _wait_for_plane(self):
        self._stop_placing()
        self.state = "plane" if self.target is None else "replane"
        self.plane_field.set_active(True)
        self.info.setText(tr("Click a plane or a flat face to put the {shape} on.", shape=primitives.word(self.title)))
        if self.planes is None and self.body is not None:
            try:
                self.planes = design_plane_picker(
                    Gui.ActiveDocument.ActiveView,
                    self.body,
                    lambda plane: QtCore.QTimer.singleShot(0, lambda: self._plane_clicked(plane)),
                )
            except Exception as exc:
                warn("origin planes unavailable: %s" % exc)

    def _remove_planes(self):
        if self.planes is not None:
            self.planes.remove()
            self.planes = None

    def _watch(self):
        panel = self

        class Observer:
            def addSelection(self, doc, obj, sub, pnt):
                QtCore.QTimer.singleShot(30, panel._selection_changed)

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)

    def _unwatch(self):
        if self.observer is not None:
            Gui.Selection.removeObserver(self.observer)
            self.observer = None
        self._remove_planes()
        self._stop_placing()

    @safe
    def _plane_clicked(self, plane):
        if self._closed or self.state not in ("plane", "replane"):
            return
        self._set_plane((plane, ""))

    @safe
    def _selection_changed(self):
        if self._closed:
            return
        from . import sketch_ui

        selection = Gui.Selection.getSelectionEx()
        if not selection:
            return
        if self.state == "ready" and self.bodies_active and not self._handle_busy():
            mine = [s for s in selection if s.Object.Document.Name == self.doc.Name]
            Gui.Selection.clearSelection()
            if mine:
                said = self.bodies_row.picked(mine[-1].Object, self.options.get("operation"))
                self.message.setText("⚠ " + said if said else "")
                if not said:
                    self._changed()
            return
        if self.state not in ("plane", "replane") or self._handle_busy():
            Gui.Selection.clearSelection()  # placing / sizing: clicks are not picks
            return
        mine = [s for s in selection if s.Object.Document.Name == self.doc.Name]
        target = sketch_ui.sketch_target(mine) if mine else None
        Gui.Selection.clearSelection()
        if target is None:
            if mine:
                self.message.setText(tr("⚠ Pick a flat face or a plane."))
            return
        target = self._before_this(target)
        if target is None:
            self.message.setText(
                tr("⚠ That face belongs to this {shape} itself. Pick a face that was there before it.", shape=primitives.word(self.title))
            )
            return
        self._set_plane(target)

    def _before_this(self, ref):
        """A face clicked on this step's own preview, looked up on the part before it."""
        obj, sub = ref
        if self.target is None or primitives.is_plane(obj):
            return ref
        body = primitives.owner_body(self.target)
        if obj is not self.target and not self._later(obj, body):
            return ref
        base = self.target.BaseFeature
        if base is None or base.Shape.isNull():
            return None
        face = profile_pick.global_face(obj, sub)
        if face is None:
            return None
        name = profile_pick.face_name_in(base, face) or base_face_holding(base, face)
        return (base, name) if name else None

    def _later(self, obj, body):
        if body is None or primitives.owner_body(obj) is not body:
            return False
        group = list(body.Group)
        try:
            return group.index(obj) > group.index(self.target)
        except ValueError:
            return False

    def _set_plane(self, ref):
        try:
            # (wave 7) the active component's own origin plane (its browser row) lies where
            # its body's plane of the same role lies: that one is taken, as Create Sketch
            # does (it was refused: "Select a plane or a face of a body")
            from . import components

            plane = ref[0] if ref else None
            part = components.origin_owner(plane) if plane is not None else None
            if (
                components.is_component(part)
                and self.body is not None
                and components.container_of(self.body) is part
            ):
                ref = (components.same_role_plane(self.body, plane), "")
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
        try:
            ref = primitives.check_ref(ref)
            ref = primitives.earliest_ref(ref)  # the step that made the face, not the last one
            primitives.global_frame(ref)
        except PrimitiveError as exc:
            self.message.setText("⚠ " + str(exc))
            return
        self.ref = ref
        self._remove_planes()
        self.activate(None)
        self.message.setText("")
        self._show_plane()
        owner = primitives.owner_body(ref[0])
        if owner is not None and owner is not self.body and self.target is None:
            from . import components

            # (wave 7) a face of ANOTHER component: the primitive stays in the active
            # component's body (the clicked body was taken, and its component became the
            # active one: the book parity report's bugs 5 - 8, for primitives)
            if components.host_body(owner, self.body) is not owner:
                owner = self.body
        if owner is not None and owner is not self.body and self.target is None:
            self.body = owner
            try:
                Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", owner)
            except Exception as exc:
                warn("could not activate %s: %s" % (owner.Label, exc))
        if self.state == "replane" or self.target is not None:
            self.state = "ready"
            self.info.setText("")
            self._changed(new_geometry=True)
            return
        self._start_placing()

    def _show_plane(self):
        self.plane_field.set_text(primitives.ref_label(self.ref) if self.ref else "")

    # -- placing ------------------------------------------------------------------------------------------
    def _start_placing(self):
        self.state = "place"
        self.points = []
        self.info.setText(self.HINTS[0])
        try:
            frame = primitives.global_frame(self.ref, self.options)
            try:
                spots = primitives.PlacingPoints(self.doc, frame)
            except Exception as exc:
                warn("%s snap points unavailable: %s" % (self.title, exc))
                spots = None
            self.placer = Placer(
                Gui.ActiveDocument.ActiveView,
                frame,
                self._outline,
                self._clicked,
                on_move=self._mouse_moved,
                blocked=self._handle_at,
                spots=spots,
            )
        except Exception as exc:
            warn("%s placing unavailable: %s" % (self.title, exc))

    def _stop_placing(self):
        self._drop_placing_boxes()
        if self.placer is not None:
            self.placer.remove()
            self.placer = None

    @safe
    def _mouse_moved(self, points, mouse):
        if self.state == "place":
            self._live(points, mouse)
            self._show_placing_boxes(points, mouse)

    # -- the size boxes on the canvas while placing (PlacingBox) ---------------------------------
    PLACING = "placing:"  # their keys in self.value_boxes: "placing:length" ...

    def _placing_spots(self, points, mouse):
        """[(field key, (x, y) the box belongs to, (x, y) one end of that side, (x, y) its
        other end)] in plane coordinates: the sizes the next click gives, and where each
        one's box sits. A circle (CIRCLE_KEY): its diameter, where the circle passes the
        mouse. Override (Box: Length and Width on their sides)."""
        key = self.CIRCLE_KEY
        if not key or len(points) != 1:
            return []
        spot = on_circle(points[0], mouse, self._circle_radius(points, mouse))
        return [(key, spot, spot, spot)]

    def _show_placing_boxes(self, points, mouse):
        """Put a size box on each side being sized (made on the first call), where the
        outline is now."""
        if self.placer is None or self._closed:
            return
        try:
            spots = self._placing_spots(list(points), mouse) if mouse is not None else []
        except Exception:
            spots = []
        keys = [self.PLACING + key for key, _a, _t, _p in spots]
        for name in [k for k in self.value_boxes.boxes if k.startswith(self.PLACING)]:
            if name not in keys:
                self._drop_placing_box(name)
        view, frame = self.placer.view, self.placer.frame
        pointer = self._pointer_rect(view, frame, mouse)
        fresh = False
        for key, anchor, tail, tip in spots:
            field = self._visible_field(key)
            if field is None:
                continue
            name = self.PLACING + key
            box = self.value_boxes.boxes.get(name)
            if box is None:
                box = self._make_placing_box(key, field)
                if box is None:
                    continue
                self.value_boxes.boxes[name] = box
                fresh = True
            try:
                box.refresh()
                others = [
                    (b.x(), b.y(), b.width(), b.height())
                    for n, b in self.value_boxes.boxes.items()
                    if n != name and n.startswith(self.PLACING) and b.isVisible()
                ]
                if pointer is not None:
                    # never under the pointer: the click that places the shape goes there
                    others.append(pointer)
                box.place_segment(
                    view,
                    frame.multVec(App.Vector(anchor[0], anchor[1], 0)),
                    frame.multVec(App.Vector(tail[0], tail[1], 0)),
                    frame.multVec(App.Vector(tip[0], tip[1], 0)),
                    0.0,
                    avoid_rects=others,
                )
            except RuntimeError:
                pass  # the box went with the dialog
        if fresh and keys:
            # a number typed over the view goes into the first size not typed yet
            waiting = [k for k in keys if k[len(self.PLACING) :] not in self.locked]
            self.value_boxes.used((waiting or keys)[0])

    def _pointer_rect(self, view, frame, mouse):
        """(left, top, width, height) in the 3D view's pixels around the mouse pointer at the
        plane point `mouse`, which the size boxes keep clear of; None when unknown."""
        if mouse is None:
            return None
        try:
            parent = taskui.view_widget()
            ratio = parent.devicePixelRatioF() or 1.0
            x, y = view.getPointOnViewport(frame.multVec(App.Vector(mouse[0], mouse[1], 0)))
            x, y = x / ratio, parent.height() - y / ratio
            room = PlacingBox.POINTER_ROOM
            return (int(x - room), int(y - room), 2 * room, 2 * room)
        except Exception:
            return None

    def _make_placing_box(self, key, field):
        try:
            return PlacingBox(
                lambda: field.widget.text(),
                lambda text: self._box_typed(key, text),
                on_tab=lambda forward: self._next_placing_box(key, forward),
                cancel=self.value_boxes._cancel,
            )
        except Exception as exc:
            warn("%s size box unavailable: %s" % (self.title, exc))
            return None

    def _next_placing_box(self, key, forward=True):
        """Tab in a size box: the keyboard goes to the next one (round and round), with its
        value selected so the next digits replace it."""
        names = [k for k in self.value_boxes.boxes if k.startswith(self.PLACING)]
        current = self.PLACING + key
        if current not in names or len(names) < 2:
            box = self.value_boxes.boxes.get(current)
        else:
            step = 1 if forward else -1
            box = self.value_boxes.boxes[names[(names.index(current) + step) % len(names)]]
        if box is None:
            return
        for name, other in self.value_boxes.boxes.items():
            if other is box:
                self.value_boxes.used(name)
        try:
            box.edited = False
            box.refresh()
            box.setFocus(QtCore.Qt.TabFocusReason)
            box.selectAll()
        except RuntimeError:
            pass

    def _drop_placing_box(self, name):
        box = self.value_boxes.boxes.pop(name, None)
        if box is not None:
            try:
                box.discard()
            except Exception:
                pass
        if self.value_boxes.last == name:
            self.value_boxes.last = None

    def _drop_placing_boxes(self):
        for name in [k for k in self.value_boxes.boxes if k.startswith(self.PLACING)]:
            self._drop_placing_box(name)

    @safe
    def _clicked(self, point):
        if self._closed or self.state != "place":
            return
        if (
            self.points
            and math.hypot(point[0] - self.points[-1][0], point[1] - self.points[-1][1]) < 1e-6
            and self._typed_point(self.points, point) is None
        ):
            return  # the same spot twice: a size cannot be 0
        typed = self._typed_point(self.points, point)
        if typed is not None:
            point = typed  # the typed sizes win; the click only says which side
        self.points.append(point)
        if self.placer is not None:
            self.placer.points = list(self.points)
        if len(self.points) < self.clicks:
            self._show_hint()
            self._show_placing_boxes(self.points, point)
            return
        self._placed(list(self.points))
        for key, value in self.locked.items():  # a size typed while placing stays
            if key in self.fields:
                self.options[key] = value
        self.locked = {}
        self._stop_placing()
        self.state = "ready"
        # Fusion: once the shape is placed the next number is its height (READY_KEY),
        # wherever the mouse was left: see typing_box().
        self._placed_at = pointer.global_pos()
        self.info.setText("")
        self._show_fields()
        self._changed(new_geometry=True)

    def typing_box(self):
        """The value box a number typed over the 3D view goes to. Right after the shape was
        placed, and until the mouse moves, that is the READY_KEY's box (a Box's Height):
        the mouse may have been left on another arrow (the Width's, where the rectangle
        ended), and "31.8, Tab, 15.8, Enter, 9.6" then put the 9.6 into the Width."""
        box = super().typing_box()
        if not self._just_placed():
            return box
        try:
            ready = self.value_boxes.boxes.get(self.READY_KEY)
            if ready is not None and ready.isVisible():
                self.value_boxes.used(self.READY_KEY)
                return ready
            return None  # its box is off the screen: its field (typing_field)
        except Exception:
            pass
        return box

    def _just_placed(self):
        """True right after the shape was placed, until the mouse moves."""
        at = getattr(self, "_placed_at", None)
        if at is None:
            return False
        try:
            if pointer.global_pos() != at:
                self._placed_at = None
                return False
        except Exception:
            return False
        return True

    def _show_hint(self):
        self.info.setText(self.HINTS[min(len(self.points), len(self.HINTS) - 1)])

    CIRCLE_KEY = ""  # the diameter the second click gives (Cylinder, Torus, Coil)

    def _typed_point(self, points, mouse):
        """The next click as the sizes typed while placing make it (`mouse` only gives the
        side), or None when the click itself is needed. For a circle (CIRCLE_KEY): a
        diameter typed after the centre click wins; the mouse only gives the direction
        (Fusion: click the centre, type the diameter, Enter)."""
        key = self.CIRCLE_KEY
        if not key or len(points) != 1 or key not in self.locked:
            return None
        radius = self.locked_size(key, 0.0) / 2.0
        if radius <= 0.0:
            return None
        return on_circle(points[0], mouse, radius)

    def _circle_radius(self, points, mouse):
        """The radius the circle being placed has: typed (CIRCLE_KEY), else to the mouse."""
        typed = self.locked_size(self.CIRCLE_KEY, None) if self.CIRCLE_KEY else None
        if typed is not None:
            return typed / 2.0
        return math.hypot(mouse[0] - points[0][0], mouse[1] - points[0][1])

    def _live_diameter(self, points, mouse, field):
        """The diameter field follows the mouse while placing, unless one was typed."""
        if points and self.CIRCLE_KEY not in self.locked:
            self.set_field(field, 2.0 * self._circle_radius(points, mouse))

    def _finish_placing(self):
        """Enter while placing, after the sizes were typed (Fusion: type the length and
        width, Enter): the shape is placed as if clicked. True if it was."""
        if self.state != "place" or self.placer is None or len(self.points) != self.clicks - 1:
            return False
        mouse = self.placer.mouse or (self.points[-1] if self.points else None)
        if mouse is None:
            return False
        point = self._typed_point(self.points, mouse)
        if point is None:
            return False
        self._clicked(point)
        return self.state == "ready"

    def locked_size(self, key, default):
        """A size typed while placing (positive), else `default`."""
        value = self.locked.get(key)
        return abs(float(value)) if value is not None and abs(float(value)) > 1e-9 else default

    # -- changes --------------------------------------------------------------------------------------------
    @safe
    def _typed(self, key, value):
        if self._quiet:
            return
        if self.state == "ready" and key in self.NO_LIMIT_KEYS:
            self.limit_forget()
        elif self.state == "ready" and key in self.fields:
            formula = bool(self.options.get("expressions", {}).get(key))
            held = self.limit_edit(key, value, "formula" if formula else "typed")
            if held != value:  # the box shows it now, or once it is left
                value_limits.show_held(self.limit_shower, key, self.fields[key], value, held)
                value = held
        self.options[key] = value
        if self.state in ("plane", "place"):
            # Fusion: a size typed while placing is kept; the clicks give the rest (it was
            # overwritten by the next mouse move and the clicks: found by the primitives QA).
            self.locked[key] = value
            if self.placer is not None:
                self.placer.redraw()
                if self.placer.mouse is not None:
                    self._show_placing_boxes(self.points, self.placer.mouse)
            return
        handle = self.handles.get(key)
        if handle is not None:
            handle.set_value(value)
        self._changed(new_geometry=True)

    # -- shared drawing helpers ------------------------------------------------------------------------
    def _mark(self):
        """Half the size of the + drawn at the mouse while placing (a few pixels)."""
        try:
            # While placing, the plane's frame was worked out when placing began (the same
            # call); working it out again on every mouse move ran an attachment solve each time.
            placer = getattr(self, "placer", None)
            if placer is not None:
                frame = placer.frame
            else:
                frame = primitives.global_frame(self.ref, self.options)
            return 6.0 * view_scale(Gui.ActiveDocument.ActiveView, frame.Base)
        except Exception:
            return 1.0

    def _circle_outline(self, points, mouse):
        if not points:
            return cross_points(mouse[0], mouse[1], self._mark())
        cx, cy = points[0]
        r = self._circle_radius(points, mouse)
        return [circle_points(cx, cy, r)] + cross_points(cx, cy, self._mark())

    def _height_value(self, field, value):
        value = design_units.dragged(value, self.doc)
        if abs(value) < 0.01:
            value = 0.01 if value >= 0 else -0.01
        self.options["height"] = value
        self.set_field(field, value)

    def _size_value(self, key, field, value):
        value = max(MIN_SIZE, round(value, 2))
        self.options[key] = value
        self.set_field(field, value)

    @safe
    def _choice(self, *_):
        if self._quiet:
            return
        self._collect()
        self._changed(new_geometry=True)

    @safe
    def _operation_picked(self, _index):
        self.user_picked_operation = True
        self._changed()
        self._show_bodies_row()

    def _home_body(self):
        """The plane's or face's body, else the dialog's."""
        return primitives.owner_body(self.ref[0]) if self.ref else self.body

    def _work_body(self):
        """The body the step acts on: the one it goes into (options["into"]: Fusion cuts
        the body the shape is pushed into), else the plane's or face's body."""
        return primitives.work_body(self._home_body(), self.options, self.doc)

    def _tested(self):
        """_tool(), once for each change."""
        return self._solid.of(self._made_of(), self._tool)

    def _picks(self):
        return self.ref

    def _into(self):
        """(the operation the rule proposes, [bodies the step goes into, most first],
        [bodies of the active component it touches]) for the step as the dialog shows it
        (extrude_bodies.auto_into); None when it cannot be told yet. Asked in steps. Subclasses."""
        tool = self._tested()
        if tool is None:
            return None
        return (yield from extrude_bodies.auto_into_in_steps(self.doc, tool, self.target))

    def _proposal(self):
        """Until the person picks one, the operation Fusion proposes. Every shown body
        counts, of any component (extrude_bodies_core.operation_into): pushed into the
        block beside its plane's body, a box cuts that block; before 2026-12-17 only the
        plane's body counted and it stayed a New Body or a Join. The body the step acts on
        is the one it goes into (one_body), for an operation the person picked too; a step
        being edited stays in its body. A hidden body never counts (wave 7, fix-9).
        Asked in steps (proposed_operation.py); None: nothing to propose."""
        if self.editing or self.ref is None or self.state != "ready":
            return None  # (an edited step keeps its operation and its body)
        try:
            return (yield from self._into())
        except Exception:
            return None  # (sizes that make no shape yet: decided once they do)

    def _proposed(self, found):
        if found is None:
            return
        wanted, into, joinable = found
        if not self.user_picked_operation:
            wanted = self._auto(wanted)
            if wanted != self.options["operation"]:
                self.options["operation"] = wanted
                self._quiet = True
                set_combo(self.operation, wanted)
                self._quiet = False
        home = self._home_body()
        body = bodies_core.one_body(self.options["operation"], home, into, joinable)
        if body is None or body is home:
            self.options.pop("into", None)
        else:
            self.options["into"] = body.Name

    def _changed(self, new_geometry=False):
        self._collect()
        self._hold_collected()
        self.options["operation"] = self.operation.currentData()
        # (the operation proposed asks every body in the way: decided when the preview is rebuilt, so the digits of
        # a typed value and the moves of a drag do not each wait for it)
        self._propose_anew()
        self.dirty = True
        if new_geometry:
            self._geometry_changed = True
        self.schedule()

    def _recompute(self):
        if self._closed:
            return  # a change that arrived as the dialog closed
        try:
            if self.doc.Recomputing:
                self._timer.start()  # FreeCAD is still busy: try again shortly
                return
            if self.limit_waits():
                return  # the search of the largest value that fits previews when it ends
            if self.dirty and self.state == "ready":
                if self._proposal_waits():
                    return  # (it comes back in the next turn)
                self.dirty = False
                self._apply()
            preview.recompute(self.doc)
            self.show_status()
            if self._geometry_changed or self._handles_wrong():
                self._geometry_changed = False
                self._make_handles()
        except Exception as exc:
            self.message.setText("⚠ " + str(exc))

    def _apply(self):
        """The change worked in: the operation proposed for it (once: a value held at the largest that works
        keeps it), then the step."""
        with self._solid:
            self._propose()
            self._apply_now()

    def _apply_now(self):
        """Build the step; a value just dragged or typed past what fits is held at the
        largest that works and built again (value_limits). One value is held per refusal;
        while the build of it is refused too (two sizes typed past what fits before the
        preview caught up), the next value edited is held."""
        self._apply_once()
        if self.ref is None:
            return
        held = None
        for _ in range(len(self.fields) + 1):
            held = self.limit_refuse(self.error) if self.error else None
            if held != "again":
                break
            self._apply_once()
        if held == "later":
            # looked for one trial per event-loop turn; its end builds the held value
            self.dirty = True
            self.error = ""
            return
        if not self.error:
            self.limit_good()
        if self.error:
            self.error = self.limit_hint(self.error)

    def _apply_once(self):
        if self.ref is None:
            return
        operation = self.options["operation"]
        try:
            before = self.target
            self._test_bodies()
            self.target = self._build_beside_hidden(self.bodies_row.for_build(operation))
            self.error = ""
            if before is None or self.target is not before:
                self._geometry_changed = True
        except (PrimitiveError, ValueError) as exc:
            self.error = str(exc)
        except Exception as exc:
            self.error = tr("This {shape} cannot be built: {error}", shape=primitives.word(self.title), error=str(exc))
        self.bodies_row.built(self.target)
        self.bodies_row.show_cut(operation, bool(self.error))
        self._show_bodies_row()
        # (never over the person's own choice: that stays as picked, with the reason
        # it cannot be built beside it; extrude_ui does the same)
        if self.error and self.target is not None and not self.user_picked_operation:
            actual = self._feature_operation()
            if actual != self.options["operation"]:
                self.options["operation"] = actual
                self._quiet = True
                set_combo(self.operation, actual)
                self._quiet = False

    def _build_beside_hidden(self, found=None):
        """_build(), leaving a hidden work body alone (wave 7, fix-9 / fix-10): a Cut or
        Intersect picked by hand is refused with the reason (it cut the hidden body, unseen),
        a Join makes a new body and says why (bodies_row_ui.hidden_work_body). `found`: the
        bodies of the Bodies to Cut row (None: its own body only), given to the build as
        options["bodies"] for that build only."""
        operation = self.options["operation"]
        built, refusal, self.hidden_note = bodies_row_ui.hidden_work_body(
            self, self._work_body(), operation, self._tested
        )
        if refusal:
            raise PrimitiveError(refusal)
        if built == operation and found is not None:
            self.options[primitive_bodies.KEY] = found
        elif built != operation:
            self.options["operation"] = built  # (the box keeps showing the person's choice)
        try:
            return self._build()
        finally:
            self.options["operation"] = operation
            self.options.pop(primitive_bodies.KEY, None)

    # -- Bodies to Cut ------------------------------------------------------------------------------
    def _test_bodies(self):
        """Which bodies the shape is in, as it is now (the row follows every drag)."""
        if self.options.get("operation") not in primitive_bodies.OPERATIONS:
            return
        self.bodies_row.update(self._tested, self.target)

    def _start_bodies_row(self):
        """Editing: the row starts from the bodies the step was saved with, as Revolve's
        does. Without a test it showed the step's own body only until the first change
        (an edited Box that cuts Plate1 and Plate2 listed Plate1)."""
        try:
            self._test_bodies()
        except Exception as exc:
            warn("%s bodies: %s" % (self.title, exc))
        self._show_bodies_row()

    def _show_bodies_row(self):
        row = getattr(self, "bodies_row", None)
        if row is None:
            return
        row.show(
            self.options.get("operation"),
            self.bodies_active,
            self.ref is not None and self.state == "ready",
        )

    def _feature_operation(self):
        try:
            return self._read(self.target)[1]["operation"]
        except Exception:
            return self.options["operation"]

    def feature(self):
        return self.target

    def show_status(self):
        try:
            self._show_status_now()
        finally:
            self.limit_ok_state()  # OK greyed while a refusal no size can cure stays

    def _show_status_now(self):
        value_limits.show_note(getattr(self, "limit_label", None), "")
        if self.state == "ready":
            self.info.setText(getattr(self, "hidden_note", ""))  # (empty otherwise when ready)
        if self.formula_error:
            self.message.setText("⚠ " + self.formula_error)
            return
        if self.error:
            self.message.setText("⚠ " + self.error)
            return
        text = _plain(preview.failure(self.target)) or self._problem()
        self.message.setText("⚠ " + text if text else "")
        value_limits.show_note(getattr(self, "limit_label", None), "" if text else self.limits.note)

    # -- sizes past what fits (value_limits.LimitedValues) ------------------------------------------
    def limit_check(self, options):
        """Raise when the values cannot make the shape (pure: no document). Subclasses."""
        primitives.check(self.kind, options)

    def limit_key(self, what):
        options = {k: v for k, v in self.options.items() if k not in (what, "x", "y")}
        return value_limits.make_key(self.kind, options, what)

    def limit_works(self, what):
        options = dict(self.options)

        def works(value):
            trial = dict(options)
            trial[what] = value
            self.limit_check(trial)
            return True

        return works

    def limit_value(self, what):
        return float(self.options.get(what, 0.0))

    def limit_name(self, what):
        """What the note calls a size held when it names it: its box's label."""
        return getattr(self, "field_labels", {}).get(what, what)

    def limit_unit(self, what):
        field = self.fields.get(what)
        unit = getattr(field, "unit", "mm")
        return "mm" if unit is None else unit  # "": a count (a coil's turns), no unit

    def limit_set(self, what, value):
        self.options[what] = value
        field = self.fields.get(what)
        if field is not None:
            value_limits.show_held(self.limit_shower, what, field, field.value(), value)
        handle = self.handles.get(what)
        if handle is not None:
            try:
                handle.set_value(value)
            except Exception:
                pass

    def _hold_collected(self):
        """Values read back from the boxes (a number being typed) held at the limits known
        for them; a formula's value is never held."""
        expressions = self.options.get("expressions", {})
        for key in self.fields:
            if key in self.NO_LIMIT_KEYS:
                continue
            if key in self.options and not expressions.get(key):
                try:
                    self.options[key] = self.limit_held(key, float(self.options[key]))
                except (TypeError, ValueError):
                    pass

    def _problem(self):
        """A cut that misses or takes everything, separate pieces (FreeCAD says nothing), or
        a body of the Bodies to Cut row it cannot change (an Intersect that misses it)."""
        said = primitives.problem(self.target, primitives.the_word(self.title))
        if said or self.target is None:
            return said
        kind, reason = primitive_bodies.problem(self.target)
        return reason if kind == "error" else ""

    # -- formulas (preview.FormulaInput calls these) -------------------------------------------------------
    def formula_typed(self, key, text, value):
        self.formula_error = ""
        self.options.setdefault("expressions", {})[key] = text
        self._typed(key, value)
        self.show_formulas()

    def formula_cleared(self, key):
        self.formula_error = ""
        if self.options.get("expressions", {}).pop(key, None) is not None:
            self.show_formulas()
            self._changed()

    def formula_failed(self, key, text):
        self.formula_error = text
        self.message.setText("⚠ " + text)

    def show_formulas(self):
        rows = [
            tfmt("{name} = {value}", name=FORMULA_NAMES.get(k) or k.replace("_", " ").capitalize(), value=v)
            for k, v in sorted(self.options.get("expressions", {}).items())
            if v
        ]
        self.formulas.setText(tjoin("\n", rows))

    def drop_formula(self, key):
        if self.options.get("expressions", {}).pop(key, None) is not None:
            self.show_formulas()

    # -- handles ------------------------------------------------------------------------------------------
    def _handle_at(self, position):
        return any(h.hit(position) for h in self.handles.values())

    def _handle_busy(self):
        return any(h.busy() for h in self.handles.values())

    def _remove_handles(self):
        for handle in self.handles.values():
            try:
                handle.remove()
            except Exception:
                pass
        self.handles = {}

    def _handles_wrong(self):
        if any(h.dragging() for h in self.handles.values()):
            return False
        wanted = {spec[0] for spec in self._specs()}
        return set(self.handles) != wanted

    def _specs(self):
        if self.state != "ready" or self.ref is None or self.target is None:
            return []
        try:
            return self._handle_specs()
        except Exception as exc:
            warn("%s handles: %s" % (self.title, exc))
            return []

    def _lowest(self, name):
        """The smallest value the handle `name` gives, None when less than 0 is the other
        side (taskui.BoxCarrier.stopped)."""
        return MIN_SIZE if name in self.SIZES else None

    HANDLE_PIXELS = 26.0  # Fusion's arrows keep their size on screen

    def handle_size(self):
        try:
            frame = primitives.global_frame(self.ref, self.options)
            o = self.options
            at = frame.multVec(App.Vector(float(o.get("x", 0)), float(o.get("y", 0)), 0))
            return self.HANDLE_PIXELS * view_scale(Gui.ActiveDocument.ActiveView, at)
        except Exception:
            return 5.0

    def _make_handles(self):
        if self._closed:
            return
        if any(h.dragging() for h in self.handles.values()):
            return  # never pull a handle from under the mouse
        self._remove_handles()
        specs = self._specs()
        if not specs:
            return
        size = self.handle_size()
        for name, origin, direction, value, scale, on_drag in specs:
            try:
                self.handles[name] = LinearHandle(
                    origin,
                    direction,
                    value,
                    size,
                    on_drag=lambda v, n=name, f=on_drag: self._handle_dragged(n, f, v),
                    on_release=lambda v, n=name, f=on_drag: self._handle_released(n, f, v),
                    scale=scale,
                    name=name,
                    lowest=lambda n=name: self._lowest(n),
                )
                self._attach_box(name)
            except Exception as exc:
                warn("%s handle %s unavailable: %s" % (self.title, name, exc))

    def _attach_box(self, name):
        """The value box next to the handle `name`: it shows its field's text and takes a
        value or formula typed in it (as the field does)."""
        field = self._visible_field(name)
        if field is None:
            return None
        return self.value_boxes.attach(
            self.handles.get(name),
            name,
            lambda: field.widget.text(),
            lambda text: self._box_typed(name, text),
        )

    def _box_typed(self, name, text):
        if self._closed:
            return
        self._last_handle = name
        for formula in getattr(self, "formula_inputs", []):
            if formula.key == name:
                formula.take(text)
                return
        field = self.fields.get(name)
        if field is None:
            return
        try:
            value = field.parse(text.strip().lstrip("="))
        except ValueError as exc:
            self.message.setText("⚠ " + str(exc))
            return
        field.take(value)

    @safe
    def _handle_dragged(self, name, apply, value):
        self._last_handle = name  # a number typed over the view now goes to its field
        self.drop_formula(name)
        before = self.options.get(name)
        apply(value)
        if self._hold_dragged(name) and before == self.options.get(name):
            self.show_status()  # held at the limit: nothing to rebuild
            return
        self._changed()

    @safe
    def _handle_released(self, name, apply, value):
        apply(value)
        self._hold_dragged(name)
        self._changed(new_geometry=True)

    def _hold_dragged(self, name):
        """The value a handle was dragged to, held at the largest that fits (the handle stops
        there too). True when it was held."""
        if name not in self.fields or name not in self.options or name in self.NO_LIMIT_KEYS:
            return False
        value = float(self.options[name])
        held = self.limit_edit(name, value, "dragged")
        if held == value:
            return False
        self.options[name] = held
        self.set_field(self.fields[name], held)
        handle = self.handles.get(name)
        if handle is not None:
            handle.set_value(held)
        return True

    def set_field(self, field, value):
        self._quiet = True
        try:
            field.set_value(value)
        finally:
            self._quiet = False

    # -- OK / Cancel ------------------------------------------------------------------------------------------
    @extrude_finish.speaking
    def accept(self):
        try:
            return self._accept()
        except Exception as exc:
            warn("%s OK: %s" % (self.title, exc))
            self.message.setText("⚠ " + str(exc))
            return False

    def _accept(self):
        self.limit_accept()  # a limit search still running ends now
        try:
            return self._accept_now()
        finally:
            self.limit_accepted()

    def _accept_now(self):
        if self.target is None and self._finish_placing():
            return False  # placed from the typed sizes; the dialog stays for the next value
        if self.target is None:
            if self.ref is None:
                text = tr("Pick a plane or a flat face first.")
            elif self.state == "place":
                text = self.HINTS[min(len(self.points), len(self.HINTS) - 1)]
            else:
                text = self.error or tr("This {shape} cannot be built.", shape=primitives.word(self.title))
            self.message.setText("⚠ " + text)
            return False
        if self.formula_error:
            self.message.setText("⚠ " + self.formula_error)
            return False
        self._timer.stop()
        if self.dirty:
            self.dirty = False
            self._apply()
        if self.error:
            self.message.setText("⚠ " + self.error)
            return False
        preview.recompute(self.doc)
        text = _plain(preview.failure(self.target)) or self._problem()
        if text:
            self.message.setText("⚠ " + text)
            return False
        feature = self.target
        self._finishing(feature)
        self.cleanup()
        preview.end_transaction(self.doc)
        self._close()
        body = primitives.owner_body(feature)
        if body is not None and body is not commands.active_body():
            # its (new) body and component; never another component's body a Cut changed
            extrude_finish.activate_result(body, self.options.get("operation"))
        log("%s done" % self.title)
        return True

    def _finishing(self, feature):
        """Just before OK closes the dialog (Pipe hides its path sketch here)."""

    def finish(self):
        """Another command starts: keep the shape if it can be kept, else drop it. A shape
        not placed yet is dropped (Enter would place it from typed sizes and wait for the
        height: never as a side effect of another command)."""
        if self.target is None:
            self.reject()
            return
        super().finish()

    def reject(self):
        try:
            self._timer.stop()
            self.cleanup()
            preview.end_transaction(self.doc, abort=True)
            preview.recompute_changed(self.doc)
        except Exception as exc:
            warn("%s Cancel: %s" % (self.title, exc))
        try:
            self._close()
        except Exception as exc:
            warn("%s Cancel: %s" % (self.title, exc))
        return True

    def cleanup(self):
        self.limit_cancel()
        value_limits.busy(self, False)
        self._unwatch()
        self.escape.remove()
        self.undo_guard.remove()
        self.enter.remove()
        self._remove_typing()
        self._remove_handles()
        self.value_boxes.discard()
        try:
            self.bodies_row.cleanup()
        except Exception as exc:
            warn("%s bodies: %s" % (self.title, exc))
        super().cleanup()


PLAIN = (
    ("multiple solids", tr("This would make separate solids. Use New Body or move it onto the part.")),  # no-tr
    ("command not done", tr("These sizes cannot make this shape. Change them.")),  # no-tr
    ("not a solid", tr("Nothing is left: it does not touch the body here.")),  # no-tr
)


def _plain(text):
    for needle, said in PLAIN:
        if needle.lower() in (text or "").lower():
            return said
    return known_text(text)


# -- Box ---------------------------------------------------------------------------------------------------------
class BoxPanel(PlacedPanel):
    COUNTS_FRONT = True
    HAS_OFFSET = True
    FORMULA_KEYS = ("length", "width", "height", "offset")
    TYPE_ORDER = ("length", "width", "height")
    READY_KEY = "height"
    title = tr("Box")
    icon = "box"
    kind = "box"
    clicks = 2
    last = None
    HINTS = (
        tr("Click the first corner on the plane."),
        tr("Click the opposite corner, or type Length and Width and press Enter."),
    )

    def _build_fields(self, form):
        self.length, _ = self.distance_field(form, tr("Length"), "length", name="Fission180Box_length")
        self.width, _ = self.distance_field(form, tr("Width"), "width", name="Fission180Box_width")
        self.height, _ = self.distance_field(form, tr("Height"), "height", name="Fission180Box_height")

    def _show_fields(self):
        self._quiet = True
        try:
            self.length.set_value(self.options["length"])
            self.width.set_value(self.options["width"])
            self.height.set_value(self.options["height"])
            self._show_offset()
            set_combo(self.operation, self.options["operation"])
        finally:
            self._quiet = False
        self.show_formulas()

    def _collect(self):
        self.options["length"] = abs(self.length.value())
        self.options["width"] = abs(self.width.value())
        self.options["height"] = self.height.value()
        self.options["offset"] = self.offset.value()

    def _corner(self, first, mouse):
        """The opposite corner for the mouse at `mouse`: a typed Length / Width wins (the
        mouse then only says to which side of the first corner the box goes)."""
        (x0, y0), (mx, my) = first, mouse
        x1, y1 = mx, my
        length = self.locked_size("length", None)
        width = self.locked_size("width", None)
        if length is not None:
            x1 = x0 + (length if mx >= x0 else -length)
        if width is not None:
            y1 = y0 + (width if my >= y0 else -width)
        return x1, y1

    def _outline(self, points, mouse):
        if not points:
            return cross_points(mouse[0], mouse[1], self._mark())
        (x0, y0), (x1, y1) = points[0], self._corner(points[0], mouse)
        return [[(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]

    def _live(self, points, mouse):
        if points:
            x1, y1 = self._corner(points[0], mouse)
            if "length" not in self.locked:
                self.set_field(self.length, abs(x1 - points[0][0]))
            if "width" not in self.locked:
                self.set_field(self.width, abs(y1 - points[0][1]))

    def _typed_point(self, points, mouse):
        if len(points) == 1 and "length" in self.locked and "width" in self.locked:
            return self._corner(points[0], mouse)
        return None

    def _placing_spots(self, points, mouse):
        """Length in the middle of the side along the plane's first axis, Width in the
        middle of the side next to it (as Fusion shows them on the rectangle)."""
        if len(points) != 1:
            return []
        (x0, y0), (x1, y1) = points[0], self._corner(points[0], mouse)
        return [
            ("length", ((x0 + x1) / 2.0, y0), (x0, y0), (x1, y0)),
            ("width", (x1, (y0 + y1) / 2.0), (x1, y0), (x1, y1)),
        ]

    def _placed(self, points):
        (x0, y0), (x1, y1) = points[0], self._corner(points[0], points[1])
        length, width = abs(x1 - x0), abs(y1 - y0)
        if length < 1e-6 or width < 1e-6:
            # Two corners on one line: a square from the longer side, sized in the fields.
            side = max(length, width) or 10.0
            length = length or side
            width = width or side
        self.options.update(
            x=x0,
            y=y0,
            sx=1.0 if x1 >= x0 else -1.0,
            sy=1.0 if y1 >= y0 else -1.0,
            length=length,
            width=width,
            height=design_units.nice(min(length, width)),
        )

    def _side_value(self, key, side_key, field, value, side):
        """A Length or Width arrow pulled back through the first corner: the box goes over
        to the other side of that corner, as the rubber band did while placing (it grew
        back on the same side before, away from the arrow: found by the primitives QA)."""
        self.options[side_key] = side if value >= 0 else -side
        self._size_value(key, field, abs(value))

    def _handle_specs(self):
        o = self.options
        frame = primitives.global_frame(self.ref, self.options)
        u = frame.Rotation.multVec(App.Vector(1, 0, 0))
        v = frame.Rotation.multVec(App.Vector(0, 1, 0))
        n = frame.Rotation.multVec(App.Vector(0, 0, 1))
        sx, sy = float(o.get("sx", 1.0)), float(o.get("sy", 1.0))
        length, width, height = float(o["length"]), float(o["width"]), float(o["height"])
        corner = frame.multVec(App.Vector(float(o["x"]), float(o["y"]), 0))
        center = corner + u * (sx * length / 2.0) + v * (sy * width / 2.0)
        mid = n * (height / 2.0)
        return [
            ("height", center, n, height, 1.0, lambda v: self._height_value(self.height, v)),
            (
                "length",
                corner + v * (sy * width / 2.0) + mid,
                u * sx,
                length,
                1.0,
                lambda v, s=sx: self._side_value("length", "sx", self.length, v, s),
            ),
            (
                "width",
                corner + u * (sx * length / 2.0) + mid,
                v * sy,
                width,
                1.0,
                lambda v, s=sy: self._side_value("width", "sy", self.width, v, s),
            ),
        ]


# -- Cylinder ----------------------------------------------------------------------------------------------------
class CylinderPanel(PlacedPanel):
    COUNTS_FRONT = True
    HAS_OFFSET = True
    FORMULA_KEYS = ("diameter", "height", "offset")
    TYPE_ORDER = ("diameter", "height")
    READY_KEY = "height"
    CIRCLE_KEY = "diameter"
    title = tr("Cylinder")
    icon = "cylinder"
    kind = "cylinder"
    clicks = 2
    last = None
    HINTS = (
        tr("Click the centre on the plane."),
        tr("Click a point on the circle, or type the Diameter and press Enter."),
    )

    def _build_fields(self, form):
        self.diameter, _ = self.distance_field(
            form, tr("Diameter"), "diameter", name="Fission180Cylinder_diameter"
        )
        self.height, _ = self.distance_field(
            form, tr("Height"), "height", name="Fission180Cylinder_height"
        )

    def _show_fields(self):
        self._quiet = True
        try:
            self.diameter.set_value(self.options["diameter"])
            self.height.set_value(self.options["height"])
            self._show_offset()
            set_combo(self.operation, self.options["operation"])
        finally:
            self._quiet = False
        self.show_formulas()

    def _collect(self):
        self.options["diameter"] = abs(self.diameter.value())
        self.options["height"] = self.height.value()
        self.options["offset"] = self.offset.value()

    def _outline(self, points, mouse):
        return self._circle_outline(points, mouse)

    def _live(self, points, mouse):
        self._live_diameter(points, mouse, self.diameter)

    def _placed(self, points):
        (cx, cy), (px, py) = points
        diameter = 2.0 * math.hypot(px - cx, py - cy)
        self.options.update(x=cx, y=cy, diameter=diameter, height=design_units.nice(diameter))

    def _handle_specs(self):
        o = self.options
        frame = primitives.global_frame(self.ref, self.options)
        u = frame.Rotation.multVec(App.Vector(1, 0, 0))
        n = frame.Rotation.multVec(App.Vector(0, 0, 1))
        center = frame.multVec(App.Vector(float(o["x"]), float(o["y"]), 0))
        height = float(o["height"])
        return [
            ("height", center, n, height, 1.0, lambda v: self._height_value(self.height, v)),
            (
                "diameter",
                center + n * (height / 2.0),
                u,
                float(o["diameter"]),
                0.5,
                lambda v: self._size_value("diameter", self.diameter, v),
            ),
        ]


# -- Sphere --------------------------------------------------------------------------------------------------------
class SpherePanel(PlacedPanel):
    COUNTS_FRONT = True
    HAS_OFFSET = True
    FORMULA_KEYS = ("diameter", "offset")
    TYPE_ORDER = ("diameter",)
    READY_KEY = "diameter"
    title = tr("Sphere")
    icon = "sphere"
    kind = "sphere"
    clicks = 1
    last = None
    HINTS = (tr("Click the centre on the plane."),)

    def _build_fields(self, form):
        self.diameter, _ = self.distance_field(
            form, tr("Diameter"), "diameter", name="Fission180Sphere_diameter"
        )

    def _show_fields(self):
        self._quiet = True
        try:
            self.diameter.set_value(self.options["diameter"])
            self._show_offset()
            set_combo(self.operation, self.options["operation"])
        finally:
            self._quiet = False
        self.show_formulas()

    def _collect(self):
        self.options["diameter"] = abs(self.diameter.value())
        self.options["offset"] = self.offset.value()

    def _outline(self, points, mouse):
        return cross_points(mouse[0], mouse[1], self._mark())

    def _placed(self, points):
        cx, cy = points[0]
        try:
            view = Gui.ActiveDocument.ActiveView
            frame = primitives.global_frame(self.ref, self.options)
            pixel = view_scale(view, frame.multVec(App.Vector(cx, cy, 0)))
            width = view.getSize()[0] * pixel
            diameter = design_units.nice(width / 8.0)
        except Exception:
            diameter = 10.0
        self.options.update(x=cx, y=cy, diameter=diameter)

    def _handle_specs(self):
        o = self.options
        frame = primitives.global_frame(self.ref, self.options)
        u = frame.Rotation.multVec(App.Vector(1, 0, 0))
        center = frame.multVec(App.Vector(float(o["x"]), float(o["y"]), 0))
        return [
            (
                "diameter",
                center,
                u,
                float(o["diameter"]),
                0.5,
                lambda v: self._size_value("diameter", self.diameter, v),
            )
        ]


# -- Torus ----------------------------------------------------------------------------------------------------------
class TorusPanel(PlacedPanel):
    COUNTS_FRONT = True
    HAS_OFFSET = True
    FORMULA_KEYS = ("inner_diameter", "torus_diameter", "offset")
    TYPE_ORDER = ("inner_diameter", "torus_diameter")
    READY_KEY = "torus_diameter"
    CIRCLE_KEY = "inner_diameter"
    title = tr("Torus")
    icon = "torus"
    kind = "torus"
    clicks = 2
    last = None
    HINTS = (
        tr("Click the centre on the plane."),
        tr("Click a point on the inner circle, or type the Inner Diameter and press Enter."),
    )

    def _build_fields(self, form):
        self.inner, _ = self.distance_field(
            form, tr("Inner Diameter"), "inner_diameter", name="Fission180Torus_inner"
        )
        self.tube, _ = self.distance_field(
            form, tr("Torus Diameter"), "torus_diameter", name="Fission180Torus_tube"
        )
        self.position = combo(POSITION_LABELS, self.options["position"], "Fission180Torus_position")
        form.addRow(tr("Position"), self.position)
        self.position.currentIndexChanged.connect(self._choice)

    def _show_fields(self):
        self._quiet = True
        try:
            self.inner.set_value(self.options["inner_diameter"])
            self.tube.set_value(self.options["torus_diameter"])
            set_combo(self.position, self.options["position"])
            self._show_offset()
            set_combo(self.operation, self.options["operation"])
        finally:
            self._quiet = False
        self.show_formulas()

    def _collect(self):
        self.options["inner_diameter"] = abs(self.inner.value())
        self.options["torus_diameter"] = abs(self.tube.value())
        self.options["position"] = self.position.currentData()
        self.options["offset"] = self.offset.value()

    def _outline(self, points, mouse):
        return self._circle_outline(points, mouse)

    def _live(self, points, mouse):
        self._live_diameter(points, mouse, self.inner)

    def _placed(self, points):
        (cx, cy), (px, py) = points
        inner = 2.0 * math.hypot(px - cx, py - cy)
        self.options.update(
            x=cx, y=cy, inner_diameter=inner, torus_diameter=design_units.nice(inner / 5.0)
        )

    def _handle_specs(self):
        o = self.options
        frame = primitives.global_frame(self.ref, self.options)
        u = frame.Rotation.multVec(App.Vector(1, 0, 0))
        n = frame.Rotation.multVec(App.Vector(0, 0, 1))
        center = frame.multVec(App.Vector(float(o["x"]), float(o["y"]), 0))
        major, _minor = primitives.torus_radii(o)
        return [
            (
                "inner_diameter",
                center,
                u * -1.0,
                float(o["inner_diameter"]),
                0.5,
                lambda v: self._size_value("inner_diameter", self.inner, v),
            ),
            (
                "torus_diameter",
                center + u * major,
                n,
                float(o["torus_diameter"]),
                0.5,
                lambda v: self._size_value("torus_diameter", self.tube, v),
            ),
        ]


# -- view provider of the intersect feature ------------------------------------------------------------------------
class ViewProviderPrimitive:
    """View provider of the Intersect primitive (a Fission 180 feature)."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        kind = primitives.kind_of(getattr(self, "Object", None)) or "box"
        return ui_icon_path(kind)

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        edit(vobj.Object)
        return True

    def unsetEdit(self, vobj, mode=0):
        return None

    def doubleClicked(self, vobj):
        edit(vobj.Object)
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


# -- commands ------------------------------------------------------------------------------------------------------
PANELS = {"box": BoxPanel, "cylinder": CylinderPanel, "sphere": SpherePanel, "torus": TorusPanel}
TIPS = {
    "box": tr("Box: pick a plane or flat face, click two corners, drag the height. Join, cut, "
    "intersect or new body"),
    "cylinder": tr("Cylinder: pick a plane or flat face, click the centre and the circle, drag "
    "the height"),
    "sphere": tr("Sphere: pick a plane or flat face and click the centre; drag the diameter"),
    "torus": tr("Torus: pick a plane or flat face, click the centre and the inner circle; set the "
    "torus diameter and position"),
}


def start(panel_class, doc=None):
    """Open a placing dialog (finishing whatever is open first)."""
    if not commands.finish_open_dialog():
        return None
    if App.ActiveDocument is None:
        App.newDocument("Design")
    panel = panel_class(doc or App.ActiveDocument)
    Gui.Control.showDialog(panel)
    log("%s started" % panel_class.title.lower())
    return panel


class PrimitiveCommand:
    kind = "box"

    def GetResources(self):
        return {
            "MenuText": primitives.TITLES[self.kind],
            "ToolTip": TIPS[self.kind],
            "Pixmap": ui_icon_path(self.kind),
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            start(PANELS[self.kind])
        except Exception as exc:
            warn("%s failed to start: %s" % (primitives.TITLES[self.kind], exc))


class BoxCommand(PrimitiveCommand):
    kind = "box"


class CylinderCommand(PrimitiveCommand):
    kind = "cylinder"


class SphereCommand(PrimitiveCommand):
    kind = "sphere"


class TorusCommand(PrimitiveCommand):
    kind = "torus"


def edit(feature):
    """Open the dialog on an existing box / cylinder / sphere / torus (timeline double-click).
    One FreeCAD's own primitive command made (no Fission 180 data) opens FreeCAD's panel."""
    try:
        if Gui.Control.activeDialog() and not commands.finish_open_dialog():
            return
        if not primitives.is_ours(feature):
            Gui.ActiveDocument.setEdit(feature.Name)
            return
        kind = primitives.kind_of(feature)
        Gui.Control.showDialog(PANELS[kind](feature.Document, feature=feature))
    except Exception as exc:
        warn("could not edit %s: %s" % (feature.Label, exc))


COMMANDS = {
    "Fission180_Box": BoxCommand,
    "Fission180_Cylinder": CylinderCommand,
    "Fission180_Sphere": SphereCommand,
    "Fission180_Torus": TorusCommand,
}
EDITORS = {}
for _word in primitives.NATIVE.values():
    EDITORS["PartDesign::Additive" + _word] = edit
    EDITORS["PartDesign::Subtractive" + _word] = edit
    EDITORS["Fission180::" + _word] = edit

try:  # FreeCAD forgets a formula's parameter link on undo + redo: put it back (undo_links.py)
    from . import undo_links

    undo_links.install()
except Exception as _exc:
    warn("formula re-linking unavailable: %s" % _exc)
