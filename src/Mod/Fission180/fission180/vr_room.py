# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR room: everything the headset shows, as one Coin scene that Python builds and
Fission180XR draws for each eye (the VR port's contract C4,
docs/superpowers/plans/2026-12-11-vr-port.md).

What is in it (room space: metres, +Y up, OpenXR's):

- a light that comes from your head (it turns with the head every frame, like the 3D view's
  head light);
- the skybox (vr_skybox: off, gradient, vaporwave, matrix, city; vr_settings.skybox()), drawn
  first, behind everything, around your head; none while a green-screen colour is keyed out;
- the floor grid: 2 m x 2 m of 10 cm squares in Fission blue, on the floor, under where your
  head was when VR started, shown only in the View workspace (Luca, 2026-12-12: it fights the
  sketch planes while building). It belongs to the room: moving the world never moves it;
- the WORLD: the 3D view's own scene graph (the design as the desktop draws it, so every change
  shows at once), placed where the grips put it (ctx.world: a position, a turn and a scale;
  scale 1.0 is true size), stood upright (CAD's Z up is the room's up) and centred on the
  design's middle. A 10 cm ruler stands beside the design, in the world (it scales with it);
- the scale label: a small status display on the right controller (Luca, 2026-12-12: the
  floating one "gets in the way ... anchor that to the right controller"), static to it, facing
  up and back: "1:1" in Fission blue ONLY at exactly true size, else the scale ("2.4x") in amber;
  "+ " in front while the left trigger is held as Shift (ctx.shift: the clicks add);
- the controllers drawn where they are (our own Quest-style model, vr_controller: the trigger,
  the grip, the stick and the buttons move and light up with the hand's input), the laser
  from the right controller (ending where ctx.laser.distance says, with a 2.4 mm dot; dimmed
  while a grip holds the world), small dots on a tracked hand's thumb and index finger tips.

The world follows the grips with the smoothing's weight (vr_math.WorldGrab, ctx.smoothing: Strong
by default): it lags behind and settles exactly where the hands put it. The drawn controllers are
never smoothed (exactly at the hands); the laser's weight is ctx.laser's (vr_view.Laser).

