# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs of the ANIMATION workspace (docs/fission180/parity/animation.md): New Storyboard,
Transform Components, Auto Explode (One Level / All Levels), Manual Explode, Create Callout,
Edit Start/End of an action and Publish Video.

Each is a Fission 180 task dialog (taskui.Panel): one undo step, OK / Enter keeps it, Cancel /
Esc puts everything back. While one is open the 3D view shows its preview: the storyboard at
the playhead with the dialog's change in it (drawn on the components' views only, the design
is never touched). A dialog that picks components takes them like a Fusion command: a click
on a component in the view (or on its browser row) adds it, a click on a picked one drops
it; what was selected before the command started is taken at once.
"""

import copy
import os

import FreeCAD as App
import FreeCADGui as Gui

from . import animation, animation_ui as ui, animation_view, commands, design_units, log
from . import taskui, warn
from . import animation_core as core
from . import animation_video_core as video_core
from .compat import QtCore, QtWidgets
from . import pointer
from .number_box import NumberBox, WholeBox
from .i18n import tfmt, tr, trn

V = App.Vector
PREFIX = "Fission180Anim_"
HINT_STYLE = "color: #b8c4d0;"
SEQUENCES = [(tr("One-Step Explosion"), False), (tr("Sequential Explosion"), True)]
AXIS_COLOURS = {"X": (0.94, 0.33, 0.31), "Y": (0.30, 0.78, 0.36), "Z": (0.30, 0.62, 0.95)}


def under_pointer(doc_name):
    """(object name, element name) of what the design's 3D view has under the pointer, or
    None when the pointer is not over the view (or over nothing in it)."""
    try:
        from .compat import QtGui

        widget = QtWidgets.QApplication.widgetAt(pointer.global_pos())
        if widget is None or widget.metaObject().className() != "QOpenGLWidget":
            return None
        view = Gui.getDocument(doc_name).ActiveView
        info = view.getObjectInfo(view.getCursorPos())
        if info and info.get("Object") and info.get("Component"):
            if info.get("Document", doc_name) == doc_name:
                return info["Object"], info["Component"]
    except Exception:
        pass
    return None


class _Observer:
    """FreeCAD's selection, handed to the dialog a moment later (never work inside it)."""

    def __init__(self, panel):
        self.panel = panel

    def addSelection(self, doc, obj, sub, pnt):
        if not sub:
            # A click in the 3D view on a component that is selected whole (as the dialog
            # shows its picks) comes from FreeCAD without the face clicked, and for a
            # component inside a subassembly even as the subassembly: what the view has
            # under the pointer says what was clicked. (A browser row comes the same way,
            # with the pointer over the browser.)
            hit = under_pointer(doc)
            if hit is not None:
                obj, sub = hit
        self.panel._selection_event(("add", doc, obj, sub, tuple(pnt)))

    def removeSelection(self, doc, obj, sub):
        self.panel._selection_event(("remove", doc, obj, sub, None))

    def setSelection(self, doc):
        self.panel._selection_event(("set", doc, None, None, None))

    def clearSelection(self, doc):
        self.panel._selection_event(("clear", doc, None, None, None))


class AnimPanel(taskui.Panel):
    """What the workspace's dialogs share: the storyboard and playhead they work on, the
    preview, the keys, picking components."""

    animation_dialog = True
    animation_preview = True
    picks_components = False
    last = None
    click_hint = ""  # what the next click on the same part would take (model_clicked)

    def __init__(self, doc, transaction):
        animation.STEPS.add(transaction)
        super().__init__(doc, transaction)
        type(self).last = self
        self.name = ui.current(doc)
        self.at = ui.playhead(doc)
        self.picks = []  # the components picked, in order
        self.observer = None
        self._events = []
        self._syncing = False
        self._soon = QtCore.QTimer()
        self._soon.setSingleShot(True)
        self._soon.setInterval(0)
        self._soon.timeout.connect(self._preview_now)
        self._guards = []
        self.escape = None
        try:
            from . import preview

            self.escape = preview.EscapeCancels(self)
            self._guards = [self.escape, preview.UndoCancels(self), preview.EnterFinishes(self)]
        except Exception as exc:
            warn("%s: keys unavailable: %s" % (self.title, exc))

    # -- widgets ------------------------------------------------------------------------------
    def hint(self, text):
        label = QtWidgets.QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet(HINT_STYLE)
        self.layout.addRow(label)
        return label

    def where_text(self):
        if core.in_scratch(self.at):
            return (
                tr("The playhead is in the scratch zone: this sets how {name} starts, nothing is "
                "recorded as an action.", name=self.name)
            )
        return tr(
            "Recorded on {name} as an action that ends at the playhead ({time}).",
            name=self.name,
            time=core.time_text(self.at),
        )

    def named(self, widget, key):
        widget.setObjectName(PREFIX + key)
        return widget

    def slider(self, key, value):
        box = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        slider = self.named(QtWidgets.QSlider(QtCore.Qt.Horizontal), key)
        slider.setRange(0, 100)
        slider.setPageStep(10)
        slider.setValue(int(value))
        shown = self.named(QtWidgets.QLabel(""), key + "_value")
        shown.setMinimumWidth(44)
        row.addWidget(slider, 1)
        row.addWidget(shown)
        return box, slider, shown

    # -- the storyboard and the preview -------------------------------------------------------
    def board(self):
        return ui.board(self.doc)

    def changed(self):
        """Something of the dialog changed: draw the preview shortly."""
        if not self._closed:
            self._soon.start()

    def _preview_now(self):
        try:
            if not self._closed:
                self.preview()
        except Exception as exc:
            warn("%s preview: %s" % (self.title, exc))

    def preview_board(self):
        """The storyboard with the dialog's change in it (override), or None for as it is."""
        return None

    def preview(self):
        temp = None
        try:
            temp = self.preview_board()
            self.message.setText(self.click_hint)
        except core.AnimationError as exc:
            self.message.setText(str(exc))
        animation_view.show(self.doc, temp or self.board(), self.at)

    # -- picking components -------------------------------------------------------------------
    def start_picking(self):
        """Take what is selected now, then follow the clicks."""
        self.picks = list(ui.selected_components(self.doc))
        self.observer = _Observer(self)
        Gui.Selection.addObserver(self.observer)
        self._show_picks()
        self.picks_changed()

    def _selection_event(self, event):
        if self._syncing or self._closed:
            return
        self._events.append(event)
        QtCore.QTimer.singleShot(30, self._process_selection)

    def handles_busy(self):
        """True while a handle of the dialog is in use: that click is not a pick."""
        from . import handles3d

        return handles3d.dragging() or handles3d.just_used()

    def _process_selection(self):
        if self._closed:
            return
        events, self._events = self._events, []
        if not events:
            return
        try:
            busy = self.handles_busy()
            for kind, doc_name, obj_name, sub, point in events:
                if kind != "add" or doc_name != self.doc.Name or busy:
                    continue
                obj = self.doc.getObject(obj_name)
                comp = animation.clicked_component(obj, sub)
                where = V(*point) if point is not None else None
                if sub and where is not None and self.point_clicked(comp, where):
                    continue
                if comp is None:
                    self.message.setText(
                        tr(
                            "{body} is not in a component: an animation moves components (in Design: "
                            "right-click the body > Create Components from Bodies).",
                            body=obj.Label,
                        )
                        if obj is not None
                        else tr(
                            "That is not in a component: an animation moves components (in Design: "
                            "right-click the body > Create Components from Bodies)."
                        )
                    )
                    continue
                self.click_hint = ""
                if sub:
                    self.model_clicked(obj, comp)
                else:
                    self.component_clicked(comp)
            self._show_picks()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def point_clicked(self, comp, point):
        """A click on the model at `point` (design coordinates) on `comp` (None: on something
        that is not in a component). True when the dialog used it itself (Set Pivot, a
        callout's place)."""
        return False

    def model_clicked(self, obj, comp):
        """A click on the model. The first takes the top-level component (`comp`: a
        subassembly moves as one); a click on a part of a picked subassembly takes the
        component one level in, and a click on the innermost lets go
        (animation_core.click_step). The dialog says that the next click goes deeper."""
        chain = animation.component_chain(obj)
        self.click_hint = ""
        if len(chain) <= 1:
            self.component_clicked(comp)
            return
        by_name = {c.Name: c for c in chain}
        drop, add, deeper = core.click_step([c.Name for c in chain], [c.Name for c in self.picks])
        if drop is not None and by_name[drop] in self.picks:
            self.unpick(by_name[drop])
        if add is None:
            self.message.setText("")
            self.picks_changed()
            return
        self.component_clicked(by_name[add])
        if deeper is not None and by_name[add] in self.picks:
            self.click_hint = (
                tr(
                    "{component} is picked (with everything in it). Click the same part again for {inner}, "
                    "the component inside it.",
                    component=by_name[add].Label,
                    inner=by_name[deeper].Label,
                )
            )
            self.message.setText(self.click_hint)

    def unpick(self, comp):
        self.picks.remove(comp)

    def component_clicked(self, comp):
        if comp in self.picks:
            self.picks.remove(comp)
        else:
            self.picks.append(comp)
        self.message.setText("")
        self.picks_changed()

    def picks_changed(self):
        self.changed()

    def _show_picks(self):
        """FreeCAD's selection shows the picked components (whole, highlighted)."""
        self._syncing = True
        try:
            Gui.Selection.clearSelection()
            for comp in self.picks:
                Gui.Selection.addSelection(self.doc.Name, comp.Name)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
        finally:
            QtCore.QTimer.singleShot(0, self._synced)

    def _synced(self):
        self._syncing = False

    def picks_text(self):
        if not self.picks:
            return tr("Select components")
        if len(self.picks) == 1:
            return self.picks[0].Label
        return trn("{n} component", "{n} components", len(self.picks))

    # -- OK / Cancel --------------------------------------------------------------------------
    def commit(self):
        """Write the dialog's change to the storyboard (override). AnimationError refuses."""

    def accept(self):
        try:
            self.commit()
        except core.AnimationError as exc:
            self.message.setText("⚠ %s" % str(exc))
            return False
        except Exception as exc:
            self.message.setText("⚠ %s" % str(exc))
            warn("%s: %s" % (self.title, exc))
            return False
        done = super().accept()
        ui.STATE["current"][self.doc.Name] = self.name
        ui.refresh()
        return done

    def reject(self):
        done = super().reject()
        ui.refresh()
        return done

    def cleanup(self):
        self._closed = True
        try:
            self._soon.stop()
        except Exception:
            pass
        for guard in self._guards:
            try:
                guard.remove()
            except Exception:
                pass
        self._guards = []
        if self.observer is not None:
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass
            self.observer = None
        super().cleanup()


