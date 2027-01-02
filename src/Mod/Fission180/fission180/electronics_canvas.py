# SPDX-License-Identifier: LGPL-2.1-or-later
"""The drawing surface that the schematic, the 2D board and the library editor share (feature-outline.md 7.28).

A **Canvas** shows a Scene (electronics_draw.py) and hands what a person does to a **Tool**, in nanometres:

    canvas = Canvas(scene, grid=Grid(...))
    canvas.start(MyTool(canvas))        the tool takes the pointer until canvas.stop() or Esc; without one: SelectTool
    canvas.changed(scene)               after an edit (the scene's own set_items / replace, or a new Scene)
    canvas.choose(keys)                 the selection; the signal `chosen` tells of every change

What it does itself: middle-drag (with or without Shift) and two fingers move the picture, the wheel zooms at the pointer (Preferences >
General > Reverse zoom direction counts), F6 or double middle click fit, the grid, snapping (Alt: the finer grid), the read-out,
picking (a second click on the same spot takes what lies under it), windows (left to right: what is wholly inside, right to left: what is
touched), Ctrl / Shift add and take away. The picture is painted once and moved about; what moves is painted over it, so
ten thousand items follow the pointer.

A tool is fed the place as it is, not snapped: `self.snap(x, y)` puts it on the grid. Tests drive one with
canvas.press / move / release / click / drag / key: the same way in as the mouse, without a pixel or a clock."""

import sys
import time

from . import electronics_draw as draw
from . import mirror, touch_core, touchpad_core, warn
from .compat import QtCore, QtGui, QtWidgets, Signal
from .ecad import units
from .ecad.model import Fact
from .ecad.store import unswept
from .i18n import tr

Scene, Layer, Item, Grid, View, Palette = draw.Scene, draw.Layer, draw.Item, draw.Grid, draw.View, draw.Palette

REACH = 6  # pixels: how near to a thing a click may be
FINGER = 16  # ... a finger
SLIP = 4  # pixels the pointer may move in a click
SLOW_PICTURE = 0.030  # seconds: a picture that takes longer is moved while the view moves and painted once it rests
CTRL, SHIFT, ALT = "ctrl", "shift", "alt"
_ALL = []  # every canvas there is (weak: _alive)


def _alive(widget):
    from . import layout_items

    try:
        return widget is not None and layout_items._shiboken().isValid(widget)
    except ImportError:
        try:
            widget.objectName()
            return True
        except RuntimeError:
            return False


def canvases():
    _ALL[:] = [one for one in _ALL if _alive(one)]
    return list(_ALL)


def theme_changed():
    """theme.py: the look was switched."""
    for one in canvases():
        one.new_look()


def _guard(what):
    """No exception leaves an event handler."""

    def around(fn):
        def run(self, *args):
            try:
                with unswept():
                    return fn(self, *args)
            except RuntimeError as exc:
                if _alive(self):  # (else: closed under the event)
                    warn("electronics, %s: %s" % (what, exc))
            except Exception as exc:
                import traceback

                warn("electronics, %s: %s\n%s" % (what, exc, traceback.format_exc()))

        run.__name__ = fn.__name__
        return run

    return around


def mods_of(event):
    held, out = event.modifiers(), set()
    for flag, name in ((QtCore.Qt.ControlModifier, CTRL), (QtCore.Qt.ShiftModifier, SHIFT), (QtCore.Qt.AltModifier, ALT)):
        if held & flag:
            out.add(name)
    return frozenset(out)


_KEYS = {
    QtCore.Qt.Key_Escape: "Esc", QtCore.Qt.Key_Return: "Enter", QtCore.Qt.Key_Enter: "Enter", QtCore.Qt.Key_Space: "Space",
    QtCore.Qt.Key_Delete: "Del", QtCore.Qt.Key_Backspace: "Backspace", QtCore.Qt.Key_Tab: "Tab", QtCore.Qt.Key_Left: "Left",
    QtCore.Qt.Key_Right: "Right", QtCore.Qt.Key_Up: "Up", QtCore.Qt.Key_Down: "Down", QtCore.Qt.Key_PageUp: "PgUp",
    QtCore.Qt.Key_PageDown: "PgDown", QtCore.Qt.Key_Home: "Home", QtCore.Qt.Key_Plus: "+", QtCore.Qt.Key_Minus: "-",
}


def key_name(event):
    """ "R", "Esc", "F6", "Ctrl+Shift+C": how the keys of a Canvas and a Tool are written."""
    code = event.key()
    name = _KEYS.get(code)
    if name is None:
        if QtCore.Qt.Key_F1 <= code <= QtCore.Qt.Key_F12:
            name = "F%d" % (code - QtCore.Qt.Key_F1 + 1)
        elif 0x20 < code < 0x7F:
            name = chr(code)
        else:
            return ""
    held = mods_of(event)
    return "".join(text for flag, text in ((CTRL, "Ctrl+"), (ALT, "Alt+"), (SHIFT, "Shift+")) if flag in held) + name


# ------------------------------------------------------------------------------------------------- tools
class Tool:
    """What the pointer does. Every method may be left out; places are in nm, not snapped; `mods`: a set of "ctrl",
    "shift", "alt". A tool changes the design only through its editor, inside electronics.edit()."""

    name = ""
    hint = ""  # what to do next, in the line under the picture (self.say changes it)
    cursor = QtCore.Qt.CrossCursor
    command = ""  # the ribbon's command whose picture stands beside the crosshair (Measure: the ruler)
    keys = ()  # key names this tool takes before the program's shortcuts do ("Space", "R")

    def __init__(self, canvas):
        self.canvas = canvas

    def start(self):
        """It has the pointer now."""

    def press(self, x, y, mods=frozenset()):
        """The left button goes down."""

    def move(self, x, y, mods=frozenset()):
        """The pointer moved, button down or not (`self.canvas.held`)."""

    def release(self, x, y, mods=frozenset()):
        """The left button goes up."""

    def double(self, x, y, mods=frozenset()):
        """The second press of a double click (press and release came before it)."""

    def right(self, x, y, mods=frozenset()):
        """A right click: True: taken; else the menu opens."""
        return False

    def middle(self, x, y, mods=frozenset()):
        """A middle click that moved nothing: True: taken."""
        return False

    def key(self, name, mods=frozenset()):
        """A key ("R", "Space", "Ctrl+Z"): True: taken."""
        return False

    def cancel(self):
        """Esc: True: something half done was given up and the tool goes on; False: it ends."""
        return False

    def half_done(self):
        """Ctrl+Z would take back something of the tool's own (key("Ctrl+Z") does it)."""
        return False

    def stop(self):
        """It loses the pointer (Esc, another tool, the window closing): nothing half done may stay."""

    def redraw(self):
        """The design changed under it (an undo, the other editor): drop what is gone."""

    def paint(self, painter, view, palette):
        """Over the picture; the painter is in nm (1 / view.scale is a pixel). See electronics_draw.paint_items."""

    # -- helpers
    def snap(self, x, y, mods=frozenset()):
        return self.canvas.grid.put(x, y, ALT in mods)

    def say(self, text):
        self.hint = text
        self.canvas.hint_changed.emit(text)

    def update(self):
        self.canvas.update()