While keying is on (vr_settings.keying(): the void shows a green-screen colour), VR's own colours
here are kept clear of it (vr_look.set_key, set by ctx.apply_settings) and the skybox is hidden.
While passthrough shows the real room (ctx.passthrough: the headset's cameras behind the design),
the skybox and the floor grid are not drawn: the real room and its floor are there instead.

VR's own things (the overlay, the controllers and what they hold, the laser, finger tips) are
drawn in front of the design (vr_room_core.UI_DEPTH: what you see is what the laser takes).

For the other VR modules: Room.overlay (things in room space), Room.left / Room.right (things
held by a controller: children are in that controller's grip space, metres), Room.world_node
(children are in the design's millimetres), text_image / texture_from_image / TextQuad (text
painted with QPainter and shown on a flat quad).

The pure parts (label words, grid, ring, ruler, the status display's place) are in
vr_room_core.py, unit tested.
"""

import math

from . import vr_app_core
from . import vr_controller
from . import vr_look
from . import vr_settings_core
from . import vr_skybox
from . import warn
from . import vr_math as m
from . import vr_room_core as core

FLOOR_BLUE = (0.25, 0.66, 0.96)  # Fission blue (dimmed by the thin lines)
CONTROLLER_GREY = (0.62, 0.66, 0.72)
LASER_COLOUR = (0.25, 0.66, 0.96)
LASER_DIM = 0.35  # the laser's brightness while a grip holds the world
TIP_COLOUR = (0.95, 0.95, 0.95)
RULER_COLOUR = "#ebebeb"
BUZZ = (0.04, 0.6)  # seconds, strength: the world snapped to 1:1


def _qt():
    from PySide6 import QtCore, QtGui

    return QtCore, QtGui


# -- text on a texture (shared with the other VR modules) -----------------------------------------
def text_image(text, colour="#3fa9f5", px=64, backing="#101418", backing_alpha=210):
    """A picture of `text` (QImage), `px` pixels high, in `colour` on a rounded dark backing
    (backing None: on nothing, see-through)."""
    QtCore, QtGui = _qt()
    font = QtGui.QFont()
    font.setPixelSize(max(8, int(px * 0.62)))
    font.setBold(True)
    metrics = QtGui.QFontMetrics(font)
    width = max(px, metrics.horizontalAdvance(text) + int(px * 0.6))
    image = QtGui.QImage(width, px, QtGui.QImage.Format_ARGB32_Premultiplied)
    image.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
        if backing is not None:
            fill = QtGui.QColor(backing)
            fill.setAlpha(int(backing_alpha))
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(QtCore.QRectF(0.5, 0.5, width - 1.0, px - 1.0), px * 0.25, px * 0.25)
        painter.setPen(QtGui.QColor(colour))
        painter.setFont(font)
        painter.drawText(QtCore.QRectF(0, 0, width, px), QtCore.Qt.AlignCenter, text)
    finally:
        painter.end()
    return image


def texture_from_image(image, texture=None):
    """An SoTexture2 showing the QImage (texture: one to fill again, else a new one)."""
    from pivy import coin

    _QtCore, QtGui = _qt()
    # OpenGL's rows run from the bottom: the picture's top row goes last.
    rgba = image.convertToFormat(QtGui.QImage.Format_RGBA8888).mirrored(False, True)
    data = bytes(rgba.constBits())[: rgba.width() * rgba.height() * 4]
    if texture is None:
        texture = coin.SoTexture2()
        texture.model = coin.SoTexture2.MODULATE
        texture.wrapS = coin.SoTexture2.CLAMP
        texture.wrapT = coin.SoTexture2.CLAMP
    texture.image.setValue(coin.SbVec2s(rgba.width(), rgba.height()), 4, data)
    return texture


class TextQuad:
    """A flat picture of a line of text, centred on its node's origin in the local XY plane,
    facing +Z, `height` high (in the units of where it is put: metres in the room,
    millimetres in the world). Lit by nothing (always its own colours)."""

    def __init__(self, height, px=64, backing="#101418"):
        from pivy import coin

        self.height = float(height)
        self.px = int(px)
        self.backing = backing
        self.text = None
        self.colour = None
        self.width = self.height
        self.node = coin.SoSeparator()
        model = coin.SoLightModel()
        model.model = coin.SoLightModel.BASE_COLOR
        self.node.addChild(model)
        white = coin.SoBaseColor()
        white.rgb.setValue(1.0, 1.0, 1.0)
        self.node.addChild(white)
        self.texture = coin.SoTexture2()
        self.texture.model = coin.SoTexture2.MODULATE
        self.texture.wrapS = coin.SoTexture2.CLAMP
        self.texture.wrapT = coin.SoTexture2.CLAMP
        self.node.addChild(self.texture)
        uv = coin.SoTextureCoordinate2()
        uv.point.setValues(0, 4, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
        self.node.addChild(uv)
        self.corners = coin.SoCoordinate3()
        self.node.addChild(self.corners)
        face = coin.SoFaceSet()
        face.numVertices.setValue(4)
        self.node.addChild(face)
        self._size(self.height, self.height)

    def _size(self, width, height):
        w, h = width / 2.0, height / 2.0
        self.corners.point.setValues(0, 4, [(-w, -h, 0.0), (w, -h, 0.0), (w, h, 0.0), (-w, h, 0.0)])

    def set_text(self, text, colour="#3fa9f5"):
        """Paints the text (only when it or its colour changed)."""
        if text == self.text and colour == self.colour:
            return
        image = text_image(text, colour, self.px, self.backing)
        texture_from_image(image, self.texture)
        self.width = self.height * image.width() / float(image.height())
        self._size(self.width, self.height)
        self.text, self.colour = text, colour


# -- small Coin helpers ---------------------------------------------------------------------------
def _hex01(rgb):
    return "#%02x%02x%02x" % tuple(int(round(c * 255.0)) for c in rgb)


def _switch(coin, child=None, on=False):
    sw = coin.SoSwitch()
    if child is not None:
        sw.addChild(child)
    sw.whichChild = coin.SO_SWITCH_ALL if on else coin.SO_SWITCH_NONE
    return sw


def _show(coin, which, on):
    """which: a switch's whichChild field, looked up once (_which): all its children or none."""
    want = coin.SO_SWITCH_ALL if on else coin.SO_SWITCH_NONE
    if which.getValue() != want:
        which.setValue(want)


def _which(switch):
    """A switch's whichChild field, looked up once and kept with it: pivy's switch.whichChild looks
    the field up by name on every use (about 30 us each, most of the room's time per frame)."""
    return switch.getField("whichChild")


class _Kept:
    """A node's field looked up once (as _which) and the value the room last gave it: the same
    value is not set again (Coin would tell the whole room it changed and drop its caches for
    nothing: a controller put down, a hand not seen). Only the room sets these fields."""

    __slots__ = ("field", "value")

    def __init__(self, node, name):
        self.field = node.getField(name)
        self.value = None

    def set(self, *value):
        if value != self.value:
            self.field.setValue(*value)
            self.value = value


def _set_pose(transform, pose):
    (x, y, z), (qx, qy, qz, qw) = pose
    transform.translation.setValue(x, y, z)
    transform.rotation.setValue(qx, qy, qz, qw)


def in_front(coin, sep):
    """sep's things are VR's own: drawn in front of the design (vr_room_core.UI_DEPTH)."""
    band = coin.SoDepthBuffer()
    band.range.setValue(*core.UI_DEPTH)
    sep.addChild(band)
    return band


def _unlit(coin, sep, rgb, line_width=None):
    model = coin.SoLightModel()
    model.model = coin.SoLightModel.BASE_COLOR
    sep.addChild(model)
    colour = coin.SoBaseColor()
    colour.rgb.setValue(*rgb)
    sep.addChild(colour)
    if line_width is not None:
        style = coin.SoDrawStyle()
        style.lineWidth = line_width
        sep.addChild(style)
    return colour


def _lines(coin, sep, segments):
    """Straight segments ((a, b) each) in one SoIndexedLineSet: Coin draws it as one vertex array
    (an SoLineSet of two-point lines sends a glBegin / glEnd per segment). Same lines."""
    points = []
    for a, b in segments:
        points.append(tuple(a))
        points.append(tuple(b))
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(points), points)
    sep.addChild(coords)
    lines = coin.SoIndexedLineSet()
    index = []
    for i in range(len(segments)):
        index.extend((2 * i, 2 * i + 1, -1))
    lines.coordIndex.setValues(0, len(index), index)
    sep.addChild(lines)
    return coords


def controller_shape(coin):
    """The simple controller (only when vr_controller's model cannot be read): a handle (along
    the grip's -Z, where OpenXR's grip pose points) and a ring over the knuckles."""
    shape = coin.SoSeparator()
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*CONTROLLER_GREY)
    material.specularColor.setValue(0.3, 0.3, 0.3)
    material.shininess = 0.4
    shape.addChild(material)
    handle = coin.SoSeparator()
    place = coin.SoTransform()
    place.translation.setValue(0.0, -0.005, 0.025)
    place.rotation.setValue(*m.axis_angle((1.0, 0.0, 0.0), math.radians(80.0)))
    handle.addChild(place)
    cylinder = coin.SoCylinder()
    cylinder.radius = 0.016
    cylinder.height = 0.1
    handle.addChild(cylinder)
    shape.addChild(handle)
    ring = coin.SoSeparator()
    place = coin.SoTransform()
    place.translation.setValue(0.0, 0.035, -0.03)
    place.rotation.setValue(*m.axis_angle((1.0, 0.0, 0.0), math.radians(40.0)))  # (facing up and back)
    ring.addChild(place)
    points, faces = core.ring_mesh(0.042, 0.006, around=24, sides=6)
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(points), points)
    ring.addChild(coords)
    index = []
    for face in faces:
        index.extend(face)
        index.append(-1)
    mesh = coin.SoIndexedFaceSet()
    mesh.coordIndex.setValues(0, len(index), index)
    ring.addChild(mesh)
    shape.addChild(ring)
    return shape


