# SPDX-License-Identifier: LGPL-2.1-or-later
"""The action of the AI tool `lattice` (fission180/ai/catalog/lattice_tools.py): the step Volumetric
Lattice's dialog makes (fission180/lattice.py), one undo step, taken back when it cannot be done."""

import time

from .. import bridge_core
from ..catalog.lattice_tools import SHAPES
from ..executor import UserError, summary
from . import action
from .mesh_actions import _facts, _facts_words, _mesh, _num, _thousands, _took

GRADINGS = {
    "none": "Even",
    "along": "Along a Direction",
    "from_skin": "From the Skin Inward",
    "between_faces": "Between Faces",
}

SKINS = {"all_faces": "All Faces", "open_faces": "With Open Faces", "none": "None"}


def _body(ctx, ident):
    """The body to fill: the named one, or the only solid or mesh body of the design."""
    from ... import bodies

    mesh = _mesh()
    doc = ctx.need_doc()
    if ident:
        found = ctx.resolve(ident, "body")
        if mesh.is_mesh(found):
            from .mesh_actions import mesh_body

            return mesh_body(ctx, ident)
        body = ctx.body_of(ident)
    else:
        all_ = bodies.solid_bodies(doc) + [
            m for m in mesh.mesh_bodies(doc) if mesh.kind(m) != mesh.LINKED_COPY]
        if len(all_) != 1:
            raise UserError(
                "This design has %d bodies: say which with body." % len(all_)
                if all_ else "This design has no body to fill yet.")
        body = all_[0]
    if not mesh.is_mesh(body) and not bodies.has_solid(body):
        raise UserError("Not done: %s has no solid to fill (an empty or surface body)." % body.Label)
    return body


def _step(ctx, ident):
    """The lattice step a call names: the step, or the body that ends with it."""
    from ... import lattice

    mesh = _mesh()
    found = ctx.resolve(ident, "lattice")
    if mesh.is_mesh(found):
        if mesh.kind(found) == lattice.KIND:
            return found
        for step in mesh.history(found):
            if mesh.kind(step) == lattice.KIND:
                return step
    raise UserError("%r is not a Volumetric Lattice (list its id with get_timeline)." % ident)


def _faces(body, spec, what):
    from ..ops import selectors

    if _mesh().is_mesh(body):
        raise UserError(
            "Not done: %s are picked on a solid body; %s is a mesh body." % (what, body.Label))
    try:
        names, _note = selectors.select_in_design(
            body.Shape, spec, "faces", body.getGlobalPlacement().multiply(body.Shape.Placement.inverse()))
    except (selectors.SelectionError, KeyError, ValueError) as exc:
        raise UserError("The %s selector does not fit %s: %s." % (what, body.Label, exc))
    if not names:
        raise UserError("The %s selector picked nothing on %s." % (what, body.Label))
    return [(body, list(names))]


def _near(body, at):
    """A point of the design, in the body's component."""
    import FreeCAD as App

    return _mesh().container_placement(body).inverse().multVec(App.Vector(*at))


