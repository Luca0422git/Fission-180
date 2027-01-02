# SPDX-License-Identifier: LGPL-2.1-or-later
"""The MESH tab's dialogs and commands: Repair (and Make Closed Mesh), Remesh, Reduce, Smooth,
Shell, Reverse Normal, Separate, Combine, Generate Face Groups and Tessellate. Plane Cut and
Create Mesh Section Sketch are in mesh_cut_ui.py, Erase and Fill and Delete in
mesh_pick_ui.py. The document work is in mesh.py; spec and sources: docs/fission180/parity/
mesh.md.

Every dialog works like Fusion's: the body box waits blue for a click on a mesh body (one
picked before the command is taken), the options are Fusion's with its defaults, the
dialogs Fusion gives a Preview box have one (off at first, as in Fusion: mesh work can be
slow), the others preview as you go; OK adds one step to the timeline (one undo step),
Cancel or Esc leaves the body as it was, and a step that cannot be done says why in the
dialog and keeps it open."""

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, commands, design_units, hole_common, insert_ui, log, mesh, mesh_copies, mesh_near
from . import mesh_progress, warn
from . import mesh_core as core
from .compat import QtCore, QtWidgets
from .i18n import tjoin, tr, trn

mesh_progress.install()  # a long Combine shows how far it is, with Cancel

INFO_STYLE = "color: #9fb3c8;"


def _later(fn, ms=30):
    QtCore.QTimer.singleShot(ms, fn)


def body_end(obj):
    """A mesh body a click can pick: a mesh object no later step uses up."""
    if not mesh.is_mesh(obj) or mesh.rolled_back(obj):
        return False  # a step after the history marker does not exist there
    try:
        return obj.Name not in bodies.consumed(obj.Document)
    except Exception:
        return True


def selected_mesh_bodies(doc):
    found = []
    for sel in Gui.Selection.getSelectionEx():
        try:
            if sel.Document.Name != doc.Name:
                continue
        except Exception:
            continue
        obj = mesh_copies.original(sel.Object)
        if body_end(obj) and obj not in found:
            found.append(obj)
    return found


def _refresh_browser():
    try:
        from . import browser_ui

        widget = browser_ui.widget()
        if widget is not None:
            widget.refresh(force=True)
    except Exception:
        pass


class _Observer:
    def __init__(self, panel):
        self.panel = panel

    def addSelection(self, doc, obj, sub, pnt):
        panel = self.panel
        try:
            # the keys held at the click itself (Ctrl+click takes faces off)
            panel.pick_modifiers = QtWidgets.QApplication.keyboardModifiers()
        except Exception:
            pass
        QtCore.QTimer.singleShot(30, lambda p=pnt: panel.selection_changed(p))


