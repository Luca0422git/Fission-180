# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > Create: the cages new shapes start as (no Qt, no FreeCAD: numpy only).

Box, Plane, Cylinder, Sphere, Torus, Quadball, Pipe, Face, Extrude, Revolve, Sweep and Loft. Each
returns a Cage in its own coordinates: the plane it is drawn on is XY, up is +Z; place() moves it.

A typed size is the size of the smooth body, not of the cage outside it: through() finds the cage
whose surface passes through given places, by going a step further by what is still missing until
nothing is (the weights of form_subdiv say where the surface is). How Fusion does each shape, and
what is a guess: docs/fission180/parity/form-create.md."""

import math

import numpy as np

from . import form_cage as fc, form_subdiv as fs
from .i18n import tr

FormError = fc.FormError
MOST_FACES = 200  # along one side of a shape: more is a slip of the keyboard


# -------------------------------------------------------------------- what every shape uses
def _above(name, value):
    value = float(value)
    if not (math.isfinite(value) and value > 1e-6):
        raise FormError(tr("{name} must be more than 0.", name=name))
    return value


def _count(name, value, least):
    value = int(value)
    if value < least:
        raise FormError(tr("{name}: at least {least}.", name=name, least=least))
    if value > MOST_FACES:
        raise FormError(tr("{name}: at most {most}. Start with few faces and add more where you need them.", name=name, most=MOST_FACES))  # fmt: skip
    return value


def _unit(v, why=tr("A direction has no length.")):
    v = np.asarray(v, dtype=float)
    size = float(np.linalg.norm(v))
    if size < 1e-12:
        raise FormError(why)
    return v / size


def on_surface(cage):
    """Where each point of the cage pulls the surface to: the place on the surface that belongs to
    it, in the points' order."""
    return fs.Refined(cage, 1).points[: len(cage.points)]


def through(cage, places, which=None, rounds=400, near=1e-10):
    """The cage whose surface passes through places[i] at its point i (only for the points in
    `which` when given; the others stay). Richardson's iteration: the surface's place is an average
    round the point, so what is missing shrinks with every round (by 1/9 at the slowest where four
    faces meet)."""
    places = np.asarray(places, dtype=float)
    keep = np.ones(len(places), dtype=bool)
    if which is not None:
        keep[:] = False
        keep[list(which)] = True
    made = fs.Refined(cage, 1)
    points, size = cage.points.copy(), float(np.ptp(places, axis=0).max() or 1.0)
    for _ in range(rounds):
        missing = np.where(keep[:, None], places - made.places(points)[: len(places)], 0.0)
        missing[abs(missing) < 1e-13 * size] = 0.0  # (30 stays 30, not 29.999999999999996)
        points = points + missing
        if abs(missing).max() < near * size:
            break
    return cage.copy(points)


def size_of(cage):
    """(lowest corner, highest corner) of the smooth body."""
    points = fs.Refined(cage, 3).points
    return points.min(axis=0), points.max(axis=0)


def flipped(cage):
    """The same cage with its inside out."""
    return fc.Cage(cage.points, [f[::-1] for f in cage.faces], cage.creases, cage.corners,
                   cage.tees, cage.frozen, cage.symmetry, cage.knots)  # fmt: skip


def turned_matrix(origin, x, normal):
    """The 4 x 4 matrix that takes a shape drawn on XY to a plane: its X along x, +Z along normal."""
    z = _unit(normal)
    x = np.asarray(x, dtype=float)
    x = _unit(x - z * float(x @ z), tr("The plane's X direction points along its normal."))
    out = np.eye(4)
    out[:3, 0], out[:3, 1], out[:3, 2], out[:3, 3] = x, np.cross(z, x), z, origin
    return out


def place(cage, matrix):
    """The cage moved, turned (or mirrored) by a 4 x 4 matrix, its symmetry with it."""
    matrix = np.asarray(matrix, dtype=float)
    turn, move = matrix[:3, :3], matrix[:3, 3]
    out = cage.copy(cage.points @ turn.T + move)
    for entry in out.symmetry:
        for name in ("origin", "normal", "axis"):
            if name in entry:
                v = turn @ np.asarray(entry[name], dtype=float)
                entry[name] = (v + move if name == "origin" else _unit(v)).tolist()
        for name in ("isolated", "on"):
            if name in entry:
                places = np.asarray(entry[name], dtype=float).reshape(-1, 3)
                entry[name] = (places @ turn.T + move).tolist()
    return flipped(out) if np.linalg.det(turn) < 0 else out


def added(cage, other):
    """Both in one form, nothing joined: (Cage, the first number of other's points, of its faces)."""
    n = len(cage.points)
    return fc.Cage(
        np.vstack([cage.points, other.points]),
        cage.faces + [tuple(i + n for i in f) for f in other.faces],
        list(cage.creases) + [(a + n, b + n) for a, b in other.creases],
        list(cage.corners) + [i + n for i in other.corners],
        {**cage.tees, **{k + n: (a + n, b + n) for k, (a, b) in other.tees.items()}},
        list(cage.frozen) + [i + n for i in other.frozen],
        cage.symmetry + [s for s in other.symmetry if s not in cage.symmetry],
        {**cage.knots, **{(a + n, b + n): k for (a, b), k in other.knots.items()}},
    ), n, len(cage.faces)  # fmt: skip


def merged(cage, same):
    """The cage with points made one: same = {point: the point it becomes}. Faces that lose a side
    keep the rest; a face with fewer than three corners left goes."""

    def goes(i):
        while i in same and same[i] != i:
            i = same[i]
        return i

    faces = []
    for face in cage.faces:
        short = []
        for i in map(goes, face):
            if not short or short[-1] != i:
                short.append(i)
        if len(short) > 1 and short[0] == short[-1]:
            short.pop()
        if len(short) >= 3 and len(set(short)) == len(short):
            faces.append(tuple(short))
    there = {fc.edge(a, b) for f in faces for a, b in zip(f, f[1:] + f[:1])}
    creases = {fc.edge(goes(a), goes(b)) for a, b in cage.creases} & there
    tees = {goes(k): fc.edge(goes(a), goes(b)) for k, (a, b) in cage.tees.items()}
    out = fc.Cage(cage.points, faces, creases, map(goes, cage.corners),
                  {k: e for k, e in tees.items() if e in there and k not in e},
                  map(goes, cage.frozen), cage.symmetry,
                  {(goes(a), goes(b)): k for (a, b), k in cage.knots.items()
                   if fc.edge(goes(a), goes(b)) in there})  # fmt: skip
    return fc.compact(out)[0]


