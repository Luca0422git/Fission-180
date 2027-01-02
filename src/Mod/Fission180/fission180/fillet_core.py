# SPDX-License-Identifier: LGPL-2.1-or-later
"""The maths of Fusion's Fillet / Chamfer options that one PartDesign feature cannot hold:
radius sets, Chord Length, Variable radius, Rule Fillet's choice of edges, Full Round,
chamfer sets. No FreeCAD, no Qt (unit tested: Fission180Tests/unit/test_fillet_core.py);
fillet_sets.py builds the geometry, fillet_ui.py is the dialog.

The step's settings ("spec") are a plain dict, saved as JSON on the step:

  kind          "fillet" | "chamfer"
  mode          "fillet" | "rule" | "full_round"      (Fusion's Type; chamfer: "fillet")
  corner        "rolling_ball" (fillet) | "chamfer" (chamfer)
  sets          one dict per row of Fusion's selection box (its "+" adds one):
      fillet     {"count", "radius_type": constant|chord|variable|asymmetric, "radius",
                  "chord", "start", "end",
                  "points": [[position 0..1, radius(, run)], ...]: a radius point on run
                  `run` of the set (0 when left out; runs(): connected edges),
                  "distance", "distance2", "flip": Asymmetric's two distances (how far
                  the round runs onto each face) and which face gets Distance 1,
                  "tangent_chain": True: edges tangent to a picked edge are rounded with
                  it (Fusion's default; a setting of each set, as in Fusion's API)}
      chamfer    {"count", "chamfer_type": equal|two|angle, "distance", "distance2",
                  "angle", "flip"}
      full_round {"count": 3, "chain": true}  (side face, centre face, side face; chain: the
                 centre's smoothly joined faces too)
                 "count" is how many of the step's picks (in order) belong to the set.
                 A Variable or Asymmetric set that goes on without an edge that is gone
                 (some_picks.py) also has "was", what it remembers of itself with all its edges
                 (runs_note(), or {"sides": [...]}), and "here", which of those it has now.
  rule          "all" | "between"   (Rule Fillet: every edge of the faces / features in
                the first box, or only the edges shared by the two boxes)
  rounds        Rule Fillet rounds outside (convex) edges
  fillets       Rule Fillet fills inside (concave) edges
  radius        Rule Fillet's radius
"""

import json
import math
from .i18n import tr

KINDS = ("fillet", "chamfer")
MODES = (
    ("fillet", tr("Fillet")),
    ("rule", tr("Rule Fillet")),
    ("full_round", tr("Full Round Fillet")),
)
RADIUS_TYPES = (
    ("constant", tr("Constant")),
    ("chord", tr("Chord Length")),
    ("variable", tr("Variable")),
    ("asymmetric", tr("Asymmetric")),
)
RULES = (("all", tr("All Edges")), ("between", tr("Between Faces/Features")))
CHAMFER_TYPES = ("equal", "two", "angle")
TINY = 1e-9
POINT_GAP = 1e-3  # two radius points closer than this (of the edge's length) are one point


class SetError(ValueError):
    """The settings cannot make a fillet / chamfer; the message says why and what to do."""


# -- Chord Length -----------------------------------------------------------------------------
def chord_radius(chord, turn):
    """The radius of the round whose chord is `chord` on an edge where the faces' normals turn
    by `turn` (radians: 90 degrees on a box edge, 60 on a hexagon's).

    A round is an arc tangent to both faces; it turns by the same angle as the normals, so its
    chord (the straight distance between the two lines where it meets the faces, Fusion's
    "Chord Length") is 2 R sin(turn / 2)."""
    chord = float(chord)
    if chord <= 0:
        raise SetError(tr("The chord length must be more than 0 mm."))
    half = math.sin(float(turn) / 2.0)
    if half < 1e-6:
        raise SetError(tr("The faces at this edge are tangent: there is nothing to round."))
    return chord / (2.0 * half)


def radius_chord(radius, turn):
    """The chord of a round of `radius` (inverse of chord_radius)."""
    return 2.0 * float(radius) * math.sin(float(turn) / 2.0)


