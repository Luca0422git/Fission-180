# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Simulation workspace, limited to the Static Stress study (outline 7.18): the rules,
without FreeCAD and without Qt, so they are unit tested on their own.

What lives here: the study types Fusion lists and which Fission 180 can solve,
the study settings and their defaults, the kinds of constraints and loads with their options
(checked and described in plain sentences), the mesh size rule, the units, the safety factor,
result statistics, the colour scale of the results and its legend, and the pre-check (what is
missing before a solve). The document side (studies in the design, FreeCAD's FEM objects,
Gmsh and CalculiX) is simulation.py; the dialogs are simulation_ui.py and the results display
simulation_results_ui.py. Spec: docs/fission180/parity/simulation.md; Fusion's behaviour with
sources: docs/fission180/dev/research/fusion-simulation.md.

Units inside Fission 180's simulation: millimetres (mm), newtons (N), megapascals (MPa = N/mm2),
newton-millimetres (N mm) for moments, tonnes per cubic millimetre are never shown: densities
are kept in kg/m3 and converted where CalculiX needs them (FreeCAD's writer does that).
"""

import json
import math
from .i18n import Text, pair, shown, tfmt, tjoin, tr, trn

# -- study types -----------------------------------------------------------------------------------
# (key, Fusion's name, available in Fission 180). The New Study dialog shows them all, like Fusion,
# and greys out every type Fission 180 cannot solve yet with a sentence that says so.
STUDY_TYPES = (
    ("static_stress", tr("Static Stress"), True),
    ("modal", tr("Modal Frequencies"), True),
    ("thermal", tr("Thermal"), True),
    ("thermal_stress", tr("Thermal Stress"), True),
    ("buckling", tr("Structural Buckling"), True),
    ("nonlinear_static", tr("Nonlinear Static Stress"), True),
    ("event", tr("Event Simulation"), True),
    ("quasi_static", tr("Quasi-Static Event Simulation"), True),
    ("shape_optimization", tr("Shape Optimization"), True),
    ("electronics_cooling", tr("Electronics Cooling"), True),
    ("injection_molding", tr("Injection Molding"), True),
)
MESH_NOT_TOLD = (
    tr("The mesh does not say which elements are %s's: a study whose bodies behave differently needs the "
    "mesher Gmsh.")
)
NOT_AVAILABLE = tr("Fission 180 does not solve studies of this type yet.")
# A type that is built but still being checked says so instead.
NOT_AVAILABLE_BY_TYPE = {}


def not_available_text(key):
    return NOT_AVAILABLE_BY_TYPE.get(key, NOT_AVAILABLE)


def study_type_title(key):
    for k, title, _ok in STUDY_TYPES:
        if k == key:
            return title
    return str(key)


def study_type_available(key):
    return any(k == key and ok for k, _t, ok in STUDY_TYPES)


# -- settings --------------------------------------------------------------------------------------
# A study's settings (Fusion: Study Settings). Kept as JSON in the study object.
DEFAULT_SETTINGS = {
    "mesh": {
        "size_pct": 10.0,  # Average Element Size, % of the model size (see model_size())
        "size_mm": 0.0,  # Average Element Size as a length (mm); 0 = use size_pct
        "order": "parabolic",  # parabolic (2nd order, Fusion's default) | linear
        "curved": True,  # curved (mid-side nodes on the geometry) parabolic elements
        "scale_per_part": False,  # Fusion: Scale Mesh Size Per Part
        "min_pct": 20.0,  # smallest element, % of the average size
        "max_turn": 60.0,  # degrees an element may turn along a curve
        "adjacent_ratio": 1.5,  # largest size ratio of neighbouring elements (local controls)
        "aspect_ratio": 10.0,  # elements longer than this x their height are reported
        # each body's elements at most THIN_WALL_FACTOR x its wall thickness (thin_wall_sizes)
        "thin_walls": True,
    },
    "adaptive": {
        # Fusion's Adaptive Mesh Refinement: "none" (default) or "custom"/"low"/"medium"/
        # "high" (see ADAPTIVE_LEVELS): solve, make the elements where the result changes the
        # most smaller, solve again, until the largest value changes by less than `tolerance`
        # % or `passes` solves were made
        "level": "none",
        "passes": 4,
        "tolerance": 5.0,  # %
        "portion": 10.0,  # % of the elements refined in each pass
        "result": "von_mises",  # von_mises | displacement | principal_1 | principal_3
    },
    "gravity": {"on": False, "direction": [0.0, 0.0, -1.0], "g": 9806.65},  # mm/s2
    "safety_basis": "yield",  # yield | ultimate: what the safety factor divides
    # the type Fusion's automatic contacts get (CONTACT_TYPES; a pair can have its own in the
    # study's "contacts", Contact Manager): bonded = bodies that touch are glued
    "contacts": "bonded",
    "contact_tolerance": 0.1,  # mm: faces closer than this touch
    # mm: Offset Bonded's search distance: bodies farther apart than the contact tolerance but
    # closer than this can be glued across their gap (Contact Manager, or as the automatic type)
    "offset_search": 1.0,
    # Fusion's Remove rigid body modes (General tab, off): for a model held by nothing whose
    # loads balance; Fission 180 holds each free piece at three of its corners, statically
    # determinate (the 3-2-1 rule), so the balanced loads give no reaction there
    "remove_rigid": False,
    # keep the mesh and the results in the design file (off: only the summary is saved, the
    # coloured results need a new solve after reopening; a fine mesh can add many MB)
    "keep_results": True,
    # Modal Frequencies and Structural Buckling (simulation_studies_core.py): how many modes, 0 =
    # the type's own number; only frequencies in this range (Hz, 0: no limit); whether the loads
    # press and pull on the model while it vibrates (Fusion's Compute Preloaded Modes, off)
    "modes": 0,
    "frequency_min": 0.0,
    "frequency_max": 0.0,
    "preload": False,
    # Modal Frequencies: how much the part shakes at a frequency (Hz; simulation_shake_core.py)
    # with this damping (%), when its loads swing to and fro ("loads") or what holds it shakes
    # ("holding") with so many g along this direction
    "shake": False,
    "shake_hz": 50.0,
    "damping": 2.0,
    "shake_by": "loads",
    "shake_g": 1.0,
    "shake_direction": [0.0, 0.0, 1.0],
    # Thermal Stress: the temperature (°C) the parts were made and put together at, without stress
    "stress_free": 25.0,
    # Thermal: the temperatures over time (simulation_time_core.py; Fusion has none) from this
    # temperature (°C) on, for so many seconds, kept at so many moments
    "over_time": False,
    "start_temperature": 20.0,
    "duration": 600.0,
    "moments": 20,
    # Injection Molding (simulation_molding_core.py): 0 = Automatic, or the plastic's own
    "molding": {
        "injection_time": 0.0,  # s; Automatic: the time with the least pressure (Fusion's rule)
        "melt_temperature": 0.0,  # °C
        "mold_temperature": 0.0,  # °C
        "max_pressure": 180.0,  # MPa the machine can give (the usual machine of Fusion's help)
        "opening": "auto",  # the way the mold opens, for the clamp force: auto | x | y | z
    },
    # Nonlinear Static Stress (simulation_nonlinear_core.py): Fusion's Number of Steps; how the loads
    # come on over them ("ramp", "unload" or "table": [[time 0..1, share of the load], ...])
    "steps": 10,
    "load_curve": "ramp",
    "load_table": [[0.0, 0.0], [0.5, 1.0], [1.0, 0.0]],
    # The event studies (simulation_motion_core.py): Quasi-Static's results per step; Event Simulation's
    # length (s) and results in all; the friction of every pair of bodies that can meet; Rayleigh
    # damping (alpha 1/s, beta s)
    "step_intervals": 10,
    "event_duration": 0.001,
    "event_intervals": 20,
    "friction": 0.1,
    "rayleigh": False,
    "rayleigh_alpha": 0.0,
    "rayleigh_beta": 0.0,
}
ABSOLUTE_ZERO = -273.15  # °C
STEFAN_BOLTZMANN = 5.670374419e-11  # mW/(mm2 K4): W/(m2 K4) x 1e-3

ADAPTIVE_LEVELS = {
    # level: (passes, tolerance %, portion %)
    "low": (2, 10.0, 10.0),
    "medium": (4, 5.0, 10.0),
    "high": (6, 2.0, 15.0),
}
ADAPTIVE_RESULTS = ("von_mises", "displacement", "principal_1", "principal_3")
# (what the other study types can watch: simulation_studies_core.adaptive_results)
ADAPTIVE_RESULTS += ("temperature", "heat_flux", "frequency")

MESH_ORDERS = ("parabolic", "linear")
SAFETY_BASES = ("yield", "ultimate")
REMOTE_HOLDS = ("x", "y", "z", "rx", "ry", "rz")  # (movement, then turning, of a Remote)
PER_BODY = "per_body"  # (the summary's basis when the study's bodies differ)


def basis_title(basis, breaks=False):
    """What a safety factor divides, in words; breaks: breaks_first of a body judged by its yield
    strength."""
    if breaks and basis == "yield":
        return tr("Yield strength, or the ultimate tensile strength where that is lower")
    return {
        "ultimate": tr("Ultimate tensile strength"),
        PER_BODY: tr("Per body (Study Materials)"),
    }.get(basis, tr("Yield strength"))


def settings(data=None):
    """The full settings of a study: the defaults with `data` (a dict or JSON) on top,
    unknown keys dropped, wrong types replaced by the default."""
    if isinstance(data, str):
        try:
            data = json.loads(data or "{}")
        except ValueError:
            data = {}
    data = data if isinstance(data, dict) else {}
    out = json.loads(json.dumps(DEFAULT_SETTINGS))
    for key, default in DEFAULT_SETTINGS.items():
        value = data.get(key)
        if isinstance(default, dict):
            if isinstance(value, dict):
                for sub, sub_default in default.items():
                    if sub in value and _same_kind(value[sub], sub_default):
                        out[key][sub] = value[sub]
        elif value is not None and _same_kind(value, default):
            out[key] = value
    if out["mesh"]["order"] not in MESH_ORDERS:
        out["mesh"]["order"] = DEFAULT_SETTINGS["mesh"]["order"]
    if out["safety_basis"] not in SAFETY_BASES:
        out["safety_basis"] = DEFAULT_SETTINGS["safety_basis"]
    mesh = out["mesh"]
    mesh["size_pct"] = min(max(float(mesh["size_pct"]), 0.5), 50.0)
    mesh["size_mm"] = max(float(mesh["size_mm"]), 0.0)
    mesh["min_pct"] = min(max(float(mesh["min_pct"]), 1.0), 100.0)
    mesh["max_turn"] = min(max(float(mesh["max_turn"]), 1.0), 90.0)
    mesh["adjacent_ratio"] = min(max(float(mesh["adjacent_ratio"]), 1.05), 10.0)
    mesh["aspect_ratio"] = min(max(float(mesh["aspect_ratio"]), 1.5), 1000.0)
    adaptive = out["adaptive"]
    if adaptive["level"] not in ("none", "custom") + tuple(ADAPTIVE_LEVELS):
        adaptive["level"] = "none"
    if adaptive["result"] not in ADAPTIVE_RESULTS:
        adaptive["result"] = "von_mises"
    adaptive["passes"] = int(min(max(int(adaptive["passes"]), 1), 10))
    adaptive["tolerance"] = min(max(float(adaptive["tolerance"]), 0.1), 50.0)
    adaptive["portion"] = min(max(float(adaptive["portion"]), 1.0), 100.0)
    out["contact_tolerance"] = min(max(float(out["contact_tolerance"]), 0.0), 10.0)
    try:
        search = float(out.get("offset_search", DEFAULT_SETTINGS["offset_search"]))
    except (TypeError, ValueError):
        search = DEFAULT_SETTINGS["offset_search"]
    out["offset_search"] = min(max(search, 0.0), 100.0) if search == search else 1.0
    if not contact_type_available(out["contacts"]):
        out["contacts"] = DEFAULT_SETTINGS["contacts"]
    out["modes"] = min(max(int(out["modes"]), 0), 100)
    for key in ("frequency_min", "frequency_max"):
        out[key] = max(float(out[key]), 0.0)
    for key in ("stress_free", "start_temperature"):
        out[key] = max(float(out[key]), ABSOLUTE_ZERO)
    out["shake_hz"] = min(max(float(out["shake_hz"]), 1e-3), 1e9)
    out["damping"] = min(max(float(out["damping"]), 0.01), 99.0)
    out["shake_g"] = max(abs(float(out["shake_g"])), 0.0)
    if out["shake_by"] not in ("loads", "holding"):
        out["shake_by"] = DEFAULT_SETTINGS["shake_by"]
    if not _vector_ok(out["shake_direction"]):
        out["shake_direction"] = list(DEFAULT_SETTINGS["shake_direction"])
    out["duration"] = min(max(float(out["duration"]), 0.01), 1e9)
    out["moments"] = min(max(int(out["moments"]), 2), 100)
    from . import simulation_molding_core  # (it imports this module)

    out["molding"] = simulation_molding_core.clean(out["molding"])
    out["steps"] = min(max(int(out["steps"]), 1), 1000)
    out["step_intervals"] = min(max(int(out["step_intervals"]), 1), 100)
    out["event_intervals"] = min(max(int(out["event_intervals"]), 1), 100)
    out["event_duration"] = min(max(float(out["event_duration"]), 1e-6), 10.0)
    out["friction"] = min(max(float(out["friction"]), 0.0), 10.0)
    for key in ("rayleigh_alpha", "rayleigh_beta"):
        out[key] = max(float(out[key]), 0.0)
    if out["load_curve"] not in ("ramp", "unload", "table"):
        out["load_curve"] = DEFAULT_SETTINGS["load_curve"]
    rows = out["load_table"]
    if not all(isinstance(r, (list, tuple)) and len(r) == 2 and all(map(_number_ok, r)) for r in rows):
        out["load_table"] = [list(r) for r in DEFAULT_SETTINGS["load_table"]]
    return out


def adaptive_plan(adaptive):
    """(passes, tolerance %, portion %) of the adaptive refinement settings, or None when it
    is off. A named level ("low"/"medium"/"high") uses its own numbers; "custom" the
    settings'. `passes` counts every solve, the first one included."""
    level = (adaptive or {}).get("level", "none")
    if level == "none":
        return None
    if level in ADAPTIVE_LEVELS:
        return ADAPTIVE_LEVELS[level]
    return (int(adaptive["passes"]), float(adaptive["tolerance"]), float(adaptive["portion"]))


def converged(previous, current, tolerance_pct):
    """True when `current` differs from `previous` by at most `tolerance_pct` % (of the
    larger of the two)."""
    if previous is None or current is None:
        return False
    scale = max(abs(previous), abs(current))
    if scale <= 1e-300:
        return True
    return abs(current - previous) / scale * 100.0 <= tolerance_pct


def _same_kind(value, default):
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, (int, float)):
        # (NaN and infinity stopped the solve with "syntax error")
        return _number_ok(value)
    if isinstance(default, list):
        return isinstance(value, (list, tuple))
    return isinstance(value, type(default))


def model_size(bbox):
    """The model size the mesh size is a percentage of: the diagonal of the bounding box of
    everything in the study (xmin, ymin, zmin, xmax, ymax, zmax), in mm."""
    dx, dy, dz = (bbox[3] - bbox[0]), (bbox[4] - bbox[1]), (bbox[5] - bbox[2])
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def element_size(bbox, size_pct, size_mm=0.0):
    """Average element size (mm) for `size_pct` % of the model size (or `size_mm` when it is
    given), never below 0.05 mm."""
    if size_mm and float(size_mm) > 0:
        return max(float(size_mm), 0.05)
    return max(model_size(bbox) * float(size_pct) / 100.0, 0.05)


# -- constraints and loads -------------------------------------------------------------------------
# Every kind: Fusion's name, what may be picked (faces / edges / vertices; "round" = only
# cylindrical faces, "flat" = only planar faces), its options with their defaults, and whether
# Fission 180 solves it yet (a kind not built yet stays in the dialog, greyed, with a sentence).
TARGETS_ANY = ("faces", "edges", "vertices")

