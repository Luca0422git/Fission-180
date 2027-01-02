# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window side of the studies that follow a model step by step (Nonlinear Static Stress, later the
event studies): the rules without FreeCAD and without Qt. What a typed table says, which loads can
come on along a curve of their own, the fields of a material's behaviour in the design's units, the
rows of the report, and a result or a reaction force over the steps.

What the solver does with all this is in simulation_nonlinear_core.py."""

import math

from . import simulation_core as core
from . import simulation_event_core as event
from . import simulation_nonlinear_core as nl
from . import simulation_results_core as rcore
from . import simulation_setup_core as score
from .i18n import pair, shown, tfmt, tjoin, tr

FOLLOWS, OWN = "study", "own"
CURVE_CHOICES = ((FOLLOWS, tr("Follows the study")), (OWN, tr("Own table")))
# The columns of a load curve's table: (title, family of simulation_setup_core.QUANTITIES, unit shown)
CURVE_COLUMNS = ((tr("Time (0 to 1)"), "number", None), (tr("Share (1 = all)"), "number", None))
MODEL_TIPS = {
    "auto": tr("What its data allows: a rubber stretches as rubber, a material with a yield strength yields, "
    "any other one stays elastic"),
    "elastic": tr("It springs back whatever the stress is"),
    "plastic": tr("It springs back up to its yield strength and stays bent past it"),
    "curve": tr("It springs back up to the table's first stress and then follows the table"),
    "neo_hooke": tr("A rubber in its simplest form: good up to about 50 % of stretch"),
    "mooney": tr("A rubber described by two numbers from its data sheet: good up to about 100 % of stretch"),
}
NUMBER_TIPS = {
    "yield": tr("The stress at which it starts to stay bent"),
    "tangent": tr("How fast the stress still rises past the yield point, over the whole strain. 0: it "
    "stretches at the yield stress"),
    "c10": tr("The first stiffness of the rubber's data sheet: half its shear modulus (Neo-Hookean)"),
    "c01": tr("The second stiffness of the rubber's data sheet"),
    "d1": tr("How easily it changes volume: 2 / bulk modulus. Fusion's D1 is the bulk modulus / 2: enter "
    "1 / that number here. Empty: from the material's Poisson's ratio"),
}


# -- a table typed by hand -------------------------------------------------------------------------
def _heading(title):
    """A column's name without what stands behind it in brackets."""
    return pair(title.split(" (")[0], shown(title).split(" (")[0])


def table_rows(texts, columns):
    """([[number, ...], ...], what is wrong or "") of a table's cells: texts one list per row, columns
    as CURVE_COLUMNS. A cell nobody typed in is given as its number, exactly. The numbers are in the
    engine's units; an empty row does not count."""
    out = []
    for number, row in enumerate(texts, 1):
        if not any(str("" if t is None else t).strip() for t in row):
            continue
        values = []
        for text, (title, family, unit) in zip(row, columns):
            if isinstance(text, float):
                values.append(text)
                continue
            try:
                values.append(score.parse_quantity(text, family, unit))
            except core.SimulationError as exc:
                return out, tr("Row {number}, {column}: {error}", number=number, column=_heading(title), error=str(exc))
        out.append(values)
    return out, ""


def cell_text(value, family, shown):
    """A number as a table's cell shows it: in the unit of its column, without the unit."""
    return core.fmt(float(value) / score.unit_factor(family, shown), 6)


def next_row(rows):
    """The row Add Row puts under the others: a step further, the last value again."""
    if not rows:
        return [0.0, 0.0]
    if len(rows) < 2:
        return [rows[-1][0] + 1.0, rows[-1][1]]
    return [2 * rows[-1][0] - rows[-2][0], rows[-1][1]]


def stress_columns(unit):
    """The columns of a stress-strain table in a design that shows stress in `unit`."""
    return ((tr("True Stress ({unit})", unit=unit), "pressure", unit), (tr("Plastic Strain"), "number", None))


