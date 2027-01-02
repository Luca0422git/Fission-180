# SPDX-License-Identifier: LGPL-2.1-or-later
"""The SIMULATION workspace's SETUP side, the rules without FreeCAD and without Qt (unit tested
in Fission180Tests/unit/test_simulation_setup_core.py): the New Study dialog's descriptions, the
pre-check's traffic light, the solve stages in plain words, forces typed as components, the
study tree of the browser, the right-click menus, and the geometry of the glyphs drawn on the
model (arrows, arcs).

The dialogs are simulation_dialogs.py / simulation_panels.py / simulation_solve_dialog.py, the
workspace switch and the commands simulation_ui.py, the browser simulation_browser.py, the
glyphs simulation_glyphs.py. The engine (studies, items, solving) is simulation.py and
simulation_core.py (builder sim-core). Spec: docs/fission180/parity/simulation.md "Setup";
Fusion's behaviour with sources: docs/fission180/dev/research/fusion-simulation.md.
"""

import math
import re

from . import browser_core as bcore
from . import simulation_core as core
from . import simulation_studies_core as rules
from . import typed_number
from .i18n import tfmt, tjoin, tr, trn

# -- New Study -------------------------------------------------------------------------------
# One line per study type for the New Study dialog (Fission 180's own words; Fusion shows a
# description of the type picked, research 2.1).
STUDY_TEXT = {
    "static_stress": (
        tr("How a part bends and how close it comes to breaking under loads that do not change: "
        "displacement, stress and safety factor. Solved on this computer.")
    ),
    "modal": (
        tr("The frequencies a part vibrates at by itself, and how it moves at each: keep motors and "
        "shaking away from them. It needs no loads, and a part held by nothing works too. Solved "
        "on this computer.")
    ),
    "thermal": (
        tr("The temperatures the parts settle at and how heat flows through them: heated or cooled "
        "faces, air that takes heat away, heat made inside. Solved on this computer.")
    ),
    "thermal_stress": (
        tr("The stress and the movement heating and cooling cause, with forces and pressures on top "
        "if you like. It finds the temperatures first. Solved on this computer.")
    ),
    "buckling": (
        tr("How many times its loads a slender or thin part carries before it suddenly gives way "
        "sideways, and how it does. Solved on this computer.")
    ),
    "nonlinear_static": (
        tr("Follows the parts step by step while the load comes on: large movements, material that yields "
        "and stays bent, rubber, contacts that open and close. "
        "Slower than Static Stress. Solved on this computer.")
    ),
    "event": tr("Short events with speed and mass: a drop, a blow."),
    "quasi_static": (
        tr("Parts that move and meet, slowly: a snap fit pushed in and out, a pin pressed into a hole. How "
        "they bend, where they touch and the force it takes at every step. It takes minutes. Solved on "
        "this computer.")
    ),
    "shape_optimization": tr("Removes material where a part does not need it."),
    "electronics_cooling": (
        tr("How hot the chips in a case get with the air moving round them, by itself or with fans, and "
        "whether they stay cool enough. Solved on this computer.")
    ),
    "injection_molding": (
        tr("How molten plastic fills a part in its mold: whether it fills, the pressure and the force it "
        "takes, weld lines, shut-in air and how long it cools. A quick estimate, not a full mold "
        "simulation. Worked out on this computer.")
    ),
}
LIMITS = (
    tr("Static Stress here is linear: small movements, the material stays elastic and is the same "
    "in every direction (for a print tick 3D-printed in Study Materials), loads do not change. "
    "Treat the results as a guide, not a guarantee.")
)


def limits(kind="static_stress"):
    """What a study type leaves out, for the setup's dialogs."""
    return rules.LIMITS_OF.get(kind, LIMITS)


def study_rows():
    """[(key, title, available, text)] in Fusion's order (simulation_core.STUDY_TYPES); the
    text of a type Fission 180 cannot solve says so."""
    rows = []
    for key, title, available in core.STUDY_TYPES:
        text = STUDY_TEXT.get(key, "")
        if not available:
            text = (text + " " if text else "") + core.NOT_AVAILABLE_BY_TYPE.get(
                key, tr("Not in Fission 180 yet.")
            )
        rows.append((key, title, available, text))
    return rows


# -- pre-check: Fusion's traffic light (research 3.9) -----------------------------------------
LIGHTS = ("green", "yellow", "red")
LIGHT_ICONS = {
    "green": "sim_precheck_ok",
    "yellow": "sim_precheck_warn",
    "red": "sim_precheck_error",
    None: "sim_precheck",
}
LIGHT_TEXT = {
    "green": tr("Ready to solve."),
    "yellow": tr("It can solve, but check these first:"),
    "red": tr("It cannot solve yet:"),
    None: tr("No study: make one with New Simulation Study."),
}


def light(checks):
    """ "red" when a check is an error (cannot solve), "yellow" when there are only warnings,
    "green" when there is nothing to say. `checks`: [(level, sentence)] of the pre-check."""
    levels = {level for level, _text in checks or []}
    if "error" in levels:
        return "red"
    if levels:
        return "yellow"
    return "green"


def light_icon(state):
    return LIGHT_ICONS.get(state, LIGHT_ICONS[None])


def light_text(state):
    return LIGHT_TEXT.get(state, LIGHT_TEXT[None])


def ordered_checks(checks):
    """Errors first, then warnings, each in the order found."""
    checks = list(checks or [])
    return [c for c in checks if c[0] == "error"] + [c for c in checks if c[0] != "error"]