CONSTRAINTS = {
    "fixed": {
        "title": tr("Fixed"),
        "targets": TARGETS_ANY,
        "options": {"x": True, "y": True, "z": True},
        "built": True,
    },
    "pin": {
        "title": tr("Pin", about="simulation constraint: holds a round hole"),
        "targets": ("faces",),
        "faces": "round",
        # Fusion's default holds radial and axial, leaves tangential free (research 3.4):
        # radial = the hole keeps its size and place, axial = no sliding along the pin,
        # tangential = no turning about it
        "options": {"radial": True, "axial": True, "tangential": False},
        "built": True,
    },
    "frictionless": {
        "title": tr("Frictionless"),
        # any face: no movement along the face's normal at each of its points, free to slide
        # along it (a flat face: a symmetry plane, a part resting on a smooth table)
        "targets": ("faces",),
        "options": {},
        "built": True,
    },
    "displacement": {
        "title": tr("Prescribed Displacement"),
        "targets": TARGETS_ANY,
        # None = free in that direction; a number = moved by that many mm (design axes)
        "options": {"x": 0.0, "y": None, "z": None},
        "built": True,
    },
    "remote": {
        "title": tr("Remote"),
        "targets": ("faces",),
        # The faces held from a point away from them, as Remote Force pushes from one: their
        # movement and turn as a whole, carried to `point` (mm, design coordinates), is nothing
        # in the directions that are on; the faces stay deformable. (Fusion has a Remote
        # constraint; its fields are not documented: these are Fission 180's choice.)
        "options": {
            "x": True,
            "y": True,
            "z": True,
            "rx": True,
            "ry": True,
            "rz": True,
            "point": [0.0, 0.0, 0.0],
        },
        "built": True,
    },
    # Prescribed movements of the event studies (simulation_motion_core.py). None = free in that
    # direction, 0 = held; by: displacement (mm) or velocity (mm/s, Event Simulation only). When: the
    # item's own curve (simulation_nonlinear.item_curve)
    "prescribed_translation": {
        "title": tr("Prescribed Translation"),
        "family": "motion",
        "targets": ("faces", "edges", "vertices", "bodies"),
        "options": {"x": 0.0, "y": None, "z": None, "by": "displacement"},
        "built": True,
    },
    # rigid bodies only; point: one of the axis (mm, design coordinates; [] = the body's middle)
    "prescribed_rotation": {
        "title": tr("Prescribed Rotation"),
        "family": "motion",
        "targets": ("bodies",),
        "options": {
            "by": "angle",
            "angle": 90.0,
            "velocity": 10.0,
            "axis": [0.0, 0.0, 1.0],
            "point": [],
        },
        "built": True,
    },
    # Connectors (Fusion keeps them with the constraints): they join faces, edges and corners
    # to each other and hold nothing in place. "roles": what each pick of the item is for
    # (simulation.item_roles), {role: {"targets", "word", "most"}}; "family": the item has a
    # dialog of its own (it is not in Structural Constraints' Type list).
    "rigid_connector": {
        "title": tr("Rigid Body Connector"),
        "family": "connector",
        "targets": TARGETS_ANY,
        "roles": {
            "anchor": {"targets": TARGETS_ANY, "word": "anchor point",  # no-tr
                       "pick": tr("pick the anchor point."),
                       "one": tr("pick only one anchor point."), "most": 1},
            "to": {"targets": TARGETS_ANY, "word": "faces, edges or corners to join",  # no-tr
                       "pick": tr("pick the faces, edges or corners to join.")},
        },
        # subtype: rigid (the picks move as one stiff piece with the anchor) or interpolation
        # (the anchor, a corner, follows the picks' average movement; they stay deformable);
        # x / y / z: the directions passed on
        "options": {"subtype": "rigid", "x": True, "y": True, "z": True},
        "built": True,
    },
    "bolt_connector": {
        "title": tr("Bolt Connector"),
        "family": "connector",
        "targets": ("edges", "faces"),
        "roles": {
            "head": {"targets": ("edges",), "round": True, "word": "bolt head's edge",  # no-tr
                       "pick": tr("pick the bolt head's edge."),
                       "one": tr("pick only one bolt head's edge."), "most": 1},
            "nut": {"targets": ("edges", "faces"), "round": True, "word": "nut's edge or face",  # no-tr
                       "pick": tr("pick the nut's edge or face."),
                       "one": tr("pick only one nut's edge or face."),
                    "most": 1},
        },
        # subtype: nut (the edge of the hole on the other side) or threaded (the round face
        # the bolt is screwed into); diameters in mm (0 = from the hole: the hole's own, and
        # 1.5 x the bolt's for the head); washers in mm (they only make the bolt longer);
        # preload: none | axial (force, N) | torque (N mm, F = T / (K d))
        "options": {
            "subtype": "nut",
            "diameter": 0.0,
            "head_diameter": 0.0,
            "material": "steel",
            "washer_head": 0.0,
            "washer_nut": 0.0,
            "preload": "none",
            "force": 1000.0,
            "torque": 1000.0,
            "friction": 0.2,
        },
        "built": True,
    },
}

LOADS = {
    "force": {
        "title": tr("Force"),
        "targets": TARGETS_ANY,
        # direction: normal (into a picked face, Fusion's default) or vector (any direction)
        "options": {
            "magnitude": 100.0,
            "direction": "normal",
            "vector": [0.0, 0.0, -1.0],
            "per_entity": False,
            "flip": False,
            # Fusion's Limit Target: only the circle of this radius (mm; 0: the whole face)
            # about `point` on the picked face; for a force with a direction (vector)
            "limit": 0.0,
            "point": [0.0, 0.0, 0.0],
        },
        "built": True,
    },
    "pressure": {
        "title": tr("Pressure"),
        "targets": ("faces",),
        "options": {"magnitude": 0.1, "flip": False},  # MPa, pushing into the face
        "built": True,
    },
    "moment": {
        "title": tr("Moment"),
        "targets": ("faces",),
        # N mm about an axis through the middle of the picked faces: normal = the first
        # face's normal (Fusion's Normal), vector = the axis [x, y, z] (Fusion's Vectors).
        # The faces turn as a whole but stay deformable (forces that grow with the distance
        # from the axis, as a shaft end in torsion); per_entity: each face gets the whole
        # moment about its own middle
        "options": {
            "magnitude": 1000.0,
            "direction": "normal",
            "vector": [0.0, 0.0, 1.0],
            "per_entity": False,
            "flip": False,
        },
        "built": True,
    },
    "bearing": {
        "title": tr("Bearing Load"),
        "targets": ("faces",),
        "faces": "round",
        # N, the total; spread over the half of the round faces it pushes on, most in the
        # middle and none at the sides (a parabola), always pushing into the material
        "options": {"magnitude": 100.0, "vector": [0.0, 0.0, -1.0], "flip": False},
        "built": True,
    },
    "remote_force": {
        "title": tr("Remote Force"),
        "targets": ("faces",),
        # N acting at `point` (mm, design coordinates), carried to the picked faces: the
        # force plus the moment of its lever arm, spread over the faces as a deformable link
        "options": {
            "magnitude": 100.0,
            "vector": [0.0, 0.0, -1.0],
            "point": [0.0, 0.0, 0.0],
            "flip": False,
        },
        "built": True,
    },
    "remote_moment": {
        "title": tr("Remote Moment"),
        "targets": ("faces",),
        # N mm about an axis through a point away from the model, carried to the faces: a pure
        # moment turns the same wherever its axis stands, so no point is asked for
        "options": {"magnitude": 1000.0, "vector": [0.0, 0.0, 1.0], "flip": False},
        "built": True,
    },
    "hydrostatic": {
        "title": tr("Hydrostatic Pressure"),
        "targets": ("faces",),
        # the size is the fluid's density (kg/m3, water); it pulls along `vector` (down) and
        # `point` is any point of its surface: density x 9.80665 m/s2 x depth, pushing into the
        # faces, nothing above the surface
        "options": {"magnitude": 1000.0, "vector": [0.0, 0.0, -1.0], "point": [0.0, 0.0, 0.0]},
        "built": True,
    },
    # Global loads act on every body (and point mass) by its mass. A pick is only what gives
    # the direction (direction "normal"), so it follows the design; none is needed.
    "linear_global": {
        "title": tr("Linear Global Load"),
        "family": "global",
        "optional": True,
        "targets": ("faces", "edges"),
        "options": {
            "magnitude": 9806.65,  # mm/s2
            "direction": "vector",
            "vector": [0.0, 0.0, -1.0],
            "flip": False,
        },
        "built": True,
    },
    "angular_global": {
        "title": tr("Angular Global Load"),
        "family": "global",
        "optional": True,
        "targets": ("faces", "edges"),
        # about the axis through `point` along `vector`: velocity (rad/s) pulls outwards
        # (density x velocity2 x radius), acceleration (rad/s2, right-hand rule) pushes the
        # material back against the turn (density x acceleration x radius)
        "options": {
            "velocity": 100.0,
            "acceleration": 0.0,
            "direction": "vector",
            "vector": [0.0, 0.0, 1.0],
            "point": [0.0, 0.0, 0.0],
            "flip": False,
        },
        "built": True,
    },
    "point_mass_auto": {
        "title": tr("Point Mass (Auto)"),
        "family": "point_mass",
        "targets": ("bodies", "faces"),
        # the picked bodies leave the study and act on the faces as their mass at their
        # common centre of mass
        "roles": {
            "body": {"targets": ("bodies",), "word": "bodies to replace",  # no-tr
                       "pick": tr("pick the bodies to replace.")},
            "to": {"targets": ("faces",), "word": "faces that carry them",  # no-tr
                       "pick": tr("pick the faces that carry them.")},
        },
        "options": {},
        "built": True,
    },
    "point_mass": {
        "title": tr("Point Mass (Manual)"),
        "family": "point_mass",
        "targets": ("faces",),
        "options": {"mass": 1.0, "point": [0.0, 0.0, 0.0]},  # kg, mm (design coordinates)
        "built": True,
    },
    # The speed a body starts with in Event Simulation (simulation_motion_core.py): mm/s, rad/s
    "linear_velocity": {
        "title": tr("Initial Linear Velocity"),
        "family": "start",
        "targets": ("bodies",),
        "options": {"vector": [0.0, 0.0, -1000.0]},
        "built": True,
    },
    "angular_velocity": {
        "title": tr("Initial Angular Velocity"),
        "family": "start",
        "targets": ("bodies",),
        "options": {"velocity": 10.0, "axis": [0.0, 0.0, 1.0], "point": []},
        "built": True,
    },
    # Thermal Loads (Fusion's own dialog): for Thermal and Thermal Stress studies only
    # (simulation_studies_core.refused_item). Temperatures in °C, heat in W.
    "applied_temperature": {
        "title": tr("Applied Temperature"),
        "family": "thermal",
        "targets": ("faces", "edges", "vertices", "bodies"),
        "options": {"temperature": 100.0},
        "built": True,
    },
    "heat_source": {
        "title": tr("Heat Source"),
        "family": "thermal",
        "targets": TARGETS_ANY,
        # heat into the picks (below 0: out of them). spread: total (`magnitude`, W, shared by
        # the picks: faces by area, edges by length, corners equally; per_entity: each pick
        # gets it all) or area (`flux`, W/m2 on every picked face)
        "options": {"magnitude": 10.0, "spread": "total", "flux": 1000.0, "per_entity": False},
        "built": True,
    },
    "convection": {
        "title": tr("Convection"),
        "family": "thermal",
        "targets": ("faces", "bodies"),  # (a body: outside_faces, also faces it gets later)
        # heat to a fluid at `ambient` (°C): film (W/(m2 K)) x (surface - ambient)
        "options": {"film": 10.0, "ambient": 20.0},
        "built": True,
    },
    "radiation": {
        "title": tr("Radiation"),
        "family": "thermal",
        "targets": ("faces", "bodies"),
        # heat to surroundings at `ambient` (°C): emissivity x 5.67e-8 x (T4 - Tambient4)
        "options": {"emissivity": 0.9, "ambient": 20.0},
        "built": True,
    },
    "internal_heat": {
        "title": tr("Internal Heat"),
        "family": "thermal",
        "targets": ("bodies",),
        # heat made inside the picked bodies (W, shared by their volume; per_entity: each body
        # makes it all), as in a chip or a wire
        "options": {"magnitude": 10.0, "per_entity": False},
        "built": True,
    },
    "injection_location": {
        "title": tr("Injection Location"),
        "family": "molding",
        "targets": TARGETS_ANY,
        # where on the face or edge the plastic comes in: shares of its range ([u, v] or [u], so
        # that it moves along when the face grows), None: its middle
        "options": {"at": None},
        "built": True,
    },
}


def hydrostatic_mpa(density, depth):
    """The pressure (MPa) `depth` mm under the surface of a fluid of `density` kg/m3."""
    return max(0.0, depth) * density * 1e-12 * GRAVITY


GRAVITY = 9806.65  # mm/s2

# Fusion's Local Mesh Control (SETUP > MANAGE): smaller (or larger) elements on picked faces,
# edges or whole bodies, blending into the global size.
MESH_CONTROLS = {
    "local": {
        "title": tr("Local Mesh Control"),
        "targets": ("faces", "edges", "bodies"),
        "options": {"size": 1.0},  # mm
        "built": True,
    },
}

# Fusion's SIMPLIFY: steps and faces taken off for the study only (simulation_simplify.py).
SIMPLIFY = {
    "simplify": {
        "title": tr("Simplify"),
        "targets": ("faces", "bodies"),  # (a step of the design is picked whole)
        "options": {"primitives": []},  # Replace with Primitives (simulation_primitives.py)
        "built": True,
    },
}

from . import cooling_core  # noqa: E402  (Electronics Cooling: its fans, vents, chips)

LOADS.update(cooling_core.KINDS)

# Shape Optimization's Preserve Region (shape_study_core.py): the picked faces, `depth` deep (0: two
# cubes), or a box, cylinder or sphere about the first pick (0: a size that fits it)
PRESERVE = {
    "region": {
        "title": tr("Preserve Region"),
        "family": "preserve",
        "targets": TARGETS_ANY,
        "options": {
            "shape": "faces",
            "depth": 0.0,
            "radius": 0.0,
            "length": 0.0,
            "sizes": [0.0, 0.0, 0.0],
        },
        "built": True,
    },
}

TABLES = {
    "constraint": CONSTRAINTS,
    "load": LOADS,
    "mesh": MESH_CONTROLS,
    "simplify": SIMPLIFY,
    "preserve": PRESERVE,
}
STUDY_WIDE = ("mesh", "simplify", "preserve")  # (items of the study, not of a load case)
CATEGORIES = tuple(TABLES)

UNITS = {
    "magnitude:force": "N",
    "magnitude:pressure": "MPa",
    "magnitude:moment": "N mm",
    "magnitude:bearing": "N",
    "magnitude:remote_force": "N",
    "magnitude:remote_moment": "N mm",
    "magnitude:hydrostatic": "kg/m^3",
    "magnitude:linear_global": "mm/s^2",
    "magnitude:heat_source": "W",
    "magnitude:internal_heat": "W",
    "size:local": "mm",
    "displacement": "mm",
    "stress": "MPa",
    "safety": "",
    "strain": "",
    "force": "N",
}


# A force's picks: along the normal it pushes into faces; shared by its picks they are of one
# kind (faces share it by area, edges by length, corners equally: Fusion, research 3.5); with
# Force Per Entity every pick gets the whole force, whatever its kind.
FORCE_NORMAL_NEEDS_FACES = (
    tr("a force along the normal pushes into faces, and edges and corners have no normal: pick "
    "only faces, or give the force a direction (vector).")
)
NORMAL_NEEDS_FLAT = {
    "force": tr(
        "Force along the normal needs flat faces: a round or curved face has no one normal (it took the "
        "normal at the middle of the face's parameters, a direction that has nothing to do with "
        "the part). Give it a direction (vector); to push across a curved face everywhere use a "
        "Pressure, on a hole or shaft a Bearing Load."
    ),
    "moment": tr(
        "Moment along the normal needs flat faces: a round or curved face has no one normal (it took the "
        "normal at the middle of the face's parameters, a direction that has nothing to do with "
        "the part). Give it a direction (vector); to push across a curved face everywhere use a "
        "Pressure, on a hole or shaft a Bearing Load."
    ),
}
LIMIT_NEEDS_DIRECTION = (
    tr("Limit Target needs a direction: choose Direction Type Angle or Vector (as in Fusion).")
)
LIMIT_MISSES = (
    tr("%s: the circle of its Limit Target does not touch the picked face. Give it a middle on the "
    "face, or a bigger radius.")
)
NOTHING_UNDER_WATER = (
    tr("%s: the picked faces are all above the fluid's surface, so it pushes on nothing. Move the "
    "surface point up, or check which way is down.")
)
FORCE_ONE_KIND = (
    tr("a force shared by its picks needs picks of one kind: faces (shared by area), edges (by "
    "length) or corners (equally). Make one force for each kind, or switch on Force Per Entity "
    "(each pick gets the whole force).")
)


class SimulationError(ValueError):
    """Something the person (or the AI) has to change; the message is a plain sentence.
    whole: it says all there is to say (what was being done is not put before it)."""

    whole = False


def kind_info(category, kind):
    table = TABLES.get(category)
    if table is None:
        raise SimulationError(
            "Unknown category %r: choose one of %s." % (category, ", ".join(CATEGORIES))  # no-tr
        )
    info = table.get(kind)
    if info is None:
        raise SimulationError(
            "Unknown %s %r: choose one of %s." % (category, kind, ", ".join(sorted(table)))  # no-tr
        )
    return info


def options(category, kind, data=None):
    """The options of a constraint or load: its defaults with `data` on top (known keys)."""
    info = kind_info(category, kind)
    out = json.loads(json.dumps(info["options"]))
    for key, value in (data or {}).items():
        if key in out:
            out[key] = value
    return out


def _click_first(targets, title):
    """"Click a face, an edge or a corner for the Force first.": what of a model something can go on."""
    several = {
        ("faces", "edges", "vertices"): tr("Click a face, an edge or a corner for the {title} first.", title=title),
        ("faces", "edges", "vertices", "bodies"): tr(
            "Click a face, an edge, a corner or a body for the {title} first.", title=title
        ),
        ("faces", "edges", "bodies"): tr("Click a face, an edge or a body for the {title} first.", title=title),
        ("faces", "edges"): tr("Click a face or an edge for the {title} first.", title=title),
        ("faces", "bodies"): tr("Click a face or a body for the {title} first.", title=title),
        ("bodies",): tr("Click a body for the {title} first.", title=title),
    }
    return several.get(tuple(targets)) or tr("Click a face for the {title} first.", title=title)


