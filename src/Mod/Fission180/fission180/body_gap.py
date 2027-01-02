# SPDX-License-Identifier: LGPL-2.1-or-later
"""How far apart bodies are, for designs with many parts: OpenCASCADE's distance between two whole
shapes looks at every face of both (5 to 15 s for a screw in a rail of 800 faces, and a design has
dozens of such pairs). Two bodies closer than a limit have faces closer than it: only the faces whose
boxes are that near are measured, and the answer is the same.

COUNTS says how much was measured (tests count it: seconds differ from computer to computer)."""

import FreeCAD as App
from .i18n import tr

ROOM = 1e-3  # mm: added to what is looked at, for what rounding leaves
SHARED = 1e-6  # of the smaller body (and mm3): less than this in common is none
STEP = [None]  # fn(how many pairs are done, of how many) of a window that shows it (contact_progress.py)
COUNTS = {"distances": 0, "faces": 0, "sections": 0, "commons": 0}


class Stopped(BaseException):
    """The person pressed Cancel. Not an Exception: what catches those would go on without the pairs
    that were not looked at, and call bodies loose that touch."""


def looked_at(pairs):
    """The pairs one by one; between two of them the window lives, and Cancel or the AI's Stop ends
    it."""
    from .ai import progress

    for k, pair in enumerate(pairs):
        if STEP[0] is not None:
            STEP[0](k, len(pairs))
        progress.step(tr("looking at which bodies touch"), k, len(pairs))
        yield pair


def safe_point():
    """Between two long calls for one pair: the AI's Stop is heard here."""
    from .ai import progress

    progress.step()


def reset_counts():
    for key in COUNTS:
        COUNTS[key] = 0


class Measured:
    """A shape in design coordinates with the boxes of its faces, worked out once.

    Of a copy that is not drawn: the box of a drawn face is that of its triangles, up to 0.03 mm short on a pin of
    10 mm (it touched and nobody saw how), and toNurbs of a drawn free-form face that closes in a point (an egg)
    crashes FreeCAD (2026-12-24)."""

    def __init__(self, shape):
        shape = shape.copy(False, False)
        self.shape = shape
        self._faces = self._low = self._high = self._volume = None
        self.box = shape.BoundBox
        if self.faces:
            self.box.add(App.BoundBox(*self._low.min(axis=0).tolist(), *self._high.max(axis=0).tolist()))

    @property
    def volume(self):
        if self._volume is None:
            self._volume = self.shape.Volume
        return self._volume

    @property
    def room(self):
        """The volume of its box: at least its own."""
        return self.box.XLength * self.box.YLength * self.box.ZLength

    @property
    def faces(self):
        if self._faces is None:
            import numpy as np

            self._faces = self.shape.Faces
            table = np.array([_face_box(f) for f in self._faces], dtype=float).reshape(-1, 6)
            self._low, self._high = table[:, :3], table[:, 3:]
        return self._faces

    def near(self, low, high, room=ROOM):
        """The numbers of the faces whose boxes come within `room` of the box low..high."""
        import numpy as np

        if not self.faces:
            return np.zeros(0, dtype=int)
        meets = (self._low <= high + room) & (self._high >= low - room)
        return np.flatnonzero(meets.all(axis=1))

    def holds(self, point):
        """Whether a point that is on none of its faces is inside its solids. A line from it to one
        of the six sides that meets no face leaves from outside: no need to ask the kernel."""
        import numpy as np

        at = np.array(tuple(point))
        if len(self.faces):
            for axis in range(3):
                others = [k for k in range(3) if k != axis]
                across = (self._low[:, others] <= at[others] + ROOM) & (
                    self._high[:, others] >= at[others] - ROOM
                )
                met = across.all(axis=1)
                if not (met & (self._high[:, axis] >= at[axis] - ROOM)).any():
                    return False
                if not (met & (self._low[:, axis] <= at[axis] + ROOM)).any():
                    return False
        return any(s.isInside(point, 1e-7, True) for s in self.shape.Solids)

    def ends(self):
        import numpy as np

        row = np.array(_corners(self.box))
        return row[:3], row[3:]


EXACT = ("Plane", "Cylinder", "Cone", "Sphere")  # surfaces whose box is right when these are their edges
STRAIGHT = ("Line", "LineSegment", "Circle")


