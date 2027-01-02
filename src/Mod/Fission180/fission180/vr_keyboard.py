# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's text keyboard: the keyboard layer of the VR app (the Quest-native plan's W5;
docs/fission180/quest-native/qt-on-quest.md section 11 row 8, first step; the VR gap audit's
item 5, "You can't type words"). vr_keyboard_core.py has its layout, what each key does and
where it sits.

While a text field has the keyboard (a name, a search, a sketch text, an API key: a QLineEdit
the number pad does not serve, or a text box), a keyboard sits on the LEFT controller, below it,
static to it, and its keys type into the desktop's own field with real key presses (the field
does what it always does with them). The number pad (vr_keypad.py) keeps the value fields: a
field it serves is never the keyboard's. The keyboard comes when a text field takes the keyboard
or is clicked with the laser, goes when the field goes (GRACE_S later: the laser that was on it
never falls through to what is behind), and steps aside after Enter in a one-line field or Hide
until the field is clicked again.

Which field: Qt's focus widget when Fission's window is active (a PC); else (the Quest, where the
main window has the keyboard from the start though its boxes are not all shown; or another program
in front on a PC) the focus widget of the window the laser last clicked in, of the active one, of a dialog waiting for an answer (a modal one: it opened with
its text field ready), or of the main window when its focus just moved to a text field (a tool
opened its text box, the browser opened a rename box). A text field of the main window that
already had the keyboard before (a search box at start) does not bring the keyboard by itself.

A value field the number pad serves comes to the keyboard only when the pad's "= abc" key hands
it over (take(): a parameter name or a formula, Luca: "=width/2"); the keyboard then types into
it until Enter, Esc or Hide, until the field goes, or until the laser clicks a window (the pad
comes back when the field is clicked again). A formula box the field opens meanwhile (FreeCAD's
own value fields open one on "=") is typed into while it is open; when it closes, the hand-over
ends.

It is one of VR's layers on the PC as on the Quest (vr_view.LAYER_MODULES; Luca, 2026-12-15: "The
PC vr release that includes a keyboard"): in the headset the desk's keyboard is out of sight. It
is the one way to type words in VR (the VR round 4's ABC page on the number pad was dropped in the
merge, merge/vr-round4). FreeCAD's own text editors (the Python console, a macro: classes
"Gui::...") are not VR's: VR never shows them (the round 4's rule for its pad). Never lets an
exception out: one log line, VR goes on.
"""

from . import main_window, pointer
from . import vr_keyboard_core as core
from . import vr_look, vr_paint
from . import vr_panels as vp
from .compat import QtCore, QtGui, QtWidgets

PX_PER_M = 2000.0  # a 2 cm key is 40 pixels
GRACE_S = 0.5  # the keyboard stays this long once its field is gone

COLOURS = {
    "pad": (30, 33, 39, 242),
    "display": (238, 240, 243, 255),
    "display_text": (20, 22, 26, 255),
    "char": (70, 75, 86, 255),
    "other": (50, 54, 63, 255),
    "on": (96, 80, 52, 255),
    "enter": (63, 169, 245, 255),
    "text": (245, 246, 248, 255),
    "lit": (255, 255, 255, 60),
    "down": (0, 0, 0, 90),
    "caret": (63, 169, 245, 255),
}
# The keyboard in the look Fission uses (vr_look, the same roles as the number pad's)
_ROLES = {
    "pad": ("panel", 242),
    "display": ("field", 255),
    "display_text": ("field_text", 255),
    "char": ("key", 255),
    "other": ("key_other", 255),
    "on": ("key_op", 255),
    "enter": ("accent", 255),
    "text": ("panel_text", 255),
    "caret": ("accent", 255),
}
_TEXT_BOXES = (QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit)
_UNSEEN = object()  # a window not looked at before (its focus widget is not a move)


def _key_box(rect):
    """A key's place in the picture (pixels), from its place in metres."""
    x, y, w, h = rect
    return QtCore.QRectF(x * PX_PER_M, y * PX_PER_M, w * PX_PER_M, h * PX_PER_M)


def _colour(name):
    role = _ROLES.get(name)
    if role is not None:
        try:
            return vr_look.colour(role[0], role[1])
        except Exception:
            pass
    return QtGui.QColor(*COLOURS[name])


