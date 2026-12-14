# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's number pad (spec 6.4; plan Task 4; round 2, W4): the keypad layer of the VR app.

While a value field has the keyboard (a QLineEdit or a spin box: a dialog's Distance field,
FreeCAD's QuantitySpinBox, the value box Fission shows next to a drag arrow, a sketch tool's
box), a pad of keys sits on the LEFT controller, in the hole of the Y palette's ring (Luca: "in
between the controller and the selection wheel of all the tools. There's some empty space that
it could fit in"), static to the controller, as big as fits there. Its keys are pressed with the
laser and the right trigger and type into the desktop's own field with real key presses
(vr_keypad_core.py says what each key types): the operations are always shown, "-" first is a
negative number, Enter takes the value (the pad then steps aside until the field is clicked
again or another field gets the keyboard), Next is Tab (the next value).

The pad holds on to its field while the field loses the keyboard for a while: FreeCAD's sketch
tools hand the keyboard to the 3D view a moment after a typed digit and take it back at the next
pointer move. Before (Luca, 2026-12-12: the sketch pad "entirely broken"), the pad went for a
frame, the laser that was on it went through to the 3D view (the shape jumped to where the
laser met the sketch plane behind the pad) and the pad came back starting afresh (the next key
replaced the number: "I can only say up to 9 millimeters"). It now goes when the field goes,
another value field takes the keyboard, Enter or Next was pressed, or the trigger is pressed
anywhere but on the pad; and it stays GRACE_S more without a field (a tool making its next
boxes), so the laser on it never falls through. What it typed ends with it (review, 2026-12-12:
1 2 typed, something else clicked, back on the field, 5 made 125): once it has gone, or the
trigger went down anywhere but on the pad, the next key replaces the value, as the first does.
A key goes only to its field's widget, never to whatever else has the keyboard.