def _open(panel_class, doc, *args, **kwargs):
    """Open a dialog the way every Fission 180 command does: the open one is finished first."""
    from . import bodies_panel

    if not commands.finish_open_dialog():
        return None
    ui.pause()
    try:
        return bodies_panel._open(panel_class, doc, *args, **kwargs)
    except core.AnimationError as exc:
        commands.tell(str(exc))
    except Exception as exc:
        warn("%s could not open: %s" % (getattr(panel_class, "title", "dialog"), exc))
    ui.refresh_view()
    return None


def current_panel(kind=None):
    """The workspace's dialog open now (of a class, when given), or None (tests)."""
    panel = taskui.current()
    if panel is None or getattr(panel, "_closed", True):
        return None
    if not getattr(panel, "animation_dialog", False):
        return None
    return panel if kind is None or isinstance(panel, kind) else None


# -- New Storyboard ------------------------------------------------------------------------------
class NewStoryboardPanel(AnimPanel):
    title = tr("New Storyboard")
    icon = "anim_storyboard"
    animation_preview = False

    def __init__(self, doc):
        super().__init__(doc, tr("New Storyboard"))
        # (a design without storyboards shows an empty "Storyboard1": the new one comes
        # after it, and both are made in the design)
        names = ui.storyboard_names(doc)
        self.field = self.named(QtWidgets.QLineEdit(core.unique_name(names)), "name")
        self.layout.addRow(tr("Name"), self.field)
        self.kind = self.named(QtWidgets.QComboBox(), "type")
        self.kind.addItem(tr("Clean"), True)
        self.kind.addItem(tr("Start from end of previous"), False)
        self.kind.setToolTip(
            tr("Clean: the components where the design has them. Start from end of previous: "
            "where the storyboard shown now leaves them.")
        )
        self.layout.addRow(tr("Storyboard Type"), self.kind)
        self.hint(
            tr("A storyboard is one animation. A design can have several: each has its own tab "
            "under the timeline.")
        )
        self.finish_layout()

    def commit(self):
        clean = bool(self.kind.currentData())
        name = self.field.text().strip()
        if not name:
            raise core.AnimationError(tr("A storyboard needs a name."))
        doc = self.doc
        previous = self.name

        def run(data):
            if not data["storyboards"] and name != animation.FIRST:
                data["storyboards"].append(core.new_storyboard(animation.FIRST))
            title = core.check_name(data, name)
            start = None
            if not clean:
                before = core.find(data, previous) or (
                    data["storyboards"][-1] if data["storyboards"] else None
                )
                start = core.end_state(before) if before is not None else None
            data["storyboards"].append(core.new_storyboard(title, start))
            data["active"] = title
            return title

        self.name = animation.change(doc, None, run)
        ui.STATE["playheads"][(doc.Name, self.name)] = 0.0
        ui.note(tr("{name} made.", name=self.name))


def open_new_storyboard(doc):
    return _open(NewStoryboardPanel, doc)


