# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > MODIFY: what joins and opens: Merge Edge, Bridge, Fill Hole, Erase and Fill, Weld Vertices,
UnWeld Edges, Delete (no Qt, no FreeCAD: numpy only).

How Fusion does them: docs/fission180/parity/form-modify.md."""

import math

import numpy as np

from . import form_cage as fc, form_modify_base as fb
from .i18n import tr, trn

FILLS = ("reduced", "star", "collapse")
WELDS = ("vertex", "midpoint", "tolerance")


# -------------------------------------------------------------------- pieces
def _shells(cage):
    """For each face, the number of the piece it hangs together with over edges."""
    parent = list(range(len(cage.faces)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    edges = cage.edges()
    for there in edges.values():
        for n in there[1:]:
            parent[root(n)] = root(there[0])
    for p, side in cage.tees.items():
        for n in cage.around()[p]:
            parent[root(n)] = root(edges[side][0])
    return [root(i) for i in range(len(parent))]


def _flipped(cage, shell, shells):
    """The cage with that piece turned inside out."""
    faces = [f[::-1] if s == shell else f for f, s in zip(cage.faces, shells)]
    out = cage.copy()
    out.faces, out._edges = [tuple(f) for f in faces], None
    return out


def _match(fine, coarse, closed, shift=0, against=True):
    """Which place of `fine` meets which of `coarse` (rows of places along two lines that run against
    each other, as the rims of two pieces that fit do): (cost, start in fine, order of coarse)."""
    steps_f = len(fine) if closed else len(fine) - 1
    steps_c = len(coarse) if closed else len(coarse) - 1
    m, order = steps_f // steps_c, np.arange(len(coarse))
    order = order[::-1] if against else order
    goal = coarse[order]
    if not closed:
        return float(((fine[::m] - goal) ** 2).sum()), 0, order
    costs = [((fine[(s + m * np.arange(steps_c)) % steps_f] - goal) ** 2).sum()
             for s in range(steps_f)]  # fmt: skip
    best = int(np.argmin(costs))
    return float(costs[best]), (best + shift) % steps_f, order


def _multiple(one, two, closed, groups):
    a, b = (len(x) if closed else len(x) - 1 for x in (one, two))
    if max(a, b) % min(a, b):
        raise fc.FormError(
            tr("The two groups have {first} and {second} edges: that must be the same number, or a multiple of "
               "it. Insert edges to make them fit.", first=a, second=b) if groups else
            tr("The two sides have {first} and {second} edges: that must be the same number, or a multiple of "
               "it. Insert edges to make them fit.", first=a, second=b))  # fmt: skip


# -------------------------------------------------------------------- Merge Edge
def merge_edge(cage, first, second, keep_creases=False):
    """Merge Edge: two lines of rim edges, on one body or two, become one; the first comes to the
    second. With a multiple of the edges on one side the points between end in T points. A body
    that is inside out against the other is turned. -> (Cage, the joined edges)."""
    first, second = fb.pick_edges(cage, first), fb.pick_edges(cage, second)
    if set(first) & set(second):
        raise fc.FormError(tr("The two groups share an edge. Pick each edge once."))
    cage = fb.without_tees(cage, fb.touching(cage, {p for e in (*first, *second) for p in e}))
    (one, closed), (two, closed_2) = fb.rim_line(cage, first), fb.rim_line(cage, second)
    if closed != closed_2:
        raise fc.FormError(tr("One group runs all the way round and the other does not."))
    _multiple(one, two, closed, True)
    shells, edges = _shells(cage), cage.edges()
    shell = shells[edges[first[0]][0]]
    fine, coarse = (one, two) if len(one) >= len(two) else (two, one)
    cost, start, order = _match(cage.points[fine], cage.points[coarse], closed)
    if shell not in {shells[edges[e][0]] for e in second}:
        other = _match(cage.points[fine], cage.points[coarse], closed, against=False)
        if other[0] < cost * (1 - 1e-9) - 1e-12:
            cage, (cost, start, order) = _flipped(cage, shell, shells), other
    steps = len(fine) if closed else len(fine) - 1
    count = len(coarse) if closed else len(coarse) - 1
    m, new, tees = steps // count, {}, dict(cage.tees)
    points = cage.points.copy()
    for j in range(len(coarse)):
        a, b = fine[(start + m * j) % len(fine)], coarse[order[j]]
        if a != b:
            new[a], points[a] = b, points[b if fine is one else a]
            points[b] = points[a]
    line = []
    for j in range(count):
        a, b = coarse[order[j]], coarse[order[(j + 1) % len(coarse)]]
        between = [fine[(start + m * j + i) % len(fine)] for i in range(1, m)]
        for i, p in enumerate(between, 1):
            tees[p] = fc.edge(a, b)
            if fine is one:
                points[p] = points[a] + (points[b] - points[a]) * i / m
        line.append(fc.edge(a, b))
        if m > 1:
            chain = [a, *between, b]
            line += [fc.edge(p, q) for p, q in zip(chain, chain[1:])]
    if any(p in new for p in new.values()) or any(p in new for p in tees):
        raise fc.FormError(tr("The two groups touch each other so that they cannot be joined."))

    def to(p):
        return new.get(p, p)

    creases = {fc.edge(to(a), to(b)) for a, b in cage.creases if to(a) != to(b)}
    creases = creases if keep_creases else creases - set(line)
    corners = {to(p) for p in cage.corners} - (set() if keep_creases else {p for e in line for p in e})
    out, number = fb.rebuild(cage, [[to(p) for p in f] for f in cage.faces], points, creases,
                             {p: fc.edge(to(a), to(b)) for p, (a, b) in tees.items()}, corners,
                             {to(p) for p in cage.frozen},
                             {fc.edge(to(a), to(b)): k for (a, b), k in cage.knots.items()
                              if to(a) != to(b)})  # fmt: skip
    fb.done(out, tr("The two groups cannot be joined: the form would fold onto itself there."))
    return out, fb.picked(edges=[fc.edge(number[a], number[b]) for a, b in line
                                 if fc.edge(number[a], number[b]) in out.edges()])  # fmt: skip


# -------------------------------------------------------------------- Bridge
def _border(cage, faces):
    """The outline of picked faces as one loop, running as the faces round it run."""
    ways = [(a, f[(i + 1) % len(f)]) for n in faces for f in [cage.faces[n]] for i, a in enumerate(f)]
    there, after = set(ways), {}
    for a, b in ways:
        if (b, a) not in there:
            if b in after:
                raise fc.FormError(tr("The picked faces touch in one point only. Pick faces that hang "
                                   "together over their edges."))  # fmt: skip
            after[b] = a
    if not after:
        raise fc.FormError(tr("The picked faces are a whole closed body. Pick some of its faces."))
    p = min(after)
    loop = [p]
    while after[loop[-1]] != p:
        loop.append(after[loop[-1]])
    if len(loop) != len(after):
        raise fc.FormError(tr("The picked faces of one side must hang together, without a hole in them."))
    return loop


def _path(curve, count):
    """count + 1 places evenly along the curve (a row of places), and the turn of the direction from
    its start to each (rotation-minimising: Wang and others 2008, "Computation of Rotation
    Minimizing Frames", here the simple projection between close steps)."""
    try:
        curve = np.array(curve, dtype=float).reshape(-1, 3)
    except (TypeError, ValueError):
        raise fc.FormError(tr("The curve to follow cannot be read.")) from None
    if len(curve) < 2 or not np.isfinite(curve).all():
        raise fc.FormError(tr("The curve to follow cannot be read."))
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))])
    if along[-1] < 1e-9:
        raise fc.FormError(tr("The curve to follow has no length."))
    fine = np.linspace(0, along[-1], max(200, 10 * count) // count * count + 1)
    places = np.stack([np.interp(fine, along, curve[:, d]) for d in range(3)], axis=1)
    tangent = np.gradient(places, axis=0)
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1e-12)
    turns, now = [np.eye(3)], np.eye(3)
    for a, b in zip(tangent, tangent[1:]):
        now = _turn(a, b) @ now
        turns.append(now)
    every = (len(fine) - 1) // count
    return places[::every], np.array(turns)[::every], tangent[::every]


