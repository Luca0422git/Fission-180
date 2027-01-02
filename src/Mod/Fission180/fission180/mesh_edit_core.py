# SPDX-License-Identifier: LGPL-2.1-or-later
"""Direct Edit of a mesh body and the face group tools (MESH tab), without FreeCAD or Qt
(unit tested). Spec and sources: docs/fission180/parity/mesh.md, "Direct Edit".

Fusion's Direct Edit (MESH > MODIFY > Direct Edit) opens an environment where single faces
(triangles) of a mesh body are picked with the Mesh Selection Palette (Paint, Window or Free
Form selection, a brush size, Faces or Face Groups, Select Back Faces; Grow, Shrink, Invert,
Expand To Face Group, Expand To Connected) and changed: deleted, erased and filled, made a
face group, turned over, moved or smoothed. Finish Direct Edit keeps it all as one step in
the timeline (Fusion's mesh base feature).

Fission 180 keeps that step's edits as a list (one JSON text per edit) and plays them again on
the body as the step before leaves it, so the step stays one timeline step that can be
opened again; the picked faces of each edit are kept by their centres (as Erase and Fill
does), so they are found again after an earlier change where they still exist.

A mesh here is the plain lists of mesh_core: points [(x, y, z)], facets [(a, b, c)]
counter-clockwise seen from outside, and one face group number per facet. A big one
(mesh_core.MANY_FACETS) is kept in numpy arrays instead, which every edit replaces and never
writes into: a copy of the state then costs nothing, and an edit of a few faces of a million
does not go through all of them in Python. Which faces are picked is worked out in
mesh_near_core."""

import json
import math

from . import mesh_core as core
from .design_units_core import number_in
from .mesh_core import MeshError
from .i18n import known_text, tjoin, tr, trn

# ----------------------------------------------------------------------------- choices
# The Mesh Selection Palette: Fusion's selection types; Direct Edit opens it on Paint.
SELECTION_TYPES = [tr("Paint", about="verb: select by painting over faces"), tr("Window", about="selection type: drag a box"), tr("Free Form")]
DEFAULT_SELECTION = "Paint"
# What a pick takes: single faces or whole face groups (the palette's filter).
SELECT_FILTERS = [tr("Faces"), tr("Face Groups")]
DEFAULT_FILTER = "Faces"
# Brush Size: the brush scales with the body (Fusion's slider); Fission 180's slider runs from
# 0.5 % to 50 % of the body's size, 5 % at first (the Erase and Fill brush).
BRUSH_FRACTION = 0.05
BRUSH_RANGE = (0.005, 0.5)
# Move: Fusion's Move/Copy triad (three arrows, three turn handles) on the picked faces, or one
# arrow along the faces' mean normal (Fission 180's own) or a design axis.
FREE_MOVE = tr("Free Move")
MOVE_DIRECTIONS = [FREE_MOVE, tr("Normal", about="direction: at right angles to a face"), "X", "Y", "Z"]
DEFAULT_SMOOTHNESS = core.DEFAULT_SMOOTHNESS  # Fusion's Smooth: 0 .. 1, 0.02

OPS = ("delete", "erase_fill", "group", "reverse", "move", "smooth")
OP_NAMES = {
    "delete": tr("Delete"),
    "erase_fill": tr("Erase and Fill"),
    "group": tr("Create Face Group"),
    "reverse": tr("Reverse Normal"),
    "move": tr("Move"),
    "smooth": tr("Smooth"),
}
NOTHING_LEFT = tr("That is every face of the body: there is nothing left to fill from.")
NO_FILL = tr("The erased area could not be filled: pick a smaller area.")
NO_INNER = tr("The picked area has no inner corners to smooth: pick a bigger area (Grow).")
LAPLACE = (0.5,)  # one move half-way to the neighbours' middle per round (the rim is fixed)