# -- Transform Components ------------------------------------------------------------------------
class TransformPanel(AnimPanel):
    title = tr("Transform Components")
    icon = "anim_transform"
    picks_components = True
    _kept = None  # what centre() and the preview worked out, for one storyboard and picks

    def __init__(self, doc):
        super().__init__(doc, tr("Transform Components"))
        self.view = animation_view.view_of(doc)
        self.triad = None
        self.pivot = None  # design coordinates; None: the middle of the picked components
        self.setting_pivot = False
        self._drag_start = None
        self._box_handle = None
        self.value_boxes = taskui.ValueBoxes(self, default="move2")
        self.pick_label = self.named(QtWidgets.QLabel(tr("Select components")), "components")
        self.layout.addRow(tr("Components"), self.pick_label)
        self.pivot_button = self.named(QtWidgets.QPushButton(tr("Set Pivot")), "set_pivot")
        self.pivot_button.setCheckable(True)
        self.pivot_button.setToolTip(
            tr("Then click a point on the model: the manipulator moves there and turns go about it")
        )
        self.pivot_button.toggled.connect(self._pivot_toggled)
        self.layout.addRow(tr("Pivot"), self.pivot_button)
        self.distance_fields = []
        for index, label in enumerate((tr("X Distance"), tr("Y Distance"), tr("Z Distance"))):
            field = taskui.DistanceField(0.0, on_change=lambda _v: self.values_changed())
            self.named(field.widget, "d" + "xyz"[index])
            self.layout.addRow(label, field.widget)
            self.distance_fields.append(field)
        self.angle_fields = []
        for index, label in enumerate((tr("X Angle"), tr("Y Angle"), tr("Z Angle"))):
            field = taskui.DistanceField(
                0.0, unit="deg", on_change=lambda _v: self.values_changed()
            )
            self.named(field.widget, "r" + "xyz"[index])
            self.layout.addRow(label, field.widget)
            self.angle_fields.append(field)
        self.trails = self.named(QtWidgets.QCheckBox(), "trails")
        self.trails.setToolTip(tr("Draw the path of the components as a line"))
        self.trails.toggled.connect(lambda *_a: self.changed())
        self.layout.addRow(tr("Trail Line Visibility"), self.trails)
        self.hint(self.where_text())
        self.finish_layout()
        self.start_picking()
        board = self.board()
        self._trails_before = bool(self.picks) and all(
            c.Name in board.get("trails", []) for c in self.picks
        )
        self.trails.setChecked(self._trails_before)

    def typing_field(self):
        return self.distance_fields[2]

    # -- values -------------------------------------------------------------------------------
    def move_vector(self):
        return V(*[f.value() for f in self.distance_fields])

    def rotation(self):
        """The turn the three angles give: about X, then Y, then Z (design axes)."""
        rx, ry, rz = [f.value() for f in self.angle_fields]
        turn = App.Rotation(V(1, 0, 0), rx)
        turn = App.Rotation(V(0, 1, 0), ry).multiply(turn)
        return App.Rotation(V(0, 0, 1), rz).multiply(turn)

    def moved(self):
        return self.move_vector().Length > 1e-9 or abs(self.rotation().Angle) > 1e-9

    def _kept_for(self, source):
        """What is kept for the storyboard `source` (ui.board's, kept until the storyboards
        or the design change), the playhead and the picks as they are now: a new empty dict
        when any of them changed. A drag step asked for the same middle of the picks and the
        same design placements about three times (efficiency sweep S02-08); nothing of the
        design changes while the dialog is open (Undo cancels it)."""
        picks = tuple(self.picks)
        kept = self._kept
        if (
            kept is None
            or kept["board"] is not source
            or kept["at"] != self.at
            or len(kept["picks"]) != len(picks)
            or any(a is not b for a, b in zip(kept["picks"], picks))
        ):
            kept = {"board": source, "at": self.at, "picks": picks}
            self._kept = kept
        return kept

    def centre(self):
        """Where the manipulator stands before any move: the pivot, else the middle of the
        picked components as the storyboard has them at the playhead."""
        if self.pivot is not None:
            return V(self.pivot)
        board = self.board()
        kept = self._kept_for(board)
        if "centre" not in kept:
            local = animation.placements_of(self.doc, board, self.at)
            points = [animation.global_centre(self.doc, c, local) for c in self.picks]
            points = [p for p in points if p is not None]
            kept["centre"] = sum(points, V()) * (1.0 / len(points)) if points else V()
        return V(kept["centre"])

    def apply_to(self, board, source=None):
        """Record the dialog's transform on a storyboard (the preview's copy of `source`, or
        the real one). Returns the actions made."""
        made = []
        if not self.picks:
            return made
        turn = self.rotation()
        axis, angle = V(turn.Axis), turn.Angle * 180.0 / 3.141592653589793
        move = self.move_vector()
        pivot = self.centre()
        kept = self._kept_for(source) if source is not None else {}
        world = kept.get("world")
        if world is None:
            world = animation.global_of(self.doc, animation.placements_of(self.doc, board, self.at))
            if source is not None:
                kept["world"] = world  # the preview's copy places them as `source` does
        for comp in self.moving():
            m = animation.to_parent_frame(comp, move, world=world)
            a = animation.to_parent_frame(comp, axis, world=world)
            p = animation.to_parent_frame(comp, pivot, point=True, world=world)
            act = core.record_transform(
                board, comp.Name, tuple(m), tuple(a), angle, tuple(p), self.at
            )
            if act is not None:
                made.append(act)
        names = [c.Name for c in self.picks]
        kept = [n for n in board.get("trails", []) if n not in names]
        board["trails"] = kept + (names if self.trails.isChecked() else [])
        return made

    def moving(self):
        """The picked components that move themselves: one picked together with a
        component it lies in goes along with that one (it is not moved twice)."""
        from . import components

        return [c for c in self.picks if not any(a in self.picks for a in components.ancestors(c))]

    def preview_board(self):
        source = self.board()
        temp = copy.deepcopy(source)
        self.apply_to(temp, source)
        return temp

    def values_changed(self):
        if self._closed:
            return
        self._place_triad()
        self.changed()

    # -- picks and the manipulator ------------------------------------------------------------
    def picks_changed(self):
        self._kept = None
        self.pick_label.setText(self.picks_text())
        self._make_triad()
        self.changed()

    def handles_busy(self):
        if self.triad is not None and self.triad.busy():
            return True
        return super().handles_busy()

    def point_clicked(self, comp, point):
        if not self.setting_pivot:
            return False
        self._kept = None
        self.pivot = V(point)
        self.pivot_button.setChecked(False)
        self._make_triad()
        self.changed()
        return True

    def _pivot_toggled(self, on):
        self.setting_pivot = bool(on)
        self.message.setText(
            tr("Click the point on the model the manipulator should stand on.") if on else ""
        )

    def _triad_centre(self):
        return self.centre() + self.move_vector()

    def _make_triad(self):
        self._drop_triad()
        if self._closed or not self.picks or self.view is None:
            return
        try:
            from .move_ui import Triad

            self.triad = Triad(
                self.view,
                self._triad_centre(),
                10.0,
                turns=True,
                on_drag=self._dragged,
                on_release=self._released,
                on_handle=self._triad_handle,
                planes=True,  # (Fusion's squares: move in a plane)
            )
            if self._box_handle:
                self.triad.use(self._box_handle)
        except Exception as exc:
            warn("Transform Components: no manipulator: %s" % exc)

    def _drop_triad(self):
        if self.triad is not None:
            try:
                self.triad.remove()
            except Exception as exc:
                warn("Transform Components: %s" % exc)
            self.triad = None

    def _place_triad(self):
        if self.triad is not None and not self.triad.dragging():
            self.triad.set_center(self._triad_centre())

    def _field_of(self, handle):
        kind, index = handle
        return (self.distance_fields if kind == "move" else self.angle_fields)[index]

    def _triad_handle(self, handle):
        if self._closed or self.triad is None:
            return
        self._box_handle = handle
        field = self._field_of(handle)
        self.value_boxes.attach(
            self.triad,
            "%s%d" % handle,
            lambda: field.widget.text(),
            lambda text: self._box_typed(field, text),
        )

    def _box_typed(self, field, text):
        if self._closed:
            return
        try:
            value = field.parse(text.strip().lstrip("="))
        except ValueError as exc:
            self.message.setText("⚠ %s" % str(exc))
            return
        self.message.setText("")
        field.take(value)

    def _dragged(self, kind, index, value):
        if self._closed:
            return
        fields = self.distance_fields if kind in ("move", "plane") else self.angle_fields
        if self._drag_start is None:
            self._drag_start = [f.value() for f in fields]
        if kind == "plane":  # (two distances: along the plane's two axes)
            for axis, amount in zip(((index + 1) % 3, (index + 2) % 3), value):
                fields[axis].set_value(self._drag_start[axis] + amount)
        else:
            fields[index].set_value(self._drag_start[index] + value)
        if kind in ("move", "plane") and self.triad is not None:
            self.triad.set_center(self._triad_centre())
        self.changed()

    def _released(self):
        self._drag_start = None
        self.changed()

    # -- OK -----------------------------------------------------------------------------------
    def commit(self):
        if not self.picks:
            raise core.AnimationError(
                tr("Pick the components to transform first: click them in the view or in the "
                "browser.")
            )
        if not self.moved() and self.trails.isChecked() == self._trails_before:
            raise core.AnimationError(
                tr("Nothing moved yet: drag an arrow or a turn handle, or type a distance or an "
                "angle.")
            )
        made = {}

        def run(data):
            board = animation._board(data, self.name)
            made["actions"] = self.apply_to(board)
            board["playhead"] = self.at
            data["active"] = board["name"]

        animation.change(self.doc, None, run)
        count = len(made.get("actions") or [])
        if core.in_scratch(self.at):
            ui.note(tr("In the scratch zone: {name} starts with that.", name=self.name))
        else:
            ui.note(
                trn(
                    "{n} action recorded, ending at {time}.",
                    "{n} actions recorded, ending at {time}.",
                    count,
                    time=core.time_text(self.at),
                )
            )

    def cleanup(self):
        self._drop_triad()
        try:
            self.value_boxes.discard()
        except Exception:
            pass
        super().cleanup()


