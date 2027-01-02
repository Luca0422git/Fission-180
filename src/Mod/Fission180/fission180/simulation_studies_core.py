# SPDX-License-Identifier: LGPL-2.1-or-later
"""The study types besides Static Stress: Modal Frequencies and Structural Buckling (each result
is a mode: a shape, and a frequency or a load factor). The rules, without FreeCAD and without Qt,
so they are unit tested on their own: what each type offers in its setup and shows as results,
CalculiX's tables read, which modes are a loose part moving as a whole, how the loads of a
buckling study are scaled so that CalculiX finds every factor, and the sentences.

The document side is simulation_studies.py. Spec: docs/fission180/dev/briefs/track-e.md and
docs/fission180/parity/simulation.md, "Modal, buckling and thermal studies".

Units: mm, N, MPa, tonnes, seconds."""

import math

from . import simulation_core as core
from . import simulation_molding_core as molding
from . import simulation_motion_core as motion
from . import simulation_nonlinear_core as nl
from .i18n import known_text, tfmt, tjoin, tr, trn

fmt = core.fmt

STATIC = "static_stress"
MODE_STUDIES = ("modal", "buckling")
HEAT_STUDIES = ("thermal", "thermal_stress")
MOLDING = molding.KIND
HEAT_ONLY = ("thermal", "electronics_cooling")  # (temperatures alone: no stress, no weight)

KELVIN = 273.15  # what 0 °C is; the solver works in kelvin

# How many modes a study solves for until it is told otherwise (its "modes" setting is 0 then).
# Buckling's 3 is Fusion's; its help does not say Modal's.
DEFAULT_MODES = {"modal": 8, "buckling": 3}
MOST_MODES = 100

# The settings that came with these studies, with their defaults: left out of a study's
# fingerprint while they are at them (a study solved before they existed is not out of date).
NEW_SETTINGS = ("modes", "preload", "frequency_min", "frequency_max", "stress_free")
NEW_SETTINGS += ("over_time", "start_temperature", "duration", "moments")
NEW_SETTINGS += ("steps", "load_curve", "load_table")
NEW_SETTINGS += ("step_intervals", "event_duration", "event_intervals", "friction")
NEW_SETTINGS += ("rayleigh", "rayleigh_alpha", "rayleigh_beta")
NEW_SETTINGS += ("shake", "shake_hz", "damping", "shake_by", "shake_g", "shake_direction")
NEW_SETTINGS += ("molding",)


def has_modes(kind):
    """Whether the results of a study of this type are modes."""
    return kind in MODE_STUDIES


def swings(kind):
    """Whether what is shown swings to both sides (a mode, a shaking part)."""
    return kind in MODE_STUDIES or kind == SHAKE


def has_heat(kind):
    """Whether a study of this type finds temperatures."""
    return kind in HEAT_STUDIES


def has_safety(kind):
    """Whether a study of this type is judged by a safety factor (it finds stresses)."""
    return kind in (STATIC, "thermal_stress") or nl.stepped(kind)


def mode_count(kind, opts):
    """How many modes a study solves for (0 for a type without modes)."""
    if kind not in DEFAULT_MODES:
        return 0
    asked = int(opts.get("modes") or 0)
    return min(asked, MOST_MODES) if asked > 0 else DEFAULT_MODES[kind]


# -- what a type offers ----------------------------------------------------------------------------
# What the menus, the dialogs and the AI connector refuse for a type, with the reason.
THERMAL_LOADS_FOR = (
    tr("Thermal loads are for a Thermal or a Thermal Stress study (New Simulation Study).")
)
NO_FORCES = (
    tr("Only heat moves in a Thermal study: no forces, and nothing to hold. Use Thermal Loads, or make "
    "a Thermal Stress study.")
)
# SETUP commands a Thermal study has no use for (their names without "Fission180_Sim")
_FORCES = (
    "Constraints",
    "BoltConnector",
    "RigidConnector",
    "Loads",
    "Gravity",
    "LinearLoad",
    "AngularLoad",
    "PointMassAuto",
    "PointMassManual",
    "DOFView",
)


_CONTACTS = ("AutoContacts", "ManualContacts", "ContactManager")  # (one part only)
# SETUP commands that open one kind of item an event study can have or not: (category, its key)
_MOTION = {
    "RigidBodies": (None, tr("Rigid Bodies")),
    "PrescribedTranslation": ("constraint", "prescribed_translation"),
    "PrescribedRotation": ("constraint", "prescribed_rotation"),
    "LinearVelocity": ("load", "linear_velocity"),
    "AngularVelocity": ("load", "angular_velocity"),
    "RigidConnector": ("constraint", "rigid_connector"),
    "BoltConnector": ("constraint", "bolt_connector"),
    "PointMassAuto": ("load", "point_mass_auto"),
    "PointMassManual": ("load", "point_mass"),
}
NO_MANUAL = (
    tr("In the event studies every two bodies can meet already: Contact Manager changes one pair.")
)


def refuses(kind, command):
    """Why a SETUP command ("Fission180_SimLoads") is greyed for a study type, "" when it is
    not."""
    name = str(command).replace("Fission180_Sim", "", 1)
    if name in ("InjectionLocations", "ProcessSettings", "SetupSummary"):
        return "" if kind == MOLDING else molding.LOCATIONS_FOR
    if kind == MOLDING and name in _FORCES + ("ThermalLoads",) + _CONTACTS:
        return molding.NO_LOADS
    if name in _MOTION:
        category, item = _MOTION[name]
        if category is None:
            why = "" if motion.moving(kind) else motion.FOR_MOVING % item
        else:
            why = refused_item(kind, category, core.kind_info(category, item).get("family"), item)
        if why:
            return why
    if name == "DropTest" and kind != motion.EVENT:
        return motion.FOR_EVENT % tr("Drop Test")
    if name == "ManualContacts" and motion.moving(kind):
        return NO_MANUAL
    if name == "ThermalLoads":
        return "" if kind in HEAT_STUDIES else THERMAL_LOADS_FOR
    if kind == "thermal" and name in _FORCES:
        return NO_FORCES
    return ""


