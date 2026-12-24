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
NEARLY = 0.85  # of COARSE: elements Fission 180 chose itself are made again smaller from there on
AIM, TRIES = 0.7, 2  # to come to this share of COARSE; at most so often
OWN_COARSE = 4.5  # a size of the person's own over the radius / this is said to be too large before the solve
SLID = math.radians(5.0)  # of the radius: how far one slides before it matters

FINER = (
    "%s and %s slide on a round face: Fission 180 made the elements there %s mm (its radius is %s mm), so that the "
    "parts can turn. A Local Mesh Control on that face sets another size."
)
MANY = (
    "%s and %s slide on a round face. To let them turn there, its elements should be %s mm, and that is too many "
    "elements for one study. If they turn by more than about 5 degrees there will be no result: use a "
    "Separation contact, or Frictionless on one of the two without the other."
)
OWN = (
    "%s and %s slide on a round face, and its Local Mesh Control asks for elements of %s mm: too large to follow the "
    "curve. If they turn by more than about 5 degrees there will be no result: make it %s mm or less, or suppress it "
    "(Fission 180 then chooses the size)."
)
STRAIGHT = (
    "%s and %s slide on a round face, and the study's mesh has Linear elements, which cannot follow the curve. If they "
    "turn by more than about 5 degrees there will be no result: set Element Order to Parabolic (Settings > Mesh)."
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


def on_round(point, face):
    """The point of a cylinder or ball next to `point`. face: {"centre", "axis" (None: a ball), "radius"}."""
    out = [p - c for p, c in zip(point, face["centre"])]
    along = [0.0, 0.0, 0.0]
    if face["axis"] is not None:
        share = sum(a * o for a, o in zip(face["axis"], out))
        along = [share * a for a in face["axis"]]
        out = [o - a for o, a in zip(out, along)]
    length = math.sqrt(sum(o * o for o in out)) or 1.0
    return tuple(c + a + o * face["radius"] / length for c, a, o in zip(face["centre"], along, out))


def fit(mesh, face):
    """Puts the middle nodes of a round face's elements over the middle of their edges, on the surface, and
    returns how far the worst element is off it / its longest edge (None: no elements). At the edge of a hole
    or a keyway Gmsh's middle nodes follow the hole: all six nodes lie on the cylinder, but what is between
    them is far off it (a shaft of radius 5 with a hole of 2.5 across showed 1200 MPa that is not real).

    mesh: simulation_io's, before the bodies are cut apart. face: on_round's, with "elements"."""
    worst = None
    for element in face["elements"]:
        row = mesh.faces.get(element)
        if row is None:
            continue
        for k, (i, j) in enumerate(((0, 1), (1, 2), (2, 0)), 3):
            if len(row) == 6:
                ends = mesh.nodes[row[i]], mesh.nodes[row[j]]
                mesh.nodes[row[k]] = on_round([(a + b) / 2.0 for a, b in zip(*ends)], face)
        off, longest = face_error([mesh.nodes[n] for n in row], lambda p: on_round(p, face))
        if longest > 0:
            worst = max(worst or 0.0, off / longest)
    return worst


def smaller(worst):
    """How many times smaller (1.0: not) the elements of a round face are to be made that are `worst` off
    it / their edge length: that goes by their size cubed, and every tenth smaller costs a third more nodes."""
    share = (worst or 0.0) / COARSE
    return min(0.95, max(0.6, (AIM / share) ** (1.0 / 3.0))) if share > NEARLY else 1.0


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