def _turn(a, b):
    """The smallest rotation that takes direction a to b."""
    axis, cos = np.cross(a, b), float(np.dot(a, b))
    if cos < -0.999999:
        side = np.cross(a, np.eye(3)[int(np.argmin(abs(a)))])
        return _spin(side / np.linalg.norm(side), math.pi)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + k + k @ k / (1 + cos)


def _spin(axis, angle):
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * k @ k


def bridge(cage, first, second, faces=1, twists=0, curve=None, shift=0, keep_creases=True):
    """Bridge: a tube or a strip of faces between two sides, on one body or two. A side: {"faces":
    [...]} (they go; their outline is bridged) or {"edges": [...]} at a rim (all the way round, or
    a line). faces: how many there are from one side to the other. twists: whole turns on the way.
    curve: a row of places the bridge follows. shift: starts that many edges further round. Two faces that
    look the same way (the ends of two spouts) have nothing between them a straight bridge could be: it
    bends out from the one and back into the other, as a cup's handle does.
    -> (Cage, the new faces)."""
    count = fb.whole(faces, "The number of faces", 1, 200)  # no-tr
    twists = fb.whole(twists, "The number of twists", -20, 20)  # no-tr
    shift = fb.whole(shift, "The shift", -10000, 10000)  # no-tr
    sides, gone, near = [], set(), set()
    for side in (first, second):
        if not isinstance(side, dict) or bool(side.get("faces")) == bool(side.get("edges")):
            raise fc.FormError(tr("Pick faces or edges for each side of the bridge."))
        if side.get("faces"):
            chosen = fb.pick_faces(cage, side["faces"])
            if gone & set(chosen):
                raise fc.FormError(tr("The two sides share a face. Pick each face once."))
            gone.update(chosen)
            near.update(p for n in chosen for p in cage.faces[n])
            sides.append(("faces", chosen))
        else:
            chosen = fb.pick_edges(cage, side["edges"])
            near.update(p for e in chosen for p in e)
            sides.append(("edges", chosen))
    cage = fb.without_tees(cage, fb.touching(cage, near))
    lines = [(_border(cage, chosen), True) if kind == "faces" else fb.rim_line(cage, chosen)
             for kind, chosen in sides]  # fmt: skip
    if lines[0][1] != lines[1][1]:
        raise fc.FormError(tr("One side runs all the way round and the other does not."))
    closed = lines[0][1]
    one, two = lines[0][0], lines[1][0]
    if set(one) & set(two):
        raise fc.FormError(tr("The two sides touch each other. A bridge needs room between them."))
    _multiple(one, two, closed, False)
    bend = None
    if curve is None and all(kind == "faces" for kind, _chosen in sides):
        bend = _bend(cage, [chosen for _kind, chosen in sides], (one, two))
        curve = bend if count >= BENDS else None
    shells = _shells(cage)
    around = cage.around()
    pieces = [{shells[n] for p in line for n in around[p]} for line in (one, two)]
    swap = len(one) < len(two)  # (rows run from the side with more edges to the other)
    if not pieces[0] & pieces[1] and len(pieces[0]) == 1:
        (shell,), rim = pieces[0], set(cage.rim())
        outside = any(e in rim and shells[there[0]] == shell for e, there in cage.edges().items())
        places = [cage.points[line] for line in ((two, one) if swap else (one, two))]
        costs = [_match(*places, closed, against=way)[0] for way in (True, False)]
        if outside and costs[1] < costs[0] * (1 - 1e-9) - 1e-12:  # that sheet faces the other way
            cage, one = _flipped(cage, shell, shells), one[::-1]
    fine, coarse = (two, one) if swap else (one, two)
    _cost, start, order = _match(cage.points[fine], cage.points[coarse], closed, shift)
    steps = len(coarse) if closed else len(coarse) - 1
    m = (len(fine) if closed else len(fine) - 1) // steps
    points, tees = [p for p in cage.points], dict(cage.tees)
    kept = [f for n, f in enumerate(cage.faces) if n not in gone]
    ways = {(a, f[(i + 1) % len(f)]) for f in kept for i, a in enumerate(f)}
    width = len(fine)
    low, high = [fine[(start + i) % width] for i in range(width)], []
    for i in range(width):
        j, part = divmod(i, m)
        a = coarse[order[j]]
        if part == 0:
            high.append(a)
            continue
        b = coarse[order[(j + 1) % len(coarse)]]
        points.append(points[a] * (1 - part / m) + points[b] * (part / m))
        high.append(len(points) - 1)
        if (a, b) in ways or (b, a) in ways:
            tees[high[-1]] = fc.edge(a, b)
    ends = [np.array([points[p] for p in line]) for line in (low, high)]
    rows = _between(*(ends[::-1] if swap else ends), count, twists, curve)
    if swap:
        rows.reverse()
    grid = [low]
    for row in rows[1:-1]:
        grid.append(list(range(len(points), len(points) + width)))
        points.extend(row)
    grid.append(high)
    new = []
    for a, b in zip(grid, grid[1:]):
        for i in range(width if closed else width - 1):
            j = (i + 1) % width
            new.append((a[j], a[i], b[i], b[j]))
    creases = set(cage.creases)
    if not keep_creases:
        for line in (one, two):
            creases -= {fc.edge(a, b) for a, b in zip(line, line[1:] + line[:1])}
    out, _number = fb.rebuild(cage, kept + new, np.array(points), creases, tees)
    fb.done(out, tr("The bridge would run into the form's own faces. Pick other sides, or fewer edges."))
    after = fb.picked(faces=range(len(kept), len(kept) + len(new)))
    if bend is not None and count < BENDS:
        after["note"] = trn(
            "The bridge is flat. Give it {n} face or more: it bends round like a handle.",
            "The bridge is flat. Give it {n} faces or more: it bends round like a handle.",
            BENDS,
        )
    return out, after