def open_transform(doc):
    return _open(TransformPanel, doc)


# -- Auto Explode --------------------------------------------------------------------------------
class ExplodePanel(AnimPanel):
    title = tr("Auto Explode")
    icon = "anim_explode_one"
    _kept_boxes = None  # (what they were measured for, the storyboard, explode_boxes)

    def __init__(self, doc, levels):
        self.levels = levels
        self.title = tr("Auto Explode: All Levels") if levels == "all" else tr("Auto Explode: One Level")
        super().__init__(doc, self.title)
        self.roots = list(ui.selected_components(doc))
        what = ", ".join(c.Label for c in self.roots) if self.roots else tr("The whole design")
        self.layout.addRow(tr("Explode"), self.named(QtWidgets.QLabel(what), "what"))
        box, self.scale, self.scale_text = self.slider("scale", core.slider_from_scale(1.0))
        self.scale.setToolTip(tr("Left: closer together. Right: further apart."))
        self.scale.valueChanged.connect(lambda *_a: self._scale_changed())
        self.layout.addRow(tr("Explosion Scale"), box)
        self.sequence = self.named(QtWidgets.QComboBox(), "sequence")
        for text, value in SEQUENCES:
            self.sequence.addItem(text, value)
        self.sequence.setToolTip(
            tr("One-Step: every component moves at the same time. Sequential: one after "
            "another, the outermost first.")
        )
        self.sequence.currentIndexChanged.connect(lambda *_a: self.changed())
        self.layout.addRow(tr("Sequence"), self.sequence)
        self.trails = self.named(QtWidgets.QCheckBox(), "trails")
        self.trails.setToolTip(tr("Draw the path of each component as a line"))
        self.trails.toggled.connect(lambda *_a: self.changed())
        self.layout.addRow(tr("Trail Line Visibility"), self.trails)
        self.count = self.named(QtWidgets.QLabel(""), "count")
        self.count.setStyleSheet(HINT_STYLE)
        self.layout.addRow(self.count)
        self.hint(self.where_text())
        self.finish_layout()
        self._scale_changed()
        Gui.Selection.clearSelection()

    def scale_value(self):
        return core.scale_from_slider(self.scale.value())

    def _scale_changed(self):
        self.scale_text.setText("%.2f" % self.scale_value())
        self.changed()

    def plan(self, board):
        return animation.explode_plan(
            self.doc, board, self.at, self.roots, self.levels, self.scale_value()
        )

    def _boxes(self, source, temp):
        """explode_boxes for the preview of `source` (the dialog's storyboard; `temp` is the
        preview's copy of it), kept while the storyboard, the playhead, the picks and the
        levels stay the same: a slider step only changes the scale, and measuring every
        body's box again was about 90 % of each step (efficiency sweep S02-07). The design
        does not change while the dialog is open (Undo cancels it)."""
        key = (self.at, tuple(id(c) for c in self.roots), self.levels)
        kept = self._kept_boxes
        if kept is not None and kept[0] == key and kept[1] is source:
            return kept[2]
        boxes = animation.explode_boxes(self.doc, temp, self.at, self.roots, self.levels)
        self._kept_boxes = (key, source, boxes)
        return boxes

    def preview_board(self):
        source = self.board()
        temp = copy.deepcopy(source)
        plan = animation.plan_from(self._boxes(source, temp), self.scale_value())
        self.count.setText(
            trn("{n} component move.", "{n} components move.", len(plan))
            if plan
            else tr("Nothing moves at this scale.")
        )
        animation.apply_moves(
            temp, plan, self.at, bool(self.sequence.currentData()), self.trails.isChecked()
        )
        return temp

    def commit(self):
        plan = animation.auto_explode(
            self.doc,
            self.name,
            self.at,
            self.roots,
            self.levels,
            self.scale_value(),
            bool(self.sequence.currentData()),
            self.trails.isChecked(),
            step=None,
        )
        if core.in_scratch(self.at):
            ui.note(tr("In the scratch zone: {name} starts exploded.", name=self.name))
        else:
            ui.note(
                trn(
                    "{n} move action recorded, ending at {time}.",
                    "{n} move actions recorded, ending at {time}.",
                    len(plan),
                    time=core.time_text(self.at),
                )
            )


def open_explode(doc, levels):
    board = ui.board(doc)
    picked = ui.selected_components(doc)
    try:
        plan = animation.explode_plan(doc, board, ui.playhead(doc), picked, levels, 1.0)
    except core.AnimationError as exc:
        commands.tell(str(exc))
        return None
    if not plan:
        commands.tell(
            tr("Nothing to explode here: there is only one component, or they sit on the same "
            "spot. Pick an assembly with several parts, or use Manual Explode.")
        )
        return None
    return _open(ExplodePanel, doc, levels)


