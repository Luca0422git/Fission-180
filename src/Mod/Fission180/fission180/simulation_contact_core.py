# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parts that slide far and snap: the slow way through time, for a Quasi-Static study whose static solve
finds no balance (a hook that jumps over its catch has none for a moment). Without FreeCAD, without Qt.

The same movement is followed with the parts' own mass, so slowly that the mass hardly matters: MANY times
the period of the slowest swing of a part for each step. What was measured, and what does not work:
docs/fission180/dev/research/calculix-contact.md. The contact cards themselves are
simulation_motion_core.contact_cards.

Units: mm, N, MPa, tonnes, seconds, mJ."""

import math

from . import simulation_studies_core as studies

# Whether a Quasi-Static study may use it (simulation_studies.side_of). Off: it has not passed its checks
# yet. Those turn it on for themselves (sim_quasi_check.py, QUASI_SLOW=1).
SECOND_TRY = False

# -- rounded edges -------------------------------------------------------------------------------------
# A hook of 0.5 mm elements had two flat pieces round its catch's edge of radius 0.3: at the first touch the
# solver found no balance in 3 of 6 tries. With a third of the radius the same way took 15 steps, none cut.
BEND_PARTS = 3.0  # elements of a rounded edge that another part runs over: its radius / this
MOST_BENDS = 6000.0  # their area / the size squared, all together: more takes hours
MOST_TURN = math.radians(181.0)  # round a cylinder: more is a pin or a hole
NEAR = 0.1  # of the other part's size: so far past its way are edges still looked at
BENDS = (
    "The rounded edges that the parts run over have elements of %s mm, a third of their radius, so that the contact "
    "goes smoothly over them. A Local Mesh Control on such a face sets another size."
)
COARSE_BENDS = (
    "%s: the Local Mesh Control gives a rounded edge that another part can run over elements of %s mm. Above about "
    "%s mm (a third of its radius) the solve can stop there. Leave that face out of the control, or make it smaller."
)
MANY_BENDS = (
    "%s has rounded edges that another part can run over. Their elements should be about %s mm, and that is too "
    "many for one study. If the solve stops where the parts first touch, put a Local Mesh Control of that size on "
    "the edges that really meet."
)


# How long a solve takes, measured on two hooks (10 012 and 12 743 nodes, one core): about 25 rounds for every
# element of the rounded edges that a part goes along, 0.1 to 0.17 ms a node each: 46 and 115 minutes. Others of
# that size needed three tries, 69 and 78 minutes. That is all that is known, so no figure for other studies.
ROUNDS, PER_NODE = 25.0, 1.0e-4
BEND_NODES = 40.0  # for every element of size x size on a rounded edge: the mesh round it is small too
LONG = 300.0  # seconds that are worth a word
ALIKE = (1500.0, 7500.0)  # half of what comes out for the smaller hook, and one and a half of the larger
TAKES_LONG = (
    "Parts that run over small rounded edges take long to solve: this study %s. Cancel keeps the moments it has "
    "solved by then."
)


def lasts(way, size, nodes):
    """About how many seconds a solve takes in which a part goes `way` mm along edges with elements of `size` mm."""
    return ROUNDS * way / size * PER_NODE * nodes


def lasts_text(seconds):
    return "takes roughly 1 to 3 hours" if ALIKE[0] <= seconds <= ALIKE[1] else "can take hours"


def coarse_bend(radius, size):
    """Whether elements a person chose are too large for a rounded edge. (Half a millimetre on a radius of 0.3
    was; half the radius got through as well.)"""
    return size > 0.5 * float(radius)


def bend_size(radius, usual):
    """The element size (mm) of a rounded edge, None when the usual one is small enough."""
    size = float(radius) / BEND_PARTS
    return size if 0 < size < 0.999 * usual else None


# -- how far a part may go in one increment ---------------------------------------------------------
# A shaft pushed into a ring by a whole element at once: the force stood 12 kN too high and came down again
# over the next ones. By 0.3 of one at a time it grew evenly, and the solve took no longer.
# (Of the larger elements of the two sides, as the root of a face's area: a hook with elements of 0.6 mm went by
# 0.1 mm at a time over a catch's edge with elements of 0.1, and no force stood out.)
PART_OF_ELEMENT = 1.0 / 3.0
MOST_STEPS = 400  # for a step of the study: a long way over small elements is not cut into more by this


def longest(speed, size):
    """The longest increment (in steps of the study) where a part goes `speed` mm in a step over elements of
    `size` mm; None: any."""
    if not speed > 0 or not size > 0:
        return None
    return max(PART_OF_ELEMENT * size / speed, 1.0 / MOST_STEPS)


def steepest(points):
    """The largest change of a curve in a step of the study."""
    pairs = zip(points, points[1:])
    return max([abs(m1 - m0) / (t1 - t0) for (t0, m0), (t1, m1) in pairs if t1 > t0] + [0.0])


# -- at how many moments the forces are looked at (simulation_meeting_core.strays) ----------------------
MOST_LOOKS = 240  # moments at which the forces are looked at; more would take too much room on the disk


def looks(shown, most):
    """The times at which the forces are written: those shown, and between them so many that no gap is longer
    than `most`. None when that is too many: then nothing can be said."""
    out, before = [], 0.0
    for t in shown:
        parts = max(int(math.ceil((t - before) / most - 1e-6)), 1) if t > before else 1
        out += [before + (t - before) * k / parts for k in range(1, parts)] + [t]
        before = t
    return out if len(out) <= MOST_LOOKS else None


# -- how stiff a contact is --------------------------------------------------------------------------
# 5 E / h is right for blocks pressed together. A hook's arm is ten thousand times softer than that contact: at
# a new touch the solver throws it aside. With a fifth of it the same hook goes over its catch.
# The tries, one after the other until one gets through: (x the usual stiffness 5 E / h, whether with shorter
# steps and more room for what is left over). An arm that gives way starts with the softer contact: on one mesh
# its forces were the same within 0.3 % across the arm, and it needed half the rounds. (A post bent by a pin:
# 1.06 % off with it, 0.82 with the stiff one and shorter steps.)
TRIES = ((1.0, False), (1.0, True), (0.2, False), (0.04, False))
SOFT_TRIES = ((0.2, False), (0.2, True), (0.04, False))
# An arm of length L and thickness t bends 4 (L / t)^3 / E w under 1 N, a contact of 5 E / h on one element beside
# it gives 1 / 5 E w: twenty times (L / t)^3 less.
SLENDER = 10.0  # L / t, with t = 2 V / A: hooks have 28 and 39
SANK_WAY = 0.01  # of the longest way: so far two parts may sink into each other without a word
SANK_SIZE = 0.02  # or so much of their elements where they meet
SANK = (
    "The contact was made softer so that the solver gets through, and the parts sank into each other by up to "
    "%s mm. Forces and stresses where they touch are less certain by that."
)


def gives_way(far, volume, area):
    """Whether a part bends much more than its contact gives. far: mm from what holds it to the farthest place
    where it can touch another."""
    return volume > 0 and area > 0 and far * area / (2.0 * volume) >= SLENDER


def softer(text, share):
    """A solver input with every contact `share` as stiff, across the faces and along them."""
    out, scaled = [], None
    for line in text.split("\n"):
        if scaled is not None and not line.startswith("*"):
            numbers = line.split(",")
            numbers[scaled] = "%.6g" % (share * float(numbers[scaled]))
            line = ",".join(numbers)
        head = line.upper().replace(" ", "")
        scaled = 0 if head.startswith("*SURFACEBEHAVIOR") else 1 if head.startswith("*FRICTION") else None
        out.append(line)
    return "\n".join(out)


def sank(deep, way, size):
    """Whether parts that overlap by `deep` mm are too far in each other. way: how far a part moves; size: of
    the smallest elements that touch."""
    return deep > SANK_WAY * way and deep > SANK_SIZE * size


# -- how slowly ------------------------------------------------------------------------------------
PERIODS = 20  # of the slowest swing, for a step of the study (10: a hook's force rang by 25 %)
PER_STEP = 150  # solver steps for a step of the study, at the longest
SMALLEST = 100  # the shortest is this much shorter (4 was too coarse where a hook lets go)
# After every new touch the solver goes down to its shortest step and lets it grow by 1 % at a time: 830
# steps for a way that 300 equal ones went too, with the same forces. Equal ones end at the first that finds
# no balance, so the solver's own are the second choice.
EQUAL = 300
LOSSY = -0.3  # CalculiX's ALPHA: the most damping its time stepping has, of quick swings only
MODES = 10
STILL = 1e-3  # a swing this much slower than the next is a free movement of the whole part, not one


def stretch(period):
    """How many seconds a step of the study takes."""
    return PERIODS * float(period)


def beam_period(youngs, density, length, thickness):
    """The slowest swing (s) of a strip held at one end: for when the solver cannot tell. density:
    kg/m^3; length: the part's longest side, thickness: its shortest (mm)."""
    speed = math.sqrt(float(youngs) / (float(density) * 1e-12))
    return float(length) ** 2 / (0.1615 * float(thickness) * speed)