BENDS = 3  # faces a bridge needs to bend round
SIDEWAYS = 0.2  # the cosine of the angle between a side's look and the way to the other one, below: flat


def _bend(cage, faces, lines):
    """The curve of a bridge between two sides that look the same way across the way from one to the
    other, or None."""
    looks = []
    for chosen in faces:
        look = sum(np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0) for p in (
            cage.points[list(cage.faces[n])] - cage.points[cage.faces[n][0]] for n in chosen))  # fmt: skip
        size = np.linalg.norm(look)
        if size < 1e-12:
            return None
        looks.append(look / size)
    a, b = (cage.points[line].mean(axis=0) for line in lines)
    way = b - a
    far = np.linalg.norm(way)
    if far < 1e-12 or looks[0] @ looks[1] < 0.5 or max(abs(look @ way) for look in looks) > SIDEWAYS * far:
        return None
    s = np.linspace(0.0, 1.0, 33)[:, None]
    lead = 1.5 * far
    return ((2 * s**3 - 3 * s**2 + 1) * a + (s**3 - 2 * s**2 + s) * lead * looks[0]
            + (3 * s**2 - 2 * s**3) * b - (s**3 - s**2) * lead * looks[1])  # fmt: skip


def _between(low, high, count, twists, curve):
    """count + 1 rows of places from `low` to `high`: straight or along a curve, turning."""
    a, b = low.mean(axis=0), high.mean(axis=0)
    rows = []
    if curve is None:
        axis = b - a
        size = np.linalg.norm(axis)
        axis = axis / size if size > 1e-12 else np.array([0.0, 0.0, 1.0])
        for r in range(count + 1):
            s = r / count
            middle = a + (b - a) * s
            spin = _spin(axis, 2 * math.pi * twists * s)
            rows.append(middle + ((1 - s) * (low - a) + s * (high - b)) @ spin.T)
    else:
        places, turns, tangent = _path(curve, count)
        if np.linalg.norm(places[0] - a) + np.linalg.norm(places[-1] - b) > (
            np.linalg.norm(places[-1] - a) + np.linalg.norm(places[0] - b)
        ):
            places, turns, tangent = _path(np.array(curve, dtype=float).reshape(-1, 3)[::-1], count)
        back = (high - b) @ turns[-1]  # the far side as seen from the start
        for r in range(count + 1):
            s = r / count
            middle = places[r] + (1 - s) * (a - places[0]) + s * (b - places[-1])
            turn = _spin(tangent[r], 2 * math.pi * twists * s) @ turns[r]
            rows.append(middle + ((1 - s) * (low - a) + s * back) @ turn.T)
    rows[0], rows[-1] = low, high
    return rows