# -- Manual Explode ------------------------------------------------------------------------------
class ManualExplodePanel(AnimPanel):
    title = tr("Manual Explode")
    icon = "anim_explode_manual"
    picks_components = True

    def __init__(self, doc):
        super().__init__(doc, tr("Manual Explode"))
        self.view = animation_view.view_of(doc)
        self.axes = {}  # component name -> "X+" ... "Z-"
        self.current = None  # the component whose axis is being picked
        self.arrows = None
        self.lines = None
        self.list = self.named(QtWidgets.QListWidget(), "list")
        self.list.setMaximumHeight(96)
        self.list.currentRowChanged.connect(self._row_changed)
        self.layout.addRow(tr("Components"), self.list)
        self.axis = self.named(QtWidgets.QComboBox(), "axis")
        self.axis.addItem(tr("Pick an axis"), "")
        for key in ("X+", "X-", "Y+", "Y-", "Z+", "Z-"):
            self.axis.addItem(key[1] + key[0], key)
        self.axis.setToolTip(
            tr("The direction the component picked in the list goes (or click one of the six "
            "arrows on it in the view)")
        )
        self.axis.currentIndexChanged.connect(lambda *_a: self._axis_chosen())
        self.layout.addRow(tr("Axis"), self.axis)
        self.distance = taskui.DistanceField(self._default_distance(), on_change=self._typed)
        self.named(self.distance.widget, "distance")
        self.layout.addRow(tr("Distance"), self.distance.widget)
        box, self.scale, self.scale_text = self.slider("scale", core.slider_from_scale(1.0))
        self.scale.valueChanged.connect(lambda *_a: self._scale_changed())
        self.layout.addRow(tr("Explosion Scale"), box)
        self.sequence = self.named(QtWidgets.QComboBox(), "sequence")
        for text, value in SEQUENCES:
            self.sequence.addItem(text, value)
        self.sequence.currentIndexChanged.connect(lambda *_a: self.changed())
        self.layout.addRow(tr("Sequence"), self.sequence)
        self.trails = self.named(QtWidgets.QCheckBox(), "trails")
        self.trails.toggled.connect(lambda *_a: self.changed())
        self.layout.addRow(tr("Trail Line Visibility"), self.trails)
        self.hint(
            tr("Click a component, then the axis it goes along (an arrow on it, or the Axis "
            "list). Repeat for each component.")
        )
        self.hint(self.where_text())
        self.finish_layout()
        self.scale_text.setText("%.2f" % self.scale_value())
        self.start_picking()

    def typing_field(self):
        return self.distance

    def _default_distance(self):
        """Half the size of the design's components, rounded: a visible move to start from."""
        boxes = animation.sibling_boxes(
            self.doc, None, {c.Name: c.Placement for c in animation.movables(self.doc)}
        )
        size = max(core.box_size(core.box_union(boxes.values()))) if boxes else 20.0
        return design_units.start_length(float(max(1.0, round(size / 2.0))), self.doc)

    def scale_value(self):
        return core.scale_from_slider(self.scale.value())

    def _scale_changed(self):
        self.scale_text.setText("%.2f" % self.scale_value())
        self.changed()

    def _typed(self, _value):
        self.changed()

    # -- picks --------------------------------------------------------------------------------
    def model_clicked(self, obj, comp):
        if self.arrows is not None and self.arrows.clicked_recently():
            return  # (the click was on an axis arrow)
        super().model_clicked(obj, comp)

    def unpick(self, comp):
        self.picks.remove(comp)
        self.axes.pop(comp.Name, None)

    def component_clicked(self, comp):
        if self.arrows is not None and self.arrows.clicked_recently():
            return  # (the click was on an axis arrow)
        if comp in self.picks:
            if self.current is comp:
                self.picks.remove(comp)
                self.axes.pop(comp.Name, None)
                self.current = self.picks[-1] if self.picks else None
            else:
                self.current = comp
        else:
            self.picks.append(comp)
            self.current = comp
        self.message.setText("")
        self.picks_changed()

    def picks_changed(self):
        if self.current not in self.picks:
            self.current = self.picks[-1] if self.picks else None
        self._fill()
        self._make_arrows()
        self.changed()

    def _fill(self):
        self.list.blockSignals(True)
        self.axis.blockSignals(True)
        try:
            self.list.clear()
            for comp in self.picks:
                axis = self.axes.get(comp.Name)
                self.list.addItem(
                    comp.Label + ": " + ((axis[1] + axis[0]) if axis else tr("pick its axis"))
                )
            if self.current in self.picks:
                self.list.setCurrentRow(self.picks.index(self.current))
            wanted = self.axes.get(self.current.Name, "") if self.current is not None else ""
            for i in range(self.axis.count()):
                if self.axis.itemData(i) == wanted:
                    self.axis.setCurrentIndex(i)
            self.axis.setEnabled(self.current is not None)
        finally:
            self.list.blockSignals(False)
            self.axis.blockSignals(False)

    def _row_changed(self, row):
        if 0 <= row < len(self.picks):
            self.current = self.picks[row]
            self._fill()
            self._make_arrows()

    def _axis_chosen(self):
        key = self.axis.currentData()
        if self.current is None or not key:
            return
        self.set_axis(key)

    def set_axis(self, key):
        if self.current is None or key not in core.AXES:
            return
        self.axes[self.current.Name] = key
        self.message.setText("")
        self._fill()
        self._make_arrows()
        self.changed()

    # -- the six arrows on the current component ----------------------------------------------
    def arrow_points(self):
        """({axis key: tip point}, centre) in design coordinates of the arrows drawn on the
        current component, as the preview shows it; None when there is none."""
        if self.current is None or self.view is None:
            return None
        board = self.preview_board_quiet()
        local = animation.placements_of(self.doc, board, self.at)
        centre = animation.global_centre(self.doc, self.current, local)
        if centre is None:
            return None
        length = taskui.drawn_mm_per_pixel(self.view, centre) * 70.0
        return {key: centre + V(*vec) * length for key, vec in core.AXES.items()}, centre

    def _make_arrows(self):
        self._drop_arrows()
        if self._closed or self.current is None or self.view is None:
            return
        try:
            from . import handles3d

            found = self.arrow_points()
            if not found:
                return
            points, centre = found
            chosen = self.axes.get(self.current.Name)
            self.lines = handles3d.Overlay(self.view)
            dots = []
            for key, tip in points.items():
                colour = AXIS_COLOURS[key[0]]
                self.lines.line(centre, tip, colour, 3.0 if key == chosen else 1.5)
                dots.append((key, tip, colour))
            size = taskui.drawn_mm_per_pixel(self.view, centre) * 28.0
            self.arrows = handles3d.PointDots(self.view, dots, self._arrow_clicked, size)
        except Exception as exc:
            warn("Manual Explode: no arrows: %s" % exc)

    def _drop_arrows(self):
        for name in ("arrows", "lines"):
            thing = getattr(self, name)
            if thing is not None:
                try:
                    thing.remove()
                except Exception as exc:
                    warn("Manual Explode: %s" % exc)
            setattr(self, name, None)

    def _arrow_clicked(self, key):
        if self._closed:
            return
        from . import handles3d

        handles3d.touch()  # (the click is the arrow's, not a pick of what lies behind it)
        self.set_axis(key)

    def handles_busy(self):
        if self.arrows is not None and self.arrows.clicked_recently():
            return True
        return super().handles_busy()

    # -- preview and OK -----------------------------------------------------------------------
    def chosen(self):
        return [(c, self.axes[c.Name]) for c in self.picks if self.axes.get(c.Name)]

    def plan(self, board):
        world = animation.global_of(self.doc, animation.placements_of(self.doc, board, self.at))
        return animation.manual_plan(
            self.doc, self.chosen(), self.distance.value(), self.scale_value(), world=world
        )

    def preview_board_quiet(self):
        temp = copy.deepcopy(self.board())
        plan = [p for p in self.plan(temp) if core.v_len(p[1]) > 1e-9]
        animation.apply_moves(
            temp, plan, self.at, bool(self.sequence.currentData()), self.trails.isChecked()
        )
        return temp

    def preview_board(self):
        return self.preview_board_quiet()

    def commit(self):
        if not self.picks:
            raise core.AnimationError(
                tr("Pick a component first: click it in the view or in the browser.")
            )
        missing = [c.Label for c in self.picks if not self.axes.get(c.Name)]
        if missing:
            raise core.AnimationError(
                tr(
                    "Pick the axis {component} explodes along: click one of its arrows, or choose it in "
                    "the Axis list.",
                    component=missing[0],
                )
            )
        if abs(self.distance.value() * self.scale_value()) < 1e-9:
            raise core.AnimationError(tr("The distance is 0: type a distance, or move the scale."))
        sequential = bool(self.sequence.currentData())
        trails = self.trails.isChecked()
        made = {}

        def run(data):
            board = animation._board(data, self.name)
            plan = self.plan(board)
            made["plan"] = plan
            animation.apply_moves(board, plan, self.at, sequential, trails)
            board["playhead"] = self.at
            data["active"] = board["name"]

        animation.change(self.doc, None, run)
        count = len(made.get("plan") or [])
        ui.note(
            trn(
                "{n} component exploded (scratch zone: the storyboard starts that way).",
                "{n} components exploded (scratch zone: the storyboard starts that way).",
                count,
            )
            if core.in_scratch(self.at)
            else trn(
                "{n} component exploded, ending at {time}.",
                "{n} components exploded, ending at {time}.",
                count,
                time=core.time_text(self.at),
            )
        )

    def cleanup(self):
        self._drop_arrows()
        super().cleanup()


def open_manual_explode(doc):
    return _open(ManualExplodePanel, doc)


# -- Create Callout ------------------------------------------------------------------------------
def _pinned(doc, board, comp, point, at):
    """(target, point) of a callout at `point` (design coordinates) on `comp` (None: in space),
    as the storyboard has the components at time `at`."""
    if comp is None:
        return "", list(point)
    world = animation.global_of(doc, animation.placements_of(doc, board, at))
    return comp.Name, list(world[comp.Name].inverse().multVec(V(point)))


