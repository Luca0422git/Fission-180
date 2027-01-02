# SPDX-License-Identifier: LGPL-2.1-or-later
"""Nonlinear Static Stress and the other studies that follow a model step by step: the rules, without
FreeCAD and without Qt. How a load comes on (its curve), what a material does past its yield point or as
a rubber, the solver's cards for them, how far the solver came, and the sentences.

The solver side is simulation_nonlinear.py. Spec: docs/fission180/dev/briefs/track-h.md. What CalculiX
does with each card was measured first: docs/fission180/parity/simulation.md, "Nonlinear studies".

Units: mm, N, MPa, tonnes, seconds. In a Nonlinear Static Stress study "time" is only the share of the
load that is on: it goes from 0 to 1."""

import math

from . import simulation_core as core
from . import simulation_event_core as event
from . import simulation_meeting_core as meets
from .i18n import tjoin, tr

fmt = core.fmt

NONLINEAR = "nonlinear_static"
QUASI = "quasi_static"
EVENT = "event"
STEPPED = (NONLINEAR, QUASI, EVENT)  # their results are moments of a movement


def stepped(kind):
    """Whether a study of this type follows the model over steps."""
    return kind in STEPPED


# -- how a load comes on ---------------------------------------------------------------------------
# A curve is [[time, share of the load], ...]; the time of a Nonlinear Static Stress study runs from 0
# to 1. Before its first point and after its last a curve stays level.
RAMP = ((0.0, 0.0), (1.0, 1.0))
UNLOAD = ((0.0, 0.0), (0.5, 1.0), (1.0, 0.0))
CURVES = (
    ("ramp", tr("Comes on evenly"), RAMP),
    ("unload", tr("Comes on, then off again"), UNLOAD),
    ("table", tr("Table"), None),
)
MOST_POINTS = 50
LEAST_RESULTS, MOST_RESULTS = 1, 100


def curve_problem(points, end=1.0):
    """What is wrong with a load curve typed as a table ("" when nothing is)."""
    try:
        rows = [(float(t), float(m)) for t, m in points]
    except (TypeError, ValueError):
        return tr("Each row of a load curve needs two numbers: a time and a share of the load.")
    if len(rows) < 2:
        return tr("A load curve needs at least two rows.")
    if len(rows) > MOST_POINTS:
        return tr("A load curve can have at most {most_points} rows.", most_points=MOST_POINTS)
    if not all(math.isfinite(t) and math.isfinite(m) for t, m in rows):
        return tr("A load curve cannot hold infinite numbers.")
    if rows[0][0] < 0:
        return tr("A load curve starts at time 0 or later.")
    if any(b[0] <= a[0] for a, b in zip(rows, rows[1:])):
        return tr("The times of a load curve go up from row to row.")
    if rows[0][0] >= end:
        return tr("The load curve starts after the study ends ({end}).", end=fmt(end))
    if not any(m for _t, m in rows):
        return tr("The load curve is 0 all the time: nothing would push.")
    return ""


def curve_points(name, table=None):
    """The points of a study's curve: a named one, or the table."""
    if name == "table" and table and not curve_problem(table):
        return tuple((float(t), float(m)) for t, m in table)
    return next((p for key, _title, p in CURVES if key == name and p), RAMP)


def share_at(points, time):
    """The share of the load at a time."""
    if time <= points[0][0]:
        return points[0][1]
    for (t0, m0), (t1, m1) in zip(points, points[1:]):
        if time <= t1:
            return m0 + (m1 - m0) * (time - t0) / (t1 - t0)
    return points[-1][1]


def falls(points, before, time):
    """Whether less of the load is on at `time` than at `before` (a load turned round, -40 % after
    -20 %, grows)."""
    return abs(share_at(points, time)) < abs(share_at(points, before))


def result_times(count, curves=(), end=1.0, most=MOST_RESULTS):
    """The times the results are kept at: 0, `count` even steps to the end, and every corner of a curve
    (the full load of one that comes off again is looked at, wherever it lies)."""
    count = min(max(int(count), LEAST_RESULTS), most)
    times = [end * k / count for k in range(count + 1)]
    for points in curves:
        times += [float(t) for t, _m in points if 0.0 < t < end]
    out = []
    for t in sorted(times):
        if not out or t - out[-1] > 1e-6 * end:
            out.append(t)
    return out


