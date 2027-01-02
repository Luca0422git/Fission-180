# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM > MODIFY > Edit Form: Fusion's way to push and pull clay.

Pick faces, edges, points or whole bodies (Selection Filter); the manipulator stands on them: arrows
move, squares move in a plane, discs turn, cubes scale along an axis, the ball in the middle scales
evenly (Transform Mode shows only some of them; Coordinate Space says which way they point). Alt held
as a handle is taken pulls new faces out of picked faces or rim edges, Alt + Ctrl keeps creases.
Soft Modification takes the points round about along; Object Snap sets the picked points onto the other bodies in sight. The dialog stays open for as many moves as one
likes: Ctrl+Z takes back the last, OK keeps them all as one undo step, Cancel none.

The sums are form_edit's (no Qt, unit tested). Spec: docs/fission180/parity/form-window.md."""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, form_edit as core, form_pick, form_snap, hole_common, log, taskui, warn
from . import form_cage as fc
from .compat import QtCore, QtWidgets
from .number_box import WholeBox
from .i18n import tfmt, tjoin, tr, trn

V = App.Vector
MODES = (tr("All"), tr("Translation"), tr("Rotation"), tr("Scale", about="noun: making larger or smaller"))
FILTERS = {tr("All"): ("points", "edges", "faces"), tr("Vertex"): ("points",), tr("Edge"): ("edges",),
           tr("Face"): ("faces",), tr("Body"): ("bodies",)}  # fmt: skip
WORDS = {
    "points": lambda n: trn("{n} vertex", "{n} vertices", n),
    "edges": lambda n: trn("{n} edge", "{n} edges", n),
    "faces": lambda n: trn("{n} face", "{n} faces", n),
    "bodies": lambda n: trn("{n} body", "{n} bodies", n),
}  # fmt: skip
SPREADS = ((tr("Grow"), "grow", "Shift+Up"), (tr("Shrink"), "shrink", "Shift+Down"), (tr("Loop"), "loop", "Alt+P"),
           (tr("Loop Grow"), "loop_grow", "Alt+O"), (tr("Ring"), "ring", "Alt+L"), (tr("Select Next"), "next", "Alt+Right"),
           (tr("Select Previous"), "previous", "Alt+Left"), (tr("Invert Selection"), "invert", "Alt+N"))  # fmt: skip
_KEPT = {"mode": "All", "space": core.WORLD, "filter": "All"}  # as the person left them


