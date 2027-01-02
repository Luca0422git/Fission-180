# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shapes of a Partdown part that are bent round a cylinder: Fission's Emboss (no Qt)."""

import FreeCAD as App

from . import faces, values
from .build_rounds import Rounds
from .making import Cannot
from ..i18n import tr


class Wraps(Rounds):
    def _wrapped(self, step):
        """A sketch rolled onto a cylinder, raised or sunk by its height or depth."""
        from .. import emboss, emboss_core

        for word in ("down", "both", "from", "to", "draft", "upright", "outside"):
            if step.get(word):
                raise Cannot(tr("wrap: together with {option}: the language does not know that.", option=word))
        size = step.get("height", step.get("depth"))
        if size is None:
            raise Cannot(tr("wrap: needs a height or depth, measured from the round face."))
        sketch, profile = self._profile(step)
        tip = self._tip()
        names = faces.find(step["wrap"], self.traces, tip.Shape)
        kinds = {type(tip.Shape.getElement(n).Surface).__name__ for n in names}
        if kinds != {"Cylinder"}:
            raise Cannot(tr("wrap: round another face than a cylinder is not converted: on a cone, a ball or a ring the file does "
                         "not say exactly enough where a shape of the sketch lies on the face."))  # fmt: skip
        self._through_axis(sketch, tip.Shape.getElement(names[0]).Surface)
        options = dict(emboss_core.default_options(), depth=values.number(size), from_axis=True, tangent_chain=False,
                       effect="deboss" if step["op"] == "cut" else "emboss")  # fmt: skip
        try:
            targets = [tip.Shape.getElement(n) for n in names]
            emboss.build(tip.Shape, profile, targets, options, self.body)
            return emboss.make(self.body, tip, profile, names, options, step["id"], {"depth": self.formula(size) or ""})
        except emboss.EmbossError as exc:
            raise Cannot(str(exc))

    @staticmethod
    def _through_axis(sketch, surface):
        way = sketch.Placement.Rotation.multVec(App.Vector(0, 0, 1))
        beside = (surface.Center - sketch.Placement.Base).dot(way)
        if abs(way.dot(surface.Axis)) > 1e-7 or abs(beside) > 1e-5:
            raise Cannot(tr("wrap: the sketch has to lie on a plane through the axis of the round face."))

    def trace_again(self, step, obj):
        if not step.get("wrap"):
            return super().trace_again(step, obj)
        before, size = obj.BaseFeature.Shape, float(obj.Depth.Value)
        round_ = [before.getElement(sub.lstrip("?")).Surface for _o, subs in obj.Faces for sub in subs][0]
        news = [f for f in obj.Shape.Faces if not faces.lies_on(f, before.Faces)]
        end = [f for f in news if _shifted(f, round_, size)]
        rest = [f for f in news if not any(f.isSame(e) for e in end)]
        cut = step["op"] == "cut"
        return faces.Trace(parts={"floor" if cut else "end": end, "walls" if cut else "sides": rest})


def _shifted(face, surface, size):
    """The face lies all over at this distance from the cylinder."""
    points = [face.valueAt(*uv) for uv in _all_over(face)] + [v.Point for v in face.Vertexes]
    away = [abs((p - surface.Center).cross(surface.Axis).Length - surface.Radius) for p in points]
    return max(abs(d - size) for d in away) < 1e-4


def _all_over(face):
    u0, u1, v0, v1 = face.ParameterRange
    return [(u0 + (u1 - u0) * i / 3.0, v0 + (v1 - v0) * j / 3.0) for i in (1, 2) for j in (1, 2)]
