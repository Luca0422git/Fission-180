# SPDX-License-Identifier: LGPL-2.1-or-later
"""Faces of a Partdown part taken away, moved and given another surface (no Qt)."""

import FreeCAD as App

from . import faces, values
from .build_copies import Copies
from .making import BETWEEN, Cannot
from ..i18n import tr

CONVERTED = ("delete", "move")
AXES = {"x": ("XMin", "XMax"), "y": ("YMin", "YMax"), "z": ("ZMin", "ZMax")}


def same_surface(one, other):
    """Two faces lie on the same plane, cylinder, cone, ball or ring, however large they are."""
    a, b = one.Surface, other.Surface
    kind = type(a).__name__
    if kind != type(b).__name__ or kind not in ("Plane", "Cylinder", "Cone", "Sphere", "Toroid"):
        return False
    if kind == "Plane":
        return abs(abs(a.Axis.dot(b.Axis)) - 1.0) < 1e-9 and abs((a.Position - b.Position).dot(a.Axis)) < 1e-6
    if kind == "Sphere":
        return abs(a.Radius - b.Radius) < 1e-6 and (a.Center - b.Center).Length < 1e-6
    if abs(abs(a.Axis.dot(b.Axis)) - 1.0) > 1e-9:
        return False
    if kind == "Cylinder":
        return abs(a.Radius - b.Radius) < 1e-6 and (a.Center - b.Center).cross(a.Axis).Length < 1e-6
    if kind == "Cone":
        return abs(abs(a.SemiAngle) - abs(b.SemiAngle)) < 1e-9 and (a.Apex - b.Apex).Length < 1e-5
    return (a.Center - b.Center).Length < 1e-6 and abs(a.MajorRadius - b.MajorRadius) + abs(a.MinorRadius - b.MinorRadius) < 1e-6


class FaceSteps(Copies):
    # -- names of faces that a step moved or made larger

    def renamed(self, step, before, after):
        super().renamed(step, before, after)
        op = step["op"]
        if before is None or op not in ("offset", "move", "delete", "draft"):
            return
        olds = before.Faces
        news = [f for f in after.Faces if not faces.lies_on(f, olds)]
        rows, left = [], []
        for new in news:
            same = next((old for old in olds if same_surface(old, new)), None)
            rows.append((same, new)) if same is not None else left.append(new)
        self._add_names(rows)
        if op == "offset" and not step.get("within"):
            self._keep_names([before.getElement(n) for n in faces.find(step["faces"], self.traces, before)], left, 1.0)
        elif op == "move":
            self._add_names(self._moved_rows(step, before, left))

    def _moved_rows(self, step, before, news):
        olds = [before.getElement(n) for n in self._faces_of_move(step, before)]
        if step.get("by") is None:
            return [(old, new) for old in olds for new in news]
        by, rows = App.Vector(*(values.number(c) for c in step["by"])), []
        for old in olds:
            there = old.translated(by)
            rows += [(old, new) for new in news if same_surface(there, new) or faces.lies_on(new, [there])]
        return rows

    # -- the steps

    def _delete(self, step):
        from .. import delete

        tip = self._tip()
        names = faces.find(step["faces"], self.traces, tip.Shape)
        try:
            feature = delete.delete_faces(tip, names)
        except ValueError as exc:
            raise Cannot(str(exc))
        return feature

    def _faces_of_move(self, step, shape):
        if step.get("faces"):
            return faces.find(step["faces"], self.traces, shape)
        found = []
        for i, face in enumerate(shape.Faces, start=1):
            box = face.optimalBoundingBox(False, False)
            if all(self._within(box, axis, ends) for axis, ends in step["between"].items()):
                found.append("Face%d" % i)
        if not found:
            raise Cannot(tr("no face of the part lies wholly within those bounds."))
        return found

    def _within(self, box, axis, ends):
        low, high = (getattr(box, k) for k in AXES[axis])
        return (ends[0] is None or low > values.number(ends[0]) - 1e-5) and (ends[1] is None or high < values.number(ends[1]) + 1e-5)

    def _move(self, step):
        from .. import move, move_face, replace_face

        tip = self._tip()
        names = self._faces_of_move(step, tip.Shape)
        if step.get("by") is not None:
            options = {"faces": (tip, names), "move_type": "free", "expressions": {}}
            for key, num in zip(("dx", "dy", "dz"), step["by"]):
                options[key] = values.number(num)
                if self.formula(num):
                    options["expressions"][key] = self.formula(num)
            try:
                return move_face.build(options, name=step["id"])
            except move.MoveError as exc:
                raise Cannot(str(exc))
        target = step["to"]
        if target.get("on") == "surface":
            raise Cannot(tr("move to a surface: {reason}", reason=BETWEEN))
        ref, _way = self._plane(step, target)
        try:
            return replace_face.build({"faces": (tip, names), "target": ref, "tangent_chain": False}, name=step["id"])
        except replace_face.ReplaceFaceError as exc:
            raise Cannot(str(exc))