# -- Variable radius --------------------------------------------------------------------------
def variable_points(start, end, mids=()):
    """[(position, radius), ...] from 0 (the start of the edge) to 1 (its end), the points in
    between sorted by position (Fusion sorts them from start to end whatever order they were
    added in). Raises SetError for a radius of 0 or less, a position outside 0..1, or two
    points on one spot."""
    points = [(0.0, float(start))]
    inner = sorted((float(p), float(r)) for p, r in (mids or ()))
    for position, radius in inner:
        if not 0.0 < position < 1.0:
            raise SetError(
                tr("A radius point's position must be between 0 (start) and 1 (end); "
                "{position} is not.", position="%g" % (position),)
            )
        if position - points[-1][0] < POINT_GAP:
            raise SetError(
                tr("Two radius points are at the same place (position {position}). Move or remove one.", position="%g" % (position),)
            )
        points.append((position, radius))
    if 1.0 - points[-1][0] < POINT_GAP:
        raise SetError(tr("A radius point sits on the end of the edge. Move it or remove it."))
    points.append((1.0, float(end)))
    for position, radius in points:
        if radius <= 0:
            if position == 0.0:
                raise SetError(tr("The start radius must be more than 0 mm."))
            if position == 1.0:
                raise SetError(tr("The end radius must be more than 0 mm."))
            raise SetError(
                tr("The radius at position {position} must be more than 0 mm.", position="%g" % position)
            )
    return points


def law(points, position):
    """The radius at `position` (0..1), straight between the points (the kernel then rounds
    the law off smoothly through them)."""
    position = min(1.0, max(0.0, float(position)))
    for (p0, r0), (p1, r1) in zip(points, points[1:]):
        if position <= p1 + TINY:
            if p1 - p0 < TINY:
                return r1
            return r0 + (r1 - r0) * (position - p0) / (p1 - p0)
    return points[-1][1]


def split_plan(lengths, points):
    """How a chain of edges (lengths in order from the chain's start) is cut so every radius
    point lies on a corner between two pieces, and the radius of each piece at its two ends.

    Returns (cuts, pieces):
      cuts    [(edge index, fraction along that edge from its chain-start end)] for each
              point in between that is not already on a corner of the chain;
      pieces  [(edge index, s0, s1, r0, r1)] in chain order: each piece of an edge, its
              start / end position on the chain (0..1) and the radius there."""
    total = float(sum(lengths))
    if total <= TINY:
        raise SetError(tr("The edge has no length."))
    bounds = [0.0]
    for length in lengths:
        bounds.append(bounds[-1] + float(length) / total)
    bounds[-1] = 1.0
    cuts = []
    pieces = []
    for index in range(len(lengths)):
        a, b = bounds[index], bounds[index + 1]
        span = b - a
        marks = [a]
        for position, _radius in points[1:-1]:
            if a + POINT_GAP * 0.5 < position < b - POINT_GAP * 0.5:
                cuts.append((index, (position - a) / span if span > TINY else 0.0))
                marks.append(position)
        marks.append(b)
        for s0, s1 in zip(marks, marks[1:]):
            pieces.append((index, s0, s1, law(points, s0), law(points, s1)))
    return cuts, pieces


# -- Variable radius on several edges: runs of connected edges ------------------------------------
def point_run(point):
    """The run (runs()) a radius point is on: [position, radius] is on run 0, [position,
    radius, k] on run k."""
    try:
        return int(point[2]) if len(point) > 2 else 0
    except (TypeError, ValueError):
        return 0


def run_points(points, run):
    """[(position, radius)] of the radius points on run `run`."""
    return [(float(p[0]), float(p[1])) for p in points or () if point_run(p) == run]


def runs(edges):
    """A Variable set's edges grouped into runs: edges that follow on end to end, as far as a
    free end or a corner where the path forks (three or more of the set's edges meet there).
    `edges`: [(a, b, length)] in the order they were picked, a and b ids of the edge's own
    first and last vertex (anything hashable). A run is oriented so that its first edge in
    that order runs its own way (Fusion: position 0 is the start of the picked edge) and
    starts at the free end behind that edge; a loop (the three top edges of a triangular
    prism, a slot's rim, a circle) starts at that edge's first vertex and returns to it.

    [{"edges": [(edge index, reversed)], "vertices": [v0, ..., vn] along the run,
      "bounds": [0, ..., 1] their positions by length, "closed": True for a loop (vn is v0),
      "length": the run's length}], in the order of their first edge. Raises SetError for a
    run without length."""
    adjacent = {}
    for i, (a, b, _length) in enumerate(edges):
        adjacent.setdefault(a, []).append(i)
        adjacent.setdefault(b, []).append(i)

    def after(vertex, current):
        """The one other edge at `vertex` (None at a free end or a fork)."""
        around = adjacent.get(vertex, [])
        if len(around) != 2:
            return None
        others = [i for i in around if i != current]
        return others[0] if others else None

    taken, out = set(), []
    for first in range(len(edges)):
        if first in taken:
            continue
        taken.add(first)
        path = [(first, False)]
        start, at = edges[first][0], edges[first][1]
        # (an edge that closes on itself, a circle: a loop of one)
        closed = start == at and len(adjacent.get(start, [])) == 2
        current = first
        while not closed:
            nxt = after(at, current)
            if nxt is None:
                break
            if nxt == first:
                closed = at == start
                break
            if nxt in taken:
                break
            a, b = edges[nxt][0], edges[nxt][1]
            reverse = a != at
            path.append((nxt, reverse))
            taken.add(nxt)
            current, at = nxt, (a if reverse else b)
        if not closed:
            current, at = first, start
            while True:
                nxt = after(at, current)
                if nxt is None or nxt in taken:
                    break
                a, b = edges[nxt][0], edges[nxt][1]
                reverse = b != at  # it ends at `at` going the run's way
                path.insert(0, (nxt, reverse))
                taken.add(nxt)
                current, at = nxt, (b if reverse else a)
        vertices = []
        for i, reverse in path:
            a, b = edges[i][0], edges[i][1]
            if not vertices:
                vertices.append(b if reverse else a)
            vertices.append(a if reverse else b)
        total = float(sum(edges[i][2] for i, _r in path))
        if total <= TINY:
            raise SetError(tr("The edge has no length."))
        bounds, at_length = [0.0], 0.0
        for i, _reverse in path:
            at_length += float(edges[i][2])
            bounds.append(at_length / total)
        bounds[-1] = 1.0
        out.append(
            {
                "edges": path,
                "vertices": vertices,
                "bounds": bounds,
                "closed": bool(closed),
                "length": total,
            }
        )
    return out


