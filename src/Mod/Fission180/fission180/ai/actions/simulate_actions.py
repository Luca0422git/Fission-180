# SPDX-License-Identifier: LGPL-2.1-or-later
"""The actions of the simulate AI tools (beta 3, builder sim-core; the catalogue is
fission180/ai/catalog/simulate_tools.py): studies set up, solved and read with the
same engine as the SIMULATION workspace (fission180/simulation.py). Setting a study up is one
undo step per call; a solve is none (its results are not part of the design's history)."""

from .. import bridge_core
from ..executor import UserError, json_result
from . import action, cooling_actions, shape_actions


def _sim():
    from ... import simulation

    return simulation


def _core():
    from ... import simulation_core

    return simulation_core


def _rules():
    from ... import simulation_studies_core

    return simulation_studies_core


def _steps():
    from . import simulate_steps

    return simulate_steps


def _type(study):
    return _sim().study_data(study)["type"]


def _study(ctx, ident=None, generative=False):
    """The study an id or name names; without one the newest study. generative: a generative study will do too (what
    holds and loads it is set with the same tools); named without that, it is refused in words."""
    sim = _sim()
    doc = ctx.need_doc()
    found = sim.studies(doc)
    others = [s for s in sim.studies(doc, every=True) if s not in found]
    if generative and (ident or not found):
        found = others + found if ident else others
    elif ident in [w for s in others for w in (s.Name, s.Label)]:
        raise UserError(
            "%s is a generative study: generative_study, generate_outcomes and list_outcomes work on it, "
            "add_constraint, add_load, load_case, study_setup and edit_study_item too." % ident
        )
    if not found:
        raise UserError("The design has no simulation study yet: call create_study first.")
    if not ident:
        return found[-1]
    for study in found:
        if ident in (study.Name, study.Label):
            return study
    raise UserError(
        "There is no study %r: the studies are %s."
        % (ident, ", ".join("%s (id %s)" % (s.Label, s.Name) for s in found))
    )


def _body_of(ctx, ident):
    """ctx.body_of, and of a lattice (its id, or the used-up body's) the solid body it was put in:
    that is what a study holds, loads and gives a material."""
    lattices = _sim().lattices
    for body, step in lattices.of_design(ctx.need_doc()):
        if ident in (body.Name, step.Name, step.Label):
            return body
    return ctx.body_of(ident)


def _body(ctx, ident):
    from ... import bodies

    if ident:
        return _body_of(ctx, ident)
    body = ctx.host.find_body(ctx.need_doc())
    if body is None or not bodies.has_solid(body):
        there = _sim().lattices.solid_bodies(ctx.need_doc())
        if len(there) == 1:
            return there[0]
        raise UserError('There is no active body with a solid: give the pick an "of".')
    return body


def _refs(ctx, picks, bodies_too=False):
    """[(body, "Face3"...)] of the tool's picks (a whole body: (body, ""))."""
    from .. import geometry_facts as gf
    from ..ops import selectors

    refs, counts = _Refs(), []
    for i, pick in enumerate(picks or []):
        where = "on[%d]" % i
        if "body" in pick:
            if not bodies_too:
                raise UserError("%s: pick faces, edges or corners, not a whole body." % where)
            refs.append((_body_of(ctx, pick["body"]), ""))
            counts.append(1)
            continue
        body = _body(ctx, pick.get("of"))
        tip = getattr(body, "Tip", None)
        source = tip if tip is not None and not tip.Shape.isNull() else body
        shape = source.Shape
        try:
            if "face" in pick:
                names = selectors.select(shape, pick["face"], "faces")
            elif "edge" in pick:
                names = selectors.select(shape, pick["edge"], "edges")
            elif "vertex" in pick:
                names = gf.select_vertices(shape, pick["vertex"])
            else:
                raise UserError("%s: give face, edge or vertex." % where)
        except (selectors.SelectionError, KeyError, ValueError) as exc:
            raise UserError("%s: the selector does not fit body %s: %s." % (where, body.Name, exc))
        if not names:
            raise UserError(
                "%s picked nothing on body %s: query_geometry shows what is there."
                % (where, body.Name)
            )
        refs += [(body, name) for name in names]
        counts.append(len(names))
    refs.counts = counts
    return refs


class _Refs(list):
    """The picks as (body, element) and how many each entry of `on` gave (counts)."""

    counts = ()


def _role(pick):
    return pick.get("as") or ("body" if "body" in pick else "to")


def _case(study, name):
    """A load case's id from its name or id (None: the active one)."""
    sim = _sim()
    if not name:
        return sim.active_case(study)
    for c in sim.load_cases(study):
        if name in (c["label"], c["id"]):
            return c["id"]
    raise UserError(
        "%s has no load case %r: it has %s."
        % (study.Label, name, ", ".join(c["label"] for c in sim.load_cases(study)))
    )


def _shown(study, args):
    """The id of the result set an answer is about: `mode` of a study whose results are modes,
    `load_case` of the others."""
    sim, rules = _sim(), _rules()
    title = _core().study_type_title(_type(study))
    if rules.has_modes(_type(study)):
        own = _case(study, args.get("load_case"))
        found = [c for c in sim.solved_cases(study) if rules.load_case_of(c) == own]
        if not found:
            _case_solved(study, own)
        if args.get("mode") is None:
            return sim.shown_case(study, own)
        case = rules.mode_id(int(args["mode"]), own)
        if case not in found:
            raise UserError(
                "%s has no mode %d: it has %d (study_settings modes finds more)."
                % (study.Label, int(args["mode"]), len(found))
            )
        return case
    if args.get("mode") is not None:
        raise UserError("A %s study has no modes: leave mode out." % title)
    case = _case(study, args.get("load_case"))
    summary = sim.summary(study, case)
    rows = summary.get("moments")
    filling = bool(summary.get("molding"))
    if filling and args.get("reaches") is not None:
        raise UserError("reaches is for a Thermal study's heat over time.")
    if not rows:
        if args.get("time") is not None or args.get("reaches") is not None:
            raise UserError(_results_module().NO_HISTORY)
        return case
    if _steps().is_stepped(study):
        return _steps().moment(study, case, args, rows)
    if args.get("time") is None:
        shown = sim.shown_case(study)
        if rules.load_case_of(shown) == case:
            return shown
        return rules.moment_id(rows[-1]["number"], case)
    if not filling and float(args["time"]) > rows[-1]["seconds"] * (1 + 1e-9):
        raise UserError(
            "%s was solved for %s only: study_settings heat_over_time follows it longer."
            % (study.Label, _time_core().time_text(rows[-1]["seconds"]))
        )
    return rules.moment_id(_time_core().nearest(rows, float(args["time"]))["number"], case)


def _time_core():
    from ... import simulation_time_core

    return simulation_time_core


def _cases_rows(study):
    sim = _sim()
    active = sim.active_case(study)
    return [
        {
            "load_case": c["label"],
            "id": c["id"],
            "active": c["id"] == active,
            "constraints": [i.Label for i in sim.items(study, "constraint", c["id"])],
            "loads": [i.Label for i in sim.items(study, "load", c["id"])],
        }
        for c in sim.load_cases(study)
    ]


def _add(ctx, args, category, kind, opts, bodies_too=False):
    sim = _sim()
    study = _study(ctx, args.get("study"), category != "mesh")
    refs = _refs(ctx, args.get("on"), bodies_too)
    roles = [w for pick, n in zip(args.get("on") or [], refs.counts) for w in [_role(pick)] * n]
    case = _case(study, args.get("load_case")) if category != "mesh" else None
    if category == "load":
        no = _rules().refused_item(
            _type(study), category, _core().kind_info(category, kind).get("family"), kind
        )
        if no:
            raise UserError(no)
    _steps().refuse_item(study, category, kind)
    curve = _steps().curve(study, category, kind, args["curve"]) if "curve" in args else None

    def work():
        made = sim.add_item(study, category, kind, refs, opts, args.get("label"), case, roles)
        if curve:
            _steps().steps.set_item_curve(made, curve)
        return made

    try:
        item = ctx.change(work)
    except _core().SimulationError as exc:
        raise UserError(str(exc))
    text = _core().describe(category, kind, sim.item_data(item)["options"])
    if curve:
        text += " with a curve of its own"
    if kind == "prescribed_rotation":
        soft = {b.Label for b, _s in refs} - {b.Label for b in _steps().rigid(study)}
        if soft:
            text = "NOT TURNING YET (make %s rigid: set_study_material behaviour {model: rigid}): %s" % (
                ", ".join(sorted(soft)),
                text,
            )
    where = ", ".join("%s.%s" % (b.Name, s) if s else b.Name for b, s in refs)
    return item, study, text, where


@action("create_study")
def create_study(ctx, args):
    sim = _sim()
    doc = ctx.need_doc()
    chosen = [_body_of(ctx, b) for b in args.get("bodies") or []]
    if args.get("copy_of"):  # (wave 8, ai-workspaces: the browser's Clone Study)
        if chosen:
            raise UserError("copy_of takes the study's bodies: give bodies or copy_of, not both.")
        source = _study(ctx, args["copy_of"])

        def clone():
            made = sim.clone_study(source, args.get("label"))
            return made

        try:
            study = ctx.change(clone)
        except _core().SimulationError as exc:
            raise UserError(str(exc))
        count = len(sim.items(study))
        return bridge_core.result(
            "Done: %r (id %r) is a copy of %s with its bodies, settings, materials and %d "
            "constraint%s, load%s and mesh control%s, without results. Change what differs "
            "(set_study_material, study_settings, edit_study_item), then solve_study."
            % (study.Label, study.Name, source.Label, count, *(("" if count == 1 else "s",) * 3))
        )
    kind = args.get("type") or "static_stress"
    try:
        study = ctx.change(lambda: sim.create_study(doc, kind, args.get("label"), chosen or None))
    except _core().SimulationError as exc:
        raise UserError(str(exc))
    names = ", ".join(b.Label for b in sim.study_bodies(study)) or "no body yet"
    return bridge_core.result(
        "Done: new %s study %r (id %r) of %s. Next: %s, then solve_study."
        % (_core().study_type_title(kind), study.Label, study.Name, names, _NEXT.get(kind, _NEXT_ANY))
    )


_NEXT = {
    "static_stress": "add_constraint (where it is held), add_load (what pushes on it)",
    "modal": "add_constraint (where it is held; nothing: it vibrates free)",
    "buckling": "add_constraint (where it is held), add_load (what presses on it)",
    "thermal": "add_load (applied_temperature, convection or radiation, and what heats it)",
    "thermal_stress": "add_load (applied_temperature, convection or radiation, and what heats "
    "it), add_constraint (where it is held)",
    cooling_actions.KIND: "add_load (part_heat on every chip, fan and vent where the case has them, circuit_board), "
    "study_settings airflow (the room)",
    shape_actions.KIND: "add_constraint (where it is held), add_load (what pushes on it), study_settings shape (the "
    "weight wanted), preserve_region",
    "injection_molding": "add_load injection_location (where the plastic comes in)",
    "nonlinear_static": "add_constraint (where it is held), add_load (what pushes on it) or a displacement "
    "constraint (what moves it), set_study_material behaviour (how it yields), study_settings load_curve "
    "unload to see what stays bent",
    "quasi_static": "set_study_material behaviour {model: rigid} for a stiff part, add_constraint fixed for "
    "what is held and prescribed_translation for what moves (every body needs one), study_settings friction",
    "event": "drop_test for a fall onto a floor; else add_load linear_velocity (what flies in, mm/s), "
    "add_constraint fixed for what is hit, study_settings event_duration (s)",
}
_NEXT_ANY = "add_constraint (where it is held), add_load (what pushes on it)"


def _made(added):
    item, study, text, where = added
    return bridge_core.result(
        "Done: %s %r (id %r) in %s%s."
        % (text, item.Label, item.Name, study.Label, (", on " + where) if where else "")
    )


