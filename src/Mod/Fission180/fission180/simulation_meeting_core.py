# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of simulation_meeting without FreeCAD: what the elements of a curved face make of it when
another one slides along it.

A curved element face goes through its corners and its middle nodes, which lie on the cylinder; between them
it is a little inside it. The nodes of the two bodies are at the same places at the start and fit. When one
part turns, its nodes come to lie between the other's, and what is missing there is pressed out: a stress that
is not real. Measured on a shaft of radius 5 turned by 30 degrees in a ring, Sliding: steel with the usual
contact stiffness 105 MPa with 4 mm elements, no end with 1 mm; with a tenth of it 75 MPa with 4 mm, 23 with
1.5 mm and 6 to 8 with 1 mm (aluminium 2.7, so it goes with Young's modulus). A steel shaft in an ABS ring showed
5.9 MPa with a contact as stiff as steel asks for, 0.25 (the ring 0.1) with one for the ABS. Other sizes, steel,
elements of radius / 5: 5.3 MPa at radius 1, 9.5 at radius 25; there 38 with elements twice as large."""

import math

from . import simulation_core as core

ROUND_PARTS = 5.0  # elements of a round Sliding face: its radius / this
MOST_ROUND = 1500.0  # its area / the size squared: more takes hours
ROUND_SOFT = 0.1  # the stiffness of a Sliding contact on a curved face, x the usual (moves 1 % more)
FALSE_SLIDING = 1.7  # the stress that is not real / (the softer body's Young's modulus x off / edge length)
FALSE_UNLIKE = 2.6  # that much more in the stiffer body of two unlike ones
FALSE_PUSHING = 0.7  # of Separation and Rough, with the stiffer body's Young's modulus
FALSE_COARSE = 3.0  # in place of FALSE_SLIDING above COARSE: it grows faster than the elements are off
COARSE = 4e-5  # off / edge length: above it a Sliding contact that slid gives no result (radius / 5: 2.5e-5 to 2.8e-5)
SLID = math.radians(5.0)  # of the radius: how far one slides before it matters

FINER = (
    "%s and %s slide on a round face: Fission 180 made the elements there %s mm (a fifth of its radius of %s mm), so "
    "that the parts can turn. A Local Mesh Control on that face sets another size."
)
MANY = (
    "%s and %s slide on a round face. To let them turn there, its elements should be %s mm, and that is too many "
    "elements for one study. If they turn by more than about 5 degrees there will be no result: use a "
    "Separation contact, or Frictionless on one of the two without the other."
)
NOT_REAL = (
    "%s: a round face slid %s mm along the other. The elements follow its curve only roughly, so up to about %s MPa "
    "of the stress there is not real. A Local Mesh Control of %s mm on that face makes it less."
)
TOO_COARSE = (
    "%s: a round face with a Sliding contact slid %s mm along the other, and its elements are too large to follow the "
    "curve: about %s MPa of the stress would not be real, so there is no result. Give that face a Local "
    "Mesh Control of %s mm or less, or make the contact Separation."
)


def face_error(points, nearest):
    """(how far an element face is off the surface its nodes lie on, its longest edge), mm. points: its 3
    corners, then the middle nodes of the edges 1-2, 2-3 and 3-1 if it has them; nearest(point): the
    point of the surface next to it."""
    corners = [tuple(p) for p in points[:3]]
    mids = [tuple(p) for p in points[3:6]]
    longest = max(math.dist(corners[i], corners[(i + 1) % 3]) for i in range(3))
    if len(mids) < 3:
        mids = [tuple((a + b) / 2 for a, b in zip(corners[i], corners[(i + 1) % 3])) for i in range(3)]
    off = 0.0
    # (between two nodes of an edge the face is farthest off at 0.15 and 0.85 of it)
    for a, b in ((0.15, 0.85), (0.85, 0.15), (0.0, 0.15), (0.15, 0.0), (0.0, 0.85), (0.85, 0.0), (1 / 3, 1 / 3)):
        c = 1.0 - a - b
        shares = [a * (2 * a - 1), b * (2 * b - 1), c * (2 * c - 1), 4 * a * b, 4 * b * c, 4 * c * a]
        point = tuple(sum(w * p[k] for w, p in zip(shares, corners + mids)) for k in range(3))
        off = max(off, math.dist(point, nearest(point)))
    return off, longest


def softer(youngs):
    """The stiffness of a Sliding contact on a curved face, x what the stiffer body asks for."""
    return ROUND_SOFT * min(youngs) / max(youngs)


def slid(row, far):
    """(whether there is no result, sentence or "", MPa that is not real) of a contact on a curved face that
    slid `far` mm. row: simulation_meeting._curved_contact."""
    radius = row["radius"]
    if far <= (SLID * radius if radius else row["edge"] / 6.0):
        return False, "", 0.0
    soft, stiff = min(row["youngs"]), max(row["youngs"])
    wrong = row["type"] == "sliding" and row["off"] > COARSE
    if row["type"] == "sliding":
        stress = (FALSE_COARSE if wrong else FALSE_SLIDING) * soft * row["off"]
        if soft < 0.5 * stiff:
            stress *= FALSE_UNLIKE
    else:
        stress = FALSE_PUSHING * stiff * row["off"]
    size = radius / ROUND_PARTS if radius else row["edge"] / 2.0
    if row["edge"] < 1.5 * size:  # (it is about that small already: an edge is longer than the size asked for)
        size = row["edge"] / 2.0
    text = (TOO_COARSE if wrong else NOT_REAL) % (
        row["label"],
        core.fmt(far, 2),
        core.fmt(stress, 2),
        core.fmt(size, 2),
    )
    return wrong, text, stress