# ----------------------------------------------------------------------------- the working mesh
class EditState:
    """The mesh a Direct Edit works on: points, facets and one face group per facet."""

    def __init__(self, points, facets, groups=None):
        self._quantum = None
        if hasattr(facets, "dtype") or len(facets) >= core.MANY_FACETS:
            import numpy as np

            self.points = np.asarray(points, dtype=float).reshape(-1, 3)
            self.facets = np.asarray(facets, dtype=np.int64).reshape(-1, 3)
            if groups is None or len(groups) != len(self.facets):
                groups = np.zeros(len(self.facets), dtype=np.int64)
            self.groups = np.asarray(groups, dtype=np.int64)
            return
        self.points = [tuple(p) for p in points]
        self.facets = [tuple(f) for f in facets]
        groups = list(groups) if groups else []
        if len(groups) != len(self.facets):
            groups = [0] * len(self.facets)
        self.groups = groups

    def many(self):
        """Kept in numpy arrays (never written into, only replaced)."""
        return hasattr(self.facets, "dtype")

    def copy(self):
        twin = EditState.__new__(EditState)
        same = (lambda some: some) if self.many() else list
        twin.points, twin.facets = same(self.points), same(self.facets)
        twin.groups = same(self.groups)
        twin._quantum = self._quantum
        return twin

    def as_lists(self):
        """(points, facets, groups) as plain lists, whatever they are kept in."""
        if not self.many():
            return self.points, self.facets, self.groups
        return (
            list(map(tuple, self.points.tolist())),
            list(map(tuple, self.facets.tolist())),
            self.groups.tolist(),
        )

    def size(self):
        return core.diagonal(self.points) if len(self.points) else 0.0

    def quantum(self):
        """How close a kept face centre must be to count as the same face (worked out once,
        from the body the edits start on)."""
        if self._quantum is None:
            self._quantum = max(1e-6 * max(self.size(), 1.0), 1e-9)
        return self._quantum

    def result_groups(self):
        """The face groups to keep on the body: none when every face is in one group."""
        if self.many():
            one = not len(self.groups) or (self.groups == self.groups[0]).all()
            return [] if one else self.groups.tolist()
        return list(self.groups) if core.group_count(self.groups) > 1 else []

    def centres(self, indices):
        if self.many():
            return self.points[self.facets[indices]].mean(axis=1)
        return [core.centroid(self.points, self.facets[i]) for i in indices]

    def find(self, picks):
        """(facet indices, picks lost) of kept face centres."""
        if not picks or not len(self.facets):
            return [], len(picks or [])
        return core.find_facets(self.points, self.facets, [tuple(p) for p in picks], self.quantum())

    def compact(self):
        """Points no facet uses are left out (the facets keep their order)."""
        self.points, self.facets = core.compact(self.points, self.facets)


# ----------------------------------------------------------------------------- edits as text
def _picks(centres):
    """The centres of picked faces as an edit keeps them."""
    if hasattr(centres, "dtype"):
        return (centres.round(9) + 0.0).tolist()
    return [_rounded(p) for p in centres]


def _rounded(values, digits=9):
    return [round(float(v), digits) for v in values]


def make_edit(op, picks, **params):
    """One edit as a dict: the operation, the picked faces' centres and its values."""
    if op not in OPS:
        raise MeshError(tr("Unknown edit: {op}", op=op))
    edit = {"op": op, "picks": _picks(picks)}
    if op == "move":
        edit["vector"] = _rounded(params.get("vector", (0.0, 0.0, 0.0)))
        turn = params.get("turn") or (0.0, 0.0, 0.0)
        if core.length(turn) > 1e-9:
            # turned about the axis `turn` through `centre`, as many degrees as it is long,
            # then moved by the vector
            edit["turn"], edit["centre"] = _rounded(turn), _rounded(params["centre"])
    elif op == "smooth":
        edit["smoothness"] = float(params.get("smoothness", DEFAULT_SMOOTHNESS))
    elif op == "erase_fill":
        edit["fill"] = params.get("fill", "Uniform")
        if edit["fill"] not in core.ERASE_FILL_TYPES:
            edit["fill"] = "Uniform"
        edit["density"] = float(params.get("density", core.ERASE_DENSITY))
        edit["even"] = True  # (see patched; an edit saved before 2026-12-22 has none)
    return edit