def welded(cage, tolerance, between=None):
    """(Cage, points gone): points of open rims nearer than `tolerance` to each other become one.
    Only where it leaves a sound cage: never two points of one face, never a third face on an
    edge. between: (points, points): only one of the first with one of the second."""
    gone = 0
    for _ in range(8):  # (four faces' corners at one place meet two and two)
        rim = {i for e in cage.rim() for i in e}
        one, two = (sorted(rim if g is None else rim & set(g)) for g in between or (None, None))
        if not one or not two:
            break
        far = np.linalg.norm(cage.points[one][:, None] - cage.points[two][None], axis=2)
        around, same, taken = cage.around(), {}, set()
        near = [(far[i, j], one[i], two[j]) for i, j in np.argwhere(far <= tolerance)]
        for _d, a, b in sorted(near):
            if a == b or a in taken or b in taken or set(around[a]) & set(around[b]):
                continue
            same[max(a, b)] = min(a, b)
            taken.update((a, b))
        if not same:
            break
        points = cage.points.copy()
        for b, a in same.items():
            points[a] = (points[a] + points[b]) / 2.0
        out = merged(cage.copy(points), same)
        if len(out.problems()) > len(cage.problems()):
            out = _agree(out)
            if out is None:
                raise FormError(
                    tr("These edges cannot be welded: more than two faces would meet there.")
                )
        cage, gone = out, gone + len(same)
        if between:
            break
    return cage, gone


def _agree(cage):
    """The cage with neighbouring faces turned the same way round, or None where that cannot be."""
    ways = {}
    for number, face in enumerate(cage.faces):
        for a, b in zip(face, face[1:] + face[:1]):
            ways.setdefault(fc.edge(a, b), []).append((number, a < b))
    if any(len(w) > 2 for w in ways.values()):
        return None
    joined = {}
    for w in ways.values():
        if len(w) == 2:
            (f, one), (g, two) = w
            joined.setdefault(f, []).append((g, one == two))
            joined.setdefault(g, []).append((f, one == two))
    turn = {}
    for start in range(len(cage.faces)):
        if start in turn:
            continue
        turn[start], todo = False, [start]
        while todo:
            f = todo.pop()
            for g, other in joined.get(f, ()):
                want = turn[f] != other
                if g not in turn:
                    turn[g] = want
                    todo.append(g)
                elif turn[g] != want:
                    return None
    return fc.Cage(cage.points, [f[::-1] if turn[i] else f for i, f in enumerate(cage.faces)],
                   cage.creases, cage.corners, cage.tees, cage.frozen, cage.symmetry, cage.knots)  # fmt: skip


def joined(cage, other, tolerance=0.01):
    """Join in a Create dialog: other's open edges are welded to the form's where they touch; a
    shape that touches nothing stays a piece of its own."""
    both, n, _faces = added(cage, other)
    one = set(i for e in cage.rim() for i in e)
    two = set(i + n for e in other.rim() for i in e)
    return welded(both, tolerance, (one, two))[0] if one and two else both


# -------------------------------------------------------------------- symmetry rows of the dialogs
def _symmetry(cage, symmetry, middle, faces):
    """Adds the dialog's Symmetry rows: {"length": True, "width": .., "height": ..} (Mirror) or
    {"circular": how many alike parts}. `faces`: along the circle, for Circular."""
    symmetry = {k: v for k, v in (symmetry or {}).items() if v}
    around = int(symmetry.pop("circular", 0))
    if set(symmetry) - {"length", "width", "height"}:
        raise FormError("Symmetry is Length, Width, Height or Circular.")  # no-tr
    if around and symmetry:
        raise FormError("Choose Mirror or Circular symmetry, not both.")  # no-tr
    out = cage.copy()
    for d, name in enumerate(("length", "width", "height")):
        if name in symmetry:
            normal = [0.0, 0.0, 0.0]
            normal[d] = 1.0
            out.symmetry.append({"kind": "mirror", "origin": list(map(float, middle)),
                                 "normal": normal})  # fmt: skip
    if around:
        if faces is None:
            raise FormError(tr("This shape has no circular symmetry."))
        if around < 2 or faces % around:
            raise FormError(tr("{faces} faces around cannot be split into {parts} alike parts: choose a number "
                            "that divides {faces}.", faces=faces, parts=around))  # fmt: skip
        out.symmetry.append({"kind": "circular", "origin": list(map(float, middle)),
                             "axis": [0.0, 0.0, 1.0], "count": around})  # fmt: skip
    from . import form_symmetry

    form_symmetry.check(out)
    return form_symmetry._settle(out)


# -------------------------------------------------------------------- the primitives
def _starts(height, direction):
    """Where the bottom of a shape of that height lies: One Side or Symmetric."""
    if direction not in ("one_side", "symmetric"):
        raise FormError("Direction is One Side or Symmetric.")  # no-tr
    return -height / 2.0 if direction == "symmetric" else 0.0


def box(length, width, height, faces=(2, 2, 2), direction="one_side", symmetry=None):
    """Length on X, Width on Y, both round the middle; Height up (negative: down)."""
    down = float(height) < 0
    sizes = [_above(tr("Length"), length), _above(tr("Width"), width), _above(tr("Height"), abs(height))]
    faces = [_count(n, f, 1) for n, f in zip((tr("Length Faces"), tr("Width Faces"), tr("Height Faces")), faces)]
    cage = fc.box(*sizes, faces)
    low, high = size_of(cage)
    if min(faces) < 2:  # (else it touches its cage: the numbers stay as typed)
        cage = cage.copy(cage.points * (np.array(sizes) / (high - low)))
    middle = _starts(sizes[2], direction) + sizes[2] / 2.0
    middle = [0.0, 0.0, -middle if down else middle]
    return _symmetry(cage.copy(cage.points + middle), symmetry, middle, None)