def refused_item(kind, category, family, item=""):
    """Why a constraint or load cannot be in a study of this type, "" when it can. family:
    its simulation_core table entry's; item: its key there."""
    if family == molding.FAMILY:
        return "" if kind == MOLDING else molding.LOCATIONS_FOR
    if kind == MOLDING and category in ("constraint", "load"):
        return molding.NO_LOADS
    if item and category in ("constraint", "load"):
        title = core.kind_info(category, item)["title"]
        refused = motion.refused_item(kind, item, title, family)
        if refused:
            return refused
    if family == "thermal":
        return "" if kind in HEAT_STUDIES else THERMAL_LOADS_FOR
    if kind == "thermal" and category in ("constraint", "load"):
        return NO_FORCES
    return ""


def next_step(kind, held, pushed, heated):
    """What a person who makes a first study does next."""
    if kind == MOLDING:  # (held: it has an injection location)
        return molding.NEXT_READY if held else molding.NEXT_LOCATION
    if kind == "modal":
        if not held:
            return (
                tr("Next: CONSTRAINTS, to click where the part is held; or SOLVE now, to see how it "
                "vibrates by itself.")
            )
        return tr("Ready: SOLVE finds the frequencies it vibrates at.")
    if kind == "thermal":
        if not heated:
            return tr("Next: LOADS > Thermal Loads, to click what is hot, cold or cooled by air.")
        return (
            tr("Go on with Thermal Loads until heat can come in and go out, then SOLVE finds the "
            "temperatures.")
        )
    if kind == "thermal_stress":
        if not held:
            return tr("Next: CONSTRAINTS, to click where the part is held.")
        if not heated:
            return tr("Next: LOADS > Thermal Loads, to click what is hot, cold or cooled by air.")
        return tr("Ready: SOLVE finds the temperatures and the stress they cause.")
    if kind == motion.EVENT and not held and not pushed:
        return (
            tr("Next: LOADS > Drop Test for a fall; or give a body a speed, a load or a movement (LOADS, "
            "CONSTRAINTS).")
        )
    if motion.moving(kind):
        if not held and not pushed:
            return tr("Next: CONSTRAINTS, to hold what stands still and to move the rest.")
        return (
            tr("Go on until something holds or moves every body (Rigid Bodies: those that need not bend), "
            "then SOLVE follows them.")
        )
    if nl.stepped(kind) and held and pushed:
        return tr("Ready: SOLVE puts the loads on step by step and follows how the parts move.")
    if kind == "buckling" and held and pushed:
        return tr("Ready: SOLVE works out how many times these loads it carries.")
    return core.next_step(held, pushed)


def no_rigid(kind):
    """Why "Remove rigid body modes" is not for a type ("" when it is)."""
    if kind == "modal":
        return (
            tr("A Modal Frequencies study needs no holding: a free part vibrates too, and its modes at "
            "0 Hz are it moving as a whole.")
        )
    if kind == "thermal":
        return tr("Nothing moves in a Thermal study.")
    if kind == MOLDING:
        return molding.NO_LOADS
    if motion.moving(kind):
        return tr("In an event study a body moves until something holds it: hold or move each one yourself.")
    return ""


def contact_note(kind):
    """What a contact type means in a study of this type, "" when nothing special."""
    if kind == "thermal":
        return (
            tr("In a Thermal study parts that touch pass heat freely, whatever their contact type; "
            "only No Contact stops it.")
        )
    return ""


def no_adaptive(kind, over_time=False):
    """Why a study of this type has no adaptive mesh refinement ("" when it has). over_time: its
    Heat over Time is on."""
    if kind == "buckling":
        return (
            tr("Adaptive refinement is not for Structural Buckling studies. Make the Average Element Size "
            "smaller and compare the load factors.")
        )
    if kind == MOLDING:
        return molding.NO_ADAPTIVE
    if nl.stepped(kind):
        return (
            tr("Adaptive refinement is not for a study that is solved step by step. Make the Average Element "
            "Size smaller and compare the results.")
        )
    if over_time:
        return (
            tr("Adaptive refinement is left out with Heat over Time, which already solves many times. "
            "Refine the steady study first, or make the Average Element Size smaller.")
        )
    return ""


# What adaptive refinement can watch in each type: (key, name); the first is its own choice
_STRESSES = (
    ("von_mises", tr("Von Mises Stress")),
    ("displacement", tr("Displacement")),
    ("principal_1", tr("1st Principal Stress")),
    ("principal_3", tr("3rd Principal Stress")),
)
_HEAT = (("temperature", tr("Temperature (hottest less coldest)")), ("heat_flux", tr("Heat Flux")))
ADAPTIVE_RESULTS = {
    "modal": (("frequency", tr("Lowest Frequency")),),
    "thermal": _HEAT,
    "thermal_stress": _STRESSES + _HEAT[1:],
}


def adaptive_results(kind):
    return ADAPTIVE_RESULTS.get(kind, _STRESSES)


def adaptive_result(kind, chosen):
    """What a study's refinement watches: the setting, or the type's own when it has no such
    result."""
    known = [key for key, _name in adaptive_results(kind)]
    return chosen if chosen in known else known[0]


def uses_loads(kind, opts):
    """Whether the forces of the study push in its solve (a point mass always counts)."""
    if kind == MOLDING:
        return False
    return kind != "modal" or bool(opts.get("preload") or opts.get("shake"))


def needs_holding(kind, opts):
    """Whether a model that can still move cannot be solved (a free part vibrates too, but it
    cannot carry loads; in a thermal study nothing moves; in an event free parts fly)."""
    if kind in ("thermal", motion.EVENT, MOLDING):
        return False
    return kind != "modal" or bool(opts.get("preload") or opts.get("shake"))


