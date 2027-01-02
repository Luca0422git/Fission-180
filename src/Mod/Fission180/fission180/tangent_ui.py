# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Tangent Relationship dialog (ASSEMBLE > Tangent Relationship): a face on component 1, a
face on component 2; component 1 comes to touch component 2 and stays touching it whatever
moves. The document side is tangent.py. Spec: docs/fission180/parity/joints.md."""

import FreeCAD as App

from . import commands, joints, tangent
from .bodies_panel import edit as _edit, start as _start
from .joints_ui import NeedsPick, _Command, _JointsPanel, attach_views, has_parts, position_prompt
from .i18n import tr

BOXES = ("comp1", "comp2")


class TangentPanel(_JointsPanel):
    """Fusion's Tangent Relationship dialog."""

    title = tr("Tangent Relationship")
    icon = "tangent_relationship"
    needs_pick = (NeedsPick,)
    hover_boxes = ()
    last = None

    def __init__(self, doc, feature=None):
        self.relation = feature
        self.picks = {"comp1": None, "comp2": None}
        self.start_places = joints.placements(doc)
        self.placed = None  # what the components were brought together for
        super().__init__(
            doc,
            tr("Tangent Relationship") if feature is None else tr("Edit Tangent Relationship"),
            feature is not None,
        )
        TangentPanel.last = self
        self.target = feature
        if feature is not None:
            self._read(feature)
        self.activate("comp1" if self.picks["comp1"] is None else "comp2")
        if feature is None:
            self.start_from_selection()
            self.took()  # (what was selected before and is no face is no mistake)
        self.dirty = True
        self._timer.stop()
        self._recompute()

    def build_form(self):
        self.form_box(self.layout, "comp1", tr("Component 1"), tr("Select a face"))
        self.form_box(self.layout, "comp2", tr("Component 2"), tr("Select a face"))
        self.flip, _ = self.check_box(
            tr("Flip"), False, self.changed, tr("Component 1 goes to the other side of the face")
        )

    def _read(self, feature):
        self.flip.blockSignals(True)
        self.flip.setChecked(bool(feature.Flip))
        self.flip.blockSignals(False)
        for index, name in enumerate(BOXES):
            body, faces = tangent.body_of(feature, index), tangent.faces_of(feature, index)
            part = tangent.part(feature, index)
            if body is None or part is None or not faces or "?" in faces[0]:
                continue
            self.picks[name] = joints.Pick(part, body, faces[0])
            self.fields[name].set_text(self._name(self.picks[name]))
        if None not in self.picks.values():
            self.placed = self._wanted()  # (they stand right: opening it moves nothing)

    @staticmethod
    def _name(pick):
        return "%s: %s" % (pick.part.Label, pick.element)

    def allow_pick(self, pick):
        return pick.element.startswith("Face") and joints.part_of(pick.obj) is not None

    def picked_raw(self, root, sub, point):
        pick = joints.resolve_selection(root, sub, point)
        if pick is None or not self.allow_pick(pick):
            self.refuse(tr("Click a face of a component."))
            return
        name = self.active if self.active in BOXES else "comp1"
        other = self.picks[BOXES[1 - BOXES.index(name)]]
        if other is not None and other.part is pick.part:
            self.refuse(
                tr("Both faces are on {component}. Pick a face of another component.", component=pick.part.Label)
            )
            return
        pick.point = App.Vector(point) if point is not None else None
        if pick.point is not None:  # (kept on the component: it moves with the preview)
            pick.point = joints.global_placement(pick.part).inverse().multVec(pick.point)
        self.picks[name] = pick
        self.fields[name].set_text(self._name(pick))
        self.took()
        if name == "comp1" and self.picks["comp2"] is None:
            self.activate("comp2")
        self.changed()

    def cleared(self, name):
        self.picks[name] = None
        self.fields[name].set_text("")
        if self.relation is not None and not self.editing:
            self.relation = self.target = self.placed = None
            self.restart()
        self.changed()

    def _wanted(self):
        return tuple((p.obj.Name, p.element) for p in (self.picks[b] for b in BOXES)) + (
            self.flip.isChecked(),
        )

    def apply(self):
        one, other = self.picks["comp1"], self.picks["comp2"]
        if one is None:
            raise NeedsPick(tr("Click a face of the first component (the one that will move)."))
        if other is None:
            raise NeedsPick(tr("Click a face of the second component."))
        wanted = self._wanted()
        if self.placed == wanted:
            return
        flip = self.flip.isChecked()
        joints.apply_placements(self.doc, self.start_places)
        if self.relation is None:
            self.relation = tangent.create(self.doc, one, other, flip)
            self.target = self.relation
        else:
            tangent.set_sides(self.relation, one, other, flip)
        attach_views(self.doc)
        self.placed = None
        points = [
            None if p.point is None else joints.global_placement(p.part).multVec(p.point)
            for p in (one, other)
        ]
        code = tangent.bring_together(self.relation, points)
        self.solve_check(code)
        self.placed = wanted

    def preview_steps(self):
        return [self.relation] if self.relation is not None else []

    def can_finish(self):
        return "" if self.relation is not None else tr("Pick a face on each of two components.")

    def before_close(self, ok):
        if ok:
            self.roll_forward()
            joints.save_baseline(self.doc)


class TangentCommand(_Command):
    text = tr("Tangent Relationship")
    tip = (
        tr("Keep a face of one component touching a face of another while they move: a follower "
        "on its cam, a roller on a ramp.")
    )
    icon = "tangent_relationship"

    def IsActive(self):
        return App.ActiveDocument is not None and has_parts(App.ActiveDocument, 2)

    def run(self):
        doc = App.ActiveDocument
        if doc is not None and len(joints.parts(doc)) < 2:
            commands.tell(tr("A tangent relationship needs two bodies or components in the design."))
            return
        if not commands.finish_open_dialog():
            return
        position_prompt(doc, lambda: _start(TangentPanel))


def edit_tangent(feature):
    _edit(TangentPanel, feature)


COMMANDS = {"Fission180_TangentRelationship": TangentCommand}
EDITORS = {"Fission180::Tangent": edit_tangent}
