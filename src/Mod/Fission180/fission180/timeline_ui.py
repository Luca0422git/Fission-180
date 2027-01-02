# SPDX-License-Identifier: LGPL-2.1-or-later
"""The design timeline: a bar along the bottom of the window, like Fusion's.

One row for the whole design (every body, sketch, construction plane and
feature, in the order they were made). Playback buttons on the left, the
history marker after the last active step, a settings button on the right.

  click            select the step (Ctrl/Shift: add to the selection)
  double-click     edit it (the feature's own Fission 180 dialog)
  drag a step      reorder; a red line and a tooltip say why when it cannot go there
  drag the marker  roll the design back or forward
  right click      Edit Feature, Edit Profile Sketch, Suppress, Roll History Marker
                   Here, Rename, Delete, Find in Browser, Find in Window
  Delete / F2      delete / rename the selected step

Steps in error are red, steps with a warning yellow, with the reason when you
hover them; suppressed steps are struck through. The document work is done by
timeline_ops.py, the layout logic by timeline_core.py."""

import time

import FreeCAD as App
import FreeCADGui as Gui

from . import _remember, ahead, busy, components, deleted_need, display_detail, doc_epoch, hidden_helpers
from . import in_pieces_ui, opened_look, picks, plain_tip, plane_resize, plane_size
from . import timeline_core as core, turns, undo_fast, undo_groups
from . import timeline_ops as ops
from . import log, neon_shell_paint as neon_paint, theme, ui_icon, warn
from .compat import QtCore, QtGui, QtWidgets, Signal
from .inline_edit import InlineEditor
from . import mirror, pointer
from .i18n import tfmt, tjoin, tr, trn

ICON = 24  # step icon size, as in Fusion's timeline
READ_S = 0.03  # so long the steps are read in one turn (_poll)
MANY = 40  # so many steps without a button: they are made a few in each turn first (_make_ahead)
# (wave 7, library-2) Colour marks along a step's foot, one per component it belongs to
# (Fusion's Component Color Swatch): component_colors_ui registers a function here.
STEP_COLORS = []  # functions(item) -> ["#rrggbb", ...]


def step_colors(item):
    """The colour marks of a step (STEP_COLORS), or []. Asked again for every step at every
    paint of the timeline (and of its VR panel): the answer is remembered until the design
    changes (doc_epoch), the active design or the Component Color Swatch setting changes, so
    a paint no longer looks the design's components up twice per step (~60 us a step)."""
    if not STEP_COLORS:
        return []
    try:
        colors_ui = _colors_ui()
        if colors_ui is None or not doc_epoch.installed():
            return _step_colors(item)  # (no design change watch: asked every time, as before)
        swatch = colors_ui.swatch_on()
        if not swatch and len(STEP_COLORS) == 1 and STEP_COLORS[0] is colors_ui.step_colors:
            return []  # (the swatch's answer while it is off, without asking it twice)
        doc = App.ActiveDocument
        key = (doc_epoch.value(), doc.Name if doc is not None else None, swatch, tuple(STEP_COLORS))
        if _MARKS["key"] != key:
            _MARKS["key"] = key
            _MARKS["steps"] = {}
        step = (getattr(item, "name", None), getattr(item, "component", None))
        marks = _MARKS["steps"].get(step)
        if marks is None:
            marks = _MARKS["steps"][step] = tuple(_step_colors(item))
        return list(marks)
    except Exception:
        return _step_colors(item)


# The marks of the steps painted since the last change: {"key": (design change count, active
# design, swatch on, the functions asked), "steps": {(step name, its component): colours}}.
# Any change of a component, of its colour or of a step moves the design change count.
_MARKS = {"key": None, "steps": {}}
_COLORS_UI = []


def _colors_ui():
    """component_colors_ui (it registers the marks' function), or None."""
    if not _COLORS_UI:
        try:
            from . import component_colors_ui

            _COLORS_UI.append(component_colors_ui)
        except Exception:
            return None
    return _COLORS_UI[0]


def _step_colors(item):
    for fn in STEP_COLORS:
        try:
            colors = fn(item)
        except Exception:
            colors = None
        if colors:
            return list(colors)
    return []


_dock = None

STYLE = """
#Fission180Timeline QToolButton[role="step"] { background: transparent; border: 1px solid transparent;
    border-radius: 3px; padding: 2px; }
#Fission180Timeline QToolButton[role="step"]:hover { background: #56647a; }
#Fission180Timeline QToolButton[role="step"][status="warning"] { background: #6e5c1c;
    border: 1px solid #f2c440; }
#Fission180Timeline QToolButton[role="step"][status="error"] { background: #74302f;
    border: 1px solid #ff6b6b; }
#Fission180Timeline QToolButton[role="step"][selected="true"] { background: #2f5d8c;
    border: 1px solid #63b3ff; }
#Fission180Timeline QFrame[role="marker"] { background: transparent; }
#Fission180Timeline QFrame[role="drop"] { background: #63b3ff; }
#Fission180Timeline QFrame[role="group_end"] { background: #8a94a6; border-radius: 1px; }
#Fission180Timeline QFrame[role="drop"][refused="true"] { background: #ff5c5c; }
#Fission180Timeline QLineEdit { background: #2a2a2a; border: 1px solid #63b3ff; padding: 1px 3px; }
"""


# A move that builds the steps after it again can take a while (a modeled thread dragged
# before its chamfer: 10 to 25 s, the book's Pizza Cutter). Fusion shows that it is working;
# so does Fission 180: a wait cursor and a line in the status bar while it runs, and how long
# it took when it was slow. Tests read the notes shown (moving_notes()).
SLOW_MOVE_S = 2.0
_MOVING = {"notes": []}


def moving_notes():
    """The status-bar notes the last moves showed (newest last; tests)."""
    return list(_MOVING["notes"])


def _note(text, timeout_ms=0):
    _MOVING["notes"] = (_MOVING["notes"] + [text])[-8:]
    try:
        bar = Gui.getMainWindow().statusBar()
        bar.showMessage(text, timeout_ms)
    except Exception:
        pass


def _roll(roll, doc, *how):
    """roll(doc, *how), the history marker moved; True when it moved or was cancelled (the row shows where it is)."""
    words = tr("Moving the history marker")
    return in_pieces_ui.operate(doc, words, lambda: roll(doc, *how), button=tr("Cancel"), cancelled=True)


@busy.says(lambda what, _work: tr("Moving {steps} in the timeline", steps=what))
def _moving(what, work):
    """work() (a timeline move of `what`: the step's name as the timeline shows it), with a
    wait cursor and a status-bar note while it runs."""
    import time

    what = what or tr("the steps")
    _note(tr("Moving {steps}: building the steps after it again...", steps=what))
    cursor = False
    try:
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        cursor = True
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ExcludeUserInputEvents)
    except Exception:
        pass
    began = time.perf_counter()
    cancelled = object()
    result = None
    try:
        result = in_pieces_ui.operate(_doc(), tr("Moving {steps}", steps=what), work, button=tr("Cancel"), cancelled=cancelled)
        return result if result is not cancelled else False
    finally:
        took = time.perf_counter() - began
        if cursor:
            try:
                QtWidgets.QApplication.restoreOverrideCursor()
            except Exception:
                pass
        if result is cancelled:
            _note("")
        elif took >= SLOW_MOVE_S:
            _note(tr("Moved {steps} ({seconds} s)", steps=what, seconds="%.0f" % took), 8000)
            log("timeline: moved %s in %.1f s" % (what, took))
        else:
            try:
                Gui.getMainWindow().statusBar().clearMessage()
            except Exception:
                pass


def _doc():
    return App.ActiveDocument


def _later(fn, *args):
    """Run document work after the current mouse/menu event has finished."""

    def run():
        try:
            fn(*args)
        except ops.TimelineError as exc:
            _tell(str(exc))
        except Exception as exc:
            warn("timeline: %s" % exc)

    QtCore.QTimer.singleShot(0, run)


def _tell(msg):
    from . import commands

    commands.tell(msg)


def _defer(fn, ms=0):
    """Run document work after FreeCAD's signal/event has finished (never inside it): before all that follows a
    change (turns)."""
    if not ms:
        turns.soon(fn, first=True)
    else:
        QtCore.QTimer.singleShot(ms, lambda: turns.soon(fn, first=True))


def _command_open():
    """A command dialog is open or something is being edited (a sketch, a base feature)."""
    try:
        if Gui.Control.activeDialog():
            return True
        if _base_feature_open():
            return True  # editing a base feature: the marker waits for Finish Base Feature
        gdoc = Gui.ActiveDocument
        return gdoc is not None and gdoc.getInEdit() is not None
    except Exception:
        return False


def _base_feature_open():
    try:
        from . import direct

        return direct.session(_doc()) is not None
    except Exception:
        return False


def _without_history(doc):
    """A design that does not capture history has no timeline (Fusion)."""
    try:
        from . import direct

        return doc is not None and direct.is_direct(doc)
    except Exception:
        return False


def _ready():
    """Fusion ends the command in progress when you use the timeline."""
    from . import commands

    return commands.finish_open_dialog()


def _dragged_far(press, release):
    """True when a button was let go further from where it was pressed than a click
    wobbles (Qt's drag distance)."""
    if press is None or release is None:
        return False
    return (release - press).manhattanLength() >= QtWidgets.QApplication.startDragDistance()


def _own_step_of_dialog(name):
    """The title of the open command dialog when step `name` is the one it is making or
    editing right now (its preview is a real step, so the timeline shows it), else ""."""
    try:
        from . import taskui

        dialog = taskui.current()
        if dialog is None:
            return ""
        feature = dialog.feature()
        if feature is None or feature.Name != name:
            return ""
        return str(getattr(dialog, "title", "") or tr("its command"))
    except Exception:
        return ""


