# SPDX-License-Identifier: LGPL-2.1-or-later
"""Event Simulation: the rules for short events in which speed and mass matter (a drop, an impact, a
sudden load), without FreeCAD and without Qt. How the time is cut up and which of CalculiX's two ways
follows it, the solver's step, the speeds bodies start with, the energies the solver tells, what they
say about the result, and the sentences.

The solver side is simulation_event.py; what moves, touches and is rigid: simulation_motion_core.py; how
a load comes on and what a material does: simulation_nonlinear_core.py. What CalculiX 2.23 does with
each card was measured first: docs/fission180/dev/research/calculix-dynamics.md.

Units: mm, N, MPa, tonnes, seconds; so mm/s for speeds, mm/s^2 for accelerations and mJ (N mm) for
energies."""

import math
import re

from . import simulation_core as core
from .i18n import tjoin, tr, trn

fmt = core.fmt

SHORTEST, LONGEST = 1e-6, 10.0  # s: an event's length
FASTEST = 1e6  # mm/s: 1 km/s; past this a part does not behave like a solid any more: refused
TOO_FAST = tr("%s goes at %s: Event Simulation follows parts up to %s. Faster ones do not behave like solids any more.")
SHARE_OF_SOUND = 0.1  # a part faster than this share of its own speed of sound: said


def speed_problem(title, speed):
    """What is wrong with a speed in mm/s ("" when nothing is)."""
    if not math.isfinite(float(speed)) or abs(float(speed)) > FASTEST:
        return TOO_FAST % (title, speed_text(float(speed)), speed_text(FASTEST))
    return ""


def reach(points, at, axis):
    """How far the furthest of `points` is from the line through `at` along `axis` (a unit vector)."""
    most = 0.0
    for p in points:
        off = [p[k] - at[k] for k in range(3)]
        along = sum(off[k] * axis[k] for k in range(3))
        most = max(most, sum(c * c for c in off) - along * along)
    return math.sqrt(most)


def duration_problem(seconds):
    """What is wrong with the length of an event ("" when nothing is)."""
    if not core._number_ok(seconds) or not SHORTEST <= float(seconds) <= LONGEST:
        return tr("Total Event Duration goes from {shortest} to {longest}.", 
            shortest=time_text(SHORTEST),
            longest=time_text(LONGEST),
        )
    return ""


# -- how the time is cut up ------------------------------------------------------------------------
# CalculiX has two ways to go through time.
#   implicit  finds the balance at each moment: few steps of any length, each of them dear
#   explicit  goes from moment to moment without solving anything: cheap steps, but a step may not be
#             longer than sound needs through the smallest element, so there are very many
# Both gave the textbook's numbers; which one is quicker depends on the mesh and on how long the event is.
IMPLICIT, EXPLICIT = "implicit", "explicit"
PER_CROSSING = 50  # implicit steps while sound goes through a part and back (2 L / c)
FEWEST_STEPS, MOST_STEPS = 50, 1000  # implicit steps of a whole event
LONG_STEPS = 300  # of one too long to follow the waves in it (200 and 500 gave the same way down to 0.1 %)
TURN = 0.1  # rad: the most a part may turn in one implicit step (0.6 % of its energy off at 0.1)
# Steps that add up to a result's time exactly miss it by a rounding error now and then: the solver then
# takes a step of no length and finds no balance. A little longer, the last one is cut to fit.
OFF_BEAT = 1.001
SHORTER = 4  # with contact the solver may cut a step into so many (more, and it creeps)
COARSE = 12  # fewer steps than this per crossing: the stress wave is smoothed out
STABLE = 0.18  # the solver's explicit step, as a share of (smallest height / speed of sound)
MOST_EXPLICIT = 5_000_000
# Seconds of one processor, measured on 10-node tetrahedra: an implicit pass and an explicit step
PASS_SECONDS, PASS_NODES, PASS_POWER = 0.19, 1700.0, 1.5
STEP_SECONDS = 9e-6  # per element
STEP_LEAST = 1.5e-3  # what a step costs however small the model
PASSES = 2.2  # implicit passes per step
HOUR = 3600.0
BEARABLE = 300.0  # s: waves are followed in a long event as long as that takes no longer than this
# Where parts meet without being pressed together the solver holds its steps at the shortest one it may take
# (1184 steps for 300). Steps of one fixed length do without that; the first try takes them ("even").


def wave_speed(youngs, density, poisson=0.0):
    """The speed of sound (mm/s) in a material: along a slender bar, and with a Poisson's ratio in the
    middle of a thick part. density: kg/m^3."""
    c = math.sqrt(float(youngs) / (float(density) * 1e-12))
    nu = min(max(float(poisson or 0.0), 0.0), 0.499)
    return c * math.sqrt((1.0 - nu) / ((1.0 + nu) * (1.0 - 2.0 * nu)))


def crossing(length, speed):
    """How long sound needs through a part `length` mm long and back: 2 L / c."""
    return 2.0 * length / speed


def least_height(corners):
    """The smallest height of tetrahedra. corners: an array (elements, 4, 3)."""
    import numpy as np

    c = np.asarray(corners, float)
    volume = np.abs(np.einsum("ij,ij->i", np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]), c[:, 3] - c[:, 0]))
    areas = [
        np.linalg.norm(np.cross(c[:, b] - c[:, a], c[:, d] - c[:, a]), axis=1)
        for a, b, d in ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3))
    ]
    return float((volume / np.max(areas, axis=0)).min())


