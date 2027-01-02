# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's motion tools of ASSEMBLE: Motion Link, Contact Sets (Disable Contact, Enable
Contact Sets, Enable All Contact, New Contact Set), Motion Study, and the SELECT menu's
Component Drag tick. The document side is joints.py, the maths motion_core.py, the spec
docs/fission180/parity/joints.md.

- Motion Link: pick two joints (their browser rows, timeline steps or jointed components);
  each gets its value (an angle for a turning joint, a distance for a sliding one): joint 1
  moving by its value moves joint 2 by its value (a pinion turning 360 degrees moves its
  rack one circumference); Reverse turns joint 2 the other way; Animate plays it. A Motion
  Link step in the timeline and in the browser's Joints folder.
- Contact sets: while contact sets are on, the components of a set stop where they touch
  when dragged or driven; Enable All Contact makes every component stop at every other.
- Motion Study: joints, key points (a value at a step from 0 to 100), Play (once, loop,
  ping-pong) with a speed; kept in the browser's Motion Studies folder.
"""

import json
import time

import FreeCAD as App

from . import design_units, doc_epoch
from . import commands, contact, contact_ahead, contact_progress, hole_common, joints, joints_drag, joints_ui, log, motion_core
from . import focus_chain, mirror, preview, ui_icon_path, warn
from .bodies_panel import edit as _edit, start as _start
from .compat import QtCore, QtWidgets
from .joints_ui import NeedsPick, _JointsPanel, attach_views
from .taskui import DistanceField
from .number_box import NumberBox, WholeBox
from .i18n import tjoin, tr, trn

STANDS_S = 0.5  # a step that takes longer (contact in a big design, once) holds the playing up
PLAY_MS = 40
# Save Video: the file chosen (a test answers here instead of Qt's file dialog:
# SAVE_PICKER[0] = lambda start: path)
SAVE_PICKER = [None]
VIDEO_FPS = 24


def _joint_from(root, sub, point, doc):
    """A click meaning a joint: its browser row / timeline step, or a jointed component
    (its first joint with a motion). (joint or None, refusal text)."""
    if joints.is_joint(root):
        return root, ""
    pick = joints.resolve_selection(root, sub, point)
    part = pick.part if pick is not None else joints.part_of(root)
    if part is None:
        return None, ""
    for j in joints.joints(doc):
        if part in (joints.part1(j), joints.part2(j)) and joints.fusion_type(j) != "rigid":
            return j, ""
    return None, tr("{part} has no joint with a motion.", part=part.Label)


def _unit(motion):
    return "deg" if motion == "angle" else "mm"


def _motion_label(motion):
    return tr("Angle") if motion == "angle" else tr("Distance")


def _swap_box(layout, old, new):
    """Put the value box `new` where the box `old` stands in the form `layout`, also in the
    Tab order. The cell is emptied first: a QFormLayout cell takes no second widget (setWidget
    on it was refused, "Cell already occupied", and the new box opened as a window of its
    own). A box added later comes last in the Tab order, where Tab found nothing to go to
    and the box kept the keyboard: a parameter typed there and Tab was never taken."""
    row = layout.getWidgetPosition(old)[0]
    # (the widget Tab came from; a label has no focus)
    before = focus_chain.along(old, lambda w: w if w.focusPolicy() != QtCore.Qt.NoFocus and not old.isAncestorOf(w)
                               else None, back=True)
    old.hide()
    layout.removeWidget(old)
    layout.setWidget(row, QtWidgets.QFormLayout.FieldRole, new)
    old.setParent(None)
    if before is not None:
        QtWidgets.QWidget.setTabOrder(before, new)


# -- Motion Study graph ---------------------------------------------------------------------------
GRAPH_COLOURS = ("#4fa8f0", "#f0a04f", "#6fd08c", "#e06f9a", "#b08cf0", "#d8d060")


class StudyGraph(QtWidgets.QWidget):
    """Fusion's Motion Study graph: each joint's value drawn as a line over the steps 0 to
    100, a dot at each key point, the playhead as a vertical line. A click on a joint's
    line picks that joint and that step (the dialog then takes the value typed). A dot is
    dragged to another step and value; a right-click on it deletes it.
    `on_move(joint name, step, new step, value)` answers the step it got."""

    MARGIN = 10

    def __init__(self, on_click, on_move=None, on_delete=None):
        super().__init__()
        mirror.keep(self)  # (numbers run from left to right in every language)
        self.setObjectName("Fission180Study_graph")
        self.setMinimumHeight(120)
        self.setToolTip(
            tr("Click a joint's line at a step, type its value there and press Enter (a key "
            "point); the line shows the joint's value over the steps. Drag a point to move it, "
            "right-click it to delete it")
        )
        self.on_click = on_click
        self.on_move = on_move
        self.on_delete = on_delete
        self.held = None  # the point under the pressed button: see mousePressEvent
        self.setMouseTracking(True)
        self.lanes = []  # [(joint name, label, [[step, value], ...])]
        self.playhead = 0.0

    def set_data(self, lanes, playhead=None):
        self.lanes = [(n, label, [list(k) for k in keys]) for n, label, keys in lanes]
        if playhead is not None:
            self.playhead = float(playhead)
        self.update()

    def set_playhead(self, step):
        self.playhead = float(step)
        self.update()

    def point_of(self, name, step):
        """The widget pixel of joint `name`'s line at `step` (tests click there)."""
        for lane, _label, keys in self.lanes:
            if lane == name:
                value = motion_core.study_value(keys, step)
                low, high = motion_core.graph_range(keys)
                return QtCore.QPoint(
                    int(round(motion_core.graph_x(step, self.width(), self.MARGIN))),
                    int(round(motion_core.graph_y(value, low, high, self.height(), self.MARGIN))),
                )
        return None

    def mousePressEvent(self, event):
        try:
            if event.button() != QtCore.Qt.LeftButton or not self.lanes:
                return
            pos = event.pos()
            point = self._point_at(pos)
            if point is not None:  # a dot: picked now, dragged if the mouse moves
                name, step = point
                keys = dict((n, k) for n, _l, k in self.lanes)[name]
                self.held = {
                    "name": name,
                    "step": step,
                    "range": motion_core.graph_range(keys),  # (kept: the line must not run off)
                    "from": pos,
                    "moved": False,
                }
                self.on_click(name, int(step))
                return
            step = motion_core.graph_step(pos.x(), self.width(), self.MARGIN)
            index = motion_core.graph_lane(
                [keys for _n, _l, keys in self.lanes], step, pos.y(), self.height(), self.MARGIN
            )
            if index is not None:
                self.on_click(self.lanes[index][0], step)
        except Exception as exc:
            warn("Motion Study graph: %s" % exc)

    def _point_at(self, pos):
        """(joint name, step) of the dot under a pixel, or None."""
        found = motion_core.graph_point(
            [keys for _n, _l, keys in self.lanes],
            pos.x(),
            pos.y(),
            self.width(),
            self.height(),
            self.MARGIN,
        )
        return None if found is None else (self.lanes[found[0]][0], found[1])

    def mouseMoveEvent(self, event):
        try:
            pos, held = event.pos(), self.held
            if held is None or not event.buttons() & QtCore.Qt.LeftButton:
                over = self._point_at(pos) is not None
                self.setCursor(QtCore.Qt.OpenHandCursor if over else QtCore.Qt.ArrowCursor)
                return
            if not held["moved"] and (pos - held["from"]).manhattanLength() < 3:
                return
            held["moved"] = True
            self.setCursor(QtCore.Qt.ClosedHandCursor)
            step = motion_core.graph_step(pos.x(), self.width(), self.MARGIN)
            low, high = held["range"]
            # (past the edge the graph goes on: a drag there gives values beyond the range)
            value = motion_core.graph_value(pos.y(), low, high, self.height(), self.MARGIN)
            if self.on_move is not None:
                held["step"] = self.on_move(held["name"], held["step"], step, value)
        except Exception as exc:
            warn("Motion Study graph: %s" % exc)

    def mouseReleaseEvent(self, event):
        self.held = None
        self.update()

    def contextMenuEvent(self, event):
        try:
            point = self._point_at(event.pos())
            if point is None or self.on_delete is None:
                return
            menu = QtWidgets.QMenu(self)
            action = menu.addAction(tr("Delete Point"))
            action.triggered.connect(lambda *_: self.on_delete(*point))
            menu.popup(event.globalPos())
        except Exception as exc:
            warn("Motion Study graph: %s" % exc)

    def _range(self, name, keys):
        """The values the graph spans for a joint: while its point is dragged, those from
        before the drag (the scale must not run away under the mouse)."""
        if self.held is not None and self.held["name"] == name:
            return self.held["range"]
        return motion_core.graph_range(keys)

    def paintEvent(self, _event):
        from .compat import QtGui

        try:
            painter = QtGui.QPainter(self)
            painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
            w, h, m = self.width(), self.height(), self.MARGIN
            painter.fillRect(self.rect(), QtGui.QColor("#20262e"))
            grid = QtGui.QPen(QtGui.QColor("#3a444f"))
            painter.setPen(grid)
            for step in (0, 25, 50, 75, 100):
                x = int(round(motion_core.graph_x(step, w, m)))
                painter.drawLine(x, m, x, h - m)
            painter.drawLine(m, h - m, w - m, h - m)
            for index, (name, label, keys) in enumerate(self.lanes):
                colour = QtGui.QColor(GRAPH_COLOURS[index % len(GRAPH_COLOURS)])
                low, high = self._range(name, keys)
                line = motion_core.graph_line(keys, w, h, m, span=(low, high))
                pen = QtGui.QPen(colour)
                pen.setWidthF(2.0)
                painter.setPen(pen)
                for a, b in zip(line, line[1:]):
                    painter.drawLine(QtCore.QPointF(*a), QtCore.QPointF(*b))
                painter.setBrush(colour)
                for step, value in keys:
                    centre = QtCore.QPointF(
                        motion_core.graph_x(step, w, m), motion_core.graph_y(value, low, high, h, m)
                    )
                    painter.drawEllipse(centre, 3.5, 3.5)
                painter.drawText(m + 4, m + 12 + 13 * index, label)
            head = QtGui.QPen(QtGui.QColor("#e8e8e8"))
            head.setStyle(QtCore.Qt.DashLine)
            painter.setPen(head)
            x = int(round(motion_core.graph_x(self.playhead, w, m)))
            painter.drawLine(x, m, x, h - m)
            painter.end()
        except Exception as exc:
            warn("Motion Study graph: %s" % exc)