def next_stress_row(rows):
    """Add Row of a stress-strain table: a bit further, the last stress again."""
    if not rows:
        return [0.0, 0.0]
    if len(rows) < 2:
        return [rows[-1][0], rows[-1][1] + 0.01]
    return [rows[-1][0], 2 * rows[-1][1] - rows[-2][1]]


# -- load curves -----------------------------------------------------------------------------------
def own_curve(category, kind):
    """Whether an item of this kind can come on along a curve of its own: the loads on picked faces,
    edges and corners, and a Prescribed Displacement. Gravity and what acts on the whole model follow
    the study."""
    if category == "constraint":
        return kind == "displacement"
    return category == "load" and kind in core.LOADS and not core.LOADS[kind].get("family")


def curve_form(study_points, moves):
    """What the Load Curve row of a dialog shows in a study with a load curve of its own
    (simulation_steps_settings.CurveRows). moves: it is a movement, not a load."""
    return {
        "title": tr("Load Curve"),
        "follows": dict(CURVE_CHOICES)[FOLLOWS],
        "tip": tr("How it comes on: along the load curve of the Study Settings, or along a table of its own"),
        "columns": CURVE_COLUMNS,
        "table_tip": tr("Time: 0 is the start of the study, 1 its end. Share: 1 is the whole movement, 0.5 half of it")
        if moves
        else tr("Time: 0 is the start of the study, 1 its end. Share: 1 is the whole load, 0.5 half of it"),
        "starting": study_points,
        "next_row": next_row,
        "problem": nl.curve_problem,
    }


def curve_title(name):
    return next((title for key, title, _p in nl.CURVES if key == name), nl.CURVES[0][1])


def full_of(points):
    """The largest share of a curve."""
    return max(abs(m) for _t, m in points) or 1.0


# -- a material's behaviour ------------------------------------------------------------------------
def number_fields(model, unit):
    """[(key, title, family of its unit, unit shown)] of the numbers a model takes; unit: the design's
    stress unit. (1/MPa has no family: read_number)"""
    return [
        (key, title, "pressure", unit) if one == "MPa" else (key, title, "", "1/" + unit)
        for key, title, one in nl.NUMBERS.get(model, ())
    ]


def number_text(value, field, digits=6):
    """A number of a model as its field shows it (a bare number in the unit beside it)."""
    _key, _title, family, shown = field
    if not family:
        return core.fmt(value * score.unit_factor("pressure", shown[2:]), digits)
    return core.fmt(value / score.unit_factor(family, shown), digits)


def read_number(text, field):
    """(what was typed in the engine's unit, None for an empty field; what is wrong or "")."""
    _key, title, family, shown = field
    if not str(text or "").strip():
        return None, ""
    try:
        if family:
            return score.parse_quantity(text, family, shown), ""
        return score.parse_quantity(text, "number") / score.unit_factor("pressure", shown[2:]), ""
    except core.SimulationError as exc:
        return None, tfmt("{number}: {error}", number=title, error=str(exc))


def from_material(model, props):
    """{key: number} of a model when nothing is typed (what the material's data gives)."""
    out = {}
    if model == "plastic":
        out["yield"] = props.get("yield_mpa")
        out["tangent"] = nl.hardening(props)[0]
    elif model == "neo_hooke" and 0 < float(props["poisson"]) < 0.5:
        out["c10"], out["d1"] = nl.rubber_numbers(props)
    elif model == "mooney" and 0 < float(props["poisson"]) < 0.5:
        out["d1"] = nl.rubber_numbers(props)[1]
    return {k: v for k, v in out.items() if v is not None}


def stress_text(unit):
    """A function that writes a MPa in the design's stress unit."""
    return lambda value: score.format_quantity(value, "pressure", 4, unit)