@action("add_constraint")
def add_constraint(ctx, args):
    kind = args["kind"]
    opts = {}
    if _core().kind_info("constraint", kind).get("family") == "motion":
        opts = dict(args.get("options") or {})
        if kind == "prescribed_translation":  # (what is not given is free)
            opts.update({axis: args.get(axis) for axis in ("x", "y", "z")})
        _steps().refuse_speed(_study(ctx, args.get("study")), opts)
        return _made(_add(ctx, args, "constraint", kind, opts, bodies_too=True))
    if _core().kind_info("constraint", kind).get("family"):
        opts = dict(args.get("options") or {})
        opts.update({axis: args[axis] for axis in ("x", "y", "z") if axis in args})
        return _made(_add(ctx, args, "constraint", kind, opts))
    if kind == "fixed":
        opts = {axis: bool(args.get(axis, True)) for axis in ("x", "y", "z")}
    elif kind == "remote":
        opts = dict(args.get("options") or {})
        opts.update({axis: bool(args[axis]) for axis in ("x", "y", "z") if axis in args})
    elif kind == "displacement":
        opts = {axis: args.get(axis) for axis in ("x", "y", "z")}
    elif kind == "pin":
        opts = {
            "radial": bool(args.get("radial", True)),
            "axial": bool(args.get("axial", True)),
            "tangential": bool(args.get("tangential", False)),
        }
    item, study, text, where = _add(ctx, args, "constraint", kind, opts)
    return bridge_core.result(
        "Done: %s %r (id %r) in %s, on %s." % (text, item.Label, item.Name, study.Label, where)
    )


def _grade(done):
    """That the plastic's numbers follow no ordinary grade."""
    rules = _molding()
    text = rules.grade_text(rules.PLASTICS.get(done.get("plastic")) or {})
    return {"grade": text} if text else {}


def _clamp(done):
    from .. import workspaces_core as wc

    if done["verdict"] == "short":
        return {"clamp_force_kn": None, "clamp_force_is": "not known: the part does not fill"}
    return {
        "clamp_force_kn": wc.sig(done["clamp"] / 1000.0),
        "clamp_force_is": "while it fills only; packing presses much harder and is not estimated",
        "machine_clamp_force_rule_of_thumb_kn": [
            wc.sig(f / 1000.0) for f in _molding().machine_force(done) or ()
        ],
    }


def _slow_fill(done):
    """What an AI has to say about the pressure of a fill much slower than Automatic."""
    rules = _molding()
    if not rules.is_slow(done):
        return {}
    return {
        "pressure_is": "a lower bound: a fill this slow comes out up to about %d %% too low"
        % round(100.0 * rules.too_low(done))
    }


def _molding():
    from ... import simulation_molding_core

    return simulation_molding_core


def _place(study, refs, point):
    """([(body, element)], "at") of an injection location: at `point`, on what is picked or else on
    the study's nearest face; without a point the middle of what is picked."""
    import FreeCAD as App

    from ... import simulation_molding as engine

    found = _sim().study_bodies(study)
    if refs and refs[0][0] not in found:
        raise UserError("%s is not in %s." % (refs[0][0].Label, study.Label))
    if point is None:
        return refs, None
    point = App.Vector(*(float(c) for c in point))
    if refs:
        return refs, engine.at_of(refs[0][0], refs[0][1], point)
    if not found:
        raise UserError("%s has no body." % study.Label)
    spots = [engine.nearest(body, point) for body in found]
    gaps = [engine.place_on(b, name, at).distanceToPoint(point) for (b, name), at in spots]
    ref, at = spots[gaps.index(min(gaps))]
    return [ref], at


def _add_location(ctx, args):
    """add_load's injection_location (the window's Injection Locations)."""
    sim, molding = _sim(), _molding()
    study = _study(ctx, args.get("study"))
    no = _rules().refused_item(_type(study), "load", molding.FAMILY)
    if no:
        raise UserError(no)
    refs = list(_refs(ctx, args["on"])) if args.get("on") else []
    if len(refs) > 1:
        raise UserError("An injection location is one place: %d were picked (count: 1)." % len(refs))
    refs, at = _place(study, refs, args.get("point"))
    case = _case(study, args.get("load_case"))
    try:
        item = ctx.change(
            lambda: sim.add_item(study, "load", molding.LOCATION, refs, {"at": at}, args.get("label"), case)
        )
    except _core().SimulationError as exc:
        raise UserError(str(exc))
    return bridge_core.result(
        "Done: %r (id %r) in %s, at %s mm." % (item.Label, item.Name, study.Label, _spot(item))
    )


def _spot(item):
    from ... import simulation_molding as engine

    place = engine.place_of(item)
    return [round(float(c), 3) + 0.0 for c in place] if place is not None else "a face that is gone"


@action("add_load")
def add_load(ctx, args):
    kind = args["kind"]
    if kind == _molding().LOCATION:
        return _add_location(ctx, args)
    if _core().kind_info("load", kind).get("family"):
        opts = dict(args.get("options") or {}, flip=bool(args.get("flip", False)))
        if kind in cooling_actions.KINDS:
            opts = cooling_actions.options(kind, dict({"flip": args["flip"]} if "flip" in args else {}, **args.get("options") or {}))
        for key in ("magnitude", "vector", "point"):
            if key in args:
                opts[key] = args[key]
        opts["direction"] = "vector" if "vector" in args or not args.get("on") else "normal"
        if _core().kind_info("load", kind)["family"] == "start":
            opts = _steps().start_speed(kind, args)
        return _made(_add(ctx, args, "load", kind, opts, bodies_too=True))
    opts = {"magnitude": float(args["magnitude"]), "flip": bool(args.get("flip", False))}
    if kind in ("force", "moment"):
        opts["direction"] = args.get("direction") or ("vector" if "vector" in args else "normal")
        opts["per_entity"] = bool(args.get("per_entity", False))
    if "vector" in args:
        opts["vector"] = [float(c) for c in args["vector"]]
    if "point" in args:
        opts["point"] = [float(c) for c in args["point"]]
    if "limit" in args:
        opts["limit"] = float(args["limit"])
    item, study, text, where = _add(ctx, args, "load", kind, opts)
    return bridge_core.result(
        "Done: %s %r (id %r) in %s, on %s." % (text, item.Label, item.Name, study.Label, where)
    )


@action("drop_test")
def drop_test(ctx, args):
    return _steps().drop_test(ctx, args, _study, _body_of)


@action("local_mesh_control")
def local_mesh_control(ctx, args):
    item, study, text, where = _add(
        ctx, args, "mesh", "local", {"size": float(args["size"])}, bodies_too=True
    )
    return bridge_core.result(
        "Done: %s %r (id %r) in %s, on %s." % (text, item.Label, item.Name, study.Label, where)
    )


def _material_row(name, props, source):
    keys = ("youngs_mpa", "poisson", "density", "yield_mpa", "ultimate_mpa")
    row = {"material": name, "from": "this study" if source == "study" else "the body"}
    row.update({k: props.get(k) for k in keys})
    row.update({k: props[k] for k in ("conductivity", "expansion") if k in props})
    if _core().breaks_first(props):
        row["note"] = _core().BREAKS_FIRST % (name, "A safety factor by yield strength")
    if props.get("filled"):
        row["filled_in"] = list(props["filled"])
    printed = props.get("printed")
    if printed:
        from ... import simulation_print_core as print_core

        row["printed"] = {k: printed[k] for k in print_core.DEFAULTS}
        row["printed"].update(
            solid_share=round(printed["share"], 3),
            across_layers={"stiffness": print_core.ACROSS_STIFF, "strength": printed["across"]},
        )
        row["estimate"] = (
            "The values are the body's average along its layers, from published tests of other prints; "
            "across_layers: times these. Sources: %s." % print_core.SOURCES
        )
    return row


@action("set_study_material")
def set_study_material(ctx, args):
    sim = _sim()
    study = _study(ctx, args.get("study"))
    body = _body_of(ctx, args["body"])
    if body not in sim.study_bodies(study):
        raise UserError("%s is not in %s." % (body.Label, study.Label))
    key, printed = args.get("material"), args.get("printed")
    if key is None and printed is None and not args.get("safety_basis") and "behaviour" not in args:
        raise UserError("Say what to change: material, printed, behaviour or safety_basis.")
    if printed is not None and printed.get("on", True):
        _steps().refuse_printed(study)
    behaviour = _steps().choice(study, args["behaviour"]) if "behaviour" in args else None
    if key not in (None, "same_as_model"):
        from .assemble_actions import material_key

        key = material_key(key)

    def work():
        from ... import simulation_print

        if key is not None:
            sim.set_study_material(study, body, None if key == "same_as_model" else key)
        if printed is not None:
            opts = {k: v for k, v in printed.items() if k != "on"}
            simulation_print.set_options(study, body, opts if printed.get("on", True) else None)
        if args.get("safety_basis"):
            sim.set_body_basis(study, body, args["safety_basis"])
        if behaviour is not None:  # (last: its numbers are checked against the new material)
            _steps().set_choice(study, body, behaviour)

    try:
        ctx.change(work)
    except _core().SimulationError as exc:
        raise UserError(str(exc))
    name, props, source = sim.study_material(study, body)
    row = _material_row(name, props, source)
    row["safety_basis"] = sim.body_basis(study, body)
    if _steps().is_stepped(study):
        row["behaviour"] = _steps().behaviour_row(study, body)
    return json_result(
        row,
        "Done: %s is %s in %s (units MPa, kg/m3%s)."
        % (
            body.Label,
            name,
            study.Label,
            ", W/(m K), 1e-6/K" if "conductivity" in row else "",
        )
        + _behaves(row),
    )


def _behaves(row):
    """How the material behaves in a study followed step by step, for the end of an answer."""
    found = row.get("behaviour")
    return " " + (found.get("problem") or found["means"]) if found else ""


_SETTING_KEYS = {
    "mesh_size": ("mesh", "size_pct"),
    "mesh_size_mm": ("mesh", "size_mm"),
    "element_order": ("mesh", "order"),
    "curved_elements": ("mesh", "curved"),
    "remove_rigid_body_modes": (None, "remove_rigid"),
    "contact_tolerance": (None, "contact_tolerance"),
    "offset_search": (None, "offset_search"),
    "safety_basis": (None, "safety_basis"),
    "keep_results": (None, "keep_results"),
    "contact_type": (None, "contacts"),
    "thin_walls": ("mesh", "thin_walls"),
    "modes": (None, "modes"),
    "preload": (None, "preload"),
    "stress_free_temperature": (None, "stress_free"),
}


_SHAKE_KEYS = {  # study_settings' shake -> the setting
    "hz": "shake_hz",
    "damping": "damping",
    "by": "shake_by",
    "g": "shake_g",
    "direction": "shake_direction",
}


def _taken_off(ctx, rows):
    """([steps], [(body, face)]) of study_settings' simplify."""
    steps, faces = [], []
    for row in rows or []:
        if "step" in row:
            steps.append(ctx.resolve(row["step"], "step"))
        else:
            faces += _refs(ctx, [row])
    return steps, faces


def _stand_ins(ctx, study, args):
    """study_settings' replace_with_primitives as the study keeps it, or None when not given."""
    if "replace_with_primitives" not in args:
        return None
    known = {b.Name for b in _sim().chosen_bodies(study)}
    out, used = [], set()
    for row in args["replace_with_primitives"] or []:
        found = [_body_of(ctx, n) for n in row.get("bodies") or []]
        if not found:
            raise UserError("replace_with_primitives: name the bodies to replace.")
        for body in found:
            if body.Name not in known:
                raise UserError("%s is not in %s." % (body.Label, study.Label))
            if body.Name in used:
                raise UserError("%s is in two replacements: one is enough." % body.Label)
            used.add(body.Name)
        if any(float(s or 0.0) < 0.0 for s in row.get("size") or []):
            raise UserError("replace_with_primitives: a size cannot be less than 0.")
        out.append(dict(row, bodies=[b.Name for b in found]))
    return out


