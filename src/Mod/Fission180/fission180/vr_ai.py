# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI panel in VR (Luca, 2026-12-14: "Another thing missing is the AI tab. I'd like to be able
to open the AI tab and see the AI working in real time in VR"): the "ai" layer of the VR app
(vr_view's contract C4).

While the desktop's AI panel shows (ai_panel_ui: UTILITIES > AI, also from the Y palette; the ≡
menu's AI row, vr_menus; an AI call, which opens it on Activity when it was closed), VR shows a
live picture of its dock (vr_panels.MirrorPanel: its title bar with the X, AI control, Your AIs,
the Chat and Activity tabs), clicked through with the laser + trigger and scrolled with the right
stick by the panels layer, like every panel; its drop-downs and right-click menus sit on it where
they are on the desktop (Layer.anchor_panels, vr_windows). Where it sits, how big, and the rules:
vr_ai_core.py. It is anchored to the LEFT controller, on its left side beyond the dialogs open
now (vr_windows' rule: Luca, round 2, "I want all the dialog boxes and options to be anchored to
the left controller ... I don't want it to follow my gaze").

Live: a new picture is grabbed only when the dock repainted (an Activity line, a chat message),
at most 15 a second, fewer when a grab is slow (vr_panels' capture throttling, one mirrored
widget per frame); a minimized window is looked at every vr_ai_core.POLL_S instead. The panel's
X, the ≡ row again or UTILITIES > AI again close the desktop's panel, and VR's goes with it.
Typing: the chat's message box, the key and address boxes get VR's text keyboard (vr_keyboard; the
round 4's ABC page on the pad was merged into it, merge/vr-round4) and no note; a value box gets
the number pad; a text box neither serves gets "Type it on the keyboard" above the panel.

Never lets an exception out of a frame: it is reported once ("[Fission 180] VR AI panel: ...").
"""

from . import log, warn
from . import vr_ai_core as core
from . import vr_panels as vp
from .compat import QtCore, QtWidgets

PANEL_NAME = "VR AI panel"
NOTE_NAME = "VR AI note"
NOTE_PX_PER_M = 2000
_WARNED = set()


def _warn_once(what, exc):
    key = "%s: %s" % (what, exc)
    if key in _WARNED:
        return
    if len(_WARNED) > 200:
        _WARNED.clear()
    _WARNED.add(key)
    warn("VR AI panel: %s" % key)


def layer(ctx):
    """The AI layer for the VR app (vr_view loads it by name)."""
    return Layer(ctx)


def toggle():
    """The ≡ menu's AI row: what UTILITIES > AI does (the AI panel shows, or closes when it
    shows); VR follows. Never raises."""
    try:
        from . import ai_panel_ui

        shown = ai_panel_ui.toggle()
        log("VR: the AI panel %s" % ("opened" if shown else "closed"))
        return shown
    except Exception as exc:
        _warn_once("opening or closing it", exc)  # no-tr
        return None


def shown_dock():
    """The desktop's AI dock while VR shows it (core.mirrored), else None."""
    from . import ai_panel_ui

    if not ai_panel_ui.is_shown():
        return None
    dock = ai_panel_ui.dock()
    if not vp.alive(dock) or not core.mirrored(dock.isVisible(), dock.isFloating()):
        return None
    return dock


def typing_field(dock):
    """"pad" while a box of the AI panel the number pad serves has the keyboard
    (vr_keypad.value_field), "keyboard" while VR's text keyboard serves it (vr_keyboard.text_field:
    the chat's message box, the key and address boxes), "text" for another text box of the panel
    one types into (neither serves it), else None. With no Fission window the active one (another
    program in front), the box the panel's window would give the keyboard to."""
    focus = QtWidgets.QApplication.focusWidget()
    if focus is None:
        focus = dock.window().focusWidget()
    if not vp.alive(focus) or not dock.isAncestorOf(focus) or not focus.isVisible():
        return None
    from . import vr_keyboard, vr_keypad

    for widget in (focus, focus.parentWidget()):  # (or a text box whose viewport has it)
        if widget is not None and vr_keypad.value_field(widget) is not None:
            return "pad"
    if vr_keyboard.text_field(focus) is not None:
        return "keyboard"
    for kind in (QtWidgets.QLineEdit, QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit):
        edit = focus if isinstance(focus, kind) else None
        if edit is None and isinstance(focus.parentWidget(), kind):
            edit = focus.parentWidget()  # (a text box's viewport)
        if edit is not None:
            return None if edit.isReadOnly() else "text"
    return None


def dialog_sizes(ctx):
    """The sizes of the dialogs on the left controller's left side (the panels layer's pop-ups,
    vr_windows), the nearest first. A pop-up that sits on a panel is none of them: the AI panel's
    own drop-downs and menus sit on it (Layer.anchor_panels), so it stays put while they show."""
    for other in getattr(ctx, "layers", None) or []:
        if getattr(other, "name", None) != "panels":
            continue
        popups = getattr(getattr(other, "windows", None), "popups", None)
        shown = list(getattr(popups, "shown", {}).values())
        stack = [i for i in shown if i.stacked() and not i.panel.destroyed]
        stack.reverse()  # (vr_windows: the newest nearest the controller)
        return [(i.panel.width_m, i.panel.height_m) for i in stack]
    return []


def _note_painter(text):
    def draw(painter, w, h):
        from . import vr_windows

        painter.setBrush(vr_windows._look("warn", 240, (255, 196, 64)))
        painter.setPen(QtCore.Qt.NoPen)
        painter.drawRoundedRect(QtCore.QRectF(0, 0, w, h), h * 0.3, h * 0.3)
        font = painter.font()
        font.setPixelSize(max(int(h * core.NOTE_FONT), 1))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(vr_windows._look("warn_text", 255, (30, 30, 30)))
        painter.drawText(QtCore.QRectF(0, 0, w, h), QtCore.Qt.AlignCenter, text)

    return draw


class Layer:
    """The AI layer: see the module text."""

    name = "ai"

    def __init__(self, ctx=None):
        self.panel = None  # the MirrorPanel of the AI dock while VR shows it
        self.note = None  # the typing note's panel, while one is shown
        self.note_text = None
        self.changed_at = None  # the frame time of the panel's last new picture (tests)
        self._digest = None
        self._polled_at = None
        self._closed = False

    def anchor_panels(self):
        """The panels a pop-up opened over sits on (vr_windows.layer_anchors): the AI panel, so
        its drop-downs and right-click menus show on it where they are on the desktop."""
        panel = self.panel
        return [panel] if panel is not None and not panel.destroyed else []

    def update(self, ctx):
        if self._closed:
            return
        try:
            self._update(ctx)
        except Exception as exc:
            _warn_once("frame", exc)

    def _update(self, ctx):
        frame = getattr(ctx, "frame", None)
        now = float(frame.time) if frame is not None else 0.0
        dock = shown_dock()
        if dock is None:
            self._drop()
            return
        panel = self.panel
        if panel is None or panel.destroyed or not panel.usable() or panel.widget is not dock:
            self._drop()
            panel = self.panel = vp.MirrorPanel(PANEL_NAME, dock, 0.15, ctx.room.left, px_per_m=core.AI_PX_PER_M,
                                                max_height=core.AI_MAX_H)
            log("VR: the AI panel is shown on the left controller")
        panel.visible = True
        panel.set_pose(core.panel_pose(dialog_sizes(ctx), (panel.width_m, panel.height_m), vp.hand_frame()))
        if panel._digest != self._digest:  # (a new picture went up since the last frame)
            self._digest = panel._digest
            self.changed_at = now
        try:
            minimized = dock.window().isMinimized()
        except RuntimeError:
            minimized = False
        if core.poll_due(now, self._polled_at, minimized):
            self._polled_at = now
            panel._dirty = True  # (no repaint comes: a new picture, uploaded only when it changed)
        self._show_note(core.note_text(typing_field(dock)), panel)

    def _show_note(self, text, panel):
        if text != self.note_text:
            self._drop_note()
            self.note_text = text
            if text is not None:
                self.note = vp.Panel(NOTE_NAME, core.NOTE_SIZE[0], core.NOTE_SIZE[1], panel.parent,
                                     px_per_m=NOTE_PX_PER_M)
                self.note.paint(_note_painter(text))
        if self.note is not None:
            self.note.set_pose(core.note_pose(panel.pose, panel.height_m))
            self.note.visible = panel.visible

    def _drop_note(self):
        if self.note is not None:
            self.note.destroy()
        self.note = None
        self.note_text = None

    def _drop(self):
        self._drop_note()
        if self.panel is not None:
            self.panel.destroy()
            log("VR: the AI panel is no longer shown")
        self.panel = None
        self._digest = None
        self._polled_at = None

    def close(self):
        """VR ends: VR's AI panel goes (the desktop's stays as it is)."""
        self._closed = True
        try:
            self._drop()
        except Exception as exc:
            _warn_once("closing", exc)