def material_problems(kind, name, props):
    """Sentences for what a study of this type cannot do with a material."""
    if kind == MOLDING:  # (simulation_molding.checks: it needs the plastic, not its card)
        return []
    out = [] if kind == "thermal" else core.material_problems(name, props)
    if kind == "modal" and not core._positive(props.get("density")):
        out.append(tr("{material} has no density, and a vibration needs one: {advice}", material=name, advice=OTHER_MATERIAL))
    if kind in HEAT_STUDIES and not core._positive(props.get("conductivity")):
        out.append(tr("{material} has no thermal conductivity: {advice}", material=name, advice=TYPE_IT))
    if kind == "thermal_stress" and not core._number_ok(props.get("expansion")):
        out.append(tr("{material} has no thermal expansion: {advice}", material=name, advice=TYPE_IT))
    if kind == "thermal" and "specific_heat" in props:  # (asked for with heat over time)
        if not core._positive(props["specific_heat"]):
            out.append(tr("{material} has no specific heat, and heat over time needs it: {advice}", material=name, advice=TYPE_IT))
        if not core._positive(props.get("density")):
            out.append(tr("{material} has no density, and heat over time needs it: {advice}", material=name, advice=TYPE_IT))
    return out


OTHER_MATERIAL = tr("choose another study material.")
TYPE_IT = (
    tr("choose another study material, or make a copy of it with the value typed in (Physical "
    "Material).")
)


# -- results ---------------------------------------------------------------------------------------
def results_of(kind):
    """The results a study of this type has, as simulation_core.RESULTS."""
    if kind in MODE_STUDIES:
        return core.MODE_RESULTS
    if kind == "thermal":
        return core.HEAT_RESULTS
    if kind == "thermal_stress":
        return core.RESULTS + core.HEAT_RESULTS
    if kind == MOLDING:
        return core.MOLD_RESULTS
    if kind == nl.EVENT:
        return core.RESULTS + core.STEP_RESULTS + core.EVENT_RESULTS
    if nl.stepped(kind):
        return core.RESULTS + core.STEP_RESULTS
    return core.RESULTS


SHAKE_RESULTS = ("displacement", "dx", "dy", "dz", "von_mises")


def result_keys(kind):
    if kind == SHAKE:
        return list(SHAKE_RESULTS)
    return [key for key, _title, _unit in results_of(kind)]


def default_result(kind):
    """The result shown first."""
    if kind == SHAKE:
        return "displacement"
    if kind in MODE_STUDIES:
        return "mode"
    if kind == MOLDING:
        return "fill_time"
    if nl.stepped(kind):
        return "displacement"
    return "temperature" if kind == "thermal" else "safety"


# -- result sets -----------------------------------------------------------------------------------
# What a solve gives besides a plain load case (whose id is its number): modes and moments, each a
# result of its own, named by a mark and a number: "m3", or "2:m3" of load case "2".
MODE_PREFIX = "m"
MOMENT_PREFIX = "t"
SHAKE_PREFIX = "s"  # (s0: the push at rest, s1: shaking; simulation_shake.py)
SHAKE = "shake"  # what the results of such a set are shown as (shown_kind)
FIRST_CASE = "1"  # (simulation.FIRST_CASE)


def set_id(mark, number, case=None):
    own = "%s%d" % (mark, number)
    return own if case in (None, FIRST_CASE) else "%s:%s" % (case, own)


def set_parts(text):
    """(load case, mark, number) of a result set's id; a plain load case's mark is ""."""
    case, colon, own = str(text or "").rpartition(":")
    if own[:1] in (MODE_PREFIX, MOMENT_PREFIX, SHAKE_PREFIX) and own[1:].isdigit():
        return (case if colon else FIRST_CASE), own[0], int(own[1:])
    return str(text or FIRST_CASE), "", 0


def set_order(ids):
    """The ids in the order of their load cases and numbers (how it shakes before the modes)."""

    def place(text):
        case, mark, number = set_parts(text)
        return len(case), case, mark != SHAKE_PREFIX, mark, number

    return sorted(ids, key=place)


def load_case_of(text):
    """The load case a result set belongs to."""
    return set_parts(text)[0]


def is_set(text):
    """Whether this is a mode's or a moment's id, not a plain load case's."""
    return bool(set_parts(text)[1])


def shown_kind(kind, case):
    """What the results of a result set are shown as: the study's type, or SHAKE."""
    return SHAKE if set_parts(case)[1] == SHAKE_PREFIX else kind


def mode_id(number, case=None):
    return set_id(MODE_PREFIX, number, case)


def is_mode(case):
    return set_parts(case)[1] == MODE_PREFIX


def mode_number(case):
    return set_parts(case)[2] if is_mode(case) else 0


def moment_id(number, case=None):
    return set_id(MOMENT_PREFIX, number, case)


def is_moment(case):
    return set_parts(case)[1] == MOMENT_PREFIX


def hz_text(value):
    """A frequency with its unit: "209.1 Hz", "12.4 kHz"."""
    value = abs(float(value))
    return "%s kHz" % fmt(value / 1000.0) if value >= 10000.0 else "%s Hz" % fmt(value)


def mode_label(kind, row):
    """A mode as the lists and the legend name it: "Mode 1: 209.1 Hz", "Mode 2: 0 Hz (moves
    freely)", "Mode 1: 3.25 x Load"."""
    number = row["number"]
    if kind == "buckling":
        return tr("Mode {number}: {factor} x Load", number=number, factor=fmt(row["factor"]))
    if row.get("rigid"):
        return tr("Mode {number}: 0 Hz (moves freely)", number=number)
    if row.get("buckled"):
        return tr("Mode {number}: no frequency (buckled)", number=number)
    return tr("Mode {number}: {frequency}", number=number, frequency=hz_text(row["hz"]))