# -------------------------------------------------------------------- Fill Hole, Erase and Fill
def fill_hole(cage, edge, mode="reduced", keep_creases=False, weld=True):
    """Fill Hole: the hole (or outline) the rim edge belongs to. "reduced": four-cornered faces with
    the fewest star points (one triangle when the number of edges is odd). "star": one face.
    "collapse": faces from the rim to one place in the middle, joined there (weld) or not.
    -> (Cage, the new faces)."""
    edge = fb.pick_edges(cage, [edge] if edge is not None else [])[0]
    fb.choice(mode, "The way to fill", FILLS)  # no-tr
    loop = fb.rim_loop(cage, edge)
    cage = fb.without_tees(cage, fb.touching(cage, loop))
    loop = fb.rim_loop(cage, edge if edge in cage.edges() else _part(cage, edge))
    return _fill(cage, cage.faces, [loop], mode, keep_creases, weld)


def _part(cage, edge):
    """An edge at the first end of a side whose T points became corners."""
    for a, others in fb.rim_ways(cage).items():
        if a in edge:
            return fc.edge(a, others[0])
    raise fc.FormError(tr("Pick an edge at the rim of a hole."))


def erase_and_fill(cage, faces, mode="reduced", keep_creases=False, weld=True):
    """Erase and Fill: the faces go and the hole they leave is filled as Fill Hole does.
    -> (Cage, the new faces)."""
    chosen = fb.pick_faces(cage, faces)
    fb.choice(mode, "The way to fill", FILLS)  # no-tr
    cage = fb.without_tees(cage, fb.touching(cage, {p for n in chosen for p in cage.faces[n]}))
    gone = set(chosen)
    kept = [f for n, f in enumerate(cage.faces) if n not in gone]
    if not kept:
        raise fc.FormError(tr("Nothing would be left of the form."))
    inside = {(a, f[(i + 1) % len(f)]) for n in gone for f in [cage.faces[n]] for i, a in enumerate(f)}
    outside = {(a, f[(i + 1) % len(f)]) for f in kept for i, a in enumerate(f)}
    border = {(b, a) for a, b in inside if (b, a) not in inside}
    if not border <= outside:
        raise fc.FormError(tr("The picked faces reach the rim of the form, so there is no hole to fill. "
                           "Use Delete instead."))  # fmt: skip
    ways, loops, left = {}, [], set(border)
    for a, b in border:
        ways.setdefault(a, []).append(b)
    while left:
        loop = fb.rim_loop(cage, min(left), ways)
        steps = set(zip(loop, loop[1:] + loop[:1]))
        loops.append(loop)
        left -= steps
        for a, b in steps:
            ways[a].remove(b)
    return _fill(cage, kept, loops, mode, keep_creases, weld)