def plane(length, width, faces=(2, 2), symmetry=None):
    """A flat sheet round the middle, open. Its corners are held, its sides straight: exact."""
    cage = fc.sheet(_above(tr("Length"), length), _above(tr("Width"), width),
                    [_count(n, f, 1) for n, f in zip((tr("Length Faces"), tr("Width Faces")), faces)])  # fmt: skip
    return _symmetry(cage, symmetry, (0, 0, 0), None)


def cylinder(diameter, height, faces=(8, 2), direction="one_side", ends="open", symmetry=None):
    """faces: (around, along the height). The ends are open, as Fusion's are; ends="capped" closes
    them with a flat grid of faces (what Fill Hole would do)."""
    down, height = float(height) < 0, _above(tr("Height"), abs(height))
    radius = _above(tr("Diameter"), diameter) / 2.0
    n, m = _count(tr("Diameter Faces"), faces[0], 3), _count(tr("Height Faces"), faces[1], 1)
    start = _starts(height, direction)
    turn = 2 * math.pi * np.arange(n) / n
    rows = [np.column_stack([radius * np.cos(turn), radius * np.sin(turn),
                             np.full(n, start + height * j / m)]) for j in range(m + 1)]  # fmt: skip
    cage = grid(rows, round_=True)
    if ends == "capped":
        for ring in (list(range(n))[::-1], list(range(m * n, m * n + n))):
            cage = capped(cage, ring)
        low, high = size_of(cage)
        cage = cage.copy((cage.points - (low + high) / 2.0) * ([2 * radius] * 2 + [height])
                         / (high - low) + (0, 0, start + height / 2.0))  # fmt: skip
    elif ends != "open":
        raise FormError("The ends are open or capped.")  # no-tr
    if down:
        cage = place(cage, np.diag([1.0, -1.0, -1.0, 1.0]))
        start = -start - height
    return _symmetry(cage, symmetry, (0, 0, start + height / 2.0), n)


def sphere(diameter, faces=(8, 8), symmetry=None):
    """faces: (Longitude Faces, Latitude Faces). Its middle on the plane; a star point at each pole."""
    radius = _above(tr("Diameter"), diameter) / 2.0
    n, m = _count(tr("Longitude Faces"), faces[0], 3), _count(tr("Latitude Faces"), faces[1], 2)
    turn, up = 2 * math.pi * np.arange(n) / n, math.pi * (np.arange(m + 1) / m - 0.5)
    rows = [np.column_stack([radius * math.cos(a) * np.cos(turn), radius * math.cos(a) * np.sin(turn),
                             np.full(n, radius * math.sin(a))]) for a in up]  # fmt: skip
    return _symmetry(_exact(grid(rows, round_=True), 2 * radius), symmetry, (0, 0, 0), n)


def _exact(cage, size):
    """A ball round 0 so wide, deep and high as typed also where no point of the cage lies outermost."""
    low, high = size_of(cage)
    across = float((high - low)[:2].max())  # (the same both ways: it stays alike round its axis)
    return cage.copy(cage.points * (size / np.array([across, across, high[2] - low[2]])))


def torus(ring, section, faces=(8, 8), symmetry=None):
    """ring: Diameter 1, of the circle in the middle of the tube; section: Diameter 2, the tube's."""
    ring, section = _above(tr("Diameter 1"), ring) / 2.0, _above(tr("Diameter 2"), section) / 2.0
    if section >= ring:
        raise FormError(tr("Diameter 2 must be smaller than Diameter 1: the ring would close up."))
    n, m = _count(tr("Diameter 1 Faces"), faces[0], 3), _count(tr("Diameter 2 Faces"), faces[1], 3)
    turn, up = 2 * math.pi * np.arange(n) / n, 2 * math.pi * np.arange(m) / m
    rows = [np.column_stack([(ring + section * math.cos(a)) * np.cos(turn),
                             (ring + section * math.cos(a)) * np.sin(turn),
                             np.full(n, section * math.sin(a))]) for a in up]  # fmt: skip
    return _symmetry(outward(grid(rows, round_=True, closed=True)), symmetry, (0, 0, 0), n)


def quadball(diameter, faces=2, symmetry=None):
    """A ball of four-cornered faces only: a cube's six sides, `faces` (Span Faces) along each edge."""
    radius, n = _above(tr("Diameter"), diameter) / 2.0, _count(tr("Span Faces"), faces, 1)
    cage = fc.box(2, 2, 2, (n, n, n))
    places = np.tan(cage.points * math.pi / 4.0)  # (even angles: no small faces at the corners)
    places *= radius / np.linalg.norm(places, axis=1)[:, None]
    return _symmetry(
        _exact(through(cage.copy(places), places), 2 * radius), symmetry, (0, 0, 0), 4 * n
    )


def outward(cage):
    """A closed cage with its outside out."""
    return flipped(cage) if cage.is_closed() and fs.Refined(cage, 1).volume() < 0 else cage


