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
from .i18n import tr, trn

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
    tr("%s and %s slide on a round face: Fission 180 made the elements there %s mm (its radius is %s mm), so that the "
    "parts can turn. A Local Mesh Control on that face sets another size.")
)
LONG = (
    tr("%s and %s slide on a round face, which needs small elements (%s mm). If they turn there, this solve takes "
    "roughly %s. Quicker: a shorter fit, or half its length with Frictionless on the cut faces (where the parts and "
    "the loads are the same on both sides of the cut).")
)
MANY = (
    tr("%s and %s slide on a round face. To let them turn there, its elements should be %s mm, and that is too many "
    "elements for one study. If they turn by more than about 5 degrees there will be no result: make the fit "
    "shorter, or model half its length with Frictionless on the cut faces (where the parts and the loads are the same "
    "on both sides of the cut).")
)
OWN = (
    tr("%s and %s slide on a round face, and its Local Mesh Control asks for elements of %s mm: too large to follow the "
    "curve. If they turn by more than about 5 degrees there will be no result: make it %s mm or less, or suppress it "
    "(Fission 180 then chooses the size).")
)
STRAIGHT = (
    tr("%s and %s slide on a round face, and the study's mesh has Linear elements, which cannot follow the curve. If they "
    "turn by more than about 5 degrees there will be no result: set Element Order to Parabolic (Settings > Mesh).")
)
NOT_REAL = (
    tr("%s: a round face slid %s mm along the other. The elements follow its curve only roughly, so up to about %s MPa "
    "of the stress there is not real. A Local Mesh Control of %s mm on that face makes it less.")
)
TOO_COARSE = (
    tr("%s: a round face with a Sliding contact slid %s mm along the other, and its elements are too large to follow the "
    "curve: about %s MPa of the stress would not be real, so there is no result. Give that face a Local "
    "Mesh Control of %s mm or less, or make the contact Separation.")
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
    (10954 nodes) 1648 s. 1475 (a shaft 2.4 times as deep as it is thick) had come 45 % of the way after 2.3 hours:
    beyond 628 it grows far faster, and no such solve has been followed to its end."""
    minutes = 2.1 * (work / 126.0) ** 1.6 if work <= 628.0 else 27.5 * (work / 628.0) ** 2.8  # (rounded up)
    if minutes <= 55:
        return trn("{n} minute", "{n} minutes", 5 * math.ceil(minutes / 5.0))
    hours = math.ceil(minutes / 60.0)
    return trn("{n} hour", "{n} hours", hours)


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


# -- one part inside another ----------------------------------------------------------------------
# The solver can find a balance in which a hook's nose sits inside its catch: every force adds up, and the one
# the catch gives is half the right one. Nothing in its files says so; only the places of the nodes do.
INSIDE = 0.3  # of the size of the element face it went through: right results had at most 0.003
# (a round hole's elements, seen as flat ones, stand into it by up to 0.13 of their size at size = radius)
WENT_IN = (
    tr("The results stop at %s: after it the solver put %s inside %s, which no parts do, so what it found from there on "
    "is left out. Smaller elements where the two meet (a Local Mesh Control on those faces) can help it over.")
)
WENT_IN_AT_ONCE = (
    tr("Right at the start the solver put %s inside %s, which no parts do: there is no result. Smaller elements where the "
    "two meet (a Local Mesh Control on those faces) can help.")
)


def deepest(points, corners, skin):
    """(mm, share) of how deep a point lies inside a body, the one with the largest share of the size of the
    outer face next to it; (0.0, 0.0) when none does. points: numpy (n, 3); corners: (elements, 4, 3) of the
    body's tetrahedra; skin: (faces, 3, 3) of its outer triangles."""
    import numpy as np

    worst = (0.0, 0.0)
    if not len(points) or not len(corners) or not len(skin):
        return worst
    low, high = corners.min(axis=1), corners.max(axis=1)
    points = points[((points > low.min(axis=0)) & (points < high.max(axis=0))).all(axis=1)]
    if not len(points):
        return worst
    near = ((low < points.max(axis=0)) & (high > points.min(axis=0))).all(axis=1)
    low, high, corners = low[near], high[near], corners[near]
    for point in points:
        own = corners[((low < point) & (high > point)).all(axis=1)]
        sides = np.stack([own[:, k] - own[:, 0] for k in (1, 2, 3)], axis=2)
        good = np.abs(np.linalg.det(sides)) > 0.0
        if not good.any():
            continue
        share = np.linalg.solve(sides[good], (point - own[good][:, 0])[:, :, None])[:, :, 0]
        if ((share > 0).all(axis=1) & (share.sum(axis=1) < 1)).any():
            far = _distance(point, skin)
            k = int(far.argmin())
            size = max(np.linalg.norm(skin[k][a] - skin[k][a - 1]) for a in range(3))
            worst = max(worst, (float(far[k]), float(far[k] / size)), key=lambda row: row[1])
    return worst


def _distance(point, triangles):
    """How far a point is from each of some triangles (faces, 3, 3)."""
    import numpy as np

    a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    normal = np.cross(b - a, c - a)
    size = np.einsum("ij,ij->i", normal, normal)
    size = np.where(size > 0.0, size, 1.0)
    over = np.ones(len(triangles), dtype=bool)
    best = np.full(len(triangles), np.inf)
    for start, end in ((a, b), (b, c), (c, a)):
        way = end - start
        over &= np.einsum("ij,ij->i", np.cross(way, point - start), normal) >= 0.0
        long = np.einsum("ij,ij->i", way, way)
        t = np.clip(np.einsum("ij,ij->i", point - start, way) / np.where(long > 0.0, long, 1.0), 0.0, 1.0)
        best = np.minimum(best, np.linalg.norm(point - start - t[:, None] * way, axis=1))
    flat = np.abs(np.einsum("ij,ij->i", point - a, normal)) / np.sqrt(size)
    return np.where(over, flat, best)


# -- a force that jumps and comes back -----------------------------------------------------------
# With the contact at 5 E / h the solver once settled on a state whose force along the arm was 0.117 N in place of
# 0.042, and came back in the next moments: 15 % of the largest force. The ring's 67 kN stood out by 16 %. In five good
# runs of two hooks no moment did by more than 4 %, in a good one of the ring by 5.
STRAY = 0.08  # of the largest force
# While the force climbs steeply, a deep dent is hardly outside of its neighbours: 0.164, 0.156, 0.323 N where 0.244
# belongs (nose of 0.3 mm elements, the way out). It is 17 % off every line through them; in five good runs
# of four hooks no moment was by more than 8 %.
OFF_LINE = 0.12  # of the largest force
STRAYS = tr("At %s the force of %s jumps and comes back: do not trust that moment, nor those right beside it.")


def _stands_out(times, row, k):
    """(how far value k lies outside of both its neighbours and off every line through those round it, how far
    off the lines alone). A jump counts only as far as the force comes back: 0, 16.4, 12.7 kN at a first touch
    stands out by 3.7. The second is 0 where no line tells: beside a force of nothing, and near an end."""
    t, value, before, after = times[k], row[k], row[k - 1], row[k + 1]

    def line(a, b):
        return row[a] + (row[b] - row[a]) * (t - times[a]) / (times[b] - times[a])

    outside = max(value - max(before, after), min(before, after) - value)
    off = [abs(value - line(k - 1, k + 1))]
    if k > 1:
        off.append(abs(value - line(k - 2, k - 1)))
    if k + 2 < len(row):
        off.append(abs(value - line(k + 1, k + 2)))
    told = len(off) == 3 and min(abs(before), abs(after)) > 1e-3 * abs(value)
    return max(min(off + [outside]), 0.0), min(off) if told else 0.0


def strays(moments):
    """[(time, label, share of the largest force)] of the moments whose force leaves its neighbours and comes
    back, or lies in a dent of it. moments: [(time, {label: (x, y, z)})], close enough to each other
    (simulation_contact_core.looks). A peak that the force climbs to and comes down from is none: it lies on a
    line through the moments beside it."""
    times = [t for t, _forces in moments]
    labels = sorted({label for _t, forces in moments for label in forces})
    largest = max([math.hypot(*f) for _t, forces in moments for f in forces.values()] + [0.0])
    if not largest:
        return []
    out, dents = {}, []
    for label in labels:
        for axis in range(3):
            row = [forces.get(label, (0.0, 0.0, 0.0))[axis] for _t, forces in moments]
            for k in range(1, len(row) - 1):
                outside, lines = (far / largest for far in _stands_out(times, row, k))
                if outside > max(STRAY, out.get(k, ("", 0.0))[1]):
                    out[k] = (label, outside)
                if lines > OFF_LINE:
                    dents.append((lines, k, label))
    for share, k, label in sorted(dents, reverse=True):
        if not {k - 1, k, k + 1} & set(out):  # (a wrong moment bends the lines of those beside it)
            out[k] = (label, share)
    return [(times[k],) + out[k] for k in sorted(out)]


# -- parts that never met --------------------------------------------------------------------------
# Without a contact force the stresses say nothing about a hit or a push: "Nothing yields" would read as "it
# holds". So the first thing a solve says is that nothing touched, and why.
NEVER, APART, OFF, RIGID, ALONE = "never", "apart", "off", "rigid", "alone"
BETWEEN = "between"  # (a hit that was over between two of the moments the solver wrote)
FORCE = 1e-9  # N: less on what is held is no touch
PRESSURE = 1e-7  # MPa: less is rounding (a rubber cube of 10 mm rests with 1e-4)
SPENT = 1e-9  # mJ in the contacts: less is rounding

MISSED = {
    True: {  # an event
        NEVER: tr("Nothing was hit in this event: %s never touched. So these results do not say whether a part "
        "survives a hit."),
        APART: tr("%s never touched in this event: what is shown does not say what that hit would do."),
        BETWEEN: tr("%s hit each other between two of the moments this event keeps: the hit was over too quickly "
        "for them, and how hard it was is not known."),
        ALONE: tr("Nothing was hit in this event: %s meets nothing and nothing pushes on it. So these results do "
        "not say whether it survives a hit."),
    },
    False: {
        NEVER: tr("Nothing touched in this study: %s never met. So these results do not say what happens when they "
        "push on each other."),
        APART: tr("%s never touched in this study: what is shown does not say what happens when they do."),
    },
}
MISSED_ANY = {
    OFF: tr("The contacts between the bodies are off: %s feel nothing of each other and would pass through. So "
    "these results do not say what happens when they meet."),
    RIGID: tr("%s are rigid: rigid bodies do not feel each other and pass through. So these results do not say "
    "what happens when they meet. Let one of them bend."),
}
MISSED_SHORT = {
    True: {BETWEEN: tr("The hit was not caught"), NEVER: tr("Nothing was hit"), APART: tr("Some parts never touched"), ALONE: tr("Nothing was hit")},
    False: {NEVER: tr("Nothing touched"), APART: tr("Some parts never touched")},
}
MISSED_SHORT_ANY = {OFF: tr("The contacts are off"), RIGID: tr("Rigid parts do not touch")}


def groups(names, joined):
    """The bodies that hang together: [[name]], in the order of names. joined: pairs of names."""
    root = {n: n for n in names}

    def top(n):
        while root[n] != n:
            n = root[n]
        return n

    for a, b in joined:
        if a in root and b in root:
            root[top(b)] = top(a)
    out = {}
    for n in names:
        out.setdefault(top(n), []).append(n)
    return list(out.values())


def missed(names, pairs, touched, rigid=()):
    """{"why", "bodies": [[name]]} when parts that were to meet did not; None when they did.
    names: the bodies; pairs: [(name, name, "separation", "bonded" or "no_contact")]; touched: the pairs
    (name, name) with a force between them; rigid: names of the rigid ones."""
    glued = [(a, b) for a, b, how in pairs if how == "bonded"]
    parts = groups(names, glued)
    if len(parts) < 2:
        return None
    can = [(a, b) for a, b, how in pairs if how == "separation"]
    if not touched:
        why = NEVER
        if not can:
            why = OFF
        elif all(a in rigid and b in rigid for a, b in can):
            why = RIGID
        return {"why": why, "bodies": parts}
    off = [(a, b) for a, b, how in pairs if how == "no_contact"]  # (they are not to touch)
    parts = groups(names, glued + list(touched) + off)
    return {"why": APART, "bodies": parts} if len(parts) > 1 else None


def _listed(rows):
    """[["Lid", "Box"], ["Floor"]] as "Lid, Box and Floor"."""
    rows = [", ".join(row) for row in rows]
    return rows[0] if len(rows) < 2 else tr("{first} and {second}", first=", ".join(rows[:-1]), second=rows[-1])


def missed_sentence(found, event):
    """What it means that parts never met. found: missed() with labels; event: an Event Simulation."""
    text = MISSED_ANY.get(found["why"]) or MISSED[bool(event)].get(found["why"]) or MISSED[bool(event)][NEVER]
    return text % _listed(found["bodies"])


def missed_short(found, event):
    """The same in a few words, for the legend."""
    rows = MISSED_SHORT[bool(event)]
    return MISSED_SHORT_ANY.get(found["why"]) or rows.get(found["why"]) or rows[NEVER]


# -- whether they can meet at all, before the solve --------------------------------------------------
LOOKS = 60  # at how many places on its way a part is looked at, at most


def meeting_time(apart, speed, pull, longest, near):
    """When a body that goes its way comes to the others: seconds, or None (not within `longest`), or False
    when it cannot be told. The way is speed x t + pull x t^2 / 2 (mm/s, mm/s^2: three numbers each), without a
    turn. apart(way): how far it is from them (mm) after a movement `way`; a smaller number than that is
    right as well. It goes on by what is free, so nothing on the way is jumped over. near: mm that count as
    a touch."""
    size = lambda v: math.sqrt(sum(float(c) ** 2 for c in v))  # noqa: E731
    v, g, t = size(speed), size(pull), 0.0
    if not v and not g:
        return None
    for _k in range(LOOKS):
        way = [speed[k] * t + pull[k] * t * t / 2.0 for k in range(3)]
        free = apart(way)
        if free is None:
            return False
        if free <= near:
            return t
        now = size([speed[k] + pull[k] * t for k in range(3)])
        # (how long it needs at least for that much: now dt + g dt^2 / 2 = free)
        t += (-now + math.sqrt(now * now + 2.0 * g * free)) / g if g else free / v
        if t > longest:
            return None
    return False


def boxes_apart(a, b, way):
    """How far two boxes (x0, y0, z0, x1, y1, z1) are apart when the first is moved by `way`."""
    gaps = [max(b[k] - (a[k + 3] + way[k]), (a[k] + way[k]) - b[k + 3], 0.0) for k in range(3)]
    return math.sqrt(sum(c * c for c in gaps))