def _fill(cage, faces, loops, mode, keep_creases, weld):
    """The cage of `faces` with the loops (running as the faces round them do) filled."""
    faces, points, creases = list(faces), [p for p in cage.points], set(cage.creases)
    first, corners = len(faces), set(cage.corners)
    edges, sets = {}, {frozenset(f) for f in faces}
    for f in faces:
        for i, a in enumerate(f):
            e = fc.edge(a, f[(i + 1) % len(f)])
            edges[e] = edges.get(e, 0) + 1
    joined = [0] * len(points)
    for a, b in edges:
        joined[a] += 1
        joined[b] += 1
    for loop in loops:
        ring = loop[::-1]  # (the new faces run the other way along the rim)
        if frozenset(ring) in sets:
            raise fc.FormError(tr("There is nothing to fill: this is the outline of a single face."))
        places = np.array([points[p] for p in ring])
        if mode == "star" or len(ring) == 3 and mode == "reduced":
            faces.append(tuple(ring))
        elif mode == "collapse":
            middle = places.mean(axis=0)
            inner = list(range(len(points), len(points) + (1 if weld else len(ring))))
            points += [middle] * len(inner)
            for i, a in enumerate(ring):
                j = (i + 1) % len(ring)
                faces.append((a, ring[j], inner[0]) if weld else (a, ring[j], inner[j], inner[i]))
        else:
            faces += _reduced(ring, points, joined, edges)
        if not keep_creases:
            creases -= {fc.edge(a, b) for a, b in zip(ring, ring[1:] + ring[:1])}
            corners -= set(ring)
    out, _number = fb.rebuild(cage, faces, np.array(points), creases, None, corners)
    fb.done(out, tr("This hole cannot be filled that way: the form would touch itself. Try another way "
            "to fill it."))  # fmt: skip
    return out, fb.picked(faces=range(first, len(faces)))