def next_step(held, pushed):
    """What a person who makes a first study does next: said once when the study is made, when
    the first thing holds it and when the first thing pushes it."""
    if not held:
        return tr("Next: CONSTRAINTS, to click where the part is held.")
    if not pushed:
        return tr("Next: LOADS, to click where something pushes or pulls on it.")
    return tr("Ready: SOLVE works out how it bends and whether it holds.")


def both(words):
    """"A", "A and B", "A and B and C": things that all count."""
    words = list(words)
    text = words[0] if words else ""
    for word in words[1:]:
        text = tr("{first} and {second}", first=text, second=word)
    return text


def either(words):
    """"A", "A or B", "A or B or C": things of which one is meant."""
    words = list(words)
    text = words[0] if words else ""
    for word in words[1:]:
        text = tr("{first} or {second}", first=text, second=word)
    return text


def after_colon(text):
    """A sentence or label as it goes on after "Title: ": the English with a small first letter, a translation as
    it stands (which letters are big is another matter in each language)."""
    small = text[:1].lower() + text[1:]
    return pair(str(small), shown(text)) if isinstance(text, Text) else small


def _shape_rules():
    from . import shape_study_core

    return shape_study_core


def check(category, kind, opts, picks, roles=None):
    """Problems with a constraint or load, as sentences (an empty list when it is fine).
    `picks`: [(element kind "faces"/"edges"/"vertices"/"bodies", surface "plane"/
    "cylinder"/... or None)] of what was picked; `roles`: what each pick is for, one word per
    pick, for the kinds that have roles (connectors, Point Mass (Auto))."""
    problems = []
    try:
        info = kind_info(category, kind)
    except SimulationError as exc:
        return [str(exc)]
    title = info["title"]
    if info.get("roles"):
        problems += _check_roles(info, picks, roles)
    elif not picks and not info.get("optional"):
        problems.append(_click_first(info["targets"], title))
    for element, surface in picks:
        if element not in info["targets"]:
            problems.append(
                "%s works on %s, not on %s." % (title, " / ".join(info["targets"]), element)  # no-tr (the dialogs take no such pick)
            )
        elif element == "faces" and info.get("faces") == "round" and surface != "cylinder":
            problems.append(tr("{title} needs round (cylindrical) faces.", title=title))
        elif element == "faces" and info.get("faces") == "flat" and surface != "plane":
            problems.append(tr("{title} needs flat faces.", title=title))
    opts = options(category, kind, opts)
    if category == "preserve":
        return problems + _shape_rules().region_problems(opts, picks)
    if info.get("family") == "thermal":
        return problems + _check_thermal(title, kind, opts, picks)
    if info.get("family") == cooling_core.FAMILY:
        return problems + cooling_core.problems(kind, opts, picks)
    if info.get("family") == "molding":
        if len(picks) > 1:
            problems.append(tr("{title} is one place: make one for each.", title=title))
        at = opts.get("at")
        if at is not None and not (isinstance(at, (list, tuple)) and all(map(_number_ok, at))):
            problems.append(tr("{title} needs a place on what was picked.", title=title))
        return problems
    if category == "load":
        magnitude = opts.get("magnitude")
        if "magnitude" not in info["options"]:
            pass
        elif not _number_ok(magnitude):
            problems.append(tr("{title} needs a number for its size.", title=title))
        elif magnitude == 0:
            problems.append(tr("{title} of 0 does nothing: give it a size.", title=title))
        if kind == "angular_global":
            if not all(_number_ok(opts.get(k)) for k in ("velocity", "acceleration")):
                problems.append(tr("{title} needs numbers for its velocity and acceleration.", title=title))
            elif not opts["velocity"] and not opts["acceleration"]:
                problems.append(tr("{title} needs a velocity or an acceleration.", title=title))
        if info.get("family") == "global" and opts.get("direction") == "normal" and not picks:
            problems.append(
                tr("{title} takes its direction from a face or an edge: pick one, or type it (Vector).", title=title)
            )
        if kind == "point_mass" and not (_number_ok(opts.get("mass")) and opts["mass"] > 0):
            problems.append(tr("{title} needs a mass above 0.", title=title))
        vector = opts.get("vector")
        if vector is not None and (opts.get("direction", "vector") == "vector"):
            if not _vector_ok(vector):
                problems.append(tr("{title} needs a direction that is not zero.", title=title))
        if "direction" in opts and opts["direction"] not in ("normal", "vector"):
            problems.append("%s: the direction is normal or vector." % title)  # no-tr
        if kind == "force" and picks:
            elements = set(element for element, _surface in picks)
            if opts.get("direction") == "normal" and elements - {"faces"}:
                problems.append(tfmt("{title}: {problem}", title=title, problem=FORCE_NORMAL_NEEDS_FACES))
            elif not opts.get("per_entity") and len(elements) > 1:
                problems.append(tfmt("{title}: {problem}", title=title, problem=FORCE_ONE_KIND))
        if kind in ("force", "moment") and opts.get("direction") == "normal":
            # (a moment turns about its first face's normal)
            surfaces = [surface for element, surface in picks if element == "faces"]
            if kind == "moment":
                surfaces = surfaces[:1]
            if any(surface not in (None, "plane") for surface in surfaces):
                problems.append(NORMAL_NEEDS_FLAT[kind])
        if kind == "hydrostatic" and _number_ok(magnitude) and magnitude < 0:
            problems.append(tr("Hydrostatic Pressure needs the fluid's density: more than 0."))
        limit = opts.get("limit") if kind == "force" else None
        if limit:
            if not _number_ok(limit) or limit < 0:
                problems.append(tr("Limit Target needs a radius above 0 mm."))
            if opts.get("direction") == "normal":
                problems.append(LIMIT_NEEDS_DIRECTION)
            if opts.get("per_entity") or len(picks) > 1 or any(e != "faces" for e, _s in picks):
                problems.append(tr("Limit Target works on one face: make a force for each place."))
        # (Initial Angular Velocity without one: the middle of the body)
        if "point" in opts and kind != "angular_velocity" and (kind != "force" or limit):
            point = opts.get("point")
            if not (
                isinstance(point, (list, tuple))
                and len(point) == 3
                and all(_number_ok(c) for c in point)
            ):
                problems.append(
                    {
                        "hydrostatic": tr(
                            "{title} needs a point of the fluid's surface: three numbers (mm).", title=title
                        ),
                        "force": tr("{title} needs the middle of its circle: three numbers (mm).", title=title),
                    }.get(kind, tr("{title} needs its point: three numbers (mm).", title=title))
                )
    if category == "constraint" and kind == "fixed":
        if not any(opts.get(axis) for axis in ("x", "y", "z")):
            problems.append(tr("Fixed holds nothing with X, Y and Z all off: switch one on."))
    if category == "constraint" and kind == "remote":
        if not any(opts.get(key) for key in REMOTE_HOLDS):
            problems.append(tr("Remote holds nothing with every direction off: switch one on."))
        point = opts.get("point")
        if not (
            isinstance(point, (list, tuple)) and len(point) == 3 and all(map(_number_ok, point))
        ):
            problems.append(tr("Remote needs the point it holds from: three numbers (mm)."))
    if category == "constraint" and kind == "pin":
        if not any(opts.get(axis) for axis in ("radial", "axial", "tangential")):
            problems.append(
                tr("Pin holds nothing with radial, axial and tangential all off: switch one on.")
            )
    if category == "constraint" and kind == "displacement":
        values = [opts.get(axis) for axis in ("x", "y", "z")]
        if all(v is None for v in values):
            problems.append(tr("Prescribed Displacement needs a value in X, Y or Z."))
        elif any(v is not None and not _number_ok(v) for v in values):
            problems.append(tr("Prescribed Displacement needs numbers (mm) or nothing (free)."))
    if info.get("family") in ("motion", "start"):
        from . import simulation_motion_core as motion

        problems += motion.check(kind, opts, title)
    if category == "constraint" and kind == "rigid_connector":
        if not any(opts.get(axis) for axis in ("x", "y", "z")):
            problems.append(tr("{title} joins nothing with X, Y and Z all off: switch one on.", title=title))
        if opts.get("subtype") not in ("rigid", "interpolation"):
            problems.append("%s: the type is rigid or interpolation." % title)  # no-tr
        elif opts["subtype"] == "interpolation" and roles:
            anchors = [p[0] for p, role in zip(picks, roles) if role == "anchor"]
            if anchors and anchors != ["vertices"]:
                problems.append(tr("{title}: Interpolation moves a corner of the model: pick one.", title=title))
    if category == "constraint" and kind == "bolt_connector":
        problems += _check_bolt(title, opts, picks, roles)
    if category == "mesh":
        size = opts.get("size")
        if not _number_ok(size) or size <= 0:
            problems.append(tr("{title} needs an element size above 0 mm.", title=title))
    return problems


def _check_thermal(title, kind, opts, picks):
    """Problems of a thermal load's values."""
    problems = []
    for key in ("temperature", "ambient"):
        if key not in opts:
            continue
        value = opts[key]
        if not _number_ok(value):
            problems.append(
                tr("{title} needs a number for its temperature.", title=title)
                if key == "temperature"
                else tr("{title} needs a number for its ambient temperature.", title=title)
            )
        elif value < ABSOLUTE_ZERO:
            problems.append(
                tr("{title}: nothing is colder than {temperature} °C (absolute zero).", title=title, temperature=fmt(ABSOLUTE_ZERO, 5))
            )
    if kind == "convection" and not (_number_ok(opts["film"]) and opts["film"] > 0):
        problems.append(tr("{title} needs a convection value above 0.", title=title))
    if kind == "radiation" and not (
        _number_ok(opts["emissivity"]) and 0.0 < opts["emissivity"] <= 1.0
    ):
        problems.append(
            tr("{title}: the emissivity is a number above 0 and at most 1 (polished metal 0.05, paint and "
            "plastic 0.9).", title=title)
        )
    if kind == "heat_source" and opts["spread"] not in ("total", "area"):
        problems.append("%s: the heat is given as total or per area." % title)  # no-tr
    if "magnitude" in opts:
        key = "flux" if opts.get("spread") == "area" else "magnitude"
        if not _number_ok(opts[key]):
            problems.append(tr("{title} needs a number for its heat.", title=title))
        elif opts[key] == 0:
            problems.append(tr("{title} of 0 does nothing: give it a size.", title=title))
        elements = {element for element, _surface in picks}
        if key == "flux" and elements - {"faces"}:
            problems.append(tr("{title}: heat per area goes on faces only.", title=title))
        elif key == "magnitude" and not opts["per_entity"] and len(elements) > 1:
            problems.append(
                tr("{title}: heat shared by its picks needs picks of one kind: faces (shared by area), "
                "edges (by length) or corners (equally).", title=title)
            )
    return problems


def _check_roles(info, picks, roles):
    """Problems of an item whose picks have roles: every role filled, with what it can take."""
    title = info["title"]
    roles = list(roles or [])
    if len(roles) != len(picks):
        roles = [None] * len(picks)
    problems = []
    for role, rule in info["roles"].items():
        mine = [p for p, r in zip(picks, roles) if r == role]
        if not mine:
            problems.append(tfmt("{title}: {problem}", title=title, problem=rule["pick"]))
        elif rule.get("most") and len(mine) > rule["most"]:
            problems.append(tfmt("{title}: {problem}", title=title, problem=rule["one"]))
        for element, _surface in mine:
            if element not in rule["targets"]:
                problems.append(
                    "%s: the %s must be %s, not %s."  # no-tr (the dialog takes no such pick)
                    % (title, rule["word"], " / ".join(rule["targets"]), element)
                )
    return problems


def _check_bolt(title, opts, picks, roles):
    problems = []
    if opts.get("subtype") not in ("nut", "threaded"):
        return ["%s: the type is nut or threaded." % title]  # no-tr
    nut = [p for p, role in zip(picks, roles or []) if role == "nut"]
    if opts["subtype"] == "threaded" and any(p != ("faces", "cylinder") for p in nut):
        problems.append(tr("{title}: pick the round face of the threaded hole.", title=title))
    if opts["subtype"] == "nut" and any(p[0] == "faces" and p[1] != "plane" for p in nut):
        problems.append(tr("{title}: the nut must sit on a flat face or a hole's edge.", title=title))
    for key, below in (
        ("diameter", tr("{title}: the bolt diameter cannot be below 0.", title=title)),
        ("head_diameter", tr("{title}: the head diameter cannot be below 0.", title=title)),
        ("washer_head", tr("{title}: the washer height cannot be below 0.", title=title)),
        ("washer_nut", tr("{title}: the washer height cannot be below 0.", title=title)),
    ):
        if not _number_ok(opts.get(key)) or opts[key] < 0:
            problems.append(below)
    if opts.get("preload") not in ("none", "axial", "torque"):
        problems.append("%s: the preload is none, axial or torque." % title)  # no-tr
    if opts.get("preload") == "axial" and not (_number_ok(opts["force"]) and opts["force"] > 0):
        problems.append(tr("{title}: the preload force must be above 0.", title=title))
    if opts.get("preload") == "torque":
        if not (_number_ok(opts["torque"]) and opts["torque"] > 0):
            problems.append(tr("{title}: the tightening torque must be above 0.", title=title))
        if not (_number_ok(opts["friction"]) and opts["friction"] > 0):
            problems.append(tr("{title}: the friction coefficient must be above 0.", title=title))
    if opts.get("material") not in BOLT_MATERIALS:
        problems.append(
            "%s: the bolt's material is one of %s." % (title, ", ".join(BOLT_MATERIALS))  # no-tr
        )
    return problems


# the bolt's own material (it is not a body): (name, Young's modulus MPa, Poisson's ratio)
BOLT_MATERIALS = {
    "steel": (tr("Steel"), 210000.0, 0.3),
    "stainless": (tr("Stainless steel"), 193000.0, 0.29),
    "aluminum": (tr("Aluminum"), 69000.0, 0.33),
    "titanium": (tr("Titanium"), 114000.0, 0.34),
}


# their thermal expansion (um/(m K), 20 to 100 °C: Machinery's Handbook, EN 10088-1 for 1.4301)
BOLT_EXPANSION = {"steel": 12.0, "stainless": 16.0, "aluminum": 23.6, "titanium": 8.6}
# and conductivity (W/(m K)): medium carbon steel, 1.4301, 6061-T6, Ti-6Al-4V
BOLT_CONDUCTS = {"steel": 50.0, "stainless": 15.0, "aluminum": 167.0, "titanium": 6.7}