def encode(edit):
    return json.dumps(edit, sort_keys=True, separators=(",", ":"))


def decode(text):
    """The edit kept as text, or None when it cannot be read (a damaged file)."""
    try:
        edit = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(edit, dict) or edit.get("op") not in OPS:
        return None
    picks = edit.get("picks") or []
    try:
        edit["picks"] = [tuple(float(c) for c in p) for p in picks if len(p) == 3]
    except (TypeError, ValueError):
        return None
    return edit


def moved(edit, point, vector):
    """The edit on a body that was moved: `point` and `vector` move a place and a direction."""
    edit = dict(edit, picks=[point(p) for p in edit.get("picks") or []])
    if "vector" in edit:
        edit["vector"] = list(vector(edit["vector"]))
    if "turn" in edit:
        edit["turn"] = list(vector(edit["turn"]))
        edit["centre"] = list(point(edit["centre"]))
    return edit


def one_turn(x, y, z):
    """The turns about X, then Y, then Z (degrees; Move/Copy's three angles) as one turn: its
    axis, as long as its degrees."""
    q = (1.0, 0.0, 0.0, 0.0)
    for axis, degrees in enumerate((x, y, z)):
        half = math.radians(float(degrees)) / 2.0
        r = [math.cos(half), 0.0, 0.0, 0.0]
        r[axis + 1] = math.sin(half)
        q = (
            r[0] * q[0] - r[1] * q[1] - r[2] * q[2] - r[3] * q[3],
            r[0] * q[1] + r[1] * q[0] + r[2] * q[3] - r[3] * q[2],
            r[0] * q[2] - r[1] * q[3] + r[2] * q[0] + r[3] * q[1],
            r[0] * q[3] + r[1] * q[2] - r[2] * q[1] + r[3] * q[0],
        )
    if q[0] < 0:
        q = tuple(-c for c in q)
    size = math.sqrt(q[1] ** 2 + q[2] ** 2 + q[3] ** 2)
    if size < 1e-12:
        return (0.0, 0.0, 0.0)
    return core.scale(q[1:], math.degrees(2.0 * math.atan2(size, q[0])) / size)


def describe(edit, unit="mm"):
    """'Move: 12 faces, 0, 0, 2 mm' for the dialog's list of edits, in the design's `unit`."""
    count = len(edit.get("picks") or [])
    said = [trn("{edit}: {n} face", "{edit}: {n} faces", count, edit=OP_NAMES.get(edit["op"], edit["op"]))]
    if edit["op"] == "move":
        x, y, z = edit.get("vector", (0.0, 0.0, 0.0))
        if unit == "mm":
            said.append("%s mm" % ", ".join(_short(v) for v in (x, y, z)))
        else:
            said.append("%s %s" % (", ".join(number_in(v, unit) for v in (x, y, z)), unit))
        if "turn" in edit:
            said.append(tr("turned {angle} deg", angle=_short(core.length(edit["turn"]))))
    elif edit["op"] == "smooth":
        said.append(tr("smoothness {amount}", amount=_short(edit.get("smoothness", DEFAULT_SMOOTHNESS))))
    elif edit["op"] == "erase_fill":
        said.append(known_text(edit.get("fill", "Uniform")))
    return tjoin(", ", said)


def _short(value):
    text = "%.3f" % float(value)
    text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


# ----------------------------------------------------------------------------- playing edits
def apply(state, edit):
    """Play one edit on `state` (changed in place). Returns how many of its picked faces were
    not found (the body changed before the step). Raises MeshError when the edit cannot be
    done on what was found (the dialog says why and leaves the edit out)."""
    which, lost = state.find(edit.get("picks") or [])
    if not len(which):
        return lost
    op = edit["op"]
    if op == "delete":
        delete_facets(state, which)
    elif op == "reverse":
        reverse_facets(state, which)
    elif op == "group":
        new_group(state, which)
    elif op == "move":
        move_facets(state, which, tuple(edit.get("vector") or (0.0, 0.0, 0.0)),
                    edit.get("turn"), edit.get("centre"))
    elif op == "smooth":
        smooth_facets(state, which, float(edit.get("smoothness", DEFAULT_SMOOTHNESS)))
    elif op == "erase_fill":
        erase_and_fill(
            state,
            which,
            edit.get("fill", "Uniform"),
            float(edit.get("density", core.ERASE_DENSITY)),
            bool(edit.get("even")),
        )
    return lost


