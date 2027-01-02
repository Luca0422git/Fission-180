# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ANIMATION TIMELINE along the bottom of the ANIMATION workspace (it takes the place of the
design timeline there): transport buttons, a ruler in seconds with the scratch zone left of 0,
the playhead, one row per component with its actions as bars (plus a View row and a Callouts
row), and the storyboards as tabs. Spec: docs/fission180/parity/animation.md.

    click or drag on the ruler / an empty row   move the playhead (0 and the scratch zone:
                                                nothing is recorded there)
    drag a bar                                  move the action in time (several selected:
                                                they move together)
    drag over empty rows                        a box: selects the bars it touches (Ctrl:
                                                adds them); a click there moves the playhead
    drag a bar's end                            make it longer or shorter (several selected:
                                                all of them, the other end of them stays)
    double-click a bar / right-click > Edit Start/End   type its times
    click a bar, Del                            delete it (Ctrl+click picks several)
    Ctrl+C, Ctrl+V, Ctrl+A                      copy the selected bars, paste them at the
                                                playhead, select all (right-click: also Paste
                                                Reversed; on a row's name: onto that component)
    Ctrl+wheel, Shift+wheel                     zoom the ruler at the mouse, move along it
    Space                                       play / pause
    a tab                                       show that storyboard; right-click: Rename,
                                                Copy, Paste, Duplicate, Reverse, Delete; drag
                                                to reorder
    +                                           New Storyboard

Times snap to tenths of a second. Every change is one undo step (animation_ui.edit).
"""

import sys

import FreeCAD as App
import FreeCADGui as Gui

from . import animation, animation_ui as ui, animation_view, commands, log, ui_icon, warn
from . import animation_core as core
from .compat import QtCore, QtGui, QtWidgets
from . import layout_items, mirror
from .i18n import tfmt, tr, trn

LABEL_W = 170
SCRATCH_W = 46
RIGHT_PAD = 14
RULER_H = 22
ROW_H = 22
BAR_PAD = 4
EDGE = 6  # pixels at a bar's end that take a resize
DRAG_START = 3  # pixels a press must move to be a drag
MARGINS = (6, 3, 6, 3)  # round the panel's parts (left, top, right, bottom)
MIN_ROWS = 3
ICON = 18
# In a VR headset the timeline is a picture on the X panel (vr_windows), clicked with a laser: laid
# out this wide, whatever the window's width (for_headset; vr_panels_core.ANIMATION_PX_PER_M pixels
# a metre: 40 cm), with more room at a bar's ends and for a hand that jerks at the trigger
VR_W = 640
VR_EDGE = 12
VR_DRAG_START = 9
VR_ROWS = 6  # at most this many rows of bars in sight (the right stick scrolls the rest)
VR_ICON = 26  # its buttons' pictures (18 in the window)
VR_H = 256  # the bar's height then: all it may need, so the 3D view above keeps its size
COLOURS = {
    "transform": "#3fa9f5",
    "visibility": "#f2c440",
    "view": "#b58af5",
    "callout": "#3cc46a",
}

_dock = None


def _doc():
    return App.ActiveDocument


def _palette():
    from . import theme

    if theme.is_neon():
        return theme.palette()  # Neon Lights: DARK's keys in the look's colours
    return theme.LIGHT if theme.is_light() else theme.DARK


def _style():
    """The buttons under the pointer and what is on, in the look's own colours: without it Qt's
    white stood behind their white pictures."""
    p, one = _palette(), "#Fission180AnimationTimeline QToolButton"
    rule = "%s { background: %s; border: none; border-radius: 2px; }"  # no-tr
    return "\n".join((rule % (one + ":hover", p["hover"]),
                      rule % ("%s:pressed, %s:checked" % (one, one), p["active"])))  # no-tr


def _neon_on():
    from . import theme

    return theme.is_neon()


def _chamfered(rect, cut=4.0):
    """A bar's shape in Neon Lights: two corners cut."""
    c = min(cut, rect.height() / 2.0, rect.width() / 2.0)
    return QtGui.QPolygonF(
        [
            QtCore.QPointF(rect.left(), rect.top() + c),
            QtCore.QPointF(rect.left() + c, rect.top()),
            QtCore.QPointF(rect.right(), rect.top()),
            QtCore.QPointF(rect.right(), rect.bottom() - c),
            QtCore.QPointF(rect.right() - c, rect.bottom()),
            QtCore.QPointF(rect.left(), rect.bottom()),
        ]
    )


def _from_to(start, end):
    """When an action is, in words (`end` None: until the storyboard ends)."""
    if end is None:
        return tr("{start} to the end", start=core.time_text(start))
    return tr("{start} to {end}", start=core.time_text(start), end=core.time_text(end))


def _later(fn, *args):
    def run():
        try:
            fn(*args)
        except core.AnimationError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("animation timeline: %s" % exc)

    QtCore.QTimer.singleShot(0, run)


class Canvas(QtWidgets.QWidget):
    """The ruler, the rows and the bars, drawn by hand."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Fission180AnimationCanvas")
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.ClickFocus)
        self.board = core.new_storyboard(animation.FIRST)
        self.rows = []
        self.labels = {}
        self.playhead = 0.0
        self.span = core.DEFAULT_SPAN
        self.zoom = 1.0  # Ctrl+wheel: how much bigger than the whole ruler
        self.first = 0.0  # the time at the ruler's left end (Shift+wheel, the scroll bar)
        self.zoomed = lambda: None  # (the panel's scroll bar follows)
        self.selected = set()
        self._box = None  # a selection box being dragged over empty rows
        self._drag = None  # {"id", "part", "x", "start", "end", "moved", "now": (start, end)}
        self._scrub = False
        self.edge, self.drag_start = EDGE, DRAG_START  # (wider for a laser: TimelinePanel.for_headset)
        self.setMinimumHeight(RULER_H + MIN_ROWS * ROW_H + 2)

    # -- what it shows ----------------------------------------------------------------------
    def set_board(self, board, labels, playhead):
        self.board = board
        self.rows = core.rows(board)
        self.labels = labels
        moved = abs(self.playhead - float(playhead)) > 1e-9
        self.playhead = float(playhead)
        if self._drag is None:
            self.span = core.ruler_span(dict(board, playhead=playhead))
            self.look_at(self.first)
        seen = self.span / self.zoom
        if moved and not self._scrub and not self.first <= self.playhead <= self.first + seen:
            self.look_at(self.playhead - seen / 10.0)  # (playing, a button: it stays in sight)
        ids = {a["id"] for a in board["actions"]}
        self.selected &= ids
        self.setMinimumHeight(RULER_H + max(MIN_ROWS, len(self.rows)) * ROW_H + 2)
        self.update()

    # -- geometry (also for the tests) ------------------------------------------------------
    def zero_x(self):
        return LABEL_W + SCRATCH_W

    def pixels_per_second(self):
        whole = max(1.0, (self.width() - self.zero_x() - RIGHT_PAD) / float(self.span))
        return whole * self.zoom

    def look_at(self, first):
        """The ruler from the time `first` on (as far as it goes)."""
        self.first = core.scroll_ruler(self.span, self.zoom, first)
        self.zoomed()
        self.update()

    def zoom_by(self, factor, t):
        self.zoom, self.first = core.zoom_ruler(self.span, self.zoom, self.first, factor, t)
        self.zoomed()
        self.update()

    def wheelEvent(self, event):
        """Ctrl+wheel zooms the ruler at the mouse, Shift+wheel moves along it; the wheel alone
        scrolls the rows."""
        try:
            keys = event.modifiers()
            turn = event.angleDelta().y() or event.angleDelta().x()
            if keys & QtCore.Qt.ControlModifier:
                x = max(self.zero_x(), event.position().x())
                t = self.first + (x - self.zero_x()) / self.pixels_per_second()
                self.zoom_by(1.25 ** (turn / 120.0), t)
                event.accept()
                return
            if keys & QtCore.Qt.ShiftModifier or not event.angleDelta().y():
                self.look_at(self.first - turn / 120.0 * self.span / self.zoom / 10.0)
                event.accept()
                return
        except Exception as exc:
            warn("animation timeline: %s" % exc)
        event.ignore()

    def time_x(self, t):
        """The x of a time on the ruler (widget pixels)."""
        return self.zero_x() + (float(t) - self.first) * self.pixels_per_second()

    def time_at(self, x):
        """The time under an x, snapped to the ruler's small marks (the scratch zone: 0)."""
        if x <= self.zero_x():
            return 0.0
        return core.snap(self.first + (x - self.zero_x()) / self.pixels_per_second())

    def playhead_x(self):
        """Where the playhead is drawn: in the middle of the scratch zone at time 0."""
        if core.in_scratch(self.playhead):
            return LABEL_W + SCRATCH_W / 2.0
        return self.time_x(self.playhead)

    def row_y(self, row):
        """The top of a row (widget pixels), or None."""
        if row not in self.rows:
            return None
        return RULER_H + self.rows.index(row) * ROW_H

    def _span_of(self, act):
        start, end = float(act["start"]), act.get("end")
        drag = self._drag
        if drag is not None and drag.get("now"):
            if drag.get("group") and drag["part"] != "body" and act["id"] in drag["group"]:
                acts = [core.action(self.board, i) for i in drag["group"]]
                temp = {"actions": [dict(a) for a in acts if a is not None]}
                self._stretch(temp, drag)
                moved = core.action(temp, act["id"])
                start, end = float(moved["start"]), moved.get("end")
            elif drag.get("group") and act["id"] in drag["group"]:
                # (every selected bar follows the one dragged, as they will move)
                first = min(
                    float(a["start"])
                    for a in (core.action(self.board, i) for i in drag["group"])
                    if a is not None
                )
                shift = max(drag["now"][0] - drag["start"], -first)
                start += shift
                end = None if end is None else float(end) + shift
            elif drag["id"] == act["id"]:
                start, end = drag["now"]
        if end is None:  # a callout shown to the end: its bar runs to the end of the ruler
            end = max(self.span, float(start))
        return float(start), float(end)

    def bar_rect(self, action_id):
        """The rectangle of an action's bar (an instant one is a marker 10 px wide)."""
        act = core.action(self.board, action_id)
        if act is None:
            return None
        y = self.row_y(core.row_of(act))
        if y is None:
            return None
        start, end = self._span_of(act)
        x0, x1 = self.time_x(start), self.time_x(end)
        if x1 - x0 < 10:
            mid = (x0 + x1) / 2.0
            x0, x1 = mid - 5, mid + 5
        return QtCore.QRect(int(x0), int(y + BAR_PAD), int(x1 - x0), ROW_H - 2 * BAR_PAD)

    def _hit(self, pos):
        """(action id, "start" / "end" / "body") under a point, or None. The bar drawn last
        (on top) wins."""
        if pos.x() < self.zero_x() - 7:
            return None  # (a bar of a zoomed ruler goes on under the names)
        for act in reversed(core.ordered(self.board)):
            rect = self.bar_rect(act["id"])
            if rect is None or not rect.adjusted(-2, -2, 2, 2).contains(pos):
                continue
            instant = act.get("end") is not None and float(act["end"]) - float(act["start"]) < 1e-9
            edge = self.edge
            if instant or rect.width() < 3 * edge:
                part = "body"
                if not instant and rect.width() >= 2 * edge:
                    part = "start" if pos.x() < rect.center().x() else "end"
                if act.get("end") is None and part == "end":
                    part = "body"
                return act["id"], part
            if pos.x() <= rect.left() + edge:
                return act["id"], "start"
            if pos.x() >= rect.right() - edge and act.get("end") is not None:
                return act["id"], "end"
            return act["id"], "body"
        return None

    # -- painting ---------------------------------------------------------------------------
    def paintEvent(self, event):
        try:
            self._paint()
            box = self._box
            if box is not None and box["moved"]:
                painter = QtGui.QPainter(self)
                colour = QtGui.QColor(_palette().get("accent", "#3fa9f5"))
                painter.setPen(QtGui.QPen(colour, 1, QtCore.Qt.DashLine))
                fill = QtGui.QColor(colour)
                fill.setAlpha(40)
                painter.setBrush(fill)
                painter.drawRect(
                    QtCore.QRect(QtCore.QPoint(int(box["x0"]), int(box["y0"])),
                                 QtCore.QPoint(int(box["x1"]), int(box["y1"]))).normalized()
                )
                painter.end()
        except Exception as exc:
            warn("animation timeline: %s" % exc)

    def _paint(self):
        colours = _palette()
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, False)
        w, h = self.width(), self.height()
        painter.fillRect(0, 0, w, h, QtGui.QColor(colours["chrome"]))
        text = QtGui.QColor(colours["text"])
        dim = QtGui.QColor(colours["text_dim"])
        line = QtGui.QColor(colours["line"])
        zero = self.zero_x()
        # the scratch zone
        painter.fillRect(LABEL_W, 0, SCRATCH_W, h, QtGui.QColor(colours["header"]))
        hatch = QtGui.QBrush(line, QtCore.Qt.BDiagPattern)
        painter.fillRect(LABEL_W, RULER_H, SCRATCH_W, h - RULER_H, hatch)
        icon = ui_icon("anim_scratch")
        if icon is not None and not icon.isNull():
            icon.paint(painter, QtCore.QRect(LABEL_W + (SCRATCH_W - 16) // 2, 3, 16, 16))
        # rows
        for index, row in enumerate(self.rows):
            y = RULER_H + index * ROW_H
            if index % 2:
                painter.fillRect(0, y, w, ROW_H, QtGui.QColor(colours["alternate"]))
            painter.setPen(text)
            painter.drawText(
                QtCore.QRect(8, y, LABEL_W - 12, ROW_H),
                int(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft),
                painter.fontMetrics().elidedText(
                    self.labels.get(row, row), QtCore.Qt.ElideRight, LABEL_W - 14
                ),
            )
        if not self.rows:
            painter.setPen(dim)
            painter.drawText(
                QtCore.QRect(zero + 10, RULER_H, w - zero - 20, ROW_H * 2),
                int(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft | QtCore.Qt.TextWordWrap),
                tr("Drag the playhead past 0, then transform or explode components: each change "
                "becomes a bar here."),
            )
        # the ruler
        painter.setPen(line)
        painter.drawLine(0, RULER_H, w, RULER_H)
        painter.drawLine(LABEL_W, 0, LABEL_W, h)
        painter.drawLine(zero, 0, zero, h)
        pps = self.pixels_per_second()
        step = 1
        for step in (1, 2, 5, 10, 20, 30, 60, 120, 300, 600):
            if step * pps >= 34:
                break
        second = 0
        while second <= self.span + 1e-9:
            x = int(self.time_x(second))
            if x < zero:
                second += 1
                continue
            painter.setPen(line)
            painter.drawLine(x, RULER_H - 7, x, RULER_H)
            if second % step == 0:
                painter.setPen(dim)
                painter.drawText(x + 3, RULER_H - 8, "%d" % second)
                painter.setPen(QtGui.QColor(colours["header"]))
                painter.drawLine(x, RULER_H + 1, x, h)
            second += 1
        if pps >= 40:
            painter.setPen(line)
            tenth = 1
            while tenth < self.span * 10:
                if tenth % 10:
                    x = int(self.time_x(tenth / 10.0))
                    if x > w:
                        break
                    if x < zero:
                        tenth += 1
                        continue
                    painter.drawLine(x, RULER_H - (5 if tenth % 5 == 0 else 3), x, RULER_H)
                tenth += 1
        # bars
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        neon = _neon_on()
        # (a zoomed ruler goes on under the names; a light bulb at 0 is as wide as itself)
        painter.setClipRect(zero - (0 if self.first > 0 else 7), 0, w, h)
        for act in core.ordered(self.board):
            rect = self.bar_rect(act["id"])
            if rect is None:
                continue
            colour = QtGui.QColor(COLOURS[act["kind"]])
            picked = act["id"] in self.selected
            if neon:
                # Neon Lights: the bar keeps its kind's hue as a glowing frame on tinted glass
                colour = colour.lighter(125)
                fill = QtGui.QColor(colour)
                fill.setAlpha(150 if picked else 70)
                painter.setPen(
                    QtGui.QPen(QtGui.QColor(colours["primary_hot"]) if picked else colour, 2 if picked else 1.3)
                )
                painter.setBrush(fill)
            else:
                painter.setPen(
                    QtGui.QPen(
                        QtGui.QColor(colours["bright"]) if picked else colour.darker(140),
                        2 if picked else 1,
                    )
                )
                painter.setBrush(colour if picked else colour.darker(115))
            instant = act.get("end") is not None and float(act["end"]) - float(act["start"]) < 1e-9
            if instant:
                c = rect.center()
                r = rect.height() / 2.0
                painter.drawPolygon(
                    QtGui.QPolygonF(
                        [
                            QtCore.QPointF(c.x(), c.y() - r),
                            QtCore.QPointF(c.x() + r, c.y()),
                            QtCore.QPointF(c.x(), c.y() + r),
                            QtCore.QPointF(c.x() - r, c.y()),
                        ]
                    )
                )
            else:
                if neon:
                    painter.drawPolygon(_chamfered(QtCore.QRectF(rect)))
                else:
                    painter.drawRoundedRect(rect, 3, 3)
                if rect.width() > 46:
                    painter.setPen(QtGui.QColor(colours["text"] if neon else "#10151c"))
                    rect.setLeft(max(rect.left(), zero))  # (its name stays in sight)
                    painter.drawText(
                        rect.adjusted(5, 0, -3, 0),
                        int(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft),
                        painter.fontMetrics().elidedText(
                            self._bar_text(act), QtCore.Qt.ElideRight, rect.width() - 8
                        ),
                    )
        # the playhead
        painter.setClipping(False)
        x = int(self.playhead_x())
        if x < zero and not core.in_scratch(self.playhead):
            painter.end()
            return
        accent = QtGui.QColor(colours["primary"] if neon else "#ff5c5c")
        if neon:  # the playhead as a bright beam: a faint wide line under it
            beam = QtGui.QColor(accent)
            beam.setAlpha(70)
            painter.setPen(QtGui.QPen(beam, 6))
            painter.drawLine(x, 4, x, h)
        painter.setPen(QtGui.QPen(accent, 2))
        painter.drawLine(x, 4, x, h)
        painter.setBrush(accent)
        painter.setPen(QtCore.Qt.NoPen)
        painter.drawPolygon(
            QtGui.QPolygonF(
                [
                    QtCore.QPointF(x - 6, 2),
                    QtCore.QPointF(x + 6, 2),
                    QtCore.QPointF(x + 6, 9),
                    QtCore.QPointF(x, 15),
                    QtCore.QPointF(x - 6, 9),
                ]
            )
        )
        painter.end()

    def _bar_text(self, act):
        if act["kind"] == "callout":
            return act.get("text", "")
        return core.title(act)

    # -- the mouse --------------------------------------------------------------------------
    def mousePressEvent(self, event):
        try:
            self._press(event)
        except Exception as exc:
            warn("animation timeline: %s" % exc)

    def _press(self, event):
        pos = event.pos()
        self.setFocus()
        if event.button() != QtCore.Qt.LeftButton:
            return
        ui.pause()
        if ui.dialog_open():
            # (the open command works at the playhead it was started at)
            commands.tell(
                tr("Finish the open command first (OK or Cancel), then move the playhead or a bar.")
            )
            return
        hit = self._hit(pos) if pos.y() > RULER_H else None
        if hit is not None:
            action_id, part = hit
            act = core.action(self.board, action_id)
            if event.modifiers() & QtCore.Qt.ControlModifier:
                self.selected ^= {action_id}
            elif action_id not in self.selected:
                self.selected = {action_id}
            start, end = float(act["start"]), act.get("end")
            group = None
            if action_id in self.selected and len(self.selected) > 1:
                group = sorted(self.selected)  # (Fusion: the selected bars move as one)
            self._drag = {
                "id": action_id,
                "group": group,
                "part": part,
                "x": pos.x(),
                "start": start,
                "end": None if end is None else float(end),
                "moved": False,
                "now": None,
            }
            self.update()
            return
        if pos.y() > RULER_H and pos.x() >= LABEL_W:
            # an empty part of the rows: a drag makes a selection box, a click moves the
            # playhead (on release)
            base = set(self.selected) if event.modifiers() & QtCore.Qt.ControlModifier else set()
            self._box = {"x0": pos.x(), "y0": pos.y(), "x1": pos.x(), "y1": pos.y(),
                         "moved": False, "base": base}
            self.update()
            return
        self.selected = set()
        if pos.x() >= LABEL_W:
            self._scrub = True
            ui.set_playhead(self.time_at(pos.x()))
        self.update()

    def mouseMoveEvent(self, event):
        try:
            self._move(event)
        except Exception as exc:
            warn("animation timeline: %s" % exc)

    def _move(self, event):
        pos = event.pos()
        if self._scrub:
            ui.set_playhead(self.time_at(pos.x()))
            return
        box = self._box
        if box is not None:
            if not box["moved"] and abs(pos.x() - box["x0"]) + abs(pos.y() - box["y0"]) < self.drag_start:
                return
            box["moved"] = True
            box["x1"], box["y1"] = pos.x(), pos.y()
            self.selected = box["base"] | set(self.box_selection(box))
            self.update()
            return
        drag = self._drag
        if drag is None:
            hit = self._hit(pos) if pos.y() > RULER_H else None
            if hit is not None and hit[1] in ("start", "end"):
                self.setCursor(QtCore.Qt.SizeHorCursor)
            elif hit is not None:
                self.setCursor(QtCore.Qt.OpenHandCursor)
            else:
                self.unsetCursor()
            self._tip(hit)
            return
        if not drag["moved"] and abs(pos.x() - drag["x"]) < self.drag_start:
            return
        drag["moved"] = True
        drag["now"] = self._dragged_span(drag, pos.x())
        self._preview_drag()
        self.update()

    def _dragged_span(self, drag, x):
        """The (start, end) a drag gives its action with the mouse at x."""
        shift = (x - drag["x"]) / self.pixels_per_second()
        act = core.action(self.board, drag["id"])
        least = core.min_length(act)
        start, end = drag["start"], drag["end"]
        if drag["part"] == "body":
            new = core.snap(max(0.0, start + shift))
            return new, (None if end is None else new + (end - start))
        if drag["part"] == "start":
            limit = start if end is None else end - least
            new = core.snap(max(0.0, start + shift))
            return (min(new, limit) if end is not None else new), end
        new = core.snap(max(start + least, end + shift))
        return start, max(new, start + least)

    def box_selection(self, box):
        """The ids of the bars a selection box touches."""
        top, bottom = sorted((box["y0"], box["y1"]))
        first = max(0, int((top - RULER_H) // ROW_H))
        last = min(len(self.rows) - 1, int((bottom - RULER_H) // ROW_H))
        rows = set(self.rows[first : last + 1]) if last >= first else set()
        return core.selected_in(
            self.board, rows, self.time_at(box["x0"]), self.time_at(box["x1"])
        )

    def _preview_drag(self):
        """The 3D view follows the bar (or the selected bars) being dragged."""
        drag = self._drag
        doc = _doc()
        if drag is None or drag["now"] is None or doc is None:
            return
        import copy

        temp = copy.deepcopy(self.board)
        if drag.get("group") and drag["part"] != "body":
            self._stretch(temp, drag)
        elif drag.get("group"):
            core.move_actions(temp, drag["group"], drag["now"][0] - drag["start"])
        else:
            act = core.action(temp, drag["id"])
            act["start"], act["end"] = drag["now"]
        animation_view.show(doc, temp, self.playhead)

    def mouseReleaseEvent(self, event):
        try:
            self._release(event)
        except Exception as exc:
            warn("animation timeline: %s" % exc)

    def _release(self, event):
        if event.button() != QtCore.Qt.LeftButton:
            return
        self._scrub = False
        box, self._box = self._box, None
        if box is not None:
            if not box["moved"]:
                self.selected = box["base"]
                ui.set_playhead(self.time_at(box["x0"]))
            self.update()
            return
        drag, self._drag = self._drag, None
        if drag is None:
            return
        if not drag["moved"] or drag["now"] is None:
            if drag.get("group") and not drag["moved"] and not (
                event.modifiers() & QtCore.Qt.ControlModifier
            ):
                self.selected = {drag["id"]}  # (a click, not a drag: that bar alone)
            self.update()
            return
        start, end = drag["now"]
        if abs(start - drag["start"]) < 1e-9 and end == drag["end"]:
            ui.refresh_view()
            self.update()
            return
        action_id = drag["id"]
        if drag.get("group") and drag["part"] != "body":
            _later(self._commit_stretch, drag)
            return
        if drag.get("group"):
            group, shift = drag["group"], start - drag["start"]

            def change_all(board):
                return core.move_actions(board, group, shift)

            _later(self._commit_group, change_all, len(group), shift)
            return
        name = tr("Move Action") if drag["part"] == "body" else tr("Change Action Length")

        def change(board):
            act = core.action(board, action_id)
            if act is None:
                raise core.AnimationError(tr("That action is gone."))
            act["start"], act["end"] = start, end
            return act

        _later(self._commit, name, change, start, end)

    def _commit_group(self, change, count, shift):
        if ui.edit(tr("Move Actions"), change) is not None:
            ui.note(
                trn(
                    "Move Actions: {n} action later by {time}.",
                    "Move Actions: {n} actions later by {time}.",
                    count,
                    time=core.time_text(shift),
                )
                if shift >= 0
                else trn(
                    "Move Actions: {n} action earlier by {time}.",
                    "Move Actions: {n} actions earlier by {time}.",
                    count,
                    time=core.time_text(-shift),
                )
            )

    @staticmethod
    def _stretch(board, drag):
        """The selected bars longer or shorter together, as the end that is dragged says."""
        t = drag["now"][0 if drag["part"] == "start" else 1]
        return core.stretch_actions(board, drag["group"], drag["id"], drag["part"], t)

    def _commit_stretch(self, drag):
        factor = ui.edit(tr("Change Action Length"), lambda board: self._stretch(board, drag))
        if factor is not None:
            ui.note(
                trn(
                    "{n} action takes {percent} % of the time it took.",
                    "{n} actions take {percent} % of the time they took.",
                    len(drag["group"]),
                    percent=round(100 * factor),
                )
            )

    def _commit(self, name, change, start, end):
        if ui.edit(name, change) is not None:
            ui.note(tfmt("{step}: {when}.", step=name, when=_from_to(start, end)))

    def mouseDoubleClickEvent(self, event):
        try:
            hit = self._hit(event.pos()) if event.pos().y() > RULER_H else None
            if hit is not None and event.button() == QtCore.Qt.LeftButton:
                self._drag = None
                _later(self._edit, hit[0])
        except Exception as exc:
            warn("animation timeline: %s" % exc)

    def _edit(self, action_id):
        from . import animation_panels

        animation_panels.open_edit_action(_doc(), action_id)

    def _tip(self, hit):
        if hit is None:
            self.setToolTip("")
            return
        act = core.action(self.board, hit[0])
        if act is None:
            return
        end = act.get("end")
        where = self.labels.get(core.row_of(act), "")
        what = core.title(act)
        if act["kind"] in ("transform", "visibility"):
            what = tr("{action} of {component}", action=what, component=where)
        self.setToolTip(
            tr(
                "{action}: {when}. Drag to move, drag an end to change its length, double-click to "
                "type the times.",
                action=what,
                when=_from_to(act["start"], end),
            )
        )

    def contextMenuEvent(self, event):
        try:
            self._menu(event)
        except Exception as exc:
            warn("animation timeline: %s" % exc)

    def _menu(self, event):
        pos = event.pos()
        hit = self._hit(pos) if pos.y() > RULER_H else None
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180AnimationMenu")
        handlers = {}
        if hit is not None:
            if hit[0] not in self.selected:
                self.selected = {hit[0]}
                self.update()
            act = core.action(self.board, hit[0])
            edit = tr("Edit Action") if act["kind"] == "visibility" else tr("Edit Start/End")
            handlers[menu.addAction(edit)] = lambda: self._edit(hit[0])
            if act["kind"] == "transform":
                line = menu.addAction(tr("Trail Line"))
                line.setCheckable(True)
                line.setChecked(core.trail_shown(self.board, act))
                shown = not core.trail_shown(self.board, act)
                handlers[line] = lambda: self._trail_line(hit[0], shown)
            menu.addSeparator()
            many = len(self.selected) > 1
            handlers[menu.addAction(tr("Copy Actions") if many else tr("Copy"))] = (
                self.copy_selected
            )
            self._paste_entries(menu, handlers)
            menu.addSeparator()
            delete = menu.addAction(ui_icon("delete"), tr("Delete Actions") if many else tr("Delete"))
            handlers[delete] = self.delete_selected
        elif pos.x() < LABEL_W and pos.y() > RULER_H:
            index = (pos.y() - RULER_H) // ROW_H
            row = self.rows[index] if 0 <= index < len(self.rows) else None
            if row is None:
                return
            onto = None if row.startswith("__") else row
            self._paste_entries(menu, handlers, onto)
            if not row.startswith("__"):
                trail = menu.addAction(tr("Trail Line Visibility"))
                trail.setCheckable(True)
                trail.setChecked(row in self.board.get("trails", []))
                handlers[trail] = lambda: self._toggle_trail(row)
            handlers[menu.addAction(ui_icon("delete"), tr("Delete Actions of This Row"))] = (
                lambda: self._delete_row(row)
            )
        elif pos.y() > RULER_H and animation.can_paste(_doc(), "actions"):
            self._paste_entries(menu, handlers)
        else:
            return
        chosen = menu.exec_(event.globalPos())
        if chosen in handlers:
            _later(handlers[chosen])

    # -- copy and paste ---------------------------------------------------------------------
    def _paste_entries(self, menu, handlers, onto=None):
        """Paste and Paste Reversed at the playhead; on the name of another component's row
        that component does it."""
        if not animation.can_paste(_doc(), "actions"):
            return
        name = self.labels.get(onto, onto) if onto else ""
        paste = tr("Paste onto {component}", component=name) if onto else tr("Paste")
        turned = tr("Paste Reversed onto {component}", component=name) if onto else tr("Paste Reversed")
        handlers[menu.addAction(paste)] = lambda: self.paste(False, onto)
        handlers[menu.addAction(turned)] = lambda: self.paste(True, onto)

    def copy_selected(self):
        doc = _doc()
        if doc is None:
            return
        if not self.selected:
            commands.tell(tr("Click an action's bar first, then press Ctrl+C."))
            return
        count = ui.call(animation.copy_actions, doc, ui.current(doc), sorted(self.selected))
        if count:
            ui.note(
                trn(
                    "Action copied. Move the playhead, then Ctrl+V.",
                    "{n} actions copied. Move the playhead, then Ctrl+V.",
                    count,
                )
            )

    def paste(self, backwards=False, onto=None):
        paste_actions(backwards, onto)

    def _trail_line(self, action_id, shown):
        """One action's trail line on or off (Fusion: single trail lines can be hidden)."""
        ui.edit(
            tr("Trail Line"), lambda board: core.set_trail_line(board, action_id, shown)
        )

    def _toggle_trail(self, row):
        def change(board):
            trails = board.setdefault("trails", [])
            if row in trails:
                trails.remove(row)
            else:
                trails.append(row)
            return trails

        ui.edit(tr("Trail Line Visibility"), change)

    def _delete_row(self, row):
        ids = [a["id"] for a in self.board["actions"] if core.row_of(a) == row]
        self._delete(ids)

    def delete_selected(self):
        self._delete(sorted(self.selected))

    def _delete(self, ids):
        if not ids:
            commands.tell(tr("Click an action's bar first, then press Del."))
            return
        if not commands.finish_open_dialog():
            return
        count = ui.edit(
            tr("Delete Action") if len(ids) == 1 else tr("Delete Actions"),
            lambda board: core.delete_actions(board, ids),
        )
        if count:
            self.selected = set()
            ui.note(trn("{n} action deleted.", "{n} actions deleted.", count))

    def event(self, event):
        # Ctrl+C / Ctrl+V / Ctrl+A with the timeline clicked are the timeline's, not FreeCAD's
        try:
            if event.type() == QtCore.QEvent.ShortcutOverride and self._own_key(event):
                event.accept()
                return True
        except Exception as exc:
            warn("animation timeline: %s" % exc)
        return super().event(event)

    def _own_key(self, event):
        if event.modifiers() != QtCore.Qt.ControlModifier:
            return None
        return {
            QtCore.Qt.Key_C: self.copy_selected,
            QtCore.Qt.Key_V: self.paste,
            QtCore.Qt.Key_A: self.select_all,
        }.get(event.key())

    def select_all(self):
        self.selected = {a["id"] for a in self.board["actions"]}
        self.update()

    def keyPressEvent(self, event):
        try:
            own = self._own_key(event)
            if own is not None:
                _later(own)
                event.accept()
                return
            if event.key() in (QtCore.Qt.Key_Delete, QtCore.Qt.Key_Backspace):
                if self.selected:
                    _later(self.delete_selected)
                else:
                    commands.tell(tr("Click an action's bar first, then press Del."))
                event.accept()
                return
            if event.key() == QtCore.Qt.Key_Space:
                _later(ui.toggle_play)
                event.accept()
                return
            if event.key() == QtCore.Qt.Key_Home:
                _later(ui.to_start)
                event.accept()
                return
            if event.key() == QtCore.Qt.Key_End:
                _later(ui.to_end)
                event.accept()
                return
        except Exception as exc:
            warn("animation timeline: %s" % exc)
        super().keyPressEvent(event)


def paste_actions(backwards=False, onto=None):
    """The copied actions at the playhead of the storyboard shown (`onto`: a component's name);
    the new bars are selected."""
    doc = _doc()
    if doc is None or not commands.finish_open_dialog():
        return
    at = ui.playhead(doc)
    target = animation.component(doc, onto) if onto else None
    made = ui.call(animation.paste_actions, doc, ui.current(doc), at, backwards, target)
    if not made:
        return
    bars = canvas()
    if bars is not None:
        bars.selected = {a["id"] for a in made}
        bars.update()
    ui.note(
        trn(
            "{n} action pasted reversed at {time}.",
            "{n} actions pasted reversed at {time}.",
            len(made),
            time=core.time_text(at),
        )
        if backwards
        else trn(
            "{n} action pasted at {time}.",
            "{n} actions pasted at {time}.",
            len(made),
            time=core.time_text(at),
        )
    )


def copy_storyboard(name):
    doc = _doc()
    if name not in animation.storyboards(doc):
        commands.tell(tr("{name} is still empty: there is nothing to copy.", name=name))
        return
    animation.copy_storyboard(doc, name)
    ui.note(tr("{name} copied: right-click a storyboard's tab > Paste.", name=name))


def paste_storyboard():
    doc = _doc()
    if doc is None or not commands.finish_open_dialog():
        return
    made = ui.call(animation.paste_storyboard, doc)
    if made:
        ui.set_current(made)
        ui.set_playhead(0.0)
        ui.note(tr("{name} pasted.", name=made))


class TimelinePanel(QtWidgets.QWidget):
    """Transport buttons, the canvas and the storyboards' tabs."""

    def __init__(self, parent=None):
        super().__init__(parent)
        mirror.keep(self)  # (a player and its ruler: from left to right in every language)
        self.setObjectName("Fission180AnimationTimeline")
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        self._filling = False
        self._editor = None
        self._icons = {}  # button -> its icon's name (_show_icons)
        self.headset = False  # laid out for the X panel (for_headset)
        self.resting = False  # nobody sees it (rest)
        outer = self.outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(*MARGINS)
        outer.setSpacing(2)

        top = self.top = QtWidgets.QHBoxLayout()
        top.setSpacing(2)
        self.buttons = {}
        for key, icon, tip, fn in (
            ("start", "anim_to_start", tr("Go to the start of the storyboard"), ui.to_start),
            ("previous", "anim_previous", tr("Previous action"), lambda: ui.step(False)),
            ("play", "anim_play", tr("Play / pause (Space)"), ui.toggle_play),
            ("next", "anim_next", tr("Next action"), lambda: ui.step(True)),
            ("end", "anim_to_end", tr("Go to the end of the storyboard"), ui.to_end),
        ):
            button = self._tool(icon, tip, fn)
            button.setObjectName("Fission180Animation_" + key)
            self.buttons[key] = button
            top.addWidget(button)
        self.loop = self._tool("anim_loop", tr("Loop: play again from the start at the end"), None)
        self.loop.setObjectName("Fission180Animation_loop")
        self.loop.setCheckable(True)
        self.loop.toggled.connect(lambda on: ui.set_loop(on))
        top.addWidget(self.loop)
        self.speed = QtWidgets.QComboBox()
        self.speed.setObjectName("Fission180Animation_speed")
        self.speed.setToolTip(tr("Playback speed (a published video is always real time)"))
        self.speed.setFocusPolicy(QtCore.Qt.NoFocus)
        for value in core.PLAY_SPEEDS:
            self.speed.addItem(core.speed_text(value), value)
        self.speed.setCurrentIndex(core.PLAY_SPEEDS.index(1.0))
        self.speed.currentIndexChanged.connect(
            lambda i: ui.set_speed(self.speed.itemData(i)) if i >= 0 else None
        )
        top.addWidget(self.speed)
        top.addSpacing(10)
        self.time = QtWidgets.QLabel("0.0 s")
        self.time.setObjectName("Fission180Animation_time")
        self.time.setMinimumWidth(150)
        top.addWidget(self.time)
        self.view_state = QtWidgets.QLabel("")
        self.view_state.setObjectName("Fission180Animation_view")
        top.addWidget(self.view_state)
        top.addSpacing(10)
        self.note = QtWidgets.QLabel("")
        self.note.setObjectName("Fission180Animation_note")
        self.note.setStyleSheet("color: #c3cad4;")
        self.note.setTextInteractionFlags(QtCore.Qt.NoTextInteraction)
        top.addWidget(self.note, 1)
        self.filler = QtWidgets.QWidget()  # (the note's place while it has a line of its own)
        self.filler.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        self.filler.setVisible(False)
        top.addWidget(self.filler)
        title = self.title = QtWidgets.QLabel(tr("ANIMATION TIMELINE"))
        from . import neon_qss_panels

        neon_qss_panels.style(title, "color: #9aa4b1; font-weight: bold;", "caption")
        top.addWidget(title)
        layout_items.add_layout(outer, top)

        # A design of plain bodies: a note with the way out, in one click (it never blocks the
        # window: a workspace switch must not stop on a question)
        self.components_bar = QtWidgets.QFrame()
        self.components_bar.setObjectName("Fission180Animation_components")
        bar = QtWidgets.QHBoxLayout(self.components_bar)
        bar.setContentsMargins(6, 2, 6, 2)
        self.components_text = QtWidgets.QLabel("")
        self.components_text.setObjectName("Fission180Animation_components_text")
        self.components_text.setWordWrap(True)
        self.components_text.setStyleSheet("color: #e8c460;")
        bar.addWidget(self.components_text, 1)
        self.make_components = QtWidgets.QPushButton(tr("Create Components from Bodies"))
        self.make_components.setObjectName("Fission180Animation_make_components")
        self.make_components.setFocusPolicy(QtCore.Qt.NoFocus)
        self.make_components.clicked.connect(lambda _checked=False: _later(ui.make_components))
        bar.addWidget(self.make_components)
        self.components_bar.setVisible(False)
        outer.addWidget(self.components_bar)

        self.canvas = Canvas()
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.scroll.setWidget(self.canvas)
        self.scroll.setFixedHeight(RULER_H + 5 * ROW_H + 4)
        outer.addWidget(self.scroll)

        bottom = self.bottom = QtWidgets.QHBoxLayout()
        bottom.setSpacing(4)
        self.tabs = QtWidgets.QTabBar()
        self.tabs.setObjectName("Fission180AnimationStoryboards")
        self.tabs.setExpanding(False)
        self.tabs.setMovable(True)
        self.tabs.setDrawBase(False)
        self.tabs.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self._tab_menu)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.tabs.tabMoved.connect(self._tab_moved)
        self.tabs.tabBarDoubleClicked.connect(self._rename_tab)
        bottom.addWidget(self.tabs)
        self.add = self._tool("anim_storyboard", tr("New Storyboard"), ui.new_storyboard_command)
        self.add.setObjectName("Fission180Animation_new")
        bottom.addWidget(self.add)
        bottom.addStretch(1)
        self.along = QtWidgets.QScrollBar(QtCore.Qt.Horizontal)
        self.along.setObjectName("Fission180Animation_along")
        self.along.setToolTip(tr("Along the ruler (Ctrl+wheel over it zooms, Shift+wheel moves)"))
        self.along.setMinimumWidth(240)
        self.along.setVisible(False)
        self.along.valueChanged.connect(self._along)
        self.canvas.zoomed = self._zoomed
        bottom.addWidget(self.along, 1)
        layout_items.add_layout(outer, bottom)
        outer.addStretch(1)  # (a bar taller than this: the room is left below, not between the rows)

    def paintEvent(self, event):
        """Its own background: the look's, as the window behind it has it (in the headset there is
        no window behind it, and white buttons and words stood on white)."""
        try:
            painter = QtGui.QPainter(self)
            painter.fillRect(self.rect(), QtGui.QColor(_palette()["chrome"]))
            painter.end()
        except Exception as exc:
            warn("animation timeline: %s" % exc)

    # -- in a VR headset ----------------------------------------------------------------------
    def for_headset(self, on):
        """Laid out for VR's X panel (on), or for the window's bottom again: VR_W wide at the
        left end, the note on a line of its own, no title, no "View: recording" (nothing of the
        view is recorded there), and a laser's room on the bars."""
        on = bool(on)
        if on == self.headset:
            return
        self.headset = on
        self.canvas.edge, self.canvas.drag_start = (VR_EDGE, VR_DRAG_START) if on else (EDGE, DRAG_START)
        self.title.setVisible(not on)
        self.view_state.setVisible(not on)
        self.filler.setVisible(on)
        size = VR_ICON if on else ICON
        for button in list(self.buttons.values()) + [self.loop, self.add]:
            button.setIconSize(QtCore.QSize(size, size))
        self.setMinimumHeight(VR_H if on else 0)
        if on:
            self.top.removeWidget(self.note)
            self.outer.insertWidget(self.outer.indexOf(self.scroll) + 1, self.note)
        else:
            self.outer.removeWidget(self.note)
            self.top.insertWidget(self.top.indexOf(self.filler), self.note, 1)
        self.note.setWordWrap(on)
        self._fit()
        self.refresh()

    def _fit(self):
        """The room its parts have, for the headset or the window."""
        left, top, right, bottom = MARGINS
        rows = 5
        if self.headset:
            right += max(0, self.width() - VR_W)
            rows = min(max(MIN_ROWS, len(self.canvas.rows)), VR_ROWS)
            self.note.setVisible(bool(self.note.text()))
        else:
            self.note.setVisible(True)
        if self.outer.contentsMargins().right() != right:
            self.outer.setContentsMargins(left, top, right, bottom)
        height = RULER_H + rows * ROW_H + 4
        if self.scroll.height() != height or self.scroll.minimumHeight() != height:
            self.scroll.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        try:
            if self.headset:
                self._fit()
        except Exception as exc:
            warn("animation timeline: %s" % exc)

    def shown_rect(self):
        """What VR's X panel shows of it: its parts, not the empty rest of the window's bar."""
        self.outer.activate()
        bottom = self.bottom.geometry().bottom() + 1 + MARGINS[3]
        width = self.width() - self.outer.contentsMargins().right() + MARGINS[2]
        return QtCore.QRect(0, 0, min(width, self.width()), min(bottom, self.height()))

    def rest(self, on):
        """Quest (vr_windows.REST_WHILE_X_CLOSED): while the X panel is closed nobody sees it: it
        is not filled; it is once when the panel opens."""
        on = bool(on)
        if on == self.resting:
            return
        self.resting = on
        if not on:
            self.refresh()

    def _zoomed(self):
        """The scroll bar shows the part of the ruler in sight (hundredths of a second)."""
        bars, page = self.canvas, int(100 * self.canvas.span / self.canvas.zoom)
        self.along.blockSignals(True)
        self.along.setRange(0, max(0, int(100 * bars.span) - page))
        self.along.setPageStep(page)
        self.along.setSingleStep(max(1, page // 20))
        self.along.setValue(int(round(100 * bars.first)))
        self.along.blockSignals(False)
        if self.along.isHidden() != (bars.zoom <= 1.0 + 1e-9):
            self.along.setVisible(bars.zoom > 1.0 + 1e-9)

    def _along(self, value):
        try:
            self.canvas.look_at(value / 100.0)
        except Exception as exc:
            warn("animation timeline: %s" % exc)

    def _tool(self, icon, tip, fn):
        button = QtWidgets.QToolButton()
        button.setIcon(ui_icon(icon))
        self._icons[button] = icon
        button.setIconSize(QtCore.QSize(ICON, ICON))
        button.setToolTip(tip)
        button.setAutoRaise(True)
        button.setFocusPolicy(QtCore.Qt.NoFocus)
        if fn is not None:
            button.clicked.connect(lambda _checked=False, fn=fn: _later(fn))
        return button

    # -- following the workspace ------------------------------------------------------------
    def refresh(self):
        doc = _doc()
        if self.resting or doc is None or not ui.in_workspace(doc):
            return
        board = ui.board(doc)
        labels = {
            core.VIEW_ROW: tr("View", about="noun: how the model is looked at"),
            core.CALLOUT_ROW: tr("Callouts"),
        }
        for name in core.rows(board):
            if not name.startswith("__"):
                labels[name] = animation.label(doc, name)
        at = ui.playhead(doc)
        self.canvas.set_board(board, labels, at)
        length = core.duration(board)
        where = tr("scratch zone") if core.in_scratch(at) else core.time_text(at)
        self.time.setText(where + "  /  " + core.time_text(length))
        self.view_state.setText(tr("View: recording") if ui.recording() else tr("View: off"))
        # (set only when they differ: this runs every playback frame, and setting a style
        # sheet, even the same, makes Qt style the label again)
        style = "color: #ef6f6c;" if ui.recording() else "color: #e8c460;"
        if self.view_state.styleSheet() != style:
            self.view_state.setStyleSheet(style)
        self.note.setText(ui.note())
        self._components_note(doc)
        if self.headset:
            self._fit()
        self._icons[self.buttons["play"]] = "anim_pause" if ui.playing() else "anim_play"
        self._show_icons()
        want = core.PLAY_SPEEDS.index(ui.STATE["speed"]) if ui.STATE["speed"] in core.PLAY_SPEEDS else 2
        if self.speed.currentIndex() != want:
            self.speed.blockSignals(True)
            self.speed.setCurrentIndex(want)
            self.speed.blockSignals(False)
        if self.loop.isChecked() != bool(ui.STATE["loop"]):
            self.loop.blockSignals(True)
            self.loop.setChecked(bool(ui.STATE["loop"]))
            self.loop.blockSignals(False)
        self._fill_tabs(doc)

    def _show_icons(self):
        from . import theme

        theme.set_style(self, _style())  # (nothing when it is the same)
        for button, name in self._icons.items():
            icon = ui_icon(name)
            if button.icon().cacheKey() != icon.cacheKey():
                button.setIcon(icon)

    def changeEvent(self, event):
        """Another look (Dark, Light, Neon Lights): its icons (white ones stayed on the light bar) and
        the colours behind them."""
        try:
            if event.type() == QtCore.QEvent.StyleChange:
                _later(self._show_icons)
        except Exception as exc:
            warn("animation timeline: %s" % exc)
        super().changeEvent(event)

    def _components_note(self, doc):
        """The note of a design of plain bodies: shown while it has no component, gone once it
        has some."""
        show = not animation.movables(doc) and bool(animation.loose_bodies(doc))
        if show:
            text = animation.no_components_text(doc)
            if self.components_text.text() != text:
                self.components_text.setText(text)
        if self.components_bar.isVisible() != show:
            self.components_bar.setVisible(show)

    def _fill_tabs(self, doc):
        names = ui.storyboard_names(doc)
        current = ui.current(doc)
        have = [self.tabs.tabText(i) for i in range(self.tabs.count())]
        self._filling = True
        try:
            if have != names:
                while self.tabs.count():
                    self.tabs.removeTab(0)
                for name in names:
                    self.tabs.addTab(name)
            if current in names and self.tabs.currentIndex() != names.index(current):
                self.tabs.setCurrentIndex(names.index(current))
        finally:
            self._filling = False

    def tab_names(self):
        return [self.tabs.tabText(i) for i in range(self.tabs.count())]

    def _tab_changed(self, index):
        if self._filling or index < 0:
            return
        name = self.tabs.tabText(index)
        _later(ui.set_current, name)

    def _tab_moved(self, source, target):
        if self._filling:
            return
        name = self.tabs.tabText(target)
        doc = _doc()
        if doc is None:
            return
        if name not in animation.storyboards(doc):
            return

        def move():
            ui.call(animation.move_storyboard, doc, name, target)

        _later(move)

    def _exists(self, doc, name):
        if name in animation.storyboards(doc):
            return True
        commands.tell(
            tr("{name} is still empty: record something on it first (it is made in the design "
            "with its first action).", name=name)
        )
        return False

    def _tab_menu(self, pos):
        try:
            index = self.tabs.tabAt(pos)
            doc = _doc()
            if doc is None:
                return
            menu = QtWidgets.QMenu(self)
            menu.setObjectName("Fission180AnimationTabMenu")
            handlers = {}
            if index >= 0:
                name = self.tabs.tabText(index)
                handlers[menu.addAction(tr("Rename"))] = lambda: self._rename_tab(index)
                handlers[menu.addAction(tr("Copy"))] = lambda: copy_storyboard(name)
                if animation.can_paste(doc, "storyboard"):
                    handlers[menu.addAction(tr("Paste"))] = paste_storyboard
                handlers[menu.addAction(tr("Duplicate"))] = lambda: self._duplicate(name)
                handlers[menu.addAction(tr("Reverse"))] = lambda: self._reverse(name)
                menu.addSeparator()
                handlers[menu.addAction(ui_icon("delete"), tr("Delete"))] = lambda: self._delete(name)
                menu.addSeparator()
            if index < 0 and animation.can_paste(doc, "storyboard"):
                handlers[menu.addAction(tr("Paste"))] = paste_storyboard
            handlers[menu.addAction(tr("New Storyboard"))] = ui.new_storyboard_command
            chosen = menu.exec_(self.tabs.mapToGlobal(pos))
            if chosen in handlers:
                _later(handlers[chosen])
        except Exception as exc:
            warn("animation timeline: %s" % exc)

    def _duplicate(self, name):
        doc = _doc()
        if not self._exists(doc, name) or not commands.finish_open_dialog():
            return
        made = ui.call(animation.duplicate_storyboard, doc, name)
        if made:
            ui.set_current(made)
            ui.note(tr("{copy} is a copy of {name}.", copy=made, name=name))

    def _reverse(self, name):
        doc = _doc()
        if not self._exists(doc, name) or not commands.finish_open_dialog():
            return
        if animation.duration(doc, name) <= 0:
            commands.tell(tr("{name} has no actions to reverse yet.", name=name))
            return
        if ui.call(animation.reverse_storyboard, doc, name):
            ui.set_playhead(0.0)
            ui.note(tr("{name} now plays backwards.", name=name))

    def _delete(self, name):
        doc = _doc()
        if not self._exists(doc, name) or not commands.finish_open_dialog():
            return
        ui.pause()
        ui.call(animation.delete_storyboard, doc, name)
        ui.STATE["current"].pop(doc.Name, None)
        ui.refresh()
        ui.note(tr("{name} deleted (Ctrl+Z brings it back).", name=name))

    def _rename_tab(self, index):
        try:
            if index < 0 or (self._editor is not None and self._editor.is_open()):
                return
            from . import inline_edit

            name = self.tabs.tabText(index)
            rect = self.tabs.tabRect(index)
            self._editor = inline_edit.InlineEditor(
                self.tabs,
                rect,
                name,
                lambda text, old=name: _later(self._renamed, old, text),
                name="Fission180AnimationRename",
            )
        except Exception as exc:
            warn("animation timeline: %s" % exc)

    def _renamed(self, old, text):
        doc = _doc()
        text = (text or "").strip()
        if doc is None or not text or text == old:
            return
        if not commands.finish_open_dialog():
            return
        at = ui.playhead(doc)

        def rename():
            if old not in animation.storyboards(doc):
                # an empty first storyboard: made in the design under its new name
                return animation.new_storyboard(doc, text, step=tr("Rename Storyboard"))
            return animation.rename_storyboard(doc, old, text)

        made = ui.call(rename)
        if made:
            ui.STATE["current"][doc.Name] = made
            ui.STATE["playheads"][(doc.Name, made)] = at
            ui.refresh()
            log("storyboard %s renamed %s" % (old, made))

    def delete_current(self):
        doc = _doc()
        if doc is not None:
            self._delete(ui.current(doc))


# -- the dock ------------------------------------------------------------------------------------
def _ensure_dock():
    global _dock
    if _dock is None:
        main = Gui.getMainWindow()
        _dock = QtWidgets.QDockWidget(tr("Animation Timeline"), main)
        _dock.setObjectName("Fission180AnimationDock")
        _dock.setTitleBarWidget(QtWidgets.QWidget())  # no title bar, like the design timeline
        _dock.setFeatures(QtWidgets.QDockWidget.NoDockWidgetFeatures)
        panel = TimelinePanel()
        panel.resting = _x_panel_rests()
        _dock.setWidget(panel)
        main.addDockWidget(QtCore.Qt.BottomDockWidgetArea, _dock)
        _dock.hide()
    return _dock


def widget():
    return _dock.widget() if _dock is not None else None


def _x_panel_rests():
    """Quest: what the X panel shows rests now (vr_windows.RESTING): a timeline made meanwhile too."""
    module = sys.modules.get(__package__ + ".vr_windows")
    return bool(module is not None and module.RESTING["on"])


def rest(on):
    """TimelinePanel.rest. Never raises."""
    try:
        panel = widget()
        if panel is not None:
            panel.rest(on)
    except RuntimeError:
        pass  # (the window is closing)
    except Exception as exc:
        warn("animation timeline: %s" % exc)


def for_headset(on):
    """TimelinePanel.for_headset. Never raises."""
    try:
        panel = widget()
        if panel is not None:
            panel.for_headset(on)
    except RuntimeError:
        pass  # (the window is closing)
    except Exception as exc:
        warn("animation timeline: %s" % exc)


def canvas():
    panel = widget()
    return panel.canvas if panel is not None else None


def show():
    dock = _ensure_dock()
    dock.show()
    refresh()


def hide():
    if _dock is not None:
        _dock.hide()


def visible():
    return _dock is not None and _dock.isVisible()


def refresh():
    try:
        panel = widget()
        if panel is not None and _dock.isVisible():
            panel.refresh()
    except RuntimeError:
        pass  # (the window is closing)
    except Exception as exc:
        warn("animation timeline: %s" % exc)