def _number_ok(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _vector_ok(vector):
    try:
        length = math.sqrt(sum(float(c) ** 2 for c in vector))
        return len(vector) == 3 and math.isfinite(length) and length > 1e-12
    except (TypeError, ValueError, OverflowError):
        return False


def unit_vector(vector):
    if not _vector_ok(vector):
        raise SimulationError(tr("A direction must be three numbers that are not all zero."))
    length = math.sqrt(sum(float(c) ** 2 for c in vector))
    return [float(c) / length for c in vector]


def describe(category, kind, opts):
    """A short text for the browser and tooltips: "Fixed", "Force 100 N", "Pressure 0.5 MPa"."""
    info = kind_info(category, kind)
    opts = options(category, kind, opts)
    title = info["title"]
    if info.get("family") == cooling_core.FAMILY:
        return cooling_core.describe(kind, opts)
    if info.get("family") in ("motion", "start"):
        from . import simulation_motion_core as motion

        return motion.summary(kind, opts, title)
    if category == "constraint":
        if kind == "fixed":
            axes = [a.upper() for a in ("x", "y", "z") if opts.get(a)]
            return title if len(axes) == 3 else tfmt("{title} ({axes})", title=title, axes=", ".join(axes))
        if kind == "remote":
            names = ("Ux", "Uy", "Uz", "Rx", "Ry", "Rz")
            held = [n for n, key in zip(names, REMOTE_HOLDS) if opts.get(key)]
            if len(held) < 6:
                title = tfmt("{title} ({axes})", title=title, axes=", ".join(held))  # stays-english
            return tr("{title} from ({point}) mm", title=title, point=", ".join(fmt(c) for c in opts["point"]))
        if kind == "displacement":
            parts = [
                "%s %s mm" % (a.upper(), fmt(opts[a]))
                for a in ("x", "y", "z")
                if opts.get(a) is not None
            ]
            return tfmt("{title} ({axes})", title=title, axes=", ".join(parts))
        if kind == "pin":
            names = (("radial", tr("radial")), ("axial", tr("axial")), ("tangential", tr("tangential")))
            held = [name for a, name in names if opts.get(a)]
            if held == ["radial", "axial"]:
                return title
            return tfmt("{title} ({held})", title=title, held=tjoin(", ", held))
        if kind == "bolt_connector" and opts.get("preload") == "axial":
            return tr("{title} (preload {force} N)", title=title, force=fmt(opts["force"]))
        if kind == "bolt_connector" and opts.get("preload") == "torque":
            return tr("{title} (tightened with {torque} N mm)", title=title, torque=fmt(opts["torque"]))
        return title
    if category == "preserve":
        return _shape_rules().describe_region(opts)
    if category == "mesh":
        return tfmt("{title} {size} mm", title=title, size=fmt(opts.get("size", 0.0)))
    if kind == "angular_global":
        velocity, acceleration = fmt(opts["velocity"]), fmt(opts["acceleration"])
        if opts["velocity"] and opts["acceleration"]:
            return tr("{title} {velocity} rad/s and {acceleration} rad/s^2",
                      title=title, velocity=velocity, acceleration=acceleration)
        if opts["acceleration"]:
            return tfmt("{title} {acceleration} rad/s^2", title=title, acceleration=acceleration)
        return tfmt("{title} {velocity}", title=title, velocity=velocity + " rad/s" if opts["velocity"] else "")
    if kind == "point_mass":
        return tfmt("{title} {mass} kg", title=title, mass=fmt(opts["mass"]))
    if kind in ("point_mass_auto", "injection_location"):
        return title
    if kind == "applied_temperature":
        return tfmt("{title} {temperature} °C", title=title, temperature=fmt(opts["temperature"]))
    if kind == "convection":
        return tfmt("{title} {film} W/(m² K), {ambient} °C", title=title, film=fmt(opts["film"]), ambient=fmt(opts["ambient"]))
    if kind == "radiation":
        return tfmt("{title} {emissivity}, {ambient} °C", title=title, emissivity=fmt(opts["emissivity"]), ambient=fmt(opts["ambient"]))
    if kind == "heat_source" and opts["spread"] == "area":
        return tfmt("{title} {flux} W/m²", title=title, flux=fmt(opts["flux"]))
    unit = UNITS.get("magnitude:" + kind, "")
    return tfmt("{title} {magnitude} {unit}", title=title, magnitude=fmt(opts.get("magnitude", 0.0)), unit=unit)


def fmt(value, digits=4):
    """A number the way the dialogs show it: up to `digits` significant figures, no
    trailing zeros, no "-0"."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return str(value)
    if value == 0 or not math.isfinite(value):
        return "0" if value == 0 else str(value)
    text = "%.*g" % (digits, value)
    if "e+" in text and abs(value) < 1e7:  # (200000 MPa, not 2e5: few read that)
        return "%d" % float(text)
    if "e" in text:
        mantissa, exponent = text.split("e")
        mantissa = mantissa.rstrip("0").rstrip(".") if "." in mantissa else mantissa
        return "%se%d" % (mantissa, int(exponent))
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


# -- materials -------------------------------------------------------------------------------------
# What CalculiX needs from a material (MPa, kg/m3) and what the safety factor divides by.
MATERIAL_KEYS = ("youngs_mpa", "poisson", "density", "yield_mpa", "ultimate_mpa")

# Values for FreeCAD library materials that lack a property a stress study needs (FreeCAD's
# Steel-Generic has no yield strength, Aluminum-Generic's is NaN, PMMA / PEEK have no Poisson
# ratio). Typical handbook values for each generic material, used only where FreeCAD's card
# has nothing; the Study Materials dialog says when one was used.
FALLBACK = {
    "Steel-Generic": {"yield_mpa": 207.0, "ultimate_mpa": 345.0},
    "Aluminum-Generic": {"yield_mpa": 95.0, "ultimate_mpa": 110.0},
    "PMMA-Generic": {"poisson": 0.37},
    "PEEK-Generic": {"poisson": 0.40},
    "Wood-Generic": {"yield_mpa": 40.0, "ultimate_mpa": 40.0},
    "Glass-Generic": {"yield_mpa": 33.0, "ultimate_mpa": 33.0},
}


def material_problems(name, props):
    """Sentences for what a stress study cannot do with this material."""
    problems = []
    if not _positive(props.get("youngs_mpa")):
        problems.append(tr("{name} has no Young's modulus: choose another study material.", name=name))
    nu = props.get("poisson")
    if not _number_ok(nu):
        problems.append(tr("{name} has no Poisson's ratio: choose another study material.", name=name))
    elif not 0.0 <= nu < 0.5:
        problems.append(
            tr("{name}'s Poisson's ratio is {ratio}: a stress study needs one from 0 to just under 0.5 (for "
            "rubber use 0.49). Change it in the material, or choose another study material.", name=name, ratio=fmt(nu))
        )
    return problems


def strength(props, basis):
    """The strength the safety factor divides (MPa): the yield strength or the ultimate
    tensile strength, as the study's safety basis says; None when the material has none (the
    other strength is never used quietly in its place). A material whose card has the yield
    strength above the ultimate one breaks before it yields: the lower one counts, and BREAKS_FIRST
    says so wherever the safety factor's basis is shown."""
    key = "yield_mpa" if basis == "yield" and not breaks_first(props) else "ultimate_mpa"
    value = props.get(key)
    return float(value) if _positive(value) else None


BREAKS_FIRST = (
    tr("%s: the material's yield strength is above its ultimate tensile strength, so it breaks before it "
    "yields. %s uses the lower of the two, the ultimate tensile strength.")
)


def breaks_first(props):
    """Whether a material has both strengths and the yield strength is the higher one (many of the
    plastics' and rubbers' cards: PLA 35.9 over 26.4 MPa)."""
    high, low = props.get("yield_mpa"), props.get("ultimate_mpa")
    return bool(_positive(high) and _positive(low) and high > low)


def _positive(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value > 0
        and math.isfinite(value)
    )


# -- results ---------------------------------------------------------------------------------------
RESULTS = (
    # (key, Fusion's name, unit)
    ("safety", tr("Safety Factor"), ""),
    ("von_mises", tr("Stress: Von Mises"), "MPa"),
    ("principal_1", tr("Stress: 1st Principal"), "MPa"),
    ("principal_3", tr("Stress: 3rd Principal"), "MPa"),
    ("sxx", tr("Stress: Normal XX"), "MPa"),
    ("syy", tr("Stress: Normal YY"), "MPa"),
    ("szz", tr("Stress: Normal ZZ"), "MPa"),
    ("sxy", tr("Stress: Shear XY"), "MPa"),
    ("syz", tr("Stress: Shear YZ"), "MPa"),
    ("szx", tr("Stress: Shear ZX"), "MPa"),
    ("displacement", tr("Displacement: Total"), "mm"),
    ("dx", tr("Displacement: X"), "mm"),
    ("dy", tr("Displacement: Y"), "mm"),
    ("dz", tr("Displacement: Z"), "mm"),
    ("strain", tr("Strain: Equivalent"), ""),
    # (only a study with a Separation or Rough contact has it: CalculiX's contact output)
    ("contact_pressure", tr("Contact Pressure"), "MPa"),
)
# What the other study types have (simulation_studies_core.results_of). A mode is a shape: its
# size means nothing (the largest movement is 1).
MODE_RESULTS = (
    ("mode", tr("Mode Shape: Total"), ""),
    ("mode_x", tr("Mode Shape: X"), ""),
    ("mode_y", tr("Mode Shape: Y"), ""),
    ("mode_z", tr("Mode Shape: Z"), ""),
)
HEAT_RESULTS = (
    ("temperature", tr("Temperature"), "°C"),
    ("heat_flux", tr("Heat Flux: Total"), "kW/m²"),
    ("heat_flux_x", tr("Heat Flux: X"), "kW/m²"),
    ("heat_flux_y", tr("Heat Flux: Y"), "kW/m²"),
    ("heat_flux_z", tr("Heat Flux: Z"), "kW/m²"),
    ("gradient", tr("Thermal Gradient"), "°C/mm"),
)
MOLD_RESULTS = (
    ("fill_time", tr("Fill Time"), "s"),
    ("fill_confidence", tr("Fill Confidence"), "%"),
    ("fill_pressure", tr("Injection Pressure"), "MPa"),
    ("solidified", tr("Solidified Plastic"), "%"),
    ("eject_time", tr("Time to Ejection Temperature"), "s"),
    ("weld_lines", tr("Weld Lines"), "°"),
    ("air_traps", tr("Air Traps"), ""),
    ("wall_thickness", tr("Wall Thickness"), "mm"),
)
# Of the studies that follow a model step by step: how far the material has stretched for good
STEP_RESULTS = (("plastic_strain", tr("Strain: Equivalent Plastic"), ""),)
# Of an Event Simulation besides
EVENT_RESULTS = (("velocity", tr("Velocity"), "mm/s"), ("acceleration", tr("Acceleration"), "mm/s²"))
_ALL_RESULTS = RESULTS + MODE_RESULTS + HEAT_RESULTS + MOLD_RESULTS + STEP_RESULTS + EVENT_RESULTS
SAFETY_CAP = 15.0  # Fusion shows the safety factor capped at 15 (research 5.4)

# Fusion's deformation scale (research 5.6): (key, name, multiple of "Adjusted"); Adjusted draws
# the largest displacement at 5 % of the model size (the bounding box diagonal); Actual is the
# true displacement; Undeformed none.
DEFORMATIONS = (
    ("undeformed", tr("Undeformed"), 0.0),
    ("actual", tr("Actual"), None),
    ("adjusted_half", tr("Adjusted x 0.5"), 0.5),
    ("adjusted", tr("Adjusted"), 1.0),
    ("adjusted_2", tr("Adjusted x 2"), 2.0),
    ("adjusted_5", tr("Adjusted x 5"), 5.0),
)
ADJUSTED_FRACTION = 0.05


def deformation_factor(key, max_displacement, diagonal):
    """How many times the true displacement is drawn for deformation option `key`."""
    for k, _name, multiple in DEFORMATIONS:
        if k != key:
            continue
        if multiple is None:
            return 1.0
        if multiple == 0.0 or not max_displacement or max_displacement <= 0:
            return 0.0
        return multiple * ADJUSTED_FRACTION * float(diagonal) / float(max_displacement)
    raise SimulationError("Unknown deformation %r." % (key,))  # no-tr


def result_title(key):
    for k, title, _unit in _ALL_RESULTS:
        if k == key:
            return title
    return key


def result_unit(key):
    for k, _title, unit in _ALL_RESULTS:
        if k == key:
            return unit
    return ""


def safety_factors(von_mises, strength_mpa, cap=None):
    """Safety factor at every node: strength / stress (MPa): Fusion divides the yield strength by
    the von Mises stress, the ultimate tensile strength by the 1st principal stress (pass
    ultimate_stresses() here then). A node without stress gets `cap` (or infinity when cap is
    None)."""
    out = []
    top = float("inf") if cap is None else float(cap)
    for s in von_mises:
        if s is None or s <= 1e-12:
            out.append(top)
        else:
            out.append(min(strength_mpa / float(s), top))
    return out


def ultimate_stresses(principal_1, principal_3):
    """The stress the ultimate tensile strength is divided by at every node: the largest
    principal stress in size, max(1st, -3rd) (Rankine's maximum normal stress theory, the
    material taken as strong in compression as in tension). Fusion's help names the 1st
    principal stress; in a part that is pushed together that is 0 or below, and the safety
    factor would read 15 ("very strong") however hard the part is crushed: a bar at 100 MPa
    of compression showed 15 instead of 3.45. Brittle materials are mostly stronger in
    compression, so this errs on the safe side; in tension it is Fusion's 1st principal. A
    node with no stress (NaN) gets NaN."""
    out = []
    for p1, p3 in zip(principal_1, principal_3):
        try:
            p1, p3 = float(p1), float(p3)
        except (TypeError, ValueError):
            out.append(float("nan"))
            continue
        out.append(float("nan") if p1 != p1 or p3 != p3 else max(p1, -p3))
    return out


def stats(values):
    """{"min", "max", "min_index", "max_index", "count"} of a list of numbers (NaN skipped)."""
    lo = hi = None
    lo_i = hi_i = -1
    n = 0
    for i, v in enumerate(values):
        if v is None or not isinstance(v, (int, float)) or v != v:
            continue
        n += 1
        if lo is None or v < lo:
            lo, lo_i = v, i
        if hi is None or v > hi:
            hi, hi_i = v, i
    return {"min": lo, "max": hi, "min_index": lo_i, "max_index": hi_i, "count": n}


# -- colours ---------------------------------------------------------------------------------------
# Results are coloured from blue (low) through cyan, green and yellow to red (high), like
# Fusion's legend; the safety factor runs the other way (red: low, unsafe; blue: high).
SPECTRUM = (
    (0.00, (0.0, 0.0, 1.0)),
    (0.25, (0.0, 1.0, 1.0)),
    (0.50, (0.0, 1.0, 0.0)),
    (0.75, (1.0, 1.0, 0.0)),
    (1.00, (1.0, 0.0, 0.0)),
)


def colour(value, lo, hi, reverse=False):
    """(r, g, b) in 0..1 for `value` on the scale lo..hi."""
    if hi is None or lo is None or hi - lo <= 1e-300:
        t = 0.0
    else:
        t = (float(value) - lo) / (hi - lo)
    t = min(max(t, 0.0), 1.0)
    if reverse:
        t = 1.0 - t
    for (t0, c0), (t1, c1) in zip(SPECTRUM, SPECTRUM[1:]):
        if t <= t1:
            f = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            return tuple(a + (b - a) * f for a, b in zip(c0, c1))
    return SPECTRUM[-1][1]


def scale_for(key, lo, hi):
    """(lo, hi, reverse) of the colour scale of a result: the safety factor from 0 to the cap
    (red low), anything else from its min to its max (red high)."""
    if key == "safety":
        return 0.0, SAFETY_CAP, True
    if key == "fill_confidence":  # (red: it may not fill there)
        return 0.0, 100.0, True
    return lo, hi, False


def legend_ticks(lo, hi, count=9):
    """`count` evenly spaced values from hi down to lo (the legend's labels, top first)."""
    if lo is None or hi is None:
        return []
    if count < 2 or hi == lo:
        return [hi]
    step = (hi - lo) / float(count - 1)
    return [hi - i * step for i in range(count)]


# -- what CalculiX gets at the nodes ---------------------------------------------------------------
# Fission 180 writes the constraints itself (not with FreeCAD's constraint objects) so that every
# kind can share a node with every other: a Fixed face next to a Pin, a Frictionless symmetry
# plane meeting another one at a corner. Each node collects "spc" rows (a displacement set to
# a value along a design axis: dof 0/1/2 = X/Y/Z) and "eq" rows (no movement along a direction
# (cx, cy, cz): cx*ux + cy*uy + cz*uz = 0, a Pin's radial / axial / tangential, a Frictionless
# face's normal); node_constraints() merges them into CalculiX's *BOUNDARY and *EQUATION lines
# (an equation's first term is eliminated by CalculiX, so it must be free: not set by a
# *BOUNDARY and not first in another equation).
EPS = 1e-9


def node_constraints(rows, tol=1e-9):
    """Merge per-node constraint rows. `rows`: iterable of (node, source, kind, data) with
    kind "spc" (data = (dof, value)) or "eq" (data = (cx, cy, cz)).

    Returns {"spc": {node: {dof: value}}, "equations": [(node, [(dof, coef), ...])] (the first
    term is the dependent one, its coefficient 1), "conflicts": [(node, source, other)]}: two
    sources asking a node for different things (a Fixed face next to a Prescribed Displacement
    of 0.5 mm): the first one made wins and the conflict is reported."""
    per_node = {}
    order = []
    for node, source, kind, data in rows:
        if node not in per_node:
            per_node[node] = ([], [])
            order.append(node)
        per_node[node][0 if kind == "spc" else 1].append((source, data))
    spc_out, equations, conflicts = {}, [], []
    for node in order:
        spcs, eqs = per_node[node]
        fixed, fixed_by = {}, {}
        for source, (dof, value) in spcs:
            value = float(value)
            if dof in fixed:
                if abs(fixed[dof] - value) > tol * max(1.0, abs(value)):
                    conflicts.append((node, source, fixed_by[dof]))
                continue
            fixed[dof], fixed_by[dof] = value, source
        rows_m = []
        for source, vector in eqs:
            length = math.sqrt(sum(float(c) ** 2 for c in vector))
            if length > EPS:
                rows_m.append(([float(c) / length for c in vector], source))
        free = [d for d in range(3) if d not in fixed]
        used, pivots = set(), []
        while True:
            best = None
            for r, (row, _src) in enumerate(rows_m):
                if r in used:
                    continue
                for c in free:
                    if c in [p[1] for p in pivots]:
                        continue
                    if best is None or abs(row[c]) > abs(rows_m[best[0]][0][best[1]]):
                        best = (r, c)
            if best is None or abs(rows_m[best[0]][0][best[1]]) < 1e-7:
                break
            r, c = best
            row = rows_m[r][0]
            pivot = row[c]
            rows_m[r] = ([v / pivot for v in row], rows_m[r][1])
            for k, (other, src) in enumerate(rows_m):
                if k != r and abs(other[c]) > 0.0:
                    factor = other[c]
                    rows_m[k] = ([o - factor * p for o, p in zip(other, rows_m[r][0])], src)
            used.add(r)
            pivots.append((r, c))
        for r, (row, source) in enumerate(rows_m):
            if r in used:
                continue
            # nothing free left in it: either already true or impossible with these values
            rest = sum(row[d] * fixed[d] for d in fixed)
            if abs(rest) > 1e-7 * max(1.0, max(abs(v) for v in fixed.values() or [1.0])):
                conflicts.append(
                    (node, source, fixed_by.get(max(fixed, key=lambda d: abs(row[d]))))
                )
        pivot_cols = [p[1] for p in pivots]
        for r, c in pivots:
            row = rows_m[r][0]
            terms = [(c, 1.0)]
            others = [(d, row[d]) for d in free if d != c and d not in pivot_cols]
            others = [(d, v) for d, v in others if abs(v) > 1e-9]
            known = sum(row[d] * fixed[d] for d in fixed)
            if not others:
                # the direction is held completely: a plain displacement value
                fixed[c] = -known
                fixed_by[c] = rows_m[r][1]
                continue
            terms += others
            terms += [(d, row[d]) for d in fixed if abs(row[d]) > 1e-9 and abs(fixed[d]) > 0]
            equations.append((node, terms))
        if fixed:
            spc_out[node] = dict(sorted(fixed.items()))
    return {"spc": spc_out, "equations": equations, "conflicts": conflicts}