def plan(
    duration, intervals, parts, elements, nodes, touches, calm=False, spin=0.0, way=None, driven=False, real=None
):
    """How an event is followed: {"way", "step" (s, the longest), "least", "first", "steps", "seconds"
    (a guess, one processor), "per_crossing" (None: nothing sends a wave), "coarse"}.

    parts: [(length mm, speed of sound along it, smallest element height mm, speed of sound in the
    middle)] of the bodies that bend; touches: whether bodies can meet; calm: nothing pushes or stops any
    part of a body more than the rest (a throw); spin: the fastest turning (rad/s); way: chosen by the
    person, else the quicker one; driven: something is moved on a given way. (Where that meets another
    body the explicit way is taken: the implicit one leaves the work of a given movement out of its
    energies, takes that for a mistake at the first touch, and makes its steps smaller without end.)
    real: the step the solver takes the explicit way, once it is known (PROBE)."""
    duration = float(duration)
    back = min([crossing(length, c) for length, c, _h, _cd in parts] or [duration])
    fewest = max(FEWEST_STEPS, int(intervals))
    step = duration / fewest
    if not calm:
        step = min(step, back / PER_CROSSING)
    if spin:
        step = min(step, TURN / abs(spin))
    count = int(math.ceil(duration / step - 1e-9))
    wanted = count
    if count > MOST_STEPS:
        count = max(LONG_STEPS, int(intervals))
    step = duration / count
    passes = count * PASSES
    slow = passes * PASS_SECONDS * (max(nodes, 100) / PASS_NODES) ** PASS_POWER
    small = min([h / cd for _l, _c, h, cd in parts] or [duration / FEWEST_STEPS / STABLE]) * STABLE
    small = real or small
    many = int(math.ceil(duration / small))
    quick = many * (STEP_LEAST + STEP_SECONDS * elements)
    if way not in (IMPLICIT, EXPLICIT):
        # (one that would have to skip over the waves loses to one that can follow them, if that is
        # not much dearer)
        slack = 3.0 if wanted > count and quick < BEARABLE else 1.0
        quicker = quick < slack * slow or (driven and touches)
        way = EXPLICIT if quicker and many <= MOST_EXPLICIT and not calm else IMPLICIT
    if way == EXPLICIT:
        return {
            "way": EXPLICIT,
            "step": small,
            "least": 0.0,
            "first": small,
            "steps": many,
            "seconds": quick,
            "per_crossing": None if calm else back / small,
            "coarse": False,
        }
    per = back / step
    return {
        "way": IMPLICIT,
        "even": bool(touches),
        "step": step,
        "least": step / SHORTER,
        "first": step,
        "steps": count,
        "seconds": slow,
        "per_crossing": None if calm else per,
        "coarse": bool(not calm and per < COARSE),
    }


# How long the solver's explicit steps are is seen only when it runs (a stiff contact made them five times
# as short as the mesh alone would have), and it writes every so many steps: so a few steps come first.
PROBE, PROBE_WRITES = 40, 10


def real_step(times):
    """The solver's explicit step, from the times of what a probe wrote (None: not told)."""
    if len(times) < 2 or times[-1] <= times[0]:
        return None
    return (times[-1] - times[0]) / (len(times) - 1) / PROBE_WRITES


# The stiffness along the faces before they slide, as a share of the one across. The implicit way needs a soft
# one: with 0.1 the friction of a block that comes to rest turns round within one step, and there is no
# balance. The explicit way needs a hard one: its nodes chatter, and every touch winds the spring up again.
# With 0.01 a touch of a dozen steps ended before the friction was all there (a block went 23 % too far); with
# 0.1 it still was 3 to 6 % too far with a friction of 0.6 (docs: calculix-dynamics.md has the grid).
STICK = {IMPLICIT: 0.01, EXPLICIT: 1.0}


def sticking(lines, way):
    """The contact cards with the sticking stiffness of a way of solving."""
    out, across = [], 0.0
    for before, line in zip([""] + list(lines), lines):
        if before.startswith("*SURFACE BEHAVIOR"):
            across = float(line.split(",")[0])
        if before == "*FRICTION":
            line = "%s,%.6g" % (line.split(",")[0], STICK[way] * across)
        out.append(line)
    return out


def worth_it(explicit, stopped):
    """Whether the explicit way comes next after an implicit try that stopped. It has no balance to miss;
    shorter implicit steps mostly stop at the same touch again (a block that slides: four tries, 15 minutes),
    so they come first only where the explicit way would take far longer than they do."""
    return explicit["steps"] <= MOST_EXPLICIT and explicit["seconds"] <= max(HOUR, 20 * stopped["seconds"])


def shorter(made, tried):
    """The plan of another try when the solver stopped: steps it may cut itself after steps of one length;
    then implicit steps a quarter as long; then the explicit way, which has no balance to miss. None: nothing
    left. tried: how many there were."""
    if made["way"] == EXPLICIT:
        return None
    if made.get("even"):  # (it may come to four times as many steps)
        return dict(made, even=False, seconds=made["seconds"] * SHORTER)
    if tried <= 2:
        out = dict(made, first=made["first"] / 4, step=made["step"] / 4, least=made["least"] / 4)
        out["steps"] = made["steps"] * 4
        out["seconds"] = made["seconds"] * 4
        return out
    return None