def amplitude(name, points):
    """*AMPLITUDE of a curve (step time)."""
    rows = ["%.13g,%.13g" % (t, m) for t, m in points]
    return ["*AMPLITUDE,NAME=%s" % name] + rows


def amplitudes(text):
    """{name: points} of the *AMPLITUDE cards of a CalculiX input."""
    out, rows = {}, None
    for line in (text or "").splitlines():
        if line.startswith("*"):
            rows = None
            if line.upper().startswith("*AMPLITUDE,NAME="):
                rows = out.setdefault(line.split("=", 1)[1].strip(), [])
        elif rows is not None and line.strip():
            time, share = line.split(",")[:2]
            rows.append((float(time), float(share)))
    return out


def time_points(name, times):
    """*TIME POINTS: the solver stops exactly there, and writes its results there."""
    return ["*TIME POINTS,NAME=%s" % name] + ["%.13g" % t for t in times if t > 0]


def load_cards(groups):
    """Cards for forces that come on along different curves: (lines before the step, lines in it).

    groups: [(amplitude name, points, {node: [fx, fy, fz]})]. CalculiX refuses one direction of one
    node that is loaded along two curves ("it is not allowed to ..."): such a node gets a curve of its
    own there, the two added up."""
    at = {}  # (node, dof) -> [(name, points, force)]
    for name, points, forces in groups:
        for node, force in forces.items():
            for dof in range(3):
                if force[dof]:
                    at.setdefault((node, dof + 1), []).append((name, points, force[dof]))
    before, by_name, own = [], {}, {}
    for (node, dof), rows in sorted(at.items()):
        names = {name for name, _p, _f in rows}
        if len(names) == 1:
            by_name.setdefault(rows[0][0], []).append((node, dof, sum(f for _n, _p, f in rows)))
            continue
        times = sorted({t for _n, points, _f in rows for t, _m in points})
        added = tuple((t, sum(f * share_at(p, t) for _n, p, f in rows)) for t in times)
        if added not in own:
            own[added] = "SFOWN%d" % (len(own) + 1)
            before += amplitude(own[added], added)
        by_name.setdefault(own[added], []).append((node, dof, 1.0))
    step = []
    for name, rows in by_name.items():
        step.append("*CLOAD,AMPLITUDE=%s" % name)
        step += ["%d,%d,%.13g" % row for row in rows]
    return before, step


# -- materials -------------------------------------------------------------------------------------
# What a body's material does in a study that follows large strains. "auto": what its card allows (a
# rubber as rubber, a metal or plastic with a yield strength yields, anything else stays elastic).
MODELS = (
    ("auto", tr("From the material")),
    ("elastic", tr("Elastic")),
    ("plastic", tr("Elastic, then yields")),
    ("curve", tr("Stress-strain table")),
    ("neo_hooke", tr("Rubber: Neo-Hookean")),
    ("mooney", tr("Rubber: Mooney-Rivlin")),
)
RUBBER_MODELS = ("neo_hooke", "mooney")
YIELDING_MODELS = ("plastic", "curve")
RUBBER_YOUNGS = 100.0  # MPa: softer than this, and nearly incompressible, is a rubber
RUBBER_POISSON = 0.45
NUMBERS = {  # model -> its numbers a person can type: (key, name, unit)
    "plastic": (
        ("yield", tr("Yield Strength"), "MPa"),
        ("tangent", tr("Tangent Modulus"), "MPa"),
    ),
    "neo_hooke": (("c10", "C10", "MPa"), ("d1", "D1", "1/MPa")),
    "mooney": (("c10", "C10", "MPa"), ("c01", "C01", "MPa"), ("d1", "D1", "1/MPa")),
}


def _known(value):
    return core._positive(value)


def is_rubber(props):
    """Whether a material's card is that of a rubber: very soft, and it hardly changes volume."""
    e, nu = props.get("youngs_mpa"), props.get("poisson")
    return _known(e) and e < RUBBER_YOUNGS and isinstance(nu, (int, float)) and nu >= RUBBER_POISSON


