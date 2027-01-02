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

The pad serves VALUE fields; words go in on VR's text keyboard (vr_keyboard, on the PC as on
the Quest: one way to type in each kind of field). A value field: a spin box, Fission's value
boxes (beside the shape, a sketch tool's, Sketch Dimension's box over the 3D view, which VR does
not draw: its value is on the pad's top line), a line edit that takes numbers only, a formula box
(Change Parameters' cells, taskui's boxes: parameters_complete.is_value_box), or a field that
asks for the pad (the property PAGE_PROPERTY "123": SKETCH > Text's height and angle). The VR
round 4 added Sketch Dimension's box, the formula boxes and PAGE_PROPERTY (the VR audit: "you
can't type a sketch dimension", "Change Parameters can't be edited"); its ABC page on the pad
was dropped in the merge with the Quest's keyboard (merge/vr-round4).

While VR has its text keyboard (vr_keyboard is one of VR's layers: the PC and the Quest) the pad
has one more key, "= abc" left of Enter (vr_keypad_core.FORMULA): it hands the field to the VR
keyboard for a parameter name or a formula ("=width/2"; the pad has no letters), typing "=" first
when it is the first key. The pad then steps aside until the field is clicked again. Extrude's
box beside its arrow takes the keyboard's keys itself (as when clicked on the desktop); a sketch
tool's box gets them through the 3D view, as the pad's.
"""

from . import vr_keypad_core as core
from . import focus_chain, pointer, vr_look, vr_paint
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


# Fission's floating value boxes over the 3D view: Extrude's (taskui.ArrowValueBox) and a sketch
# tool's (sketch_draw.Boxes). Neither takes the keyboard by itself: on the desktop, numbers typed
# on the 3D view go to them (taskui.TypeOverView, the sketch's own key filter).
VIEW_BOX_NAMES = ("Fission180ArrowValue", "Fission180SketchValue")
# Number boxes that take the keyboard (the pad types into them as into any field): Sketch
# Dimension's value box over the 3D view (sketch_mode.DimensionEditor, also a sketch fillet's
# radius), which VR does not draw either: its value is on the pad's top line (the VR round 4).
NUMBER_BOX_NAMES = ("Fission180DimensionValue",)
# A field's own choice: "123" the pad serves it (SKETCH > Text's height and angle), "ABC" VR's
# text keyboard does (vr_keyboard)
PAGE_PROPERTY = "fission180_pad"
NUMBERS, LETTERS = "123", "ABC"


def fitting(font, text, width):
    """The font, smaller when a key's word (in another language) is wider than the key."""
    wide = QtGui.QFontMetricsF(font).horizontalAdvance(text)
    if wide > width > 0:
        font.setPixelSize(max(int(font.pixelSize() * width / wide), 1))
    return font


def _numeric(edit):
    validator = edit.validator()
    validator = getattr(validator, "old", validator)  # (number_signs.Signs stands before it)
    return isinstance(validator, (QtGui.QIntValidator, QtGui.QDoubleValidator))


def _number_box(edit):
    """A line edit (not a spin box's) the pad serves: see value_field."""
    asked = edit.property(PAGE_PROPERTY)
    if asked in (NUMBERS, LETTERS):
        return asked == NUMBERS
    if edit.objectName() in VIEW_BOX_NAMES + NUMBER_BOX_NAMES or _numeric(edit):
        return True
    try:
        from . import parameters_complete

        return bool(parameters_complete.is_value_box(edit))  # (a formula box: Change Parameters' cells)
    except Exception:
        return False


def value_field(widget):
    """The value field this widget is (or the spin box whose line edit it is), else None: a spin
    box (FreeCAD's QuantitySpinBox: every dialog's Distance, Angle...), Fission's value boxes
    (beside the shape, a sketch tool's, Sketch Dimension's), a line edit that takes numbers only,
    a formula box (parameters_complete.is_value_box: Change Parameters' cells), a field that asks
    for the pad (PAGE_PROPERTY). Any other line edit (a name, a search) and text boxes are not
    (review M5): words are typed on VR's text keyboard (vr_keyboard)."""
    if widget is None or not vp.alive(widget):
        return None
    if isinstance(widget, QtWidgets.QAbstractSpinBox):
        field = widget
    elif isinstance(widget, QtWidgets.QLineEdit):
        parent = widget.parentWidget()
        if isinstance(parent, QtWidgets.QAbstractSpinBox):
            field = parent
        elif _number_box(widget):
            field = widget
        else:
            return None
    else:
        return None
    if not field.isEnabled() or not field.isVisible() or field.isReadOnly():
        return None
    return field


_VIEWER = {"view": None, "viewer": None}  # the last view asked about and its viewer (view_widgets)


def view_widgets(view):
    """(the 3D view's drawing widget, the widget a real keyboard sends its keys to) of a FreeCAD
    3D view, or (None, None). The viewer is asked for once per view and kept while it exists
    (efficiency/memory.md E5-06): FreeCAD's view.graphicsView() makes its wrapper's bookkeeping
    again on every call, and FreeCAD 1.1.4 keeps 144 bytes of it each time; the pad asks about
    twice a frame. Its drawing widget is read from the kept viewer each time (Qt's own call,
    nothing kept)."""
    try:
        viewer = _VIEWER["viewer"]
        if view is None or _VIEWER["view"] is not view or not vp.alive(viewer):
            viewer = view.graphicsView()
            _VIEWER["view"], _VIEWER["viewer"] = view, viewer
        return viewer.viewport(), viewer
    except Exception:
        _VIEWER["view"] = _VIEWER["viewer"] = None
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


def editor_of(field):
    """The line edit that holds a field's text (the field itself, or a spin box's), or None."""
    if isinstance(field, QtWidgets.QLineEdit):
        return field
    try:
        for edit in field.findChildren(QtWidgets.QLineEdit):
            if edit.parentWidget() is field:
                return edit
    except RuntimeError:
        pass
    return None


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
    at = core.caret_after(edit.text(), typed)
    if at is not None:
        edit.setCursorPosition(at)
        return
    edit.selectAll()
    receiver = target if vp.alive(target) else field
    for index, char in enumerate(typed):
        if index:
            edit.setCursorPosition(min(index, len(edit.text())))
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
        edit.end(False)


def _over_the_sketch(field):
    """A sketch tool's size box: one that floats over the 3D view while a sketch is open."""
    try:
        import FreeCADGui as Gui

        gdoc = Gui.ActiveDocument
        edit = gdoc.getInEdit() if gdoc is not None else None
        if edit is None or not edit.isDerivedFrom("SketcherGui::ViewProviderSketch"):
            return False
        above = field.parentWidget()
        while above is not None and not above.inherits("Gui::View3DInventor"):
            above = above.parentWidget()
        return above is not None
    except Exception:
        return False


def send_key(field, event):
    """A key to a field, handed over just after the VR frame (the number pad's and vr_keyboard's)."""
    if _over_the_sketch(field):
        vp.call_later(lambda: _type_over_sketch(field, event))
    else:
        vp.send_later(field, event)


def _type_over_sketch(field, event):
    """A key for such a box. FreeCAD puts the shape's next point at the size typed, picks what lies there in the
    3D view and ties the point to it: seen with the laser's camera, as the clicks. With the view's own, zoomed out
    as it may be, a circle 1 cm away was near enough, and it pulled a rectangle typed as 42 x 21 out of its place."""
    if vp.alive(field):
        with pointer.looking_as(pointer.last_spot()):
            QtWidgets.QApplication.sendEvent(field, event)


def _sketch_keys(field):
    """Fission's sketch keys on FreeCAD's on-screen field (sketch_mode.watch_field): Qt does
    not tell Fission a field took the keyboard while Fission is not the desktop's active
    window, and FreeCAD's own Enter there then needed every value finished first."""
    try:
        from . import sketch_mode

        sketch_mode.watch_field(field)
    except Exception as exc:
        vp._warn_once("sketch field keys", exc)  # no-tr


def keyboard_layer(ctx):
    """VR's text keyboard layer (vr_keyboard), or None (no "= abc" key then)."""
    for slot in getattr(ctx, "slots", None) or []:
        if getattr(slot, "name", None) == "keyboard" and callable(getattr(slot.layer, "take", None)):
            return slot.layer
    return None


def _take_focus(field):
    """The field takes the keyboard (Extrude's box: its keys then go into it)."""
    if vp.alive(field):
        field.setFocus(QtCore.Qt.OtherFocusReason)


def _next_value(field):
    """The value field Next goes to when Tab would not go to one: the next in the dialog VR shows
    `field` in, round to its first after its last. Tab went on to a drop-down list, then to a button
    of FreeCAD's that VR never shows, and the pad left. None: Tab does it (the next box is a value;
    a field over the 3D view or in a table has its own Tab)."""
    try:
        home = next((p.widget for p in vp.live() if getattr(p, "widget", None) is not None
                     and vp.alive(p.widget) and p.widget.isAncestorOf(field)), None)
        if home is None:
            return None
        parent = field.parentWidget()
        while parent is not None and parent is not home:
            if isinstance(parent, QtWidgets.QAbstractItemView):
                return None
            parent = parent.parentWidget()
        passed = []  # (Tab would stop there)

        def look(widget):
            if field.isAncestorOf(widget) or not widget.isVisible() or not widget.isEnabled():
                return None
            found = value_field(widget) if home.isAncestorOf(widget) else None
            if found is not None and found is not field:
                return (found if passed else None,)
            if vp._value(widget.focusPolicy()) & vp._value(QtCore.Qt.TabFocus):
                passed.append(True)
            return None

        found = focus_chain.along(field, look)
        return found[0] if found is not None else None
    except RuntimeError:
        pass
    return None


def _go_to(field):
    if vp.alive(field):
        field.setFocus(QtCore.Qt.TabFocusReason)
        _select_all(field)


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
        self.typing = core.Typing()
        self.panel = None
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
        self._keyboard = None  # VR's text keyboard layer, for the "= abc" key
        self._closed = False

    # -- each frame -------------------------------------------------------------------------------
    def update(self, ctx):
        if self._closed:
            return
        try:
            self._update(ctx)
        except Exception as exc:
            vp._warn_once("number pad", exc)  # no-tr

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
            if press is not None and (self.panel is None or press.get("panel") is not self.panel):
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
            self.typing.reset()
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
            self.typing.reset()
        self.field, self.target, self.mode = field, target, mode
        self.sticky = mode == "field"
        self.until = now + GRACE_S
        if self.panel is None or self.panel.destroyed:
            self._make(ctx)
        self.panel.set_pose(core.pad_pose(vp.hand_frame(), self.panel.width_m))
        self.panel.visible = True
        self._paint()

    def _make(self, ctx):
        """The pad's panel on the left controller, as big as fits in the ring's hole; with the
        "= abc" key when VR has its text keyboard."""
        from . import vr_menus_core

        self._keyboard = keyboard_layer(ctx)
        width, height, self._keys = core.layout(formula=self._keyboard is not None)
        self.scale = core.fit_scale(core.ring_inner(vr_menus_core), width, height)
        self.panel = vp.Panel("number pad", width * self.scale, height * self.scale, ctx.room.left,  # no-tr
                              px_per_m=PX_PER_M / self.scale)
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
    def _paint(self):
        text = field_text(self.field) if self.field is not None else ""
        look = text
        lit = {label: (label == self.lit, label == self.down) for label in (self.lit, self.down) if label is not None}
        if (look, lit) == self._painted:
            return
        places = None
        if self._painted is not None and self._painted[0] == look:  # only the keys that light up or go out
            changed = {label for label, _on in set(lit.items()) ^ set(self._painted[1].items())}
            places = [_key_box(rect).adjusted(-2, -2, 2, 2) for label, rect in self._keys if label in changed]
        self._painted = (look, lit)
        self.panel.paint(lambda painter, w, h: self._draw(painter, w, h, text), places)

    def _draw(self, painter, w, h, text):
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
        painter.setPen(_colour("display_text"))
        shown = painter.fontMetrics().elidedText(text, QtCore.Qt.ElideLeft, int(dw - 16))
        painter.drawText(QtCore.QRectF(dx + 8, dy, dw - 16, dh), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignRight, shown)
        for label, (x, y, kw, kh) in self._keys:
            rect = _key_box((x, y, kw, kh))
            if not wanted(rect.adjusted(-2, -2, 2, 2)):
                continue
            if label == core.ENTER:
                colour = "equals"
            elif label == core.FORMULA:
                colour = "op"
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
            key_font.setPixelSize(int(kh * s * (0.34 if len(label) > 1 else 0.5)))
            key_font.setBold(label in (core.ENTER, core.NEXT))
            painter.setFont(fitting(key_font, label, rect.width() - 4))
            painter.setPen(_colour("text"))
            painter.drawText(rect, QtCore.Qt.AlignCenter, label)

    # -- the laser on the pad ----------------------------------------------------------------------
    def _key_at(self, x, y):
        return core.key_at(self._keys, x / PX_PER_M, y / PX_PER_M)

    def _hover(self, x, y):
        try:
            self.lit = self._key_at(x, y)
            if self.panel is not None:
                self._paint()
        except Exception as exc:
            vp._warn_once("number pad hover", exc)  # no-tr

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
            if self.field is None or not vp.alive(self.field) or (
                    self.mode == "view" and self.typing.fresh and label not in core.VIEW_FIRST_KEYS):
                # (no field this moment; or on the 3D view a unit, a bracket, ⌫ first: the
                # view would take them as its own keys)
                self._paint()
                return
            if label == core.FORMULA:
                self._to_keyboard()
                return
            actions = self.typing.press(label, field_text(self.field))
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
            vp._warn_once("number pad key", exc)  # no-tr

    def _release(self, button, x, y):
        self.down = None

    def _to_keyboard(self):
        """The "= abc" key: "=" when it is the first key, then the VR keyboard takes the field
        (see the module's text) and the pad steps aside until the field is clicked again."""
        keyboard, field = self._keyboard, self.field
        if keyboard is None or field is None:
            return
        if self.mode == "view" and not field.isReadOnly():
            # Extrude's box beside its arrow takes keys itself once it has the keyboard (as when
            # clicked on the desktop: the 3D view would take letters as its own keys)
            self.target, self.mode = field, "field"
            vp.call_later(lambda f=field: _take_focus(f))
        actions = self.typing.press(core.FORMULA, field_text(field))
        if self.mode == "view":
            actions = [a for a in actions if a[0] not in ("select_all", "end", "caret")]
        self.send([a for a in actions if a[0] != core.TO_KEYBOARD])
        try:
            keyboard.take(field, self.target)
        except Exception as exc:
            vp._warn_once("number pad: the keyboard", exc)  # no-tr
            return
        self.done = field  # (until the field is clicked again: the keyboard has it)
        self.done_serial = vp.STATE.get("press_serial", 0)
        self.sticky = False
        self.typing.reset()
        self.field = None
        self._hide()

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
                onward = _next_value(field)
                if onward is None:
                    self._key(target, QtCore.Qt.Key_Tab, "\t")
                else:
                    vp.call_later(lambda f=onward: _go_to(f))

    @staticmethod
    def _key(target, key, text, modifiers=QtCore.Qt.NoModifier):
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            send_key(target, QtGui.QKeyEvent(kind, key, modifiers, text))

    def close(self):
        self._closed = True
        try:
            if self.panel is not None:
                self.panel.destroy()
        except Exception as exc:
            vp._warn_once("closing the number pad", exc)  # no-tr
        self.panel = None
        self.field = self.target = self.held = None


def layer(ctx):
    """The keypad layer for the VR app (vr_view loads it by name)."""
    return Layer(ctx)