SMOOTH_LOOP = (
    tr("These edges run all the way round smoothly (a closed loop with no corner "
    "where it starts): its start and end are one spot, so the Start and End "
    "Radius must be the same. Make them equal (radius points can still change "
    "the radius along it), or start at a corner.")
)


def run_laws(start, end, points, found, smooth=()):
    """The radius law of each run of a Variable set (variable_points' form): Start Radius at
    the run's start, End Radius at its end, the run's own radius points between, straight
    with length between them. Every corner has one radius, so the round never steps at a
    corner: a run that starts or ends at a fork an earlier run has a radius at already (three
    picked edges at a box's corner) takes that radius there. A loop returns to its start: at
    a corner there (the triangle's top) its first and last edge meet with the Start and the
    End Radius, as rounds of two sets meet; where it goes on smoothly (`smooth`: ids of such
    vertices; a circle, a slot's rim) a step cannot be built (OpenCASCADE makes the whole
    loop the Start Radius), so Start and End must be the same there (SetError)."""
    laws, known = [], {}
    for k, run in enumerate(found):
        first, last = run["vertices"][0], run["vertices"][-1]
        if run["closed"]:
            r0, r1 = float(start), float(end)
            if first in smooth and abs(r0 - r1) > 1e-9:
                raise SetError(SMOOTH_LOOP)
        else:
            r0 = known.get(first, float(start))
            r1 = r0 if last == first else known.get(last, float(end))
        found_law = variable_points(r0, r1, run_points(points, k))
        laws.append(found_law)
        for vertex, position in zip(run["vertices"], run["bounds"]):
            if vertex not in known:
                known[vertex] = law(found_law, position)
    return laws


# -- a Variable set that lost one of its edges ----------------------------------------------------
def runs_note(found, picked):
    """What a Variable set remembers of its runs, to go on with the same radii when one of its edges
    is gone. `picked`: how many of the edges were picked (the first ones; the others go on smoothly
    from those: Tangent Chain). {"runs": [[begin, end, is it a loop]]: None for the set's own Start /
    End Radius, [run, position] where an earlier run gives the radius (a fork), "begin" for an end that
    is its begin; "picks": [[run, position at the edge's first vertex, at its last one, and where the edges that
    go on smoothly from it end, beyond its first and beyond its last vertex]]}. Round a loop the
    positions go on below 0 and above 1."""
    known, ends, picks = {}, [], [None] * picked
    for k, run in enumerate(found):
        path, bounds, closed = run["edges"], run["bounds"], run["closed"]
        first, last, count = run["vertices"][0], run["vertices"][-1], len(path)
        if closed:
            ends.append([None, None, True])
        else:
            ends.append([known.get(first), "begin" if last == first else known.get(last), False])
        for vertex, position in zip(run["vertices"], bounds):
            known.setdefault(vertex, [k, position])
        for at, (i, reverse) in enumerate(path):
            if i >= picked:
                continue
            reach = []
            for step in (-1, 1):
                j, far = at + step, bounds[at + (step > 0)]
                while (closed or 0 <= j < count) and abs(j - at) < count:
                    if path[j % count][0] < picked:
                        break
                    far = bounds[j % count + (step > 0)] + j // count
                    j += step
                reach.append(far)
            ways = -1 if reverse else 1
            picks[i] = [k] + [bounds[at], bounds[at + 1]][::ways] + reach[::ways]
    return {"runs": ends, "picks": picks}


