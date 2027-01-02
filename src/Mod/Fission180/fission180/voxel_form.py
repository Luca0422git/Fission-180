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

import os
import tempfile

import FreeCAD as App
import Part

from . import bodies, form, form_cage, os_files, shape_id, voxel_solid, warn
from .ai import geometry_facts
from .voxel_core import VoxelError
from .i18n import tr, trn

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
        for name, words in (("Original", "The part the form is cut to"), ("Kept", "What is part of the body in any case")):  # no-tr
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
                raise VoxelError(tr("There is no form before it."))
            # (kept for the same three shapes: another material, or an edit of the design elsewhere, cuts nothing anew. 10 s for a form
            # of 250 faces, with the window waiting)
            kept = geometry_facts.shape_facts(base.Shape)
            key = ("cut to", *(None if one.isNull() else shape_id.of(one) for one in (obj.Original, obj.Kept)))  # no-tr
            ahead = self.__dict__.pop("ahead", None)
            if key not in kept:
                kept[key] = ahead if ahead is not None else cut(bodies.baked(base.Shape), obj.Original, obj.Kept)
            obj.Shape = kept[key]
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
        raise VoxelError(tr("The form is no solid any more: edit it and pull the faces apart where it crosses itself."))
    volumes = list(kept.Solids) if kept is not None and not kept.isNull() else []
    out = voxel_solid.cut(clay, original, volumes, 1000)
    solids = voxel_solid._biggest_first(out)
    if len(solids) > 1 and sum(s.Volume for s in solids[1:]) > LOST * solids[0].Volume:
        raise VoxelError(trn(
            "The form comes apart in {n} piece where it is cut to the original: pull it together again.",
            "The form comes apart in {n} pieces where it is cut to the original: pull it together again.",
            len(solids),
        ))
    if not solids[0].isValid():
        raise VoxelError(tr("The form could not be cut to the original cleanly: move the last point a little."))
    return solids[0]


def parts(got):
    """What make() needs of a voxel_solid.Form: {"cage": text, "original": shape, "kept": shape}."""
    kept = Part.Compound(got.volumes) if got.volumes else Part.Shape()
    return {"cage": got.cage.to_text(), "original": got.original, "kept": kept}


def cut_apart(cage, original, kept, place, progress=None):
    """For another program (own_process): what make() cuts, given job(); the part as bytes. (The shapes come as they are and are
    turned there: a turned one that is written and read is another in its 14th digit.)"""
    row = {"cage": cage, "original": from_bytes(original), "kept": from_bytes(kept) if kept else Part.Shape()}
    cage, original, kept = _placed(row, App.Placement(App.Vector(*place[0]), App.Rotation(*place[1])))
    made = form.shaped(form_cage.Cage.from_text(cage.to_text()))[0].shape
    return as_bytes(cut(bodies.baked(made), original, kept))


def job(row, container=None):
    """What cut_apart() is given for make(row, container)."""
    place, kept = _place_of(container), row["kept"]
    return row["cage"], as_bytes(row["original"]), None if kept.isNull() else as_bytes(kept), (tuple(place.Base), tuple(place.Rotation.Q))


def as_bytes(shape):
    """The shape to its last digit (FreeCAD's text of one drops some)."""
    def write(path):
        shape.exportBinary(path)
        with open(path, "rb") as handle:
            return handle.read()

    return _through_a_file(write)


def from_bytes(data):
    def read(path):
        with open(path, "wb") as handle:
            handle.write(data)
        shape.importBinary(path)
        return shape

    shape = Part.Shape()
    return _through_a_file(read)


def _through_a_file(work):
    folder = tempfile.mkdtemp(prefix="fission180_shape_")
    try:
        return work(os.path.join(folder, "shape.bin"))
    finally:
        os_files.drop_folder(folder)


def _place_of(container):
    return container.getGlobalPlacement() if container is not None else App.Placement()


def _placed(row, place):
    """(the cage, the original, the kept bodies) in the axes of a component that stands at `place`."""
    cage = form_cage.Cage.from_text(row["cage"])
    if not place.isIdentity():
        back = place.inverse()
        cage = cage.copy([tuple(back.multVec(App.Vector(*p))) for p in cage.points.tolist()])
    return cage, _into(row["original"], place), Part.Shape() if row["kept"].isNull() else _into(row["kept"], place)


def make(doc, label, got, container=None, ahead=None):
    """The new body, inside the caller's undo step. got: a voxel_solid.Form, or its parts(). container: the component it
    goes into. ahead: the part, when cut_apart() has cut it already. Raises VoxelError where the two steps give no solid
    (the caller's undo step takes them away again)."""
    cage, original, kept = _placed(got if isinstance(got, dict) else parts(got), _place_of(container))
    lead = form.make(doc, [(label, None, cage)], container)[0]
    body = bodies.body_of(lead)
    step = bodies.insert_after_tip(body, TYPE, "FormCut")
    CutStep(step).ahead = ahead
    step.Label = "Cut to the Original"
    step.Original = original
    if not kept.isNull():
        step.Kept = kept
    if App.GuiUp:
        try:
            from .bodies_gui import StepViewProvider

            StepViewProvider(step.ViewObject)
        except Exception as exc:
            warn("cut to the original: %s" % exc)
    doc.recompute()
    if not step.isValid() or len(body.Shape.Solids) != 1:
        raise VoxelError(tr("The form could not be made a body: {problem}", problem=step.getStatusString()))
    return body


def _into(shape, place):
    shape = bodies.baked(shape)
    if not place.isIdentity():
        shape.transformShape(place.inverse().toMatrix(), True)
    return shape