class _Marker(QtWidgets.QFrame):
    """The history marker. Drag it left or right and drop it between steps."""

    def __init__(self, timeline):
        super().__init__()
        self.timeline = timeline
        self.setProperty("role", "marker")
        self.setCursor(QtCore.Qt.SizeHorCursor)
        self.setToolTip(tr("History marker: drag it to roll the design back or forward"))
        self.setFocusPolicy(QtCore.Qt.ClickFocus)  # Esc drops a drag
        self._guide = None

    def paintEvent(self, event):
        if neon_paint.on():
            self._paint_neon()
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        w, h = self.width(), self.height()
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(QtGui.QColor("#e8e8e8"))
        painter.drawRoundedRect(QtCore.QRectF(w / 2.0 - 1.5, 0, 3, h), 1, 1)
        painter.drawRoundedRect(QtCore.QRectF(0, 0, w, 7), 2, 2)  # the grip
        painter.end()

    def _paint_neon(self):
        """Neon Lights: the marker as a bright vertical beam (the palette's `marker`) with a
        chamfered grip on top."""
        try:
            painter = QtGui.QPainter(self)
            try:
                painter.setRenderHint(QtGui.QPainter.Antialiasing)
                w, h = self.width(), self.height()
                beam = neon_paint.colour("marker", "#e8e8e8")
                mid = w / 2.0
                neon_paint.glow_line(painter, (mid, 6.0), (mid, h), beam, 2.0)
                grip = neon_paint.chamfer_path(QtCore.QRectF(0.5, 0.5, w - 1.0, 7.0), 2.5, ("bl", "br"))
                painter.fillPath(grip, beam)
                neon_paint.glow_path(painter, grip, beam, 0.8, 0.8)
            finally:
                painter.end()
        except Exception as exc:
            _neon_warn("marker", exc)

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self.setFocus()
            self._guide = QtWidgets.QFrame(self.timeline._inner)
            guide = "background: #6fb7f0;"
            if neon_paint.on():  # Neon Lights: the drop guide in the palette's secondary
                guide = guide.replace("#6fb7f0", theme.neon("secondary", "#6fb7f0"))
            self._guide.setStyleSheet(guide)
            self._guide.resize(2, self.height())
            self._guide.show()
            event.accept()

    def event(self, event):
        if (
            event.type() == QtCore.QEvent.ShortcutOverride
            and event.key() == QtCore.Qt.Key_Escape
            and self._guide is not None
        ):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape and self._guide is not None:
            self._guide.deleteLater()  # Esc: the marker stays where it was
            self._guide = None
            event.accept()
            return
        super().keyPressEvent(event)

    def mouseMoveEvent(self, event):
        if self._guide is not None:
            x = self.timeline._inner.mapFromGlobal(event.globalPosition().toPoint()).x()
            self._guide.move(x, self.y())
            event.accept()

    def mouseReleaseEvent(self, event):
        if self._guide is None:
            return
        self._guide.deleteLater()
        self._guide = None
        try:
            self.timeline.drop_marker(event.globalPosition().toPoint())
        except Exception as exc:
            warn("timeline marker: %s" % exc)
        event.accept()


