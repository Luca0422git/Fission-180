# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's flat panels: pictures floating in the room or held on a controller, that the right
controller's laser uses like a mouse (docs/superpowers/plans/2026-12-11-vr-port.md, contract C5).

- Panel(name, width_m, height_m, parent, px_per_m=1600, tile_px=None): a flat picture of width_m x height_m
  metres. parent is ctx.room.overlay (room space), ctx.room.left or ctx.room.right (it then moves
  with that controller; its pose is in the controller's own space). node (the Coin node under
  parent), visible, set_pose(pose), paint(fn) (fn(QPainter, w_px, h_px) draws a fresh picture of
  w_px x h_px pixels, w_px = width_m * px_per_m), paint(fn, only=[QRectF, ...]) (the same picture
  painted again in these places alone: fn paints as before, what it draws elsewhere is clipped away;
  a big picture that changes in places while it shows is cut into tiles of about tile_px, and only
  the tiles that changed go to the graphics card), image (the last picture painted, or None),
  set_image(qimage), destroy(). The laser calls
  on_hover(x_px, y_px), on_press(button, x_px, y_px), on_release(button, x_px, y_px), on_leave()
  and on_wheel(steps) (assign functions; button is "left" or "right"; steps +1 = wheel up).
  Callbacks run inside the VR frame: something that can open a modal dialog (a command) is
  better started with QTimer.singleShot(0, ...).
- MirrorPanel(name, widget, width_m, parent): a live picture of a real Qt widget (Fission's
  browser, a dialog, a menu). The laser's moves, clicks and wheel go to the child widget under
  the spot as real mouse events (handed over just after the VR frame, so a menu or dialog the
  click opens runs its own loop outside it, and VR keeps drawing meanwhile). Desktop widgets are
  never re-parented.
  A panel takes the laser only where it is seen (Panel.takes_laser).