def model_of(props, choice=None):
    """The model a body gets: the person's choice, or what its card allows."""
    model = (choice or {}).get("model", "auto")
    if model != "auto" and any(model == key for key, _t in MODELS):
        return model
    if is_rubber(props):
        return "neo_hooke"
    if _known(props.get("yield_mpa")) and not core.breaks_first(props):
        return "plastic"
    return "elastic"


def hardening(props):
    """(tangent modulus MPa, True when it was worked out from the card): the slope of the true stress
    past the yield point, from the yield strength to the ultimate tensile strength at the card's strain
    at break. (0, False) when the card does not say at which strain: the stress then stays level, which
    makes a part look softer than it is, never stronger."""
    sy, su = props.get("yield_mpa"), props.get("ultimate_mpa")
    e, strain = props.get("youngs_mpa"), props.get("ultimate_strain")
    if not (_known(sy) and _known(su) and _known(e) and _known(strain)) or su <= sy:
        return 0.0, False
    top = su * (1.0 + strain)
    plastic = math.log(1.0 + strain) - top / e
    if plastic <= 1e-6:
        return 0.0, False
    slope = (top - sy) / plastic  # (of the plastic strain)
    return e * slope / (e + slope), True


def plastic_slope(youngs, tangent):
    """The slope over the plastic strain of a tangent modulus (over the whole strain)."""
    return youngs * tangent / (youngs - tangent) if 0 < tangent < youngs else 0.0


def rubber_numbers(props):
    """(C10, D1) of a Neo-Hookean rubber that is as stiff as the card's Young's modulus and Poisson's
    ratio at small strains."""
    e, nu = float(props["youngs_mpa"]), float(props["poisson"])
    shear = e / (2.0 * (1.0 + nu))
    bulk = e / (3.0 * (1.0 - 2.0 * nu))
    return shear / 2.0, 2.0 / bulk


def _mpa(value):
    return "%s MPa" % fmt(value)


def material_problem(name, props, choice=None, stress=_mpa):
    """Why a body's material cannot be used as chosen ("" when it can). stress: writes a MPa in the
    design's units."""
    choice = choice or {}
    model = model_of(props, choice)
    given = choice.get("numbers") or {}
    if model == "plastic":
        sy = given.get("yield", props.get("yield_mpa"))
        if not _known(sy):
            return tr("{name} has no yield strength: type one, or let it stay elastic.", name=name)
        tangent = given.get("tangent", 0.0) or 0.0
        if not 0.0 <= tangent < float(props["youngs_mpa"]):
            return (
                tr("{name}: the Tangent Modulus is the slope past the yield point, from 0 to less than "
                "Young's modulus ({modulus}).", name=name, modulus=stress(props["youngs_mpa"]))
            )
    elif model == "curve":
        return table_problem(name, props, choice.get("table"))
    elif model in RUBBER_MODELS:
        c10, d1 = given.get("c10"), given.get("d1")
        c01 = given.get("c01", 0.0) or 0.0
        if model == "mooney" and c10 is None:
            return tr("{name}: type C10 and C01 of the Mooney-Rivlin rubber.", name=name)
        if c10 is not None and not c10 + c01 > 0:
            return tr("{name}: C10 and C01 together must be above 0.", name=name)
        if d1 is not None and not d1 > 0:
            return tr("{name}: D1 must be above 0 (a small number is a rubber that hardly changes volume).", name=name)
        if c10 is None and not 0.0 < float(props["poisson"]) < 0.5:
            return tr("{name}'s Poisson's ratio must be from 0 to just under 0.5.", name=name)
    return ""


