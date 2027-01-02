# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move/Copy (M) with Fusion's dialog, for bodies.

  Move Object   Bodies
  Objects       click the bodies to move (a click on a picked one drops it); bodies selected
                before M are taken at once
  Move Type     Free Move     drag the manipulator: three arrows move along X / Y / Z, three
                              curved handles turn about X / Y / Z (through the middle of the
                              bodies); or type X / Y / Z Distance and X / Y / Z Angle
                Translate     the three arrows, or X / Y / Z Distance
                Rotate        click an axis (one of the drawn origin axes, a straight edge, a
                              round edge or face), then drag the blue handle round it or type
                              the Angle
                Point to Point  click the point to move from, then the point to move to (a
                              corner, a circle's centre, the middle of a straight edge)
  Create Copy   the bodies stay; moved copies become new bodies

Live preview; OK / Enter keeps it as one "Move" step in the timeline (one undo step), Cancel /
Esc puts everything back; double-click the Move in the timeline to change it. The
manipulator is drawn over the part and grabbed even where the part is in front of it; it is
watched with a Qt timer (FreeCAD's own mouse callbacks only record the mouse). The document
side is move.py.

While a handle is dragged only the picture moves (move_live.py, as in Fusion): the moved
bodies are drawn where the handle puts them at the screen's frame rate, whatever their size;
the steps are rebuilt once, when the handle is let go (and for a typed value, a pick, OK).
"""

import math
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, drag_guard, handle_look, handles3d, increments, move, move_face
from . import modify_common as mc
from . import move_live, profile_pick
from . import protractor, taskui, ui_icon_path, warn
from .bodies_panel import BodyPanel, edit as _edit, start as _start
from .compat import QtCore, QtWidgets
from .taskui import BoxCarrier, DistanceField, ValueBoxes
from .neon_scene_core import Live
from .i18n import known_text, tfmt, tjoin, tr, trn

MOVE_TYPES = [
    (tr("Free Move"), "free"),
    (tr("Translate"), "translate"),
    (tr("Rotate"), "rotate"),
    (tr("Point to Point"), "point_to_point"),
    (tr("Point to Position"), "point_to_position"),
]
# Fusion's Move Object: bodies here, components in component_move_ui.ComponentMovePanel
# (the dialog switches between the two when the choice changes).
MOVE_OBJECTS = [(tr("Bodies"), "bodies"), (tr("Components"), "components"), (tr("Faces"), "faces")]
# Fusion's Translate > Direction: Design XYZ (the X / Y / Z Distances) or Pick Direction (an
# edge or axis, then one Distance along it). Fusion's third, Component XYZ, is not built.
DIRECTIONS = [(tr("Design XYZ"), "design"), (tr("Pick Direction"), "pick")]
# The values that stay when Move Object changes (Fusion keeps the move type and values).
CARRIED = ("move_type", "direction") + move.NUMBERS
AXES = (App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1))
COLORS = ((0.90, 0.30, 0.30), (0.35, 0.80, 0.35), (0.30, 0.55, 1.0))
HOVER = Live((1.0, 0.85, 0.35), "hot")
OVERLAY_CLICK_S = 0.8


# -- the manipulator ---------------------------------------------------------------------------------
class Triad(BoxCarrier):
    """Fusion's move manipulator: three arrows (X red, Y green, Z blue) and, for Free Move,
    three curved handles that turn about those axes. on_drag(kind, index, value) while
    dragging: kind "move" (value in mm along axis `index` since the press) or "turn" (degrees
    about it since the press); on_release() at the end.

    Fusion shows the value of the handle in use beside it (the distance along the arrow
    being dragged, the angle of the turn handle): the triad carries one value box
    (taskui.BoxCarrier) and moves it to the handle last dragged or under the mouse;
    on_handle((kind, index)) tells the dialog which one that is, so it gives the box that
    handle's field (X / Y / Z Distance or Angle).

    planes=True (the ANIMATION workspace's Transform Components) adds Fusion's plane
    handles: a square between each two arrows, in the colour of the axis it faces;
    dragging it moves in that plane: on_drag("plane", index, (du, dv)) with mm along the
    plane's two axes (AXES[(index + 1) % 3], AXES[(index + 2) % 3]) since the press.

    axes: three unit vectors at right angles instead of the design's X, Y and Z (Edit Form's
    Coordinate Space). scales=True (Edit Form) adds a cube past each arrow's tip and a ball in the
    middle: on_drag("scale", index, factor), index 3 for the ball (all three alike)."""

    SCALE_AT = 1.2  # a scale cube's place, in arrow lengths
    CUBE_PX = 9.0
    EVEN_PX = 150.0  # the ball in the middle: this many pixels up or to the right double the size

    PLANE_SPAN = (0.10, 0.28)  # a plane square from/to these parts of an arrow's length (inside
    # the turn handles' arcs and discs, clear of the arrows)

    POLL_MS = 30
    GRAB_PIXELS = 9.0

    def __init__(
        self,
        view,
        center,
        size,
        turns=True,
        on_drag=None,
        on_release=None,
        on_handle=None,
        planes=False,
        axes=None,
        scales=False,
        moves=True,
    ):
        from pivy import coin

        self.coin = coin
        self.view = view
        self.center = App.Vector(center)
        # The triad keeps its size on the screen (handle_look_core.TRIAD_PX from the centre
        # to an arrow's tip) whatever the part or the zoom: `size` (its old size in mm) is
        # no longer used; self.size is that length in mm now.
        self.size_hint = float(size)
        self.turns = turns
        self.planes = planes
        self.scales, self.moves = scales, moves  # (moves=False: no arrows, Edit Form's Rotation)
        self.axes = tuple(App.Vector(a) for a in axes or AXES)
        self.on_drag = on_drag
        self.on_release = on_release
        self.on_handle = on_handle
        self.in_use = None  # (kind, index): the handle the value box sits beside
        self._hover = None
        self._painted = None
        self._drag = None  # (kind, index); None or False when no drag
        self._drag_center = None
        self._start = None  # value at the press (mm along the axis / angle vector)
        self._pending = None
        self._last_angle = 0.0
        self._released = False
        self._last_event = 0.0
        self._mark = None  # the snap angle a turn sits on (protractor)
        self._wheel = protractor.Wheel()  # shown while a turn handle is held
        # mm per screen pixel, worked out once per look at the mouse or poll (the camera does
        # not change within one): every part of every handle asked it again, 24 times a poll
        self._mmpp = None
        self._caching = False
        # the handles' points on the screen, kept while the view and the triad are the same
        # (handle_at: every mouse move projected 36 points)
        self._kept_screen = None
        # on top of the part, like Fusion's manipulators (handle_look), drawn in pixels
        self.root = handle_look.top_root(coin)
        self.place = coin.SoTranslation()
        self.root.addChild(self.place)
        self.shapes = coin.SoSeparator()  # in pixels from the centre
        self.pixels = handle_look.PixelScale(coin, self.shapes, view, self.center)
        self.root.addChild(self.pixels.node)
        self.materials = {}  # (kind, index): its paint (set(hot))
        for i in range(3):
            if moves:
                self.materials[("move", i)] = self._arrow(coin, i)
            if turns:
                self.materials[("turn", i)] = self._turn_handle(coin, i)
            if planes:
                self.materials[("plane", i)] = self._plane_square(coin, i)
            if scales:
                self.materials[("scale", i)] = self._cube(coin, i)
        if scales:
            self.materials[("scale", 3)] = self._cube(coin, 3)
        self._paint()
        self.set_center(self.center)
        view.getSceneGraph().addChild(self.root)
        self.callbacks = [
            ("SoMouseButtonEvent", view.addEventCallback("SoMouseButtonEvent", self._button)),
            ("SoLocation2Event", view.addEventCallback("SoLocation2Event", self._moved)),
        ]
        self._timer = QtCore.QTimer()
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._timer.start()
        self._move_poll = taskui.poll_on_move(self._poll)  # dragged: polled on every mouse move

    # -- drawing -------------------------------------------------------------------------------
    @property
    def size(self):
        """Centre to an arrow's tip (mm) at the triad's place in the view now."""
        return self._mm(handle_look.core.TRIAD_PX)

    def _mm(self, pixels):
        """`pixels` on the screen in mm at the triad's centre."""
        scale = self._mmpp
        if scale is None:
            scale = handle_look.mm_per_px(self.view, self.center)
            if self._caching:
                self._mmpp = scale
        return handle_look.core.length_mm(scale, pixels)

    def _fresh(self, caching):
        """Start (True) or end (False) one look at the mouse or poll: the scale is worked
        out again on its first use."""
        self._mmpp = None
        self._caching = caching

    def _arrow(self, coin, index):
        """Axis `index`'s arrow (pixels, from the centre), in its axis colour."""
        core = handle_look.core
        sep = coin.SoSeparator()
        turn = coin.SoRotation()  # the arrow is built along +Y
        rot = App.Rotation(App.Vector(0, 1, 0), self.axes[index])
        turn.rotation.setValue(*rot.Q)
        sep.addChild(turn)
        arrow, paint = handle_look.arrow_shape(
            coin,
            COLORS[index],
            HOVER,
            length=core.TRIAD_PX,
            start=core.TRIAD_GAP * core.TRIAD_PX,
        )
        sep.addChild(arrow)
        self.shapes.addChild(sep)
        return paint

    def _frame(self, index):
        """Two directions spanning the plane a turn handle lies in (perpendicular to its axis)."""
        u = self.axes[(index + 1) % 3]
        v = self.axes[(index + 2) % 3]
        return u, v

    def arc_points(self, index, steps=16, radius=None):
        """A turn handle's arc relative to the centre (mm; `radius` in other units)."""
        u, v = self._frame(index)
        r = handle_look.core.TRIAD_RING * self.size if radius is None else radius
        return [
            u * (r * math.cos(a)) + v * (r * math.sin(a))
            for a in [math.radians(15 + 60.0 * i / steps) for i in range(steps + 1)]
        ]

    def _turn_handle(self, coin, index):
        """Turn handle `index`: an arc in its axis colour and a disc on it (pixels)."""
        core = handle_look.core
        sep = coin.SoSeparator()
        arc = handle_look.Line(coin, COLORS[index], width=core.TRIAD_RING_WIDTH_PX)
        ring = core.TRIAD_RING * core.TRIAD_PX
        arc.set_points([(p.x, p.y, p.z) for p in self.arc_points(index, radius=ring)])
        sep.addChild(arc.node)
        ball_at = coin.SoTranslation()
        mid = self.ball(index, radius=ring)
        ball_at.translation.setValue(mid.x, mid.y, mid.z)
        sep.addChild(ball_at)
        disc, disc_paint = handle_look.disc_shape(coin, COLORS[index], HOVER)
        sep.addChild(disc)
        self.shapes.addChild(sep)
        return _TurnPaint(arc, disc_paint, COLORS[index])

    def square_corners(self, index, size=None):
        """A plane handle's four corners relative to the centre (mm; `size`: another
        length for an arrow, e.g. pixels)."""
        u, v = self._frame(index)
        r = self.size if size is None else size
        a, b = self.PLANE_SPAN
        return [u * (r * x) + v * (r * y) for x, y in ((a, a), (b, a), (b, b), (a, b))]

    def _plane_square(self, coin, index):
        """Plane handle `index` (the plane facing axis `index`): a see-through square in its
        axis colour (pixels)."""
        sep = coin.SoSeparator()
        material = coin.SoMaterial()
        material.transparency.setValue(0.45)
        sep.addChild(material)
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING  # (both sides lit)
        sep.addChild(hints)
        coords = coin.SoCoordinate3()
        corners = self.square_corners(index, handle_look.core.TRIAD_PX)
        coords.point.setValues(0, 4, [(p.x, p.y, p.z) for p in corners])
        sep.addChild(coords)
        face = coin.SoFaceSet()
        face.numVertices.setValue(4)
        sep.addChild(face)
        self.shapes.addChild(sep)
        return _SquarePaint(material, COLORS[index])

    def _cube(self, coin, index):
        """Scale handle `index` (pixels): a cube on its axis; 3: the ball in the middle."""
        sep = coin.SoSeparator()
        if index < 3:
            at = coin.SoTranslation()
            way = self.axes[index] * (self.SCALE_AT * handle_look.core.TRIAD_PX)
            at.translation.setValue(way.x, way.y, way.z)
            sep.addChild(at)
            turn = coin.SoRotation()
            turn.rotation.setValue(*App.Rotation(App.Vector(0, 1, 0), self.axes[index]).Q)
            sep.addChild(turn)
            shape = coin.SoCube()
            for side in (shape.width, shape.height, shape.depth):
                side.setValue(self.CUBE_PX)
            colour = COLORS[index]
        else:
            shape, colour = coin.SoSphere(), (0.88, 0.90, 0.93)
            shape.radius.setValue(0.62 * self.CUBE_PX)
        material = coin.SoMaterial()
        sep.addChild(material)
        sep.addChild(shape)
        self.shapes.addChild(sep)
        return _SquarePaint(material, colour)

    def scale_point(self, index):
        """Where scale handle `index` is (3D, global)."""
        if index == 3:
            return App.Vector(self.center)
        return self.center + self.axes[index] * (self.SCALE_AT * self.size)

    def ball(self, index, radius=None):
        """Where a turn handle's disc is, relative to the centre (mm)."""
        u, v = self._frame(index)
        r = handle_look.core.TRIAD_RING * self.size if radius is None else radius
        a = math.radians(45.0)
        return u * (r * math.cos(a)) + v * (r * math.sin(a))

    def tip(self, index):
        """The end of an arrow (3D, global)."""
        return self.center + self.axes[index] * self.size

    def ball_point(self, index):
        return self.center + self.ball(index)

    # -- the value box (taskui.BoxCarrier) ------------------------------------------------------
    def box_geometry(self):
        """The handle in use as the box sees it: an arrow from just off the centre to its
        tip (anchored at its middle), or a turn handle's arc (anchored at its ball)."""
        if not self.in_use:
            raise ValueError(tr("no handle in use yet"))
        return self._part(self.in_use)

    def box_active(self):
        return bool(self._drag)

    def _part(self, handle):
        """(anchor, tail, tip, radius) of one of the triad's handles (see box_geometry)."""
        kind, index = handle
        core = handle_look.core
        if kind == "move":
            tail = self.center + self.axes[index] * (core.TRIAD_GAP * self.size)
            tip = self.tip(index)
            width = self._mm(core.half_width_px("arrow"))
            return (tail + tip) * 0.5, tail, tip, width
        if kind == "scale":
            at = self.scale_point(index)
            return at, at, at, self._mm(self.CUBE_PX)
        points = self.arc_points(index, 8)
        return (
            self.ball_point(index),
            self.center + points[0],
            self.center + points[-1],
            self._mm(core.half_width_px("disc")),
        )

    def box_avoid(self):
        """The box never covers the triad's other arrows, arcs and balls (they stay
        grabbable, and the mouse over them moves the box to them)."""
        parts = []
        for kind in ("move", "turn") if self.turns else ("move",):
            for index in range(3):
                if (kind, index) == self.in_use:
                    continue
                parts.append(self._part((kind, index)))
                if kind == "turn":
                    ball = self.ball_point(index)
                    radius = self._mm(handle_look.core.half_width_px("disc"))
                    parts.append((ball, ball, ball, radius))
        if self.scales:
            parts += [self._part(("scale", i)) for i in range(4) if ("scale", i) != self.in_use]
        return parts

    def use(self, handle):
        """Make `handle` ((kind, index)) the one the value box sits beside."""
        if not handle or handle == self.in_use:
            return
        if handle[0] == "plane":  # (two values: the box stays beside the arrow it was at)
            return
        if handle[0] == "turn" and not self.turns:
            return
        self.in_use = handle
        if self.on_handle is not None:
            try:
                self.on_handle(handle)
            except Exception as exc:
                warn("move value box: %s" % exc)

    def attach_box(self, box, owner=None, key=None):
        """A box for another handle: the one shown before steps aside (one box at a time,
        beside the handle in use), unless the user is typing in it."""
        old = self.value_box
        if old is not None and old is not box:
            try:
                if not old.hasFocus():
                    old.hide()
            except RuntimeError:
                pass
        super().attach_box(box, owner, key)

    def set_center(self, center):
        self.center = App.Vector(center)
        self._mmpp = None  # (a perspective view's scale depends on where the centre is)
        self.place.translation.setValue(self.center.x, self.center.y, self.center.z)

    def _paint(self):
        active = self._drag or self._hover
        if active == self._painted:
            return
        self._painted = active
        for key, paint in self.materials.items():
            paint.set(key == active)

    # -- the mouse ---------------------------------------------------------------------------------
    def _screen(self, point):
        x, y = self.view.getPointOnViewport(point)
        return float(x), float(y)

    def _screen_handles(self, size):
        """Per axis (arrow tail, arrow tip, arc points, ball) on the screen. Projected again
        only when the camera (any of its fields: Coin gives the node a new id), the view's
        size, the centre or the triad's size changed since the last time."""
        try:
            key = (
                self.view.getCameraNode().getNodeId(),
                tuple(self.view.getSize()),
                (self.center.x, self.center.y, self.center.z),
                size,
            )
        except Exception:
            key = None
        kept = self._kept_screen
        if key is not None and kept is not None and kept[0] == key:
            return kept[1]
        core = handle_look.core
        handles = []
        for i in range(3):
            a = self._screen(self.center + self.axes[i] * (core.TRIAD_GAP * size))
            b = self._screen(self.center + self.axes[i] * size)
            if not self.turns:
                handles.append((a, b, None, None))
                continue
            points = [self._screen(self.center + p) for p in self.arc_points(i, 8)]
            handles.append((a, b, points, self._screen(self.ball_point(i))))
        self._kept_screen = (key, handles) if key is not None else None
        return handles

    def handle_at(self, position):
        """("move"|"turn", axis index) of the handle under the mouse, or None."""
        px, py = float(position[0]), float(position[1])
        best = None
        core = handle_look.core
        size = self.size
        # (in VR: the pointer camera's pixels that cover the handle as the headset draws it)
        stretch = handle_look.reach_px(self.view, self.center, 1.0)
        arrow_reach = core.grab_px("arrow", at_least=self.GRAB_PIXELS) * stretch
        disc_reach = core.grab_px("disc", at_least=self.GRAB_PIXELS + 3) * stretch
        for i, (a, b, points, ball) in enumerate(self._screen_handles(size)):
            d = _segment_distance((px, py), a, b)
            if self.moves and d <= arrow_reach and (best is None or d < best[0]):
                best = (d, ("move", i))
            if not self.turns:
                continue
            for p, q in zip(points, points[1:]):
                d = _segment_distance((px, py), p, q)
                if d <= self.GRAB_PIXELS * stretch and (best is None or d < best[0]):
                    best = (d, ("turn", i))
            bx, by = ball
            d = math.hypot(px - bx, py - by)
            if d <= disc_reach and (best is None or d < best[0]):
                best = (d, ("turn", i))
        if self.planes:
            for i in range(3):
                square = [self._screen(self.center + p) for p in self.square_corners(i)]
                if _inside((px, py), square):
                    d = self.GRAB_PIXELS * 0.5  # (an arrow right at the mouse still wins)
                    if best is None or d < best[0]:
                        best = (d, ("plane", i))
        if self.scales:
            for i in range(4):
                x, y = self._screen(self.scale_point(i))
                d = math.hypot(px - x, py - y)
                if d <= (self.CUBE_PX + 2.0) * stretch and (best is None or d < best[0] + 2.0):
                    best = (d, ("scale", i))
        return best[1] if best else None

    def _in_plane(self, position, index):
        """(mm along the plane's two axes) where the mouse ray meets plane handle `index`'s
        plane through the centre, or None when the plane is edge-on."""
        axis = self.axes[index]
        _, direction = profile_pick.mouse_ray(self.view, tuple(position))
        if abs(direction.dot(axis)) < 0.15:
            return None
        hit = profile_pick.ray_plane(self.view, tuple(position), self._origin(), axis)
        if hit is None:
            return None
        w = hit[0] - self._origin()
        u, v = self._frame(index)
        return (w.dot(u), w.dot(v))

    def _along(self, position, index):
        """mm along axis `index` (from the centre) closest to the mouse ray, or None when the
        axis points at the eye."""
        point, direction = profile_pick.mouse_ray(self.view, tuple(position))
        axis = self.axes[index]
        b = axis.dot(direction)
        denom = 1.0 - b * b
        if denom < 0.02:
            return None
        w0 = self._origin() - point
        return (b * direction.dot(w0) - axis.dot(w0)) / denom

    def _angle(self, position, index):
        """Angle (degrees) of the mouse about axis `index` in its plane, or None edge-on."""
        axis = self.axes[index]
        u, v = self._frame(index)
        hit = profile_pick.ray_plane(self.view, tuple(position), self._origin(), axis)
        if hit is None:
            return None
        point, _t = hit
        w = point - self._origin()
        if w.Length < 1e-9:
            return None
        _, direction = profile_pick.mouse_ray(self.view, tuple(position))
        if abs(direction.dot(axis)) < 0.15:
            return None
        return math.degrees(math.atan2(w.dot(v), w.dot(u)))

    def _origin(self):
        """Where the manipulator was when the drag began: it follows the bodies while they
        move, but the drag is measured from where the hand took it."""
        return self._drag_center if self._drag_center is not None else self.center

    def _button(self, info):
        self._fresh(True)
        try:
            if info.get("Button") != "BUTTON1":
                return
            position = info["Position"]
            if info.get("State") == "DOWN":
                handle = self.handle_at(position)
                if handle is None:
                    return
                self._drag_center = App.Vector(self.center)
                kind, index = handle
                if kind == "plane":
                    start = self._in_plane(position, index)
                elif kind == "scale":
                    start = tuple(position) if index == 3 else self._along(position, index)
                    if index < 3 and start is not None and abs(start) < 1e-9:
                        return
                else:
                    start = (
                        self._along(position, index)
                        if kind == "move"
                        else self._angle(position, index)
                    )
                if start is None:
                    return
                self._drag = handle
                self._start = start
                self._last_angle = 0.0
                self._last_event = time.time()
                # FreeCAD's selection keeps the release of a drag that ends over the part
                # (the moved body follows the handle there); Qt's release is watched too
                # (handles3d.ReleaseWatch, which ends the drag with _drag = False).
                handles3d.watch_release(self)
            elif self._drag:
                self._drag = None
                self._released = True
                self._last_event = time.time()
                handles3d.stop_watching(self)
        except Exception as exc:
            warn("move handle: %s" % exc)
        finally:
            self._fresh(False)

    def _drag_done(self):
        self._drag_center = None

    def _wheel_frame(self, index):
        """(centre, axis, zero, radius) of the protractor of turn handle `index`: about its
        axis, angle 0 where the hand took it, as big as the turn handles' arcs."""
        u, v = self._frame(index)
        a = math.radians(self._start or 0.0)
        zero = u * math.cos(a) + v * math.sin(a)
        return self._origin(), self.axes[index], zero, handle_look.core.TRIAD_RING * self.size

    def _moved(self, info):
        self._fresh(True)
        try:
            position = info["Position"]
            if not self._drag:
                self._hover = self.handle_at(position)
                return
            self._last_event = time.time()
            kind, index = self._drag
            if kind == "plane":
                value = self._in_plane(position, index)
                if value is not None:
                    self._pending = (
                        kind,
                        index,
                        (
                            increments.linear(value[0] - self._start[0]),
                            increments.linear(value[1] - self._start[1]),
                        ),
                    )
            elif kind == "scale":
                if index == 3:
                    way = position[0] - self._start[0] + position[1] - self._start[1]
                    self._pending = (kind, index, max(0.01, 1.0 + way / self.EVEN_PX))
                else:
                    value = self._along(position, index)
                    if value is not None:
                        self._pending = (kind, index, max(0.01, value / self._start))
            elif kind == "move":
                value = self._along(position, index)
                if value is not None:
                    # Incremental Move (navigation bar): in steps of the increment
                    self._pending = (kind, index, increments.linear(value - self._start))
            else:
                angle = self._angle(position, index)
                if angle is not None:
                    delta = angle - self._start
                    # follow the hand past half a turn: the step nearest the last one
                    delta += 360.0 * round((self._last_angle - delta) / 360.0)
                    self._last_angle = delta
                    # 0 / 45 / 90... pull the turn, Ctrl turns freely, Incremental Move
                    # keeps its steps (protractor)
                    delta, self._mark = protractor.snap_angle(
                        self.view, delta, *self._wheel_frame(index)
                    )
                    self._pending = (kind, index, delta)
        except Exception as exc:
            warn("move handle: %s" % exc)
        finally:
            self._fresh(False)

    def dragging(self):
        return bool(self._drag)

    def busy(self, seconds=0.6, now=None):
        """True while dragging and just after (at `now`, a click's time): the click is the
        handle's, not a pick."""
        now = time.time() if now is None else now
        return bool(self._drag) or now - self._last_event < seconds

    def _poll(self):
        self._fresh(True)
        try:
            if Gui.ActiveDocument is None:
                self._timer.stop()
                return
            drag_guard.end_lost_drag(self, idle=None)  # its release never came (drag_guard)
            self._paint()
            self.pixels.update(self.view, self.center)
            self.use(self._drag or self._hover)
            if self._drag and self._drag[0] == "turn" and not self._wheel.shown():
                # the protractor wheel while a turn handle is held (made here, not in the
                # mouse callback: no nodes added while Coin traverses)
                self._wheel.show(self.view, *self._wheel_frame(self._drag[1]))
                self._wheel.update(0.0, 0.0)
            pending, self._pending = self._pending, None
            if pending is not None and pending[0] == "turn":
                self._wheel.update(pending[2], self._mark)
            if pending is not None and self.on_drag:
                self.on_drag(*pending)
            if not self._drag:
                self._wheel.hide()
            if self._released and not self._drag:
                self._released = False
                self._drag_done()
                if self.on_release:
                    self.on_release()
            if self.in_use:
                self.follow_box()
        except Exception as exc:
            warn("move drag: %s" % exc)
        finally:
            self._fresh(False)

    def remove(self):
        try:
            self._timer.stop()
        except Exception:
            pass
        taskui.drop_poll_on_move(self)
        self._wheel.hide()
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


class _SquarePaint:
    """A plane handle's paint: its axis colour, the hover colour while hot."""

    def __init__(self, material, colour):
        self.material = material
        self.colour = colour
        self.set(False)

    def set(self, hot):
        rgb = tuple(HOVER if hot else self.colour)
        self.material.diffuseColor.setValue(*rgb)
        self.material.emissiveColor.setValue(*[c * 0.6 for c in rgb])


def _inside(point, polygon):
    """Whether a screen point lies inside a (convex or not) polygon."""
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y1 > y) != (y2 > y):
            if x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


class _TurnPaint:
    """A turn handle's colours: its arc and its disc, lit together under the mouse."""

    def __init__(self, arc, disc, colour):
        self.arc = arc
        self.disc = disc
        self.colour = colour
        self._state = None

    def set(self, hot):
        if self._state == bool(hot):
            return
        self._state = bool(hot)
        self.arc.base.rgb.setValue(*(HOVER if hot else self.colour))
        self.disc.set(hot)


def _segment_distance(p, a, b):
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    if length2 < 1e-9:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


# -- the dialog ---------------------------------------------------------------------------------------
class MovePanel(BodyPanel):
    title = tr("Move/Copy")
    icon = "move"
    needs_pick = (move.NeedsPick,)
    object_type = "bodies"  # Fusion's Move Object

    def __init__(self, doc, feature=None, carry=None, picks=None):
        self.options = move.with_defaults({"move_object": "bodies", "faces": None})
        self.steps = []
        if feature is not None:
            try:
                self.options, self.steps = self.read_feature(feature)
            except Exception as exc:
                warn("could not read %s: %s" % (feature.Label, exc))
        if carry:
            self.options.update(carry)  # the move type and values kept from Move Object
        self.triad = None
        self.turn_handle = None
        self.dir_handle = None  # Pick Direction's arrow (handles3d.LinearHandle)
        self.axis_picker = None
        # The value box beside the handle in use (Fusion): one per field, made once.
        self.value_boxes = ValueBoxes(self)
        self._box_handle = None  # (kind, index) of the triad handle last in use
        self.marks = None  # the picked faces, shaded (Move Object Faces)
        self._overlay_time = 0.0
        self._drag_start = None
        self.setting_pivot = False  # Set Pivot: the manipulator moves, the objects stay
        self._pivot_drag_start = None
        # the picture moved while a handle is dragged (move_live), and the movement each
        # step's shape has (from its last rebuild): what the picture moves on from
        self.live = move_live.LiveMove()
        self._built = {}
        self._finishing = False  # OK: the steps are made even when nothing moved
        super().__init__(doc, tr("Move") if feature is None else tr("Edit Move"), feature is not None)
        self.target = self.steps[0] if self.steps else None
        self._show_options()
        if feature is not None:
            self._note_built()  # an edited Move shows its steps as built: a drag moves on
            self.activate("objects")
            self._make_handles()
        else:
            self.activate("objects")
            if picks:
                self.take_picks(picks)  # Paste: the pasted objects are picked
            else:
                self.start_from_selection()
            self.dirty = True
            self._timer.stop()
            self._recompute()

    def read_feature(self, feature):
        if move_face.is_move_face(feature):
            return move_face.read_all(feature)
        options, steps = move.read(feature)
        options["move_object"] = "bodies"
        return options, steps

    def take_picks(self, objects):
        for obj in objects:
            try:
                self.picked(obj, "", None)
            except Exception as exc:
                warn("%s pick: %s" % (self.title, exc))

    # -- the Objects box takes whole bodies (body_hover.py) -------------------------------------------
    def picks_bodies(self):
        """Objects with Move Object Bodies: the body under the pointer lights up whole."""
        return self.active == "objects" and not self._faces_mode() and not self.setting_pivot

    def takes_body(self, body):
        return not self._is_copy_body(body)  # a copy this Move makes is not picked

    def has_body(self, body):
        return any(body is b for b in self.options["bodies"])

    # -- form ----------------------------------------------------------------------------------------
    def build_form(self):
        self.move_object, _ = self.combo(
            tr("Move Object"), MOVE_OBJECTS, self._object_kind(), self._object_changed
        )
        self.move_object.setEnabled(not self.editing)  # a step keeps what it moves
        self.selection_box("objects", tr("Objects"))
        self.move_type, _ = self.combo(
            tr("Move Type"), MOVE_TYPES, self.options["move_type"], self._type_changed
        )
        self.direction, self.direction_caption = self.combo(
            tr("Direction"), DIRECTIONS, self.options["direction"], self._direction_changed
        )
        self.selection_box("dir", tr("Edge / Axis"))
        self.distance = DistanceField(
            self.options["distance"], on_change=lambda v: self._field("distance", v)
        )
        self.distance_caption = QtWidgets.QLabel(tr("Distance"))
        self.layout.addRow(self.distance_caption, self.distance.widget)
        self._pivot_form()
        self.distance_fields = []
        self.distance_captions = []
        for key, label in (("dx", tr("X Distance")), ("dy", tr("Y Distance")), ("dz", tr("Z Distance"))):
            field = DistanceField(self.options[key], on_change=lambda v, k=key: self._field(k, v))
            caption = QtWidgets.QLabel(label)
            self.layout.addRow(caption, field.widget)
            self.distance_fields.append(field)
            self.distance_captions.append(caption)
        self.angle_fields = []
        self.angle_captions = []
        for key, label in (("rx", tr("X Angle")), ("ry", tr("Y Angle")), ("rz", tr("Z Angle"))):
            field = DistanceField(
                self.options[key], unit="deg", on_change=lambda v, k=key: self._field(k, v)
            )
            caption = QtWidgets.QLabel(label)
            self.layout.addRow(caption, field.widget)
            self.angle_fields.append(field)
            self.angle_captions.append(caption)
        self.selection_box("axis", tr("Axis"))
        self.angle = DistanceField(
            self.options["angle"], unit="deg", on_change=lambda v: self._field("angle", v)
        )
        self.angle_caption = QtWidgets.QLabel(tr("Angle"))
        self.layout.addRow(self.angle_caption, self.angle.widget)
        self.selection_box("from_point", tr("Origin Point", about="the point a move starts from"))
        self.selection_box("to_point", tr("Target Point"))
        self.position_fields = []
        self.position_captions = []
        for key, label in (("px", "X"), ("py", "Y"), ("pz", "Z")):
            field = DistanceField(self.options[key], on_change=lambda v, k=key: self._field(k, v))
            caption = QtWidgets.QLabel(label)
            self.layout.addRow(caption, field.widget)
            self.position_fields.append(field)
            self.position_captions.append(caption)
        self.copy, _ = self.check_box(
            tr("Create Copy"),
            self.options["copy"],
            self._copy_toggled,
            tr("Leave the bodies where they are and move copies of them (new bodies)"),
        )
        # A parameter or formula typed in a value (Fusion: "width", "width * 2"): the value
        # follows it after OK too (move.FORMULA_PROPS); the formulas are listed here
        self.value_fields = dict(
            zip(("dx", "dy", "dz"), self.distance_fields),
            **dict(zip(("rx", "ry", "rz"), self.angle_fields)),
            angle=self.angle,
            distance=self.distance,
            **dict(zip(("px", "py", "pz"), self.position_fields)),
        )
        from . import preview

        for key, field in self.value_fields.items():
            preview.FormulaInput(self, key, field)
        self.formulas = QtWidgets.QLabel("")
        self.formulas.setObjectName("Fission180MoveFormulas")
        self.formulas.setWordWrap(True)
        self.layout.addRow(self.formulas)

    def _show_options(self):
        self._quiet = True
        try:
            from . import hole_common

            hole_common.set_combo(self.move_type, self.options["move_type"])
            hole_common.set_combo(self.direction, self.options["direction"])
            self.distance.set_value(self.options["distance"])
            for field, key in zip(self.distance_fields, ("dx", "dy", "dz")):
                field.set_value(self.options[key])
            for field, key in zip(self.angle_fields, ("rx", "ry", "rz")):
                field.set_value(self.options[key])
            self.angle.set_value(self.options["angle"])
            for field, key in zip(self.position_fields, ("px", "py", "pz")):
                field.set_value(self.options[key])
            self.copy.setChecked(bool(self.options["copy"]))
        finally:
            self._quiet = False
        self._update_visibility()
        self._show_picks()
        self.show_formulas()

    # -- formulas (preview.FormulaInput calls these) --------------------------------------------
    FORMULA_NAMES = {
        "dx": tr("X Distance"),
        "dy": tr("Y Distance"),
        "dz": tr("Z Distance"),
        "rx": tr("X Angle"),
        "ry": tr("Y Angle"),
        "rz": tr("Z Angle"),
        "angle": tr("Angle"),
        "px": "X",
        "py": "Y",
        "pz": "Z",
        "distance": tr("Distance"),
    }

    def _expressions(self):
        return self.options.setdefault("expressions", {})

    def show_formulas(self):
        label = getattr(self, "formulas", None)
        if label is None:
            return
        rows = [
            tfmt("{name} = {formula}", name=self.FORMULA_NAMES.get(k, k), formula=v)
            for k, v in sorted(self._expressions().items())
            if v
        ]
        label.setText(tjoin("\n", rows))
        label.setVisible(bool(rows))

    def drop_formula(self, key):
        """A value set another way (a plain number, a drag, a picked point): it no longer
        follows its formula."""
        if self._expressions().pop(key, None) is not None:
            self.show_formulas()
            return True
        return False

    def formula_typed(self, key, text, value):
        if self._closed:
            return
        self.message.setText("")
        self._expressions()[key] = text
        self.show_formulas()
        self._field(key, value)

    def formula_cleared(self, key):
        if self._closed:
            return
        if self.drop_formula(key):
            self.changed()  # the steps lose the formula even when the number is the same

    def formula_failed(self, key, text):
        """No value (a typo, a length in an angle): said next to the mouse, the field shows
        its value from before again (never silently another number)."""
        if self._closed:
            return
        field = self.value_fields.get(key)
        if field is not None:
            field.refused = text
            field.set_value(self.options[key])
        try:
            from . import commands

            commands.tell(text)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _update_visibility(self):
        kind = self.options["move_type"]
        self.show_row(self.pivot_row, self.pivot_caption, kind == "free")
        pivoting = kind == "free" and self.setting_pivot
        self.pivot_done.setVisible(pivoting)
        for field, caption in zip(self.pivot_fields, self.pivot_captions):
            self.show_row(field.widget, caption, pivoting)
        picking = kind == "translate" and self.options["direction"] == "pick"
        self.show_row(self.direction, self.direction_caption, kind == "translate")
        self.show_row(self.fields["dir"].widget, self.captions["dir"], picking)
        self.show_row(self.distance.widget, self.distance_caption, picking)
        for field, caption in zip(self.distance_fields, self.distance_captions):
            shown = kind == "free" or (kind == "translate" and not picking)
            self.show_row(field.widget, caption, shown)
        for field, caption in zip(self.angle_fields, self.angle_captions):
            self.show_row(field.widget, caption, kind == "free")
        self.show_row(self.fields["axis"].widget, self.captions["axis"], kind == "rotate")
        self.show_row(self.angle.widget, self.angle_caption, kind == "rotate")
        points = kind in ("point_to_point", "point_to_position")
        self.show_row(self.fields["from_point"].widget, self.captions["from_point"], points)
        self.captions["from_point"].setText(tr("Origin Point", about="the point a move starts from") if kind == "point_to_point" else tr("Point"))
        self.show_row(
            self.fields["to_point"].widget, self.captions["to_point"], kind == "point_to_point"
        )
        for field, caption in zip(self.position_fields, self.position_captions):
            self.show_row(field.widget, caption, kind == "point_to_position")
        # Create Copy makes new bodies: it is for Bodies only (faces are moved in their body)
        self.copy.setVisible(not self._faces_mode())
        caption = self.layout.labelForField(self.copy)
        if caption is not None:
            caption.setVisible(not self._faces_mode())

    def _faces_mode(self):
        return self.options.get("move_object") == "faces"

    def _object_changed(self):
        """Move Object changed. Fusion clears the selection and keeps the move type and
        values: Bodies and Faces switch inside this dialog; Components opens the components
        dialog (component_move_ui) with them, and back."""
        wanted = self.move_object.currentData()
        if self._closed or wanted == self._object_kind():
            return
        if wanted == "components" or self.object_type == "components":
            carry = {key: self.options[key] for key in CARRIED}
            if wanted != "components":
                carry["move_object"] = wanted
            name = self.doc.Name
            QtCore.QTimer.singleShot(0, lambda: switch_object_type(self, name, wanted, carry))
            return
        self.options["move_object"] = wanted
        if not self.editing:
            for step in self.steps:
                if bodies.alive(step):
                    (move_face.remove if move_face.is_move_face(step) else move.remove)(step)
            self.steps = []
            self.target = None
        self.options["bodies"] = []
        move_face.with_groups(self.options, [])
        self.options["pivot"] = None
        if self._faces_mode():
            self.options["copy"] = False
            self.copy.setChecked(False)
        self._update_visibility()
        self._show_picks()
        self.activate("objects")
        self._make_handles()
        self.changed()

    def _show_picks(self):
        from . import bodies_gui

        if self._faces_mode():
            groups = move_face.groups(self.options)
            count = sum(len(names) for _source, names in groups)
            self.fields["objects"].set_text(
                ""
                if not count
                else trn("{n} face of {bodies} bodies", "{n} faces of {bodies} bodies", count, bodies=len(groups))
                if len(groups) > 1
                else trn("{n} face", "{n} faces", count)
            )
            self._show_marks()
        else:
            self.fields["objects"].set_text(bodies_gui.body_text(self.options["bodies"]))
        self.fields["axis"].set_text(_picked_text(self.options["axis_label"]) if self.options["axis_dir"] else "")
        self.fields["from_point"].set_text(
            _picked_text(self.options["from_label"]) if self.options["from_point"] else ""
        )
        self.fields["to_point"].set_text(
            _picked_text(self.options["to_label"]) if self.options["to_point"] else ""
        )
        self.fields["dir"].set_text(_picked_text(self.options["dir_label"]) if self.options["dir_vec"] else "")

    def _field(self, key, value):
        self._guarded(lambda: self._typed(key, value))

    def _typed(self, key, value):
        if self._quiet or self._closed:
            return
        self.options[key] = float(value)
        self.changed()
        self._place_handles()

    def _direction_changed(self):
        """Translate's Direction: Design XYZ or Pick Direction (then the edge or axis box
        waits for its click once the objects are picked)."""
        self.options["direction"] = self.direction.currentData() or "design"
        self._update_visibility()
        if self._moving() and self._next_box():
            self.activate(self._next_box())
        elif self.active not in self._boxes():
            self.activate("objects")
        self._make_handles()
        self.changed()

    def _type_changed(self):
        self.options["move_type"] = self.move_type.currentData()
        if self.options["move_type"] != "free":
            self._finish_pivot()
        self._update_visibility()
        # With no body picked yet the Objects box keeps the clicks: the first click must pick
        # the body to move, not be taken as an axis or a point (then nothing could move).
        if not self._moving() or not self._next_box():
            if self.active not in self._boxes():
                self.activate("objects")
        else:
            self.activate(self._next_box())
        self._make_handles()
        self.changed()

    # -- Set Pivot ---------------------------------------------------------------------------------
    def _pivot_form(self):
        """Fusion's Set Pivot (Free Move): press it, then click a point of the model or drag
        the manipulator's arrows (the objects stay put), or type where the pivot goes;
        Done (the check) keeps it: turns are about it from then on."""
        self.pivot_row = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(self.pivot_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.set_pivot = QtWidgets.QPushButton(tr("Set Pivot"))
        self.set_pivot.setCheckable(True)
        self.set_pivot.setToolTip(
            tr("Move the manipulator without moving the objects: click a corner, an edge or a "
            "round edge's centre, or drag the arrows; then Done")
        )
        self.set_pivot.toggled.connect(lambda on: self._guarded(lambda: self._pivot_toggled(on)))
        self.pivot_done = QtWidgets.QPushButton(tr("✓ Done"))
        self.pivot_done.setToolTip(tr("Keep this pivot"))
        self.pivot_done.clicked.connect(lambda *_: self._guarded(self._finish_pivot))
        row.addWidget(self.set_pivot)
        row.addWidget(self.pivot_done)
        row.addStretch(1)
        self.pivot_caption = QtWidgets.QLabel(tr("Pivot"))
        self.layout.addRow(self.pivot_caption, self.pivot_row)
        self.pivot_fields = []
        self.pivot_captions = []
        for index, label in enumerate((tr("Pivot X"), tr("Pivot Y"), tr("Pivot Z"))):
            field = DistanceField(0.0, on_change=lambda v, i=index: self._pivot_typed(i, v))
            caption = QtWidgets.QLabel(label)
            self.layout.addRow(caption, field.widget)
            self.pivot_fields.append(field)
            self.pivot_captions.append(caption)

    def _pivot_toggled(self, on):
        if self._quiet:
            return
        if on:
            self._start_pivot()
        else:
            self._finish_pivot()

    def _start_pivot(self):
        if not self._moving() or self.options["move_type"] != "free":
            self._quiet = True
            self.set_pivot.setChecked(False)
            self._quiet = False
            self.message.setText(tr("Pick what to move first, then set the pivot."))
            return
        self.setting_pivot = True
        self.message.setText("")
        self.info.setText(
            tr("Set Pivot: click a point of the model (a corner, an edge, a round edge's centre) "
            "or drag the arrows, then Done.")
        )
        self._show_pivot_values()
        self._update_visibility()
        self._make_handles()

    def _finish_pivot(self):
        if not self.setting_pivot:
            return
        self.setting_pivot = False
        self._pivot_drag_start = None
        self._quiet = True
        try:
            self.set_pivot.setChecked(False)
        finally:
            self._quiet = False
        self.info.setText("")
        self._update_visibility()
        self._make_handles()

    def _moving(self):
        """What the dialog moves: the bodies, or the picked faces (Move Object Faces); the
        components in the components dialog."""
        if self._faces_mode():
            return [name for _source, names in move_face.groups(self.options) for name in names]
        return self.options["bodies"]

    def _object_kind(self):
        """Move Object as shown: components in the components dialog, else bodies or faces."""
        if self.object_type != "bodies":
            return self.object_type
        return self.options.get("move_object") or "bodies"

    def _show_pivot_values(self):
        center = self._triad_center()
        self._quiet = True
        try:
            for field, value in zip(self.pivot_fields, (center.x, center.y, center.z)):
                field.set_value(round(value, 9) + 0.0)
        finally:
            self._quiet = False

    def _pivot_typed(self, index, value):
        if self._quiet or self._closed or not self.setting_pivot:
            return
        target = self._triad_center()
        coords = [target.x, target.y, target.z]
        coords[index] = float(value)
        self._guarded(lambda: self._set_pivot_at(App.Vector(*coords)))

    def _set_pivot_at(self, point):
        """Put the manipulator at `point` (design coordinates, where it is shown) without
        moving anything: the pivot becomes the point it was before the move, and the
        distances change so the result stays the same (components_core.pivot_shift)."""
        from . import components_core

        place = move.transform(self.options)
        old = self._pivot()
        new = place.inverse().multVec(App.Vector(point))
        matrix = place.Rotation.toMatrix()
        rows = (
            (matrix.A11, matrix.A12, matrix.A13),
            (matrix.A21, matrix.A22, matrix.A23),
            (matrix.A31, matrix.A32, matrix.A33),
        )
        distances = (self.options["dx"], self.options["dy"], self.options["dz"])
        shifted = components_core.pivot_shift(rows, distances, tuple(old), tuple(new))
        self.options["pivot"] = [round(c, 9) + 0.0 for c in new]
        self._pivot_user = True
        self._quiet = True
        try:
            for field, key, value in zip(self.distance_fields, ("dx", "dy", "dz"), shifted):
                self.options[key] = round(value, 9) + 0.0
                field.set_value(self.options[key])
        finally:
            self._quiet = False
        if self.triad is not None:
            self.triad.set_center(self._triad_center())
        self._show_pivot_values()
        self.changed()

    def _pivot_picked(self, obj, short, point):
        """A click while setting the pivot: the corner, edge middle or centre under it."""
        found = _snap(obj, short, point)
        if found is None:
            found = move.point_of(obj, short)
        if found is None and point is not None:
            found = App.Vector(point)
        if found is None:
            self.message.setText(tr("Click a corner, an edge or a face for the pivot."))
            return
        self.message.setText("")
        self._set_pivot_at(found)

    def _next_box(self):
        """The box the move type still waits for once bodies are picked, or None."""
        kind = self.options["move_type"]
        if kind == "rotate" and self.options["axis_dir"] is None:
            return "axis"
        if (
            kind == "translate"
            and self.options["direction"] == "pick"
            and self.options["dir_vec"] is None
        ):
            return "dir"
        if kind in ("point_to_point", "point_to_position") and self.options["from_point"] is None:
            return "from_point"
        if kind == "point_to_point" and self.options["to_point"] is None:
            return "to_point"
        return None

    def _boxes(self):
        kind = self.options["move_type"]
        boxes = ["objects"]
        if kind == "rotate":
            boxes.append("axis")
        if kind == "translate" and self.options["direction"] == "pick":
            boxes.append("dir")
        if kind == "point_to_point":
            boxes += ["from_point", "to_point"]
        if kind == "point_to_position":
            boxes.append("from_point")
        return boxes

    def _copy_toggled(self):
        self.options["copy"] = self.copy.isChecked()
        self.changed()

    def cleared(self, name):
        if name == "objects":
            self._finish_pivot()
            self.options["bodies"] = []
            move_face.with_groups(self.options, [])
        elif name == "axis":
            self.options["axis_point"] = self.options["axis_dir"] = None
            self.options["axis_label"] = ""
        elif name == "dir":
            self.options["dir_vec"] = None
            self.options["dir_label"] = ""
        else:
            self.options[name] = None
            self.options[name.replace("point", "label")] = ""
        self._show_picks()
        self._make_handles()

    def activated(self, name):
        self._update_axis_picker()

    # -- clicks ----------------------------------------------------------------------------------------
    def picked(self, obj, short, point):
        now = self.pick_time()
        if self._handles_busy(now) or now - self._overlay_time < OVERLAY_CLICK_S:
            return
        if self.setting_pivot:
            self._pivot_picked(obj, short, point)
            return
        if self.active == "objects" and self._faces_mode():
            self._face_picked(obj, short)
            return
        if self.active == "objects":
            body = bodies.body_of(obj)
            if body is None:
                _tell_mesh(obj, self)
            if body is None or self._is_copy_body(body):
                return
            first = not self.options["bodies"]
            if body in self.options["bodies"]:
                self.options["bodies"].remove(body)
            else:
                self.options["bodies"].append(body)
            self._new_pivot()
            self._show_picks()
            if first and self._next_box():
                # Rotate / Point to Point chosen before the body: on to the axis or point
                # (click the Objects box to add more bodies).
                self.activate(self._next_box())
            self._make_handles()
            self.changed()
            return
        if self.active == "dir":
            step = self._step_of(bodies.body_of(obj))
            back = None
            if step is not None and not move.is_copy(step):
                back = step.Movement.inverse()  # an edge of the moved preview: as it was
            self._direction_picked(obj, short, back)
            return
        if self.active == "axis":
            found = move.axis_of(obj, short)
            step = self._step_of(bodies.body_of(obj))
            if found is not None and step is not None and not move.is_copy(step):
                back = step.Movement.inverse()  # an edge of the moved preview: where it was
                found = (back.multVec(found[0]), back.Rotation.multVec(found[1]))
            if found is None:
                self.message.setText(
                    tr("Pick an axis: an origin axis, a straight edge or a round edge or face.")
                )
                return
            self._set_axis(found, _ref_text(obj, short))
            return
        if self.active in ("from_point", "to_point"):
            found = self._point(obj, short, point)
            if found is None:
                self.message.setText(tr("Pick a point: a corner, an edge or a round edge's centre."))
                return
            self.options[self.active] = list(found)
            self.options[self.active.replace("point", "label")] = _ref_text(obj, short)
            self._show_picks()
            self.message.setText("")
            if self.options["move_type"] == "point_to_position" and self.active == "from_point":
                self._start_position(found)
            elif self.active == "from_point" and self.options["to_point"] is None:
                self.activate("to_point")
            self.changed()

    def _start_position(self, found):
        """Point to Position: X / Y / Z start at where the point is (nothing moves until
        a value is changed), like Fusion."""
        for field, key, value in zip(self.position_fields, ("px", "py", "pz"), found):
            self.options[key] = float(value)
            field.set_value(float(value))
            self.drop_formula(key)

    def _point(self, obj, short, point):
        """A clicked point, as it is before this move (a click on the moved preview is taken
        back to where that point was)."""
        found = _snap(obj, short, point)
        if found is None:
            found = move.point_of(obj, short)
        if found is None:
            return None
        body = bodies.body_of(obj)
        step = self._step_of(body)
        if step is not None and not move.is_copy(step):
            found = step.Movement.inverse().multVec(found)
        # 1e-9 mm: what a turn and back leaves behind is not a real offset (fields show -35,
        # not -34.99999999999999)
        return App.Vector(*[round(c, 9) + 0.0 for c in found])

    # -- Move Object Faces (modify-2) --------------------------------------------------------
    def _has_objects(self):
        return bool(self._moving())

    def _first_body(self):
        if self._faces_mode():
            faces = self.options.get("faces")
            return bodies.body_of(faces[0]) if faces else None
        return (self.options["bodies"] or [None])[0]

    def _face_base(self, body):
        """The step the moved faces are on: the step before this Move, else the body's end."""
        for step in self.steps:
            if bodies.alive(step) and move_face.is_move_face(step) and bodies.body_of(step) is body:
                return step.BaseFeature
        return body.Tip

    def _face_picked(self, obj, short):
        """Fusion's Move Object Faces: a click on a face picks it (again: drops it), on any body
        (G-48), as the body is before this Move."""
        if not short.startswith("Face"):
            self.message.setText(tr("Move Object is Faces: click faces of a body."))
            return
        plain = bodies.body_of(obj) is None
        body = mc.body_of_pick(self, obj)  # (a plain solid, a STEP part, becomes a body)
        if body is None:
            self.message.setText(tr("Move Object is Faces: click faces of a body."))
            return
        if plain:
            obj = body.Tip  # its base feature has the same faces
        groups = move_face.groups(self.options)
        mine = next((g for g in groups if bodies.body_of(g[0]) is body), None)
        base = self._face_base(body)
        if base is None or base.Shape.isNull():
            return
        name = self._base_face(obj, short, base)
        if name is None:
            self.message.setText(tr("That face is not on the part before this Move."))
            return
        names = list(mine[1]) if mine else []
        if name in names:
            names.remove(name)
        else:
            names.append(name)
        now = [(base, names) if g is mine else g for g in groups]
        if mine is None:
            now.append((base, names))
        now = [g for g in now if g[1]]
        move_face.with_groups(self.options, now)
        self.message.setText("")
        first = len(now) == 1 and names == [name]
        self._new_pivot()
        self._show_picks()
        if first and self._next_box():
            self.activate(self._next_box())
        self._make_handles()
        self.changed()

    def _base_face(self, obj, short, base):
        """The name on `base` of the face `short` of `obj` clicked in the view (the preview
        shows the moved faces: a moved face is found back where it was)."""
        if obj is base:
            return short
        try:
            face = obj.Shape.getElement(short)
        except Exception:
            return None
        found = move_face._face_at(base.Shape, move_face._inner_point(face))
        if found is None:
            for step in self.steps:
                if bodies.alive(step) and move_face.is_move_face(step) and step is obj:
                    body = bodies.body_of(step)
                    place = body.getGlobalPlacement()
                    back = place.inverse().multiply(step.Movement.inverse()).multiply(place)
                    moved = face.copy()
                    moved.transformShape(back.toMatrix(), True)
                    found = move_face._face_at(base.Shape, move_face._inner_point(moved))
        if found is None:
            return None
        for i, candidate in enumerate(base.Shape.Faces, start=1):
            if candidate.isSame(found):
                return "Face%d" % i
        return None

    def _show_marks(self):
        try:
            if self.marks is None:
                from .pattern_ui import Marks

                self.marks = Marks(self.view)
            shapes = []
            for base, names in move_face.groups(self.options) if self._faces_mode() else []:
                body = bodies.body_of(base)
                place = body.getGlobalPlacement() if body is not None else App.Placement()
                try:  # the faces are shaded where the movement puts them, like in Fusion
                    place = move.transform(self.options).multiply(place)
                except Exception:
                    pass
                for name in names:
                    try:
                        face = base.Shape.getElement(name).copy()
                        face.Placement = place.multiply(face.Placement)
                        shapes.append(face)
                    except Exception:
                        continue
            self.marks.show(faces=shapes)
        except Exception as exc:
            warn("Move: picked faces not shown: %s" % exc)

    def _step_of(self, body):
        for step in self.steps:
            if move_face.is_move_face(step):
                continue  # a Move of faces: points on the rest of the part did not move
            if bodies.alive(step) and move.moved_body(step) is body and not move.is_copy(step):
                return step
        return None

    def _is_copy_body(self, body):
        for step in self.steps:
            if bodies.alive(step) and move.is_copy(step) and move.copy_body(step) is body:
                return True
        return False

    def _set_axis(self, found, label):
        point, direction = found
        self.options["axis_point"] = list(point)
        self.options["axis_dir"] = list(direction)
        self.options["axis_label"] = label
        self._show_picks()
        self.message.setText("")
        self.activate("objects")
        self._make_handles()
        self.changed()

    def _direction_picked(self, obj, short, back=None):
        """Pick Direction's click: an edge or axis to move along (move.direction_of says
        which way positive goes; the arrow shows it). `back`: the movement back to where a
        clicked thing was before this move (a click on the moved preview)."""
        way = move.direction_of(obj, short)
        if way is not None and back is not None:
            way = back.Rotation.multVec(way)
        if way is None:
            self.message.setText(
                tr("Pick a direction: a straight edge, an origin or construction axis, or a "
                "round edge or face (its axis).")
            )
            return
        self._set_direction(way, _ref_text(obj, short))

    def _set_direction(self, way, label):
        self.options["dir_vec"] = [round(c, 12) + 0.0 for c in way]
        self.options["dir_label"] = label
        self._show_picks()
        self.message.setText("")
        self.activate("objects")
        self._make_handles()
        self.changed()

    def _axis_frame(self):
        """Whose origin axes are drawn while the Axis box waits."""
        return self._first_body() or bodies.find_body(self.doc)

    def _update_axis_picker(self):
        wants = self.active in ("axis", "dir") and not self._closed
        body = self._axis_frame()
        if wants and self.axis_picker is None and body is not None:
            try:
                from .pattern_ui import AxisPicker

                self.axis_picker = AxisPicker(
                    self.view, body, self._axis_clicked, self._size() * 2.5
                )
            except Exception as exc:
                warn("Move: origin axes unavailable: %s" % exc)
        elif not wants and self.axis_picker is not None:
            self.axis_picker.remove()
            self.axis_picker = None

    def _axis_clicked(self, axis):
        self._overlay_time = time.time()
        QtCore.QTimer.singleShot(0, lambda: self._axis_later(axis))

    def _axis_later(self, axis):
        if self._closed:
            return
        try:
            if self.active == "dir":
                way = move.direction_of(axis, "")
                if way is not None:
                    self._set_direction(way, axis.Label)
                return
            found = move.axis_of(axis, "")
            if found is not None:
                self._set_axis(found, axis.Label)
        except Exception as exc:
            warn("Move axis: %s" % exc)

    # -- pivot and handles ------------------------------------------------------------------------------
    def _unmoved(self):
        """The bodies' solids as they are before this move (design coordinates); the picked
        faces for Move Object Faces."""
        if self._faces_mode():
            found = []
            for base, names in move_face.groups(self.options):
                body = bodies.body_of(base)
                place = body.getGlobalPlacement() if body is not None else App.Placement()
                for name in names:
                    try:
                        face = base.Shape.getElement(name).copy()
                        face.transformShape(place.toMatrix(), True)
                        found.append(face)
                    except Exception:
                        continue
            return found
        shapes = []
        for body in self.options["bodies"]:
            step = self._step_of(body)
            source = step.BaseFeature if step is not None else body
            try:
                shapes.append(bodies.global_shape(source))
            except Exception:
                pass
        return [s for s in shapes if not s.isNull()]

    def _unmoved_box(self):
        """The box round what this Move moves as it was before it (design coordinates), or
        None. The bodies' own boxes where only a shift takes them to design coordinates: a
        copy of each solid to measure it (_unmoved) took 0.8 s on a 600-face part, twice
        for each pick (move-speed)."""
        if self._faces_mode() or type(self)._unmoved is not MovePanel._unmoved:
            return _box_of(self._unmoved())  # faces, components: their own shapes
        boxes = []
        for body in self.options["bodies"]:
            step = self._step_of(body)
            source = step.BaseFeature if step is not None else body
            try:
                boxes.append(_design_box(source))
            except Exception:
                pass
        return _union([b for b in boxes if b is not None])

    def _size(self):
        box = self._unmoved_box()
        if box is None:
            return 20.0
        return max(8.0, 0.45 * max(box.XLength, box.YLength, box.ZLength))

    def _new_pivot(self):
        if getattr(self, "_pivot_user", False) and self.options["pivot"] is not None:
            return  # a pivot set with Set Pivot stays
        box = self._unmoved_box()
        if box is None:
            return
        self.options["pivot"] = list(box.Center)

    def _pivot(self):
        if self.options["pivot"] is None:
            self._new_pivot()
        return App.Vector(*(self.options["pivot"] or (0, 0, 0)))

    def _handles_busy(self, now=None):
        """A handle was in use at `now` (a click's time; default: now)."""
        for handle in (self.triad, self.turn_handle, self.dir_handle):
            if handle is None:
                continue
            try:
                if handle.busy(now=now):
                    return True
            except TypeError:  # a handle whose busy() takes no time
                if handle.busy():
                    return True
        return False

    def _make_handles(self):
        self.remove_handles(keep_picker=True)
        if self._closed or not self._moving():
            return
        kind = self.options["move_type"]
        try:
            if kind == "translate" and self.options["direction"] == "pick":
                if self.options["dir_vec"] is not None:
                    self._make_direction_handle()
            elif kind in ("free", "translate"):
                self.triad = Triad(
                    self.view,
                    self._triad_center(),
                    self._size(),
                    turns=kind == "free" and not self.setting_pivot,
                    on_drag=self._dragged,
                    on_release=self._released,
                    on_handle=self._triad_handle,
                )
                last = self._box_handle
                if last and (last[0] == "move" or self.triad.turns):
                    self.triad.use(last)  # the box stays beside the handle last used
            elif kind == "rotate" and self.options["axis_dir"] is not None:
                self._make_turn_handle()
        except Exception as exc:
            warn("Move: no manipulator: %s" % exc)

    # -- the value boxes (Fusion shows the value beside the handle in use) -----------------------
    def _box_field(self, handle):
        """The dialog field a triad handle sets: X / Y / Z Distance or Angle (Pivot X / Y / Z
        while Set Pivot moves the manipulator)."""
        kind, index = handle
        if kind == "move":
            return (self.pivot_fields if self.setting_pivot else self.distance_fields)[index]
        return self.angle_fields[index]

    def _triad_handle(self, handle):
        """The triad's handle in use changed: its box (its field's value) goes beside it."""
        if self._closed or self.triad is None:
            return
        self._box_handle = handle
        field = self._box_field(handle)
        key = "%s%s%d" % (
            "pivot_" if self.setting_pivot and handle[0] == "move" else "",
            handle[0],
            handle[1],
        )
        self.value_boxes.attach(
            self.triad,
            key,
            lambda: field.widget.text(),
            lambda text: self._box_typed(field, text),
        )

    def _box_typed(self, field, text):
        """A value typed in a handle's box: as if typed in its field (a plain number is in
        the field's unit)."""
        if self._closed:
            return
        try:
            value = field.parse(text.strip().lstrip("="))
        except ValueError as exc:
            # a parameter or formula: taken as if typed in the field (it then follows it)
            formula = getattr(field, "formula_input", None)
            if formula is not None:
                formula.take(text.strip())  # (no value: formula_failed says why)
                return
            self.message.setText("⚠ " + str(exc))
            return
        self.message.setText("")
        for key, known in getattr(self, "value_fields", {}).items():
            if known is field:
                self.drop_formula(key)  # a plain number: it no longer follows a formula
        field.take(value)

    def _triad_center(self):
        o = self.options
        return self._pivot() + App.Vector(o["dx"], o["dy"], o["dz"])

    def _make_direction_handle(self):
        """Pick Direction's arrow at the middle of the objects, pointing the way a positive
        Distance moves them; dragging it changes the Distance, its box takes a typed one."""
        from . import handles3d

        self.dir_handle = handles3d.LinearHandle(
            self._pivot(),
            App.Vector(*self.options["dir_vec"]),
            self.options["distance"],
            self._size() * 0.6,
            on_drag=self._distance_dragged,
            on_release=lambda _v: self._released(),
        )
        field = self.distance
        self.value_boxes.attach(
            self.dir_handle,
            "distance",
            lambda: field.widget.text(),
            lambda text: self._box_typed(field, text),
        )

    def _distance_dragged(self, value):
        if self._closed:
            return
        self.busy()
        self.options["distance"] = float(value)
        self.drop_formula("distance")  # dragged: a number from now on (Fusion)
        self.distance.set_value(value)
        self._follow_drag()

    def _make_turn_handle(self):
        from .revolve_ui import AngleHandle

        point = App.Vector(*self.options["axis_point"])
        axis = App.Vector(*self.options["axis_dir"]).normalize()
        pivot = self._pivot()
        foot = point + axis * (pivot - point).dot(axis)
        zero = pivot - foot
        if zero.Length < 1e-6:
            zero = _perpendicular(axis)
        radius = max(zero.Length, self._size())
        zero.normalize()
        self.turn_handle = AngleHandle(
            foot,
            axis,
            zero,
            radius,
            self.options["angle"],
            self._size() * 0.35,
            on_drag=self._turned,
            on_release=lambda _v: self._released(),
        )
        field = self.angle
        self.value_boxes.attach(
            self.turn_handle,
            "angle",
            lambda: field.widget.text(),
            lambda text: self._box_typed(field, text),
        )

    def _place_handles(self):
        if self.triad is not None:
            self.triad.set_center(self._triad_center())
        if (
            self.dir_handle is not None
            and abs(self.dir_handle.value() - self.options["distance"]) > 1e-9
        ):
            self.dir_handle.set_value(self.options["distance"])
        if (
            self.turn_handle is not None
            and abs(self.turn_handle.angle() - self.options["angle"]) > 1e-9
        ):
            self.turn_handle.set_angle(self.options["angle"])

    def _dragged(self, kind, index, value):
        if self._closed:
            return
        self.busy()
        if self.setting_pivot:
            if kind != "move":
                return
            if self._pivot_drag_start is None:
                self._pivot_drag_start = App.Vector(self._triad_center())
            self._set_pivot_at(self._pivot_drag_start + AXES[index] * value)
            return
        keys = ("dx", "dy", "dz") if kind == "move" else ("rx", "ry", "rz")
        if self._drag_start is None:
            self._drag_start = dict(
                (k, self.options[k]) for k in ("dx", "dy", "dz", "rx", "ry", "rz")
            )
        key = keys[index]
        self.options[key] = self._drag_start[key] + value
        self.drop_formula(key)  # dragged: a number from now on (Fusion)
        fields = self.distance_fields if kind == "move" else self.angle_fields
        fields[index].set_value(self.options[key])
        if kind == "move" and self.triad is not None:
            self.triad.set_center(self._triad_center())
        self._follow_drag()

    def _turned(self, value):
        if self._closed:
            return
        self.busy()
        self.options["angle"] = float(value)
        self.drop_formula("angle")
        self.angle.set_value(value)
        self._follow_drag()

    def _released(self):
        self._drag_start = None
        self._pivot_drag_start = None
        self.busy()
        self.changed()
        if self.live.active():
            self.settle_now()  # the real result at once, where the picture was let go

    def _follow_drag(self):
        """A handle moved: the bodies are drawn where it puts them (move_live: nothing is
        rebuilt until it is let go). When the steps do not match the dialog's choices yet
        (a pick or Create Copy waiting for its rebuild) or the faces move (they reshape the
        body), the preview rebuilds as for a typed value."""
        items = self._live_items()
        if items is None:
            self.changed()
            return
        try:
            movement = move.transform(self.options)
        except move.MoveError:
            self.changed()
            return
        self.dirty = True  # OK (or the release) rebuilds the steps at this value
        self.live.show(items, movement)

    def _live_items(self):
        """(shown object, movement its shape has now) for each body the dialog moves (its Tip;
        for Create Copy the new body's), or None when the picture cannot simply be moved."""
        if self._faces_mode() or self.setting_pivot or self._timer.isActive():
            return None
        picked = list(self.options.get("bodies") or [])
        steps = [s for s in self.steps if bodies.alive(s)]
        if picked and not steps and not self.editing and not self.options["copy"]:
            # no steps yet (_waits_for_movement): each body's last step is drawn moved
            items = []
            for body in picked:
                shown = getattr(body, "Tip", None) if bodies.alive(body) else None
                if shown is None:
                    return None
                items.append((shown, App.Placement()))
            return items
        if not steps or len(steps) != len(picked):
            return None
        items = []
        for step in steps:
            if move_face.is_move_face(step) or not move.is_move(step):
                return None
            copy = move.is_copy(step)
            if copy != bool(self.options["copy"]):
                return None
            built = self._built.get(step.Name)
            owner = move.copy_body(step) if copy else bodies.body_of(step)
            shown = getattr(owner, "Tip", None) if owner is not None else None
            if built is None or shown is None:
                return None
            items.append((shown, built))
        return items

    def remove_handles(self, keep_picker=False):
        if not keep_picker:
            self.live.remove()  # the dialog closes: every view on its object again
        if not keep_picker and self.marks is not None:
            try:
                self.marks.remove()
            except Exception:
                pass
            self.marks = None
        for name in ("triad", "turn_handle", "dir_handle") + (
            () if keep_picker else ("axis_picker",)
        ):
            handle = getattr(self, name, None)
            if handle is not None:
                try:
                    handle.remove()
                except Exception:
                    pass
                setattr(self, name, None)

    # -- preview --------------------------------------------------------------------------------------
    def apply(self):
        if self._faces_mode():
            self._apply_faces()
            return
        if not self.options["bodies"]:
            if self.steps and not self.editing:
                for step in self.steps:
                    move.remove(step)
                self.steps = []
                self.target = None
            move.check(self.options)
        try:
            place = move.transform(self.options)
        except move.NeedsPick:
            if self.steps and not self.editing:
                for step in self.steps:
                    move.remove(step)
                self.steps = []
                self.target = None
            raise
        if self._waits_for_movement(place):
            move.check(self.options)  # (what is wrong with the picks is said at once)
            return
        first = not self.steps
        self.steps = move.build(self.options, self.steps)
        self.target = self.steps[0] if self.steps else None
        if first:
            # the steps were made just now (a drag let go, a value, a point, OK): each body's
            # previous last step stays drawn (where it was let go) until its Move step is
            # drawn (move_live): no frame drawn during the rebuild is without the body
            for step in self.steps:
                if bodies.alive(step) and not move.is_copy(step) and step.BaseFeature:
                    self.live.hand_over(step.BaseFeature, step)

    def _waits_for_movement(self, place):
        """A new Move makes its steps at the first movement (a drag let go, a value typed, a
        point picked), not when the bodies are picked (move-speed): a step that moves nothing
        cost a first drawing of each body's step and a rebuild of each body (15 s on a
        3,000-face part, 2 s on a part like Luca's Relic) before the manipulator could be
        used. OK with nothing moved still makes them (accept); Create Copy makes its copy at
        once (it shows the new body)."""
        return (
            not self.editing
            and not self.steps
            and not self._finishing
            and not self.options.get("copy")
            and move.is_identity(place)
        )

    def accept(self):
        self._finishing = True
        try:
            if not self.steps and not self._faces_mode() and self.options.get("bodies"):
                self.dirty = True  # nothing was moved: the steps are made now
            return super().accept()
        finally:
            self._finishing = False

    def _apply_faces(self):
        """Move Object Faces: a Move step (move_face.py) in the body of the faces, one each."""

        def drop():
            if self.steps and not self.editing:
                for step in self.steps:
                    if bodies.alive(step):
                        move_face.remove(step)
                self.steps = []
                self.target = None

        try:
            move_face.check(self.options)
        except move.NeedsPick:
            drop()
            raise
        self.steps = move_face.build_all(self.options, self.steps)
        self.target = self.steps[0]
        self._show_marks()

    def after_recompute(self):
        for step in self.steps:
            if not bodies.alive(step):
                continue
            body = move.copy_body(step) if move.is_copy(step) else bodies.body_of(step)
            if body is not None:
                bodies.show_tip(body)
        if self._faces_mode():  # a step left beside a moved face is said (move_face.py)
            proxies = [getattr(s, "Proxy", None) for s in self.steps if bodies.alive(s)]
            self.note.setText(tjoin(" ", [getattr(p, "note", "") or "" for p in proxies]).strip())
        self._note_built()
        self.live.reset()  # the steps show the real result now
        self._place_handles()

    def before_close(self, ok):
        self._ok = ok
        super().before_close(ok)

    def restore_view(self):
        super().restore_view()
        mc.restore_adopted(self, getattr(self, "_ok", False))

    def _note_built(self):
        """Remember the movement each step's shape has now (a failed step shows its body
        unmoved): the live picture of a drag moves on from it."""
        built = {}
        for step in self.steps:
            if not bodies.alive(step) or not move.is_move(step):
                continue
            state = list(getattr(step, "State", []))
            if "Touched" in state:
                continue  # not built at its values yet: a drag rebuilds first
            failed = "Invalid" in state or "Error" in state
            built[step.Name] = App.Placement() if failed else App.Placement(step.Movement)
        self._built = built

    def preview_steps(self):
        return [s for s in self.steps if bodies.alive(s)]

    def show_status(self):
        super().show_status()
        if self.setting_pivot and not self.waiting:
            self.info.setText(
                tr("Set Pivot: click a point of the model (a corner, an edge, a round edge's "
                "centre) or drag the arrows, then Done.")
            )

    def cleanup(self):
        super().cleanup()
        self.value_boxes.discard()

    def can_finish(self):
        if self._faces_mode() and not self._has_objects():
            return tr("Select the faces to move.")
        if not self._faces_mode() and not self.options["bodies"]:
            return tr("Select the bodies to move.")
        try:
            move.transform(self.options)
        except move.MoveError as exc:
            return str(exc)
        if not self.steps:
            return self.error or tr("Nothing to move yet.")
        return ""


def _box_of(shapes):
    return _union([shape.BoundBox for shape in shapes if not shape.isNull()])


def _union(boxes):
    if not boxes:
        return None
    box = App.BoundBox(boxes[0])
    for other in boxes[1:]:
        box.add(other)
    return box


def _design_box(obj):
    """The box of `obj`'s shape in design coordinates (bodies.global_shape's box), read from
    the shape itself when its body or component only shifts it (a turned one is copied and
    turned, as before)."""
    shape = obj.Shape
    if shape.isNull():
        return None
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        parent = None
    place = parent.getGlobalPlacement() if parent is not None else App.Placement()
    if abs(place.Rotation.Angle) > 1e-12:
        return bodies.global_shape(obj).BoundBox
    try:
        box = App.BoundBox(shape.optimalBoundingBox(False, False))  # (exact, as a copy's)
    except Exception:
        box = App.BoundBox(shape.BoundBox)
    box.move(place.Base)
    return box


def _snap(obj, short, point):
    """Fusion lights up the corner nearest the pointer: a click on an edge or a face close to
    one of its corners takes that corner (design coordinates), else None."""
    if point is None or not short.startswith(("Edge", "Face")):
        return None
    try:
        element = obj.Shape.getElement(short).copy()
        parent = obj.getParentGeoFeatureGroup()
        if parent is not None:
            element.transformShape(parent.getGlobalPlacement().toMatrix(), True)
    except Exception:
        return None
    if short.startswith("Edge"):
        reach = 0.12 * element.Length
    else:
        reach = 0.12 * element.BoundBox.DiagonalLength
    best = None
    for vertex in _corners(element):
        d = (vertex.Point - point).Length
        if d <= reach and (best is None or d < best[0]):
            best = (d, vertex.Point)
    return App.Vector(best[1]) if best else None


def _corners(element):
    """The corners a person sees on an edge or a face. The start point OpenCASCADE gives a
    full circle, and the ends of a cylinder's seam line, are not corners: a click on a
    round edge takes its centre (Fusion), never that hidden point."""
    edges = [element] if element.ShapeType == "Edge" else list(element.Edges)
    real = []
    for edge in edges:
        if edge.isClosed():
            continue  # a full circle or ellipse: its one vertex is a seam
        if element.ShapeType == "Face" and sum(1 for e in edges if e.isSame(edge)) > 1:
            continue  # a seam line (it bounds the face twice)
        real.append(edge)
    found = []
    for edge in real:
        for vertex in edge.Vertexes:
            if not any(vertex.isSame(v) for v in found):
                found.append(vertex)
    return found


def _perpendicular(axis):
    other = App.Vector(1, 0, 0) if abs(axis.x) < 0.9 else App.Vector(0, 1, 0)
    out = axis.cross(other)
    out.normalize()
    return out


def _picked_text(text):
    """A pick's text kept in the step ("Edge of Body 1"), to be shown; an object's own name stays as it is."""
    return known_text(text) if " of " in text else text


def _ref_text(obj, sub):
    if not sub:
        return obj.Label
    body = bodies.body_of(obj)
    where = body.Label if body is not None else obj.Label
    return mc.part_text(sub, where)


def _tell_mesh(obj, panel=None):
    """A click on a mesh body: with nothing picked yet its own Move/Copy (mesh_move_ui) takes
    over; else it is said that the two kinds are moved apart."""
    try:
        from . import commands, mesh

        if not mesh.is_mesh(obj):
            return
        if panel is None or panel.editing or panel.options["bodies"]:
            commands.tell(tr("Move/Copy moves mesh bodies and solid bodies apart: click a solid body."))
            return
        name, doc_name = obj.Name, obj.Document.Name

        def switch():
            try:
                if panel._closed:
                    return
                panel.reject()
                Gui.Selection.clearSelection()
                Gui.Selection.addSelection(doc_name, name)
                QtCore.QTimer.singleShot(0, lambda: Gui.runCommand("Fission180_MeshMove"))
            except Exception as exc:
                warn("Move/Copy: %s" % exc)

        QtCore.QTimer.singleShot(0, switch)
    except Exception as exc:
        warn("Move/Copy: %s" % exc)


class MoveCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Move/Copy"),
            "ToolTip": tr("Move or copy bodies: drag the arrows and turn handles, type distances "
            "and angles, rotate about an axis, or point to point (M)"),
            "Pixmap": ui_icon_path("move"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            if _in_sketch():
                Gui.runCommand("Fission180_SketchMove")  # M in a sketch moves sketch curves
                return
            from .scale_ui import _mesh_selected

            if _mesh_selected():
                Gui.runCommand("Fission180_MeshMove")  # (a mesh body has a Move/Copy of its own)
                return
            _start(panel_for_selection())
        except Exception as exc:
            warn("Move/Copy could not start: %s" % exc)


def panel_for_selection():
    """Fusion's Move takes what is selected: a component selected first (a browser row)
    opens it with Move Object Components."""
    try:
        from . import components
        from .bodies_panel import preselection

        if any(components.is_component(obj) and not short for obj, short, _p in preselection()):
            from .component_move_ui import ComponentMovePanel

            return ComponentMovePanel
    except Exception as exc:
        warn("Move/Copy: %s" % exc)
    return MovePanel


def switch_object_type(panel, doc_name, wanted, carry):
    """Move Object changed: this dialog closes (nothing done yet is kept) and the dialog
    for the other kind of object opens with the move type and values."""
    try:
        if panel._closed:
            return
        panel.reject()
    except Exception as exc:
        warn("Move: %s" % exc)
        return

    def reopen():
        try:
            if doc_name not in App.listDocuments():
                return
            from .bodies_panel import _open

            if wanted == "components":
                from .component_move_ui import ComponentMovePanel as panel_class
            else:
                panel_class = MovePanel
            _open(panel_class, App.getDocument(doc_name), carry=carry)
        except Exception as exc:
            warn("Move could not switch to %s: %s" % (wanted, exc))

    QtCore.QTimer.singleShot(0, reopen)


def _in_sketch():
    try:
        edit = Gui.ActiveDocument.getInEdit() if Gui.ActiveDocument is not None else None
        obj = edit.Object if edit is not None else None
        return obj is not None and obj.TypeId == "Sketcher::SketchObject"
    except Exception:
        return False


def edit(feature):
    _edit(MovePanel, feature)


COMMANDS = {"Fission180_Move": MoveCommand}
EDITORS = {"Fission180::MoveCopy": edit, "Fission180::" + move_face.FISSION180_TYPE: edit}