def _values(args, body, step):
    """{property: value} that a call sets."""
    from ... import lattice

    values = {}

    def put(key, prop, scale=1.0):
        if key in args:
            values[prop] = float(args[key]) * scale

    if "cell_shape" in args:
        values["CellShape"] = SHAPES[args["cell_shape"]]
    if "fill" in args:
        values["Fill"] = lattice.HOLLOW if args["fill"] == "hollow" else lattice.WHOLE
    if "cell_size" in args:
        values["CellSizing"], values["CellSize"] = lattice.SIZINGS[0], float(args["cell_size"])
    if "cell_sizes" in args:
        values["CellSizing"] = lattice.SIZINGS[1]
        for axis, size in zip("XYZ", args["cell_sizes"]):
            values["CellSize" + axis] = float(size)
    for key, by, prop in (("solidity", "Solidity", "Solidity"), ("thickness", "Thickness", "Thickness")):
        if key in args:
            values["DensityBy"], values[prop] = by, float(args[key])
    put("skin", "Skin")
    put("blend", "Blend")
    drain = args.get("drain")
    if drain is not None:
        values["Drain"] = drain.get("diameter") != 0
        if drain.get("diameter"):
            values["DrainDiameter"] = float(drain["diameter"])
        if "faces" in drain:
            values["DrainFaces"] = _faces(body, drain["faces"], "drain's faces")
        if "at" in drain:
            values["DrainNear"] = [_near(body, drain["at"])]
        elif "faces" in drain:
            values["DrainNear"] = []
    for key, prop in (("move", "Move"), ("turn", "Turn")):
        for axis, value in zip("XYZ", args.get(key) or ()):
            values[prop + axis] = float(value)
    if "refinement" in args:
        values["Refinement"] = args["refinement"].capitalize()
    grade = args.get("grade") or {}
    if grade:
        values["Grading"] = GRADINGS[grade["kind"]]
        if "to_solidity" in grade:
            values["EndSolidity"] = float(grade["to_solidity"])
        if "to_thickness" in grade:
            values["EndThickness"] = float(grade["to_thickness"])
        if "axis" in grade:
            values["GradeDirection"] = grade["axis"].upper()
        if "within" in grade:
            values["GradeLength"] = float(grade["within"])
        for key, prop in (("start", "StartFaces"), ("end", "EndFaces")):
            if key in grade:
                values[prop] = _faces(body, grade[key], "grade's faces")
    if "open_faces" in args:
        values["SkinOn"], values["OpenFaces"] = lattice.OPEN, _faces(body, args["open_faces"], "open_faces")
    if "skin_on" in args:
        values["SkinOn"] = SKINS[args["skin_on"]]
    elif args.get("skin") == 0:
        values["SkinOn"] = lattice.BARE
    elif "skin" in args and "open_faces" not in args and step is not None and step.SkinOn == lattice.BARE:
        values["SkinOn"] = lattice.CLOSED
    if values.get("Skin") == 0:
        del values["Skin"]
    return values


# where a call gives a number -> the step's size (a parameter's name given there drives it from then on)
PROPERTIES = {
    "cell_size": "CellSize", "cell_sizes[0]": "CellSizeX", "cell_sizes[1]": "CellSizeY",
    "cell_sizes[2]": "CellSizeZ", "solidity": "Solidity", "thickness": "Thickness", "skin": "Skin",
    "blend": "Blend", "drain.diameter": "DrainDiameter",
    "grade.to_solidity": "EndSolidity", "grade.to_thickness": "EndThickness",
    "grade.within": "GradeLength", "move[0]": "MoveX", "move[1]": "MoveY", "move[2]": "MoveZ",
    "turn[0]": "TurnX", "turn[1]": "TurnY", "turn[2]": "TurnZ",
}


def _put(ctx, step, values):
    """The values on the step, and the formulas behind them."""
    from ... import preview

    typed = {PROPERTIES[p]: (p, f) for p, (f, _v) in ctx.formulas.items() if p in PROPERTIES}
    left = dict(ctx.formulas)
    for prop, value in values.items():
        path, formula = typed.get(prop, (None, ""))
        if prop in PROPERTIES.values():
            preview.set_formula(step, prop, formula)
        if formula:
            left.pop(path, None)
        else:
            setattr(step, prop, value)
    ctx.untied = left