def table_problem(name, props, table):
    """What is wrong with a stress-strain table: [[true stress MPa, plastic strain], ...]."""
    try:
        rows = [(float(s), float(p)) for s, p in table or ()]
    except (TypeError, ValueError):
        rows = []
    if not rows:
        return tr("{name}: the table needs rows of true stress and plastic strain.", name=name)
    if len(rows) > 200:
        return tr("{name}: the table can have at most 200 rows.", name=name)
    if not all(math.isfinite(s) and math.isfinite(p) and s > 0 for s, p in rows):
        return tr("{name}: every stress in the table is above 0.", name=name)
    if rows[0][1] != 0:
        return tr("{name}: the table starts at plastic strain 0, with the stress where yielding begins.", name=name)
    if any(b[1] <= a[1] for a, b in zip(rows, rows[1:])):
        return tr("{name}: the plastic strain goes up from row to row.", name=name)
    if any(b[0] < a[0] for a, b in zip(rows, rows[1:])):
        return tr("{name}: the stress in the table never falls (this study cannot follow a part that tears).", name=name)
    return ""


def behaviour(name, props, choice=None, stress=_mpa):
    """What a body's material does: {"model", "cards" (CalculiX's after *MATERIAL, without the density),
    "yield" (MPa, None: does not yield), "said": sentence or ""}, and of one that yields "curve"
    [(true stress MPa, plastic strain)]. stress: writes a MPa in the design's units."""
    choice = choice or {}
    model = model_of(props, choice)
    given = choice.get("numbers") or {}
    e, nu = float(props["youngs_mpa"]), float(props["poisson"])
    elastic = "*ELASTIC\n%.13g,%.13g\n" % (e, nu)
    if model == "plastic":
        sy = float(given.get("yield") or props["yield_mpa"])
        if given.get("tangent") is not None:
            tangent, known = float(given["tangent"]), True
        else:
            tangent, known = hardening(dict(props, yield_mpa=sy))
        slope = plastic_slope(e, tangent)
        cards = elastic + "*PLASTIC\n%.13g,0.\n" % sy
        if slope > 0:
            cards += "%.13g,10.\n" % (sy + 10.0 * slope)
        at = {"name": name, "stress": stress(sy)}
        if slope > 0:
            said = tr("{name} yields at {stress} and then gets stronger by {tangent} per unit of strain.",
                      tangent=stress(tangent), **at)
        elif known:
            said = tr("{name} yields at {stress} and then stretches at that stress.", **at)
        else:
            said = tr("{name} yields at {stress}; how much stronger it gets after that is not in its data, so it "
                      "stretches at that stress (the part looks softer than it is, never stronger).", **at)
        curve = [(sy, 0.0)] + ([(sy + 10.0 * slope, 10.0)] if slope > 0 else [])
        return {"model": model, "cards": cards, "yield": sy, "said": said, "curve": curve}
    if model == "curve":
        rows = [(float(s), float(p)) for s, p in choice["table"]]
        cards = elastic + "*PLASTIC\n" + "".join("%.13g,%.13g\n" % row for row in rows)
        said = tr("{name} yields at {stress} and then follows its table.", name=name, stress=stress(rows[0][0]))
        return {"model": model, "cards": cards, "yield": rows[0][0], "said": said, "curve": rows}
    if model in RUBBER_MODELS:
        c10, d1 = rubber_numbers(props) if nu < 0.5 else (e / 6.0, 0.0)
        c10 = float(given["c10"]) if given.get("c10") is not None else c10
        d1 = float(given["d1"]) if given.get("d1") is not None else d1
        if model == "mooney":
            c01 = float(given.get("c01") or 0.0)
            cards = "*HYPERELASTIC,MOONEY-RIVLIN\n%.13g,%.13g,%.13g\n" % (c10, c01, d1)
            said = tr("{name} stretches as a Mooney-Rivlin rubber (C10 {c10}, C01 {c01}).", 
                name=name, c10=stress(c10), c01=stress(c01))
        else:
            cards = "*HYPERELASTIC,NEO HOOKE\n%.13g,%.13g\n" % (c10, d1)
            said = tr("{name} stretches as a Neo-Hookean rubber (C10 {c10}).", name=name, c10=stress(c10))
        return {"model": model, "cards": cards, "yield": None, "said": said}
    said = ""
    if choice.get("model", "auto") == "auto" and core.breaks_first(props):
        said = (
            tr("{name} breaks at {stress}, before it yields: it is followed as if it never broke. Where the safety factor "
            "is below 1 it would have broken.", name=name, stress=stress(props["ultimate_mpa"]))
        )
    return {"model": "elastic", "cards": elastic, "yield": None, "said": said}