def said(name, props, choice, unit):
    """(what a body will do in words, what is wrong or "")."""
    stress = stress_text(unit)
    wrong = nl.material_problem(name, props, choice, stress)
    if wrong:
        return "", wrong
    made = nl.behaviour(name, props, choice, stress)
    return made["said"] or tr("{material} stays elastic: it springs back whatever the stress is.", material=name), ""


def starting_table(props):
    """The first rows of a new stress-strain table: where the card says it yields and breaks."""
    first = props.get("yield_mpa") or 100.0
    _tangent, known = nl.hardening(props)
    if not known:
        return [[first, 0.0], [first, 0.1]]
    strain = props["ultimate_strain"]
    top = props["ultimate_mpa"] * (1.0 + strain)
    return [[first, 0.0], [top, math.log(1.0 + strain) - top / props["youngs_mpa"]]]


def short_model(props, choice):
    """The words of the button that opens a body's Advanced Properties."""
    titles = dict(nl.MODELS)
    model = (choice or {}).get("model", "auto")
    if model != "auto":
        return titles[model]
    return tfmt("{choice} ({model})", choice=titles["auto"], model=titles[nl.model_of(props, choice)].lower())


# -- the results -----------------------------------------------------------------------------------
def writers(length, stress):
    """(mm in words, MPa in words) in the units of the results."""
    return (
        lambda v: rcore.with_unit(rcore.convert(v, length), length),
        lambda v: rcore.with_unit(rcore.convert(v, stress), stress),
    )


def verdict(kind, done, length="mm", stress="MPa"):
    """(state, headline, [more sentences]) of a solve; the headline says first when it stopped early."""
    mm, mpa = writers(length, stress)
    state = nl.short(kind, done, mm)[0]
    words = nl.sentences(kind, done, mm, mpa)
    return state, (words[0] if words else tr("No results.")), words[1:]


def largest(done, key="displacement"):
    """The largest value of a result over all moments (None: not known)."""
    span = (done.get("spans") or {}).get(key)
    if span:
        return max(abs(span[0]), abs(span[1]))
    rows = [r.get(key) for r in done.get("moments") or []]
    rows = [abs(v) for v in rows if v is not None]
    return max(rows) if rows else None


SPEED_HEAD = tr("Highest speed (%s)")
MOMENT_HEADS = (tr("Moment", about="a point in time"), tr("Largest movement (%s)"), tr("Highest stress (%s)"), tr("Permanent strain (%)"))


def moment_table(kind, done, length="mm", stress="MPa", speed="m/s"):
    """[[text]] of the list of moments, the headings first (Results Details, the report). speed: the
    unit of an event's velocities."""
    rows = [r for r in done.get("moments") or [] if r["seconds"] > 0]
    yields = bool(done.get("can_yield"))
    heads = [MOMENT_HEADS[0], MOMENT_HEADS[1] % length, MOMENT_HEADS[2] % stress]
    if yields:
        heads.append(MOMENT_HEADS[3])
    if kind == nl.EVENT:
        heads.append(SPEED_HEAD % speed)
    out = [heads]
    furthest = max((r["displacement"] for r in rows), default=0.0)
    hardest = max((r["von_mises"] for r in rows), default=0.0)
    for r in rows:
        row = [
            r.get("label") or nl.moment_label(kind, r),
            rcore.fmt(rcore.convert(rcore.quiet(r["displacement"], furthest), length)),
            rcore.fmt(rcore.convert(rcore.quiet(r["von_mises"], hardest), stress)),
        ]
        if yields:
            row.append(rcore.fmt(100.0 * (r.get("plastic") or 0.0), 3))
        if kind == nl.EVENT:
            row.append(rcore.fmt(rcore.convert(r.get("velocity"), speed)))
        out.append(row)
    return out


def curve_words(kind, data):
    """What the lists say of an item (its data) that comes on along a curve of its own ("" for one that
    follows the study's)."""
    return tr(", own load curve", about="behind the name of a load in a list") if nl.stepped(kind) and data.get("curve") else ""