# (Canvas.make_way) the pages' actions that leave the tool in hand, and those that turn what it holds
BESIDE = {"show_errors", "show_info", "show_layers", "display_layers", "show_by_name", "show_find", "info", "grid_settings", "turn_over"}
TURNS = {"rotate", "mirror", "turn_chosen", "flip_chosen"}


class SelectTool(Tool):
    """No tool: choose, and drag what is chosen (canvas.drag_tool gives the tool that moves it)."""

    name = tr("Select")
    cursor = QtCore.Qt.ArrowCursor

    def __init__(self, canvas):
        super().__init__(canvas)
        self.down = None  # (x, y, key under it or None, mods)
        self.box = None  # the window being drawn: (x1, y1, x2, y2)
        self.last = None  # (x, y, keys there, number of the one taken): the next click there takes the next

    def press(self, x, y, mods=frozenset()):
        canvas = self.canvas
        found = canvas.pick(x, y)
        chosen = next((key for key in found if key in canvas.selection), None)
        self.down = (x, y, chosen or (found[0] if found else None), mods)
        self.box = None

    def move(self, x, y, mods=frozenset()):
        canvas = self.canvas
        if self.down is None:
            canvas.hover(canvas.pick(x, y))
            return
        x0, y0, key, held = self.down
        if self.box is None and canvas.pixels(x - x0, y - y0) <= canvas.slip:
            return
        if key is not None and self.box is None and not held & {CTRL, SHIFT}:
            keys = list(canvas.selection) if key in canvas.selection else [key]
            tool = canvas.drag_tool(keys, x0, y0) if canvas.drag_tool else None
            self.down = None
            if tool is not None:
                if keys != list(canvas.selection):
                    canvas.choose(keys)
                canvas.start(tool, over=True)
                tool.press(x0, y0, mods)
                tool.move(x, y, mods)
            return
        self.box = (x0, y0, x, y)
        canvas.update()

    def release(self, x, y, mods=frozenset()):
        canvas = self.canvas
        if self.down is None:
            return
        x0, y0, _key, held = self.down
        self.down, box, self.box = None, self.box, None
        if box is not None:
            whole = (min(x0, x), min(y0, y), max(x0, x), max(y0, y))
            keys = canvas.scene.inside(whole, crossing=x < x0, only=canvas.may_pick)
            canvas.choose(self._with(keys, held, False))
            canvas.update()
            return
        found = canvas.pick(x, y)
        if not found:
            self.last = None
            if not held & {CTRL, SHIFT}:
                canvas.choose([])
            return
        number = 0
        if self.last and canvas.pixels(x - self.last[0], y - self.last[1]) <= canvas.slip and self.last[2] == found and not held:
            number = (self.last[3] + 1) % len(found) if len(found) > 1 else 0
        self.last = (x, y, found, number)
        canvas.choose(self._with([found[number]], held, True))

    def _with(self, keys, held, single):
        before = list(self.canvas.selection)
        if CTRL in held or (SHIFT in held and single):
            return [k for k in before if k not in keys] + [k for k in keys if k not in before]
        if SHIFT in held:
            return before + [k for k in keys if k not in before]
        return keys

    def double(self, x, y, mods=frozenset()):
        found = self.canvas.pick(x, y)
        if found:
            self.down = self.last = None
            self.canvas.opened.emit(found[0])

    def cancel(self):
        if self.down is not None or self.box is not None:
            self.down = self.box = None
            self.canvas.update()
            return True
        if self.canvas.selection:
            self.canvas.choose([])
            return True
        return False

    def stop(self):
        self.down = self.box = None

    def redraw(self):
        self.last = None

    def paint(self, painter, view, palette):
        if self.box is not None:
            x0, y0, x1, y1 = self.box
            role = "crossing" if x1 < x0 else "window"
            pen = QtGui.QPen(palette.colour(role), 1 / view.scale, QtCore.Qt.DashLine if x1 < x0 else QtCore.Qt.SolidLine)
            painter.setPen(pen)
            painter.setBrush(palette.colour(role, 0.14))
            painter.drawRect(QtCore.QRectF(QtCore.QPointF(min(x0, x1), min(y0, y1)), QtCore.QPointF(max(x0, x1), max(y0, y1))))
            painter.setBrush(QtCore.Qt.NoBrush)


# ------------------------------------------------------------------------------------------------- typing in place
class InlineBox(QtWidgets.QLineEdit):
    """A small box on the picture: Enter (or a click elsewhere) takes the text, Esc leaves it. `commit(text)` returns None,
    or a sentence saying why not: then the box stays, red, with the sentence under it."""

    def __init__(self, canvas, x, y, text, commit, cancel=None, width=120, hint=""):
        super().__init__(str(text), canvas)
        self.setObjectName("Fission180ElecInline")
        self._canvas, self._place, self._commit, self._cancel, self._done = canvas, (x, y), commit, cancel, False
        self.setPlaceholderText(hint)
        self.setToolTip(hint)
        self._wide = width
        self.setAlignment(QtCore.Qt.AlignLeft)
        self.setFrame(True)
        self.follow()
        self.show()
        self.selectAll()
        self.setFocus(QtCore.Qt.OtherFocusReason)
        self.textEdited.connect(lambda *_: self._mark(""))

    def follow(self):
        """It stays at its place while the picture moves."""
        px, py = self._canvas.view.to_px(*self._place)
        high = self.sizeHint().height()
        area = self._canvas.rect()
        self.setGeometry(
            int(max(2, min(px + 8, area.width() - self._wide - 2))), int(max(2, min(py - high / 2, area.height() - high - 2))), self._wide, high
        )

    def _mark(self, why):
        self.setProperty("wrong", bool(why))
        self.setStyleSheet("QLineEdit { border: 1px solid #ef6f6c; }" if why else "")
        self.setToolTip(why or self.placeholderText())
        if why:
            self._canvas.tell(why)

    def take(self):
        """Enter."""
        if self._done:
            return
        self._done = True  # (a dialog of commit()'s takes the focus: focusOutEvent must not take it twice)
        why = self._commit(self.text())
        if why:
            self._done = False
            self._mark(str(why))
            self.setFocus()
            self.selectAll()
            return
        self._close()

    def leave(self):
        """Esc."""
        if not self._done:
            self._done = True
            if self._cancel:
                self._cancel()
            self._close()

    def _close(self):
        canvas = self._canvas
        if canvas.box is self:
            canvas.box = None
        self.hide()
        self.deleteLater()
        canvas.setFocus()

    @_guard("typing")
    def keyPressEvent(self, event):
        if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            self.take()
        elif event.key() == QtCore.Qt.Key_Escape:
            self.leave()
        else:
            QtWidgets.QLineEdit.keyPressEvent(self, event)
            return
        event.accept()

    def event(self, event):
        try:
            if event.type() == QtCore.QEvent.ShortcutOverride:
                event.accept()  # (no letter typed here is a command)
                return True
        except Exception:
            pass
        return super().event(event)

    @_guard("typing")
    def focusOutEvent(self, event):
        QtWidgets.QLineEdit.focusOutEvent(self, event)
        if not self._done and event.reason() == QtCore.Qt.MouseFocusReason:
            self.take()