# -- the steps -------------------------------------------------------------------------------------
FIRST_SHARE = 0.05  # the first increment, as a share of the whole (at most one result interval)
SMALLEST = 1e-6  # the smallest increment, as a share of the whole
MOST_INCREMENTS = 10000
# *CONTROLS of a second try: CalculiX's own limits on what is left over (0.5 % and 1 %) made wider.
# Measured on a strip rolled up by a moment: it then follows 145 instead of 97 degrees, and what it
# finds is as close to the formula as before (0.02 %)
# The first try's: a tenth of CalculiX's own limit on the forces left over (with 0.5 % a strip's first
# step was 0.7 % off, with this 0.04 %, at no more work), and steps that may grow after 7 rounds in
# place of 4, to twice in place of one and a half times their size (a strip rolled up: 238 rounds for 340)
CLOSER = "*CONTROLS,PARAMETERS=FIELD\n0.0005,0.01\n"
GROWING = "*CONTROLS,PARAMETERS=TIME INCREMENTATION\n6,10,9,16,14,7,,6\n0.25,0.5,0.75,0.85,,,2.0\n"
# Where bodies touch: more rounds before a step is given up. A pin that bent a post was not followed
# back off it with the numbers above, however small the steps; with these it is, at the same tolerance.
PATIENT = "*CONTROLS,PARAMETERS=TIME INCREMENTATION\n10,14,9,20,20,7,,10\n0.25,0.5,0.75,0.85,,,2.0\n"
WIDER = "*CONTROLS,PARAMETERS=FIELD\n0.02,0.05\n"
TIMES = "SFTIMES"  # the *TIME POINTS of the results
OUTPUT = "TIME POINTS=" + TIMES


def static_step(times, large=True, inner="", wider=False, most=None, plastic=True, contact=False):
    """The one step of a static study that ends at times[-1] and keeps its results at `times`. inner:
    its loads, boundaries and printed output."""
    end = times[-1]
    kept = [t for t in times if t > 0]
    gaps = [b - a for a, b in zip([0.0] + kept, kept)]
    most = most or max(gaps)
    first = min(FIRST_SHARE * end, min(gaps), most)
    out = "*STEP%s,INC=%d\n*STATIC\n" % (",NLGEOM" if large else "", MOST_INCREMENTS)
    out += "%.13g,%.13g,%.13g,%.13g\n" % (first, end, SMALLEST * end, most)
    out += (WIDER if wider else CLOSER) + (PATIENT if wider or contact else GROWING) + inner
    return out + results_asked(plastic, contact)


def results_asked(plastic, contact):
    """The end of a step: what is written at the times of the results."""
    out = "*NODE FILE,%s\nU,RF\n*EL FILE,%s\nS,E%s\n" % (OUTPUT, OUTPUT, ",PEEQ" if plastic else "")
    if contact:
        out += "*CONTACT FILE,%s\nCDIS,CSTR\n" % OUTPUT
    return out + "*END STEP\n"


def progress(sta):
    """(time reached, increments done) from the solver's .sta file: the last increment that ended well
    (an attempt that did not is marked "U")."""
    time, count = 0.0, 0
    for line in (sta or "").splitlines():
        words = line.split()
        if len(words) < 7 or not words[0].isdigit() or not words[1].isdigit():
            continue
        if not words[2].isdigit():
            continue
        try:
            time, count = float(words[4]), count + 1
        except ValueError:
            continue
    return time, count


def gave_up(output):
    """Whether the solver stopped because it found no balance (not for a fault in its input)."""
    low = (output or "").lower()
    return any(word in low for word in ("increment size smaller", "too many cutbacks", "divergence"))  # no-tr


