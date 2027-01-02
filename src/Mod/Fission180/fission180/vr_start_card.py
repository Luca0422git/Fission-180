# SPDX-License-Identifier: LGPL-2.1-or-later
"""The start card: a VR layer of the Quest's (Quest mode: fission180/quest_shell.py adds it to
VR's layers; on a PC it is never loaded).

With nothing in front at all (no design, and Home's tab closed too) the world is empty, with no hint of
what to do (the finish audit's "Start screen"): then a small card stands about a metre in front of you, a
little low, facing you, level:

    ≡  ›  Home, New or Open
    ≡ is the menu button on your left controller

It goes as soon as a design or a page (Home, a drawing: vr_home's screen) is in front, and comes back when
none is. When you have looked
away from it for a moment (you turned round), it comes back in front of you
(quest_shell_core.CardPlace). Its words and its place are quest_shell_core's (unit tested); it is
painted with QPainter on a panel (vr_panels.Panel) in the look's colours, once (again when the
look changes). It is a hint, not a button: the laser stops on it like on any panel, a click does
nothing. Never lets an exception out of a frame: one log line, VR goes on without it.
"""

from . import log, vr_look
from . import quest_shell_core as core
from .compat import QtCore, QtGui

NAME = "start card"  # no-tr
PX_PER_M = 1600
LOOK_EVERY = 30  # frames: the look (Dark, Light, Neon; the green-screen key) can change while VR runs


def _colour(role, alpha=255, fallback=(38, 40, 46)):
    try:
        return vr_look.colour(role, alpha)
    except Exception:
        return QtGui.QColor(*(tuple(fallback) + (alpha,)))


def _font(px, text, width, bold=False):
    """The font for a line of the card, px tall, smaller when the line would be wider than width."""
    font = QtGui.QFont()
    font.setPixelSize(int(px))
    font.setBold(bold)
    wide = QtGui.QFontMetricsF(font).horizontalAdvance(text)
    if wide > width:
        font.setPixelSize(max(int(px * width / wide), 1))
    return font


class Layer:
    """The start card layer (contract C4, name "start card")."""

    name = NAME

    def __init__(self, ctx=None):
        self.panel = None
        self.place = core.CardPlace()
        self.painted = None  # the look it was painted in
        self._look_count = 0
        self.shows = 0  # times it came (tests)
        self._told = set()
        self._closed = False

    def _once(self, what, exc):
        if what not in self._told:
            self._told.add(what)
            log("VR start card: %s: %s (VR goes on without it)" % (what, exc))

    # -- each frame -------------------------------------------------------------------------------
    def update(self, ctx):
        if self._closed:
            return
        try:
            self._update(ctx)
        except Exception as exc:
            self._once("a frame", exc)
            self._hide()

    def _update(self, ctx):
        frame = getattr(ctx, "frame", None)
        head = getattr(frame, "head", None) if frame is not None else None
        if not core.card_shown(getattr(ctx, "view", None), getattr(ctx, "screen", None)) or head is None:
            self._hide()
            return
        if self.panel is None or self.panel.destroyed:
            self._make(ctx)
        if not self.panel.visible:
            self.place.hide()  # (it comes back in front of you)
            self.shows += 1
        pose = self.place.update(head, float(getattr(frame, "time", 0.0) or 0.0))
        if pose is None:
            return
        self.panel.set_pose(pose)
        self.panel.visible = True
        self._look_count -= 1
        if self.painted is None or self._look_count <= 0:  # (the look looked at every LOOK_EVERY frames)
            self._look_count = LOOK_EVERY
            look = vr_look.key()
            if look != self.painted:
                self.painted = look
                self.panel.paint(self._draw)

    def _make(self, ctx):
        from . import vr_panels

        self.panel = vr_panels.Panel(NAME, core.CARD_W, core.CARD_H, ctx.room.overlay, px_per_m=PX_PER_M)
        self.panel.visible = False
        self.painted = None

    def _hide(self):
        if self.panel is not None and not self.panel.destroyed and self.panel.visible:
            self.panel.visible = False
        self.place.hide()

    def visible(self):
        return self.panel is not None and not self.panel.destroyed and self.panel.visible

    def text(self):
        """What the card says (tests)."""
        return core.START_CARD

    # -- the picture ------------------------------------------------------------------------------
    def _draw(self, painter, w, h):
        edge = max(2.0, h * 0.03)
        painter.setPen(QtGui.QPen(_colour("accent", 255, (63, 169, 245)), edge))
        painter.setBrush(_colour("panel", 238))
        painter.drawRoundedRect(QtCore.QRectF(edge, edge, w - 2 * edge, h - 2 * edge), h * 0.14, h * 0.14)
        first, second = core.START_CARD
        room = w - 2 * h * 0.12  # (inside the edge)
        painter.setPen(_colour("panel_text", 255, (245, 246, 248)))
        painter.setFont(_font(h * 0.30, first, room, bold=True))
        painter.drawText(QtCore.QRectF(0, h * 0.10, w, h * 0.50), QtCore.Qt.AlignCenter, first)
        painter.setPen(_colour("text_dim", 255, (160, 168, 180)))
        painter.setFont(_font(h * 0.17, second, room))
        painter.drawText(QtCore.QRectF(0, h * 0.56, w, h * 0.32), QtCore.Qt.AlignCenter, second)

    def close(self):
        self._closed = True
        try:
            if self.panel is not None:
                self.panel.destroy()
        except Exception as exc:
            self._once("closing", exc)
        self.panel = None


def layer(ctx):
    """The start card layer for the VR app (vr_view loads it by name when Quest mode adds it)."""
    return Layer(ctx)