def laws_kept(start, end, points, was, kept, found, smooth=()):
    """(runs, their laws) of a Variable set that lost some of its edges: every edge that is left has the
    radii it had on its run, whatever runs they make now. `was`: runs_note() of the whole set; `kept`:
    {edge index: its entry of was["picks"]} of the picked edges among those of `found` (runs()). A run
    of `found` is cut where two radii meet (at the corner a loop began at)."""
    whole = []
    for k, (begin, stop, _loop) in enumerate(was["runs"]):
        r0 = law(whole[begin[0]], begin[1]) if begin else float(start)
        if stop == "begin":
            r1 = r0
        else:
            r1 = law(whole[stop[0]], stop[1]) if stop else float(end)
        whole.append(variable_points(r0, r1, run_points(points, k)))

    def radius(k, position):
        inside = -TINY <= position <= 1.0 + TINY
        return law(whole[k], position if inside else position % 1.0)

    loops = {k for k, ends in enumerate(was["runs"]) if ends[2]}
    runs_now, laws = [], []
    for run in found:
        radii = []  # of each edge, the run's way: [(position on the edge, radius)]
        for span in _spans(run, kept, loops):
            k, p, q = span or (0, 0.0, 0.0)  # (None: only edges that go on smoothly from others)
            inner = [
                ((position + turn - p) / (q - p), r)
                for position, r in whole[k]
                for turn in (-1, 0, 1)
                if abs(q - p) > TINY
            ]
            inner = sorted((f, r) for f, r in inner if TINY < f < 1 - TINY)
            radii.append([(0.0, radius(k, p))] + inner + [(1.0, radius(k, q))])
        for part, edges in _parts(run, radii, smooth):
            found_law = []
            for at, marks in enumerate(edges):
                low, high = part["bounds"][at], part["bounds"][at + 1]
                for f, r in marks:
                    position = low + f * (high - low)
                    if not found_law or position - found_law[-1][0] > POINT_GAP * 0.5:
                        found_law.append((position, r))
            found_law[-1] = (1.0, found_law[-1][1])
            runs_now.append(part)
            laws.append(bends(found_law))
    return runs_now, laws


def bends(marks):
    """The marks of a law without those on the straight line between the ones beside them."""
    out = list(marks)
    for at in range(len(out) - 2, 0, -1):
        (p0, r0), (p, r), (p1, r1) = out[at - 1 : at + 2]
        if abs(r0 + (r1 - r0) * (p - p0) / (p1 - p0) - r) <= 1e-9:
            del out[at]
    return out


def _parts(run, radii, smooth):
    """[(run, the radii of its edges)]: `run` cut at the corners where the radius of one edge ends and
    another one begins (`radii`: laws_kept)."""
    count, closed = len(radii), run["closed"]
    steps = [
        at
        for at in range(0 if closed else 1, count)
        if abs(radii[at - 1][-1][1] - radii[at][0][1]) > 1e-9
    ]
    if any(run["vertices"][at] in smooth for at in steps):
        raise SetError(SMOOTH_LOOP)
    if not steps:
        return [(run, radii)]
    begins = steps if closed else [0] + steps
    out = []
    for n, begin in enumerate(begins):
        stop = begins[n + 1] if n + 1 < len(begins) else (begins[0] + count if closed else count)
        places = [at % count for at in range(begin, stop)]
        lengths = [run["bounds"][at + 1] - run["bounds"][at] for at in places]
        bounds = [0.0]
        for length in lengths:
            bounds.append(bounds[-1] + length / sum(lengths))
        bounds[-1] = 1.0
        part = {
            "edges": [run["edges"][at] for at in places],
            "vertices": [run["vertices"][at] for at in places] + [run["vertices"][places[-1] + 1]],
            "bounds": bounds,
            "closed": closed and len(begins) == 1,
            "length": run["length"] * sum(lengths),
        }
        out.append((part, [radii[at] for at in places]))
    return out