class _EnterSetsPoint(QtCore.QObject):
    """Enter in the Step or the value box of Motion Study sets the key point (Fusion: type
    the value, press Enter, the model updates); it does not press the dialog's OK, which
    threw a half-made study's typing away."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.KeyPress and event.key() in (
                QtCore.Qt.Key_Return,
                QtCore.Qt.Key_Enter,
            ):
                panel = self.panel
                if panel is not None and not panel._closed:
                    panel._enter_pressed(obj)
                return True
            if event.type() == QtCore.QEvent.ShortcutOverride and event.key() in (
                QtCore.Qt.Key_Return,
                QtCore.Qt.Key_Enter,
            ):
                event.accept()
                return True
        except Exception:
            pass
        return False


# -- Motion Link -----------------------------------------------------------------------------------
class MotionLinkPanel(_JointsPanel):
    """Fusion's Motion Link dialog."""

    title = tr("Motion Link")
    icon = "motion_link"
    needs_pick = (NeedsPick,)
    hover_boxes = ()
    last = None

    def __init__(self, doc, feature=None):
        self.link = feature
        self.picked = []  # the joints, in order
        self.motions = ["", ""]
        super().__init__(
            doc, tr("Motion Link") if feature is None else tr("Edit Motion Link"), feature is not None
        )
        MotionLinkPanel.last = self
        self.target = feature
        if feature is not None:
            self._read(feature)
        self.activate("joints")
        if feature is None:
            self.start_from_selection()
        self.dirty = True
        self._timer.stop()
        self._recompute()

    def build_form(self):
        self.form_box(self.layout, "joints", tr("Joints"), tr("Select"))
        # Fusion: Link with Same Joint ties one joint's turn to its own slide (a screw: a
        # Cylindrical joint that moves its thread's pitch for each turn)
        self.same = QtWidgets.QCheckBox(tr("Link with Same Joint"))
        self.same.setObjectName("Fission180MotionLink_same")
        self.same.setToolTip(
            tr("Tie one joint's rotation to its own slide (a screw): pick a joint that both "
            "turns and slides (Cylindrical, Pin-Slot)")
        )
        self.same.toggled.connect(lambda on: self._guarded(lambda: self._same_toggled(on)))
        self.layout.addRow(QtWidgets.QLabel(""), self.same)
        self.rows = []
        for index in (0, 1):
            caption = QtWidgets.QLabel("")
            font = caption.font()
            font.setBold(True)
            caption.setFont(font)
            self.layout.addRow(caption)
            motion, motion_caption = self.form_combo(
                self.layout,
                tr("Motion"),
                [(tr("Rotate", about="how a joint moves"), "angle"), (tr("Slide", about="how a joint moves"), "slide")],
                "angle",
                lambda i=index: self._motion_changed(i),
            )
            field, field_caption = self.form_field(
                self.layout, tr("Angle"), 360.0, "deg", lambda v: self.changed()
            )
            field.widget.setObjectName("Fission180MotionLink_value%d" % (index + 1))
            preview.FormulaInput(self, "value%d" % (index + 1), field)
            self.rows.append(
                {
                    "caption": caption,
                    "motion": motion,
                    "motion_caption": motion_caption,
                    "field": field,
                    "field_caption": field_caption,
                }
            )
        self.reverse = QtWidgets.QCheckBox(tr("Reverse", about="tick box: the other way round"))
        self.reverse.setObjectName("Fission180MotionLink_reverse")
        self.reverse.setToolTip(tr("Joint 2 moves the other way"))
        self.reverse.toggled.connect(lambda *_: self._guarded(self.changed))
        self.layout.addRow(QtWidgets.QLabel(""), self.reverse)
        # a value typed as a parameter or formula: the link follows it (joints.LINK_FORMULAS)
        self._formulas = {}
        self.formulas = QtWidgets.QLabel("")
        self.formulas.setObjectName("Fission180MotionLink_formulas")
        self.formulas.setWordWrap(True)
        self.formulas.setVisible(False)
        self.layout.addRow(self.formulas)
        self.animate = QtWidgets.QPushButton(tr("Animate"))
        self.animate.setObjectName("Fission180MotionLink_animate")
        self.animate.setCheckable(True)
        self.animate.toggled.connect(lambda on: self._guarded(lambda: self._animate(on)))
        self.layout.addRow(QtWidgets.QLabel(""), self.animate)
        self._show_rows()

    def _show_rows(self):
        for index, row in enumerate(self.rows):
            joint = self.picked[index] if index < len(self.picked) else None
            shown = joint is not None
            row["caption"].setVisible(shown)
            for key in ("field", "field_caption"):
                widget = row[key].widget if key == "field" else row[key]
                widget.setVisible(shown)
            motions = joints.motions_of(joint) if joint is not None else []
            both = len(motions) > 1 and not self._same()
            row["motion"].setVisible(both)
            row["motion_caption"].setVisible(both)
            if joint is None:
                continue
            if self._same():
                row["caption"].setText(
                    tr("{joint}: its rotation", joint=joint.Label)
                    if index == 0
                    else tr("{joint}: its slide", joint=joint.Label)
                )
            else:
                row["caption"].setText(
                    tr("Joint {number}: {joint}", number=index + 1, joint=joint.Label)
                )
            motion = self.motions[index] or joints.default_motion(joint)
            self.motions[index] = motion
            self._quiet = True
            try:
                hole_common.set_combo(row["motion"], motion)
            finally:
                self._quiet = False
            row["field_caption"].setText(_motion_label(motion))
        two = len(self.picked) == 2
        self.reverse.setVisible(two)  # Fusion shows Reverse once the second joint is picked
        self.animate.setVisible(two)

    def _same(self):
        """True while one joint's own two motions are being linked."""
        return len(self.picked) == 2 and self.picked[0] is self.picked[1]

    def _same_toggled(self, on):
        """Link with Same Joint ticked: the one picked joint is linked with itself (its
        rotation with its slide); unticked: it waits for a second joint again."""
        self.stop_animation()
        if on:
            first = self.picked[0] if self.picked else None
            if first is None or len(joints.motions_of(first)) < 2:
                self.same.blockSignals(True)
                self.same.setChecked(False)
                self.same.blockSignals(False)
                self.refuse(
                    tr("Link with Same Joint needs one joint that both turns and slides "
                    "(Cylindrical, Pin-Slot): click it first.")
                    if first is None
                    else tr("{joint} has one motion only: Link with Same Joint needs a joint that "
                    "both turns and slides (Cylindrical, Pin-Slot).", joint=first.Label)
                )
                return
            self.picked = [first, first]
            self.motions = ["angle", "slide"]
            self._set_unit(0, "angle", value=None)
            self._set_unit(1, "slide", value=None)
            self.fields["joints"].set_text(first.Label)
            self.took()
        elif self._same():
            self.picked = self.picked[:1]
            self.motions = [joints.default_motion(self.picked[0]), ""]
            self._set_unit(0, self.motions[0], value=None)
            self.fields["joints"].set_text(self.picked[0].Label)
        for index, row in enumerate(self.rows):
            if index < len(self.picked):
                row["field_caption"].setText(_motion_label(self.motions[index]))
        self._show_rows()
        self.changed()

    def _set_unit(self, index, motion, value=None):
        """The value box of joint `index` in the unit of its motion (degrees or mm), with
        `value` (else Fusion-like defaults: one turn, 10 mm)."""
        row = self.rows[index]
        old = row["field"]
        unit = _unit(motion)
        if value is None:
            value = 360.0 if motion == "angle" else 10.0
        if getattr(old, "unit", None) == unit:
            old.set_value(value)
            return
        # a new box of the right unit in the same place (a DistanceField keeps its unit)
        field = DistanceField(value, unit=unit, on_change=lambda v: self.changed())
        field.widget.setObjectName(old.widget.objectName())
        _swap_box(self.layout, old.widget, field.widget)
        row["field"] = field
        key = "value%d" % (index + 1)
        preview.FormulaInput(self, key, field)
        if getattr(self, "_formulas", {}).pop(key, None) is not None:
            self.show_formulas()  # (another kind of value: its formula does not fit)

    # -- formulas (preview.FormulaInput calls these) -------------------------------------------
    def show_formulas(self):
        label = getattr(self, "formulas", None)
        if label is None:
            return
        rows = []
        for index, key in ((0, "value1"), (1, "value2")):
            text = self._formulas.get(key)
            if text:
                rows.append(tr("Joint {number} = {formula}", number=index + 1, formula=text))
        label.setText(tjoin("\n", rows))
        label.setVisible(bool(rows))

    def formula_typed(self, key, text, value):
        if self._closed:
            return
        self._formulas[key] = text
        self.show_formulas()
        self.changed()

    def formula_cleared(self, key):
        if self._closed:
            return
        if self._formulas.pop(key, None) is not None:
            self.show_formulas()
            self.changed()

    def formula_failed(self, key, text):
        if self._closed:
            return
        self.message.setText("⚠ %s" % text)

    def _motion_changed(self, index):
        row = self.rows[index]
        motion = row["motion"].currentData()
        if motion == self.motions[index]:
            return
        self.motions[index] = motion
        self._set_unit(index, motion)
        row["field_caption"].setText(_motion_label(motion))
        self.changed()

    def _read(self, link):
        data = joints.link_data(link)
        self._quiet = True
        try:
            self.picked = [j for j in (link.Joint1, link.Joint2) if j is not None]
            self.motions = [data["motion1"], data["motion2"]]
            for index, key in ((0, "value1"), (1, "value2")):
                motion = self.motions[index] or (
                    joints.default_motion(self.picked[index]) if index < len(self.picked) else ""
                )
                self._set_unit(index, motion or "angle", value=data[key])
            self.reverse.setChecked(bool(data["reverse"]))
            self._formulas = joints.link_formulas(link)
            self.show_formulas()
            same = len(self.picked) == 2 and self.picked[0] is self.picked[1]
            self.same.setChecked(same)
            names = [self.picked[0].Label] if same else [j.Label for j in self.picked]
            self.fields["joints"].set_text(", ".join(names))
        finally:
            self._quiet = False
        self._show_rows()

    def allow_object(self, obj):
        return joints.is_joint(obj) or joints.part_of(obj) is not None

    def allow_pick(self, pick):
        return True

    def picked_raw(self, root, sub, point):
        joint, why = _joint_from(root, sub, point, self.doc)
        if joint is None:
            if why:
                self.refuse(why)
            return
        if joints.fusion_type(joint) == "rigid":
            self.refuse(tr("{joint} is rigid: it has no motion to link.", joint=joint.Label))
            return
        if self._same():
            if joint is not self.picked[0]:
                self.refuse(
                    tr("Link with Same Joint is ticked: untick it to link two joints, or clear "
                    "the joint to pick another.")
                )
            return
        if joint in self.picked:
            index = self.picked.index(joint)
            self.picked.remove(joint)  # a click on a picked joint drops it
            self.motions.pop(index)
            self.motions.append("")
        elif len(self.picked) >= 2:
            self.refuse(tr("A motion link ties two joints; clear one first."))
            return
        else:
            self.picked.append(joint)
            index = len(self.picked) - 1
            self.motions[index] = joints.default_motion(joint)
            self._set_unit(index, self.motions[index], value=None)
        self.fields["joints"].set_text(", ".join(j.Label for j in self.picked))
        self.took()
        self._show_rows()
        self.changed()

    def cleared(self, name):
        self.stop_animation()
        self.picked = []
        self.motions = ["", ""]
        self.fields["joints"].set_text("")
        self.same.blockSignals(True)
        self.same.setChecked(False)
        self.same.blockSignals(False)
        self._show_rows()
        if self.link is not None and not self.editing:
            self.link = None
            self.target = None
            self.restart()

    def _animate(self, on):
        if not on:
            self.stop_animation()
            return
        if self.link is None or not self.picked:
            self.animate.setChecked(False)
            return
        # (the base's: this panel's own stop_animation lets the button come up, and the
        # next press then started the animation again instead of stopping it)
        _JointsPanel.stop_animation(self)
        self.animator = joints_ui.Animator(self.picked[0], on_done=self._done, loop=True)
        if not self.animator.start():
            self.animator = None
            self.animate.setChecked(False)

    def _done(self):
        self.animator = None
        try:
            self.animate.setChecked(False)
        except Exception:
            pass

    def stop_animation(self):
        super().stop_animation()
        try:
            if self.animate.isChecked():
                self.animate.blockSignals(True)
                self.animate.setChecked(False)
                self.animate.blockSignals(False)
        except Exception:
            pass

    def apply(self):
        if len(self.picked) < 2:
            raise NeedsPick(
                tr("Click two joints (their rows in the browser or timeline, or a jointed "
                "component): when the first moves, the second follows. For a screw, click "
                "one joint that turns and slides and tick Link with Same Joint.")
            )
        values = [row["field"].value() for row in self.rows]
        if abs(values[0]) < 1e-12:
            raise joints.JointError(tr("The first joint's value cannot be 0: type how far it moves."))
        if self.link is None:
            self.link = joints.create_motion_link(
                self.doc,
                self.picked[0],
                self.picked[1],
                values[0],
                values[1],
                self.reverse.isChecked(),
                self.motions[0],
                self.motions[1],
            )
            self.target = self.link
        else:
            joints.set_motion_link(
                self.link,
                self.picked[0],
                self.picked[1],
                values[0],
                values[1],
                self.reverse.isChecked(),
                self.motions[0],
                self.motions[1],
            )
        joints.set_link_formulas(self.link, self._formulas)
        attach_views(self.doc)

    def after_recompute(self):
        if self.link is None:
            self.note.setText("")
            return
        data = joints.link_data(self.link)
        ratio = motion_core.link_ratio(data["value1"], data["value2"], data["reverse"])
        from . import browser_core

        unit = browser_core.doc_length_unit(self.doc)
        self.note.setText(
            motion_core.link_note(
                self.picked[0].Label,
                self.picked[1].Label if len(self.picked) > 1 else self.picked[0].Label,
                data["motion1"],
                data["motion2"],
                ratio,
                unit,
                browser_core.MM_PER_UNIT.get(unit, 1.0),
                self._same(),
            )
        )

    def preview_steps(self):
        return [self.link] if self.link is not None else []

    def can_finish(self):
        return "" if self.link is not None else tr("Pick two joints.")

    def before_close(self, ok):
        self.stop_animation()


