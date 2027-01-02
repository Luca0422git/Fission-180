# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parts that meet, slide far and snap, step by step without their mass (Quasi-Static): the elements of the
edges they run over, how far they go at a time, how stiff their contact is. Without FreeCAD, without Qt.

What was measured, and what does not work: docs/fission180/dev/research/calculix-contact.md. The contact cards
themselves are simulation_motion_core.contact_cards; what is held against the results: simulation_meeting_core.

Units: mm, N, MPa."""

import math
from .i18n import tr

# -- rounded edges -------------------------------------------------------------------------------------
# A hook of 0.5 mm elements had two flat pieces round its catch's edge of radius 0.3: at the first touch the
# solver found no balance in 3 of 6 tries. With a third of the radius the same way took 15 steps, none cut.
BEND_PARTS = 3.0  # elements of a rounded edge that another part runs over: its radius / this
MOST_BENDS = 6000.0  # their area / the size squared, all together: more takes hours
MOST_TURN = math.radians(181.0)  # round a cylinder: more is a pin or a hole
NEAR = 0.1  # of the other part's size: so far past its way are edges still looked at
BENDS = (
    tr("The rounded edges that the parts run over have elements of %s mm, a third of their radius, so that the contact "
    "goes smoothly over them. A Local Mesh Control on such a face sets another size.")
)
COARSE_BENDS = (
    tr("%s: the Local Mesh Control gives a rounded edge that another part can run over elements of %s mm. Above about "
    "%s mm (a third of its radius) the solve can stop there. Leave that face out of the control, or make it smaller.")
)
MANY_BENDS = (
    tr("%s has rounded edges that another part can run over. Their elements should be about %s mm, and that is too "
    "many for one study. If the solve stops where the parts first touch, put a Local Mesh Control of that size on "
    "the edges that really meet.")
)


# -- a round part pressed into a round hole ---------------------------------------------------------------
# On the way in the solver takes a wrong state for a good one now and then (a push of 102 kN between 25 and 30,
# research note): refused until that is cured. In its place such a fit is solved right (sim_quasi_check: ring_fits).
FITS = 1e-4  # mm: so much thicker than its hole is a round part that still fits
COAXIAL = 0.1  # of the radius: so far apart may the two axes be
PRESSED_IN = (
    tr("%s is %s mm thicker than the hole in %s, and it is moved along it. The push while a round part is pressed in "
    "is not solved reliably yet. Draw it where it ends up, move it by 0 mm and set Friction to 0: the study "
    "then shows the pressure between the two and their stress. The push to move it is about the friction coefficient "
    "x that pressure x the area where they touch.")
)


def pressed_in(pin, hole, way):
    """Whether a round part is moved along a round hole that is too small for it.

    pin, hole: (centre, axis, radius, least, most): a point on the axis, its direction (length 1), and from where
    to where along the axis (from that point) the face goes. way: [(least, most) per axis] of the pin as seen from
    the hole; None for one that a load can take anywhere."""
    more = pin[2] - hole[2]
    axis = hole[1]
    if more <= FITS or abs(sum(a * b for a, b in zip(pin[1], axis))) < 0.999:
        return False
    off = [a - b for a, b in zip(pin[0], hole[0])]
    ends = [sum((o + s * d) * a for o, d, a in zip(off, pin[1], axis)) for s in pin[3:5]]
    first, last = min(ends), max(ends)
    inside = min(last, hole[4]) - max(first, hole[3]) > FITS
    if way is None:
        way = [(0.0, 0.0)] * 3 if inside else [(-math.inf if a else 0.0, math.inf if a else 0.0) for a in axis]
    # (how the way takes it nearest to the hole's axis, and how far along it)
    near = [o + min(max(-o, low), high) for o, (low, high) in zip(off, way)]
    along = sum(n * a for n, a in zip(near, axis))
    if math.sqrt(sum((n - along * a) ** 2 for n, a in zip(near, axis))) > COAXIAL * hole[2]:
        return False
    low = sum(min(w[0] * a, w[1] * a) for w, a in zip(way, axis) if a)
    high = sum(max(w[0] * a, w[1] * a) for w, a in zip(way, axis) if a)
    if max(-low, high) <= more:
        return False
    return min(last + high, hole[4]) - max(first + low, hole[3]) > FITS


# How long a solve takes, measured on two hooks (10 012 and 12 743 nodes, one core): about 25 rounds for every
# element of the rounded edges that a part goes along, 0.1 to 0.17 ms a node each: 46 and 115 minutes. With the
# softer start (SOFT_TRIES) the same two took 29 and 60, others of that size 28 and 29, on a busy machine. That is
# all that is known, so no figure for other studies.
ROUNDS, PER_NODE = 25.0, 1.0e-4
BEND_NODES = 40.0  # for every element of size x size on a rounded edge: the mesh round it is small too
LONG = 300.0  # seconds that are worth a word
ALIKE = (1500.0, 7500.0)  # half of what comes out for the smaller hook, and one and a half of the larger
TAKES_LONG = (
    tr("Parts that run over small rounded edges take long to solve: this study can take hours. Cancel keeps the moments "
    "it has solved by then.")
)
TAKES_HALF_AN_HOUR = (
    tr("Parts that run over small rounded edges take long to solve: this study takes roughly half an hour to 2 hours. "
    "Cancel keeps the moments it has solved by then.")
)


def lasts(way, size, nodes):
    """About how many seconds a solve takes in which a part goes `way` mm along edges with elements of `size` mm."""
    return ROUNDS * way / size * PER_NODE * nodes


def takes_long(seconds):
    return TAKES_HALF_AN_HOUR if ALIKE[0] <= seconds <= ALIKE[1] else TAKES_LONG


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
# And small elements on a rounded edge make 5 E / h large for the whole contact: a ring whose bore was rounded by
# 1 mm (elements of 0.33 mm there, 3 mm elsewhere) crept over that edge by 0.02 mm at a time; with a fifth it was
# pressed on in even steps. So these start softer too.
TRIES = ((1.0, False), (1.0, True), (0.2, False), (0.04, False))
SOFT_TRIES = ((0.2, False), (0.2, True), (0.04, False))
# An arm of length L and thickness t bends 4 (L / t)^3 / E w under 1 N, a contact of 5 E / h on one element beside
# it gives 1 / 5 E w: twenty times (L / t)^3 less.
SLENDER = 10.0  # L / t, with t = 2 V / A: hooks have 28 and 39
SANK_WAY = 0.01  # of the longest way: so far two parts may sink into each other without a word
SANK_SIZE = 0.02  # or so much of their elements where they meet
SANK = (
    tr("The contact was made softer so that the solver gets through, and the parts sank into each other by up to "
    "%s mm. Forces and stresses where they touch are less certain by that.")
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