def replay(state, edits):
    """Play the edits in order; an edit that cannot be done any more is skipped. Returns
    (picked faces lost, [indices of the edits skipped])."""
    lost = 0
    skipped = []
    for index, edit in enumerate(edits):
        try:
            lost += apply(state, edit)
        except MeshError:
            skipped.append(index)
    return lost, skipped


# ----------------------------------------------------------------------------- the operations
def delete_facets(state, which):
    """Delete: the faces go, the hole they leave stays open."""
    if state.many():
        kept = _others(state, which)
        if not kept.any():
            raise MeshError(tr("That is every face of the body: delete the body instead."))
        state.facets, state.groups = state.facets[kept], state.groups[kept]
        state.compact()
        return
    gone = set(which)
    if len(gone) >= len(state.facets):
        raise MeshError(tr("That is every face of the body: delete the body instead."))
    state.facets = [f for i, f in enumerate(state.facets) if i not in gone]
    state.groups = [g for i, g in enumerate(state.groups) if i not in gone]
    state.compact()


def _others(state, which):
    """A yes or no for each facet: not one of `which` (numpy)."""
    import numpy as np

    kept = np.ones(len(state.facets), dtype=bool)
    kept[which] = False
    return kept


def reverse_facets(state, which):
    """Reverse Normal of single faces: each picked face turned over."""
    state.facets = core.flip(state.facets, which)


def new_group(state, which):
    """Create Face Group: the picked faces (joined or not) become one new face group.
    Returns its number."""
    if state.many():
        number = int(state.groups.max()) + 1 if len(state.groups) else 0
        groups = state.groups.copy()
        groups[which] = number
        state.groups = groups
        return number
    number = (max(state.groups) + 1) if state.groups else 0
    chosen = set(which)
    state.groups = [number if i in chosen else g for i, g in enumerate(state.groups)]
    return number


def points_of(facets, which):
    found = set()
    for i in which:
        found.update(facets[i])
    return found


def move_facets(state, which, vector, turn=None, centre=None):
    """Move: the corners of the picked faces turn (about the axis `turn` through `centre`, as
    many degrees as it is long) and move by `vector`; the faces around them stretch, so the
    body stays joined."""
    degrees = core.length(turn) if turn else 0.0
    if core.length(vector) < 1e-12 and degrees < 1e-9:
        return
    if state.many():
        _move_many(state, which, vector, turn if degrees >= 1e-9 and centre else None, centre)
        return
    moved = points_of(state.facets, which)
    points = state.points
    if degrees >= 1e-9 and centre:
        axis = core.unit(turn)
        for i in moved:
            points[i] = core.add(centre, core.rotate(core.sub(points[i], centre), axis, degrees))
    for i in moved:
        points[i] = core.add(points[i], vector)


def _move_many(state, which, vector, turn, centre):
    """move_facets of a big mesh: the same sums as mesh_core.rotate and add."""
    import numpy as np

    moved = np.unique(state.facets[which])
    at = state.points[moved]
    if turn is not None:
        angle = math.radians(core.length(turn))
        c, s = math.cos(angle), math.sin(angle)
        k, middle = np.array(core.unit(turn)), np.array(centre, dtype=float)
        at = at - middle
        along = (k[0] * at[:, 0] + k[1] * at[:, 1] + k[2] * at[:, 2]) * (1.0 - c)
        at = middle + (at * c + np.cross(k, at) * s + k * along[:, None])
    points = state.points.copy()
    points[moved] = at + np.array(vector, dtype=float)
    state.points = points