# -- the solver's cards ----------------------------------------------------------------------------
def start_speeds(rows, points):
    """{node: (vx, vy, vz)} at the start. rows: [("linear", (vx, vy, vz), nodes)] and ("angular", (rad/s,
    axis as a unit vector, a point on it), nodes)]; points: {node: (x, y, z)}. Two on one body add up."""
    out = {}
    for kind, value, nodes in rows:
        for node in nodes:
            v = out.setdefault(node, [0.0, 0.0, 0.0])
            if kind == "linear":
                add = value
            else:
                speed, a, p = value
                r = [points[node][k] - p[k] for k in range(3)]
                add = (
                    speed * (a[1] * r[2] - a[2] * r[1]),
                    speed * (a[2] * r[0] - a[0] * r[2]),
                    speed * (a[0] * r[1] - a[1] * r[0]),
                )
            for k in range(3):
                v[k] += float(add[k])
    return {n: tuple(v) for n, v in out.items()}


def speed_cards(speeds):
    """*INITIAL CONDITIONS of {node: (vx, vy, vz)}: they go before the step."""
    rows = [
        "%d,%d,%.13g" % (node, k + 1, v[k])
        for node, v in sorted(speeds.items())
        for k in range(3)
        if v[k]
    ]
    return ["*INITIAL CONDITIONS,TYPE=VELOCITY"] + rows if rows else []


def damping_cards(on, alpha, beta, way):
    """(the material's lines, a sentence or ""): Rayleigh damping, alpha x mass + beta x stiffness.
    CalculiX's explicit way takes the mass's share only."""
    if not on or not (alpha or beta):
        return "", ""
    said = ""
    if way == EXPLICIT and beta:
        beta, said = 0.0, NO_BETA
    return ("*DAMPING,ALPHA=%.13g,BETA=%.13g\n" % (alpha, beta) if alpha or beta else ""), said


NO_BETA = (
    tr("Damping with the stiffness (Beta) is left out here: with it, the solver could not follow this event "
    "in the small time steps it needs. Alpha is used.")
)


def rounded(made, moments):
    """A plan of even steps with a whole number of them between two of `moments` results."""
    if not made.get("even"):
        return made
    steps = int(math.ceil(made["steps"] / float(moments))) * int(moments)
    step = made["step"] * made["steps"] / steps
    return dict(made, steps=steps, step=step, first=step, seconds=made["seconds"] * steps / made["steps"])


def dynamic_step(made, duration, inner, results, plastic=True, contact=False, most=100_000_000):
    """The step of an event. made: plan()'s; inner: its loads, boundaries and printed output; results:
    the parameter that says when the results are written ("TIME POINTS=..." or "FREQUENCY=..."); most: so
    many steps, then the solver stops (a probe)."""
    out = "*STEP,NLGEOM,INC=%d\n" % most
    if made["way"] == EXPLICIT:
        out += "*DYNAMIC,EXPLICIT\n%.13g,%.13g\n" % (made["step"], duration)
    elif made.get("even"):  # (a hair short: the last step is cut to fit, instead of one of no length after it)
        out += "*DYNAMIC,DIRECT\n%.13g,%.13g\n" % (made["step"], duration * (1 - 1e-7))
    else:
        first, least, step = (OFF_BEAT * made[k] for k in ("first", "least", "step"))
        out += "*DYNAMIC\n%.13g,%.13g,%.13g,%.13g\n" % (first, duration, least, step)
    out += inner
    out += "*NODE FILE,%s\nU,V,RF\n*EL FILE,%s\nS,E%s\n" % (results, results, ",PEEQ" if plastic else "")
    if contact:
        out += "*CONTACT FILE,%s\nCDIS,CSTR\n" % results
    return out + "*END STEP\n"


# -- Drop Test -------------------------------------------------------------------------------------
HIGHEST_DROP = 1e6  # mm: a kilometre (the air is not worked out)
DROP_NOTHING = tr("Drop Test needs a body that falls besides the floor.")
RUBBER = (
    0.47  # Poisson's ratio: from there on a softer part takes far longer (sound runs faster in it)
)
RUBBER_LONG = (
    tr("%s hardly gives in volume (rubber): the solver needs very many small steps for it, and this event can take "
    "hours. A shorter Total Event Duration and a coarser mesh make it quicker. Take its forces as a rough guide "
    "only.")
)
# Parts that cannot meet in the time given: said before the solve, not found out after it.
EMPTY_FLOOR = (
    tr("Simplest: Drop Test with no floor chosen. Fission 180 then puts one right under the part, and the speed of "
    "the fall is already in it.")
)
NEVER_THERE = tjoin(" ", [
    tr("%s never comes to %s: it goes past or away. Move it over there, or turn the speed round."), EMPTY_FLOOR
])
TOO_LATE = tjoin(" ", [
    tr("%s comes to %s only after %s, and the event ends at %s: nothing would be hit."), EMPTY_FLOOR
])
# A long flight before the hit: the solver's steps are a share of the whole event then, and a part that goes
# millimetres in each of them is deep in the floor in the first one that meets it (a fall of 1 m over 1 s:
# 15 mm per step; the solver stopped right there).
FLIES_LONG = tjoin(" ", [
    tr("%s is on its way for %s before it hits %s. That makes the solver's time steps so long that it can get lost "
       "right at the hit."),
    EMPTY_FLOOR,
])
DEEP_STEP = 0.1  # of the part's smallest size: more than that in one step