# -------------------------------------------------------------------- rows of places -> a cage
def grid(rows, round_=False, closed=False, sharp=(), soft=(), soft_rows=(), away=False):
    """The cage whose surface passes through rows of places (each row the same number).

    round_: each row is a ring; closed: the last row joins the first. sharp: the columns whose
    edges are creased; soft: columns, soft_rows: rows that are corners of a line the surface rounds
    off (it takes the cage's corner there, not the surface's place); soft may also say for each row
    and column how much of a corner it is, 0 to 1. A row or a column that is one
    place becomes one point (a pole). away: turned so that rings look away from their middle."""
    rows = np.array(rows, dtype=float)
    m, n = rows.shape[:2]
    targets, size = rows.copy(), float(np.ptp(rows.reshape(-1, 3), axis=0).max() or 1.0)

    def between(values, i, whole):
        """A cubic B-spline's place at corner i of the line `values` (1/6, 4/6, 1/6)."""
        if not whole and i in (0, len(values) - 1):
            return values[i]
        return (values[i - 1] + 4.0 * values[i] + values[(i + 1) % len(values)]) / 6.0

    much = np.zeros((m, n))
    if len(np.shape(soft)) == 2:
        much[:] = soft
    else:
        much[:, list(soft)] = 1.0
    for r, c in np.argwhere(much > 0):
        targets[r, c] += much[r, c] * (between(rows[r], c, round_) - rows[r, c])
    before = targets.copy()
    for r in soft_rows:
        targets[r] = between(before, r, closed)
    number = np.arange(m * n).reshape(m, n)
    for r in range(m):
        if np.ptp(rows[r], axis=0).max() < 1e-9 * size:
            number[r] = number[r, 0]
    for c in range(n):
        if np.ptp(rows[:, c], axis=0).max() < 1e-9 * size:
            number[:, c] = number[0, c]
    faces = []
    for r in range(m if closed else m - 1):
        for c in range(n if round_ else n - 1):
            r2, c2 = (r + 1) % m, (c + 1) % n
            face = []
            for i in (number[r, c], number[r, c2], number[r2, c2], number[r2, c]):
                if i not in face:
                    face.append(int(i))
            if len(face) >= 3:
                faces.append(face)
    creases = {fc.edge(int(number[r, c]), int(number[(r + 1) % m, c]))
               for c in sharp for r in range(m if closed else m - 1)
               if number[r, c] != number[(r + 1) % m, c]}  # fmt: skip
    there = {fc.edge(a, b) for f in faces for a, b in zip(f, f[1:] + f[:1])}
    cage = fc.Cage(rows.reshape(-1, 3), faces, creases & there)
    small, new = fc.compact(cage)
    places = np.empty_like(small.points)
    flat = targets.reshape(-1, 3)
    for old, i in new.items():
        places[i] = flat[old]
    cage = through(small, places)
    if away and round_:
        corners = [rows[r].mean(axis=0) for r in range(m)]
        seen = 0.0
        for r in range(m - 1):
            a, b, d = rows[r], np.roll(rows[r], -1, axis=0), rows[r + 1]
            seen += float(np.einsum("ij,ij->i", np.cross(b - a, d - a), a - corners[r]).sum())
        cage = flipped(cage) if seen < 0 else cage
    return cage


def capped(cage, ring):
    """A flat-ish grid of faces inside a ring of points of an open rim. ring: the points in the
    order the new faces run round (against the way the rim's own faces do)."""
    n = len(ring)
    places = cage.points[ring]
    if n in (3, 4):
        points, faces = np.zeros((0, 3)), [tuple(ring)]
    elif n % 2:  # (no grid of four-cornered faces has an odd rim)
        points = places.mean(axis=0)[None]
        faces = [(ring[i], ring[(i + 1) % n], len(cage.points)) for i in range(n)]
    else:
        a = n // 4
        b = n // 2 - a
        at = {}
        for i in range(a):
            at[(i, 0)], at[(a - i, b)] = i, a + b + i
        for j in range(b):
            at[(a, j)], at[(0, b - j)] = a + j, 2 * a + b + j
        new, points = {}, []
        for i in range(1, a):
            for j in range(1, b):
                s, t = i / a, j / b
                near = {k: places[v] for k, v in at.items()}
                points.append((1 - t) * near[(i, 0)] + t * near[(i, b)] + (1 - s) * near[(0, j)]
                              + s * near[(a, j)] - (1 - s) * (1 - t) * near[(0, 0)]
                              - s * (1 - t) * near[(a, 0)] - (1 - s) * t * near[(0, b)]
                              - s * t * near[(a, b)])  # fmt: skip
                new[(i, j)] = len(cage.points) + len(points) - 1
        number = {k: ring[v] for k, v in at.items()}
        number.update(new)
        faces = [(number[(i, j)], number[(i + 1, j)], number[(i + 1, j + 1)], number[(i, j + 1)])
                 for i in range(a) for j in range(b)]  # fmt: skip
        points = np.array(points).reshape(-1, 3)
    return fc.Cage(np.vstack([cage.points, points]), cage.faces + faces, cage.creases, cage.corners,
                   cage.tees, cage.frozen, cage.symmetry, cage.knots)  # fmt: skip


