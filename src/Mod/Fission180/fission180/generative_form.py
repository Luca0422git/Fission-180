# SPDX-License-Identifier: LGPL-2.1-or-later
"""An outcome of Generative Design as an editable form (no Qt): what grew between the kept bodies becomes a cage to push and pull
(the FORM workspace's own step), and a second step puts the kept bodies' exact faces on it and frees the avoided bodies and
the bolts' holes again, however the form is pulled.

The form is laid over the grown part only, with short roots inside the kept bodies: a cage over the whole outcome would have
to follow their sharp corners and holes, which a smooth form cannot, and would lie almost on their faces, where no
exact cut is possible."""

import numpy as np
import Part

from . import bodies, form, form_cage, generative_core as core, warn
from . import shape_study_body, voxel_body_core, voxelize_core
from .voxel_core import VoxelError

TYPE = "PartDesign::FeaturePython"
KIND = "GeneratedKeep"  # Fission180Type of the second step
CUBES = 45000  # about so many in the outcome's box
ROOTS = 3  # cubes: how deep the form reaches into the kept bodies
FACES = (260, 420, 160, 700, 1100)  # of the cage to begin with, the next one where the one before folds
CRUMB = 30  # cubes: a grown piece smaller than this is left out


class KeepStep:
    """Saved in files as "fission180.generative_form.KeepStep": keep the name and its properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        for name, words in (("Kept", "The bodies that are kept, exactly"), ("Free", "What stays free")):
            if name not in obj.PropertiesList:
                obj.addProperty("Part::PropertyPartShape", name, "Generative Design", words, 4)
        bodies.mark(obj, KIND)

    def onDocumentRestored(self, obj):
        try:
            self.ensure_properties(obj)
        except Exception as exc:
            warn("kept bodies %s: %s" % (obj.Label, exc))

    def execute(self, obj):
        base = getattr(obj, "BaseFeature", None)
        try:
            if base is None or base.Shape.isNull():
                raise core.GenerativeError("There is no form before it.")
            obj.Shape = joined(bodies.baked(base.Shape), obj.Kept, obj.Free)
        except Exception:
            bodies.pass_through(obj)
            raise

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def joined(shape, kept, free):
    """The form with the kept bodies in it and the free places out of it, as one solid."""
    if not shape.Solids:
        raise core.GenerativeError("The form is no solid any more: edit it and smooth out where it crosses itself.")
    out = shape.fuse(list(kept.Solids))
    if free is not None and not free.isNull() and free.Solids:
        out = out.cut(list(free.Solids))
    solids = [s for s in out.Solids if s.Volume > 1e-6]
    if not solids or not out.isValid():
        raise core.GenerativeError("The form and the kept bodies could not be joined: move the form a little where it only touches them.")
    if len(solids) > 1:
        largest = max(solids, key=lambda s: s.Volume)
        rest = sum(s.Volume for s in solids) - largest.Volume
        if rest > 0.02 * largest.Volume:
            raise core.GenerativeError("The form no longer joins the kept bodies: pull it back to them.")
        return largest
    return solids[0]


def _dilated(cubes, count, corners=False):
    from scipy import ndimage

    near = ndimage.generate_binary_structure(3, 3 if corners else 1)
    return ndimage.binary_dilation(cubes, near, iterations=count)


def grown(points, triangles, keep):
    """(points, triangles) of what grew between the kept bodies, with its roots in them. keep: [(points, triangles)]."""
    from scipy import ndimage

    size = np.ptp(points, axis=0)
    step = max((float(np.prod(np.maximum(size, 1e-3))) / CUBES) ** (1 / 3), float(size.max()) / 160.0)
    grid, part = voxelize_core.voxelize(points, triangles, step, pad=3)
    held = np.zeros(grid.shape)
    for p, t in keep:
        held = np.maximum(held, voxelize_core.fill(grid, p, t))
    part, held = part >= 0.5, held >= 0.5
    new = part & ~held
    pieces, count = ndimage.label(new)
    if count:
        many = np.bincount(pieces.ravel())
        new &= many[pieces] >= CRUMB
    if not new.any():
        raise core.GenerativeError("Nothing grew between the kept bodies, so there is nothing to make a form of. Make a solid body of it.")
    inside = held & ~_dilated(~(part | held), 1, True)  # (not the kept bodies' outermost cubes: the form never lies on their faces)
    roots = inside & _dilated(new, ROOTS)
    p, t, _facts = voxel_body_core.body(grid, (new | roots).astype(float), (points, triangles), faces=20000)
    return p, t


def cage_over(points, triangles, counts=FACES):
    """(Cage, form_wrap.Distance) laid over a mesh, as near as its size asks. Over a thin arm the cage's faces can end up
    folded through each other: then it is laid with another number of faces, the nearest sound one is taken."""
    from . import form_check, form_wrap

    size = float(np.ptp(np.asarray(points), axis=0).max())
    scan, best = form_wrap.Scan(points, triangles), None
    for count in counts:
        try:
            cage, off = form_wrap.wrap(None, None, faces=count, tolerance=size / 150.0, scan=scan)
        except form_cage.FormError as exc:
            warn("a form of %d faces: %s" % (count, exc))
            continue
        if form_check.note(cage):
            continue
        if best is None or off.largest < best[1].largest:
            best = cage, off
        if off.largest < size / 50.0:
            break
    if best is None:
        raise form_cage.FormError("its arms are too thin for one.")
    return best


def make(doc, shape, obj, like=None):
    """The outcome `obj` as a form with the kept bodies on it: the new body (the caller has the undo step)."""
    from . import generative as gen

    row = gen.row_of(obj)
    study = getattr(obj, gen.STUDY_LINK, None)
    if study is None or row is None or row["stale"]:
        raise core.GenerativeError("%s is out of date: the study or a body was changed since. Generate again, or make a solid body of it." % obj.Label)
    space = gen.Space(study)
    mesh = gen.mesh_of(obj)
    step = float(max(np.ptp(mesh[0], axis=0))) / 200.0
    try:
        points, triangles = grown(mesh[0], mesh[1], [gen._tessellated(s, step) for s in space.keep])
        cage, off = cage_over(points, triangles)
    except (VoxelError, form_cage.FormError) as exc:
        raise core.GenerativeError("No form could be laid over %s: %s Make a solid body of it." % (obj.Label, exc))
    container = shape_study_body._container(like)
    place = container.getGlobalPlacement() if container is not None else None
    if place is not None and not place.isIdentity():
        import FreeCAD as App

        back = place.inverse()
        cage = cage.copy([tuple(back.multVec(App.Vector(*p))) for p in cage.points])
    from . import insert

    label = insert._unique_label(doc, "Design from %s" % obj.Label, set())
    lead = form.make(doc, [(label, None, cage)], container)[0]
    body = bodies.body_of(lead)
    held = bodies.insert_after_tip(body, TYPE, "KeptBodies")
    KeepStep(held)
    held.Label = "Kept Bodies"
    held.Kept = shape_study_body._into(Part.Compound(space.keep), container)
    held.Free = shape_study_body._into(Part.Compound(space.taken), container) if space.taken else Part.Shape()
    _view(held)
    doc.recompute()
    if not body.Shape.Solids or not held.isValid():
        words = held.getStatusString() if hasattr(held, "getStatusString") else ""
        raise core.GenerativeError("The form of %s could not be joined to the kept bodies%s. Make a solid body of it." % (obj.Label, ": " + words if words not in ("", "Valid") else ""))
    return body


def _view(step):
    import FreeCAD as App

    if App.GuiUp:
        try:
            from .bodies_gui import StepViewProvider

            StepViewProvider(step.ViewObject)
        except Exception as exc:
            warn("kept bodies: %s" % exc)