# -- Contact Sets ----------------------------------------------------------------------------------
class ContactSetPanel(_JointsPanel):
    """Fusion's New Contact Set: two or more components that stop where they touch."""

    title = tr("New Contact Set")
    icon = "contact_set"
    needs_pick = (NeedsPick,)
    hover_boxes = ()
    last = None

    def __init__(self, doc, feature=None):
        self.group = feature
        self.members = []
        super().__init__(
            doc,
            tr("New Contact Set") if feature is None else tr("Edit Contact Set"),
            feature is not None,
        )
        ContactSetPanel.last = self
        self.target = feature
        if feature is not None:
            self.members = [m for m in feature.Members if m is not None]
            self._show_members()
        self.activate("components")
        if feature is None:
            self.start_from_selection()
        self.dirty = True
        self._timer.stop()
        self._recompute()

    def build_form(self):
        self.form_box(self.layout, "components", tr("Components"), tr("Select"))

    def _show_members(self):
        self.fields["components"].set_text(", ".join(m.Label for m in self.members))

    def allow_object(self, obj):
        return joints.part_of(obj) is not None

    def allow_pick(self, pick):
        return True

    def picked_raw(self, root, sub, point):
        pick = joints.resolve_selection(root, sub, point)
        part = pick.part if pick is not None else joints.part_of(root)
        if part is None:
            return
        if part in self.members:
            self.members.remove(part)
        else:
            self.members.append(part)
        self._show_members()
        self.took()
        self.changed()

    def cleared(self, name):
        self.members = []
        self._show_members()
        self.changed()

    def apply(self):
        if len(self.members) < 2:
            if self.group is not None and not self.editing:
                self.group = None
                self.target = None
                self.restart()
            raise NeedsPick(tr("Click two or more components (in the view or the browser)."))
        if self.group is None:
            self.group = joints.create_contact_set(self.doc, self.members)
            self.target = self.group
        else:
            self.group.Members = self.members
        attach_views(self.doc)

    def after_recompute(self):
        mode = joints.contact_mode(self.doc)
        if mode == "off" and self.group is not None:
            self.note.setText(
                tr("Contact is off: turn on ASSEMBLE > Enable Contact Sets for the set to stop "
                "the motion.")
            )
        else:
            self.note.setText("")

    def preview_steps(self):
        return [self.group] if self.group is not None else []

    def can_finish(self):
        return "" if self.group is not None else tr("Pick two or more components.")


