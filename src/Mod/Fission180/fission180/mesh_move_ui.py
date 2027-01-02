# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move/Copy for a mesh body (MESH > MODIFY > Move/Copy; also M with a mesh body selected, or a
click on one while Move/Copy waits): Fusion's six values with the triad, as one timeline step.

A scan never comes in square on the planes, and Fusion's Align takes no mesh body (Autodesk
support, "How to align the mesh body to the origin plane": people turn it by eye and measure).
So there are two picks more here: Flat Face, a click on the flat area that should lie on the
ground, and Side Face, a click on a side that should face X or Y; both fit a plane through the
scan's roughness (mesh_orient_core). Center and Move to Ground are Insert Mesh's.

The step keeps the whole movement (MoveBy) and the point it turns about (Pivot), both in design
coordinates; the fields are read from them."""

import FreeCAD as App

from . import commands, insert, log, mesh, mesh_orient_core, mesh_ui, taskui, warn
from .i18n import tr, trn

V = App.Vector


class MeshMovePanel(mesh_ui.MeshPanel):
    title = tr("Move/Copy")
    icon = "move"
    step_kind = "MeshMove"
    preview_box = False
    wait_text = tr("Click the mesh body to move.")

    def build(self):
        self.triad = None
        self._drag_from = None
        self._topology = None
        self.pivot = V()
        self.add_field("flat", tr("Flat Face"), tr("Lies on the ground"))
        self.add_field("side", tr("Side Face"), tr("Turns square"))
        self.free_fields = {}
        for kind, unit in (("move", "mm"), ("turn", "deg")):
            for index, axis in enumerate("XYZ"):
                label = tr("{axis} Distance", axis=axis) if kind == "move" else tr("{axis} Angle", axis=axis)
                self.free_fields[kind, index] = self.number(label, 0.0, unit, self._typed)
        self.button_row((tr("Center", about="verb: put in the middle"), self.center), (tr("Move to Ground"), self.move_to_ground))
        self.button_row((tr("Reset"), self.reset))
        self.copy = self.check(tr("Create Copy"), False, self._copy_changed)

    # -- the values --------------------------------------------------------------------------
    def movement(self):
        """The whole movement the six fields make."""
        shift, angles = ([self.free_fields[k, i].value() for i in range(3)] for k in ("move", "turn"))
        turn = insert.placement_of((0, 0, 0), angles).Rotation
        return App.Placement(self.pivot + V(*shift) - turn.multVec(self.pivot), turn)

    def set_movement(self, placement):
        shift = placement.multVec(self.pivot) - self.pivot
        self._quiet = True
        try:
            for index, (length, angle) in enumerate(zip(shift, insert.angles_of(placement))):
                self.free_fields["move", index].set_value(length)
                self.free_fields["turn", index].set_value(angle)
        finally:
            self._quiet = False
        self.changed()

    def _typed(self):
        self.changed()

    def _copy_changed(self):
        self.changed()

    def changed(self):
        super().changed()
        self._place_triad()

    def set_body(self, obj):
        self._topology = None
        box = mesh.global_mesh(obj).BoundBox
        self.pivot = box.Center
        super().set_body(obj)

    def after_body(self):
        self._make_triad()

    def load(self, feature):
        self.pivot = V(feature.Pivot)
        self.copy.blockSignals(True)
        self.copy.setChecked(bool(feature.KeepBody))
        self.copy.blockSignals(False)
        self.set_movement(feature.MoveBy)

    def write(self, step):
        step.Pivot = self.pivot
        step.MoveBy = self.movement()
        step.KeepBody = self.copy.isChecked()

    def kept_sources(self):
        return [self.body] if self.copy.isChecked() and self.body is not None else []

    def _show_preview_objects(self):
        super()._show_preview_objects()
        if self.body is not None and self.copy.isChecked():
            self._show(self.body, True)

    # -- the picks ---------------------------------------------------------------------------
    def first_waiting(self):
        return None

    def picked(self, obj, sub, point):
        if self.active in ("flat", "side") and (obj is self.body or obj in self.own_objects()):
            name = self.active
            if point is None:
                commands.tell(tr("Click the face on the body in the view."))
                return
            index = mesh_ui.facet_at(obj, point)
            if index is None:
                return
            self.stand_on(name, index)
            return
        super().picked(obj, sub, point)

    def stand_on(self, name, index):
        """The flat area round the triangle `index` laid on the ground ("flat"), or turned to
        face the nearest of X and Y ("side"), on top of the movement so far."""
        if self._topology is None:
            self._topology = mesh.topology(mesh.global_mesh(self.body))
        try:
            place, normal, area = mesh_orient_core.flat_at(*self._topology, index)
            found = mesh.stand(self.movement(), self.pivot, name, place, normal)
        except mesh_orient_core.OrientError as exc:
            self.message.setText("⚠ " + str(exc))
            return
        self.message.setText("")
        self.fields[name].set_text(trn("{n} face", "{n} faces", 1))
        self.set_active(None)
        self.set_movement(found)
        log("Move/Copy: %s face of %.4g mm2" % (name, area))

    def cleared(self, name):
        if name in ("flat", "side"):
            self.fields[name].set_text("")

    # -- the buttons -------------------------------------------------------------------------
    def _moved_box(self, movement):
        work = mesh.global_mesh(self.body)
        work.transform(movement.toMatrix())
        return work.BoundBox

    def _shift(self, x=None, y=None, z=None):
        if self.body is None:
            return
        now = self.movement()
        box = self._moved_box(now)
        by = V(
            -box.Center.x if x else 0.0, -box.Center.y if y else 0.0, -box.ZMin if z else 0.0
        )
        self.set_movement(App.Placement(now.Base + by, now.Rotation))

    def center(self):
        """Its middle over the origin, its height kept."""
        self._shift(x=True, y=True)

    def move_to_ground(self):
        self._shift(z=True)

    def reset(self):
        for name in ("flat", "side"):
            self.fields[name].set_text("")
        self.set_movement(App.Placement())

    # -- the triad ---------------------------------------------------------------------------
    def _centre(self):
        return self.movement().multVec(self.pivot)

    def _make_triad(self):
        view = getattr(self, "view", None)
        if view is None or self.triad is not None:
            self._place_triad()
            return
        try:
            from . import move_ui

            self.triad = move_ui.Triad(
                view,
                self._centre(),
                taskui.handle_size_at(view, self._centre(), hi=60.0),
                turns=True,
                on_drag=self._dragged,
                on_release=self._released,
                on_handle=self._handle,
            )
        except Exception as exc:
            warn("Move/Copy: manipulator unavailable: %s" % exc)
            self.triad = None

    def _place_triad(self):
        if self.triad is not None and not self.triad.dragging():
            try:
                self.triad.set_center(self._centre())
            except Exception:
                pass

    def _handle(self, handle):
        if getattr(self, "_closed", False) or self.triad is None:
            return
        field = self.free_fields[tuple(handle)]
        self.value_boxes.attach(
            self.triad,
            "%s%d" % tuple(handle),
            lambda: field.widget.text(),
            lambda text: self._box_typed(field, text),
        )

    def _box_typed(self, field, text):
        if getattr(self, "_closed", False):
            return
        try:
            value = field.parse(text.strip().lstrip("="))
        except ValueError as exc:
            self.message.setText("⚠ " + str(exc))
            return
        self.message.setText("")
        field.take(value)

    def _dragged(self, kind, index, value):
        if getattr(self, "_closed", False):
            return
        try:
            if self._drag_from is None:
                self._drag_from = (self.movement(), self._centre())
            start, centre = self._drag_from
            axis = V(*[1.0 if i == index else 0.0 for i in range(3)])
            if kind == "move":
                self.set_movement(App.Placement(start.Base + axis * value, start.Rotation))
            else:
                turn = App.Rotation(axis, value)
                about = App.Placement(centre - turn.multVec(centre), turn)
                self.set_movement(about.multiply(start))
            if kind == "move" and self.triad is not None:
                self.triad.set_center(self._centre())
        except Exception as exc:
            warn("Move/Copy drag: %s" % exc)

    def _released(self):
        self._drag_from = None
        self._place_triad()

    # -- finishing ---------------------------------------------------------------------------
    def cleanup(self):
        triad, self.triad = getattr(self, "triad", None), None
        if triad is not None:
            try:
                triad.remove()
            except Exception:
                pass
        super().cleanup()


class MeshMoveCommand(mesh_ui._MeshCommand):
    text = tr("Move/Copy")
    tip = tr("Move, turn or copy a mesh body, or stand a scan square on the ground")
    icon = "move"
    panel = MeshMovePanel


COMMANDS = {"Fission180_MeshMove": MeshMoveCommand}
EDITORS = {"Fission180::MeshMove": mesh_ui._editor(MeshMovePanel)}
