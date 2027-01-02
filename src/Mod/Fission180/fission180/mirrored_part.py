# SPDX-License-Identifier: LGPL-2.1-or-later
"""The other hand of a part, as a step of its body: what a mirrored component ("Bracket (Mirror)")
becomes when it is pasted into another design (design_paste.py). No Qt.

In its own design a mirrored component repeats the original's solids across the mirror plane of its
pattern step. In another design there is no original, so the copy gets the original's features, which
can be edited there, and this last step turns the solid over. Saved documents store the class path
"fission180.mirrored_part.MirroredPart": keep the name and the properties.
"""

import FreeCAD as App

from . import bodies, warn
from .i18n import tr

TYPE = "PartDesign::FeaturePython"
KIND = "MirroredPart"


def shape_across(shape, base, normal):
    """`shape` mirrored across a plane, with its own names for the faces."""
    out = bodies.baked(shape).mirror(App.Vector(base), App.Vector(normal))
    from . import scale

    scale._keep_names(shape, out)
    return out


class MirroredPart:
    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        for name, text in (("Base", "A point of the mirror plane"), ("Normal", "Its direction")):  # no-tr
            if "Mirror" + name not in obj.PropertiesList:
                obj.addProperty("App::PropertyVector", "Mirror" + name, "Mirror", text)
        if "MirrorMove" not in obj.PropertiesList:
            obj.addProperty(
                "App::PropertyPlacement", "MirrorMove", "Mirror", "A linked copy: moved, not mirrored"
            )
        bodies.mark(obj, KIND)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        base = obj.BaseFeature
        if base is None or base.Shape.isNull():
            raise ValueError(tr("There is nothing to mirror before this step."))
        if obj.MirrorNormal.Length < 1e-9:  # a linked copy: its original is mirrored already
            out = bodies.baked(base.Shape)
            out.transformShape(obj.MirrorMove.toMatrix(), True)
            obj.Shape = out
            return
        obj.Shape = shape_across(base.Shape, obj.MirrorBase, obj.MirrorNormal)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _reflection(base, normal):
    """The matrix that mirrors the design across a plane."""
    out = App.Matrix()
    n = App.Vector(normal).normalize()
    for r in range(3):
        for c in range(3):
            value = (1.0 if r == c else 0.0) - 2.0 * n[r] * n[c]
            setattr(out, "A%d%d" % (r + 1, c + 1), value)
    out.move(n * (2.0 * App.Vector(base).dot(n)))
    return out


def turn_over(component, base, normal):
    """Every body in `component` (computed) mirrored across one plane of the design. A linked copy
    inside shows its original's mirrored solid already, so it only moves to where the plane puts
    it. Not recomputed."""
    from . import components, instances

    mirror = _reflection(base, normal)
    todo = []
    for body in components.bodies_in(component.Document, component, recursive=True):
        if not bodies.has_solid(body):
            continue
        carried = instances.carried(body)
        move = None
        if carried is not None:
            here = body.getGlobalPlacement().toMatrix()
            wanted = mirror.multiply(carried).multiply(mirror).multiply(carried.inverse())
            move = App.Placement(here.inverse().multiply(wanted).multiply(here))
        todo.append((body, move))
    for body, move in todo:
        step = add(body, base, normal)
        if move is not None:
            step.MirrorNormal = App.Vector()
            step.MirrorMove = move
            bodies.hide_from_timeline(step)


def add(body, base, normal):
    """The step at the end of `body`: mirrored across a plane given in the design's coordinates.
    Not recomputed."""
    tip = body.Tip
    obj = body.newObject(TYPE, "Mirror")
    MirroredPart(obj)
    obj.BaseFeature = tip
    body.Tip = obj
    back = body.getGlobalPlacement().inverse()
    obj.MirrorBase = back.multVec(App.Vector(base))
    obj.MirrorNormal = back.Rotation.multVec(App.Vector(normal)).normalize()
    if App.GuiUp:
        try:
            from .mirror_ui import attach_mirrored_part

            attach_mirrored_part(obj)
        except Exception as exc:
            warn("mirrored part: %s" % exc)
    return obj