def _settings_fit(study, args):
    """A setting the study's type does not have is refused, not kept unseen."""
    rules, kind = _rules(), _type(study)
    title = _core().study_type_title(kind)
    _steps().refuse_settings(study, args)
    for key, kinds in (
        ("modes", ("modal", "buckling")),
        ("preload", ("modal",)),
        ("frequency_range", ("modal",)),
        ("stress_free_temperature", ("thermal_stress",)),
        ("heat_over_time", ("thermal",)),
        ("shake", ("modal",)),
        ("airflow", (cooling_actions.KIND,)),
        ("shape", (shape_actions.KIND,)),
        ("molding", ("injection_molding",)),
    ):
        if key in args and kind not in kinds:
            raise UserError(
                "%s is for %s studies; %s is a %s study."
                % (
                    key,
                    " and ".join(_core().study_type_title(k) for k in kinds),
                    study.Label,
                    title,
                )
            )
    if args.get("adaptive_refinement", "none") != "none":
        timed = args.get("heat_over_time", _sim().settings(study)["over_time"]) is not False
        why = rules.no_adaptive(kind, kind == "thermal" and timed)
        if why:
            raise UserError(why)
    if args.get("remove_rigid_body_modes") and rules.no_rigid(kind):
        raise UserError(rules.no_rigid(kind))
    if args.get("gravity") and kind == "thermal":
        raise UserError(rules.NO_FORCES)
    if kind == "injection_molding" and (
        args.get("gravity") or args.get("contacts") or "contact_type" in args
    ):
        raise UserError(_molding().NO_LOADS)
    low, high = args.get("frequency_range") or (0, 0)
    if high and low >= high:
        raise UserError("frequency_range is [lowest, highest] Hz with lowest below highest.")


@action("study_settings")
def study_settings(ctx, args):
    sim = _sim()
    study = _study(ctx, args.get("study"))
    change = {}
    _settings_fit(study, args)
    if _type(study) == cooling_actions.KIND:
        return cooling_actions.settings(ctx, study, args)
    if _type(study) == shape_actions.KIND:
        return shape_actions.settings(ctx, study, args)
    if "frequency_range" in args:
        change["frequency_min"], change["frequency_max"] = (
            float(v) for v in args["frequency_range"]
        )
    if "shake" in args:
        asked = args["shake"]
        change["shake"] = asked is not False
        for key, name in _SHAKE_KEYS.items():
            if isinstance(asked, dict) and key in asked:
                change[name] = asked[key]
        if change.get("shake_direction") and not _core()._vector_ok(change["shake_direction"]):
            raise UserError("shake: direction needs a length: [0, 0, 1] is up and down.")
    if "heat_over_time" in args:
        asked = args["heat_over_time"]
        change["over_time"] = asked is not False
        change.update(asked if isinstance(asked, dict) else {})
    change.update(_steps().settings_change(study, args))
    for key, (group, name) in _SETTING_KEYS.items():
        if key in args:
            value = args[key]
            if group:
                change.setdefault(group, {})[name] = value
            else:
                change[name] = value
    if "adaptive_refinement" in args:
        change.setdefault("adaptive", {})["level"] = args["adaptive_refinement"]
    if "molding" in args:
        kept = dict(sim.settings(study)["molding"], **args["molding"])
        change["molding"] = _molding().clean(kept)
    if "gravity" in args:
        change.setdefault("gravity", {})["on"] = bool(args["gravity"])
    if "gravity_direction" in args:
        try:
            change.setdefault("gravity", {})["direction"] = _core().unit_vector(
                args["gravity_direction"]
            )
        except _core().SimulationError as exc:
            raise UserError(str(exc))
    core = _core()
    if "contact_type" in args and not core.contact_type_available(args["contact_type"]):
        raise UserError(core.CONTACT_NOT_AVAILABLE)
    pairs = []
    for row in args.get("contacts") or []:
        names = list(row.get("bodies") or [])
        if len(names) != 2:
            raise UserError("A contact names two bodies: %r." % (names,))
        a, b = (_body_of(ctx, n) for n in names)
        kind = row.get("type")
        if kind == "automatic":
            kind = None
        elif not core.contact_type_available(kind):
            raise UserError(
                "%s: %s" % (core.contact_title(kind), core.CONTACT_NOT_AVAILABLE)
            )
        friction, penetration = row.get("friction"), row.get("penetration")
        if _steps().is_moving(study):
            kind = _steps().pair_choice(study, a, b, kind, friction, penetration)
        pairs.append((a, b, kind, friction, penetration))
    gone = _taken_off(ctx, args["simplify"]) if "simplify" in args else None
    stand_ins = _stand_ins(ctx, study, args)
    if change or pairs or gone is not None or stand_ins is not None:

        def work():
            if gone is not None:
                from ... import simulation_simplify

                bad = simulation_simplify.failures(simulation_simplify.plan_of(*gone))
                if bad:
                    raise UserError(" ".join(simulation_simplify.refusal(b, w) for b, w in bad))
                simulation_simplify.set_picks(study, [(s, "") for s in gone[0]] + gone[1])
            if stand_ins is not None:
                from ... import simulation_simplify

                taken = simulation_simplify.picked(simulation_simplify.item_of(study))
                simulation_simplify.set_picks(study, taken, stand_ins)
            if change:
                sim.set_settings(study, change)
            for a, b, kind, friction, penetration in pairs:
                sim.set_contact(study, a, b, kind, friction, penetration)

        try:
            ctx.change(work)
        except core.SimulationError as exc:
            raise UserError(str(exc))
        text = "Done: %s's settings changed." % study.Label
        if "event_duration" in args:
            text += _steps().drop_note(study)
    else:
        text = "%s's settings (nothing changed)." % study.Label
    s = sim.settings(study)
    out = {
        "study": study.Label,
        "id": study.Name,
        "mesh_size": s["mesh"]["size_pct"],
        "mesh_size_mm": s["mesh"]["size_mm"],
        "element_order": s["mesh"]["order"],
        "curved_elements": s["mesh"]["curved"],
        "gravity": s["gravity"]["on"],
        "gravity_direction": s["gravity"]["direction"],
        "remove_rigid_body_modes": s["remove_rigid"],
        "contact_tolerance": s["contact_tolerance"],
        "contact_type": s["contacts"],
        "offset_search": s["offset_search"],
        "contacts": _steps().pairs(study)
        if _steps().is_moving(study)
        else [
            dict(
                {"bodies": [a.Label, b.Label]},
                **sim.contact_options(study, a, b),
            )
            for a, b, _k in sim.contacts(study)
        ],
        "thin_walls": s["mesh"]["thin_walls"],
        "safety_basis": sim.study_basis(study),
        "keep_results": s["keep_results"],
        "adaptive_refinement": s["adaptive"]["level"],
        "local_mesh_controls": [i.Label for i in sim.items(study, "mesh")],
        "simplify": sim.simplify.describe(study) or "nothing",
    }
    rules, kind = _rules(), _type(study)
    out["type"] = kind
    if rules.has_modes(kind):
        out["modes"] = rules.mode_count(kind, s)
    if kind == "modal":
        out["preload"] = s["preload"]
        out["frequency_range"] = [s["frequency_min"], s["frequency_max"]]
        out["shake"] = {k: s[name] for k, name in _SHAKE_KEYS.items()} if s["shake"] else False
    if kind == "thermal_stress":
        out["stress_free_temperature"] = s["stress_free"]
    if kind == "thermal":
        names = ("start_temperature", "duration", "moments")
        out["heat_over_time"] = {k: s[k] for k in names} if s["over_time"] else False
    if kind == "injection_molding":
        from ... import simulation_molding as engine

        out["molding"] = dict(s["molding"])
        used = engine.process(study)
        if used:  # (0 is what the plastic or the solver says)
            out["molding"]["used"] = used
    if _steps().is_stepped(study):
        out.update(_steps().settings_row(s, kind))
    if _steps().is_moving(study):
        out.pop("contact_type")  # (every two bodies can meet: contacts)
    return json_result(out, text)


@action("load_case")
def load_case(ctx, args):
    sim = _sim()
    study = _study(ctx, args.get("study"), True)
    action_name = args["action"]
    if action_name == "list":
        rows = _cases_rows(study)
        return json_result(
            {"study": study.Label, "load_cases": rows},
            "%s has %d load case%s." % (study.Label, len(rows), "" if len(rows) == 1 else "s"),
        )
    case = None if action_name == "new" else _case(study, args.get("load_case"))

    def work():
        if action_name in ("new", "clone"):
            return sim.add_load_case(
                study, args.get("name"), copy_from=case if action_name == "clone" else None
            )
        if action_name == "rename":
            if not args.get("name"):
                raise UserError("rename needs name: the load case's new name.")
            sim.rename_load_case(study, case, args["name"])
        elif action_name == "delete":
            sim.delete_load_case(study, case)
        elif action_name == "activate":
            sim.set_active_case(study, case)
        return case

    try:
        done = ctx.change(work)
    except _core().SimulationError as exc:
        raise UserError(str(exc))
    rows = _cases_rows(study)
    texts = {
        "new": "Done: new load case %r, active: add_constraint and add_load go into it.",
        "clone": "Done: load case %r, a copy with its constraints and loads, active.",
        "rename": "Done: the load case is now %r.",
        "delete": "Done: deleted; %r is active.",
        "activate": "Done: %r is the active load case.",
    }
    shown = sim.case_label(study, done if action_name != "delete" else sim.active_case(study))
    return json_result({"study": study.Label, "load_cases": rows}, texts[action_name] % shown)


@action("precheck_study")
def precheck_study(ctx, args):
    sim = _sim()
    study = _study(ctx, args.get("study"))
    checks = sim.precheck(study, "every")
    levels = [level for level, _text in checks]
    verdict = "cannot solve" if "error" in levels else ("caution" if levels else "ready")
    out = {
        "study": study.Label,
        "id": study.Name,
        "type": _type(study),
        "verdict": verdict,
        "messages": [{"level": level, "text": text} for level, text in checks],
        "constraints": [i.Label for i in sim.items(study, "constraint") if not i.Suppressed],
        "loads": [i.Label for i in sim.items(study, "load") if not i.Suppressed],
        "gravity": sim.settings(study)["gravity"]["on"],
        "bodies": [b.Label for b in sim.study_bodies(study)],
        "contacts": [r["bodies"] + [r["type"]] for r in _steps().pairs(study)]
        if _steps().is_moving(study)
        else [[a.Label, b.Label, kind] for a, b, kind in sim.contacts(study)],
    }
    if out["type"] == cooling_actions.KIND:
        cooling_actions.checked(study, out)
    words = {
        "ready": "ready to solve",
        "caution": "it can solve, but read the warnings",
        "cannot solve": "it cannot solve yet",
    }[verdict]
    return json_result(out, "%s: %s." % (study.Label, words))


def _doubted(summary, verdict):
    """The sentence of a solve whose loads and reactions do not add up starts with that."""
    from ... import simulation_balance

    doubt = simulation_balance.sentence(summary.get("balance")) or summary.get("moves_far")
    doubt = doubt or _core().linear_doubt(summary.get("mesh"))
    lattice = " ".join(str(r.get("said") or "") for r in (summary.get("lattice") or {}).values())
    if lattice:
        verdict = "NOT OF THE LATTICE, only of the solid around it: %s %s" % (verdict, lattice)
    return "NOT TO BE TRUSTED YET: %s As it was solved: %s" % (doubt, verdict) if doubt else verdict