def flew_off(*tables):
    """Whether a part is thrown away by its load at the very start, from the solver's table of how well each
    attempt went (.cvg), one table per try: three attempts at the first moment of which what is left over grew
    past all measure. (A part that is free until it touches something: the solver would go on for many minutes,
    to the same end. All tries count together: with two solver threads each had only two such attempts, and the
    person waited minutes for a reason that said less, 2026-12-24.)"""
    lost = set()
    for number, line in ((k, line) for k, cvg in enumerate(tables) for line in (cvg or "").splitlines()):
        words = line.split()
        if len(words) < 7 or not words[0].isdigit():
            continue
        if words[:2] != ["1", "1"]:
            return False
        try:
            over = float(words[5])
        except ValueError:
            continue
        if not over < 1e12:  # (%; the hardest starts that still found a balance: 1e7)
            lost.add((number, words[2]))
    return len(lost) >= 3


def kept_moments(found, times, reached):
    """[(index into `found`, time)] of the solver's result sets that are results: those at the times
    asked for that it reached. (A solve that stops writes one more, of the attempt that failed.)
    found: the times of the sets as the file has them (rounded)."""
    out = []
    end = times[-1]
    for t in times:
        if t <= 0 or t > reached + 1e-6 * end:
            continue
        near = [k for k, value in enumerate(found) if abs(value - t) <= 1e-4 * end]
        if near:
            out.append((near[0], t))
    return out


# A solver can settle into a balance that is none: at a contact it squashed one element of a steel post
# to 1 % of its volume, where the elastic law pushes back with nothing, and went on from there
# (2026-12-23: 150 000 MPa in a post that was let go). That law holds down to 0.58 of a length
# (1 / sqrt 3); no solid here loses half its volume, and rubber none.
LEAST_VOLUME = 0.5


def within_curve(stress, limit):
    """Stresses (n, 6: XX YY ZZ and three shears) with no von Mises stress above `limit` (n; NaN: none).
    Inside its elements the solver keeps a material that yields on its curve; carried out to the nodes the
    numbers can overshoot it. There the part that changes the shape is made smaller, the mean stress
    stays."""
    import numpy as np

    out = np.array(stress, dtype=float)
    mean = out[:, :3].mean(axis=1, keepdims=True)
    normal, shear = out[:, :3] - mean, out[:, 3:]
    mises = np.sqrt(1.5 * (normal**2).sum(axis=1) + 3.0 * (shear**2).sum(axis=1))
    over = mises > limit  # (False where there is no limit)
    share = (limit[over] / mises[over])[:, None]
    out[over, :3] = mean[over] + normal[over] * share
    out[over, 3:] = shear[over] * share
    return out


def turned_by(before, after):
    """By how many degrees a cloud of points (n, 3) turned as a whole (Kabsch's best turn)."""
    import numpy as np

    a, b = before - before.mean(axis=0), after - after.mean(axis=0)
    u, _s, vt = np.linalg.svd(a.T @ b)
    flip = np.diag([1.0, 1.0, np.sign(np.linalg.det(u @ vt)) or 1.0])
    turn = u @ flip @ vt
    return math.degrees(math.acos(min(max((np.trace(turn) - 1.0) / 2.0, -1.0), 1.0)))


def volumes_left(xyz, moved, elements):
    """What is left of each tetrahedron's volume (its corners'), as a share of the start's: 1 when it
    only moved or turned, 0 or less turned inside out. xyz, moved: numpy (nodes, 3), the start and the
    movements; elements: numpy (elements, 4 or more), rows of xyz, corners first."""
    import numpy as np

    def six(points):
        c = points[elements[:, :4]]
        return np.einsum(
            "ei,ei->e", c[:, 1] - c[:, 0], np.cross(c[:, 2] - c[:, 0], c[:, 3] - c[:, 0])
        )

    before = six(xyz)
    out = np.ones(len(elements))
    good = np.abs(before) > 0.0
    out[good] = six(xyz + moved)[good] / before[good]
    return out


def reactions_over(text):
    """{node set: [(time, (fx, fy, fz))]} of the solver's printed totals, in the order of time."""
    out, head = {}, None
    for line in (text or "").splitlines():
        low = line.lower()
        if "total force" in low and "for set" in low:
            words = line.split()
            try:
                name = words[[w.lower() for w in words].index("set") + 1]
                head = (name.upper(), float(words[-1]))
            except (ValueError, IndexError):
                head = None
        elif head is not None and line.strip():
            try:
                values = tuple(float(w) for w in line.split()[:3])
            except ValueError:
                values = ()
            if len(values) == 3:
                out.setdefault(head[0], []).append((head[1], values))
            head = None
    return out