# -- solving ---------------------------------------------------------------------------------
STAGE_WORDS = (
    ("model", tr("Preparing the model")),
    ("mesh", tr("Meshing")),
    ("input", tr("Writing the solver input")),
    ("solve", tr("Solving")),
    ("results", tr("Reading the results")),
)
STATE_WORDS = {
    "running": tr("Running"),
    "done": tr("Done"),
    "failed": tr("Stopped"),
    "cancelled": tr("Cancelled"),
    "waiting": tr("Waiting"),
    "suspect": tr("Not held enough"),
}


def stage_rows(stage, state, stages=None):
    """[(stage key, words, status)] for the progress list: stages before `stage` are "done",
    `stage` is `state` ("running", or how the job ended), later ones "waiting" ("done" for all
    once the job is done)."""
    stages = stages or [k for k, _w in STAGE_WORDS]
    words = dict(STAGE_WORDS)
    # (a study type with a solver of our own gives its stages with their words: simulation_own)
    words.update(row for row in stages if isinstance(row, tuple))
    stages = [row[0] if isinstance(row, tuple) else row for row in stages]
    rows = []
    try:
        at = stages.index(stage)
    except ValueError:
        at = 0
    for i, key in enumerate(stages):
        if state == "done":
            status = "done"
        elif i < at:
            status = "done"
        elif i == at:
            status = state
        else:
            status = "waiting"
        rows.append((key, words.get(key, key.title()), status))
    return rows


def elapsed_text(seconds):
    """ "0:07", "12:34", "1:02:03"."""
    seconds = max(int(seconds or 0), 0)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return "%d:%02d:%02d" % (hours, minutes, secs)
    return "%d:%02d" % (minutes, secs)


def solve_button_text(count):
    """Fusion's button names the count: "Solve 1 Study", "Solve 2 Studies"."""
    if count <= 0:
        return tr("Solve")
    return trn("Solve {n} Study", "Solve {n} Studies", count)


def repair_step(info):
    """Fusion's Repair button (research 3.10) for a study that cannot solve: where to take the
    person first, as (what, name, sentence). `info`: {"lost": [item labels that lost their
    picks], "held": count of constraints not suppressed, "remove_rigid": bool, "free": the study
    needs no holding (a free part's modes, a thermal study), "loose": [body
    labels nothing holds], "materials": [body labels whose study material lacks what the solve
    needs], "outside": [(item label, body label) of items on bodies the study leaves out],
    "suppressed": [labels of suppressed constraints], "no_flow": (body label, sentence) and "no_location":
    sentence of an Injection Molding study}.
    what: "edit" (the item's dialog), "constraints" (Structural Constraints), "dof" (DOF View
    shows how the bodies move), "materials" (Study Materials), "locations" (Injection Locations) or "precheck" (the list). A
    study without a solid body ("bodies": 0) goes to the list: nothing in it can be picked."""
    if info.get("bodies") == 0:
        return (
            "precheck",
            None,
            tr("The study has no solid body to simulate: add one in Design (or tick one In Study)."),
        )
    lost = info.get("lost") or []
    if lost:
        return (
            "edit",
            lost[0],
            tr("{item} lost what it was on (the design changed): pick it again and press OK.", item=lost[0]),
        )
    if info.get("no_flow"):  # (Injection Molding)
        return "materials", info["no_flow"][0], info["no_flow"][1]
    if info.get("no_location"):
        return "locations", None, info["no_location"]
    if not info.get("held") and not info.get("remove_rigid") and not info.get("free"):
        off = info.get("suppressed") or []
        if off:
            return (
                "constraints",
                None,
                trn("Nothing holds the model: {names} is suppressed (right-click > Unsuppress), or pick "
                "where it is held for a new one and press OK.", "Nothing holds the model: {names} are suppressed (right-click > Unsuppress), or pick "
                "where it is held for a new one and press OK.", len(off), names=", ".join(off)),
            )
        return (
            "constraints",
            None,
            tr("Nothing holds the model: pick where it is held (a Fixed face is the simplest) and "
            "press OK."),
        )
    loose = info.get("loose") or []
    if loose and not info.get("remove_rigid") and not info.get("free"):
        return (
            "dof",
            loose[0],
            trn("{names} is not held: DOF View shows how it can move; add a constraint on it, or leave "
            "it out of the study.", "{names} are not held: DOF View shows how they can move; add a constraint on them, or leave "
            "them out of the study.", len(loose), names=", ".join(loose)),
        )
    materials = info.get("materials") or []
    if materials:
        return (
            "materials",
            materials[0],
            tr("{body}: its study material lacks a value the solve needs: choose another material for "
            "it.", body=materials[0]),
        )
    outside = info.get("outside") or []
    if outside:
        item, body = outside[0]
        return (
            "materials",
            body,
            tr("{item} is on {body}, which the study leaves out: tick {body} In Study (or suppress {item}).", item=item, body=body),
        )
    return "precheck", None, tr("The pre-check lists what stops the study from solving.")


# -- forces typed as components (Fusion's Vector direction: Fx, Fy, Fz) ----------------------
def force_from_components(fx, fy, fz):
    """(magnitude, unit direction) of a force typed as its X, Y and Z parts (N)."""
    parts = [float(fx), float(fy), float(fz)]
    size = math.sqrt(sum(p * p for p in parts))
    if size <= 1e-12:
        raise core.SimulationError(tr("A force of 0 does nothing: type a value in X, Y or Z."))
    return size, [p / size for p in parts]