def _verdict(stats, bodies_out, target):
    """(lowest safety factor, body, point, sentence) of a solve summary."""
    core = _core()
    safety = stats.get("safety") or {}
    low = safety.get("min")
    if low is None:
        return (
            None,
            None,
            None,
            (
                "No safety factor: the study's materials have no strength for its safety basis "
                "(yield or ultimate tensile)."
            ),
        )
    at = safety.get("min_at")
    if low >= core.SAFETY_CAP:
        return (
            low,
            None,
            None,
            (
                "The safety factor is %s or more everywhere (shown capped at %s): the part carries "
                "almost no load for its strength; meets %s."
                % (core.fmt(core.SAFETY_CAP), core.fmt(core.SAFETY_CAP), core.fmt(target, 3))
            ),
        )
    body = None
    for label, row in (bodies_out or {}).items():
        value = row.get("safety_min")
        if value is not None and abs(value - low) <= 1e-9 * max(1.0, abs(low)):
            body = label
            break
    where = "(%s)" % ", ".join(core.fmt(c, 4) for c in at) if at else "(?)"
    text = "Lowest safety factor %s at %s mm%s: %s %s." % (
        core.fmt(low, 3),
        where,
        (" on %s" % body) if body else "",
        "meets" if low >= target else "below",
        core.fmt(target, 3),
    )
    if low < 1.0:
        row = (bodies_out or {}).get(body) or {}
        breaks = row.get("breaks_first") or row.get("basis") == "ultimate"
        text += " Below 1 the part would %s there: add material or choose a " % (
            "break" if breaks else "yield (bend for good)"
        )
        text += "stronger material."
    return low, body, at, text


def _worth(study, summary, target):
    """(facts, sentences) about what the result is worth (ai/stress_facts): a peak at a
    support or in a sharp corner, what the supports carry, bending too far for a linear
    calculation, a part held only in its holes. Never stops an answer."""
    from .. import stress_facts

    core, sim = _core(), _sim()
    facts, said = {}, []
    try:
        data = _result_data(study)
        case = summary.get("case")
        supports, faces = [], []
        for item in sim.items(study, "constraint", case):
            if item.Suppressed:
                continue
            nodes = []
            for body, sub in sim._picks(item.References):
                if sub:
                    nodes += list(_element_nodes(data, body, sub))
                    faces.append((sim.item_data(item), body, sub))
            supports.append((item.Label, sorted(set(int(n) for n in nodes))))
        from ... import bodies

        shapes = [bodies.global_shape(b, copy=False) for b in sim.study_bodies(study)]
        facts = stress_facts.about(data, supports, shapes, target)
        text = stress_facts.words(facts, core.fmt, target)
        if text:
            said.append(text)
        if faces and all(_in_a_hole(d, b, s) for d, b, s in faces):
            facts["held_only_in_holes"] = True
            said.append(
                "It is held only in its holes: the wall or plate it is bolted to is not in the "
                "study, so it bends as if nothing stood behind it. If it leans on something, "
                "hold that face too (add_constraint fixed, only the axis into it)."
            )
        moved = float((summary["stats"].get("displacement") or {}).get("max") or 0.0)
        stepped = summary.get("stepped")  # (it follows large movements)
        if not stepped and moved > 0.05 * float(data.diagonal or 0.0) > 0.0:
            facts["large_displacement"] = True
            said.append(
                "It moves %s mm, a lot for its size: the calculation is linear (small movements), "
                "so the numbers are rough.%s" % (core.fmt(moved, 4), _follow(study, "with it"))
            )
        elif not stepped and _yields(summary):
            facts["past_yield"] = True
            advice = _follow(study, "to see whether it only bends a little for good or gives way")
            if advice:
                said.append("Past the yield strength these numbers are only a warning." + advice)
    except Exception as exc:
        from ... import warn

        warn("simulation: what the result is worth could not be worked out: %s" % exc)
    force = stress_facts.carried(summary.get("reactions"))
    if force is not None:
        total, xyz, largest, label = force
        facts["supports_carry"] = {"total_n": total, "xyz_n": xyz}
        if _steps().is_moving(study):
            pass  # (the forces are what the movements take: forces says them)
        elif total > 1e-3 * largest:
            said.append(
                "The supports carry %s N in all (%s): that must be the load you meant."
                % (
                    core.fmt(total, 4),
                    ", ".join(core.fmt(0.0 if abs(c) < 1e-3 * total else c, 4) for c in xyz),
                )
            )
        elif largest > 1e-6:  # (a face moved by a constraint, or loads that balance)
            said.append(
                "The supports' forces balance each other; the largest is %s N at %r."
                % (core.fmt(largest, 4), label)
            )
    return facts, said


def _follow(study, why):
    """The advice to follow a part step by step, "" while no such study can be solved."""
    from .. import study_kinds

    if _type(study) != "static_stress" or not study_kinds.available("nonlinear_static"):
        return ""
    return (
        " Make a nonlinear_static study %s: create_study, then the same constraints and loads." % why
    )


def _yields(summary):
    """Whether a Static Stress result goes past a yield strength somewhere."""
    low = (summary["stats"].get("safety") or {}).get("min")
    return low is not None and low < 1.0 and summary.get("safety_basis") != "ultimate"


def _in_a_hole(data, body, sub):
    """Is a constraint's pick the wall of a round hole, held in every direction?"""
    from ... import bodies

    if data["kind"] != "fixed" or not sub.startswith("Face"):
        return False
    face = bodies.global_shape(body, copy=False).getElement(sub)
    if face.Surface.TypeId != "Part::GeomCylinder":
        return False
    u0, u1, v0, v1 = face.ParameterRange
    point = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    normal = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    surface = face.Surface
    out = point - surface.Center
    out = out - surface.Axis * out.dot(surface.Axis)
    return normal.dot(out) < 0.0


def _window_alive():
    """With the window up: a function that lets it repaint and run its timers while a solve
    runs from the AI (no mouse or keys, so nothing can change the design under the solve);
    None without a window."""
    try:
        import FreeCAD as App

        if not App.GuiUp:
            return None
        from PySide import QtCore
    except Exception:
        return None
    loop = QtCore.QEventLoop
    flags = getattr(loop, "ExcludeUserInputEvents", None)
    if flags is None:
        flags = loop.ProcessEventsFlag.ExcludeUserInputEvents

    def idle():
        QtCore.QCoreApplication.processEvents(flags, 30)

    return idle


def _wait(job, timeout, what):
    """Run a solve / mesh job to its end. Between its turns: ai-speed's safe point when it is
    there (the working line says the stage; Stop cancels the job, whose background programs
    are killed, and goes up as progress.Stopped), else the window repaints (_window_alive)."""
    from .. import workspaces_core as wc

    alive = None if wc.has_progress() else _window_alive()

    def idle():
        if not wc.safe_point("%s: %s" % (what, str(job.message).lower())) and alive:
            alive()

    try:
        return job.wait(timeout, idle=idle)
    except BaseException:  # (Stopped by the person: the job must not go on in the background)
        job.cancel()
        try:
            job.poll()
        except Exception:
            pass
        raise


def _wait_turns(run, timeout, words):
    """Turns of a generative run until it ends or `timeout` seconds are over; then it goes on by itself."""
    import time

    from .. import workspaces_core as wc

    alive = None if wc.has_progress() else _window_alive()
    end = time.time() + timeout
    try:
        while run.poll() == "working" and time.time() < end:
            if not wc.safe_point(words()) and alive:
                alive()
            time.sleep(0.03)
    except BaseException:  # (Stopped by the person)
        run.cancel()
        raise


@action("solve_study")
def solve_study(ctx, args):
    sim = _sim()
    core = _core()
    study = _study(ctx, args.get("study"))
    timeout = float(args.get("timeout", _steps().LONG if _type(study) == "event" else 600))
    import time

    start = time.time()
    job = sim.Job(study)
    state = _wait(job, timeout, "solving %s" % study.Label)  # (wave 8, ai-workspaces)
    if state != "done":
        raise UserError("Not solved (after %s s): %s" % (_seconds(start), job.message))
    summary = job.summary
    if _type(study) == shape_actions.KIND:
        return bridge_core.result("Done: %s solved (took %s s). %s" % (study.Label, _seconds(start), shape_actions.solved(study)))
    stats = summary["stats"]
    if not _rules().has_safety(_type(study)):
        _state, head, words = _results_module().verdict(study)
        text = "Done: %s solved (%d nodes, %d elements; took %s s). %s" % (
            study.Label,
            summary["mesh"]["nodes"],
            summary["mesh"]["elements"],
            _seconds(start),
            " ".join([head] + words),
        )
        text += " study_results has every number."
        if summary.get("notes"):
            text += " Notes: " + " ".join(summary["notes"])
        return bridge_core.result(text)
    if summary.get("stepped"):
        text = _steps().solved_text(study, summary, _seconds(start))
        text += "".join(" " + sentence for sentence in _worth_of_moment(study, summary, 2.0)[1])
        if summary.get("notes"):
            text += " Notes: " + " ".join(summary["notes"])
        return bridge_core.result(text)
    low, body, at, verdict = _verdict(stats, summary.get("bodies"), 2.0)
    verdict = _doubted(summary, verdict)
    vm = stats.get("von_mises", {})
    disp = stats.get("displacement", {})
    text = (
        "Done: %s solved (%d nodes, %d elements; took %s s). %s Largest von Mises stress %s "
        "MPa, largest displacement %s mm. study_results has every number, study_probe the "
        "values at points, on faces and on a section."
        % (
            study.Label,
            summary["mesh"]["nodes"],
            summary["mesh"]["elements"],
            _seconds(start),
            verdict,
            core.fmt(vm.get("max"), 4),
            core.fmt(disp.get("max"), 4),
        )
    )
    _facts, said = _worth(study, summary, 2.0)
    text += "".join(" " + sentence for sentence in said + _results_module().said(study))
    if summary.get("notes"):
        text += " Notes: " + " ".join(summary["notes"])
    return bridge_core.result(text)


def _worth_of_moment(study, summary, target):
    """_worth at a moment of a study followed step by step: nothing while no load is on."""
    now = summary["moments"][summary["moment"]]
    if now["seconds"] <= 0 or now.get("off"):
        return {}, []
    return _worth(study, summary, target)


@action("solve_configurations")
def solve_configurations(ctx, args):
    """The study solved for every configuration (simulation_configurations): one table."""
    import os
    import time

    from ... import configurations, configurations_core
    from ... import simulation_configurations as sizes
    from ... import simulation_configurations_core as sizes_core
    from .document_actions import _check_overwrite

    study = _study(ctx, args.get("study"))
    doc = study.Document
    why = _rules().refuses(_type(study), "Fission180_SimSolveConfigurations") or sizes.problem(doc)
    if why:
        raise UserError(why)
    kind, start = _type(study), time.time()
    path = None
    if args.get("csv"):
        path = ctx.full_path(args["csv"])
        if not path.lower().endswith(".csv"):
            path += ".csv"
        folder = os.path.dirname(path)
        if not os.path.isdir(folder):
            raise UserError("The folder %s does not exist: make it first, or give another path." % folder)
        _check_overwrite(ctx, path)  # (before the long part)
    try:
        table = configurations.need(doc)
        chosen = [
            configurations_core.row_named(table, name)["id"] for name in args.get("configurations") or []
        ]
        if "target" in args:
            sizes.set_target(study, args["target"])
        asked = sizes.target(study)
    except (configurations_core.ConfigurationError, ValueError) as exc:
        raise UserError(str(exc))
    said = ""
    if args.get("solve", True):
        run = sizes.Run(study, chosen or None)
        state = _wait(run, float(args.get("timeout", 1800)), "solving %s" % study.Label)
        done = len(run.solved) + len(run.failed)
        if state == "failed" or not done:
            raise UserError("Not solved (after %s s): %s" % (_seconds(start), run.message))
        said = "%s: solved %d of %d configurations in %s s." % (
            study.Label, len(run.solved), run.count, _seconds(start),
        )
        if state == "cancelled":
            said += " " + run.message
        rows = sizes.rows(study)
    else:
        if not any(r.get("state") for r in sizes.rows(study)):
            raise UserError(
                "%s has not been solved for its configurations yet: leave solve out." % study.Label
            )
        rows = sizes.check(study)
        said = "%s, as it was solved for its configurations." % study.Label
    said = " ".join([said] + sizes.answer(study, rows, asked))
    if path:
        try:
            sizes.write_csv(study, path, rows)
        except _core().SimulationError as exc:
            raise UserError(str(exc))
        said += " Written: %s." % path
    worst = sizes_core.worst(kind, rows)[None]
    names = {"stress": "max_stress_mpa", "movement": "max_movement_mm", "safety": "safety_factor",
             "hz": "lowest_frequency_hz", "factor": "load_factor", "hot": "hottest_c", "cold": "coldest_c",
             "push": "injection_pressure_mpa", "clamp": "clamp_force_n", "filled": "filled_percent"}
    out = []
    for row in rows:
        entry = {"configuration": row["name"], "status": sizes_core.status(row)}
        if row.get("state") == "done":
            entry["mass_kg"] = _rounded(row.get("mass"))
            for key in sizes_core.keys(kind):
                entry[names[key]] = _rounded((row.get("numbers") or {}).get(key))
            reached = sizes_core.reaches(kind, row, asked)
            if reached is not None:
                entry["good_enough"] = reached
            entry["worst"] = row["id"] in worst
        if row.get("state"):
            entry["out_of_date"] = row.get("fresh") is False
        out.append(entry)
    return json_result({"study": study.Label, "type": kind, "target": asked, "configurations": out}, said)