def _spans(run, kept, loops):
    """[(run it was on, position at its begin, at its end)] of each edge of `run`, going the run's way:
    a picked edge's own; those that go on smoothly from it share what went on from it before, or what
    was between it and the next picked edge of the same old run. `loops`: the old runs that were loops.
    """
    path, bounds, closed = run["edges"], run["bounds"], run["closed"]
    count, spans, reach = len(path), [None] * len(path), {}
    for at, (i, reverse) in enumerate(path):
        if i in kept:
            k, a, b, before, after = kept[i]
            spans[at] = (k, b, a) if reverse else (k, a, b)
            reach[at] = (after, before) if reverse else (before, after)
    for at in sorted(reach):
        for step in (1, -1):
            group, j = [], at + step
            while (closed or 0 <= j < count) and len(group) < count and spans[j % count] is None:
                group.append(j % count)
                j += step
            if not group:
                continue
            k, begin, stop = spans[at]
            near, far = (stop, reach[at][1]) if step > 0 else (begin, reach[at][0])
            if step > 0 and (closed or j < count):  # (up to the next picked edge)
                other, onto, off = spans[j % count]
                way = 1 if stop > begin else -1
                if k in loops and way * (onto - near) <= TINY:
                    onto, off = onto + way, off + way
                if other == k and way * (off - onto) > 0 and way * (onto - near) > TINY:
                    far = onto
            length = sum(bounds[j + 1] - bounds[j] for j in group)
            for j in group:
                share = bounds[j + 1] - bounds[j]
                to = near + (far - near) * share / length
                spans[j] = (k, near, to) if step > 0 else (k, to, near)
                near, length = to, length - share or 1.0
    return spans


def points_anew(points, was, here, found):
    """[index of the radius point, the run it is on now] of a set that is to be one of the edges it has
    (its dialog was opened): the points on runs that kept all their edges. `here`: which of the picks
    in `was` it has; `found`: the runs those make."""
    out = []
    for now, run in enumerate(found):
        old = {was["picks"][here[i]][0] for i, _reverse in run["edges"] if i < len(here)}
        if len(old) != 1:
            continue
        k = old.pop()
        if all(j in here for j, pick in enumerate(was["picks"]) if pick[0] == k):
            out += [[n, now] for n, point in enumerate(points) if point_run(point) == k]
    return out


def vertex_radius(found, laws, vertex):
    """The radius the laws give at a vertex of the runs, or None."""
    for run, one in zip(found, laws):
        for v, position in zip(run["vertices"], run["bounds"]):
            if v == vertex:
                return law(one, position)
    return None


# -- Asymmetric: which face gets Distance 1 -----------------------------------------------------
def d1_faces(edges, reference, kept=None):
    """The face of each edge of an Asymmetric set that Distance 1 is measured on (Distance 2
    on the other). `edges`: [(a, b, (face, face))] in the order they were picked (vertex ids,
    face ids: anything hashable); `reference(i)`: the face edge i takes when nothing else
    decides (its reference face; with Flip the other one).

    Distance 1 stays on the same side along edges that follow on: next to an edge already
    decided (a vertex in common) it goes on the face they share when that one has Distance 1
    there, on the edge's other face when the shared face has Distance 2 (round the top of a
    triangular prism: all on the top, or all on the sides). An edge apart from those goes on
    a face an edge decided before has Distance 1 on (two separate top edges of a box: both
    on the top), else on its reference face. `kept`: {edge: its face} decided already (a set that
    lost an edge goes on as it was). Returns [face id] per edge."""
    chosen = [(kept or {}).get(i) for i in range(len(edges))]
    touching = {}
    for i, (a, b, _faces) in enumerate(edges):
        touching.setdefault(a, []).append(i)
        touching.setdefault(b, []).append(i)

    def other(i, face):
        x, y = edges[i][2]
        return y if face == x else x

    def apart(i):
        faces = edges[i][2]
        for face in chosen:
            if face is not None and face in faces:
                return face
        for j, face in enumerate(chosen):  # a face an edge before has Distance 2 on
            if face is not None and other(j, face) in faces:
                return other(i, other(j, face))
        return reference(i)

    for seed in sorted(range(len(edges)), key=lambda i: chosen[i] is None):
        if seed not in (kept or {}):
            if chosen[seed] is not None:
                continue
            chosen[seed] = apart(seed)
        todo = [seed]
        while todo:
            i = todo.pop(0)
            a, b, _faces = edges[i]
            for vertex in (a, b):
                for j in touching.get(vertex, []):
                    if chosen[j] is not None:
                        continue
                    faces = edges[j][2]
                    if chosen[i] in faces:
                        chosen[j] = chosen[i]
                    elif other(i, chosen[i]) in faces:
                        chosen[j] = other(j, other(i, chosen[i]))
                    else:
                        chosen[j] = apart(j)
                    todo.append(j)
    return chosen


# -- Rule Fillet --------------------------------------------------------------------------------
def rule_keeps(convex, rounds=True, fillets=True):
    """Rule Fillet's Rounds / Fillets: rounds are outside (convex) edges, fillets inside
    (concave) ones."""
    return bool(rounds) if convex else bool(fillets)


def shared_edges(first, second):
    """Edge names in both lists (Between Faces/Features), in the first list's order."""
    other = set(second)
    out = []
    for name in first:
        if name in other and name not in out:
            out.append(name)
    return out