def _face_box(face):
    """(low, high) of a face as six numbers, never too small. OpenCASCADE's own is right for flat and
    round faces, but was 0.4 mm short for a flat face with a hyperbola for an edge (a cut cone) and
    0.2 mm for a piece of a torus: for those the box of the control points, which hold it."""
    kind = type(face.Surface).__name__
    if kind in EXACT and (
        kind != "Plane" or all(type(e.Curve).__name__ in STRAIGHT for e in face.Edges)
    ):
        return _corners(face.BoundBox)
    try:
        if kind == "Plane":
            poles = [p for e in face.Edges for p in e.Curve.toBSpline(*e.ParameterRange).getPoles()]
        elif kind == "BSplineSurface":  # (its own: toNurbs copies the edges too, 0.3 s for a face cut by many)
            poles = [p for row in face.Surface.getPoles() for p in row]
        elif kind == "SurfaceOfExtrusion":  # (a sketch's spline pulled straight: both its ends)
            u0, u1, v0, v1 = face.ParameterRange
            way = face.Surface.Direction
            row = face.Surface.BasisCurve.toBSpline(u0, u1).getPoles()
            poles = [p + way * v for p in row for v in (v0, v1)]
        else:
            poles = [
                p for f in face.toNurbs().Faces for row in f.Surface.getPoles() for p in row
            ]
        low = [min(p[k] for p in poles) - 1e-7 for k in range(3)]
        return tuple(low + [max(p[k] for p in poles) + 1e-7 for k in range(3)])
    except Exception:
        box = face.BoundBox
        box.enlarge(0.1 * box.DiagonalLength + ROOM)
        return _corners(box)


def _corners(box):
    return (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)


def _near_faces(a, b, room):
    """(faces of a, faces of b) with a face of the other within `room` (their boxes)."""
    import numpy as np

    mine, other = a.near(*b.ends(), room), b.near(*a.ends(), room)
    if not len(mine) or not len(other):
        return (), ()
    low, high = a._low[mine][:, None], a._high[mine][:, None]
    meets = ((low <= b._high[other][None] + room) & (high >= b._low[other][None] - room)).all(axis=2)
    keep, there = np.flatnonzero(meets.any(axis=1)), np.flatnonzero(meets.any(axis=0))
    return [a.faces[mine[k]] for k in keep], [b.faces[other[k]] for k in there]


def face_pairs(a, b, room):
    """(face of a, face of b) of two Measured whose boxes come within `room`, one by one."""
    mine, other = a.near(*b.ends(), room), b.near(*a.ends(), room)
    for k in mine:
        meets = (b._low[other] <= a._high[k] + room) & (b._high[other] >= a._low[k] - room)
        for n in other[meets.all(axis=1)]:
            yield a.faces[k], b.faces[n]


def _together(faces):
    import Part

    return faces[0] if len(faces) == 1 else Part.makeCompound(list(faces))


def _one_in_the_other(a, b):
    """Whether a solid of one lies in the other; for bodies whose faces do not meet."""
    for one, other in ((a, b), (b, a)):
        box = App.BoundBox(one.box)
        box.enlarge(ROOM)
        if not box.intersect(other.box):
            continue
        for piece in other.shape.Solids or [other.shape]:
            corners = piece.Vertexes
            if corners and box.isInside(corners[0].Point):
                for solid in one.shape.Solids:
                    if solid.isInside(corners[0].Point, 1e-7, False):
                        return True
    return False


def gap(a, b, limit, apart=False):
    """(distance in mm, a point of a there) of two Measured, as OpenCASCADE's distance between the
    whole shapes gives it (0 when one is inside the other), or None when it is more than `limit`.
    apart: their boundaries are known not to cross (section)."""
    if not a.faces or not b.faces:
        return _whole(a, b, limit)
    if not apart:  # (a tenth of the time of a distance, and most near parts touch)
        cut = _section(a, b)
        if cut is not None and cut.Vertexes:
            return 0.0, cut.Vertexes[0].Point
    mine, other = _near_faces(a, b, limit + ROOM)
    found = None
    if mine:
        COUNTS["distances"] += 1
        COUNTS["faces"] += len(mine) + len(other)
        far, points = _together(mine).distToShape(_together(other))[:2]
        if far <= limit:
            found = far, points[0][0]
    if (found is None or found[0] > 0.0) and _one_in_the_other(a, b):
        return 0.0, (b if b.box.DiagonalLength < a.box.DiagonalLength else a).shape.Vertexes[0].Point
    return found


def _whole(a, b, limit):
    COUNTS["distances"] += 1
    far, points = a.shape.distToShape(b.shape)[:2]
    return (far, points[0][0]) if far <= limit else None


def _section(a, b):
    try:
        return section(a, b)
    except Exception:
        return None  # (then they are measured)


def distance(a, b):
    """The distance of two Measured however far apart they are."""
    limit = 1.0
    low, high = a.ends()
    other_low, other_high = b.ends()
    apart = max(0.0, *(other_low - high).tolist(), *(low - other_high).tolist())
    limit += apart
    most = a.box.DiagonalLength + b.box.DiagonalLength + 2.0 * apart + limit
    while limit < most:
        found = gap(a, b, limit)
        if found is not None:
            return found[0]
        limit *= 4.0
    return _whole(a, b, float("inf"))[0]


def section(a, b):
    """The section of two bodies' boundaries (edges, corners), None when no faces come near."""
    mine, other = _near_faces(a, b, ROOM)
    if not mine:
        return None
    COUNTS["sections"] += 1
    return _together(mine).section(_together(other))