# ------------------------------------------------------------------------------------------------- the surface
class Canvas(QtWidgets.QWidget):
    chosen = Signal(list)  # the selection changed: its keys
    hovered = Signal(object)  # the key under the pointer, or None
    opened = Signal(object)  # a double click on a key
    moved = Signal(float, float)  # the pointer (nm), snapped when a tool runs
    left = Signal()  # the pointer left the picture
    hint_changed = Signal(object)  # (a str; as an object: it keeps its translation)
    tool_changed = Signal(object)
    told = Signal(object)  # a refusal or a remark, in words; a Fact (ecad/model.py) when nothing needs looking at

    def __init__(self, scene=None, parent=None, grid=None, look=None):
        super().__init__(parent)
        mirror.keep(self)  # (a drawing)
        self.setObjectName("Fission180ElecCanvas")
        self.scene = scene or Scene()
        self.grid = grid or Grid()
        self.closest = 6e-5  # go_to does not go closer (pixels for a nm)
        self.fit_opening = False  # Fit shows that box first, and everything when it is shown already
        self.opening = None  # a function: the box it opens with (None: everything)
        self.look = look  # None: the program's
        self.palette_ = Palette(look)
        self.view = View()
        self.selection = []  # keys, in the order they were chosen
        self.under = None  # the key under the pointer
        self.lit = ()  # keys lit up besides (a net, cross-probe): (key, role) or key
        self.lifted = frozenset()  # keys left out of the picture (a tool is moving them and paints them itself)
        self.held = False  # the left button is down
        self.at = None  # the pointer (nm), None: outside
        self.box = None  # the InlineBox that is open
        self.slip = SLIP
        self.reach = REACH
        self.sharp = 1.0  # VR (vr_home): its picture this much finer than the window's, for a screen made big
        self.crosshair = True  # while a tool runs
        self.may_pick = None  # a function of a key: the Selection Filter
        self.drag_tool = None  # (keys, x, y) -> the Tool that moves them, or None
        self.menu = None  # (x, y, keys there) -> [(text, function or None[, enabled or why not[, ticked]])]; None: a line
        self.on_key = None  # (name) -> True: taken: the editor's own keys, those named in `keys`
        self.keys = set()  # key names that belong to the editor while the picture has the keyboard
        self.over_alpha = None  # how solid what is chosen or under the pointer is painted over the picture (None: wholly)
        self.overlays = []  # functions (painter, view, palette) that paint over the picture, under the tool (airwires, marks)
        self._fit_wanted = True
        self._picture = None  # (image, view, stamp, size, lifted, palette)
        self._slow = 0.0  # seconds the last picture took
        self._pan = None  # (px, py, moved?)
        self._stream = touchpad_core.Stream()
        self._fingers = touch_core.Tracker()
        self._finger_drag = False
        self._press_seen = None
        self._resting = QtCore.QTimer(self)
        self._resting.setSingleShot(True)
        self._resting.setInterval(70)
        self._resting.timeout.connect(self._rested)
        self._long = QtCore.QTimer(self)
        self._long.setInterval(80)
        self._long.timeout.connect(self._finger_tick)
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.setAttribute(QtCore.Qt.WA_OpaquePaintEvent)
        self.setAttribute(QtCore.Qt.WA_AcceptTouchEvents)
        self.setMinimumSize(80, 60)
        self.idle = SelectTool(self)
        self._tools = [self.idle]
        self.setCursor(self.idle.cursor)
        _ALL.append(self)

    # -- tools ---------------------------------------------------------------------------------------------
    @property
    def tool(self):
        return self._tools[-1]

    def start(self, tool, over=False):
        """`tool` takes the pointer. `over`: the one that has it now comes back after it (a drag)."""
        if not over:
            while len(self._tools) > 1:
                self._tools.pop().stop()
            self.idle.stop()
        self._tools.append(tool)
        self.hover([])
        self._tool_now()
        tool.start()
        return tool

    def make_way(self, action=""):
        """A command of the ribbon starts (`action`: what it calls on its page): the tool in hand ends, as in every
        other workspace. What only looks goes beside it, and Rotate and Mirror turn what hangs on the pointer.
        (Until 2027-01-01 only a command that is itself a tool ended the one in hand: Delete, Align or Copper Pour left
        Ripup in hand, and the next click ripped up a wire.)"""
        if action in BESIDE or action in TURNS and any(getattr(self.tool, way, None) for way in ("_turn", "_flip", "_over")):
            return
        while len(self._tools) > 1:
            self.stop()

    def stop(self, tool=None):
        """The tool in hand (or `tool`, if it still is) ends."""
        if len(self._tools) < 2 or (tool is not None and self.tool is not tool):
            return
        self._tools.pop().stop()
        self.lift(())
        self._tool_now()

    def _pointer(self):
        """The tool's pointer, with its picture where it has one."""
        tool = self.tool
        if not tool.command:
            return tool.cursor
        from . import sketch_cursor

        return sketch_cursor.cursor_for(tool.command, self, colour=self.palette_.colour("cursor"))

    def _tool_now(self):
        self.setCursor(self._pointer())
        self.tool_changed.emit(self.tool)
        self.hint_changed.emit(self.tool.hint)
        self.update()

    def cancel(self):
        """Esc: what is half done, then the tool, then the selection."""
        if self.box is not None:
            self.box.leave()
        elif not self.tool.cancel():
            self.stop()
        self.update()

    # -- the scene -----------------------------------------------------------------------------------------
    def changed(self, scene=None):
        """The design changed: `scene` (or the same one with new items)."""
        if scene is not None:
            self.scene = scene
        gone = [key for key in self.selection if not self.scene.has(key)]
        if self.under is not None and not self.scene.has(self.under):
            self.under = None
        for tool in list(self._tools):
            tool.redraw()
        if gone:
            self.choose([key for key in self.selection if key not in gone])
        self.update()

    def lift(self, keys):
        """These are not in the picture for now."""
        keys = frozenset(keys)
        if keys != self.lifted:
            self.lifted = keys
            self.update()

    def choose(self, keys, quiet=False):
        keys = [key for n, key in enumerate(keys) if key not in keys[:n]] if len(keys) < 200 else list(dict.fromkeys(keys))
        if keys == self.selection:
            return
        self.selection = keys
        self.update()
        if not quiet:
            self.chosen.emit(list(keys))

    def light(self, keys):
        """Lit up besides the selection: keys, or (key, role) in a colour of its own."""
        keys = tuple(keys)
        if keys != self.lit:
            self.lit = keys
            self.update()

    def pick(self, x, y, only=None):
        may = self.may_pick
        if only and may:
            first = only

            def only(key):
                return may(key) and first(key)

        return self.scene.pick(x, y, self.reach / self.view.scale, only or may)

    def hover(self, found):
        key = found[0] if found else None
        if key != self.under:
            self.under = key
            self.update()
            self.hovered.emit(key)

    def pixels(self, dx, dy):
        """A distance in nm as pixels on the screen."""
        return (dx * dx + dy * dy) ** 0.5 * self.view.scale

    def tell(self, text):
        """Words for the person: the line under the picture shows them."""
        self.told.emit(text)

    def ask(self, x, y, text, commit, cancel=None, width=120, hint=""):
        """A box to type in at (x, y). See InlineBox."""
        if self.box is not None:
            self.box.leave()
        self.box = InlineBox(self, x, y, text, commit, cancel, width, hint)
        return self.box

    # -- the view ------------------------------------------------------------------------------------------
    def fit(self, box=None, margin=24):
        """Everything (or `box`) as big as it goes. With `fit_opening`: what it opens with first, everything the second time."""
        if box is None and self.fit_opening and self.opening is not None:
            box = self.opening()
            if box is not None and View.around(box, self.width(), self.height(), margin, self.view.flip) == self.view:
                box = None
        box = box or self.scene.bounds()
        self._fit_wanted = not self.isVisible() or self.width() < 90
        if box is not None:
            self.set_view(View.around(box, self.width(), self.height(), margin, self.view.flip))

    def fit_first(self):
        """How it opens, and follows the window's size until the person moves the picture: `opening()` gives the box."""
        self.fit(self.opening() if self.opening is not None else None)
        self._fit_wanted = True

    def go_to(self, box, part=0.35):
        """`box` in the middle; zoomed only when it would be hard to see or does not fit."""
        if box is None:
            return
        self._fit_wanted = False
        fitted = View.around(box, self.width() * part, self.height() * part, 0).scale
        scale = min(max(self.view.scale, min(fitted, self.closest)), max(fitted / part * 0.8, View.SMALLEST))
        x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        half = -self.width() / 2 if self.view.flip else self.width() / 2
        self.set_view(View(scale, x - half / scale, y - self.height() / 2 / scale, self.view.flip))

    def set_view(self, view):
        if view != self.view:
            self.view = view
            if self.box is not None:
                self.box.follow()
            self.update()

    def zoom(self, factor, px=None, py=None):
        px, py = self.width() / 2 if px is None else px, self.height() / 2 if py is None else py
        self._fit_wanted = False
        self.set_view(self.view.zoomed(px, py, factor))

    def turn_over(self, flip=None):
        """Seen from behind (a board from below), or from the front again; None: the other way. The middle stays."""
        if flip is None or flip != self.view.flip:
            self.set_view(self.view.turned(self.width()))

    def pan(self, dx, dy):
        """The picture moves by pixels."""
        self._fit_wanted = False
        self.set_view(self.view.panned(dx, dy))

    def new_look(self):
        self.palette_ = Palette(self.look)
        self._picture = None
        self.update()

    # -- painting ------------------------------------------------------------------------------------------
    def _fine(self):
        """The picture's pixels for one of the window's."""
        return max(self.devicePixelRatioF(), self.sharp)

    def _state(self):
        return self.scene, self.scene.stamp, self.size(), self.lifted, self.palette_, self._fine(), vars(self.grid).copy()

    def _paint_picture(self):
        began = time.perf_counter()
        width, height = self.width(), self.height()
        image = draw.new_image(width, height, self.palette_.colour(self.scene.paper), self._fine())
        painter = QtGui.QPainter(image)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            draw.paint_scene(painter, self.scene, self.view, width, height, self.palette_, self.lifted, self.grid)
        finally:
            painter.end()
        self._slow = time.perf_counter() - began
        self._picture = (image, self.view.copy(), self._state())

    def _rested(self):
        if _alive(self):
            self._picture = self._picture and (self._picture[0], None, None)
            self.update()

    def _put_picture(self, painter):
        """The picture for the view as it is: painted anew, or the last one moved over while it takes too long."""
        old = self._picture
        if old is None or old[2] is None or old[2] != self._state():
            self._paint_picture()
        elif old[1] != self.view:
            if self._slow <= SLOW_PICTURE:
                self._paint_picture()
            elif not self._shift_picture():
                self._resting.start()
                was = old[1]
                k = self.view.scale / was.scale
                x, y = self.view.to_px(was.x0, was.y0)
                painter.fillRect(self.rect(), self.palette_.colour(self.scene.paper))
                painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, k < 1)
                painter.drawImage(QtCore.QRectF(x, y, self.width() * k, self.height() * k), old[0])
                return
        painter.drawImage(0, 0, self._picture[0])

    def _shift_picture(self):
        """The view only moved: the picture is pushed along and just the uncovered edges are painted. False: it cannot be."""
        image, was, state = self._picture
        width, height, ratio = self.width(), self.height(), self._fine()
        if was.scale != self.view.scale or was.flip != self.view.flip:
            return False
        dx, dy = (was.x0 - self.view.x0) * was.across * ratio, (was.y0 - self.view.y0) * was.scale * ratio
        nx, ny = round(dx), round(dy)
        if max(abs(dx - nx), abs(dy - ny)) > 0.02 or abs(nx) > width * ratio / 2 or abs(ny) > height * ratio / 2:
            return False
        fresh = draw.new_image(width, height, self.palette_.colour(self.scene.paper), ratio)
        painter = QtGui.QPainter(fresh)
        try:
            painter.drawImage(QtCore.QPointF(nx / ratio, ny / ratio), image)
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            nx, ny = nx / ratio, ny / ratio
            for x, y, w, h in (
                (0 if nx > 0 else width + nx, 0, abs(nx), height),
                (0, 0 if ny > 0 else height + ny, width, abs(ny)),
            ):
                if w and h:
                    part = draw.new_image(w, h, self.palette_.colour(self.scene.paper), ratio)
                    inner = QtGui.QPainter(part)
                    inner.setRenderHint(QtGui.QPainter.Antialiasing)
                    view = View(self.view.scale, *self.view.to_nm(x, y), self.view.flip)
                    draw.paint_scene(inner, self.scene, view, w, h, self.palette_, self.lifted, self.grid)
                    inner.end()
                    painter.drawImage(QtCore.QPointF(x, y), part)
        finally:
            painter.end()
        self._picture = (fresh, self.view.copy(), state)
        return True

    @_guard("painting")
    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        try:
            self._put_picture(painter)
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            self._paint_over(painter, self.view, self.palette_)
        finally:
            painter.end()

    def _paint_over(self, painter, view, palette):
        painter.save()
        painter.setTransform(view.transform(), True)
        scene, lifted = self.scene, self.lifted
        shown = {layer.name for layer in scene.layers if layer.visible}

        def seen(key):
            """Its items on the layers that show."""
            return [item for item in scene.lit(key) if item.layer in shown]

        for overlay in self.overlays:
            painter.save()
            overlay(painter, view, palette)
            painter.restore()
        for one in self.lit:
            key, role = one if isinstance(one, tuple) and len(one) == 2 and one[1] in palette.roles else (one, "probe")
            draw.paint_items(painter, seen(key), palette, view.scale, role, 2.0)
        for key in self.selection:
            if key not in lifted:
                draw.paint_items(painter, seen(key), palette, view.scale, "select", 1.5, self.over_alpha)
        if self.under is not None and self.under not in self.selection and self.under not in lifted:
            draw.paint_items(painter, seen(self.under), palette, view.scale, "hover", 1.0, self.over_alpha)
        self.tool.paint(painter, view, palette)
        painter.restore()
        if self.crosshair and self.at is not None and self.tool is not self.idle and self.tool.cursor == QtCore.Qt.CrossCursor:
            px, py = view.to_px(*self.grid.put(*self.at, fine=ALT in self._mods_now()))
            painter.setPen(QtGui.QPen(palette.colour("cursor", 0.35), 1))
            painter.drawLine(QtCore.QPointF(px, 0), QtCore.QPointF(px, self.height()))
            painter.drawLine(QtCore.QPointF(0, py), QtCore.QPointF(self.width(), py))

    @staticmethod
    def _mods_now():
        return {ALT} if QtWidgets.QApplication.keyboardModifiers() & QtCore.Qt.AltModifier else set()

    def render_image(self, width=None, height=None, box=None, overlay=True, fit=False):
        """What the window shows as a QImage, also when it was never on a screen. `fit` or a `box`: that part."""
        width, height = width or self.width(), height or self.height()
        if box is None and not fit and (width, height) != (self.width(), self.height()):
            box = self.view.box(self.width(), self.height())
        view = View.around(box or self.scene.bounds() or (0, 0, 100e6, 70e6), width, height, flip=self.view.flip) if fit or box else self.view
        image = draw.new_image(width, height, self.palette_.colour(self.scene.paper))
        painter = QtGui.QPainter(image)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            draw.paint_scene(painter, self.scene, view, width, height, self.palette_, self.lifted, self.grid)
            if overlay:
                self._paint_over(painter, view, self.palette_)
        finally:
            painter.end()
        return image

    @_guard("size")
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._fit_wanted:
            self.fit_first()
        if self.box is not None:
            self.box.follow()

    # -- the ways in, in nm: the mouse, a finger and a test ------------------------------------------------
    def _placed(self, x, y, mods):
        self.at = (x, y)
        place = (x, y) if self.tool is self.idle else self.grid.put(x, y, ALT in mods)
        self.moved.emit(*place)

    def press(self, x, y, mods=frozenset()):
        self.held = True
        self._placed(x, y, mods)
        self.tool.press(x, y, frozenset(mods))
        self.update()

    def move(self, x, y, mods=frozenset()):
        self._placed(x, y, mods)
        self.tool.move(x, y, frozenset(mods))
        if self.tool is not self.idle:
            self.update()

    def release(self, x, y, mods=frozenset()):
        self.held = False
        self._placed(x, y, mods)
        self.tool.release(x, y, frozenset(mods))
        self.update()

    def click(self, x, y, mods=frozenset()):
        self.move(x, y, mods)
        self.press(x, y, mods)
        self.release(x, y, mods)

    def double_click(self, x, y, mods=frozenset()):
        self.click(x, y, mods)
        self.tool.double(x, y, frozenset(mods))
        self.update()

    def drag(self, x1, y1, x2, y2, mods=frozenset(), steps=4):
        self.move(x1, y1, mods)
        self.press(x1, y1, mods)
        for n in range(1, steps + 1):
            self.move(x1 + (x2 - x1) * n / steps, y1 + (y2 - y1) * n / steps, mods)
        self.release(x2, y2, mods)

    def right_click(self, x, y, mods=frozenset(), menu=True):
        """True: the tool took it."""
        self._placed(x, y, mods)
        if self.tool.right(x, y, frozenset(mods)):
            self.update()
            return True
        if menu:
            self.open_menu(x, y)
        return False

    def key(self, name, mods=frozenset()):
        """A key by its name; True: something here took it."""
        if name == "Esc":
            busy = self.box is not None or self.tool is not self.idle or bool(self.selection) or self.idle.down is not None
            self.cancel()
            return busy
        if self.tool.key(name, mods):
            self.update()
            return True
        if name == "F6" or name == "Home":
            self.fit()
            return True
        if name in ("+", "Shift++", "-", "PgUp", "PgDown"):
            at = self.view.to_px(*self.at) if self.at else (None, None)
            self.zoom(1.25 if name in ("+", "Shift++", "PgUp") else 0.8, *at)
            return True
        if name in ("Ctrl+Left", "Ctrl+Right", "Shift+Left", "Shift+Right", "Shift+Up", "Shift+Down"):
            step = 60
            way = name.split("+")[1]
            self.pan({"Left": step, "Right": -step}.get(way, 0), {"Up": step, "Down": -step}.get(way, 0))
            return True
        if name in self.keys and self.on_key is not None:
            taken = self.on_key(name)
            self.update()
            return taken is not False
        return False

    # -- the menu ------------------------------------------------------------------------------------------
    def menu_entries(self, x, y):
        """What the menu at (x, y) offers (also for tests)."""
        found = self.pick(x, y)
        if self.tool is self.idle and found and not any(key in self.selection for key in found):
            self.choose([found[0]])
        entries = list(self.menu(x, y, found) if self.menu else ())
        if self.tool is not self.idle:
            entries = [(tr("Finish {tool}", tool=self.tool.name) if self.tool.name else tr("Finish"), self.stop)] + ([None] + entries if entries else [])
        entries += [None, (tr("Zoom to Fit\tF6"), self.fit)]
        while entries and entries[0] is None:
            entries.pop(0)
        return entries

    def open_menu(self, x, y):
        px, py = self.view.to_px(x, y)
        where = self.mapToGlobal(QtCore.QPoint(int(px), int(py)))
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180ElecMenu")
        menu.setToolTipsVisible(True)
        fill_menu(menu, self.menu_entries(x, y))
        menu.exec_(where) if hasattr(menu, "exec_") else menu.exec(where)
        menu.deleteLater()

    # -- Qt's events ---------------------------------------------------------------------------------------
    def _place(self, event):
        p = event.position()
        return self.view.to_nm(p.x(), p.y())

    @_guard("a press")
    def mousePressEvent(self, event):
        self.setFocus(QtCore.Qt.MouseFocusReason)
        x, y = self._place(event)
        button = event.button()
        if button == QtCore.Qt.LeftButton:
            self.press(x, y, mods_of(event))
        elif button == QtCore.Qt.MiddleButton:
            p = event.position()
            self._pan = [p.x(), p.y(), False]
            self.setCursor(QtCore.Qt.ClosedHandCursor)
        elif button == QtCore.Qt.RightButton:
            self._press_seen = (x, y)
        event.accept()

    @_guard("a move")
    def mouseMoveEvent(self, event):
        p = event.position()
        if self._pan is not None:
            dx, dy = p.x() - self._pan[0], p.y() - self._pan[1]
            if self._pan[2] or abs(dx) + abs(dy) > self.slip:
                self._pan[:] = [p.x(), p.y(), True]
                self.pan(dx, dy)
            return
        self.move(*self._place(event), mods_of(event))

    @_guard("a release")
    def mouseReleaseEvent(self, event):
        x, y = self._place(event)
        button = event.button()
        if button == QtCore.Qt.LeftButton:
            if self.held:
                self.release(x, y, mods_of(event))
        elif button == QtCore.Qt.MiddleButton and self._pan is not None:
            dragged, self._pan = self._pan[2], None
            self.setCursor(self._pointer())
            if not dragged and self.tool.middle(x, y, mods_of(event)):
                self.update()
        elif button == QtCore.Qt.RightButton and self._press_seen is not None:
            self._press_seen = None
            self.right_click(x, y, mods_of(event))
        event.accept()

    @_guard("a double click")  # no-tr
    def mouseDoubleClickEvent(self, event):
        x, y = self._place(event)
        if event.button() == QtCore.Qt.LeftButton:
            self.press(x, y, mods_of(event))
            self.held = False
            self.tool.release(x, y, mods_of(event))
            self.tool.double(x, y, mods_of(event))
            self.update()
        elif event.button() == QtCore.Qt.MiddleButton:
            self.fit()
        event.accept()

    @_guard("the pointer leaving")  # no-tr
    def leaveEvent(self, event):
        self.at = None
        self.hover([])
        self.left.emit()
        self.update()

    @_guard("the wheel")  # no-tr
    def wheelEvent(self, event):
        pixel, angle, p = event.pixelDelta(), event.angleDelta(), event.position()
        try:
            from . import touchpad_ui

            chosen, pad, phase = touchpad_ui.mode(), touchpad_ui._from_touchpad(event), touchpad_ui._phase(event)
            _step, usual = touchpad_ui._zoom_settings()
        except Exception:  # (no FreeCAD: a test of the canvas alone)
            chosen, pad, phase, usual = touchpad_core.DEFAULT_MODE, False, 0, True
        seen = touchpad_core.look(pad, phase, (pixel.x(), pixel.y()), (angle.x(), angle.y()))
        kind = self._stream.judge(seen, time.monotonic())
        held = mods_of(event)
        what = touchpad_core.action(chosen, seen, kind, ctrl=CTRL in held, buttons=event.buttons() != QtCore.Qt.NoButton)
        if what == touchpad_core.PAN:
            self.pan(*touchpad_core.pan_pixels((pixel.x(), pixel.y()), (angle.x(), angle.y()), sys.platform))
        elif what == touchpad_core.ZOOM:
            self.zoom(2.718281828 ** -touchpad_core.ctrl_wheel_log(angle.y(), 0.2), p.x(), p.y())
        elif angle.y() or angle.x():  # (Alt turns the wheel sideways)
            notches = max(-6.0, min(6.0, (angle.y() or angle.x()) / 120.0))
            self.zoom(1.2 ** (notches if usual else -notches), p.x(), p.y())
        event.accept()

    @_guard("a key")
    def keyPressEvent(self, event):
        name = key_name(event)
        if name and self.key(name, mods_of(event)):
            event.accept()
            return
        event.ignore()

    def wants(self, name):
        """Whether a key is ours while the picture has the keyboard (else it is a shortcut of the program's)."""
        if name == "Esc":
            return self.box is not None or self.tool is not self.idle or bool(self.selection)
        return name in self.keys or name in self.tool.keys or name in ("F6", "Home", "+", "-", "Shift++", "PgUp", "PgDown")

    def event(self, event):
        try:
            kind = event.type()
            if kind == QtCore.QEvent.ShortcutOverride and self.wants(key_name(event)):
                event.accept()
                return True
            if kind in (QtCore.QEvent.TouchBegin, QtCore.QEvent.TouchUpdate, QtCore.QEvent.TouchEnd, QtCore.QEvent.TouchCancel):
                return self._touch(event, kind)
            if kind == QtCore.QEvent.NativeGesture and event.gestureType() == QtCore.Qt.ZoomNativeGesture:
                p = event.position()
                self.zoom(2.718281828 ** -touchpad_core.pinch_log(event.value()), p.x(), p.y())
                return True
            if kind == QtCore.QEvent.ToolTip:
                p = event.pos()
                words = self.scene.tip(*self.view.to_nm(p.x(), p.y()), self.reach / self.view.scale)
                QtWidgets.QToolTip.showText(event.globalPos(), words, self)
                return True
            if kind == QtCore.QEvent.KeyPress and event.key() == QtCore.Qt.Key_Tab and "Tab" in self.tool.keys:
                self.keyPressEvent(event)
                return True
        except Exception as exc:
            warn("electronics, an event: %s" % exc)
        return super().event(event)

    # -- fingers -------------------------------------------------------------------------------------------
    def _touch(self, event, kind):
        """One finger on a chosen thing or with a tool: the mouse; else it moves the picture. Two: move and zoom. A tap clicks,
        a long press is a right click (touch_core.py)."""
        points = {}
        for one in event.points():
            if one.state() != QtCore.QEventPoint.State.Released:
                points[one.id()] = (one.position().x(), one.position().y())
        now = time.monotonic()
        if kind == QtCore.QEvent.TouchBegin:
            at = next(iter(points.values()), None)
            on = at is not None and any(key in self.selection for key in self._finger_pick(at))
            self._fingers.mouse_like = on or self.tool is not self.idle
            actions = self._fingers.begin(now, points)
            self._long.start()
        elif kind == QtCore.QEvent.TouchUpdate:
            actions = self._fingers.update(now, points)
        elif kind == QtCore.QEvent.TouchEnd:
            actions = self._fingers.end(now, points)
        else:
            actions = self._fingers.cancel(now)
        if kind in (QtCore.QEvent.TouchEnd, QtCore.QEvent.TouchCancel):
            self._long.stop()
        event.accept()
        self._finger_does(actions)
        return True

    def _finger_pick(self, at):
        before, self.reach = self.reach, FINGER
        try:
            return self.pick(*self.view.to_nm(*at))
        finally:
            self.reach = before

    def _finger_tick(self):
        try:
            actions = self._fingers.tick(time.monotonic())
            if actions:
                self._long.stop()
                self._finger_does(actions)
        except Exception as exc:
            warn("electronics, a finger: %s" % exc)

    def _finger_does(self, actions):
        before = self.reach, self.slip
        self.reach = FINGER
        try:
            for action in actions:
                what = action[0]
                if what in ("orbit", "pan"):
                    self.pan(action[1], action[2])
                elif what == "zoom":
                    self.zoom(2.718281828 ** action[1], *action[2])
                else:
                    x, y = self.view.to_nm(action[1], action[2])
                    {"click": self.click, "double_click": self.double_click, "right_click": self.right_click,
                     "press": self.press, "move": self.move, "release": self.release}[what](x, y)
        finally:
            self.reach, self.slip = before