class CalloutPanel(AnimPanel):
    title = tr("Create Callout")
    icon = "anim_callout"
    picks_components = True

    def __init__(self, doc):
        super().__init__(doc, tr("Create Callout"))
        self.point = None  # design coordinates
        self.comp = None
        self.where = self.named(QtWidgets.QLabel(tr("Click a point on the model")), "where")
        self.layout.addRow(tr("Point"), self.where)
        self.text = self.named(QtWidgets.QLineEdit(), "text")
        self.text.setPlaceholderText(tr("What the callout says"))
        self.text.textChanged.connect(lambda *_a: self.changed())
        self.layout.addRow(tr("Text"), self.text)
        self.hint(
            tr(
                "Click where the callout points to, then type its text. On a component the pin "
                "is green and follows it; elsewhere it is red and stays in space. It shows from "
                "the playhead (the start) on; drag its bar in the timeline to change that."
            )
            if core.in_scratch(self.at)
            else tr(
                "Click where the callout points to, then type its text. On a component the pin "
                "is green and follows it; elsewhere it is red and stays in space. It shows from "
                "the playhead ({time}) on; drag its bar in the timeline to change that.",
                time=core.time_text(self.at),
            )
        )
        self.finish_layout()
        self.observer = _Observer(self)
        Gui.Selection.addObserver(self.observer)
        Gui.Selection.clearSelection()

    def point_clicked(self, comp, point):
        self.point, self.comp = V(point), comp
        self.where.setText(
            tr("On {component}", component=comp.Label)
            if comp is not None
            else tr("In space (not on a component)")
        )
        self.message.setText("")
        self.changed()
        QtCore.QTimer.singleShot(0, self._focus_text)
        return True

    def _focus_text(self):
        try:
            if not self._closed:
                self.text.setFocus()
        except RuntimeError:
            pass

    def component_clicked(self, comp):
        pass  # (a row of the browser: a callout needs a point on the model)

    def _show_picks(self):
        self._syncing = True
        try:
            Gui.Selection.clearSelection()
        finally:
            QtCore.QTimer.singleShot(0, self._synced)

    def _record(self, board, text):
        target, where = _pinned(self.doc, board, self.comp, self.point, self.at)
        return core.record_callout(board, target, where, text, self.at)

    def preview_board(self):
        if self.point is None:
            return None
        temp = copy.deepcopy(self.board())
        self._record(temp, self.text.text().strip() or "...")
        return temp

    def commit(self):
        if self.point is None:
            raise core.AnimationError(tr("Click the point on the model the callout points to."))
        text = self.text.text().strip()
        if not text:
            raise core.AnimationError(tr("Type the callout's text first."))

        def run(data):
            board = animation._board(data, self.name)
            self._record(board, text)
            board["playhead"] = self.at
            data["active"] = board["name"]

        animation.change(self.doc, None, run)
        ui.note(tr('Callout "{text}" added.', text=text))


def open_callout(doc):
    return _open(CalloutPanel, doc)


# -- Edit Start/End (Edit Action for a light bulb) -------------------------------------------------
class EditActionPanel(AnimPanel):
    """When an action starts and ends and how long it takes, and what it does: how far a
    component moves and turns, how a light bulb switches, a callout's text and point."""

    title = tr("Edit Action")
    icon = "anim_storyboard"

    def __init__(self, doc, action_id):
        act = core.action(ui.board(doc), action_id)
        if act is None:
            raise core.AnimationError(tr("That action is gone."))
        self.action_id = action_id
        self.kind = act["kind"]
        self._linking = False
        self._given = (float(act["start"]), act.get("end"))
        self.title = tr("Edit Action") if self.kind == "visibility" else tr("Edit Start/End")
        super().__init__(doc, self.title)
        what = core.title(act)
        self.comp = animation.component(doc, act.get("target"))
        if self.kind in ("transform", "visibility"):
            what = tr("{action} of {component}", action=what, component=animation.label(doc, act["target"]))
        self.layout.addRow(tr("Action"), self.named(QtWidgets.QLabel(what), "what"))
        self.transition = self.text = self.to_end = self.where = None
        self.point = None  # a callout's new point (design coordinates) and what it is on
        self.point_on = None
        self.distances, self.angle = [], None
        self.trail = self.arrow = None  # a move whose trail line shows
        if self.kind == "callout":
            self._callout_rows(act)
        if self.kind == "transform" and self.comp is not None:
            self._move_rows(act)
        self.start = self._time("start", float(act["start"]), self._start_changed)
        self.layout.addRow(tr("Start"), self.start)
        end = act.get("end")
        instant = end is not None and float(end) - float(act["start"]) < 1e-9
        if self.kind == "visibility":
            self.transition = self.named(QtWidgets.QComboBox(), "transition")
            self.transition.addItem(tr("Instant"), "instant")
            self.transition.addItem(tr("Duration"), "duration")
            self.transition.setCurrentIndex(0 if instant else 1)
            self.transition.setToolTip(
                tr("Instant: shown or hidden at once. Duration: it fades between Start and End.")
            )
            self.transition.currentIndexChanged.connect(lambda *_a: self._transition_changed())
            self.layout.addRow(tr("Transition"), self.transition)
        if self.kind == "callout":
            self.to_end = self.named(QtWidgets.QCheckBox(), "to_end")
            self.to_end.setChecked(end is None)
            self.to_end.setToolTip(tr("Shown until the storyboard ends"))
            self.to_end.toggled.connect(lambda *_a: self._transition_changed())
            self.layout.addRow(tr("To the end"), self.to_end)
        shown_end = float(act["start"]) + 1.0 if end is None else float(end)
        self.end = self._time("end", shown_end, self._end_changed)
        self.layout.addRow(tr("End"), self.end)
        self.length = self._time("duration", shown_end - float(act["start"]), self._length_changed)
        self.length.setToolTip(tr("How long it takes: another duration moves the end"))
        self.layout.addRow(tr("Duration"), self.length)
        self.finish_layout()
        self._transition_changed()
        self._trail_arrow()
        if self.kind == "callout":
            self.observer = _Observer(self)
            Gui.Selection.addObserver(self.observer)

    def _callout_rows(self, act):
        self.text = self.named(QtWidgets.QLineEdit(act.get("text", "")), "text")
        self.text.textChanged.connect(lambda *_a: self.changed())
        self.layout.addRow(tr("Text"), self.text)
        on = tr("On {component}", component=self.comp.Label) if self.comp is not None else tr("In space")
        self.where = self.named(QtWidgets.QLabel(on), "where")
        self.where.setToolTip(tr("Click another point on the model to move the callout there"))
        self.layout.addRow(tr("Point"), self.where)

    def _world(self, board, t):
        return animation.global_of(self.doc, animation.placements_of(self.doc, board, t))

    def _move_rows(self, act):
        """The distances along the design's axes, as Transform Components shows them."""
        from . import components

        parent = components.container_of(self.comp)
        shown = V(*act["move"])
        if parent is not None:
            world = self._world(ui.board(self.doc), float(act["start"]))
            shown = world[parent.Name].Rotation.multVec(shown)
        for index, label in enumerate((tr("X Distance"), tr("Y Distance"), tr("Z Distance"))):
            field = taskui.DistanceField(shown[index], on_change=lambda _v: self.changed())
            self.named(field.widget, "d" + "xyz"[index])
            self.layout.addRow(label, field.widget)
            self.distances.append(field)
        self._shown = [f.value() for f in self.distances]
        if abs(float(act["angle"])) > 1e-9:
            self.angle = taskui.DistanceField(
                float(act["angle"]), unit="deg", on_change=lambda _v: self.changed()
            )
            self.named(self.angle.widget, "angle")
            self.angle.widget.setToolTip(tr("How far it turns, about the axis it was given"))
            self.layout.addRow(tr("Angle"), self.angle.widget)
            self._shown.append(self.angle.value())
        if core.trail_shown(ui.board(self.doc), act):
            self.trail = taskui.DistanceField(
                float(act.get("trail_more") or 0.0), on_change=lambda _v: self._trail_typed()
            )
            self.named(self.trail.widget, "trail")
            self.trail.widget.setToolTip(
                tr("How far the trail line runs on past the component (drag its blue arrow)")
            )
            self.layout.addRow(tr("Longer Trail Line"), self.trail.widget)

    def _trail_typed(self):
        self._trail_arrow()
        self.changed()

    def _trail_arrow(self):
        """The blue arrow at the end of the trail line, to pull it longer."""
        if self.arrow is not None:
            if self.arrow.dragging():
                return
            self.arrow.remove()
            self.arrow = None
        if self.trail is None or self._closed:
            return
        try:
            board = self.preview_board()
            act = core.action(board, self.action_id)
            for key in core.TRAIL_ENDS:
                act.pop(key, None)
            board["trails"], kept = [act["target"]], board["actions"]
            board["actions"] = [
                dict(a, trail_hidden=True) if a["kind"] == "transform" and a is not act else a
                for a in kept
            ]
            lines = animation.trail_lines(self.doc, board)
            if not lines or (lines[0][-1] - lines[0][-2]).Length < 1e-9:
                return
            from . import handles3d

            self.arrow = handles3d.LinearHandle(
                lines[0][-1],
                (lines[0][-1] - lines[0][-2]).normalize(),
                max(0.0, self.trail.value()),
                10.0,
                on_drag=self._trail_dragged,
                on_release=self._trail_dragged,
            )
        except Exception as exc:
            warn("trail line arrow: %s" % exc)

    def _trail_dragged(self, value):
        self.trail.set_value(max(0.0, round(float(value), 2)))
        if self.arrow is not None and not self.arrow.dragging():
            self._trail_arrow()
        self.changed()

    def cleanup(self):
        if self.arrow is not None:
            self.arrow.remove()
            self.arrow = None
        super().cleanup()

    def _time(self, key, value, changed):
        box = self.named(NumberBox(), key)
        box.setRange(0.0, 36000.0)
        box.setDecimals(2)
        box.setSingleStep(0.1)
        box.setSuffix(" s")
        box.setValue(value)
        box.setKeyboardTracking(False)
        box.valueChanged.connect(lambda *_a: self._linked(changed))
        return box

    def _linked(self, follow):
        """Start, End and Duration follow each other: the one changed last counts."""
        if self._linking:
            return
        self._linking = True
        try:
            follow()
        finally:
            self._linking = False
        self.changed()

    def _start_changed(self):
        """The end stays, unless the start went past it: then the duration does."""
        if self.end.value() - self.start.value() < 1e-9:
            self.end.setValue(self.start.value() + self.length.value())
        else:
            self.length.setValue(self.end.value() - self.start.value())

    def _end_changed(self):
        self.length.setValue(max(0.0, self.end.value() - self.start.value()))

    def _length_changed(self):
        self.end.setValue(self.start.value() + self.length.value())

    def _transition_changed(self):
        fixed = (self.transition is not None and self.transition.currentData() == "instant") or (
            self.to_end is not None and self.to_end.isChecked()
        )
        self.end.setEnabled(not fixed)
        self.length.setEnabled(not fixed)
        if self.transition is not None and not fixed and self.end.value() <= self.start.value():
            self.end.setValue(self.start.value() + 1.0)
        self.changed()

    def point_clicked(self, comp, point):
        if self.kind != "callout":
            return False
        self.point, self.point_on = V(point), comp
        self.where.setText(
            tr("On {component}", component=comp.Label) if comp is not None else tr("In space")
        )
        self.message.setText("")
        self.changed()
        return True

    def component_clicked(self, comp):
        pass  # (a row of the browser: a callout needs a point on the model)

    def _show_picks(self):
        self._syncing = True
        try:
            Gui.Selection.clearSelection()
        finally:
            QtCore.QTimer.singleShot(0, self._synced)

    def _seconds(self, box, given):
        """A box's time; what the action had where it was not changed (the box shows two
        decimals: a third of a second must not become 0.33 because its text was edited)."""
        value = float(box.value())
        return float(given) if given is not None and abs(value - given) < 0.00501 else value

    def span(self):
        start = self._seconds(self.start, self._given[0])
        if self.transition is not None and self.transition.currentData() == "instant":
            return start, start
        if self.to_end is not None and self.to_end.isChecked():
            return start, None
        return start, self._seconds(self.end, self._given[1])

    def apply_to(self, board):
        start, end = self.span()
        act = core.set_span(board, self.action_id, start, end)
        if self.text is not None:
            text = self.text.text().strip()
            if not text:
                raise core.AnimationError(tr("Type the callout's text first."))
            act["text"] = text
        if self.point is not None:
            act["target"], act["point"] = _pinned(self.doc, board, self.point_on, self.point, self.at)
        if self.distances:
            values = [f.value() for f in self.distances]
            turn = None if self.angle is None else self.angle.value()
            animation.set_move(  # (what was not changed stays as it was, to the last digit)
                self.doc,
                board,
                act,
                None if values == self._shown[:3] else values,
                None if turn is None or turn == self._shown[3] else turn,
            )
        if self.trail is not None:
            core.set_trail_more(board, self.action_id, self.trail.value())
        return act

    def preview_board(self):
        temp = copy.deepcopy(self.board())
        self.apply_to(temp)
        return temp

    def commit(self):
        animation.change(
            self.doc, None, lambda data: self.apply_to(animation._board(data, self.name))
        )
        start, end = self.span()
        ui.note(
            tr("Action: {start} to the end.", start=core.time_text(start))
            if end is None
            else tr("Action: {start} to {end}.", start=core.time_text(start), end=core.time_text(end))
        )