# ============================================================================ the base
class MeshPanel(insert_ui._InsertPanel):
    """A MESH dialog: the Body box, the options (build()), Fusion's Preview box when it has
    one, and the step it adds (mesh.new_step)."""

    title = tr("Mesh")
    icon = "insert_mesh"
    step_kind = None
    preview_box = True  # Fusion's Preview check box (off at first)
    body_label = tr("Body")
    wait_text = tr("Click the mesh body.")
    solid_source = False  # Tessellate: the body is a solid body

    def __init__(self, doc, body=None, feature=None, **options):
        super().__init__(doc, tr("Edit {title}", title=self.title) if feature is not None else self.title)
        self.editing = feature is not None
        self.step = feature
        self.body = None
        self.options = options
        self._shown_before = {}  # name -> visibility before the dialog hid / showed it
        self._before_text = ""
        self.fields = {}
        self.active = None
        self.preview = None
        self.observer = None
        try:
            self._start(body, feature)
        except Exception:
            # half open: nothing may stay behind (the selection observer, the keys)
            try:
                self.cleanup()
            except Exception as exc:
                log("%s: %s" % (self.title, exc))
            raise

    def _start(self, body, feature):
        self.add_field(
            "body", self.body_label, tr("Select a body") if self.solid_source else tr("Select a mesh body")
        )
        self.build()
        if self.preview_box:
            self.preview = self.check(tr("Preview"), False, self._preview_toggled)
        self.finish_layout()
        self.observer = _Observer(self)
        Gui.Selection.addObserver(self.observer)
        if feature is not None:
            self.body = getattr(feature, "Source", None)
            mesh.rebase(feature)  # (its component moved since: the picks are where it is now)
            self.load(feature)
            if self.body is not None:
                self.fields["body"].set_text(self.body.Label)
                self._before_text = self.describe_source()
            self._hold_by_preview()
            self.after_body()
            self.set_active(self.first_waiting())
            self.schedule()
        elif body is not None:
            self.set_body(body)
        else:
            self.set_active("body")
            self.say(self.wait_text)
        Gui.Selection.clearSelection()

    # -- rows ---------------------------------------------------------------------------
    def build(self):
        """Add the dialog's rows (override)."""

    def load(self, feature):
        """Put an existing step's values into the rows (override)."""

    def write(self, step):
        """Put the rows' values on the step (override)."""

    def after_body(self):
        """A body was picked, or the step is edited (override: more fields)."""

    def add_field(self, name, label, empty):
        field = hole_common.SelectionField(self, name, empty)
        self.fields[name] = field
        self.layout.addRow(QtWidgets.QLabel(label), field.widget)
        return field

    def first_waiting(self):
        return None

    def set_active(self, name):
        self.active = name
        for key, field in self.fields.items():
            field.set_active(key == name)

    def activate(self, name):
        self.set_active(name)

    def clear_field(self, name):
        if name == "body" and not self.editing:
            self._drop_step()
            self.body = None
            self.fields["body"].set_text("")
            self.set_active("body")
            self.say(self.wait_text)
        else:
            self.cleared(name)

    def cleared(self, name):
        """A field's x was clicked (override for other fields)."""

    # -- picking ------------------------------------------------------------------------
    def selection_changed(self, point=None):
        if getattr(self, "_closed", False):
            return
        try:
            picks = list(Gui.Selection.getSelectionEx())
            if not picks:
                return
            Gui.Selection.clearSelection()
            for sel in picks:
                if sel.Document.Name != self.doc.Name:
                    continue
                obj = sel.Object
                subs = list(sel.SubElementNames) or [""]
                self.picked(obj, subs[0], point)
                return
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def own_objects(self):
        found = [self.step] if self.step is not None else []
        if self.step is not None:
            found += mesh.pieces_of(self.step)
        return [o for o in found if o is not None]

    def picked(self, obj, sub, point):
        """A click on `obj` in the 3D view or the browser (override for other fields)."""
        obj, said = mesh_copies.to_original(obj)
        if said:
            commands.tell(said)
        if self.active in (None, "body") or self.active == "body":
            self.pick_body(obj)
        else:
            self.pick_other(self.active, obj, sub, point)

    def pick_other(self, name, obj, sub, point):
        """A click while another field waits (override)."""

    def pick_body(self, obj):
        if obj in self.own_objects():
            return  # the preview of this step: the body is picked already
        if self.solid_source:
            body = bodies.body_of(obj)
            if body is None or not bodies.has_solid(body):
                commands.tell(tr("Click a solid body (Tessellate makes a mesh body of it)."))
                return
            obj = body
        elif not body_end(obj):
            commands.tell(tr("That is not a mesh body: click a mesh body (INSERT > Insert Mesh)."))
            return
        if obj is self.body:
            self.set_active(self.first_waiting())
            return
        self.set_body(obj)

    def set_body(self, obj):
        self.body = obj
        self.fields["body"].set_text(obj.Label)
        self._before_text = self.describe_source()
        if self.step is None:
            self.step = mesh.new_step(self.doc, self.step_kind, obj)
            self.target = self.step
        else:
            self._show(self.step.Source, self._shown_before.get(self.step.Source.Name, True))
            self.step.Source = obj
        self.write(self.step)
        self._hold_by_preview()
        self.after_body()
        self._show_preview_objects()
        self.set_active(self.first_waiting())
        self.schedule()

    def describe_source(self):
        try:
            if self.solid_source:
                return ""
            return mesh.describe_body(self.body, self._source_checked)
        except Exception as exc:
            log("%s: %s" % (self.title, exc))
            return ""

    def _source_checked(self):
        """What was looked for beside the window on a big body is found."""
        if not getattr(self, "_closed", False) and self.body is not None:
            self._before_text = self.describe_source()
            self.report()

    def _result_checked(self):
        if not getattr(self, "_closed", False):
            self.report()

    # -- the preview --------------------------------------------------------------------
    def _remember(self, obj):
        if obj is not None and obj.Name not in self._shown_before:
            self._shown_before[obj.Name] = bodies.is_shown(obj)

    def _show(self, obj, on):
        if obj is None or not bodies.alive(obj):
            return
        self._remember(obj)
        bodies.set_shown(obj, on)

    def _show_preview_objects(self):
        """The body is replaced by the step (or by the step's pieces) while the dialog is
        open, as the step will replace it."""
        if self.step is None:
            return
        source = getattr(self.step, "Source", None)
        if source is not None and source not in self.kept_sources():
            self._show(source, False)
        pieces = mesh.pieces_of(self.step)
        self._show(self.step, not pieces)
        for piece in pieces:
            self._show(piece, True)
        for tool in self.hidden_tools():
            self._show(tool, False)

    def kept_sources(self):
        """Bodies the step keeps on show (Separate's Keep Body)."""
        return []

    def hidden_tools(self):
        return []

    def _preview_on(self):
        return self.preview is None or self.preview.isChecked()

    def _hold_by_preview(self):
        if self.step is not None:
            mesh.hold(self.step, not self._preview_on())

    def _preview_toggled(self):
        self._hold_by_preview()
        if self.step is not None:
            self.step.touch()
        self.schedule()

    def changed(self):
        """A row changed: the step takes the values and the preview follows."""
        if self.step is None:
            return
        self.write(self.step)
        self.step.touch()
        self.schedule()

    def feature(self):
        return self.step if self.step is not None and bodies.alive(self.step) else None

    def _recompute(self):
        if getattr(self, "_closed", False):
            return
        # the step's mesh is rebuilt now: what result_health kept is of the mesh before
        # (dropped before super()._recompute(), whose show_status reports the new one)
        self._health = None
        super()._recompute()
        try:
            if self.step is not None and bodies.alive(self.step):
                if self.sync_pieces():
                    super()._recompute()
                self._show_preview_objects()
                for obj in [self.step] + mesh.pieces_of(self.step):
                    mesh.apply_colours(obj)
            self.report()
        except Exception as exc:
            warn("%s preview: %s" % (self.title, exc))

    def sync_pieces(self):
        """Make the step's pieces (override: Separate, Split Body). True if they changed."""
        return False

    def report(self):
        """The info line under the options and the message when the step cannot be done."""
        if self.step is None:
            return
        failed = mesh.problem(self.step)
        if failed:
            self.message.setText("⚠ " + failed)
        else:
            self.message.setText("")
        lines = []
        if self._before_text:
            lines.append(tr("Before: {result}", result=self._before_text))
        if not self._preview_on():
            lines.append(tr("Tick Preview to see the result here, or press OK."))
        elif not failed and self.step.StepInfo:
            lines.append(tr("After: {result}", result=mesh.step_info(self.step) + self.result_health()))
        self.say(tjoin("\n", lines))

    def result_health(self):
        """', closed' or what is wrong with the result (Repair says it itself; pieces are
        bodies of their own). Kept until the next recompute of the step (_recompute, the only
        place its mesh changes while the dialog is open; Undo closes the dialog): the info
        line is said again on every pick in Direct Edit and twice per preview, and the
        analysis takes 1.6-1.8 s at 204,000 facets (efficiency sweep S08-02)."""
        if self.step_kind == "MeshRepair" or self.step is None or mesh.pieces_of(self.step):
            return ""
        kept = getattr(self, "_health", None)
        if kept is not None and kept[0] is self.step:
            return kept[1]
        try:
            info = mesh.analysis(self.step, self._result_checked)
        except Exception:
            return ""
        if info is None:
            return mesh.BEING_CHECKED
        text = mesh.health_words(info)
        self._health = (self.step, text)
        return text

    def show_status(self):
        self.report()

    # -- finishing ----------------------------------------------------------------------
    def accept(self):
        try:
            return self._accept()
        except Exception as exc:  # OK must never throw: say it, keep the dialog
            warn("%s: %s" % (self.title, exc))
            self.message.setText(
                tr("⚠ This could not be finished ({error}). Cancel leaves the body as it was.", error=str(exc))
            )
            return False

    def _accept(self):
        if self.step is None or not bodies.alive(self.step):
            self.message.setText("⚠ " + self.wait_text)
            return False
        mesh.hold(self.step, False)
        self.step.touch()
        self.doc.recompute()
        if self.sync_pieces():
            self.doc.recompute()
        failed = mesh.problem(self.step)
        if failed:
            self._hold_by_preview()
            self.message.setText("⚠ " + failed)
            self.report()
            return False
        if mesh_copies.sync(self.doc):  # (in this undo step)
            self.doc.recompute()
        step = self.step
        if not self.editing:
            # made at a rolled-back marker: the body's later steps build on it (one undo step)
            if mesh.insert_before_rolled(step):
                self.doc.recompute()
        if not super().accept():
            return False
        for obj in [step] + mesh.pieces_of(step):
            mesh.apply_colours(obj)
        try:
            bodies.sync_consumed(self.doc)
        except Exception:
            pass
        insert_ui._refresh_browser()
        return True

    def reject(self):
        try:
            if self.step is not None and bodies.alive(self.step):
                mesh.hold(self.step, False)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
        result = super().reject()
        try:
            # first: the body the step used up is free again and would be shown, even when
            # it was hidden before the dialog (a converted mesh)
            bodies.sync_consumed(self.doc)
        except Exception:
            pass
        for name, was in self._shown_before.items():
            obj = self.doc.getObject(name)
            if obj is not None:
                bodies.set_shown(obj, was)
        insert_ui._refresh_browser()
        return result

    def _drop_step(self):
        if self.step is None or self.editing:
            return
        step, self.step = self.step, None
        self.target = None
        try:
            mesh.hold(step, False)
            for piece in mesh.pieces_of(step):
                self.doc.removeObject(piece.Name)
            source = step.Source
            self.doc.removeObject(step.Name)
            if source is not None:
                self._show(source, self._shown_before.get(source.Name, True))
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def cleanup(self):
        if self.observer is not None:
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass
            self.observer = None
        if self.step is not None:
            try:
                mesh.hold(self.step, False)
            except Exception:
                pass
        mesh_near.drop()
        super().cleanup()


