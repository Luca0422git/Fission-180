# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's number pad (spec 6.4; plan Task 4): the keypad layer of the VR app.

While a value field has the keyboard (a QLineEdit or a spin box: a dialog's Distance field,
FreeCAD's QuantitySpinBox, the value box Fission shows next to a drag arrow), a pad of big keys
floats beside where the laser last pressed (or in front of you), facing you. Its keys are pressed
with the laser and the right trigger and type into the desktop's own field with real key presses
(vr_keypad_core.py says what each key types); "=" is Enter, and the pad then steps aside until
the field is clicked again or another field gets the keyboard. It goes when the keyboard leaves
the value field. The layout and the typing rules: vr_keypad_core.py.
"""

from . import vr_keypad_core as core
from . import vr_look
from . import vr_panels as vp
from . import vr_panels_core as pcore
from .compat import QtCore, QtGui, QtWidgets

PX_PER_M = 2000.0  # a 3 cm key is 60 pixels
PRESS_RECENT = 5.0  # seconds: the pad goes beside a press this recent, else in front of you

COLOURS = {
    "pad": (30, 33, 39, 242),
    "display": (238, 240, 243, 255),
    "display_text": (20, 22, 26, 255),
    "digit": (70, 75, 86, 255),
    "other": (50, 54, 63, 255),
    "op": (96, 80, 52, 255),
    "equals": (63, 169, 245, 255),
    "text": (245, 246, 248, 255),
    "lit": (255, 255, 255, 60),
    "down": (0, 0, 0, 90),
}


# The pad in the look Fission uses (Dark, Light, Neon Lights: vr_look); COLOURS stays the fallback.
_ROLES = {
    "pad": ("panel", 242),
    "display": ("field", 255),
    "display_text": ("field_text", 255),
    "digit": ("key", 255),
    "other": ("key_other", 255),
    "op": ("key_op", 255),
    "equals": ("accent", 255),
    "text": ("panel_text", 255),
}


def _colour(name):
    role = _ROLES.get(name)
    if role is not None:
        try:
            return vr_look.colour(role[0], role[1])
        except Exception:
            pass
    return QtGui.QColor(*COLOURS[name])


# Fission's floating value boxes over the 3D view: Extrude's (taskui.ArrowValueBox) and a sketch
# tool's (sketch_draw.Boxes). Neither takes the keyboard by itself: on the desktop, numbers typed
# on the 3D view go to them (taskui.TypeOverView, the sketch's own key filter).
VIEW_BOX_NAMES = ("Fission180ArrowValue", "Fission180SketchValue")
# what may start typing into a view's box (the rest would be the 3D view's own keys there)
VIEW_FIRST_KEYS = set("0123456789.") | {"\u2212", "="}


def _numeric(edit):
    return isinstance(edit.validator(), (QtGui.QIntValidator, QtGui.QDoubleValidator))


def value_field(widget):
    """The value field this widget is (or the spin box whose line edit it is), else None: a spin
    box (FreeCAD's QuantitySpinBox: every dialog's Distance, Angle...), Fission's value boxes, a
    line edit that takes numbers only. Any other line edit (a name, a search) is not (review M5):
    names are typed on the keyboard (spec 8b)."""
    if widget is None or not vp.alive(widget):
        return None
    if isinstance(widget, QtWidgets.QAbstractSpinBox):
        field = widget
    elif isinstance(widget, QtWidgets.QLineEdit):
        parent = widget.parentWidget()
        if isinstance(parent, QtWidgets.QAbstractSpinBox):
            field = parent
        elif widget.objectName() in VIEW_BOX_NAMES or _numeric(widget):
            field = widget
        else:
            return None
    else:
        return None
    if not field.isEnabled() or not field.isVisible() or field.isReadOnly():
        return None
    return field


def view_widgets(view):
    """(the 3D view's drawing widget, the widget a real keyboard sends its keys to) of a FreeCAD
    3D view, or (None, None)."""
    try:
        viewer = view.graphicsView()
        return viewer.viewport(), viewer
    except Exception:
        return None, None


def view_box(view):
    """The value box shown over this 3D view that typed numbers go to (Extrude's current one, a
    sketch tool's), or None."""
    gl, _viewer = view_widgets(view) if view is not None else (None, None)
    if gl is None:
        return None
    shown = [w for w in gl.children() if isinstance(w, QtWidgets.QLineEdit)
             and w.objectName() in VIEW_BOX_NAMES and w.isVisible()]
    if not shown:
        return None
    try:
        from . import taskui

        boxes = getattr(taskui.current(), "value_boxes", None)
        current = boxes.current() if boxes is not None else None
        if current is not None and any(current is w for w in shown):
            return current
    except Exception:
        pass
    return shown[0]


def focus_field(view=None):
    """(the value field that has the keyboard, the widget key presses go to), or (None, None).
    When no Fission window is the desktop's active one (Windows may keep another program in
    front while the headset is on), the window the laser last clicked, and the one of the 3D
    view, still know which of their fields would have it (Extrude's box once a number went in)."""
    focus = QtWidgets.QApplication.focusWidget()
    field = value_field(focus)
    if field is not None:
        return field, focus
    if focus is None:
        windows = []
        pressed = vp.STATE.get("press_widget")
        if vp.alive(pressed):
            windows.append(pressed.window())
        gl = view_widgets(view)[0] if view is not None else None
        if gl is not None:
            windows.append(gl.window())
        for window in windows:
            child = window.focusWidget()
            field = value_field(child)
            if field is not None:
                return field, child
    return None, None


def field_text(field):
    try:
        return field.text()
    except Exception:
        return ""


def _key_code(char):
    return getattr(QtCore.Qt, core.key_name(char), QtCore.Qt.Key_unknown)


class Layer:
    """The keypad layer (contract C4, name "keypad")."""

    name = "keypad"

    def __init__(self, ctx=None):
        self.typing = core.Typing()
        self.panel = None
        self.field = None  # the value field the pad types into
        self.target = None  # the widget the key presses go to (the focus widget, or the 3D view)
        self.mode = None  # "field" (it has the keyboard) or "view" (a box over the 3D view)
        self.done = None  # "=" was pressed for this field: the pad waits for a new click on it
        self.done_serial = 0
        self.lit = None  # the key under the laser
        self.down = None  # the key held down
        self.sent = []  # every action sent (tests)
        self._painted = None
        self._keys = []
        self._closed = False

    # -- each frame -------------------------------------------------------------------------------
    def update(self, ctx):
        if self._closed:
            return
        try:
            self._update(ctx)
        except Exception as exc:
            vp._warn_once("number pad", exc)

    def _update(self, ctx):
        field, target = focus_field(getattr(ctx, "view", None))
        mode = "field"
        if field is None:
            # Extrude's box beside its arrow, a sketch tool's length box (review I2): typed
            # numbers go to them the way the desktop's do, through the 3D view
            view = getattr(ctx, "view", None)
            box = view_box(view)
            if box is not None:
                field, target, mode = box, view_widgets(view)[1], "view"
        if field is None:
            self.field = None
            self.mode = None
            self.done = None
            self._hide()
            return
        self.mode = mode
        fresh = field is not self.field
        if fresh:
            self.field = field
            self.done = None
            self.typing.reset()
        if self.done is field:
            pressed = vp.STATE.get("press_widget")
            again = vp.STATE.get("press_serial", 0) > self.done_serial and vp.alive(pressed) and (
                pressed is field or field.isAncestorOf(pressed))
            if not again:
                self._hide()
                return
            self.done = None
            self.typing.reset()
            fresh = True
        self.target = target
        if self.panel is None or self.panel.destroyed:
            width, height, _keys = core.layout(False)
            self.panel = vp.Panel("number pad", width, height, ctx.room.overlay, px_per_m=PX_PER_M)
            self.panel.on_hover = self._hover
            self.panel.on_leave = self._leave
            self.panel.on_press = self._press
            self.panel.on_release = self._release
            fresh = True
        if fresh or not self.panel.visible:
            self._place(ctx)
        self.panel.visible = True
        self._paint()

    def _place(self, ctx):
        head = vp.head_pose(ctx)
        head_position = head[0] if head is not None else (0.0, 1.6, 0.0)
        frame = getattr(ctx, "frame", None)
        now = float(frame.time) if frame is not None else 0.0
        anchor = self._view_anchor(ctx) if self.mode == "view" else None
        if anchor is not None:
            self.panel.set_pose(pcore.beside_point(anchor, head_position, self.panel.width_m, self.panel.height_m))
            return
        press = vp.STATE.get("last_press")
        if press is not None and press.get("point") is not None and 0.0 <= now - press["time"] <= PRESS_RECENT \
                and press.get("panel") is not self.panel:
            pose = pcore.beside_point(press["point"], head_position, self.panel.width_m, self.panel.height_m)
        else:
            pose = pcore.in_front(head)
        self.panel.set_pose(pose)

    def _view_anchor(self, ctx):
        """Where in the room the box's handle is: Extrude's arrow (its value point), else where
        the laser last met the design (a sketch's point); None when unknown."""
        world = getattr(ctx, "world", None)
        if world is None:
            return None
        try:
            from . import taskui

            for handle in taskui.live_handles():
                if getattr(handle, "value_box", None) is self.field:
                    p = handle.box_geometry()[0]
                    return world.to_room((float(p[0]), float(p[1]), float(p[2])))
        except Exception:
            pass
        for slot in getattr(ctx, "slots", None) or []:
            if getattr(slot, "name", "") == "pointer":
                hit = getattr(getattr(getattr(slot, "layer", None), "pointer", None), "hit", None)
                if hit is not None:
                    return world.to_room(tuple(float(c) for c in hit))
        return None

    def _hide(self):
        if self.panel is not None and not self.panel.destroyed:
            self.panel.visible = False
        self.lit = self.down = None

    def visible(self):
        return self.panel is not None and self.panel.visible

    # -- the picture ------------------------------------------------------------------------------
    def _paint(self):
        text = field_text(self.field)
        look = (text, self.typing.ops_open, self.lit, self.down)
        if look == self._painted:
            return
        self._painted = look
        _w, _h, self._keys = core.layout(self.typing.ops_open)
        self.panel.paint(lambda painter, w, h: self._draw(painter, w, h, text))

    def _draw(self, painter, w, h, text):
        s = PX_PER_M
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(_colour("pad"))
        painter.drawRoundedRect(QtCore.QRectF(0, 0, w, h), 0.008 * s, 0.008 * s)
        dx, dy, dw, dh = (v * s for v in core.display_rect())
        painter.setBrush(_colour("display"))
        painter.drawRoundedRect(QtCore.QRectF(dx, dy, dw, dh), 6, 6)
        font = painter.font()
        font.setPixelSize(int(dh * 0.55))
        painter.setFont(font)
        painter.setPen(_colour("display_text"))
        shown = painter.fontMetrics().elidedText(text, QtCore.Qt.ElideLeft, int(dw - 16))
        painter.drawText(QtCore.QRectF(dx + 8, dy, dw - 16, dh), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignRight, shown)
        for label, (x, y, kw, kh) in self._keys:
            rect = QtCore.QRectF(x * s, y * s, kw * s, kh * s)
            if label == "=":
                colour = "equals"
            elif label in core.OPS:
                colour = "op"
            elif label in "0123456789." and len(label) == 1:
                colour = "digit"
            else:
                colour = "other"
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(_colour(colour))
            painter.drawRoundedRect(rect, 8, 8)
            if label == self.down:
                painter.setBrush(_colour("down"))
                painter.drawRoundedRect(rect, 8, 8)
            elif label == self.lit:
                painter.setBrush(_colour("lit"))
                painter.drawRoundedRect(rect, 8, 8)
            key_font = painter.font()
            key_font.setPixelSize(int(kh * s * (0.32 if len(label) > 1 else 0.46)))
            key_font.setBold(label == "=")
            painter.setFont(key_font)
            painter.setPen(_colour("text"))
            painter.drawText(rect, QtCore.Qt.AlignCenter, label)

    # -- the laser on the pad ----------------------------------------------------------------------
    def _key_at(self, x, y):
        return core.key_at(self._keys, x / PX_PER_M, y / PX_PER_M)

    def _hover(self, x, y):
        try:
            self.lit = self._key_at(x, y)
            if self.field is not None:
                self._paint()
        except Exception as exc:
            vp._warn_once("number pad hover", exc)

    def _leave(self):
        self.lit = None

    def _press(self, button, x, y):
        try:
            if button != "left" or self.field is None:
                return
            label = self._key_at(x, y)
            if label is None:
                return
            self.down = label
            if self.mode == "view" and self.typing.fresh and label not in VIEW_FIRST_KEYS:
                self._paint()
                return  # (a unit, a bracket, ⌫ first: the 3D view would take them as its own keys)
            actions = self.typing.press(label)
            if self.mode == "view":
                # the view's box selects its value itself at the first key; Ctrl+A and End
                # are the 3D view's (select all) there
                actions = [a for a in actions if a[0] not in ("select_all", "end")]
            self.send(actions)
            if ("enter",) in actions:
                self.done = self.field
                self.done_serial = vp.STATE.get("press_serial", 0)
            self._paint()
        except Exception as exc:
            vp._warn_once("number pad key", exc)

    def _release(self, button, x, y):
        self.down = None

    def key_pixel(self, label):
        """The panel pixel in the middle of a key (tests aim the laser at it)."""
        _w, _h, keys = core.layout(self.typing.ops_open)
        x, y, w, h = dict(keys)[label]
        return ((x + w / 2) * PX_PER_M, (y + h / 2) * PX_PER_M)

    # -- typing into the field ------------------------------------------------------------------------
    def send(self, actions):
        """Real key presses to the widget that has the keyboard (handed over just after the VR
        frame: a field's Enter may open a dialog of its own, which then runs outside it)."""
        target = self.target if vp.alive(self.target) else QtWidgets.QApplication.focusWidget()
        if target is None:
            return
        for action in actions:
            self.sent.append(action)
            kind = action[0]
            if kind == "type":
                for char in action[1]:
                    self._key(target, _key_code(char), char)
            elif kind == "backspace":
                for _ in range(int(action[1])):
                    self._key(target, QtCore.Qt.Key_Backspace, "\b")
            elif kind == "select_all":
                self._key(target, QtCore.Qt.Key_A, "\x01", QtCore.Qt.ControlModifier)
            elif kind == "end":
                self._key(target, QtCore.Qt.Key_End, "")
            elif kind == "enter":
                self._key(target, QtCore.Qt.Key_Return, "\r")

    @staticmethod
    def _key(target, key, text, modifiers=QtCore.Qt.NoModifier):
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            vp.send_later(target, QtGui.QKeyEvent(kind, key, modifiers, text))

    def close(self):
        self._closed = True
        try:
            if self.panel is not None:
                self.panel.destroy()
        except Exception as exc:
            vp._warn_once("closing the number pad", exc)
        self.panel = None
        self.field = self.target = None


def layer(ctx):
    """The keypad layer for the VR app (vr_view loads it by name)."""
    return Layer(ctx)