def _reduced(ring, points, joined, edges):
    """Faces for the loop with the fewest star points: a grid of p x q four-cornered faces, 2 (p + q)
    edges round it; with an odd number of edges one corner is cut off by a triangle first. Points at
    the grid's corners get no further edge, the others one."""
    n, best = len(ring), None
    at = np.array([points[p] for p in ring])
    back, on = at - np.roll(at, 1, axis=0), np.roll(at, -1, axis=0) - at
    size = np.maximum(np.linalg.norm(back, axis=1) * np.linalg.norm(on, axis=1), 1e-30)
    sharp = 1 - np.einsum("ij,ij->i", back, on) / size  # (0: straight on)
    for cut in range(n) if n % 2 else (None,):
        rest = [i for i in range(n) if i != cut]
        have = np.array([joined[ring[i]] for i in range(n)])
        stars = 0
        if cut is not None:
            a, b = ring[cut - 1], ring[(cut + 1) % n]
            if n > 3 and fc.edge(a, b) in edges:
                continue
            have[[cut - 1, (cut + 1) % n]] += 1
            stars = 1 + int(have[cut] != 4)  # (the triangle's own middle is one)
        have, turn, count = have[rest], sharp[rest], n - (cut is not None)
        side, corner = (have + 1 != 4).astype(int), (have != 4).astype(int)
        half = count // 2
        for p in range(1, half // 2 + 1):
            q = half - p
            for o in range(count if p != q else half):
                corners = [o, (o + p) % count, (o + half) % count, (o + half + p) % count]
                total = stars + int(side.sum() + (corner - side)[corners].sum())
                rank = (total, q - p, -round(float(turn[corners].sum()), 9))
                if best is not None and rank >= best[0]:
                    continue
                if p == 1 and any(fc.edge(ring[rest[(o + p + k) % count]], ring[rest[(o - k) % count]])
                                  in edges for k in range(1, q)):  # fmt: skip
                    continue  # (an edge is there already)
                best = (rank, cut, [ring[rest[(o + k) % count]] for k in range(count)], p, q)
    if best is None:
        raise fc.FormError(tr("This hole cannot be filled that way. Try Fill Star or Collapse."))
    _rank, cut, loop, p, q = best
    out = [] if cut is None else [(ring[cut - 1], ring[cut], ring[(cut + 1) % n])]
    low, right = loop[: p + 1], loop[p : p + q + 1]
    high = loop[p + q : 2 * p + q + 1][::-1]
    left = [loop[0], *loop[2 * p + q :][::-1]]
    grid = []
    for i in range(p + 1):
        column, u = [], i / p
        for j in range(q + 1):
            v = j / q
            if i in (0, p):
                column.append((right if i else left)[j])
            elif j in (0, q):
                column.append((high if j else low)[i])
            else:
                x = points
                x.append((1 - v) * x[low[i]] + v * x[high[i]] + (1 - u) * x[left[j]] + u * x[right[j]]
                         - (1 - u) * (1 - v) * x[low[0]] - u * (1 - v) * x[low[p]]
                         - u * v * x[high[p]] - (1 - u) * v * x[high[0]])  # fmt: skip
                column.append(len(x) - 1)
        grid.append(column)
    out += [(grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1])
            for i in range(p) for j in range(q)]  # fmt: skip
    return out


# -------------------------------------------------------------------- Weld Vertices
def weld_vertices(cage, points, mode="vertex", tolerance=0.1):
    """Weld Vertices: "vertex": the first point goes to the second. "midpoint": both to the middle.
    "tolerance": the picked points within `tolerance` mm of each other meet at their mean.
    -> (Cage, the points they became)."""
    fb.choice(mode, "The mode", WELDS)  # no-tr
    points = fb.pick_points(cage, points, 2)
    if mode == "tolerance":
        tolerance = fb.number(tolerance, "The tolerance", 0)  # no-tr
        groups, left = [], set(points)
        while left:
            group, todo = [], [min(left)]
            left.discard(todo[0])
            while todo:
                p = todo.pop()
                group.append(p)
                near = [q for q in left if np.linalg.norm(cage.points[q] - cage.points[p]) <= tolerance]
                left.difference_update(near)
                todo += near
            if len(group) > 1:
                groups.append(sorted(group))
        if not groups:
            raise fc.FormError(tr("No two of the picked points are within {tolerance} mm of each other. Choose a "
                               "larger tolerance.", tolerance="%g" % (tolerance),))  # fmt: skip
    else:
        if len(points) != 2:
            raise fc.FormError(tr("Pick two points: the first and the one it is joined with."))
        groups = [points]
    cage = fb.without_tees(cage, fb.touching(cage, points))
    places, new = cage.points.copy(), {}
    for group in groups:
        held = [p for p in group if p in cage.frozen]
        if len(held) > 1 and np.ptp(places[held], axis=0).max() > 1e-9:
            raise fc.FormError(tr("These points are frozen in different places. UnFreeze them first."))
        if mode == "vertex":
            if group[0] in cage.frozen and np.linalg.norm(places[group[0]] - places[group[1]]) > 1e-9:
                raise fc.FormError(tr("The first point is frozen, so it cannot move. UnFreeze it first."))
            place = places[group[1]]
        else:
            place = places[held[0]] if held else places[group].mean(axis=0)
        for p in group:
            new[p] = min(group)
        places[min(group)] = place
    shells, first = _shells(cage), set(groups[0][:1])
    try:
        return _welded(cage, places, new)
    except fc.FormError:
        # (two sheets that face opposite ways: turn the first one)
        around = cage.around()
        mine = {shells[n] for p in first for n in around[p]}
        others = {shells[n] for g in groups for p in g[1:] for n in around[p]}
        if len(mine) != 1 or mine & others:
            raise
        return _welded(_flipped(cage, next(iter(mine)), shells), places, new)