# ============================================================================ Repair
class RepairPanel(MeshPanel):
    """Fusion's Repair: Repair Type Close Holes / Stitch and Remove / Wrap / Rebuild (with a
    Rebuild Type, Density and, for Accurate, an Offset). The body's problems are listed
    before, and after the repair either 'closed' or what to try next."""

    title = tr("Repair")
    icon = "mesh_repair"
    step_kind = "MeshRepair"
    wait_text = tr("Click the mesh body to repair.")

    def build(self):
        start = self.options.get("repair_type", core.DEFAULT_REPAIR)
        self.repair_type = self.combo(tr("Repair Type"), core.REPAIR_TYPES, start, self.changed)
        self.rebuild_type = self.combo(
            tr("Rebuild Type"),
            core.REBUILD_TYPES,
            self.options.get("rebuild_type", core.DEFAULT_REBUILD),
            self.changed,
        )
        lo, hi, default = core.REBUILD_DENSITY
        self.density = self.spin(tr("Density", about="how fine a mesh is"), default, lo, hi, self.changed, decimals=0, step=8)
        self.offset = self.number(tr("Offset"), 0.0, "mm", lambda: self.changed())
        self._rows_for_type()

    def _rows_for_type(self):
        rebuild = self.repair_type.currentText() == "Rebuild"
        self.rebuild_type.setEnabled(rebuild)
        self.density.setEnabled(rebuild)
        self.offset.widget.setEnabled(rebuild and self.rebuild_type.currentText() == "Accurate")

    def changed(self):
        self._rows_for_type()
        super().changed()

    def load(self, feature):
        self._quiet = True
        try:
            self.repair_type.setCurrentText(feature.RepairType)
            self.rebuild_type.setCurrentText(feature.RebuildType)
            self.density.setValue(int(feature.Density))
            self.offset.set_value(float(feature.Offset))
        finally:
            self._quiet = False
        self._rows_for_type()

    def write(self, step):
        step.RepairType = self.repair_type.currentText()
        step.RebuildType = self.rebuild_type.currentText()
        step.Density = int(self.density.value())
        step.Offset = float(self.offset.value())