def still(lines):
    """The *BOUNDARY lines of a step with every movement 0: what a part swings about."""
    out, held = [], False
    for line in lines:
        if line.startswith("*"):
            held = line.upper().startswith("*BOUNDARY")
            if held:
                out.append("*BOUNDARY")
        elif held:
            out.append(",".join(line.split(",")[:3]))
    return out


def frequency_step(inner=""):
    """The step that asks for the slowest swings of the parts as they are held. inner: what holds them."""
    return "*STEP\n*FREQUENCY\n%d\n%s*END STEP\n" % (MODES, inner)


def slowest(dat):
    """The period (s) of the slowest swing in the solver's .dat file, None without one. Free movements
    (frequency 0) are none."""
    found = sorted(m["hz"] for m in studies.frequency_rows(dat or "") if m["hz"] > 0)
    for k, low in enumerate(found):
        if k + 1 == len(found) or low > STILL * found[k + 1]:
            return 1.0 / low
    return None


# -- the solver's cards ----------------------------------------------------------------------------
# At a new touch CalculiX compares its sum of energies with that at the start, and asks for ever shorter
# steps when it is off. The work of a prescribed movement is not in that sum, so with a driven part it is
# off from the first moment, and every driven part stopped at its first touch, in balance as it was. The
# ballast is one free element far away whose own energy is so large that the sum stays right in percent.
# It touches nothing. It takes that check away, it does not repair it: judge() looks at the energies.
STRAIN = 0.05  # the ballast has the energy of all that bends stretched this much
FLOAT = 1.0  # mm/s: its speed. Slow, for the solver measures its steps by the largest movement
_CORNERS = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1))
_MIDDLES = ((0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3))


