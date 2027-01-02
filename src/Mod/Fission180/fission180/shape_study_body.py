# SPDX-License-Identifier: LGPL-2.1-or-later
"""A shape that was worked out put into the design: one step of the timeline, one Undo (Shape Optimization's Create Body;
Generative Design uses body_from too). No Qt.

- "solid": a body with one step that holds the shape. Everything goes on it: holes, fillets, export to STL, 3MF, STEP.
- "mesh": the fine smooth surface as a mesh body, for a printer.

The original body is hidden, never changed. With a solid comes the Static Stress study that checked it, to open and look at."""

from . import bodies, components, insert, log, transactions, warn
from . import shape_setup, shape_study, shape_study_check
from . import shape_study_core as score
from . import simulation as sim
from . import simulation_core as core
from .i18n import tr

SimulationError = core.SimulationError
TYPE = "ShapeOptimized"  # Fission180Type of the step
KINDS = ("solid", "mesh")
# (behind the name of the new body, which the design keeps)
NOT_FINISHED = {score.TOO_WEAK: " (too weak)", score.MOVES: " (moves too far)", score.NOT_KNOWN: " (not checked)", score.POOR: " (poor shape)",  # no-tr
                score.NOT_ASKED: " (not as asked)"}  # no-tr
STUDY_LINK = "Fission180ShapeStudy"  # on the step: the study it came from
SAFETY_PROP = "Fission180ShapeSafety"  # on the step: the safety factor it was made for


def _container(body):
    try:
        return body.getParentGeoFeatureGroup() if body is not None else None
    except Exception:
        return None


def _into(shape, container):
    """The shape (design coordinates) as its container has it."""
    shape = bodies.baked(shape)
    place = container.getGlobalPlacement() if container is not None else None
    if place is not None and not place.isIdentity():
        shape.transformShape(place.inverse().toMatrix(), True)
    return shape


def body_from(doc, shape, label, like=None, kind="solid", study=None, step=TYPE, mesh=None):
    """A new body of the design made of `shape` (design coordinates), inside the caller's undo step. like: a body whose
    component, material and look it takes; mesh: (points, triangles) for kind "mesh"; step: the Fission180Type of its step."""
    container = _container(like)
    if kind == "mesh":
        return _mesh_body(doc, mesh, label, container)
    taken = set()
    body = components.new_body_in(doc, container, insert._unique_label(doc, label, taken))
    base = doc.addObject("Part::Feature", "OptimizedShape")
    base.Label = body.Label + " (shape)"
    _hide(base)
    bodies.hide_from_timeline(base)  # (the body's step stands for it)
    base.Shape = _into(shape, container)
    if container is not None:
        container.addObject(base)
    body.BaseFeature = base
    tip = body.Tip or next((o for o in body.Group if o.TypeId == "PartDesign::FeatureBase"), None)
    if tip is not None:
        bodies.mark(tip, step)
        tip.Label = insert._unique_label(doc, label, taken)
        if study is not None:
            bodies.add_prop(tip, "App::PropertyLinkHidden", STUDY_LINK, "Fission180")
            setattr(tip, STUDY_LINK, study)
    if like is not None:
        try:
            from . import appearance

            body.ShapeMaterial = like.ShapeMaterial  # (paints it as the material's card says, often black: the look comes after)
            appearance.copy_body_appearance(like, body, in_place=True)
        except Exception as exc:
            log("shape body: material: %s" % exc)
    doc.recompute()
    return body


def targets_of(study):
    """(lower, upper) safety factor targets of a Static Stress study's results: for the check of an optimized body what it was made
    for (kept on its step: the Shape Optimization study may ask for something else by now, or be gone), so the two never say
    different things of one number; None otherwise (the usual targets)."""
    try:
        for body in sim.study_bodies(study):
            for step in getattr(body, "Group", ()):
                wanted = float(getattr(step, SAFETY_PROP, 0.0) or 0.0)
                if wanted > 0:
                    return wanted, max(2.0 * wanted, 6.0)
    except Exception as exc:
        warn("safety factor targets: %s" % exc)
    return None


def _hide(obj):
    try:
        if obj.ViewObject is not None:
            obj.ViewObject.Visibility = False
    except Exception:
        pass


def _mesh_body(doc, mesh, label, container):
    import Mesh
    import numpy as np

    if mesh is None:
        raise SimulationError(tr("There is no surface to make a mesh of."))
    points, triangles = np.asarray(mesh[0], float), np.asarray(mesh[1], int)
    made = Mesh.Mesh(points[triangles].reshape(-1, 3).tolist())
    place = container.getGlobalPlacement() if container is not None else None
    if place is not None and not place.isIdentity():
        made.transform(place.inverse().toMatrix())
    return insert.make_mesh_body(doc, made, "", label=insert._unique_label(doc, label, set()), component=container)


def create(study, kind="solid", check=True):
    """`put` as one undo step."""
    made = transactions.step(study.Document, tr("Create Optimized Body"), put, study, kind, check)
    log("%s: %s made" % (study.Label, made[0].Label))
    return made


def put(study, kind="solid", check=True):
    """What the last solve found as a body, inside the caller's undo step: (body, the study of its check or None). check:
    with a solid, also the Static Stress study (made and set up; the caller solves it)."""
    solid = shape_study.solid_of(study)
    if kind not in KINDS:
        raise SimulationError("A body is one of solid, mesh.")  # no-tr
    if solid is None:
        raise SimulationError(tr("Solve the study first: there is no new shape yet."))
    doc = study.Document
    original = doc.getObject(shape_study.found(study).get("body") or "")
    original = original if original is not None and bodies.is_body(original) else None
    # (a body stays in the design long after the result card is gone: its name says when the check did not find it good)
    done = shape_study.found(study)
    state = done["state"]
    name = "%s, optimized%s" % (original.Label if original is not None else study.Label, NOT_FINISHED.get(score.outcome(done), ""))

    mesh = shape_study.mesh_of(study) if kind == "mesh" else None
    body = body_from(doc, solid, name, original, kind, study, mesh=mesh)
    if kind == "solid" and body.Tip is not None:
        bodies.add_prop(body.Tip, "App::PropertyFloat", SAFETY_PROP, "Fission180")
        setattr(body.Tip, SAFETY_PROP, float(done["wanted"]))
    checked = None
    if kind == "solid" and check and original is not None:
        setup = shape_setup.setup_of(study, [original])
        size = float((shape_study.found(study).get("new") or {}).get("element") or 0.0)  # (the mesh its numbers come from)
        there = {s.Name for s in sim.studies(doc)}
        try:
            checked, _notes = shape_study_check.make_study(doc, body, setup, "Check of %s" % body.Label, element_size=size)  # no-tr (a name that the design keeps)
        except SimulationError as exc:
            if state != score.UNKNOWN:
                raise
            for half in [s for s in sim.studies(doc) if s.Name not in there]:
                sim.delete_study(half)
            warn("%s has no check: %s" % (body.Label, exc))  # (the name and the study say so already)
    if original is not None:
        from . import body_visibility

        body_visibility.show_body(original, False)
    return body, checked