- Layer: the panels layer of the VR app (vr_view's contract C4, name "panels"). Each frame it
  finds the nearest visible panel under the laser, claims the laser for it, and sends it the
  moves, the right trigger (left button), A (right button: vr_input.RIGHT_CLICK) and the right
  thumbstick (wheel), with a small buzz on a press; while B is held the mirrored widgets' mouse
  events carry Shift (Luca, 2026-12-14: B held while clicking is Shift; vr_input.shift), and while
  the left trigger is held as Shift (the VR round 4: pointer.modifiers()). A press
  that starts on a panel is released there (review focus 1). It also shows the X panel and every
  pop-up window as panels (vr_windows.py), and while VR runs FreeCAD's file dialogs are Qt's own
  (the native Windows one cannot be shown in VR).

Every handler catches everything and logs once ("[Fission 180] VR panels: ...").
"""

import collections
import contextlib
import itertools
import math
import sys
import time
import zlib

from pivy import coin

from . import log, pointer, warn
from . import vr_math as m
from . import vr_paint
from . import vr_panels_core as core
from .compat import QtCore, QtGui, QtWidgets
from . import vr_input
from .vr_input import RIGHT_CLICK
from .vr_room_core import UI_DEPTH

NO_TURN = (0.0, 0.0, 0.0, 1.0)
MAX_TEXTURE = 4096
REFUSED_BUZZ = (0.08, 0.15)  # seconds, strength: a press that clicked nothing (a click is short and firm)
LASER_ON_PANEL = 0.5  # metres: the laser's length when a held panel's spot is unknown

_PANELS = []  # every live panel, oldest first
_SERIAL = itertools.count(1)
# QUEST HOOK (fission180/quest_mode.py sets it; None on a PC): on the Quest a message box (and Qt's
# error message, colour and font dialogs) is not modal to Qt while it is up (Qt kept a closed one
# on its list of modal windows: quest_mode._box_shown), so VR asks Quest mode for the one up and
# treats it as modal: a function() -> that dialog, or None.
MODAL_BOX = None
STATE = {
    "last_press": None,  # {"point": room point, "time": frame time, "panel": Panel or None}
    "press_widget": None,  # the widget the last VR press went to (vr_keypad)
    "press_serial": 0,  # counts the VR presses on mirrored widgets
    "presses": collections.deque(maxlen=6),  # what the last presses and releases did (last_presses)
    "shift": False,  # B is held (vr_input.shift): the mirrored widgets' mouse events carry Shift
    "grabs": 0,  # pictures grabbed of mirrored widgets (tests)
    "warned": set(),
    "quit_hooked": False,
}


def _warn_once(what, exc):
    key = "%s: %s" % (what, exc)
    if key in STATE["warned"]:
        return
    if len(STATE["warned"]) > 200:
        STATE["warned"].clear()
    STATE["warned"].add(key)
    warn("VR panels: %s" % key)


def _note(panel, what, spot, widget=None):
    """One press or release for last_presses()."""
    try:
        name = ""
        if widget is not None:
            text = getattr(widget, "text", None)
            name = " on %s %r" % (type(widget).__name__, str(text())[:20] if callable(text) else widget.objectName())  # no-tr
        STATE["presses"].append("%.2f s, %s at %.0f, %.0f%s: %s" % (  # no-tr
            panel._now, panel.name, spot.x(), spot.y(), name, what))
    except Exception:
        pass


def last_presses():
    """What the last presses and releases on the mirrored widgets did, oldest first (the tests'
    failure messages: a press that did nothing says why)."""
    return list(STATE["presses"])


def alive(widget):
    """The Qt object still exists (it may have been deleted behind Python's back). (Asked
    many times a frame: no import statement, each one passes PySide's import hook.)"""
    if widget is None:
        return False
    try:
        shiboken6 = sys.modules.get("shiboken6")
        if shiboken6 is None:
            import shiboken6

        return shiboken6.isValid(widget)
    except Exception:
        return False


def live():
    """Every panel that has not been destroyed, oldest first."""
    return [p for p in _PANELS if not p.destroyed]


def _same(a, b):
    try:
        return a is b or (a is not None and b is not None and a == b)
    except Exception:
        return False


def room_pose(panel, ctx):
    """The panel's pose in the room: under ctx.room.left / right its pose is composed with that
    controller's grip pose; None when that controller is not seen now."""
    room = getattr(ctx, "room", None)
    for index, side in ((0, "left"), (1, "right")):
        node = getattr(room, side, None) if room is not None else None
        if node is not None and _same(panel.parent, node):
            frame = getattr(ctx, "frame", None)
            grip = frame.hands[index].grip if frame is not None else None
            return m.pose_mul(grip, panel.pose) if grip is not None else None
    return panel.pose


# -- Panel -----------------------------------------------------------------------------------------


class _Tile:
    """A piece of a panel's picture with a texture of its own: `cut` is where it lies in it (pixels from its
    top-left corner: left, top, right, bottom; None: all of it, whatever its size)."""

    def __init__(self, cut=None):
        self.cut = cut
        self.fill = (0.0, 0.0, 1.0, 1.0)  # the part of the texture that is seen: s, t from, s, t to
        self.texture = coin.SoTexture2()
        self.texture.model = coin.SoTexture2.MODULATE
        self.texture.wrapS = coin.SoTexture2.CLAMP
        self.texture.wrapT = coin.SoTexture2.CLAMP
        self.texcoords = coin.SoTextureCoordinate2()
        self.coords = coin.SoCoordinate3()
        self.face = coin.SoFaceSet()
        self.face.numVertices.setValue(4)
        self.nodes = (self.texture, self.texcoords, self.coords, self.face)


class Panel:
    """A flat picture in VR (see the module text)."""

    def __init__(self, name, width_m, height_m, parent, px_per_m=1600, tile_px=None):
        self.name = name
        self.key = next(_SERIAL)
        self.width_m = float(width_m)
        self.height_m = float(height_m)
        self.px_per_m = float(px_per_m)
        self.parent = parent
        self.pose = ((0.0, 0.0, 0.0), NO_TURN)
        self.on_hover = None
        self.on_press = None
        self.on_release = None
        self.on_leave = None
        self.on_wheel = None
        self.destroyed = False
        self.takes_all = False  # True: its see-through parts take the laser too (an open pin menu)
        self._alpha = None  # how solid its picture is (a QImage, any size), None: not known
        self.image = None  # the last picture painted (paint), None: none yet, or one set as a whole since
        self._visible = True
        self._now = 0.0
        self._tile_px = tile_px
        self._tiles = [_Tile(cut) for cut in core.tiles(self.w_px, self.h_px, tile_px)]
        self._build()
        if parent is not None:
            parent.addChild(self.node)
        _PANELS.append(self)

    @property
    def w_px(self):
        return max(1, int(round(self.width_m * self.px_per_m)))

    @property
    def h_px(self):
        return max(1, int(round(self.height_m * self.px_per_m)))

    @property
    def size_px(self):
        return self.w_px, self.h_px

    def _build(self):
        self._cut_w, self._cut_h = self.w_px, self.h_px  # the size of picture the tiles were cut for
        self.node = coin.SoSeparator()
        self._switch = coin.SoSwitch()
        self._switch.whichChild = 0
        body = coin.SoSeparator()
        # in front of the design, wherever it is (a panel behind the design is seen where the
        # laser takes it: what you see is what you click), still hidden by a nearer panel
        band = coin.SoDepthBuffer()
        band.range.setValue(*UI_DEPTH)
        body.addChild(band)
        self._transform = coin.SoTransform()
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        material = coin.SoMaterial()
        material.diffuseColor.setValue(1.0, 1.0, 1.0)
        material.transparency.setValue(0.0)
        complexity = coin.SoComplexity()
        complexity.textureQuality = 0.4  # linear filtering, no mipmaps: sharp text, cheap uploads
        for child in (self._transform, light, material, complexity):
            body.addChild(child)
        self._body = body
        for tile in self._tiles:
            for child in tile.nodes:
                body.addChild(child)
        self._switch.addChild(body)
        self.node.addChild(self._switch)
        self._geometry()
        blank = QtGui.QImage(4, 4, QtGui.QImage.Format_RGBA8888)
        try:
            from . import vr_look

            blank.fill(vr_look.colour("panel", 235))  # (the look's panel colour until painted)
        except Exception:
            blank.fill(QtGui.QColor(38, 40, 46, 235))
        for tile in self._tiles:
            self._send(tile, blank, (0.0, 0.0, 1.0, 1.0))

    def _cut(self, w, h):
        """Pieces for a picture of another size (each is empty until its part of the picture is sent)."""
        for tile in self._tiles:
            for child in tile.nodes:
                self._body.removeChild(self._body.findChild(child))
        self._cut_w, self._cut_h = w, h
        self._tiles = [_Tile(cut) for cut in core.tiles(w, h, self._tile_px)]
        self._geometry()
        for tile in self._tiles:
            for child in tile.nodes:
                self._body.addChild(child)

    def _geometry(self, only=None):
        w, h = self.width_m, self.height_m
        for tile in self._tiles if only is None else (only,):
            a, b, c, d = 0.0, 0.0, 1.0, 1.0  # left, top, right, bottom, as parts of the panel
            if tile.cut is not None:
                a, b, c, d = (v / float(side) for v, side in zip(tile.cut, (self._cut_w, self._cut_h) * 2))
            x0, x1, y0, y1 = (a - 0.5) * w, (c - 0.5) * w, (0.5 - d) * h, (0.5 - b) * h
            tile.coords.point.setValues(0, 4, [(x0, y0, 0.0), (x1, y0, 0.0), (x1, y1, 0.0), (x0, y1, 0.0)])
            s0, t0, s1, t1 = tile.fill
            tile.texcoords.point.setValues(0, 4, [(s0, t0), (s1, t0), (s1, t1), (s0, t1)])

    # -- C5 --------------------------------------------------------------------------------------
    @property
    def visible(self):
        return self._visible and not self.destroyed

    @visible.setter
    def visible(self, on):
        on = bool(on)
        if on == self._visible or self.destroyed:
            return
        self._visible = on
        self._switch.whichChild = 0 if on else -1

    def set_pose(self, pose):
        """Where the panel is, in its parent's space (its middle; its picture faces +Z)."""
        position = tuple(float(x) for x in pose[0])
        turn = tuple(float(x) for x in pose[1])
        if (position, turn) == self.pose:
            return
        self.pose = (position, turn)
        self._transform.translation.setValue(*position)
        self._transform.rotation.setValue(coin.SbRotation(*turn))

    def takes_laser(self, u, v):
        """True when the panel is seen at u, v (or a few millimetres from it). Where its picture
        is see-through nobody knows it is there, so the laser goes on to what is behind it: the
        task panel was 19 x 30 cm of nothing before its content came, the palette's rectangle is
        three quarters empty, and both took the laser off the design."""
        alpha = self._alpha
        if self.takes_all or alpha is None:
            return True
        w, h = alpha.width(), alpha.height()
        return core.seen_near(
            lambda a, b: QtGui.qAlpha(alpha.pixel(min(int(a * w), w - 1), min(int(b * h), h - 1))),
            u, v, self.width_m, self.height_m)

    def set_size(self, width_m, height_m, px_per_m=None):
        """A new size in metres (and pixels per metre); the picture is stretched to it until the
        next one comes."""
        width_m, height_m = float(width_m), float(height_m)
        if px_per_m is not None:
            self.px_per_m = float(px_per_m)
        if abs(width_m - self.width_m) < 1e-7 and abs(height_m - self.height_m) < 1e-7:
            return
        self.width_m, self.height_m = width_m, height_m
        self._geometry()

    def paint(self, fn, only=None):
        """A fresh picture: fn(QPainter, w_px, h_px) draws it (on transparent). True when done.
        only: the places (QRectF, in pixels) that changed since the last one: fn then paints into that picture,
        emptied there and clipped to them."""
        if self.destroyed:
            return False
        w, h = self.w_px, self.h_px
        image, clip = self.image, None
        if only is not None and image is not None and (image.width(), image.height()) == (w, h):
            clip = vr_paint.region_of(only, w, h)
            if clip.isEmpty():
                return True
        else:
            image = QtGui.QImage(w, h, QtGui.QImage.Format_ARGB32_Premultiplied)
            image.fill(QtCore.Qt.transparent)
        self.image = None  # (until it is done: one that failed half way is not painted on)
        painter = QtGui.QPainter(image)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
            painter.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
            if clip is not None:
                painter.setClipRegion(clip)
                vr_paint.clear(painter, w, h)
            fn(painter, w, h)
        except Exception as exc:
            _warn_once("painting %s" % self.name, exc)  # no-tr
            return False
        finally:
            painter.end()
        try:
            done = self._upload(image, clip)
        except Exception as exc:
            _warn_once("picture of %s" % self.name, exc)  # no-tr
            return False
        if done:
            self.image = image
        return done

    def set_image(self, qimage):
        """Show a QImage (stretched over the panel; its alpha makes it see-through)."""
        if self.destroyed or qimage is None or qimage.isNull():
            return False
        self.image = None
        try:
            return self._upload(qimage)
        except Exception as exc:
            _warn_once("picture of %s" % self.name, exc)  # no-tr
            return False

    def _upload(self, image, changed=None):
        """Into Coin's textures (changed: a QRegion, the only places that are not as they were)."""
        if self._tiles[0].cut is None:
            return self._upload_whole(image)
        if (image.width(), image.height()) != (self._cut_w, self._cut_h):
            image = image.scaled(self._cut_w, self._cut_h, QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.SmoothTransformation)
            changed = None
        self._alpha = image
        for tile in self._tiles:
            place = self._piece_rect(tile)
            if changed is None or changed.intersects(place):
                self._send_piece(tile, image.copy(place), place)
        return True

    def _piece_rect(self, tile):
        """The part of the picture a tile's texture holds (a QRect): the tile and a texel more on each side, the
        next tile's, so no seam shows where they meet; at the picture's own top and right edges a see-through one
        (core.texture_side), at the others none."""
        left, top, right, bottom = tile.cut
        x0, y0 = left - (1 if left > 0 else 0), top - 1
        x1, y1 = right + 1, bottom + (1 if bottom < self._cut_h else 0)
        return QtCore.QRect(x0, y0, x1 - x0, y1 - y0)

    def _send_piece(self, tile, piece, place):
        left, top, right, bottom = tile.cut
        w, h, foot = float(place.width()), float(place.height()), place.y() + place.height()
        self._send(tile, piece, ((left - place.x()) / w, (foot - bottom) / h, (right - place.x()) / w, (foot - top) / h))

    def _send(self, tile, image, fill):
        """A picture into a tile's texture: RGBA bytes, rows bottom-up (OpenGL's order, Qt's are top-down)."""
        rows = image.convertToFormat(QtGui.QImage.Format_RGBA8888).mirrored(False, True)
        tile.texture.image.setValue(coin.SbVec2s(rows.width(), rows.height()), 4, rows.constBits().tobytes())
        if fill != tile.fill:
            tile.fill = fill
            self._geometry(tile)

    def _upload_whole(self, image):
        """The whole picture into one texture, padded by a transparent row or column where its side is
        not a power of two (core.texture_side; the picture fills the s, t part of it)."""
        img = image.convertToFormat(QtGui.QImage.Format_RGBA8888)
        w, h = img.width(), img.height()
        if w < 1 or h < 1:
            return False
        if w > MAX_TEXTURE or h > MAX_TEXTURE:
            img = img.scaled(min(w, MAX_TEXTURE), min(h, MAX_TEXTURE), QtCore.Qt.KeepAspectRatio,
                             QtCore.Qt.SmoothTransformation)
            w, h = img.width(), img.height()
        self._alpha = img.scaled(max(w // 4, 1), max(h // 4, 1)).convertToFormat(QtGui.QImage.Format_Alpha8)
        full_w, full_h = core.texture_side(w), core.texture_side(h)
        if (full_w, full_h) != (w, h):
            # (outside the picture: 0, see-through; the row more is the top one of the rows bottom-up)
            img = img.copy(0, h - full_h, full_w, full_h)
        self._send(self._tiles[0], img, (0.0, 0.0, w / float(full_w), h / float(full_h)))
        return True

    def tick(self, now):
        """Each frame (the panels layer): nothing for a plain panel."""

    def destroy(self):
        """Gone from VR (safe to call twice)."""
        if self.destroyed:
            return
        self.destroyed = True
        self._release_widgets()
        try:
            if self.parent is not None:
                index = self.parent.findChild(self.node)
                if index >= 0:
                    self.parent.removeChild(index)
        except Exception as exc:
            _warn_once("removing %s" % self.name, exc)  # no-tr
        try:
            _PANELS.remove(self)
        except ValueError:
            pass
        self.on_hover = self.on_press = self.on_release = self.on_leave = self.on_wheel = None

    def _release_widgets(self):
        """(MirrorPanel: let go of the widget's held buttons and hover.)"""


# -- MirrorPanel -----------------------------------------------------------------------------------

_POINTER = {"module": None, "tried": False}
_REFUSED = {}  # id(window) -> until when a window that would not become active is not waited for


def _pointer_at(global_point):
    """Fission's shared pointer module (vr port Task 3), when it is there: during the event,
    QCursor.pos() questions answer the VR spot."""
    if not _POINTER["tried"]:
        _POINTER["tried"] = True
        try:
            from . import pointer

            _POINTER["module"] = pointer
        except Exception:
            _POINTER["module"] = None
    module = _POINTER["module"]
    if module is None:
        return contextlib.nullcontext()
    try:
        return module.at(global_point)
    except Exception:
        return contextlib.nullcontext()


_OUTBOX = collections.deque()  # (widget, event, global point or None), oldest first
_DELIVERY = {"due": False}


def send_later(target, event, global_point=None):
    """Hand an event to a widget from the event loop, just after this VR frame (in the order
    given, for every panel). Never inside the frame: a click that opens a menu or a modal dialog
    runs that window's own loop from there, and VR keeps drawing meanwhile (the VR timer runs in
    that loop). With a global_point, Fission's shared pointer (pointer.at) answers that spot to
    QCursor.pos() questions while the event is handled."""
    _OUTBOX.append((target, event, global_point))
    if not _DELIVERY["due"]:
        _DELIVERY["due"] = True
        QtCore.QTimer.singleShot(0, _deliver)


def call_later(fn):
    """Run fn() from the event loop just after this VR frame, in order with the events
    send_later hands over (the number pad puts a field's caret back between its keys)."""
    _OUTBOX.append((None, fn, None))
    if not _DELIVERY["due"]:
        _DELIVERY["due"] = True
        QtCore.QTimer.singleShot(0, _deliver)


def _deliver():
    _DELIVERY["due"] = False  # (a loop opened by an event below delivers what comes meanwhile)
    while _OUTBOX:
        target, event, point = _OUTBOX.popleft()
        if target is None and callable(event):
            try:
                event()
            except RuntimeError:
                pass  # (the widget went meanwhile)
            except Exception as exc:
                _warn_once("a step between events", exc)  # no-tr
            continue
        if not alive(target):
            continue
        try:
            with _pointer_at(point) if point is not None else contextlib.nullcontext():
                QtWidgets.QApplication.sendEvent(target, event)
        except RuntimeError:
            pass  # (the widget went while it handled it)
        except Exception as exc:
            _warn_once("handing an event to %s" % type(target).__name__, exc)  # no-tr


def pending_events():
    """Events waiting to be handed to widgets (tests)."""
    return len(_OUTBOX)


def _cpp(widget):
    try:
        import shiboken6

        return shiboken6.getCppPointer(widget)[0]
    except Exception:
        return id(widget)


class _PaintWatch(QtCore.QObject):
    """Tells a mirror panel that its widget (or one inside it) repainted."""

    PAINTED = None
    MOVED = None  # what can put another widget under a point of the panel

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        if _PaintWatch.PAINTED is None:
            _PaintWatch.PAINTED = (QtCore.QEvent.Paint, QtCore.QEvent.Resize)
            _PaintWatch.MOVED = (QtCore.QEvent.Move, QtCore.QEvent.Resize, QtCore.QEvent.Show, QtCore.QEvent.Hide,
                                 QtCore.QEvent.ChildAdded, QtCore.QEvent.ChildRemoved, QtCore.QEvent.ZOrderChange)

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
            panel = self.panel
            if kind == QtCore.QEvent.Show and not panel._grabbing and not event.spontaneous():
                # (until the next picture; the window system's own Show, a window that reached
                # the screen a moment later, brings nothing new)
                panel._unseen.add(_cpp(obj))
            if kind in _PaintWatch.MOVED and not panel._grabbing:
                panel._moved = True
            if kind in _PaintWatch.PAINTED:
                if not panel._grabbing:
                    panel._dirty = True
            elif kind == QtCore.QEvent.ChildAdded:
                panel._rescan = True  # (watched from the next VR frame, once it is built)
        except Exception:
            pass
        return False


def _value(flag):
    return flag.value if hasattr(flag, "value") else int(flag)


def _digest(rect, image):
    """What a grabbed picture is, to see whether it changed (and tests: what it shows)."""
    return (rect.x(), rect.y(), rect.width(), rect.height(), image.width(), image.height(),
            zlib.adler32(image.constBits()))


def _cut_to_shape(widget, rect, image):
    """A window cut to a shape (setMask: Fission's marking menu, cut to its ring, buttons and
    list) shows nothing outside it on the desktop, but QWidget.grab paints its whole rectangle:
    Luca's Quest showed a blue-grey rectangle behind the ring (0.1.0-beta.4.5.2). The grabbed
    part `rect` (widget pixels) of such a window: every pixel outside the shape made fully
    see-through (in the picture's own pixels: a picture with a device pixel ratio is painted
    on in widget pixels). Any other widget's picture as it was."""
    if not widget.isWindow():
        return image
    shape = widget.mask()
    if shape.isEmpty():
        return image
    outside = QtGui.QRegion(rect).subtracted(shape)
    if outside.isEmpty():
        return image
    out = image.convertToFormat(QtGui.QImage.Format_ARGB32_Premultiplied)
    painter = QtGui.QPainter(out)
    try:
        painter.setCompositionMode(QtGui.QPainter.CompositionMode_Clear)
        painter.setClipRegion(outside.translated(-rect.x(), -rect.y()))
        painter.fillRect(QtCore.QRect(0, 0, rect.width(), rect.height()), QtCore.Qt.transparent)
    finally:
        painter.end()
    return out


def open_popup():
    """The pop-up window open now, on a screen or not (vr_pointer.open_popup), or None."""
    from .vr_pointer import open_popup as popup_now

    return popup_now()


def _close_popup():
    """Closes the pop-up window open now; True when there was one. Never raises."""
    try:
        popup = open_popup()
        if popup is None:
            return False
        popup.close()
        return True
    except RuntimeError:
        return False  # (deleted meanwhile)
    except Exception as exc:
        _warn_once("closing the open menu", exc)  # no-tr
        return False


def _proxy_end(widget):
    seen = 0
    while widget is not None and widget.focusProxy() is not None and seen < 20:
        widget = widget.focusProxy()
        seen += 1
    return widget


def _takes_click_focus(widget):
    click = _value(QtCore.Qt.ClickFocus)
    end = _proxy_end(widget)
    if (_value(widget.focusPolicy()) & click) != click:
        return False
    return end is widget or (_value(end.focusPolicy()) & click) == click


def give_focus(target, pos):
    """What Qt does for a real press (QApplicationPrivate::giveFocusAccordingToFocusPolicy;
    a press sent by VR does not do it): the first widget from the one pressed up to its window that
    takes focus by a click gets it. pos: the press in target's coordinates."""
    widget, point = target, QtCore.QPoint(pos)
    for _ in range(64):
        if widget is None:
            return None
        if widget.isEnabled() and widget.rect().contains(point) and _takes_click_focus(widget):
            widget.setFocus(QtCore.Qt.MouseFocusReason)
            return widget
        if widget.isWindow():
            return None
        if _proxy_end(widget).hasFocus():
            return None
        point += widget.pos()
        widget = widget.parentWidget()
    return None


class MirrorPanel(Panel):
    """A live picture of a Qt widget, clicked through (see the module text).

    region: optional fn(widget) -> QRect, the part of the widget shown (the timeline's steps
    only, a dialog's content); px_per_m: keep this many pixels per metre (the panel's width then
    follows the widget's); otherwise the width stays width_m and its height follows the
    widget's shape. max_height: a taller picture is shown at this height (more pixels per
    metre: a tall dialog on the left controller); max_width the same for a wider one (with
    px_per_m: the Home page, vr_home). grab_every: at most one new picture this often (seconds;
    a big widget that is slow to grab: the Home page). tile_px: its picture is cut into pieces of about this
    side, and only those that are not as they were are sent (the big screens: most of a page stays as it is
    while the laser moves over it, and all of it is up to 22 MB).

    Two trigger pulls on the same spot are a double click (vr_panels_core.Clicks): timed by the
    VR frame's clock, within DOUBLE_SLOP_M on the panel (a trigger pull jerks the laser), the
    second press landing where the first one did.

    The big screens (vr_home) change while they are shown: set_scale(times) makes the panel that much
    bigger than its size rule says (the grips), set_fine(ratio) takes its picture with that many pixels for
    one of the widget's (text stays sharp on a screen made big); eye_m is how far it is from the eyes. steady:
    the pixels a trigger pull's jerk may move the laser and still be a click (vr_panels_core.held_still), 0: a
    press drags at once, as on the small panels."""

    GRAB_EVERY = 1.0 / 15.0  # at most 15 new pictures a second (a widget that keeps repainting)
    _old_because = ""  # why _seen_at said None (last_presses)
    HOLD_FOR = 0.3  # seconds a click on another window waits for that window to be the active one

    def __init__(self, name, widget, width_m, parent, region=None, px_per_m=None, max_height=None, max_width=None,
                 grab_every=None, tile_px=None):
        self.name = name
        self.widget = widget
        self._region_fn = region
        self.scale = 1.0  # times the size its rule gives it (set_scale)
        self.fine = None  # its picture's pixels for one of the widget's (set_fine), None: as the window has them
        self.eye_m = 1.0  # metres from the eyes, where that is more than arm's length (vr_home)
        self.steady = 0.0
        self._pressed_at = None  # (time, x, y) of a press that has not dragged yet
        self._density = float(px_per_m) if px_per_m else None
        self._max_height = float(max_height) if max_height else None
        self._max_width = float(max_width) if max_width else None
        self._grab_every = max(float(grab_every), self.GRAB_EVERY) if grab_every else self.GRAB_EVERY
        self._wanted_width = float(width_m)
        self._rect = self._region()
        rw, rh = max(self._rect.width(), 1), max(self._rect.height(), 1)
        width_m = self._width_for(rw, rh)
        self._digest = None
        self._grabbed_at = None
        self._every = self._grab_every
        self._dirty = True  # it repainted since the last picture (the first one is due)
        self._grabbing = False
        self._rescan = True
        self._watch = None
        self._unseen = set()  # widgets shown since the last picture (their keys)
        self._moved = True  # something in the widget moved, came or went since self._places
        self._places = []  # where each widget was in the last picture (_take_places)
        self._ride = QtCore.QPointF(0.0, 0.0)  # how far the pressed widget had moved since then
        self._ride_from = None  # where the pressed button was at the press (_carried)
        self._watched = {}  # widgets told to say when they repaint: key -> widget
        self._under = None  # the widget under the laser (it was sent Enter)
        self._grabber = None  # the widget a held button was pressed on
        self._buttons = QtCore.Qt.NoButton
        self._held = set()
        self._last_local = QtCore.QPointF(rw / 2.0, rh / 2.0)
        self._clicks = core.Clicks()
        self._holding = None  # (window, until): events wait for that window to become active
        self._queue = []
        self.pieces = (0, 0)  # (sent, all) of the last picture (tests)
        self.costs = (0, 0.0, 0.0)  # (how many, seconds in all, the most) new pictures took (_note_cost)
        super().__init__(name, width_m, width_m * rh / float(rw), parent, px_per_m=rw / float(width_m),
                         tile_px=tile_px)
        self.on_hover = self._hover
        self.on_press = self._press
        self.on_release = self._release
        self.on_leave = self._leave
        self.on_wheel = self._wheel
        self._watch = _PaintWatch(self)
        self._watch_tree()

    # -- the picture ---------------------------------------------------------------------------
    def _width_for(self, rw, rh):
        """The panel's width in metres for a shown part rw x rh pixels (see the class text)."""
        if self._density:
            density = self._density
            if self._max_height:
                density = core.fit_density(rh, density, self._max_height)
            if self._max_width:
                density = core.fit_density(rw, density, self._max_width)
            return rw / density
        width = self._wanted_width
        if self._max_height and width * rh / float(rw) > self._max_height:
            width = self._max_height * rw / float(rh)
        return width

    def set_scale(self, scale):
        """This many times as big as its size rule says; its picture is stretched to it."""
        scale = float(scale)
        if abs(scale - self.scale) < 1e-6:
            return
        self.scale = scale
        self._resize(self._rect)

    def _resize(self, rect):
        rw, rh = max(rect.width(), 1), max(rect.height(), 1)
        width = self._width_for(rw, rh) * self.scale
        # (Panel's own: the pixels per metre asked for stay the panel's own choice)
        Panel.set_size(self, width, width * rh / float(rw), px_per_m=rw / float(width))

    def set_fine(self, ratio):
        """The next picture has this many pixels for one of the widget's (1.0, 1.5 or 2.0)."""
        if ratio != self.fine:
            self.fine = ratio
            self._dirty = True

    def usable(self):
        return not self.destroyed and alive(self.widget)

    def _region(self):
        widget = self.widget
        full = widget.rect()
        if self._region_fn is not None:
            try:
                rect = QtCore.QRect(self._region_fn(widget)).intersected(full)
                if rect.width() > 0 and rect.height() > 0:
                    return rect
            except Exception as exc:
                _warn_once("the shown part of %s" % self.name, exc)  # no-tr
        return QtCore.QRect(0, 0, max(full.width(), 1), max(full.height(), 1))

    def region_size(self):
        return (self._rect.width(), self._rect.height())

    def set_size(self, width_m, height_m, px_per_m=None):
        if px_per_m is not None and self._density:
            self._density = float(px_per_m)  # (a panel that keeps its pixels per metre keeps this one)
        Panel.set_size(self, width_m, height_m, px_per_m)

    def global_rect(self):
        """Where the shown part is on the desktop (global pixels)."""
        if not self.usable():
            return QtCore.QRect()
        return QtCore.QRect(self.widget.mapToGlobal(self._rect.topLeft()), self._rect.size())

    def tick(self, now):
        """Each frame: events waiting for a window go out; widgets added since are watched.
        (The picture is the panels layer's to ask for: one per frame, see wants_grab.)"""
        self._now = now
        self._flush()
        if self._rescan and self.usable():
            self._watch_tree_new()

    def _watch_tree(self):
        """Every widget of the mirrored one says when it repaints (a picture is grabbed only
        then: review I4). Run from the VR frame, never while Qt adds a child (a widget being
        built must not be touched then)."""
        self._rescan = False
        try:
            for widget in [self.widget] + list(self.widget.findChildren(QtWidgets.QWidget)):
                key = _cpp(widget)
                if key not in self._watched:
                    widget.installEventFilter(self._watch)
                    self._watched[key] = widget
        except RuntimeError:
            pass

    def _unwatch(self):
        for widget in self._watched.values():
            if alive(widget):
                try:
                    widget.removeEventFilter(self._watch)
                except RuntimeError:
                    pass
        self._watched = {}

    def wants_grab(self, now=None):
        """It repainted since its last picture (and, at `now`, its last one is not too recent)."""
        if not self._dirty or not self.visible or not self.usable():
            return False
        if now is None or self._grabbed_at is None:
            return True
        return not 0.0 <= now - self._grabbed_at < self._every

    def refresh(self, now, force=False):
        """A new picture (the panels layer asks when wants_grab); uploaded only when it changed."""
        if not self.usable():
            return False
        self._grabbed_at = now
        self._dirty = False
        self._unseen.clear()
        try:
            started = time.perf_counter()
            # (while a button is pressed its panel keeps its size, or the button would slide away
            # from under the laser and the click be lost: the rest shows once it is let go)
            rect = self._rect if self._presses_button() else self._region()
            image = self.picture(rect)
            self._take_places()
            STATE["grabs"] += 1
            spent = time.perf_counter() - started
            # a widget that repaints all the time and is slow to grab (a big dialog) gets a new
            # picture less often: at most ~12 % of the time (VR's frames must keep coming)
            self._every = max(self._grab_every, 8.0 * spent)
            if self._tile_px is None:
                digest = _digest(rect, image)
                same = digest == self._digest
            else:  # (a picture this large is compared with the last one, which _upload keeps: digest, below)
                digest, same = None, rect == self._rect and self._alpha is not None and image == self._alpha
            if same and not force:
                return False
            self._digest = digest
            if rect != self._rect:
                self._rect = rect
                self._resize(rect)
            done = self._upload(image)
            self._note_cost(time.perf_counter() - started)
            return done
        except RuntimeError:
            return False  # (the widget went while it was drawn)
        except Exception as exc:
            _warn_once("picture of %s" % self.name, exc)  # no-tr
            return False

    def _note_cost(self, seconds):
        """What a new picture took, from drawing the page to handing it to the graphics chip (vr_home logs it)."""
        count, total, most = self.costs
        self.costs = (count + 1, total + seconds, max(most, seconds))

    def desktop_digest(self):
        """The digest of what the widget looks like on the desktop now, as refresh() takes it
        (tests: the panel's picture IS the desktop's when it equals .digest)."""
        if not self.usable():
            return None
        rect = self._region()
        return _digest(rect, self.picture(rect))

    def picture(self, rect=None):
        """The picture of the shown part (rect: widget pixels; default: the part shown now),
        as refresh() uploads it: a window cut to a shape is see-through outside it
        (_cut_to_shape). Tests read its pixels."""
        rect = self._region() if rect is None else rect
        self._grabbing = True  # (the grab paints the widgets: no change of their own)
        try:
            image = self.widget.grab(rect).toImage() if self.fine is None else self._render(rect, self.fine)
        finally:
            self._grabbing = False
        return _cut_to_shape(self.widget, rect, image)

    def _render(self, rect, ratio):
        """What QWidget.grab does, with `ratio` pixels of picture for one of the widget's: the widget draws its
        text and lines that much finer (never a picture blown up)."""
        flags = QtWidgets.QWidget.RenderFlag
        image = QtGui.QImage(int(round(rect.width() * ratio)), int(round(rect.height() * ratio)),
                             QtGui.QImage.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(ratio)
        image.fill(QtCore.Qt.transparent)
        self.widget.render(image, QtCore.QPoint(0, 0), QtGui.QRegion(rect),
                           flags.DrawWindowBackground | flags.DrawChildren | flags.IgnoreMask)
        return image

    def _upload(self, image, changed=None):
        if self._tile_px is None:
            return super()._upload(image, changed)
        before, size = self._alpha, (image.width(), image.height())
        if size != (self._cut_w, self._cut_h):
            self._cut(*size)
            before = None
        if before is None or self._tiles[0].cut is None:
            self.pieces = (len(self._tiles), len(self._tiles))
            return super()._upload(image)
        sent = 0
        for tile in self._tiles:
            place = self._piece_rect(tile)
            piece = image.copy(place)
            if piece != before.copy(place):
                self._send_piece(tile, piece, place)
                sent += 1
        self._alpha, self.pieces = image, (sent, len(self._tiles))
        return True

    def outside_shape(self, local):
        """True when the widget point `local` (QPointF) is on a see-through part of a window cut
        to a shape (setMask: outside the marking menu's ring, buttons and list)."""
        widget = self.widget
        if not widget.isWindow():
            return False
        shape = widget.mask()
        return not shape.isEmpty() and not shape.contains(local.toPoint())

    @property
    def digest(self):
        if self._digest is None and self._tile_px is not None and self._alpha is not None:
            self._digest = _digest(self._rect, self._alpha)
        return self._digest

    # -- where a panel pixel is on the widget ----------------------------------------------------
    def _local(self, x, y):
        rect = self._rect
        u = float(x) / max(self.w_px, 1)
        v = float(y) / max(self.h_px, 1)
        return QtCore.QPointF(rect.x() + u * rect.width(), rect.y() + v * rect.height())

    def widget_point(self, x, y):
        """The widget pixel (QPoint) shown at panel pixel x, y."""
        return self._local(x, y).toPoint()

    def panel_pixel(self, widget_point):
        """The panel pixel (x, y) that shows a point of the widget (tests aim with it)."""
        rect = self._rect
        u = (widget_point.x() - rect.x()) / float(max(rect.width(), 1))
        v = (widget_point.y() - rect.y()) / float(max(rect.height(), 1))
        return (u * self.w_px, v * self.h_px)

    def _target_at(self, local):
        widget = self.widget
        point = local.toPoint()
        target = widget.childAt(point) if widget.rect().contains(point) else None
        target = target or widget
        if isinstance(target, QtWidgets.QAbstractScrollArea):
            viewport = target.viewport()
            if viewport is not None and viewport.rect().contains(viewport.mapFrom(widget, point)):
                target = viewport
        return target

    def _positions(self, target, local):
        """(position in target, position in its window, global position) of a widget point."""
        offset = QtCore.QPointF(target.mapTo(self.widget, QtCore.QPoint(0, 0))) if target is not self.widget \
            else QtCore.QPointF(0.0, 0.0)
        inside = local - offset
        scene = QtCore.QPointF(target.mapTo(target.window(), QtCore.QPoint(0, 0))) + inside
        world = QtCore.QPointF(self.widget.mapToGlobal(QtCore.QPoint(0, 0))) + local
        return inside, scene, world

    def _post(self, target, event, point=None):
        if self._holding is not None:
            self._queue.append(lambda: send_later(target, event, point))
            self._flush()
        else:
            send_later(target, event, point)

    def _run(self, fn):
        """fn() now, or once the window a click activates is active (see _activate)."""
        if self._holding is not None:
            self._queue.append(fn)
            self._flush()
        else:
            fn()

    def _activate(self, target):
        """A click on a window that is not the active one: on the desktop the window becomes
        active first and the click lands after (Fission's views react to the activation: the
        3D view takes the keyboard). So the window is activated and what follows waits until it
        is, at most HOLD_FOR seconds: a system that refuses (Windows, with another program in
        front) gets the click anyway, and is not waited for again for a while. On the Quest the
        system activates no window (none is on a screen): Quest mode does, at once, so the field
        left behind takes the value typed in it (quest_mode.make_active)."""
        window = target.window()
        if self._holding is not None or window.windowType() == QtCore.Qt.Popup or window.isActiveWindow():
            return
        if _on_the_quest():
            from . import quest_mode

            quest_mode.make_active(window)
            return
        window.activateWindow()
        key = id(window)
        if _REFUSED.get(key, 0.0) > time.monotonic():
            return
        self._holding = (window, time.monotonic() + self.HOLD_FOR)

    def _flush(self, force=False):
        if self._holding is None:
            return
        window, until = self._holding
        late = time.monotonic() >= until
        if not (force or not alive(window) or window.isActiveWindow() or late):
            return
        if late and alive(window) and not window.isActiveWindow():
            _REFUSED[id(window)] = time.monotonic() + 10.0
        self._holding = None
        queue, self._queue = self._queue, []
        for fn in queue:
            try:
                fn()
            except RuntimeError:
                pass
            except Exception as exc:
                _warn_once("events of %s" % self.name, exc)  # no-tr

    def _mouse(self, kind, target, local, button, buttons=None):
        inside, scene, world = self._positions(target, local)
        buttons = self._buttons if buttons is None else buttons
        # (the keyboard's modifiers and VR's Shift, B or the left trigger held: a click adds to a
        # list's selection as Shift + click does on the desktop)
        event = QtGui.QMouseEvent(kind, inside, scene, world, button, buttons, _modifiers())
        self._post(target, event, world.toPoint())
        return inside, world

    def _blocked(self):
        """A modal dialog blocks this window on the desktop (a real click would not reach it).
        (The Quest without Qt's hideModalWindow: the message box up blocks every other window:
        MODAL_BOX.)"""
        modal = MODAL_BOX() if MODAL_BOX is not None else None
        if modal is None:
            modal = QtWidgets.QApplication.activeModalWidget()
        # (Quest mode: a closed message box can stay Qt's active modal widget, hidden, and
        # every click on another window was refused after it: quest_mode_gui's Quest journey)
        if modal is None or not modal.isVisible():
            return False
        window = self.widget.window()
        if window is modal or modal.isAncestorOf(window) or window.windowType() == QtCore.Qt.Popup:
            return False
        if modal.windowModality() == QtCore.Qt.WindowModal:
            parent = modal.parentWidget()
            return parent is not None and parent.window() is window
        return True

    def _chain(self, widget):
        chain = []
        while widget is not None and alive(widget):
            chain.append(widget)
            if widget is self.widget or widget.isWindow():
                break
            widget = widget.parentWidget()
        return chain

    def _set_under(self, target, local):
        """Leave / Enter as the laser goes from widget to widget (hover looks, tooltips)."""
        old = self._under if alive(self._under) else None
        if old is target:
            return
        old_chain = self._chain(old) if old is not None else []
        new_chain = self._chain(target) if target is not None else []
        for widget in old_chain:
            if not any(widget is w for w in new_chain):
                if widget.testAttribute(QtCore.Qt.WA_Hover):
                    self._post(widget, QtGui.QHoverEvent(QtCore.QEvent.HoverLeave, QtCore.QPointF(-1, -1),
                                                         QtCore.QPointF(-1, -1), QtCore.QPointF(-1, -1),
                                                         QtCore.Qt.NoModifier))
                self._post(widget, QtCore.QEvent(QtCore.QEvent.Leave))
                widget.setAttribute(QtCore.Qt.WA_UnderMouse, False)
                QtWidgets.QWidget.update(widget)  # (Qt's own: a widget may have an update() of its own)
        for widget in reversed(new_chain):
            if not any(widget is w for w in old_chain):
                inside, scene, world = self._positions(widget, local)
                self._post(widget, QtGui.QEnterEvent(inside, scene, world), world.toPoint())
                if widget.testAttribute(QtCore.Qt.WA_Hover):
                    self._post(widget, QtGui.QHoverEvent(QtCore.QEvent.HoverEnter, inside, world,
                                                         QtCore.QPointF(-1, -1), QtCore.Qt.NoModifier))
                widget.setAttribute(QtCore.Qt.WA_UnderMouse, True)
                QtWidgets.QWidget.update(widget)  # (Qt's own: a widget may have an update() of its own)
        self._under = target

    # -- the laser's events ------------------------------------------------------------------------
    def _hover(self, x, y):
        try:
            if not self.usable():
                return
            local = self._carried(x, y) if self._held else self._local(x, y)
            if self._still(local):
                return
            moved = (local - self._last_local).manhattanLength() >= 0.5
            if self._grabber is not None and self._held:
                if alive(self._grabber) and moved:
                    self._last_local = local
                    self._mouse(QtCore.QEvent.MouseMove, self._grabber, local, QtCore.Qt.NoButton)
                return
            if self._blocked():
                self._set_under(None, local)
                return
            target = self._target_at(local)
            fresh = target is not self._under
            self._set_under(target, local)
            if moved or fresh:
                old = self._last_local
                self._last_local = local
                inside, world = self._mouse(QtCore.QEvent.MouseMove, target, local, QtCore.Qt.NoButton)
                if target.testAttribute(QtCore.Qt.WA_Hover):
                    before, _s, _w = self._positions(target, old)
                    self._post(target, QtGui.QHoverEvent(QtCore.QEvent.HoverMove, inside, world, before,
                                                         QtCore.Qt.NoModifier), world.toPoint())
        except RuntimeError:
            pass  # (a widget went meanwhile)
        except Exception as exc:
            _warn_once("hover on %s" % self.name, exc)  # no-tr

    def _still(self, local):
        """A press on a big screen that is still a click (`steady`): the widget is told of no move yet."""
        if self._pressed_at is None:
            return False
        when, x, y = self._pressed_at
        if self._held and core.held_still(math.hypot(local.x() - x, local.y() - y), self._now - when, self.steady):
            return True
        self._pressed_at = None
        return False

    def _take_places(self):
        """Where each widget is in the picture just taken: (widget, its key, its parent's key, its
        place in self.widget), parents first and what lies on top last, as Qt keeps them."""
        if not self._moved:
            return
        self._moved = False
        root, places, seen = self.widget, [], set()
        try:
            for widget in [root] + list(root.findChildren(QtWidgets.QWidget)):
                parent = widget.parentWidget()
                above = _cpp(parent) if widget is not root and parent is not None else None
                if widget is not root and (above not in seen or widget.isWindow() or widget.isHidden()
                                           or widget.testAttribute(QtCore.Qt.WA_TransparentForMouseEvents)):
                    continue
                key = _cpp(widget)
                seen.add(key)
                places.append((widget, key, above, self._place(widget)))
        except RuntimeError:
            self._moved = True  # (one went meanwhile: again with the next picture)
        self._places = places

    def _place(self, widget):
        corner = QtCore.QPoint(0, 0)
        return QtCore.QRect(corner if widget is self.widget else widget.mapTo(self.widget, corner), widget.size())

    def _pictured(self, point):
        """(widget, place) that the last picture shows at a point (QPoint) of self.widget, or None."""
        holds, found = set(), None
        for widget, key, above, place in self._places:
            if (above is None or above in holds) and place.contains(point):
                holds.add(key)
                found = (widget, place)
        return found

    def _seen_at(self, local):
        """What the person sees and presses at `local` (a point of the last picture): how far it has
        moved since the picture (QPointF), or None when it is not there any more or something new
        covers it (a dialog closed and the next one is in its place): nobody aims at what they have
        not seen. A dialog that only grew, or moved its buttons, keeps the click: Extrude's OK did
        nothing when a value typed a moment before had just made the dialog taller (2026-12-23).
        The second press of a double click never asks."""
        still = QtCore.QPointF(0.0, 0.0)
        last = self._clicks._last
        if last is not None and 0.0 <= self._now - last[0] <= QtWidgets.QApplication.doubleClickInterval() / 1000.0:
            return still
        if self._digest is None and (self._tile_px is None or self._alpha is None):
            self._old_because = "no picture yet"  # no-tr
            return None
        if self._rescan:
            self._watch_tree_new()
        if not self._moved and not self._unseen:
            return still
        pictured = self._pictured(local.toPoint())
        if pictured is None or not alive(pictured[0]) or not pictured[0].isVisible():
            self._old_because = "what the picture shows there is gone"  # no-tr
            return None
        widget, place = pictured
        by = QtCore.QPointF(self._place(widget).topLeft() - place.topLeft())
        target = self._target_at(local + by)
        new = [w for w in self._chain(target) if _cpp(w) in self._unseen]
        if new or target is not widget:
            self._old_because = "%s is there now, the picture shows %s" % (  # no-tr
                type(new[0] if new else target).__name__, type(widget).__name__)
            return None
        return by

    def _presses_button(self):
        return bool(self._held) and self._ride_from is not None and alive(self._grabber)

    def _carried(self, x, y):
        """The widget point under the laser while a button is held: with a pressed button (not a
        slider or a splitter, which move because they are dragged) that the dialog has moved since."""
        local = self._local(x, y) + self._ride
        if self._presses_button():
            local = local + QtCore.QPointF(self._place(self._grabber).topLeft() - self._ride_from)
        return local

    def _watch_tree_new(self):
        """The widgets added since the last look: watched from now on, and not seen yet."""
        before = set(self._watched)
        self._watch_tree()
        self._unseen.update(set(self._watched) - before)

    def _press(self, button, x, y):
        try:
            if not self.usable():
                return
            local = self._local(x, y)
            self._last_local = local
            if self._blocked():
                _note(self, "not taken: a dialog blocks this window", local)  # no-tr
                QtWidgets.QApplication.beep()
                return False
            popup = open_popup()
            window = self.widget.window()
            if popup is not None and (
                    button == "right"  # A closes an open menu, wherever the laser is (Luca: "one
                    # click to open it, one click to close it"), its own panel included
                    or (popup is not window and window.windowType() != QtCore.Qt.Popup)
                    or (window.windowType() == QtCore.Qt.Popup and self.outside_shape(local))):
                # (as on the desktop: a click outside an open menu, or on the see-through part
                # round the marking menu's ring, closes it and goes no further)
                popup.close()
                _note(self, "closed the open pop-up", local)  # no-tr
                return
            if not self._held:
                by = self._seen_at(local)
                if by is None:
                    # the new picture at once, no click (a press on the last dialog's OK clicked the
                    # next one's button there), and it does not feel like one
                    _note(self, "not taken: %s" % self._old_because, local)  # no-tr
                    self.refresh(self._now)
                    return False
                self._ride, self._ride_from = by, None
            local = local + self._ride
            self._last_local = local
            qt_button = QtCore.Qt.RightButton if button == "right" else QtCore.Qt.LeftButton
            interval = QtWidgets.QApplication.doubleClickInterval() / 1000.0
            slop = core.double_slop(self._rect.width(), self.width_m) * max(self.eye_m, 1.0)  # (an angle, further off)
            double = self._clicks.press(self._now, self.key, button, local.x(), local.y(), interval, slop)
            if double:  # (on the first press's spot: the jerk of a trigger pull never moves it)
                local = QtCore.QPointF(*self._clicks.at)
                self._last_local = local
            if self._grabber is not None and self._held and alive(self._grabber):
                target = self._grabber
            else:
                target = self._target_at(local)
                self._set_under(target, local)
            self._activate(target)
            self._grabber = target
            if not self._held:
                self._ride_from = self._place(target).topLeft() if isinstance(target, QtWidgets.QAbstractButton) else None
            if not self._held and self.steady > 0.0 and not isinstance(
                    target, (QtWidgets.QAbstractSlider, QtWidgets.QSplitterHandle)):
                self._pressed_at = (self._now, local.x(), local.y())
            self._held.add(button)
            self._buttons = self._buttons | qt_button
            buttons = self._buttons

            def deliver():
                inside, _scene, _world = self._positions(target, local)
                give_focus(target, inside.toPoint())
                for kind in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick)[:2 if double else 1]:
                    self._mouse(kind, target, local, qt_button, buttons)

            self._run(deliver)
            _note(self, "pressed %s" % button, local, target)  # no-tr
            STATE["press_widget"] = target
            STATE["press_serial"] = STATE.get("press_serial", 0) + 1
        except RuntimeError:
            pass
        except Exception as exc:
            _warn_once("press on %s" % self.name, exc)  # no-tr

    def _release(self, button, x, y, away=False):
        try:
            if not self.usable() or button not in self._held:
                return
            local = QtCore.QPointF(-10000.0, -10000.0) if away else self._carried(x, y)
            if not away and self._still(local):
                local = QtCore.QPointF(self._pressed_at[1], self._pressed_at[2])  # (a click lands where it pressed)
            self._pressed_at = None
            qt_button = QtCore.Qt.RightButton if button == "right" else QtCore.Qt.LeftButton
            target = self._grabber if alive(self._grabber) else self._target_at(local)
            self._held.discard(button)
            self._buttons = self._buttons & ~qt_button
            if not self._held:
                self._grabber = self._ride_from = None
                self._ride = QtCore.QPointF(0.0, 0.0)
                self._dirty = True  # (what changed meanwhile: _presses_button)
            inside, world = self._mouse(QtCore.QEvent.MouseButtonRelease, target, local, qt_button)
            _note(self, "let go %s%s" % (button, "" if target.rect().contains(inside.toPoint()) else ", off it"),  # no-tr
                  local, target)
            if qt_button == QtCore.Qt.RightButton and not away:
                # (Windows opens context menus on the release; Qt sends this event after it)
                inside, _scene, world = self._positions(target, local)
                self._post(target, QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, inside.toPoint(),
                                                           world.toPoint(), _modifiers()), world.toPoint())
        except RuntimeError:
            pass
        except Exception as exc:
            _warn_once("release on %s" % self.name, exc)  # no-tr

    def _leave(self):
        try:
            if self.usable() and not self._held:
                self._set_under(None, self._last_local)
        except RuntimeError:
            pass
        except Exception as exc:
            _warn_once("leave %s" % self.name, exc)  # no-tr

    def _wheel(self, steps):
        try:
            if not self.usable() or not steps or self._blocked():
                return
            local, turn = self._last_local, QtCore.QPoint(0, 120 * int(steps))
            target = self._grabber if (self._held and alive(self._grabber)) else self._target_at(local)
            buttons, keys = self._buttons, _modifiers()
            self._run(lambda: call_later(lambda: self._turn_wheel(target, local, turn, buttons, keys)))
        except RuntimeError:
            pass
        except Exception as exc:
            _warn_once("wheel on %s" % self.name, exc)  # no-tr

    def _turn_wheel(self, widget, local, turn, buttons, keys):
        """The wheel for `widget`, then for what it is in until one of them uses it: Qt does that for a real mouse's
        wheel only, not for one that is sent (the stick scrolled a list, but nothing where the laser was on something
        in a scroll area: a long dialog's fields, the ANIMATION TIMELINE's bars)."""
        while alive(widget) and alive(self.widget):
            inside, _scene, world = self._positions(widget, local)
            event = QtGui.QWheelEvent(inside, world, QtCore.QPoint(0, 0), turn, buttons, keys,
                                      QtCore.Qt.NoScrollPhase, False)
            event.ignore()
            with _pointer_at(world.toPoint()):
                QtWidgets.QApplication.sendEvent(widget, event)
            if event.isAccepted() or widget is self.widget or widget.isWindow():
                return
            widget = widget.parentWidget()

    def _release_widgets(self):
        """VR ends or the panel goes: no button stays held in the widget (review focus 5; a
        button let go away from it, so leaving VR never clicks it), and the hover look goes."""
        try:
            self._unwatch()
            if not alive(self.widget):
                return
            self._flush(force=True)
            grabber = self._grabber
            away = isinstance(grabber, QtWidgets.QAbstractButton)
            for button in list(self._held):
                self._release(button, 0, 0, away=away)
            self._held.clear()
            self._grabber = self._ride_from = None
            self._buttons = QtCore.Qt.NoButton
            self._set_under(None, self._last_local)
        except RuntimeError:
            pass
        except Exception as exc:
            _warn_once("letting go of %s" % self.name, exc)  # no-tr

    def held(self):
        """The buttons held on this panel's widget now (tests)."""
        return set(self._held)


# -- FreeCAD's file dialogs while VR runs ---------------------------------------------------------

DIALOG_PARAMS = "User parameter:BaseApp/Preferences/Dialog"  # no-tr
KEEP_PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180/VR"  # no-tr
NO_VALUE = "none"


def _modifiers():
    """The keyboard modifiers of the mirrored widgets' mouse events: the keyboard's and VR's left
    trigger held as Shift (pointer.modifiers(), the VR round 4), and Shift while B is held."""
    held = pointer.modifiers()
    if STATE.get("shift"):
        held = held | QtCore.Qt.ShiftModifier
    return held


def _on_the_quest():
    """True in Quest mode (quest_mode.active()). Never raises."""
    try:
        from . import quest_mode

        return bool(quest_mode.active())
    except Exception:
        return False


def _params(path):
    import FreeCAD as App

    return App.ParamGet(path)


def native_dialogs_off():
    """While VR runs, file dialogs are Qt's own (the native Windows dialog is a separate program
    VR cannot show): FreeCAD's DontUseNativeDialog and Qt's AA_DontUseNativeDialogs (Fission's
    own QFileDialog calls) are switched on. The value before is kept in Fission's settings until
    native_dialogs_back(), so a VR that ended by a crash still gives it back when Fission starts
    again (shell.startup)."""
    try:
        group, keep = _params(DIALOG_PARAMS), _params(KEEP_PARAMS)
        if not keep.GetBool("DialogKept", False):
            had = "DontUseNativeDialog" in (group.GetBools() or [])
            before = (("true" if group.GetBool("DontUseNativeDialog", False) else "false")
                      if had else NO_VALUE)
            keep.SetString("DialogBefore", before)
            keep.SetBool("QtAttributeBefore", QtWidgets.QApplication.testAttribute(
                QtCore.Qt.AA_DontUseNativeDialogs))
            keep.SetBool("DialogKept", True)
        group.SetBool("DontUseNativeDialog", True)
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_DontUseNativeDialogs, True)
        if not STATE["quit_hooked"]:
            app = QtWidgets.QApplication.instance()
            if app is not None:
                app.aboutToQuit.connect(native_dialogs_back)
                STATE["quit_hooked"] = True
    except Exception as exc:
        _warn_once("Qt's own file dialog", exc)  # no-tr


def native_dialogs_back():
    """VR ended (any way), or Fission starts after a VR session that crashed (shell.startup):
    the file dialog setting as it was before VR. True when there was one to give back. Never
    raises."""
    try:
        group, keep = _params(DIALOG_PARAMS), _params(KEEP_PARAMS)
        if not keep.GetBool("DialogKept", False):
            return False
        before = keep.GetString("DialogBefore", NO_VALUE)
        if before == NO_VALUE:
            group.RemBool("DontUseNativeDialog")
        else:
            group.SetBool("DontUseNativeDialog", before == "true")
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_DontUseNativeDialogs,
                                            keep.GetBool("QtAttributeBefore", False))
        keep.RemString("DialogBefore")
        keep.RemBool("QtAttributeBefore")
        keep.RemBool("DialogKept")
        return True
    except Exception as exc:
        _warn_once("putting the file dialog setting back", exc)  # no-tr
        return False


# -- the layer -------------------------------------------------------------------------------------


def _call(panel, name, *args):
    fn = getattr(panel, name, None)
    if fn is None:
        return None
    try:
        return fn(*args)
    except Exception as exc:
        _warn_once("%s of %s" % (name, panel.name), exc)  # no-tr


def laser_ray(ctx):
    """(origin, direction) of the laser in the room, or (None, None)."""
    laser = getattr(ctx, "laser", None)
    origin = getattr(laser, "origin", None) if laser is not None else None
    direction = getattr(laser, "direction", None) if laser is not None else None
    if origin is None or direction is None:
        return None, None
    return tuple(origin), m.normalized(tuple(direction))


def head_pose(ctx):
    frame = getattr(ctx, "frame", None)
    return frame.head if frame is not None else None


def hand_frame():
    """The plane things on the left controller lie in, in its own space: the Y palette's
    (vr_menus_core.DEFAULT_FRAME), so dialogs, the number pad and the palette agree."""
    try:
        from . import vr_menus_core

        frame = getattr(vr_menus_core, "DEFAULT_FRAME", None)
        if frame is not None:
            return (tuple(float(c) for c in frame[0]), tuple(float(c) for c in frame[1]))
    except Exception:
        pass
    return core.READ_FRAME


class Layer:
    """The panels layer (contract C4): see the module text."""

    name = "panels"

    def __init__(self, ctx=None):
        from . import vr_windows

        self.router = core.Router()
        self.wheel = core.WheelStepper()
        self.picture_first = core.PictureFirst()
        self.windows = vr_windows.Windows()
        self.hit = None  # (panel, x_px, y_px, distance) under the laser this frame (tests)
        self._by_key = {}
        self._grabbed = 0  # the key of the mirror panel grabbed last (they take turns)
        self._closed = False
        self._closed_popup_on = set()  # panels whose A press only closed a pop-up (its release too)
        native_dialogs_off()
        log("VR panels: on (file dialogs are Qt's own while VR runs)")

    def update(self, ctx):
        if self._closed:
            return
        try:
            self._update(ctx)
        except Exception as exc:
            _warn_once("frame", exc)

    def _update(self, ctx):
        frame = getattr(ctx, "frame", None)
        now = float(frame.time) if frame is not None else time.monotonic()
        try:
            self.windows.update(ctx, now)
        except Exception as exc:
            _warn_once("windows", exc)
        panels = live()
        for panel in panels:
            panel._now = now
            try:
                panel.tick(now)
            except Exception as exc:
                _warn_once("refreshing %s" % panel.name, exc)  # no-tr
        if not self.picture_first.put_off(time.perf_counter()):
            self._grab_one(panels, now)
        self.picture_first.ended(time.perf_counter())
        self._by_key = {p.key: p for p in panels}
        for key in [self.router.owner(), self.router.hovered] + list(self.router.captured.values()):
            if key is not None and key not in self._by_key:
                self.router.forget(key)
        origin, direction = laser_ray(ctx)
        self.hit = None
        hit = None
        if origin is not None:
            hits = []
            for panel in panels:
                if not panel.visible:
                    continue
                pose = room_pose(panel, ctx)
                if pose is None:
                    continue
                spot = core.plane_hit(origin, direction, pose, panel.width_m, panel.height_m)
                if spot is not None and core.inside(spot[1], spot[2]) and panel.takes_laser(spot[1], spot[2]):
                    hits.append((panel, spot[0], spot[1], spot[2]))
            best = core.nearest(hits)
            if best is not None:
                panel = best[0]
                x, y = core.pixels(best[2], best[3], panel.w_px, panel.h_px)
                self.hit = (panel, x, y, best[1])
                hit = (panel.key, x, y, best[1])
        right = frame.hands[1] if frame is not None else None
        down = {
            "left": bool(right is not None and right.down("trigger")),
            "right": bool(right is not None and right.down(RIGHT_CLICK)),
        }
        # B held: this frame's clicks carry Shift (also the release of a click that began with it)
        STATE["shift"] = vr_input.shift(right, STATE.get("shift"), down["left"] or down["right"])
        laser = getattr(ctx, "laser", None)
        claimed = getattr(laser, "claimed", None) if laser is not None else None
        blocked = claimed not in (None, self.name)

        def project(key):
            panel = self._by_key.get(key)
            if panel is None or origin is None:
                return None
            pose = room_pose(panel, ctx)
            if pose is None:
                return None
            spot = core.plane_hit(origin, direction, pose, panel.width_m, panel.height_m)
            if spot is None:
                return None
            x, y = core.pixels(spot[1], spot[2], panel.w_px, panel.h_px)
            return (x, y, spot[0])

        events, claim = self.router.frame(hit, down, project, blocked)
        pressed = False
        for event in events:
            pressed = self._dispatch(event, ctx, origin, direction, now) or pressed
        if claim is not None and laser is not None:
            try:
                laser.claim(self.name, claim if claim > 0.0 else LASER_ON_PANEL)
                owner = self._by_key.get(self.router.owner() or self.router.hovered)
                laser.panel = owner.name if owner is not None else None  # (vr_pointer's watch says it)
            except Exception as exc:
                _warn_once("claiming the laser", exc)  # no-tr
        # the right thumbstick: the wheel of the panel under the laser (or holding a press)
        target = self.router.owner() or self.router.hovered
        if target is not None and right is not None and target in self._by_key:
            steps = self.wheel.update(right.stick[1], now)
            if steps:
                _call(self._by_key[target], "on_wheel", steps)
        else:
            self.wheel.reset()
        try:
            self.windows.screens.sticks(ctx, frame)  # (the left one: the page in front moves in its screen)
        except Exception as exc:
            _warn_once("moving the page", exc)  # no-tr
        # a press that was not on a panel: where it was (a pop-up it opens goes there)
        if not pressed and right is not None and origin is not None and (
                right.pressed("trigger") or right.pressed(RIGHT_CLICK)):
            reach = getattr(laser, "distance", None) or 0.6
            point = m.add(origin, m.mul(direction, min(max(float(reach), 0.35), 0.8)))
            STATE["last_press"] = {"point": point, "time": now, "panel": None}

    def _grab_one(self, panels, now):
        """At most one mirrored widget's picture per VR frame (a grab takes a few
        milliseconds): the next one, in turn, that repainted since its last picture."""
        mirrors = sorted((p for p in panels if isinstance(p, MirrorPanel)), key=lambda p: p.key)
        if not mirrors:
            return
        start = next((i for i, p in enumerate(mirrors) if p.key > self._grabbed), 0)
        for panel in mirrors[start:] + mirrors[:start]:
            if panel.wants_grab(now):
                self._grabbed = panel.key
                try:
                    panel.refresh(now)
                except Exception as exc:
                    _warn_once("picture of %s" % panel.name, exc)  # no-tr
                return

    def _dispatch(self, event, ctx, origin, direction, now):
        kind = event[0]
        panel = self._by_key.get(event[1])
        if panel is None:
            return False
        if kind == "hover":
            _call(panel, "on_hover", event[2], event[3])
        elif kind == "leave":
            _call(panel, "on_leave")
        elif kind == "press":
            if event[2] == "right" and not isinstance(panel, MirrorPanel) and _close_popup():
                # A while a pop-up is open closes it, also with the laser on one of VR's own
                # panels (a mirrored window's panel does so itself: MirrorPanel._press)
                self._closed_popup_on.add(event[1])
                return True
            taken = _call(panel, "on_press", event[2], event[3], event[4]) is not False
            try:
                ctx.haptic(1, *((0.015, 0.35) if taken else REFUSED_BUZZ))
            except Exception:
                pass
            pose = room_pose(panel, ctx)
            point = None
            if pose is not None:
                point = core.panel_point(pose, panel.width_m, panel.height_m, event[3] / float(panel.w_px),
                                         event[4] / float(panel.h_px))
            STATE["last_press"] = {"point": point, "time": now, "panel": panel}
            return True
        elif kind == "release":
            if event[2] == "right" and event[1] in self._closed_popup_on:
                self._closed_popup_on.discard(event[1])  # (its press only closed a pop-up)
                return False
            _call(panel, "on_release", event[2], event[3], event[4])
        return False

    def close(self):
        """VR ends: held presses let go, the X panel and pop-ups gone, the file dialog setting
        back (also when something here fails)."""
        if self._closed:
            return
        self._closed = True
        try:
            # mirrored widgets first: let go without clicking a button (then their release
            # below finds nothing held); a plain panel gets its release where it was
            for panel in live():
                panel._release_widgets()
            for event in self.router.release_all():
                panel = self._by_key.get(event[1])
                if panel is None:
                    continue
                if event[0] == "release":
                    _call(panel, "on_release", event[2], event[3], event[4])
                else:
                    _call(panel, "on_leave")
            self.windows.close()
        except Exception as exc:
            _warn_once("closing", exc)
        finally:
            STATE["shift"] = False
            native_dialogs_back()
            log("VR panels: off")


def layer(ctx):
    """The panels layer for the VR app (vr_view loads it by name)."""
    return Layer(ctx)