# -- Chamfer Distance and Angle as two distances --------------------------------------------
def angle_distance2(distance, angle, gamma):
    """The distance on the other face of a Distance and Angle chamfer: the bevel leaves the
    measured face at `angle` (degrees) and meets the other face, which makes the corner's
    angle `gamma` (radians, 90 degrees on a box edge) with it. In the triangle of the edge
    and the two lines the bevel ends on (law of sines): d2 = d1 sin(a) / sin(gamma + a)."""
    a = math.radians(float(angle))
    if not 0.0 < a < math.pi:
        raise SetError(tr("The angle must be between 0° and 180°."))
    if a + float(gamma) >= math.pi - 1e-9:
        raise SetError(
            tr("At {angle}° the bevel never reaches the face on the other side of the edge. "
            "Use an angle below {most}° here.", angle="%g" % float(angle), most="%g" % round(180.0 - math.degrees(float(gamma)), 2))
        )
    return float(distance) * math.sin(a) / math.sin(float(gamma) + a)


# -- Full Round ------------------------------------------------------------------------------
def full_round_radius(width):
    """A full round between two parallel side faces `width` apart is a half circle."""
    if width <= TINY:
        raise SetError(tr("The side faces touch: there is no centre face to round."))
    return float(width) / 2.0


# -- the cross-section of a blend --------------------------------------------------------------
def section(kind, gamma, size1, size2=None):
    """The cross-section of a fillet / chamfer, in the plane across the edge: the corner at
    (0, 0), the first face along +x, the second face along the direction at `gamma` (the
    angle of the wedge the blend fills, radians: 90 degrees on a box edge).

    chamfer: `size1` along the first face, `size2` along the second, joined by a line.
    fillet:  radius `size1`: the arc tangent to both faces. It touches each face
             R / tan(gamma / 2) from the corner; its centre is R / sin(gamma / 2) from the
             corner, on the line that halves the wedge.
    conic:   Asymmetric: the round touches the first face `size1` from the corner and the
             second `size2` from it, tangent to both (conic()).

    {"p1", "p2": where the blend meets the two faces; "middle": the arc's point nearest the
    corner (fillet, conic); "center" (fillet); "weight" (conic); "area": what the blend
    removes or adds per unit of edge length}. fillet_section.py sweeps it along the edge."""
    gamma = float(gamma)
    size1 = float(size1)
    size2 = size1 if size2 is None else float(size2)
    if not TINY < gamma < math.pi - TINY:
        raise SetError(tr("The two faces do not meet at a corner here."))
    if size1 <= 0 or size2 <= 0:
        raise SetError(tr("The size must be more than 0 mm."))
    across = (math.cos(gamma), math.sin(gamma))
    if kind == "conic":
        return conic(gamma, size1, size2)
    if kind == "chamfer":
        return {
            "p1": (size1, 0.0),
            "p2": (size2 * across[0], size2 * across[1]),
            "area": 0.5 * size1 * size2 * math.sin(gamma),
        }
    radius = size1
    reach = radius / math.tan(gamma / 2.0)
    far = radius / math.sin(gamma / 2.0)
    half = (math.cos(gamma / 2.0), math.sin(gamma / 2.0))
    return {
        "p1": (reach, 0.0),
        "p2": (reach * across[0], reach * across[1]),
        "center": (far * half[0], far * half[1]),
        "middle": ((far - radius) * half[0], (far - radius) * half[1]),
        # the kite corner - p1 - centre - p2 less the slice of the disc inside it
        "area": reach * radius - radius * radius * (math.pi - gamma) / 2.0,
    }


def conic(gamma, d1, d2):
    """The cross-section of an Asymmetric round (Fusion's Radius Type Asymmetric: a distance
    on each face): the corner at (0, 0), the first face along +x, the second at `gamma`.

    OpenCASCADE builds circular rounds only. Which curve meets the faces tangentially at d1
    and d2 is a choice (a family of conics does): this one is the circular round that meets
    both faces at the same distance d, stretched along each face to d1 and d2 (an affine
    map that keeps the corner and both faces). So it is a conic of the same fullness as a
    round: the rational quadratic Bezier curve p1 - corner - p2 with the middle weight
    sin(gamma / 2) (a circle's arc for d1 = d2: the same round as a fillet of radius
    d tan(gamma / 2), radius d on a box edge), and on a 90 degree edge a quarter of the
    ellipse whose half axes are d1 and d2, its centre at (d1, d2).

    {"p1", "p2", "weight", "middle": the curve's point at t = 1/2, "area": between the
    corner and the curve, (tan(g/2) - tan(g/2)^2 (pi - g) / 2) d1 d2: the round's area with
    d1 = d2 = d stretched by d1 d2 / d^2; (1 - pi/4) d1 d2 on a box edge}."""
    gamma, d1, d2 = float(gamma), float(d1), float(d2)
    if not TINY < gamma < math.pi - TINY:
        raise SetError(tr("The two faces do not meet at a corner here."))
    if d1 <= 0 or d2 <= 0:
        raise SetError(tr("A distance must be more than 0 mm."))
    weight = math.sin(gamma / 2.0)
    p1 = (d1, 0.0)
    p2 = (d2 * math.cos(gamma), d2 * math.sin(gamma))
    t = math.tan(gamma / 2.0)
    return {
        "p1": p1,
        "p2": p2,
        "weight": weight,
        "middle": conic_point(p1, p2, weight, 0.5),
        "area": (t - t * t * (math.pi - gamma) / 2.0) * d1 * d2,
    }