def _pad_field(widget):
    """The number pad's field for this widget (vr_keypad.value_field), or None."""
    try:
        from . import vr_keypad

        return vr_keypad.value_field(widget)
    except Exception:
        return None


def text_field(widget):
    """The text field this widget is (a line edit the number pad does not serve, or a text box;
    a text box's viewport counts as the box), enabled, shown and writable; else None."""
    if widget is None or not vp.alive(widget):
        return None
    field = None
    if isinstance(widget, QtWidgets.QLineEdit):
        if _pad_field(widget) is not None:
            return None  # (the number pad's)
        field = widget
    elif isinstance(widget, _TEXT_BOXES):
        field = widget
    else:
        parent = widget.parentWidget()
        if isinstance(parent, _TEXT_BOXES) and parent.viewport() is widget:
            field = parent
    if field is None or (isinstance(field, _TEXT_BOXES) and _freecads_editor(field)):
        return None
    try:
        if not field.isEnabled() or not field.isVisible() or field.isReadOnly():
            return None
    except RuntimeError:
        return None
    return field


def _seen_in_vr(field):
    """True when the headset shows this field of the main window: a panel mirrors it (the browser,
    a dialog, the AI panel), or it is one of the 3D view's (a text box of a tool)."""
    try:
        for panel in vp.live():
            widget = getattr(panel, "widget", None)
            if widget is not None and panel.visible and vp.alive(widget) and widget.isAncestorOf(field):
                return True
        parent = field.parentWidget()
        while parent is not None:
            if parent.inherits("QOpenGLWidget"):
                return True
            parent = parent.parentWidget()
    except RuntimeError:
        pass
    return False


def _freecads_editor(box):
    """A text box of FreeCAD's own (the Python console, a macro editor: a "Gui::" class), which VR
    never shows."""
    try:
        return box.metaObject().className().startswith("Gui::")
    except Exception:
        return False


def field_state(field):
    """(text, caret, password, multiline) of a text field (a spin box's: its line edit's)."""
    try:
        if isinstance(field, QtWidgets.QAbstractSpinBox):
            from . import vr_keypad

            field = vr_keypad.editor_of(field)
        if isinstance(field, QtWidgets.QLineEdit):
            password = field.echoMode() != QtWidgets.QLineEdit.Normal
            return field.text(), field.cursorPosition(), password, False
        return field.toPlainText(), field.textCursor().position(), False, True
    except Exception:
        return "", 0, False, False


def _inside(widget, child):
    """True when `child` is `widget` or inside it (across windows: a dialog it opened)."""
    try:
        while child is not None:
            if child is widget:
                return True
            child = child.parentWidget()
    except RuntimeError:
        pass
    return False


def opened_from(field):
    """A shown window the field opened whose focus is in a text field (FreeCAD's formula box, on
    "=": a dialog whose parent is the spin box), as (window, its text field), or None."""
    try:
        for window in field.findChildren(QtWidgets.QDialog):
            if window.isWindow() and window.isVisible():
                inner = text_field(window.focusWidget())
                if inner is not None:
                    return window, inner
    except RuntimeError:
        pass
    return None


def _main_window():
    """FreeCAD's main window, its wrapper kept (fission180.main_window: Gui.getMainWindow()
    keeps 144 bytes in FreeCAD 1.1.4 each time it is called; asked every frame here, E5-06)."""
    try:
        return main_window()
    except Exception:
        return None


def _ptr(obj):
    """The address of a Qt object (Python may give a new wrapper for it each time), or None."""
    if obj is None:
        return None
    try:
        import shiboken6

        return shiboken6.getCppPointer(obj)[0]
    except Exception:
        return id(obj)


def _key_code(name):
    return getattr(QtCore.Qt, core.key_name(name), QtCore.Qt.Key_unknown)


def _frame_time(ctx):
    frame = getattr(ctx, "frame", None)
    try:
        return float(frame.time) if frame is not None else 0.0
    except Exception:
        return 0.0