def components_of(magnitude, vector):
    """The X, Y and Z parts (N) of a force of `magnitude` along `vector`."""
    try:
        unit = core.unit_vector(vector)
    except core.SimulationError:
        unit = [0.0, 0.0, -1.0]
    return [float(magnitude) * c for c in unit]


# -- Fusion's Angle direction type (a force or a moment turned from the face's normal) ------------
def turned(vector, angles):
    """`vector` turned by `angles` (degrees) about the design's X axis, then Y, then Z: the
    direction of a load whose Direction Type is Angle (it starts from the first picked face's
    normal). Values within 1e-12 of 0 are 0."""
    x, y, z = [float(c) for c in vector]
    ax, ay, az = [math.radians(float(a or 0.0)) for a in angles]
    c, s = math.cos(ax), math.sin(ax)
    y, z = c * y - s * z, s * y + c * z
    c, s = math.cos(ay), math.sin(ay)
    x, z = c * x + s * z, c * z - s * x
    c, s = math.cos(az), math.sin(az)
    x, y = c * x - s * y, s * x + c * y
    return [0.0 if abs(v) < 1e-12 else v for v in (x, y, z)]


# -- the study tree of the browser (research 4) -----------------------------------------------
# a study's picture in the browser by its type (Static Stress: the plain "sim_study")
STUDY_ICONS = {
    "modal": "sim_modal",
    "buckling": "sim_buckling",
    "thermal": "sim_thermal",
    "thermal_stress": "sim_thermal_stress",
    "electronics_cooling": "sim_electronics_cooling",
    "shape_optimization": "sim_shape",
    "injection_molding": "sim_injection_molding",
    "nonlinear_static": "sim_nonlinear",
    "quasi_static": "sim_quasi_static",
    "event": "sim_event",
}
ITEM_ICONS = {
    ("constraint", "fixed"): "sim_fixed",
    ("constraint", "pin"): "sim_pin",
    ("constraint", "frictionless"): "sim_frictionless",
    ("constraint", "displacement"): "sim_displacement",
    ("constraint", "remote"): "sim_fixed",
    ("constraint", "prescribed_translation"): "sim_translation",
    ("constraint", "prescribed_rotation"): "sim_rotation",
    ("load", "linear_velocity"): "sim_linear_velocity",
    ("load", "angular_velocity"): "sim_angular_velocity",
    ("load", "force"): "sim_force",
    ("load", "pressure"): "sim_pressure",
    ("load", "moment"): "sim_moment",
    ("load", "bearing"): "sim_bearing",
    ("load", "remote_force"): "sim_remote_force",
    ("load", "remote_moment"): "sim_moment",
    ("load", "hydrostatic"): "sim_pressure",
    ("load", "linear_global"): "sim_global_linear",
    ("load", "angular_global"): "sim_global_angular",
    ("load", "point_mass_auto"): "sim_point_mass_auto",
    ("load", "point_mass"): "sim_point_mass_manual",
    ("constraint", "rigid_connector"): "sim_rigid_connector",
    ("constraint", "bolt_connector"): "sim_bolt",
    ("load", "applied_temperature"): "sim_applied_temperature",
    ("load", "heat_source"): "sim_heat_flux",
    ("load", "convection"): "sim_convection",
    ("load", "radiation"): "sim_radiation",
    ("load", "internal_heat"): "sim_internal_heat",
    **core.cooling_core.ICONS,
    ("load", "injection_location"): "sim_injection",
}


def item_icon(category, kind):
    if category == "preserve":
        return "sim_preserve"
    if category == "constraint":
        return ITEM_ICONS.get((category, kind), "sim_constraints")
    if category == "load":
        return ITEM_ICONS.get((category, kind), "sim_loads")
    return "sim_simplify" if category == "simplify" else "sim_local_mesh"


def _item_node(study_name, item):
    node = bcore._node(
        "sim_item:" + item["name"],
        item["label"],
        item_icon(item["category"], item["kind"]),
        "sim_item",
        item["name"],
        None,
        study=study_name,
        category=item["category"],
        item_kind=item["kind"],
        object_label=item.get("object_label", item["label"]),
    )
    tips = [item.get("describe") or ""]
    if item.get("suppressed"):
        node["status"] = "suppressed"
        tips.append(tr("Suppressed: left out of the solve"))
    elif item.get("lost"):
        node["status"] = "error"
        tips.append(tr("Lost what it was on: edit it and pick again"))
    elif item.get("unbuilt"):
        node["status"] = "warning"
        tips.append(tr("Not in Fission 180 yet: suppress or delete it"))
    node["tip"] = tjoin("; ", [t for t in tips if t])
    return node