# -------------------------------------------------------------------- lines of a sketch
class Line:
    """A sketch's curve or chain of curves as many places in a row (steps small enough to read the
    curve from) and the numbers of its corners. closed: the last place joins the first (which is
    not repeated)."""

    def __init__(self, points, corners=(), closed=False):
        points = np.array(points, dtype=float).reshape(-1, 3)
        if closed and len(points) > 1 and np.linalg.norm(points[0] - points[-1]) < 1e-9:
            points = points[:-1]
        if len(points) < (3 if closed else 2):
            raise FormError(tr("The curve is too short."))
        self.points, self.closed = points, bool(closed)
        last = len(points) - 1
        self.corners = sorted({int(i) for i in corners if closed or 0 < i < last})
        chain = np.vstack([points, points[:1]]) if closed else points
        self.chain = chain
        self.along = np.concatenate(
            [[0.0], np.cumsum(np.linalg.norm(np.diff(chain, axis=0), axis=1))]
        )
        self.length = float(self.along[-1])
        if self.length < 1e-9:
            raise FormError(tr("The curve has no length."))

    def at(self, distance):
        """The place at a distance along it."""
        if self.closed:
            distance = np.mod(distance, self.length)
        return np.column_stack(
            [np.interp(distance, self.along, self.chain[:, d]) for d in range(3)]
        )

    def _turning(self):
        """How much the line bends at each of its places, for spacing by curvature."""
        steps = np.diff(self.chain, axis=0)
        ways = steps / np.maximum(np.linalg.norm(steps, axis=1), 1e-300)[:, None]
        cos = np.clip(np.einsum("ij,ij->i", ways[:-1], ways[1:]), -1, 1)
        bend = np.zeros(len(self.chain))
        bend[1:-1] = np.arccos(cos)
        bend[list(self.corners)] = 0.0
        return bend

    def spread(self, faces, spacing="uniform", start=0.0):
        """(distances, numbers of those that are corners) of the ends of `faces` faces along it (more
        when it has more pieces between corners). Corners always are ends. curvature: closer
        together where it bends."""
        if spacing not in ("uniform", "curvature"):
            raise FormError("Spacing is Uniform or Curvature.")  # no-tr
        marks = [float(self.along[i]) for i in self.corners]
        if self.closed:
            first = marks[0] if marks else float(start)
            ends = marks + [marks[0] + self.length] if marks else [first, first + self.length]
        else:
            ends = [0.0] + marks + [self.length]
        measure = self.along
        if spacing == "curvature":
            weight = np.cumsum(self._turning())
            whole = weight[-1]
            if whole > 1e-6:
                measure = 0.25 * self.along / self.length + 0.75 * weight / whole
        whole = measure[-1]

        def to(distance):
            turns, rest = divmod(distance, self.length)
            if rest < 1e-9 * self.length and turns:
                turns, rest = turns - 1, self.length
            return turns * whole + float(np.interp(rest, self.along, measure))

        def back(value):
            turns, rest = divmod(value, whole)
            return turns * self.length + float(np.interp(rest, measure, self.along))

        pieces = [(to(a), to(b)) for a, b in zip(ends, ends[1:])]
        counts = _shares([b - a for a, b in pieces], max(faces, len(pieces)))
        out, corners = [], []
        for i, ((a, b), count) in enumerate(zip(pieces, counts)):
            if marks and (self.closed or i):
                corners.append(len(out))
            out.append(ends[i])
            out += [back(a + (b - a) * k / count) for k in range(1, count)]
        if not self.closed:
            out.append(self.length)
        return np.array(out), corners

    def sample(self, faces, spacing="uniform", start=0.0):
        """(places, numbers of the corners)."""
        distances, corners = self.spread(faces, spacing, start)
        return self.at(distances), corners

    def directions(self, distances):
        """The way the line runs at those distances: the mean of both sides at a corner."""
        small = min(1e-3 * self.length, self.length / len(self.chain) / 2.0)
        distances = np.asarray(distances, dtype=float)
        one = distances if self.closed else np.minimum(distances, self.length - small)
        two = distances if self.closed else np.maximum(distances, small)
        after = self.at(one + small) - self.at(one)
        before = self.at(two) - self.at(two - small)
        after /= np.linalg.norm(after, axis=1)[:, None]
        before /= np.linalg.norm(before, axis=1)[:, None]
        return before, after

    def normal(self):
        """The plane the line lies in (Newell), or None when it is straight."""
        out = np.cross(self.points, np.roll(self.points, -1, axis=0)).sum(axis=0)
        middle = self.points - self.points.mean(axis=0)
        _u, s, v = np.linalg.svd(np.vstack([middle, np.zeros((3, 3))]), full_matrices=False)
        if s[1] < 1e-9 * s[0]:
            return None
        size = np.linalg.norm(np.cross(middle, np.roll(middle, -1, axis=0)).sum(axis=0))
        if size > 1e-9 * self.length**2:
            out = np.cross(middle, np.roll(middle, -1, axis=0)).sum(axis=0)
            return out / np.linalg.norm(out)
        return v[2]


def _shares(sizes, count):
    """`count` faces dealt over pieces by their sizes: at least one each, the largest rests first."""
    sizes = np.maximum(np.asarray(sizes, dtype=float), 1e-12)
    want = sizes / sizes.sum() * count
    out = np.maximum(1, np.floor(want + 1e-9)).astype(int)
    while out.sum() < count:
        out[int(np.argmax(want - out))] += 1
    while out.sum() > count and (out > 1).any():
        out[int(np.argmax(np.where(out > 1, out - want, -np.inf)))] -= 1
    return out.tolist()


def polyline(places, closed=False):
    """A Line of straight pieces, a corner at every place."""
    return Line(places, range(len(places)), closed)


def _line(profile):
    return profile if isinstance(profile, Line) else polyline(profile)


# -------------------------------------------------------------------- from sketches
def extrude(profile, sides, normal=None, faces=8, spacing="uniform", keep_creases=False):
    """profile: a Line in a plane. sides: [(distance, taper angle, front faces)] for One Side, two of
    them for Two Sides (the second counts the other way). normal: the plane's (needed for a
    straight line)."""
    profile = _line(profile)
    normal = profile.normal() if normal is None else _unit(normal)
    if normal is None:
        raise FormError(tr("Choose the direction: the curve is straight."))
    distances, corners = profile.spread(_count(tr("Faces"), faces, 1), spacing)
    base = profile.at(distances)
    sides = [(float(d), float(a), _count(tr("Front Faces"), n, 1)) for d, a, n in sides]
    if not sides or all(abs(d) < 1e-6 for d, _a, _n in sides):
        raise FormError(tr("The distance must not be 0."))
    out_way = _outward_ways(profile, base, distances, normal)
    rows = [base]
    for number, (distance, angle, count) in enumerate(sides):
        if abs(distance) < 1e-6:
            continue
        if abs(angle) >= 89.0:
            raise FormError(tr("The taper angle must be between -89 and 89 degrees."))
        way = normal * (distance if number == 0 else -distance)
        wider = math.tan(math.radians(angle)) * abs(distance)
        new = [base + way * k / count + out_way * wider * k / count for k in range(1, count + 1)]
        sides_, last = (np.roll(p, -1, axis=0) - p for p in (base, new[-1]))
        if wider and profile.closed and (np.einsum("ij,ij->i", sides_, last) <= 0).any():
            raise FormError(tr("The taper is too steep: the outline closes up before the end."))
        rows = rows + new if number == 0 else new[::-1] + rows
    sharp, soft = (corners, ()) if keep_creases else ((), corners)
    return grid(rows, round_=profile.closed, sharp=sharp, soft=soft, away=True)


def _area(ring, normal):
    return float(np.cross(ring, np.roll(ring, -1, axis=0)).sum(axis=0) @ normal) / 2.0