class EditFormPanel(taskui.Panel):
    title = tr("Edit Form")
    icon = "form_edit_form"

    def __init__(self, session):
        self.session = session
        commands.hush()  # (an older hint would hang over the dialog)
        super().__init__(session.doc, tr("Edit Form"))
        self.held = {k: list(v) for k, v in session.picks.items()}
        self.triad, self.mover, self.frame = None, None, None
        self.values, self.drag = dict(core.NONE), None
        self.done, self.undone, self.before = [], [], None
        self.value_boxes = taskui.ValueBoxes(self)
        self._build()
        self.finish_layout()
        session.panel = self
        if session.analysis is not None:  # (the clay is in colours: the numbers are said here)
            session.analysis.told = self.message.setText
        self._filter_changed()
        self._begin()

    # -- the dialog ----------------------------------------------------------------------------------
    def _build(self):
        self.field = hole_common.SelectionField(self, "picks", tr("Select"))
        self.field.button.setObjectName("Fission180EditForm_picks")
        self.layout.addRow(tr("Faces, Edges, Points"), self.field.widget)
        self.field.set_active(True)
        self.mode = self._combo("mode", tr("Transform Mode"), MODES, _KEPT["mode"], self._mode_changed)
        self.space = self._combo("space", tr("Coordinate Space"), core.SPACES, _KEPT["space"], self._space_changed)
        self.filter = self._combo("filter", tr("Selection Filter"), FILTERS, _KEPT["filter"], self._filter_changed)
        options = QtWidgets.QGroupBox(tr("Selection Options"))
        grid = QtWidgets.QGridLayout(options)
        for n, (text, name, key) in enumerate(SPREADS):
            button = QtWidgets.QPushButton(text)
            button.setObjectName("Fission180EditForm_" + name)
            button.setToolTip(tfmt("{name} ({key})", name=text, key=key))
            button.clicked.connect(lambda _=False, w=name: self._safely(self.session.spread, w))
            grid.addWidget(button, n // 2, n % 2)
        self.layout.addRow(options)
        self.soft = self._check("soft", tr("Soft Modification"), self._soft_changed)
        self.extent = self._combo("extent", tr("Extent Type"), core.EXTENTS, core.EXTENTS[0], self._soft_changed)
        self.reach = taskui.DistanceField(self._first_reach(), "mm", lambda _v: self._safely(self._soft_changed))
        self.reach.widget.setObjectName("Fission180EditForm_reach")
        self.layout.addRow(tr("Distance"), self.reach.widget)
        self.count = WholeBox()
        self.count.setObjectName("Fission180EditForm_count")
        self.count.setRange(0, 1000)
        self.count.setValue(2)
        self.count.valueChanged.connect(lambda *_: self._safely(self._soft_changed))
        self.layout.addRow(tr("Face Count"), self.count)
        self.transition = self._combo("transition", tr("Transition", about="how the effect of a move fades out over the faces around"), core.TRANSITIONS, "Smooth", self._soft_changed)
        self.snap = self._check("snap", tr("Object Snap"), self._show_rows)
        self.snap.setToolTip(tr("After each move the picked points go onto the other bodies in sight"))
        self.snap_way = self._combo("snap_way", tr("Snap Direction"), form_snap.WAYS, form_snap.WORLD, self._show_rows)
        self.snap_off = taskui.DistanceField(0.0, "mm", lambda _v: None)
        self.snap_off.widget.setObjectName("Fission180EditForm_snap_off")
        self.layout.addRow(tr("Offset"), self.snap_off.widget)
        self.targets = None  # (the bodies in sight, read when the first move snaps)
        self.numbers = self._check("numbers", tr("Numerical Inputs"), self._show_rows)
        self.boxes = {}
        for kind, what, label, unit in (
            ("move", "distance", lambda a: tr("{axis} Distance", axis=a), "mm"),
            ("turn", "angle", lambda a: tr("{axis} Angle", axis=a), "deg"),
            ("scale", "scale", lambda a: tr("{axis} Scale", axis=a), ""),
        ):
            for i, axis in enumerate("XYZ"):
                box = taskui.DistanceField(core.NONE[kind, i], unit, lambda _v: self._safely(self._typed))
                box.widget.setObjectName("Fission180EditForm_%s_%s" % (axis.lower(), what))
                self.layout.addRow(label(axis), box.widget)
                self.boxes[kind, i] = box
        self._show_rows()

    def _combo(self, name, label, choices, now, changed):
        combo = QtWidgets.QComboBox()
        combo.setObjectName("Fission180EditForm_" + name)
        combo.addItems(list(choices))
        combo.setCurrentText(now)
        combo.currentIndexChanged.connect(lambda *_: self._safely(changed))
        self.layout.addRow(label, combo)
        return combo

    def _check(self, name, label, changed):
        box = QtWidgets.QCheckBox(label)
        box.setObjectName("Fission180EditForm_" + name)
        box.toggled.connect(lambda *_: self._safely(changed))
        self.layout.addRow(box)
        return box

    def _safely(self, act, *args):
        if self._closed or getattr(self, "_writing", False):
            return
        try:
            act(*args)
        except fc.FormError as exc:
            self.message.setText("⚠ %s" % str(exc))
        except Exception as exc:
            warn("Edit Form: %s" % exc)

    def _show_rows(self):
        soft, by_count = self.soft.isChecked(), self.extent.currentText() == "Face Count"
        rows = [(self.extent, soft), (self.reach.widget, soft and not by_count),
                (self.count, soft and by_count), (self.transition, soft),
                (self.snap_way, self.snap.isChecked()), (self.snap_off.widget, self.snap.isChecked())]  # fmt: skip
        shown = {"All": ("move", "turn", "scale"), "Translation": ("move",), "Rotation": ("turn",),
                 "Scale": ("scale",)}[self.mode.currentText()]  # fmt: skip
        rows += [(box.widget, self.numbers.isChecked() and key[0] in shown) for key, box in self.boxes.items()]
        for widget, on in rows:
            widget.setVisible(on)
            label = self.layout.labelForField(widget)
            if label is not None:
                label.setVisible(on)

    def _first_reach(self):
        points = self.session.cage.points
        return round(float((points.max(0) - points.min(0)).max()) / 2, 1) if len(points) else 10.0

    # -- what the session asks -------------------------------------------------------------------------
    def kinds(self):
        return FILTERS[self.filter.currentText()]

    def picks(self):
        return self.held

    def picked(self, found, add, whole=False):
        from .form_ui import merged

        self._hold(merged(self.held, found, add))

    def handles_clicks(self):
        return False

    def activate(self, _name):
        self.field.set_active(True)

    def clear_field(self, _name):
        self._hold({})

    def _hold(self, picks):
        from .form_ui import nothing

        self.held = nothing(picks)
        self._begin()

    def _begin(self):
        """Other picks (or another space): the numbers start from here."""
        session = self.session
        self.values, self.drag = dict(core.NONE), None
        self.start = session.visit.cage
        self._prepare()
        self._write()
        parts = [WORDS[kind](len(some)) for kind, some in self.held.items() if some and kind in WORDS]
        self.field.set_text(tjoin(", ", parts))
        session.base.pick(self.held)
        self._place_triad()
        session.redraw()

    def _prepare(self):
        session, look = self.session, self.session.view.look
        self.frame = self.mover = None
        if look is None:
            return
        places = look.points[look.verts]
        space = self.space.currentText()
        eye = None
        if space == core.VIEW:
            turn = session.placement.Rotation.inverted().multiply(session.view3d.getCameraOrientation())
            eye = [tuple(turn.multVec(V(*axis))) for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
        self.frame = core.frame(self.start, self.held, space, places, eye)
        self._make_mover(places)

    def _make_mover(self, places=None):
        if self.frame is None:
            return
        soft = None
        if self.soft.isChecked():
            by_count = self.extent.currentText() == "Face Count"
            soft = {"extent": self.extent.currentText(), "transition": self.transition.currentText(),
                    "reach": self.count.value() if by_count else max(self.reach.value(), 0.0)}  # fmt: skip
        self.mover = core.Move(self.start, self.held, self.frame, self.space.currentText(), places, soft)

    # -- the manipulator ------------------------------------------------------------------------------
    def _centre(self):
        move = sum((self.values["move", i] * self.frame.axes[i] for i in range(3)), self.frame.centre * 1.0)
        return self.session.placement.multVec(V(*move))

    def _place_triad(self):
        self._drop_triad()
        if self.frame is None or self.mover is None or not self.mover.moving:
            return
        from . import move_ui

        mode, turn = self.mode.currentText(), self.session.placement.Rotation
        centre = self._centre()
        self.triad = move_ui.Triad(
            self.session.view3d, centre, taskui.handle_size_at(self.session.view3d, centre),
            turns=mode in ("All", "Rotation"), moves=mode in ("All", "Translation"),
            planes=mode in ("All", "Translation"), scales=mode in ("All", "Scale"),
            axes=[turn.multVec(V(*axis)) for axis in self.frame.axes],
            on_drag=self._dragged, on_release=self._released, on_handle=self._handle)  # fmt: skip

    def on_handle(self, pixel):
        triad = self.triad
        return triad is not None and (triad.dragging() or triad.handle_at(pixel) is not None)

    def _drop_triad(self):
        triad, self.triad = self.triad, None
        if triad is not None:
            triad.remove()

    def _handle(self, handle):
        """The value box goes beside the handle in use."""
        if self._closed or self.triad is None or tuple(handle) not in self.boxes:
            return
        box = self.boxes[tuple(handle)]
        self.value_boxes.attach(self.triad, "%s%d" % tuple(handle), lambda: box.widget.text(),
                                lambda text: self._box_typed(box, text))  # fmt: skip

    def _box_typed(self, box, text):
        try:
            box.take(box.parse(text.strip().lstrip("=")))
            return True
        except ValueError as exc:
            self.message.setText("⚠ %s" % str(exc))
            return False

    def _dragged(self, kind, index, value):
        if self._closed or self.mover is None:
            return
        try:
            if self.drag is None:
                self._drag_begins()
            now = dict(self.drag)
            if kind == "plane":
                now["move", (index + 1) % 3] += value[0]
                now["move", (index + 2) % 3] += value[1]
            elif kind == "scale":
                for i in range(3) if index == 3 else (index,):
                    now["scale", i] *= value
            else:
                now[kind, index] += value
            self.values = {k: round(v, 4 if k[0] == "scale" else 3) for k, v in now.items()}
            self._apply()
            self._write()
        except fc.FormError as exc:
            self.message.setText("⚠ %s" % str(exc))
        except Exception as exc:
            warn("Edit Form, drag: %s" % exc)

    def _drag_begins(self):
        self.before = self._state()  # (from before the new faces)
        held = self.session.mouse.modifiers
        if held & QtCore.Qt.AltModifier:
            keep = bool(held & QtCore.Qt.ControlModifier)
            try:
                cage, after = core.pull_out(self.mover.cage(self.values), self.held, keep)
            except fc.FormError as exc:
                self.message.setText("⚠ %s" % str(exc))
            else:
                from .form_ui import nothing

                session = self.session
                self.start, self.held, self.values = cage, nothing(after), dict(core.NONE)
                self._take(cage)
                frame = self.frame
                self.frame = core.Frame(self._here(frame), frame.axes)
                self._make_mover()
                session.base.pick(self.held)
        self.drag = dict(self.values)

    def _here(self, frame):
        back = self.session.placement.inverse().multVec(self.triad.center)
        return (back.x, back.y, back.z) if self.triad is not None else frame.centre

    def _released(self):
        if self.drag is not None:
            self.drag = None
            self._commit()

    # -- the cage ---------------------------------------------------------------------------------------
    def _apply(self):
        """The points where the numbers put them, in the picture only."""
        self.points = self.mover.points(self.values)
        self.session.view.move(self.points)
        if self.triad is not None:
            self.triad.set_center(self._centre())

    def _take(self, cage):
        """`cage` is what the dialog works on from now."""
        session = self.session
        from . import form_draft

        session.visit = session.visit.with_cage(cage, form_draft.next_name(session.draft))
        session.show()

    def _commit(self):
        """A move is over: one step of the dialog's own Undo."""
        cage, said, snapped = self.mover.cage(self.values), "", 0
        if self.snap.isChecked() and any(self.values[k] != core.NONE[k] for k in self.values):
            try:
                cage, snapped = self._snapped(cage)
                said = "" if snapped else tr("Nothing to snap to in this direction: the points stay.")
            except fc.FormError as exc:
                said = "⚠ %s" % str(exc)
        self._remember(self.before)
        self.before = None
        self._take(cage)
        self.message.setText(said)
        if snapped:  # (the points are not where the numbers say: they count from here again)
            self._begin()
        else:
            self._place_triad()

    def _snapped(self, cage):
        """Object Snap: (the cage with the picked points on the bodies in sight, how many went)."""
        session = self.session
        if self.targets is None:
            self.targets = form_snap.targets_in_sight(session.context())
        way = None
        if self.snap_way.currentText() == form_snap.VIEW:
            turn = session.placement.Rotation.inverted().multiply(session.view3d.getCameraOrientation())
            way = tuple(turn.multVec(V(0, 0, -1)))
        return form_snap.snap(cage, form_pick.points_of(cage, self.held), self.targets, session.context().kind,
                              self.snap_off.value(), way)  # fmt: skip

    def _remember(self, before=None):
        self.done.append(before or self._state())
        self.undone = []

    def _state(self):
        return (self.session.visit, {k: list(v) for k, v in self.held.items()})

    def _typed(self):
        if self.mover is None:
            return
        self.values = {k: float(b.value()) for k, b in self.boxes.items()}
        self._apply()
        self._commit()

    def _write(self):
        self._writing = True
        try:
            for key, box in self.boxes.items():
                if abs(box.value() - self.values[key]) > 1e-9:
                    box.set_value(self.values[key])
        finally:
            self._writing = False

    def edit(self, title, cage, after=None):
        """A change of another tool inside the dialog (Del)."""
        self._remember()
        self._take(cage)
        self._hold(after or {})
        log("Edit Form: %s" % title)

    # -- its rows changed ----------------------------------------------------------------------------------
    def _mode_changed(self):
        _KEPT["mode"] = self.mode.currentText()
        self._show_rows()
        self._place_triad()

    def _space_changed(self):
        _KEPT["space"] = self.space.currentText()
        self._begin()

    def _filter_changed(self):
        _KEPT["filter"] = self.filter.currentText()
        self.session.base.hover(None)

    def _soft_changed(self):
        self._show_rows()
        if self.mover is None:
            return
        self._make_mover()
        if any(self.values[k] != core.NONE[k] for k in self.values):
            self._apply()
            self._commit()

    # -- undo inside, and the end ---------------------------------------------------------------------------
    def undo_inside(self):
        if not self.done:
            return False
        self._go(self.done, self.undone)
        return True

    def redo_inside(self):
        if not self.undone:
            return False
        self._go(self.undone, self.done)
        return True

    def _go(self, out_of, into):
        visit, picks = out_of.pop()
        into.append(self._state())
        self.session.visit = visit
        self.session.show()
        self._hold(picks)

    def _recompute(self):
        pass  # (nothing in the design follows)

    def accept(self):
        session = self.session
        if self.drag is not None:
            self._released()
        from . import form_draft

        if form_draft.of(self.doc) is not None and session.visit.to_text() != session.text:
            session.keep(session.visit.cage, self.held)
        else:
            session.picks = self.held
        return super().accept()

    def reject(self):
        from . import form_draft

        draft = form_draft.of(self.doc)
        if draft is not None:
            self.session.visit = form_draft.visit_of(draft)
            self.session.picks = _none()
        return super().reject()

    def cleanup(self):
        super().cleanup()
        self._drop_triad()
        self.value_boxes.discard()
        session = self.session
        if session.analysis is not None:
            session.analysis.told = None
        if session.panel is self:
            session.panel = None
            if session.view is not None:
                from . import form_draft

                if form_draft.of(self.doc) is not None:
                    session.show()

    def gone(self):
        self._timer.stop()
        self.cleanup()
        self._close()


def _none():
    from .form_ui import nothing

    return nothing()


def start(session):
    if session is None or not commands.finish_open_dialog():
        return None
    if not session.cage.faces:
        commands.tell(tr("The form is empty: make a body first (CREATE > Box, Cylinder...)."))
        return None
    panel = EditFormPanel(session)
    Gui.Control.showDialog(panel)
    return panel