def _case_node(study, name, case, first, count):
    """One load case's row with its Constraints and Loads (the first case keeps the keys a
    study had when it had one: open rows and tests still find them)."""
    suffix = "" if first else ":" + case["id"]
    constraints = [_item_node(name, i) for i in case.get("constraints", [])]
    loads = [_item_node(name, i) for i in case.get("loads", [])]
    if case.get("gravity", study.get("gravity")):
        loads.append(
            bcore._node(
                "sim_gravity:" + name + suffix,
                tr("Gravity"),
                "sim_gravity",
                "sim_gravity",
                name,
                None,
                study=name,
                tip=case.get(
                    "gravity_text",
                    study.get("gravity_text", tr("Gravity on: every body weighs on the model")),
                ),
            )
        )
        loads[-1]["case"] = case["id"]
    children = [
        bcore._node(
            "sim_constraints:" + name + suffix,
            tr("Constraints"),
            "folder",
            "sim_folder",
            None,
            None,
            children=constraints,
            study=name,
            tip=tr("Where the model is held"),
        ),
        bcore._node(
            "sim_loads:" + name + suffix,
            tr("Loads"),
            "folder",
            "sim_folder",
            None,
            None,
            children=loads,
            study=name,
            tip=(
                tr("What heats and cools the model")
                if study.get("type") in rules.HEAT_ONLY
                else tr("Where the plastic comes in")
                if study.get("type") == rules.MOLDING
                else tr("What pushes on the model")
            ),
        ),
    ]
    if study.get("type") in rules.HEAT_ONLY + (rules.MOLDING,) and not constraints:
        del children[0]  # (nothing moves in it: nothing to hold)
    node = bcore._node(
        "sim_loadcase:" + name + suffix,
        case["label"],
        "sim_loadcase",
        "sim_loadcase",
        name,
        None,
        children=children,
        study=name,
        object_label=case["label"],
        tip=(
            tr("The constraints and loads solved together")
            if count == 1
            else tr("The constraints and loads solved together (active: the SETUP commands add to it)")
            if case.get("active")
            else tr("The constraints and loads solved together; double-click to make it the active load case")
        ),
    )
    node["case"] = case["id"]
    node["active"] = bool(case.get("active")) and count > 1
    node["only_case"] = count == 1
    node["study_type"] = study.get("type") or rules.STATIC
    return node


def _rigid_nodes(study):
    """The Rigid Bodies row of an event study with the bodies under it, [] without any."""
    names = study.get("rigid") or []
    if not names:
        return []
    row = lambda key, label, kids: bcore._node(  # noqa: E731
        "sim_rigid:%s%s" % (study["name"], key), label, "sim_rigid_bodies", "sim_rigid", study["name"],
        None, children=kids, study=study["name"],
        tip=tr("They move and turn but do not bend (double-click to change them)"),
    )  # fmt: skip
    return [row("", tr("Rigid Bodies"), [row(":%d" % k, label, []) for k, label in enumerate(names)])]


def study_node(study, active):
    """One study's subtree. `study`: {"name", "label", "type", "constraints": [item], "loads":
    [item], "gravity": bool, "gravity_text", "mesh": "made" | "" , "mesh_text", "local": [item],
    "solved": bool, "out_of_date": bool, "results_text", "contacts_text", "materials_text"};
    item: {"name", "label", "category", "kind", "suppressed", "lost", "unbuilt", "describe"}."""
    name = study["name"]
    cases = study.get("cases") or [
        {
            "id": "1",
            "label": tr("Load Case 1"),
            "active": True,
            "constraints": study.get("constraints", []),
            "loads": study.get("loads", []),
        }
    ]
    case_nodes = [_case_node(study, name, c, k == 0, len(cases)) for k, c in enumerate(cases)]
    mesh_children = [_item_node(name, i) for i in study.get("local", [])]
    mesh = bcore._node(
        "sim_mesh:" + name,
        tr("Mesh"),
        "sim_mesh",
        "sim_mesh",
        name,
        None,
        children=mesh_children,
        study=name,
        tip=study.get("mesh_text") or tr("Made when the study solves (right-click: Generate Mesh)"),
    )
    children = [
        bcore._node(
            "sim_materials:" + name,
            tr("Study Materials"),
            "sim_materials",
            "sim_materials",
            name,
            None,
            study=name,
            tip=study.get("materials_text", tr("The material of each body in this study")),
        ),
    ] + _rigid_nodes(study) + [_item_node(name, i) for i in study.get("simplify", [])] + case_nodes + [
        bcore._node(
            "sim_contacts:" + name,
            tr("Contacts"),
            "sim_contacts",
            "sim_contacts",
            name,
            None,
            study=name,
            tip=study.get(
                "contacts_text", tr("Bodies that touch are bonded (glued) automatically when it solves")
            ),
        ),
        mesh,
    ]
    if study.get("type") == rules.MOLDING:  # (one part: no contacts)
        children[-2] = bcore._node(
            "sim_process:" + name,
            tr("Process Settings"),
            "sim_process",
            "sim_process",
            name,
            None,
            study=name,
            tip=tr("Injection time, temperatures and the machine's highest pressure"),
        )
    if study.get("own_rows") or study.get("own_without"):  # (a solver of its own: no elements, no touching bodies)
        children = [c for c in children if c["kind"] not in study.get("own_without", ())] + list(study.get("own_rows") or [])
    if study.get("solved"):
        results = bcore._node(
            "sim_results:" + name,
            tr("Results"),
            "sim_results",
            "sim_results",
            name,
            None,
            study=name,
            tip=study.get("results_text", tr("Double-click to show the results")),
        )
        if study.get("out_of_date"):
            results["status"] = "warning"
            results["label"] = tr("Results (out of date)")
            results["tip"] = (
                tr("The design or the study changed after the solve: solve again for results "
                "that match it")
            )
        children.append(results)
    node = bcore._node(
        "sim_study:" + name,
        study["label"],
        STUDY_ICONS.get(study.get("type"), "sim_study"),
        "sim_study",
        name,
        None,
        children=children,
        object_label=study.get("object_label", study["label"]),
    )
    node["active"] = bool(active)
    node["tip"] = (
        tr("Active study: the SETUP commands work on it")
        if active
        else tr("Double-click to make it the active study")
    )
    return node


