# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > MODIFY: Crease, UnCrease, Bevel Edge, Slide Edge, Freeze, UnFreeze, Thicken (no Qt, no
FreeCAD: numpy only).

How Fusion does them: docs/fission180/parity/form-modify.md."""

import numpy as np

from . import form_cage as fc, form_modify_base as fb
from .i18n import tr

THICKEN = ("sharp", "soft", "none")


# -------------------------------------------------------------------- Crease, UnCrease
def _lines(cage, edges):
    """The edges with all that lie on the same side as they do, across T points."""
    out = set(edges)
    for (a, b), on in cage.split_sides().items():
        chain = [a, *on, b]
        parts = {(a, b), *(fc.edge(p, q) for p, q in zip(chain, chain[1:]))}
        if parts & out:
            out |= parts
    return out


def crease(cage, edges=(), points=()):
    """Crease: the edges become sharp; a point does at an outside corner. -> (Cage, the picks)."""
    edges, points = fb.pick_edges(cage, edges, 0), fb.pick_points(cage, points, 0)
    if not edges and not points:
        raise fc.FormError(tr("Pick edges to make sharp."))
    around, rim = cage.around(), {p for e in cage.rim() for p in e}
    if any(p not in rim or len(around[p]) != 1 for p in points):
        raise fc.FormError(tr("Only a point at an outside corner can be made sharp by itself. Pick edges."))
    out = cage.copy()
    out.creases |= _lines(cage, edges)
    out.corners |= set(points)
    return fb.done(out), fb.picked(points, edges)


def uncrease(cage, edges=(), points=()):
    """UnCrease: sharp edges and corners become smooth again. -> (Cage, the picks)."""
    edges, points = fb.pick_edges(cage, edges, 0), fb.pick_points(cage, points, 0)
    lines = _lines(cage, edges)
    if not (lines & cage.creases or set(points) & cage.corners):
        raise fc.FormError(tr("Nothing that is picked is creased."))
    out = cage.copy()
    out.creases -= lines
    out.corners -= set(points)
    return fb.done(out), fb.picked(points, edges)


# -------------------------------------------------------------------- Freeze, UnFreeze
def _held_by(cage, points, edges, faces):
    points, edges = fb.pick_points(cage, points, 0), fb.pick_edges(cage, edges, 0)
    faces = fb.pick_faces(cage, faces, 0)
    out = set(points) | {p for e in edges for p in e} | {p for n in faces for p in cage.faces[n]}
    if not out:
        raise fc.FormError(tr("Pick faces or edges first."))
    if edges or faces:  # (the surface there also follows the points one face further)
        core = {p for e in edges for p in e} | {p for n in faces for p in cage.faces[n]}
        near = fb.touching(cage, core)
        out |= {p for n in near for p in cage.faces[n]}
        out |= {p for p, side in cage.tees.items() if near.intersection(cage.edges()[side])}
    return out


def freeze(cage, points=(), edges=(), faces=()):
    """Freeze: no tool moves the surface of these faces or edges: their points and those of the faces
    round them stay. -> (Cage, the picks)."""
    out = cage.copy()
    out.frozen |= _held_by(cage, points, edges, faces)
    return out, fb.picked(points, fb.pick_edges(cage, edges, 0), faces)


def unfreeze(cage, points=(), edges=(), faces=(), everything=False):
    """UnFreeze: what Freeze did for the same picks, or everything. -> (Cage, the picks)."""
    free = set(cage.frozen) if everything else _held_by(cage, points, edges, faces)
    if not free & cage.frozen:
        raise fc.FormError(tr("Nothing in this form is frozen.") if not cage.frozen
                           else tr("Nothing that is picked is frozen."))
    out = cage.copy()
    out.frozen -= free
    return out, fb.picked(points, fb.pick_edges(cage, edges, 0), faces)


# -------------------------------------------------------------------- Slide Edge
def _next_to(face, p):
    i = face.index(p)
    return face[i - 1], face[(i + 1) % len(face)]


def _inward(cage, face, p, at):
    """The step from corner p into the face, `at` of the way along both its sides there."""
    before, after = _next_to(face, p)
    here = cage.points[p]
    step = at * (cage.points[before] - here) + at * (cage.points[after] - here)
    if len(face) == 4:
        far = cage.points[face[(face.index(p) + 2) % 4]]
        step = step + at * at * (far + here - cage.points[before] - cage.points[after])
    return step


def slide_edge(cage, edges, at=0.5):
    """Slide Edge: the edges move along the cage towards the neighbouring ones: 0.5 half way, below 0
    to the other side. -> (Cage, the edges)."""
    edges = fb.pick_edges(cage, edges)
    at = fb.number(at, "The place", -1, 1)  # no-tr
    if not 1e-3 <= abs(at) <= 1 - 1e-3:
        raise fc.FormError(tr("Choose a place between 0 and 1, or between -1 and 0: at 1 the edge would "
                           "lie on its neighbour."))  # fmt: skip
    ways, chosen, rim, steps = fb.ways_of(cage), set(edges), set(cage.rim()), {}
    for a, b in fb.directed(edges).values():
        way = (a, b) if at > 0 else (b, a)
        if way not in ways and fc.edge(a, b) in rim:
            way = way[::-1]  # (a rim has one side only)
        if way not in ways:
            raise fc.FormError(tr("The neighbouring edge ends in a T point there. Slide it the other way."))
        face = cage.faces[ways[way]]
        for p in way:
            other = next(q for q in _next_to(face, p) if q not in way) if len(face) > 3 else (
                next(q for q in face if q not in way))  # fmt: skip
            step = (_inward(cage, face, p, abs(at)) if fc.edge(p, other) in chosen
                    else abs(at) * (cage.points[other] - cage.points[p]))  # fmt: skip
            steps.setdefault(p, []).append(step)
    if not set(steps) - cage.frozen:
        raise fc.FormError(tr("These edges are frozen. UnFreeze them first."))
    places = {p: cage.points[p] + np.mean(some, axis=0) for p, some in steps.items()}
    return fb.done(fb.moved(cage, places)), fb.picked(edges=edges)


def beside(cage, edges, back=False):
    """For the arrow of Slide Edge and Bevel Edge: (the middle of an edge on the smooth surface, the way to
    the edge beside it, how far that is), or None. back: the edge on the other side; the way still points
    from there, as Slide Edge counts below 0 on that side."""
    from . import form_script

    a, b = next(iter(fb.directed(fb.pick_edges(cage, edges)).values()))
    ways = fb.ways_of(cage)
    way = (b, a) if back else (a, b)
    if way not in ways:  # (a rim has one side only)
        way = way[::-1]
    if way not in ways:
        return None
    face = cage.faces[ways[way]]
    others = [next(q for q in _next_to(face, p) if q not in way) if len(face) > 3 else
              next(q for q in face if q not in way) for p in way]  # fmt: skip
    step = cage.points[others].mean(axis=0) - cage.points[list(way)].mean(axis=0)
    far = float(np.linalg.norm(step))
    if far < 1e-9:
        return None
    places = form_script.Places(cage)
    middle = places.of("edges")[places.edge_names.index(fc.edge(a, b))]
    return middle, (-step if back else step) / far, far


# -------------------------------------------------------------------- Bevel Edge
def bevel_edge(cage, edges, at=0.5, segments=1):
    """Bevel Edge: each edge gives way to two beside it, `at` of the way to their neighbours, with
    `segments` flat faces between. Where three or more meet a face of its own lies between them. A
    line that ends inside the form ends at its last point. -> (Cage, the faces between)."""
    chosen = set(fb.pick_edges(cage, edges))
    at = fb.number(at, "The bevel location", 0.001, 0.999)  # no-tr
    count = fb.whole(segments, "The number of segments", 1, 50)  # no-tr
    cage = fb.without_tees(cage, fb.touching(cage, {p for e in chosen for p in e}))
    there = cage.edges()
    if any(e not in there or len(there[e]) != 2 for e in chosen):
        raise fc.FormError(tr("An edge with a face on one side only cannot be bevelled."))
    points, made = [p for p in cage.points], {}
    rim, around, ends = {p for e in cage.rim() for p in e}, cage.around(), {}
    for e in chosen:
        for p in e:
            ends[p] = ends.get(p, 0) + 1
    kept = {p for p, n in ends.items() if n == 1 and p not in rim}  # a line ends there: it stays

    def new(name, place):
        if name not in made:
            points.append(place)
            made[name] = len(points) - 1
        return made[name]

    def on(p, q):  # the point beside p on the edge to q
        return new((p, q), points[p] * (1 - at) + points[q] * at)

    have = {}  # (face, p): what the face gets for its corner p, in its own order
    for p in ends:
        for n in around[p]:
            face = cage.faces[n]
            before, after = _next_to(face, p)
            cut = fc.edge(before, p) in chosen, fc.edge(p, after) in chosen
            if all(cut):
                have[(n, p)] = [new((p, "in", n), points[p] + _inward(cage, face, p, at))]
            elif any(cut):
                have[(n, p)] = [on(p, after if cut[0] else before)]
            elif p in kept:
                have[(n, p)] = [p]
            else:
                have[(n, p)] = [on(p, before), on(p, after)]
    crossing = at >= 0.5 and any(name[::-1] in made for name in made if len(name) == 2)
    if at >= 0.5:
        for n, face in enumerate(cage.faces):
            inner = [p for p in face if have.get((n, p), [p])[0] == made.get((p, "in", n), -1)]
            crossing = crossing or any(fc.edge(p, q) in there for p in inner for q in inner if p != q)
    if crossing:
        raise fc.FormError(tr("Two of the edges are only one face apart, so the new ones would cross. "
                           "Choose a bevel location below 0.5."))  # fmt: skip
    faces = [[q for p in face for q in have.get((n, p), [p])] for n, face in enumerate(cage.faces)]
    legs, open_at, creases = {}, {}, set(cage.creases) - chosen
    sharp = {}
    for e in cage.creases | set(cage.rim()):
        for p in e:
            sharp[p] = sharp.get(p, 0) + 1
    held = {p for p in ends if p in cage.corners or sharp.get(p, 0) > 2}  # (they stay sharp)

    def row(p, left, right):
        """The places between the two new edges at the point p."""
        out = [left]
        for i in range(1, count):
            t = i / count
            if p not in kept:
                name = (p, left, right, i) if left < right else (p, right, left, count - i)
                out.append(new(("row", *name), points[left] * (1 - t) + points[right] * t))
            elif 2 * i == count:
                out.append(p)
            else:
                far, s = (left, 2 * t) if t < 0.5 else (right, 2 - 2 * t)
                out.append(new(("leg", p, far, i), points[far] * (1 - s) + points[p] * s))
        return [*out, right]

    for a, b in sorted(chosen):
        one, two = there[(a, b)]
        if cage.faces[one][(cage.faces[one].index(a) + 1) % len(cage.faces[one])] != b:
            one, two = two, one  # (`one` runs from a to b)
        low = row(a, have[(one, a)][0], have[(two, a)][0])
        high = row(b, have[(one, b)][0], have[(two, b)][0])
        for i in range(count):
            middle = 2 * i + 1 == count
            faces.append([high[i], low[i], *([a] if middle and a in kept else ()), low[i + 1],
                          high[i + 1], *([b] if middle and b in kept else ())])  # fmt: skip
        for p, line in ((a, low[::-1]), (b, high)):
            if p in kept:
                half = (count + 1) // 2
                for leg in (line[:half], line[::-1][:half]):
                    legs.setdefault(p, []).append([x for x in leg if x != p])
            else:
                open_at.setdefault(p, []).append(line)
            if p in held and (a, b) in cage.creases:
                creases |= {fc.edge(x, y) for x, y in zip(line, line[1:])}
        if (a, b) in cage.creases:
            creases |= {fc.edge(low[0], high[0]), fc.edge(low[-1], high[-1])}
    between = len(faces)
    for p, lines in open_at.items():  # the face of its own where the strips do not fit together
        lines = lines + [[q for q in have[(n, p)]][::-1] for n in around[p] if len(have[(n, p)]) == 2]
        if len(lines) == 1:
            continue  # (one strip that ends at a rim)
        after = {}
        for line in lines:
            for x, y in zip(line, line[1:]):
                after[x] = y
        if p in rim:
            first = [x for x in after if x not in set(after.values())]
            if len(first) == 1:
                last = first[0]
                while last in after:
                    last = after[last]
                after[last] = first[0]
        elif len(lines) == 2 and {lines[0][0], lines[0][-1]} == {lines[1][0], lines[1][-1]}:
            continue  # (the line goes straight on)
        x = min(after)
        loop = [x]
        while after.get(loop[-1], x) != x and len(loop) <= len(after):
            loop.append(after[loop[-1]])
        if len(loop) != len(after):
            raise fc.FormError(tr("These edges cannot be bevelled together. Bevel some of them first."))
        faces.append(loop)
    tees = _legs(cage, faces, legs, have, dict(cage.tees), {x: name for name, x in made.items()})
    for a, b in cage.creases - chosen:  # what a creased edge that stays is made of now
        if a in ends or b in ends:
            line = {a, b, made.get((a, b)), made.get((b, a))}
            line |= {x for p, q in ((a, b), (b, a)) for leg in legs.get(p, ())
                     if leg and leg[0] == made.get((p, q)) for x in leg}  # fmt: skip
            creases |= {fc.edge(x, y) for f in faces for x, y in zip(f, f[1:] + f[:1])
                        if x in line and y in line}  # fmt: skip
    out, _number = fb.rebuild(cage, faces, np.array(points), creases, tees)
    fb.done(out, tr("These edges cannot be bevelled together. Bevel some of them, then the others."))
    return out, fb.picked(faces=range(len(cage.faces), between))


def _legs(cage, faces, legs, have, tees, names):
    """A line of bevelled edges that ends at p: the new points on the edges beside p lie on a side of
    the faces beyond, as T points. Where both faces at such an edge have some, all become corners."""
    there, on = cage.edges(), {}  # on: {(p, q): (the face beyond, the points from p on)}
    for p, both in legs.items():
        for leg in both:
            q = names[leg[0]][1]
            beyond = next((n for n in there[fc.edge(p, q)] if have[(n, p)] == [p]), None)
            if beyond is None:
                raise fc.FormError(tr("The line of edges ends at a point with only two edges. Pick the "
                                   "edge after it too."))  # fmt: skip
            on[(p, q)] = (beyond, leg[::-1])
    for (p, q), (n, line) in on.items():
        face = faces[n]
        i = face.index(p)
        ahead = _next_to(cage.faces[n], p)[1] == q
        if (q, p) in on and on[(q, p)][0] != n:
            face[i + 1 : i + 1] = line if ahead else ()
            face[i:i] = () if ahead else line[::-1]
            continue
        side = fc.edge(p, _next_to(face, p)[1 if ahead else 0])
        tees.update({x: side for x in line})
    return tees


# -------------------------------------------------------------------- Thicken
def thicken(cage, thickness, kind="sharp", direction=None, faces=None):
    """Thicken: every body gets a second surface `thickness` mm away (below 0: inwards), measured at
    each point along the outward direction there, or along `direction`. An open body's rims are
    joined by a straight face with sharp edges ("sharp"), a rounded one ("soft") or not ("none"); a
    closed body becomes hollow. faces: only the bodies these belong to. Whether the surfaces cross is not looked at, as in Fusion.
    -> (Cage, the faces of the second surface)."""
    thickness = fb.number(thickness, "The thickness", -1e6, 1e6)  # no-tr
    fb.choice(kind, "The kind of edge", THICKEN)  # no-tr
    if abs(thickness) < 1e-6:
        raise fc.FormError(tr("The thickness must not be 0."))
    if faces is not None:
        chosen = set(fb.pick_faces(cage, faces))
        bodies = [(chosen.isdisjoint(body), body) for body in cage.bodies()]
        if any(rest for rest, _body in bodies):
            from . import form_tools as ft

            mine, others = (ft.part(cage, sorted(n for rest, body in bodies if rest == other for n in body))[0]
                            for other in (False, True))  # fmt: skip
            made, after = thicken(mine, thickness, kind, direction)
            return ft.join(others, made), fb.picked(
                faces=[n + len(others.faces) for n in after["faces"]])  # fmt: skip
    outward, count = fb.normals(cage), len(cage.points)
    step, rim, around = outward * thickness, cage.rim(), cage.around()
    outer = [thickness > 0] * len(cage.faces)
    if direction is None:
        if (np.linalg.norm(outward, axis=1) < 0.5).any():
            raise fc.FormError(tr("The form is folded flat at a point, so it has no outside there. Pull "
                               "it open first, or thicken along an axis."))  # fmt: skip
    else:
        direction = fb.vector(direction, tr("The axis"))
        step = np.tile(direction * thickness, (count, 1))
        rim_faces = {cage.edges()[e][0] for e in rim}
        for body in cage.bodies():
            if not rim_faces.intersection(body):
                raise fc.FormError(tr("A closed body can only be thickened along its own surface. "
                                   "Choose Normal."))  # fmt: skip
            area = sum(np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0) / 2
                       for p in (cage.points[list(cage.faces[n])] for n in body))  # fmt: skip
            along = float(np.dot(area, direction)) * thickness
            if abs(along) <= 1e-9 * abs(thickness) * max(1.0, float(np.linalg.norm(area))):
                raise fc.FormError(tr("The axis lies along the surface. Choose one that leaves it."))
            for n in body:
                outer[n] = along > 0
    second = [tuple(p + count for p in f) for f in cage.faces]
    faces = [f[::-1] if out else f for f, out in zip(cage.faces, outer)]
    faces += [f if out else f[::-1] for f, out in zip(second, outer)]

    def twice(edges):
        return {*edges, *((a + count, b + count) for a, b in edges)}

    creases, corners = twice(cage.creases), {*cage.corners, *(p + count for p in cage.corners)}
    if kind != "none" and rim:
        ways, sharp = fb.ways_of(cage), {}
        for a, b in cage.creases | set(rim):
            sharp[a], sharp[b] = sharp.get(a, 0) + 1, sharp.get(b, 0) + 1
        on_rim = {p for e in rim for p in e}
        for e in rim:
            a, b = e if e in ways else e[::-1]
            if outer[ways[(a, b)]]:
                faces.append((b + count, a + count, a, b))
            else:
                faces.append((b, a, a + count, b + count))
        if kind == "sharp":
            creases |= twice(rim)
            creases |= {(p, p + count) for p in on_rim
                        if p in cage.corners or len(around[p]) == 1 or sharp[p] > 2}  # fmt: skip
        else:
            corners = {p for p in corners if p % count not in on_rim}
    tees = {**cage.tees, **{p + count: (a + count, b + count) for p, (a, b) in cage.tees.items()}}
    out = fc.Cage(np.vstack([cage.points, cage.points + step]), faces, creases, corners, tees,
                  cage.frozen, cage.symmetry,
                  {**cage.knots, **{(a + count, b + count): k for (a, b), k in cage.knots.items()}})  # fmt: skip
    fb.done(out, tr("Two parts of the form touch in one point there. Join them or take them apart, then "
            "thicken."))  # fmt: skip
    return out, fb.picked(faces=range(len(cage.faces), 2 * len(cage.faces)))