def ballast_energy(parts):
    """mJ. parts: [(Young's modulus MPa, volume mm3)] of what bends."""
    return max(sum(0.5 * e * v for e, v in parts) * STRAIN**2, 1.0)


def ballast_cards(node, element, box, energy):
    """The ballast's lines, before the step. node, element: the first free numbers (10 nodes, 1 element);
    box: (x0, y0, z0, x1, y1, z1) of the model."""
    size = max(max(box[k + 3] - box[k] for k in range(3)), 1.0)
    edge = 0.05 * size
    at = [box[k] - size for k in range(3)]
    places = [tuple(at[k] + edge * c[k] for k in range(3)) for c in _CORNERS]
    places += [tuple((places[i][k] + places[j][k]) / 2.0 for k in range(3)) for i, j in _MIDDLES]
    heavy = 2.0 * energy / FLOAT**2 / (edge**3 / 6.0)
    lines = ["** one free element far away: see simulation_contact_core.ballast_cards"]
    lines += ["*NODE,NSET=SFBALLASTN"]
    lines += ["%d,%.13g,%.13g,%.13g" % ((node + k,) + p) for k, p in enumerate(places)]
    lines += ["*ELEMENT,TYPE=C3D10,ELSET=SFBALLAST"]
    lines += [",".join(str(n) for n in [element] + [node + k for k in range(10)])]
    lines += ["*MATERIAL,NAME=SFBALLASTM", "*ELASTIC", "1000,0.3", "*DENSITY", "%.13g" % heavy]
    lines += ["*SOLID SECTION,ELSET=SFBALLAST,MATERIAL=SFBALLASTM"]
    lines += ["*INITIAL CONDITIONS,TYPE=VELOCITY", "SFBALLASTN,1,%.13g" % FLOAT]
    return lines


def even_steps(times):
    """(solver steps for a step of the study, results every so many of them) when equal ones of at most
    1 / EQUAL can meet all the times (in steps), None when they cannot."""
    times = [t for t in times if t > 0]
    if not times:
        return None
    gap = min(b - a for a, b in zip([0.0] + times, times))
    if any(abs(t / gap - round(t / gap)) > 1e-6 for t in times):
        return None
    between = max(int(math.ceil(gap * EQUAL - 1e-9)), 1)
    return between / gap, between


def slow_step(end, seconds, controls="", equal=None):
    """The first lines of the slow step. end: how many steps the study has; seconds: what each takes;
    equal: solver steps for a step of the study when all are to be the same, None: as the solver likes."""
    whole = end * seconds
    if equal:
        size = seconds / equal
        first, least, longest, word = size, size, size, ",DIRECT"
    else:
        # (1.001: never a whole number of steps between two results. A solver that lands beside a result's
        # time by rounding takes a step of no length there: that ended one solve of the event studies)
        longest = 1.001 * seconds / PER_STEP
        first, least, word = longest, longest / SMALLEST, ""
    text = "*STEP,NLGEOM,INC=1000000\n*DYNAMIC%s,ALPHA=%g\n%.13g,%.13g,%.13g,%.13g\n%s"
    return text % (word, LOSSY, first, whole, least, longest, controls)


# -- is it true ------------------------------------------------------------------------------------
QUICK = 0.05  # kinetic energy above this share of the strain energy: too fast to be called slow
PEAK = 3.0  # a force so many times both its neighbours is no force of the part