def first_mode(rows):
    """The mode shown first: the first that is not a free part moving as a whole."""
    for row in rows or []:
        if not row.get("rigid"):
            return row["number"]
    return rows[0]["number"] if rows else 1


# -- what the results mean, in one line ------------------------------------------------------------
LIMITS_OF = {
    "modal": (
        tr("Linear vibration: small movements, no damping, the material stays elastic and the same in "
        "every direction (for a print tick 3D-printed in Study Materials). The shapes have no size: "
        "only the frequencies are numbers. Results are a guide, not a guarantee.")
    ),
    "buckling": (
        tr("Linear buckling: a perfectly straight, elastic model whose loads grow together. Real parts "
        "buckle earlier. The shapes have no size: only the load factors are numbers. Results are a "
        "guide, not a guarantee.")
    ),
    "thermal": (
        tr("Steady heat: the temperatures after a long time under the same loads, with a conductivity "
        "that does not change with temperature. Parts that touch pass heat freely. Results are a "
        "guide, not a guarantee.")
    ),
    "thermal_stress": (
        tr("Steady temperatures and linear static stress: small deflections, the material stays "
        "elastic, its values do not change with temperature and are the same in every direction "
        "(for a print tick 3D-printed in Study Materials). Results are a guide, not a guarantee.")
    ),
    MOLDING: molding.LIMITS,
    "shape_optimization": (
        tr("The new part is checked with linear static stress: small movements, the material stays elastic "
        "and is the same in every direction, loads do not change. Thin ribs that buckle, vibration and "
        "loads that come back many times are not looked at. Results are a guide, not a guarantee.")
    ),
}
LIMITS_OF.update(nl.LIMITS)
LIMITS_OF["electronics_cooling"] = core.cooling_core.LIMITS
USUAL_MARGIN = 3.0  # load factor: a usual margin against buckling


def headline(kind, done):
    """(state, headline, [sentences]) of a solved study whose results are not judged by a safety
    factor; state as simulation_results_core.verdict: "below" (red), "meets" (amber), "above"
    (blue), "none". done: its result summary."""
    words = [known_text(str(w)) for w in done.get("words") or []]
    head, rest = (words[0], words[1:]) if words else ("", [])
    state = "none"
    if kind == "buckling":
        rows = done.get("modes") or []
        factor = rows[0]["factor"] if rows else None
        if factor is not None:
            state = "below" if factor < 1.0 else "meets" if factor < USUAL_MARGIN else "above"
    elif kind == MOLDING and done.get("molding"):
        state = molding.short(done["molding"])[0]
    elif any(r.get("buckled") for r in done.get("modes") or []):
        state = "below"
    elif done.get("heat") and not done["heat"].get("ok", True):
        state = "meets"  # (amber: take care)
    return state, head, rest


def short_headline(kind, done):
    """(state, a few words) for the legend."""
    state, head, _rest = headline(kind, done)
    rows = done.get("modes") or []
    if kind == MOLDING and done.get("molding"):
        return molding.short(done["molding"])
    if kind == "buckling":
        if not rows:
            return state, tr("Does not buckle")
        factor = rows[0]["factor"]
        if factor < 1.0:
            return state, tr("Buckles at {factor} times the loads: too weak", factor=fmt(factor))
        return state, tr("Buckles at {factor} times the loads", factor=fmt(factor))
    if kind == "modal":
        real = [r for r in rows if not r.get("rigid")]
        if not real:
            return state, tr("No vibration found")
        if real[0].get("buckled"):
            return state, tr("Buckles under these loads")
        return state, tr("Lowest vibration: {frequency}", frequency=hz_text(real[0]["hz"]))
    return state, head.rstrip(".")


# -- CalculiX's tables -----------------------------------------------------------------------------
def _spaced(text):
    """The words of a heading CalculiX prints with a space between letters."""
    return "".join(text.split()).upper()


def _tables(text):
    """[(heading without spaces, [lines])] of a .dat file, in order."""
    out = []
    for line in (text or "").splitlines():
        letters = line.split()
        # ("     E I G E N V A L U E   O U T P U T": nearly every word one letter long)
        if (
            len(letters) > 4
            and sum(len(w) == 1 and w.isalpha() for w in letters) > len(letters) - 2
        ):
            out.append((_spaced(line), []))
        elif out:
            out[-1][1].append(line)
    return out


def _numbers(line):
    try:
        return [float(word) for word in line.split()]
    except ValueError:
        return []


def frequency_rows(text):
    """[{"mode", "eigenvalue", "hz"}] of the last frequency step in a .dat file; hz is below 0
    where CalculiX found an imaginary frequency (the part does not swing back)."""
    found = []
    for heading, lines in _tables(text):
        if heading == "EIGENVALUEOUTPUT":
            found = []
            for line in lines:
                row = _numbers(line)
                if len(row) == 5:
                    hz = row[3] if row[3] else -abs(row[4]) / (2.0 * math.pi)
                    found.append({"mode": int(row[0]), "eigenvalue": row[1], "hz": hz})
    return found


def effective_masses(text):
    """({mode: [x, y, z]}, [x, y, z] of the whole model) in tonnes: how much of the mass swings
    in each direction in each mode ({}, None where CalculiX printed none)."""
    modes, total = {}, None
    for heading, lines in _tables(text):
        if heading == "EFFECTIVEMODALMASS":
            modes = {}
            for line in lines:
                row = _numbers(line)
                if len(row) == 7:
                    modes[int(row[0])] = row[1:4]
        elif heading == "TOTALEFFECTIVEMASS":
            rows = [r for r in map(_numbers, lines) if len(r) == 6]
            total = rows[0][:3] if rows else None
    return modes, total