def _welded(cage, places, new):
    faces = []
    for face in cage.faces:
        face = [new.get(p, p) for p in face]
        face = [p for i, p in enumerate(face) if p != face[i - 1]]
        if len(face) != len(set(face)):
            raise fc.FormError(tr("These points lie across a face from each other: the face would fold. "
                               "Pick points at the ends of an edge, or at two rims."))  # fmt: skip
        if len(face) > 2:
            faces.append(face)
    creases = {fc.edge(new.get(a, a), new.get(b, b)) for a, b in cage.creases}
    out, number = fb.rebuild(cage, faces, places, {e for e in creases if e[0] != e[1]},
                             {p: fc.edge(new.get(a, a), new.get(b, b)) for p, (a, b)
                              in cage.tees.items()},
                             {new.get(p, p) for p in cage.corners},
                             {new.get(p, p) for p in cage.frozen},
                             {fc.edge(new.get(a, a), new.get(b, b)): k for (a, b), k
                              in cage.knots.items() if new.get(a, a) != new.get(b, b)})  # fmt: skip
    fb.done(out, tr("Joining these points would fold the form onto itself."))
    return out, fb.picked([number[p] for p in set(new.values()) if p in number])


# -------------------------------------------------------------------- UnWeld Edges
def unweld_edges(cage, edges):
    """UnWeld Edges: the form opens along the edges: a slit, or two bodies when they run all the way
    round. -> (Cage, the edges on both sides)."""
    edges = fb.pick_edges(cage, edges)
    cage = fb.without_tees(cage, fb.touching(cage, {p for e in edges for p in e}))
    there = cage.edges()
    cut = {e for e in edges if e in there and len(there[e]) == 2}
    if not cut:
        raise fc.FormError(tr("These edges are at a rim already: there is nothing to open."))
    around, points = cage.around(), [p for p in cage.points]
    faces = [list(f) for f in cage.faces]
    copies = {}
    for p in sorted({p for e in cut for p in e}):
        parent = {n: n for n in around[p]}

        def root(n):
            while parent[n] != n:
                n = parent[n]
            return n

        for n in around[p]:
            face = cage.faces[n]
            i = face.index(p)
            for q in (face[i - 1], face[(i + 1) % len(face)]):
                e = fc.edge(p, q)
                if e not in cut:
                    for m in there[e]:
                        parent[root(m)] = root(n)
        # rims that touch in this point stay as they are, but for the pieces the cut makes
        names = {}
        for n in around[p]:
            r = root(n)
            if r not in names:
                names[r] = p if not names else len(points)
                if names[r] != p:
                    points.append(cage.points[p])
                    copies.setdefault(p, [p]).append(names[r])
            faces[n][faces[n].index(p)] = names[r]
    creases, new, knots = set(cage.creases), set(), dict(cage.knots)
    for (a, b), faces_there in there.items():
        for n in faces_there:
            old, now = cage.faces[n], faces[n]
            e = fc.edge(now[old.index(a)], now[old.index(b)])
            if (a, b) in cage.creases:
                creases.add(e)
            if (a, b) in cage.knots:
                knots[e] = cage.knots[(a, b)]
            if (a, b) in cut:
                new.add(e)
    out = fc.Cage(np.array(points), faces, creases, cage.corners, cage.tees, cage.frozen, cage.symmetry,
                  knots)  # fmt: skip
    out.corners |= {q for p in cage.corners for q in copies.get(p, ())}
    out.frozen |= {q for p in cage.frozen for q in copies.get(p, ())}
    out.creases = {e for e in out.creases if e in out.edges()}
    out.knots = {e: k for e, k in out.knots.items() if e in out.edges()}
    if len(new) <= len(cut):
        raise fc.FormError(tr("One edge inside the form cannot open by itself. Pick two or more in a "
                           "row, or edges that reach a rim."))  # fmt: skip
    return fb.done(out), fb.picked(edges=new)


