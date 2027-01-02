# SPDX-License-Identifier: LGPL-2.1-or-later
"""MESH > Erase and Fill and Delete: faces of a mesh body picked with a brush.

Fusion does these in Direct Edit (its Mesh Selection Palette starts in paint selection): a
click takes the faces around it within the Brush Size (Ctrl+click takes them off again),
the picked faces are shown in red. Erase and Fill closes the gap they leave (Type Uniform
with a Density, or Minimal: no new points); Delete leaves it open. Each is one timeline
step; the picks are kept as the faces' centres, so they are found again when the body is
rebuilt by an earlier step (a face that is no longer there is reported). Spec:
docs/fission180/parity/mesh.md."""

import FreeCAD as App
import FreeCADGui as Gui

from . import design_units, insert_ui, log, mesh, mesh_near, mesh_ui, warn
from . import mesh_core as core
from .compat import QtCore, QtWidgets
from .mesh_near_core import Faces
from .neon_scene_core import Live
from .i18n import tr, trn

PICKED = Live((0.94, 0.34, 0.30), "cut")  # the picked faces: red, they go away
PICKED_GLOW = Live((0.45, 0.10, 0.08), "cut_glow")
CHOSEN = (Live((0.12, 0.53, 0.90), "pick"), Live((0.06, 0.26, 0.45), "pick_glow"))  # picked, they stay


