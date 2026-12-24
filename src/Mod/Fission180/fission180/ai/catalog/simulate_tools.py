# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools for simulation (beta 3, builder sim-core): set up a study, solve it, read its results.
Fusion's SIMULATION workspace (outline 7.18; the study types: study_kinds.py):
create_study, add_constraint, add_load, local_mesh_control, set_study_material,
study_settings, precheck_study, solve_study, study_results, delete_study. The work is in
fission180/ai/actions/simulate_actions.py, on the same engine as the workspace
(fission180/simulation.py). Pure Python."""

from ... import simulation_event_core as event
from ... import simulation_nonlinear_core as nl
from .. import study_kinds
from . import kit, shape_tools
from .kit import array, boolean, enum, free_object, number, positive, schema, step_ids, string
from .registry import define, example
from . import cooling_tools  # (Electronics Cooling: its study type, loads and settings)

CONNECTORS = ("rigid_connector", "bolt_connector")
# (the movements of the event studies: offered once such a study can be made)
MOTION_KINDS = ("prescribed_translation", "prescribed_rotation") if study_kinds.moving() else ()
CONSTRAINT_KINDS = (
    ("fixed", "pin", "frictionless", "displacement", "remote") + MOTION_KINDS + CONNECTORS
)
MASS_LOADS = ("linear_global", "angular_global", "point_mass", "point_mass_auto")
LOAD_KINDS = (
    "force",
    "pressure",
    "moment",
    "bearing",
    "remote_force",
    "remote_moment",
    "hydrostatic",
) + MASS_LOADS
THERMAL_LOADS = ("applied_temperature", "heat_source", "convection", "radiation", "internal_heat")
# (the speeds bodies start with: Event Simulation's)
START_LOADS = ("linear_velocity", "angular_velocity") if study_kinds.available(nl.EVENT) else ()
MOLDING = "injection_molding"
# (what only a fill estimate has: offered once such a study can be made)
MOLD_LOADS = ("injection_location",) if study_kinds.available(MOLDING) else ()
STUDY_KINDS = study_kinds.kinds()  # (the types that can be solved: simulation_core.STUDY_TYPES)
RESULT_KEYS = (
    "safety",
    "von_mises",
    "principal_1",
    "principal_3",
    "sxx",
    "syy",
    "szz",
    "sxy",
    "syz",
    "szx",
    "displacement",
    "dx",
    "dy",
    "dz",
    "strain",
    "contact_pressure",
)
TYPE_KEYS = (  # (the results of the other study types)
    "mode",
    "mode_x",
    "mode_y",
    "mode_z",
    "temperature",
    "heat_flux",
    "heat_flux_x",
    "heat_flux_y",
    "heat_flux_z",
    "gradient",
)
MOLD_KEYS = (
    (
        "fill_time",
        "fill_confidence",
        "fill_pressure",
        "solidified",
        "eject_time",
        "weld_lines",
        "air_traps",
        "wall_thickness",
    )
    if study_kinds.available(MOLDING)
    else ()
)
STEP_KEYS = ("plastic_strain",)  # (of the studies followed step by step)
EVENT_KEYS = ("velocity", "acceleration") if study_kinds.available(nl.EVENT) else ()
MOVING_NAMES = " or ".join(study_kinds.moving())  # (for the texts: "quasi_static or event")

PICKS_HELP = (
    'on: where it acts, a list of picks: {"face": selector}, {"edge": selector} or '
    '{"vertex": {"at": ...}} on a body, with "of": the body (or a step in it; default the '
    "active body). Every face / edge / corner a selector picks is used (give count)."
)


def _study():
    return string("the study's id or name (default: the newest study)")


def _load_case():
    return string("its load case (name; default: the active one)")


def _mode():
    return {
        "type": "integer",
        "minimum": 1,
        "description": "modal / buckling: which mode (default: the first that matters)",
    }


def _time():
    return number(
        "heat over time: the moment (s after the start) nearest to this; nonlinear_static: how far "
        "through its steps, 0 to 1"
        + study_kinds.when(nl.QUASI, "; quasi_static: in steps, 1.5 is half way through step 2")
        + study_kinds.when(nl.EVENT, "; event: s")
        + study_kinds.when(MOLDING, "; injection_molding: s after the start")
        + " (default: the one shown, at first the end)",
        minimum=0,
    )


CURVE_HELP = (
    "curve (nonlinear_static): how much of it is on along the steps, [[0, 0], [0.5, 1], [1, 0]]: rows "
    "of time 0 to 1 and share of its size; ramp, unload (on, and off again) or study (follows the "
    "study's own load_curve: the default)"
) + study_kinds.when(
    nl.QUASI,
    "; quasi_static: the time counts steps (1 = the end of step 1), [[0, 0], [1, 1], [2, 0]] pushes in step 1 "
    "and goes back in step 2 (unload); without one it comes on in step 1 and stays",
) + study_kinds.when(
    nl.EVENT,
    "; event: the time is in s; without one a movement goes evenly to the end of the event, a load or a "
    "velocity is whole from the start on",
)


def _curve(description):
    return {
        "type": ["string", "array"],
        "items": {"type": "array", "items": {"type": "number"}},
        "description": description,
    }


def _event_duration():
    return number("event: how long it is followed (s)", minimum=event.SHORTEST, maximum=event.LONGEST)


def _check_curve(value, name, problems, words=("ramp", "unload", "study")):
    """A load curve as a word or a table."""
    if value is None:
        return
    if isinstance(value, str):
        if value not in words:
            problems.append(
                "%s is %s or a table [[time, share], ...]" % (name, ", ".join(words))
            )
        return
    wrong = nl.curve_problem(value, float("inf"))
    if wrong:
        problems.append("%s: %s" % (name, wrong))


def _reaches():
    return number("heat over time: also when it reaches this temperature (°C)")


def _at_hz():
    return array(
        number("Hz", minimum=0),
        "a modal study solved with shake: how far it swings at these frequencies (no new solve)",
        1,
        50,
    )


def _picks(description):
    return array(free_object("a pick"), description, 1)


def _extra_family(args, problems, category, needed=()):
    """The connectors and mass loads: their options and what each pick is for ("as")."""
    from ... import simulation_core as core

    kind = args["kind"]
    info = core.kind_info(category, kind)
    unknown = sorted(set(args.get("options") or {}) - set(info["options"]))
    if unknown:
        problems.append(
            "options of a %s: %s; not %s"
            % (kind, ", ".join(info["options"]) or "none", ", ".join(unknown))
        )
    roles = info.get("roles")
    for i, pick in enumerate(args.get("on") or []):
        if roles and isinstance(pick, dict):
            role = pick.get("as", "body" if "body" in pick else "to")
            if role not in roles:
                problems.append("on[%d]: as is one of %s" % (i, ", ".join(roles)))
    if not args.get("on") and not info.get("optional"):
        problems.append("on is missing: what the %s is on" % kind)


def _extra_picks(args, problems, bodies_too=False):
    for i, pick in enumerate(args.get("on") or []):
        path = "on[%d]" % i
        if isinstance(pick, dict):
            pick = {k: v for k, v in pick.items() if k != "as"}
        if not isinstance(pick, dict):
            problems.append("%s must be a pick object: {face|edge|vertex: ..., of: body}" % path)
            continue
        if "body" in pick and not bodies_too:
            problems.append(
                "%s: a whole body is not a place for this; pick faces, edges or corners" % path
            )
            continue
        kit.check_body_pick(pick, path, problems)


def _extra_constraint(args, problems):
    kind = args.get("kind")
    _extra_picks(args, problems, bodies_too=kind in MOTION_KINDS)
    if "curve" in args and kind not in ("displacement",) + MOTION_KINDS:
        problems.append("curve is for a prescribed movement: what a constraint only holds has none")
    if kind in CONNECTORS:
        return _extra_family(args, problems, "constraint")
    if not args.get("on"):
        problems.append("on is missing: what the constraint holds")
    if kind in MOTION_KINDS:
        _check_curve(args.get("curve"), "curve", problems)
        given = args.get("options") or {}
        if kind == "prescribed_rotation" and "angle" not in given and "velocity" not in given:
            problems.append(
                "a prescribed rotation needs options {angle, axis, point}"
                + study_kinds.when(nl.EVENT, ", in an event study also velocity (rad/s) in place of angle")
            )
        if kind == "prescribed_translation" and not any(
            kit.is_type(args.get(axis), "number") for axis in ("x", "y", "z")
        ):
            problems.append("a prescribed translation needs x, y or z (mm; 0 holds it there)")
    if kind == "remote" or kind in MOTION_KINDS:
        return _extra_family(args, problems, "constraint")
    for axis in ("x", "y", "z"):
        if axis not in args:
            continue
        value = args[axis]
        if kind == "fixed" and not isinstance(value, bool):
            problems.append("%s must be true or false for a fixed constraint (held or free)" % axis)
        if kind == "displacement" and not (value is None or kit.is_type(value, "number")):
            problems.append(
                "%s must be a distance in mm (or null: free) for a prescribed displacement" % axis
            )
        if kind in ("pin", "frictionless"):
            problems.append("%s does not apply to a %s constraint" % (axis, kind))
    for key in ("radial", "axial", "tangential"):
        if key in args and kind != "pin":
            problems.append("%s only applies to a pin" % key)
    _check_curve(args.get("curve"), "curve", problems)
    if kind == "displacement" and not any(
        kit.is_type(args.get(axis), "number") for axis in ("x", "y", "z")
    ):
        problems.append("a prescribed displacement needs x, y or z (mm)")


# study_settings molding: what may be given, and the most of it (0: automatic, the plastic's own)
_MOLDING = {
    "injection_time": 600,
    "melt_temperature": 500,
    "mold_temperature": 500,
    "max_pressure": 500,
}


def _check_molding(opts, problems):
    if not isinstance(opts, dict):
        return
    for key, value in opts.items():
        if key == "opening":
            if value not in ("auto", "x", "y", "z"):
                problems.append("molding.opening is auto, x, y or z")
        elif key not in _MOLDING:
            problems.append(
                "molding has no %s: it takes %s, opening" % (key, ", ".join(_MOLDING))
            )
        elif not kit.is_type(value, "number") or not 0 <= value <= _MOLDING[key]:
            problems.append("molding.%s is a number from 0 to %d" % (key, _MOLDING[key]))
        elif key == "max_pressure" and value < 1:
            problems.append("molding.max_pressure is at least 1 MPa")


def _extra_settings(args, problems):
    _check_curve(args.get("load_curve"), "load_curve", problems, ("ramp", "unload"))
    _check_molding(args.get("molding"), problems)
    shape_tools.check_shape(args, problems)


def _extra_location(args, problems):
    """An injection location: a point of the part, or the middle of what is picked."""
    _extra_picks(args, problems)
    if "point" not in args and not args.get("on"):
        problems.append("an injection location needs point [x, y, z] (mm) or on (a pick)")
    for key in ("magnitude", "vector", "direction", "limit", "flip", "per_entity", "options"):
        if key in args:
            problems.append("%s does not apply to an injection location" % key)


def _extra_load(args, problems):
    kind = args.get("kind")
    if kind in MOLD_LOADS:
        return _extra_location(args, problems)
    thermal = kind in THERMAL_LOADS
    cooling = kind in cooling_tools.LOADS
    whole = thermal or cooling or kind == "point_mass_auto" or kind in START_LOADS
    _extra_picks(args, problems, bodies_too=whole)
    _check_curve(args.get("curve"), "curve", problems)
    if cooling:
        cooling_tools.problems(args, problems)
        return _extra_family(args, problems, "load")
    if thermal:
        for key in ("vector", "point", "direction", "limit", "flip"):
            if key in args:
                problems.append("%s does not apply to a thermal load" % key)
        if kind in ("applied_temperature", "convection", "radiation") and "magnitude" in args:
            problems.append("a %s takes options, not magnitude" % kind.replace("_", " "))
    if kind in START_LOADS:
        return _extra_start(args, problems)
    if thermal or kind in MASS_LOADS:
        return _extra_family(args, problems, "load")
    for key in ("on", "magnitude"):  # (0 is a magnitude)
        if args.get(key) in (None, [], ""):
            problems.append("%s is missing" % key)
    if kind == "remote_force" and "point" not in args:
        problems.append("a remote force needs point: where it acts from [x, y, z] (mm)")
    if kind == "hydrostatic" and "point" not in args:
        problems.append("a hydrostatic load needs point: any point of the fluid's surface (mm)")
    if "limit" in args and (kind != "force" or "point" not in args):
        problems.append("limit goes with a force and point, the middle of its circle on the face")
    if kind not in ("remote_force", "hydrostatic") and "point" in args and "limit" not in args:
        problems.append("point only applies to a remote force, a hydrostatic load or a limit")
    if kind == "hydrostatic" and args.get("direction") == "normal":
        problems.append("a hydrostatic load takes vector, the way down (default [0, 0, -1])")
    if kind in ("bearing", "remote_force", "remote_moment"):
        if args.get("direction") == "normal":
            problems.append("a %s takes a vector direction, not normal" % kind.replace("_", " "))
        if "vector" not in args:
            problems.append(
                "a %s needs vector: the direction it pushes [x, y, z]" % kind.replace("_", " ")
            )
    if kind == "pressure" and ("vector" in args or "direction" in args):
        problems.append("a pressure always pushes along the faces' normal: give no direction")
    if args.get("direction") == "vector" and "vector" not in args:
        problems.append("direction vector needs vector: [x, y, z]")
    if "per_entity" in args and kind not in ("force", "moment"):
        problems.append("per_entity only applies to a force or a moment")


def _extra_start(args, problems):
    """The speed a body starts with."""
    kind, given = args["kind"], args.get("options") or {}
    if "curve" in args:
        problems.append("%s has no curve: it is the speed at the start" % kind)
    for key in ("direction", "limit", "per_entity"):
        if key in args:
            problems.append("%s does not apply to %s" % (key, kind))
    if kind == "linear_velocity":
        if "vector" not in args and "vector" not in given:
            problems.append("linear_velocity needs vector: the speed [x, y, z] in mm/s")
        if "point" in args:
            problems.append("point does not apply to linear_velocity: the whole body has that speed")
    elif "velocity" not in given and "magnitude" not in args:
        problems.append("angular_velocity needs options {velocity (rad/s), axis [x, y, z], point}")
    _extra_family(args, problems, "load")


def _extra_mesh(args, problems):
    _extra_picks(args, problems, bodies_too=True)


define(
    "create_study",
    "New simulation study",
    "simulate",
    "SIMULATION > SETUP > STUDY > New Simulation Study",
    "Make a simulation study. type: " + study_kinds.long_text() + ". "
    "Then where a part is held "
    "(add_constraint), what pushes on it or heats it (add_load, or gravity in study_settings), "
    "solve_study and study_results. The study uses each body's physical material (change it "
    "for the study only with set_study_material) and the bodies as they are now; bodies "
    "that touch (or are closer than 0.1 mm) are glued"
    + (" (not in a study of type %s: there they meet, slide and part)" % MOVING_NAMES if MOTION_KINDS else "")
    + ". bodies: the bodies it simulates "
    "(default: every solid body of the design, shown or hidden; not the tools a Combine "
    "used up). A body with a lattice is solved as a softer solid (static_stress; even solidity, "
    "equal cells): pick the faces of the solid it was made in. How far it moves is right to about "
    "15 %; its walls' stress is NOT worked out: never call it strong enough. "
    "copy_of: a study to copy (the browser's Clone Study: its bodies, settings, materials, constraints, loads and mesh controls, no results; its type too), to try another "
    "material or load side by side. Answers the study's id. "
    + study_kinds.beyond_static()
    + " Materials are the same in every direction (set_study_material printed estimates a 3D "
    "print); results are a guide.",
    schema(
        {
            "type": enum(STUDY_KINDS, "what it finds out", default="static_stress"),
            "label": string('its name (default "Study N - Static Stress")'),
            "bodies": step_ids(
                "the bodies to simulate (default: every solid body, shown or hidden)"
            ),
            "copy_of": string("a study (id or name) to copy instead of starting empty"),
        }
    ),
    needs=("study_body",),
    id_base="Study",
    title_fn=lambda a: "AI: %s"
    % (
        "Clone study"
        if a.get("copy_of")
        else "New %s study" % str(a.get("type") or "static_stress").replace("_", " ")
    ),
    examples=[
        example({}, "a study of every body"),
        example({"label": "Bracket load", "bodies": ["Body"]}, "a study of one body"),
        example({"type": "modal"}, "at which frequencies it vibrates"),
        *(
            [example({"type": MOLDING, "bodies": ["Body"]}, "how a mold for it would fill")]
            if MOLD_KEYS
            else []
        ),
        example({"copy_of": "Study 1 - Static Stress", "label": "In steel"}, "a copy to change"),
    ],
)

define(
    "add_constraint",
    "Structural constraint",
    "simulate",
    "SIMULATION > SETUP > CONSTRAINTS > Structural Constraints",
    "Hold part of the model in a study (Fusion's structural constraints). kind: fixed (no "
    "movement; x / y / z false frees that design axis, a roller), pin (round faces only: "
    "radial keeps the hole's size and place, axial stops sliding along it, tangential stops "
    "turning about it; default radial and axial, so it can turn like a hinge), frictionless "
    "(faces: no movement across the face, free to slide along it: a symmetry plane or a "
    "smooth support), displacement (a prescribed displacement: x / y / z in mm, null = free), remote (faces as "
    "one, held from options.point [x, y, z]; options x..rz false: free). "
    + PICKS_HELP
    + " A model must be held so it cannot move or spin freely (six directions in all), or "
    "the solve fails with that reason. rigid_connector (as: anchor | to; options subtype "
    "rigid | interpolation) and bolt_connector (as: head = the hole's edge, nut; options "
    "subtype nut | threaded, diameter, preload none | axial | torque with force N or torque "
    "N mm) join parts and hold nothing (not in a nonlinear_static study). "
    + (
        "%s: prescribed_translation (on: faces, or a whole {body}; x / y / z in mm, left out = free, "
        "0 = held there) and prescribed_rotation (on: a rigid {body}; options angle in degrees, axis "
        "[x, y, z], point of the axis) move the parts. " % MOVING_NAMES
        if MOTION_KINDS
        else ""
    )
    + study_kinds.when(nl.QUASI, "In a quasi_static study every body needs a constraint. ")
    + study_kinds.when(
        nl.EVENT,
        "In an event study a body may fly free, and a movement can be a speed: options {by: velocity} makes "
        "x / y / z mm/s, options velocity (rad/s) in place of angle turns. ",
    )
    + "curve: how a prescribed movement comes on, as add_load says.",
    schema(
        {
            "study": _study(),
            "load_case": _load_case(),
            "kind": enum(CONSTRAINT_KINDS, "the kind of constraint"),
            "on": _picks("where it holds"),
            "x": {
                "type": ["boolean", "number", "null"],
                "description": "fixed: held along X (default true); displacement: mm or null",
            },
            "y": {
                "type": ["boolean", "number", "null"],
                "description": "fixed: held along Y (default true); displacement: mm or null",
            },
            "z": {
                "type": ["boolean", "number", "null"],
                "description": "fixed: held along Z (default true); displacement: mm or null",
            },
            "radial": boolean("pin: the hole keeps its size and place", default=True),
            "axial": boolean("pin: no sliding along the pin", default=True),
            "tangential": boolean("pin: no turning about the pin", default=False),
            "options": free_object("connectors, prescribed_rotation: their options"),
            "curve": _curve("prescribed movements: how they come on"),
            "label": string("its name (default: Fixed 1)"),
        },
        required=("kind",),
    ),
    extra=_extra_constraint,
    id_base="Constraint",
    title_fn=lambda a: "AI: %s constraint" % str(a.get("kind", "")).capitalize(),
    examples=[
        example(
            {"kind": "fixed", "on": [{"face": {"normal": [0, 0, -1], "count": 1}}]},
            "the bottom face held in place",
        ),
        example(
            {"kind": "pin", "on": [{"face": {"type": "cylinder", "radius": 3.25, "count": 2}}]},
            "two holes on pins that let the part turn",
        ),
        example(
            {
                "kind": "frictionless",
                "on": [{"face": {"normal": [0, -1, 0], "count": 1}, "of": "Body"}],
            },
            "a symmetry plane",
        ),
        example(
            {
                "kind": "displacement",
                "on": [{"face": {"normal": [1, 0, 0], "count": 1}}],
                "x": None,
                "y": None,
                "z": -0.5,
            },
            "the end face pushed 0.5 mm down",
        ),
    ]
    + (
        [
            example(
                {
                    "kind": "prescribed_translation",
                    "on": [{"body": "Body"}],
                    "x": 0,
                    "y": 0,
                    "z": -6,
                    "curve": [[0, 0], [1, 1], [2, 0]],
                },
                "quasi_static: a body pushed 6 mm down, then pulled out",
            )
        ]
        if MOTION_KINDS
        else []
    ),
)

define(
    "add_load",
    "Structural load",
    "simulate",
    "SIMULATION > SETUP > LOADS > Structural Loads / Thermal Loads",
    "Push on part of the model in a study (Fusion's structural loads). kind: force (N; "
    "direction normal pushes into each picked face, Fusion's default; vector gives "
    "[x, y, z]; several picks share the force by area unless per_entity gives each one the "
    "whole force), pressure (MPa, always into the faces; negative pulls), moment (N mm "
    "about the first face's normal or about vector, spread over the faces as a twist that "
    "keeps them deformable; per_entity: each face gets the whole moment), bearing (N, round "
    "faces: a pin or shaft pressing along vector, most in the middle of the loaded half and "
    "never pulling), remote_force (N along vector acting from point [x, y, z] mm, carried to "
    "the faces with its lever arm), remote_moment (N mm about vector, carried to the faces), "
    "hydrostatic (a fluid against the faces: magnitude is its density in kg/m3, water 1000; "
    "point is any point of its surface, vector the way down; the pressure grows with depth and "
    "is nothing above the surface). limit (mm): a force along vector only on the circle of that "
    "radius about point on one face (Fusion's Limit Target: a foot, a washer). flip reverses it. "
    + PICKS_HELP
    + " Gravity is in study_settings. By mass, needing densities: linear_global (magnitude "
    "mm/s2 along vector, on every body), angular_global (options velocity rad/s, acceleration "
    "rad/s2; axis through point along vector, or on = a round face), point_mass (options mass "
    "kg, at point, carried by on), point_mass_auto (on: the {body} it replaces and the faces "
    "that carry it). "
    + study_kinds.when(
        nl.EVENT,
        "The speed whole bodies have when an event starts (on: {body}): linear_velocity (vector is the speed in "
        "mm/s, [0, 0, -4429] after a fall of 1 m; drop_test does that), angular_velocity (options velocity "
        "rad/s, axis, point; without a point about the body's middle). ",
    )
    + "Thermal and Thermal Stress studies: applied_temperature (options "
    "temperature °C; faces, edges, corners or a {body}), heat_source (magnitude W, below 0 takes "
    "heat away; or options spread area with flux W/m2), convection (options film W/(m2 K): still "
    "air 5 to 25, a fan 25 to 250, water 100 to 10000; ambient °C; faces, or a {body}: its whole outside but for the "
    "faces with a heat load of their own, also when it gets more faces later), radiation (options "
    "emissivity 0 to 1, ambient °C; faces or a {body}), internal_heat (magnitude W made inside a {body}). "
    "Thermal takes only these. "
    + study_kinds.when(
        MOLDING,
        "injection_location (injection_molding studies only): where the plastic comes in, the part's "
        "nearest place to point (or on: the middle of a face or edge, a corner). ",
    )
    + cooling_tools.LOAD
    + CURVE_HELP[0].upper() + CURVE_HELP[1:] + "; not for loads by mass.",
    schema(
        {
            "study": _study(),
            "load_case": _load_case(),
            "kind": enum(LOAD_KINDS + START_LOADS + THERMAL_LOADS + MOLD_LOADS + cooling_tools.LOADS, "the kind of load"),
            "on": _picks("where it pushes"),
            "magnitude": number(
                "N (force, bearing, remote_force), MPa (pressure), N mm (moment, remote_moment), "
                "kg/m3 (hydrostatic) or W (heat_source, internal_heat)"
            ),
            "direction": enum(
                ("normal", "vector"),
                "force / moment: along the face's normal or along vector",
                default="normal",
            ),
            "vector": dict(kit.vector3("the direction [x, y, z] (design axes)")),
            "point": dict(
                kit.point3(
                    "remote_force: where it acts from; hydrostatic: a point of the fluid's "
                    "surface; with limit: the middle of the circle (mm)"
                )
            ),
            "limit": kit.positive("force: only within this radius of point (mm)"),
            "per_entity": boolean("force / moment: every pick gets the whole value", default=False),
            "options": free_object(
                "mass, thermal and cooling loads%s: their options" % study_kinds.when(nl.EVENT, ", speeds")
            ),
            "flip": boolean("reverse the direction", default=False),
            "curve": _curve(
                "nonlinear_static: how it comes on: [[time 0..1, share], ...], ramp, unload or study"
            ),
            "label": string("its name (default: Force 1)"),
        },
        required=("kind",),
    ),
    extra=_extra_load,
    id_base="Load",
    title_fn=lambda a: "AI: %s load" % str(a.get("kind", "")).replace("_", " ").capitalize(),
    examples=[
        example(
            {
                "kind": "force",
                "on": [{"face": {"normal": [0, 0, 1], "count": 1}}],
                "magnitude": 200,
                "direction": "vector",
                "vector": [0, 0, -1],
            },
            "200 N pressing down on the top face",
        ),
        example(
            {
                "kind": "pressure",
                "on": [{"face": {"type": "cylinder", "count": 1}}],
                "magnitude": 2,
            },
            "2 MPa inside a bore",
        ),
        example(
            {
                "kind": "moment",
                "on": [{"face": {"normal": [0, 0, 1], "count": 1}}],
                "magnitude": 5000,
            },
            "5 N m twisting the end of a shaft about its axis",
        ),
        example(
            {
                "kind": "bearing",
                "on": [{"face": {"type": "cylinder", "count": 1}}],
                "magnitude": 1000,
                "vector": [0, 0, 1],
            },
            "a pin pulling a lug's hole upward with 1 kN",
        ),
        example(
            {
                "kind": "remote_force",
                "on": [{"face": {"normal": [1, 0, 0], "count": 1}}],
                "magnitude": 100,
                "vector": [0, 0, -1],
                "point": [150, 5, 5],
            },
            "100 N hanging 50 mm beyond the end face",
        ),
        example(
            {
                "kind": "force",
                "on": [{"face": {"normal": [0, 0, 1], "count": 1}}],
                "magnitude": 50,
                "vector": [0, 0, -1],
                "limit": 4,
                "point": [20, 10, 10],
            },
            "50 N on an 8 mm wide spot of the top face",
        ),
        example(
            {
                "kind": "convection",
                "on": [{"face": {"normal": [0, 0, 1], "count": 1}}],
                "options": {"film": 10, "ambient": 25},
            },
            "still room air over the top face",
        ),
        example(
            {"kind": "convection", "on": [{"body": "Extrude1"}], "options": {"film": 40}},
            "a small fan blowing over a whole heat sink",
        ),
    ],
)

if START_LOADS:
    define(
        "drop_test",
        "Drop test",
        "simulate",
        "SIMULATION > SETUP > LOADS > Drop Test",
        "Set an event study up as a fall from height (mm) onto a floor, one undo step; a new study of every body "
        "when there is none and none is named. Only the hit is followed, never the fall: every body starts just "
        "above the floor with the speed sqrt(2 g height) along direction (default: the study's gravity, down "
        "-Z), gravity on. floor: a body that is the floor (default: a plate made under the lowest point); it is "
        "rigid and held. The part lands as it stands in the design: turn it first, or give another direction, "
        "for a corner or an edge, which is stressed far more than a flat face. Called again it replaces what it "
        "made. event_duration: how long the hit is followed (s; a new study's is 0.001). Then set_study_material, "
        "study_settings mesh_size, solve_study (it can take many minutes); study_results says how hard and how "
        "long it hits, and when event_duration was too short. A part that breaks is not followed: what is "
        "stressed past its strength counts as broken.",
        schema(
            {
                "study": string("an event study's id or name (default: the newest one, or a new one)"),
                "height": positive("how far it falls (mm)", maximum=event.HIGHEST_DROP),
                "direction": dict(kit.vector3("which way it falls [x, y, z] (default: down, -Z)")),
                "floor": string("a body to fall on (default: a plate is made)"),
                "event_duration": _event_duration(),
            },
            required=("height",),
        ),
        needs=("study_body",),
        id_base="DropTest",
        title_fn=lambda a: "AI: Drop Test",
        examples=[example({"height": 1000}, "a fall of 1 m onto a hard floor")],
    )

define(
    "local_mesh_control",
    "Local mesh control",
    "simulate",
    "SIMULATION > SETUP > MANAGE > Local Mesh Control",
    "Make the mesh finer (smaller elements, size in mm) on picked faces, edges or whole "
    "bodies of a study, blending back into the study's element size: where the stress "
    "matters (a hole, a fillet in a corner). "
    + PICKS_HELP
    + ' A whole body: {"body": id}.',
    schema(
        {
            "study": _study(),
            "on": _picks("where the mesh is finer"),
            "size": positive("the element size there (mm)"),
            "label": string("its name (default: Local Mesh Control 1...)"),
        },
        required=("on", "size"),
    ),
    extra=_extra_mesh,
    id_base="MeshControl",
    title_fn=lambda a: "AI: Local mesh control",
    examples=[
        example(
            {"on": [{"face": {"type": "cylinder", "count": 2}}], "size": 0.5},
            "0.5 mm elements in two holes",
        ),
    ],
)


def _extra_material(args, problems):
    asked = args.get("behaviour")
    if not isinstance(asked, dict):
        return
    models = [key for key, _title in nl.MODELS] + (["rigid"] if study_kinds.moving() else [])
    model = asked.get("model")
    if model not in models:
        problems.append("behaviour.model is one of %s" % ", ".join(models))
        return
    fits = [key for key, _title, _unit in nl.NUMBERS.get(model, ())]
    if model == "curve":
        fits.append("table")
        if not asked.get("table"):
            problems.append("behaviour of model curve needs table: [[true stress MPa, plastic strain], ...]")
    wrong = sorted(set(asked) - set(fits) - {"model"})
    if wrong:
        problems.append(
            "behaviour of model %s takes %s; not %s"
            % (model, ", ".join(fits) or "no numbers", ", ".join(wrong))
        )
    for key in fits:
        if key != "table" and key in asked and not kit.is_type(asked[key], "number"):
            problems.append("behaviour.%s must be a number" % key)


define(
    "set_study_material",
    "Study material",
    "simulate",
    "SIMULATION > SETUP > MATERIALS > Study Materials",
    "Choose the material a body is made of in one study only (Fusion's Study Materials; the "
    "design keeps its own): material is a key of the material library (steel, stainless, "
    "iron, aluminium, aluminium_6061, copper, titanium, abs, pla, pet, nylon, polycarbonate, "
    "acetal, acrylic, polypropylene, ptfe, peek, wood, glass) or same_as_model to go back to "
    "the body's physical material. safety_basis: what this body's safety factor "
    "divides (study_settings sets it for every body; yield: yield strength / von Mises, Fusion's default; ultimate: ultimate "
    "tensile strength / 1st principal stress, or the 3rd where the part is pushed together "
    "harder than pulled). printed: the body is 3D-printed (FDM) in this study: infill %, walls, line_width "
    "mm, layers (solid ones on top and as many below), layer_height mm, direction (what was up on the "
    "printer; a print is weakest pulled along it); what is left out stays as it was, or 20 %, 3 of "
    "0.45 mm, 5 of 0.2 mm, Z; {on: false}: solid again. Its stiffness, strength and weight are then an "
    "ESTIMATE from published tests: say so. behaviour, in a nonlinear_static study: what the material "
    "does past small movements. {model: auto} (default) goes by its data: a metal or plastic with a "
    "yield strength yields, a rubber stretches, the rest springs back; elastic never yields; plastic "
    "{yield MPa, tangent MPa: the slope past it, 0 = level}, what is left out from the material; curve "
    "{table: [[true stress MPa, plastic strain], ...], the first at strain 0}; neo_hooke {c10 MPa, d1 "
    "1/MPa} and mooney {c10, c01, d1}, rubbers (d1 = 2 / bulk modulus: small hardly changes volume)"
    + (
        "; in a study of type %s also rigid: the body moves but does not bend (faster: a stiff tool, a steel "
        "pin in plastic), any other model lets it bend again" % MOVING_NAMES
        if MOTION_KINDS
        else ""
    )
    + ". "
    "Answers the values the study uses (E, "
    "Poisson's ratio, density, yield and ultimate strength; for a thermal study conductivity "
    "and expansion).",
    schema(
        {
            "study": _study(),
            "body": string("the body (or a step in it)"),
            "material": string("a material key, or same_as_model"),
            "safety_basis": enum(("yield", "ultimate"), "what the safety factor divides"),
            "printed": kit.obj(
                {
                    "on": boolean("false: solid again"),
                    "infill": number("%", minimum=0, maximum=100),
                    "walls": kit.integer("walls round each layer", minimum=0, maximum=100),
                    "line_width": number("mm", above=0, maximum=5),
                    "layers": kit.integer("solid ones on top, and below", minimum=0, maximum=1000),
                    "layer_height": number("mm", above=0, maximum=5),
                    "direction": kit.vector3("up on the printer [x, y, z]"),
                },
                description="3D-printed, with these settings ({}: the usual ones)",
            ),
            "behaviour": free_object(
                "nonlinear_static: {model: auto | elastic | plastic | curve | neo_hooke | mooney, and its "
                "numbers yield, tangent, c10, c01, d1, table}"
                + ("; %s: also rigid" % MOVING_NAMES if MOTION_KINDS else "")
            ),
        },
        required=("body",),
    ),
    extra=_extra_material,
    id_base="StudyMaterial",
    title_fn=lambda a: "AI: Study material",
    examples=[
        example({"body": "Body", "material": "aluminium_6061"}, "this study in aluminium 6061"),
        example({"body": "Body", "material": "same_as_model"}, "back to the body's material"),
        example(
            {"body": "Body", "behaviour": {"model": "plastic", "yield": 250, "tangent": 1000}},
            "nonlinear_static: it yields at 250 MPa",
        ),
        example(
            {"body": "Body", "material": "petg", "printed": {"infill": 30, "walls": 4}},
            "printed in PETG, 30 % infill, 4 walls",
        ),
    ],
)

define(
    "study_settings",
    "Study settings",
    "simulate",
    "SIMULATION > SETUP > MANAGE > Settings",
    "Read or change a study's settings; with none given it answers them all. mesh_size: "
    "average element size in % of the model's size (default 10, Fusion's; smaller is finer "
    "and slower), or mesh_size_mm as a length; element_order parabolic (default, more "
    "accurate) or linear; curved_elements; gravity on / off (off by default) and "
    "gravity_direction; remove_rigid_body_modes: for a model held by nothing whose loads "
    "balance (off by default); contact_tolerance: bodies closer than this (mm, default 0.1) "
    "touch; contact_type: the contact touching bodies get (not in event studies; Fusion's automatic contacts: "
    "bonded = glued, the default; separation = may open and slide; sliding = slides, never "
    "opens; rough = may open, never slides; no_contact = no force between them; "
    "offset_bonded = glued, and bodies with a gap up to offset_search glued across it); "
    "offset_search: Offset Bonded's search distance (mm, default 1); contacts: "
    "a type for one pair ([{bodies: [a, b], type, friction}], Fusion's Contact Manager; "
    "automatic = back to contact_type; friction for separation only; offset_bonded also for "
    "two bodies with a gap within offset_search); thin_walls: elements at "
    "most twice a thin wall's thickness (on); safety_basis yield / ultimate for every body "
    "(set_study_material sets one body's; per_body = they differ); keep_results: keep the mesh and results in the "
    "design file (on; off keeps only the numbers, the file stays small); adaptive_refinement "
    "(Fusion's Adaptive Mesh Refinement, none by default): solve, refine where the stress "
    "changes the most, solve again until the peak von Mises stress changes by less than "
    "10 / 5 / 2 % (low / medium / high; a modal study watches its lowest frequency, a thermal one its "
    "range of temperatures; not for buckling or heat over time). modes: how many modes a modal (8) "
    "or buckling (3) study finds; preload: a modal study pulled or pressed by its loads vibrates "
    "faster or slower (off); frequency_range [lowest, highest] Hz of a modal study (0: no limit); "
    "stress_free_temperature (°C, 25): where a thermal_stress study has no stress; heat_over_time: a "
    "thermal study finds how the temperatures change from the start on instead of where they end up (it "
    "then needs no way out for the heat; tens of seconds to minutes to solve); shake: a modal study also "
    "answers how far the held part swings, and its stress, at one frequency (a motor's turns a minute / "
    "60); "
    + shape_tools.SETTINGS + cooling_tools.SETTINGS
    + study_kinds.when(MOLDING, "molding: an injection_molding study's Process Settings; ")
    + "steps: a nonlinear_static study keeps its results at this many even moments (10; each is a part of "
    "the load, the solver takes smaller steps where it needs them); load_curve: how its loads come on over them: "
    "ramp (default), unload (on by half way, then off: what stays bent?) or a table [[time 0 to 1, share], ...] "
    "(below 0 pushes the other way); gravity follows it too. "
    + (
        "In a study of type %s every two bodies can meet, slide and part, touching or not at the start: "
        "nothing has to be set. friction (0.1) is for all of them; contacts changes one pair: separation with "
        "a friction of its own, bonded (only bodies that touch at the start) or no_contact (they pass "
        "through each other). " % MOVING_NAMES
        if MOTION_KINDS
        else ""
    )
    + study_kinds.when(nl.QUASI, "step_intervals: results a quasi_static study keeps per step (10). ")
    + study_kinds.when(
        nl.EVENT,
        "event_duration: how long an event is followed, in s (0.001): the time to solve grows with it, so only "
        "the hit, never the fall before it; study_results says when parts still touch at its end (then double "
        "it). event_intervals: results kept in it (20). event_damping [alpha 1/s, beta s], Rayleigh damping "
        "([0, 0]: none, the default). ",
    ),
    schema(
        {
            "study": _study(),
            "mesh_size": number(
                "average element size, % of the model size", minimum=0.5, maximum=50
            ),
            "mesh_size_mm": number("average element size in mm (0: use mesh_size)", minimum=0),
            "element_order": enum(("parabolic", "linear"), "element order"),
            "curved_elements": boolean("parabolic elements follow curved faces"),
            "simplify": {
                "type": "array",
                "items": {"type": "object"},
                "description": "SIMPLIFY: what this study does without (the design keeps it): "
                '[{"step": id}, {"face": selector, "of": body}]; [] = nothing',
            },
            "replace_with_primitives": {
                "type": "array",
                "description": "SIMPLIFY > Replace with Primitives: a plain solid stands for "
                "bodies in this study (all its replacements; [] = none)",
                "items": {
                    "type": "object",
                    "properties": {
                        "bodies": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "one or more, replaced by one solid (the first one's "
                            "material)",
                        },
                        "shape": enum(("box", "cylinder", "sphere"), "its shape"),
                        "axis": enum(
                            ("auto", "x", "y", "z"), "the cylinder's (auto: the best fit)"
                        ),
                        "size": {
                            "type": "array",
                            "items": {"type": "number"},
                            "description": "mm: box [x, y, z], cylinder [diameter, height], "
                            "sphere [diameter]; 0 or left out: round the bodies",
                        },
                    },
                    "required": ["bodies", "shape"],
                },
            },
            **cooling_tools.AIRFLOW,
            "gravity": boolean("switch gravity on or off"),
            "gravity_direction": dict(kit.vector3("which way gravity pulls [x, y, z]")),
            "remove_rigid_body_modes": boolean("hold free pieces whose loads balance"),
            "contact_tolerance": number(
                "bodies closer than this touch (mm)", minimum=0, maximum=10
            ),
            "contact_type": enum(
                ("bonded", "separation", "sliding", "rough", "no_contact", "offset_bonded"),
                "the contact touching bodies get",
            ),
            "offset_search": number(
                "Offset Bonded's search distance: bodies with a gap up to this are glued "
                "across it (mm)",
                minimum=0,
                maximum=100,
            ),
            "contacts": {
                "type": "array",
                "description": "a contact type for a pair of bodies (Contact Manager)",
                "items": {
                    "type": "object",
                    "properties": {
                        "bodies": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "the two bodies",
                        },
                        "type": {
                            "type": "string",
                            "enum": [
                                "automatic",
                                "bonded",
                                "separation",
                                "sliding",
                                "rough",
                                "no_contact",
                                "offset_bonded",
                            ],
                        },
                        "friction": {
                            "type": "number",
                            "minimum": 0,
                            "maximum": 10,
                            "description": "separation's friction coefficient (0: none)",
                        },
                        "penetration": {
                            "type": "string",
                            "enum": ["symmetric", "unsymmetric"],
                            "description": "separation / rough: symmetric (default) keeps "
                            "either body out of the other, unsymmetric only the second",
                        },
                    },
                    "required": ["bodies", "type"],
                },
            },
            "thin_walls": boolean("elements at most twice a thin wall's thickness"),
            "safety_basis": enum(("yield", "ultimate"), "what the safety factor divides"),
            "keep_results": boolean("keep the mesh and results in the design file"),
            "adaptive_refinement": enum(
                ("none", "low", "medium", "high"),
                "solve again on a mesh made finer where the stress changes the most, until "
                "the peak stress settles (low 2, medium 4, high 6 solves at most)",
            ),
            "modes": {
                "type": "integer",
                "minimum": 1,
                "maximum": 100,
                "description": "modal / buckling: how many modes to find",
            },
            "preload": boolean("modal: with the stress of its loads"),
            "frequency_range": {
                "type": "array",
                "items": {"type": "number", "minimum": 0},
                "minItems": 2,
                "maxItems": 2,
                "description": "modal: only modes between these (Hz; 0: no limit)",
            },
            "stress_free_temperature": number("thermal_stress: °C at which it has no stress"),
            "steps": kit.integer(
                "nonlinear_static: at how many even moments the results are kept",
                minimum=nl.LEAST_RESULTS,
                maximum=nl.MOST_RESULTS,
            ),
            "load_curve": _curve("nonlinear_static: ramp, unload or [[time 0..1, share of the load], ...]"),
            **(
                {"friction": number("event studies: of all bodies that meet", minimum=0, maximum=10)}
                if MOTION_KINDS
                else {}
            ),
            **(
                {
                    "step_intervals": kit.integer(
                        "quasi_static: results kept in every step", minimum=1, maximum=100
                    )
                }
                if study_kinds.available(nl.QUASI)
                else {}
            ),
            **(
                {
                    "event_duration": _event_duration(),
                    "event_intervals": kit.integer("event: results kept in it", minimum=1, maximum=100),
                    "event_damping": {
                        "type": "array",
                        "items": {"type": "number", "minimum": 0},
                        "minItems": 2,
                        "maxItems": 2,
                        "description": "event: Rayleigh damping [alpha 1/s, beta s]; [0, 0]: none",
                    },
                }
                if study_kinds.available(nl.EVENT)
                else {}
            ),
            "shake": {
                "type": ["object", "boolean"],
                "description": "modal: the steady swinging at a frequency, with what is given of "
                "these; true / false: on / off",
                "properties": {
                    "hz": {"type": "number", "minimum": 0.001, "description": "how often a second (50)"},
                    "damping": {
                        "type": "number",
                        "minimum": 0.01,
                        "maximum": 99,
                        "description": "% (2): metal 0.1 to 1, bolted 2 to 4, plastic 2 to 6",
                    },
                    "by": {
                        "type": "string",
                        "enum": ["loads", "holding"],
                        "description": "loads: its loads swing, their sizes the largest of the "
                        "swing (default); holding: its constraints shake",
                    },
                    "g": {
                        "type": "number",
                        "minimum": 0,
                        "description": "holding: its largest acceleration (1 = 9.81 m/s2)",
                    },
                    "direction": dict(kit.vector3("holding: which way it shakes")),
                },
            },
            **shape_tools.SETTING,
            **(
                {
                    "molding": free_object(
                        "injection_molding: injection_time s, melt_temperature and mold_temperature °C (0: "
                        "automatic), max_pressure MPa of the machine (180), opening auto | x | y | z"
                    )
                }
                if MOLD_LOADS
                else {}
            ),
            "heat_over_time": {
                "type": ["object", "boolean"],
                "description": "thermal: the temperatures over time, with what is given of these; "
                "true / false: on / off",
                "properties": {
                    "start_temperature": {
                        "type": "number",
                        "description": "°C, of the whole model at the start (20)",
                    },
                    "duration": {
                        "type": "number",
                        "minimum": 0.01,
                        "description": "seconds to follow it (600)",
                    },
                    "moments": {
                        "type": "integer",
                        "minimum": 2,
                        "maximum": 100,
                        "description": "at how many even times the results are kept (20)",
                    },
                },
            },
        }
    ),
    extra=_extra_settings,
    id_base="StudySettings",
    title_fn=lambda a: "AI: Study settings",
    examples=[
        example({}, "the settings as they are"),
        example({"mesh_size": 5, "gravity": True}, "a finer mesh and gravity on"),
        example(
            {"contacts": [{"bodies": ["Lid", "Box"], "type": "separation"}]},
            "the lid may lift off the box",
        ),
        example({"steps": 20, "load_curve": "unload"}, "nonlinear_static: loaded, then let go"),
    ],
)

define(
    "load_case",
    "Load case",
    "simulate",
    "SIMULATION > SETUP browser > Load Case (right-click)",
    "Fusion's load cases: one study can hold several sets of constraints and "
    "loads (load cases) that share its bodies, materials, contacts and mesh; solve_study "
    "solves every one, study_results answers one at a time. action: list (the cases, which "
    "is active, their constraints and loads), new (an empty case, made active: add_constraint "
    "and add_load then go into it), clone (a copy of load_case with its constraints and "
    "loads), rename (load_case to name), delete (load_case with its items; a study keeps "
    "one), activate (load_case becomes the active one: the window's setup and results show "
    "it).",
    schema(
        {
            "study": _study(),
            "action": enum(("list", "new", "clone", "rename", "delete", "activate"), "what to do"),
            "load_case": string("the load case (name or id; default: the active one)"),
            "name": string("new / clone / rename: its name (default: Load Case N)"),
        },
        ["action"],
    ),
    title_fn=lambda a: "AI: %s load case" % str(a.get("action", "")).capitalize(),
    examples=[
        example({"action": "new", "name": "Lifted"}, "a second load case"),
        example({"action": "list"}, "the load cases"),
    ],
)

define(
    "precheck_study",
    "Pre-check study",
    "simulate",
    "SIMULATION > SETUP > SOLVE > Pre-check",
    "Check a study before solving it, like Fusion's Pre-check traffic light: ready (green), "
    "caution (yellow: it solves, but read the warnings) or cannot solve (red: what to fix), "
    "with every message as a sentence: missing constraints or loads, materials without the "
    "values a stress study needs, constraints or loads whose faces are gone, bodies that "
    "would fly away, bodies that overlap.",
    schema({"study": _study()}),
    changes=False,
    examples=[example({}, "is the newest study ready to solve?")],
)

define(
    "solve_study",
    "Solve study",
    "simulate",
    "SIMULATION > SETUP > SOLVE > Solve",
    "Solve a study on this computer (Gmsh meshes it, CalculiX solves it; Fusion solves in "
    "Autodesk's cloud): 2 to 20 s for a simple part at the default mesh, minutes for a fine "
    "mesh, adaptive refinement or a part of thousands of faces (study_mesh first tells the "
    "node count: about 1 s per 10,000 nodes); Fission 180 waits until it is done (timeout, "
    "seconds: then it gives up) and says how long it took."
    + study_kinds.when(
        nl.EVENT, " An event study can take many minutes: a coarse mesh and a short event_duration first."
    )
    + " Answers the main numbers: the "
    "lowest safety factor and where, the largest von Mises stress and displacement, the mesh "
    "size; for a nonlinear_static study what happened on the way; for the other types the frequencies, load factors or temperatures; study_results has "
    "everything. A solve is not an undo step; the last results stay "
    "when it fails. " + shape_tools.SOLVE,
    schema(
        {
            "study": _study(),
            "timeout": positive(
                "give up after this many seconds" + study_kinds.when(nl.EVENT, " (an event study: 7200)"),
                default=600,
                maximum=7200,
            ),
        }
    ),
    title_fn=lambda a: "AI: Solve study",
    examples=[example({}, "solve the newest study")],
)

define(
    "solve_configurations",
    "Solve configurations",
    "simulate",
    "SIMULATION > SETUP > SOLVE > Solve Configurations",
    "Which size is strong enough: solve a study for every configuration of the design and compare "
    "them. One table: each configuration's (or only those named) mass (kg) and the "
    "study's main numbers (static and thermal stress: lowest safety factor, largest von Mises "
    "stress MPa, largest displacement mm; modal: lowest frequency Hz; buckling: load factor; "
    "nonlinear_static: the worst over all its moments; thermal: hottest and coldest \u00b0C), which one is the worst, which reach the target and the "
    "lightest of those (a design with a lattice never does: its walls' stress is not known). A configuration that cannot be built or solved keeps its row with the "
    "reason. The design is not changed: the active configuration stays the active one, and it "
    "is not an undo step. The table is kept with the study; solve false reads it again without "
    "solving and says which rows are out of date. csv: also write it as a CSV file. Needs a design "
    "with configurations (edit_configurations) and a study that is set up; it takes as long as "
    "solve_study for each of them.",
    schema(
        {
            "study": _study(),
            "configurations": array(string("name"), "default: all", min_items=1),
            "target": number(
                "what is asked of the part, kept with the study: the least safety factor or load "
                "factor (default 3), the least frequency in Hz, or the highest temperature in "
                "\u00b0C, by the study's type"
            ),
            "solve": boolean("false: only read the kept table", default=True),
            "csv": string("also write a CSV file (full path)"),
            "timeout": positive("stop after this many seconds", default=1800, maximum=36000),
        }
    ),
    writes_files=True,
    confirm_overwrite=True,
    title_fn=lambda a: "AI: Solve configurations",
    examples=[
        example({"target": 2}, "the newest study, every configuration"),
        example({"solve": False, "csv": "~/reports/sizes.csv"}, "the kept table as a file"),
    ],
)

define(
    "study_results",
    "Study results",
    "simulate",
    "SIMULATION > RESULTS (legend, Show Min / Max, Reaction Force, Results Details)",
    "The results of a study's last solve as numbers: the minimum and maximum of every result "
    "(safety factor, von Mises, 1st / 3rd principal and the stress components in MPa, "
    "displacement in mm, strain) with where they are [x, y, z] mm, per body (material, "
    "largest stress and displacement, lowest safety factor), the reaction force at every "
    "constraint (N), the mesh, and the verdict in a sentence (lowest safety factor against "
    'target: "lowest safety factor 1.4 at (x, y, z) on Body1: below 2"; below 1 the part '
    "would bend for good), Solver Data (mesh quality, how long the solve took) and, after "
    "adaptive refinement, the Convergence Plot's numbers. out_of_date: changed since the "
    "solve. results: only these keys. With several studies and none given it lists them. A "
    "study with several load cases answers the active one's (or load_case's) and lists them "
    "(load_cases). A modal study answers its modes (Hz, rigid: moving as a whole, share of the "
    "mass per axis), a buckling one its load factors (below 1 the loads buckle the part; below 0 "
    "it buckles when they are reversed), a thermal one temperatures (°C), heat flux (kW/m2) and "
    "heat: what each load gives or takes (W). Over time (study_settings heat_over_time): the moment at "
    "time, the coldest and hottest place at every moment, when it settles, and with reaches when "
    "the first place and all of it get to a temperature. "
    "Solved with shake, a modal study answers the swinging (shake, displacement and von_mises: the "
    "largest of a swing); mode shows one of its modes, at_hz other frequencies. "
    + study_kinds.when(
        MOLDING,
        "An injection_molding study answers molding, an estimate (say so; a pressure is easily off by 30 %): "
        "whether it fills, time, pressure, clamp force, weight, cooling, weld lines and air traps with where. ",
    )
    + "A nonlinear_static study answers every moment it kept (moments: how much of the load is on, the "
    "largest movement and stress, the permanent strain, the lowest safety factor, what the supports "
    "carry), followed_to (1: to the end; less: the solver could not follow it further, often because the "
    "part gave way there), yields_at, and the results at the moment at time (0 to 1 of the way; default "
    "the last). Its strain is the equivalent one; plastic_strain is what stays. "
    + study_kinds.when(
        nl.QUASI,
        "A quasi_static study the same, its time counted in steps (1.5: half way through step 2), and "
        "forces: per constraint its force over the moments and the largest, with when: what it takes to push "
        "a snap fit in. ",
    )
    + study_kinds.when(
        nl.EVENT,
        "An event study the same with its time in s, velocity and acceleration (mm/s, mm/s2), forces over the "
        "time with the highest and when, contact (when a rigid, fixed body such as a floor is touched and for "
        "how long), energy in mJ and whether it adds up. Go by the force: the acceleration of one place jumps "
        "about. ",
    )
    + cooling_tools.RESULTS
    + "study_probe reads values at points, on faces and on a section.",
    schema(
        {
            "study": _study(),
            "load_case": string("which load case's results (name; default: the active one)"),
            "mode": _mode(),
            "time": _time(),
            "reaches": _reaches(),
            "at_hz": _at_hz(),
            "target": positive("the safety factor the part should reach", default=2.0),
            "results": array(enum(RESULT_KEYS + TYPE_KEYS + STEP_KEYS + EVENT_KEYS), "only these results (default: all)", 1),
        }
    ),
    changes=False,
    examples=[
        example({}, "every number of the newest study's results"),
        example({"results": ["safety", "von_mises"], "target": 1.5}, "two results, target 1.5"),
        example({"reaches": 60}, "heat over time: when does it get to 60 °C?"),
        example({"time": 0.5}, "nonlinear_static: the results half way through"),
    ],
)

define(
    "delete_study",
    "Delete study",
    "simulate",
    "SIMULATION > browser > study > Delete",
    "Delete a study with its constraints, loads, mesh controls and results (one undo step).",
    schema({"study": string("the study's id or name")}, required=("study",)),
    destructive=True,
    id_base="DeleteStudy",
    title_fn=lambda a: "AI: Delete study",
    examples=[example({"study": "Study 1 - Static Stress"}, "delete that study")],
)


# == wave 8, ai-workspaces: the rest of SETUP and RESULTS ========================================
# Fusion's RESULTS commands that measure (Surface / Point Probes, Slice Plane, Show Min/Max,
# Report) and display (deformation scale, Show Mesh, Undeformed Model, Loads and Constraints,
# Legend Min/Max, Slice Plane, Iso-surface, Animate, Compare, Finish Results), and SETUP's
# Generate Mesh / Show Mesh, Load Case Attributes, Automatic Contacts / Contact Manager, DOF
# View and the browser's Edit / Suppress / Delete of an item. The actions are the wave 8 block
# of fission180/ai/actions/simulate_actions.py.
EXTRA_RESULT_KEYS = ("strain_1", "strain_3", "exx", "eyy", "ezz", "exy", "eyz", "ezx")
# (in the legend's order: Contact Pressure, its own group, after the strains)
PROBE_KEYS = (
    tuple(k for k in RESULT_KEYS if k != "contact_pressure")
    + EXTRA_RESULT_KEYS
    + ("contact_pressure",)
    + TYPE_KEYS
    + STEP_KEYS
    + EVENT_KEYS
    + MOLD_KEYS
)
DEFORMATIONS = ("undeformed", "actual", "adjusted_half", "adjusted", "adjusted_2", "adjusted_5")


def _section():
    return free_object(
        'a plane: {"axis": "x" | "y" | "z"} or {"normal": [x, y, z]}, with "offset" (mm '
        'along it from the origin) or "point" [x, y, z]; neither: through the middle'
    )


def _extra_probe(args, problems):
    _extra_picks(args, problems, bodies_too=True)
    if not any(k in args for k in ("points", "on", "section")):
        problems.append("give points, on (picks) or section: where to read the results")
    spec = args.get("section")
    if isinstance(spec, dict):
        if "axis" in spec and spec["axis"] not in ("x", "y", "z"):
            problems.append("section.axis must be x, y or z")
        for key in spec:
            if key not in ("axis", "normal", "offset", "point"):
                problems.append("section takes axis or normal, offset or point (not %s)" % key)


define(
    "study_probe",
    "Probe results",
    "simulate",
    "SIMULATION > RESULTS > INSPECT > Surface Probes / Point Probes / Slice Plane",
    "Read a solved study's results where you choose, as numbers (what Surface and Point "
    "Probes and a Slice Plane show a person): points [[x, y, z], ...] mm on or inside the "
    "part (each point's values, interpolated in its element, and how far it moves); on: "
    "picks (faces, edges, corners, whole bodies, like add_constraint's) with each one's "
    "minimum, maximum (with where) and mean; section: a plane through the part with the "
    "minimum and maximum on the cut. results: which (default safety, von_mises, "
    "displacement; also principal_1 / 3, the stress components, dx / dy / dz, strain and "
    "its components; mode for a modal or buckling study, temperature, heat_flux and gradient for "
    "a thermal one). Over time, each point answers its temperature at every moment too (over_time), and "
    "with reaches when it gets to a temperature; nonlinear_static: its results at every moment (of the "
    "strains only the equivalent ones). Use it for a spot study_results does not name "
    "(the deflection at a tip). Changes nothing. " + cooling_tools.PROBE,
    schema(
        {
            "study": _study(),
            "points": array(kit.point3("a point"), "points on or in the part (mm)", 1, 50),
            "on": _picks("faces, edges, corners or bodies to read the results over"),
            "section": _section(),
            "mode": _mode(),
            "time": _time(),
            "reaches": _reaches(),
            "at_hz": _at_hz(),
            "results": array(enum(PROBE_KEYS), "the results to read", 1),
        }
    ),
    extra=_extra_probe,
    changes=False,
    examples=[
        example(
            {"points": [[100, 10, 10], [50, 10, 5]], "results": ["displacement", "von_mises"]},
            "the deflection at the free end's top and the stress half way along",
        ),
        example(
            {"on": [{"face": {"normal": [0, 0, 1], "count": 1}}]},
            "safety factor, stress and displacement over the top face",
        ),
        example({"section": {"axis": "x", "offset": 25}}, "the numbers on a cut at x = 25 mm"),
    ],
)

define(
    "study_report",
    "Results report",
    "simulate",
    "SIMULATION > RESULTS > RESULT TOOLS > Report",
    "Write a solved study's report as one HTML file (Fusion's Report): the design, the "
    "study's materials, constraints, loads, contacts and mesh, every result's minimum and "
    "maximum with where, per body, the reaction forces and the verdict against the safety "
    "factor target (target, default 3; upper, default 6: above it the part is stronger than "
    "needed). path: a full path (.html added; a folder: named after the design and the "
    "study). title, author and the cover's summary / project / approver / revision; "
    "more_studies: more solved studies in the same report. pictures true (needs the window): "
    "the results are shown in the SIMULATION workspace and pictured, as a person's Report "
    "does. A file that exists is not replaced unless the person agrees.",
    schema(
        {
            "study": _study(),
            "path": string("the HTML file to write, or its folder (a full path)"),
            "title": string("the report's title (default: the study's name)"),
            "author": string("who made it"),
            "summary": string("a paragraph for the cover"),
            "project": string("the project"),
            "approver": string("who approves it"),
            "revision": string("its revision"),
            "target": positive("the safety factor the part should reach", default=3.0),
            "upper": positive("above this the part is stronger than needed", default=6.0),
            "more_studies": step_ids("more solved studies in the same report"),
            "pictures": boolean("pictures of the results (needs the window)", default=False),
        },
        ["path"],
    ),
    changes=False,
    writes_files=True,
    confirm_overwrite=True,
    title_fn=lambda a: "AI: Results report",
    examples=[
        example({"path": "~/reports/bracket.html", "target": 2}, "the newest study's report"),
    ],
)

define(
    "study_mesh",
    "Generate mesh",
    "simulate",
    "SIMULATION > SETUP > SOLVE > Generate Mesh (and DISPLAY > Show Mesh)",
    "Make a study's mesh now, without solving (Fusion's Generate Mesh): its nodes, elements, "
    "smallest and largest element edge (mm), worst aspect ratio and how long it took; no "
    "constraint or load needed. Use it before a long solve to see how big it will be (a "
    "solve takes about 1 s per 10,000 nodes) and after study_settings / local_mesh_control "
    "to check the mesh got finer where it matters. show true: the mesh is drawn on the model "
    "in the window (Show Mesh). Seconds; tens of seconds for thousands of faces. Not an undo "
    "step.",
    schema(
        {
            "study": _study(),
            "show": boolean("draw the mesh on the model (the window)", default=False),
            "timeout": positive("give up after this many seconds", default=600, maximum=7200),
        }
    ),
    title_fn=lambda a: "AI: Generate mesh",
    examples=[example({}, "mesh the newest study"), example({"show": True}, "and show it")],
)

define(
    "study_setup",
    "Study setup",
    "simulate",
    "SIMULATION > SETUP > Load Case Attributes / Contact Manager / Automatic Contacts / DOF View",
    "Read a study's whole setup (Fusion's Load Case Attributes, Contact Manager and DOF "
    "View): every constraint, load and mesh control (id, kind, values, what it is on, status "
    "ok / suppressed / lost its faces), each body's study material, gravity, the bonded "
    "contacts (bodies closer than the contact tolerance are glued"
    + study_kinds.when(nl.QUASI, "; quasi_static, event: every two bodies and how they meet, with the friction")
    + "), bodies that overlap or "
    "touch only along an edge or at a corner, how each piece could still move (free_motions: "
    "empty when everything is held), and the last mesh. contact_tolerance (mm): the contacts "
    "as Automatic Contacts' Generate would find them with that tolerance, with their gaps "
    "(study_settings contact_tolerance keeps it). Changes nothing.",
    schema(
        {
            "study": _study(),
            "contact_tolerance": number(
                "try another contact tolerance (mm)", minimum=0, maximum=10
            ),
        }
    ),
    changes=False,
    examples=[
        example({}, "everything the newest study is set up with"),
        example({"contact_tolerance": 0.5}, "which bodies a 0.5 mm tolerance would glue"),
    ],
)


def _extra_edit_item(args, problems):
    _extra_picks(args, problems, bodies_too=True)
    _check_curve(args.get("curve"), "curve", problems)
    if args.get("delete") and len(set(args) - {"study", "item", "delete"}):
        problems.append("delete takes nothing else (it deletes the item)")


define(
    "edit_study_item",
    "Edit constraint or load",
    "simulate",
    "SIMULATION > browser > constraint / load / mesh control > Edit / Suppress / Delete",
    "Change a constraint, load or local mesh control of a study (what its browser row's "
    "Edit, Suppress and Delete do), one undo step. item: its id or label (study_setup lists "
    "them). on: picks again (they replace the old ones); magnitude, direction, vector, "
    "point, flip, per_entity (loads), options (thermal loads), x / y / z, radial / axial / tangential (constraints), "
    "size (mesh controls), curve (null: the study's own): only what changes, with add_constraint's and add_load's meanings "
    "and units; suppressed true leaves it out of the solve (false brings it back); label; "
    "delete true removes it. A study solved before shows out of date: solve it again. "
    + PICKS_HELP,
    schema(
        {
            "study": string("the study the item is in (default: any)"),
            "item": string("the constraint's, load's or mesh control's id or label"),
            "on": _picks("where it acts now"),
            "magnitude": number("a load's size: N, MPa, N mm or W"),
            "options": free_object("a thermal load's options (add_load)"),
            "direction": enum(("normal", "vector"), "a force / moment's direction"),
            "vector": dict(kit.vector3("a load's direction [x, y, z]")),
            "point": dict(kit.point3("a remote force's point (mm)")),
            "flip": boolean("reverse a load"),
            "per_entity": boolean("each pick gets the whole force / moment"),
            "x": {
                "type": ["boolean", "number", "null"],
                "description": "fixed: held; displacement: mm",
            },
            "y": {
                "type": ["boolean", "number", "null"],
                "description": "fixed: held; displacement: mm",
            },
            "z": {
                "type": ["boolean", "number", "null"],
                "description": "fixed: held; displacement: mm",
            },
            "radial": boolean("pin: keeps the hole's size and place"),
            "axial": boolean("pin: no sliding along it"),
            "tangential": boolean("pin: no turning about it"),
            "size": positive("a local mesh control's element size (mm)"),
            "curve": dict(
                _curve("nonlinear_static: how it comes on (add_load); null: as the study"),
                type=["string", "array", "null"],
            ),
            "suppressed": boolean("leave it out of the solve (true) or bring it back"),
            "label": string("its new name"),
            "delete": boolean("delete it", default=False),
        },
        ["item"],
    ),
    extra=_extra_edit_item,
    own_id=False,
    title_fn=lambda a: "AI: %s %s" % ("Delete" if a.get("delete") else "Edit", a.get("item", "")),
    examples=[
        example({"item": "Force 1", "magnitude": 500}, "the force halved to 500 N"),
        example({"item": "Fixed 1", "suppressed": True}, "solve without that constraint"),
        example({"item": "Pressure 1", "delete": True}, "delete the pressure"),
    ],
)


def _extra_show(args, problems):
    cooling_tools.check_air(args, problems)
    if args.get("finish") and len(set(args) - {"finish"}):
        problems.append("finish takes nothing else (it ends the results display)")
    if "compare" in args and len(set(args) - {"compare", "study"}):
        problems.append("compare takes only study and compare (the studies shown side by side)")
    spec = args.get("slice")
    if isinstance(spec, dict):
        for key in spec:
            if key not in ("axis", "normal", "offset", "point", "flip", "style"):
                problems.append("slice takes axis or normal, offset or point, flip, style")
        if spec.get("style") not in (None, "clip", "slice"):
            problems.append("slice.style must be clip (cut away one side) or slice (the cut alone)")
    span = args.get("legend_range")
    if isinstance(span, list) and len(span) == 2 and all(kit.is_type(v, "number") for v in span):
        if span[0] >= span[1]:
            problems.append("legend_range is [min, max] with min below max")


define(
    "show_study_results",
    "Show results",
    "simulate",
    "SIMULATION > RESULTS (DEFORMATION, DISPLAY, Legend Min/Max, Slice Plane, Iso-surface, "
    "Animate, Compare, Finish Results)",
    "Show a solved study's results in the window as the RESULTS tab does, so the person (and "
    "render / screenshot) sees them; the part is fitted when this opens them. result: the "
    "legend's result; deformation (adjusted: Fusion's default, the largest movement drawn at "
    "5 % of the model); mesh, wireframe, undeformed_model (a ghost), loads, min_max: true / false; "
    "legend_range [min, max] or null (not for safety); slice {axis | normal, offset | point, "
    "flip, style clip | slice} or null; time: a moment of heat over time or of a nonlinear_static study; "
    "iso_surface: a value, true (half way) or null; animate "
    "true / false; compare: studies side by side on one scale; view: a standard view, fitted; "
    "finish true: Finish Results. Needs the window and refuses while the person has a dialog "
    "open; study_probe has the numbers without it. " + cooling_tools.SHOW,
    schema(
        {
            "study": _study(),
            "mode": _mode(),
            "time": _time(),
            "result": enum(PROBE_KEYS, "the result the legend shows"),
            "deformation": enum(DEFORMATIONS, "how much the bend is drawn"),
            "mesh": boolean("the element edges drawn"),
            "wireframe": boolean("the result as coloured lines, no faces"),
            "undeformed_model": boolean("the unloaded part drawn as a ghost"),
            "loads": boolean("the loads and constraints drawn"),
            "min_max": boolean("the min / max tags"),
            "legend_range": {
                "type": ["array", "null"],
                "items": {"type": "number"},
                "minItems": 2,
                "maxItems": 2,
                "description": "[min, max] of the colours in the result's unit, null: its own",
            },
            "slice": {
                "type": ["object", "null"],
                "description": "the slice plane (see the description), null: none",
            },
            "iso_surface": {
                "type": ["number", "boolean", "null"],
                "description": "the iso-surface's value (true: half way, null / false: none)",
            },
            "animate": boolean("play the bending, or heat over time"),
            "compare": step_ids("other studies to show side by side"),
            "view": enum(
                ("iso", "front", "back", "top", "bottom", "left", "right"),
                "look from this standard view, the part fitted",
            ),
            "finish": boolean("Finish Results: back to SETUP", default=False),
            **cooling_tools.AIR,
        }
    ),
    extra=_extra_show,
    changes=False,
    needs=("design", "gui"),
    title_fn=lambda a: "AI: Show results",
    examples=[
        example(
            {"result": "von_mises", "deformation": "adjusted_2", "min_max": True},
            "the stress, the bend drawn twice as big, with min / max tags",
        ),
        example({"slice": {"axis": "y"}}, "cut through the middle across Y"),
        example({"finish": True}, "back to the SETUP tab"),
    ],
)