def contact_is(mode):
    doc = App.ActiveDocument
    return doc is not None and joints.contact_mode(doc) == mode


def contact_off():
    doc = App.ActiveDocument
    return doc is None or joints.contact_mode(doc) == "off"


def contact_sets_on():
    return contact_is("sets")


def contact_all_on():
    return contact_is("all")


def set_contact(mode):
    doc = App.ActiveDocument
    if doc is None:
        commands.tell(tr("Open or start a design first."))
        return False
    if not commands.finish_open_dialog():
        return False
    labels = {"off": tr("Disable Contact"), "sets": tr("Enable Contact Sets"), "all": tr("Enable All Contact")}
    doc.openTransaction(labels[mode])
    try:
        joints.set_contact_mode(doc, mode)
    except Exception as exc:
        joints_ui._close_step(doc, abort=True)
        commands.tell(str(exc))
        return False
    joints_ui._close_step(doc)  # (also when the mode was that already: no name left pending)
    log("contact: %s" % labels[mode])
    contact_ahead.wake()
    joints_ui._refresh_browser()
    return True


# -- Motion Study ----------------------------------------------------------------------------------
def _study_video_job():
    from . import animation_video

    class StudyVideoJob(animation_video.Job):
        """Save Video of a Motion Study: Publish Video's frame-by-frame writer, each frame the
        study posed at its step; the parts go back to the playhead's step after."""

        def __init__(self, panel, settings, steps):
            self.panel = panel
            super().__init__(
                panel.doc,
                settings,
                on_progress=panel._video_progress,
                on_finished=panel._video_finished,
            )
            self.frames = [(None, step) for step in steps]
            self.boards = {None: None}

        def _alive(self):
            """The design and its view are still there (Publish Video's check: a design
            closed while its video is written, its view gone) and so is the study's dialog."""
            try:
                return super()._alive() and not self.panel._closed
            except Exception:
                return False

        def _show_frame(self, board, step):
            if not self._alive():
                raise RuntimeError(tr("the Motion Study was closed"))
            # (the view's saveImage renders the scene as the pose left it: nothing to wait for)
            if not self.panel._pose(float(step)):
                raise RuntimeError(tr("it was cancelled"))

        def _restore_view(self):
            if not self._alive():
                return
            if self.camera is not None and self.view is not None:
                from . import animation_view

                animation_view.set_camera(self.view, self.camera)
            self.panel._pose(float(self.panel.slider.value()))

    return StudyVideoJob