def boundary_points(facets, which):
    """Corners of the picked faces that a face outside the pick (or an open edge) also
    touches: they stay put when the region is smoothed, so it stays joined to the rest."""
    chosen = set(which)
    inside = points_of(facets, which)
    border = set()
    for i, facet in enumerate(facets):
        if i not in chosen:
            border.update(p for p in facet if p in inside)
    for u, v in core.boundary_edges([facets[i] for i in which]):
        # an edge of the pick on one picked face only: on the rim of the pick or of a hole
        border.add(u)
        border.add(v)
    return border


def smooth_facets(state, which, smoothness):
    """Smooth a region: the picked faces' inner corners move towards the middle of their
    neighbours (rounds of Laplace smoothing, as many as Smooth's Smoothness gives); the rim of
    the region stays where it is, so the body neither shrinks nor comes apart there (the
    whole-body Smooth uses Taubin's non-shrinking smoothing instead, which keeps bumps the
    size of a picked region). Returns how many corners moved."""
    rounds = core.smooth_iterations(smoothness)
    if state.many():
        return _smooth_many(state, which, rounds)
    inner = sorted(points_of(state.facets, which) - boundary_points(state.facets, which))
    if not inner:
        raise MeshError(NO_INNER)
    if rounds <= 0:
        return 0
    neighbours = {i: set() for i in inner}
    chosen = set(which)
    for index in chosen:
        a, b, c = state.facets[index]
        for p, q, r in ((a, b, c), (b, c, a), (c, a, b)):
            if p in neighbours:
                neighbours[p].add(q)
                neighbours[p].add(r)
    points = list(state.points)
    for _round in range(rounds):
        for factor in LAPLACE:
            new = {}
            for i in inner:
                ring = neighbours[i]
                if not ring:
                    continue
                sx = sy = sz = 0.0
                for j in ring:
                    pj = points[j]
                    sx += pj[0]
                    sy += pj[1]
                    sz += pj[2]
                n = float(len(ring))
                p = points[i]
                new[i] = (
                    p[0] + factor * (sx / n - p[0]),
                    p[1] + factor * (sy / n - p[1]),
                    p[2] + factor * (sz / n - p[2]),
                )
            for i, p in new.items():
                points[i] = p
    state.points = points
    return len(inner)


def _smooth_many(state, which, rounds):
    """smooth_facets of a big mesh: the same rounds, all inner corners at once."""
    import numpy as np

    picked = state.facets[which]
    a, b = picked.reshape(-1), picked[:, (1, 2, 0)].reshape(-1)
    fixed = np.zeros(len(state.points), dtype=bool)
    outside = _others(state, which)
    fixed[state.facets[outside].reshape(-1)] = True
    # an edge of the pick on one picked face only: on the rim of the pick or of a hole
    alone = core.open_places(picked)
    fixed[a[alone]] = fixed[b[alone]] = True
    inner = np.unique(a)
    inner = inner[~fixed[inner]]
    if not len(inner):
        raise MeshError(NO_INNER)
    if rounds <= 0:
        return 0
    one, other = np.concatenate([a, b]), np.concatenate([b, a])
    ours = ~fixed[one]
    pair = np.unique(one[ours] * len(state.points) + other[ours])  # (each neighbour once)
    one, other = pair // len(state.points), pair % len(state.points)
    begin = np.searchsorted(one, inner)
    count = np.diff(np.append(begin, len(one)))[:, None].astype(float)
    points = state.points.copy()
    for _round in range(rounds):
        for factor in LAPLACE:
            middle = np.add.reduceat(points[other], begin, axis=0) / count
            points[inner] += factor * (middle - points[inner])
    state.points = points
    return len(inner)


def _drop_degenerate_tagged(facets, tags):
    seen = set()
    out, out_tags = [], []
    for facet, tag in zip(facets, tags):
        a, b, c = facet
        if a == b or b == c or a == c:
            continue
        key = tuple(sorted(facet))
        if key in seen:
            continue
        seen.add(key)
        out.append(facet)
        out_tags.append(tag)
    return out, out_tags