def participation(masses, total, mode):
    """[x, y, z] shares (0..1) of the mass that moves in a mode, None where unknown."""
    row = masses.get(mode)
    if row is None or not total:
        return None
    return [min(m / t, 1.0) if t and t > 0 else 0.0 for m, t in zip(row, total)]


def buckling_rows(text):
    """[[{"mode", "factor"}]] of a .dat file, one list per buckling step."""
    out = []
    for heading, lines in _tables(text):
        if heading == "BUCKLINGFACTOROUTPUT":
            rows = [r for r in map(_numbers, lines) if len(r) == 2]
            out.append([{"mode": int(r[0]), "factor": r[1]} for r in rows])
    return out


def heat_totals(text):
    """{NODE SET NAME: heat (mW) the solver had to put in there} of a heat solve's .dat file."""
    return {name: values[-1] for name, values in heat_totals_over(text).items()}


def heat_totals_over(text):
    """{NODE SET NAME: [heat (mW) at each moment printed]} of a heat solve's .dat file."""
    out, name = {}, None
    for line in (text or "").splitlines():
        words = line.split()
        if line.strip().lower().startswith("total heat generation for set") and len(words) > 5:
            name = words[5].upper()
        elif name is not None and len(words) == 1:
            row = _numbers(line)
            if row:
                out.setdefault(name, []).append(row[0])
                name = None
    return out


# -- a free part moving as a whole -----------------------------------------------------------------
RIGID_SHARE = 1e-3  # a shape this close to a movement and a turn bends nothing


def pieces_of(rows, count):
    """[array of row numbers] of the separate pieces of a mesh: `rows` is a (elements, nodes)
    array of row numbers below `count`; nodes no element has are left out."""
    import numpy as np

    rows = np.asarray(rows, dtype=np.int64)
    if not rows.size:
        return []
    label = np.arange(count, dtype=np.int64)
    while True:  # (the smallest label of its elements' nodes, until nothing changes)
        low = label[rows].min(axis=1)
        new = label.copy()
        np.minimum.at(new, rows.ravel(), np.repeat(low, rows.shape[1]))
        new = new[new]
        if (new == label).all():
            break
        label = new
    used = np.unique(rows)
    return [used[label[used] == k] for k in np.unique(label[used])]


def bends(points, shape, pieces):
    """How much of a mode's shape is not a plain movement and turn of the pieces: 0 for a loose
    part moving as a whole, about 1 for a part that bends. points, shape: (n, 3) arrays;
    pieces: [row numbers] (pieces_of)."""
    import numpy as np

    left, whole = 0.0, 0.0
    for rows in pieces:
        p, u = points[rows], shape[rows]
        size = float((u * u).sum())
        whole += size
        if not size:
            continue
        r = p - p.mean(axis=0)
        reach = float(np.abs(r).max()) or 1.0
        r = r / reach
        n = len(r)
        a = np.zeros((3 * n, 6))
        a[0::3, 0] = a[1::3, 1] = a[2::3, 2] = 1.0
        a[0::3, 4], a[0::3, 5] = r[:, 2], -r[:, 1]
        a[1::3, 3], a[1::3, 5] = -r[:, 2], r[:, 0]
        a[2::3, 3], a[2::3, 4] = r[:, 1], -r[:, 0]
        b = u.reshape(-1)
        x = np.linalg.lstsq(a.T @ a, a.T @ b, rcond=None)[0]
        rest = b - a @ x
        left += float(rest @ rest)
    return math.sqrt(left / whole) if whole > 0 else 0.0


# -- buckling: the size the loads are written in ---------------------------------------------------
# CalculiX looks for factors just above 1 of the loads it is given, and skips lower ones without a
# word: loads 4.6 times too large came back as "Mode 1: 1.9", the second mode. So the loads are
# written far too small first, to find the first factor, and then so that it comes out as
# FIRST_FACTOR; the two must agree.
SCAN_STRAIN = 1e-9  # the largest stress of the first try, as a share of Young's modulus
FIRST_FACTOR = 1.5
AGREE = 0.05


def scan_scale(stress, youngs):
    """What the loads are multiplied by to find the first factor. stress: the largest von Mises
    stress of the real loads (MPa)."""
    if not stress or not stress > 0:
        raise core.SimulationError(NOTHING_LOADS)
    return SCAN_STRAIN * float(youngs) / float(stress)


def first_factor(rows, scale, stress, youngs):
    """The smallest load factor above 0 in a step's rows (of the real loads), or None when there
    is none: a factor whose stress is above Young's modulus is no buckling, but what CalculiX
    makes of loads that only pull."""
    found = [r["factor"] * scale for r in rows if r["factor"] > 0]
    found = [f for f in found if f * stress < youngs]
    return min(found) if found else None


def load_factors(rows, scale, stress, youngs):
    """[(CalculiX's mode number, load factor of the real loads)] above 0, smallest first."""
    out = [(r["mode"], r["factor"] * scale) for r in rows if r["factor"] > 0]
    return sorted((f for f in out if f[1] * stress < youngs), key=lambda f: f[1])


def more_modes(rows, solved, asked, low=0.0, high=0.0):
    """How many modes to solve for next, or 0 when there are enough: the ones that are no
    vibration, or lie outside the frequency range, do not use up the number asked."""
    if solved >= MOST_MODES or len(rows) < solved:
        return 0  # (fewer than asked: the model has no more)
    real = [r for r in rows if not r.get("rigid")]
    inside = [r for r in real if in_range(r, low, high)]
    if len(inside) >= asked:
        return 0
    if high and real and real[-1]["hz"] > high:
        return 0
    if len(inside) == len(real):  # (only the free part's modes were in the way)
        return min(solved + asked - len(inside), MOST_MODES)
    return min(max(2 * solved, solved + asked), MOST_MODES)


def in_range(row, low, high):
    if row.get("rigid") or row.get("buckled"):
        return True
    return row["hz"] >= (low or 0.0) and (not high or row["hz"] <= high)