def flies_long(before, end, speed, size):
    """Whether a flight of `before` s before the hit spoils an event of `end` s. speed: mm/s at the hit;
    size: the smallest of the part's three sizes, mm."""
    return speed * end / LONG_STEPS > DEEP_STEP * size and speed * before > size


PERHAPS = tr("(It turns on the way, so this is not certain.)")
GAP_SHARE = 0.02  # of the event is the last bit of the fall
ROUND_ABOUT = 0.25  # of what falls: how far the floor reaches past it on each side
PLATE = 0.1  # its thickness, as a share of its longer side


def drop_problem(height):
    """What is wrong with the height of a drop ("" when nothing is)."""
    if not core._number_ok(height) or float(height) <= 0:
        return tr("Drop Test needs a height above 0.")
    if float(height) > HIGHEST_DROP:
        return tr("Drop Test goes up to 1 km: the air, which slows a longer fall, is not worked out.")
    return ""


def floor_under(boxes, way):
    """((x, y, z), (length, width, thickness)) of the plate under what falls. boxes: [(x0, y0, z0, x1, y1,
    z1)] with Z up; way: how far the bodies would go in the whole event (mm)."""
    low = [min(b[k] for b in boxes) for k in range(3)]
    high = [max(b[k + 3] for b in boxes) for k in range(3)]
    reach = max(high[k] - low[k] for k in range(2))
    room = ROUND_ABOUT * reach
    length, width = (high[k] - low[k] + 2 * room for k in range(2))
    thick = PLATE * max(length, width)
    return (low[0] - room, low[1] - room, low[2] - GAP_SHARE * way - thick), (length, width, thick)


# -- the energies ----------------------------------------------------------------------------------
_ENERGY = {
    "initial energy (at start of step)": "start",
    "external work": "work",
    "work performed by the damping forces": "damping",
    "internal energy": "internal",
    "kinetic energy": "kinetic",
    "elastic contact energy": "contact",
    "energy lost due to friction": "friction",
}
_TIME = re.compile(r"^\s*actual total time=\s*(\S+)")
_VALUE = re.compile(r"^\s*([a-z][a-z ()]*[a-z)])\s*=\s*(\S+)\s*$")


def energies(output):
    """[{"seconds", "start", "work", "damping", "internal", "kinetic", "contact", "friction"}] (mJ) from
    what the solver says while it runs: one row per increment that ended well, in the order of time."""
    rows, time, row = [], None, None
    for line in (output or "").splitlines():
        found = _TIME.match(line)
        if found:
            time, row = _number(found.group(1)), None
            continue
        found = _VALUE.match(line)
        key = _ENERGY.get(found.group(1)) if found else None
        if key is None or time is None:
            continue
        if key == "start":
            row = {"seconds": time}
        if row is None:
            continue
        row[key] = _number(found.group(2))
        if key == "friction" and all(v is not None for v in row.values()):
            while rows and rows[-1]["seconds"] >= time:  # (a step tried again)
                rows.pop()
            rows.append(row)
            row = None
    return _joined(rows)


def _joined(rows):
    """energies() over the solver's steps (windows()) as over one. In each it counts the work, the damping and
    the friction from nothing again, and its internal energy starts with what the parts held elastically added
    once more: what it says there is at the start, less the movement (measured with 2.23: steps that began in
    the middle of a hit, elastic and yielding)."""
    out, last = [], None
    shift = dict.fromkeys(("work", "damping", "friction", "internal"), 0.0)
    for row in rows:
        if last is not None and row["start"] != last["start"]:
            for key in ("work", "damping", "friction"):
                shift[key] += last[key]
            held = last["internal"] + shift["internal"]
            shift["internal"] = held - (row["start"] - last["kinetic"])
        last = row
        out.append(dict(row, start=rows[0]["start"], **{k: row[k] + v for k, v in shift.items()}))
    return out


def _number(text):
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def drift(rows):
    """[share] of the energy that came from nowhere (+) or was lost to the arithmetic (-), at each row
    of energies(): what is there and what friction and damping took, less what was there at the start
    and what the loads put in. A share of the most energy there is in the whole event (of the little there
    is in the first steps of a load, a few mJ would be a large share and mean nothing)."""
    off, most = [], 0.0
    for r in rows:
        there = r["internal"] + r["kinetic"] + r["contact"]
        most = max(most, abs(r["start"]), abs(there), abs(r["work"]))
        off.append(there + abs(r["friction"]) + abs(r.get("damping") or 0.0) - r["start"] - r["work"])
    return [v / most if most > 0 else 0.0 for v in off]


# The explicit way moves a part as if its mass sat in the nodes of its elements; the solver's sum of the
# energies spreads it evenly instead, and then swings by some per cent although nothing takes any. With the
# mass where the explicit way has it the sum stays the same (docs: calculix-dynamics.md).
NODE_SHARES = {10: [1 / 36.0] * 4 + [4 / 27.0] * 6, 4: [0.25] * 4}