class _ItemButton(QtWidgets.QToolButton):
    """One step. Click selects, double-click edits, drag reorders."""

    doubleClicked = Signal()

    def __init__(self, timeline, item):
        super().__init__()
        self.timeline = timeline
        self.item = item
        self.setProperty("role", "step")
        self.setFocusPolicy(QtCore.Qt.ClickFocus)
        self._press = None
        self._dragging = False

    # -- mouse -------------------------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self._press = event.globalPosition().toPoint()
            self._dragging = False
            self.setFocus()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press is None:
            return
        pos = event.globalPosition().toPoint()
        try:
            if not self._dragging:
                if (
                    pos - self._press
                ).manhattanLength() < QtWidgets.QApplication.startDragDistance():
                    return
                self._dragging = True
                self.timeline.begin_drag(self)
            self.timeline.drag_to(pos)
        except Exception as exc:
            warn("timeline drag: %s" % exc)
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() != QtCore.Qt.LeftButton or self._press is None:
            super().mouseReleaseEvent(event)
            return
        pos = event.globalPosition().toPoint()
        dragging = self._dragging
        press = self._press
        self._press = None
        self._dragging = False
        try:
            if not dragging and _dragged_far(press, pos):
                # A fast drag: the button was let go far from where it was pressed before
                # any move was told (the book parity run: "a real slow drag works, a fast
                # drag did nothing"). It is a drag all the same, not a click.
                self.timeline.begin_drag(self)
                dragging = True
            if dragging:
                self.timeline.end_drag(pos)
            else:
                self.timeline.clicked(self.item.name, event.modifiers())
        except Exception as exc:
            warn("timeline: %s" % exc)
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self._press = None
        self.doubleClicked.emit()
        event.accept()

    def enterEvent(self, event):
        try:
            self.timeline.hover(self.item)
        except Exception as exc:
            warn("timeline hover: %s" % exc)
        super().enterEvent(event)

    def leaveEvent(self, event):
        try:
            self.timeline.unhover(self.item)
        except Exception:
            pass
        super().leaveEvent(event)

    # -- keys ----------------------------------------------------------------------
    def event(self, event):
        # Delete and F2 belong to the timeline while a step has the focus, Esc while
        # it is being dragged.
        if event.type() == QtCore.QEvent.ShortcutOverride and (
            event.key() in (QtCore.Qt.Key_Delete, QtCore.Qt.Key_Backspace, QtCore.Qt.Key_F2)
            or (event.key() == QtCore.Qt.Key_Escape and self._dragging)
        ):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        try:
            if event.key() == QtCore.Qt.Key_Escape and self._press is not None:
                dragging = self._dragging
                self._press = None  # Fusion: Esc drops the drag, nothing moves
                self._dragging = False
                if dragging:
                    self.timeline.cancel_drag()
                return
            if event.key() in (QtCore.Qt.Key_Delete, QtCore.Qt.Key_Backspace):
                self.timeline.delete_selected()
                return
            if event.key() == QtCore.Qt.Key_F2:
                self.timeline.rename(self.item.name)
                return
        except Exception as exc:
            warn("timeline: %s" % exc)
            return
        super().keyPressEvent(event)

    # -- look ---------------------------------------------------------------------
    def paintEvent(self, event):
        super().paintEvent(event)
        item = self.item
        if neon_paint.on():
            _neon_chip(self)
        marks = step_colors(item)  # (library-2: Component Color Swatch)
        if not (marks or item.suppressed or item.status != "ok" or item.locked):
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        w, h = self.width(), self.height()
        for i, color in enumerate(marks):  # a bar per component along the foot
            each = (w - 6) / float(len(marks))
            painter.fillRect(QtCore.QRectF(3 + i * each, h - 3, each, 3), QtGui.QColor(color))
        if item.locked:  # Fusion: a padlock on a fully constrained sketch's icon
            try:
                from . import sketch_explain

                size = max(8, ICON // 2)
                sketch_explain.paint_padlock(painter, QtCore.QRect(1, h - size - 1, size, size))
            except Exception:
                pass
        if item.suppressed:  # struck through, like a step that is switched off
            pen = QtGui.QPen(QtGui.QColor(theme.neon("text_dim", "#c3cad4")), 2)
            painter.setPen(pen)
            painter.drawLine(4, h - 4, w - 4, 4)
        if item.status != "ok":
            color = "#ff5c5c" if item.status == "error" else "#f2c440"
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(_badge_colour(item.status, color))
            badge = QtGui.QPolygonF(
                [
                    QtCore.QPointF(w - 10, h - 2),
                    QtCore.QPointF(w - 2, h - 2),
                    QtCore.QPointF(w - 6, h - 10),
                ]
            )
            painter.drawPolygon(badge)
        painter.end()


class _UndoWatcher:
    """Document observer: Undo/Redo -> TimelineWidget.after_undo (deferred, so nothing
    runs inside FreeCAD's undo)."""

    def __init__(self, timeline):
        self.timeline = timeline

    def _later(self, doc):
        undo_fast.expect_settling(doc.Name)
        turns.soon(self.timeline.after_undo, first=True)

    slotUndoDocument = slotRedoDocument = _later


class _WheelScroll(QtCore.QObject):
    """The mouse wheel scrolls the timeline sideways (it has no vertical scroll)."""

    def __init__(self, scroll):
        super().__init__(scroll)
        self.scroll = scroll

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.Wheel:
                delta = event.angleDelta()
                aside = -delta.x() if mirror.on() else delta.x()
                step = delta.y() if abs(delta.y()) >= abs(delta.x()) else aside
                bar = self.scroll.horizontalScrollBar()
                bar.setValue(bar.value() - step)
                return True
        except Exception:
            pass
        return False


class _GroupButton(QtWidgets.QToolButton):
    """A timeline group: one folder for several steps. Click opens or closes it; drag it to
    move the whole group (Fusion moves a group as one item); Esc drops the drag."""

    def __init__(self, timeline, gid, name, members, opened, holds_marker=False):
        super().__init__()
        self.timeline = timeline
        self.gid = gid
        self.name = name
        self.members = members
        self.opened = opened
        self.holds_marker = holds_marker  # the history marker stands inside the group
        self._press = None
        self._dragging = False
        self.setObjectName("Fission180Group_" + gid)
        self.setProperty("role", "step")
        self.setFocusPolicy(QtCore.Qt.ClickFocus)  # Esc drops a drag
        self.setIcon(ui_icon("folder"))
        self.setProperty("fission180Icon", "folder")  # (redrawn when the look changes)
        self.setIconSize(QtCore.QSize(ICON, ICON))
        bad = [m for m in members if m.status == "error"]
        warned = [m for m in members if m.status == "warning"]
        self.setProperty("status", "error" if bad else ("warning" if warned else "ok"))
        steps = tjoin(", ", [m.display for m in members])
        lines = [name, trn("{n} step: {steps}", "{n} steps: {steps}", len(members), steps=steps)]
        if holds_marker:
            lines.append(tr("The history marker is inside: the group stays open"))
        else:
            lines.append(
                tr("Click to close the group, drag it to move it")
                if opened
                else tr("Click to open the group, drag it to move it")
            )
        for m in bad + warned:
            lines.append(tfmt("{step}: {message}", step=m.display, message=m.message))
        self.setToolTip(plain_tip.plain(tjoin("\n", lines)))
        self.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(
            lambda pos: self.timeline._group_menu(self, self.mapToGlobal(pos))
        )

    # -- mouse: a click opens / closes, a drag moves the group ------------------------
    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self._press = event.globalPosition().toPoint()
            self._dragging = False
            self.setDown(True)
            self.setFocus()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press is None:
            return
        pos = event.globalPosition().toPoint()
        try:
            if not self._dragging:
                if (
                    pos - self._press
                ).manhattanLength() < QtWidgets.QApplication.startDragDistance():
                    return
                self._dragging = True
                self.setDown(False)
                self.timeline.begin_drag(self)
            self.timeline.drag_to(pos)
        except Exception as exc:
            warn("timeline group drag: %s" % exc)
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() != QtCore.Qt.LeftButton or self._press is None:
            super().mouseReleaseEvent(event)
            return
        pos = event.globalPosition().toPoint()
        dragging = self._dragging
        press = self._press
        self._press = None
        self._dragging = False
        self.setDown(False)
        try:
            if not dragging and _dragged_far(press, pos):
                self.timeline.begin_drag(self)  # a fast drag (see the step's button)
                dragging = True
            if dragging:
                self.timeline.end_drag(pos)
            else:
                _later(self.timeline.toggle_group, self.gid)
        except Exception as exc:
            warn("timeline group: %s" % exc)
        event.accept()

    def event(self, event):
        if (
            event.type() == QtCore.QEvent.ShortcutOverride
            and event.key() == QtCore.Qt.Key_Escape
            and self._dragging
        ):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        try:
            if event.key() == QtCore.Qt.Key_Escape and self._press is not None:
                dragging = self._dragging
                self._press = None  # Fusion: Esc drops the drag, nothing moves
                self._dragging = False
                self.setDown(False)
                if dragging:
                    self.timeline.cancel_drag()
                return
        except Exception as exc:
            warn("timeline group: %s" % exc)
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if neon_paint.on():
            _neon_chip(self)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(QtGui.QColor(theme.neon("secondary", "#e8e8e8")))
        w, h = self.width(), self.height()
        if self.opened:  # small triangle: open (down) or closed (right)
            tri = [
                QtCore.QPointF(w - 9, h - 7),
                QtCore.QPointF(w - 3, h - 7),
                QtCore.QPointF(w - 6, h - 3),
            ]
        else:
            tri = [
                QtCore.QPointF(w - 7, h - 9),
                QtCore.QPointF(w - 7, h - 3),
                QtCore.QPointF(w - 3, h - 6),
            ]
            if mirror.on():  # (it opens to the left)
                tri = [QtCore.QPointF(2 * w - 10 - p.x(), p.y()) for p in tri]
        painter.drawPolygon(QtGui.QPolygonF(tri))
        painter.end()


_NEON_WARNED = set()


def _neon_warn(what, exc):
    if what not in _NEON_WARNED:
        _NEON_WARNED.add(what)
        warn("timeline: Neon Lights %s: %s" % (what, exc))


def _style():
    """The timeline's own style: STYLE, plus Neon Lights' chips while it is on."""
    if not neon_paint.on():
        return STYLE
    try:
        from . import neon_qss_shell

        return STYLE + neon_qss_shell.timeline(theme.palette())
    except Exception as exc:
        _neon_warn("style", exc)
        return STYLE


def _badge_colour(status, literal):
    """The warning / error triangle on a step: the palette's alert in Neon Lights (a warning
    a little paler than an error), the literal otherwise."""
    if not neon_paint.on():
        return QtGui.QColor(literal)
    from .neon_palette import mix

    alert = theme.neon("alert", literal)
    return QtGui.QColor(alert if status == "error" else mix(alert, theme.neon("text", "#ffffff"), 0.35))


def _neon_chip(button):
    """Neon Lights: a step as a chamfered chip; a glowing frame when selected, hovered or
    in trouble."""
    try:
        selected = button.property("selected") in (True, "true")
        status = button.property("status") or "ok"
        hovered = button.underMouse()
        if not (selected or hovered or status != "ok"):
            return
        if status != "ok":
            line = _badge_colour(status, "#ff5c5c")
        else:
            line = neon_paint.colour("primary" if selected else "primary_dim")
        painter = QtGui.QPainter(button)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            rect = QtCore.QRectF(button.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
            neon_paint.glow_path(
                painter, neon_paint.chamfer_path(rect, 4.0), line, 1.2, 1.0 if selected else 0.6
            )
        finally:
            painter.end()
    except Exception as exc:
        _neon_warn("step", exc)


def theme_changed():
    """neon_shell_paint.theme_changed: the timeline's own style for the look in use."""
    if _dock is None:
        return
    try:
        timeline = widget()
        if timeline is not None:
            timeline.setStyleSheet(_style())
            timeline.update()
            for child in timeline.findChildren(QtWidgets.QWidget):
                child.update()
    except RuntimeError:
        pass


def _begin_hint():
    """What an empty timeline says: how to begin, also in a form that has just been made."""
    try:
        from . import form_ui

        if form_ui.is_open():
            return tr("A form is open. Add a shape from CREATE, push and pull it with Edit Form, then Finish Form.")
    except Exception as exc:
        warn("timeline hint: %s" % exc)
    return tr("Your design's history appears here. Create a sketch to begin.")


class TimelineWidget(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Fission180Timeline")
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        self.setStyleSheet(_style())
        self._sig = None
        self._doc_name = None
        self._timeline = core.build([], {})
        self._items = []
        self._buttons = []
        self._aside, self._aside_doc = {}, None  # buttons of steps not shown now (_put_aside), and their design
        self._row_plan = None  # (_row_shows)
        self._read = (None, None, None)  # the timeline last read, where, their signature
        self._selected = []
        self._drag = None  # (button, drop indicator)
        self._drop_hint = None
        self._editor = None
        self._pushing = False
        self._busy = 0  # a menu, a drag or a rename is in progress
        self._open_groups = set()  # timeline groups shown open
        self._slots = []
        self._undo_watch = None
        self._move_timeline = self._timeline
        self._hover = None  # timeline_hover.HoverLook, made on first use
        # Quest: resting while VR's X panel is closed (rest()): nobody sees the steps
        self._resting = _REST["on"]  # (a timeline made while it is closed starts resting)
        self._stale = self._resting  # steps not read while resting: False, True or "force"

        outer = QtWidgets.QHBoxLayout(self)
        outer.setContentsMargins(8, 3, 8, 3)
        outer.setSpacing(2)
        for icon, where, tip in (
            ("tl_start", "start", tr("Go to beginning")),
            ("tl_prev", "prev", tr("Step back")),
            ("tl_play", "play", tr("Play the history")),
            ("tl_next", "next", tr("Step forward")),
            ("tl_end", "end", tr("Go to end")),
        ):
            button = self._tool(icon, tip, lambda _=False, w=where: self.step(w), 18)
            button.setObjectName("Fission180Timeline_" + where)
            outer.addWidget(button)
        outer.addSpacing(16)

        self._scroll = QtWidgets.QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self._scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        # A long design scrolls sideways: a thin bar under the icons (the default one
        # covered their lower half) and the mouse wheel. The height stays as it was: the
        # 3D view's size (and so where a click lands) must not change.
        self._scroll.setFixedHeight(ICON + 14)
        self._scroll.horizontalScrollBar().setStyleSheet("QScrollBar:horizontal { height: 6px; }")
        self._wheel = _WheelScroll(self._scroll)
        self._scroll.viewport().installEventFilter(self._wheel)
        self._shown_end = None  # (steps, marker) last scrolled into view
        self._follow = 0  # rebuilds whose marker is still to be scrolled into view
        self._scroll.horizontalScrollBar().rangeChanged.connect(self._range_changed)
        self._inner = QtWidgets.QWidget()
        self._row = QtWidgets.QHBoxLayout(self._inner)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(3)
        self._scroll.setWidget(self._inner)
        outer.addWidget(self._scroll, 1)
        settings = self._tool("tl_settings", tr("Timeline settings"), self._settings, 18)
        settings.setObjectName("Fission180Timeline_settings")
        outer.addWidget(settings)

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._tick)
        self._gate = doc_epoch.Gate(pause=doc_epoch.LOOK_PAUSE)  # the poll reads the design only after a change
        self._play_timer = QtCore.QTimer(self)
        self._play_timer.setInterval(450)
        self._play_timer.timeout.connect(self._play_step)

    def _tool(self, icon, tip, slot, size):
        button = QtWidgets.QToolButton()
        button.setIcon(ui_icon(icon))
        button.setProperty("fission180Icon", icon)  # (redrawn when the look changes)
        button.setIconSize(QtCore.QSize(size, size))
        button.setToolTip(tip)
        button.setAutoRaise(True)
        button.clicked.connect(slot)
        return button

    def start(self):
        doc_epoch.install()
        undo_fast.install()
        hidden_helpers.install()  # a coil's section stays hidden in an opened design
        plane_size.install()  # a construction plane on a face is drawn at the face's size
        plane_resize.install()  # and a selected one can be resized by dragging its edges
        opened_look.install()  # a design saved without a window opens showing its parts
        display_detail.install()  # a finished form saved by an older version is drawn finely
        ahead.install()  # what the first step in an opened design needs is read while nobody waits
        components.install_root_origin()  # a design of components only: its root Origin
        self.watch()
        if doc_epoch.opening():  # (read once the design is on the screen: all of it was read again then)
            self._show_none()
        elif self._much_to_make():
            self._show_none()
            self._gate.forget()
            self._tick()
        else:
            self.refresh()
        self._timer.start()

    def _much_to_make(self):
        """Another design than the one before is there, a large one: its row is made in pieces, as after it was opened
        (_poll). A design read quicker than Home went from the front had all of it made in one go; 2026-12-31."""
        doc = _doc()
        return doc is not None and not self._resting and doc.Name != self._doc_name and len(doc.Objects) >= MANY

    def watch(self):
        """The settle after every recompute and the recompute after Undo, also while the timeline is away."""
        try:
            ops.install_guard(_defer)
            if self._undo_watch is None:
                self._undo_watch = _UndoWatcher(self)
                App.addDocumentObserver(self._undo_watch)
        except Exception as exc:
            warn("timeline: %s" % exc)

    def watching(self):
        return self._undo_watch is not None

    def away(self):
        """Not seen (another workspace, a drawing, hidden by the person), but the design is edited and undone all the
        same: nothing is read for steps nobody sees, and watch() goes on. With stop() an Undo left steps "touched";
        that was saved, and the design opened again counted as changed (2026-12-24, undo_in_workspaces)."""
        self._timer.stop()
        self._play_timer.stop()
        self.unhover()
        self._sig = None  # (read again when it comes back)
        self.watch()

    def stop(self):
        self._timer.stop()
        self._play_timer.stop()
        self.unhover()
        ops.remove_guard()
        if self._undo_watch is not None:
            try:
                App.removeDocumentObserver(self._undo_watch)
            except Exception:
                pass
            self._undo_watch = None

    # -- Quest: resting while nobody sees it (efficiency/qt-ui.md E8-03) ------------------------
    def rest(self, on):
        """On the Quest the timeline is seen only in VR's X panel (vr_windows.REST_WHILE_X_CLOSED;
        never on a PC). While that is closed (on) the design is not read for steps nobody sees
        (12-23 ms per change on a 40-body design, and every 5 s while idle): refresh() and the
        poll only mark the steps stale, and still hide the timeline for a design without
        history (as a read does). Not stop(): that would also take away the settle after every
        recompute and the recompute after Undo (ops.install_guard, the undo watcher), which
        stay. When it opens (off): the design read once (refresh), before VR mirrors it."""
        on = bool(on)
        if on == self._resting:
            return
        self._resting = on
        if on:
            return
        stale, self._stale = self._stale, False
        if stale:
            self.refresh(force=stale == "force")
        else:  # (nothing changed meanwhile: the doc_epoch key, as the poll trusts it)
            self._follow_history_mode()
            self._sync_selection()

    def _rest_read(self, key, force=False):
        """Resting: what a read would change outside the steps (the timeline shown or not)."""
        self._stale = "force" if force or self._stale == "force" else True
        self._follow_history_mode()
        if key is not None:
            self._gate.done(key)

    def after_undo(self):
        """Fusion recomputes after Undo/Redo; FreeCAD puts the shapes back but leaves
        steps that were red (or waiting) in that state until the next recompute. When the
        shapes it put back are already the right ones, nothing is rebuilt (undo_fast)."""
        again = False
        try:
            doc = _doc()
            if doc is None or Gui.Control.activeDialog():
                return
            if undo_groups.unfinished(doc.Name):  # (one Ctrl+Z of several steps: after the last)
                again = True
                QtCore.QTimer.singleShot(20, self.after_undo)
                return
            if getattr(doc, "Recomputing", False):
                # A long recompute runs Qt's events from inside it, so this can come in the
                # middle of one (an undo followed by a script's recompute): a second recompute
                # nested in it rebuilt the whole design twice. Once it has ended.
                again = True
                QtCore.QTimer.singleShot(100, self.after_undo)
                return
            gdoc = Gui.ActiveDocument
            if gdoc is not None and gdoc.getInEdit() is not None:
                return
            # Every object, not only the timeline's steps: Ctrl+Z of a new step leaves its
            # Body touched (its Tip and list changed back), and a Body left touched made the
            # next transaction start "not up to date", so its own Ctrl+Z rebuilt everything
            # (undo_fast). The AI's Undo looks at the same objects.
            stale = bool(undo_fast.touched(doc))
            # (undo_fast: when FreeCAD put back every shape built from the values it restored,
            # the design is already as built: no rebuild, which took 15-23 s on big designs)
            rebuild = stale and not undo_fast.settle_without_rebuild(doc)
            if rebuild:
                with undo_fast.rebuilding(doc):
                    self._built_after_undo(doc)
            elif picks.waiting(doc):
                self._built_after_undo(doc)
            ops.remember_references(doc)  # (nothing was rebuilt: what the next edit starts from)
            ops.show_marker_state(doc)  # sketches/planes drawn as the marker says
            if self._timer.isActive():  # (away: read when it comes back)
                turns.soon(lambda: self.refresh(force=True), (self, "undo"), shows=True)
        except Exception as exc:
            warn("timeline after undo: %s" % exc)
        finally:
            if not again:
                undo_fast.settled()

    def _built_after_undo(self, doc):
        words = tr("Building the steps again after Undo")
        in_pieces_ui.operate(doc, words, lambda: ops.recompute_kept(doc), button=None)

    # -- reading the design --------------------------------------------------------
    def _tick(self):
        turns.soon(self._poll, self, shows=True)

    def _poll(self):
        """The timer's tick: reads the design only when something may have changed since
        the last read (doc_epoch: on a long design the read took 30 ms every 400 ms while
        nothing happened, a hitch in an orbit)."""
        try:
            if doc_epoch.busy() or not self._gate.calm():
                return  # a long recompute runs the timers from inside it: read it once done
            key = doc_epoch.key(eyes=False)
            if self._resting:
                if key is None or self._gate.ready(key):
                    self._rest_read(key)
                return
            if key is not None and not self._gate.ready(key):
                self._sync_selection()
                if _doc() is None or doc_epoch.button_held() or not ops.look_again(_doc()):
                    return  # (nothing was told: only a short look at a few steps)
            elif key is not None and key == self._gate.key and _doc() is not None:
                ops.read_whole(_doc())
            if _doc() is not None and not ops.read_some(_doc(), READ_S):
                turns.soon(self._poll, self, shows=True)  # (the rest of them in the next turn)
                return
            if _doc() is not None and not self._make_ahead(_doc(), READ_S):
                turns.soon(self._poll, self, shows=True)  # (the row is put together once they are all there)
                return
            self.refresh()
        except Exception as exc:
            _remember("info", "timeline poll: %s" % exc)  # no-tr

    def refresh(self, force=False):
        held = getattr(getattr(self, "_current_marker", None), "_guide", None) is not None and bool(
            pointer.buttons() & QtCore.Qt.LeftButton  # (a release that never came holds nothing)
        )
        if self._busy or self._drag is not None or self._editor is not None or held:
            return  # never pull the widgets from under the mouse or the keyboard
        if self._resting:
            self._rest_read(doc_epoch.key(eyes=False), force)
            return
        key = doc_epoch.key(eyes=False)  # (before reading: a change during the read is read again)
        started = time.monotonic()
        self._follow_history_mode()
        try:
            doc = _doc()
            active = None
            if doc is None:
                timeline, name = core.build([], {}), None
            else:
                timeline, name = ops.timeline(doc, deps=False), doc.Name
                active = components.active_component(doc)
            # Fusion: with a component active, the timeline shows that component's
            # features (and those of the components inside it); the root shows all.
            where = (name, active.Name if active is not None else None)
            read = self._read
            if read[0] is not timeline or read[1] != where:  # (the very same one: nothing a step says changed)
                read = self._read = (timeline, where, core.signature(timeline, where))
            sig = read[2]
        except Exception as exc:  # e.g. an object deleted mid-read
            _remember("info", "timeline refresh skipped: %s" % exc)  # no-tr
            return
        if key is not None:
            self._gate.done(key, time.monotonic() - started)
        self._sync_selection()
        if sig == self._sig and not force:
            return
        self._sig = sig
        self._doc_name = name
        self._timeline = timeline
        self._items = list(timeline.items)
        self._hidden = _hidden_steps(doc, timeline, active)
        self._selected = [n for n in self._selected if timeline.find(n) is not None]
        self._rebuild()

    def _make_ahead(self, doc, seconds):
        """The buttons the row will need are made for so long at a time and wait beside it (_aside): True when few or
        none are missing. (All those of a big design made and styled in one go held the window half a second after
        it was opened.) Never raises: refresh() makes what is missing."""
        try:
            return self._some_ahead(doc, seconds)
        except Exception as exc:
            _remember("info", "timeline buttons ahead: %s" % exc)  # no-tr
            return True

    def _some_ahead(self, doc, seconds):
        name = doc.Name
        there = set(self._aside) if self._aside_doc == name else set()
        if self._doc_name == name:
            there.update(button.item.name for button in self._buttons)
        if len(ops.steps(doc)) - len(there) < MANY:
            return True
        end = time.monotonic() + seconds
        timeline = ops.timeline(doc, deps=False)
        hidden = _hidden_steps(doc, timeline, components.active_component(doc))
        due = []
        for seg in core.segments(timeline, self._open_groups):
            if seg[0] == "step" or seg[4]:
                due += [seg[1]] if seg[0] == "step" else seg[3]
        due = [item for item in due if item.name not in hidden and item.name not in there]
        if len(due) < MANY:
            return True
        if self._aside_doc != name:
            others, self._aside, self._aside_doc = self._aside, {}, name
            for widget in others.values():
                self._drop(widget)
        for item in due:
            button = self._item_button(item)
            button.setParent(self._inner)
            button.ensurePolished()  # (styled as part of the row: the longer half of the work)
            button.setObjectName("Fission180StepAside")
            self._aside[item.name] = button
            if time.monotonic() >= end:
                return False
        return True

    def _show_none(self):
        """No steps (those of the design shown before are another one's)."""
        self._read, self._sig, self._doc_name = (None, None, None), None, None
        self._timeline, self._items, self._hidden = core.build([], {}), [], set()
        self._rebuild()

    def _follow_history_mode(self):
        """Fusion: a design that does not capture history has no timeline at the bottom;
        it comes back with Capture Design History (or another design that has one)."""
        try:
            dock = _dock
            if dock is None or dock.widget() is not self:
                return
            without = _without_history(_doc())
            if without and dock.isVisible():
                self._hidden_for_history = True
                dock.hide()
            elif not without and getattr(self, "_hidden_for_history", False):
                self._hidden_for_history = False
                dock.show()
        except Exception as exc:
            _remember("info", "timeline history mode: %s" % exc)  # no-tr

    @property
    def _body(self):
        """The document of the timeline (kept for older callers)."""
        return _doc()

    def _shown_name(self, name):
        """The step `name` as the timeline shows it ("Thread 1"), or "" (a group)."""
        for item in getattr(self, "_items", []):
            if item.name == name:
                return item.display
        return ""

    def _called(self, names):
        """The steps `names` in a few words."""
        shown = [title for title in map(self._shown_name, names) if title]
        if len(shown) > 1:
            return trn("{step} and {n} more", "{step} and {n} more", len(names) - 1, step=shown[0])
        return shown[0] if shown else tr("the steps")

    def titles(self):
        """Step names in timeline order ("Sketch 1", "Extrude 1", ...) as shown: with a
        component active, only its steps; used by tests."""
        hidden = getattr(self, "_hidden", set())
        return [item.display for item in self._items if item.name not in hidden]

    def all_titles(self):
        """Every step's name, also those the active component hides."""
        return [item.display for item in self._items]

    def items(self):
        return list(self._items)

    def button(self, name):
        for b in self._buttons:
            if b.item.name == name:
                return b
        return None

    def marker(self):
        # The marker of the latest rebuild: the old row's widgets wait for deleteLater,
        # which Qt runs only back in the event loop that asked for it, so during a busy
        # moment they are still children here and the first marker found could be the
        # old one (the view then "followed" to where the marker had been).
        current = getattr(self, "_current_marker", None)
        if current is not None:
            try:
                if self._row.indexOf(current) >= 0:
                    return current
            except RuntimeError:
                pass  # deleted
        for w in self._inner.findChildren(QtWidgets.QFrame):
            if w.property("role") == "marker" and not w.isHidden():
                return w
        return None

    def _clear(self, keep_steps=False):
        """Empty the row. keep_steps: the step buttons are kept aside (self._spare) for the
        rebuild to use again where nothing about their step's look changed."""
        self.unhover()  # the step under the mouse may change or go
        self._cancel_editor()
        self._spare = {}
        while self._row.count():
            entry = self._row.takeAt(0)
            widget = entry.widget()
            if widget is None:
                continue
            if (
                keep_steps
                and isinstance(widget, _ItemButton)
                and widget.item.name not in self._spare
            ):
                self._spare[widget.item.name] = widget
                continue
            self._drop(widget)

    @staticmethod
    def _drop(widget):
        if widget.hasFocus():
            # (hidden with the focus, Qt hands it to the next widget in the Tab
            # order, which may be in another tab: that tab came to the front)
            widget.clearFocus()
        widget.hide()
        widget.deleteLater()

    def _rebuild(self):
        """The row made again from self._items. A step whose look did not change keeps its
        button: making and styling a button per step after every change took 140 ms on a
        design of 120 steps (Fission 180 speed with big designs, 2026-10-21). With the same steps in the
        same order (the marker moved, a step has a new name or a warning) the row stays (_dress_row)."""
        if self._dress_row():
            return
        # The row is laid out once, when all of it is there: Qt shows the new buttons one by one
        # later, and each show laid out and moved every button before it (400 steps: 110,000
        # events, 1.2 s after activating the design of an assembly).
        self._row.setEnabled(False)
        try:
            self._clear(keep_steps=True)
            self._build_row()
            for widget in self._inner.findChildren(
                QtWidgets.QWidget, "", QtCore.Qt.FindDirectChildrenOnly
            ):
                if self._row.indexOf(widget) >= 0:
                    widget.show()
        finally:
            self._row.setEnabled(True)
            self._row.invalidate()
            self._row.activate()
            spare, self._spare = self._spare, {}
            self._put_aside(spare)

    def _put_aside(self, spare):
        """The buttons that left the row (name of the step -> button): those of steps that are still there and only
        not shown (another component is active, their group is closed) wait for them, the others go. (Every button
        of a large design was made again each time the design itself was activated; 2026-12-29.)"""
        there = {item.name for item in self._items} if self._doc_name is not None else set()
        kept, same = self._aside, self._aside_doc == self._doc_name
        self._aside, self._aside_doc = {}, self._doc_name
        shown = {button.item.name for button in self._buttons}
        for name, widget in list(kept.items()) + list(spare.items()):
            try:
                if same and name in there and name not in shown and name not in self._aside:
                    if widget.hasFocus():
                        widget.clearFocus()  # (see _drop)
                    widget.hide()
                    widget.setObjectName("Fission180StepAside")  # (not found as a step of the row)
                    self._aside[name] = widget
                else:
                    self._drop(widget)
            except RuntimeError:
                pass  # (deleted meanwhile)

    def _row_shows(self):
        """What the row shows from left to right, but for the marker."""
        hidden = getattr(self, "_hidden", set())
        plan = [("doc", self._doc_name, len(hidden))]
        for seg in core.segments(self._timeline, self._open_groups):
            if seg[0] == "step":
                if seg[1].name not in hidden:
                    plan.append(("step", seg[1].name))
                continue
            shown = tuple(m.name for m in seg[3] if m.name not in hidden)
            if shown:
                plan.append(("group", seg[1], seg[4], shown))
                plan += [("step", name) for name in shown] if seg[4] else []
        return plan

    def _dress_row(self):
        """The row as it is, each step's button with its look now and the marker at its place: True; False when
        the row holds other steps than before. (The marker of a large design moved: half of the buttons
        made new and shown, and all of them laid out, for each step opened and closed; 2026-12-29.)"""
        if not self._items or not self._buttons or self._row_shows() != self._row_plan:
            return False
        marker = getattr(self, "_current_marker", None)
        try:
            buttons = {b.item.name: b for b in self._buttons}
            if marker is None or self._row.indexOf(marker) < 0:
                return False
            self.unhover()
            self._cancel_editor()
            hidden = getattr(self, "_hidden", set())
            self._row.setEnabled(False)
            try:
                self._row.removeWidget(marker)
                slots, before = [], []  # before: (index of a step or group, the widget the marker goes before)
                headers = [w for w, _left, _right in self._slots if isinstance(w, _GroupButton)]
                for seg in core.segments(self._timeline, self._open_groups):
                    items = [seg[1]] if seg[0] == "step" else seg[3]
                    shown = [item for item in items if item.name not in hidden]
                    if not shown:
                        continue
                    if seg[0] == "group":
                        old, start, end = headers.pop(0), items[0].index, items[-1].index + 1
                        holds = core.marker_in_group(self._timeline, seg[1])
                        header = _GroupButton(self, seg[1], seg[2], shown, seg[4], holds)
                        self._row.insertWidget(self._row.indexOf(old), header)
                        self._row.removeWidget(old)
                        self._drop(old)
                        header.show()
                        slots.append((header, start, start if seg[4] else end))
                        before.append((shown[0].index, header))
                        if not seg[4]:
                            continue
                    for item in shown:
                        button = buttons[item.name]
                        button.item = item
                        button._press, button._dragging = None, False
                        self._dress(button, item)
                        slots.append((button, item.index, item.index + 1))
                        if seg[0] == "step" or item is not shown[0]:
                            before.append((item.index, button))
                at = next((w for index, w in before if index >= self._timeline.marker), None)
                last = self._row.count() - (2 if hidden else 1)  # (the note about hidden steps, the space after all)
                self._row.insertWidget(self._row.indexOf(at) if at is not None else last, marker)
                self._slots = slots
            finally:
                self._row.setEnabled(True)
                self._row.activate()
            self._update_selection_look()
            self._follow_marker()
            return True
        except (RuntimeError, KeyError, IndexError):
            try:  # a widget of it is gone: the row is made again, with a marker of its own
                if self._row.indexOf(marker) < 0:
                    self._drop(marker)
            except RuntimeError:
                pass
            return False

    def _build_row(self):
        """The row's widgets, laid out once at the end. (Qt shows the widgets of a layout one by
        one, and each one shown moved all the others: 125,000 moves for the 525 steps of a big
        assembly, a second and a half while it opened, and four times that for twice the
        steps.)"""
        self._row.setEnabled(False)
        try:
            self._fill_row()
            # (through the row's own children: itemAt() leaves Python objects behind, layout_items)
            for widget in self._row.parentWidget().findChildren(
                QtWidgets.QWidget, options=QtCore.Qt.FindDirectChildrenOnly
            ):
                if widget.isHidden() and self._row.indexOf(widget) >= 0:
                    widget.show()
        finally:
            self._row.setEnabled(True)
            self._row.activate()

    def _fill_row(self):
        self._row_plan = None
        self._buttons = []
        if self._doc_name is None or not self._items:
            text = (
                tr("No design open. Use New Design to begin.")
                if self._doc_name is None
                else _begin_hint()
            )
            hint = QtWidgets.QLabel(text)
            hint.setStyleSheet("color: #c3cad4;")
            self._row.addWidget(hint)
            self._row.addStretch(1)
            return
        marker = self._timeline.marker
        hidden = getattr(self, "_hidden", set())  # steps of other components (Fusion)
        # (widget, slot left of it, slot right of it) for drops and the marker
        self._slots = []
        placed = [False]

        def marker_before(index):
            """The marker stands before the first shown step at or after its slot."""
            if not placed[0] and index >= marker:
                self._row.addWidget(self._make_marker())
                placed[0] = True

        for seg in core.segments(self._timeline, self._open_groups):
            if seg[0] == "step":
                item = seg[1]
                if item.name in hidden:
                    continue
                marker_before(item.index)
                self._add_step(item)
                continue
            _kind, gid, name, members, opened = seg
            shown = [m for m in members if m.name not in hidden]
            if not shown:
                continue
            start, end = members[0].index, members[-1].index + 1
            marker_before(shown[0].index)
            holds = core.marker_in_group(self._timeline, gid)
            header = _GroupButton(self, gid, name, shown, opened, holds)
            self._row.addWidget(header)
            self._slots.append((header, start, start if opened else end))
            if not opened:
                continue
            for item in shown:
                if item is not shown[0]:
                    marker_before(item.index)
                self._add_step(item)
            cap = QtWidgets.QFrame()
            cap.setProperty("role", "group_end")
            cap.setFixedSize(3, ICON + 4)
            self._row.addWidget(cap)
        if not placed[0]:
            self._row.addWidget(self._make_marker())
        if hidden:
            note = QtWidgets.QLabel(
                trn("{n} step of other components", "{n} steps of other components", len(hidden))
            )
            note.setObjectName("Fission180TimelineHiddenNote")
            note.setStyleSheet("color: #8a94a6; padding-left: 8px;")
            note.setToolTip(
                tr("The timeline shows the active component's steps. Activate the design's "
                "top row in the browser to see every step.")
            )
            self._row.addWidget(note)
        self._row.addStretch(1)
        self._row_plan = self._row_shows()
        self._update_selection_look()
        self._follow_marker()

    def _follow_marker(self):
        """Fusion keeps the history marker in view: a new step (or a marker move) on a
        long design showed the start of the row with the new step off-screen."""
        where = (len(self._items), self._timeline.marker)
        if where != self._shown_end:
            self._shown_end = where
            # Once the new row is laid out (its width changes the scroll range).
            self._follow += 1
            QtCore.QTimer.singleShot(60, self._marker_into_view)
            QtCore.QTimer.singleShot(1500, self._stop_following)

    def _stop_following(self):
        self._follow = max(0, self._follow - 1)

    def _range_changed(self, *_args):
        if self._follow:
            self._marker_into_view()

    def _marker_into_view(self):
        try:
            marker = self.marker()
            if marker is not None:
                # The row's new positions first: Qt lays it out later, by a queued event;
                # when that came after this timer (a busy moment, a long design), the view
                # scrolled to where the marker had been and stayed there.
                QtWidgets.QApplication.sendPostedEvents(self._inner, QtCore.QEvent.LayoutRequest)
                self._row.activate()
                self._scroll.ensureWidgetVisible(marker, 60, 0)
        except RuntimeError:
            pass  # rebuilt meanwhile

    def _add_step(self, item):
        button = self._item_button(item)
        self._buttons.append(button)
        self._row.addWidget(button)
        self._slots.append((button, item.index, item.index + 1))

    @staticmethod
    def _look(item):
        """Everything a step's button shows: equal looks, the same button can stand for it.
        (The icon's cacheKey changes when the light / dark look makes new icons.)"""
        return (
            item.name,
            item.icon,
            ui_icon(item.icon).cacheKey(),
            item.state,
            item.status,
            bool(item.suppressed),
            bool(item.locked),  # the padlock (sketch_explain), drawn on the button
            item.display,
            core.tooltip(item),
        )

    def _item_button(self, item):
        look = self._look(item)
        old = getattr(self, "_spare", {}).pop(item.name, None)
        if old is None and self._aside_doc == self._doc_name:
            old = self._aside.pop(item.name, None)
        if old is not None:
            try:
                old.setObjectName("Fission180Step_" + item.name)
                self._dress(old, item, look)
                old.item = item  # (the new reading of the same step)
                old._press = None  # a press on the old row does not carry over
                old._dragging = False
                return old
            except RuntimeError:
                pass  # deleted meanwhile
        button = _ItemButton(self, item)
        button.setProperty("selected", "false")  # (else each new one is styled a second time: _update_selection_look)
        self._dress(button, item, look)
        button.doubleClicked.connect(lambda n=item.name: self.edit(n))
        button.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        button.customContextMenuRequested.connect(
            lambda pos, b=button: self._menu(b, b.mapToGlobal(pos))
        )
        return button

    def _dress(self, button, item, look=None):
        """The button of a step looks as the step is now."""
        icon = ui_icon(item.icon)
        drawn = getattr(button, "_drawn", None)
        if drawn is not None and drawn[1] is icon and drawn[0] == item:
            return  # (the step reads as it did: its look need not be put together; every step, after each change)
        look = look or self._look(item)
        button._drawn = item, icon
        before = getattr(button, "_look", None)
        if before == look:
            return
        button._look = look
        if item.state == "rolled_back" or item.suppressed:
            # Greyed-out icon, like steps after Fusion's marker or switched off.
            icon = QtGui.QIcon(icon.pixmap(ICON, ICON, QtGui.QIcon.Disabled))
        button.setIcon(icon)
        button.setIconSize(QtCore.QSize(ICON, ICON))
        button.setObjectName("Fission180Step_" + item.name)
        button.setAccessibleName(item.display)
        button.setProperty("state", item.state)
        button.setProperty("status", item.status)
        button.setProperty("suppressed", "true" if item.suppressed else "false")
        button.setProperty("locked", "true" if item.locked else "false")  # the padlock
        button.setToolTip(plain_tip.plain(core.tooltip(item)))
        if before is not None and before[4] != look[4]:  # (the look sheet asks for the status)
            button.style().unpolish(button)
            button.style().polish(button)
        button.update()

    def _make_marker(self):
        marker = _Marker(self)
        marker.setFixedSize(8, ICON + 8)
        self._current_marker = marker
        return marker

    # -- selection -----------------------------------------------------------------
    def clicked(self, name, modifiers=QtCore.Qt.NoModifier):
        names = [i.name for i in self._items]
        if modifiers & QtCore.Qt.ShiftModifier and self._selected:
            a, b = names.index(self._selected[-1]), names.index(name)
            lo, hi = min(a, b), max(a, b)
            chosen = list(self._selected) + [n for n in names[lo : hi + 1]]
            self._selected = list(dict.fromkeys(chosen))
        elif modifiers & QtCore.Qt.ControlModifier:
            if name in self._selected:
                self._selected.remove(name)
            else:
                self._selected.append(name)
        else:
            self._selected = [name]
        self._push_selection()
        self._update_selection_look()

    def select(self, names):
        """Select steps (Find in Timeline from the browser); their groups open."""
        hidden = {i.group for i in self._items if i.name in names and i.group}
        if hidden - self._open_groups:
            self._open_groups |= hidden
            self.refresh(force=True)
        self._selected = [n for n in names if self.button(n) is not None]
        self._push_selection()
        self._update_selection_look()
        if self._selected:
            self._scroll.ensureWidgetVisible(self.button(self._selected[0]))

    def selected(self):
        return list(self._selected)

    def _push_selection(self):
        doc = _doc()
        if doc is None:
            return
        self._pushing = True
        try:
            Gui.Selection.clearSelection()
            for n in self._selected:
                if doc.getObject(n) is not None:
                    Gui.Selection.addSelection(doc.Name, n)
        finally:
            self._pushing = False

    def _sync_selection(self):
        """A click elsewhere (empty 3D background...) clears the timeline's selection."""
        if not self._selected:
            return
        try:
            names = {s.ObjectName for s in Gui.Selection.getSelectionEx()}
        except Exception:
            return
        if not names & set(self._selected):
            self._selected = []
            self._update_selection_look()

    def _update_selection_look(self):
        for b in self._buttons:
            on = "true" if b.item.name in self._selected else "false"
            if b.property("selected") != on:
                b.setProperty("selected", on)
                b.style().unpolish(b)
                b.style().polish(b)
                b.update()

    # -- the history marker --------------------------------------------------------
    def _slot_at(self, global_pos):
        """Number of steps before a screen point (a closed group counts all its steps): those left of it,
        in a window from right to left those right of it.
        Dropped just before a shown step, the slot is right before that step: steps of
        other components the active one hides that stand before it (in the whole design's
        order) stay done. A step made with A active on B's part is listed after B's own
        steps; rolling A's timeline to just before it rolled all of B back."""
        slot = 0
        following = None
        for widget, left, right in self._slots:
            ahead_of = global_pos.x() - widget.mapToGlobal(widget.rect().center()).x()
            if ahead_of < 0 if mirror.on() else ahead_of > 0:
                slot = max(slot, right)
            elif following is None or left < following:
                following = left
        if following is not None and following > slot:
            return following
        return slot

    def drop_marker(self, global_pos):
        """Roll the design to where the marker was dropped."""
        doc = _doc()
        # (the place in the row the person sees: ending the open command can add a step, and the
        # row, made again and scrolled, had something else under the pointer)
        seen, slot = self._timeline, self._slot_at(global_pos)
        if doc is None or not _ready():
            return
        tips, before = core.marker_for_slot(seen, slot)
        if _roll(ops.roll, doc, tips, "Move History Marker", before):  # no-tr
            self.refresh(force=True)

    def step(self, where):
        try:
            doc = _doc()
            if doc is None or not _ready():
                return
            self.refresh()
            if where == "play":
                first = core.tips_for_step(self._timeline, "start")
                if first:
                    _roll(ops.roll, doc, first, "Play")
                self._play_timer.start()
                return
            if where == "end":
                # (also when only sketches, planes or joints after the last solid step
                # are after the marker: the Tips are the end's already, and Go to End
                # did nothing)
                if _roll(ops.roll_to_end, doc):
                    self.refresh(force=True)
                return
            tips = core.tips_for_step(self._timeline, where)
            if tips is None and where == "next" and not self._timeline.at_end:
                # only steps outside the bodies are after the marker (a mirrored body)
                if _roll(ops.roll_to_end, doc):
                    self.refresh(force=True)
                return
            if tips:
                _roll(ops.roll, doc, tips, "Step %s" % where)  # no-tr
                self.refresh(force=True)
        except Exception as exc:
            warn("timeline %s: %s" % (where, exc))

    def _play_step(self):
        try:
            if _command_open():
                # Fusion: starting a command stops the playback; rolling the design
                # under an open dialog would have committed its preview.
                self._play_timer.stop()
                return
            self.refresh()
            doc = _doc()
            tips = core.tips_for_step(self._timeline, "next") if doc else None
            if tips is None:
                self._play_timer.stop()
                return
            _roll(ops.roll, doc, tips, "Play")
        except Exception as exc:
            self._play_timer.stop()
            warn("timeline play stopped: %s" % exc)

    def roll_here(self, name):
        doc = _doc()
        item = self._timeline.find(name)
        if doc is None or item is None or not _ready():
            return
        tips, before = core.marker_for_slot(self._timeline, item.index + 1)
        _roll(ops.roll, doc, tips, "Roll History Marker Here", before)  # no-tr
        self.refresh(force=True)

    def roll_to_end(self):
        doc = _doc()
        if doc is None or not _ready():
            return
        _roll(ops.roll_to_end, doc)
        self.refresh(force=True)

    # -- reordering ----------------------------------------------------------------
    # -- hover: light up what a step made ---------------------------------------------
    def hover(self, item):
        """Fusion: the mouse over a step lights up its faces (sketch: its curves) in the
        3D view. Not for steps after the marker or switched off (they add nothing)."""
        if self._drag is not None or self._busy or item.state != "done" or item.suppressed:
            self.unhover()
            return
        obj = self._object(item.name)
        if obj is None:
            return
        from .timeline_hover import HoverLook

        if self._hover is None:
            self._hover = HoverLook()
        self._hover.show(obj)

    def unhover(self, item=None):
        if self._hover is not None and (item is None or self._hover.name == item.name):
            self._hover.clear()

    def hovered(self):
        """Name of the step lit up in the 3D view, or None (tests)."""
        return self._hover.name if self._hover is not None else None

    def begin_drag(self, button):
        """A step's button (or a group's header: the whole group) starts being dragged."""
        self.unhover()
        line = QtWidgets.QFrame(self._inner)
        line.setProperty("role", "drop")
        line.resize(3, ICON + 8)
        line.show()
        line.raise_()
        doc = _doc()
        # What each step uses, to know where it may go (read once per drag).
        self._move_timeline = ops.timeline(doc) if doc is not None else self._timeline
        self._drag = (button, line)
        button.setCursor(QtCore.Qt.ClosedHandCursor)

    def _plan(self, button, slot):
        """What dropping the dragged step (or group) at ``slot`` would do."""
        if isinstance(button, _GroupButton):
            return core.plan_group_move(self._move_timeline, button.gid, slot)
        return core.plan_move(self._move_timeline, button.item.name, slot)

    def _drop_x(self, slot):
        if not self._slots:
            return 0
        for widget, left, _right in self._slots:
            if left >= slot:
                return self._edge(widget, True)
        return self._edge(self._slots[-1][0], False)

    @staticmethod
    def _edge(widget, before):
        """Just before or just after a step in the row."""
        box = widget.geometry()
        return box.left() - 2 if before != mirror.on() else box.right() + 2

    def drag_to(self, global_pos):
        if self._drag is None:
            return
        button, line = self._drag
        slot = self._slot_at(global_pos)
        plan = self._plan(button, slot)
        refused = bool(not plan.ok and plan.reason)
        line.setProperty("refused", "true" if refused else "false")
        line.style().unpolish(line)
        line.style().polish(line)
        line.move(self._drop_x(slot) - 1, 2)
        if refused:
            QtWidgets.QToolTip.showText(global_pos, plain_tip.plain(plan.reason), self)
        else:
            QtWidgets.QToolTip.hideText()

    def cancel_drag(self):
        if self._drag is None:
            return
        button, line = self._drag
        self._drag = None
        try:
            button.unsetCursor()
            line.hide()
            line.deleteLater()
        except RuntimeError:
            pass
        QtWidgets.QToolTip.hideText()

    def end_drag(self, global_pos):
        if self._drag is None:
            return
        button, line = self._drag
        self._drag = None
        button.unsetCursor()
        slot = self._slot_at(global_pos)
        group = button.gid if isinstance(button, _GroupButton) else None
        name = None if group else button.item.name
        doc = _doc()
        plan = self._plan(button, slot)
        if not plan.ok:
            line.deleteLater()
            if plan.reason:
                self._refuse(slot, plan.reason, global_pos)
            return
        line.deleteLater()
        if doc is None or not _ready():
            return
        try:
            if group:
                _moving(self._shown_name(None), lambda: ops.move_group(doc, group, slot))
            else:
                _moving(self._shown_name(name), lambda: ops.move(doc, name, slot))
        except ops.TimelineError as exc:
            self._refuse(slot, str(exc), global_pos)
            return
        self.refresh(force=True)
        if name:
            self.select([name])

    def _refuse(self, slot, reason, global_pos):
        """Fusion: a red mark where the step cannot go, and why."""
        hint = QtWidgets.QFrame(self._inner)
        hint.setProperty("role", "drop")
        hint.setProperty("refused", "true")
        hint.setToolTip(plain_tip.plain(reason))
        hint.resize(3, ICON + 8)
        hint.move(self._drop_x(slot) - 1, 2)
        hint.show()
        self._drop_hint = (hint, reason)
        # next to the pointer, and once more a moment later (the tip of a drop is hidden at
        # once by the mouse still moving: the book parity run saw "nothing happens")
        try:
            from . import commands

            commands.tell(reason)
        except Exception:
            QtWidgets.QToolTip.showText(global_pos, plain_tip.plain(reason), self)
        _remember("info", "timeline: %s" % reason)  # no-tr

        def clear():
            try:
                hint.deleteLater()
            except RuntimeError:
                pass
            if self._drop_hint and self._drop_hint[0] is hint:
                self._drop_hint = None

        QtCore.QTimer.singleShot(2500, clear)

    def refusal(self):
        """The reason of the last refused move while it is shown (tests)."""
        return self._drop_hint[1] if self._drop_hint else ""

    def move_group(self, gid, slot):
        """Programmatic move of a whole group (same rules as dragging its header). Returns
        the refusal or ''."""
        doc = _doc()
        try:
            _moving(tr("the group"), lambda: ops.move_group(doc, gid, slot))
        except ops.TimelineError as exc:
            return str(exc)
        self.refresh(force=True)
        return ""

    def move_step(self, name, slot):
        """Programmatic move (same rules as dragging). Returns the refusal or ''."""
        doc = _doc()
        try:
            _moving(self._shown_name(name), lambda: ops.move(doc, name, slot))
        except ops.TimelineError as exc:
            return str(exc)
        self.refresh(force=True)
        return ""

    # -- actions on steps ---------------------------------------------------------
    def _object(self, name):
        doc = _doc()
        return doc.getObject(name) if doc is not None else None

    def edit(self, name):
        if self._object(name) is None:
            return
        own = _own_step_of_dialog(name)
        if own:
            # The step is the open dialog's own (not finished yet): "editing" it would
            # first end that dialog, and a dialog that cannot finish (a value that does
            # not fit) is cancelled, which removes the step. Book parity report, bug 20:
            # "Edit Feature on a Gear step opened nothing and the step vanished".
            from . import commands

            commands.tell(
                tr("{command} is still open for this step: finish it with OK (or Cancel) in its "
                "dialog first.", command=own)
            )
            return
        if not _ready():
            return
        obj = self._object(name)  # finishing the open command may have removed it
        if obj is None:
            return
        try:
            body = ops.body_of(obj)
            if body is not None:
                components.activate_body(body)  # and its component
                if components.is_claimed(obj):
                    # (assembly context) a step listed in another component's timeline
                    # than its body's: that component stays the active one, as in Fusion
                    components.keep_active(obj.Document, components.step_home(obj, body))
        except Exception:
            pass
        from . import taskui

        # the feature's Fission 180 dialog (EDITORS), else FreeCAD's; the marker rolls to the
        # step while it is edited (edit_rollback)
        taskui.edit_object(obj)
        self.refresh(force=True)

    def edit_profile(self, name):
        obj = self._object(name)
        sketch = ops.profile_sketch(obj) if obj is not None else None
        if sketch is not None:
            self.edit(sketch.Name)

    def suppress_selected(self, on):
        """Suppress Features / Unsuppress Features on every selected step."""
        doc = _doc()
        if doc is None or not self._selected or not _ready():
            return
        names = list(self._selected)
        words = self._called(names)
        words = tr("Suppressing {steps}", steps=words) if on else tr("Unsuppressing {steps}", steps=words)
        in_pieces_ui.operate(doc, words, lambda: ops.suppress_many(doc, names, on), button=tr("Cancel"))
        self.refresh(force=True)

    def toggle_suppress(self, name):
        doc = _doc()
        if doc is None or not _ready():
            return
        off = ops.is_suppressed(doc.getObject(name))
        words = self._called([name])
        words = tr("Unsuppressing {steps}", steps=words) if off else tr("Suppressing {steps}", steps=words)
        with_it = in_pieces_ui.operate(doc, words, lambda: ops.toggle_suppress(doc, name), button=tr("Cancel"))
        if with_it:
            _remember(
                "info",
                "timeline: %s also switched for %s" % (name, ", ".join(with_it)),  # no-tr
            )
        self.refresh(force=True)

    def delete(self, names):
        doc = _doc()
        if doc is None or not names or not _ready():
            return
        Gui.Selection.clearSelection()
        with deleted_need.watch(doc):
            words = tr("Deleting {steps}", steps=self._called(names))
            in_pieces_ui.operate(doc, words, lambda: ops.delete(doc, names), button=tr("Cancel"))
        self._selected = []
        self.refresh(force=True)

    def delete_selected(self):
        if self._selected:
            _later(self.delete, list(self._selected))

    def rename(self, name):
        """Fusion: the name becomes editable in place; Enter keeps it, Esc cancels."""
        if not _ready():  # a rename is an undo step: never inside a command's own step
            return
        button = self.button(name)
        if button is None:
            return
        self._cancel_editor()
        text = button.item.display
        width = max(140, button.fontMetrics().horizontalAdvance(text) + 24)
        top_left = self.mapFromGlobal(button.mapToGlobal(QtCore.QPoint(0, 0)))
        x = max(0, min(top_left.x(), self.width() - width))
        rect = QtCore.QRect(x, max(0, top_left.y()), width, button.height())
        self._editor = InlineEditor(
            self, rect, text, lambda t, n=name: self._renamed(n, t), "Fission180TimelineRename"
        )

    def _renamed(self, name, text):
        self._editor = None
        doc = _doc()
        try:
            item = self._timeline.find(name) if self._timeline is not None else None
            if item is not None and (text or "").strip() == item.display:
                text = None  # Enter on the name shown: no rename ("Extrude 1" stays a number)
            if doc is not None and text is not None:
                ops.rename(doc, name, text)
        except Exception as exc:
            warn("rename: %s" % exc)
        self.refresh(force=True)

    def _cancel_editor(self):
        if self._editor is not None:
            editor = self._editor
            self._editor = None
            editor.on_commit = lambda _t: None
            editor.cancel()

    # -- groups ------------------------------------------------------------------
    def toggle_group(self, gid):
        if core.marker_in_group(self._timeline, gid):
            # Fusion's marker stands before or after a collapsed group, never in it.
            _tell(
                tr("The history marker is inside this group, so it stays open. Move the marker "
                "before or after the group to close it.")
            )
            self._open_groups.add(gid)  # it shows open; it stays so once the marker leaves
            return
        if gid in self._open_groups:
            self._open_groups.discard(gid)
        else:
            self._open_groups.add(gid)
        self.refresh(force=True)

    def roll_after_group(self, gid):
        """Roll History Marker Here on a group: the marker goes right after its last step."""
        members = core.group_members(self._timeline, gid)
        if members:
            self.roll_here(members[-1].name)

    def group_selected(self):
        doc = _doc()
        if doc is None or not _ready():
            return
        gid = ops.group(doc, list(self._selected))
        self._open_groups.discard(gid)  # Fusion shows a new group closed
        self.refresh(force=True)

    def group_button(self, gid):
        for widget, _l, _r in self._slots:
            if isinstance(widget, _GroupButton) and widget.gid == gid:
                return widget
        return None

    def ungroup(self, gid):
        doc = _doc()
        if doc is not None and _ready():
            ops.ungroup(doc, gid)
            self._open_groups.discard(gid)
            self.refresh(force=True)

    def rename_group(self, gid):
        if not _ready():
            return
        header = self.group_button(gid)
        if header is None:
            return
        self._cancel_editor()
        top_left = self.mapFromGlobal(header.mapToGlobal(QtCore.QPoint(0, 0)))
        width = max(140, header.fontMetrics().horizontalAdvance(header.name) + 24)
        x = max(0, min(top_left.x(), self.width() - width))
        rect = QtCore.QRect(x, max(0, top_left.y()), width, header.height())
        self._editor = InlineEditor(
            self,
            rect,
            header.name,
            lambda t: self._group_renamed(gid, t),
            "Fission180TimelineRename",
        )

    def _group_renamed(self, gid, text):
        self._editor = None
        doc = _doc()
        try:
            if doc is not None and text is not None:
                ops.rename_group(doc, gid, text)
        except Exception as exc:
            warn("rename group: %s" % exc)
        self.refresh(force=True)

    def suppress_group(self, gid, on):
        doc = _doc()
        if doc is None or not _ready():
            return
        words = tr("Suppressing the group") if on else tr("Unsuppressing the group")
        names = ops.group_members(doc, gid)
        in_pieces_ui.operate(doc, words, lambda: ops.suppress_many(doc, names, on), button=tr("Cancel"))
        self.refresh(force=True)

    def _group_menu(self, header, global_pos):
        members = [i.name for i in header.members]
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180TimelineGroupMenu")
        actions = {}
        doc = _doc()
        objs = [doc.getObject(n) for n in members] if doc else []
        any_on = any(o is not None and not ops.is_suppressed(o) for o in objs)

        def add(text, fn, enabled=True):
            action = menu.addAction(text)
            action.setEnabled(enabled)
            actions[action] = fn

        add(
            tr("Collapse Group") if header.opened else tr("Expand Group"),
            lambda: self.toggle_group(header.gid),
            not (header.opened and header.holds_marker),
        )
        menu.addSeparator()
        add(
            tr("Suppress Features") if any_on else tr("Unsuppress Features"),
            lambda: self.suppress_group(header.gid, any_on),
        )
        add(tr("Roll History Marker Here"), lambda: self.roll_after_group(header.gid))
        menu.addSeparator()
        add(tr("Rename"), lambda: self.rename_group(header.gid))
        add(tr("Ungroup"), lambda: self.ungroup(header.gid))
        add(tr("Delete"), lambda: self.delete(members))
        self._busy += 1
        try:
            chosen = menu.exec_(global_pos)
        finally:
            self._busy -= 1
        if chosen in actions:
            _later(actions[chosen])

    def find_in_browser(self, name):
        from . import browser_ui, commands

        if browser_ui.find(name):
            return
        # (a step with no row of its own, a Remove of a body: the click did nothing, silent)
        item = self._timeline.find(name) if self._timeline is not None else None
        title = item.display if item is not None else name
        commands.tell(tr("{step} has no row in the browser: only the timeline lists it.", step=title))

    def find_in_window(self, name):
        obj = self._object(name)
        if obj is None or not _ready():  # the selection it makes is not a pick
            return
        target = obj
        visible = getattr(obj.ViewObject, "Visibility", False) if obj.ViewObject else False
        if not visible:
            target = ops.body_of(obj) or obj
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(target.Document.Name, target.Name)
        Gui.SendMsgToActiveView("ViewSelection")

    # -- menus ---------------------------------------------------------------------
    def _settings(self):
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180TimelineSettings")
        to_end = menu.addAction(tr("Roll History Marker to End"))
        to_end.setEnabled(not self._timeline.at_end)
        # No "Hide Timeline" (Fusion has none): with the menu bar hidden a beginner could
        # not get it back.
        groups = {i.group for i in self._items if i.group}
        menu.addSeparator()
        expand = menu.addAction(tr("Expand All Groups"))
        expand.setEnabled(bool(groups - self._open_groups))
        collapse = menu.addAction(tr("Collapse All Groups"))
        collapse.setEnabled(bool(groups & self._open_groups))
        menu.addSeparator()
        # Fusion's timeline settings switch the design to direct modeling too (it asks).
        no_history = menu.addAction(tr("Do Not Capture Design History"))
        no_history.setEnabled(_doc() is not None and not _base_feature_open())
        swatch = _swatch_entry(menu)  # (wave 7, looks: Fusion's Component Color Swatch)

        def chose(chosen):
            if swatch is not None and chosen is swatch:
                _later(Gui.runCommand, "Fission180_ComponentColorSwatch")
            if chosen is no_history:
                _later(Gui.runCommand, "Fission180_DoNotCaptureDesignHistory")
            if chosen is to_end:
                _later(self.roll_to_end)
            elif chosen is expand:
                self._open_groups |= groups
                _later(self.refresh, True)
            elif chosen is collapse:
                self._open_groups -= groups
                _later(self.refresh, True)

        def closed():
            self._busy = max(0, self._busy - 1)
            menu.deleteLater()

        # A plain pop-up (not exec_: that waits inside the button's click until an entry
        # is taken, which froze whatever had pressed the button from a script or a remote
        # hand: the book parity run could only open it with a real click).
        menu.triggered.connect(chose)
        menu.aboutToHide.connect(closed)
        self._busy += 1  # no rebuild under an open menu
        button = self.findChild(QtWidgets.QToolButton, "Fission180Timeline_settings")
        if button is not None:
            menu.popup(
                mirror.below(button, menu, -menu.sizeHint().height())
            )
        else:
            menu.popup(pointer.global_pos())

    def _menu(self, button, global_pos):
        item = button.item
        if item.name not in self._selected:
            self._selected = [item.name]
            # A right-click is not a pick: with a command waiting for picks (Fillet
            # takes whole features) it would have used this step. The command ends
            # when a menu entry runs (_ready).
            if not _command_open():
                self._push_selection()
            self._update_selection_look()
        obj = self._object(item.name)
        if obj is None:
            return
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180TimelineMenu")
        actions = {}

        def add(text, fn, enabled=True, icon=None):
            action = menu.addAction(ui_icon(icon), text) if icon else menu.addAction(text)
            action.setEnabled(enabled)
            actions[action] = fn
            return action

        first = {"sketch": tr("Edit Sketch"), "component": tr("Activate")}.get(item.kind, tr("Edit Feature"))
        edit = add(first, lambda: self.edit(item.name))
        font = edit.font()
        font.setBold(True)
        edit.setFont(font)
        profile = ops.profile_sketch(obj)
        if profile is not None:
            add(tr("Edit Profile Sketch"), lambda: self.edit_profile(item.name))
        for text, fn, enabled in _menu_extras(obj):  # a Derive's Update Derive, Break Link
            add(text, lambda f=fn: f(obj), enabled and len(self._selected) == 1)
        menu.addSeparator()
        many = len(self._selected) > 1
        if many:  # Fusion: Suppress Features works on the whole selection
            suppress = add(
                tr("Unsuppress Features") if item.suppressed else tr("Suppress Features"),
                lambda: self.suppress_selected(not item.suppressed),
                ops.can_suppress(obj),
            )
        else:
            suppress = add(
                tr("Unsuppress Features") if item.suppressed else tr("Suppress Features"),
                lambda: self.toggle_suppress(item.name),
                ops.can_suppress(obj),
            )
        why = ops.why_not_suppress(obj, self._timeline)
        if why:  # a greyed entry says why
            suppress.setToolTip(plain_tip.plain(why))
            suppress.setStatusTip(why)
            menu.setToolTipsVisible(True)
        from . import configurations_ui

        if configurations_ui.offers_configure(obj):  # (only with a configuration table)
            add(tr("Configure"), lambda: configurations_ui.configure_object(obj), not many)
        add(tr("Roll History Marker Here"), lambda: self.roll_here(item.name), not many)
        menu.addSeparator()
        add(tr("Rename"), lambda: self.rename(item.name), not many)
        add(tr("Delete"), lambda: self.delete(list(self._selected)), True, "delete")
        menu.addSeparator()
        add(tr("Find in Browser"), lambda: self.find_in_browser(item.name), not many)
        add(tr("Find in Window"), lambda: self.find_in_window(item.name), not many)
        if many:
            menu.addSeparator()
            ok, _reason = core.can_group(self._timeline, self._selected)
            add(tr("Create Group"), self.group_selected, ok)  # Fusion's name (Autodesk help)
        self._busy += 1  # no rebuild under an open menu
        try:
            chosen = menu.exec_(global_pos)
        finally:
            self._busy -= 1
        if chosen in actions:
            _later(actions[chosen])


def _menu_extras(obj):
    """[(text, fn(obj), enabled)] a feature module adds to a step's menu (taskui.MENU_EXTRAS)."""
    from . import taskui

    found = []
    for text, fn, enabled in taskui.MENU_EXTRAS.get(ops.type_key(obj), []):
        try:
            on = bool(enabled(obj))
        except Exception:
            on = False
        found.append((text, fn, on))
    return found


def _hidden_steps(doc, timeline, active):
    """Names of the steps the active component hides (none when the root is active)."""
    return ops.hidden_for(doc, timeline, active)


def _ensure_dock():
    global _dock
    if _dock is None:
        main = Gui.getMainWindow()
        _dock = QtWidgets.QDockWidget(tr("Timeline"), main)
        _dock.setObjectName("Fission180TimelineDock")
        _dock.setTitleBarWidget(QtWidgets.QWidget())  # no title bar, like Fusion
        _dock.setFeatures(QtWidgets.QDockWidget.NoDockWidgetFeatures)
        _dock.setWidget(TimelineWidget())
        main.addDockWidget(QtCore.Qt.BottomDockWidgetArea, _dock)
    return _dock


def widget():
    return _dock.widget() if _dock is not None else None


def stop_playback():
    """Fusion: starting a command stops the playback. The playback's own step looks for an
    open command only every 0.45 s: a command opened and cancelled between two steps left
    it playing on after Cancel (timeline_browser_qa P4, at CI's full speed). taskui calls
    this when a Fission 180 dialog opens."""
    try:
        w = widget()
        timer = getattr(w, "_play_timer", None) if w is not None else None
        if timer is not None and timer.isActive():
            timer.stop()
            log("timeline: playback stopped by a command")
    except RuntimeError:
        pass  # (the timeline went with its window)
    except Exception as exc:
        warn("timeline playback: %s" % exc)


def find(name):
    """Select a step in the timeline (Find in Timeline)."""
    w = widget()
    if w is None:
        return False
    resting, w._resting = w._resting, False  # (Find reads the design, even resting)
    try:
        w.refresh()
        w.select([name])
    finally:
        w._resting = resting
    return bool(w.selected())


_REST = {"on": False}  # Quest: the timeline rests while VR's X panel is closed (rest)


def rest(on):
    """Quest (vr_windows.REST_WHILE_X_CLOSED): the timeline rests while VR's X panel is closed
    (on), and reads the design again when it opens (TimelineWidget.rest); a timeline made later
    starts resting too. Never raises."""
    _REST["on"] = bool(on)
    w = widget()
    if w is None:
        return
    try:
        w.rest(on)
    except RuntimeError:
        pass  # (the window is closing)
    except Exception as exc:
        warn("timeline: %s" % exc)


# Pages that have no timeline while they are in front (Home, a drawing): {reason: True}. The
# timeline is hidden while any holds it and comes back when the last one lets go, if it was
# shown (or asked to show) meanwhile. One place decides, so Home and the Drawing workspace
# do not undo each other (Luca, 2026-11-10: "going from the document to home keeps the
# browser and timeline open").
_HOLDS = {}
_SHOW_AFTER = [False]


def hold(reason, on):
    """`reason`'s page is in front (on) or not: the timeline away / back. What follows an Undo or a
    recompute still runs (TimelineWidget.away). Never raises."""
    try:
        dock = _ensure_dock()
        if on:
            if not _HOLDS:
                _SHOW_AFTER[0] = dock.isVisible()
            _HOLDS[reason] = True
            if dock.isVisible() or not dock.widget().watching():  # (started with this page in front: never shown yet)
                dock.widget().away()
                dock.hide()
        elif _HOLDS.pop(reason, None) and not _HOLDS and _SHOW_AFTER[0]:
            _SHOW_AFTER[0] = False
            show()
    except RuntimeError:
        pass  # (the window is closing)
    except Exception as exc:
        warn("timeline: %s" % exc)


def held():
    """The pages holding the timeline away (tests)."""
    return dict(_HOLDS)


def show():
    dock = _ensure_dock()
    if _HOLDS:
        _SHOW_AFTER[0] = True  # shown once the page that has no timeline goes
        return
    dock.show()
    dock.widget().start()


def hide():
    if _dock is not None:
        _dock.widget().away()
        _dock.hide()


def off():
    """Fission 180's interface goes away: the timeline, and all it watches."""
    if _dock is not None:
        _dock.widget().stop()
        _dock.hide()


hide_timeline = hide


def toggle():
    dock = _ensure_dock()
    if dock.isVisible():
        hide()
    else:
        show()


def _swatch_entry(menu):
    """Fusion's "Component Color Swatch" in the timeline's Settings menu (a tick while on):
    the entry, or None when the command is not there (component_colors_ui, wave 7 looks)."""
    try:
        if "Fission180_ComponentColorSwatch" not in Gui.listCommands():
            return None
        from . import component_colors_ui

        menu.addSeparator()
        action = menu.addAction(tr("Component Color Swatch"))
        action.setCheckable(True)
        action.setChecked(bool(component_colors_ui.swatch_on()))
        return action
    except Exception:
        return None
