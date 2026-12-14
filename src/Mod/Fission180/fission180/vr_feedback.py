# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the desktop says next to the mouse, said in VR too (the VR gap audit of 2026-12-14, items
3, 9 and 10; the rules and the maths: vr_feedback_core.py).

- THE MESSAGE LINE, just under the laser's dot, facing you: why something did not happen
  (commands.tell calls said(text): in orange), any other tooltip the desktop shows (looked at
  every frame: QToolTip), and the sketch tool's prompt beside the pointer (sketch_draw.Hint calls
  prompted(text, warning): its refusals in orange). It fades after a few seconds or when a new
  message comes. The desktop is unchanged: the hooks only tell VR, and only while VR runs.
- THE WORKING NOTE: `with busy("Saving a version of Bracket…"):` round a long blocking call (a
  save, Compute All; a preview recompute of a design whose last one was slow: slow_key) shows
  one VR frame at once with the note in front of your eyes (vr_view.show_now), so the picture
  the headset keeps showing while Fission computes explains itself. The note goes when the call
  ends. Not while VR is off.
- THE SELECTION BOX: while the laser drags a box on empty space (selection_ui's RubberBand on
  the desktop), its outline is drawn in VR on the plane through the laser's dot, square to the
  laser: blue for a window, dashed green for a crossing box, as on the desktop.