def _outward_ways(profile, base, distances, normal):
    """For each place of a flat line, the step that makes the outline 1 mm wider (a mitre at
    corners)."""
    before, after = profile.directions(distances)
    a = np.cross(before, normal)
    b = np.cross(after, normal)
    a /= np.linalg.norm(a, axis=1)[:, None]
    b /= np.linalg.norm(b, axis=1)[:, None]
    out = a + b
    out /= np.maximum(1.0 + np.einsum("ij,ij->i", a, b), 0.1)[:, None]
    return -out if profile.closed and _area(base, normal) < 0 else out


def turn_about(axis, angle):
    """The 3 x 3 matrix of a turn (Rodrigues)."""
    x, y, z = _unit(axis)
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * (k @ k)


def revolve(profile, origin, axis, angle=360.0, revolve_faces=8, faces=4, spacing="uniform",
            symmetric=False, keep_creases=False, symmetry=None):  # fmt: skip
    """angle: 360 closes it; symmetric: half of a smaller angle to each side. symmetry:
    {"circular": n} for a whole turn."""
    profile, origin, axis = _line(profile), np.asarray(origin, dtype=float), _unit(axis)
    angle = float(angle)
    if not 1e-6 < abs(angle) <= 360.0 + 1e-9:
        raise FormError(tr("The angle must be between 0 and 360 degrees."))
    whole = abs(angle) >= 360.0 - 1e-9
    n = _count(tr("Faces around"), revolve_faces, 3 if whole else 1)
    line, corners = profile.sample(_count(tr("Faces"), faces, 1), spacing)
    out = line - origin
    out = out - np.outer(out @ axis, axis)
    away, scale = np.linalg.norm(out, axis=1), float(np.ptp(line, axis=0).max())
    ways = out[away > 1e-7 * scale]
    if not len(ways):
        raise FormError(tr("The curve lies on the axis: there is nothing to revolve."))
    flat = np.linalg.svd(ways, full_matrices=False)[2][0]
    side = ways @ flat
    if (side > 1e-7 * scale).any() and (side < -1e-7 * scale).any():
        raise FormError(tr("The curve crosses the axis."))
    line = np.where((away <= 1e-7 * scale)[:, None], line - out, line)
    start = -angle / 2.0 if symmetric and not whole else 0.0
    steps = [math.radians(start + angle * k / n) for k in range(n if whole else n + 1)]
    turned = [(line - origin) @ turn_about(axis, a).T + origin for a in steps]
    sharp, soft = (corners, ()) if keep_creases else ((), corners)
    cage = grid(turned, round_=profile.closed, closed=whole, sharp=sharp, soft=soft)
    # outside is away from the axis (the middle of the outline for a closed one)
    a, b = turned[0], turned[1]
    along = (np.roll(a, -1, axis=0) if profile.closed else np.vstack([a[1:], a[-1:]])) - a
    if profile.closed:
        from_ = a - a.mean(axis=0)
    else:
        from_ = (a - origin) - np.outer((a - origin) @ axis, axis)
    if float(np.einsum("ij,ij->i", np.cross(along, b - a), from_).sum()) < 0:
        cage = flipped(cage)
    cage = outward(cage)
    around = int((symmetry or {}).get("circular", 0))
    if around:
        if not whole or n % around:
            raise FormError(tr("Circular symmetry needs a whole turn whose faces it can share out."))
        cage.symmetry.append({"kind": "circular", "origin": origin.tolist(), "axis": axis.tolist(),
                              "count": around, "on": [cage.points[0].tolist()]})  # fmt: skip
    return cage


def frames(places, before, after, closed, first=None):
    """(across, up) at each place along a path: they turn with the path and never about it (the
    double reflection method: Wang, Juttler, Zheng and Liu, "Computation of Rotation Minimizing
    Frames", 2008). Round a closed path the twist left over is spread along it."""
    middle = before + after
    size = np.linalg.norm(middle, axis=1)
    if (size < 1e-3).any():
        raise FormError(tr("The path turns straight back on itself."))
    middle = middle / size[:, None]
    if first is None:
        first = np.eye(3)[int(np.argmin(abs(middle[0])))]
    across = [_unit(np.cross(np.cross(middle[0], first), middle[0]))]
    order = list(range(1, len(places))) + ([0] if closed else [])
    last = 0
    for i in order:
        v = places[i] - places[last]
        c = float(v @ v)
        r, t = across[-1], middle[last]
        if c > 1e-24:
            r, t = r - 2.0 / c * (v @ r) * v, t - 2.0 / c * (v @ t) * v
        w = middle[i] - t
        c = float(w @ w)
        if c > 1e-24:
            r = r - 2.0 / c * (w @ r) * w
        across.append(_unit(r - (r @ middle[i]) * middle[i]))
        last = i
    if closed:
        end, a = across.pop(), across[0]
        twist = math.atan2(float(np.cross(end, a) @ middle[0]), float(end @ a))
        along = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(places, axis=0), axis=1))])
        whole = along[-1] + np.linalg.norm(places[0] - places[-1])
        across = [turn_about(t, twist * s / whole) @ r for t, r, s in zip(middle, across, along)]
    across = np.array(across)
    return middle, across, np.cross(middle, across)