# ============================================================================ face group picks
class _FaceGroupPicks:
    """A Face Groups box after the Body box (Reverse Normal, Smooth, Remesh, Reduce): clicks on the body
    pick its face groups ("All faces" while none is picked); without face groups the box
    is off and the whole body counts."""

    def add_groups_field(self):
        self.groups = []
        self.group_marks = None
        self.groups_field = self.add_field("groups", tr("Face Groups"), tr("All faces"))

    def after_body(self):
        has_groups = bool(self._source_groups())
        self.groups_field.widget.setEnabled(has_groups)

    def _source_groups(self):
        src = self.body
        return list(getattr(src, "FaceGroups", []) or []) if src is not None else []

    def first_waiting(self):
        return "groups" if self._source_groups() else None

    def pick_other(self, name, obj, sub, point):
        if name != "groups":
            return
        if obj not in self.own_objects() and obj is not self.body:
            self.pick_body(obj)
            return
        group = facet_group_at(self.body, point)
        if group is None:
            return
        if group in self.groups:
            self.groups.remove(group)
        else:
            self.groups.append(group)
        self._show_groups()
        self.changed()

    def cleared(self, name):
        if name == "groups":
            self.groups = []
            self._show_groups()
            self.changed()

    def _show_groups(self):
        text = (
            tr("All faces")
            if not self.groups
            else trn("{n} face group", "{n} face groups", len(self.groups))
        )
        self.groups_field.set_text(text)
        self._mark_groups()

    def _mark_groups(self):
        """The picked face groups lit on the body (not while the preview shows it changed)."""
        from . import mesh_pick_ui

        try:
            if self.view is None:
                return
            corners = []
            if self.groups and not (self.preview is not None and self.preview.isChecked()):
                corners = mesh.group_corners(self.body, self.groups)
            if self.group_marks is None:
                if not len(corners):
                    return
                self.group_marks = mesh_pick_ui.FacetMarks(self.view, mesh_pick_ui.CHOSEN)
            self.group_marks.show_triangles(corners)
        except Exception as exc:
            log("%s: picked face groups not marked (%s)" % (self.title, exc))

    def _preview_toggled(self):
        super()._preview_toggled()
        self._mark_groups()

    def cleanup(self):
        if getattr(self, "group_marks", None) is not None:
            self.group_marks.remove()
            self.group_marks = None
        super().cleanup()

    def load_groups(self, feature):
        self.groups = list(getattr(feature, "Groups", []) or [])
        self._show_groups()

    def write_groups(self, step):
        if "Groups" in step.PropertiesList:  # (an older file's step may have none)
            step.Groups = list(self.groups)

    load, write = load_groups, write_groups


# ============================================================================ Remesh
class RemeshPanel(_FaceGroupPicks, MeshPanel):
    """Fusion's Remesh: Remesh Type Adaptive / Uniform, Density, Shape Preservation (Adaptive),
    Preserve Sharp Edges, Preserve Boundaries; the whole body or the face groups clicked."""

    title = tr("Remesh")
    icon = "mesh_remesh"
    step_kind = "MeshRemesh"
    wait_text = tr("Click the mesh body to remesh.")

    def build(self):
        self.add_groups_field()
        self.remesh_type = self.combo(tr("Remesh Type"), core.REMESH_TYPES, "Adaptive", self.changed)
        self.density = self.spin(tr("Density", about="how fine a mesh is"), core.REMESH_DENSITY, 0.0, 1.0, self.changed, 2, 0.05)
        self.shape = self.spin(
            tr("Shape Preservation"), core.SHAPE_PRESERVATION, 0.0, 1.0, self.changed, 2, 0.05
        )
        self.sharp = self.check(tr("Preserve Sharp Edges"), False, self.changed)
        self.boundaries = self.check(tr("Preserve Boundaries"), False, self.changed)

    def changed(self):
        self.shape.setEnabled(self.remesh_type.currentText() == "Adaptive")
        super().changed()

    def load(self, feature):
        self._quiet = True
        try:
            self.load_groups(feature)
            self.remesh_type.setCurrentText(feature.RemeshType)
            self.density.setValue(float(feature.Density))
            self.shape.setValue(float(feature.ShapePreservation))
            self.sharp.setChecked(bool(feature.PreserveSharpEdges))
            self.boundaries.setChecked(bool(feature.PreserveBoundaries))
        finally:
            self._quiet = False
        self.shape.setEnabled(self.remesh_type.currentText() == "Adaptive")

    def write(self, step):
        self.write_groups(step)
        step.RemeshType = self.remesh_type.currentText()
        step.Density = float(self.density.value())
        step.ShapePreservation = float(self.shape.value())
        step.PreserveSharpEdges = self.sharp.isChecked()
        step.PreserveBoundaries = self.boundaries.isChecked()