def node_masses(points, elements, density):
    """The mass (t) the explicit way gives each node: array like `points`. elements: rows of indices into
    points (4 or 10 per tetrahedron); density: t/mm^3, one or one per element."""
    import numpy as np

    points, elements = np.asarray(points, float), np.asarray(elements, int)
    x = points[elements]
    a = 0.1381966011250105
    if elements.shape[1] == 10:  # (sides may be curved: four points inside)
        volume = 0.0
        for k in range(4):
            place = [1 - 3 * a if j == k else a for j in range(4)]
            volume = volume + _stretch(x, place) / 24.0
    else:
        volume = np.abs(np.linalg.det(x[:, 1:] - x[:, :1])) / 6.0
    mass = volume * np.asarray(density, float)
    out = np.zeros(len(points))
    np.add.at(out, elements.ravel(), np.outer(mass, NODE_SHARES[elements.shape[1]]).ravel())
    return out


def _stretch(x, place):
    """How much larger than the unit one each 10-node tetrahedron is at a place (four shares)."""
    import numpy as np

    slopes = np.zeros((10, 4))
    for i in range(4):
        slopes[i, i] = 4 * place[i] - 1
    for k, (i, j) in enumerate(((0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3)), 4):
        slopes[k, i], slopes[k, j] = 4 * place[j], 4 * place[i]
    slopes = slopes[:, 1:] - slopes[:, :1]
    return np.abs(np.linalg.det(np.einsum("eni,nj->eij", x, slopes)))


def lumped(rows, kinetic, start, near):
    """The energies() of an explicit run with the right kinetic energy: rows at the moments it is known
    for. kinetic: [(time, mJ)]; start: mJ at the start; near: how far apart (s) two times may be."""
    out = []
    for time, value in sorted(kinetic):
        row = min(rows, key=lambda r: abs(r["seconds"] - time), default=None)
        if row is not None and abs(row["seconds"] - time) <= near:
            out.append(dict(row, kinetic=value, start=start))
    return out


def losing(rows):
    """(share that came or went, time it was worst) over a whole event. While parts press on each other the
    explicit way counts too little energy in the contact, and has all of it again when they let go (a sheet
    dropped flat: 8.3 % short in the middle of the hit, 0.4 % after it). What comes back is no loss, so a
    moment at which they press counts only when they do not let go after it."""
    shares = drift(rows)
    if not shares:
        return 0.0, 0.0
    most = max(max(abs(r["start"]), r["kinetic"]) for r in rows)
    free = [k for k, r in enumerate(rows) if abs(r["contact"]) <= 1e-6 * most]
    own = [k for k in range(len(rows)) if not free or k in free or k > free[-1]]
    k = max(own, key=lambda i: abs(shares[i]))
    return shares[k], rows[k]["seconds"]


def thinned(rows, most=200):
    """At most `most` rows, evenly, with the first and the last."""
    if len(rows) <= most:
        return list(rows)
    return [rows[int(round(k * (len(rows) - 1) / (most - 1)))] for k in range(most)]


# -- the results over time -------------------------------------------------------------------------
SET_BYTES = 520  # of the solver's result file per node and moment
MOST_BYTES = 600e6  # of the whole file
FINER = 5  # so many moments between two results, for the curves (forces, accelerations)


def finer(count, nodes):
    """How many times as many moments the solver writes as results are kept: the force of an impact is
    looked for in all of them. A big mesh gets fewer (its file grows with each)."""
    room = MOST_BYTES / (SET_BYTES * max(nodes, 1) * max(count, 1))
    return max(1, min(FINER, int(room)))


# The solver writes forces and results together, every so many steps, and a flat hit is over when sound has
# been through the part and back: 0.4 us for a sheet of 1 mm, of which one moment in every us sees nothing.
# So the explicit way writes often while the first hit lasts. The rest stays as it is: a long part can touch
# for ten times the shortest hit.
IN_HIT = 10  # moments in the shortest hit
LASTS = 3  # shortest hits: written often for so long (what the parts give where they touch makes it longer)
HARDLY = 4  # moments at more than half of the highest force: with fewer it may have been higher in between


def shortest_hit(volume, area, least, speed):
    """How long the shortest hit of a part can last (s): sound through its thickness and back. volume, area:
    of its shape (2 V / A is the thickness of a sheet or a wall); least: the smallest of its three sizes."""
    return crossing(min(2.0 * volume / area, least), speed)