def tree(doc_label, units, studies, active, model_bodies, views=()):
    """The browser in the SIMULATION workspace: Document Settings, Named Views, then Fusion's
    simulation model with the design's bodies and the studies under it (research 4).
    `studies`: [study dict] (study_node); `active`: name of the active study; `model_bodies`:
    [{"name", "label", "visible", "in_study"}]."""
    settings = bcore._node(
        "settings",
        tr("Document Settings"),
        "tl_settings",
        "settings",
        children=[
            bcore._node(
                "settings:units",
                tr("Units: {units}", units=units),
                "units",
                "units",
                tip=tr("Click to change the units of this design"),
            )
        ],
    )
    named = [
        bcore._node("view:" + label, label.upper(), "nav_lookat", "view", command)
        for label, command in bcore.NAMED_VIEWS
    ]
    named += [bcore._node("saved_view:" + v, v, "nav_lookat", "saved_view", v) for v in views or ()]
    rows = []
    for body in model_bodies or []:
        row = bcore._node(
            "sim_body:" + body["name"],
            body["label"],
            "box",
            "sim_body",
            body["name"],
            body.get("visible"),
            object_label=body.get("object_label", body["label"]),
        )
        if not body.get("in_study", True):
            row["status"] = "suppressed"
            row["tip"] = tr("Left out of the active study (right-click: Include in Study)")
        rows.append(row)
    model_children = []
    if rows:
        model_children.append(bcore._folder("sim_bodies", tr("Bodies"), rows))
    model_children += [study_node(s, s["name"] == active) for s in studies or []]
    model = bcore._node(
        "sim_model",
        tr("Simulation Model"),
        "workspace_simulation",
        "sim_model",
        children=model_children,
        tip=tr("The design as it is now: every study uses its bodies"),
    )
    children = [settings, bcore._node("views", tr("Named Views"), "folder", "views", children=named)]
    children.append(model)
    return bcore._node("document", doc_label, "document", "sim_document", children=children)


# Rows that start open in the SIMULATION browser (keys made per study start open too).
OPEN_KEYS = ("sim_model", "sim_bodies")
OPEN_PREFIXES = ("sim_loadcase:", "sim_constraints:", "sim_loads:", "sim_mesh:")