class _Follow:
    """A controller's place in the room: switch { transform (grip pose), drawn controller,
    the children the other modules put there (Room.left / Room.right) }."""

    def __init__(self, coin, shape):
        self.transform = coin.SoTransform()
        self.drawn = _switch(coin, shape, on=False)
        self.node = coin.SoSeparator()  # Room.left / Room.right
        sep = coin.SoSeparator()
        in_front(coin, sep)  # (the controller and what it holds: in front of the design)
        sep.addChild(self.transform)
        sep.addChild(self.drawn)
        sep.addChild(self.node)
        self.switch = _switch(coin, sep, on=False)
        # what the room sets every frame (_which, _Kept)
        self.shown = _which(self.switch)
        self.drawn_shown = _which(self.drawn)
        self.at = _Kept(self.transform, "translation")
        self.turn = _Kept(self.transform, "rotation")

    def place(self, pose):
        """The grip pose (as _set_pose, through the kept fields)."""
        (x, y, z), (qx, qy, qz, qw) = pose
        self.at.set(x, y, z)
        self.turn.set(qx, qy, qz, qw)


class _Tips:
    """A tracked hand's thumb and index finger tips, as two small dots."""

    def __init__(self, coin):
        sep = coin.SoSeparator()
        in_front(coin, sep)
        self.colour = _unlit(coin, sep, TIP_COLOUR)
        self.moves = []
        for _ in range(2):
            one = coin.SoSeparator()
            move = coin.SoTranslation()
            one.addChild(move)
            dot = coin.SoSphere()
            dot.radius = 0.006
            one.addChild(dot)
            sep.addChild(one)
            self.moves.append(move)
        self.switch = _switch(coin, sep, on=False)
        self.shown = _which(self.switch)  # (what the room sets every frame: _which, _Kept)
        self.at = [_Kept(move, "translation") for move in self.moves]


