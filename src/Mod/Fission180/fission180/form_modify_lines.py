# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > MODIFY: Insert Edge, Subdivide, Insert Point (no Qt, no FreeCAD: numpy only).

How Fusion does them: docs/fission180/parity/form-modify.md."""

import numpy as np

from . import form_cage as fc, form_knots, form_modify_base as fb, form_subdiv as fs
from .form_modify_shape import Triangles
from .i18n import tr, trn

MODES = ("simple", "exact")
WHOLE = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))  # a face that is not cut
SLIDE = 0.03  # Exact: how much a place that slides along the surface counts


class _Cuts:
    """Which faces are cut where, and the cage that makes. A four-cornered face is cut across (u:
    along its first side) and along (v: along its second); another one by lines beside one side, or
    from its middle into four-cornered ones."""

    def __init__(self, cage):
        self.cage, self.sides = cage, fb.Sides(cage)
        self.cross = {}  # face: (set of u, set of v)
        self.beside = {}  # other faces: (side, set of t)
        self.star = {}  # other faces: how many pieces each half side gets
        self.lines = set()  # (face, "u" or "v" or "beside", t): the cuts that were asked for

    def cut(self, face, side, t, ask=False):
        """Cut the face through the place t of its side, from there to the far side."""
        t = self._snap(face, side, t)
        if t < fb.EPS or t > 1 - fb.EPS:
            return
        if len(self.cage.faces[face]) != 4:
            raise fc.FormError(tr("The line would have to cross a face that does not have four corners. "
                               "Pick edges further away from it."))  # fmt: skip
        across, value = side % 2, t if side < 2 else 1 - t
        cuts = self.cross.setdefault(face, (set(), set()))[across]
        value = next((x for x in cuts if abs(x - value) < fb.EPS), value)
        cuts.add(value)
        if ask:
            self.lines.add((face, "uv"[across], value))

    def cut_beside(self, face, side, t):
        """A line beside this side, t of the way to the neighbouring edges."""
        count = len(self.cage.faces[face])
        if count == 4:
            self.cut(face, (side + 1) % 4, t, True)
            return
        if face in self.star or self.beside.get(face, (side,))[0] != side:
            raise fc.FormError(trn(
                "A face with {n} corner takes new edges along one side only. Do it one edge at a time.",
                "A face with {n} corners takes new edges along one side only. Do it one edge at a time.",
                count,
            ))  # fmt: skip
        self.beside.setdefault(face, (side, set()))[1].add(t)
        self.lines.add((face, "beside", t))

    def _snap(self, face, side, t):
        key, u, _bank = self.sides.param(face, side, t)
        _key, u0, u1, _bank = self.sides.stretch[(face, side)]
        return (u - u0) / (u1 - u0)

    def on_side(self, face, side):
        """The places along the side where the face's cuts meet it."""
        count = len(self.cage.faces[face])
        if face in self.cross:
            cuts = self.cross[face][side % 2]
            return sorted(t if side < 2 else 1 - t for t in cuts)
        if face in self.star:
            n = 2 * self.star[face]
            return [i / n for i in range(1, n)]
        if face in self.beside:
            first, cuts = self.beside[face]
            if side == (first + 1) % count:
                return sorted(cuts)
            if side == (first - 1) % count:
                return sorted(1 - t for t in cuts)
        return []

    def settle(self, through=False):
        """Cut further faces where two neighbours are cut in different places (a side cannot have T
        points of both); through: every line goes on until the rim or its own beginning."""
        faces_at, most = {}, 60 + 8 * len(self.cage.faces)
        for (face, side), (key, u0, u1, bank) in self.sides.stretch.items():
            faces_at.setdefault((key, bank), []).append((min(u0, u1), max(u0, u1), face, side))
        for _ in range(10 * len(self.cage.faces) + 10):
            wanted = {key: [set(b) for b in banks] for key, banks in self.sides.used.items()}
            for face, side in self.sides.stretch:
                for t in self.on_side(face, side):
                    key, u, bank = self.sides.param(face, side, t)
                    there = wanted[key][bank]
                    if not any(abs(u - x) < fb.EPS for x in there):
                        there.add(next((x for x in wanted[key][1 - bank] if abs(x - u) < fb.EPS), u))
            more = self.sides.clashes(wanted)
            if through and not more:
                more = [(key, bank, u) for key, both in wanted.items() for bank in (0, 1)
                        if both[bank] for u in both[1 - bank] - both[bank]]  # fmt: skip
            if not more:
                return
            if sum(len(u) + len(v) for u, v in self.cross.values()) > most:
                break  # (rows that wind round the form meet themselves in ever new places)
            for key, bank, u in more:
                for u0, u1, face, side in faces_at[(key, bank)]:
                    if u0 + fb.EPS < u < u1 - fb.EPS:
                        _key, start, end, _bank = self.sides.stretch[(face, side)]
                        self.cut(face, side, (u - start) / (end - start))
        raise fc.FormError(tr("The lines there do not come to an end. Pick fewer edges."))

    def build(self):
        """-> (Cage, [(old face, corners as (u, v) in it)] for each new face, new edges asked for,
        {old face: new faces})."""
        cage, sides, faces, where, lines = self.cage, self.sides, [], [], set()
        for n, face in enumerate(cage.faces):
            count = len(face)
            if n in self.cross:
                us = [0.0, *sorted(self.cross[n][0]), 1.0]
                vs = [0.0, *sorted(self.cross[n][1]), 1.0]
                grid = self._grid(n, us, vs)
                for i in range(len(us) - 1):
                    for j in range(len(vs) - 1):
                        faces.append((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
                        where.append((n, ((us[i], vs[j]), (us[i + 1], vs[j]),
                                          (us[i + 1], vs[j + 1]), (us[i], vs[j + 1]))))  # fmt: skip
                for i, u in enumerate(us):
                    if (n, "u", u) in self.lines:
                        lines.update(fc.edge(a, b) for a, b in zip(grid[i], grid[i][1:]))
                for j, v in enumerate(vs):
                    if (n, "v", v) in self.lines:
                        row = [column[j] for column in grid]
                        lines.update(fc.edge(a, b) for a, b in zip(row, row[1:]))
            elif n in self.star:
                self._star(n, faces, where)
            elif n in self.beside:
                first, cuts = self.beside[n]
                low = [face[first], face[(first + 1) % count]]
                for t in sorted(cuts):
                    high = [sides.use(n, (first - 1) % count, 1 - t),
                            sides.use(n, (first + 1) % count, t)]  # fmt: skip
                    faces.append((low[0], low[1], high[1], high[0]))
                    where.append((n, None))
                    lines.add(fc.edge(*high))
                    low = high
                rest = [face[(first + i) % count] for i in range(2, count)]
                faces.append((low[0], low[1], *rest))
                where.append((n, None))
            else:
                faces.append(face)
                where.append((n, WHOLE if count == 4 else None))
        out = sides.finish(faces)
        children = {}
        for new, (old, _uv) in enumerate(where):
            children.setdefault(old, []).append(new)
        return out, where, lines, children

    def _grid(self, n, us, vs):
        """The points of a four-cornered face cut at us and vs: [i][j]."""
        sides, corners = self.sides, self.cage.points[list(self.cage.faces[n])]

        def side(i, t):
            key, u, bank = sides.param(n, i, t)
            near = next((x for x in (*sides.used[key][0], *sides.used[key][1])
                         if abs(x - u) < fb.EPS), u)  # fmt: skip
            p = sides.point(key, near)
            sides.used[key][bank][near] = p
            return p

        low, right = [side(0, u) for u in us], [side(1, v) for v in vs]
        high, left = [side(2, 1 - u) for u in us], [side(3, 1 - v) for v in vs]
        out = []
        for i, u in enumerate(us):
            column = []
            for j, v in enumerate(vs):
                edge_point = {0: left, len(us) - 1: right}.get(i)
                if edge_point is not None:
                    column.append(edge_point[j])
                elif j in (0, len(vs) - 1):
                    column.append((high if j else low)[i])
                else:  # (Coons: the inside follows all four sides)
                    p = sides.points
                    place = ((1 - v) * p[low[i]] + v * p[high[i]] + (1 - u) * p[left[j]]
                             + u * p[right[j]] - (1 - u) * (1 - v) * corners[0]
                             - u * (1 - v) * corners[1] - u * v * corners[2]
                             - (1 - u) * v * corners[3])  # fmt: skip
                    p.append(place)
                    column.append(len(p) - 1)
            out.append(column)
        return out

    def _star(self, n, faces, where):
        """A face of any number of corners as four-cornered ones round its middle, each in m x m."""
        sides, face, m = self.sides, self.cage.faces[n], self.star[n]
        count, points = len(face), sides.points
        points.append(self.cage.points[list(face)].mean(axis=0))
        middle = len(points) - 1
        rim = [[face[i], *(sides.use(n, i, k / (2 * m)) for k in range(1, 2 * m)),
                face[(i + 1) % count]] for i in range(count)]  # fmt: skip
        spokes = []
        for i in range(count):
            line = [rim[i][m]]
            for k in range(1, m):
                points.append(points[rim[i][m]] * (1 - k / m) + points[middle] * (k / m))
                line.append(len(points) - 1)
            spokes.append([*line, middle])
        for i in range(count):  # round corner i: along its side, and back along the one before
            low, left = rim[i][: m + 1], rim[i - 1][m:][::-1]
            right, high = spokes[i], spokes[i - 1]
            grid = [left]
            for a in range(1, m + 1):
                column, s = [low[a]], a / m
                for b in range(1, m + 1):
                    t = b / m
                    if a == m:
                        column.append(right[b])
                    elif b == m:
                        column.append(high[a])
                    else:
                        p = points
                        p.append((1 - t) * p[low[a]] + t * p[high[a]] + (1 - s) * p[left[b]]
                                 + s * p[right[b]] - (1 - s) * (1 - t) * p[face[i]]
                                 - s * (1 - t) * p[low[m]] - s * t * p[middle]
                                 - (1 - s) * t * p[left[m]])  # fmt: skip
                        column.append(len(p) - 1)
                grid.append(column)
            for a in range(m):
                for b in range(m):
                    faces.append((grid[a][b], grid[a + 1][b], grid[a + 1][b + 1], grid[a][b + 1]))
                    where.append((n, None))


# -------------------------------------------------------------------- Exact
def _finer(uv):
    """The corners, as (u, v) in the cage's face, of the four faces each becomes in one step of
    form_subdiv.refine: corner, middle of the next side, middle, middle of the side before."""
    before, after = (uv + np.roll(uv, 1, axis=1)) / 2, (uv + np.roll(uv, -1, axis=1)) / 2
    middle = uv.mean(axis=1, keepdims=True).repeat(4, axis=1)
    return np.stack([uv, after, middle, before], axis=2).reshape(-1, 4, 2)


class _Patches:
    """The surface of a cage of four-cornered faces anywhere: at(faces, uv) -> places, the two ways
    along it. Over an ordinary face it is a cubic, which four places of the finer one each way give
    to the last digit."""

    def __init__(self, cage, levels=3):
        made, self.n = fs.Refined(cage, levels), 2**levels
        uv = np.tile(np.array(WHOLE), (len(cage.faces), 1, 1))
        for _ in range(levels):
            uv = _finer(uv)
        index = np.rint(uv * self.n).astype(int)
        self.grid = np.zeros((len(cage.faces), self.n + 1, self.n + 1), dtype=np.int64)
        self.grid[made.source[:, None], index[:, :, 0], index[:, :, 1]] = made.quads
        self.points = made.points

    def at(self, faces, uv):
        first = np.clip((uv * self.n).astype(int) - 1, 0, self.n - 3)
        x = uv * self.n - first
        value, slope = np.ones((2, len(uv), 4)), np.zeros((2, len(uv), 4))
        for d in (0, 1):
            for a in range(4):
                others = [b for b in range(4) if b != a]
                for b in others:
                    value[d, :, a] *= (x[:, d] - b) / (a - b)
                for c in others:
                    part = np.full(len(uv), 1.0 / (a - c))
                    for b in others:
                        if b != c:
                            part *= (x[:, d] - b) / (a - b)
                    slope[d, :, a] += part
        steps = np.arange(4)
        block = self.points[self.grid[faces[:, None, None],
                                      first[:, 0, None, None] + steps[None, :, None],
                                      first[:, 1, None, None] + steps[None, None, :]]]  # fmt: skip
        return (np.einsum("ka,kb,kabd->kd", value[0], value[1], block),
                self.n * np.einsum("ka,kb,kabd->kd", slope[0], value[1], block),
                self.n * np.einsum("ka,kb,kabd->kd", value[0], slope[1], block))  # fmt: skip


def _keep_shape(old, new, where):
    """`new` with the points round its cuts moved to where its surface lies nearest `old`'s: the
    distance across the surface counts, sliding along it hardly (least squares, a few rounds)."""
    if new.tees or old.tees or new.knots or old.knots or any(len(f) != 4 for f in old.faces):
        raise fc.FormError(tr("Exact works where every face has four corners and lines run all the way "
                           "round. Use Simple here."))  # fmt: skip
    near = {p for n, (_old, uv) in enumerate(where) if uv != WHOLE for p in new.faces[n]}
    for _ in range(2):
        near |= {p for face in new.faces if near.intersection(face) for p in face}
    free = sorted(near - new.frozen)
    if not free:
        raise fc.FormError(tr("The points there are frozen. UnFreeze them first."))
    look = np.array([bool(near.intersection(face)) for face in new.faces])
    steps = 2 if len(free) <= 150 else 1  # (how close together the places are that are compared)
    surface = fs.Refined(new, steps)
    uv = np.array([corners for _old, corners in where], dtype=float)
    for _ in range(steps):
        uv = _finer(uv)
    chosen = look[surface.source]
    rows, first = np.unique(surface.quads[chosen], return_index=True)
    uv = uv[chosen].reshape(-1, 2)[first]
    faces = np.array([n for n, _uv in where])[surface.source[chosen]].repeat(4)[first]
    count, place_of = len(free), np.full(len(new.points), -1)
    place_of[free] = np.arange(count)
    row, col, val = surface.sums(rows)
    known = place_of[col] >= 0
    row, col, val = row[known], place_of[col[known]], val[known]
    # every two points in one row, once for all rounds: where they go in the system, and their product
    many = np.bincount(row, minlength=len(rows))
    first = np.cumsum(many) - many
    one = np.repeat(np.arange(len(row)), many[row])
    two = np.repeat(first[row], many[row]) + np.arange(len(one)) - np.repeat(
        np.cumsum(many[row]) - many[row], many[row])  # fmt: skip
    pair, product, pair_row = col[one] * count + col[two], val[one] * val[two], row[one]
    patches = _Patches(old)
    points = new.points.copy()
    rim = {p for e in new.rim() for p in surface.lines[e]} | {
        p for e in new.creases for p in surface.lines[e]}  # fmt: skip
    hold = np.where([int(r) in rim for r in rows], 1.0, SLIDE)[:, None]
    for _ in range(5):
        place, du, dv = patches.at(faces, uv)
        across = np.cross(du, dv)
        size = np.linalg.norm(across, axis=1, keepdims=True)
        across = np.divide(across, size, out=np.zeros_like(across), where=size > 1e-12)
        off = place - surface.places(points)[rows]
        # the distance across fully, along the surface with the weight SLIDE (rims and creases: both)
        system, right = np.zeros((3 * count, 3 * count)), np.zeros(3 * count)
        weights = (hold[:, :, None] ** 2) * np.eye(3) + (1 - hold[:, :, None] ** 2) * (
            across[:, :, None] * across[:, None, :])  # fmt: skip
        for a in range(3):
            here = slice(a * count, (a + 1) * count)
            pull = np.einsum("kb,kb->k", weights[:, a], off)
            right[here] = np.bincount(col, val * pull[row], minlength=count)
            for b in range(a, 3):
                there = slice(b * count, (b + 1) * count)
                system[here, there] = np.bincount(
                    pair, product * weights[pair_row, a, b], minlength=count * count).reshape(count, count)  # fmt: skip
                system[there, here] = system[here, there].T
        system[np.diag_indices(3 * count)] += 1e-9 * np.trace(system) / (3 * count)
        step = np.linalg.solve(system, right).reshape(3, count).T
        points[free] += step
        if abs(step).max() < 1e-5 * (1 + np.ptp(points, axis=0).max()):
            break
        # each place looks again at the nearest one of the old surface
        off = surface.places(points)[rows] - place
        a, b, c = (np.einsum("kd,kd->k", x, y) for x, y in ((du, du), (du, dv), (dv, dv)))
        det = np.maximum(a * c - b * b, 1e-12 * (a * c + 1e-12))
        p, q = (np.einsum("kd,kd->k", x, off) for x in (du, dv))
        move = np.stack([(c * p - b * q) / det, (a * q - b * p) / det], axis=1)
        uv = np.clip(uv + np.clip(move, -0.25, 0.25), 0, 1)
    if not np.isfinite(points).all():
        raise fc.FormError(tr("The shape cannot be kept there. Use Simple."))
    place, du, dv = patches.at(faces, uv)
    across = np.cross(du, dv)
    across /= np.maximum(np.linalg.norm(across, axis=1, keepdims=True), 1e-12)
    off = np.einsum("kd,kd->k", across, place - surface.places(points)[rows])
    return new.copy(points), float(abs(off).max())


# -------------------------------------------------------------------- the tools
def insert_edge(cage, edges, at=0.5, sides="single", mode="simple"):
    """Insert Edge: new edges beside the picked ones, `at` of the way to the neighbouring edge (below
    0: on the other side; "both": on both). "simple" moves no point; lines that end inside the body
    end in T points. "exact" moves the points near the lines so that the surface stays what it was
    (form_knots); where no way does that, it comes as near as it can and the picks after carry a
    "note" that says how near. -> (Cage, the new edges)."""
    edges = fb.pick_edges(cage, edges)
    at = fb.number(at, "The place", -1, 1)  # no-tr
    fb.choice(sides, "The side", ("single", "both"))  # no-tr
    fb.choice(mode, "The mode", MODES)  # no-tr
    if not 1e-3 <= abs(at) <= 1 - 1e-3:
        raise fc.FormError(tr("The new edge would lie on an edge that is there. Choose a place between "
                           "0 and 1, or between -1 and 0."))  # fmt: skip
    if mode == "exact":
        try:
            out, after = form_knots.insert(cage, edges, at if sides == "single" else (at, -at))
            return fb.done(out), fb.picked(edges=after["edges"])
        except fc.FormError as err:
            return _nearly(cage, lambda: _simple_line(cage, edges, at, sides, True), err)
    out, _where, lines = _simple_line(cage, edges, at, sides, False)
    return fb.done(out), fb.picked(edges=lines)


def _simple_line(cage, edges, at, sides, through):
    """(Cage, where each new face lies, the new edges); through: the lines run on along their row."""
    cuts, there = _Cuts(cage), cage.edges()
    for e, (a, b) in fb.directed(edges).items():
        wanted = (at, -at) if sides == "both" else (at,)
        for t in wanted:
            found = {}
            for n in there[e]:
                face = cage.faces[n]
                i = next(i for i, p in enumerate(face) if fc.edge(p, face[(i + 1) % len(face)]) == e)
                found[1 if face[i] == a else -1] = (n, i)
            face = found.get(1 if t > 0 else -1)
            if face is None and sides == "single":
                face = next(iter(found.values()))  # (a rim has one side only)
            if face is not None:
                cuts.cut_beside(*face, abs(t))
    cuts.settle(through)
    out, where, lines, _children = cuts.build()
    return out, where, lines


def _nearly(cage, cut, err):
    """Where no exact way exists (err says why): the lines all along their rows and the surface as near
    as it comes, with a note that says how near; where that cannot be either, err."""
    try:
        out, where, lines = cut()
        out, off = _keep_shape(cage, out, where)
        fb.done(out)
    except fc.FormError:
        raise err from None
    after = fb.picked(edges=lines)
    after["note"] = _said(off)
    return out, after


def _said(off):
    return (tr("Exact cannot keep every bit of the shape here: the surface moved by up to {distance} mm.", distance="%.2g" % max(off, 0.001)))  # fmt: skip


def subdivide(cage, faces, length=2, width=2, mode="simple"):
    """Subdivide: each picked face in length x width faces (the same way round over neighbours); a
    face with another number of corners gets `length` (an even number) along each side. "exact" keeps
    the surface: as insert_edge does, with a "note" where it could not.
    -> (Cage, the new faces)."""
    faces = fb.pick_faces(cage, faces)
    length = fb.whole(length, "The number of faces along the length", 1, 20)  # no-tr
    width = fb.whole(width, "The number of faces along the width", 1, 20)  # no-tr
    fb.choice(mode, "The mode", MODES)  # no-tr
    if length == width == 1:
        raise fc.FormError(tr("1 x 1 leaves the faces as they are. Choose 2 or more."))
    halved = length == width and length & (length - 1) == 0 and not cage.tees
    if mode == "exact" and halved and len(faces) == len(cage.faces):
        out = cage
        while length > 1:
            finer = fs.refine(out)[0]
            out = fc.Cage(finer.points, finer.faces, finer.creases, cage.corners, None, cage.frozen,
                          cage.symmetry, finer.knots)  # fmt: skip
            length //= 2
        return fb.done(out), fb.picked(faces=range(len(out.faces)))
    if mode == "exact":
        try:
            return _exact_grid(cage, faces, length, width)
        except fc.FormError as err:
            made, after = _nearly(cage, lambda: _simple_grid(cage, faces, length, width, True)[:3], err)
            chosen = _simple_grid(cage, faces, length, width, True)[3]
            return made, dict(fb.picked(faces=chosen), note=after["note"])
    out, _where, _lines, chosen = _simple_grid(cage, faces, length, width, False)
    return fb.done(out), fb.picked(faces=chosen)


def _exact_grid(cage, faces, length, width):
    """Subdivide, Exact: a line beside a side of each face for every cut, one way and then the other,
    each put in without changing the surface (form_knots)."""
    if any(len(cage.faces[n]) != 4 for n in faces):
        raise fc.FormError(tr("Exact needs faces with four corners. Use Simple here."))
    turned, found, why = _same_way(cage, faces), [], None

    def lines(now, way, places):
        sides = []
        for n in faces:
            face, i = cage.faces[n], (3 if (way == 1) == bool(turned[n]) else 0)
            sides += _pieces(cage, now, face[i], face[(i + 1) % 4])
        return form_knots.beside(now, sides, places)[0]

    counts = [(way, count) for way, count in ((0, length), (1, width)) if count > 1]
    for order in (counts, counts[::-1]):
        for together in (False, True):  # (which way needs the fewest further faces differs)
            try:
                now = cage
                for way, count in order:
                    if together:
                        now = lines(now, way, [k / count for k in range(count - 1, 0, -1)])
                    else:
                        for k in range(count - 1, 0, -1):  # (each cut off what the one before left)
                            now = lines(now, way, k / (k + 1))
                found.append(fb.done(now))
            except fc.FormError as err:
                why = why or err
    if not found:
        raise why
    now = min(found, key=lambda c: len(c.faces))
    return now, fb.picked(faces=[m for n in faces for m in _inside(cage, now, n)])


def _pieces(old, now, a, b):
    """The side a -> b of a face of `old` as the sides it is cut into in `now`."""
    ways, line = fb.ways_of(now), [a]
    follow = {}
    for p, q in ways:
        follow.setdefault(p, []).append(q)
    came, level = {a: None}, [a]
    while level and b not in came:
        after = []
        for p in level:
            for q in follow.get(p, ()):
                if q not in came and (q == b or q >= len(old.points)):
                    came[q] = p
                    after.append(q)
        level = after
    if b not in came:
        raise fc.FormError(form_knots.TOO_NEAR)
    line, p = [], b
    while p is not None:
        line.append(p)
        p = came[p]
    return list(zip(line[::-1], line[-2::-1]))


def _inside(old, now, n):
    """The faces of `now` that lie in face n of `old`."""
    face, ways = old.faces[n], fb.ways_of(now)
    border = [w for a, b in zip(face, face[1:] + face[:1]) for w in _pieces(old, now, a, b)]
    found, todo = set(), [ways[w] for w in border]
    while todo:
        m = todo.pop()
        if m in found:
            continue
        found.add(m)
        f = now.faces[m]
        for w in zip(f, f[1:] + f[:1]):
            if w not in border and w[::-1] in ways:
                todo.append(ways[w[::-1]])
    return sorted(found)


def _simple_grid(cage, faces, length, width, through):
    """(Cage, where each new face lies, nothing, the new faces)."""
    cuts, turned = _Cuts(cage), _same_way(cage, faces)
    for n in faces:
        if len(cage.faces[n]) == 4:
            u, v = (width, length) if turned[n] else (length, width)
            for i in range(1, u):
                cuts.cut(n, 0, i / u)
            for i in range(1, v):
                cuts.cut(n, 1, i / v)
        elif length % 2:
            raise fc.FormError(tr("A face with {count} corners is cut from its middle: choose an even number "
                               "for the length.", count=len(cage.faces[n])))  # fmt: skip
        else:
            cuts.star[n] = length // 2
    cuts.settle(through)
    out, where, lines, children = cuts.build()
    return out, where, lines, [new for n in faces for new in children[n]]


def _same_way(cage, faces):
    """{face: True when its length runs along its second side}, the same way over neighbours."""
    chosen, edges, out = set(faces), cage.edges(), {}
    for first in faces:
        if first in out or len(cage.faces[first]) != 4:
            continue
        out[first], todo = False, [first]
        while todo:
            n = todo.pop()
            for i, a in enumerate(cage.faces[n]):
                e = fc.edge(a, cage.faces[n][(i + 1) % 4])
                for m in edges[e]:
                    if m in chosen and m not in out and len(cage.faces[m]) == 4:
                        face = cage.faces[m]
                        j = next(j for j in range(4) if fc.edge(face[j], face[(j + 1) % 4]) == e)
                        out[m] = bool((i + j) % 2) != out[n]
                        todo.append(m)
    return out


def insert_point(cage, places, mode="simple"):
    """Insert Point: places = [(edge, at), ...], `at` from the edge's smaller point to its other one
    (0 and 1: the points themselves), clicked one after another. Each two in a row lie on one face,
    which gets an edge between them. -> (Cage, the new edges and points)."""
    try:
        places = [((int(a), int(b)), t) for (a, b), t in places]
    except (TypeError, ValueError):
        raise fc.FormError(tr("Click places on the edges of the form.")) from None
    fb.choice(mode, "The mode", MODES)  # no-tr
    if len(places) < 2:
        raise fc.FormError(tr("Click at least two places: the new edge runs between them."))
    fb.pick_edges(cage, [e for e, _t in places])
    sides = fb.Sides(cage)
    spots = []  # each place as {face: [(side, t), ...]}
    for (a, b), t in places:
        e, t = fc.edge(a, b), fb.number(t, "The place on the edge", 0, 1)  # no-tr
        n = cage.edges()[e][0]
        face = cage.faces[n]
        i = next(i for i, p in enumerate(face) if fc.edge(p, face[(i + 1) % len(face)]) == e)
        key, u, _bank = sides.param(n, i, t if face[i] == e[0] else 1 - t)
        point = next((p for x, p in sides.at[key] if abs(x - u) < fb.EPS), None)
        spot = {}
        for (f, side), (other, u0, u1, _b) in sides.stretch.items():
            corner = cage.faces[f][side]
            if point is not None and corner == point:
                spot.setdefault(f, []).append((side, 0.0))
            elif other == key and min(u0, u1) + fb.EPS < u < max(u0, u1) - fb.EPS:
                spot.setdefault(f, []).append((side, (u - u0) / (u1 - u0)))
        spots.append(spot)
    wanted, chords = {}, {}
    for one, two in zip(spots, spots[1:]):
        for n in sorted(set(one) & set(two)):
            a, b = one[n][0], two[n][0]
            count = len(cage.faces[n])
            if a == b or _same_side(a, b, count):
                continue
            chords.setdefault(n, []).append((a, b))
            wanted.setdefault(n, set()).update(s for s in (a, b) if s[1] > 0)
            break
        else:
            raise fc.FormError(tr("Two places in a row must lie on different sides of the same face."))
    if mode == "exact":
        try:
            return _exact_across(cage, chords)
        except fc.FormError as err:
            why = err
    for _ in range(len(sides.stretch) + 2):  # (sides both neighbours cut: both get all points)
        banks = {key: [set(b) for b in both] for key, both in sides.used.items()}
        for n, some in wanted.items():
            for side, t in some:
                key, u, bank = sides.param(n, side, t)
                banks[key][bank].add(u)
        clash = sides.clashes(banks)
        if not clash:
            break
        for key, bank, u in clash:
            for (f, side), (other, u0, u1, b) in sides.stretch.items():
                if (other, b) == (key, bank) and min(u0, u1) < u < max(u0, u1):
                    wanted.setdefault(f, set()).add((side, (u - u0) / (u1 - u0)))
    faces, new_edges, new_points = [], set(), set()
    before = len(cage.points)
    for n, face in enumerate(cage.faces):
        names = {(i, 0.0): p for i, p in enumerate(face)}
        for side, t in sorted(wanted.get(n, ())):
            names[(side, t)] = sides.use(n, side, t)
        pieces = [[names[k] for k in sorted(names)]]
        for a, b in chords.get(n, ()):
            a, b = names[a], names[b]
            for piece in pieces:
                if a in piece and b in piece:
                    i, j = sorted((piece.index(a), piece.index(b)))
                    if j - i in (1, len(piece) - 1):
                        raise fc.FormError(tr("There is an edge between two of these places already."))
                    pieces.remove(piece)
                    pieces += [piece[i : j + 1], piece[j:] + piece[: i + 1]]
                    new_edges.add(fc.edge(a, b))
                    new_points.update(p for p in (a, b) if p >= before)
                    break
            else:
                raise fc.FormError(tr("Two of the new edges would cross. Click the places in order."))
        faces += pieces
    out = sides.finish(faces)
    after = fb.picked(new_points, new_edges)
    if mode == "exact":
        try:
            out = _exact_points(cage, out)
        except fc.FormError:
            raise why from None
        near = {p for n, face in enumerate(cage.faces) if n in chords for p in face}
        look = [n for n, face in enumerate(cage.faces) if near.intersection(face)]
        fine, there = fs.Refined(cage, 3), fs.Refined(out, 2)
        quads = fine.quads[np.isin(fine.source, look)]
        target = Triangles(fine.points, np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]]))
        places = there.points[np.unique(there.quads[[bool(near.intersection(out.faces[n]))
                                                     for n in there.source]])]  # fmt: skip
        places = places[:: max(1, len(places) // 300)]
        off = np.linalg.norm(target.closest(places)[0] - places, axis=1).max()
        after["note"] = _said(float(off))
    return fb.done(out), after


def _exact_across(cage, chords):
    """Insert Point, Exact, where each new edge runs straight across a four-cornered face: that is a
    line beside one of its sides, which form_knots puts in without changing the surface."""
    ways, at = [], None
    for n, some in chords.items():
        face = cage.faces[n]
        for (i, t), (j, u) in some:
            if len(face) != 4 or (i - j) % 4 != 2 or not t or not u or abs(t + u - 1) > 1e-6:
                raise fc.FormError(tr("Exact needs places straight across from each other, the same part "
                                   "of the way along both edges. Use Simple here."))  # fmt: skip
            at = t if at is None else at
            if abs(at - t) < 1e-6:
                ways.append((face[i - 1], face[i]))
            elif abs(at - u) < 1e-6:
                ways.append((face[(i + 1) % 4], face[(i + 2) % 4]))
            else:
                raise fc.FormError(tr("Exact needs all places the same part of the way along their edges. "
                                   "Use Simple here."))  # fmt: skip
    out, after = form_knots.beside(cage, ways, at)
    edges = after["edges"]
    return fb.done(out), fb.picked({p for e in edges for p in e if p >= len(cage.points)}, edges)


def _exact_points(old, new):
    """The surface goes through the same places above the points that were there, and the new points
    lie on it where it was."""
    made = fs.Refined(old, 4)
    surface = made.points
    places = {p: surface[p] for p in range(len(old.points)) if p not in new.frozen}
    near = {p for face in new.faces if max(face) >= len(old.points) for p in face}
    places = {p: place for p, place in places.items() if p in near}
    from_edge = {e: surface[chain] for e, chain in made.lines.items()}
    for p in range(len(old.points), len(new.points)):
        for e, along in from_edge.items():
            a, b = old.points[e[0]], old.points[e[1]]
            t = float(np.dot(new.points[p] - a, b - a) / max(np.dot(b - a, b - a), 1e-300))
            if 0 < t < 1 and np.linalg.norm(a + t * (b - a) - new.points[p]) < 1e-9 * (1 + abs(a).max()):
                x = t * (len(along) - 1)
                i = min(int(x), len(along) - 2)
                places[p] = along[i] * (1 - x + i) + along[i + 1] * (x - i)
                break
    return fb.surface_to(new, places)


def _same_side(a, b, count):
    """Two places on one side of a face, its corners included."""

    def on(spot):
        side, t = spot
        return {side} if t > 0 else {side, (side - 1) % count}

    return bool(on(a) & on(b))
