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
WHOLE_ROUND = 1500.0  # its area / the size squared: above it only the part that touches gets small elements
MOST_ROUND = 1500.0  # the same of the part that touches (two faces): more takes many hours
LONG_ROUND = 350.0  # from there on the pre-check says how long it takes (minutes)
MOST_NODES = 60000  # no mesh is made again smaller that would come to more
ROUND_SOFT = 0.1  # the stiffness of a Sliding contact on a curved face, x the usual (moves 1 % more)
FALSE_SLIDING = 1.7  # the stress that is not real / (the softer body's Young's modulus x off / edge length)
FALSE_UNLIKE = 2.6  # that much more in the stiffer body of two unlike ones
FALSE_PUSHING = 0.7  # of Separation and Rough, with the stiffer body's Young's modulus
FALSE_COARSE = 3.0  # in place of FALSE_SLIDING above COARSE: it grows faster than the elements are off
COARSE = 4e-5  # off / edge length: above it a Sliding contact that slid gives no result (radius / 5: 2.5e-5 to 2.8e-5)
NEARLY = 0.85  # of COARSE: elements Fission 180 chose itself are made again smaller from there on
OTHER = 0.95  # so many times smaller gives another mesh
BAD_SHAPE = 0.1  # of a straight-sided element's Jacobian: no node is moved for less
AIM, TRIES = 0.7, 3  # to come to this share of COARSE; at most so often
OWN_COARSE = 4.5  # a size of the person's own over the radius / this is said to be too large before the solve
SLID = math.radians(5.0)  # of the radius: how far one slides before it matters

FINER = (
    "%s and %s slide on a round face: Fission 180 made the elements there %s mm (its radius is %s mm), so that the "
    "parts can turn. A Local Mesh Control on that face sets another size."
)
LONG = (
    "%s and %s slide on a round face, which needs small elements (%s mm). If they turn there, this solve takes "
    "roughly %s. Quicker: a shorter fit, or half its length with Frictionless on the cut faces (where the parts and "
    "the loads are the same on both sides of the cut)."
)
MANY = (
    "%s and %s slide on a round face. To let them turn there, its elements should be %s mm, and that is too many "
    "elements for one study. If they turn by more than about 5 degrees there will be no result: make the fit "
    "shorter, or model half its length with Frictionless on the cut faces (where the parts and the loads are the same "
    "on both sides of the cut)."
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


def fit(mesh, faces):
    """Puts the middle nodes of round faces' elements over the middle of their edges, on the surface. At the
    edge of a hole or a keyway Gmsh's middle nodes follow the hole: all six nodes lie on the cylinder, but
    what is between them is far off it (a shaft of radius 5 with a hole of 2.5 across showed 1200 MPa that is
    not real). A node stays where it was when one of its elements would get a bad shape.

    mesh: simulation_io's, before the bodies are cut apart. faces: on_round's, with "elements". Returns
    (nodes moved, nodes left where they were)."""
    was = {}
    for face in faces:
        for element in face["elements"]:
            row = mesh.faces.get(element) or ()
            if len(row) != 6:
                continue
            for k, (i, j) in enumerate(((0, 1), (1, 2), (2, 0)), 3):
                ends = mesh.nodes[row[i]], mesh.nodes[row[j]]
                place = on_round([(a + b) / 2.0 for a, b in zip(*ends)], face)
                if row[k] not in was and math.dist(place, mesh.nodes[row[k]]) > 1e-6 * math.dist(*ends):
                    was[row[k]] = mesh.nodes[row[k]]
                    mesh.nodes[row[k]] = place
    moved = dict(was)
    near = [nodes for nodes in mesh.volumes.values() if len(nodes) == 10 and any(n in was for n in nodes[4:])]
    while near and moved:
        now = _shapes(mesh.nodes, near)
        before = _shapes({**mesh.nodes, **was}, near)
        bad = [nodes for nodes, a, b in zip(near, before, now) if b < min(BAD_SHAPE, a - 1e-9)]
        back = {n for nodes in bad for n in nodes[4:] if n in moved}
        if not back:
            break
        for n in back:
            mesh.nodes[n] = moved.pop(n)
    return len(moved), len(was) - len(moved)


def _shapes(nodes, volumes):
    """simulation_core.tet10_distortion of some elements, by their nodes' places."""
    import numpy as np

    ids = sorted({n for row in volumes for n in row})
    at = {n: k for k, n in enumerate(ids)}
    places = np.array([nodes[n] for n in ids], dtype=float)
    return core.tet10_distortion(places, np.array([[at[n] for n in row] for row in volumes])).tolist()


def worst(mesh, rows, nearest):
    """(how far the worst of these element faces (their nodes) is off the surface / its longest edge, the longest
    edge of them all)."""
    errors = [face_error([mesh.nodes[n] for n in row], nearest) for row in rows]
    return (
        max((off / length for off, length in errors if length > 0), default=0.0),
        max((length for _off, length in errors), default=0.0),
    )


def again(mesh, face, nodes=0):
    """How many times smaller the elements of a round face are to be made (1.0: they are good), once `fit` ran."""

    def nearest(point):
        return on_round(point, face)

    rows = [mesh.faces[e] for e in face["elements"] if e in mesh.faces]
    straight = [
        row
        for row in rows
        if any(math.dist(mesh.nodes[n], nearest(mesh.nodes[n])) > 1e-6 * face["radius"] for n in row[3:])
    ]
    kept = set(straight)
    times = smaller(worst(mesh, [row for row in rows if row not in kept], nearest)[0], nodes)
    if worst(mesh, straight, nearest)[0] > NEARLY * COARSE:
        # (a flat element with two of its faces on the cylinder cannot be curved: another mesh has none there)
        times = min(times, OTHER)
    return times


def how_long(work):
    """"25 minutes": what a solve takes in which a shaft turns by 30 degrees. work: the area of its round Sliding
    faces / the size of their elements squared. Measured on one busy processor core: 126 (2674 nodes) 123 s, 628
    (10954 nodes) 1648 s."""
    minutes = 2.1 * (work / 126.0) ** 1.6  # (rounded up: beyond 628 it is not measured)
    if minutes <= 55:
        return "%d minutes" % (5 * math.ceil(minutes / 5.0))
    hours = math.ceil(minutes / 60.0)
    return "%d hour%s" % (hours, "" if hours == 1 else "s")


def smaller(off, nodes=0):
    """How many times smaller (1.0: not) the elements of a round face are to be made that are `off`
    it / their edge length: that goes by their size cubed. nodes: of the mesh now (they grow about by the size
    squared)."""
    share = (off or 0.0) / COARSE
    if share <= NEARLY:
        return 1.0
    times = min(0.95, max(0.6, (AIM / share) ** (1.0 / 3.0)))
    return times if nodes / times**2 <= MOST_NODES else 1.0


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