class Layer:
    """The keyboard layer (contract C4, name "keyboard")."""

    name = "keyboard"

    def __init__(self, ctx=None):
        self.typing = core.Typing()
        self.panel = None
        self.field = None  # the text field the keyboard types into now (None: between fields)
        self.target = None  # the widget its keys go to (the field; the 3D view for a sketch's box)
        self.handed = None  # the number pad's field it took (take()): {field, target, serial, window}
        self.held = None  # the field it typed into last (the same one again goes on with it)
        self.until = 0.0  # frame time until which it stays without a field
        self.done = None  # Enter (one line) or Hide for this field: it waits for a click on it
        self.done_serial = 0
        self.lit = None  # the key under the laser
        self.down = None  # the key held down
        self.sent = []  # every action sent (tests)
        self._focus = {}  # id(window) -> the focus widget it had last frame
        self._painted = None
        self._keys = core.layout(core.LETTERS_PAGE)
        self._page = core.LETTERS_PAGE
        self._closed = False

    # -- each frame -------------------------------------------------------------------------------
    def update(self, ctx):
        if self._closed:
            return
        try:
            self._update(ctx)
        except Exception as exc:
            vp._warn_once("keyboard", exc)

    def _clicked(self, field):
        """The last VR press went to this field (or inside it)."""
        pressed = vp.STATE.get("press_widget")
        try:
            return vp.alive(pressed) and (pressed is field or field.isAncestorOf(pressed))
        except RuntimeError:
            return False

    def take(self, field, target=None):
        """The number pad's "= abc" key: type into its value field (target: where the pad's keys
        went, the field's editor or the 3D view) until Enter, Esc or Hide, until the field goes, or
        until the laser clicks a window (see the module's text)."""
        self.handed = {"field": field, "target": target if target is not None else field,
                       "serial": vp.STATE.get("press_serial", 0), "window": None}
        self.done = None

    def _handed(self):
        """(field, target) of the field the number pad handed over, while the hand-over lasts;
        else None (and the hand-over is over)."""
        handed = self.handed
        if handed is None:
            return None
        field = handed["field"]
        try:
            shown = vp.alive(field) and field.isVisible()
        except RuntimeError:
            shown = False
        opened = opened_from(field) if shown else None
        if opened is not None:
            handed["window"] = opened[0]
        pressed = vp.STATE.get("press_widget")
        clicked = vp.STATE.get("press_serial", 0) > handed["serial"] and not (
            opened is not None and _inside(opened[0], pressed))
        if not shown or clicked or (opened is None and handed["window"] is not None):
            self.handed = None  # gone, the laser clicked a window, or the formula box closed
            return None
        if opened is not None:
            return opened[1], opened[1]  # (typed into the formula box while it is open)
        target = handed["target"]
        return field, target if vp.alive(target) else field

    def _find(self):
        """The text field to type into now, or None (see the module's text)."""
        focus = QtWidgets.QApplication.focusWidget()
        field = text_field(focus)
        if field is not None and not vp._on_the_quest():
            return field
        windows = []
        pressed = vp.STATE.get("press_widget")
        if vp.alive(pressed):
            windows.append(pressed.window())
        front = QtWidgets.QApplication.activeWindow()
        if front is not None:
            windows.append(front)
        modal = QtWidgets.QApplication.activeModalWidget()  # (a dialog asking for something)
        if modal is not None:
            windows.append(modal)
        main = _main_window()
        if main is not None:
            windows.append(main)
        main_key = _ptr(main)
        seen, found = {}, None
        for window in windows:
            try:
                child = window.focusWidget()
            except RuntimeError:
                continue
            key = _ptr(window)
            before = self._focus.get(key, _UNSEEN)
            # its focus moved to this widget; or a window other than the main one seen for the
            # first time (a dialog that opened with its text field ready)
            moved = (key != main_key) if before is _UNSEEN else before != _ptr(child)
            seen[key] = _ptr(child)
            candidate = text_field(child)
            if (candidate is not None and key == main_key and vp._on_the_quest()
                    and not _seen_in_vr(candidate)):
                # (closing the last design gave the keyboard to Home's search box, which the Quest
                # does not show: the keyboard came for nothing. Once VR shows it, it counts as new)
                if before is not _UNSEEN:
                    seen[key] = before
                continue
            if found is None and candidate is not None and (
                    candidate is self.held or moved or self._clicked(candidate)):
                found = candidate
        self._focus = seen
        return found

    def _update(self, ctx):
        now = _frame_time(ctx)
        found = self._find()  # (every frame: it keeps track of where each window's focus is)
        handed = self._handed()
        field, target = handed if handed is not None else (found, None)
        self.target = target if target is not None else field
        if field is None:
            if self.field is not None:
                self.field = None
                self.until = now + GRACE_S
            if self.visible() and 0.0 <= self.until - now <= GRACE_S:
                self._paint()  # (a moment more: the laser on it stays on it)
                return
            self.done = None
            self.held = None
            self.typing.reset()
            self._hide()
            return
        if field is not self.held:
            self.held = field
            self.done = None
            self.typing.reset()
        if self.done is field:
            again = vp.STATE.get("press_serial", 0) > self.done_serial and self._clicked(field)
            if not again:
                self.field = None
                self._hide()
                return
            self.done = None
        self.field = field
        self.until = now + GRACE_S
        if self.panel is None or self.panel.destroyed:
            self._make(ctx)
        self.panel.set_pose(core.keyboard_pose(vp.hand_frame(), self.panel.width_m, self.panel.height_m))
        self.panel.visible = True
        self._paint()

    def _make(self, ctx):
        width, height = core.size()
        self.panel = vp.Panel("keyboard", width, height, ctx.room.left, px_per_m=PX_PER_M)
        self.panel.on_hover = self._hover
        self.panel.on_leave = self._leave
        self.panel.on_press = self._press
        self.panel.on_release = self._release
        self._painted = None

    def _hide(self):
        if self.panel is not None and not self.panel.destroyed:
            self.panel.visible = False
        self.lit = self.down = None

    def visible(self):
        return self.panel is not None and not self.panel.destroyed and self.panel.visible

    # -- the picture ------------------------------------------------------------------------------
    def _keys_now(self):
        if self._page != self.typing.page:
            self._page = self.typing.page
            self._keys = core.layout(self._page)
        return self._keys

    def _paint(self):
        if self.field is not None:
            text, caret, password, multiline = field_state(self.field)
            line = core.display(text, caret, password, multiline)
        else:
            line = ("", "")
        keys = self._keys_now()
        look = (line, self.typing.page, self.typing.shift, self.typing.caps)
        lit = {label: (label == self.lit, label == self.down) for label in (self.lit, self.down) if label is not None}
        if (look, lit) == self._painted:
            return
        places = None
        if self._painted is not None and self._painted[0] == look:  # only the keys that light up or go out
            changed = {label for label, _on in set(lit.items()) ^ set(self._painted[1].items())}
            places = [_key_box(rect).adjusted(-2, -2, 2, 2) for label, rect in keys if label in changed]
        self._painted = (look, lit)
        self.panel.paint(lambda painter, w, h: self._draw(painter, w, h, line, keys), places)

    def _draw(self, painter, w, h, line, keys):
        s = PX_PER_M
        wanted = vr_paint.in_clip(painter)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(_colour("pad"))
        painter.drawRoundedRect(QtCore.QRectF(0, 0, w, h), 0.008 * s, 0.008 * s)
        dx, dy, dw, dh = (v * s for v in core.display_rect())
        painter.setBrush(_colour("display"))
        painter.drawRoundedRect(QtCore.QRectF(dx, dy, dw, dh), 6, 6)
        font = painter.font()
        font.setPixelSize(int(dh * 0.6))
        painter.setFont(font)
        metrics = painter.fontMetrics()
        before, after = line
        room = int(dw - 24)
        before_shown = metrics.elidedText(before, QtCore.Qt.ElideLeft, room)
        left = dx + 10
        painter.setPen(_colour("display_text"))
        painter.drawText(QtCore.QRectF(left, dy, dw - 20, dh), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft,
                         before_shown)
        caret_x = left + metrics.horizontalAdvance(before_shown) + 1
        rest = max(int(dx + dw - 10 - caret_x - 4), 0)
        painter.drawText(QtCore.QRectF(caret_x + 3, dy, rest, dh), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft,
                         metrics.elidedText(after, QtCore.Qt.ElideRight, rest))
        painter.setPen(QtGui.QPen(_colour("caret"), 2))
        painter.drawLine(QtCore.QPointF(caret_x, dy + dh * 0.2), QtCore.QPointF(caret_x, dy + dh * 0.8))
        from . import vr_keypad  # (as above: loaded when it is used)

        for label, (x, y, kw, kh) in keys:
            rect = _key_box((x, y, kw, kh))
            if not wanted(rect.adjusted(-2, -2, 2, 2)):
                continue
            if label == core.ENTER:
                colour = "enter"
            elif label == core.SHIFT and (self.typing.shift or self.typing.caps):
                colour = "on"
            elif core.is_char(label):
                colour = "char"
            else:
                colour = "other"
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(_colour(colour))
            painter.drawRoundedRect(rect, 7, 7)
            if label == self.down:
                painter.setBrush(_colour("down"))
                painter.drawRoundedRect(rect, 7, 7)
            elif label == self.lit:
                painter.setBrush(_colour("lit"))
                painter.drawRoundedRect(rect, 7, 7)
            shown = self.typing.shown(label)
            if label == core.SPACE:
                shown = ""
            elif label == core.SHIFT and self.typing.caps:
                shown = label + label
            key_font = painter.font()
            key_font.setPixelSize(int(kh * s * (0.34 if len(shown) > 1 else 0.5)))
            key_font.setBold(label in (core.ENTER, core.NEXT))
            painter.setFont(vr_keypad.fitting(key_font, shown, rect.width() - 4))
            painter.setPen(_colour("text"))
            painter.drawText(rect, QtCore.Qt.AlignCenter, shown)

    # -- the laser on the keyboard -----------------------------------------------------------------
    def _key_at(self, x, y):
        return core.key_at(self._keys_now(), x / PX_PER_M, y / PX_PER_M)

    def _hover(self, x, y):
        try:
            self.lit = self._key_at(x, y)
            if self.panel is not None:
                self._paint()
        except Exception as exc:
            vp._warn_once("keyboard hover", exc)  # no-tr

    def _leave(self):
        self.lit = None

    def _press(self, button, x, y):
        try:
            if button != "left":
                return
            label = self._key_at(x, y)
            if label is None:
                return
            self.down = label
            self.press_key(label)
            self._paint()
        except Exception as exc:
            vp._warn_once("keyboard key", exc)  # no-tr

    def _release(self, button, x, y):
        self.down = None

    def press_key(self, label):
        """A key pressed (the laser's press on it, or a test): what it does goes to the field."""
        field = self.field if vp.alive(self.field) else None
        multiline = field is not None and isinstance(field, _TEXT_BOXES)
        actions = self.typing.press(label, multiline)
        if field is None:
            return []
        self.send(actions)
        if (core.DONE,) in actions:
            self.done = field
            self.done_serial = vp.STATE.get("press_serial", 0)
            self.handed = None  # (a field the number pad handed over goes back to it)
        return actions

    def key_pixel(self, label):
        """The panel pixel in the middle of a key of the page shown (tests aim the laser at it)."""
        x, y, w, h = dict(self._keys_now())[label]
        return ((x + w / 2) * PX_PER_M, (y + h / 2) * PX_PER_M)

    # -- typing into the field ------------------------------------------------------------------------
    def send(self, actions):
        """Real key presses to the field, handed over just after the VR frame (vr_panels.send_later:
        an Enter may open a dialog, which then runs outside the frame). The field gone, nothing is
        sent: a key never goes to another widget."""
        target = self.target if vp.alive(self.target) else (self.field if vp.alive(self.field) else None)
        if target is None:
            return
        for action in actions:
            self.sent.append(action)
            if action[0] == core.TEXT:
                for char in action[1]:
                    modifiers = QtCore.Qt.ShiftModifier if char.isupper() else QtCore.Qt.NoModifier
                    self._key(target, _key_code(char), char, modifiers)
            elif action[0] == core.KEY:
                self._key(target, _key_code(action[1]), core.key_text(action[1]))

    @staticmethod
    def _key(target, key, text, modifiers=QtCore.Qt.NoModifier):
        from . import vr_keypad

        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            vr_keypad.send_key(target, QtGui.QKeyEvent(kind, key, modifiers, text))
        if modifiers != QtCore.Qt.NoModifier:
            # (Qt goes on taking a capital letter's Shift for held: the laser's next click would
            # be a Shift-click)
            vp.call_later(lambda: pointer.hold_only(QtCore.Qt.NoModifier))

    def close(self):
        self._closed = True
        try:
            if self.panel is not None:
                self.panel.destroy()
        except Exception as exc:
            vp._warn_once("closing the keyboard", exc)  # no-tr
        self.panel = None
        self.field = self.held = self.target = self.handed = None


def layer(ctx):
    """The keyboard layer for the VR app (vr_view loads it by name)."""
    return Layer(ctx)