def rim_loops(facets, edges=None):
    """The holes of `facets` as point loops running the way the faces around them do (as
    mesh_core.boundary_loops gives them), also where those faces do not agree on their
    winding (some were turned over with Reverse Normal): the open edges are chained
    without their direction, and each loop then runs the way most of its faces wind it.
    `edges`: boundary_edges(facets) when the caller has them."""
    if edges is None:
        edges = core.boundary_edges(facets)
    if not edges:
        return []
    directed = set(edges)
    near = {}
    for u, v in edges:
        near.setdefault(u, []).append(v)
        near.setdefault(v, []).append(u)
    used = set()
    loops = []
    for u0, v0 in edges:
        key = (u0, v0) if u0 < v0 else (v0, u0)
        if key in used:
            continue
        loop = [u0]
        used.add(key)
        prev, current = u0, v0
        closed = False
        for _guard in range(len(edges) + 1):
            if current == u0:
                closed = True
                break
            loop.append(current)
            step = None
            for nxt in near.get(current, ()):
                k = (current, nxt) if current < nxt else (nxt, current)
                if k not in used and nxt != prev:
                    step = nxt
                    used.add(k)
                    break
            if step is None:
                # only the edge back to the start is left
                k = (current, u0) if current < u0 else (u0, current)
                if u0 in near.get(current, ()) and k not in used:
                    used.add(k)
                    closed = True
                break
            prev, current = current, step
        if not closed or len(loop) < 3:
            continue
        pairs = list(zip(loop, loop[1:] + loop[:1]))
        forward = sum(1 for a, b in pairs if (a, b) in directed)
        if forward * 2 < len(pairs):
            loop = loop[::-1]
        loops.append(loop)
    return loops