def _rounded(value):
    return None if value is None else float("%.5g" % value)


@action("study_results")
def study_results(ctx, args):
    sim = _sim()
    core = _core()
    doc = ctx.need_doc()
    if not args.get("study") and len(sim.studies(doc)) > 1:
        rows = [
            {
                "study": s.Label,
                "id": s.Name,
                "solved": bool(sim.summary(s)),
                "out_of_date": sim.out_of_date(s),
            }
            for s in sim.studies(doc)
        ]
        return json_result(
            {"studies": rows}, "The design has %d studies: give study for its results." % len(rows)
        )
    study = _study(ctx, args.get("study"))
    if not sim.summary(study):
        raise UserError("%s has not been solved yet: call solve_study first." % study.Label)
    kind, rules = _type(study), _rules()
    if kind == shape_actions.KIND:
        return shape_actions.results(study)
    case = _shown(study, args)
    summary = sim.summary(study, case)
    if not rules.is_set(case):
        _case_solved(study, case)
    target = float(args.get("target", 2.0))
    wanted = args.get("results") or list(rules.result_keys(rules.shown_kind(kind, case)))
    if summary.get("stepped"):
        wanted = _steps().result_keys(study, args.get("results"), wanted)
    results = {}
    for key in wanted:
        st = summary["stats"].get(key)
        if not st:
            continue
        results[key] = {
            "title": core.result_title(key),
            "unit": core.result_unit(key),
            "min": st["min"],
            "min_at": st.get("min_at"),
            "max": st["max"],
            "max_at": st.get("max_at"),
        }
    if not rules.has_safety(kind):
        return _type_results(study, case, summary, results, args)
    if summary.get("stepped"):
        out, text = _steps().answer(study, case, summary, results, target)
        if case == sim.shown_case(study) and not out["out_of_date"]:
            out["worth"], said = _worth_of_moment(study, summary, target)
            text += "".join(" " + sentence for sentence in said)
        if out["out_of_date"]:
            text = "OUT OF DATE (the design or the study changed since the solve: solve again). " + text
        return json_result(out, text)
    low, body, at, verdict = _verdict(summary["stats"], summary.get("bodies"), target)
    verdict = _doubted(summary, verdict)
    out = {
        "study": study.Label,
        "id": study.Name,
        "type": kind,
        "solved": True,
        "out_of_date": sim.out_of_date(study),
        "verdict": verdict,
        "safety": {"lowest": low, "at": at, "body": body, "target": target},
        "results": results,
        "bodies": summary.get("bodies", {}),
        "reactions": summary.get("reactions", {}),
        "loads_total": (summary.get("balance") or {}).get("loads"),
        "loads_arrived": (summary.get("balance") or {}).get("ok"),
        **({"bolts": summary["bolts"]} if summary.get("bolts") else {}),
        "mesh": summary.get("mesh", {}),
        "safety_basis": summary.get("safety_basis"),
        "notes": summary.get("notes", []),
        "units": "mm, N, MPa",
    }
    if summary.get("heat"):
        out["heat"] = _heat(summary["heat"])
        out["units"] += ", °C, kW/m2, W"
    if summary.get("cases"):
        out["load_case"] = sim.case_label(study, summary.get("case"))
        out["load_cases"] = list(summary["cases"].values())
    # (wave 8, ai-workspaces: RESULTS > Solver Data and Convergence Plot as numbers; the
    # Solve section's clock times are solve_seconds, the notes are notes)
    rcore = _results_core()
    out["solver"] = {
        section: {name.strip() or "message": value for name, value in rows}
        for section, rows in rcore.solver_rows(summary, sim.mesh_summary(study))
        if section not in ("Messages", "Solve")
    }
    if summary.get("seconds") is not None:
        out["solve_seconds"] = round(float(summary["seconds"]), 1)
    adaptive = summary.get("adaptive")
    if adaptive and adaptive.get("passes"):
        out["convergence"] = _convergence(study, adaptive)
    text = " ".join([verdict] + _results_module().said(study, case))
    if case == sim.active_case(study) and not out["out_of_date"]:
        out["worth"], said = _worth(study, summary, target)
        text += "".join(" " + sentence for sentence in said)
    if out["out_of_date"]:
        text = "OUT OF DATE (the design or the study changed since the solve: solve again). " + text
    return json_result(out, text)


def _convergence(study, adaptive):
    """The Convergence Plot's numbers of a study solved with adaptive refinement."""
    try:
        plan = _core().adaptive_plan(_sim().settings(study).get("adaptive"))
    except Exception:
        plan = None
    return _results_core().convergence(adaptive, plan[1] if plan is not None else None)


def _heat(heat):
    from .. import workspaces_core as wc

    return {
        "into_w": wc.sig(heat["into"]),
        "out_w": wc.sig(heat["out"]),
        "adds_up": bool(heat["ok"]),
        "loads": [
            {"load": r["label"], "kind": r["kind"], "watts": wc.sig(r["watts"])}
            for r in heat["rows"]
        ],
    }


def _filled(study, summary):
    """What an Injection Molding study found, as numbers (an estimate)."""
    from .. import workspaces_core as wc

    done = summary["molding"]
    spot = lambda p: wc.point(p) if p else None  # noqa: E731
    out = {
        "estimate": _molding().LIMITS,
        "verdict": done["verdict"],
        "filled_percent": round(100.0 * done["filled"], 1),
        "injection_time_s": wc.sig(done["seconds"]),
        "injection_pressure_mpa": wc.sig(done["pressure"]),
        **_slow_fill(done),
        "max_pressure_mpa": done["highest"],
        **_grade(done),
        **_clamp(done),
        "weight_g": wc.sig(done["mass"]),
        "cooling_time_s": wc.sig(done["cooling"]),
        "thickest_wall": {"mm": wc.sig(done["thickest"]), "at": spot(done["thickest_at"])},
        "melt_temperature": done["melt"],
        "mold_temperature": done["mold"],
        "weld_lines": [
            {"at": spot(w["place"]), "mm": wc.sig(w["length"]), "angle": round(w["angle"])}
            for w in done["welds"]
        ],
        "weld_lines_note": _molding().WELDS_TOLD,
        "air_traps": [spot(t["place"]) for t in done["traps"]],
        "fills_last_at": spot((done.get("last") or {}).get("place")),
    }
    rows = summary.get("moments") or []
    if rows:
        now = rows[summary["moment"]]
        out["shown_moment"] = {
            "s": wc.sig(now["seconds"]),
            "filled_percent": round(100.0 * now["filled"], 1),
        }
    return out


def _type_results(study, case, summary, results, args):
    """study_results of a study without a safety factor: modes, load factors or temperatures."""
    from .. import workspaces_core as wc

    sim, rules, kind = _sim(), _rules(), _type(study)
    _state, head, words = _results_module().verdict(study, case=case)
    out = {
        "study": study.Label,
        "id": study.Name,
        "type": kind,
        "solved": True,
        "out_of_date": sim.out_of_date(study),
        "verdict": " ".join([head] + words),
    }
    if rules.has_modes(kind):
        rows = []
        for r in summary.get("modes") or []:
            row = {"mode": r["number"]}
            if kind == "modal":
                row.update(hz=wc.sig(r["hz"]), moves_as_a_whole=bool(r["rigid"]))
                if r.get("mass"):
                    row["mass_share_xyz"] = [round(float(m), 3) + 0.0 for m in r["mass"]]
            else:
                row["load_factor"] = wc.sig(r["factor"])
            rows.append(row)
        out["modes"] = rows
        if rules.is_mode(case):
            out["mode"] = rules.mode_number(case)
            out["shape_note"] = "a mode's shape has no size: its largest movement is 1"
    if args.get("at_hz"):
        found = _swings(study, rules.load_case_of(case))
        out["swings"] = [{"hz": hz, "most_mm": wc.sig(found.at(hz))} for hz in args["at_hz"]]
    if summary.get("shake"):
        done = summary["shake"]
        out["shake"] = {
            "hz": done["hz"],
            "swings_mm": wc.sig(done["most"]),
            "at_rest_mm": wc.sig(done["rest"]),
            "von_mises_mpa": wc.sig(done["stress"]),
            "safety_factor": wc.sig(done["safety"]) if done.get("safety") else None,
            "nearest_vibration_hz": wc.sig(done["nearest"]) if done.get("nearest") else None,
            "damping_percent": wc.sig(100.0 * done["damping"]),
        }
    if summary.get("heat"):
        out["heat"] = _heat(summary["heat"])
        out["units"] = "°C, kW/m2, °C/mm, W"
    if summary.get("cooling"):
        out.update(cooling_actions.results(study, summary))
    if summary.get("molding"):
        out["molding"] = _filled(study, summary)
        out["units"] = "s, MPa, %, ° between fronts, mm"
    elif summary.get("moments"):
        out["time_s"] = summary["moments"][summary["moment"]]["seconds"]
        out["moments"] = [
            {"s": wc.sig(r["seconds"]), "min": wc.sig(r["min"]), "max": wc.sig(r["max"])}
            for r in summary["moments"]
        ]
        settle = summary["settling"]
        out["settled"] = bool(settle["settled"])
        if settle.get("after") is not None:
            out["settles_after_s"] = wc.sig(settle["after"], 3)
        if args.get("reaches") is not None:
            asked = float(args["reaches"])
            out["reaches"], said = _reached(study, rules.load_case_of(case), asked)
            out["verdict"] += " " + said
    if len(sim.load_cases(study)) > 1:
        out["load_case"] = sim.case_label(study, rules.load_case_of(case))
        out["load_cases"] = [c["label"] for c in sim.load_cases(study)]
    adaptive = summary.get("adaptive")
    if adaptive:
        out["convergence"] = _convergence(study, adaptive)
    out.update(
        results=results,
        bodies=summary.get("bodies", {}),
        mesh=summary.get("mesh", {}),
        notes=summary.get("notes", []),
    )
    if summary.get("seconds") is not None:
        out["solve_seconds"] = round(float(summary["seconds"]), 1)
    text = out["verdict"]
    if out["out_of_date"]:
        text = "OUT OF DATE (the design or the study changed since the solve: solve again). " + text
    return json_result(out, text)


