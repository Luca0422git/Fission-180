# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: the mouse and the keys over the 3D view while a form is open.

A click takes the point, edge or face under it (form_pick), a drag from anywhere a box (left to right:
what lies in it whole, right to left: what it touches) or a lasso when SELECT > Freeform is on; Shift
or Ctrl adds and takes away; a double click on an edge takes its loop, on a face its whole body.
What is not on a form body, and every handle, goes on to FreeCAD as always."""

import math

from . import commands, form_pick, selection_core, selection_ui, taskui, warn
from .compat import QtCore, QtGui, QtWidgets

LEFT = QtCore.Qt.LeftButton
SHIFT, CTRL, ALT = QtCore.Qt.ShiftModifier, QtCore.Qt.ControlModifier, QtCore.Qt.AltModifier
SLOP = 5  # pixels the pointer may move in a click
KEYS = {
    (SHIFT, QtCore.Qt.Key_Up): "grow",
    (SHIFT, QtCore.Qt.Key_Down): "shrink",
    (ALT, QtCore.Qt.Key_P): "loop",
    (ALT, QtCore.Qt.Key_O): "loop_grow",
    (ALT, QtCore.Qt.Key_L): "ring",
    (ALT, QtCore.Qt.Key_N): "invert",
    (ALT, QtCore.Qt.Key_Right): "next",
    (ALT, QtCore.Qt.Key_Left): "previous",
}
MODES = {QtCore.Qt.Key_1: "Box", QtCore.Qt.Key_2: "Control Frame", QtCore.Qt.Key_3: "Smooth"}  # no-tr


class _Press:
    def __init__(self, pos, modifiers):
        self.start, self.modifiers, self.band = QtCore.QPointF(pos), modifiers, None


class Mouse(QtCore.QObject):
    def __init__(self, session):
        super().__init__()
        self.session, self.press, self._skip_release = session, None, False
        self.modifiers, self.at = QtCore.Qt.NoModifier, QtCore.QPointF(0, 0)
        self.before = []  # the faces picked before the last click (a double click asks)
        self.gl = taskui.view_widget()
        self.gl.installEventFilter(self)
        self.keys = _Keys(session)

    def remove(self):
        self.session = None
        self._drop()
        self.keys.remove()
        try:
            self.gl.removeEventFilter(self)
        except Exception:
            pass

    def _drop(self):
        press, self.press = self.press, None
        brush = self._brush()
        if brush is not None and brush.dragging():
            brush.dropped()
        if press is not None and press.band is not None:
            press.band.stop()

    def _brush(self):
        """The Sculpt dialog while it is open (form_brush_ui): the whole mouse is its own."""
        panel = getattr(self.session, "panel", None)
        return panel if hasattr(panel, "dragging") and hasattr(panel, "hovered") else None

    # -- whose mouse it is --------------------------------------------------------------------
    def _ours(self):
        """No other command's dialog (Create Sketch's, a plane's) and no open sketch has it."""
        session = self.session
        if session is None or session.view is None:
            return False
        try:
            import FreeCADGui as Gui

            dialog = taskui.current()
            if dialog is not None and dialog is not session.panel:
                return False
            return Gui.ActiveDocument.getInEdit() is None and not (
                dialog is None and Gui.Control.activeDialog()
            )
        except Exception:
            return False

    def _pixel(self, pos):
        ratio = self.gl.devicePixelRatioF()
        return (pos.x() * ratio, (self.gl.height() - pos.y()) * ratio)

    def on_handle(self, pos):
        """A handle is under the pointer. The dialog's own are asked first: a manipulator made this
        moment is not in the list of shown handles before its first poll, and the press on it would
        be a pick."""
        ask = getattr(self.session.panel, "on_handle", None)
        return bool(ask is not None and ask(self._pixel(pos))) or bool(
            selection_ui._handle_under(self.gl, pos)
        )

    def under(self, pos, kinds=None):
        """What is under the pointer: (kind, one) or None."""
        session = self.session
        look = session.base.look
        kinds = kinds if kinds is not None else session.kinds()
        if look is None:
            return None
        wanted = tuple(k for k in kinds if k in form_pick.KINDS)
        if "bodies" in kinds and "faces" not in wanted:
            wanted += ("faces",)
        found = form_pick.at(look.picture(), session.base.camera(), self._pixel(pos), wanted,
                             self.gl.devicePixelRatioF())  # fmt: skip
        if found is not None and found[0] == "faces" and "faces" not in kinds:
            body = session.visit.body_of_face(found[1])
            return ("bodies", list(body.faces)) if body is not None else None
        return found

    def ray(self, pos):
        """(origin, unit direction) of the sight line, in the form's coordinates."""
        from .profile_pick import mouse_ray

        x, y = self._pixel(pos)
        point, way = mouse_ray(self.session.view3d, (int(round(x)), int(round(y))))
        back = self.session.placement.inverse()
        origin, way = back.multVec(point), back.Rotation.multVec(way)
        way.normalize()
        return origin, way

    # -- the events -------------------------------------------------------------------------------
    def eventFilter(self, obj, event):
        try:
            if self.session is None or obj is not self.gl:
                return False
            kind = event.type()
            if kind == QtCore.QEvent.MouseMove:
                return self._moved(event)
            if kind == QtCore.QEvent.MouseButtonPress and event.button() == LEFT:
                return self._pressed(event)
            if kind == QtCore.QEvent.MouseButtonRelease and event.button() == LEFT:
                return self._released(event)
            if kind == QtCore.QEvent.MouseButtonDblClick and event.button() == LEFT:
                return self._double(event)
            if kind == QtCore.QEvent.Leave:
                if self._brush() is not None:
                    self._brush().hovered(None)
                elif self.session.base.hover(None):
                    self.session.redraw()
        except Exception as exc:
            self._drop()
            warn("Form, the mouse: %s" % exc)
        return False

    def _pressed(self, event):
        pos = QtCore.QPointF(event.position())
        self.at = pos
        self.modifiers = event.modifiers()  # (Edit Form: Alt held as a handle is taken)
        self._drop()
        self._skip_release = False
        if not self._ours() or self.on_handle(pos):
            return False
        session, panel = self.session, self.session.panel
        if self._brush() is not None:
            self._skip_release = True
            return panel.pressed(self._pixel(pos), event.modifiers())
        if panel is not None:
            taker = getattr(panel, "handles", None)
            if taker is not None and taker.clicked(*self.ray(pos)):
                self._skip_release = True
                return True
            grab = getattr(panel, "pressed", None)
            if grab is not None and grab(pos, event.modifiers()):
                self._skip_release = True
                return True
            if self._outside() and self.under(pos) is None:
                return False
        if session.base.look is None or not session.base.look.count:
            return False  # (an empty form: the click is the design's)
        self.press = _Press(pos, event.modifiers())
        return True

    def _outside(self):
        from . import form_tools

        return any(k not in form_tools.OWN_KINDS for k in self.session.kinds())

    def _moved(self, event):
        pos, press = QtCore.QPointF(event.position()), self.press
        self.at = pos
        brush = self._brush()
        if brush is not None:
            if brush.dragging():
                brush.dragged(self._pixel(pos))
                return True
            if not event.buttons() and self._ours():
                brush.hovered(self._pixel(pos))
            return False
        if press is None:
            if event.buttons() or not self._ours():
                return False
            taker = getattr(self.session.panel, "handles", None)
            if taker is not None and taker.moved(*self.ray(pos)):
                return False
            if self.on_handle(pos):
                found = None
            else:
                found = self.under(pos)
            if self.session.base.hover(found):
                self.session.redraw()
            return False
        if press.band is None:
            if math.hypot(pos.x() - press.start.x(), pos.y() - press.start.y()) <= SLOP:
                return True
            press.band = selection_ui.band_of(self.gl)
            press.band.start(press.start)
        crossing = selection_core.box_mode(press.start.x(), pos.x()) == "crossing"
        press.band.follow(pos, crossing, selection_ui.is_freeform())
        return True

    def _released(self, event):
        if self._skip_release:
            self._skip_release = False
            if self._brush() is not None:
                self._brush().released(self._pixel(QtCore.QPointF(event.position())))
            return True
        press = self.press
        if press is None:
            return False
        add = self._add(press.modifiers)
        if press.band is None:
            self.press = None
            found = self.under(press.start)
            panel = self.session.panel
            self.before = list((panel.picks() if panel is not None else self.session.picks)["faces"])
            self.session.picked({found[0]: [found[1]]} if found else {}, add)
            return True
        polygon = [self._pixel(QtCore.QPointF(x, y)) for x, y in press.band.shape()]
        crossing = press.band.crossing
        self._drop()
        self.take_box(polygon, crossing, add)
        return True

    def take_box(self, polygon, crossing, add):
        session = self.session
        kinds = [k for k in session.kinds() if k in form_pick.KINDS]
        whole = "bodies" in session.kinds() and not kinds
        if session.base.look is None or not (kinds or whole):
            return
        found = form_pick.inside(
            session.base.look.picture(), session.base.camera(), polygon, crossing,
            kinds or ("faces",), selection_ui.is_select_through())  # fmt: skip
        if whole:
            found = {"bodies": [list(b.faces) for b in session.visit.bodies
                                if b.shown and set(b.faces) & set(found["faces"])]}  # fmt: skip
        elif len(kinds) > 1:  # (points, edges and faces at once are the same place three times)
            first = next((k for k in ("faces", "edges", "points") if found.get(k)), None)
            found = {first: found[first]} if first else {}
        session.picked(found, add, whole=True)

    @staticmethod
    def _add(modifiers):
        return "toggle" if modifiers & CTRL else "add" if modifiers & SHIFT else "set"

    def _double(self, event):
        """The first click picked it already."""
        if not self._ours():
            return False
        pos = QtCore.QPointF(event.position())
        if self.on_handle(pos):
            return False
        session, found = self.session, self.under(pos)
        if session.panel is not None and session.panel.handles_clicks():
            return self._pressed(event)  # (two quick clicks are two corners of a face)
        if found is None:
            return not self._outside()
        add = "add" if event.modifiers() & (SHIFT | CTRL) else "set"
        if found[0] == "edges":
            session.picked({"edges": form_pick.loop(session.cage, found[1])}, add, whole=True)
        elif found[0] == "faces":
            # a face, then the one beside it by a double click: their row; else the whole body
            panel = session.panel
            now = list((panel.picks() if panel is not None else session.picks)["faces"])
            # (the double click's first click has picked it, or taken it away with Ctrl)
            was = now if now and now != [found[1]] and add == "set" else self.before
            near = was[-1:] if add == "add" or len(was) == 1 else []
            row = form_pick.face_row(session.cage, near[0], found[1]) if near else []
            faces = row or list(session.visit.body_of_face(found[1]).faces)
            session.picked({"faces": faces}, add, whole=True)
        self._skip_release = True
        return True