BELOW = 30.0  # the first factor is looked for once more in loads this much smaller
MOST_TRIES = 3


def agrees(first, second):
    return abs(first - second) <= AGREE * max(abs(first), abs(second))


# -- the sentences ---------------------------------------------------------------------------------
NOTHING_LOADS = (
    tr("The loads do not stress the model at all, so nothing can make it buckle: check where they "
    "push.")
)
BUCKLING_NEEDS_LOADS = (
    tr("A Structural Buckling study asks how many times its loads the model carries before it "
    "gives way: add a load.")
)
PRELOAD_NEEDS_LOADS = (
    tr("Compute Preloaded Modes is on but nothing pushes on the model: add a load, or switch it off "
    "in Study Settings.")
)
LOADS_IGNORED = (
    tr("The loads of this Modal Frequencies study are left out (only point masses count): switch on "
    "Compute Preloaded Modes in Study Settings to find the frequencies under them.")
)
GRAVITY_IGNORED = (
    tr("Gravity changes nothing here: a Modal Frequencies study counts it only with Compute "
    "Preloaded Modes on.")
)
ROUND_PRESSURE = (
    tr("%s presses on a round face. The solver keeps the direction the pressure started with while "
    "the wall buckles; a real fluid follows the wall, and a long thin pipe pressed from outside "
    "then gives way at down to three quarters of the factor shown.")
)
NO_MODES = tr("CalculiX found no modes in this model.")


def disagree(first, second):
    return tr("TAKE CARE: CalculiX gave two different first load factors ({first} and {second}): count on the smaller "
    "one. A finer mesh usually settles it.", first=fmt(first), second=fmt(second))


def half_model(kind, constraint):
    """What a constraint that may be a symmetry plane hides from a study of modes."""
    if kind == "modal":
        return tr("{constraint} lets a flat face slide but not move in or out. That is right where half of a symmetric "
        "part was cut away, but a part that swings sideways through that face is then missed, and the lowest "
        "frequency shown can be several times too high. To be sure, draw the whole part and hold it where it is "
        "really held (Fixed).", constraint=constraint)
    return tr("{constraint} lets a flat face slide but not move in or out. That is right where half of a symmetric "
    "part was cut away, but a part that folds sideways through that face is then missed, and the lowest "
    "load factor shown can be several times too high. To be sure, draw the whole part and hold it where it is "
    "really held (Fixed).", constraint=constraint)


def range_backwards(low, high):
    return tr("The frequency range ends at {highest}, not above its start at {lowest}: change Highest Frequency (0: any) "
    "in Settings.", highest=hz_text(high), lowest=hz_text(low))


def moves_through(body, other, contact, kind):
    return tr("{body} and {other_body} have a {contact} contact, which opens and closes: a {study_type} study needs parts "
    "whose stiffness stays the same. Make it Bonded or Sliding in the Contact Manager.", body=body, other_body=other,
    contact=core.contact_title(contact), study_type=core.study_type_title(kind))


def tightened_left_out(bolt, kind):
    return tr("The tightening of {bolt} is left out: a {study_type} study counts the bolt's stiffness only.", bolt=bolt,
    study_type=core.study_type_title(kind))


NO_THERMAL_LOADS = (
    tr("A %s study needs to know what is hot and what is cold: add an Applied Temperature, Convection "
    "or Radiation (LOADS > Thermal Loads).")
)
NO_WAY_OUT = (
    tr("Nothing sets how hot %s gets: its heat has nowhere to go (or to come from). Add an Applied "
    "Temperature, Convection or Radiation on it, or let it touch a part that has one.")
)
PIECE_NO_WAY_OUT = (
    tr("Nothing sets how hot a separate piece of %s gets: its heat has nowhere to go (or to come from). Add an "
    "Applied Temperature, Convection or Radiation on it, or let it touch a part that has one.")
)
SAME_EVERYWHERE = (
    tr("Every temperature given is %s and nothing adds heat, so the whole model will be at it: give "
    "another part another temperature, or add a heat source.")
)
COVERED = (
    tr("%s is only on faces that another body covers: it acts on open faces, so pick one that is.")
)
TOO_COLD = (
    tr("More heat is taken away than can flow in: some of the model would be colder than absolute zero "
    "(-273.15 °C), which cannot be. Check the size, the sign and the unit of the heat.")
)
NOT_SETTLED = (
    tr("The temperatures do not settle. Check the sizes of the heat and of the ambient temperatures.")
)
TOO_HOT = (
    tr("TAKE CARE: nothing is solid at %s (the last metal melts at 3422 °C). Check the size and the unit "
    "of the heat, and what takes it away.")
)
HOTTEST = 3422.0  # °C, where tungsten melts
HEAT_AGREES = 0.02  # heat in and out of a solve this close (share of the larger) are the same


def more_faces(body, more, item):
    """A body with `more` faces than when a load was put on faces of it."""
    return trn("{body} has {n} face more than when {item} was put on faces of it, and it is not in it: edit {item} and "
    "add them, or put it on the whole body (Body Selection), then new faces are in it by themselves.",
    "{body} has {n} faces more than when {item} was put on faces of it, and they are not in it: edit {item} and "
    "add them, or put it on the whole body (Body Selection), then new faces are in it by themselves.",
    more, body=body, item=item)


def temperatures_agree(first, second):
    """Two loads that want another temperature at the same place: the first wins."""
    return tr("{first} and {second} ask for different temperatures at the same corner or edge: {first} wins there.",
    first=first, second=second)


def heat_uneven(into, out, unit="°C"):
    return tr("TAKE CARE: {heat_in} go in and {heat_out} go out. They should be the same, so the temperatures are not "
    "exact: solve again with a smaller Average Element Size.", heat_in=watts(into, unit), heat_out=watts(out, unit))