# -------------------------------------------------------------------- Delete
def delete(cage, faces=(), edges=(), points=()):
    """Delete: faces leave a hole; an edge goes and its two faces become one (an edge at a rim takes
    its face with it); a point goes with its edges. Points left in the middle of a line go too, or
    become T points where the line goes on across. -> (Cage, nothing)."""
    faces = set(fb.pick_faces(cage, faces, 0))
    edges = fb.pick_edges(cage, edges, 0)
    points = fb.pick_points(cage, points, 0)
    if not faces and not edges and not points:
        raise fc.FormError(tr("Pick faces, edges or points to delete."))
    if not edges and not points:  # (T points round the hole stay corners of what is left)
        near = fb.touching(cage, {p for n in faces for p in cage.faces[n]})
        cage = fb.without_tees(cage, near)
    else:
        cage = fb.without_tees(cage)
    there, gone = cage.edges(), set()
    for p in points:
        mine = [e for e in there if p in e]
        inner = [e for e in mine if len(there[e]) == 2]
        gone.update(inner)
        if not inner:
            faces.update(n for e in mine for n in there[e])
    for e in edges:
        for part in [e] if e in there else []:
            if len(there[part]) == 2:
                gone.add(part)
            else:
                faces.update(there[part])
    parent = list(range(len(cage.faces)))

    def root(n):
        while parent[n] != n:
            n = parent[n]
        return n

    for e in gone:
        one, two = there[e]
        if one not in faces and two not in faces:
            parent[root(one)] = root(two)
    groups = {}
    for n in range(len(cage.faces)):
        if n not in faces:
            groups.setdefault(root(n), []).append(n)
    out, merged = [], []
    for group in groups.values():
        if len(group) == 1:
            out.append(list(cage.faces[group[0]]))
            continue
        ways = {(a, f[(i + 1) % len(f)]) for n in group for f in [cage.faces[n]] for i, a in enumerate(f)}
        after = {}
        for a, b in ways:
            if (b, a) not in ways:
                if a in after:
                    raise fc.FormError(tr("The faces there cannot become one face. Delete fewer edges."))
                after[a] = b
        loop = [min(after)] if after else []
        while loop and after[loop[-1]] != loop[0]:
            loop.append(after[loop[-1]])
        if not loop or len(loop) != len(after):
            raise fc.FormError(tr("The faces there cannot become one face. Delete fewer edges."))
        merged.append(len(out))
        out.append(loop)
    ends = {p for e in gone for p in e}
    if not out:
        raise fc.FormError(tr("Nothing would be left of the form."))
    joined, meets = {}, {}
    for n, f in enumerate(out):
        for i, a in enumerate(f):
            e = fc.edge(a, f[(i + 1) % len(f)])
            meets.setdefault(e, []).append(n)
            for p, q in (e, e[::-1]):
                joined.setdefault(p, set()).add(q)
    creases = set(cage.creases)
    for p in sorted(ends):
        if p in joined and len(joined[p]) == 2:  # in the middle of a line: it goes
            holders = [f for f in out if p in f]
            a, b = joined[p]
            if min(map(len, holders)) > 3 and b not in joined[a]:
                for f in holders:
                    f.remove(p)
                joined[a] = joined[a] - {p} | {b}
                joined[b] = joined[b] - {p} | {a}
                meets[fc.edge(a, b)] = meets.pop(fc.edge(a, p))
                meets.pop(fc.edge(p, b))
                if fc.edge(a, p) in creases and fc.edge(p, b) in creases:
                    creases.add(fc.edge(a, b))
    tees = {}
    inside = {n for n in merged}
    for n in merged:
        f = out[n]
        free = [p for p in f if p in ends and len(joined[p]) > 2 and p not in tees
                and sum(p in out[m] for m in inside) == 1
                and all(len(meets[fc.edge(p, q)]) == 2 for q in _beside(f, p))]  # fmt: skip
        while free and len(f) - len(free) < 4:
            free.pop()
        stay = [p for p in f if p not in free]
        if len(stay) < 3 or len(stay) == len(f):
            continue
        sides, first = {}, f.index(stay[0])
        turned, last = f[first:] + f[:first], stay[0]
        for p in turned:
            if p in free:
                sides[p] = last
            else:
                last = p
        found = {p: fc.edge(a, stay[(stay.index(a) + 1) % len(stay)]) for p, a in sides.items()}
        if any(e in meets for e in found.values()):
            continue
        tees.update(found)
        for p, e in found.items():
            q = _beside(f, p)
            if all(fc.edge(p, x) in creases for x in q):
                creases.add(e)
        out[n] = stay
    made, _number = fb.rebuild(cage, out, creases=creases, tees=tees)
    return fb.done(made, tr("That cannot be deleted by itself: the form would fold onto itself.")), (
        fb.picked())  # fmt: skip


def _beside(face, p):
    i = face.index(p)
    return face[i - 1], face[(i + 1) % len(face)]