# -- the room -------------------------------------------------------------------------------------
class Room:
    """The scene the headset shows (see the module's text). root goes to Fission180XR.start."""

    def __init__(self, view, world=None):
        from pivy import coin

        self.coin = coin
        self.view = view
        self.world = world if world is not None else m.World()
        self.grab = m.WorldGrab(self.world)
        self.placed = False  # the world was put in front of you (at the first head pose)
        self.floor = "headset"  # info()["floor"]: "headset" or "guess"
        self.box = None  # the design's (min, max) in millimetres when it was placed
        self.size_mm = 1.0
        self._dim = None
        self._look_key = None  # the look (Dark, Light, Neon Lights) the colours are in
        self._look = None
        self._look_count = 0
        self._floor_placed = False
        self._applied = None
        self._view_ui = None
        self.keying = False  # a green-screen colour is keyed out (apply_settings)
        self.passthrough = False  # the real room shows behind the design (apply_settings)
        self.skybox_choice = vr_settings_core.DEFAULT_SKYBOX
        self.root = coin.SoSeparator()

        self.light = coin.SoDirectionalLight()
        self.light.intensity = 0.9
        self.light.direction.setValue(0.2, -0.3, -1.0)
        self.root.addChild(self.light)

        self.skybox = vr_skybox.Skybox()  # (first: behind everything)
        self.root.addChild(self.skybox.switch)

        floor = coin.SoSeparator()
        self.floor_at = coin.SoTranslation()
        floor.addChild(self.floor_at)
        self.floor_colour = _unlit(coin, floor, FLOOR_BLUE, line_width=1.0)
        _lines(coin, floor, [((a[0], 0.0, a[1]), (b[0], 0.0, b[1])) for a, b in core.grid_lines()])
        self.floor_switch = _switch(coin, floor, on=False)
        self.root.addChild(self.floor_switch)

        self.world_node = coin.SoSeparator()
        self.world_transform = coin.SoTransform()
        self.world_node.addChild(self.world_transform)
        upright = coin.SoRotationXYZ()  # CAD's +Z (up) is the room's +Y
        upright.axis = coin.SoRotationXYZ.X
        upright.angle = -math.pi / 2.0
        self.world_node.addChild(upright)
        self.centre = coin.SoTranslation()
        self.world_node.addChild(self.centre)
        self.ruler = coin.SoSeparator()
        self.ruler_switch = _switch(coin, self.ruler, on=True)  # (hidden in View: only the bodies)
        self.world_node.addChild(self.ruler_switch)
        self.scene = None
        try:
            self.scene = view.getSceneGraph() if view is not None else None
        except Exception:
            self.scene = None
        if self.scene is not None:
            self.world_node.addChild(self.scene)
        self.world_switch = _switch(coin, self.world_node, on=False)  # (shown once placed)
        self.root.addChild(self.world_switch)

        # the drawn controllers (vr_controller: left, right); the simple shape when a model's data
        # cannot be read
        self.controllers = [vr_controller.make(coin, "left"), vr_controller.make(coin, "right")]
        self._size_controllers()
        simple = controller_shape(coin) if None in self.controllers else None
        self.controller_material = simple.getChild(0) if simple is not None else None  # (its SoMaterial)
        self._follow = [_Follow(coin, c.node if c is not None else simple) for c in self.controllers]
        for follow in self._follow:
            self.root.addChild(follow.switch)
        self.left = self._follow[0].node
        self.right = self._follow[1].node

        self._tips = [_Tips(coin), _Tips(coin)]
        for tips in self._tips:
            self.root.addChild(tips.switch)

        laser = coin.SoSeparator()
        in_front(coin, laser)
        self.laser_colour = _unlit(coin, laser, LASER_COLOUR, line_width=2.0)
        self.laser_line = _lines(coin, laser, [((0.0, 0.0, 0.0), (0.0, 0.0, -3.0))])
        self.laser_dot = coin.SoTranslation()
        laser.addChild(self.laser_dot)
        dot = coin.SoSphere()
        dot.radius = core.LASER_DOT_RADIUS
        laser.addChild(dot)
        self.laser_dot_shape = dot
        self.laser_switch = _switch(coin, laser, on=False)
        self.root.addChild(self.laser_switch)

        label = coin.SoSeparator()  # the status display, in the right controller's grip space
        self.label_transform = coin.SoTransform()
        _set_pose(self.label_transform, core.status_pose())
        label.addChild(self.label_transform)
        self.label = TextQuad(core.STATUS_HEIGHT)
        label.addChild(self.label.node)
        self.label_switch = _switch(coin, label, on=False)
        self.right.addChild(self.label_switch)

        self.overlay = coin.SoSeparator()
        in_front(coin, self.overlay)  # (panels, the number pad, dialogs: in front of the design)
        self.root.addChild(self.overlay)

        # the fields set every frame (or while the world moves), looked up once (_which, _Kept)
        self._light_direction = _Kept(self.light, "direction")
        self._floor_shown = _which(self.floor_switch)
        self._ruler_shown = _which(self.ruler_switch)
        self._world_shown = _which(self.world_switch)
        self._laser_shown = _which(self.laser_switch)
        self._label_shown = _which(self.label_switch)
        self._laser_points = self.laser_line.getField("point")
        self._laser_ends = None  # (the laser line's two ends as last set)
        self._laser_end = _Kept(self.laser_dot, "translation")
        self._world_at = self.world_transform.getField("translation")
        self._world_turn = self.world_transform.getField("rotation")
        self._world_scale = self.world_transform.getField("scaleFactor")
        self._centre_at = self.centre.getField("translation")
        self.apply_world()

    # -- the design's size and the world's place ------------------------------------------------
    def measure(self):
        """The design's box (millimetres) from the 3D view's scene (as Fit All sees it):
        ((min), (max)) or None for an empty design."""
        if self.scene is None:
            return None
        coin = self.coin
        action = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(100, 100))
        action.apply(self.scene)
        box = action.getBoundingBox()
        if box.isEmpty():
            return None
        return tuple(box.getMin().getValue()), tuple(box.getMax().getValue())

    def place(self, head):
        """True size, in front of you (at the start and on reset): the design's middle about
        35 cm + half its size ahead and a little low, facing you, level."""
        box = None
        try:
            box = self.measure()
        except Exception:
            box = None
        if box is not None:
            bmin, bmax = box
            self.world.centre_mm = tuple((a + b) / 2.0 for a, b in zip(bmin, bmax))
            self.size_mm = max(max(b - a for a, b in zip(bmin, bmax)), 1.0)
            self.box = box
        m.place_in_front(self.world, head, self.size_mm)
        self.placed_head = head  # (tests: where you were when it was put in front of you)
        self.grab = m.WorldGrab(self.world)
        if not self._floor_placed:  # the floor is the room's: placed once, under where you stood
            y = m.floor_height(self.floor, head)
            self.floor_at.translation.setValue(head[0][0], y, head[0][2])
            self._floor_placed = True
            self._grid()
        self.placed = True
        _show(self.coin, self._world_shown, self.scene is not None)
        self._build_ruler()
        self.apply_world()

    def fit(self, head, box):
        """Fit: this box of the design (least, most; mm) in front of you (vr_math.fit_in_front)."""
        bmin, bmax = box
        self.world.centre_mm = tuple((a + b) / 2.0 for a, b in zip(bmin, bmax))
        m.fit_in_front(self.world, head, max(b - a for a, b in zip(bmin, bmax)))
        self.grab = m.WorldGrab(self.world)
        self.apply_world()

    def keep(self):
        """Where the design is now (vr_view keeps it while Home or another flat page is in front: put_back)."""
        return {"world": self.world.copy(), "box": self.box, "size_mm": self.size_mm}

    def put_back(self, kept):
        """The design back where keep() found it (back on it after Home: its zoom and place as
        they were), not put in front of you afresh as place() does."""
        self.world.take(kept["world"])
        self.box = kept.get("box")
        self.size_mm = kept.get("size_mm", self.size_mm)
        self.grab = m.WorldGrab(self.world)
        self.placed = True
        _show(self.coin, self._world_shown, self.scene is not None)
        self._build_ruler()
        self.apply_world()

    def set_scene(self, view):
        """Another design in front (the ≡ menu's document tabs, New, Open): VR shows view's
        scene graph in the world instead (placed in front again by the caller: ctx.reset_world).
        view None (Home, no design in front): nothing in the world; the room, the controllers
        and the panels stay."""
        scene = None
        if view is not None:
            try:
                scene = view.getSceneGraph()
            except Exception:
                scene = None
        if self.scene is not None:
            try:
                self.world_node.removeChild(self.scene)
            except Exception:
                pass
        self.scene = scene
        self.view = view if scene is not None else None
        self.box = None
        self.ruler.removeAllChildren()
        if scene is not None:
            self.world_node.addChild(scene)
        _show(self.coin, self._world_shown, scene is not None and self.placed)
        if scene is None:
            _show(self.coin, self._label_shown, False)

    def _build_ruler(self):
        coin = self.coin
        self.ruler.removeAllChildren()
        if self.box is None:
            return
        r = core.ruler(*self.box)
        colour = vr_look.safe(RULER_COLOUR)  # (clear of a green-screen colour)
        _unlit(coin, self.ruler, vr_look.rgb01(colour), line_width=2.0)
        (x0, y0, z0), end = r["start"], r["end"]
        segments = [(r["start"], end)] + [((x, y0, z0), (x, y0, z0 + size)) for x, size in r["ticks"]]
        _lines(coin, self.ruler, segments)
        text = coin.SoSeparator()
        at = coin.SoTransform()
        at.translation.setValue((x0 + end[0]) / 2.0, y0, z0 + 16.0)
        at.rotation.setValue(*m.axis_angle((1.0, 0.0, 0.0), math.pi / 2.0))  # standing, facing -Y
        text.addChild(at)
        quad = TextQuad(15.0, backing=None)
        quad.set_text(r["text"], colour)
        text.addChild(quad.node)
        self.ruler.addChild(text)
        self._ruler_text = quad

    def apply_world(self):
        """ctx.world into the world's transform (only when it changed: an unchanged world
        keeps Coin's caches)."""
        w = self.world
        now = (tuple(w.position), tuple(w.orientation), float(w.scale), tuple(w.centre_mm))
        if now == self._applied:
            return
        self._applied = now
        (x, y, z), (qx, qy, qz, qw) = w.position, w.orientation
        self._world_at.setValue(x, y, z)
        self._world_turn.setValue(qx, qy, qz, qw)
        s = w.scale * 0.001  # the design is in millimetres, the room in metres
        self._world_scale.setValue(s, s, s)
        c = w.centre_mm
        self._centre_at.setValue(-c[0], -c[1], -c[2])

    # -- every frame -------------------------------------------------------------------------------
    def _laser_rgb(self):
        return vr_look.rgb01(self._look["laser"]) if self._look else LASER_COLOUR

    def _follow_look(self):
        """VR's own colours in the look Fission uses (Dark, Light, Neon Lights), kept clear of a
        green-screen colour (vr_look): the floor grid, the laser, the drawn controllers, the
        scale label's backing, the ruler, the finger tips; the skybox in the look's colours.
        Looked at every 30 frames (the look can change in Preferences while VR runs) and at
        once after apply_settings."""
        self._look_count -= 1
        if self._look_count > 0 and self._look is not None:
            return
        self._look_count = 30
        try:
            key = vr_look.key()
            if key == self._look_key:
                return
            look = vr_look.current()
            self._look_key, self._look = key, look
            self.floor_colour.rgb.setValue(*vr_look.rgb01(look["grid"]))
            k = LASER_DIM if self._dim else 1.0
            self.laser_colour.rgb.setValue(*(c * k for c in vr_look.rgb01(look["laser"])))
            if self.controller_material is not None:
                self.controller_material.diffuseColor.setValue(*vr_look.rgb01(look["controller"]))
            for controller in self.controllers:
                if controller is not None:
                    controller.set_look(key[0] if key else "dark", look, vr_look.key_rgb())
            self.label.backing = look["label_backing"]
            self.label.text = None  # (painted again, on the new backing)
            tip = vr_look.rgb01(vr_look.safe(_hex01(TIP_COLOUR)))
            for tips in self._tips:
                tips.colour.rgb.setValue(*tip)
            if self.box is not None:
                self._build_ruler()
            self._show_skybox()
        except Exception as exc:
            warn("VR room: the look's colours: %s" % exc)

    # -- the settings: keying, passthrough, the skybox ----------------------------------------------
    def apply_settings(self, keying, skybox, passthrough=False):
        """ctx.apply_settings: keying on or off (VR's colours then follow vr_look's key colour at
        the next frame), passthrough shown or not (the skybox and the floor grid hidden while it
        is), the skybox chosen (none while keying or passthrough), the drawn controllers' size."""
        self.keying = bool(keying)
        self.passthrough = bool(passthrough)
        self.skybox_choice = vr_settings_core.clean_skybox(skybox)
        self._look_count = 0  # (the colours again at the next frame)
        self._show_skybox()
        self._size_controllers()

    def _size_controllers(self):
        """The drawn controllers at the size the VR page chose (vr_settings.controller_size)."""
        try:
            from . import vr_settings

            size = vr_settings.controller_size()
        except Exception:
            size = vr_settings_core.DEFAULT_CONTROLLER_SIZE
        for controller in self.controllers:
            if controller is not None:
                controller.set_size(size)

    def _show_skybox(self):
        kind = vr_settings_core.skybox_shown(self.skybox_choice, self.keying, self.passthrough)
        if kind is None:
            self.skybox.show(None)
            return
        from . import theme

        try:
            look = theme.name()
        except Exception:
            look = "dark"
        self.skybox.show(kind, look, vr_look.current())  # (built again only when the look changed)

    def _grid(self):
        """The floor grid only in the View workspace (and once it is on the floor), never over the
        real room (passthrough); the ruler only outside it (Luca, 2026-12-13: "In view mode, it
        should only be the bodies that are viewable")."""
        in_view = False
        try:
            if self._view_ui is None:
                from . import view_ui

                self._view_ui = view_ui
            in_view = bool(self._view_ui.active())
        except Exception:
            in_view = False
        _show(self.coin, self._floor_shown, core.grid_shown(self._floor_placed, in_view, self.passthrough))
        _show(self.coin, self._ruler_shown, core.ruler_shown(in_view))

    def update(self, ctx):
        """Before the layers: the head light, the world put in front at the first head pose,
        the controllers and finger tips exactly where they are, the world moved by the grips
        (with the smoothing's weight: it lags and settles)."""
        coin = self.coin
        frame = ctx.frame
        head = frame.head
        self._follow_look()
        self._grid()
        if head is not None:
            self._light_direction.set(*core.head_light(head[1]))
            if self.skybox.kind is not None:
                try:
                    self.skybox.update(head, frame.time)
                except Exception as exc:  # (never the rest of the room's frame: no skybox then)
                    warn("VR room: the skybox: %s; it is switched off" % exc)
                    self.skybox.show(None)
            if not self.placed:
                self.place(head)
        for i, hand in enumerate(frame.hands):
            follow = self._follow[i]
            if hand.grip is not None:
                follow.place(hand.grip)
            _show(coin, follow.shown, hand.grip is not None)
            _show(coin, follow.drawn_shown, hand.source == "controller")
            if hand.source == "controller" and self.controllers[i] is not None:
                self.controllers[i].update(hand)  # (its trigger, grip, stick, buttons; never raises)
            tips = self._tips[i]
            seen = hand.source == "hand" and hand.tip_thumb is not None and hand.tip_index is not None
            if seen:
                tips.at[0].set(*hand.tip_thumb)
                tips.at[1].set(*hand.tip_index)
            _show(coin, tips.shown, seen)
        # the grips hold the big screen while one is in front (Home, a drawing, a schematic: vr_home), else the
        # design's world
        screen = getattr(ctx, "screen", None)
        if self.placed or screen is not None:
            weight = vr_settings_core.smoothing_weights(getattr(ctx, "smoothing", None))[0]
            hands = vr_app_core.grab_hands(frame)
            if screen is not None:
                snapped = screen.hold(hands, frame.dt, head, weight)
            else:
                self.grab.weight = weight
                self.grab.update(hands, frame.dt)
                snapped = self.grab.snapped
            if snapped:  # a short buzz: exactly true size again (the screen's: its normal size)
                for i, (holding, pose) in enumerate(hands):
                    if holding and pose is not None:
                        ctx.haptic(i, BUZZ[0], BUZZ[1])
        self.apply_world()

    def after(self, ctx):
        """After the layers: the laser drawn to ctx.laser.distance, the scale label, the world
        (a layer may have moved it)."""
        coin = self.coin
        laser = ctx.laser
        if laser.origin is not None and laser.direction is not None:
            end = m.add(laser.origin, m.mul(laser.direction, float(laser.distance)))
            ends = (tuple(laser.origin), tuple(end))
            if ends != self._laser_ends:  # (the same line is not set again: _Kept)
                self._laser_points.setValues(0, 2, [ends[0], end])
                self._laser_ends = ends
            self._laser_end.set(*end)
            screen = getattr(ctx, "screen", None)
            dim = screen.holding() if screen is not None else self.grab.holding() > 0
            if dim != self._dim:
                k = LASER_DIM if dim else 1.0
                self.laser_colour.rgb.setValue(*(c * k for c in self._laser_rgb()))
                self._dim = dim
            _show(coin, self._laser_shown, True)
        else:
            _show(coin, self._laser_shown, False)
        if self.placed and self.scene is not None:
            look = self._look or {}
            text, colour = core.scale_label(self.world.scale, look.get("accent", core.TRUE_COLOUR),
                                            look.get("warn", core.SCALED_COLOUR),
                                            adding=bool(getattr(ctx, "shift", False)))  # (Shift held: "+")
            self.label.set_text(text, colour)  # (on the right controller: it moves with it)
            _show(coin, self._label_shown, True)
        self.apply_world()

    def label_text(self):
        """What the scale label says now (tests)."""
        return self.label.text

    def close(self):
        """VR ends: the 3D view's scene is no longer held by the room."""
        try:
            if self.scene is not None:
                self.world_node.removeChild(self.scene)
        except Exception:
            pass
        self.scene = None
        self.view = None