class _Keys(QtCore.QObject):
    """The FORM workspace's keys, not while something is typed in a box."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        QtWidgets.QApplication.instance().installEventFilter(self)

    def remove(self):
        self.session = None
        try:
            QtWidgets.QApplication.instance().removeEventFilter(self)
        except Exception:
            pass

    def eventFilter(self, obj, event):
        try:
            session = self.session
            kind = event.type()
            if session is None or kind not in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress):
                return False
            if not isinstance(event, QtGui.QKeyEvent):
                return False
            from . import form_ui

            if form_ui.current() is not session or not session.mouse._ours():
                return False
            act = self.action(event)
            focus = QtWidgets.QApplication.focusWidget()
            if act is None or isinstance(
                    focus, (QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox, QtWidgets.QTextEdit)):  # fmt: skip
                return False
            event.accept()  # (FreeCAD's own Del and Alt keys do not fire meanwhile)
            if kind == QtCore.QEvent.KeyPress and not event.isAutoRepeat():
                QtCore.QTimer.singleShot(0, lambda: self.run(act))
            return True
        except Exception as exc:
            warn("Form, the keys: %s" % exc)
            return False

    def action(self, event):
        from . import form_tools

        session, key = self.session, event.key()
        mods = event.modifiers() & (SHIFT | ALT | CTRL)
        if mods == ALT and key in MODES:
            return "mode", MODES[key]
        for (wanted, k), name in KEYS.items():
            if mods == wanted and key == k:
                return "spread", name
        if self.session.mouse._brush() is not None:
            return ("size", event.text()) if event.text() in ("[", "]") and not mods & (ALT | CTRL) else None
        editing = hasattr(session.panel, "edit")  # (Edit Form: Del works inside it)
        if (session.panel is None or editing) and not mods:
            if key == QtCore.Qt.Key_Delete and "Delete" in form_tools.TOOLS:
                return "delete", None
            if not editing and key == QtCore.Qt.Key_Escape and any(session.picks.values()):
                return "clear", None
        return None

    def run(self, act):
        from . import form_cage, form_tools

        session = self.session
        if session is None:
            return
        try:
            name, what = act
            if name == "mode":
                session.set_mode(what)
            elif name == "size":
                session.panel.key(what)
            elif name == "spread":
                session.spread(what)
            elif name == "clear":
                session.clear()
            elif name == "delete":
                tool = form_tools.TOOLS["Delete"]
                panel = session.panel
                picks = panel.picks() if panel is not None else session.picks
                boxes = {tool.needs[0].name: picks} if len(tool.needs) == 1 else picks
                cage, after = tool(session.cage, boxes, None, session.context())
                (session if panel is None else panel).edit("Delete", cage, after)
        except form_cage.FormError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("Form, %s: %s" % (act[0], exc))