# ============================================================================ Reduce
class ReducePanel(_FaceGroupPicks, MeshPanel):
    """Fusion's Reduce: Reduce Target Tolerance / Proportion / Face Count, its value, and Reduce
    Type Adaptive / Uniform (Proportion and Face Count; Tolerance is always adaptive); the
    whole body or the face groups clicked (then Proportion and Face Count count their faces)."""

    title = tr("Reduce")
    icon = "mesh_reduce"
    step_kind = "MeshReduce"
    wait_text = tr("Click the mesh body to reduce.")

    def build(self):
        self.add_groups_field()
        self.reduce_target = self.combo(
            tr("Reduce Target"), core.REDUCE_TARGETS, "Tolerance", self.changed
        )
        start = design_units.start_length(core.DEFAULT_TOLERANCE, self.doc)
        self.tolerance = self.number(tr("Tolerance"), start, "mm", lambda: self.changed())
        self.proportion = self.spin(
            tr("Proportion"), core.DEFAULT_PROPORTION, 0.0, 100.0, self.changed, 1, 5.0
        )
        self.proportion.setSuffix(" %")
        self.face_count = self.spin(tr("Face Count"), 0, 4, 100000000, self.changed, 0, 100)
        self.reduce_type = self.combo(tr("Reduce Type"), core.REDUCE_TYPES, "Adaptive", self.changed)
        self._rows_for_target()

    def _rows_for_target(self):
        target = self.reduce_target.currentText()
        self.tolerance.widget.setEnabled(target == "Tolerance")
        self.proportion.setEnabled(target == "Proportion")
        self.face_count.setEnabled(target == "Face Count")
        self.reduce_type.setEnabled(target != "Tolerance")

    def after_body(self):
        try:
            super().after_body()
            count = self.faces_counted()
            if count and int(self.face_count.value()) <= 4 and not self.editing:
                self._quiet = True
                try:
                    self.face_count.setValue(max(4, count // 2))
                finally:
                    self._quiet = False
                if self.step is not None:
                    self.write(self.step)
        except Exception:
            pass

    def faces_counted(self):
        """The faces Proportion and Face Count count: the picked face groups', or all."""
        if self.body is None:
            return 0
        if self.groups:
            chosen = set(self.groups)
            return sum(1 for g in self._source_groups() if g in chosen)
        return self.body.Mesh.CountFacets

    def _show_groups(self):
        """Other face groups: Face Count starts at half of theirs."""
        super()._show_groups()
        if self._quiet or not hasattr(self, "face_count"):
            return
        self._quiet = True
        try:
            self.face_count.setValue(max(4, self.faces_counted() // 2))
        finally:
            self._quiet = False

    def changed(self):
        self._rows_for_target()
        super().changed()

    def load(self, feature):
        self._quiet = True
        try:
            self.load_groups(feature)
            self.reduce_target.setCurrentText(feature.Target)
            self.tolerance.set_value(float(feature.Tolerance))
            self.proportion.setValue(float(feature.Proportion))
            self.face_count.setValue(int(feature.FaceCount))
            self.reduce_type.setCurrentText(feature.ReduceType)
        finally:
            self._quiet = False
        self._rows_for_target()

    def write(self, step):
        self.write_groups(step)
        step.Target = self.reduce_target.currentText()
        step.Tolerance = max(1e-6, float(self.tolerance.value()))
        step.Proportion = float(self.proportion.value())
        step.FaceCount = int(self.face_count.value())
        step.ReduceType = self.reduce_type.currentText()


# ============================================================================ Smooth
class SmoothPanel(_FaceGroupPicks, MeshPanel):
    """Fusion's Smooth: Smoothness 0 (barely) .. 1 (strongly), the whole body or the face
    groups clicked (when the body has face groups; their rim stays where it is)."""

    title = tr("Smooth")
    icon = "mesh_smooth"
    step_kind = "MeshSmooth"
    wait_text = tr("Click the mesh body to smooth.")

    def build(self):
        self.add_groups_field()
        self.smoothness = self.spin(
            tr("Smoothness"), core.DEFAULT_SMOOTHNESS, 0.0, 1.0, self.changed, 2, 0.05
        )

    def load(self, feature):
        self._quiet = True
        try:
            self.smoothness.setValue(float(feature.Smoothness))
            self.load_groups(feature)
        finally:
            self._quiet = False

    def write(self, step):
        step.Smoothness = float(self.smoothness.value())
        self.write_groups(step)


# ============================================================================ Scale Mesh
class ScalePanel(MeshPanel):
    """Scale Mesh: a factor for the whole body (Uniform) or one per direction, and what stays in
    place. (An STL that came in at the wrong unit: its Insert Mesh dialog has the Unit Type.)"""

    title = tr("Scale Mesh")
    icon = "scale"
    step_kind = "MeshScale"
    preview_box = False
    wait_text = tr("Click the mesh body to scale.")

    def build(self):
        self.scale_type = self.combo(tr("Scale Type"), core.SCALE_TYPES, "Uniform", self.changed)
        self.factor = self._factor(tr("Scale Factor"))
        self.each = [self._factor(tr("{axis} Scale", axis=axis)) for axis in "XYZ"]
        self.about = self.combo(tr("Stays in Place"), core.SCALE_ABOUT, core.SCALE_ABOUT[0], self.changed)
        self._rows_for_type()

    def _factor(self, label):
        return self.spin(label, 1.0, 0.0001, 100000.0, self.changed, decimals=4, step=0.1)

    def _rows_for_type(self):
        uniform = self.scale_type.currentText() == "Uniform"
        self.factor.setEnabled(uniform)
        for spin in self.each:
            spin.setEnabled(not uniform)

    def changed(self):
        self._rows_for_type()
        super().changed()

    def load(self, feature):
        self._quiet = True
        try:
            self.scale_type.setCurrentText(feature.ScaleType)
            self.about.setCurrentText(feature.About)
            self.factor.setValue(float(feature.Factor))
            for spin, axis in zip(self.each, "XYZ"):
                spin.setValue(float(getattr(feature, "Factor" + axis)))
        finally:
            self._quiet = False
        self._rows_for_type()

    def write(self, step):
        step.ScaleType = self.scale_type.currentText()
        step.About = self.about.currentText()
        step.Factor = float(self.factor.value())
        for spin, axis in zip(self.each, "XYZ"):
            setattr(step, "Factor" + axis, float(spin.value()))


# ============================================================================ Shell
class ShellPanel(MeshPanel):
    """Fusion's mesh Shell: the body hollowed, the walls Thickness thick (3D prints use less
    material and time)."""

    title = tr("Shell")
    icon = "mesh_shell"
    step_kind = "MeshShell"
    wait_text = tr("Click the closed mesh body to hollow.")

    def build(self):
        start = design_units.start_length(core.DEFAULT_SHELL, self.doc)
        self.thickness = self.number(tr("Thickness"), start, "mm", lambda: self.changed())

    def load(self, feature):
        self._quiet = True
        try:
            self.thickness.set_value(float(feature.Thickness))
        finally:
            self._quiet = False

    def write(self, step):
        step.Thickness = max(1e-6, float(self.thickness.value()))


# ============================================================================ Reverse Normal
class ReverseNormalPanel(_FaceGroupPicks, MeshPanel):
    """Fusion's Reverse Normal: every face of the body turned over, or only the face groups
    clicked (when the body has face groups)."""

    title = tr("Reverse Normal")
    icon = "mesh_reverse_normal"
    step_kind = "MeshReverseNormal"
    preview_box = False
    wait_text = tr("Click the mesh body whose faces point the wrong way.")

    def build(self):
        self.add_groups_field()


def facet_group_at(body, point):
    """The face group of `body`'s face under a picked point (None without face groups)."""
    if body is None or point is None:
        return None
    groups = mesh_near.groups_of(body)
    index = facet_at(body, point) if len(groups) else None
    return None if index is None else int(groups[index])


def facet_at(body, point):
    """Index of the face of `body` under a point picked in the 3D view (global)."""
    try:
        view = Gui.ActiveDocument.ActiveView
        direction = view.getViewDirection()
        near = mesh_near.of(body)
        start = App.Vector(point) - direction * (near.size() + 1.0)
        if view.getCameraType() == "Perspective":  # (there the lines of sight spread)
            start = App.Vector(*view.getCameraNode().position.getValue().getValue())
            direction = App.Vector(point) - start
        hit = near.hit(tuple(start), tuple(direction))
        if hit is not None:
            return hit[0]
    except Exception as exc:
        log("face pick: %s" % exc)
    return None


# ============================================================================ Separate
class SeparatePanel(MeshPanel):
    """Fusion's Separate: Separate Type Mesh Shells / All Face Groups / Select Face Groups,
    Keep Body. Each piece becomes a mesh body; the Separate step is one timeline step."""

    title = tr("Separate")
    icon = "mesh_separate"
    step_kind = "MeshSeparate"
    preview_box = False
    wait_text = tr("Click the mesh body to separate.")

    def build(self):
        self.separate_type = self.combo(
            tr("Separate Type"), core.SEPARATE_TYPES, core.SEPARATE_TYPES[0], self.changed
        )
        self.groups = []
        self.groups_field = self.add_field("groups", tr("Face Groups"), tr("Select face groups"))
        self.keep = self.check(tr("Keep Body"), False, self.changed)
        self._rows_for_type()

    def _rows_for_type(self):
        self.groups_field.widget.setEnabled(
            self.separate_type.currentText() == "Select Face Groups"
        )

    def changed(self):
        self._rows_for_type()
        if not self._quiet and self.active != self.first_waiting():
            self.set_active(self.first_waiting())  # Select Face Groups: the box waits for clicks
        super().changed()

    def first_waiting(self):
        return "groups" if self.separate_type.currentText() == "Select Face Groups" else None

    def pick_other(self, name, obj, sub, point):
        if name != "groups":
            return
        group = (
            facet_group_at(self.body, point)
            if obj is self.body or obj in self.own_objects()
            else None
        )
        if group is None:
            commands.tell(tr("Click a face group of the body (Generate Face Groups first)."))
            return
        if group in self.groups:
            self.groups.remove(group)
        else:
            self.groups.append(group)
        self.groups_field.set_text(
            trn("{n} face group", "{n} face groups", len(self.groups))
        )
        self.changed()

    def cleared(self, name):
        if name == "groups":
            self.groups = []
            self.groups_field.set_text("")
            self.changed()

    def kept_sources(self):
        return [self.body] if self.keep.isChecked() and self.body is not None else []

    def _show_preview_objects(self):
        super()._show_preview_objects()
        if self.body is not None and self.keep.isChecked():
            self._show(self.body, True)

    def sync_pieces(self):
        pieces = mesh._cache(self.step).get("pieces") or []
        wanted = len(pieces) if not mesh.problem(self.step) else 0
        before = len(mesh.pieces_of(self.step))
        if wanted == before:
            return False
        mesh.set_piece_count(self.step, wanted, self.body.Label if self.body else self.step.Label)
        return True

    def load(self, feature):
        self._quiet = True
        try:
            self.separate_type.setCurrentText(feature.SeparateType)
            self.keep.setChecked(bool(feature.KeepBody))
            self.groups = list(feature.Groups)
        finally:
            self._quiet = False
        self._rows_for_type()

    def write(self, step):
        step.SeparateType = self.separate_type.currentText()
        step.KeepBody = self.keep.isChecked()
        step.Groups = list(self.groups)


# ============================================================================ Combine
class CombinePanel(MeshPanel):
    """Fusion's mesh Combine: Target Body, Tool Bodies, Operation Join / Cut / Intersect /
    Merge, Keep Tools."""

    title = tr("Combine")
    icon = "mesh_combine"
    step_kind = "MeshCombine"
    preview_box = False
    body_label = tr("Target Body")
    wait_text = tr("Click the target mesh body, then the tool bodies.")

    def build(self):
        self.tools = []
        self.tools_field = self.add_field("tools", tr("Tool Bodies"), tr("Select tool bodies"))
        self.operation = self.combo(tr("Operation"), core.COMBINE_OPERATIONS, "Join", self.changed)
        self.keep = self.check(tr("Keep Tools"), False, self.changed)

    def first_waiting(self):
        return "tools"

    def pick_other(self, name, obj, sub, point):
        if name != "tools":
            return
        if obj in self.own_objects() or obj is self.body:
            return
        if not body_end(obj):
            commands.tell(tr("Click a mesh body to combine with."))
            return
        if obj in self.tools:
            self.tools.remove(obj)
            self._show(obj, self._shown_before.get(obj.Name, True))
        else:
            self.tools.append(obj)
        self._show_tools()
        self.changed()

    def cleared(self, name):
        if name == "tools":
            for tool in self.tools:
                self._show(tool, self._shown_before.get(tool.Name, True))
            self.tools = []
            self._show_tools()
            self.changed()

    def _show_tools(self):
        self.tools_field.set_text(", ".join(t.Label for t in self.tools))

    def hidden_tools(self):
        return [] if self.keep.isChecked() else list(self.tools)

    def _show_preview_objects(self):
        super()._show_preview_objects()
        if self.keep.isChecked():
            for tool in self.tools:
                self._show(tool, True)

    def load(self, feature):
        self.tools = [t for t in feature.Tools if t is not None]
        self._show_tools()
        self._quiet = True
        try:
            self.operation.setCurrentText(feature.Operation)
            self.keep.setChecked(bool(feature.KeepTools))
        finally:
            self._quiet = False

    def write(self, step):
        step.Tools = list(self.tools)
        step.Operation = self.operation.currentText()
        step.KeepTools = self.keep.isChecked()

    def report(self):
        super().report()
        if self.step is not None and not self.tools and not mesh.problem(self.step):
            self.message.setText("")
            self.say(
                tr("Click the tool bodies to combine with {body}.", body=self.body.Label)
                if self.body
                else tr("Click the tool bodies to combine with it.")
            )

    def _accept(self):
        if self.step is not None and not self.tools:
            self.message.setText(tr("⚠ Pick at least one tool body to combine with."))
            return False
        return super()._accept()


# ============================================================================ Generate Face Groups
class FaceGroupsPanel(MeshPanel):
    """Fusion's Generate Face Groups: Method Fast (Angle Threshold, Minimum Face Group Size)
    or Accurate (Boundary Tolerance). Each group is shown in its own colour."""

    title = tr("Generate Face Groups")
    icon = "mesh_face_groups"
    step_kind = "MeshFaceGroups"
    wait_text = tr("Click the mesh body to find face groups on.")

    def build(self):
        self.method = self.combo(tr("Method"), core.FACE_GROUP_METHODS, "Fast", self.changed)
        self.angle = self.spin(
            tr("Angle Threshold"), core.ANGLE_THRESHOLD, 0.0, 90.0, self.changed, 1, 1
        )
        self.angle.setSuffix(" deg")
        self.min_size = self.spin(
            tr("Minimum Face Group Size"), core.MIN_GROUP_SIZE, 0.0, 1.0, self.changed, 3, 0.005
        )
        self.tolerance = self.spin(
            tr("Boundary Tolerance"), core.BOUNDARY_TOLERANCE, 0.0, 0.01, self.changed, 4, 0.0005
        )
        self._rows_for_method()

    def _rows_for_method(self):
        fast = self.method.currentText() == "Fast"
        self.angle.setEnabled(fast)
        self.min_size.setEnabled(fast)
        self.tolerance.setEnabled(not fast)

    def changed(self):
        self._rows_for_method()
        super().changed()

    def load(self, feature):
        self._quiet = True
        try:
            self.method.setCurrentText(feature.Method)
            self.angle.setValue(float(feature.AngleThreshold))
            self.min_size.setValue(float(feature.MinimumGroupSize))
            self.tolerance.setValue(float(feature.BoundaryTolerance))
        finally:
            self._quiet = False
        self._rows_for_method()

    def write(self, step):
        step.Method = self.method.currentText()
        step.AngleThreshold = float(self.angle.value())
        step.MinimumGroupSize = float(self.min_size.value())
        step.BoundaryTolerance = float(self.tolerance.value())


# ============================================================================ Tessellate
class TessellatePanel(MeshPanel):
    """Fusion's Tessellate: a solid body into a mesh body. Refinement Low / Medium / High /
    Custom (Surface Deviation, Normal Deviation, Maximum Edge Length), the number of
    triangles; face groups made from the solid's faces."""

    title = tr("Tessellate")
    icon = "mesh_tessellate"
    step_kind = "Tessellate"
    solid_source = True
    wait_text = tr("Click the solid body to turn into a mesh body.")

    def build(self):
        from . import export

        self.refinement = self.combo(
            tr("Refinement"), core.TESSELLATE_REFINEMENTS, "Medium", self._preset
        )
        surface, normal = export.REFINEMENT["Medium"]
        self.surface = self.number(tr("Surface Deviation"), surface, "mm", lambda: self._custom())
        self.normal = self.spin(tr("Normal Deviation"), normal, 0.5, 90.0, self._custom, 1, 1)
        self.normal.setSuffix(" deg")
        self.max_edge = self.number(tr("Maximum Edge Length"), 0.0, "mm", lambda: self._custom())
        self.triangles = QtWidgets.QLabel("")
        self.layout.addRow(QtWidgets.QLabel(tr("Number of Triangles")), self.triangles)

    def _preset(self):
        from . import export

        level = self.refinement.currentText()
        if level in export.REFINEMENT:
            surface, normal = export.REFINEMENT[level]
            self._quiet = True
            try:
                self.surface.set_value(surface)
                self.normal.setValue(normal)
                self.max_edge.set_value(0.0)
            finally:
                self._quiet = False
        self.changed()

    def _custom(self):
        if self._quiet:
            return
        if self.refinement.currentText() != "Custom":
            self._quiet = True
            try:
                self.refinement.setCurrentText("Custom")  # Fusion: a changed value is Custom
            finally:
                self._quiet = False
        self.changed()

    def load(self, feature):
        self._quiet = True
        try:
            self.refinement.setCurrentText(feature.Refinement)
            self.surface.set_value(float(feature.SurfaceDeviation))
            self.normal.setValue(float(feature.NormalDeviation))
            self.max_edge.set_value(float(feature.MaximumEdgeLength))
        finally:
            self._quiet = False

    def write(self, step):
        step.Refinement = self.refinement.currentText()
        step.SurfaceDeviation = max(1e-6, float(self.surface.value()))
        step.NormalDeviation = max(0.5, float(self.normal.value()))
        step.MaximumEdgeLength = max(0.0, float(self.max_edge.value()))

    def report(self):
        super().report()
        try:
            if self.step is not None and self._preview_on() and not mesh.problem(self.step):
                self.triangles.setText(str(self.step.Mesh.CountFacets))
            else:
                self.triangles.setText("")
        except Exception:
            pass

    def accept(self):
        ok = super().accept()
        if ok and self.body is not None:
            try:
                bodies.leave_used_up(self.doc)
            except Exception:
                pass
        return ok


# ============================================================================ commands
def _open(panel_class, *args, **kwargs):
    return insert_ui._open(panel_class, *args, **kwargs)


def _edit(panel_class, feature):
    return insert_ui._edit(panel_class, feature)


class _MeshCommand:
    text = ""
    tip = ""
    icon = "insert_mesh"
    panel = None
    options = {}

    def GetResources(self):
        from . import ui_icon_path

        return {"MenuText": self.text, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            self.run()
        except core.MeshError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("%s failed: %s" % (self.text, exc))

    def preselected(self, doc):
        found = selected_mesh_bodies(doc)
        return found[0] if found else None

    def run(self):
        doc = App.ActiveDocument
        if doc is None:
            commands.tell(tr("Open or start a design first."))
            return
        body = self.preselected(doc)
        if body is None and not mesh.mesh_bodies(doc):
            commands.tell(
                tr("There is no mesh body yet: INSERT > Insert Mesh, or MESH > Tessellate a body.")
            )
            return
        _open(self.panel, body, **dict(self.options))


class RepairCommand(_MeshCommand):
    text = tr("Repair")
    tip = tr("Close holes, turn flipped faces round, stitch cracks, or rebuild a closed mesh")
    icon = "mesh_repair"
    panel = RepairPanel


class MakeClosedCommand(_MeshCommand):
    text = tr("Make Closed Mesh")
    tip = tr("Rebuild a closed (watertight) mesh body from a broken one (Repair > Rebuild)")
    icon = "mesh_repair"
    panel = RepairPanel
    options = {"repair_type": "Rebuild", "rebuild_type": "Accurate"}


class RemeshCommand(_MeshCommand):
    text = tr("Remesh")
    tip = tr("New faces of an even or adaptive size")
    icon = "mesh_remesh"
    panel = RemeshPanel


class ReduceCommand(_MeshCommand):
    text = tr("Reduce")
    tip = tr("Fewer faces, within a tolerance or to a number of faces")
    icon = "mesh_reduce"
    panel = ReducePanel


class SmoothCommand(_MeshCommand):
    text = tr("Smooth")
    tip = tr("Smooth rough or creased areas of a mesh body")
    icon = "mesh_smooth"
    panel = SmoothPanel


class ScaleCommand(_MeshCommand):
    text = tr("Scale Mesh")
    tip = tr("Make a mesh body bigger or smaller by a factor")
    icon = "scale"
    panel = ScalePanel


class ShellCommand(_MeshCommand):
    text = tr("Shell")
    tip = tr("Hollow a closed mesh body with walls of a thickness")
    icon = "mesh_shell"
    panel = ShellPanel


class ReverseNormalCommand(_MeshCommand):
    text = tr("Reverse Normal")
    tip = tr("Turn the faces of a mesh body (or of face groups) the other way")
    icon = "mesh_reverse_normal"
    panel = ReverseNormalPanel


class SeparateCommand(_MeshCommand):
    text = tr("Separate")
    tip = tr("One mesh body per shell or per face group")
    icon = "mesh_separate"
    panel = SeparatePanel


class CombineCommand(_MeshCommand):
    text = tr("Combine")
    tip = tr("Join, cut, intersect or merge mesh bodies")
    icon = "mesh_combine"
    panel = CombinePanel

    def run(self):
        doc = App.ActiveDocument
        if doc is None:
            commands.tell(tr("Open or start a design first."))
            return
        picked = selected_mesh_bodies(doc)
        if len(mesh.mesh_bodies(doc)) < 2 and len(picked) < 2:
            commands.tell(tr("Combine needs two mesh bodies: insert or tessellate another one."))
            return
        panel = _open(CombinePanel, picked[0] if picked else None)
        if panel is not None:
            for tool in picked[1:]:
                panel.pick_other("tools", tool, "", None)


class FaceGroupsCommand(_MeshCommand):
    text = tr("Generate Face Groups")
    tip = tr("Group the faces of a mesh body by the way they face")
    icon = "mesh_face_groups"
    panel = FaceGroupsPanel


class TessellateCommand(_MeshCommand):
    text = tr("Tessellate")
    tip = tr("A solid body into a mesh body")
    icon = "mesh_tessellate"
    panel = TessellatePanel

    def preselected(self, doc):
        for sel in Gui.Selection.getSelectionEx():
            body = bodies.body_of(sel.Object)
            if body is not None and bodies.has_solid(body):
                return body
        return None

    def run(self):
        doc = App.ActiveDocument
        if doc is None:
            commands.tell(tr("Open or start a design first."))
            return
        body = self.preselected(doc)
        if body is None and not bodies.solid_bodies(doc):
            commands.tell(tr("There is no solid body to tessellate yet."))
            return
        _open(TessellatePanel, body)


def _editor(panel_class):
    def edit(obj):
        step = mesh.step_of(obj)
        return _edit(panel_class, step)

    return edit


PANELS = {
    "MeshRepair": RepairPanel,
    "MeshRemesh": RemeshPanel,
    "MeshReduce": ReducePanel,
    "MeshSmooth": SmoothPanel,
    "MeshShell": ShellPanel,
    "MeshScale": ScalePanel,
    "MeshReverseNormal": ReverseNormalPanel,
    "MeshSeparate": SeparatePanel,
    "MeshCombine": CombinePanel,
    "MeshFaceGroups": FaceGroupsPanel,
    "Tessellate": TessellatePanel,
}


def edit_piece(obj):
    """A piece (a Separate's or Split Body's body) opens its step's dialog."""
    step = mesh.step_of(obj)
    if step is None:
        return None
    try:
        from . import taskui

        taskui.edit_object(step)
    except Exception as exc:
        warn("could not edit %s: %s" % (obj.Label, exc))
    return None


COMMANDS = {
    "Fission180_MeshRepair": RepairCommand,
    "Fission180_MeshMakeClosed": MakeClosedCommand,
    "Fission180_MeshRemesh": RemeshCommand,
    "Fission180_MeshReduce": ReduceCommand,
    "Fission180_MeshSmooth": SmoothCommand,
    "Fission180_MeshShell": ShellCommand,
    "Fission180_MeshScale": ScaleCommand,
    "Fission180_MeshReverseNormal": ReverseNormalCommand,
    "Fission180_MeshSeparate": SeparateCommand,
    "Fission180_MeshCombine": CombineCommand,
    "Fission180_MeshFaceGroups": FaceGroupsCommand,
    "Fission180_MeshTessellate": TessellateCommand,
}
EDITORS = {"Fission180::" + kind: _editor(panel) for kind, panel in PANELS.items()}
EDITORS["Fission180::" + mesh.PIECE] = edit_piece


def edit_copy(obj):
    """A double-click on a mesh body in a linked copy: its original's dialog."""
    first, said = mesh_copies.to_original(obj)
    if said:
        from . import taskui

        commands.tell(said)
        taskui.edit_object(first)


EDITORS["Fission180::" + mesh.LINKED_COPY] = edit_copy

try:
    mesh.register_consumers()
    mesh.install_watch()
except Exception as _exc:  # pragma: no cover - only without FreeCAD
    warn("mesh steps not watched: %s" % _exc)