def _sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    return math.sqrt(_dot(a, a))


def _solve3(m, v):
    """x with m x = v (3 x 3), or None when m is (nearly) singular."""
    a, b, c = m
    det = (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )
    scale = max(abs(x) for row in m for x in row) or 1.0
    if abs(det) <= 1e-12 * scale**3:
        return None
    out = []
    for i in range(3):
        cols = [list(row) for row in m]
        for r in range(3):
            cols[r][i] = v[r]
        a2, b2, c2 = cols
        out.append(
            (
                a2[0] * (b2[1] * c2[2] - b2[2] * c2[1])
                - a2[1] * (b2[0] * c2[2] - b2[2] * c2[0])
                + a2[2] * (b2[0] * c2[1] - b2[1] * c2[0])
            )
            / det
        )
    return out


def weighted_middle(points, weights):
    total = float(sum(weights))
    if total <= 0:
        raise SimulationError(tr("The picked faces have no area to carry the load."))
    return [sum(w * p[i] for p, w in zip(points, weights)) / total for i in range(3)]


def distribute(points, weights, force=(0.0, 0.0, 0.0), moment=(0.0, 0.0, 0.0)):
    """Forces at `points` (each with its share `weights` of the area) that add up to `force`
    and to `moment` about their weighted middle: the force shared by area, the moment as
    forces that grow with the distance from the middle (the faces turn as a whole but stay
    deformable, as CalculiX's distributing coupling). Returns a list of [fx, fy, fz]."""
    middle = weighted_middle(points, weights)
    total = float(sum(weights))
    arms = [_sub(p, middle) for p in points]
    omega = [0.0, 0.0, 0.0]
    if _norm(moment) > 0.0:
        inertia = [[0.0] * 3 for _ in range(3)]
        for r, w in zip(arms, weights):
            rr = _dot(r, r)
            for i in range(3):
                for j in range(3):
                    inertia[i][j] += w * ((rr if i == j else 0.0) - r[i] * r[j])
        omega = _solve3(inertia, list(moment))
        if omega is None:
            raise SimulationError(
                tr("The picked faces cannot carry a moment about that axis (they lie on a line): "
                "pick faces that spread around it.")
            )
    out = []
    for r, w in zip(arms, weights):
        turn = _cross(omega, r)
        out.append([w * (force[i] / total + turn[i]) for i in range(3)])
    return out


def remote_moment(points, weights, force, point):
    """The moment (about the weighted middle of `points`) of `force` acting at `point`."""
    middle = weighted_middle(points, weights)
    return _cross(_sub(point, middle), force)


BEARING_ALONG = (
    tr("A Bearing Load presses across the hole: this direction runs along the hole's axis, so no "
    "side of it takes the load. Give a direction across it.")
)


def across_axis(axis):
    """A Bearing Load's default direction for a hole or shaft along `axis`: down (-Z) made
    square to the axis, else -Y, else -X (a hole drilled along Z gets -Y, never -Z, which
    would run along it and press on no side)."""
    a = unit_vector(axis)
    for candidate in ((0.0, 0.0, -1.0), (0.0, -1.0, 0.0), (-1.0, 0.0, 0.0)):
        dot = _dot(candidate, a)
        across = [candidate[i] - dot * a[i] for i in range(3)]
        if _norm(across) > 0.5:
            return [round(c, 12) + 0.0 for c in unit_vector(across)]
    return [0.0, 0.0, -1.0]


def runs_along(direction, axis, limit=0.95):
    """True when `direction` runs (nearly) along `axis` (|cos| > limit)."""
    try:
        return abs(_dot(unit_vector(direction), unit_vector(axis))) > limit
    except Exception:
        return False


def bearing_forces(points, weights, inward, direction, magnitude):
    """A bearing load: `magnitude` N along `direction` pushed onto round faces the way a
    shaft or pin presses: only where the face looks against the load (inward[i], the unit
    direction into the material at each point, has a positive share along the load), most in
    the middle of that half and none at its sides (a parabola over the angle), always pushing
    into the material. Returns a list of [fx, fy, fz] adding up to the load along its
    direction."""
    d = unit_vector(direction)
    # a direction askew to the hole pushes across it only: the part along the axis (the one
    # direction no point of the faces looks in) is left out, the size stays what was asked
    spread = [[sum(n[i] * n[j] for n in inward) for j in range(3)] for i in range(3)]
    values, vectors = _jacobi(spread)
    least = min(range(3), key=lambda i: values[i])
    if values[least] <= 1e-6 * max(values) and sorted(values)[1] > 1e-6 * max(values):
        axis = unit_vector(vectors[least])
        along = _dot(d, axis)
        across = [d[i] - along * axis[i] for i in range(3)]
        if _norm(across) > 1e-6:
            d = unit_vector(across)
    raw = []
    for w, n in zip(weights, inward):
        cos = max(-1.0, min(1.0, _dot(n, d)))
        if cos <= 1e-9:
            raw.append([0.0, 0.0, 0.0])
            continue
        angle = math.acos(cos)
        share = w * max(0.0, 1.0 - (angle / (math.pi / 2.0)) ** 2)
        raw.append([share * n[0], share * n[1], share * n[2]])
    along = sum(_dot(f, d) for f in raw)
    if along <= 1e-12:
        if all(abs(_dot(n, d)) <= 1e-6 for n in inward):
            raise SimulationError(BEARING_ALONG)  # (flipping it would not help)
        raise SimulationError(
            tr("A bearing load pushes on the side of a round face that faces the load: none of "
            "the picked faces faces that direction. Flip the direction.")
        )
    scale = float(magnitude) / along
    return [[c * scale for c in f] for f in raw]


def three_two_one(nodes):
    """Rows for node_constraints that hold a free piece without forcing it (Remove rigid
    body modes): its three nodes farthest apart, the first held in X, Y and Z, the second
    across the line to it, the third out of their plane. `nodes`: [(id, (x, y, z))]."""
    if len(nodes) < 3:
        raise SimulationError(tr("A free piece has too few nodes to hold it still."))
    pts = {n: p for n, p in nodes}
    middle = [sum(p[i] for p in pts.values()) / len(pts) for i in range(3)]
    a = max(pts, key=lambda n: (_norm(_sub(pts[n], middle)), -n))
    b = max(pts, key=lambda n: (_norm(_sub(pts[n], pts[a])), -n))
    ab = _sub(pts[b], pts[a])

    def off_line(n):
        return _norm(_cross(ab, _sub(pts[n], pts[a])))

    c = max(pts, key=lambda n: (off_line(n), -n))
    normal = _cross(ab, _sub(pts[c], pts[a]))
    if _norm(normal) <= 1e-9 * max(1.0, _dot(ab, ab)):
        raise SimulationError(tr("A free piece is too thin (all on a line) to hold it still."))
    normal = [v / _norm(normal) for v in normal]
    across = _cross(ab, normal)
    across = [v / _norm(across) for v in across]
    rows = [(a, "rigid", "spc", (dof, 0.0)) for dof in range(3)]
    rows.append((b, "rigid", "eq", tuple(normal)))
    rows.append((b, "rigid", "eq", tuple(across)))
    rows.append((c, "rigid", "eq", tuple(normal)))
    return rows


def inp_boundaries(spc):
    """*BOUNDARY data lines (node, first dof, last dof, value) for node_constraints' "spc"."""
    lines = []
    for node in sorted(spc):
        for dof, value in sorted(spc[node].items()):
            lines.append("%d,%d,%d,%.13g" % (node, dof + 1, dof + 1, value))
    return lines


def inp_equations(equations):
    """*EQUATION blocks for node_constraints' "equations"."""
    lines = []
    for node, terms in equations:
        lines.append("*EQUATION")
        lines.append("%d" % len(terms))
        fields = []
        for dof, coef in terms:
            fields.append("%d,%d,%.13g" % (node, dof + 1, coef))
        for i in range(0, len(fields), 4):
            lines.append(",".join(fields[i : i + 4]))
    return lines


def inp_loads(forces):
    """*CLOAD data lines for {node: [fx, fy, fz]} (zeros left out)."""
    lines = []
    for node in sorted(forces):
        for dof, value in enumerate(forces[node]):
            if abs(value) > 1e-14:
                lines.append("%d,%d,%.13g" % (node, dof + 1, value))
    return lines


def reactions_from_dat(text):
    """{set name (upper case): [fx, fy, fz]} of CalculiX's "total force" lines in a .dat
    file (the last time printed)."""
    out = {}
    lines = (text or "").splitlines()
    for i, line in enumerate(lines):
        low = line.strip().lower()
        if not low.startswith("total force (fx,fy,fz) for set"):
            continue
        name = low.split("for set", 1)[1].split("and time")[0].strip().upper()
        for follow in lines[i + 1 : i + 4]:
            parts = follow.split()
            if len(parts) == 3:
                try:
                    out[name] = [float(v) for v in parts]
                    break
                except ValueError:
                    continue
    return out


# -- reactions: the loads that act right at the held nodes -----------------------------------------
# CalculiX's reaction output (RF) is the whole external force at a node: the support's reaction
# plus any load that acts right at that node. A held face's nodes also carry a share of the
# loads next to them: the weight of the elements that touch the face (gravity), the pressure on
# a face that meets it along an edge, a force on such a face. RF leaves those shares out of the
# reaction, so the reaction CalculiX prints was short: a bracket held at its 6 mm wall plate
# carried 7.4 % less than its weight, a clamped plate under pressure 9 % less than p A. Fission 180
# adds them back: reaction = RF - (the loads at the node), worked out from the solver input the
# way CalculiX applies them (consistent nodal loads of each element), node by node, each node's
# reaction shared among the constraints that hold it (split_reactions).

# the faces of CalculiX's tetrahedra (its manual: C3D4 and C3D10): corners, then the mid-side
# nodes between them (positions in the element, from 1), and the corner across from the face
TET_FACES = {
    1: ((1, 2, 3), (5, 6, 7), 4),
    2: ((1, 4, 2), (8, 9, 5), 3),
    3: ((2, 4, 3), (9, 10, 6), 1),
    4: ((3, 4, 1), (10, 8, 7), 2),
}
_R15 = math.sqrt(15.0)
TRI_POINTS = (  # a 7-point rule on a triangle (exact to degree 5): (xi, eta, weight)
    (1.0 / 3.0, 1.0 / 3.0, 9.0 / 40.0),
    ((6 - _R15) / 21, (6 - _R15) / 21, (155 - _R15) / 1200),
    ((9 + 2 * _R15) / 21, (6 - _R15) / 21, (155 - _R15) / 1200),
    ((6 - _R15) / 21, (9 + 2 * _R15) / 21, (155 - _R15) / 1200),
    ((6 + _R15) / 21, (6 + _R15) / 21, (155 + _R15) / 1200),
    ((9 - 2 * _R15) / 21, (6 + _R15) / 21, (155 + _R15) / 1200),
    ((6 + _R15) / 21, (9 - 2 * _R15) / 21, (155 + _R15) / 1200),
)


def tet10_shape(point):
    """The ten shape functions of a parabolic tetrahedron at `point` (L1..L4), in CalculiX's
    node order (corners, then the mid-side nodes of TET10_EDGES)."""
    out = [l * (2.0 * l - 1.0) for l in point]
    out += [4.0 * point[a] * point[b] for a, b in TET10_EDGES]
    return out


def tet_volume_shares(xyz):
    """The integral of each shape function over a tetrahedron (mm3): what a body force per
    volume puts on each node (consistent nodal loads). xyz: the 4 (C3D4) or 10 (C3D10) nodes'
    coordinates; parabolic elements with CalculiX's 4-point rule (straight ones: the corners
    -V/20, the mid-side nodes V/5)."""
    if len(xyz) == 4:
        a, b, c, d = xyz
        volume = abs(_dot(_sub(b, a), _cross(_sub(c, a), _sub(d, a)))) / 6.0
        return [volume / 4.0] * 4
    out = [0.0] * 10
    for point in TET10_POINTS[:4]:
        grads = tet10_gradients(point)
        jac = [
            [sum(xyz[i][r] * grads[i][c] for i in range(10)) for c in range(3)] for r in range(3)
        ]
        det = (
            jac[0][0] * (jac[1][1] * jac[2][2] - jac[1][2] * jac[2][1])
            - jac[0][1] * (jac[1][0] * jac[2][2] - jac[1][2] * jac[2][0])
            + jac[0][2] * (jac[1][0] * jac[2][1] - jac[1][1] * jac[2][0])
        )
        for i, n in enumerate(tet10_shape(point)):
            out[i] += abs(det) / 24.0 * n
    return out


def tet_face_shares(xyz, face):
    """[(node position in the element, area vector (mm2) pointing into the element)] of face
    `face` (1..4) of a tetrahedron: a pressure p on that face puts p x the vector on the node.
    xyz: the element's 4 or 10 nodes' coordinates."""
    corners, mids, across = TET_FACES[face]
    pts = [xyz[i - 1] for i in corners]
    inward = _sub(xyz[across - 1], [sum(p[k] for p in pts) / 3.0 for k in range(3)])
    if len(xyz) == 4:
        area = _cross(_sub(pts[1], pts[0]), _sub(pts[2], pts[0]))
        sign = 1.0 if _dot(area, inward) >= 0 else -1.0
        return [(i, [sign * c / 6.0 for c in area]) for i in corners]
    nodes = list(corners) + list(mids)
    x = [xyz[i - 1] for i in nodes]
    shares = [[0.0, 0.0, 0.0] for _ in nodes]
    total = [0.0, 0.0, 0.0]
    for xi, eta, weight in TRI_POINTS:
        l1, l2, l3 = 1.0 - xi - eta, xi, eta
        n = [
            l1 * (2 * l1 - 1),
            l2 * (2 * l2 - 1),
            l3 * (2 * l3 - 1),
            4 * l1 * l2,
            4 * l2 * l3,
            4 * l3 * l1,
        ]
        d_xi = [-(4 * l1 - 1), 4 * l2 - 1, 0.0, 4 * (l1 - l2), 4 * l3, -4 * l3]
        d_eta = [-(4 * l1 - 1), 0.0, 4 * l3 - 1, -4 * l2, 4 * l2, 4 * (l1 - l3)]
        t_xi = [sum(d_xi[i] * x[i][k] for i in range(6)) for k in range(3)]
        t_eta = [sum(d_eta[i] * x[i][k] for i in range(6)) for k in range(3)]
        da = [c * weight / 2.0 for c in _cross(t_xi, t_eta)]
        for i in range(6):
            for k in range(3):
                shares[i][k] += n[i] * da[k]
        total = [total[k] + da[k] for k in range(3)]
    sign = 1.0 if _dot(total, inward) >= 0 else -1.0
    return [(i, [sign * c for c in share]) for i, share in zip(nodes, shares)]


def _keyword(line):
    """(keyword in upper case, {PARAMETER: value}) of a CalculiX keyword line."""
    parts = [p.strip() for p in line[1:].split(",")]
    params = {}
    for p in parts[1:]:
        if "=" in p:
            key, value = p.split("=", 1)
            params[key.strip().upper()] = value.strip()
        elif p:
            params[p.upper()] = ""
    return parts[0].upper(), params


def inp_loads_at(text, wanted, amplitude=None):
    """{node: [fx, fy, fz]} of the loads of a CalculiX input (`text`) that act right at the
    nodes `wanted` (`amplitude`: only of the cards that name this one): *CLOAD lines, pressures on element faces (*DLOAD Pn) and gravity (*DLOAD
    GRAV, each element with its section's *DENSITY), as consistent nodal loads of the C3D4 /
    C3D10 elements, the way CalculiX applies them."""
    wanted = set(wanted)
    nodes, elements, elsets = {}, {}, {}
    density, sections = {}, []
    cloads, pressures, gravity = [], [], []
    keyword, params, pending, material = None, {}, [], None
    per_element = {"C3D4": 4, "C3D10": 10}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("**"):
            continue
        if line.startswith("*"):
            keyword, params = _keyword(line)
            pending = []
            if keyword == "MATERIAL":
                material = params.get("NAME", "").upper()
            elif keyword == "SOLID SECTION":
                sections.append(
                    (params.get("ELSET", "").upper(), params.get("MATERIAL", "").upper())
                )
            continue
        fields = [f.strip() for f in line.split(",")]
        if keyword in ("CLOAD", "DLOAD") and amplitude is not None:
            if params.get("AMPLITUDE", "").upper() != amplitude.upper():
                continue
        if keyword == "NODE":
            if len(fields) >= 4:
                nodes[int(fields[0])] = (float(fields[1]), float(fields[2]), float(fields[3]))
        elif keyword == "ELEMENT":
            count = per_element.get(params.get("TYPE", "").upper())
            if count is None:
                continue
            pending += [int(f) for f in fields if f]
            if len(pending) >= count + 1:
                elements[pending[0]] = tuple(pending[1 : count + 1])
                if "ELSET" in params:
                    elsets.setdefault(params["ELSET"].upper(), []).append(pending[0])
                pending = []
        elif keyword == "ELSET":
            elsets.setdefault(params.get("ELSET", "").upper(), []).extend(f for f in fields if f)
        elif keyword == "DENSITY" and material is not None and material not in density:
            density[material] = float(fields[0])
        elif keyword == "CLOAD" and len(fields) >= 3:
            cloads.append((fields[0], int(fields[1]), float(fields[2])))
        elif keyword == "DLOAD" and len(fields) >= 3:
            kind = fields[1].upper()
            if kind == "GRAV" and len(fields) >= 6:
                g = float(fields[2])
                gravity.append((fields[0], [g * float(c) for c in fields[3:6]]))
            elif kind.startswith("P") and kind[1:].isdigit():
                pressures.append((int(fields[0]), int(kind[1:]), float(fields[2])))

    def members(name, seen=None):
        """Element numbers of an element set (sets may name other sets)."""
        seen = set() if seen is None else seen
        out = []
        key = name.upper()
        if key in seen:
            return out
        seen.add(key)
        for entry in elsets.get(key, []):
            if isinstance(entry, int) or entry.isdigit():
                out.append(int(entry))
            else:
                out += members(entry, seen)
        return out

    out = {}

    def add(node, f):
        acc = out.setdefault(node, [0.0, 0.0, 0.0])
        for k in range(3):
            acc[k] += f[k]

    for node, dof, value in cloads:
        if node.isdigit() and int(node) in wanted and 1 <= dof <= 3:
            f = [0.0, 0.0, 0.0]
            f[dof - 1] = value
            add(int(node), f)
    for element, face, p in pressures:
        conn = elements.get(element)
        if conn is None or face not in TET_FACES:
            continue
        on_face = [conn[i - 1] for i in TET_FACES[face][0]]
        if len(conn) == 10:
            on_face += [conn[i - 1] for i in TET_FACES[face][1]]
        if not wanted.intersection(on_face):
            continue
        for position, vector in tet_face_shares([nodes[n] for n in conn], face):
            node = conn[position - 1]
            if node in wanted:
                add(node, [p * c for c in vector])
    if gravity:
        rho = {}
        for elset, mat in sections:
            for element in members(elset):
                rho[element] = density.get(mat, 0.0)
        for elset, accel in gravity:
            ids = [int(elset)] if elset.isdigit() else members(elset)
            for element in ids:
                conn = elements.get(element)
                if conn is None or not wanted.intersection(conn) or not rho.get(element):
                    continue
                shares = tet_volume_shares([nodes[n] for n in conn])
                for node, share in zip(conn, shares):
                    if node in wanted:
                        add(node, [rho[element] * share * a for a in accel])
    return out