def energies(text, name):
    """[(seconds, kinetic mJ, strain mJ)] of an element set, from the solver's .dat."""
    found = {"internal": {}, "kinetic": {}}
    key, at = None, 0.0
    for line in (text or "").splitlines():
        words = line.split()
        if len(words) > 5 and words[0] == "total" and words[2] == "energy":
            key = words[1] if words[5].upper() == name.upper() else None
            at = float(words[-1])
        elif key in found and len(words) == 1:
            try:
                found[key][at] = float(words[0])
            except ValueError:
                pass
            key = None
    both = sorted(found["kinetic"].keys() & found["internal"].keys())
    return [(t, found["kinetic"][t], found["internal"][t]) for t in both]


def at_moments(rows, moments):
    """([kinetic], [strain]) at the moments, from energies() with its times in the same unit."""
    near = [min(rows, key=lambda row: abs(row[0] - t)) for t in moments] if rows else []
    return [row[1] for row in near], [row[2] for row in near]


def judge(kinetic, strain, forces=()):
    """What is wrong with the moments of a slow solve: {"quick": [index], "peaks": [index]}. kinetic,
    strain: mJ per moment, of the parts alone; forces: [N per moment] of each held or driven part.

    Kinetic energy is held against the most strain energy there has been up to then: a part that runs
    free before it touches has none of its own."""
    most, quick = 0.0, []
    whole = max(list(strain) + [0.0])
    for k, (moving, bent) in enumerate(zip(kinetic, strain)):
        most = max(most, bent)
        if most > 0.01 * whole and moving > QUICK * most:
            quick.append(k)
    peaks = set()
    for row in forces:
        top = max([abs(f) for f in row] + [0.0])
        for k in range(1, len(row) - 1):
            beside = max(abs(row[k - 1]), abs(row[k + 1]))
            if abs(row[k]) > PEAK * beside and abs(row[k]) > 0.05 * top:
                peaks.add(k)
    return {"quick": quick, "peaks": sorted(peaks)}


NOTE = (
    "The parts snap or jump somewhere on their way, where nothing is in balance for a moment. So the "
    "movement was followed very slowly with the parts' own mass."
)
WRONG = {
    "quick": "The parts swing by themselves at %s: the forces there are not those of a slow movement.",
    "peaks": "The force at %s stands alone, far above the moments beside it: do not rely on it.",
}


# -- is the mesh fine enough ----------------------------------------------------------------------
# A part that climbs a slope is lifted by what the slope is where they touch. With one or two elements on
# the slope the force went up and down along it and was a third too low half-way (a hook's 30 degree nose).
# On a flat face along the way the force is the same everywhere: that one is not looked at.
ACROSS = 4  # elements along the way over a slope, at least
SLOPES = (3.0, 87.0)  # degrees between a face and the way


def coarse(slopes):
    """Of the slopes that touched, those with too few elements: [(label, elements, the size to ask for)].
    slopes: [(label, length along the way, size of its elements)], in mm. Several of one body: the worst.
    """
    worst = {}
    for label, length, size in slopes:
        if size <= 0 or length <= 0 or length / size >= ACROSS:
            continue
        want = length / ACROSS
        if label not in worst or want < worst[label][1]:
            worst[label] = (length / size, want)
    return [(label, count, want) for label, (count, want) in sorted(worst.items())]


def two_digits(value):
    """A size rounded down to two digits, to type into a dialog."""
    step = 10.0 ** (math.floor(math.log10(value)) - 1)
    return round(math.floor(value / step + 1e-9) * step, 12)


COARSE = (
    "Only %s mesh elements lie along the slope of %s that slides on the other part, so the force there is "
    "rough. Put a Local Mesh Control of %s on that face for a force you can rely on."
)


# -- why it stopped --------------------------------------------------------------------------------
TOUCH, SLIP, BALANCE, TIME = "touch", "slip", "balance", "time"
WHY = {
    TOUCH: "The parts had just met or come apart: where they touch changed in every round.",
    SLIP: "The parts were touching at the same places, but it found no balance there: often they were "
    "about to slide or to snap over.",
    BALANCE: "Nothing was touching: a part gave way or moved freely there.",
    TIME: "It ran out of time.",
}


def why(cvg, timed_out=False):
    """Which of WHY fits the end of a solve, from the solver's .cvg file (one line per round, with the
    number of places that touch)."""
    if timed_out:
        return TIME
    rows = []
    for line in (cvg or "").splitlines():
        words = line.split()
        if len(words) >= 7 and all(w.isdigit() for w in words[:5]):
            rows.append(tuple(int(w) for w in words[:5]))
    if not rows:
        return BALANCE
    last = [r[4] for r in rows if r[:3] == rows[-1][:3]]
    if not any(last):
        return BALANCE
    return SLIP if len(set(last[len(last) // 2 :])) == 1 else TOUCH