def equal_distance_radius(distance, gamma):
    """The radius of the Asymmetric round with both distances `distance` on an edge whose
    wedge angle is `gamma` (radians): the circular round that meets each face `distance` from
    the edge, conic() with d1 = d2: distance tan(gamma / 2) (the distance itself on a 90
    degree edge)."""
    gamma = float(gamma)
    if not TINY < gamma < math.pi - TINY:
        raise SetError(tr("The two faces do not meet at a corner here."))
    return float(distance) * math.tan(gamma / 2.0)


def conic_ellipse(gamma, d1, d2):
    """The ellipse conic() lies on, in the section's frame (corner at (0, 0), face 1 along
    +x, face 2 at `gamma`): {"center": (x, y), "major": unit (x, y) of its long axis, "a",
    "b": its half axes (a >= b)}. The circle that meets both faces 1 from the corner (centre
    (1, R), R = tan(gamma / 2)) under the map L that keeps the corner and stretches face 1 by
    d1 and face 2 by d2: L = [[d1, (d2 - d1) cot(gamma)], [0, d2]]; its half axes are R times
    L's singular values. A circle (a = b) when d1 = d2. (A B-spline of the same curve is
    exact too, but OpenCASCADE integrates the volume of a solid swept from it only to about
    1e-5: an ellipse's exactly.)"""
    gamma, d1, d2 = float(gamma), float(d1), float(d2)
    radius = math.tan(gamma / 2.0)
    k = (d2 - d1) * math.cos(gamma) / math.sin(gamma)
    center = (d1 + k * radius, d2 * radius)
    # L L^T = [[d1^2 + k^2, k d2], [k d2, d2^2]]: its eigenvalues are the singular values^2
    p, q, r = d1 * d1 + k * k, k * d2, d2 * d2
    mean, half = (p + r) / 2.0, math.sqrt(((p - r) / 2.0) ** 2 + q * q)
    big, small = mean + half, max(mean - half, 0.0)
    if abs(q) > 1e-15:
        major = (q, big - p)
    elif p >= r:
        major = (1.0, 0.0)
    else:
        major = (0.0, 1.0)
    length = math.hypot(*major)
    return {
        "center": center,
        "major": (major[0] / length, major[1] / length),
        "a": radius * math.sqrt(big),
        "b": radius * math.sqrt(small),
    }


def conic_point(p1, p2, weight, t, corner=(0.0, 0.0)):
    """The point at t (0 at p1, 1 at p2) of the rational quadratic Bezier curve p1 - corner -
    p2 with the corner's weight `weight` (conic()). Works for 2D and 3D tuples."""
    a, b, c = (1.0 - t) ** 2, 2.0 * t * (1.0 - t) * weight, t * t
    total = a + b + c
    return tuple((a * x + b * y + c * z) / total for x, y, z in zip(p1, corner, p2))


# -- the settings ------------------------------------------------------------------------------
def new_set(kind="fillet", mode="fillet", like=None):
    """A new row of the selection box: Fusion gives it the values of the row before."""
    if kind == "chamfer":
        row = {
            "count": 0,
            "chamfer_type": "equal",
            "distance": 1.0,
            "distance2": 1.0,
            "angle": 45.0,
            "flip": False,
        }
    elif mode == "full_round":
        # "chain": the faces that carry on smoothly from the centre face are rounded with it
        row = {"count": 0, "chain": True}
    else:
        row = {
            "count": 0,
            "radius_type": "constant",
            "radius": 1.0,
            "chord": 1.0,
            "start": 1.0,
            "end": 1.0,
            "points": [],
            "distance": 1.0,
            "distance2": 1.0,
            "flip": False,
            "tangent_chain": True,
        }
    if like:
        for key, value in like.items():
            if key in row and key not in ("count", "points"):
                row[key] = value
    return row