def fill_menu(menu, entries):
    """[(text, function or a list of entries[, enabled or the reason why not[, ticked]])] into a QMenu; None: a line."""
    menu.setToolTipsVisible(True)  # (the reasons)
    for entry in entries:
        if entry is None:
            menu.addSeparator()
            continue
        text, run = entry[0], entry[1]
        if isinstance(run, (list, tuple)):
            fill_menu(menu.addMenu(text), run)
            continue
        action = menu.addAction(text)
        may = entry[2] if len(entry) > 2 else True
        if may is not True:
            action.setEnabled(False)
            if isinstance(may, str):
                action.setToolTip(may)
        if len(entry) > 3:
            action.setCheckable(True)
            action.setChecked(bool(entry[3]))
        if run is not None:
            action.triggered.connect(lambda _=False, run=run, text=text: _run_entry(text, run))
        else:
            action.setEnabled(False)


def _run_entry(text, run):
    try:
        run()
    except Exception as exc:
        warn("electronics, %s: %s" % (text, exc))


# ------------------------------------------------------------------------------------------------- the page round it
UNITS = {"mm": (units.MM, 3), "inch": (units.INCH, 4), "mil": (units.MIL, 1)}


def length_text(nm, unit="mm", named=True):
    """A length as it is shown: "1.27 mm", "0.05 in", "50 mil"."""
    size, digits = UNITS[unit]
    text = ("%.*f" % (digits, nm / size)).rstrip("0").rstrip(".") or "0"
    if text == "-0":
        text = "0"
    return text + ({"mm": " mm", "inch": " in", "mil": " mil"}[unit] if named else "")