class FacetMarks:
    """The picked faces drawn over the body: red (they go away), or `colours` (diffuse, glow)."""

    def __init__(self, view, colours=None):
        from pivy import coin

        self.view = view
        self.root = coin.SoSeparator()
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        offset = coin.SoPolygonOffset()
        offset.factor.setValue(-2.0)
        offset.units.setValue(-2.0)
        self.root.addChild(offset)
        material = coin.SoMaterial()
        diffuse, glow = colours or (PICKED, PICKED_GLOW)
        material.diffuseColor.setValue(*diffuse)
        material.emissiveColor.setValue(*glow)
        material.transparency.setValue(0.25)
        self.root.addChild(material)
        self.coords = coin.SoCoordinate3()
        self.root.addChild(self.coords)
        self.faces = coin.SoFaceSet()
        self.root.addChild(self.faces)
        self.many = None  # the nodes that draw a big pick
        view.getSceneGraph().addChild(self.root)

    def show(self, near, picked):
        """Marks the faces `picked` of a body (mesh_near_core.Near)."""
        from . import mesh_fast

        many = None
        if len(picked) >= mesh_fast.FROM:
            many = mesh_fast.marks_node(near.points, near.faces[near.together(picked)])
        self.show_triangles(near.corners(picked) if many is None else ())
        if many is not None:
            self.root.addChild(many)
            self.many = many

    def show_triangles(self, corners):
        """The same from the corners (numpy, (3 per face, 3)): no Python object per face."""
        import numpy as np

        if self.many is not None:
            self.root.removeChild(self.many)
            self.many = None
        # both fields cut to the new size first: setValues only writes over the start of a
        # field, and faces left over from a bigger pick read past the points (Coin crashed
        # drawing them after a pick shrank from every face to a few)
        self.faces.numVertices.setNum(0)
        self.coords.point.setNum(0)
        if len(corners):
            self.coords.point.setValues(0, len(corners), np.asarray(corners, dtype=np.float32))
            self.faces.numVertices.setValues(0, len(corners) // 3, [3] * (len(corners) // 3))

    def remove(self):
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass


class FacePickPanel(mesh_ui.MeshPanel):
    """What Erase and Fill and Delete share: the Faces box, Brush Size, Clear."""

    preview_box = False

    def build(self):
        self.picked_faces = Faces()  # of the body's mesh
        self.faces_field = self.add_field("faces", tr("Faces"), tr("Select faces"))
        self.brush = self.number(tr("Brush Size"), 2.0, "mm", lambda: None)
        self.button_row((tr("Clear Faces"), self.clear_faces))
        self.marks = None

    def first_waiting(self):
        return "faces"

    def after_body(self):
        if not self.editing:
            try:
                size = mesh.size_of(self.body.Mesh)
                self._quiet = True
                try:
                    start = round(max(size * 0.05, 0.1), 2)
                    self.brush.set_value(design_units.start_length(start, self.doc))
                finally:
                    self._quiet = False
            except Exception:
                pass

    def near(self):
        """The faces of the body (mesh_near_core.Near)."""
        return mesh_near.of(self.body) if self.body is not None else None

    def pick_other(self, name, obj, sub, point):
        if name != "faces" or point is None:
            return
        if obj is not self.body and obj not in self.own_objects():
            if mesh_ui.body_end(obj) and not self.picked_faces:
                self.pick_body(obj)
            return
        seed = mesh_ui.facet_at(self.body, point)
        if seed is None:
            return
        found = self.near().around(seed, max(float(self.brush.value()), 0.0))
        held = getattr(self, "pick_modifiers", None)
        if held is None:
            held = QtWidgets.QApplication.keyboardModifiers()
        remove = bool(held & QtCore.Qt.ControlModifier)
        self.set_faces(self.picked_faces.joined(found, remove))

    def set_faces(self, faces):
        self.picked_faces = faces if isinstance(faces, Faces) else Faces(faces)
        count = len(self.picked_faces)
        self.faces_field.set_text(trn("{n} face", "{n} faces", count) if count else "")
        self.draw_marks()
        self.changed()

    def clear_faces(self):
        self.set_faces([])

    def cleared(self, name):
        if name == "faces":
            self.clear_faces()

    def draw_marks(self):
        if self.view is None:
            return
        try:
            if self.marks is None:
                self.marks = FacetMarks(self.view)
            near = self.near()
            if near is not None:
                self.marks.show(near, self.picked_faces)
        except Exception as exc:
            log("face marks: %s" % exc)

    def picks(self):
        near = self.near()
        if near is None:
            return []
        return [App.Vector(*c) for c in near.centres(self.picked_faces).tolist()]

    def load(self, feature):
        try:
            near = mesh_near.of(feature.Source)
            quantum = max(1e-6 * mesh.size_of(feature.Source.Mesh), 1e-9)
            picks = [tuple(p) for p in feature.Picks]
            found, _lost = core.find_facets(near.points, near.faces, picks, quantum)
            self.picked_faces = found = Faces(found)
            self.faces_field.set_text(trn("{n} face", "{n} faces", len(found)) if found else "")
            QtCore.QTimer.singleShot(0, self.draw_marks)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def write(self, step):
        step.Picks = self.picks()
        mesh.hold(step, not self.picked_faces)  # nothing picked yet: the body as it is

    def _hold_by_preview(self):
        if self.step is not None:
            mesh.hold(self.step, not self.picked_faces)

    def report(self):
        mesh_ui.MeshPanel.report(self)
        if self.step is not None and not self.picked_faces:
            self.message.setText("")
            self.say(
                tr("Click the faces on the body (each click takes the faces within the "
                "Brush Size; Ctrl+click takes them off).")
            )

    def _accept(self):
        if self.step is not None and not self.picked_faces:
            self.message.setText(tr("⚠ Pick the faces first (click them on the body)."))
            return False
        return mesh_ui.MeshPanel._accept(self)

    def cleanup(self):
        if self.marks is not None:
            self.marks.remove()
            self.marks = None
        mesh_ui.MeshPanel.cleanup(self)


class EraseFillPanel(FacePickPanel):
    """Fusion's Erase and Fill: the picked faces erased and the gap filled; Type Uniform
    (even faces, Density) or Minimal (fewest faces)."""

    title = tr("Erase and Fill")
    icon = "mesh_erase_fill"
    step_kind = "MeshEraseFill"
    wait_text = tr("Click the mesh body, then the faces to erase.")

    def build(self):
        super().build()
        self.fill = self.combo(tr("Type"), core.ERASE_FILL_TYPES, "Uniform", self.changed)
        self.density = self.spin(tr("Density", about="how fine a mesh is"), core.ERASE_DENSITY, 0.0, 1.0, self.changed, 2, 0.05)

    def changed(self):
        self.density.setEnabled(self.fill.currentText() == "Uniform")
        super().changed()

    def load(self, feature):
        super().load(feature)
        self._quiet = True
        try:
            self.fill.setCurrentText(feature.FillType)
            self.density.setValue(float(feature.Density))
        finally:
            self._quiet = False

    def write(self, step):
        super().write(step)
        step.FillType = self.fill.currentText()
        step.Density = float(self.density.value())


class DeleteFacesPanel(FacePickPanel):
    """Fusion's Delete in Direct Edit: the picked faces removed, the hole left open (Repair
    or Erase and Fill close it again)."""

    title = tr("Delete Faces")
    icon = "mesh_delete_faces"
    step_kind = "MeshDeleteFaces"
    wait_text = tr("Click the mesh body, then the faces to delete.")


class EraseFillCommand(mesh_ui._MeshCommand):
    text = tr("Erase and Fill")
    tip = tr("Erase faces of a mesh body and fill the gap")
    icon = "mesh_erase_fill"
    panel = EraseFillPanel


class DeleteFacesCommand(mesh_ui._MeshCommand):
    text = tr("Delete Faces")
    tip = tr("Delete faces of a mesh body (the hole stays open)")
    icon = "mesh_delete_faces"
    panel = DeleteFacesPanel


def _edit(panel_class):
    def edit(obj):
        return insert_ui._edit(panel_class, mesh.step_of(obj))

    return edit


COMMANDS = {
    "Fission180_MeshEraseFill": EraseFillCommand,
    "Fission180_MeshDeleteFaces": DeleteFacesCommand,
}
EDITORS = {
    "Fission180::MeshEraseFill": _edit(EraseFillPanel),
    "Fission180::MeshDeleteFaces": _edit(DeleteFacesPanel),
}
_ = Gui