def open_edit_action(doc, action_id):
    if doc is None:
        return None
    return _open(EditActionPanel, doc, action_id)


# -- Publish Video -------------------------------------------------------------------------------
SIZES = [
    (tr("Current Document Window Size"), None),
    ("1280 x 720 (HD)", (1280, 720)),
    ("1920 x 1080 (Full HD)", (1920, 1080)),
    ("3840 x 2160 (4K)", (3840, 2160)),
    ("640 x 360", (640, 360)),
    (tr("Custom"), "custom"),
]
# A stand-in for the system's save dialog (the scenarios set it): fn(suggested path) -> path
SAVE_PICKER = [None]


class _Lengths:
    """Storyboard lengths for one change of the dialog, from one copy of the storyboards:
    animation.duration copies all of them for each storyboard asked (with N storyboards
    about 3N copies per field change, efficiency sweep S02-17). The copy is made at the
    first length asked, where animation.duration made its first."""

    def __init__(self, doc):
        self.doc = doc
        self.data = None

    def duration(self, name):
        if self.data is None:
            self.data = animation.load(self.doc)
        board = core.find(self.data, name)
        if board is None:
            return animation.duration(self.doc, name)  # its own error, word for word
        return core.duration(board)


class PublishPanel(AnimPanel):
    title = tr("Publish Video")
    icon = "anim_publish"
    animation_preview = False

    def __init__(self, doc):
        from . import animation_video

        super().__init__(doc, tr("Publish Video"))
        self.video = animation_video
        self.job = None
        self.scope = self.named(QtWidgets.QComboBox(), "scope")
        self.scope.addItem(tr("Current Storyboard"), "current")
        self.scope.addItem(tr("All Storyboards"), "all")
        self.scope.currentIndexChanged.connect(lambda *_a: self._changed())
        self.layout.addRow(tr("Video Scope"), self.scope)
        self.size = self.named(QtWidgets.QComboBox(), "size")
        for text, value in SIZES:
            self.size.addItem(text, value)
        self.size.currentIndexChanged.connect(lambda *_a: self._size_changed())
        self.layout.addRow(tr("Video Resolution"), self.size)
        w, h = animation_video.window_size(doc)
        self._ratio = w / float(max(h, 1))
        self.width = self._pixels("width", w)
        self.height = self._pixels("height", h)
        self.layout.addRow(tr("Width"), self.width)
        self.layout.addRow(tr("Height"), self.height)
        self.lock = self.named(QtWidgets.QCheckBox(), "lock")
        self.lock.setChecked(True)
        self.layout.addRow(tr("Lock Aspect Ratio"), self.lock)
        self.width.valueChanged.connect(lambda *_a: self._side_changed("width"))
        self.height.valueChanged.connect(lambda *_a: self._side_changed("height"))
        self.fps = self.named(QtWidgets.QComboBox(), "fps")
        for value in animation_video.FRAME_RATES:
            self.fps.addItem(trn("{n} frame a second", "{n} frames a second", value), value)
        self.fps.setCurrentIndex(animation_video.FRAME_RATES.index(24))
        self.fps.currentIndexChanged.connect(lambda *_a: self._changed())
        self.layout.addRow(tr("Frame Rate"), self.fps)
        self.format = self.named(QtWidgets.QComboBox(), "format")
        for key, text, enabled, tip in animation_video.formats():
            self.format.addItem(text, key)
            item = self.format.model().item(self.format.count() - 1)
            item.setEnabled(enabled)
            item.setToolTip(tip)
        first = self.format.findData(animation_video.default_format())
        self.format.setCurrentIndex(max(0, first))
        self.format.currentIndexChanged.connect(lambda *_a: self._format_changed())
        self.layout.addRow(tr("File Type"), self.format)
        self.path = self.named(
            QtWidgets.QLineEdit(
                self._default_path(animation_video.EXTENSIONS[animation_video.default_format()])
            ),
            "path",
        )
        browse = self.named(QtWidgets.QPushButton(tr("Browse...")), "browse")
        browse.clicked.connect(lambda *_a: self._browse())
        row = QtWidgets.QWidget()
        box = QtWidgets.QHBoxLayout(row)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.path, 1)
        box.addWidget(browse)
        self.layout.addRow(tr("Save As"), row)
        self.info = self.named(QtWidgets.QLabel(""), "info")
        self.info.setWordWrap(True)
        self.info.setStyleSheet(HINT_STYLE)
        self.layout.addRow(self.info)
        self.progress = self.named(QtWidgets.QProgressBar(), "progress")
        self.progress.setVisible(False)
        self.progress.setTextVisible(False)  # (white on white in the dark theme)
        self.layout.addRow(self.progress)
        self.finish_layout()
        self._size_changed()
        self._changed()

    def _pixels(self, key, value):
        box = self.named(WholeBox(), key)
        box.setRange(16, 8192)
        box.setSingleStep(2)
        box.setValue(int(value))
        box.setKeyboardTracking(False)
        return box

    def _default_path(self, extension):
        from . import animation_video

        return animation_video.default_path(self.doc, self.name, extension)

    def _size_changed(self):
        value = self.size.currentData()
        custom = value == "custom"
        for box in (self.width, self.height):
            box.setEnabled(custom)
        self.lock.setEnabled(custom)
        if value is None:
            value = self.video.window_size(self.doc)
        if not custom:
            for box, number in zip((self.width, self.height), value):
                box.blockSignals(True)
                box.setValue(int(number))
                box.blockSignals(False)
        self._ratio = self.width.value() / float(max(self.height.value(), 1))
        self._changed()

    def _side_changed(self, which):
        if self.lock.isChecked() and self.size.currentData() == "custom":
            other = self.height if which == "width" else self.width
            value = (
                self.width.value() / self._ratio
                if which == "width"
                else self.height.value() * self._ratio
            )
            other.blockSignals(True)
            other.setValue(max(16, int(round(value))))
            other.blockSignals(False)
        else:
            self._ratio = self.width.value() / float(max(self.height.value(), 1))
        self._changed()

    def _format_changed(self):
        key = self.format.currentData()
        extension = self.video.EXTENSIONS.get(key, "avi")
        path = self.path.text().strip()
        if path:
            self.path.setText(video_core.without_ending(path) + "." + extension)
        self._changed()

    def _browse(self):
        key = self.format.currentData()
        extension = self.video.EXTENSIONS.get(key, "avi")
        start = self.path.text().strip() or self._default_path(extension)
        picker = SAVE_PICKER[0]
        if picker is not None:
            chosen = picker(start)
        else:
            chosen, _filter = QtWidgets.QFileDialog.getSaveFileName(
                Gui.getMainWindow(),
                tr("Publish Video"),
                start,
                tfmt("{kind} (*.{ending})", kind=self.format.currentText(), ending=extension),
            )
        if chosen:
            if os.path.splitext(chosen)[1].lower() not in video_core.VIDEO_ENDINGS:
                chosen += "." + extension
            self.path.setText(chosen)

    def names(self, lengths=None):
        if self.scope.currentData() == "all":
            if lengths is None:
                lengths = _Lengths(self.doc)
            return [n for n in animation.storyboards(self.doc) if lengths.duration(n) > 0]
        return [self.name]

    def settings(self, lengths=None):
        return {
            "names": self.names(lengths),
            "width": int(self.width.value()),
            "height": int(self.height.value()),
            "fps": int(self.fps.currentData()),
            "format": self.format.currentData(),
            "path": self.path.text().strip(),
        }

    def _changed(self):
        try:
            lengths = _Lengths(self.doc)
            s = self.settings(lengths)
            boards = animation.storyboards(self.doc)
            total = 0.0
            for name in s["names"]:
                if name in boards:
                    total += lengths.duration(name)
            frames = sum(
                len(core.frame_times(lengths.duration(n), s["fps"]))
                for n in s["names"]
                if n in boards
            )
            self.info.setText(
                trn(
                    "{time}, {n} frames, {width} x {height}. {note}",
                    "{time}, {n} frames, {width} x {height}. {note}",
                    frames,
                    time=core.time_text(total),
                    width=s["width"],
                    height=s["height"],
                    note=self.video.encoder_note(),
                )
            )
        except Exception as exc:
            self.info.setText(str(exc))

    def getStandardButtons(self):
        buttons = QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        return getattr(buttons, "value", buttons)

    def accept(self):
        """OK starts the rendering; the dialog closes when the file is written."""
        if self.job is not None:
            return False
        try:
            self.job = self.video.start(self.doc, self.settings(), self._progress, self._finished)
        except core.AnimationError as exc:
            self.message.setText("⚠ %s" % str(exc))
            self.job = None
            return False
        self.progress.setVisible(True)
        self.message.setText(tr("Rendering... (Cancel stops it)"))
        for widget in (
            self.scope,
            self.size,
            self.width,
            self.height,
            self.fps,
            self.format,
            self.path,
        ):
            widget.setEnabled(False)
        return False

    def _progress(self, done, total):
        try:
            if not self._closed:
                self.progress.setRange(0, max(1, total))
                self.progress.setValue(done)
        except RuntimeError:
            pass

    def _finished(self, path, error):
        self.job = None
        if self._closed or error == self.video.CLOSED:
            return  # (a design closed: the workspace ends its dialog)
        if error:
            self.message.setText("⚠ %s" % error)
            self.progress.setVisible(False)
            for widget in (self.scope, self.size, self.fps, self.format, self.path):
                widget.setEnabled(True)
            self._size_changed()
            return
        AnimPanel.reject(self)  # (nothing of the design changed: the undo step is dropped)
        ui.note(tr("Video saved: {path}", path=path))
        commands.tell(tr("Video saved: {path}", path=path))
        log("video published: %s" % path)

    def reject(self):
        if self.job is not None:
            self.video.cancel()
            self.job = None
        return super().reject()

    def keep_writing(self):
        """Another design came in front while the video is written: the dialog goes (it
        belongs to its design's tab), the writing goes on and says when it is done (Fusion's
        publishing runs on too). Returns True when a video was being written."""
        job = self.job
        if job is None or job.finished:
            return False
        job.on_progress = None
        job.on_finished = _written_in_background
        self.job = None
        AnimPanel.reject(self)
        commands.tell(tr("The video goes on being written; you are told when it is saved."))
        return True

    def finish(self):
        self.reject()


def _written_in_background(path, error):
    """The end of a video whose dialog went (another design came in front)."""
    try:
        if error:
            if error != "cancelled":
                commands.tell(tr("The video was not saved: {error}", error=error))
            return
        ui.note(tr("Video saved: {path}", path=path))
        commands.tell(tr("Video saved: {path}", path=path))
        log("video published: %s" % path)
    except Exception as exc:
        warn("publish video: %s" % exc)


def open_publish(doc):
    names = [n for n in animation.storyboards(doc) if animation.duration(doc, n) > 0]
    if not names:
        commands.tell(
            tr("There is nothing to publish yet: no storyboard has an action. Move the playhead "
            "past 0 and transform or explode a component first.")
        )
        return None
    return _open(PublishPanel, doc)