def windows(end, many, least, step, hit, first):
    """[(length s, every so many steps)] of the solver's steps over an event of `end` s, when `many` moments
    are written. least: so many results are shown; step: the solver's; hit: how long the shortest hit
    lasts; first: when it comes (None: not known, then evenly)."""
    seldom = max(1, int(round(end / step / many)))
    even = [(end, seldom)]
    each = hit / (IN_HIT if many > least else IN_HIT // 2)  # (a big mesh, whose file grows with each)
    if not hit or first is None or end / many <= each:
        return even
    often = max(1, int(each / step))
    start = max(first * 0.98 - 2 * each, 0.0)
    if start < 10 * step:
        start = 0.0
    dense = max(many // 2, int(math.ceil((first + LASTS * hit - start) / (often * step))))
    stop = min(start + dense * often * step, end)
    if end - stop < 10 * step:
        stop = end
    if start >= end or stop - start > 0.9 * end:
        return [(end, often)] if start < end else even
    out = [(start, seldom)] if start else []
    out.append((stop - start, often))
    return out + ([(end - stop, seldom)] if stop < end else [])


def caught(rows):
    """At how many moments the force was more than half of the highest. rows: [(time, (fx, fy, fz))]."""
    sizes = [math.sqrt(sum(float(c) ** 2 for c in f)) for _t, f in rows]
    top = max(sizes or [0.0])
    return sum(1 for f in sizes if f > 0.5 * top) if top else 0


def in_hit(rows, count=6):
    """Up to `count` times (s) during the first hit, the one with the highest force among them."""
    sizes = [(t, math.sqrt(sum(float(c) ** 2 for c in f))) for t, f in rows]
    top = max([f for _t, f in sizes] or [0.0])
    if not top:
        return []
    since = next(k for k, (_t, f) in enumerate(sizes) if f > 0.05 * top)
    till = next((k for k in range(since, len(sizes)) if sizes[k][1] <= 0.05 * top), len(sizes))
    own = [t for t, _f in sizes[since:till]]
    picked = {own[int(round(k * (len(own) - 1) / max(count - 2, 1)))] for k in range(count - 1)}
    return sorted(picked | {max(sizes, key=lambda p: p[1])[0]})


HARDLY_CAUGHT = (
    tr("The hit on %s was over too quickly for the moments this event keeps: the highest force and the highest "
    "stress can be far higher than the ones found. A shorter Total Event Duration shows them.")
)
MAY_MISS = (
    tr("The hardest hit of these parts can be over in %s, and this event keeps a moment every %s: its force can be "
    "missed. A Total Event Duration of about %s shows it.")
)


def may_miss(hit, end, many):
    """The sentence before the solve when a hit that comes at a time that is not known can fall between two
    moments ("" when not)."""
    if not hit or end / many <= hit / HARDLY:
        return ""
    fits = float("%.1g" % (many * hit / HARDLY))
    return MAY_MISS % (time_text(hit), time_text(end / many), time_text(max(fits, SHORTEST)))


def balanced(stamp, reached):
    """Whether what the solver wrote at a time is a result: it writes the attempt that found no balance too,
    one step after the last good one. (Its files round the times, to less than 0.01 %.)"""
    return stamp <= reached * (1 + 1e-4)


def nearest(stamps, times, end, reached=None):
    """[(index into `stamps`, its own time)] of the solver's moments nearest to `times` (it writes where
    its steps end, not where it was asked); each once. reached: how far the solver came. What it wrote after
    that is the attempt that found no balance, and a time it did not come to has no result."""
    out, used = [], set()
    known = [i for i, stamp in enumerate(stamps) if balanced(stamp, end if reached is None else reached)]
    apart = max([b - a for a, b in zip(times, times[1:])] or [end])
    for t in times:
        if t <= 0 or not known:
            continue
        k = min(known, key=lambda i: abs(stamps[i] - t))
        if k not in used and abs(stamps[k] - t) <= 0.5 * apart:
            used.add(k)
            out.append((k, stamps[k]))
    return sorted(out)


def acceleration(times, velocities, k):
    """The acceleration at moment k: the change of the speed from the moment before to the one after
    (at an end: to its neighbour). velocities: {moment: array}."""
    a, b = k - 1 if k - 1 in velocities else k, k + 1 if k + 1 in velocities else k
    if a == b or times[b] <= times[a]:
        return 0.0 * velocities[k]
    return (velocities[b] - velocities[a]) / (times[b] - times[a])


def peak(rows):
    """(size, time) of the largest force in [(time, (fx, fy, fz))]."""
    best = (0.0, 0.0)
    for t, f in rows:
        size = math.sqrt(sum(c * c for c in f))
        if size > best[0]:
            best = (size, t)
    return best


TOUCHES = 0.01  # of the highest force: with less, the parts have let go


def hit(rows):
    """{"from", "to", "touching", "times", "ended"} (s) of a hit, from the force on what was hit [(time,
    fx, fy, fz)]: when the first touch is, when the last one ends, how long they touch in all, in how
    many goes, and whether they had parted when the event ended. None: nothing was hit."""
    points = [(float(r[0]), math.sqrt(sum(float(c) ** 2 for c in r[1:4]))) for r in rows]
    level = TOUCHES * max([f for _t, f in points] or [0.0])
    if level <= 0:
        return None
    spans, since = [], points[0][0] if points[0][1] > level else None
    for (t0, f0), (t1, f1) in zip(points, points[1:]):
        if (f0 > level) == (f1 > level):
            continue
        at = t0 + (t1 - t0) * (level - f0) / (f1 - f0)
        if f1 > level:
            since = at
        else:
            spans.append((since, at))
            since = None
    if since is not None:
        spans.append((since, points[-1][0]))
    return {
        "from": spans[0][0],
        "to": spans[-1][1],
        "touching": sum(b - a for a, b in spans),
        "times": len(spans),
        "ended": since is None,
    }


BENT = 1e-3  # of the energy of the movement: a part in free flight never holds that much


def bent(rows):
    """Whether parts nothing pushes on were bent on the way: then they hit something. rows: energies()."""
    if not rows:
        return False
    return max(r["internal"] for r in rows) > BENT * max(r["kinetic"] for r in rows)


# -- the sentences ---------------------------------------------------------------------------------
def time_text(seconds):
    """ "0.4 ms", "38.7 µs", "0.25 s": an event's times are short."""
    s = float(seconds)
    if s <= 0:
        return "0 s"
    if s < 0.9995e-3:
        return "%s µs" % fmt(s * 1e6, 3)
    if s < 0.09995:
        return "%s ms" % fmt(s * 1e3, 3)
    return "%s s" % fmt(s, 3)


def speed_text(value):
    """A speed in mm/s, from 1 m/s on in m/s."""
    return "%s m/s" % fmt(value / 1000.0, 3) if abs(value) >= 1000 else "%s mm/s" % fmt(value, 3)


LIMITS = (
    tr("A short event followed moment by moment, with every part's mass and speed. The material is the same "
    "in every direction, does not tear or crack, and is not stronger when it is hit fast (real metals and "
    "plastics are). The acceleration of a single place jumps about in a hit, the more so on a coarse mesh: "
    "go by the force. Results are a guide, not a guarantee.")
)
DRIFT_SAID, DRIFT_BAD = 0.03, 0.10
COARSE_SAID = (
    tr("The event is long for parts this small: the time steps are longer than sound needs to cross them, so "
    "movements and forces are followed but the first sharp stress peak of a hit is smoothed out. A shorter "
    "Total Event Duration shows it.")
)
FAST_SAID = (
    tr("%s starts at more than a tenth of the speed of sound in it: real materials break or heat up then, "
    "which is not worked out here.")
)
NOTHING_HAPPENS = (
    tr("Nothing happens in this event: give a body an Initial Linear or Angular Velocity, a load or a "
    "movement, or switch Gravity on.")
)
STILL_TOUCHES = (
    tr("%s is still pushed on when the event ends (first at %s): how long the hit lasts is not known, and the "
    "highest force may come later. A longer Total Event Duration shows it.")
)
NO_START = tr("The solver could not follow even the start of this event, so there is no result.")
IN_EACH_OTHER = (
    tr("%s and %s are inside each other at the start: that throws them apart harder than any hit. Move them apart until "
    "they only touch, or a little further.")
)
TOO_MUCH = tr("Try a tenth of the speed or the load, or a finer mesh where the parts meet.")


def no_start(overlapping=()):
    """What is said when there is not one moment of results. overlapping: [(label, label)]."""
    return tjoin(" ", [NO_START, IN_EACH_OTHER % tuple(overlapping[0]) if overlapping else TOO_MUCH])


STOPPED = tr("The solver came only to %s of %s; what it found up to there is kept.")


def rubbing(rows):
    """Whether parts rub in energies() so much that the heat is missed: the solver counts only a part of it
    (6.6 mJ where a sliding block had lost 25.7)."""
    most = max([max(abs(r["start"]), abs(r["work"]), r["kinetic"]) for r in rows] or [0.0])
    return bool(rows) and max(abs(r["friction"]) for r in rows) > 0.002 * most > 0


def energy_sentence(share, at, rubs=False):
    """What the energy check says ("" when it is fine). rubs: rubbing()'s."""
    if abs(share) < DRIFT_SAID:
        return ""
    what = {"percent": fmt(100.0 * abs(share), 2), "time": time_text(at)}
    if share < 0 and rubs:
        return (
            tr("{percent} % of the energy is not accounted for by {time}: parts rub on each other, and the solver counts only a part of the "
            "heat of friction. How much was lost in the arithmetic cannot be told; a solve with friction 0 "
            "shows it.", **what)
        )
    if share > 0:
        text = tr("{percent} % of the energy came from nowhere by {time}: the time steps are too long there.", **what)
    else:
        text = tr("{percent} % of the energy got lost in the arithmetic by {time}.", **what)
    if abs(share) >= DRIFT_BAD:
        return tjoin(" ", [text, tr("Do not trust this result: use a finer mesh.")])
    return tjoin(" ", [text, tr("Speeds after a hit are off by about half of that share.")])


# Elements across the spot where a round face touches. (A steel ball on a floor: with 5 its highest force was
# 0.3 % off Hertz's formula, with a coarse mesh 9 %.)
ACROSS = 3.0


def spot(points, size):
    """(how wide the spot is that carries, mm; elements across it): points: the nodes that press, (n, 3);
    size: mm, the elements there. A long narrow one (a roller) counts across its narrow side."""
    import numpy as np

    points = np.asarray(points, float)
    narrow = 0.0
    if len(points) > 2:
        off = points - points.mean(axis=0)
        ways = np.linalg.svd(off, full_matrices=False)[2]
        narrow = float(np.ptp(off @ ways[1]))
    width = narrow + 0.5 * size  # (it ends somewhere between two nodes)
    return width, width / size


def finer_spot(width, size):
    """The element size (mm) that puts ACROSS elements over the spot. Seen with too few of them it looks
    wider than it is: at the most half the size there is now."""
    return min(width / ACROSS, 0.5 * size)


def spot_sentence(found, length):
    """found: {"bodies", "across", "size" (mm to use)}; "" where there are enough elements."""
    if not found or found["across"] >= ACROSS or length is None:
        return ""
    return (
        trn("{bodies} touch on a spot only about {n} element wide: the highest force can be a tenth off. For a better "
            "one put a Local Mesh Control of about {size} on the round face there.",
            "{bodies} touch on a spot only about {n} elements wide: the highest force can be a tenth off. For a better "
            "one put a Local Mesh Control of about {size} on the round face there.",
            1 if found["across"] < 1.5 else 2,
            bodies=found["bodies"],
            size=length(found["size"]))
    )


# From this friction on, the explicit way's own error is told. (Blocks sliding to rest, off v2 / (2 mu g): at
# most 0.5 % at 0.3; at 0.6 their way up to 3.0 % too long, the drag up to 3.7 % too low.)
ROUGH = 0.5
# Above this it is told before the solve too. (At 1.0: the way 4.2 and 7.6 % too long, the drag 3.9 and 9.5 %
# too low, on two meshes.)
TOO_ROUGH = 0.6
TOO_ROUGH_SAID = (
    tr("%s have a friction of %s. Above 0.6, friction can come out too weak in this study when parts slide: in tests "
    "at 1 its force was up to 10 %% too low, and the way until the parts stop up to 8 %% too long.")
)


def slid(rows, friction):
    """Whether two bodies slid on each other. rows: for each moment [(pressure, shear, shear)] of the nodes that
    press; sliding: together they carry most of what friction can hold."""
    for row in rows:
        press = sum(p for p, _a, _b in row)
        if press > 0 and sum(math.hypot(a, b) for _p, a, b in row) > 0.8 * friction * press:
            return True
    return False


def rough_sentence(found):
    """found: {"bodies", "friction"} of the roughest contact that slid the explicit way; "" for none."""
    if not found or found["friction"] < ROUGH:
        return ""
    at, force, way = (0.6, 4, 3) if found["friction"] <= TOO_ROUGH else (1, 10, 8)
    return (
        tr("{bodies} slid on each other with a friction of {friction}. With that much, this way of solving makes the friction "
        "too weak: in tests at {tested} its force came out up to about {force} % too low, and the way until the parts "
        "stop up to about {way} % too long.", 
           bodies=found["bodies"], friction=fmt(found["friction"], 3), tested=fmt(at, 2), force=force, way=way)
    )


def sentences(done, length=None):
    """What an event's solve found besides what every stepped study says. done: its summary ("peak"
    {"label", "force", "seconds"}, "energy" {"drift", "at"}, "coarse")."""
    out = []
    top = done.get("peak")
    if top and top["force"] > 0:
        out.append(
            tr("The highest force on {body} is {force} N, at {time}.",
               body=top["label"], force=fmt(top["force"], 4), time=time_text(top["seconds"]))
        )
    short = done.get("reached", 1.0) < done.get("end", 1.0) * (1 - 1e-6)
    short = short or done.get("crushed") or done.get("went_in")
    for label, found in (done.get("hits") or {}).items():
        if not found["ended"] and not short:  # (cut short: a longer event would not get further)
            out.append(STILL_TOUCHES % (label, time_text(found["from"])))
    if done.get("hardly") and not done.get("coarse"):
        out.append(HARDLY_CAUGHT % done["hardly"])
    energy = done.get("energy") or {}
    said = energy_sentence(energy.get("drift", 0.0), energy.get("at", 0.0), energy.get("rubs"))
    if said:
        out.append(said)
    for said in (spot_sentence(done.get("spot"), length), rough_sentence(done.get("rough"))):
        if said:
            out.append(said)
    if done.get("coarse"):
        out.append(COARSE_SAID)
    return out


PACE_SHARE, PACE_SECONDS = 0.02, 20.0  # from there on how long it takes is measured, not guessed


RUBBER_STEP = 17.0  # x STEP_SECONDS, of an element of rubber (measured: 0.22 s per step for 1300 elements)


def step_cost(spent, rubber=0):
    """Seconds an explicit step takes: what one took in the probe that took `spent` s (its start and end
    left out), and no less than `rubber` elements of rubber need. Only for the time that is said."""
    return max((spent - 0.5) / PROBE, RUBBER_STEP * STEP_SECONDS * rubber, 0.0)


def progress_text(made, probing, share, tries, spent=0.0, cost=0.0, other=0.0):
    """What is said while the solver runs: how far it is and about how long the whole takes. made: plan()'s;
    spent: s it has run; cost: step_cost(); other: s the next way would take if this one stops. (A rubber cube guessed at 71 minutes had come 3 % of the way after 15.)"""
    if probing:
        return tr("Following the event: a few steps first, to see how long it takes")
    share = min(max(share, 0.0), 1.0)
    guess = max(made["seconds"], cost * made["steps"] if made.get("way") == EXPLICIT else 0.0)
    how = tr("{time} in all on a free processor", time=minutes(guess))
    if other > 2 * guess and minutes(other) != minutes(guess):
        how = tr("{time} in all on a free processor, or {longer} if this first way does not get through",
                 time=minutes(guess), longer=minutes(other))
    if share >= PACE_SHARE and spent >= PACE_SECONDS:
        how = tr("{time} in all at this pace", time=minutes(spent / share))
    percent = int(100 * share)
    if tries:
        return tr("Following the event: {percent} % of it done, {time} (try {number}, with shorter steps)",
                  percent=percent, time=how, number=tries + 1)
    return tr("Following the event: {percent} % of it done, {time}", percent=percent, time=how)


def minutes(seconds):
    """A guess in words: "about 5 minutes"."""
    if seconds < 90:
        return tr("about a minute")
    if seconds < 5400:
        return tr("about {count} minutes", count=max(2, int(round(seconds / 60.0))))
    return tr("about {count} hours", count=max(2, int(round(seconds / 3600.0))))