def read_length(text, unit="mm"):
    """A length as typed, in nm: "1.27", "50 mil", "0.05in", "1,5 mm". ValueError with what is wrong."""
    from . import typed_number

    text = str(text).strip()
    low = text.lower()
    for ending, name in (("mils", "mil"), ("mil", "mil"), ("inch", "inch"), ("in", "inch"), ('"', "inch"), ("mm", "mm")):
        if low.endswith(ending):
            unit, text = name, text[: -len(ending)].strip()
            break
    if not text:
        raise ValueError(tr("Type a length, for example 1.27 mm or 50 mil."))
    return units.typed(typed_number.worked_out(text) * UNITS[unit][0] / units.MM)


def design_unit(doc):
    """"mm" or "inch": the design's."""
    try:
        from . import design_units

        return "inch" if design_units.design_is_inch(doc) else "mm"
    except Exception:
        return "mm"


class EditorPage(QtWidgets.QWidget):
    """What a tab holds: the canvas, panels to its right (add_panel), and under it a line with the pointer's place, the grid, what
    to do next and what an editor adds (`self.line.addWidget`)."""

    def __init__(self, canvas, parent=None, unit="mm", y_up=False, grids=None):
        super().__init__(parent)
        self.setObjectName("Fission180ElecPage")
        self.canvas, self.unit, self.y_up = canvas, unit, y_up
        self.zero = (0, 0)  # what the read-out counts from
        self.grids = grids or [("0.1 inch", 2_540_000, 1_270_000), ("50 mil", 1_270_000, 635_000), ("25 mil", 635_000, 127_000)]
        over = QtWidgets.QVBoxLayout(self)
        over.setContentsMargins(0, 0, 0, 0)
        over.setSpacing(0)
        self.split = QtWidgets.QSplitter(QtCore.Qt.Horizontal, self)
        self.split.setObjectName("Fission180ElecSplit")
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(canvas)
        self.panels = QtWidgets.QTabWidget(self.split)
        self.panels.setObjectName("Fission180ElecPanels")
        self.panels.setMinimumWidth(270)
        self.panels.setDocumentMode(True)
        self.panels.tabBar().setExpanding(False)
        self.panels.tabBar().setDrawBase(False)
        self.panels.tabBar().setUsesScrollButtons(False)
        self.split.addWidget(self.panels)
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 0)
        self.panels.hide()
        over.addWidget(self.split, 1)
        foot = QtWidgets.QWidget(self)
        foot.setObjectName("Fission180ElecFoot")
        self.foot = foot
        self.line = QtWidgets.QHBoxLayout(foot)
        self.line.setContentsMargins(8, 2, 8, 2)
        self.line.setSpacing(10)
        self.place = QtWidgets.QLabel("", foot)
        self.place.setObjectName("Fission180ElecPlace")
        self.place.setMinimumWidth(self.place.fontMetrics().horizontalAdvance("X -000.0000 in   Y -000.0000 in") + 8)  # no-tr
        self.grid_button = QtWidgets.QToolButton(foot)
        self.grid_button.setObjectName("Fission180ElecGrid")
        self.grid_button.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        self.grid_button.setFocusPolicy(QtCore.Qt.NoFocus)
        self.grid_menu = QtWidgets.QMenu(self.grid_button)
        self.grid_menu.aboutToShow.connect(self._grid_entries)
        self.grid_button.setMenu(self.grid_menu)
        self.words = QtWidgets.QLabel("", foot)
        self.words.setObjectName("Fission180ElecHint")
        self.words.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.line.addWidget(self.place)
        self.line.addWidget(self.grid_button)
        self.line.addWidget(self.words, 1)
        over.addWidget(foot)
        self._said = QtCore.QTimer(self)
        self._said.setSingleShot(True)
        self._said.setInterval(6000)
        self._said.timeout.connect(self._hint_back)
        canvas.moved.connect(self._moved)
        canvas.left.connect(lambda: self.place.setText(""))
        canvas.tool_changed.connect(self._new_tool)
        canvas.hint_changed.connect(self._hint)
        canvas.told.connect(self.tell)
        self._grid_said()
        self.style_()

    # -- the line under the picture
    def _moved(self, x, y):
        x, y = x - self.zero[0], y - self.zero[1]
        self.place.setText(
            "X %s   Y %s" % (length_text(x, self.unit, False), length_text(-y if self.y_up else y, self.unit))
        )

    def _new_tool(self, tool):
        """A new command says what it wants at once: what the last one said is over."""
        if tool is not self.canvas.idle and self._said.isActive():
            self._said.stop()
            self._hint_back()

    def _hint(self, text):
        if not self._said.isActive():
            self.words.setText(text)
            self.words.setToolTip(text)

    def _hint_back(self):
        try:
            self.words.setProperty("told", False)
            self.words.style().polish(self.words)
            self._hint(self.canvas.tool.hint)
        except RuntimeError:
            pass

    def tell(self, text):
        """A remark or a refusal: in the line for six seconds, and in the log. Orange, unless it is a Fact (ecad/model.py)."""
        from . import log

        log("electronics: %s" % text)
        self.words.setProperty("told", not isinstance(text, Fact))
        self.words.style().polish(self.words)
        self.words.setText(text)
        self.words.setToolTip(text)
        self._said.start()

    def _grid_said(self):
        grid = self.canvas.grid
        name = next((name for name, step, _f in self.grids if step == grid.step), length_text(grid.step, self.unit))
        said = tr("Grid: {size}", size=name)
        self.grid_button.setText(said)
        self.grid_button.setToolTip(said)  # (a narrow window cuts it off)

    def set_grid(self, step=None, fine=None, style=None, snap=None):
        grid = self.canvas.grid
        if step:
            grid.step = int(step)
            grid.fine = int(fine or step // 2)
        grid.style = grid.style if style is None else style
        grid.snap = grid.snap if snap is None else snap
        self._grid_said()
        self.canvas.update()

    def _grid_entries(self):
        grid = self.canvas.grid
        self.grid_menu.clear()
        entries = [(name, lambda s=step, f=fine: self.set_grid(s, f), True, step == grid.step) for name, step, fine in self.grids]
        entries += [(tr("Other..."), self._other_grid), None]
        entries += [
            (tr("Dots", about="how the grid is drawn"), lambda: self.set_grid(style="dots"), True, grid.style == "dots"),
            (tr("Lines", about="how the grid is drawn"), lambda: self.set_grid(style="lines"), True, grid.style == "lines"),
            (tr("Hidden", about="how the grid is drawn"), lambda: self.set_grid(style=""), True, not grid.style),
            None,
            (tr("Snap to Grid"), lambda: self.set_grid(snap=not grid.snap), True, grid.snap),
        ]
        fill_menu(self.grid_menu, entries)

    def _other_grid(self):
        canvas = self.canvas

        def take(text):
            try:
                step = read_length(text, self.unit)
            except ValueError as exc:
                return str(exc)
            if not 1_000 <= step <= 100 * units.MM:
                return tr("A grid is between 0.001 mm and 100 mm.")
            self.set_grid(step)

        x, y = canvas.view.to_nm(canvas.width() / 2 - 60, canvas.height() / 2)
        canvas.ask(x, y, length_text(canvas.grid.step, self.unit), take, hint=tr("Grid size"))

    # -- the panels
    def add_panel(self, title, widget, front=False):
        """A panel to the right, under a tab `title`."""
        self.panels.addTab(widget, title)
        self._tabs_fit()
        if front:
            self.show_panel(widget)
        return widget

    def show_panel(self, widget=None):
        """The panels are there, `widget` in front."""
        first = self.panels.isHidden()
        self.panels.show()
        if widget is not None:
            self.panels.setCurrentWidget(widget)
        if first:
            wide = max(self.width(), 900)
            self.split.setSizes([wide - 320, 320])

    def _tabs_fit(self):
        """The panels are never narrower than their tabs (Neon Lights writes them wider)."""
        try:
            self.panels.setMinimumWidth(max(270, self.panels.tabBar().sizeHint().width() + 4))
        except RuntimeError:  # (closed meanwhile)
            pass

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.StyleChange and getattr(self, "panels", None) is not None:
            QtCore.QTimer.singleShot(0, self._tabs_fit)

    def hide_panels(self):
        self.panels.hide()
        self.canvas.setFocus()

    def style_(self):
        self.setStyleSheet(
            "#Fission180ElecFoot { background: #2f3643; }"
            "#Fission180ElecFoot QLabel, #Fission180ElecFoot QToolButton { color: #c3cad4; font-size: 12px; }"
            "#Fission180ElecFoot QToolButton { border: none; padding: 1px 14px 1px 4px; }"
            "#Fission180ElecFoot QToolButton:hover { background: #56647a; }"
            "#Fission180ElecPanels QTabBar::tab { padding-left: 9px; padding-right: 9px; min-width: 0px; }"
            "#Fission180ElecPanels QPushButton:disabled, #Fission180ElecSimResults QToolButton:disabled { color: #8a94a3; }"
            "#Fission180ElecHint[told=\"true\"] { color: #ffb74d; }"
            "#Fission180ElecInline { background: #2f3540; color: #f5f5f5; border: 1px solid #3fa9f5; padding: 1px 3px; }"
        )