def _swings(study, case):
    """simulation_results.swings, or the reason why there are none."""
    try:
        return _results_module().swings(study, case)
    except _core().SimulationError as exc:
        raise UserError(str(exc))


def _reached(study, case, asked):
    """(numbers, sentence) of when a study's parts get to a temperature (°C)."""
    from .. import workspaces_core as wc

    time_core = _time_core()
    found = time_core.reached(*_results_module().history(study, case), asked)
    said = time_core.reached_sentence(found, asked, _results_module().heat_unit(study.Document))
    numbers = {
        "temperature": asked,
        "first_place_s": wc.sig(found["first"]) if found["first"] is not None else None,
        "everywhere_s": wc.sig(found["everywhere"]) if found["everywhere"] is not None else None,
    }
    return numbers, said


@action("delete_study")
def delete_study(ctx, args):
    sim = _sim()
    study = _study(ctx, args["study"], True)
    label = study.Label
    from ... import generative

    if generative.is_study(study):
        ctx.change(lambda: generative.delete_study(study))
        return bridge_core.result("Done: %s deleted with its constraints, loads and outcomes." % label)
    ctx.change(lambda: sim.delete_study(study))
    return bridge_core.result("Done: %s deleted with its constraints, loads and results." % label)


# == wave 8, ai-workspaces: the rest of SETUP and RESULTS for an AI ===============================
# study_probe, study_report, study_mesh, study_setup, edit_study_item, show_study_results (the
# catalogue's wave 8 block in catalog/simulate_tools.py). The numbers come from the RESULTS tab's
# own code (simulation_results.py, simulation_results_core.py), the setup's from simulation.py,
# the window's display from simulation_results_ui.py.
PROBE_DEFAULT = ("safety", "von_mises", "displacement")
PROBE_TYPES = {  # (of the types without a safety factor)
    "shake": ("displacement", "von_mises"),
    "modal": ("mode",),
    "buckling": ("mode",),
    "thermal": ("temperature", "heat_flux"),
    cooling_actions.KIND: ("temperature",),
    "thermal_stress": PROBE_DEFAULT + ("temperature",),
    "injection_molding": ("fill_time", "fill_confidence", "fill_pressure"),
}


def _results_module():
    from ... import simulation_results

    return simulation_results


def _results_core():
    from ... import simulation_results_core

    return simulation_results_core


def _solved(study):
    if not _sim().summary(study):
        raise UserError("%s has not been solved yet: call solve_study first." % study.Label)


def _case_solved(study, case):
    """A load case made after the solve has no results: said, instead of another case's."""
    sim = _sim()
    solved = sim.solved_cases(study)
    if case not in solved and case not in [_rules().load_case_of(c) for c in solved]:
        raise UserError(
            "Load case %s of %s has not been solved: call solve_study%s."
            % (
                sim.case_label(study, case),
                study.Label,
                " (or give load_case: %s has results)"
                % ", ".join(sim.case_label(study, c) for c in solved)
                if solved
                else "",
            )
        )


def _result_data(study, case=None):
    """The RESULTS tab's arrays of the study's last solve (simulation_results.ResultData)."""
    _solved(study)
    if not _rules().is_set(case or _sim().shown_case(study)):
        _case_solved(study, _sim().active_case(study))
    try:
        return _results_module().data(study, case=case)
    except _core().SimulationError as exc:
        raise UserError("Not done: %s" % exc)
    except ImportError:
        raise UserError("Reading results needs numpy, which this FreeCAD does not have.")


def _keys(args, kind):
    keys = list(args.get("results") or PROBE_TYPES.get(kind, PROBE_DEFAULT))
    known = _results_core().result_keys(kind)
    bad = [k for k in keys if k not in known]
    if bad:
        raise UserError("No result %s: the results are %s." % (", ".join(bad), ", ".join(known)))
    return keys


def _values(data, keys):
    out = {}
    for key in keys:
        try:
            out[key] = data.values(key)
        except _core().SimulationError:
            continue  # (a result this solve has none of: left out)
    return out


def _units(keys):
    rcore = _results_core()
    return {k: rcore.base_unit(k) or "-" for k in keys}


def _tolerance(data):
    """How far a mesh node may lie from a picked face and still be on it (mm)."""
    return max(1e-3, 2e-4 * float(data.diagonal or 0.0))


def _nearest_surface(data, at):
    """(node index, distance mm) of the surface node nearest to `at`."""
    import numpy as np

    nodes = data.surface["nodes"]
    if not len(nodes):
        return None, None
    gaps = np.linalg.norm(data.points[nodes] - np.asarray(at, dtype=float), axis=1)
    k = int(np.argmin(gaps))
    return int(nodes[k]), float(gaps[k])


def _probe_point(data, values, at):
    """Point Probes: the values at `at` inside the part (interpolated in its element). A point
    on a round face, just outside the straight-sided elements, takes the nearest surface node
    (what a Surface Probe shows); one farther out is outside the part."""
    from .. import workspaces_core as wc

    row = {"at": wc.point(at)}
    where = data.locate(at)
    if where is not None:
        row["inside"] = True
        row["values"] = {k: wc.sig(data.at(where, k)) for k in values}
        row["moved_mm"] = wc.point(data.moved(where))
        if None in row["values"].values() and _sim().summary(data.study).get("lattice"):
            row["note"] = "in a lattice: only the displacement is known there, no stress"
        return row
    node, gap = _nearest_surface(data, at)
    if node is not None and gap <= max(1.0, 0.01 * data.diagonal):
        row["inside"] = True
        row["nearest_node_mm"] = wc.sig(gap)
        row["values"] = {k: wc.sig(v[node]) for k, v in values.items()}
        row["moved_mm"] = wc.point(data.displacement[node])
        return row
    row["inside"] = False
    row["note"] = "outside the part (the nearest surface is %s mm away)" % wc.sig(gap, 3)
    return row


def _element_nodes(data, body, sub):
    """The mesh nodes on a picked face / edge / corner of a body; a whole body (sub ""): every
    node of its elements."""
    import numpy as np

    import Part

    from ... import bodies

    if not sub:
        found = data.bodies()
        index = next((k for k, b in enumerate(found) if b is body), None)
        if index is None:
            raise UserError("%s is not in the solved study." % body.Label)
        rows = np.flatnonzero(data.tet_bodies() == index)
        return np.unique(data.tets[rows].ravel())
    element = bodies.global_shape(body, copy=False).getElement(sub)
    tol = _tolerance(data)
    nodes = data.surface["nodes"]
    pts = data.points[nodes]
    box = element.BoundBox
    near = np.flatnonzero(
        (pts[:, 0] >= box.XMin - tol)
        & (pts[:, 0] <= box.XMax + tol)
        & (pts[:, 1] >= box.YMin - tol)
        & (pts[:, 1] <= box.YMax + tol)
        & (pts[:, 2] >= box.ZMin - tol)
        & (pts[:, 2] <= box.ZMax + tol)
    )
    if sub.startswith("Vertex"):
        node, _gap = _nearest_surface(data, tuple(element.Point))
        return np.asarray([node] if node is not None else [], dtype=np.int64)
    if sub.startswith("Face"):
        return _face_nodes(element, nodes, pts, near, tol)
    keep = []
    for k in near.tolist():
        try:
            if element.distToShape(Part.Vertex(*pts[k]))[0] <= tol:
                keep.append(int(nodes[k]))
        except Exception:
            continue
    return np.asarray(keep, dtype=np.int64)


def _face_nodes(face, nodes, pts, near, tol):
    """The surface nodes (of `near`) on a face: projected onto its surface, close to it and
    inside its outline (holes left out). Its surface's own projection and domain test, a few
    hundredths of a millisecond a node (a distance to the face took a millisecond)."""
    import numpy as np

    import FreeCAD as App
    import Part

    surface = face.Surface
    try:  # (a round face's angle may be given a turn away from the face's own range)
        period = surface.UPeriod() if surface.isUPeriodic() else None
    except Exception:
        period = None
    shifts = (0.0, period, -period) if period else (0.0,)
    keep = []
    for k in near.tolist():
        p = App.Vector(*pts[k])
        try:
            u, v = surface.parameter(p)
            if surface.value(u, v).distanceToPoint(p) > tol:
                continue
            if any(face.isPartOfDomain(u + s, v) for s in shifts):
                keep.append(int(nodes[k]))
            elif face.distToShape(Part.Vertex(p))[0] <= tol:
                keep.append(int(nodes[k]))  # (on the face's outline: a hole's rim, an edge)
        except Exception:  # (a surface that cannot project: the slow, sure way)
            try:
                if face.distToShape(Part.Vertex(p))[0] <= tol:
                    keep.append(int(nodes[k]))
            except Exception:
                continue
    return np.asarray(keep, dtype=np.int64)


def _over_time(study, data, rows, reaches):
    """Each probed point's temperature at every moment (its "over_time") and when it gets to
    `reaches`; the moments' times (s)."""
    from .. import workspaces_core as wc

    results_data, time_core = _results_module(), _time_core()
    case = _rules().load_case_of(data.case or _sim().shown_case(study))
    times, _fields = results_data.history(study, case)
    for row in rows:
        if not row["inside"]:
            continue
        where = data.locate(row["at"])
        if where is None:
            where = _nearest_surface(data, row["at"])[0]
        values = results_data.history_at(study, data, where)
        row["over_time"] = [wc.sig(v) for v in values]
        if reaches is not None:
            when = float(time_core.reach_times(times, [[v] for v in values], float(reaches))[0])
            row["reaches_after_s"] = wc.sig(when) if when == when else None
    return [wc.sig(t) for t in times]


def _no_count(stats):
    for row in stats.values():
        row.pop("count", None)
    return stats


@action("study_probe")
def study_probe(ctx, args):
    import numpy as np

    from .. import workspaces_core as wc

    study = _study(ctx, args.get("study"))
    _solved(study)
    data = _result_data(study, _shown(study, args))
    shown = _rules().shown_kind(_type(study), data.case or _sim().shown_case(study))
    stepped = _steps().is_stepped(study)
    if stepped:
        keys = _steps().result_keys(study, args.get("results"), _steps().DEFAULT)
    else:
        keys = _keys(args, shown)
    values = _values(data, keys)
    if not values:
        raise UserError("None of these results is in %s's last solve." % study.Label)
    out = {
        "study": study.Label,
        "id": study.Name,
        "out_of_date": _sim().out_of_date(study),
        "units": _units(values),
    }
    said = []
    if args.get("points"):
        rows = [_probe_point(data, values, p) for p in args["points"]]
        in_air = cooling_actions.in_air(study, rows)
        out["points"] = rows
        moment = _rules().is_moment(data.case or _sim().shown_case(study))
        if stepped:
            out["times"], note = _steps().over_time(
                study, data, rows, list(values), lambda at: _nearest_surface(data, at)[0]
            )
            if note:
                out["note"] = note
        elif moment and _type(study) != "injection_molding":
            out["times_s"] = _over_time(study, data, rows, args.get("reaches"))
        if args.get("at_hz"):
            found = _swings(study, _rules().load_case_of(data.case or _sim().shown_case(study)))
            for row in rows:
                where = data.locate(row["at"]) if row["inside"] else None
                if where is not None:
                    nodes, weights = data.straight()[where[0]], where[1]
                    row["swings_mm"] = [
                        wc.sig(float(found.at(hz, nodes, weights)[0])) for hz in args["at_hz"]
                    ]
        inside = len([r for r in rows if r["inside"]])
        said.append(
            "%d of %d point%s on the part" % (inside, len(rows), "" if len(rows) == 1 else "s")
        )
        if in_air:
            said.append("%d in the air" % in_air)
    if args.get("on"):
        groups = []
        for body, sub in _refs(ctx, args["on"], bodies_too=True):
            nodes = _element_nodes(data, body, sub)
            row = {"pick": "%s.%s" % (body.Label, sub) if sub else body.Label}
            row["nodes"] = int(len(nodes))
            if not len(nodes):
                row["note"] = "no mesh node lies on it: the design changed since the solve?"
            else:
                row["values"] = _no_count(
                    {k: wc.field_stats(v, data.points, nodes) for k, v in values.items()}
                )
            groups.append(row)
        out["on"] = groups
        said.append("%d pick%s" % (len(groups), "" if len(groups) == 1 else "s"))
    if args.get("section"):
        low, high = data.points.min(axis=0), data.points.max(axis=0)
        box = [float(c) for c in low] + [float(c) for c in high]
        try:
            origin, normal = wc.section(args["section"], box)
        except wc.CoreError as exc:
            raise UserError("Not done: %s." % exc)
        names = list(values)
        carry = np.column_stack([values[k] for k in names])
        tris, _vals, carried = _results_core().cut(
            data.points, values[names[0]], data.straight(), origin, normal, carry=carry
        )
        row = {"point": wc.point(origin), "normal": wc.point(normal), "triangles": int(len(tris))}
        if not len(tris):
            row["note"] = "the plane does not cut the part (it spans %s)" % ", ".join(
                "%s %s to %s" % (a, wc.sig(box[i], 4), wc.sig(box[i + 3], 4))
                for i, a in enumerate("xyz")
            )
        else:
            row["values"] = _no_count(
                {k: wc.triangle_stats(tris, carried[:, :, j]) for j, k in enumerate(names)}
            )
        out["section"] = row
        said.append("a section of %d triangles" % len(tris))
    if not said:
        raise UserError("Give points, on (picks) or section: where to read the results.")
    if stepped:
        now = _sim().summary(study, data.case or _sim().shown_case(study))
        out["moment"] = now["moments"][now["moment"]].get("label") or ""
        said.append("at %s" % out["moment"].lower())
    text = "Probes of %s: %s; units %s." % (
        study.Label,
        ", ".join(said),
        ", ".join("%s %s" % (k, u) for k, u in out["units"].items()),
    )
    if out["out_of_date"]:
        text = "OUT OF DATE (the design or the study changed since the solve: solve again). " + text
    return json_result(out, text, compact=True)