def reaction_moments(nodes, points, middles=None):
    """{label: {"middle": [x, y, z], "moment": [3], "origin": [3]}}: the moment each
    constraint's node forces make (split_reactions' `nodes`), about the middle of what it
    holds and about the origin, N mm. `middles`: {label: [x, y, z]} of the held faces; without
    one it is the mean of the nodes, which lies beside the middle when the mesh is finer on one
    side (100 N on a post read 14 N mm too much)."""
    out = {}
    for label, forces in nodes.items():
        known = [n for n in forces if n in points]
        if not known:
            continue
        middle = (middles or {}).get(label) or [
            sum(points[n][k] for n in known) / len(known) for k in range(3)
        ]
        about, origin = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
        for n in known:
            p, f = points[n], forces[n]
            for total, arm in ((about, _sub(p, middle)), (origin, p)):
                turn = _cross(arm, f)
                for k in range(3):
                    total[k] += turn[k]
        out[label] = {"middle": middle, "moment": about, "origin": origin}
    return out


def node_forces_from_dat(text, set_name, steps=1):
    """{node: [fx, fy, fz]} of CalculiX's table "forces (fx,fy,fz) for set NAME and time ..."
    in a .dat file (*NODE PRINT ... RF without totals; the last one printed, or the last
    `steps` added up)."""
    tables = []
    lines = (text or "").splitlines()
    for i, line in enumerate(lines):
        low = line.strip().lower()
        if not low.startswith("forces (fx,fy,fz) for set "):
            continue
        if low.split("for set", 1)[1].split("and time")[0].strip() != set_name.lower():
            continue
        table = {}
        tables.append(table)
        for follow in lines[i + 1 :]:
            parts = follow.split()
            if not parts:
                if table:
                    break
                continue
            try:
                if len(parts) != 4:
                    raise ValueError
                table[int(parts[0])] = [float(v) for v in parts[1:]]
            except ValueError:
                break
    out = {}
    for table in tables[-steps:]:
        for node, f in table.items():
            acc = out.setdefault(node, [0.0, 0.0, 0.0])
            for k in range(3):
                acc[k] += f[k]
    return out


def split_reactions(forces, applied, held, project=(), nodes=None):
    """{label: [fx, fy, fz]}: the force each constraint takes. forces: CalculiX's RF at the
    held nodes (the whole external force at a node: the reaction plus the loads acting right
    there), applied: the loads acting right at them (inp_loads_at), held: {node: [(label,
    (dx, dy, dz))]}: the directions each constraint holds at that node. A node held by one
    constraint gives it all its reaction; a node several hold (the edge where a Fixed face
    meets a Frictionless plane) is shared along the directions each holds (a direction held
    by two: half each), so no reaction is counted twice (CalculiX's totals over node sets
    counted a shared node's whole reaction in every set). `project`: nodes whose force is
    taken along their held directions only, even with one constraint (a Sliding contact's
    equation puts its own force on a node there). `nodes`: a dict that gets each constraint's
    force node by node ({label: {node: [fx, fy, fz]}}), for the moments they make."""
    project = set(project)
    out = {}

    def give(label, node, part):
        acc = out.setdefault(label, [0.0, 0.0, 0.0])
        there = None if nodes is None else nodes.setdefault(label, {}).setdefault(node, [0.0] * 3)
        for k in range(3):
            acc[k] += part[k]
            if there is not None:
                there[k] += part[k]

    for node, owners in held.items():
        f = forces.get(node)
        if f is None or not owners:
            continue
        a = applied.get(node, (0.0, 0.0, 0.0))
        r = [f[k] - a[k] for k in range(3)]
        labels = []
        for label, _d in owners:
            if label not in labels:
                labels.append(label)
        if len(labels) == 1 and node not in project:
            give(labels[0], node, r)
            continue
        # the held directions, parallel ones merged (with every label that holds them)
        dirs = []
        for label, d in owners:
            length = _norm(d)
            if length <= EPS:
                continue
            u = [c / length for c in d]
            for entry in dirs:
                if abs(abs(_dot(entry[0], u)) - 1.0) <= 1e-9:
                    if label not in entry[1]:
                        entry[1].append(label)
                    break
            else:
                dirs.append((u, [label]))
        if not dirs:
            continue
        alpha = _least_squares([u for u, _l in dirs], r)
        for (u, owners_of), amount in zip(dirs, alpha):
            for label in owners_of:
                give(label, node, [amount * c / len(owners_of) for c in u])
    return out


def _least_squares(directions, vector):
    """Amounts a_j with sum a_j d_j nearest `vector` (the smallest such amounts when the
    directions are more than three or depend on each other): the pseudo-inverse, from a
    one-sided Jacobi SVD in plain Python (this module runs without numpy: the CI's unit
    tests have none)."""
    k = len(directions)
    # A = the directions as rows (k x 3), turned until its three columns are at right angles:
    # A V = B, so the pseudo-inverse of A's transpose is sum_j B_j (V^T vector)_j / |B_j|^2
    cols = [[float(directions[i][c]) for i in range(k)] for c in range(3)]
    v = [[1.0 if r == c else 0.0 for c in range(3)] for r in range(3)]
    for _sweep in range(60):
        turned = False
        for p in range(2):
            for q in range(p + 1, 3):
                alpha = sum(x * x for x in cols[p])
                beta = sum(x * x for x in cols[q])
                gamma = sum(x * y for x, y in zip(cols[p], cols[q]))
                if abs(gamma) <= 1e-15 * math.sqrt(alpha * beta):
                    continue
                turned = True
                zeta = (beta - alpha) / (2.0 * gamma)
                t = math.copysign(1.0, zeta) / (abs(zeta) + math.sqrt(1.0 + zeta * zeta))
                c = 1.0 / math.sqrt(1.0 + t * t)
                s = c * t
                for i in range(k):
                    x, y = cols[p][i], cols[q][i]
                    cols[p][i], cols[q][i] = c * x - s * y, s * x + c * y
                for r in range(3):
                    x, y = v[r][p], v[r][q]
                    v[r][p], v[r][q] = c * x - s * y, s * x + c * y
        if not turned:
            break
    sigma = [math.sqrt(sum(x * x for x in col)) for col in cols]
    top = max(sigma)
    amounts = [0.0] * k
    for j in range(3):
        if sigma[j] <= 1e-10 * top or sigma[j] == 0.0:
            continue
        scale = sum(v[r][j] * float(vector[r]) for r in range(3)) / (sigma[j] * sigma[j])
        for i in range(k):
            amounts[i] += scale * cols[j][i]
    return amounts


# -- held enough? (rigid body modes) ---------------------------------------------------------------
# A model must be held so that no piece of it can move or turn as a whole (Fusion: "rigid
# body motion"; its DOF View). CalculiX does not always notice: a part held only along X can
# come back "solved" with nonsense displacements, so Fission 180 checks before solving. Every
# constraint stops points of the piece moving in some directions; the piece is held when
# those rows stop all six rigid movements (three slides, three turns).
RIGID_WORDS = ("slide along X", "slide along Y", "slide along Z")  # no-tr


def free_modes(rows, centre, size):
    """The rigid movements `rows` leave free. rows: [(point (x, y, z), direction (cx, cy,
    cz))]: that point cannot move along that direction; with None for the point, the piece
    cannot turn about that direction (Remote). centre: the middle of the piece,
    size: its size (mm, to weigh turns against slides). Returns [(kind "slide" / "turn",
    direction [x, y, z], point on the axis [x, y, z] or None)]."""
    size = max(float(size), 1e-9)
    m = [[0.0] * 6 for _ in range(6)]
    for point, direction in rows:
        c = list(direction)
        length = _norm(c)
        if length <= 1e-12:
            continue
        c = [v / length for v in c]
        if point is None:
            a = [0.0, 0.0, 0.0] + c
        else:
            a = c + [v / size for v in _cross(_sub(point, centre), c)]
        for i in range(6):
            if a[i] == 0.0:
                continue
            for j in range(6):
                m[i][j] += a[i] * a[j]
    values, vectors = _jacobi(m)
    top = max(values) if values else 0.0
    out = []
    for value, vector in zip(values, vectors):
        if top > 0 and value > 1e-9 * top:
            continue
        slide = vector[:3]
        turn = [v / size for v in vector[3:]]
        if _norm(turn) * size <= 1e-6 * max(_norm(slide), 1e-12) or _norm(turn) <= 1e-15:
            out.append(("slide", _unit_or(slide), None))
        else:
            # the movement u(p) = slide + turn x (p - centre): an axis along turn through
            # centre + (turn x slide) / |turn|^2 (plus a slide along the axis)
            w = _dot(turn, turn)
            through = [centre[i] + _cross(turn, slide)[i] / w for i in range(3)]
            out.append(("turn", _unit_or(turn), through))
    return out


def _unit_or(v):
    length = _norm(v)
    if length <= 1e-15:
        return [0.0, 0.0, 0.0]
    out = [c / length for c in v]
    # point the main component the positive way, so the words read naturally
    big = max(range(3), key=lambda i: abs(out[i]))
    if out[big] < 0:
        out = [-c for c in out]
    return [0.0 if abs(c) < 1e-9 else c for c in out]


def _jacobi(a, sweeps=50):
    """Eigenvalues and eigenvectors of a small symmetric matrix (lists), Jacobi rotations."""
    n = len(a)
    a = [list(row) for row in a]
    v = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for _sweep in range(sweeps):
        off = sum(a[i][j] ** 2 for i in range(n) for j in range(n) if i != j)
        scale = sum(a[i][i] ** 2 for i in range(n)) or 1.0
        if off <= 1e-30 * scale:
            break
        for p in range(n):
            for q in range(p + 1, n):
                if abs(a[p][q]) <= 1e-300:
                    continue
                theta = (a[q][q] - a[p][p]) / (2.0 * a[p][q])
                t = (1.0 if theta >= 0 else -1.0) / (abs(theta) + math.sqrt(theta * theta + 1.0))
                c = 1.0 / math.sqrt(t * t + 1.0)
                s_ = t * c
                for k in range(n):
                    akp, akq = a[k][p], a[k][q]
                    a[k][p] = c * akp - s_ * akq
                    a[k][q] = s_ * akp + c * akq
                for k in range(n):
                    apk, aqk = a[p][k], a[q][k]
                    a[p][k] = c * apk - s_ * aqk
                    a[q][k] = s_ * apk + c * aqk
                for k in range(n):
                    vkp, vkq = v[k][p], v[k][q]
                    v[k][p] = c * vkp - s_ * vkq
                    v[k][q] = s_ * vkp + c * vkq
    values = [a[i][i] for i in range(n)]
    vectors = [[v[k][i] for k in range(n)] for i in range(n)]
    return values, vectors


def _clean_coords(values, tol):
    """The numbers with rounding noise taken away: within tol of 0 is 0 (a point found as
    -1.1e-14 is printed 0, never "-1.1e-14")."""
    return [0.0 if abs(float(c)) <= tol else float(c) for c in values]


def describe_free_mode(mode, size=None):
    """A free movement in words: "slide along X", "turn about an axis along Z through (50, 5,
    5)". The rounding noise of the analysis is taken away: a direction's parts within 1e-6 of
    0 are 0, a point's coordinates are shown to 0.01 mm and within 1e-6 of the model's size
    (`size`, else the point's own) are 0."""
    kind, direction, through = mode
    names = ("X", "Y", "Z")
    direction = _clean_coords(direction, 1e-6)
    axis = None
    for i in range(3):
        if abs(abs(direction[i]) - 1.0) <= 1e-6:
            axis = names[i]
    words = axis or "(%s)" % ", ".join(fmt(c, 3) for c in direction)
    if kind == "slide":
        return tr("slide along {direction}", direction=words)
    through = [float(c) for c in (through or (0.0, 0.0, 0.0))]
    scale = max([abs(float(size or 0.0))] + [abs(c) for c in through] + [1.0])
    through = [round(c, 2) for c in _clean_coords(through, 1e-6 * scale)]
    return tr(
        "turn about an axis along {direction} through ({point})",
        direction=words,
        point=", ".join(fmt(c, 8) for c in through),
    )


def describe_free_modes(modes, size=None):
    """describe_free_mode of each of `modes`; the three turns about one point (a model held at
    one corner) in one sentence, not as three odd axes through it."""
    if len(modes) == 3 and all(kind == "turn" for kind, _d, _t in modes):
        # the point nearest to the three axes: sum(I - d d^T) p = sum(I - d d^T) t
        m, v = [[0.0] * 3 for _ in range(3)], [0.0] * 3
        for _kind, d, t in modes:
            for i in range(3):
                for j in range(3):
                    share = (1.0 if i == j else 0.0) - d[i] * d[j]
                    m[i][j] += share
                    v[i] += share * t[j]
        try:
            point = _solve3(m, v)
        except Exception:
            point = None
        scale = max([abs(float(size or 0.0)), 1.0] + [abs(c) for _k, _d, t in modes for c in t])
        if point is not None and all(
            _norm(_cross(_sub(point, t), d)) <= 1e-6 * scale for _k, d, t in modes
        ):
            return [
                tr("turn any way about the point ({point})", point=", ".join(fmt(round(c, 2), 8) for c in _clean_coords(point, 1e-6 * scale)))
            ]
    return [describe_free_mode(mode, size) for mode in modes]


def bends_that_far(moved, strain, size):
    """A solve moved the model by `moved` mm, more than its own size: True when the model is
    held and really bends that far (a far too big load, a far too soft material), False when a
    part moves as a whole because nothing stops it. `strain`: the largest strain (any part of
    it). Bending moves a part by its strain times its length, times how slender it is (a beam
    a hundred times as long as thick: about 70); a part that is loose moves without strain."""
    if not (math.isfinite(moved) and math.isfinite(strain)) or strain <= 0:
        return False
    return moved <= 1.0e4 * strain * size


MOVES_SOME, MOVES_FAR = 0.1, 0.2  # of the model's size (a cantilever's tip: 1 % and 4 % off)


LINEAR_DOUBT = (
    tr("Linear elements bend far too little: where a part bends, the real stress can be four times "
    "what is shown here, and the safety factor a quarter. Solve again with Parabolic elements "
    "(Study Settings > Mesh) before you trust it.")
)


def linear_doubt(mesh):
    """What to say about results solved with 4-node elements ("" for the others). The pre-check
    says it too, but the result went on to call a safety factor fine (sim_formulas: a bending
    stress 75 % too low with the mesh a new study has)."""
    return LINEAR_DOUBT if (mesh or {}).get("order") == "linear" else ""


def moves_far(moved, size):
    """(why these results are not to be trusted, a remark), either "": a linear study works out
    every force and arm on the shape before it bends. The tip of a long strip "went" 107 mm
    down on a length of 300 and no word was said."""
    if not moved or not size or not math.isfinite(moved) or moved <= MOVES_SOME * size:
        return "", ""
    share = tr("{moved} mm, {percent} % of its size", moved=fmt(moved), percent="%.0f" % (100.0 * moved / size,))
    if moved > MOVES_FAR * size:
        return (
            tr("The model moves {share}: a linear study is wrong for so much movement (it keeps the "
            "loads and the shape as they were before it bent). Check the size of the loads and "
            "the thickness; the real part moves differently.", share=share)
        ), ""
    return "", (
        tr("The model moves {share}: a linear study is a few per cent off for that much movement.", share=share)
    )