def sweep(profile, path, faces=8, path_faces=8, spacing="uniform", orientation="perpendicular",
          distance=1.0, keep_creases=False):  # fmt: skip
    """distance: how much of the path, 0 to 1. The profile keeps its place to the path's start (or to
    the nearer end of the path)."""
    profile, path = _line(profile), _line(path)
    if not 0 < float(distance) <= 1.0:
        raise FormError(tr("The distance is a part of the path: more than 0, at most 1."))
    if orientation not in ("perpendicular", "parallel"):
        raise FormError("Orientation is Perpendicular or Parallel.")  # no-tr
    line, corners = profile.sample(_count(tr("Faces"), faces, 1), spacing)
    if not path.closed:
        middle = line.mean(axis=0)
        if np.linalg.norm(path.points[-1] - middle) < np.linalg.norm(path.points[0] - middle):
            last = len(path.points) - 1
            path = Line(path.points[::-1], [last - i for i in path.corners])
    if distance < 1.0:
        far = path.length * float(distance)
        kept = [i for i in range(len(path.chain)) if path.along[i] < far - 1e-9]
        path = Line(np.vstack([path.chain[kept], path.at([far])]),
                    [i for i in path.corners if i in kept])  # fmt: skip
    least = max(1, len(path.corners) + (0 if path.closed else 1), 3 if path.closed else 1)
    distances, bends = path.spread(max(_count(tr("Path Faces"), path_faces, 1), least), spacing)
    places = path.at(distances)
    before, after = path.directions(distances)
    middle, across, up = frames(places, before, after, path.closed)
    local = line - places[0]
    rows = []
    for i, place_ in enumerate(places):
        if orientation == "parallel":
            rows.append(local + place_)
            continue
        there = np.outer(local @ across[0], across[i]) + np.outer(local @ up[0], up[i])
        there += np.outer(local @ middle[0], middle[i])
        if i in bends:  # (a mitre: wider across the corner)
            fold = after[i] - before[i]
            if np.linalg.norm(fold) > 1e-9:
                fold = fold / np.linalg.norm(fold)
                wide = 1.0 / max(float(middle[i] @ after[i]), 0.1)
                there += np.outer(there @ fold, fold) * (wide - 1.0)
        rows.append(there + place_)
    if np.ptp(np.array(rows)[:, 0], axis=0).max() < 1e-9:
        raise FormError(tr("The path has no length here."))
    sharp, soft = (corners, ()) if keep_creases else ((), corners)
    return grid(rows, round_=profile.closed, closed=path.closed, sharp=sharp, soft=soft,
                soft_rows=bends, away=True)  # fmt: skip


def loft(profiles, faces=8, loft_faces=None, closed=False, spacing="uniform", ends=(None, None),
         rails=(), keep_creases=False):  # fmt: skip
    """profiles: Lines, all open or all closed, in their order. loft_faces: along the whole loft
    (None: two between each pair). ends: for the first and the last, None (Free) or (direction,
    weight): the surface leaves that way. rails: Lines the surface is bent to between the profiles.
    """
    lines = [_line(p) for p in profiles]
    if len(lines) < 2 or (closed and len(lines) < 3):
        raise FormError(tr("A closed loft needs three profiles.") if closed
                        else tr("A loft needs two profiles."))  # fmt: skip
    if len({p.closed for p in lines}) > 1:
        raise FormError(tr("The profiles must all be closed or all be open."))
    round_ = lines[0].closed
    n = max([_count(tr("Width Faces"), faces, 3 if round_ else 1)]
            + [len(p.corners) + (0 if round_ else 1) for p in lines])  # fmt: skip
    rows, marks = _alike(lines, n, spacing)
    corners = sorted(set.intersection(*map(set, marks)))
    count = len(lines) if closed else len(lines) - 1
    loft_faces = 2 * count if loft_faces is None else _count(tr("Length Faces"), loft_faces, 1)
    loft_faces = max(loft_faces, count, 3 if closed else 1)
    gaps = [float(np.linalg.norm(rows[(i + 1) % len(rows)] - rows[i], axis=1).mean())
            for i in range(count)]  # fmt: skip
    if min(gaps) < 1e-9:
        raise FormError(tr("Two profiles lie on each other."))
    shares, leave = _shares(gaps, loft_faces), _leaving(rows, gaps, closed, ends)
    out, station = [], []
    for i in range(count):
        a, b = rows[i], rows[(i + 1) % len(rows)]
        for k in range(shares[i]):
            t = k / shares[i]
            out.append((1 + 2 * t) * (1 - t) ** 2 * a + t * (1 - t) ** 2 * gaps[i] * leave[i][0]
                       + t * t * (3 - 2 * t) * b + t * t * (t - 1) * gaps[i] * leave[i][1])  # fmt: skip
            station.append((i, t))
    if not closed:
        out.append(rows[-1])
        station.append((len(rows) - 1, 0.0))
    for change in _to_rails(rows, out, station, [_line(r) for r in rails], closed):
        out = [row + c for row, c in zip(out, change)]
    corner = np.zeros((len(rows), n))
    for i, marked in enumerate(marks):
        corner[i, marked] = 1.0
    soft = np.array([corner[i] * (1 - t) + corner[(i + 1) % len(rows)] * t for i, t in station])
    sharp = corners if keep_creases else ()
    soft[:, list(sharp)] = 0.0
    return grid(out, round_=round_, closed=closed, sharp=sharp, soft=soft, away=True)


def _alike(lines, n, spacing):
    """Each profile's places so that place i of one goes to place i of the next: turned the same way
    round, and begun where the lines between them are shortest."""
    rows, marks = [], []
    for line in lines:
        starts = [0.0] if not line.closed or line.corners else line.length / n * np.arange(8) / 8.0
        best = None
        for start in starts:
            places, corners = line.sample(n, spacing, start)
            for back in (False, True):
                p = places[::-1] if back else places
                c = [len(places) - 1 - i for i in corners] if back else corners
                for shift in range(n if line.closed else 1):
                    q = np.roll(p, -shift, axis=0)
                    if not rows:
                        best = (0.0, q, c) if best is None else best
                        break
                    one, two = rows[-1] - rows[-1].mean(axis=0), q - q.mean(axis=0)
                    cost = float(((one - two) ** 2).sum())
                    if best is None or cost < best[0] * (1 - 1e-9) - 1e-12:
                        best = (cost, q, [(i - shift) % n for i in c])
        rows.append(best[1])
        marks.append(best[2])
    return rows, marks