@action("study_report")
def study_report(ctx, args):
    import os

    from .document_actions import _check_overwrite

    study = _study(ctx, args.get("study"))
    _solved(study)
    results_data = _results_module()
    path = ctx.full_path(args["path"])
    if os.path.isdir(path):
        path = os.path.join(path, os.path.basename(results_data.default_report_path(study)))
    elif not path.lower().endswith((".html", ".htm")):
        path += ".html"
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        raise UserError(
            "The folder %s does not exist: make it first, or give another path." % folder
        )
    more = []
    for ident in args.get("more_studies") or []:
        other = _study(ctx, ident)
        _solved(other)
        if other is not study and other not in more:
            more.append(other)
    pictures = bool(args.get("pictures", False))
    if pictures and not ctx.host.gui:
        raise UserError(
            "pictures need the Fission 180 window: leave pictures out for the report alone."
        )
    _check_overwrite(ctx, path)
    lower, upper = _results_core().targets(args.get("target"), args.get("upper"))
    cover = {k: args[k] for k in ("summary", "project", "approver", "revision") if args.get(k)}
    try:
        if pictures:
            from ... import simulation_results_panels as panels

            session = _show_results(study)
            session.targets = (lower, upper)
            written = panels.write(
                session,
                path,
                args.get("title", ""),
                args.get("author", ""),
                pictures=True,
                studies=[study] + more,
                cover=cover,
            )
        else:
            written = results_data.write_report(
                study,
                path,
                args.get("title") or None,
                args.get("author", ""),
                (),
                lower,
                upper,
                cover=cover,
                more=[(s, ()) for s in more],
            )
    except _core().SimulationError as exc:
        raise UserError("Not done: %s" % exc)
    return bridge_core.result(
        "Written %s (%d kB): the report of %s%s: setup (materials, constraints, loads, mesh), "
        "%s%s."
        % (
            written,
            max(1, os.path.getsize(written) // 1024),
            study.Label,
            (" with %s" % ", ".join(s.Label for s in more)) if more else "",
            _report_holds(study, lower, upper),
            ", with pictures from the window" if pictures else "",
        )
    )


def _report_holds(study, lower, upper):
    """What the results part of a study's report says, by its type."""
    kind = _type(study)
    if kind == "modal" and _sim().settings(study)["shake"]:
        return "how far it swings and its stress at the frequency asked for, and its own frequencies"
    if kind == "modal":
        return "the frequencies with the share of the mass in each"
    if kind == "buckling":
        return "the load factors, and whether the loads buckle the part"
    if kind == "injection_molding":
        return "whether it fills, the pressure, clamp force, weight, weld lines and air traps, as an estimate"
    if _steps().is_stepped(study):
        return "every moment with its movement, stress and permanent strain, and the results at the one shown"
    if _sim().summary(study).get("moments"):
        return "the temperatures at every moment, and at the one shown the heat flux and the heat"
    if kind == "thermal":
        return "the temperatures and the heat flux, per body, and where the heat goes in and out"
    more = ", the temperatures and the heat flux" if kind == "thermal_stress" else ""
    return (
        "every result's minimum and maximum with where, per body, reaction forces%s, and the "
        "verdict against a safety factor target of %s to %s"
        % (more, _core().fmt(lower), _core().fmt(upper))
    )


def _show_results(study):
    """The study's results shown in the window, as the RESULTS tab shows them (Job Status's
    double-click: simulation_ui.open_results); its display Session returned."""
    from ... import simulation_results_ui as results_ui
    from ... import simulation_ui

    session = results_ui.current()
    if session is None or session.study is not study or not session.active:
        if not simulation_ui.open_results(study):
            raise UserError("The results of %s could not be shown in the window." % study.Label)
        session = results_ui.current()
    if session is None or session.study is not study:
        raise UserError("The results of %s could not be shown in the window." % study.Label)
    return session


def _look(ctx, view=None):
    """The window's camera at a standard view (or as it is), the whole part fitted in."""
    gui_view = ctx.host.view(ctx.doc)
    if gui_view is None:
        return
    from ... import front
    from .view_actions import still_camera

    try:
        with still_camera(gui_view):  # (at once: no camera animation going on after the call)
            if view:
                front.turn(gui_view, view, ctx.doc)
            gui_view.fitAll()
    except Exception as exc:
        from ... import warn

        warn("show_study_results: the view could not be fitted: %s" % exc)


def _seconds(start):
    import time

    return round(time.time() - start, 1)


@action("study_mesh")
def study_mesh(ctx, args):
    import time

    sim = _sim()
    study = _study(ctx, args.get("study"))
    if not sim.study_bodies(study):
        raise UserError("%s has no solid body to mesh." % study.Label)
    start = time.time()
    job = sim.Job(study, mesh_only=True)
    state = _wait(job, float(args.get("timeout", 600)), "meshing %s" % study.Label)
    if state != "done":
        raise UserError("No mesh: %s" % job.message)
    info = _mesh_info(sim.mesh_summary(study) or job.summary or {})
    info.pop("stale", None)
    took = _seconds(start)
    shown = False
    if args.get("show") and ctx.host.gui:
        from ... import simulation_solve_dialog

        shown = bool(simulation_solve_dialog.show_mesh(study))
    data = {"study": study.Label, "id": study.Name, "mesh": info, "seconds": took, "shown": shown}
    text = "Done: %s meshed (took %s s): %s nodes, %s elements%s.%s" % (
        study.Label,
        took,
        info.get("nodes", "?"),
        info.get("elements", "?"),
        (
            ", element edges %s to %s mm"
            % (_core().fmt(info["smallest"]), _core().fmt(info["largest"]))
            if info.get("smallest") is not None and info.get("largest") is not None
            else ""
        ),
        " Shown on the model." if shown else "",
    )
    if job.notes:
        text += " Notes: " + " ".join(job.notes)
    return json_result(data, text, compact=True)


def _mesh_info(info):
    """A mesh's statistics for an answer: lengths to 4 figures, no fingerprint."""
    from .. import workspaces_core as wc

    out = {}
    for key, value in (info or {}).items():
        if key in ("signature", "made"):  # (a fingerprint and a clock time: nothing to read)
            continue
        out[key] = wc.sig(value, 4) if isinstance(value, float) else value
    return out


def _item_row(item):
    """A constraint, load or mesh control as Load Case Attributes lists it."""
    sim = _sim()
    data = sim.item_data(item)
    options = dict(data["options"])
    try:
        options["vector"] = sim.current_options(item).get("vector")
    except _core().SimulationError:
        pass  # (what gave its direction is gone: the pre-check says so)
    options = {k: v for k, v in options.items() if v is not None}
    study = sim.study_of(item)
    if data["kind"] == "prescribed_translation":  # (null: free that way)
        options.update({axis: data["options"].get(axis) for axis in ("x", "y", "z")})
    curved = _steps().takes_curve(data["category"], data["kind"])
    if curved and study is not None and _steps().is_stepped(study):
        options["curve"] = _steps().curve_row(item)
    return {
        "id": item.Name,
        "label": item.Label,
        "category": data["category"],
        "kind": data["kind"],
        "what": _core().describe(data["category"], data["kind"], data["options"]),
        "on": _results_module()._picks_text(item),
        "options": options,
        "suppressed": bool(item.Suppressed),
        **({"at_mm": _spot(item)} if data["kind"] == _molding().LOCATION else {}),
    }


@action("study_setup")
def study_setup(ctx, args):
    sim = _sim()
    core = _core()
    study = _study(ctx, args.get("study"), True)
    lost = {i.Name for i in sim.lost_items(study)}
    rows = []
    for item in sim.items(study):
        row = _item_row(item)
        row["status"] = (
            "suppressed" if item.Suppressed else ("lost its faces" if item.Name in lost else "ok")
        )
        if sim.item_data(item).get("category") in ("constraint", "load"):
            row["load_case"] = sim.case_label(study, sim.case_of(item))
        rows.append(row)
    found = sim.study_bodies(study)
    materials = []
    for body in found:
        name, props, source = sim.study_material(study, body)
        materials.append(dict(_material_row(name, props, source), body=body.Label, id=body.Name))
        if _steps().is_stepped(study):
            materials[-1]["behaviour"] = _steps().behaviour_row(study, body)
    settings = sim.settings(study)
    tolerance = float(args.get("contact_tolerance", settings["contact_tolerance"]))
    moving = _steps().is_moving(study)
    if moving:
        contacts = _steps().pairs(study)
    elif "contact_tolerance" in args:
        contacts = _contacts_at(study, tolerance)
    else:
        contacts = [{"bodies": [a.Label, b.Label], "type": k} for a, b, k in sim.contacts(study)]
    motions = []
    for piece, centre, modes in sim.free_motions(study):
        size = 1.0
        try:
            from ... import bodies

            boxes = [bodies.global_shape(b, copy=False).BoundBox for b in piece]
            size = max(max(bx.DiagonalLength for bx in boxes), 1.0)
        except Exception:
            pass
        motions.append(
            {
                "bodies": [b.Label for b in piece],
                "held_by_nothing": len(modes) >= 6,
                "free": core.describe_free_modes(modes, size),
            }
        )
    gravity = settings["gravity"]
    out = {
        "study": study.Label,
        "id": study.Name,
        "type": _type(study),
        "solved": bool(sim.summary(study)),
        "out_of_date": sim.out_of_date(study),
        "bodies": [b.Label for b in found],
        "materials": materials,
        "items": rows,
        "load_cases": _cases_rows(study),
        "gravity": {"on": bool(gravity["on"]), "direction": gravity["direction"]},
        **(_steps().settings_row(settings, _type(study)) if _steps().is_stepped(study) else {}),
        "contact_tolerance_mm": tolerance,
        "contacts": contacts,
        "overlapping": [
            {"bodies": [a.Label, b.Label], "volume_mm3": round(v, 3)}
            for a, b, v in sim.overlaps(study)
        ],
        "touching_only_at_edge_or_corner": [
            {"bodies": [a.Label, b.Label], "where": k} for a, b, k in sim.slight_contacts(study)
        ],
        "free_motions": motions,
        "mesh": _mesh_info(sim.mesh_summary(study)),
    }
    if out["type"] == cooling_actions.KIND:
        return cooling_actions.setup(study, out)
    if out["type"] == shape_actions.KIND:
        out["shape"] = shape_actions.criteria(study)
    held = (
        "every body is held"
        if not motions
        else "%d piece%s free to fly, as an event allows (free_motions)"
        % (len(motions), " is" if len(motions) == 1 else "s are")
        if out["type"] == _steps().nl.EVENT
        else "%d piece%s can still move (free_motions)"
        % (
            len(motions),
            "" if len(motions) == 1 else "s",
        )
    )
    text = "%s: %d constraint%s and load%s, %d %s%s, %s." % (
        study.Label,
        len(rows),
        "" if len(rows) == 1 else "s",
        "" if len(rows) == 1 else "s",
        len(contacts),
        "pair of bodies that can meet (contacts)" if moving else "bonded contact",
        "" if moving or len(contacts) == 1 else "s",
        held,
    )
    return json_result(out, text, compact=True)


def _contacts_at(study, tolerance):
    """Automatic Contacts' Generate with another tolerance: the pairs of the study's bodies
    closer than `tolerance` mm (the same measure as the dialog's), with their gap."""
    from ... import bodies, body_gap

    shapes = []
    for body in _sim().study_bodies(study):
        try:
            shapes.append((body, bodies.global_shape(body, copy=False)))
        except Exception:
            continue
    rows = []
    for i, j, gap in body_gap.close_pairs([body_gap.Measured(s) for _b, s in shapes], tolerance):
        a, b = shapes[i][0], shapes[j][0]
        kind = _sim().contact_options(study, a, b)["type"]
        rows.append({"bodies": [a.Label, b.Label], "type": kind, "gap_mm": round(gap, 4)})
    return rows


def _item(ctx, study_ident, ident):
    sim = _sim()
    doc = ctx.need_doc()
    found = []
    for study in sim.studies(doc, every=True):
        if study_ident and study_ident not in (study.Name, study.Label):
            continue
        found += sim.items(study)
    for item in found:
        if ident in (item.Name, item.Label):
            return item
    raise UserError(
        "There is no constraint, load or mesh control %r: %s."
        % (
            ident,
            (
                ("they are %s" % ", ".join("%s (id %s)" % (i.Label, i.Name) for i in found))
                if found
                else "the studies have none yet"
            ),
        )
    )


_IN_OPTIONS = ("thermal", "motion", cooling_actions.FAMILY)  # (loads whose values come in options, on whole bodies)

def _edit_location(ctx, args, item):
    sim = _sim()
    wrong = sorted(set(args) - {"study", "item", "on", "point", "suppressed", "label"})
    if wrong:
        raise UserError("%s is an injection location: it has no %s." % (item.Label, ", ".join(wrong)))
    refs, at = None, None
    if "on" in args or "point" in args:
        refs = list(_refs(ctx, args["on"])) if "on" in args else []
        if len(refs) > 1:
            raise UserError("An injection location is one place: %d were picked." % len(refs))
        refs, at = _place(sim.study_of(item), refs, args.get("point"))
    elif "suppressed" not in args and "label" not in args:
        raise UserError("Give what to change: point, on, suppressed, label, or delete.")

    def work():
        sim.update_item(item, refs, {"at": at} if refs else None, args.get("suppressed"))
        if args.get("label"):
            item.Label = args["label"]

    try:
        ctx.change(work)
    except _core().SimulationError as exc:
        raise UserError("Not done: %s" % exc)
    row = _item_row(item)
    return json_result(
        row,
        "Done: %s is at %s mm%s."
        % (row["label"], _spot(item), " (suppressed)" if row["suppressed"] else ""),
        compact=True,
    )
@action("edit_study_item")
def edit_study_item(ctx, args):
    sim = _sim()
    item = _item(ctx, args.get("study"), args["item"])
    study = sim.study_of(item)
    label = item.Label
    if args.get("delete"):
        ctx.change(lambda: sim.delete_item(item))
        return bridge_core.result("Done: %s deleted from %s." % (label, study.Label))
    data = sim.item_data(item)
    category, kind = data["category"], data["kind"]
    opts = {}
    for key in ("magnitude", "size"):
        if key in args:
            opts[key] = float(args[key])
    for key in ("flip", "per_entity", "radial", "axial", "tangential"):
        if key in args:
            opts[key] = bool(args[key])
    for key in ("vector", "point"):
        if key in args:
            opts[key] = [float(c) for c in args[key]]
    if "options" in args:
        if _core().kind_info(category, kind).get("family") not in _IN_OPTIONS:
            raise UserError("options is for thermal and cooling loads and prescribed movements: %s is a %s." % (label, kind))
        opts.update(args["options"])
        if kind in cooling_actions.KINDS:
            opts = cooling_actions.options(kind, opts, data["options"])
    if "direction" in args:
        opts["direction"] = args["direction"]
    for axis in ("x", "y", "z"):
        if axis in args:
            moved = kind in ("displacement", "prescribed_translation")
            opts[axis] = args[axis] if moved else bool(args[axis])
    if kind == _molding().LOCATION:
        return _edit_location(ctx, args, item)
    known = set(_core().options(category, kind, {}))
    wrong = [k for k in opts if k not in known]
    if wrong:
        raise UserError(
            "%s is a %s: it has no %s (it has %s)."
            % (
                label,
                kind.replace("_", " "),
                ", ".join(wrong),
                ", ".join(sorted(known)) or "no options",
            )
        )
    whole = category == "mesh" or _core().kind_info(category, kind).get("family") in _IN_OPTIONS
    refs = _refs(ctx, args["on"], bodies_too=whole) if "on" in args else None
    given = {"suppressed", "label", "curve"} & set(args)
    if not opts and refs is None and not given:
        raise UserError("Give what to change: on, a value, curve, suppressed, label, or delete.")
    curve = _steps().curve(study, category, kind, args["curve"]) if "curve" in args else None

    def work():
        sim.update_item(item, refs, opts or None, args.get("suppressed"))
        if "curve" in args:
            _steps().steps.set_item_curve(item, curve)
        if args.get("label"):
            item.Label = args["label"]

    try:
        ctx.change(work)
    except _core().SimulationError as exc:
        raise UserError("Not done: %s" % exc)
    row = _item_row(item)
    return json_result(
        row,
        "Done: %s is now %s%s."
        % (row["label"], row["what"], " (suppressed)" if row["suppressed"] else ""),
        compact=True,
    )


@action("show_study_results")
def show_study_results(ctx, args):
    from .. import workspaces_core as wc

    rcore = _results_core()
    from ... import simulation_results_ui as results_ui

    # (read only for the design, so the bridge lets it through while the person works; but
    # opening the RESULTS tab would finish the person's open dialog: refused instead. A
    # sketch open with nothing running in it is not busy: the workspace switch finishes it,
    # as the workspace menu does: bridge_core.busy_decision)
    busy = ctx.host.busy()
    if busy:
        raise UserError(busy)
    if args.get("finish"):
        results_ui.finish_compare()
        results_ui.finish()
        return bridge_core.result("Done: Finish Results: the SETUP tab shows, the bodies are back.")
    study = _study(ctx, args.get("study"))
    _solved(study)
    if args.get("compare"):
        others = [_study(ctx, s) for s in args["compare"]]
        chosen = [study] + [s for s in others if s is not study]
        for one in chosen:
            _solved(one)
        _show_results(study)
        if not results_ui.start_compare(chosen):
            raise UserError("Compare needs two to four studies with results.")
        return bridge_core.result(
            "Done: %s compared side by side on one colour scale (render or screenshot shows "
            "them; finish true ends it)." % ", ".join(s.Label for s in chosen)
        )
    if results_ui.compare_on():
        results_ui.finish_compare()
    before = results_ui.current()
    opened = before is None or before.study is not study or not before.active
    chosen = args.get("mode") is not None or args.get("time") is not None
    mode = _shown(study, args) if chosen else None
    session = _show_results(study)
    if mode is not None:
        session.set_case(mode)
    if opened or args.get("view"):
        _look(ctx, args.get("view"))  # (the person sees the whole part, as the AI does)
    if "result" in args:
        if _steps().is_stepped(study):
            _steps().result_keys(study, [args["result"]], ())
        known = rcore.result_keys(session.kind)
        if args["result"] not in known:
            raise UserError(
                "No result %r in a %s study: the results are %s."
                % (args["result"], _core().study_type_title(_type(study)), ", ".join(known))
            )
        session.set_result(args["result"])
    if "deformation" in args:
        session.set_deformation(args["deformation"])
    for key, option in (
        ("mesh", "mesh"),
        ("wireframe", "wire"),
        ("undeformed_model", "ghost"),
        ("loads", "loads"),
        ("min_max", "minmax"),
    ):
        if key in args:
            session.set_option(option, bool(args[key]))
    if "legend_range" in args:
        if session.result == "safety" and args["legend_range"] is not None:
            raise UserError("Legend Min/Max is not for the safety factor (its scale is 0 to 15).")
        span = args["legend_range"]
        session.set_range(None if span is None else (float(span[0]), float(span[1])))
    if "slice" in args:
        spec = args["slice"]
        if spec is None or spec is False:
            session.set_slice(None)
        else:
            spec = dict(spec)
            if "normal" in spec:
                spec["axis"] = "face"
            spec.setdefault("axis", "x")
            if "point" in spec:
                normal = rcore.slice_normal(spec)
                spec["offset"] = sum(float(p) * n for p, n in zip(spec.pop("point"), normal))
            if "offset" not in spec:
                low, high = rcore.slice_range(spec, session.data.points)
                spec["offset"] = (low + high) / 2.0
            spec["style"] = spec.get("style", "clip")
            session.set_slice(spec)
    if "air" in args:
        cooling_actions.show_air(session, args["air"])
    if "iso_surface" in args:
        level = args["iso_surface"]
        if level is None or level is False:
            session.set_iso(None)
        elif level is True:
            session.set_iso(session.iso_level())
        else:
            session.set_iso(float(level))
    if "animate" in args:
        if session.time_bar is not None:
            if bool(args["animate"]) != session.time_bar.playing():
                session.time_bar.toggle()
        elif bool(args["animate"]) != bool(session.anim["shown"]):
            session.toggle_animation()
    lo, hi, _reverse = session.scale()
    state = {
        "study": study.Label,
        **(
            {
                "mode" if _rules().is_mode(_sim().shown_case(study)) else "moment": _sim().case_label(
                    study, _sim().shown_case(study)
                )
            }
            if _rules().is_set(_sim().shown_case(study))
            else {}
        ),
        "result": session.result,
        "unit": rcore.base_unit(session.result) or "-",
        "legend": [wc.sig(lo), wc.sig(hi)],
        "deformation": session.deformation,
        "drawn_times_true_size": wc.sig(session.factor()),
        "mesh": session.mesh,
        "wireframe": session.wire,
        "undeformed_model": session.ghost,
        "loads": session.loads,
        "min_max": session.minmax,
        "slice": session.slice,
        "iso_surface": wc.sig(session.iso_level()) if session.iso_on else None,
        **cooling_actions.shown_air(session),
        "animate": bool(session.anim["shown"]),
    }
    return json_result(
        state,
        "Done: %s shows %s (%s) in the window, %s. render or screenshot shows it; study_probe "
        "reads the numbers."
        % (
            study.Label,
            rcore.result_name(session.result),
            state["unit"],
            rcore.deformation_name(session.deformation),
        ),
        compact=True,
    )