def shared_volume(a, b):
    """mm3 that two bodies have in common, 0 when it is next to nothing (SHARED); without asking the
    kernel when they cannot have any."""
    if not may_share(a, b):
        return 0.0
    COUNTS["commons"] += 1
    volume = a.shape.common(b.shape).Volume
    if volume <= SHARED or volume <= SHARED * min(a.volume, b.volume):
        return 0.0
    return volume


def may_share(a, b, least=None):
    """False when two bodies have no volume (more than `least` mm3) in common for certain, from the
    boxes of their faces alone. What they share lies in the room that both their boxes cover (_apart
    looks there): the kernel takes 0.1 s to say so for every screw in its hole."""
    import numpy as np

    ends = [m.ends() for m in (a, b)]
    low, high = np.maximum(ends[0][0], ends[1][0]), np.minimum(ends[0][1], ends[1][1])
    room = float(np.prod(np.maximum(high - low, 0.0)))
    if (high <= low).any() or room <= (SHARED if least is None else least):
        return False
    if least is None and room <= SHARED * min(a.room, b.room):  # (a volume takes 0.1 s, a box none)
        if room <= SHARED * min(a.volume, b.volume):
            return False
    # which sides of the room a body does not reach across: its own ends
    whole = [np.array([low <= e[0], high >= e[1]]) for e in ends]
    return not _apart((a, b), low, high, whole, SPLITS)


SPLITS = 5


def _apart(two, low, high, whole, splits):
    """True when two bodies share nothing within the room low..high, for certain. whole: per body, for
    the room's low and high sides, whether nothing of the body lies beyond that side.

    A body without a face in the room fills it or is not there. Else the room is made smaller where a
    body ends within it, and cut in two at a flat face, a few times."""
    import numpy as np

    if (high - low <= 2.0 * SHARED).any():
        return True
    near = []
    for k, body in enumerate(two):
        faces = body.near(low, high, -SHARED)
        if not len(faces):
            if not body.holds(App.Vector(*((low + high) / 2.0).tolist())):
                return True
            near.append(None)
            continue
        # (a side it does not cross: its farthest place that way is on one of its faces, which may lie
        # right in that side)
        first, last = low.copy(), high.copy()
        for axis in range(3):
            shut = np.full(3, SHARED)
            shut[axis] = -SHARED
            mine = body.near(low + shut, high - shut, 0.0)
            first[axis] = max(body._low[mine][:, axis].min(), low[axis])
            last[axis] = min(body._high[mine][:, axis].max(), high[axis])
        for side, (at, end) in enumerate(((first, low), (last, high))):
            moved = whole[k][side] & (np.abs(at - end) > SHARED)
            if moved.any():
                low, high = (np.where(moved, at, low), high) if not side else (low, np.where(moved, at, high))
                whole = [w.copy() for w in whole]
                whole[1 - k][side] &= ~moved
                return _apart(two, low, high, whole, splits)
        near.append((body, faces))
    if splits <= 0 or near == [None, None]:
        return False
    best, cut = 0.0, None  # the flat face that covers the most of the room
    for body, faces in [n for n in near if n is not None]:
        first, last = body._low[faces], body._high[faces]
        inner = (last - first < 1e-6) & (first > low + SHARED) & (last < high - SHARED)
        across = np.maximum(np.minimum(last, high) - np.maximum(first, low), 0.0) / (high - low)
        for row, axis in np.argwhere(inner):
            covers = float(np.prod(np.delete(across[row], axis)))
            if covers > best:
                best, cut = covers, (axis, first[row, axis])
    if cut is None:
        return False
    axis, at = cut
    for side in (1, 0):  # (the part below the face, the part above it)
        ends = [low.copy(), high.copy()]
        ends[side][axis] = at
        kept = [w.copy() for w in whole]
        for w in kept:
            w[side, axis] = False
        if not _apart(two, ends[0], ends[1], kept, splits - 1):
            return False
    return True


def close_pairs(measured, limit):
    """[(i, j, gap mm)] of the pairs of a list of Measured not farther apart than `limit`."""
    out = []
    for i, j in looked_at(near_boxes(measured, limit)):
        try:
            found = gap(measured[i], measured[j], limit + 1e-9)
        except Exception:
            continue
        if found is not None:
            out.append((i, j, found[0]))
    return out


def near_boxes(measured, room):
    """[(i, j)], i below j, of the pairs whose boxes come within `room`, in order."""
    import numpy as np

    if len(measured) < 2:
        return []
    ends = [m.ends() for m in measured]
    low, high = np.array([e[0] for e in ends]), np.array([e[1] for e in ends])
    out = []
    for i in range(len(measured) - 1):
        meets = (low[i + 1 :] <= high[i] + room + 1e-6) & (high[i + 1 :] >= low[i] - room - 1e-6)
        out += [(i, i + 1 + int(k)) for k in np.flatnonzero(meets.all(axis=1))]
    return out