def StudyVideoJob(panel, settings, steps):
    return _study_video_job()(panel, settings, steps)


class MotionStudyPanel(_JointsPanel):
    """Fusion's Motion Study: the joints to move, a value for each at chosen steps (0 to
    100), the step slider to look, Play (once, loop or ping-pong) at a speed. The
    components go back where they were when the dialog closes."""

    title = tr("Motion Study")
    icon = "motion_study"
    needs_pick = (NeedsPick,)
    hover_boxes = ()
    last = None

    def __init__(self, doc, feature=None):
        self.study = feature
        self.data = joints.study_data(feature)
        self.playing = False
        self.play_started = 0.0
        self.run = self.run_of = None  # contact.StudyRun, and the points it was made for
        self.posed = 0.0  # the step the parts stand at
        super().__init__(
            doc, tr("Motion Study") if feature is None else tr("Edit Motion Study"), feature is not None
        )
        MotionStudyPanel.last = self
        self.target = feature
        self.start_places = joints.placements(doc)
        self.timer = QtCore.QTimer()
        self.timer.setInterval(PLAY_MS)
        self.timer.timeout.connect(self._tick)
        self._fill()
        self.activate("joints")
        if feature is None:
            self.start_from_selection()
        self.dirty = True
        self._timer.stop()
        self._recompute()

    def build_form(self):
        self.form_box(self.layout, "joints", tr("Joints"), tr("Select"))
        self.joint_box, _ = self.form_combo(self.layout, tr("Joint"), [], None, self._joint_changed)
        self.step = WholeBox()
        self.step.setObjectName("Fission180Study_step")
        self.step.setRange(0, motion_core.STUDY_STEPS)
        self.layout.addRow(QtWidgets.QLabel(tr("Step", about="a place on the bar of a motion study, 0 to 100")), self.step)
        self.value_field, self.value_caption = self.form_field(
            self.layout, tr("Value"), 0.0, "deg", lambda v: None
        )
        buttons = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(buttons)
        row.setContentsMargins(0, 0, 0, 0)
        self.set_point = QtWidgets.QPushButton(tr("Set Point"))
        self.set_point.setObjectName("Fission180Study_set")
        self.set_point.setToolTip(tr("The joint takes this value at this step"))
        self.set_point.clicked.connect(lambda *_: self._guarded(self._set_point))
        self.delete_point = QtWidgets.QPushButton(tr("Delete Point"))
        self.delete_point.setObjectName("Fission180Study_delete")
        self.delete_point.clicked.connect(lambda *_: self._guarded(self._delete_point))
        row.addWidget(self.set_point)
        row.addWidget(self.delete_point)
        self.layout.addRow(QtWidgets.QLabel(""), buttons)
        self.table = QtWidgets.QTableWidget(0, 3)
        self.table.setObjectName("Fission180Study_points")
        self.table.setHorizontalHeaderLabels([tr("Step", about="a place on the bar of a motion study, 0 to 100"), tr("Joint"), tr("Value")])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setMinimumHeight(90)
        self.graph = StudyGraph(self._graph_clicked, self._point_moved, self._point_deleted)
        self.layout.addRow(self.graph)
        self.layout.addRow(self.table)
        self.enter_filter = _EnterSetsPoint(self)
        self._watch_enter(self.step)
        self._watch_enter(self.value_field.widget)
        self.slider = mirror.keep(QtWidgets.QSlider(QtCore.Qt.Horizontal))
        self.slider.setObjectName("Fission180Study_slider")
        self.slider.setRange(0, motion_core.STUDY_STEPS)
        self.slider.valueChanged.connect(lambda v: self._guarded(lambda: self._scrub(v)))
        self.layout.addRow(QtWidgets.QLabel(tr("Playhead")), self.slider)
        self.mode_box, _ = self.form_combo(
            self.layout,
            tr("Mode"),
            [(motion_core.STUDY_MODE_LABELS[m], m) for m in motion_core.STUDY_MODES],
            "once",
            self._mode_changed,
        )
        self.speed = NumberBox()
        self.speed.setObjectName("Fission180Study_speed")
        self.speed.setRange(0.25, 4.0)
        self.speed.setSingleStep(0.25)
        self.speed.setValue(1.0)
        self.speed.valueChanged.connect(lambda v: self._guarded(self._speed_changed))
        self.layout.addRow(QtWidgets.QLabel(tr("Speed")), self.speed)
        self.play = QtWidgets.QPushButton(tr("Play"))
        self.play.setObjectName("Fission180Study_play")
        self.play.setCheckable(True)
        self.play.toggled.connect(lambda on: self._guarded(lambda: self._play(on)))
        self.layout.addRow(QtWidgets.QLabel(""), self.play)
        # Fusion renders a motion study into a video (Autodesk blog "Rendering Motion
        # Studies"); here the 3D view is written frame by frame, as Publish Video does
        self.save_video = QtWidgets.QPushButton(tr("Save Video..."))
        self.save_video.setObjectName("Fission180Study_video")
        self.save_video.setToolTip(
            tr("Save the study, played once at its speed, as a video (MP4, or AVI by the name)")
        )
        self.save_video.clicked.connect(lambda *_: self._guarded(self._save_video))
        self.video_note = QtWidgets.QLabel("")
        self.video_note.setObjectName("Fission180Study_video_note")
        self.video_note.setWordWrap(True)
        self.layout.addRow(self.save_video, self.video_note)
        self.video_job = None

    # -- Enter and the graph -----------------------------------------------------------------
    def _watch_enter(self, widget):
        """Enter in this box (or the line it types into) sets the point."""
        try:
            widget.installEventFilter(self.enter_filter)
            for child in widget.findChildren(QtWidgets.QLineEdit):
                child.installEventFilter(self.enter_filter)
        except Exception as exc:
            warn("Motion Study: %s" % exc)

    def _enter_pressed(self, widget):
        """Enter in the Step or the value box: what was typed is taken, then the point is
        set (the value box reads its text when it loses the keyboard)."""
        try:
            for box in (self.step, self.value_field.widget):
                if hasattr(box, "interpretText"):
                    box.interpretText()
        except Exception:
            pass
        self._guarded(self._set_point)

    def _graph_clicked(self, name, step):
        """A click on a joint's line: that joint and step are the current ones, the value
        box shows the line's value there and takes the typing (Enter sets the point)."""
        if self._closed or self.doc.getObject(name) is None:
            return
        self._play(False)
        hole_common.set_combo(self.joint_box, name)
        self._joint_changed()
        self.step.setValue(int(step))
        now = motion_core.study_value(self.data["keys"].get(name, []), step)
        if now is not None:
            self.value_field.set_value(round(now, 6))
        self.slider.setValue(int(step))
        try:
            self.value_field.widget.setFocus()
            self.value_field.widget.selectAll()
        except Exception:
            pass

    def _point_moved(self, name, step, to_step, value):
        """A point dragged on the graph: the joint gets that value at that step, within its
        limits, and the model shows it. Returns the step it has now."""
        joint = self.doc.getObject(name)
        if self._closed or joint is None:
            return step
        self._play(False)
        motion = joints.default_motion(joint)
        clamped = joints.clamp_values(
            joint, value if motion == "angle" else None, value if motion == "slide" else None
        )
        value = clamped[0 if motion == "angle" else 1]
        keys, there = motion_core.move_key(self.data["keys"].get(name, []), step, to_step, value)
        self.data["keys"][name] = [list(k) for k in keys]
        self._fill()
        hole_common.set_combo(self.joint_box, name)
        self._joint_changed()
        self.step.setValue(int(there))
        self.value_field.set_value(value)
        self.changed()
        if self.slider.value() != int(there):
            self.slider.setValue(int(there))
        else:
            self._pose(there)
        return there

    def _point_deleted(self, name, step):
        self._play(False)
        self._drop_points([(name, step)])

    def _drop_points(self, points):
        for name, step in points:
            self.data["keys"][name] = [
                list(k) for k in motion_core.drop_key(self.data["keys"].get(name, []), step)
            ]
        self._fill()
        self.changed()
        self._pose(float(self.slider.value()))

    def _show_graph(self):
        lanes = [(jt.Name, jt.Label, self.data["keys"].get(jt.Name, [])) for jt in self._joints()]
        self.graph.set_data(lanes, self.slider.value())

    # -- the form ---------------------------------------------------------------------------
    def _joints(self):
        out = []
        for name in self.data["joints"]:
            obj = self.doc.getObject(name)
            if obj is not None and joints.is_joint(obj):
                out.append(obj)
        return out

    def _fill(self):
        self._quiet = True
        try:
            picked = self._joints()
            self.fields["joints"].set_text(", ".join(j.Label for j in picked))
            current = self.joint_box.currentData()
            hole_common.fill_combo(self.joint_box, [(j.Label, j.Name) for j in picked], current)
            self.table.setRowCount(0)
            for joint in picked:
                for step, value in sorted(self.data["keys"].get(joint.Name, [])):
                    r = self.table.rowCount()
                    self.table.insertRow(r)
                    turned = joints.default_motion(joint) == "angle"
                    shown = "%g°" % value if turned else design_units.length_text(value, self.doc)
                    for c, text in enumerate(("%g" % step, joint.Label, shown)):
                        item = QtWidgets.QTableWidgetItem(text)
                        item.setData(QtCore.Qt.UserRole, (joint.Name, step))
                        self.table.setItem(r, c, item)
            hole_common.set_combo(self.mode_box, self.data.get("mode", "once"))
            self.speed.setValue(float(self.data.get("speed", 1.0)))
        finally:
            self._quiet = False
        self._joint_changed()
        self._show_graph()

    def _joint_changed(self):
        name = self.joint_box.currentData()
        joint = self.doc.getObject(name) if name else None
        motion = joints.default_motion(joint) if joint is not None else "angle"
        unit = _unit(motion)
        if getattr(self.value_field, "unit", None) != unit:
            field = DistanceField(0.0, unit=unit, on_change=lambda v: None)
            field.widget.setObjectName("Fission180Study_value")
            _swap_box(self.layout, self.value_field.widget, field.widget)
            self.value_field = field
            self._watch_enter(field.widget)
        self.value_field.widget.setObjectName("Fission180Study_value")
        self.value_caption.setText(_motion_label(motion))

    def _mode_changed(self):
        self.data["mode"] = self.mode_box.currentData()
        self.changed()

    def _speed_changed(self):
        self.data["speed"] = float(self.speed.value())
        self.changed()

    # -- picks -------------------------------------------------------------------------------
    def allow_object(self, obj):
        return joints.is_joint(obj) or joints.part_of(obj) is not None

    def allow_pick(self, pick):
        return True

    def picked_raw(self, root, sub, point):
        joint, why = _joint_from(root, sub, point, self.doc)
        if joint is None:
            if why:
                self.refuse(why)
            return
        if joints.fusion_type(joint) == "rigid":
            self.refuse(tr("{joint} is rigid: it has no motion to study.", joint=joint.Label))
            return
        names = self.data["joints"]
        if joint.Name in names:
            names.remove(joint.Name)  # a click on a picked joint drops it
            self.data["keys"].pop(joint.Name, None)
        else:
            names.append(joint.Name)
            now = joints.joint_motion_value(joint, joints.default_motion(joint))
            self.data["keys"][joint.Name] = [[0.0, round(now, 9)]]  # where it stands now
        self._fill()
        hole_common.set_combo(self.joint_box, joint.Name)
        self._joint_changed()
        self.took()
        self.changed()

    def cleared(self, name):
        self._play(False)
        self.data["joints"] = []
        self.data["keys"] = {}
        self._fill()
        self.changed()

    # -- key points --------------------------------------------------------------------------
    def _set_point(self):
        name = self.joint_box.currentData()
        if not name:
            self.refuse(tr("Pick a joint first."))
            return
        keys = self.data["keys"].get(name, [])
        keys = motion_core.set_key(keys, self.step.value(), self.value_field.value())
        self.data["keys"][name] = [list(k) for k in keys]
        self._fill()
        hole_common.set_combo(self.joint_box, name)
        self.took()
        self.changed()
        # the model shows the point just set (Fusion: "press Enter, the model updates")
        if not self.playing:
            if self.slider.value() != self.step.value():
                self.slider.setValue(self.step.value())
            else:
                self._pose(float(self.step.value()))

    def _delete_point(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        if not rows:
            self.refuse(tr("Click a point in the list first."))
            return
        self._drop_points([self.table.item(r, 0).data(QtCore.Qt.UserRole) for r in rows])

    # -- playing -----------------------------------------------------------------------------
    def _pose(self, step):
        key = json.dumps([self.data["joints"], self.data["keys"]], sort_keys=True)
        if self.run is None or self.run_of != key:  # (other points: from the start again)
            self.run = contact.StudyRun(self.doc, json.loads(json.dumps(self.data)), self.start_places)
            self.run_of = key
        try:
            self.run.pose(step)
        except contact.CalledOff as exc:  # (Cancel, while it was found out what is in the way)
            self._play(False)
            self._show_step(self.posed)
            self.note.setText(str(exc))
            self._copies_follow()
            return False
        self.posed = step
        if self.run.hit is not None:
            self.note.setText(
                tr(
                    "{first} and {second} touch: the motion stops there (contact is on).",
                    first=self.run.hit[0].Label,
                    second=self.run.hit[1].Label,
                )
            )
        elif self.run.paths:
            said = [contact.ignored_text(path.mech.watch) for path, _names in self.run.paths]
            self.note.setText(tjoin(" ", [t for t in said if t]))
        self._copies_follow()
        return True

    def _show_step(self, step):
        self._quiet = True
        try:
            self.slider.setValue(int(round(step)))
        finally:
            self._quiet = False

    def _copies_follow(self):
        """The copies of a moved subassembly (a pattern of fingers) follow it at once: those in
        which something moved (every copy was computed for each picture of the study)."""
        if not self.changes.settle(more=True):
            _copies_follow(self.doc)

    def _scrub(self, value):
        self.graph.set_playhead(value)
        if self._quiet or self.playing:
            return
        self._pose(float(value))

    def _play(self, on):
        doc_epoch.in_motion(self, False)
        if not on:
            self.playing = False
            self.timer.stop()
            if self.play.isChecked():
                self.play.blockSignals(True)
                self.play.setChecked(False)
                self.play.blockSignals(False)
            self.play.setText(tr("Play"))
            return
        if not self._joints():
            self.play.setChecked(False)
            self.refuse(tr("Pick the joints to move first."))
            return
        self.playing = True
        self.play.setText(tr("Stop"))
        self.play_started = time.perf_counter()
        doc_epoch.in_motion(self, True)
        self.timer.start()

    def _tick(self):
        try:
            if not self.playing or self._closed:
                self.timer.stop()
                return
            if contact_progress.busy():  # (this timer runs inside the step before it, too)
                return
            seconds = time.perf_counter() - self.play_started
            step, done = motion_core.study_step(
                seconds, motion_core.STUDY_STEPS, self.data.get("speed", 1.0), self.data["mode"]
            )
            began = time.perf_counter()
            if not self._pose(step):
                return
            took = time.perf_counter() - began
            if took > STANDS_S:  # (it goes on from here, not where it would be by now)
                self.play_started += took
            self._show_step(step)
            if done:
                self._play(False)
        except Exception as exc:
            warn("Motion Study: %s" % exc)
            self._play(False)

    # -- Save Video ----------------------------------------------------------------------------
    def _save_video(self):
        if self.video_job is not None and not self.video_job.finished:
            self.video_job.cancel()  # pressed again while saving: stop
            return
        if not self._joints():
            self.refuse(tr("Pick the joints to move first."))
            return
        import os

        from . import animation_video

        start = animation_video.default_path(self.doc, tr("Motion Study"), "mp4")
        picker = SAVE_PICKER[0]
        if picker is not None:
            chosen = picker(start)
        else:
            import FreeCADGui as Gui

            chosen, _filter = QtWidgets.QFileDialog.getSaveFileName(
                Gui.getMainWindow(), tr("Save Video"), start, tr("MP4 video (*.mp4);;AVI video (*.avi)")
            )
        if not chosen:
            return
        if not os.path.splitext(chosen)[1]:
            chosen += ".mp4"
        kind = "avi" if chosen.lower().endswith(".avi") else "mp4"
        if kind == "mp4" and animation_video.mp4_problem() is not None:
            kind = "avi"
            chosen = os.path.splitext(chosen)[0] + ".avi"
        width, height = animation_video.window_size(self.doc)
        settings = {
            "names": [],
            "format": kind,
            "path": chosen,
            "fps": VIDEO_FPS,
            "width": int(width) // 2 * 2,
            "height": int(height) // 2 * 2,
        }
        self._play(False)
        steps = motion_core.video_steps(VIDEO_FPS, self.data.get("speed", 1.0))
        self.video_job = StudyVideoJob(self, settings, steps)
        self.save_video.setText(tr("Stop"))
        self.video_note.setText(trn("Saving the video: {done} of {n} frame.", "Saving the video: {done} of {n} frames.", len(steps), done=0))
        self.video_job.start()

    def _video_progress(self, done, total):
        self.video_note.setText(trn("Saving the video: {done} of {n} frame.", "Saving the video: {done} of {n} frames.", total, done=done))

    def _video_finished(self, path, error):
        if self._closed:
            return
        self.save_video.setText(tr("Save Video..."))
        if error:
            self.video_note.setText("" if error == "cancelled" else tr("⚠ The video was not saved: {error}", error=error))
            return
        self.video_note.setText(tr("Saved {file}.", file=path))
        log("motion study video saved: %s" % path)

    # -- the step ----------------------------------------------------------------------------
    def apply(self):
        if not self._joints():
            raise NeedsPick(
                tr("Click the joints to move (their rows in the browser or timeline, or a "
                "jointed component), then set their values at the steps.")
            )
        if self.study is None:
            self.study = joints.create_motion_study(self.doc, self.data)
            self.target = self.study
        else:
            joints.set_motion_study(self.study, self.data)
        attach_views(self.doc)

    def preview_steps(self):
        return [self.study] if self.study is not None else []

    def can_finish(self):
        return "" if self.study is not None else tr("Pick the joints to move.")

    def before_close(self, ok):
        self._play(False)
        if self.video_job is not None and not self.video_job.finished:
            self.video_job.cancel()
        try:
            joints.apply_placements(self.doc, self.start_places)
            joints.solve(self.doc)
            self._copies_follow()
        except Exception as exc:
            warn("Motion Study: %s" % exc)

    def remove_handles(self):
        try:
            self.timer.stop()
        except Exception:
            pass
        super().remove_handles()


def _copies_follow(doc):
    """The copies of a moved subassembly (a pattern of fingers) follow it at once."""
    try:
        from . import instances

        instances.follow(doc)
    except Exception as exc:
        warn("Motion Study: %s" % exc)


# -- commands --------------------------------------------------------------------------------------
class _Command:
    text = ""
    tip = ""
    icon = "joint"

    def GetResources(self):
        return {"MenuText": self.text, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        return App.ActiveDocument is not None

    def run(self):
        pass

    def Activated(self):
        try:
            self.run()
        except Exception as exc:
            warn("%s could not start: %s" % (self.text, exc))


class MotionLinkCommand(_Command):
    text = tr("Motion Link")
    tip = (
        tr("Tie two joints' motion: when one moves, the other follows by a ratio (a gear and a "
        "rack, two gears).")
    )
    icon = "motion_link"

    def IsActive(self):
        doc = App.ActiveDocument
        return doc is not None and joints.have_motion(doc, 2)

    def run(self):
        doc = App.ActiveDocument
        if doc is None or not joints.have_motion(doc, 2):
            commands.tell(tr("A motion link needs two joints with a motion (Revolute, Slider...)."))
            return
        _start(MotionLinkPanel)


class NewContactSetCommand(_Command):
    text = tr("New Contact Set")
    tip = tr("Components that stop where they touch while contact sets are on.")
    icon = "contact_set"

    def IsActive(self):
        doc = App.ActiveDocument
        return doc is not None and joints_ui.has_parts(doc, 2)

    def run(self):
        doc = App.ActiveDocument
        if doc is None or len(joints.parts(doc)) < 2:
            commands.tell(tr("A contact set needs two components or bodies in the design."))
            return
        _start(ContactSetPanel)


class EnableContactSetsCommand(_Command):
    text = tr("Enable Contact Sets")
    tip = tr("The components of each contact set stop where they touch when moved.")
    icon = "contact_set"

    def run(self):
        set_contact("sets")


class EnableAllContactCommand(_Command):
    text = tr("Enable All Contact")
    tip = tr("Every component stops where it touches another when moved (slower).")
    icon = "contact_set"

    def run(self):
        set_contact("all")


class DisableContactCommand(_Command):
    text = tr("Disable Contact")
    tip = tr("Components move through each other (the default).")
    icon = "contact_set"

    def run(self):
        set_contact("off")


class MotionStudyCommand(_Command):
    text = tr("Motion Study")
    tip = tr("Set joint values at steps and play them back (once, in a loop or back and forth).")
    icon = "motion_study"

    def IsActive(self):
        doc = App.ActiveDocument
        return doc is not None and joints.have_motion(doc)

    def run(self):
        doc = App.ActiveDocument
        if doc is None or not joints.have_motion(doc):
            commands.tell(tr("Make a joint with a motion (Revolute, Slider...) first."))
            return
        _start(MotionStudyPanel)


class ComponentDragCommand(_Command):
    text = tr("Component Drag")
    tip = (
        tr("When ticked, dragging a component with the mouse moves it along its joints; "
        "untick it to draw a selection box from a component instead.")
    )
    icon = "component_drag"

    def IsActive(self):
        return True

    def run(self):
        joints_drag.toggle()


def edit_motion_link(feature):
    _edit(MotionLinkPanel, feature)


def edit_contact_set(feature):
    _edit(ContactSetPanel, feature)


def edit_motion_study(feature):
    _edit(MotionStudyPanel, feature)


COMMANDS = {
    "Fission180_MotionLink": MotionLinkCommand,
    "Fission180_NewContactSet": NewContactSetCommand,
    "Fission180_EnableContactSets": EnableContactSetsCommand,
    "Fission180_EnableAllContact": EnableAllContactCommand,
    "Fission180_DisableContact": DisableContactCommand,
    "Fission180_MotionStudy": MotionStudyCommand,
    "Fission180_ComponentDrag": ComponentDragCommand,
}
EDITORS = {
    "Fission180::MotionLink": edit_motion_link,
    "Fission180::ContactSet": edit_contact_set,
    "Fission180::MotionStudy": edit_motion_study,
}