# -- what it means ---------------------------------------------------------------------------------
PERMANENT = 1e-6  # a plastic strain above this is one
LIMITS = {
    NONLINEAR: (
        tr("Nonlinear static: large movements, yielding and rubber are followed step by step, slowly enough "
        "that nothing swings. The material is the same in every direction, it does not tear or crack, "
        "and nothing creeps. Results are a guide, not a guarantee.")
    ),
    QUASI: (
        tr("A slow movement followed step by step: nothing swings, whatever the time is. The material does "
        "not tear or crack, and friction is the same at any speed. Results are a guide, not a guarantee.")
    ),
    EVENT: event.LIMITS,
}


def share_text(share):
    """0.4 as "40 %"."""
    return "%s %%" % fmt(100.0 * share, 3)


def moment_label(kind, row):
    """A moment as the lists name it: the share of the load in a Nonlinear Static Stress study
    ("40 % of the load"), the step in a Quasi-Static one ("Step 1.5"), the time in an Event one."""
    if row["seconds"] <= 0:
        return tr("Start")
    if kind == QUASI:
        return tr("Step {number}", number=fmt(row["seconds"], 3))
    if kind == NONLINEAR:
        share = row.get("share", row["seconds"])
        if row.get("falling"):
            return tr("Back to {share}", share=share_text(share)) if share else tr("Load off")
        return tr("{share} of the load", share=share_text(share))
    return event.time_text(row["seconds"])


CRUSHED = (
    tr("The results stop at %s: after it the solver squashed a piece of the mesh to less than half its "
    "volume, which no part does, so what it found from there on is left out. Make the mesh finer where "
    "the parts meet, or keep results at more moments.")
)
CRUSHED_AT_ONCE = (
    tr("The solver squashed a piece of the mesh to less than half its volume right at the start, which no "
    "part does: there is no result. Make the mesh finer where the parts meet.")
)


def strain_text(value):
    """A strain in percent: "0.32 %"."""
    return "%s %%" % fmt(100.0 * value, 3)


STOPPED_BY_HAND = tr("You stopped the solve at %s of the way. What it had solved by then is kept; the rest is missing.")


def stopped_sentence(kind, reached, end, yielding, contact):
    """What it means that the solver stopped before the end."""
    if kind in (NONLINEAR, QUASI):
        head = tr("It could be followed only up to {share} of the way.", share=share_text(reached / end))
    else:
        return event.STOPPED % (event.time_text(reached), event.time_text(end))
    if yielding:
        return tjoin(" ", [head, tr(
            "Often that is the moment the part gives way: more load than this only stretches it. Look at "
            "the last moment: where the permanent strain runs right through the part, it fails there."
        )])
    if contact:
        return tjoin(" ", [head, tr(
            "Often a body lost its contact there and nothing else holds it, or it snapped over: hold it "
            "in the directions it should not move, or move it a given way in place of pushing it."
        )])
    return tjoin(" ", [head, tr(
        "Often that is the moment the part snaps or buckles to another shape: push it there by a "
        "Prescribed Displacement in place of a force."
    )])


def past_yield(done):
    """Whether a stress goes past a yield strength though nothing yields: a body told to stay elastic."""
    if done.get("safety_basis") == "ultimate":
        return False  # (its factor is about breaking)
    factors = [r["safety"] for r in done.get("moments") or [] if r.get("safety") is not None]
    return bool(factors) and min(factors) < 0.99