OVERLOADED = (
    tr("The load is far too big for this model: it would bend by %s mm, more than its own size, "
    "and break long before that. Check the size of the loads and their units, the study "
    "material, and that the model is as thick as you meant.")
)


# -- what the programs say, in sentences -----------------------------------------------------------
def solver_crashed(code):
    """True for the exit code of Windows' "access violation" (CRASH_CODE), however signed."""
    try:
        return int(code) & 0xFFFFFFFF == CRASH_CODE
    except (TypeError, ValueError):
        return False


DISK_LEFT = 256 * 1024  # bytes: less than this free, a file of the solve may be cut short
DISK_FULL = (
    tr("The disk is full: a solve writes its files to %s and there is no room left. Your study and its "
    "last results are as they were. Make room on that disk, or make the Average Element Size "
    "larger, and solve again.")
)


def solver_failure(output, code=None):
    """CalculiX's complaint (its printed output) as a sentence a person can act on. `code`: its
    exit code, when known."""
    if solver_crashed(code) and solver_unexplained(output):
        return (
            trn(
                "CalculiX, the program that solves the study, crashed {n} time in a row. That is a fault in the program, not in your study: solve again.",
                "CalculiX, the program that solves the study, crashed {n} times in a row. That is a fault in the program, not in your study: solve again.",
                MAX_CRASH_ATTEMPTS,
            )
        )
    text = (output or "").lower()
    if "zero pivot" in text or "singular" in text:
        return (
            tr("The model is not held enough: a part can still move or spin freely. Add constraints "
            "so every body is held in X, Y and Z (a Fixed face is the simplest), or switch on "
            "Remove rigid body modes if the loads balance each other.")
        )
    if "nonpositive jacobian" in text or "negative jacobian" in text:
        return (
            tr("The mesh has distorted elements CalculiX cannot use (large elements at thin walls "
            "or tight curves): try a smaller Average Element Size, or a Local Mesh Control on "
            "the thin or curved faces.")
        )
    if "increment size smaller than minimum" in text or "increments reached" in text:
        # (only a solve in steps, with Separation or Rough contacts, has increments)
        return (
            tr("The model does not come to rest: the loads pull or tip a body off its Separation "
            "or Rough contact, which holds nothing back when it opens. Add a constraint to "
            "that body, make the contact Bonded, or check the direction of the loads.")
        )
    # (every solve with contacts prints "Decascading the MPC's": only an error line counts)
    errors = " ".join(line for line in text.splitlines() if "error" in line)
    if "dependent dof" in text or "is used as dependent" in text or "mpc" in errors:
        return (
            tr("Two constraints hold the same corner or edge in ways that cannot both be true: "
            "suppress one of them, or move one to a different face.")
        )
    if "not enough memory" in text or ("allocation" in text and "fail" in text):
        return (
            tr("The computer ran out of memory for this mesh: make the Average Element Size "
            "larger, or use local mesh controls only where the stress matters.")
        )
    if "material" in text and ("not defined" in text or "no elastic" in text):
        return tr("A body has no usable material: check the study materials.")
    lines = [line.strip() for line in (output or "").splitlines() if line.strip()]
    return tr("CalculiX could not solve the study. {output}", output=" ".join(lines[-4:])).strip()


def solver_unexplained(output):
    """True when CalculiX stopped without one of the reasons solver_failure knows (no result
    and no complaint: on Windows its build stopped in its default equation solver on some
    small models)."""
    return solver_failure(output).startswith("CalculiX could not solve the study.")


# CalculiX 2.22 for Windows (FreeCAD's ccx.exe) sometimes stops with an access violation (exit
# 0xC0000005) and no word, on an input it solves the next time (CI #94, #166, #182; the SPOOLES
# retry crashed too): a study is solved up to this many times before such a stop counts.
MAX_SOLVE_ATTEMPTS = 3
# That crash itself gets more tries: in 36 CI runs 138 solves crashed, 14 of their retries and
# one third try, so each try crashes about one time in ten whatever came before. It comes
# before CalculiX solves anything (its result files are there and empty), so a try costs little.
# The cause is not known (docs/fission180/dev/hunt-reports/simulation.md).
CRASH_CODE = 0xC0000005
MAX_CRASH_ATTEMPTS = 8


def solve_attempts(code=None):
    """How many solves a stop with this exit code gets in all."""
    return MAX_CRASH_ATTEMPTS if solver_crashed(code) else MAX_SOLVE_ATTEMPTS


def solve_again(attempt, output, code=None):
    """After solve number `attempt` (1: the first) stopped without a result: True when it is
    to be solved once more (with SPOOLES): CalculiX gave no reason it knows (solver_failure)
    and fewer than MAX_SOLVE_ATTEMPTS were made (MAX_CRASH_ATTEMPTS when its exit `code` is
    Windows' crash)."""
    return solver_unexplained(output) and int(attempt) < solve_attempts(code)


def with_spooles(text):
    """(CalculiX input, changed): the input with SPOOLES as its equation solver (the first
    *STATIC line without a SOLVER= gets one, and every step of the other study types), the
    solver every Fission 180 accuracy test runs with; changed False when there is no such line."""
    out, changed = [], False
    others = ("*FREQUENCY", "*BUCKLE", "*HEAT TRANSFER")
    iterative = ", SOLVER=ITERATIVE CHOLESKY"  # (heat over time asks for it: simulation_io)
    for line in text.splitlines(True):
        if iterative in line:
            line = line.replace(iterative, "")
        head = line.strip().upper()
        static = not changed and head.startswith("*STATIC")
        if (static or head.startswith(others)) and "SOLVER" not in head:
            body = line.rstrip("\r\n")
            line = body + ", SOLVER=SPOOLES" + line[len(body) :]
            changed = True
        out.append(line)
    return "".join(out), changed


def gmsh_errors(output):
    """(Gmsh's error lines, the surface numbers they name): Gmsh numbers the model's faces
    in order, so surface 12 is the model's Face12."""
    import re

    # (Gmsh ends with a summary of its errors: "-----", "Mesh generation error summary",
    # "2 errors", "Check the full log for details": not reasons)
    generic = ("------", "error summary", "warnings", "errors", "full log")  # no-tr
    errors = [
        line.strip()
        for line in (output or "").splitlines()
        if "Error" in line and not any(g in line for g in generic)
    ]
    numbers = []
    for line in errors:
        for match in re.finditer(r"[Ss]urfaces?\s+(\d+)", line):
            if int(match.group(1)) not in numbers:
                numbers.append(int(match.group(1)))
    return errors, numbers


# Gmsh's complaints when the surface mesh crosses itself: the triangles of two faces closer
# than the elements are large (a thin wall, a small gap) cut through each other. Smaller
# elements mesh it.
CROSSING_WORDS = ("intersect", "invalid boundary mesh", "overlapping facets", "self-intersect")  # no-tr


def mesh_crossed_itself(output):
    """True when Gmsh's output says the surface mesh crossed itself (see CROSSING_WORDS)."""
    errors, _numbers = gmsh_errors(output)
    text = " ".join(errors).lower()
    return any(word in text for word in CROSSING_WORDS)


# -- contacts --------------------------------------------------------------------------------------
# Fusion's contact types (research 3.6) and what Fission 180 does with each. Bodies that touch or
# come closer than the contact tolerance get the study's automatic contact type (Bonded, glued,
# by default: Fusion's default), and each pair can be given another in the Contact Manager:
#   Bonded      glued: no opening, no sliding (the bodies share their mesh where they touch)
#   Separation  may open (no pull across the contact) and slide; pressed, they push; a friction
#               coefficient (0 = no friction) resists sliding while they press
#   Sliding     may slide without friction but never opens (no pull lost, no gap)
#   Rough       may open, never slides while pressed (friction without limit)
#   No Contact  the bodies do not act on each other at all
# Separation and Rough are nonlinear (CalculiX's node-to-face penalty contact, solved in
# increments; its face-to-face contact gave forces that did not balance with 10-node elements);
# Sliding is linear (each pair of nodes on the contact moves together across it); No Contact
# cuts the shared mesh apart.
#   Offset Bonded  glued across a gap: bodies farther apart than the contact tolerance but
#               within the study's search distance (offset_search); CalculiX's *TIE ties each
#               node of one side's facing faces to the other side's faces where it is, the gap
#               kept (rigid); touching bodies with it are simply Bonded
CONTACT_TYPES = (
    ("bonded", tr("Bonded"), True),
    ("offset_bonded", tr("Offset Bonded"), True),
    ("separation", tr("Separation"), True),
    ("sliding", tr("Sliding"), True),
    ("rough", tr("Rough"), True),
    ("no_contact", tr("No Contact"), True),
)
CONTACT_NONLINEAR = ("separation", "rough")
CONTACT_DESCRIPTIONS = {
    "bonded": tr("Glued: the faces neither open nor slide."),
    "offset_bonded": tr("Glued across a gap (bodies within the search distance)."),
    "separation": tr("The faces may open and slide; pressed together they push."),
    "sliding": tr("The faces slide freely but never open."),
    "rough": tr("The faces may open but never slide while pressed together."),
    "no_contact": tr("The bodies pass through each other: no force between them."),
}
CONTACT_NOT_AVAILABLE = (
    tr("Not in Fission 180: give a pair Bonded, Offset Bonded, Separation, Sliding, Rough or No "
    "Contact in the Contact Manager.")
)
# the contact types a pair of bodies with a gap (farther apart than the contact tolerance)
# can have: they do not touch, so only gluing across the gap acts
GAP_CONTACT_TYPES = ("offset_bonded",)
# a Rough contact's friction coefficient: high enough that pressed faces do not slide
ROUGH_FRICTION = 1.0e4
# the contact's penalty stiffness (pressure per mm of overclosure) as a multiple of the stiffest
# touching material's Young's modulus divided by the element size: pressed, the faces sink into
# each other by about 1/CONTACT_PENALTY of an element's strain (two 10 mm steel blocks pressed
# 0.01 mm: 50 gave 0.5 % too soft, 500 0.05 %, with no more increments)
CONTACT_PENALTY = 500.0
# MPa an opened contact still pulls (CalculiX's sigma-infinity). Left out, CalculiX takes a
# value of its own, some MPa: 300 N pulled a 10 x 10 mm block off its Rough contact and the
# study "solved" as if they were glued.
CONTACT_PULL = 0.01
# the smallest step of a solve with contacts (part of the load): a body that tips off its
# contact otherwise crept on in ever smaller steps for many minutes
CONTACT_MIN_STEP = 1.0e-3


def contact_type_available(key):
    return any(k == key and ok for k, _t, ok in CONTACT_TYPES)


def contact_title(key):
    return next((t for k, t, _ok in CONTACT_TYPES if k == key), key)


def contact_key(name_a, name_b):
    """The key of a pair of bodies (their object names, in a fixed order)."""
    a, b = sorted((str(name_a), str(name_b)))
    return "%s|%s" % (a, b)


PENETRATION_TYPES = (
    # Fusion's Penetration Type of a contact that can open (research 3.6): symmetric checks
    # each body's nodes against the other's faces (the default), unsymmetric only the second
    # body's against the first's (faster)
    ("symmetric", tr("Symmetric")),
    ("unsymmetric", tr("Unsymmetric")),
)


def contact_options(raw, default="bonded"):
    """{"type", "friction", "penetration"} of a pair's contact from what was saved (`raw`: a
    dict, or None for the study's automatic type `default`): an unknown or unbuilt type falls
    back to the default (Bonded when that is not built either); friction 0..10 (Separation
    only); penetration symmetric / unsymmetric (Separation and Rough only)."""
    raw = raw if isinstance(raw, dict) else {}
    kind = raw.get("type", default)
    if not contact_type_available(kind):
        kind = default if contact_type_available(default) else "bonded"
    try:
        friction = float(raw.get("friction", 0.0))
    except (TypeError, ValueError):
        friction = 0.0
    if friction != friction:
        friction = 0.0
    friction = min(max(friction, 0.0), 10.0)
    penetration = raw.get("penetration", "symmetric")
    if penetration not in [k for k, _t in PENETRATION_TYPES]:
        penetration = "symmetric"
    return {
        "type": kind,
        "friction": friction if kind == "separation" else 0.0,
        "penetration": penetration if kind in CONTACT_NONLINEAR else "symmetric",
    }


def contact_penalty(youngs_mpa, element_size):
    """The penalty stiffness (MPa per mm of overclosure) of a contact between materials whose
    stiffest has Young's modulus `youngs_mpa`, meshed at `element_size` mm."""
    size = max(float(element_size or 1.0), 1e-3)
    return CONTACT_PENALTY * float(youngs_mpa) / size


# -- mesh statistics -------------------------------------------------------------------------------
def mesh_quality(edge_lengths, aspect_ratios, limit):
    """{"smallest", "largest" (mm, element edge lengths), "worst_aspect", "over_limit" (how
    many elements are stretched more than `limit`)}."""
    out = {"smallest": None, "largest": None, "worst_aspect": None, "over_limit": 0}
    lengths = [v for v in edge_lengths if v and v > 0]
    if lengths:
        out["smallest"], out["largest"] = min(lengths), max(lengths)
    ratios = [v for v in aspect_ratios if v and v > 0]
    if ratios:
        out["worst_aspect"] = max(ratios)
        out["over_limit"] = sum(1 for v in ratios if v > limit)
    return out


def mesh_quality_note(info, limit):
    """A sentence when the mesh has elements stretched far beyond the study's aspect ratio
    limit (a thin wall or a sliver met by large elements: the results near them are less
    accurate), else None. `info`: mesh_quality's dict with "elements"."""
    worst = info.get("worst_aspect")
    over = int(info.get("over_limit") or 0)
    count = int(info.get("elements") or 0)
    # (only far past the limit: a slender rod's 16:1 parabolic elements still bend within 2 %)
    if not worst or worst <= 3.0 * float(limit):
        return None
    return (
        tr("{stretched} of the {count} mesh elements are stretched more than {limit}:1 (the worst {worst}:1): results near "
        "them are less accurate. A thin wall needs smaller elements (the Average Element Size, "
        "or a Local Mesh Control on it); a tiny step or sliver face is better removed from the "
        "model.", stretched="%d" % (over,), count="%d" % (count,), limit=fmt(limit, 3), worst=fmt(worst, 3))
    )


# Thin walls met by large elements: a wall that bends with fewer than one parabolic element
# across it comes out too stiff. Measured (QA, 2026-10-27): a clamped 2.5 mm plate bends 10.5 %
# too little with elements 5.1 times its thickness (the default size), 4.5 % at 3.4 times,
# 2.4 % at 2.2 times; a 3 mm tube's twist stress reads 6.3 % low at 3.7 times. The wall's
# thickness is 2 V / A of its body (a plate: its thickness; a solid block reads a third of its
# size, so it is not taken for a wall), the elements' size their median edge.
THIN_WALL_RATIO = 3.0
# The default mesh sizes each body's elements from its walls (Study Settings > Mesh, "Size
# elements to thin walls", on): a body whose elements would be more than THIN_WALL_RATIO times
# its wall thickness 2 V / A (the note's threshold) gets THIN_WALL_FACTOR times it, so that note
# is rarely needed; a solid bar keeps its mesh (a 10 x 10 mm bar's 10 mm elements would have
# become 9 mm: no gain, every such mesh changed). Measured (2026-12-18, the clamped 2.5 mm plate against Roark plus
# Mindlin's shear): 3 times 3.3 % too stiff, 2.5 times 2.4 %, 2 times 1.9 %, 1.5 times 1.5 %.
# The finer elements stop at THIN_WALL_NODES nodes for the whole model (about a minute of
# solving): a big thin part then keeps coarser elements and the note says so.
THIN_WALL_FACTOR = 2.0
THIN_WALL_NODES = 120000
# nodes per element volume (h^3) of a tetrahedral mesh, measured on Gmsh's meshes of plates
# (parabolic: 25 to 33; linear about a seventh)
NODES_PER_CUBE = {"parabolic": 30.0, "linear": 4.5}


# Meshes past what a computer solves (300 000 nodes took CalculiX over 6 GB and 9 minutes)
MANY_NODES = 300000
TOO_MANY_NODES = 3000000
# nodes per element volume in a part several elements thick, measured on a 100 x 10 x 10 mm bar
# (1 mm: 75 160 nodes = 7.5; 1.5 mm: 25 486 = 8.6): a plate one element thick has up to four
# times as many (NODES_PER_CUBE), so this is what a mesh has at least
SOLID_NODES_PER_CUBE = {"parabolic": 7.5, "linear": 1.0}


def mesh_nodes(parts, order="parabolic"):
    """About how many nodes a mesh gets at least. parts: [(volume mm3, element size mm)]."""
    per = SOLID_NODES_PER_CUBE.get(order, SOLID_NODES_PER_CUBE["parabolic"])
    return per * sum(max(volume, 0.0) / max(size, 1e-6) ** 3 for volume, size in parts)