def warm_bolt(bolt, warm, grows, flow, unit="°C"):
    """A bolt of a warm model. warm: °C; grows: µm/m·K; flow: the heat (W) from its head to its nut."""
    taken = tr("{bolt} is taken at {temperature}, the middle between the faces it presses on, and grows as its material "
    "does ({expansion} µm/m·K).", bolt=bolt, temperature=degrees(warm, unit), expansion=fmt(grows))
    heat = watts(abs(flow), unit)
    if flow >= 0:
        through = tr("{heat} flow through it, from its head to its nut.", heat=heat)
    else:
        through = tr("{heat} flow through it, from its nut to its head.", heat=heat)
    return tjoin(" ", [taken, through])


def cannot_settle(output):
    """Whether CalculiX gave up on the temperatures because they do not settle."""
    text = (output or "").lower()
    return "too many cutbacks" in text or "divergence" in text


def heat_balance(rows):
    """{"rows", "into", "out" (W), "ok"} of [{"label", "kind", "watts" (above 0: into the
    model)}]."""
    into = sum(r["watts"] for r in rows if r["watts"] > 0)
    out = -sum(r["watts"] for r in rows if r["watts"] < 0)
    largest = max(into, out)
    ok = largest <= 1e-9 or abs(into - out) <= max(HEAT_AGREES * largest, 1e-6)
    return {"rows": rows, "into": into, "out": out, "ok": ok}


def degrees(value, unit="°C"):
    """A temperature (°C) as a text in °C, °F or K."""
    shown = {"°F": value * 1.8 + 32.0, "K": value + 273.15}.get(unit, value)
    # (whole hundredths at most, whatever the size: 1204.3 °C, not 1204)
    text = ("%.2f" % shown if abs(shown) < 100 else "%.1f" % shown).rstrip("0").rstrip(".")
    return "%s %s" % ("0" if text in ("-0", "") else text, unit)


BTU_H = 0.29307107  # W


def watts(value, unit="°C"):
    """A heat flow (W) as a text: "12.5 W", "340 mW", "2.1 kW"; "42.7 BTU/h" in a design whose
    temperatures are in °F."""
    if unit == "°F":
        return "%s BTU/h" % fmt(value / BTU_H, 3)
    size = abs(value)
    if 0 < size < 0.1:
        return "%s mW" % fmt(value * 1000.0, 3)
    if size >= 10000.0:
        return "%s kW" % fmt(value / 1000.0, 3)
    return "%s W" % fmt(value, 3)


def heat_sentences(done, unit="°C"):
    """What the temperatures of a thermal study mean, with temperatures in `unit`."""
    out = []
    span = (done.get("stats") or {}).get("temperature") or {}
    low, high = span.get("min"), span.get("max")
    if low is not None and high is not None:
        if high - low < 0.005:
            out.append(tr("The whole model is at {temperature}.", temperature=degrees(high, unit)))
        else:
            out.append(
                tr("The temperatures go from {lowest} to {highest}.", lowest=degrees(low, unit), highest=degrees(high, unit))
            )
        if high > HOTTEST:
            out.append(TOO_HOT % degrees(high, unit))
    heat = done.get("heat") or {}
    if heat.get("rows"):
        if not heat["ok"]:
            out.append(heat_uneven(heat["into"], heat["out"], unit))
        elif max(heat["into"], heat["out"]) > 1e-6:
            through = [r for r in heat["rows"] if r["watts"] < -0.005 * heat["out"]]
            through.sort(key=lambda r: r["watts"])
            out.append(
                tr(
                    "{heat} go in, and leave again through {names}.",
                    heat=watts(heat["into"], unit),
                    names=tjoin(
                        ", ",
                        [
                            _giver(r)
                            if len(through) == 1
                            else tfmt("{load} ({heat})", load=_giver(r), heat=watts(-r["watts"], unit))
                            for r in through[:4]
                        ],
                    ),
                )
                if through
                else tr("{heat} go in.", heat=watts(heat["into"], unit))
            )
        else:
            out.append(tr("No heat flows."))
    if done.get("type") == "thermal_stress" and done.get("stress_free") is not None:
        out.append(
            tr("The stresses are what is left of the model growing and shrinking from {temperature}, where it has "
            "none.", temperature=degrees(done["stress_free"], unit))
        )
    return out


def _giver(row):
    """The name of what gives or takes heat: a load's, or the model itself (heat it keeps)."""
    return known_text(row["label"]) if row.get("kind") == "stored" else row["label"]


def heat_rows(heat, unit="°C"):
    """[[text]] of what each thermal load gives or takes, for a design whose temperatures are in
    `unit`; header first."""
    out = [[tr("Load", about="noun: a force on the part"), tr("Heat"), tr("Meaning")]]
    for r in (heat or {}).get("rows") or []:
        value = r["watts"]
        nothing = abs(value) < 1e-9
        out.append(
            [
                _giver(r),
                watts(0.0 if nothing else abs(value), unit),
                (
                    tr("nothing")
                    if nothing
                    else tr("goes into the model") if value > 0 else tr("leaves the model")
                ),
            ]
        )
    return out