def sentences(kind, done, length=None, stress=None):
    """What a solve found, in words. done: its summary ("moments": [{"seconds", "share", "falling",
    "displacement", "von_mises", "plastic"}], "yields_at", "reached", "end", ...). length, stress:
    functions that write a mm and an MPa in the design's units."""
    length = length or (lambda v: "%s mm" % fmt(v))
    stress = stress or (lambda v: "%s MPa" % fmt(v))
    rows = [r for r in done.get("moments") or [] if r["seconds"] > 0]
    out = []
    if not rows:
        return out
    end, reached = done.get("end", 1.0), done.get("reached", 1.0)
    if done.get("crushed"):
        out.append(CRUSHED % moment_label(kind, rows[-1]).lower())
    elif done.get("went_in"):
        out.append(meets.WENT_IN % (moment_label(kind, rows[-1]).lower(), *done["went_in"]))
    elif reached < end * (1 - 1e-6) and done.get("stopped"):
        out.append(STOPPED_BY_HAND % share_text(reached / end))
    elif reached < end * (1 - 1e-6):
        out.append(
            stopped_sentence(kind, reached, end, bool(done.get("yields_at")), bool(done.get("contact")))
        )
    if done.get("missed"):
        out.append(meets.missed_sentence(done["missed"], kind == EVENT))
        if kind == EVENT and reached < end * (1 - 1e-6) and done["missed"]["why"] == meets.NEVER:
            out.append(event.EMPTY_FLOOR)
    for t, label in done.get("strayed") or ():
        row = min(rows, key=lambda r: abs(r["seconds"] - t))
        out.append(meets.STRAYS % (moment_label(kind, row).lower(), label))
    far = max(rows, key=lambda r: r["displacement"])
    out.append(
        tr("It moves up to {distance} ({moment}).", distance=length(far["displacement"]), moment=moment_label(kind, far).lower())
    )
    last = rows[-1]
    plastic = max(r.get("plastic") or 0.0 for r in rows)
    beyond = past_yield(done)  # (also where no body can yield: all told to stay elastic, or the other one rigid)
    if done.get("can_yield") or beyond:
        if plastic > PERMANENT:
            first = next(r for r in rows if (r.get("plastic") or 0.0) > PERMANENT)
            out.append(
                tr("It yields: first seen at {moment}; at most {strain} of permanent strain.",
                   moment=moment_label(kind, first).lower(), strain=strain_text(plastic))
            )
        else:
            high = max(r["von_mises"] for r in rows)
            if beyond:
                out.append(
                    tr("The highest stress is {stress}: past the yield strength, in a body that was told to stay "
                    "elastic. A real one would stay bent.", stress=stress(high))
                )
            elif done.get("missed"):
                out.append(tr("The highest stress is {stress}.", stress=stress(high)))
            else:
                out.append(tr("Nothing yields: the highest stress is {stress}.", stress=stress(high)))
    if last.get("off") and reached >= end * (1 - 1e-6):
        if plastic > PERMANENT:
            out.append(tr("With the load off, {distance} of the movement stays.", distance=length(last["displacement"])))
        elif last["displacement"] > 0.01 * far["displacement"]:
            out.append(tr("With the load off it still sits {distance} away.", distance=length(last["displacement"])))
        else:
            out.append(tr("With the load off it goes back to where it was."))
    if kind == EVENT:
        out += event.sentences(done, length)
    return out


def short(kind, done, length=None):
    """(state, a few words) for the legend: red when the solve stopped early, amber when something
    yields, blue when nothing does. length: writes a mm in the design's units."""
    length = length or (lambda v: "%s mm" % fmt(v))
    rows = [r for r in done.get("moments") or [] if r["seconds"] > 0]
    if not rows:
        return "none", ""
    if done.get("reached", 1.0) < done.get("end", 1.0) * (1 - 1e-6):
        share = done["reached"] / done["end"]
        return "below", tr("Followed only to {share}", share=share_text(share))
    if done.get("missed"):  # (never "Nothing yields" in blue for a part that met nothing)
        return "meets", meets.missed_short(done["missed"], kind == EVENT)
    plastic = max(r.get("plastic") or 0.0 for r in rows)
    if plastic > PERMANENT:
        return "meets", tr("Yields: {strain} permanent strain", strain=strain_text(plastic))
    if past_yield(done):
        return "meets", tr("Past the yield strength")
    if done.get("strayed"):  # (never a calm "Nothing yields" above a force that is not to be trusted)
        return "meets", tr("A force jumps: look closer")
    if done.get("can_yield"):
        return "above", tr("Nothing yields")
    return "none", tr("Moves {distance}", distance=length(max(r["displacement"] for r in rows)))