def _leaving(rows, gaps, closed, ends):
    """For each gap between profiles, (the surface's direction at its start, at its end) per mm."""
    count, last = len(gaps), len(rows) - 1
    ways = []
    for i in range(len(rows)):
        if closed or 0 < i < last:
            a, b = gaps[(i - 1) % count], gaps[i % count]
            before = (rows[i] - rows[i - 1]) / a
            after = (rows[(i + 1) % len(rows)] - rows[i]) / b
            ways.append((b * before + a * after) / (a + b))
        else:
            ways.append(None)
    if not closed:
        for i, near, gap in ((0, 1, gaps[0]), (last, last - 1, gaps[-1])):
            given = ends[0 if i == 0 else 1]
            straight = (rows[near] - rows[i]) / gap * (1 if i == 0 else -1)
            if given is not None:
                way = np.asarray(given[0], dtype=float)
                way = way / np.linalg.norm(way, axis=-1, keepdims=True)
                ways[i] = np.broadcast_to(way * float(given[1]), rows[i].shape)
            elif ways[near] is None:
                ways[i] = None
            else:  # (free: no bend at the end itself)
                ways[i] = 1.5 * straight - 0.5 * ways[near]
        if last == 1:
            straight = (rows[1] - rows[0]) / gaps[0]
            for i in (0, 1):
                if ways[i] is None:
                    ways[i] = (
                        straight if ways[1 - i] is None else 1.5 * straight - 0.5 * ways[1 - i]
                    )
    return [(ways[i], ways[(i + 1) % len(rows)]) for i in range(count)]


def _to_rails(rows, out, station, rails, closed):
    """One list of changes: how far each place of the loft moves so that the surface follows the
    rails. Each rail pulls the places near it more than those near another rail."""
    if not rails:
        return []
    found = []
    for rail in rails:
        fine = rail.at(np.linspace(0, rail.length, 2001))
        hits = []
        for row in rows:
            ring = np.vstack([row, row[:1]])
            far, where = np.inf, None
            for c in range(len(row) if closed or len(row) > 2 else len(row) - 1):
                a, b = ring[c], ring[c + 1]
                t = np.clip((fine - a) @ (b - a) / max(float((b - a) @ (b - a)), 1e-24), 0, 1)
                d = np.linalg.norm(a + t[:, None] * (b - a) - fine, axis=1)
                k = int(np.argmin(d))
                if d[k] < far:
                    far, where = float(d[k]), (k / 2000.0 * rail.length, c + float(t[k]))
            if far > 0.05 * float(np.ptp(np.vstack(rows), axis=0).max()):
                raise FormError(tr("A rail does not touch every profile."))
            hits.append(where)
        found.append((rail, hits))
    changes = []
    n = len(rows[0])
    for row, (i, t) in zip(out, station):
        change, weight = np.zeros_like(row), np.zeros(n)
        if t:
            for rail, hits in found:
                j = (i + 1) % len(rows)
                want = rail.at([hits[i][0] * (1 - t) + hits[j][0] * t])[0]
                c1, c2 = hits[i][1], hits[j][1]
                if abs(c2 - c1) > n / 2.0:
                    c2 += n if c2 < c1 else -n
                c = (c1 * (1 - t) + c2 * t) % n
                k, part = int(c), c - int(c)
                have = row[k] * (1 - part) + row[(k + 1) % n] * part
                far = abs(np.arange(n) - c)
                far = np.minimum(far, n - far) if len(row) > 2 else far
                pull = 1.0 / (far + 1e-3) ** 2
                change += pull[:, None] * (want - have)
                weight += pull
            change /= weight[:, None]
        changes.append(change)
    return [changes]


# -------------------------------------------------------------------- Face
def face(cage, corners):
    """(Cage, {"faces": [the new one]}): a face over corners in a row, each the number of a point of
    the form or a new place (x, y, z). Drawn on a form's open edge it takes that edge's points; the
    side it looks to is the neighbours'. cage: None for the first face."""
    cage = cage or fc.Cage(np.zeros((0, 3)), [])
    points, new = cage.points.tolist(), []
    for corner in corners:
        if isinstance(corner, (int, np.integer)):
            if not 0 <= corner < len(cage.points):
                raise FormError(tr("That point is not there."))
            new.append(int(corner))
        else:
            new.append(len(points))
            points.append([float(x) for x in corner])
    if len(new) < 3 or len(set(new)) != len(new):
        raise FormError(tr("A face needs three or more different corners."))
    where = np.array([points[i] for i in new])
    size = float(np.ptp(where, axis=0).max())
    if min(np.linalg.norm(a - b) for a, b in zip(where, np.roll(where, 1, axis=0))) < 1e-6 * size:
        raise FormError(tr("Two corners of the face are at the same place."))
    ways = {(a, b) for f in cage.faces for a, b in zip(f, f[1:] + f[:1])}
    edges = cage.edges()
    if any(len(edges.get(fc.edge(a, b), ())) > 1 for a, b in zip(new, new[1:] + new[:1])):
        raise FormError(tr("Two faces already meet at that edge. Pick an open edge."))
    if any((a, b) in ways for a, b in zip(new, new[1:] + new[:1])):
        new = new[::-1]
    if any((a, b) in ways for a, b in zip(new, new[1:] + new[:1])):
        raise FormError(tr("The faces beside this one look opposite ways. Unify them first."))
    out = fc.Cage(points, cage.faces + [new], cage.creases, cage.corners, cage.tees, cage.frozen,
                  cage.symmetry, cage.knots)  # fmt: skip
    return out, {"faces": [len(cage.faces)]}


def edge_face(cage, picked, one, two):
    """Face, Edge mode: an open edge (a, b) and the two other corners; `one` lies beside b."""
    return face(cage, [picked[0], picked[1], one, two])


def chain_faces(cage, chain, places):
    """Face, Chain mode: a row of faces along open edges: chain: their points in a row, places: the
    same number of new corners, one beside each. (Cage, {"faces": [...]})."""
    if len(chain) != len(places) or len(chain) < 2:
        raise FormError("Give one new corner for each point of the chain.")  # no-tr
    out, new, last = cage, [], None
    for i in range(len(chain) - 1):
        far = [places[i] if last is None else last, places[i + 1]]
        there = len(out.points)
        out, picks = face(out, [chain[i], chain[i + 1], far[1], far[0]])
        # (the first new place of each call is the far corner beside i + 1)
        last = places[i + 1] if isinstance(places[i + 1], (int, np.integer)) else there
        new += picks["faces"]
    return out, {"faces": new}