Layer is the VR app's layer (vr_view's contract C4, name "feedback"), the last one: the laser's
end is known by then. Never lets an exception out: one log line, VR goes on.
"""

import contextlib
import time

from . import vr_feedback_core as core
from . import vr_math as m
from . import warn

STATE = {
    "layer": None,  # the running session's Layer (None: VR is off, the hooks do nothing)
    "line": core.MessageLine(),
    "slow": core.Slow(),
    "busy": 0,  # busy() blocks running now (only the outermost shows a note)
    "prompt_source": None,  # id() of the sketch Hint whose prompt the line knows
    "notes": [],  # (text, shown) of the last working notes (tests)
    "clock": time.monotonic,  # what times a recompute (real work: real time)
    "warned": set(),
}
ON_WORKING = []  # tests: functions(text, shown) told right after a working frame was shown
BAND_NAME = "Fission180SelectionBand"  # (selection_ui.BAND_NAME)
PX_PER_LINE = 64  # the line's picture: pixels a line of text
LINE_PATTERN = 0xF0F0  # a crossing box's dashes


def _once(what, exc):
    key = "%s: %s" % (what, exc)
    if key in STATE["warned"]:
        return
    if len(STATE["warned"]) > 100:
        STATE["warned"].clear()
    STATE["warned"].add(key)
    warn("VR messages: %s" % key)


# -- what the rest of Fission calls -------------------------------------------------------------------
def said(text, kind="refusal"):
    """commands.tell: a message next to the mouse, shown in VR too (nothing while VR is off).
    True when VR shows it."""
    try:
        if STATE["layer"] is None:
            return False
        return STATE["line"].say(text, kind)
    except Exception as exc:
        _once("a message", exc)
        return False


def prompted(text, warning=False, source=None):
    """sketch_draw.Hint: the tool's prompt beside the pointer (warning: its refusal); text None:
    the Hint `source` is gone (its prompt goes from VR too)."""
    try:
        if STATE["layer"] is None:
            return False
        line = STATE["line"]
        if not text:
            if source is None or id(source) == STATE["prompt_source"]:
                STATE["prompt_source"] = None
                line.prompt(None)
            return False
        STATE["prompt_source"] = id(source) if source is not None else None
        return line.prompt(text, warning)
    except Exception as exc:
        _once("the sketch prompt", exc)
        return False


@contextlib.contextmanager
def busy(text, slow_key=None):
    """Round a long blocking call: VR shows a frame with `text` in front of your eyes first (and
    the note stays while the call runs). slow_key (a design's name): only when that design's
    last call under the same key took vr_feedback_core.SLOW_S or more (a preview recompute: most
    are quick); None: always (a save, Compute All). Yields True when the note was shown. Never
    raises of its own; what the call raises goes through."""
    layer = STATE["layer"]
    shown = False
    started = None
    if layer is not None:
        try:
            started = STATE["clock"]()
            if STATE["busy"] == 0 and (slow_key is None or STATE["slow"].due(slow_key)):
                shown = layer.working(text)
        except Exception as exc:
            _once("the working note", exc)
    STATE["busy"] += 1
    try:
        yield shown
    finally:
        STATE["busy"] = max(STATE["busy"] - 1, 0)
        if layer is not None:
            try:
                if slow_key is not None and started is not None:
                    STATE["slow"].took(slow_key, STATE["clock"]() - started)
                if shown:
                    layer.done_working()
            except Exception as exc:
                _once("the working note", exc)


def shown_text():
    """What VR's message line shows now: (text, kind) or None (tests)."""
    layer = STATE["layer"]
    return layer.line_shown if layer is not None else None


# -- drawing ------------------------------------------------------------------------------------------
def _qt():
    from .compat import QtCore, QtGui

    return QtCore, QtGui


def text_image(lines, colour, backing, px=PX_PER_LINE):
    """A picture of the lines (QImage), `px` pixels a line, in `colour` on a rounded backing."""
    QtCore, QtGui = _qt()
    font = QtGui.QFont()
    font.setPixelSize(max(8, int(px * 0.6)))
    font.setBold(True)
    metrics = QtGui.QFontMetrics(font)
    lines = list(lines) or [""]
    width = max(px, max(metrics.horizontalAdvance(line) for line in lines) + int(px * 0.7))
    height = px * len(lines)
    image = QtGui.QImage(width, height, QtGui.QImage.Format_ARGB32_Premultiplied)
    image.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
        fill = QtGui.QColor(backing)
        fill.setAlpha(225)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(QtCore.QRectF(0.5, 0.5, width - 1.0, height - 1.0), px * 0.25, px * 0.25)
        painter.setPen(QtGui.QColor(colour))
        painter.setFont(font)
        for i, line in enumerate(lines):
            painter.drawText(QtCore.QRectF(0, i * px, width, px), QtCore.Qt.AlignCenter, line)
    finally:
        painter.end()
    return image


class _Quad:
    """Lines of text on a flat picture centred on its node's origin, facing +Z, that can fade
    (its material's transparency)."""

    def __init__(self, coin):
        self.coin = coin
        self.switch = coin.SoSwitch()
        self.switch.whichChild = coin.SO_SWITCH_NONE
        sep = coin.SoSeparator()
        self.transform = coin.SoTransform()
        sep.addChild(self.transform)
        model = coin.SoLightModel()
        model.model = coin.SoLightModel.BASE_COLOR
        sep.addChild(model)
        self.material = coin.SoMaterial()
        self.material.diffuseColor.setValue(1.0, 1.0, 1.0)
        self.material.transparency.setValue(0.0)
        sep.addChild(self.material)
        self.texture = coin.SoTexture2()
        self.texture.model = coin.SoTexture2.MODULATE
        self.texture.wrapS = coin.SoTexture2.CLAMP
        self.texture.wrapT = coin.SoTexture2.CLAMP
        sep.addChild(self.texture)
        uv = coin.SoTextureCoordinate2()
        uv.point.setValues(0, 4, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
        sep.addChild(uv)
        self.corners = coin.SoCoordinate3()
        sep.addChild(self.corners)
        face = coin.SoFaceSet()
        face.numVertices.setValue(4)
        sep.addChild(face)
        self.switch.addChild(sep)
        self.painted = None
        self.aspect = 1.0  # width / height of the picture
        self.lines = 1
        self.alpha_now = None
        self.place = None  # (centre, turn, height) last put

    def paint(self, lines, colour, backing):
        key = (tuple(lines), colour, backing)
        if key == self.painted:
            return
        from .vr_room import texture_from_image

        image = text_image(lines, colour, backing)
        texture_from_image(image, self.texture)
        self.aspect = image.width() / float(max(image.height(), 1))
        self.lines = max(len(lines), 1)
        self.painted = key

    def put(self, place):
        centre, turn, height = place
        self.transform.translation.setValue(*centre)
        self.transform.rotation.setValue(*turn)
        w, h = height * self.aspect / 2.0, height / 2.0
        self.corners.point.setValues(0, 4, [(-w, -h, 0.0), (w, -h, 0.0), (w, h, 0.0), (-w, h, 0.0)])
        self.place = (tuple(centre), tuple(turn), float(height))

    def alpha(self, a):
        a = round(min(max(float(a), 0.0), 1.0), 3)
        if a != self.alpha_now:
            self.material.transparency.setValue(1.0 - a)
            self.alpha_now = a

    def show(self, on):
        coin = self.coin
        want = coin.SO_SWITCH_ALL if on else coin.SO_SWITCH_NONE
        if self.switch.whichChild.getValue() != want:
            self.switch.whichChild = want

    def shown(self):
        return self.switch.whichChild.getValue() == self.coin.SO_SWITCH_ALL


class _Box:
    """The selection box's outline in the room: a closed line, 2 pixels wide."""

    def __init__(self, coin):
        self.coin = coin
        self.switch = coin.SoSwitch()
        self.switch.whichChild = coin.SO_SWITCH_NONE
        sep = coin.SoSeparator()
        model = coin.SoLightModel()
        model.model = coin.SoLightModel.BASE_COLOR
        sep.addChild(model)
        self.colour = coin.SoBaseColor()
        sep.addChild(self.colour)
        self.style = coin.SoDrawStyle()
        self.style.lineWidth = 2.0
        sep.addChild(self.style)
        self.coords = coin.SoCoordinate3()
        sep.addChild(self.coords)
        self.line = coin.SoLineSet()
        sep.addChild(self.line)
        self.switch.addChild(sep)
        self.corners = None  # the corners drawn (room metres), or None
        self.crossing = False

    def draw(self, corners, crossing, rgb):
        points = [tuple(p) for p in corners] + [tuple(corners[0])]
        self.coords.point.setNum(len(points))
        self.coords.point.setValues(0, len(points), points)
        self.line.numVertices.setValue(len(points))
        self.colour.rgb.setValue(*rgb)
        self.style.linePattern = LINE_PATTERN if crossing else 0xFFFF
        self.corners = [tuple(p) for p in corners]
        self.crossing = bool(crossing)
        self.show(True)

    def show(self, on):
        coin = self.coin
        if not on:
            self.corners = None
        want = coin.SO_SWITCH_ALL if on else coin.SO_SWITCH_NONE
        if self.switch.whichChild.getValue() != want:
            self.switch.whichChild = want

    def shown(self):
        return self.switch.whichChild.getValue() == self.coin.SO_SWITCH_ALL


# -- the layer --------------------------------------------------------------------------------------
class Layer:
    """The feedback layer (vr_view's contract C4, name "feedback"): see the module's text."""

    name = "feedback"

    def __init__(self, ctx):
        from pivy import coin

        self.coin = coin
        self.ctx = ctx
        self.parent = ctx.room.overlay  # (room space, in front of the design)
        self.node = coin.SoSeparator()
        self.line = _Quad(coin)
        self.note = _Quad(coin)
        self.box = _Box(coin)
        for part in (self.box.switch, self.line.switch, self.note.switch):
            self.node.addChild(part)
        self.parent.addChild(self.node)
        self.line_shown = None  # (text, kind) the line shows now
        self.line_colour = None  # its text colour ("#rrggbb")
        self.note_text = None  # the working note shown now
        self._closed = False
        STATE["line"] = core.MessageLine()
        STATE["prompt_source"] = None
        STATE["layer"] = self

    # -- each frame ------------------------------------------------------------------------------
    def update(self, ctx):
        if self._closed:
            return
        self.ctx = ctx
        try:
            self._tooltip()
            self._line(ctx)
        except Exception as exc:
            _once("the message line", exc)
            self.line.show(False)
            self.line_shown = None
        try:
            self._box(ctx)
        except Exception as exc:
            _once("the selection box", exc)
            self.box.show(False)

    def _tooltip(self):
        from .compat import QtWidgets

        tip = QtWidgets.QToolTip
        STATE["line"].tooltip(tip.text() if tip.isVisible() else None)

    def _line(self, ctx):
        frame = ctx.frame
        now = float(getattr(frame, "time", 0.0) or 0.0)
        shown = STATE["line"].shown(now)
        head = getattr(frame, "head", None)
        if shown is None or head is None:
            self.line.show(False)
            self.line_shown = None
            return
        text, kind, alpha = shown
        from . import vr_look

        look = vr_look.current()
        lines = core.wrap(text)
        role = "refusal" if kind == "refusal" else "panel_text"
        self.line.paint(lines, look[role], look["label_backing"])
        laser = ctx.laser
        if laser.origin is not None and laser.direction is not None:
            dot = m.add(laser.origin, m.mul(laser.direction, float(laser.distance)))
        else:
            dot = core.no_laser_dot(head)
        place = core.line_place(head[0], dot, len(lines)) or core.line_place(head[0], core.no_laser_dot(head), len(lines))
        if place is None:
            self.line.show(False)
            self.line_shown = None
            return
        self.line.put(place)
        self.line.alpha(alpha)
        self.line.show(True)
        self.line_shown = (text, kind)
        self.line_colour = look[role]

    def _pointer(self, ctx):
        """The VR pointer (vr_pointer.Pointer) while its layer holds the left button, else None."""
        for slot in getattr(ctx, "slots", []):
            if slot.name == "pointer" and slot.on:
                layer = slot.layer
                if "left" in getattr(layer, "held", ()):
                    return getattr(layer, "pointer", None)
        return None

    def _box(self, ctx):
        pointer = self._pointer(ctx)
        laser = ctx.laser
        if pointer is None or pointer.camera is None or laser.origin is None or laser.direction is None:
            self.box.show(False)
            return
        gl = pointer.widget()
        if gl is None:
            self.box.show(False)
            return
        from .compat import QtWidgets

        band = gl.findChild(QtWidgets.QWidget, BAND_NAME)
        if band is None:
            parent = gl.parentWidget()
            band = parent.findChild(QtWidgets.QWidget, BAND_NAME) if parent is not None else None
        points = band.shape() if band is not None and getattr(band, "points", None) and not band.isHidden() else []
        if len(points) < 3:
            self.box.show(False)
            return
        vp = pointer.viewport(gl)
        world = ctx.world
        dot = m.add(laser.origin, m.mul(laser.direction, float(laser.distance)))
        rays = [pointer.camera.ray(vp, x, y) for x, y in points]
        corners = core.on_plane(rays, world.to_design(dot), world.dir_to_design(laser.direction))
        if corners is None:
            self.box.show(False)
            return
        from . import vr_look

        look = vr_look.current()
        crossing = bool(getattr(band, "crossing", False))
        colour = look["box_crossing"] if crossing else look["box_window"]
        self.box.draw([world.to_room(p) for p in corners], crossing, vr_look.rgb01(colour))

    # -- the working note ----------------------------------------------------------------------------
    def working(self, text):
        """A frame with `text` in front of your eyes, shown now (vr_view.show_now). True when it was
        shown; the note stays until done_working()."""
        from . import vr_look, vr_view

        lines = core.wrap(text)
        look = vr_look.current()
        self.note.paint(lines, look["accent"], look["label_backing"])
        ctx = self.ctx

        def prepare(frame_dict):
            head = m.pose_from7((frame_dict or {}).get("head"))
            if head is None:
                head = getattr(getattr(ctx, "frame", None), "head", None)
            if head is None:
                return
            self.note.put(core.note_place(head, len(lines)))
            self.note.alpha(1.0)
            self.note.show(True)

        shown = bool(vr_view.show_now(prepare))
        if not shown:
            self.note.show(False)
        self.note_text = text if shown else None
        STATE["notes"].append((text, shown))
        del STATE["notes"][:-20]
        for fn in list(ON_WORKING):
            try:
                fn(text, shown)
            except Exception as exc:
                _once("a test's working-note hook", exc)
        return shown

    def done_working(self):
        self.note.show(False)
        self.note_text = None

    def close(self):
        if STATE["layer"] is self:
            STATE["layer"] = None
        STATE["busy"] = 0
        self._closed = True
        STATE["line"].clear()
        try:
            if self.parent.findChild(self.node) >= 0:
                self.parent.removeChild(self.node)
        except Exception as exc:
            _once("closing", exc)


def layer(ctx):
    """The feedback layer, for vr_view (it loads every VR module by its layer(ctx), contract C4)."""
    return Layer(ctx)
