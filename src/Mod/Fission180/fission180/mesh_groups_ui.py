# SPDX-License-Identifier: LGPL-2.1-or-later
"""MESH > PREPARE > Create Face Group and Combine Face Groups.

Create Face Group: faces picked with the brush (as Erase and Fill picks them; joined or not)
become one new face group. Fusion offers it inside Direct Edit (MODIFY > Direct Edit has it
too, as one of its edits); here it is also a timeline step of its own, like Fission 180's Erase
and Fill.

Combine Face Groups: click two or more face groups that share an edge; they become one face
group (Fusion's PREPARE > Combine Face Groups, a timeline feature). Groups that do not touch
are refused with the reason.

Face groups show in their own colours on the body; Display Mesh Face Groups (INSPECT, Shift+F)
switches the colours off and on. Only the display changes, and the choice is kept. Spec and sources:
docs/fission180/parity/mesh.md."""

import FreeCAD as App

from . import commands, insert_ui, log, mesh, mesh_near, mesh_pick_ui, mesh_ui, warn
from . import mesh_core as core
from .i18n import tr, trn


class CreateFaceGroupPanel(mesh_pick_ui.FacePickPanel):
    """Fusion's Create Face Group: the picked faces become one face group."""

    title = tr("Create Face Group")
    icon = "mesh_create_group"
    step_kind = "MeshCreateFaceGroup"
    wait_text = tr("Click the mesh body, then paint over the faces of the new face group.")

    def report(self):
        mesh_pick_ui.FacePickPanel.report(self)
        if self.step is not None and not self.picked_faces:
            self.say(
                tr("Click the faces of the new face group (each click takes the faces within "
                "the Brush Size; Ctrl+click takes them off).")
            )


class CombineFaceGroupsPanel(mesh_ui.MeshPanel):
    """Fusion's Combine Face Groups: two or more face groups that touch become one."""

    title = tr("Combine Face Groups")
    icon = "mesh_combine_groups"
    step_kind = "MeshCombineFaceGroups"
    preview_box = False
    wait_text = tr("Click the mesh body, then the face groups to combine.")

    def build(self):
        self.chosen = []  # [(group number, centre of the face clicked)]
        self.groups_field = self.add_field("groups", tr("Face Groups"), tr("Select face groups"))

    def first_waiting(self):
        return "groups"

    def after_body(self):
        self.groups_field.widget.setEnabled(core.group_count(self._body_groups()) > 1)

    def _body_groups(self):
        return mesh_near.groups_of(self.body) if self.body is not None else ()

    def pick_other(self, name, obj, sub, point):
        if name != "groups":
            return
        if obj not in self.own_objects() and obj is not self.body:
            if mesh_ui.body_end(obj) and not self.chosen:
                self.pick_body(obj)
            return
        groups = self._body_groups()
        if core.group_count(groups) < 2:
            self.message.setText(
                tr("⚠ The body has no face groups to combine: PREPARE > Generate Face Groups "
                "first (or Create Face Group).")
            )
            return
        index = mesh_ui.facet_at(self.body, point)
        if index is None:
            return
        group = int(groups[index])
        known = [g for g, _c in self.chosen]
        if group in known:
            self.chosen.pop(known.index(group))
        else:
            centre = mesh_near.of(self.body).centres([index])[0]
            self.chosen.append((group, tuple(centre.tolist())))
        self._show_groups()
        self.changed()

    def cleared(self, name):
        if name == "groups":
            self.chosen = []
            self._show_groups()
            self.changed()

    def _show_groups(self):
        count = len(self.chosen)
        self.groups_field.set_text(
            trn("{n} face group", "{n} face groups", count) if count else ""
        )

    def load(self, feature):
        try:
            source = mesh.global_mesh(feature.Source)
            state = mesh.edit_state(source, list(getattr(feature.Source, "FaceGroups", []) or []))
            self.chosen = []
            for pick in feature.Picks:
                which, _lost = state.find([tuple(pick)])
                if len(which):
                    self.chosen.append((int(state.groups[which[0]]), tuple(pick)))
        except Exception:
            self.chosen = [(None, tuple(p)) for p in feature.Picks]
        self._show_groups()

    def write(self, step):
        step.Picks = [App.Vector(*c) for _g, c in self.chosen]
        mesh.hold(step, len(self.chosen) < 2)  # until two are picked: the body as it is

    def _hold_by_preview(self):
        if self.step is not None:
            mesh.hold(self.step, len(self.chosen) < 2)

    def report(self):
        mesh_ui.MeshPanel.report(self)
        if self.step is not None and len(self.chosen) < 2:
            self.message.setText("")
            self.say(
                tr("Click two or more face groups that touch (a click on a picked group drops it).")
            )

    def _accept(self):
        if self.step is not None and len(self.chosen) < 2:
            self.message.setText(tr("⚠ Pick two or more face groups that touch."))
            return False
        return mesh_ui.MeshPanel._accept(self)