def gap_loops(facets, kept):
    """The loops round what is erased from a big mesh: `kept` says yes or no for each facet
    (numpy). They are rim_loops of the facets kept without those the whole body had already,
    found by looking at the facets round the gap only."""
    import numpy as np

    n = int(facets.max()) + 1
    whole = core.open_places(facets)
    gone = facets[~kept]
    touched = np.zeros(n, dtype=bool)
    touched[gone.reshape(-1)] = True
    beside = np.flatnonzero((touched[facets].sum(axis=1) > 1) & kept)

    def keys(some):
        u, v = some.reshape(-1), some[:, (1, 2, 0)].reshape(-1)
        return np.minimum(u, v) * n + np.maximum(u, v)

    # the edges of the facets gone that one facet kept still has
    key = keys(facets[beside])
    cut = np.flatnonzero(np.isin(key, keys(gone)))
    _keys, first, uses = np.unique(key[cut], return_index=True, return_counts=True)
    cut = cut[first[uses == 1]]
    places = np.union1d(whole[kept[whole // 3]], 3 * beside[cut // 3] + cut % 3)

    def loops(at):
        at = np.asarray(at)
        row, corner = facets[at // 3], at % 3
        line = np.arange(len(at))
        ends = (row[line, corner].tolist(), row[line, (corner + 1) % 3].tolist())
        return rim_loops(None, list(zip(*ends)))

    before = {tuple(sorted(loop)) for loop in loops(whole)}
    return [loop for loop in loops(places) if tuple(sorted(loop)) not in before]


def erase_and_fill(state, which, fill="Uniform", density=core.ERASE_DENSITY, even=True):
    """Erase and Fill: the picked faces go and the gap is closed (Minimal: no new points;
    Uniform: even triangles, finer with a higher Density). Holes the body had stay. The patch
    joins the face group most of the erased faces were in. even: see patched."""
    if state.many() or (even and fill == "Uniform"):
        _erase_many(state, which, fill, density, even)
        return
    gone = set(which)
    if len(gone) >= len(state.facets):
        raise MeshError(NOTHING_LEFT)
    facets = state.facets
    before = {tuple(sorted(loop)) for loop in rim_loops(facets)}
    kept = [f for i, f in enumerate(facets) if i not in gone]
    kept_groups = [g for i, g in enumerate(state.groups) if i not in gone]
    counts = {}
    for i in gone:
        counts[state.groups[i]] = counts.get(state.groups[i], 0) + 1
    patch_group = max(counts, key=lambda g: (counts[g], -g)) if counts else 0
    loops = [loop for loop in rim_loops(kept) if tuple(sorted(loop)) not in before]
    patch = []
    for loop in loops:
        try:
            patch += core.fill_loop(state.points, loop)
        except MeshError:
            continue
    if not patch:
        raise MeshError(NO_FILL)
    start = len(kept)
    joined = kept + patch
    tags = kept_groups + [patch_group] * len(patch)
    points = state.points
    if fill == "Uniform":
        areas = [core.facet_area(points, f) for f in kept] or [1.0]
        mean = sum(areas) / len(areas)
        edge = math.sqrt(core.erase_fill_area(mean, density) / 0.4330127018922193)
        points, joined, _done, tags = core.split_long_edges(
            points, joined, edge, only=range(start, len(joined)), tags=tags
        )
    joined, tags = _drop_degenerate_tagged(joined, tags)
    state.points, state.facets, state.groups = list(points), joined, tags
    state.compact()


def patched(points, facets, kept, fill, density, mean=None, even=False, progress=None):
    """(points, facets, for each the facet it was or a number from len(facets) on, a new one) of
    a mesh (numpy) with the facets that are not `kept` erased and the gap closed. `mean`: the
    mean area of the others when the caller has it. `even`: a Uniform patch is made of even
    triangles (mesh_region_core.remesh_region); without, as in designs saved before 2026-12-22,
    the long thin triangles across the gap are cut until no edge is too long: slivers, and 10 to
    20 times as many as the Density asks for."""
    import numpy as np

    patch, corners = [], core.PointList(points)
    for loop in gap_loops(facets, kept):
        try:
            patch += core.fill_loop(corners, loop)
        except MeshError:
            continue
    if not patch:
        raise MeshError(NO_FILL)
    left = facets[kept]
    joined = np.vstack([left, np.array(patch, dtype=np.int64)])
    origin = np.append(np.flatnonzero(kept), len(facets) + np.arange(len(patch)))
    if fill == "Uniform":
        if mean is None:
            a, b, c = (points[left[:, k]] for k in range(3))
            mean = 0.5 * float(np.linalg.norm(np.cross(b - a, c - a), axis=1).mean())
        edge = math.sqrt(core.erase_fill_area(mean, density) / 0.4330127018922193)
        if even:
            from . import mesh_region_core as region

            points, joined, origin = region.remesh_region(
                points, joined, np.arange(len(joined)) >= len(left),
                np.minimum(origin, len(facets)), edge, uniform=True, progress=progress,
            )
        else:
            points, joined, part = core.split_patch(points, joined, len(left), edge)
            origin = origin[part]
    good = np.sort(core._good_facets(joined))
    return core.compact(points, joined[good]) + (origin[good],)


def _erase_many(state, which, fill, density, even=False):
    """erase_and_fill of a big mesh, and of any with an even patch."""
    import numpy as np

    if not state.many():
        small = state
        state = EditState(np.array(small.points, dtype=float), np.array(small.facets, dtype=np.int64),
                          np.array(small.groups, dtype=np.int64))
        _erase_many(state, which, fill, density, even)
        small.points = [tuple(p) for p in state.points.tolist()]
        small.facets = [tuple(f) for f in state.facets.tolist()]
        small.groups = state.groups.tolist()
        return
    kept = _others(state, which)
    if not kept.any():
        raise MeshError(NOTHING_LEFT)
    numbers, uses = np.unique(state.groups[~kept], return_counts=True)
    group = numbers[np.argmax(uses)]
    points, facets, origin = patched(state.points, state.facets, kept, fill, density, even=even)
    groups = np.append(state.groups, group)[np.minimum(origin, len(state.groups))]
    state.points, state.facets, state.groups = points, facets, groups


# ----------------------------------------------------------------------------- where a move goes
def mean_normal(points, facets, which):
    """The area-weighted normal of the picked faces (unit), or None."""
    total = (0.0, 0.0, 0.0)
    for i in which:
        total = core.add(total, core.facet_normal(points, facets[i]))
    if core.length(total) < 1e-12:
        return None
    return core.unit(total)


def centre_of(points, facets, which):
    """The area-weighted centre of the picked faces, or None."""
    area_sum = 0.0
    acc = (0.0, 0.0, 0.0)
    for i in which:
        area = core.facet_area(points, facets[i])
        acc = core.add(acc, core.scale(core.centroid(points, facets[i]), area))
        area_sum += area
    if area_sum <= 0:
        return None
    return core.scale(acc, 1.0 / area_sum)


def move_vector(direction, distance, normal=None):
    """The move of a Distance along Normal (the picked faces' mean normal), X, Y or Z."""
    distance = float(distance)
    if direction == "X":
        return (distance, 0.0, 0.0)
    if direction == "Y":
        return (0.0, distance, 0.0)
    if direction == "Z":
        return (0.0, 0.0, distance)
    if normal is None:
        raise MeshError(tr("The picked faces have no common direction: move them along X, Y or Z."))
    return core.scale(core.unit(normal), distance)


# ----------------------------------------------------------------------------- face groups
def group_adjacency(facets, groups):
    """{group: {groups sharing an edge with it}}."""
    near = {g: set() for g in core.group_numbers(groups)}
    if len(facets) >= core.MANY_FACETS:
        import numpy as np

        f = np.asarray(facets, dtype=np.int64)
        g = np.asarray(groups, dtype=np.int64)
        u, v = f.reshape(-1), f[:, (1, 2, 0)].reshape(-1)
        key = np.minimum(u, v) * (int(f.max()) + 1) + np.maximum(u, v)
        order = core.fast.order_of(key)
        key, owner = key[order], np.repeat(g, 3)[order]
        # (of the facets on an edge, each and the next: with more than two, every pair)
        for step in range(1, len(key)):
            same = key[step:] == key[:-step]
            if not same.any():
                break
            a, b = owner[step:][same], owner[:-step][same]
            for one, other in np.unique(np.column_stack([a, b])[a != b], axis=0).tolist():
                near[one].add(other)
                near[other].add(one)
        return near
    for owners in core.edge_facets(facets).values():
        gs = {groups[f] for f in owners}
        if len(gs) > 1:
            for g in gs:
                near[g].update(gs - {g})
    return near


def combine_groups(facets, groups, chosen):
    """Combine Face Groups: the chosen groups (two or more, each sharing an edge with
    another one of them, all joined) become one, numbered as the first of them."""
    chosen = list(dict.fromkeys(int(g) for g in chosen))
    if len(chosen) < 2:
        raise MeshError(tr("Pick two or more face groups that touch (click them on the body)."))
    many = hasattr(groups, "dtype")
    present = set(core.group_numbers(groups))
    missing = [g for g in chosen if g not in present]
    if missing:
        raise MeshError(tr("Some picked face groups are no longer on the body: pick them again."))
    near = group_adjacency(facets, groups)
    reached = {chosen[0]}
    todo = [chosen[0]]
    wanted = set(chosen)
    while todo:
        g = todo.pop()
        for h in near.get(g, ()):
            if h in wanted and h not in reached:
                reached.add(h)
                todo.append(h)
    if reached != wanted:
        raise MeshError(
            tr("These face groups do not touch: Combine Face Groups joins face groups that "
            "share an edge. Pick groups next to each other.")
        )
    into = chosen[0]
    if many:
        import numpy as np

        return np.where(np.isin(groups, chosen), into, groups)
    return [into if g in wanted else g for g in groups]


def renumber(groups):
    """Face group numbers 0, 1, 2 ... in the order they first appear (keeps the look stable
    after groups were joined)."""
    if hasattr(groups, "dtype"):
        import numpy as np

        _numbers, first, back = np.unique(groups, return_index=True, return_inverse=True)
        rank = np.empty(len(first), dtype=np.int64)
        rank[np.argsort(first)] = np.arange(len(first))
        return rank[back.reshape(-1)]
    number = {}
    out = []
    for g in groups:
        if g not in number:
            number[g] = len(number)
        out.append(number[g])
    return out
