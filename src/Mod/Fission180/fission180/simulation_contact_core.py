# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parts that meet, slide far and snap, step by step without their mass (Quasi-Static): the elements of the
edges they run over, how far they go at a time, how stiff their contact is. Without FreeCAD, without Qt.

What was measured, and what does not work: docs/fission180/dev/research/calculix-contact.md. The contact cards
themselves are simulation_motion_core.contact_cards; what is held against the results: simulation_meeting_core.

Units: mm, N, MPa."""

import math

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