The VR audit (2026-12-14: "you can't type a sketch dimension", "you can't type words", "Change
Parameters can't be edited"): the pad serves every field that takes typing, not only numbers.
A number field (a spin box, a number-only field, the value boxes beside the shape, Sketch
Dimension's box, a formula box such as Change Parameters' Expression cells) opens it on its
number page; any other line edit (a name: renaming in the browser, a parameter's name, the S
search, a dialog's name box) and Fission's own text boxes (SKETCH > Text) on its ABC page, a
compact QWERTY in the same place (vr_keypad_core.Keyboard). ABC / 123 switch pages without
losing what was typed (width / 2 in a value box). A field can ask for a page with the property
PAGE_PROPERTY ("123" or "ABC"). The pad's top line shows what the desktop shows: a password box
(the AI chat's API key) its dots, never the key (shown_text).
"""

from . import vr_keypad_core as core
from . import vr_look
from . import vr_panels as vp
from .compat import QtCore, QtGui, QtWidgets

PX_PER_M = 2000.0  # the picture: a 3 cm key of the true-size layout is 60 pixels (the pad is
# shown smaller, so its picture keeps its pixels: PX_PER_M / scale pixels per metre)
GRACE_S = 0.5  # the pad stays this long once its field is gone (the next one may come)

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
# Number boxes that take the keyboard (the pad types into them as into any field): Sketch
# Dimension's value box over the 3D view (sketch_mode.DimensionEditor, also a sketch fillet's
# radius), which VR does not draw either: its value is on the pad's top line.
NUMBER_BOX_NAMES = ("Fission180DimensionValue",)
PAGE_PROPERTY = "fission180_pad"  # a field's own choice of page: "123" or "ABC"
TEXT_BOXES = (QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit)  # (Fission's own: SKETCH > Text)


def _numeric(edit):
    return isinstance(edit.validator(), (QtGui.QIntValidator, QtGui.QDoubleValidator))


def _own_text_box(widget):
    """A text box of several lines the pad types into: Fission's own (SKETCH > Text's), or one
    that asks for a page. FreeCAD's (the Python console, a macro editor) are not shown in VR."""
    try:
        return widget.objectName().startswith("Fission180") or widget.property(PAGE_PROPERTY) in core.PAGES
    except Exception:
        return False


def value_field(widget):
    """The field the pad types into that this widget is (or the spin box whose line edit it is),
    else None: a spin box (FreeCAD's QuantitySpinBox: every dialog's Distance, Angle...), any
    line edit (a number, a formula, a name, a search: page_for says which page), Fission's own
    text boxes. Greyed, hidden or read-only ones are not."""
    if widget is None or not vp.alive(widget):
        return None
    if isinstance(widget, QtWidgets.QAbstractSpinBox):
        field = widget
    elif isinstance(widget, QtWidgets.QLineEdit):
        parent = widget.parentWidget()
        field = parent if isinstance(parent, QtWidgets.QAbstractSpinBox) else widget
    elif isinstance(widget, TEXT_BOXES) and _own_text_box(widget):
        field = widget
    else:
        return None
    if not field.isEnabled() or not field.isVisible() or field.isReadOnly():
        return None
    return field


def page_for(field):
    """The page the pad opens on for this field: the one it asks for (PAGE_PROPERTY); the
    number page for a spin box, a number-only field, a value box (beside the shape, Sketch
    Dimension's, a formula box: parameters_complete.is_value_box) and FreeCAD's expression
    field; the ABC page for any other text."""
    try:
        asked = field.property(PAGE_PROPERTY)
        if asked in core.PAGES:
            return asked
        if isinstance(field, QtWidgets.QAbstractSpinBox):
            return core.NUMBERS
        if isinstance(field, QtWidgets.QLineEdit):
            if field.objectName() in VIEW_BOX_NAMES + NUMBER_BOX_NAMES or _numeric(field):
                return core.NUMBERS
            if "Expression" in field.metaObject().className():  # (FreeCAD's fx field)
                return core.NUMBERS
            from . import parameters_complete

            if parameters_complete.is_value_box(field):
                return core.NUMBERS
        return core.LETTERS
    except Exception as exc:
        vp._warn_once("number pad page", exc)
        return core.NUMBERS


def _multiline(field):
    return isinstance(field, TEXT_BOXES)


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
        if _multiline(field):
            return field.toPlainText()
        return field.text()
    except Exception:
        return ""


def shown_text(field):
    """What the pad's top line shows of its field: what the desktop shows. A password box (the AI
    chat's API key box, Fission180ChatKey; any line edit whose echo mode is not Normal) shows its
    dots (displayText), never its text: the headset, and Virtual Desktop's stream of it, would
    show the key (review, round 4). field_text stays what the keys work on. Never raises
    (nothing shown then)."""
    try:
        edit = editor_of(field)
        if isinstance(edit, QtWidgets.QLineEdit) and edit.echoMode() != QtWidgets.QLineEdit.Normal:
            return edit.displayText()
        return field_text(field)
    except Exception:
        return ""


def _key_code(char):
    return getattr(QtCore.Qt, core.key_name(char), QtCore.Qt.Key_unknown)


def editor_of(field):
    """The editor that holds a field's text (the field itself, or a spin box's line edit), or
    None."""
    if isinstance(field, (QtWidgets.QLineEdit,) + TEXT_BOXES):
        return field
    try:
        for edit in field.findChildren(QtWidgets.QLineEdit):
            if edit.parentWidget() is field:
                return edit
    except RuntimeError:
        pass
    return None


def _caret_to(edit, at):
    """The caret at `at` in the editor's text, nothing selected."""
    if _multiline(edit):
        cursor = edit.textCursor()
        cursor.setPosition(max(0, min(at, len(edit.toPlainText()))))
        edit.setTextCursor(cursor)
    else:
        edit.setCursorPosition(at)


def _restore(field, target, typed):
    """Before a key: the field's caret right after `typed` (what the pad typed so far), nothing
    selected (FreeCAD's sketch box selects its number again after every key while Fission is
    not the active window). A field that no longer shows exactly that (a unit after it aside:
    vr_keypad_core.caret_after) has its own text from the app (FreeCAD's sketch box, emptied,
    shows the pointer's value again; "13.27 mm" only starts with the pad's "1") and gets it
    typed again first; with nothing typed, all of it is selected (the key replaces it)."""
    edit = editor_of(field) if vp.alive(field) else None
    if edit is None:
        return
    if not typed:
        edit.selectAll()
        return
    # (a unit after the number only in a number field: in a name, letters after what the pad
    # typed are the app's own, a completion)
    at = core.caret_after(field_text(edit), typed, unit=page_for(field) == core.NUMBERS)
    if at is not None:
        _caret_to(edit, at)
        return
    edit.selectAll()
    receiver = target if vp.alive(target) else field
    for index, char in enumerate(typed):
        if index:
            _caret_to(edit, min(index, len(field_text(edit))))
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.sendEvent(receiver, QtGui.QKeyEvent(kind, _key_code(char), QtCore.Qt.NoModifier,
                                                                        char))


def _select_all(field):
    edit = editor_of(field) if vp.alive(field) else None
    if edit is not None:
        edit.selectAll()


def _end(field):
    edit = editor_of(field) if vp.alive(field) else None
    if edit is not None:
        _caret_to(edit, len(field_text(edit)))


def _sketch_keys(field):
    """Fission's sketch keys on FreeCAD's on-screen field (sketch_mode.watch_field): Qt does
    not tell Fission a field took the keyboard while Fission is not the desktop's active
    window, and FreeCAD's own Enter there then needed every value finished first."""
    try:
        from . import sketch_mode

        sketch_mode.watch_field(field)
    except Exception as exc:
        vp._warn_once("sketch field keys", exc)


def _frame_time(ctx):
    frame = getattr(ctx, "frame", None)
    try:
        return float(frame.time) if frame is not None else 0.0
    except Exception:
        return 0.0


class Layer:
    """The keypad layer (contract C4, name "keypad")."""

    name = "keypad"

    def __init__(self, ctx=None):
        self.keys = core.Keyboard()  # its page, Shift and what the keys type (keys.typing)
        self.pages = {}  # page: (its panel, its scale, its keys): one panel a page, made when needed
        self.panel = None  # the panel of the page shown
        self.scale = 1.0  # the pad's size against the true-size layout
        self.field = None  # the value field the pad types into now (None: between fields)
        self.target = None  # the widget the key presses go to (the focus widget, or the 3D view)
        self.mode = None  # "field" (it has the keyboard) or "view" (a box over the 3D view)
        self.held = None  # the field typed into: the same one coming back goes on with it, until
        # the pad has gone (GRACE_S after its field) or the trigger went down elsewhere
        self.sticky = False  # the pad holds on to its field while it loses the keyboard
        self.until = 0.0  # frame time until which the pad stays without a field
        self.done = None  # Enter was pressed for this field: the pad waits for a new click on it
        self.done_serial = 0
        self.lit = None  # the key under the laser
        self.down = None  # the key held down
        self.sent = []  # every action sent (tests)
        self._press_mark = None  # the last VR press seen (vr_panels.STATE["last_press"])
        self._painted = None
        self._keys = core.layout()[2]
        self._parent = None  # (the left controller's node: where the pages' panels go)
        self._closed = False

    @property
    def typing(self):
        return self.keys.typing

    @property
    def page(self):
        """The page shown: vr_keypad_core.NUMBERS ("123") or LETTERS ("ABC")."""
        return self.keys.page

    def _mine(self, panel):
        return panel is not None and any(panel is made[0] for made in self.pages.values())

    # -- each frame -------------------------------------------------------------------------------
    def update(self, ctx):
        if self._closed:
            return
        try:
            self._update(ctx)
        except Exception as exc:
            vp._warn_once("number pad", exc)

    def _find(self, ctx):
        """(field, the widget its keys go to, mode) of the value field to type into now, or None:
        the one with the keyboard; else the pad's own while it holds on; else a value box over
        the 3D view (Extrude's beside its arrow, a sketch tool's)."""
        view = getattr(ctx, "view", None)
        field, target = focus_field(view)
        if field is not None:
            return field, target, "field"
        held = self.field
        if self.sticky and self.mode == "field" and held is not None and value_field(held) is held:
            return held, self.target, "field"
        box = view_box(view)
        if box is not None:
            return box, view_widgets(view)[1], "view"
        return None

    def _update(self, ctx):
        now = _frame_time(ctx)
        press = vp.STATE.get("last_press")
        if press is not self._press_mark:
            self._press_mark = press
            if press is not None and not self._mine(press.get("panel")):
                # the trigger went down elsewhere: the pad lets go, and what it typed is done
                # (the next key replaces the value, as the first one does)
                self.sticky = False
                self.typing.reset()
        found = self._find(ctx)
        if found is None:
            if self.field is not None:
                self.field = None
                self.sticky = False
                self.until = now + GRACE_S
            if self.visible() and 0.0 <= self.until - now <= GRACE_S:
                self._paint()  # (a moment more: the laser on it stays on it)
                return
            self.mode = None
            self.done = None
            self.held = None  # gone: the field coming back later starts afresh
            self.typing.reset()
            self._hide()
            return
        field, target, mode = found
        if field is not self.held:
            self.held = field
            self.done = None
            self.keys.start(page_for(field) if mode == "field" else core.NUMBERS)
            if mode == "field":
                _sketch_keys(field)
        if self.done is field:
            pressed = vp.STATE.get("press_widget")
            again = vp.STATE.get("press_serial", 0) > self.done_serial and vp.alive(pressed) and (
                pressed is field or field.isAncestorOf(pressed))
            if not again:
                self.field = None
                self._hide()
                return
            self.done = None
            self.keys.start(page_for(field) if mode == "field" else core.NUMBERS)
        self.field, self.target, self.mode = field, target, mode
        self.sticky = mode == "field"
        self.until = now + GRACE_S
        self._parent = ctx.room.left
        self._show_page()
        self._paint()

    def _show_page(self):
        """The panel of the page the pad is on, shown in its place (the other page's hidden)."""
        page = self.keys.page
        made = self.pages.get(page)
        if made is None or made[0].destroyed:
            if self._parent is None:
                return
            made = self.pages[page] = self._make(page, self._parent)
        panel, scale, keys = made
        if panel is not self.panel:
            for other, _scale, _keys in self.pages.values():
                if other is not panel and not other.destroyed:
                    other.visible = False
            self.panel, self.scale, self._keys = panel, scale, keys
            self.lit = None
            self._painted = None
        panel.set_pose(core.pad_pose(vp.hand_frame(), panel.width_m))
        panel.visible = True

    def _make(self, page, parent):
        """A page's panel on the left controller, as big as fits in the ring's hole: (panel,
        scale, keys)."""
        from . import vr_menus_core

        width, height, keys = core.layout(page)
        scale = core.fit_scale(core.ring_inner(vr_menus_core), width, height)
        name = "number pad" if page == core.NUMBERS else "letter pad"
        panel = vp.Panel(name, width * scale, height * scale, parent, px_per_m=PX_PER_M / scale)
        panel.on_hover = self._hover
        panel.on_leave = self._leave
        panel.on_press = self._press
        panel.on_release = self._release
        return panel, scale, keys

    def _hide(self):
        for panel, _scale, _keys in self.pages.values():
            if not panel.destroyed:
                panel.visible = False
        self.lit = self.down = None

    def visible(self):
        return self.panel is not None and not self.panel.destroyed and self.panel.visible

    # -- the picture ------------------------------------------------------------------------------
    def _paint(self):
        if self.panel is None or self.panel.destroyed:
            return
        text = shown_text(self.field) if self.field is not None else ""  # (a password: its dots)
        look = (self.panel, text, self.lit, self.down, self.keys.shift)
        if look == self._painted:
            return
        self._painted = look
        self.panel.paint(lambda painter, w, h: self._draw(painter, w, h, text))

    def _draw(self, painter, w, h, text):
        s = PX_PER_M
        page = self.keys.page
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(_colour("pad"))
        painter.drawRoundedRect(QtCore.QRectF(0, 0, w, h), 0.008 * s, 0.008 * s)
        dx, dy, dw, dh = (v * s for v in core.display_rect(page))
        painter.setBrush(_colour("display"))
        painter.drawRoundedRect(QtCore.QRectF(dx, dy, dw, dh), 6, 6)
        font = painter.font()
        font.setPixelSize(int(dh * 0.6))
        painter.setFont(font)
        painter.setPen(_colour("display_text"))
        line = text.replace("\n", " \u21b5 ")  # (a text of several lines on one line: ↵ between)
        shown = painter.fontMetrics().elidedText(line, QtCore.Qt.ElideLeft, int(dw - 16))
        painter.drawText(QtCore.QRectF(dx + 8, dy, dw - 16, dh), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignRight, shown)
        for label, (x, y, kw, kh) in self._keys:
            rect = QtCore.QRectF(x * s, y * s, kw * s, kh * s)
            if label == core.ENTER or (label == core.SHIFT and self.keys.shift):
                colour = "equals"  # (Shift lit while it is on)
            elif label in core.OPS:
                colour = "op"
            elif len(label) == 1 and (label in "0123456789._-" or label.isalpha()) or label == core.SPACE:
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
            key_font.setPixelSize(int(kh * s * (0.34 if len(label) > 1 else 0.5)))
            key_font.setBold(label in (core.ENTER, core.NEXT))
            painter.setFont(key_font)
            painter.setPen(_colour("text"))
            painter.drawText(rect, QtCore.Qt.AlignCenter, self.keys.shown(label))
            if label == core.SHIFT and self.keys.shift == 2:  # capitals locked: a bar under ⇧
                bar = QtCore.QRectF(rect.center().x() - kh * s * 0.18, rect.bottom() - kh * s * 0.2,
                                    kh * s * 0.36, kh * s * 0.06)
                painter.fillRect(bar, _colour("text"))

    # -- the laser on the pad ----------------------------------------------------------------------
    def _key_at(self, x, y):
        return core.key_at(self._keys, x / PX_PER_M, y / PX_PER_M)

    def _hover(self, x, y):
        try:
            self.lit = self._key_at(x, y)
            if self.panel is not None:
                self._paint()
        except Exception as exc:
            vp._warn_once("number pad hover", exc)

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
            if label in core.PAGE_KEYS:  # (ABC, 123, ⇧: the pad changes, nothing is typed)
                self.keys.press(label)
                self._show_page()
                self._paint()
                return
            if self.field is None or not vp.alive(self.field) or (
                    self.mode == "view" and not core.view_allows(label, self.typing)):
                # (no field this moment; or on the 3D view a unit, a bracket, ⌫ first, a letter
                # before a value is being typed: the view would take them as its own keys)
                self._paint()
                return
            actions = self.keys.press(label, field_text(self.field), multiline=_multiline(self.field))
            if self.mode == "view":
                # the view's box selects its value itself at the first key, and puts what is
                # typed where it goes; Ctrl+A and End are the 3D view's own keys there
                actions = [a for a in actions if a[0] not in ("select_all", "end", "caret")]
            self.send(actions)
            if ("enter",) in actions or ("tab",) in actions:
                self.sticky = False  # (the typing starts afresh: Typing.press reset it)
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
        x, y, w, h = dict(self._keys)[label]
        return ((x + w / 2) * PX_PER_M, (y + h / 2) * PX_PER_M)

    # -- typing into the field ------------------------------------------------------------------------
    def send(self, actions):
        """Real key presses to the widget the pad's field takes its keys from (handed over just
        after the VR frame: a field's Enter may open a dialog of its own, which then runs outside
        it); the caret and the selection set on the field's own text in between, in order. That
        widget gone, nothing is sent: a key never goes to another widget (whatever has the
        keyboard then: a name field, another dialog's value)."""
        target = self.target if vp.alive(self.target) else None
        if target is None:
            return
        field = self.field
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
                vp.call_later(lambda f=field: _select_all(f))
            elif kind == "end":
                vp.call_later(lambda f=field: _end(f))
            elif kind == "caret":
                vp.call_later(lambda f=field, r=target, typed=action[1]: _restore(f, r, typed))
            elif kind == "enter":
                self._key(target, QtCore.Qt.Key_Return, "\r")
            elif kind == "tab":
                self._key(target, QtCore.Qt.Key_Tab, "\t")

    @staticmethod
    def _key(target, key, text, modifiers=QtCore.Qt.NoModifier):
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            vp.send_later(target, QtGui.QKeyEvent(kind, key, modifiers, text))

    def close(self):
        self._closed = True
        try:
            for panel, _scale, _keys in self.pages.values():
                panel.destroy()
        except Exception as exc:
            vp._warn_once("closing the number pad", exc)
        self.pages = {}
        self.panel = None
        self.field = self.target = self.held = None


def layer(ctx):
    """The keypad layer for the VR app (vr_view loads it by name)."""
    return Layer(ctx)