def point_option(option):
    """("pt" or "at", k) of a radius point's radius ("pt0") or position ("at0"), else None."""
    if option[:2] in ("pt", "at") and option[2:].isdigit():
        return option[:2], int(option[2:])
    return None


def set_option(row, option, value):
    """Put a value a parameter drives into a row: "radius", "start", "pt0"..."""
    point = point_option(option)
    if point is None:
        row[option] = value
        return
    kind, k = point
    points = row.get("points", [])
    if k < len(points):
        points[k][1 if kind == "pt" else 0] = value


def moved_formulas(formulas, row, came_from):
    """`formulas` ({(row, option): text}) after the radius points of `row` were sorted, added to
    or taken away: point k was point came_from[k] (None: new)."""
    out = {}
    for (r, option), text in formulas.items():
        point = point_option(option) if r == row else None
        if point is None:
            out[(r, option)] = text
        elif point[1] in came_from:
            out[(r, "%s%d" % (point[0], came_from.index(point[1])))] = text
    return out


def default_spec(kind="fillet"):
    return {
        "kind": kind,
        "mode": "fillet",
        "corner": "chamfer" if kind == "chamfer" else "rolling_ball",
        "sets": [new_set(kind)],
        "rule": "all",
        "rounds": True,
        "fillets": True,
        "radius": 1.0,
    }


def check_spec(spec):
    """Raise SetError when the settings are not usable (unknown names, counts that do not add
    up to the picks): a hand-edited or damaged file, never the dialog's own settings."""
    kind = spec.get("kind")
    # no-tr: begin
    if kind not in KINDS:
        raise SetError("Unknown blend %r." % (kind,))
    mode = spec.get("mode", "fillet")
    if mode not in [m for m, _l in MODES]:
        raise SetError("Unknown fillet type %r." % (mode,))
    if kind == "chamfer" and mode != "fillet":
        raise SetError("A chamfer has no %s." % dict(MODES)[mode])
    if spec.get("rule", "all") not in [r for r, _l in RULES]:
        raise SetError("Unknown rule %r." % (spec.get("rule"),))
    for row in spec.get("sets", []):
        if int(row.get("count", 0)) < 0:
            raise SetError("A selection set has a negative number of picks.")
        if kind == "chamfer":
            if row.get("chamfer_type", "equal") not in CHAMFER_TYPES:
                raise SetError("Unknown chamfer type %r." % (row.get("chamfer_type"),))
        elif mode == "fillet":
            if row.get("radius_type", "constant") not in [t for t, _l in RADIUS_TYPES]:
                raise SetError("Unknown radius type %r." % (row.get("radius_type"),))
    # no-tr: end
    return spec


def split_refs(spec, refs):
    """The step's picks (one flat list, saved in one link) cut into the rows: [[refs], ...]."""
    out, at = [], 0
    for row in spec.get("sets", []):
        count = max(0, int(row.get("count", 0)))
        out.append(list(refs[at : at + count]))
        at += count
    return out


def join_refs(groups):
    """The rows' picks as one flat list plus each row's count (the inverse of split_refs)."""
    flat, counts = [], []
    for group in groups:
        flat.extend(group)
        counts.append(len(group))
    return flat, counts


def needs_step(spec, groups=None):
    """True when the settings need Fission 180's own fillet step: FreeCAD's Fillet / Chamfer
    holds one constant size for every picked edge (one row, Tangent Chain on)."""
    if spec.get("kind") == "chamfer":
        if groups is not None:
            return len([g for g in groups if g]) > 1
        return len(spec.get("sets", [])) > 1
    if spec.get("mode", "fillet") != "fillet":
        return True
    rows = spec.get("sets", [])
    if groups is not None:
        rows = [row for row, group in zip(rows, groups) if group]
    if len(rows) > 1:
        return True
    return any(
        row.get("radius_type", "constant") != "constant" or not row.get("tangent_chain", True)
        for row in rows
    )


def dumps(spec):
    return json.dumps(spec, sort_keys=True)


def loads(text, kind="fillet"):
    """The settings saved on a step (defaults filled in for keys an older Fission 180 did not
    write)."""
    spec = default_spec(kind)
    try:
        data = json.loads(text or "{}")
    except Exception:
        data = {}
    if isinstance(data, dict):
        spec.update(data)
    rows = []
    for row in spec.get("sets") or []:
        merged = new_set(spec.get("kind", kind), spec.get("mode", "fillet"))
        merged.update(row if isinstance(row, dict) else {})
        if spec.get("mode") == "full_round":  # saved before 2026-12-22: the one face alone
            merged["chain"] = bool(isinstance(row, dict) and row.get("chain", False))
        rows.append(merged)
    spec["sets"] = rows
    return spec