def thin_wall_sizes(bodies, order="parabolic", factor=THIN_WALL_FACTOR, budget=THIN_WALL_NODES):
    """{key: element size} for the bodies whose walls want smaller elements than they get.
    bodies: [(key, size they get mm, wall thickness 2V/A mm, volume mm3)]. A body whose size is
    more than THIN_WALL_RATIO times its wall thickness gets `factor` times it; when the whole model's nodes (estimated from the
    volumes, NODES_PER_CUBE) would pass `budget`, the smaller sizes grow together until it
    fits (never past the size a body gets anyway)."""
    per = NODES_PER_CUBE.get(order, NODES_PER_CUBE["parabolic"])
    wanted = {}
    for key, size, thickness, _volume in bodies:
        if thickness > 0 and size > THIN_WALL_RATIO * thickness:
            wanted[key] = factor * thickness
    if not wanted:
        return {}

    def nodes(scale):
        total = 0.0
        for key, size, _t, volume in bodies:
            h = min(wanted[key] * scale, size) if key in wanted else size
            total += per * max(volume, 0.0) / max(h, 1e-9) ** 3
        return total

    scale = 1.0
    if nodes(1.0) > budget:
        lo, hi = 1.0, max(size / wanted[key] for key, size, _t, _v in bodies if key in wanted)
        if nodes(hi) > budget:
            return {}  # (even the sizes they get anyway are past it: nothing finer)
        for _ in range(40):
            mid = (lo + hi) / 2.0
            if nodes(mid) > budget:
                lo = mid
            else:
                hi = mid
        scale = hi
    out = {}
    for key, size, _t, _v in bodies:
        if key in wanted:
            h = min(wanted[key] * scale, size)
            if h < size * 0.999:
                out[key] = h
    return out


# How much too stiff a wall comes out whose elements are much longer than it is thick: measured on
# clamped plates, housings, tubes, angles, ribs and strips (parity/simulation.md, "Coarse meshes on
# thin walls"): about STIFF x (size / span)^2.1 x (size / wall)^0.85 %. A strip that only bends one
# way (free along its sides) is right even with elements 20 times as long as it is thick.
STIFF, STIFF_SPAN, STIFF_WALL = 300.0, 2.1, 0.85
STIFF_ALONE = 0.3  # of that in the higher modes of a wall that is free along its sides
STIFF_SAID = 4.5  # % that is worth a word
STIFF_GOOD = 3.0  # % at the size it proposes
STIFF_RATIO = 4.0  # elements up to this many times the wall do no harm
STIFF_WIDE = 15.0  # a wall is a face at least this many times as wide as the part is thick


def too_stiff(size, wall, span, around=True):
    """About how many % too stiff a wall (`wall` mm thick, `span` mm across) comes out with elements
    of `size` mm. around: it is held or joined to others round most of its edge."""
    if size <= STIFF_RATIO * wall or span < STIFF_WIDE * wall:
        return 0.0
    off = STIFF * (size / span) ** STIFF_SPAN * (size / wall) ** STIFF_WALL
    return off if around else STIFF_ALONE * off


def size_for_walls(wall, span, around=True):
    """The largest element size (mm, two digits, rounded down) that is good for such a wall."""
    share = STIFF_GOOD / (STIFF * (1.0 if around else STIFF_ALONE))
    size = (share * span**STIFF_SPAN * wall**STIFF_WALL) ** (1.0 / (STIFF_SPAN + STIFF_WALL))
    size = max(size, 2.0 * wall)
    step = 10.0 ** (math.floor(math.log10(size)) - 1)
    return math.floor(size / step + 1e-9) * step



def coarse_walls(kind, label, wall, size, good, follows, length=None):
    """The pre-check's sentence for a body whose elements are too long for its walls. follows:
    "Size elements to thin walls" is on; length: how a length (mm) is written."""
    length = length or (lambda mm: "%s mm" % fmt(mm, 2))
    sizes = {"body": label, "wall": length(wall), "size": length(size)}
    if kind == "modal":
        what = tr(
            "{body}'s walls are about {wall} thick and its mesh elements about {size} long: too coarse for them, "
            "so it seems stiffer than it is and its frequencies come out too high.", **sizes
        )
    elif kind == "buckling":
        what = tr(
            "{body}'s walls are about {wall} thick and its mesh elements about {size} long: too coarse for them, "
            "so it seems to carry more than it does.", **sizes
        )
    else:
        what = tr(
            "{body}'s walls are about {wall} thick and its mesh elements about {size} long: too coarse for them, "
            "so it seems stiffer than it is: it moves too little and its stress reads low.", **sizes
        )
    if follows:
        cure = tr("Set the Average Element Size to {size} or less (Study Settings > Mesh).", size=length(good))
    else:
        cure = tr(
            "Set the Average Element Size to {size} or less (Study Settings > Mesh), or switch on "
            '"Size elements to thin walls" there.', size=length(good)
        )
    return tjoin(" ", [what, cure])


def thin_wall_note(rows, ratio=THIN_WALL_RATIO):
    """A sentence for the bodies whose walls are much thinner than their mesh elements (a
    thin wall that bends comes out too stiff), else None. rows: [(body label, wall thickness
    2V/A mm, median element edge mm)]."""
    thin = [(label, t, size) for label, t, size in rows if t > 0 and size > ratio * t]
    if not thin:
        return None
    parts = [
        tr("{body}'s walls are about {wall} mm thick but its mesh elements about {size} mm", body=label, wall=fmt(t, 2), size=fmt(size, 2))
        for label, t, size in thin
    ]
    return (
        tr("{walls}: with so few elements across a wall that thin, it comes out too stiff where it "
        "bends or twists (it moves less, and its stress reads low). Make the Average Element "
        "Size about as small as the walls are thick (or put a Local Mesh Control on them), "
        "solve again and compare.", walls=tjoin("; ", parts))
    )


def tetra_aspect(p0, p1, p2, p3):
    """Aspect ratio of a tetrahedron from its corners: the longest edge over the smallest
    height, scaled so a regular tetrahedron gives 1 (sqrt(3/2) * edge / height)."""
    pts = (p0, p1, p2, p3)
    edges = [_norm(_sub(pts[i], pts[j])) for i in range(4) for j in range(i + 1, 4)]
    volume = abs(_dot(_sub(p1, p0), _cross(_sub(p2, p0), _sub(p3, p0)))) / 6.0
    if volume <= 0:
        return float("inf")
    faces = ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3))
    largest_face = max(
        _norm(_cross(_sub(pts[j], pts[i]), _sub(pts[k], pts[i]))) / 2.0 for i, j, k in faces
    )
    height = 3.0 * volume / largest_face
    return max(edges) / height / math.sqrt(1.5)


# -- curved elements turned inside out -------------------------------------------------------------
# A curved parabolic tetrahedron has its mid-side nodes on the model's curved faces. Where an
# element is large next to a tight curve (a small hole in a coarse mesh) a curved edge can push
# through the element's other faces: it turns inside out and CalculiX stops ("nonpositive
# jacobian"). Fission 180 checks every curved element where CalculiX integrates it, at its corners
# and in its middle, and makes the bad ones straight-sided (their mid-side nodes back to the
# middle of their edges). Gmsh's own repair (HighOrderOptimize) took minutes on a big part.
TET10_EDGES = ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))  # CalculiX's C3D10 nodes 5-10
_GA, _GB = 0.5854101966249685, 0.1381966011250105
TET10_POINTS = (  # (L1, L2, L3, L4): CalculiX's four integration points, the corners, the middle
    (_GA, _GB, _GB, _GB),
    (_GB, _GA, _GB, _GB),
    (_GB, _GB, _GA, _GB),
    (_GB, _GB, _GB, _GA),
    (1.0, 0.0, 0.0, 0.0),
    (0.0, 1.0, 0.0, 0.0),
    (0.0, 0.0, 1.0, 0.0),
    (0.0, 0.0, 0.0, 1.0),
    (0.25, 0.25, 0.25, 0.25),
)
# Only elements inside out or nearly (the Jacobian somewhere below 1 % of the straight-sided
# element's) are made straight: a low but positive Jacobian solves well, and every straightened
# element flattens a bit of a curved face (straightening all below Gmsh's own aim of 10 % made
# a coarse shaft 18 % too soft in torsion; this rule: 1.2 %)
DISTORTION_LIMIT = 0.01


def tet10_gradients(point):
    """d N / d (xi, eta, zeta) of the ten shape functions of a parabolic tetrahedron at
    `point` (L1..L4, with L2 = xi, L3 = eta, L4 = zeta), in CalculiX's node order."""
    l1, l2, l3, l4 = point
    return [
        (1.0 - 4.0 * l1, 1.0 - 4.0 * l1, 1.0 - 4.0 * l1),
        (4.0 * l2 - 1.0, 0.0, 0.0),
        (0.0, 4.0 * l3 - 1.0, 0.0),
        (0.0, 0.0, 4.0 * l4 - 1.0),
        (4.0 * (l1 - l2), -4.0 * l2, -4.0 * l2),
        (4.0 * l3, 4.0 * l2, 0.0),
        (-4.0 * l3, 4.0 * (l1 - l3), -4.0 * l3),
        (-4.0 * l4, -4.0 * l4, 4.0 * (l1 - l4)),
        (4.0 * l4, 0.0, 4.0 * l2),
        (0.0, 4.0 * l4, 4.0 * l3),
    ]


def tet10_distortion(xyz, elements, chunk=20000):
    """For each parabolic tetrahedron, its smallest Jacobian over TET10_POINTS as a fraction
    of its straight-sided one (1: as good as straight; 0 or less: inside out; -inf: its
    corners themselves are inside out or flat, which straight sides do not mend). `xyz`:
    numpy (nodes, 3) array; `elements`: numpy (elements, 10) array of rows of `xyz`, in
    CalculiX's node order. Worked in chunks (a big mesh would need gigabytes at once)."""
    import numpy as np

    grads = np.array([tet10_gradients(p) for p in TET10_POINTS], dtype=float)
    out = np.empty(len(elements))
    for start in range(0, len(elements), chunk):
        coords = xyz[elements[start : start + chunk]]
        det = np.linalg.det(np.einsum("eai,paj->epij", coords, grads))
        c = coords[:, :4]
        straight = np.einsum(
            "ei,ei->e", c[:, 1] - c[:, 0], np.cross(c[:, 2] - c[:, 0], c[:, 3] - c[:, 0])
        )
        part = np.full(len(coords), -np.inf)
        good = straight > 0.0
        part[good] = (det[good] / straight[good, None]).min(axis=1)
        out[start : start + chunk] = part
    return out


def straighten_tets(xyz, elements, limit=DISTORTION_LIMIT, rounds=8):
    """Make the parabolic tetrahedra whose distortion (tet10_distortion) is below `limit`
    straight-sided, in place: their mid-side nodes moved to the middle of their edges; then
    the same for the neighbours this changed, until none is left or after `rounds` passes.
    `xyz`: numpy (nodes, 3) float array; `elements`: numpy (elements, 10) int array of rows
    of `xyz`. Returns (sorted moved rows of `xyz`, how many elements were made straight, how
    many are still bad: inside out at their corners, or left after `rounds`)."""
    import numpy as np

    elements = np.asarray(elements)
    straight = np.zeros(len(elements), dtype=bool)
    moved = set()
    ends_a = [a for a, _b in TET10_EDGES]
    ends_b = [b for _a, b in TET10_EDGES]
    worst = tet10_distortion(xyz, elements)
    check = np.arange(len(elements))
    for _round in range(rounds):
        bad = check[(worst[check] < limit) & np.isfinite(worst[check])]
        if not len(bad):
            break
        rows = elements[bad]
        mids = rows[:, 4:]
        xyz[mids] = 0.5 * (xyz[rows[:, ends_a]] + xyz[rows[:, ends_b]])
        straight[bad] = True
        changed = np.unique(mids)
        moved.update(int(n) for n in changed)
        worst[bad] = 1.0
        check = np.nonzero(np.isin(elements[:, 4:], changed).any(axis=1) & ~straight)[0]
        if len(check):
            worst[check] = tet10_distortion(xyz, elements[check])
    left = int(np.count_nonzero(worst < limit))
    return sorted(moved), int(np.count_nonzero(straight)), left


# -- pre-check -------------------------------------------------------------------------------------
def precheck(summary):
    """What is missing before a solve, as [(level, sentence)] with level "error" (cannot
    solve) or "warning" (solves, but the result may not be what was meant).

    `summary`: {"bodies": [names], "materials": {body: (material name, props)},
    "constraints": [(kind, picks count, suppressed)], "loads": [...], "gravity": bool,
    "safety_basis", "bases": {body: its own basis}, "lost": [item labels whose picks are gone], "loose": [bodies held by
    nothing], "overlaps": [(body, body, volume mm3)], "twice": [(item, item)] constrained on
    the same face, "remove_rigid": bool, "order": "parabolic" | "linear", "mesh_nodes": about
    how many nodes the mesh gets, "moved": a constraint pushes a face some distance,
    "held_loads": [load labels] only on faces held completely, "type": the study's type (what
    each asks for besides is simulation_studies.checks), "material_problems": {body: [sentences]}
    of a type that needs other values of a material than Static Stress, "free": the study's type can solve a
    model nothing holds, "loadless": it needs nothing that pushes}"""
    out = []
    bodies = summary.get("bodies") or []
    remove_rigid = bool(summary.get("remove_rigid"))
    free = bool(summary.get("free"))
    loadless = bool(summary.get("loadless"))
    static = summary.get("type", "static_stress") == "static_stress"
    judged = static or summary.get("type") == "thermal_stress"  # (by a safety factor)
    if not bodies:
        out.append(("error", tr("The study has no solid body to simulate.")))
    for body, (name, props) in sorted((summary.get("materials") or {}).items()):
        said = (summary.get("material_problems") or {}).get(body)
        for text in material_problems(name, props) if said is None else said:
            out.append(("error", tfmt("{body}: {problem}", body=body, problem=text)))
        if summary.get("gravity") and not _positive(props.get("density")):
            out.append(
                (
                    "error",
                    tr("{body}: {name} has no density, so gravity (or a global load) cannot act on it: "
                    "choose another study material, or switch gravity off.", body=body, name=name),
                )
            )
        basis = (summary.get("bases") or {}).get(body) or summary.get("safety_basis", "yield")
        if judged and strength(props, basis) is None:
            out.append(
                (
                    "warning",
                    tr("{body}: {name} has no yield strength, so its safety factor cannot be shown.",
                       body=body, name=name)
                    if basis == "yield"
                    else tr("{body}: {name} has no ultimate tensile strength, so its safety factor cannot be shown.",
                            body=body, name=name),
                )
            )
    active = [c for c in summary.get("constraints") or [] if not c[2]]
    if bodies and not active and not remove_rigid and not free:
        out.append(
            (
                "error",
                tr("Nothing holds the model: add a constraint (Fixed) to keep it in place, or "
                "switch on Remove rigid body modes if its loads balance each other."),
            )
        )
    if free:
        pass
    elif remove_rigid and active:
        out.append(
            (
                "warning",
                tr("Remove rigid body modes is on while constraints hold the model: it is meant "
                "for a model held by nothing whose loads balance; the reactions may be wrong."),
            )
        )
    elif remove_rigid:
        out.append(
            (
                "warning",
                tr("Remove rigid body modes is on: the loads must balance each other, or the "
                "results are wrong."),
            )
        )
    loads = [c for c in summary.get("loads") or [] if not c[2]]
    pushed = loads or summary.get("gravity") or summary.get("moved")
    if bodies and static and not loadless and not pushed:
        out.append(("warning", tr("Nothing pushes on the model: add a load or switch gravity on.")))
    for label in summary.get("held_loads") or []:
        out.append(
            (
                "warning",
                tr("{label} pushes only on faces that a Fixed constraint holds still, so it does "
                "nothing to the model: put it on another face.", label=label),
            )
        )
    nodes = float(summary.get("mesh_nodes") or 0.0)
    if nodes > MANY_NODES:
        millions = nodes / 1.0e6
        count = fmt(millions, 2) if millions < 10 else "{:,.0f}".format(millions).replace(",", " ")
        if nodes > TOO_MANY_NODES:
            text = (
                tr("The mesh would have about {count} million nodes, more than a computer can solve: make the Average "
                "Element Size larger (Study Settings > Mesh), and use a Local Mesh Control only "
                "on the small faces where the stress matters.", count=count)
            )
        else:
            text = (
                tr("The mesh would have about {count} million nodes: the solve can take many minutes and many GB of "
                "memory. A larger Average Element Size solves faster.", count=count)
            )
        out.append(("error" if nodes > TOO_MANY_NODES else "warning", text))
    for label in summary.get("lost") or []:
        out.append(("error", tr("{label} lost what it was on: edit it and pick again.", label=label)))
    if not remove_rigid and not free:
        for body in summary.get("loose") or []:
            out.append(
                (
                    "error",
                    tr("{body} is not held by a constraint and does not touch a held body: it would "
                    "fly away. Add a constraint on it, or leave it out of the study.", body=body),
                )
            )
    for a, b, volume in summary.get("overlaps") or []:
        out.append(
            (
                "warning",
                tr("{body} and {other} overlap ({volume} mm3): the shared part is simulated once, as part of {body}. "
                "Move them apart or combine them if that is not what you meant.", body=a, other=b, volume=fmt(volume, 3)),
            )
        )
    for a, b in summary.get("twice") or []:
        out.append(
            (
                "warning",
                tr("{first} and {second} constrain the same face: where they ask for different things, "
                "{first} wins.", first=a, second=b),
            )
        )
    if summary.get("order") == "linear" and bodies and summary.get("type") != "injection_molding":
        # (measured: a cantilever bends 0.082 mm instead of 0.200 at the default size, 0.161
        # at 3 %; parabolic: 0.1995)
        out.append(
            (
                "warning",
                tr("Linear elements are much too stiff where a part bends: with the default mesh a "
                "beam bends less than half as much as it should. Use Parabolic (the default) "
                "unless the mesh is very fine."),
            )
        )
    return out


def can_solve(checks):
    return not any(level == "error" for level, _text in checks)