@action("lattice")
def lattice(ctx, args):
    from ... import bodies
    from ... import lattice as lattices

    mesh = _mesh()
    doc = ctx.need_doc()
    old = _step(ctx, args["lattice"]) if args.get("lattice") else None
    body = old.Source if old is not None else _body(ctx, args.get("body"))
    values = _values(args, body, old)
    name = (args.get("name") or "").strip()
    began = time.perf_counter()

    def make():
        step = old if old is not None else mesh.new_step(doc, lattices.KIND, body, label=name or None)
        if old is not None and name:
            step.Label = name
        _put(ctx, step, values)
        return step

    if args.get("estimate"):
        return bridge_core.result(_estimate(doc, make, body))

    def work():
        step = make()
        doc.recompute()
        failed = mesh.problem(step)
        if failed:
            raise UserError("Not done (%s): %s" % (ctx.title, failed))
        mesh.apply_colours(step)
        bodies.sync_consumed(doc)
        bodies.leave_used_up(doc)
        return step

    step = ctx.change(work)
    seconds = time.perf_counter() - began
    facts, _info, _m = _facts(step)
    # (an outside and the empty spaces in it, each closed: that is how it should be)
    facts["problems"] = [p for p in facts["problems"] if "separate shells" not in p]
    made = lattices.facts_of(step) or {}
    text = "Done: %s. The mesh body %s." % (ctx.title, _facts_words(facts))
    if made:
        text += " %s %% of its inside is filled (asked: %s %%); it weighs %s %% of a solid body." % (
            _num(100.0 * made["share"], 3), _num(100.0 * made["asked"], 3),
            _num(100.0 * made["volume"] / made["whole"], 3),
        ) if not lattices.by_thickness(step) else (
            " %s %% of its inside is filled; it weighs %s %% of a solid body."
            % (_num(100.0 * made["share"], 3), _num(100.0 * made["volume"] / made["whole"], 3)))
        text += _weight(step)
        thick = lattices.size_words(made, doc)
        text += " %s%s." % (thick[0].upper(), thick[1:])
        if 1 < made["pieces"] == made["lumps"]:
            text += " It is in %d separate pieces, as the body is." % made["pieces"]
        elif made["pieces"] > 1:
            text += " It is in %d separate pieces that hang on nothing: a smaller cell or a skin joins them." % (
                made["pieces"])
        if made["loose"]:
            text += " %d loose crumb%s left out." % (made["loose"], " was" if made["loose"] == 1 else "s were")
    drains = lattices.drain_words(made, doc) if made else ""
    if drains:
        text += " %s." % drains
        spots = made.get("holes_at") or []
        if spots:
            text += " %s at %s%s." % (
                "The hole is" if len(spots) == 1 else "The holes are",
                ", ".join("(%s)" % ", ".join(_num(v, 3) for v in q) for q in spots[:8]),
                " and %d more" % (len(spots) - 8) if len(spots) > 8 else "")
    if made.get("spaces") and made.get("left"):
        text += (" Loose powder or resin stays inside a closed space (%s lets it out); for filament printing that is "
                 "no matter." % ("a smaller drain diameter, other faces or open_faces" if step.Drain
                                 else "drain or open_faces"))
    if len(ctx.untied) < len(ctx.formulas):
        text += " It follows: %s." % ", ".join(
            "%s = %s" % (p, f) for p, (f, _v) in ctx.formulas.items() if p not in ctx.untied)
    if old is None:
        text += (" %s is used up by it (hidden; undo brings it back). It is a mesh body: export or "
                 "print_part writes it, mesh_modify changes it; fillet, hole and the other solid tools "
                 "cannot." % body.Label)
    return bridge_core.result(text + " " + summary(doc, meshes=False) + _took(seconds))


def _weight(step):
    """What it weighs, when it has a material (of its own, or the solid's it was made of)."""
    from ... import material, mesh

    key = material.key_of(step)
    density = material.density_of(key) if key else None
    if density is None:
        return ""
    return " That is %s g of %s." % (
        _num(1000.0 * density * mesh.signed_volume(step.Mesh)), material.entry(key)["label"])


def _estimate(doc, make, body):
    """How big the lattice would be: the step is made and taken back, nothing worked out."""
    from ... import lattice as lattices

    doc.openTransaction("Estimate")
    try:
        step = make()
        found, said = lattices.estimate(step), lattices.too_big(step)
    finally:
        doc.abortTransaction()
    if found is None:
        raise UserError("How big it would be cannot be told: check the values.")
    if said:
        return "It would be refused: %s Nothing was made." % said
    return "This lattice in %s would have about %s triangles and take about %s s (it can be half or twice that). Nothing was made." % (
        body.Label, _thousands(round(found[0], -3)), _num(max(1, round(found[1])))
    )