class CreateFaceGroupCommand(mesh_ui._MeshCommand):
    text = tr("Create Face Group")
    tip = tr("Make faces of a mesh body one face group")
    icon = "mesh_create_group"
    panel = CreateFaceGroupPanel


class CombineFaceGroupsCommand(mesh_ui._MeshCommand):
    text = tr("Combine Face Groups")
    tip = tr("Join face groups of a mesh body that touch into one")
    icon = "mesh_combine_groups"
    panel = CombineFaceGroupsPanel


# ----------------------------------------------------------------- Display Mesh Face Groups
PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180/Mesh"  # no-tr


def groups_shown():
    return bool(mesh.COLOURS["on"])


def show_groups(on):
    """Display Mesh Face Groups: the colours of every open design's face groups on or off."""
    mesh.COLOURS["on"] = bool(on)
    App.ParamGet(PARAMS).SetBool("ShowFaceGroups", bool(on))
    for doc in App.listDocuments().values():
        recolour(doc)


def recolour(doc, among=None):
    for obj in doc.Objects if among is None else among:
        if mesh.is_mesh(obj) and len(getattr(obj, "FaceGroups", []) or []):
            mesh.apply_colours(obj)


class DisplayFaceGroupsCommand:
    def GetResources(self):
        from . import ui_icon_path

        return {
            "MenuText": tr("Display Mesh Face Groups"),
            "ToolTip": tr("Show the face groups of mesh bodies in colours of their own, or not"),
            "Pixmap": ui_icon_path("mesh_face_groups"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            show_groups(not groups_shown())
            log("face group colours %s" % ("on" if groups_shown() else "off"))
            doc = App.ActiveDocument
            if doc is not None and not any(
                len(getattr(o, "FaceGroups", []) or []) for o in mesh.mesh_bodies(doc)
            ):
                commands.tell(
                    tr("Face group colours are on. No mesh body here has face groups yet: MESH > "
                       "PREPARE > Generate Face Groups.")
                    if groups_shown()
                    else tr("Face group colours are off. No mesh body here has face groups yet: MESH > "
                            "PREPARE > Generate Face Groups.")
                )
        except Exception as exc:
            warn("Display Mesh Face Groups: %s" % exc)


try:
    from . import doc_opened

    mesh.COLOURS["on"] = App.ParamGet(PARAMS).GetBool("ShowFaceGroups", True)
    # a design keeps the colours as they were when it was saved: opened, it shows them as the
    # switch stands now
    doc_opened.on_opened(recolour)
    doc_opened.on_copied(recolour)
except Exception as _exc:  # pragma: no cover - only without FreeCAD
    warn("face group colours: %s" % _exc)


def _edit(panel_class):
    def edit(obj):
        return insert_ui._edit(panel_class, mesh.step_of(obj))

    return edit


COMMANDS = {
    "Fission180_MeshCreateFaceGroup": CreateFaceGroupCommand,
    "Fission180_MeshCombineFaceGroups": CombineFaceGroupsCommand,
    "Fission180_MeshShowFaceGroups": DisplayFaceGroupsCommand,
}
EDITORS = {
    "Fission180::MeshCreateFaceGroup": _edit(CreateFaceGroupPanel),
    "Fission180::MeshCombineFaceGroups": _edit(CombineFaceGroupsPanel),
}