def setting_rows(kind, opts):
    """[(name, value)] of the settings only these studies have, for the report."""
    if kind == nl.QUASI:
        return [
            (tr("Result intervals per step"), core.fmt(opts["step_intervals"])),
            (tr("Friction"), core.fmt(opts["friction"])),
        ]
    if kind == nl.EVENT:
        damping = tr("none")
        if opts["rayleigh"]:
            damping = tr(
                "Rayleigh, alpha {alpha} 1/s, beta {beta} s",
                alpha=core.fmt(opts["rayleigh_alpha"]),
                beta=core.fmt(opts["rayleigh_beta"]),
            )
        return [
            (tr("Total event duration"), event.time_text(opts["event_duration"])),
            (tr("Result intervals"), core.fmt(opts["event_intervals"])),
            (tr("Friction"), core.fmt(opts["friction"])),
            (tr("Damping"), damping),
        ]
    if kind != nl.NONLINEAR:
        return []
    said = curve_title(opts["load_curve"])
    if opts["load_curve"] == "table":
        points = [tr("{share} at {time}", share=nl.share_text(m), time=core.fmt(t)) for t, m in opts["load_table"]]
        said = tfmt("{curve}: {points}", curve=said, points=tjoin(", ", points))
    return [(tr("Number of steps"), core.fmt(opts["steps"])), (tr("Load curve"), said)]


AXES = ("X", "Y", "Z")


def reaction_names(done):
    """The constraints whose holding force is known at every moment."""
    names = list(done.get("forces") or {})
    for row in done.get("moments") or []:
        for name in row.get("reactions") or {}:
            if name not in names:
                names.append(name)
    return names


def reaction_rows(done, name):
    """[(time, (X, Y, Z) in N)] of the force of a constraint: at every moment (0 at one without it, the
    start), and in an event at the many times between them it is kept at: a hit is short."""
    fine = (done.get("forces") or {}).get(name)
    if fine:
        return [(row[0], tuple(row[1:4])) for row in fine]
    return [
        (row["seconds"], tuple((row.get("reactions") or {}).get(name) or (0.0, 0.0, 0.0)))
        for row in done["moments"]
    ]


def reaction_over(done, name):
    """[size of the force (N), its X, Y and Z parts] of a constraint, a list over reaction_rows() each."""
    parts = [p for _t, p in reaction_rows(done, name)]
    out = [[math.sqrt(sum(c * c for c in p)) for p in parts]]
    return out + [[p[k] for p in parts] for k in range(3)]


def highest_force(done, name):
    """(size in N, time) of the highest force of a constraint (what is drawn may have passed over the top
    of a short hit: the solve kept it)."""
    top = done.get("peak") or {}
    if top.get("label") == name:
        return top["force"], top["seconds"]
    sizes, rows = reaction_over(done, name)[0], reaction_rows(done, name)
    k = max(range(len(sizes)), key=lambda i: sizes[i])
    return sizes[k], rows[k][0]


# -- the energies of an event ----------------------------------------------------------------------
ENERGY = "Energy"  # no-tr (what the curve shows, compared with a constraint's name)
ENERGY_NOTE = (
    tr("What moves has kinetic energy, what is bent or squeezed has internal energy; friction and damping "
    "take some for good. Without loads their sum stays as it was at the start.")
)


def energy_rows(done):
    return (done.get("energy") or {}).get("rows") or []


def _energies(done):
    """energy_rows() with the start before them: the solver names what is there then, all of it movement
    (nothing is deformed yet), and has its first row after its first step of time."""
    rows = energy_rows(done)
    if rows and rows[0]["seconds"] > 0:
        rows = [{"seconds": 0.0, "kinetic": rows[0].get("start") or 0.0, "internal": 0.0}] + rows
    return rows


