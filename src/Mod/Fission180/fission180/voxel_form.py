# SPDX-License-Identifier: LGPL-2.1-or-later
"""A body of Shape Optimization or Generative Design as an editable form in the design (no Qt): two steps of one body.

The first is the FORM workspace's own step (form.py): the smooth free shape, a cage to push and pull with Edit Form. It goes
on a little past the original part. The second, "Cut to the Original", cuts it to the original's true faces and puts the kept
volumes in, again whenever the form was edited: a bolt hole stays round and in its place however the form is pulled.

    made = voxel_solid.solid(grid, density, shape, keep=keep, volume=volume)   # (design coordinates)
    got = voxel_solid.form(made)                                               # VoxelError: no sound form; the solid is there
    with transactions.undo_step(doc, "Create Form"):
        body = voxel_form.make(doc, "Bracket, form", got)                      # container=: the component it goes into

`parts(got)` and `make(doc, label, parts)` are for a form worked out in another process: parts is a dict of text and shapes.
Test: headless/voxel_form_check.py."""

import FreeCAD as App
import Part

from . import bodies, form, form_cage, voxel_solid, warn
from .voxel_core import VoxelError

TYPE = "PartDesign::FeaturePython"
KIND = "FormCut"  # its Fission180Type
LOST = 0.01  # more than this part of the body cut loose: it is said, not dropped


class CutStep:
    """Saved in files as "fission180.voxel_form.CutStep": keep the name and its properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        for name, words in (("Original", "The part the form is cut to"), ("Kept", "What is part of the body in any case")):
            if name not in obj.PropertiesList:
                obj.addProperty("Part::PropertyPartShape", name, "Form", words, 4)
        bodies.mark(obj, KIND)

    def onDocumentRestored(self, obj):
        try:
            self.ensure_properties(obj)
        except Exception as exc:
            warn("cut to the original %s: %s" % (obj.Label, exc))

    def execute(self, obj):
        if getattr(obj, "Suppressed", False):
            return
        base = getattr(obj, "BaseFeature", None)
        try:
            if base is None or base.Shape.isNull():
                raise VoxelError("There is no form before it.")
            obj.Shape = cut(bodies.baked(base.Shape), obj.Original, obj.Kept)
        except Exception:
            bodies.pass_through(obj)
            raise

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def cut(clay, original, kept=None):
    """The part from the form's body: one solid, or a VoxelError that says what to do."""
    if not clay.Solids:
        raise VoxelError("The form is no solid any more: edit it and pull the faces apart where it crosses itself.")
    volumes = list(kept.Solids) if kept is not None and not kept.isNull() else []
    out = voxel_solid.cut(clay, original, volumes, 1000)
    solids = sorted(out.Solids, key=lambda s: -s.Volume)
    loose = sum(s.Volume for s in solids[1:])
    if loose > LOST * solids[0].Volume:
        raise VoxelError("The form comes apart in %d pieces where it is cut to the original: pull it together again." % len(solids))
    if not solids[0].isValid():
        raise VoxelError("The form could not be cut to the original cleanly: move the last point a little.")
    return solids[0]


def parts(got):
    """What make() needs of a voxel_solid.Form: {"cage": text, "original": shape, "kept": shape}."""
    kept = Part.Compound(got.volumes) if got.volumes else Part.Shape()
    return {"cage": got.cage.to_text(), "original": got.original, "kept": kept}


def make(doc, label, got, container=None):
    """The new body, inside the caller's undo step. got: a voxel_solid.Form, or its parts(). container: the component it
    goes into. Raises VoxelError where the two steps give no solid (the caller's undo step takes them away again)."""
    row = got if isinstance(got, dict) else parts(got)
    cage = form_cage.Cage.from_text(row["cage"])
    place = container.getGlobalPlacement() if container is not None else App.Placement()
    if not place.isIdentity():
        back = place.inverse()
        cage = cage.copy([tuple(back.multVec(App.Vector(*p))) for p in cage.points.tolist()])
    lead = form.make(doc, [(label, None, cage)], container)[0]
    body = bodies.body_of(lead)
    step = bodies.insert_after_tip(body, TYPE, "FormCut")
    CutStep(step)
    step.Label = "Cut to the Original"
    step.Original = _into(row["original"], place)
    if not row["kept"].isNull():
        step.Kept = _into(row["kept"], place)
    if App.GuiUp:
        try:
            from .bodies_gui import StepViewProvider

            StepViewProvider(step.ViewObject)
        except Exception as exc:
            warn("cut to the original: %s" % exc)
    doc.recompute()
    if not step.isValid() or len(body.Shape.Solids) != 1:
        raise VoxelError("The form could not be made a body: %s" % step.getStatusString())
    return body


def _into(shape, place):
    shape = bodies.baked(shape)
    if not place.isIdentity():
        shape.transformShape(place.inverse().toMatrix(), True)
    return shape
