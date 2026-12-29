# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which pairs of a big design have to be compared at all (interference; analysis.interference asks here).

A big assembly took minutes for one position (until 2026-12-28): every pair of bodies whose boxes meet
went through OpenCASCADE's boolean, and what only depends on one body (its volume, points
inside it, is it sound) was worked out again for every pair it is in. Now:

  * what belongs to one body is kept with its shape (Known), also for all its copies and other places;
  * `relation` says without the kernel that two bodies are clear of each other, or that one lies wholly
    inside the other (then what they share is that body). It looks at meshes as coarse as the 3D view's,
    and only answers when the two surfaces are farther apart than the meshes can be wrong (margin): all
    that touches, or nearly does, goes to the kernel. A mesh that is not closed answers nothing;
  * a pair is remembered with how the two stand to each other: bodies that move together, and copies of
    the same pair, are not compared again.

COUNTS says what was done (tests count it: seconds differ from computer to computer). No Qt."""

import collections
import hashlib

import FreeCAD as App

LINEAR = 0.05  # mm: how far a mesh may lie off its surface ...
ANGULAR = 0.5  # rad (the 3D view's)
FINER = (1.0, 0.4)  # tried one after the other until the mesh closes
SAFETY = 2.0  # ... and how many times that is not trusted
MOST_PAIRS = 400000  # triangle pairs looked at for one pair of bodies; more: the kernel does it
KEEP_SHAPES = 600
KEEP_PAIRS = 6000
KEEP_PLACES = 400  # bodies at a place, with the boxes of their faces
KEEP_WAYS = 60  # places of one pair (the steps of a motion study)
SAME_PLACE = 1e-9  # mm, and for the turning
COUNTS = {"kept": 0, "apart": 0, "inside": 0, "kernel": 0, "meshes": 0}
_SHAPES = collections.OrderedDict()  # _Itself -> Known
_WRITTEN = collections.OrderedDict()  # what a shape is written as (hashed) -> Known
_MEASURED = collections.OrderedDict()  # (Known's number, its place) -> body_gap.Measured
_PAIRS = collections.OrderedDict()  # (Known's number, Known's number) -> [(matrix, options, result)]


def reset_counts():
    for key in COUNTS:
        COUNTS[key] = 0


def forget():
    _SHAPES.clear()
    _WRITTEN.clear()
    _MEASURED.clear()
    _PAIRS.clear()
    HARD.clear()


# -- one body -----------------------------------------------------------------------------------------
class Known:
    """What does not depend on where a body stands. `shape`: at its own origin, without a mesh."""

    _count = 0

    def __init__(self, shape):
        Known._count += 1
        self.number = Known._count
        self.shape = shape.copy(False, False)
        self._mesh = self._facts = self._corners = self._volume = self._winding = self._ends = self._free = None

    @property
    def facts(self):
        """(signed volumes of its solids, points inside it, is it free-form, is it sound)."""
        if self._facts is None:
            from . import boolean_guard as guard
            from . import mass_exact

            volumes = guard._volumes(self.shape)
            free = mass_exact.free_form(self.shape)
            self._facts = volumes, guard.probes(self.shape, volumes=volumes), free, self.shape.isValid()
        return self._facts

    @property
    def mesh(self):
        """Its triangles (n, 3, 3), None when they do not close or are not all there."""
        if self._mesh is None:
            self._mesh = _triangles(self.shape)
            COUNTS["meshes"] += 1
        return self._mesh if len(self._mesh) else None

    @property
    def volume(self):
        """As Measure gives it."""
        if self._volume is None:
            from . import mass_exact

            self._volume = mass_exact.volume(self.shape)
        return self._volume

    @property
    def winding(self):
        """Does it have a face that winds round (a modeled thread, a coil)?"""
        if self._winding is None:
            from . import kernel_limit

            self._winding = any(
                f.Surface.TypeId == "Part::GeomBSplineSurface" and kernel_limit.winds(f)
                for f in self.shape.Faces
            )
        return self._winding

    @property
    def free_form_faces(self):
        """Has it faces of the kind that threads and springs have: slow to measure?"""
        if self._free is None:
            self._free = any(f.Surface.TypeId == "Part::GeomBSplineSurface" for f in self.shape.Faces)
        return self._free

    def ends(self, place):
        """(low, high) of a box in design coordinates that holds it, standing at `place`."""
        import numpy as np

        if self._ends is None:
            mesh = self.mesh
            if mesh is not None:  # (its triangles' corners, and what a mesh may be short)
                self._ends = np.unique(mesh.reshape(-1, 3), axis=0), LINEAR * SAFETY
            else:
                from . import body_gap

                box = body_gap.Measured(self.shape).box
                self._ends = np.array([tuple(box.getPoint(k)) for k in range(8)]), 0.0
        points, more = self._ends
        points = _moved(points, place)
        return points.min(0) - more, points.max(0) + more

    @property
    def corners(self):
        """A point on each of its shells (outer ones and those of closed spaces)."""
        if self._corners is None:
            self._corners = [tuple(s.Vertexes[0].Point) for s in self.shape.Shells if s.Vertexes]
        return self._corners


def _triangles(shape):
    import numpy as np

    try:
        import MeshPart

        if any(not s.Vertexes for s in shape.Shells):
            return np.zeros((0, 3, 3))
        area = shape.Area
        for fine in FINER:  # (the coarse mesh of a curved wall now and then has a gap)
            mesh = MeshPart.meshFromShape(
                Shape=shape.copy(False, False), LinearDeflection=LINEAR * fine, AngularDeflection=ANGULAR * fine
            )
            points, faces = mesh.Topology
            points, faces = np.array([tuple(p) for p in points], dtype=float), np.array(faces, dtype=int)
            # (a face the mesher gave up on, or made up: the area says so)
            if _closed(faces, len(points)) and abs(mesh.Area - area) <= 0.05 * area:
                return points[faces]
    except Exception:
        pass
    return np.zeros((0, 3, 3))


def _closed(faces, count):
    """Every side of a triangle is met by one that runs the other way (as often: two pieces that touch
    along a line are fine)."""
    import numpy as np

    if not len(faces):
        return False
    sides = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]).astype(np.int64)
    there = np.sort(sides[:, 0] * count + sides[:, 1])
    return bool((there == np.sort(sides[:, 1] * count + sides[:, 0])).all())


class _Itself:
    """The key of a shape wherever it stands. (Not shape_id: isSame also compares the places, and one that is set to
    nothing is a new place to OpenCASCADE each time.)"""

    __slots__ = ("shape", "number")

    def __init__(self, shape):
        self.shape = shape
        self.number = hash((shape.Orientation,) + tuple(shape.countElement(k) for k in ("Face", "Edge", "Vertex")))

    def __eq__(self, other):
        return self.number == other.number and bool(self.shape.isPartner(other.shape))

    def __hash__(self):
        return self.number


def known(shape):
    """(the Known of a shape wherever it stands, its placement)."""
    import Part

    place = App.Placement(shape.Placement)
    own = Part.Shape(shape)
    own.Placement = App.Placement()
    key = _Itself(own)
    found = _SHAPES.get(key)
    if found is None:
        found = _SHAPES[key] = _written(own)
        while len(_SHAPES) > KEEP_SHAPES:
            _SHAPES.popitem(last=False)
    else:
        _SHAPES.move_to_end(key)
    return found, place


def _written(own):
    """The Known of a new shape: that of an equal one, when there was one. (Compute All and Undo make every body
    anew; most come out as they were, to the last digit, and all their pairs were compared again.)"""
    try:
        text = own.copy(False, False).exportBrepToString()
        key = hashlib.sha256(text.encode("utf-8", "replace")).digest() if text else None
    except Exception:
        key = None
    if key is None:
        return Known(own)
    found = _WRITTEN.get(key)
    if found is None:
        found = _WRITTEN[key] = Known(own)
        while len(_WRITTEN) > KEEP_SHAPES:
            _WRITTEN.popitem(last=False)
    else:
        _WRITTEN.move_to_end(key)
    return found


def of_body(obj):
    """known() of a body (or a loose solid) where it shows: bodies.global_shape without its copy."""
    found, place = known(obj.Shape)
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        parent = None
    if parent is not None:
        place = parent.getGlobalPlacement().multiply(place)
    return found, place


def _moved(points, place):
    import numpy as np

    matrix = np.array(_numbers(place)).reshape(4, 4)
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def standing(a, place):
    """The shape of a Known at `place`."""
    shape = a.shape.copy(False, False)
    shape.Placement = App.Placement(place)
    return shape


def measured(a, place):
    """body_gap.Measured of a Known at `place`, kept: most bodies stand still when one moves."""
    from . import body_gap

    key = a.number, _numbers(place)
    found = _MEASURED.get(key)
    if found is None:
        found = _MEASURED[key] = body_gap.Measured(standing(a, place))
        while len(_MEASURED) > KEEP_PLACES:
            _MEASURED.popitem(last=False)
    else:
        _MEASURED.move_to_end(key)
    return found


# -- two bodies: what was found before --------------------------------------------------------------
def _numbers(place):
    return tuple(place.toMatrix().A)


def same_way(matrix, other):
    return all(abs(x - y) <= SAME_PLACE for x, y in zip(matrix, other))


def recall(a, b, way, options=()):
    """What `keep` was given for these two, standing like this to each other; None: nothing."""
    ways = _PAIRS.get((a.number, b.number))
    if ways is None:
        return None
    now = _numbers(way)
    for matrix, had, result in ways:
        if had == options and same_way(matrix, now):
            COUNTS["kept"] += 1
            _PAIRS.move_to_end((a.number, b.number))
            return result
    return None


def keep(a, b, way, result, options=()):
    ways = _PAIRS.setdefault((a.number, b.number), [])
    ways.append((_numbers(way), options, result))
    del ways[:-KEEP_WAYS]
    while len(_PAIRS) > KEEP_PAIRS:
        _PAIRS.popitem(last=False)


HARD = set()  # (Known's number, Known's number) of pairs OpenCASCADE did not come back from


def by_rays(a, at_a, b, at_b, so_far=None):
    """What two Known share, counted along rays (overlap_rays.py): first in the meshes that are here, which
    takes a moment (`so_far` is told), then in fine ones, which can take long too."""
    from . import overlap_rays

    one, other = standing(a, at_a), standing(b, at_b)
    if so_far is not None and a.mesh is not None and b.mesh is not None:
        meshes = [_moved(a.mesh, at_a), _moved(b.mesh, at_b)]
        so_far(*overlap_rays.overlap(one, other, meshes=meshes, deep=2.0 * LINEAR * SAFETY))
    return overlap_rays.overlap(one, other)


# -- two bodies: without the kernel -------------------------------------------------------------------
APART, FIRST, SECOND = "apart", "the first lies in the second", "the second lies in the first"


def relation(a, b, way):
    """APART, FIRST or SECOND for two Known (`way`: b's placement seen from a), or None: ask the
    kernel."""
    import numpy as np

    one, other = a.mesh, b.mesh
    if one is None or other is None:
        return None
    other = _moved(other, way)
    margin = 2.0 * LINEAR * SAFETY
    if not _clear(one, other, margin):
        return None
    corners = _moved(np.array(b.corners).reshape(-1, 3), way)
    in_first = [_inside(one, p) for p in corners]
    in_second = [_inside(other, np.array(p)) for p in a.corners]
    if not in_first or not in_second or None in in_first + in_second:
        return None
    if not any(in_first) and not any(in_second):
        return APART
    if all(in_second) and not any(in_first):
        return FIRST
    if all(in_first) and not any(in_second):
        return SECOND
    return None  # (one of several pieces, or a closed space inside: not said from here)


def _inside(triangles, point):
    """Whether a point lies in a closed mesh, by how much of the view round it the mesh covers (no
    ray that could run along an edge). The point is known not to lie near it. None: not clear."""
    import numpy as np

    a, b, c = (triangles[:, k] - point for k in range(3))
    la, lb, lc = (np.sqrt((v * v).sum(1)) for v in (a, b, c))
    top = (a * np.cross(b, c)).sum(1)
    under = la * lb * lc + (a * b).sum(1) * lc + (b * c).sum(1) * la + (c * a).sum(1) * lb
    round_it = abs(float(np.arctan2(top, under).sum()) / (2.0 * np.pi))
    if abs(round_it - round(round_it)) > 0.05:
        return None
    return round(round_it) % 2 == 1


def _boxed(triangles):
    return triangles.min(1), triangles.max(1)


def _clear(a, b, margin):
    """True when no triangle of a comes within `margin` of one of b, for certain."""
    left = [MOST_PAIRS]
    return _part_clear(a, b, margin, left)


def _part_clear(a, b, margin, left):
    for _again in range(3):  # (only what lies in the room of both)
        was = len(a) + len(b)
        for turn in (0, 1):
            if not len(a) or not len(b):
                return True
            low, high = b.min((0, 1)) - margin, b.max((0, 1)) + margin
            first, last = _boxed(a)
            a = a[((first <= high) & (last >= low)).all(1)]
            a, b = b, a
        if len(a) + len(b) == was:
            break
    if not len(a) or not len(b):
        return True
    if len(a) * len(b) > 400000:  # (halved until few enough stand against each other)
        if len(a) < len(b):
            a, b = b, a
        middle = a.mean(1)
        axis = int((middle.max(0) - middle.min(0)).argmax())
        order = middle[:, axis].argsort()
        half = len(a) // 2
        return _part_clear(a[order[:half]], b, margin, left) and _part_clear(
            a[order[half:]], b, margin, left
        )
    import numpy as np

    (alow, ahigh), (blow, bhigh) = _boxed(a), _boxed(b)
    meet = np.ones((len(a), len(b)), dtype=bool)
    for k in range(3):
        meet &= alow[:, None, k] <= bhigh[None, :, k] + margin
        meet &= ahigh[:, None, k] >= blow[None, :, k] - margin
    i, j = meet.nonzero()
    left[0] -= len(i)
    if left[0] < 0:
        return False
    for k in range(0, len(i), 4000):
        if not _all_apart(a[i[k : k + 4000]], b[j[k : k + 4000]], margin):
            return False
    return True


def _all_apart(p, q, margin):
    """True when for each pair of triangles there is a direction in which more than `margin` lies between
    them. (Without one they may still be apart: then it is not said.)"""
    import numpy as np

    pe, qe = np.roll(p, -1, 1) - p, np.roll(q, -1, 1) - q
    pn, qn = np.cross(pe[:, 0], pe[:, 1]), np.cross(qe[:, 0], qe[:, 1])

    def ways(pe, qe, pn, qn, p, q):
        yield pn
        yield qn
        yield q.mean(1) - p.mean(1)
        for k in range(3):
            yield np.cross(pn, pe[:, k])
            yield np.cross(qn, qe[:, k])
        for k in range(3):
            for m in range(3):
                yield np.cross(pe[:, k], qe[:, m])

    rest = np.arange(len(p))
    count = 18
    for n in range(count):
        if not len(rest):
            return True
        for m, way in enumerate(ways(pe[rest], qe[rest], pn[rest], qn[rest], p[rest], q[rest])):
            if m == n:
                break
        length = np.sqrt((way * way).sum(1))
        good = length > 1e-12
        way = way / np.where(good, length, 1.0)[:, None]
        x, y = np.einsum("nij,nj->ni", p[rest], way), np.einsum("nij,nj->ni", q[rest], way)
        gap = np.maximum(y.min(1) - x.max(1), x.min(1) - y.max(1))
        rest = rest[~(good & (gap > margin))]
    return not len(rest)


# -- two bodies: with the kernel ----------------------------------------------------------------------
def pair(a, at_a, b, at_b, touching=False, threads=None, so_far=None):
    """(volume, shape in design coordinates) two Known share, standing at these places; with `touching`
    (0.0, the faces they share) for two that only touch; (0.0, None): nothing. threads: see
    analysis._overlap. so_far: told (volume, shape) when a good answer is there and a nicer one is
    worked on, which may take too long."""
    from . import analysis, body_gap

    COUNTS["kernel"] += 1
    one, other = measured(a, at_a), measured(b, at_b)
    if body_gap.may_share(one, other, analysis.VOLUME_EPS):
        volume, common = analysis._overlap(
            one.shape, other.shape, threads, _Both(a, at_a, b, at_b), so_far
        )
        if volume > analysis.VOLUME_EPS:
            return volume, common
    if touching:
        shared = analysis._touching(one, other)
        if shared is not None:
            return 0.0, shared
    return 0.0, None


class _Both:
    """What is known of the two bodies of a pair, for the first look at the kernel's answer (good).
    What it does not call good is judged and tried again in full (analysis._common)."""

    def __init__(self, a, at_a, b, at_b):
        self.two = (a, b)
        self.places = (at_a, at_b)
        self.back = (at_a.inverse(), at_b.inverse())

    @property
    def threads(self):
        return self.two[0].winding and self.two[1].winding

    def _in(self, k, point):
        """Whether a point (design coordinates) lies in body k: True or False when it is far enough from
        its faces for the mesh to say, else what the kernel says (None: on or very near a face)."""
        from . import boolean_guard as guard

        own = self.back[k].multVec(point)
        known = self.two[k]
        mesh = known.mesh
        if mesh is not None:
            import numpy as np

            at = np.array(tuple(own))
            if _farther(mesh, at, LINEAR * SAFETY):
                inside = _inside(mesh, at)
                if inside is not None:
                    return inside
        if any(s.isInside(own, guard.NEAR, False) for s in known.shape.Solids):
            return True
        return None if any(s.isInside(own, guard.NEAR, True) for s in known.shape.Solids) else False

    def good(self, found):
        """True when the shape is what the two share, by the same signs as boolean_guard.judge looks
        for: not more than the smaller body, sound, each part of it in both, and nothing missing
        where a point of one body lies well inside the other."""
        from . import analysis
        from . import boolean_guard as guard

        a, b = self.two
        volumes = guard._volumes(found)
        volume = guard._volume(found, volumes)
        own = [guard._volume(k.shape, k.facts[0]) for k in self.two]
        if volume < 0.0 or volume > min(own) * (1.0 + guard.REL) or not (a.facts[3] and b.facts[3]):
            return False
        nothing = volume <= analysis.VOLUME_EPS
        if volumes and (a.facts[2] or b.facts[2]) and not found.isValid():
            return False
        for point in () if nothing else guard.probes(found, 3, volumes):
            if self._in(0, point) is False or self._in(1, point) is False:
                return False
        solids = [] if nothing else found.Solids
        for k, known in enumerate(self.two):
            for point in known.facts[1]:
                point = self.places[k].multVec(point)
                if self._in(1 - k, point) is True:
                    if not any(s.isInside(point, guard.ON, True) for s in solids):
                        return False
        return True


def _farther(triangles, point, room):
    """Whether no triangle comes within `room` of the point, by the boxes of the triangles first."""
    import numpy as np

    low, high = _boxed(triangles)
    near = triangles[((low <= point + room) & (high >= point - room)).all(1)]
    if not len(near):
        return True
    a, b, c = near[:, 0], near[:, 1], near[:, 2]
    normal = np.cross(b - a, c - a)
    length = np.sqrt((normal * normal).sum(1))
    flat = np.abs(((point - a) * normal).sum(1)) / np.where(length > 1e-14, length, 1.0)
    return bool((np.where(length > 1e-14, flat, 0.0) > room).all())  # (off the plane of each: far)