def energy_times(done):
    """The times (s) of energy_lines(), from 0 on."""
    return [r["seconds"] for r in _energies(done)]


def energy_lines(done):
    """[(name, [mJ over energy_times()])]: what moves, what is deformed, what friction and damping took,
    and all of it together."""
    rows = _energies(done)
    taken = [abs(r.get("friction") or 0.0) + abs(r.get("damping") or 0.0) for r in rows]
    kinetic = [r["kinetic"] for r in rows]
    internal = [r["internal"] + (r.get("contact") or 0.0) for r in rows]
    out = [(tr("Kinetic"), kinetic), (tr("Internal", about="energy"), internal)]
    if max(taken, default=0.0) > 1e-3 * max(kinetic + internal, default=0.0):
        out.append((tr("Lost"), taken))
    else:
        taken = [0.0] * len(rows)
    return out + [(tr("Sum"), [sum(v) for v in zip(kinetic, internal, taken)])]


def energy_said(done):
    """How far the solve can be trusted, by its energy."""
    found = done.get("energy") or {}
    return event.energy_sentence(found.get("drift", 0.0), found.get("at", 0.0), found.get("rubs")) or (
        tr("The energy adds up within {percent} %: the time steps are short enough.", percent=core.fmt(100.0 * event.DRIFT_SAID))
    )


def reaction_lines(found):
    """[(name, values)] of reaction_over() to draw: the one axis it acts along, with its sign (a snap
    fit's push and pull), else its size and the axes with a share of it."""
    most = max(found[0], default=0.0)
    axes = [
        (name, values)
        for name, values in zip(AXES, found[1:])
        if max((abs(v) for v in values), default=0.0) > 0.01 * most
    ]
    return axes if len(axes) == 1 else [(tr("Total"), found[0])] + axes


def x_text(kind, rows):
    """A function that names the moment nearest to a time."""

    if kind == nl.EVENT:  # (its curves have more places than there are moments)
        return lambda time: tr("The start", about="the first moment of an event") if time <= 0 else event.time_text(time)

    def said(time):
        row = min(rows, key=lambda r: abs(r["seconds"] - time))
        return row.get("label") or nl.moment_label(kind, row)

    return said


TIME_UNITS = (("s", 1.0), ("ms", 1e-3), ("µs", 1e-6))  # an event's


def x_unit(kind, rows):
    """(name under the curve's bottom axis, its size in the moments' unit)."""
    if kind == nl.NONLINEAR:
        even = all(abs(r.get("share", r["seconds"]) - r["seconds"]) < 1e-6 for r in rows)
        return (tr("% of the load") if even else tr("% of the way through the study")), 0.01
    if kind == nl.QUASI:
        return tr("Step", about="one step of a solution, in which the load changes"), 1.0
    end = rows[-1]["seconds"]
    return next((u for u in TIME_UNITS if end >= 2 * u[1]), TIME_UNITS[-1])


def reached_at(times, values, asked):
    """The first time a curve over the steps reaches a value (None: never), between two moments on
    the straight line."""
    if not values:
        return None
    if abs(values[0] - asked) <= 1e-12 * max(abs(asked), 1e-300):
        return times[0]
    for (t0, a), (t1, b) in zip(zip(times, values), zip(times[1:], values[1:])):
        if (a - asked) * (b - asked) <= 0 and a != b:
            return t0 + (t1 - t0) * (asked - a) / (b - a)
    return None


def curve_highest(name, times, values, unit, kind, rows):
    """ "The most of the whole part: 12 MPa at 40 % of the load."; values already in `unit`."""
    k = max(range(len(values)), key=lambda i: values[i])
    where = x_text(kind, rows)(times[k])
    where = pair(where[:1].lower() + where[1:], shown(where))  # stays-english
    return tfmt("{curve}: {value} ({moment}).", curve=name, value=rcore.with_unit(values[k], unit), moment=where)