def modal_sentences(rows, low=0.0, high=0.0):
    """What the modes of a Modal Frequencies study mean, in words."""
    out = []
    rigid = [r for r in rows if r.get("rigid")]
    real = [r for r in rows if not r.get("rigid")]
    buckled = [r for r in real if r.get("buckled")]
    if buckled:
        out.append(
            trn("The model buckles under these loads: it does not swing back, so its first mode has no frequency. A "
            "Structural Buckling study shows how much it can carry.",
            "The model buckles under these loads: it does not swing back, so its first {n} modes have no frequency. A "
            "Structural Buckling study shows how much it can carry.", len(buckled))
        )
    if rigid:
        numbers = [r["number"] for r in rigid]
        out.append(
            tr("Mode {number} is the model moving or turning as a whole (0 Hz) because nothing stops it: no vibration.",
            number=numbers[0])
            if len(numbers) == 1
            else tr("Modes {first} to {last} are the model moving or turning as a whole (0 Hz) because nothing stops it: "
            "no vibration.", first=numbers[0], last=numbers[-1])
        )
    swinging = [r for r in real if not r.get("buckled")]
    if swinging:
        first = swinging[0]
        out.append(
            tr("The lowest vibration in the range is at {frequency}: something that shakes the part at about that rate "
            "makes it swing more and more (resonance).", frequency=hz_text(first["hz"]))
            if low
            else tr("The lowest vibration is at {frequency}: something that shakes the part at about that rate makes it "
            "swing more and more (resonance).", frequency=hz_text(first["hz"]))
        )
    elif not buckled:
        if low or high:
            out.append(tr("No vibration was found in the frequency range of the study."))
        else:
            out.append(tr("No vibration was found besides those: ask for more modes."))
    return out


def buckling_sentences(rows, reversed_factor=None, stress=0.0, yields=None, breaks=False):
    """What the load factors mean. reversed_factor: the first factor with the loads turned
    round (None: none); stress: the largest von Mises stress of the loads (MPa); yields: the
    factor at which the weakest body yields (None: not known); breaks: that body's material breaks
    before it yields (simulation_core.breaks_first)."""
    out = []
    first = rows[0]["factor"] if rows else None
    if first is None:
        if reversed_factor is not None:
            out.append(
                tr("The model does not buckle under these loads. Turned round, they would buckle it "
                "at {factor} times their size.", factor=fmt(reversed_factor))
            )
        else:
            out.append(tr("The model does not buckle under these loads, whatever their size."))
        return out
    if first < 1.0:
        out.append(
            tr("The model BUCKLES under these loads: it carries only {factor} times them ({percent} %).", factor=fmt(first), percent=fmt(first * 100.0, 3))
        )
    elif first < 1.5:
        out.append(
            tr("The model is close to buckling: it gives way at {factor} times these loads. Real parts are "
            "never perfectly straight and buckle earlier; 3 or more is a usual margin.", factor=fmt(first))
        )
    else:
        out.append(
            tr("The model buckles at {factor} times these loads. Real parts are never perfectly straight "
            "and buckle earlier; 3 or more is a usual margin.", factor=fmt(first))
        )
    if yields is not None and yields < first:
        out.append(
            tr("The material gives way before that: at {factor} times these loads its highest stress "
            "reaches the ultimate tensile strength (this material has it below its yield strength), so the "
            "breaking decides, not the buckling.", factor=fmt(yields))
            if breaks
            else tr("The material gives way before that: at {factor} times these loads its highest stress "
            "reaches the yield strength, so the yielding decides, not the buckling.", factor=fmt(yields))
        )
    if reversed_factor is not None and reversed_factor < first:
        out.append(
            tr("Turned round, the loads would buckle it sooner: at {factor} times their size.", factor=fmt(reversed_factor))
        )
    return out


def setting_rows(kind, opts, convert=None, heat="°C"):
    """[(name, value)] of a study type's own settings for the report. convert(value, unit):
    simulation_results_core's, for the temperatures in unit `heat`."""
    rows = []
    if has_modes(kind):
        rows.append((tr("Number of modes"), str(mode_count(kind, opts))))
    if kind == "modal":
        low, high = opts.get("frequency_min") or 0.0, opts.get("frequency_max") or 0.0
        if low or high:
            rows.append(
                (tr("Frequency range"), tr("{lowest} to {highest}", lowest=hz_text(low), highest=hz_text(high))
                 if high
                 else tr("{lowest} to any", lowest=hz_text(low)))
            )
        rows.append((tr("Preloaded modes"), tr("Yes") if opts.get("preload") else tr("No")))
    if kind == "thermal_stress":
        free = opts.get("stress_free")
        rows.append(
            (
                tr("Stress-free temperature"),
                "%s %s" % (fmt(convert(free, heat) if convert else free), heat),
            )
        )
    return rows


def mode_rows(kind, rows):
    """[[text]] of the list of modes: number, frequency or load factor, period or what it means,
    the share of the mass in X, Y and Z (modal); header first."""
    if kind == "buckling":
        out = [[tr("Mode", about="a shape in which a part vibrates or buckles"), tr("Load Factor"), tr("Meaning")]]
        for r in rows:
            meaning = (
                tr("buckles under the loads")
                if r["factor"] < 1.0
                else tr("carries {factor} times the loads", factor=fmt(r["factor"]))
            )
            out.append([str(r["number"]), tr("{factor} x Load", factor=fmt(r["factor"])), meaning])
        return out
    out = [[tr("Mode", about="a shape in which a part vibrates or buckles"), tr("Frequency", about="how fast the part shakes by itself"), tr("Period"), tr("Mass in X"), tr("Mass in Y"), tr("Mass in Z")]]
    for r in rows:
        if r.get("rigid"):
            text, period = tr("0 Hz (moves freely)"), "-"
        elif r.get("buckled"):
            text, period = tr("none (buckled)"), "-"
        else:
            text, period = hz_text(r["hz"]), "%s ms" % fmt(1000.0 / r["hz"])
        share = r.get("mass")
        shares = (
            ["%s %%" % fmt(100.0 * s, 3) if s >= 5e-4 else "0 %" for s in share]
            if share
            else (["-"] * 3)
        )
        out.append([str(r["number"]), text, period] + shares)
    return out


# -- types with a solver of our own (simulation_own.py) -------------------------------------------
# (their rules answer these for themselves; last in the file: every function is known here)
from . import simulation_own  # noqa: E402

for _name in simulation_own.ANSWERS:
    globals()[_name] = simulation_own.answers(globals()[_name])


def own_solver(kind):
    """Whether a study type is solved by Fission 180 itself, on a grid of its own (no mesh, no contacts)."""
    return kind in simulation_own.MODULES