# What the right-click menu offers per kind of row, in Fusion's order (research 4; the
# entries that do not apply to a row are left out by simulation_browser).
MENUS = {
    "sim_study": [
        tr("Activate"),
        tr("Settings"),
        tr("Clone Study"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "sim_materials": [tr("Study Materials")],
    "sim_shape_criteria": [tr("Shape Criteria"), tr("Symmetry")],
    "sim_shape_regions": [tr("Preserve Region")],
    "sim_loadcase": [
        tr("Activate Load Case"),
        tr("Load Case Attributes"),
        "-",
        tr("Structural Constraints"),
        tr("Structural Loads"),
        tr("Thermal Loads"),
        tr("Cooling"),
        tr("Airflow Settings"),
        tr("Injection Locations"),
        "-",
        tr("New Load Case"),
        tr("Clone Load Case"),
        "-",
        tr("Rename"),
        tr("Delete Load Case"),
    ],
    "sim_folder": [],
    "sim_item": [tr("Edit"), "-", tr("Suppress"), "-", tr("Rename"), tr("Delete")],
    "sim_gravity": [tr("Edit Gravity"), "-", tr("Toggle Gravity Off")],
    "sim_process": [tr("Process Settings"), tr("Setup Summary")],
    "sim_contacts": [tr("Automatic Contacts"), tr("Manual Contacts"), tr("Contact Manager")],
    "sim_mesh": [tr("Generate Mesh"), tr("Mesh Settings"), tr("Local Mesh Control")],
    "sim_results": [tr("Show Results"), "-", tr("Solve")],
    "sim_body": [tr("Show/Hide"), "-", tr("Exclude from Study")],
    "sim_model": [],
    "sim_document": [tr("Rename")],
}


_COMMAND_OF = {
    "Structural Constraints": "Fission180_SimConstraints",
    "Structural Loads": "Fission180_SimLoads",
    "Thermal Loads": "Fission180_SimThermalLoads",
    "Cooling": "Fission180_SimCooling",
    "Airflow Settings": "Fission180_SimAirflow",
    "Injection Locations": "Fission180_SimInjectionLocations",
}


def menu_for(node):
    """Right-click entries for a row of the SIMULATION browser ("-" is a separator)."""
    entries = list(MENUS.get(node.get("kind"), []))
    if node.get("kind") == "sim_study" and node.get("active"):
        entries = [e for e in entries if e != "Activate"]
    if node.get("kind") == "sim_loadcase":
        if node.get("active") or node.get("only_case"):
            entries = [e for e in entries if e != "Activate Load Case"]
        if node.get("only_case"):
            entries = [e for e in entries if e != "Delete Load Case"]
        kind = node.get("study_type") or rules.STATIC
        left_out = {e for e, name in _COMMAND_OF.items() if rules.refuses(kind, name)}
        entries = [e for e in entries if e not in left_out]
        while entries and entries[-1] == "-":
            entries.pop()
    if node.get("kind") == "sim_body" and node.get("status") == "suppressed":
        entries = [tr("Include in Study") if e == "Exclude from Study" else e for e in entries]
    if node.get("kind") == "sim_item" and node.get("status") == "suppressed":
        entries = [tr("Unsuppress") if e == "Suppress" else e for e in entries]
    if node.get("kind") == "sim_item":
        edit = {
            "load": tr("Edit Load"),
            "mesh": tr("Edit Local Mesh Control"),
            "preserve": tr("Edit Preserve Region"),
        }.get(node.get("category"), tr("Edit Constraint"))
        entries = [edit if e == "Edit" else e for e in entries]
    return entries


# -- glyph geometry (simulation_glyphs.py draws them with Coin) ---------------------------------
GLYPH_PIXELS = 46.0  # the length of a load arrow on the screen
GLYPH_MIN_MM = 0.2


def glyph_size(mm_per_pixel, pixels=GLYPH_PIXELS):
    """Size (mm) of a glyph that is `pixels` long on the screen at `mm_per_pixel`."""
    try:
        return max(float(mm_per_pixel) * float(pixels), GLYPH_MIN_MM)
    except (TypeError, ValueError):
        return 5.0


def norm(v):
    length = math.sqrt(sum(float(c) ** 2 for c in v))
    if length <= 1e-12:
        return None
    return tuple(float(c) / length for c in v)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def perpendicular(v):
    """A unit vector at right angles to `v`."""
    v = norm(v) or (0.0, 0.0, 1.0)
    other = (1.0, 0.0, 0.0) if abs(v[0]) < 0.9 else (0.0, 1.0, 0.0)
    return norm(cross(v, other))


def arc_points(centre, axis, radius, sweep_deg=270.0, count=24, start=None):
    """Points on an arc of `sweep_deg` degrees around `axis` through `centre` (a moment's
    curved arrow), turning the right-hand way about the axis."""
    axis = norm(axis) or (0.0, 0.0, 1.0)
    u = norm(start) if start is not None else perpendicular(axis)
    if u is None or abs(sum(a * b for a, b in zip(u, axis))) > 0.99:
        u = perpendicular(axis)
    w = cross(axis, u)
    out = []
    for i in range(count + 1):
        t = math.radians(sweep_deg) * i / float(count)
        c, s = math.cos(t), math.sin(t)
        out.append(tuple(centre[k] + radius * (c * u[k] + s * w[k]) for k in range(3)))
    return out


def arc_tangent(axis, point, centre):
    """The direction an arc around `axis` runs at `point` (unit)."""
    axis = norm(axis) or (0.0, 0.0, 1.0)
    radial = norm([p - c for p, c in zip(point, centre)]) or perpendicular(axis)
    return norm(cross(axis, radial))


def grid_fractions(count):
    """`count` evenly spread fractions inside 0..1 (the middle of `count` equal slices)."""
    count = max(int(count), 1)
    return [(i + 0.5) / count for i in range(count)]


def samples_per_side(extent, spacing, most=5):
    """How many glyphs across a face side `extent` long when glyphs are `spacing` apart."""
    if spacing <= 0:
        return 1
    return max(1, min(int(most), int(round(float(extent) / float(spacing)))))


# -- values typed with a unit (Fusion: every value field takes a unit override, research 6) -----
# family -> (unit Fission 180's engine works in, {unit typed (normalised): factor to that unit})
QUANTITIES = {
    "force": (
        "N",
        {
            "n": 1.0,
            "kn": 1000.0,
            "lbf": 4.4482216152605,
            "lb": 4.4482216152605,
            "kgf": 9.80665,
        },
    ),
    "pressure": (
        "MPa",
        {
            "mpa": 1.0,
            "n/mm2": 1.0,
            "n/m2": 1e-6,
            "kn/m2": 1e-3,
            "kpa": 1e-3,
            "pa": 1e-6,
            "gpa": 1000.0,
            "bar": 0.1,
            "psi": 0.00689475729,
            "ksi": 6.89475729,
        },
    ),
    "moment": (
        "N mm",
        {
            "nmm": 1.0,
            "nm": 1000.0,
            "knm": 1e6,
            "ncm": 10.0,
            "lbfin": 112.984829,
            "lbfft": 1355.81795,
            "inlbf": 112.984829,
            "ftlbf": 1355.81795,
        },
    ),
    "length": (
        "mm",
        {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, '"': 25.4, "ft": 304.8, "um": 0.001},
    ),
    "acceleration": (
        "mm/s^2",
        {"mm/s2": 1.0, "m/s2": 1000.0, "g": 9806.65, "in/s2": 25.4, "ft/s2": 304.8},
    ),
    "density": (
        "kg/m^3",
        {"kg/m3": 1.0, "g/cm3": 1000.0, "kg/l": 1000.0, "lb/ft3": 16.01846337, "lb/in3": 27679.90471},
    ),
    "angle": ("deg", {"deg": 1.0, "°": 1.0, "rad": 180.0 / math.pi}),
    "speed": (
        "mm/s",
        {"mm/s": 1.0, "cm/s": 10.0, "m/s": 1000.0, "km/h": 1e6 / 3600.0, "in/s": 25.4, "ft/s": 304.8,
         "mph": 447.04},
    ),
    "time": ("s", {"s": 1.0, "ms": 1e-3, "us": 1e-6, "min": 60.0}),
    "angular velocity": (
        "rad/s",
        {"rad/s": 1.0, "deg/s": math.pi / 180.0, "rpm": math.pi / 30.0, "rev/s": 2.0 * math.pi},
    ),
    "angular acceleration": (
        "rad/s^2",
        {"rad/s2": 1.0, "deg/s2": math.pi / 180.0, "rev/s2": 2.0 * math.pi},
    ),
    "mass": ("kg", {"kg": 1.0, "g": 0.001, "t": 1000.0, "lb": 0.45359237, "lbm": 0.45359237, "oz": 0.028349523125}),
    "temperature": ("°C", {"°c": 1.0, "c": 1.0, "degc": 1.0, "k": 1.0, "°f": 5.0 / 9.0,
                           "f": 5.0 / 9.0, "degf": 5.0 / 9.0}),
    "power": ("W", {"w": 1.0, "kw": 1000.0, "btu/h": 0.29307107, "btu/hr": 0.29307107,
                    "hp": 745.699872}),
    "heat flux": (
        "W/m²",
        {"w/m2": 1.0, "kw/m2": 1000.0, "w/cm2": 1e4, "w/mm2": 1e6, "btu/(hft2)": 3.15459075,
         "btu/hft2": 3.15459075, "btu/h/ft2": 3.15459075},
    ),
    "convection": (
        "W/(m² K)",
        {"w/(m2k)": 1.0, "w/m2k": 1.0, "w/m2/k": 1.0, "w/(m2°c)": 1.0, "w/m2°c": 1.0,
         "btu/(hft2°f)": 5.67826334, "btu/hft2°f": 5.67826334, "btu/(hft2f)": 5.67826334},
    ),
    "percent": ("%", {"%": 1.0}),
    "number": ("", {}),
}
QUANTITIES.update(core.cooling_core.QUANTITIES)
# what 0 °C is in the other temperature units
ZERO_AT = {"k": 273.15, "°f": 32.0, "f": 32.0, "degf": 32.0}
FAMILY_OF_UNIT = {"N": "force", "MPa": "pressure", "N mm": "moment", "mm": "length"}


def _unit_key(text):
    key = text.strip().lower().replace("²", "2").replace("^", "")
    for ch in (" ", "*", "·", "-", "."):
        key = key.replace(ch, "")
    return key


# "5 MN" and "5 mN" differ by a billion: these are read as they are written
_CASED = {"MN": ("force", 1e6), "mN": ("force", 1e-3), "MNm": ("moment", 1e9),
          "MW": ("power", 1e6), "mW": ("power", 1e-3)}


def parse_quantity(text, family, shown=None):
    """A value typed in a field ("100", "100 N", "0.5 kN", "2*50 N", "10 lbf") in the unit the
    engine works in for `family` (QUANTITIES). A bare number is in `shown`, the unit the field
    shows (the engine's when None). Raises SimulationError with a sentence."""
    unit, factors = QUANTITIES.get(family, ("", {}))
    raw = typed_number.western(text).strip()
    if not raw:
        raise core.SimulationError(tr("Type a value."))
    found = re.match(r"(?:%s|[-+*/()\s])*" % typed_number.NUMBER.pattern, raw)
    typed, rest = raw[: found.end()], raw[found.end() :].strip()
    if not typed.strip():
        raise core.SimulationError(tr("{typed} is not a number.", typed=repr(raw)))
    try:
        value = typed_number.worked_out(typed)
    except ValueError as exc:
        raise core.SimulationError(str(exc))
    if family == "temperature":
        key = _unit_key(rest or shown or unit)
        if key in factors:
            return (value - ZERO_AT.get(key, 0.0)) * factors[key]
    if not rest:
        return value * unit_factor(family, shown)
    key = _unit_key(rest)
    cased = _CASED.get(rest.replace(" ", ""))
    if cased is not None and cased[0] == family:
        return value * cased[1]
    if rest == "mPa":
        raise core.SimulationError(tr("mPa is a millionth of a kPa: MPa (newton per mm²) is meant."))
    if family == "force" and key in ("kg", "g"):
        raise core.SimulationError(
            tr("kg is a mass, not a force: {typed} kgf is what it weighs, or type newtons.", typed=typed.strip())
        )
    if key in factors:
        return value * factors[key]
    if _unit_key(unit) == key:
        return value
    known = ", ".join(sorted({k for k in factors if k not in ('"',)}))
    raise core.SimulationError(
        tr("{unit} is not a unit this field takes ({units}).", unit=rest, units=known)
        if known
        else tr("{unit} is not a unit this field takes.", unit=rest)
    )


def format_quantity(value, family, digits=6, shown=None):
    """`value` (in the engine's unit of `family`) as a field shows it, in `shown` (the engine's
    unit when None): "100 N", "22.48 lbf"."""
    unit = shown or QUANTITIES.get(family, ("", {}))[0]
    value = value / unit_factor(family, unit)
    if family == "temperature":
        value += ZERO_AT.get(_unit_key(unit), 0.0)
    text = core.fmt(value, digits)
    return text + (" " + unit if unit else "")


def unit_factor(family, unit):
    """How many of the engine's units of `family` one `unit` is (1 for the engine's own)."""
    base, factors = QUANTITIES.get(family, ("", {}))
    if not unit or _unit_key(unit) == _unit_key(base):
        return 1.0
    return factors.get(_unit_key(unit), 1.0)


# The units the value fields of a design show (Fusion: Simulation follows the document's units,
# research 6): N, MPa and N mm with a metric length, lbf, psi and lbf in with inches or feet.
# The engine keeps N, MPa, N mm and mm whatever the design shows.
UNIT_SETS = {
    "mm": {
        "force": "N",
        "pressure": "MPa",
        "moment": "N mm",
        "length": "mm",
        "acceleration": "m/s^2",
        "density": "kg/m^3",
        "mass": "kg",
    },
    "cm": {
        "force": "N",
        "pressure": "MPa",
        "moment": "N mm",
        "length": "cm",
        "acceleration": "m/s^2",
        "density": "kg/m^3",
        "mass": "kg",
    },
    "m": {
        "force": "N",
        "pressure": "MPa",
        "moment": "N m",
        "length": "m",
        "acceleration": "m/s^2",
        "density": "kg/m^3",
        "mass": "kg",
    },
    "in": {
        "force": "lbf",
        "pressure": "psi",
        "moment": "lbf in",  # no-tr
        "length": "in",
        "acceleration": "in/s^2",
        "density": "lb/ft^3",
        "mass": "lb",
    },
    "ft": {
        "force": "lbf",
        "pressure": "psi",
        "moment": "lbf ft",  # no-tr
        "length": "ft",
        "acceleration": "ft/s^2",
        "density": "lb/ft^3",
        "mass": "lb",
    }
}
for _length, _set in UNIT_SETS.items():
    _imperial = _length in ("in", "ft")
    _set["speed"] = _length + "/s"
    _set["temperature"] = "°F" if _imperial else "°C"
    _set["power"] = "BTU/h" if _imperial else "W"
    _set["heat flux"] = "BTU/(h ft²)" if _imperial else "W/m²"
    _set["convection"] = "BTU/(h ft² °F)" if _imperial else "W/(m² K)"
    _set.update(core.cooling_core.INCH_UNITS if _imperial else {})

# The values of the thermal loads, for the dialog and the browser: (option, label, family, tip)
THERMAL_VALUES = {
    "applied_temperature": (
        ("temperature", tr("Temperature"), "temperature", tr("What the picks are kept at")),
    ),
    "heat_source": (
        ("magnitude", tr("Heat"), "power", tr("Heat into the picks (below 0: out of them)")),
        ("flux", tr("Heat per area"), "heat flux", tr("Heat into every picked face, per area")),  # no-tr (the family)
    ),
    "convection": (
        (
            "film",
            tr("Convection Value"),
            "convection",
            tr("How well the air or liquid takes heat: still air 5 to 10 W/(m² K), a fan 25 to 100, "
            "water 500 and more"),
        ),
        ("ambient", tr("Ambient Temperature"), "temperature", tr("The air's or liquid's temperature")),
    ),
    "radiation": (
        (
            "emissivity",
            tr("Emissivity"),
            "number",
            tr("From 0 to 1: polished metal 0.05, oxidised metal 0.6, paint and plastic 0.9"),
        ),
        ("ambient", tr("Ambient Temperature"), "temperature", tr("What is around the part")),
    ),
    "internal_heat": (("magnitude", tr("Heat"), "power", tr("The heat made inside the bodies")),),
}
MAGNITUDE_FAMILY = {  # (the other loads: force)
    "pressure": "pressure",
    "moment": "moment",
    "remote_moment": "moment",
    "linear_global": "acceleration",
    "hydrostatic": "density",
}


def unit_set(doc_unit):
    """{family: unit shown} for a design whose length unit is `doc_unit` ("mm", "in", ...)."""
    return dict(UNIT_SETS.get(doc_unit or "mm", UNIT_SETS["mm"]))


def describe(category, kind, opts, units=None):
    """The engine's short text of a constraint or load ("Force 100 N") with its values in the
    design's units (`units` from unit_set)."""
    units = units or unit_set("mm")
    text = core.describe(category, kind, opts)
    try:
        opts = core.options(category, kind, opts)
        title = core.kind_info(category, kind)["title"]
        if category == "load" and kind == "point_mass":
            return tfmt("{load} {value}", load=title, value=format_quantity(opts["mass"], "mass", 4, units.get("mass")))
        if kind in core.cooling_core.KINDS:
            return core.cooling_core.describe(kind, opts, units)
        from . import simulation_motion_ui_core

        moves = simulation_motion_ui_core.describe(kind, opts, units)
        if moves is not None:
            return moves
        if kind in THERMAL_VALUES:
            area = opts.get("spread") == "area"
            shown = [
                format_quantity(opts[key], family, 4, units.get(family))
                for key, _label, family, _tip in THERMAL_VALUES[kind]
                if key not in ("magnitude", "flux") or (key == "flux") == area
            ]
            return tfmt("{load} {value}", load=title, value=", ".join(shown))
        if category == "load" and "magnitude" not in opts:
            return text  # (rad/s: the same in every design)
        if category == "constraint" and kind == "bolt_connector":
            family = {"axial": "force", "torque": "moment"}.get(opts["preload"])
            if family is None:
                return title
            value = opts["force"] if family == "force" else opts["torque"]
            value = format_quantity(value, family, 4, units.get(family))
            if family == "force":
                return tr("{connector} (preload {value})", connector=title, value=value)
            return tr("{connector} (tightened with {value})", connector=title, value=value)
        if category == "load":
            family = MAGNITUDE_FAMILY.get(kind, "force")
            return tfmt(
                "{load} {value}",
                load=title,
                value=format_quantity(opts.get("magnitude", 0.0), family, 4, units.get(family)),
            )
        if category == "preserve":
            return core._shape_rules().describe_region(
                opts, lambda mm: format_quantity(mm, "length", 4, units.get("length"))
            )
        if category == "mesh":
            return tfmt(
                "{control} {size}",
                control=title,
                size=format_quantity(opts.get("size", 0.0), "length", 4, units.get("length")),
            )
        if category == "constraint" and kind == "displacement":
            parts = [
                "%s %s" % (a.upper(), format_quantity(opts[a], "length", 4, units.get("length")))
                for a in ("x", "y", "z")
                if opts.get(a) is not None
            ]
            return tfmt("{constraint} ({parts})", constraint=title, parts=", ".join(parts))
    except Exception:
        pass
    return text
