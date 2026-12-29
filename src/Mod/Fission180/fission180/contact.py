# SPDX-License-Identifier: LGPL-2.1-or-later
"""Contact sets while things move: do two parts run into each other where they stand now?
(Fusion: Enable Contact Sets / Enable All Contact stop a drag, a drive, an animation or a motion
study where the parts touch.)

joints.overlapping answers that for two parts from nothing; a Watcher is for a whole move: it
reads each part's solids once and then only moves them, and it tells which pairs can touch
when many bodies move against each other (a mechanism). Bumpers are parts that push each other
(Geneva drives, ratchets, cams), a StudyRun is a motion study played with contact
on. Spec: parity/joints.md, "Contact Sets" and "Contact that pushes"."""

import copy
import math
import time
import weakref

import FreeCAD as App
import Part

from . import busy, contact_boxes, joints, warn

TOUCH = 1e-3  # mm: nearer than this is touching, and touching is allowed
NEAR_BOX = 0.05  # mm: faces whose boxes are further apart than this never touch
#: how many faces the pairs of parts that stand close may have together: with more, a pair is looked at
#: only once its parts begin to move against each other (Watcher.later; most never do in one drag)
MANY = [4000]
FEW = 12  # pairs of faces the kernel is asked about right away: with more, their turned boxes come first
DEEP = 0.3  # mm: a corner this deep in another part is no touch any more
# A design with that many faces (Watcher.later) may hold parts the kernel cannot measure while a hand
# moves them. What one drag may spend, in seconds; what is not known by then stops nothing, and that is
# said (left_text).
CLOCK = [time.perf_counter]
WAIT = [4.0]  # ... on finding out what is in the way when the parts begin to move, in all (as long
#               again on the boxes that tell which others are far away)
FIRST = [0.6]  # ... on one pair of parts then
ON_THE_WAY = 0.1  # mm two parts may go against each other before they are looked at again (Bumpers.rough)
MOVE = [0.5]  # ... on following what is known, each time the pointer moves


class NotYet(Exception):
    """What is in the way is not known yet (Bumpers.slice): ask again, what was found is kept."""

    def __init__(self, done, whole):
        super().__init__("%d of %d pairs of parts" % (done, whole))
        self.done, self.whole = done, whole


class _TooLong(Exception):
    """One pair took all the time it may have."""


class _Drawn(Exception):
    """The two parts were drawn into each other: contact does not count between them."""


class _Solid:
    """One part's solids, moved about without being read again."""

    def __init__(self, part):
        self.part = part
        self.home = joints.global_placement(part)
        self.shape = joints.part_shape(part)
        self.empty = self.shape.isNull() or not self.shape.Solids
        self.volume = 0.0
        self.corners = []
        self.thin = 0.0
        if self.empty:
            return
        self.shape = self.shape.copy()
        self.own = App.Placement(self.shape.Placement)
        self.volume = joints._volume(self.shape)
        back = self.home.inverse()
        # the box in the part's own frame: its corners say quickly where the part is
        still = self.shape.copy()
        still.Placement = back * self.own
        box = still.BoundBox
        self.corners = [box.getPoint(i) for i in range(8)]
        self.thin = min(box.XLength, box.YLength, box.ZLength)
        self.still = still
        self._boxes = self._turned = self._skin = self._spots = None
        # {another _Solid: (where this one stood from it, whether it was drawn into it)}
        self.drawn = weakref.WeakKeyDictionary()
        # {another _Solid: what was seen of the two in earlier moves (_Bump.known)}
        self.looked = weakref.WeakKeyDictionary()

    def here(self, part):
        """The same solids where the part stands now."""
        home = joints.global_placement(part)
        self.part = part
        self.home, self.own = home, home * self.home.inverse() * self.own
        self.shape.Placement = self.own

    def boxes(self):
        """(low, high, corners) of the boxes round its faces, in the part's own frame."""
        if self._boxes is None:
            import numpy as np

            found = [f.BoundBox for f in self.still.Faces]
            low = np.array([(b.XMin, b.YMin, b.ZMin) for b in found]).reshape(-1, 3)
            high = np.array([(b.XMax, b.YMax, b.ZMax) for b in found]).reshape(-1, 3)
            corners = np.array(
                [
                    [(low, high)[bit][:, k] for k, bit in enumerate(bits)]
                    for bits in np.ndindex(2, 2, 2)
                ]
            ).transpose(2, 0, 1)
            self._boxes = low, high, corners
        return self._boxes

    def turned(self):
        """contact_boxes.Boxes of its faces, in the part's own frame."""
        if self._turned is None:
            self._turned = contact_boxes.Boxes(self.still.Faces)
        return self._turned

    def skin(self):
        """A _Skin of it for one move (what takes long to read is kept)."""
        if self._skin is None:
            self._skin = _Skin(self)
        skin = copy.copy(self._skin)
        skin.part = self.part
        return skin

    def spots(self):
        """Its corners and a place on each face, in the part's own frame, (n, 3)."""
        if self._spots is None:
            import numpy as np

            found = [tuple(v.Point) for v in self.still.Vertexes]
            for face in self.still.Faces:
                u0, u1, v0, v1 = face.ParameterRange
                if face.isPartOfDomain(0.5 * (u0 + u1), 0.5 * (v0 + v1)):
                    found.append(tuple(face.valueAt(0.5 * (u0 + u1), 0.5 * (v0 + v1))))
            self._spots = np.array(found, dtype=float).reshape(-1, 3)
        return self._spots

    def deep_in(self, other, seen, plc):
        """Whether a corner (or the middle of a face) of it lies deep in `other`, a _Solid that stands
        where `plc` says; `seen`: this part from the other. Then the two share more than a touch, and
        the kernel need not cut them, which takes seconds for sculpted parts."""
        import numpy as np

        least = max(1e-6, 1e-5 * min(self.volume, other.volume))
        deep = max(DEEP, 1.3 * least ** (1.0 / 3.0))
        m = _matrix(seen)
        there = self.spots() @ m[:3, :3].T + m[:3, 3]
        corners = np.array([tuple(c) for c in other.corners])
        room = np.minimum(there - corners.min(axis=0), corners.max(axis=0) - there).min(axis=1)
        order = np.argsort(-room, kind="stable")
        order = order[room[order] > deep]
        shape = other.at(plc)
        for k in order[:: max(1, len(order) // 3)][:3]:  # (each takes the kernel 0.1 s in a sculpted part)
            p = plc.multVec(App.Vector(*there[k]))
            if any(o.isInside(p, TOUCH, False) for o in shape.Solids):
                if Part.Vertex(p).distToShape(Part.makeCompound(shape.Shells))[0] > deep:
                    return True
        return False

    def inside(self, other):
        """Whether one of its solids lies in one of `other` (their faces are apart: a corner
        says it for the whole solid)."""
        return any(
            solid.Vertexes and any(o.isInside(solid.Vertexes[0].Point, TOUCH, False) for o in other)
            for solid in self.shape.Solids
        )

    def reach(self, point):
        """How far the part's farthest corner is from a place, where the part stands now."""
        plc = joints.global_placement(self.part)
        return max((plc.multVec(c) - point).Length for c in self.corners) if self.corners else 0.0

    def at(self, plc):
        moved = plc * self.home.inverse() * self.own
        if not joints.same_place(self.shape.Placement, moved):
            self.shape.Placement = moved
        return self.shape

    def gap(self, seen, other):
        """How far at least (mm; <= 0: the boxes meet) this part is from `other`, by their boxes
        in the other's frame; `seen`: this part seen from the other."""
        points = [seen.multVec(c) for c in self.corners]
        low = [min(c[k] for c in other.corners) for k in range(3)]
        high = [max(c[k] for c in other.corners) for k in range(3)]
        return max(
            max(low[k] - max(p[k] for p in points), min(p[k] for p in points) - high[k])
            for k in range(3)
        )


_READ = {}  # {(design, part): (joints.part_stamp, its _Solid)}: every drag asks for them again


def _solid(part):
    """The part's _Solid, read again only when a body of it changed."""
    for key in [k for k in _READ if k[0] not in App.listDocuments()]:
        del _READ[key]
    key = (part.Document.Name, part.Name)
    try:
        stamp = joints.part_stamp(part)
    except Exception:
        return _Solid(part)
    kept = _READ.get(key)
    if kept is not None and joints.same_stamp(kept[0], stamp):
        if not kept[1].empty:
            kept[1].here(part)
        return kept[1]
    made = _Solid(part)
    _READ[key] = (stamp, made)
    return made


class Watcher:
    """The pairs of parts a move must not push into each other. Pairs that overlap when it
    starts (built that way) do not count (Fusion lets those move)."""

    def __init__(self, pairs):
        self.solids = {}
        self.hit = None  # the pair that touched last
        self.room = 0.0  # mm the parts surely had between them when last asked (blocked)
        self.pairs = []
        for a, b in pairs:
            for part in (a, b):
                if part.Name not in self.solids:
                    self.solids[part.Name] = _solid(part)
            self.pairs.append((a, b))
        #: pairs drawn into each other: contact cannot count between them (ignored_text)
        self.ignored = []
        near = self._close(self.pairs)
        self.start = {n: joints.global_placement(s.part) for n, s in self.solids.items()}
        faces = [0 if s.empty else s.shape.countElement("Face") for s in self.solids.values()]
        faces = dict(zip(self.solids, faces))
        #: True: whether a pair is drawn into each other is asked once its parts move against each other
        self.later = sum(faces[a.Name] + faces[b.Name] for a, b in near) > MANY[0]
        self.left_out = []  # pairs that take too long to measure (`later` only; left_text)
        self.spent = 0.0  # s spent on what was in the way where the move began
        self.took = {}  # {id(pair): s spent on measuring it since}
        #: s of work after which `blocked` gives the hand back (NotYet: ask for the same again), and
        #: what it did since it was set (begin)
        self.slice, self.fresh = None, 0.0
        self.busy = 0.0  # s spent on measuring known pairs in this move (begin)
        self.met = {}  # {(id(pair), how the two stand): what _meet said, the room} (`later` only)
        self.unsure = {id(p): p for p in near}
        self.asks = len(near)
        if not self.later:
            for pair in near:
                self.counts(pair)

        #: the thinnest part the move can run into: it is looked at often enough not to miss it
        self.thin = min(
            [min(self.solids[a.Name].thin, self.solids[b.Name].thin) for a, b in self.pairs]
            or [0.0]
        )

    def __bool__(self):
        return bool(self.pairs)

    def counts(self, pair):
        """Whether contact counts between two parts: not when they were drawn into each other where
        the move began."""
        if self.unsure.pop(id(pair), None) is None:
            return True
        if not self._drawn(pair):
            return True
        self.ignored.append(pair)
        self.pairs[:] = [p for p in self.pairs if p is not pair]
        return False

    def begin(self, slice=None, again=False):
        """A move is about to be looked at with `blocked` (`again`: the same as before NotYet)."""
        self.slice, self.fresh = slice, 0.0
        if not again:
            self.busy = 0.0

    def leave_out(self, pair):
        """It cannot be measured in time: it stops nothing in this move (and that is said)."""
        self.unsure.pop(id(pair), None)
        self.left_out.append(pair)
        self.pairs[:] = [p for p in self.pairs if p is not pair]

    def _close(self, pairs):
        """The pairs whose boxes meet where the parts stand now (of 10,000, all at once)."""
        import numpy as np

        order = {name: k for k, (name, s) in enumerate(self.solids.items())}
        low, high = np.full((len(order), 3), np.inf), np.full((len(order), 3), -np.inf)
        for name, k in order.items():
            solid = self.solids[name]
            if not solid.empty:
                plc = joints.global_placement(solid.part)
                corners = np.array([tuple(plc.multVec(c)) for c in solid.corners])
                low[k], high[k] = corners.min(axis=0) - TOUCH, corners.max(axis=0) + TOUCH
        one = np.array([order[a.Name] for a, _b in pairs], dtype=int)
        other = np.array([order[b.Name] for _a, b in pairs], dtype=int)
        meet = np.all((low[one] <= high[other]) & (low[other] <= high[one]), axis=1)
        return [p for p, m in zip(pairs, meet) if m]

    def reach(self, point):
        """How far from `point` the farthest corner of the parts minded is."""
        names = {p.Name for pair in self.pairs for p in pair}
        return max([self.solids[n].reach(point) for n in names] or [0.0])

    def _drawn(self, pair):
        """Whether two parts are drawn into each other where they stood at the start (blocked, without
        asking how far apart they are, which takes much longer than what they have in common)."""
        a, b = (self.solids[p.Name] for p in pair)
        if a.empty or b.empty:
            return False
        pa, pb = self.start[a.part.Name], self.start[b.part.Name]
        seen, back = pb.inverse() * pa, pa.inverse() * pb
        known = a.drawn.get(b)
        if known is not None and joints.same_place(known[0], seen, 1e-9):
            return known[1]
        try:
            if max(a.gap(seen, b), b.gap(back, a)) > TOUCH:
                answer = False
            elif self.later and (a.deep_in(b, seen, pb) or b.deep_in(a, back, pa)):
                answer = True
            elif (self._gaps(a, b, seen) > NEAR_BOX).all():
                answer = a.inside(b.at(pb).Solids) or b.inside(a.at(pa).Solids)
            else:
                answer = self._common(a, b, pa, pb)
        except Exception as exc:
            warn("contact of %s and %s: %s" % (pair[0].Label, pair[1].Label, exc))
            answer = False
        a.drawn[b] = (seen, answer)
        return answer

    @staticmethod
    def _common(a, b, pa, pb):
        """Whether two parts share more than a touch."""
        common = a.at(pa).common(b.at(pb))
        return joints._volume(common) > max(1e-6, 1e-5 * min(a.volume, b.volume))

    def _meet(self, pair, places):
        a, b = (self.solids[p.Name] for p in pair)
        if a.empty or b.empty:
            return False
        room = self.room
        self.room = 0.0
        pa, pb = (
            (places or {}).get(s.part.Name) or joints.global_placement(s.part) for s in (a, b)
        )
        gap = max(a.gap(pb.inverse() * pa, b), b.gap(pa.inverse() * pb, a))
        if gap > TOUCH:
            self.room = min(room, gap)
            return False
        try:
            sa, sb = a.at(pa), b.at(pb)
            far = self._surfaces(a, b, pb.inverse() * pa)
            if far > TOUCH and (a.inside(sb.Solids) or b.inside(sa.Solids)):
                return True
            if far > TOUCH:
                self.room = min(room, far)
                return False
            return self._common(a, b, pa, pb)
        except Exception as exc:
            warn("contact of %s and %s: %s" % (pair[0].Label, pair[1].Label, exc))
            return False

    @staticmethod
    def _gaps(a, b, seen):
        """How far apart (at least, mm) each face of `a` is from each of `b`, by their boxes."""
        import numpy as np

        corners, (low, high, _corners) = a.boxes()[2], b.boxes()
        turn = _matrix(seen)
        found = corners @ turn[:3, :3].T + turn[:3, 3]
        return np.maximum(
            found.min(axis=1)[:, None, :] - high[None, :, :],
            low[None, :, :] - found.max(axis=1)[:, None, :],
        ).max(axis=2)

    @staticmethod
    def _surfaces(a, b, seen):
        """How far apart (at least, mm) the faces of two parts are, both `at` their places;
        `seen`: the first from the second. Only the faces whose boxes come near each other are
        measured: two whole parts of some hundred faces took a second, and a design has
        hundreds of pairs."""
        import numpy as np

        gaps = Watcher._gaps(a, b, seen)
        near = gaps <= NEAR_BOX
        rest = gaps[~near]
        far = float(rest.min()) if rest.size else float("inf")
        if not near.any():
            return far
        # (face by face, the nearest boxes first: parts that touch are told by the first, and the
        # kernel takes minutes over many curved faces at once)
        ones, others = a.shape.Faces, b.shape.Faces
        near = np.argwhere(near)
        gaps = gaps[near[:, 0], near[:, 1]]
        if len(near) > FEW:
            surely = contact_boxes.apart(a.turned(), b.turned(), _matrix(seen.inverse()), near)
            left = surely <= NEAR_BOX
            far = min(far, float(surely[~left].min(initial=np.inf)))
            near, gaps = near[left], surely[left]
        for i, k in near[np.argsort(gaps, kind="stable")]:
            far = min(far, ones[i].distToShape(others[k])[0])
            if far <= TOUCH:
                break
        return far

    def blocked(self, places=None):
        """The first pair that runs into each other (`places`: {part name: design placement} of
        those that are not where the document has them), or None."""
        self.hit = None
        self.room = float("inf")
        waits = False
        for pair in list(self.pairs):
            if id(pair) in self.unsure:
                if self._still(pair, places):
                    waits = True
                    continue
                if self.later and self.spent > WAIT[0]:
                    self.leave_out(pair)
                    continue
                self._give_back()
                began = CLOCK[0]()
                counted = self.counts(pair)
                took = CLOCK[0]() - began
                self.spent += took
                self.fresh += took
                if not counted:
                    continue
            meet = self._meet_later(pair, places) if self.later else self._meet(pair, places)
            if meet:
                # (the pair that touched is asked first next time: a held drag stays quick)
                self.pairs[:] = [pair] + [p for p in self.pairs if p is not pair]
                self.hit = pair
                break
        if waits:
            self.room = 0.0  # (nothing is known of those)
        return self.hit

    def _give_back(self):
        if self.slice is not None and self.fresh > self.slice:
            raise NotYet(self.asks - len(self.unsure), self.asks)

    def _meet_later(self, pair, places):
        """_meet in a design where it may take long: remembered (the same is asked for again after
        NotYet), and given up for a pair that takes too long each time."""
        now = [(places or {}).get(p.Name) or joints.global_placement(p) for p in pair]
        key = id(pair), tuple(round(x, 9) for x in (now[0].inverse() * now[1]).toMatrix().A)
        room = self.room
        if key not in self.met:
            self._give_back()
            self.room, began = float("inf"), CLOCK[0]()
            meet = self._meet(pair, places)
            last = CLOCK[0]() - began
            self.fresh += last
            self.busy += last
            took = self.took[id(pair)] = self.took.get(id(pair), 0.0) + last
            if self.busy > 4.0 * MOVE[0] and took >= 0.5 * max(self.took.values()):
                self.busy -= self.took.pop(id(pair))
                self.leave_out(pair)
                self.room = room
                return False
            if len(self.met) > 20000:
                self.met.clear()
            self.met[key] = meet, self.room
        meet, self.room = self.met[key]
        self.room = min(room, self.room)
        return meet

    def _still(self, pair, places):
        """Whether two parts stand to each other as at the start."""
        now = [(places or {}).get(p.Name) or joints.global_placement(p) for p in pair]
        was = [self.start[p.Name] for p in pair]
        return joints.same_place(now[0].inverse() * now[1], was[0].inverse() * was[1], 1e-7)


def ignored_text(watch):
    """What to say about parts that overlapped before anything moved, and about those that take too
    long to measure (left_text); "" when there are none."""
    if watch is None:
        return ""
    if not watch.ignored:
        return left_text(watch)
    said = "%s already overlap%s, so contact does not count between them." % _pairs(watch.ignored)
    return " ".join(t for t in (said, left_text(watch)) if t)


def left_text(watch):
    """What to say about pairs contact could not be worked out for in time; "" when there are none."""
    if not watch.left_out:
        return ""
    return (
        "%s have shapes that take too long to measure while they move%s: they do not stop where they"
        " touch." % _pairs(watch.left_out)
    )


def _pairs(pairs):
    """("the first two", " (and 3 more pairs)")."""
    a, b = pairs[0]
    more = len(pairs) - 1
    return (
        "%s and %s" % (a.Label, b.Label),
        " (and %d more pair%s)" % (more, "" if more == 1 else "s") if more else "",
    )


NEAR = 1.0  # mm: faces nearer than this are followed point by point
NEAR_FLAT = 3.0  # ... and outlines in a plane, which cost next to nothing
APART = 0.004  # mm kept between parts that push each other: less than anyone sees
DRAWN = 0.25  # mm: how deep parts may have run into each other and still find the way out
HAIR = 1e-3  # mm: a hair nearer than nothing is no harm, the next step takes it back


class _Skin:
    """One part's faces, each on its own, for Bumpers."""

    def __init__(self, solid):
        import numpy as np

        self.part = solid.part
        self.faces, corners, ways = [], [], []
        for face in solid.still.Faces:  # (in the part's own frame)
            face = face.copy()
            box = face.BoundBox
            self.faces.append((face, App.Placement(face.Placement)))
            corners.append([tuple(box.getPoint(k)) for k in range(8)])
            flat = face.Surface.TypeId == "Part::GeomPlane"
            ways.append(tuple(face.normalAt(0, 0)) if flat else (0.0, 0.0, 0.0))
        self.ways = np.array(ways, dtype=float).reshape(-1, 3)  # (a flat face's outside)
        self.corners = np.array(corners, dtype=float).reshape(-1, 8, 3)
        self.low, self.high = self.corners.min(axis=1), self.corners.max(axis=1)
        self.size = float(np.abs(self.corners).max()) * 1.7321 if len(corners) else 0.0
        self.inner = {}
        low, high = self.low.min(axis=0), self.high.max(axis=0)
        self.box = np.array(
            [[(low, high)[bit][k] for k, bit in enumerate(bits)] for bits in np.ndindex(2, 2, 2)]
        )
        middle = 0.5 * (self.corners.min(axis=(0, 1)) + self.corners.max(axis=(0, 1)))
        self.middle = App.Vector(*[float(c) for c in middle])
        self.radius = float(np.linalg.norm(self.corners - middle, axis=2).max())

    def seen_along(self, plane):
        """The part's upright faces as outlines in the plane (outline_core), for a part that only
        moves in it: `plane` (u, v, axis). Its flat faces across the axis never push anything
        there; faces that are neither stay the kernel's (`others`)."""
        import numpy as np

        self.plane = plane
        self.home = joints.global_placement(self.part)
        u, v, axis = plane
        self.outline, self.others, self.reach = [], [], []
        for index, (face, own) in enumerate(self.faces):
            face.Placement = self.home * own
            heights = [face.BoundBox.getPoint(k).dot(axis) for k in range(8)]
            if abs(abs(axis.x) + abs(axis.y) + abs(axis.z) - 1.0) > 1e-9:
                heights = [p.dot(axis) for p in face.tessellate(0.1)[0]]
            low, high = min(heights), max(heights)
            self.reach.append((low, high))
            if high - low < 1e-6:
                continue
            made = _outline_of(face, u, v, axis, low, high)
            if made is None:
                self.others.append(index)
            else:
                self.outline.extend(made)
        boxes = [o.box() for o in self.outline]
        self.flat_low = np.array([(b[0], b[1]) for b in boxes], dtype=float).reshape(-1, 2)
        self.flat_high = np.array([(b[2], b[3]) for b in boxes], dtype=float).reshape(-1, 2)
        self.up = np.array([(o.low, o.high) for o in self.outline], dtype=float).reshape(-1, 2)

    def level_with(self, other):
        """Whether anything of the two parts is at one height over the plane: the others slide
        over each other for good."""
        mine = [r for r in self.reach if r[1] - r[0] > 1e-6]
        return any(
            min(a[1], b[1]) - max(a[0], b[0]) > 1e-6
            for b in other.reach
            if b[1] - b[0] > 1e-6
            for a in mine
        )

    def shrunk(self, index):
        """(the face drawn a little into its part, how much), or None."""
        if index not in self.inner:
            from . import tangent

            try:
                face = self.faces[index][0].copy()
                face.Placement = self.faces[index][1]
                margin, shells = tangent.Touch._drawn_in([face], -1.0, most=DRAWN)
                self.inner[index] = (shells[0], App.Placement(shells[0].Placement), margin)
            except Exception:
                self.inner[index] = None
        return self.inner[index]


def _outline_of(face, u, v, axis, low, high):
    """The outlines (outline_core) of a face that stands upright on the plane, or None."""
    from .outline_core import Arc, Line

    tall = high - low
    r = face.ParameterRange
    kind = face.Surface.TypeId
    middle = (0.5 * (r[0] + r[1]), 0.5 * (r[2] + r[3]))
    n = face.normalAt(*middle)
    if abs(n.dot(axis)) > 1e-7:
        return None

    def flat(p):
        return (p.dot(u), p.dot(v))

    if kind == "Part::GeomPlane":
        side = axis.cross(n)  # (the material on its left)
        along = [p.Point.dot(side) for p in face.Vertexes]
        if not along or abs(face.Area - (max(along) - min(along)) * tall) > 1e-4 * face.Area:
            return None
        at = face.CenterOfMass
        ends = [at + side * (x - at.dot(side)) for x in (min(along), max(along))]
        return [Line(flat(ends[0]), flat(ends[1]), low, high)]
    if kind == "Part::GeomCylinder":
        if abs(abs(face.Surface.Axis.dot(axis)) - 1.0) > 1e-9:
            return None
        c, radius, sweep = flat(face.Surface.Center), float(face.Surface.Radius), r[1] - r[0]
        if abs(face.Area - radius * sweep * tall) > 1e-4 * face.Area:
            return None
        p = flat(face.valueAt(*middle))
        out = (p[0] - c[0], p[1] - c[1])
        solid = out[0] * n.dot(u) + out[1] * n.dot(v) > 0
        half = math.atan2(out[1], out[0])
        return [Arc(c, radius, half - 0.5 * sweep, sweep, solid, low, high)]
    # any other face that is an outline drawn up (a spline cam): short lines along its edge
    try:
        edges = [
            e
            for e in face.Edges
            if max(abs(e.valueAt(t).dot(axis) - low) for t in (e.FirstParameter, e.LastParameter))
            < 1e-6
            and abs(e.valueAt(0.5 * (e.FirstParameter + e.LastParameter)).dot(axis) - low) < 1e-6
        ]
        if len(edges) != 1 or abs(face.Area - edges[0].Length * tall) > 1e-3 * face.Area:
            return None
        spots = edges[0].discretize(Deflection=0.004)
        out = []
        for a, b in zip(spots, spots[1:]):
            at = face.Surface.parameter((a + b) * 0.5)
            if (b - a).dot(axis.cross(face.normalAt(*at))) < 0:
                a, b = b, a
            out.append(Line(flat(a), flat(b), low, high))
        return out
    except Exception:
        return None


class _Bump:
    """One pair of parts that may push each other: what is known of where they come close."""

    def __init__(self, pair, one, other):
        self.pair = pair
        self.one, self.other = one, other  # _Skin
        self.points = []  # (on part 1, on part 2, the way from 1 to 2, all in part 1's frame but
        #                   the second; the room there; the room that is kept)
        self.seen = None  # (part 2 seen from part 1 when last looked at, what _look_at said)
        self.keep = {}  # (face, face) -> the room kept, less for faces that touched at first
        self.far = {}  # (face, face) -> (how far apart they were, part 2 seen from part 1 then)
        self.took = None  # s the last look at it took
        self.spent = 0.0  # s all looks at it took since Bumpers.begin
        self.known = []  # the last places it was looked at, [(*seen, points)]

    def guess(self):
        """How long looking at it takes, against the others."""
        return self.took or 1e-4 * (len(self.one.faces) + len(self.other.faces))


class Bumpers:
    """Parts that push each other (contact sets on), as mechanism_core asks for them. The
    kernel says where faces of two parts are nearest (`look`: a few ms); between two looks
    those points are followed as if the faces there were flat (`rows`), and the next look tells
    whether that held. So parts never run into each other, and a part whose joints let it is
    pushed along.

    `watch`: a Watcher; `places(poses)`: {part name: its place}; `body_of(name)`: the body of
    mechanism_core a part belongs to; `axis`: the axis of the plane everything moves in, or
    None: then outlines are compared instead of faces."""

    def __init__(self, watch, places, body_of, axis=None):
        self.watch = watch
        self.places = places
        self.body_of = body_of
        self.plane = None
        if axis is not None:
            side = App.Vector(1, 0, 0) if abs(axis.x) < 0.9 else App.Vector(0, 1, 0)
            u = (side - axis * side.dot(axis)).normalize()
            self.plane = (u, axis.cross(u), axis)
        self.near = NEAR if self.plane is None else NEAR_FLAT
        import numpy as np

        skins = {name: s.skin() for name, s in watch.solids.items() if not s.empty}
        if self.plane is not None:
            for skin in skins.values():
                skin.seen_along(self.plane)
        self.bumps = [
            _Bump(p, skins[p[0].Name], skins[p[1].Name])
            for p in watch.pairs
            if p[0].Name in skins
            and p[1].Name in skins
            and (self.plane is None or skins[p[0].Name].level_with(skins[p[1].Name]))
        ]
        # what is needed of all pairs at once: which parts, the room they had when last looked at,
        # and how far each part has gone since (its odometer): most of 10,000 pairs stay far apart
        self.skins = list(skins.values())
        order = {skin.part.Name: k for k, skin in enumerate(self.skins)}
        self.first = np.array([order[b.pair[0].Name] for b in self.bumps], dtype=int)
        self.second = np.array([order[b.pair[1].Name] for b in self.bumps], dtype=int)
        self.gone = np.zeros(len(self.skins))
        self.then = np.zeros(len(self.bumps))
        self.had = np.full(len(self.bumps), -np.inf)
        # (_gone_since: part 2 seen from part 1 of each pair when it was looked at; the parts' boxes)
        self.seen_then = np.tile(np.eye(4), (len(self.bumps), 1, 1))
        self.corners = np.array([s.box for s in self.skins]).reshape(-1, 8, 3)
        self.left = np.zeros(len(self.bumps))  # ... and the room they had at the last look
        #: pairs whose parts did not move against each other yet (Watcher.later), and those that do not
        #: count at all
        self.asleep = np.full(len(self.bumps), bool(watch.later))
        self.out = np.zeros(len(self.bumps), dtype=bool)
        self.sleeping = {}  # {(body, body): its sleeping pairs}
        for k, bump in enumerate(self.bumps if watch.later else ()):
            key = tuple(body_of(p.Name) for p in bump.pair)
            self.sleeping.setdefault(key, []).append(k)
        self.last = [None] * len(self.skins)
        self.boxes = np.zeros((2, len(self.skins), 3))  # the corners of their boxes then
        self.packed = None
        self.busy = []
        self.room = 0.0  # how far things may go before any two that were far apart come near
        self.looks = 0
        self.far = 0.0  # (what _faces measured last)
        #: s of work on pairs not looked at before after which the hand is given back (NotYet)
        self.slice = None
        self.fresh = self.used = 0.0  # s spent on new pairs, and on known ones, since `begin`
        self.rough = False  # on the way to the goal, in a big design (mechanism.Mechanism.go)
        self.most = 0.0  # s one pair may take
        self.late = None  # when one pair has taken too long (_TooLong)
        self.turn = 0  # (counts look and forget: what `rows` says changes with them)

    def __bool__(self):
        return bool(self.bumps)

    def forget(self):
        self.turn += 1
        for bump in self.bumps:
            bump.points, bump.seen, bump.known = [], None, []
        self.busy = []
        self.had[:] = -float("inf")

    def stride(self):
        """How far (mm) anything may go before it is looked at again."""
        return max(0.8 * self.near, 0.45 * self.room)

    def share(self, poses, going):
        """The part of a step after which the parts must be looked at again; `going`: {body: its
        twist (turn, way at the origin) in the whole step}."""
        import numpy as np

        places = self.places(poses)
        rest = np.zeros(6)
        twists = np.array([going.get(self.body_of(s.part.Name), rest) for s in self.skins])
        middles = np.array([tuple(places[s.part.Name].multVec(s.middle)) for s in self.skins])
        reach = np.array([s.radius for s in self.skins])
        if not self.watch.later:
            ways = twists[:, 3:] + np.cross(twists[:, :3], middles)
            gone = np.linalg.norm(ways, axis=1) + np.linalg.norm(twists[:, :3], axis=1) * reach
            most = float((gone[self.first] + gone[self.second]).max())
            return self.stride() / max(1e-12, most)
        # (each pair by itself, and as its parts go against each other: two that swing out together
        # hardly do. What comes near lies in both: the shorter way of the two holds)
        against = twists[self.second] - twists[self.first]
        turn = np.linalg.norm(against[:, :3], axis=1)
        way = np.full(len(self.bumps), np.inf)
        for part in (self.first, self.second):
            there = against[:, 3:] + np.cross(against[:, :3], middles[part])
            way = np.minimum(way, np.linalg.norm(there, axis=1) + turn * reach[part])
        way[self.asleep | self.out] = 0.0
        may = np.maximum(0.8 * self.near, 0.45 * self.left)
        return float((may / np.maximum(way, 1e-12)).min())

    def _gone_since(self, places, which):
        """How far (mm, at most) the two parts of the pairs `which` went against each other since they
        were looked at, as `gone - then` for big designs."""
        import numpy as np

        one, other = self.first[which], self.second[which]
        used = sorted({*one.tolist(), *other.tolist()})
        stand = np.zeros((len(self.skins), 4, 4))
        for k in used:
            stand[k] = _matrix(places[self.skins[k].part.Name])
        now, then = _back(stand[one]) @ stand[other], self.seen_then[which]
        way = np.full(len(which), np.inf)
        for part, here, there in ((other, now, then), (one, _back(now), _back(then))):
            change = here - there
            went = self.corners[part] @ change[:, :3, :3].transpose(0, 2, 1)
            went += change[:, None, :3, 3]
            way = np.minimum(way, np.sqrt((went * went).sum(axis=2)).max(axis=1))
        return way

    def rows(self, poses):
        """What the points found at the last look say now (mechanism_core.Mechanism)."""
        import numpy as np

        if self.packed is None or self.packed[0] != self.turn:
            self.packed = (self.turn, self._pack())
        if self.packed[1] is None:
            return [], [], [], [], [], [], [], []
        ones, others, on1, on2, way, room, keep, which, pairs = self.packed[1]
        places = self.places(poses)
        used = {name: _matrix(places[name]) for name in {*ones, *others}}
        a, b = np.array([used[n] for n in ones]), np.array([used[n] for n in others])
        p = np.einsum("kij,kj->ki", a[:, :3, :3], on1) + a[:, :3, 3]
        q = np.einsum("kij,kj->ki", b[:, :3, :3], on2) + b[:, :3, 3]
        n = np.einsum("kij,kj->ki", a[:, :3, :3], way)
        left = room + np.einsum("ki,ki->k", q - p, n)
        bodies_ = [[self.body_of(name) for name in names] for names in (ones, others)]
        return left, *bodies_, p, n, keep, which, pairs

    def _pack(self):
        """The points of all busy pairs as arrays, or None."""
        import numpy as np

        found = [(k, bump, p) for k, bump in enumerate(self.busy) for p in bump.points]
        if not found:
            return None
        return (
            [bump.pair[0].Name for _k, bump, _p in found],
            [bump.pair[1].Name for _k, bump, _p in found],
            *(np.array([tuple(p[i]) for _k, _b, p in found]) for i in range(3)),
            # (p[5]: how far apart the two points were along the way when looked at)
            np.array([p[3] - p[5] for _k, _b, p in found]),
            np.array([p[4] for _k, _b, p in found]),
            np.array([k for k, _b, _p in found], dtype=int),
            [bump.pair for bump in self.busy],
        )

    def begin(self, slice=None):
        """The parts are about to be moved to a new goal: what that may take is counted from here."""
        self.slice, self.fresh, self.used = slice, 0.0, 0.0
        for bump in self.bumps if self.watch.later else ():
            bump.spent = 0.0

    def arrived(self):
        """They came as near to the goal as they can."""
        self.watch.spent = 0.8 * WAIT[0]  # (a few pairs more come near on the way)

    def look(self, poses):
        """Look at where the parts come near each other; True when none runs into another."""
        import numpy as np

        self.turn += 1
        places = self.places(poses)
        moved = np.zeros(len(self.skins), dtype=bool)
        for k, skin in enumerate(self.skins):
            now, was = places[skin.part.Name], self.last[k]
            if was is not None and joints.same_place(was, now):
                continue
            moved[k] = True
            if was is not None:
                turned = was.Rotation.inverted().multiply(now.Rotation).Angle
                turned = min(turned, 2.0 * math.pi - turned)
                way = (now.multVec(skin.middle) - was.multVec(skin.middle)).Length
                self.gone[k] += way + turned * skin.radius
            self.last[k] = App.Placement(now)
            m = _matrix(now)
            corners = skin.box @ m[:3, :3].T + m[:3, 3]
            self.boxes[0, k], self.boxes[1, k] = corners.min(axis=0), corners.max(axis=0)
        gone = self.gone[self.first] + self.gone[self.second]
        # (at least as far apart as their boxes are now)
        low, high = self.boxes
        one, other = self.first, self.second
        apart = np.maximum(low[one] - high[other], low[other] - high[one]).max(axis=1, initial=0.0)
        later = self.watch.later and self.plane is None
        if self.watch.later:  # (only of those whose boxes are near each other)
            since, left = np.zeros(len(self.bumps)), np.array(apart)
            which = np.nonzero((apart <= self.near) & ~(self.asleep | self.out))[0]
            if len(which):
                since[which] = self._gone_since(places, which)
                left[which] = np.maximum(self.had[which] - since[which], apart[which])
        else:
            left = np.maximum(self.had - (gone - self.then), apart)
        if self.sleeping:
            self._start_stands(places)
        left[self.asleep | self.out] = np.inf
        near = np.nonzero(left <= self.near)[0]
        good, self.room = True, float(np.min(left, where=left > self.near, initial=np.inf))
        self.busy = []
        if later:  # (the quick ones first)
            near = sorted(near, key=lambda k: self.bumps[k].guess())
        for done, k in enumerate(near):
            bump = self.bumps[k]
            pa, pb = places[bump.pair[0].Name], places[bump.pair[1].Name]
            if bump.seen is None or moved[one[k]] or moved[other[k]]:
                rel = pa.inverse() * pb
                if later and self._still_known(bump, float(since[k])):
                    self.busy.append(bump)
                    left[k] = 0.0
                    self.room = 0.0
                    continue
                if bump.seen is None or not joints.same_place(bump.seen[0], rel, 1e-9):
                    if later:
                        if bump.took is None and self.slice is not None and self.fresh > self.slice:
                            raise NotYet(done, len(near))
                        if not self._timed(bump, rel):
                            self.out[k], left[k], bump.points = True, np.inf, []
                            continue
                    elif not self.watch.counts(bump.pair):
                        self.out[k], left[k], bump.points = True, np.inf, []
                        continue
                    else:
                        bump.seen = (rel, *self._look_at(bump, rel))
            _rel, fine, room = bump.seen
            good = good and fine
            self.room = min(self.room, room)
            self.then[k] = gone[k]
            if self.watch.later:
                self.seen_then[k] = _matrix(bump.seen[0])
            self.had[k] = room if room > self.near else -np.inf
            left[k] = room
            if bump.points:
                self.busy.append(bump)
        self.left = left
        return good

    def _still_known(self, bump, way):
        """Whether what was seen of two parts still holds after they went `way` mm against each
        other: the points are followed as they are, and they are not near enough to touch (or that
        is looked at before the move ends: `rough`)."""
        if bump.seen is None or not bump.seen[1] or not bump.points:
            return False
        least = min(p[3] for p in bump.points)
        return way <= max(0.25 * least, ON_THE_WAY if self.rough else 0.0)

    def _timed(self, bump, rel):
        """_look_at in a design where that may take long. False when the pair does not count, or
        takes too long: then it is left out, and that is said."""
        watch, clock = self.watch, CLOCK[0]
        new = bump.took is None
        if self._remembered(bump, rel, new):
            return True
        one, other = (watch.solids[p.Name] for p in bump.pair)
        if new and watch.spent > 2.0 * WAIT[0]:
            watch.leave_out(bump.pair)
            return False
        began = clock()
        one.turned(), other.turned()  # (once for each part: not this pair's time)
        if new:
            most = max(0.0, min(FIRST[0], WAIT[0] - watch.spent))
        else:
            most = max(0.0, MOVE[0] - self.used)
            if most <= 0.0:
                # (one pair takes most of the time: where faces slide on each other it is asked for
                # again and again)
                if bump.spent >= 0.5 * max(b.spent for b in self.bumps):
                    watch.leave_out(bump.pair)
                    self.used -= bump.spent
                    return False
                most = MOVE[0]
        try:
            self.most = most
            self.late = clock() + most
            bump.seen = (rel, *self._look_at(bump, rel))
            if new:
                one.looked[other] = [(*bump.seen, bump.points)]
            bump.known = [(*bump.seen, bump.points), *bump.known[:3]]
            one.looked[other] = [*bump.known, one.looked[other][-1]]
            return True
        except _TooLong:
            watch.leave_out(bump.pair)
            return False
        except _Drawn:  # (drawn into each other)
            return False
        finally:
            self.late = None
            bump.took = clock() - began
            if new:
                watch.spent += bump.took
                self.fresh += bump.took
            else:
                self.used += bump.took
                bump.spent += bump.took

    def _remembered(self, bump, rel, new):
        """Whether it was looked at there already, in this move or (`new`) an earlier one: a drag
        mostly begins where the last one ended, or was taken back to."""
        if new:
            one, other = (self.watch.solids[p.Name] for p in bump.pair)
            for there, good, room, points in one.looked.get(other, ()):
                least = min([p[3] for p in points] or [0.0])
                if not good or least <= TOUCH:
                    continue
                now, then = _matrix(rel), _matrix(there)
                if contact_boxes.moved(bump.other.box[None], now, then)[0] > 0.25 * least:
                    continue
                # (they are apart, so they are not drawn into each other)
                self.watch.unsure.pop(id(bump.pair), None)
                bump.points = [(*p[:4], min(APART, p[3]), p[5]) for p in points]
                bump.seen, bump.took = (there, good, room), 0.0
                return True
            return False
        for there, *said, points in bump.known:
            if joints.same_place(there, rel, 1e-9):
                bump.seen, bump.points = (rel, *said), points
                return True
        return False

    def _start_stands(self, places):
        """Which bodies stand to each other as at the start is asked anew; those that do not any more
        are awake from now on."""
        for key, pairs in list(self.sleeping.items()):
            a, b = (self.skins[k].part.Name for k in (self.first[pairs[0]], self.second[pairs[0]]))
            was = self.watch.start[a].inverse() * self.watch.start[b]
            if not joints.same_place(places[a].inverse() * places[b], was, 1e-9):
                self._wake(key)

    def wake(self, going):
        """The parts are about to move, `going`: {body: its twist (6)}. Pairs whose parts will move
        against each other from now on are to be looked at where they stand. True when there are any:
        what `rows` says changes with the next look."""
        some = False
        for key in list(self.sleeping):
            one, other = (going.get(body) for body in key)
            if one is None and other is None:
                continue
            change = abs((0.0 if one is None else one) - (0.0 if other is None else other))
            if not float(change.max()) > 1e-12:
                continue
            self._wake(key)
            some = True
        return some

    def _wake(self, key):
        self.asleep[self.sleeping.pop(key)] = False

    def _look_at(self, bump, rel):
        """(True when nothing runs into anything, the room the parts have at least)."""
        import numpy as np

        if self.plane is not None:
            return self._look_flat(bump, rel)
        # which faces come near each other: their boxes, each in the other part's frame
        m = _matrix(rel)
        there = bump.other.corners @ m[:3, :3].T + m[:3, 3]
        back = (bump.one.corners - m[:3, 3]) @ m[:3, :3]
        gaps = np.maximum(
            _box_gaps(bump.one.low, bump.one.high, there.min(axis=1), there.max(axis=1)),
            _box_gaps(back.min(axis=1), back.max(axis=1), bump.other.low, bump.other.high),
        )
        # (two flat faces that look the same way never push each other: where an edge or a corner
        # comes, one of its faces looks against the other part)
        gaps = np.where(bump.one.ways @ (bump.other.ways @ m[:3, :3].T).T < 1e-9, gaps, np.inf)
        far = float(gaps.min()) if gaps.size else float("inf")
        if far > self.near:
            bump.points = []
            return True, far
        bump.points = []
        good = True
        near = np.argwhere(gaps <= self.near)
        if len(near) > (FEW if self.late is None else 0):
            near, far = self._not_far(bump, near, m)
            if not len(near):
                return True, min(far, float(gaps[gaps > self.near].min(initial=np.inf)))
        if self.late is not None and CLOCK[0]() <= self.late:
            if not self.watch.counts(bump.pair):
                raise _Drawn
            self.late = max(self.late, CLOCK[0]() + 0.5 * self.most)  # (asking that took its time)
        for i, k in near:
            if self.late is not None and CLOCK[0]() > self.late:
                raise _TooLong
            if not self._faces(bump, int(i), int(k), rel):
                good = False
            if self.far > self.near:
                bump.far[int(i), int(k)] = (self.far, m)
            else:
                bump.far.pop((int(i), int(k)), None)
        return good, 0.0

    def _not_far(self, bump, near, m):
        """(the pairs of faces out of `near` that may be nearer than self.near, how far apart the
        others are at least): by their turned boxes, and by how far apart they were when the kernel
        measured them and how far they went since."""
        import numpy as np

        one, other = (self.watch.solids[p.Name] for p in bump.pair)
        far = contact_boxes.apart(one.turned(), other.turned(), m, near)
        went = {}
        for n, pair in enumerate(map(tuple, near)):
            before = bump.far.get(pair)
            if before is None or far[n] > self.near:
                continue
            if id(before[1]) not in went:
                went[id(before[1])] = contact_boxes.moved(bump.other.corners, m, before[1])
            far[n] = max(far[n], before[0] - went[id(before[1])][pair[1]])
        left = far > self.near
        return near[~left], float(far[left].min(initial=np.inf))

    def _look_flat(self, bump, rel):
        """_look_at for parts that move in one plane."""
        import numpy as np

        from . import outline_core

        one, other = bump.one, bump.other
        u, v, axis = self.plane
        # part 2 as it was when its outline was drawn, to where it is, seen from part 1 as drawn
        move = one.home * rel * other.home.inverse()
        x, y = move.Rotation.multVec(u).dot(u), move.Rotation.multVec(u).dot(v)
        tx, ty = move.Base.dot(u), move.Base.dot(v)
        turn = np.array([[x, -y], [y, x]])
        corners = np.stack(
            [
                other.flat_low,
                other.flat_high,
                np.stack([other.flat_low[:, 0], other.flat_high[:, 1]], axis=1),
                np.stack([other.flat_high[:, 0], other.flat_low[:, 1]], axis=1),
            ],
            axis=1,
        )
        there = corners @ turn.T + np.array([tx, ty])
        gaps = _box_gaps(one.flat_low, one.flat_high, there.min(axis=1), there.max(axis=1))
        level = np.minimum(one.up[:, None, 1], other.up[None, :, 1]) - np.maximum(
            one.up[:, None, 0], other.up[None, :, 0]
        )
        gaps = np.where(level > 1e-6, gaps, np.inf)
        far = float(gaps.min()) if gaps.size else float("inf")
        bump.points = []
        good, home, back = True, one.home.inverse(), rel.inverse()
        moved, crossed = {}, []
        for i, k in zip(*np.nonzero(gaps <= self.near)):
            i, k = int(i), int(k)
            if k not in moved:
                moved[k] = other.outline[k].moved(x, y, tx, ty)
            got = outline_core.contact(one.outline[i], moved[k], self.near, DRAWN)
            self.looks += 1
            if got is None:
                continue
            room, spots, sure = got
            if not sure or room < -HAIR:
                good = False
            keep = self._kept(bump, (i, k), room)
            high = 0.5 * (
                max(one.up[i][0], other.up[k][0]) + min(one.up[i][1], other.up[k][1])
            )
            if room < -HAIR:  # (looked at together below)
                crossed.append((-room, spots, keep, high))
                continue
            for p, q, way in spots:
                p, q = (home.multVec(u * a[0] + v * a[1] + axis * high) for a in (p, q))
                w = home.Rotation.multVec(u * way[0] + v * way[1])
                bump.points.append((p, back.multVec(q), w, room, keep, (q - p).dot(w)))
        # where corners cross, several edges do: the one that is through the least says which way is
        # out, the others there would push aside
        crossed.sort(key=lambda c: c[0])
        out = []
        for deep, spots, keep, high in crossed:
            for a, b, way in spots:
                if any(math.hypot(a[0] - x, a[1] - y) < 4.0 * DRAWN for x, y in out):
                    continue
                out.append(a)
                p, q = (home.multVec(u * c[0] + v * c[1] + axis * high) for c in (a, b))
                w = home.Rotation.multVec(u * way[0] + v * way[1])
                bump.points.append((p, back.multVec(q), w, -deep, keep, (q - p).dot(w)))
        rough = [(i, k) for i in one.others for k in range(len(other.faces))]
        rough += [
            (i, k) for k in other.others for i in range(len(one.faces)) if i not in one.others
        ]
        for i, k in rough:
            a, b = one.reach[i], other.reach[k]
            if a[1] - a[0] < 1e-6 or b[1] - b[0] < 1e-6 or min(a[1], b[1]) - max(a[0], b[0]) < 1e-6:
                continue
            gap = self._box_gap(one, i, other, k, rel)
            far = min(far, gap)
            if gap <= self.near and not self._faces(bump, i, k, rel):
                good = False
        return (True, far) if far > self.near else (good, 0.0)

    @staticmethod
    def _box_gap(one, i, other, k, rel):
        m = _matrix(rel)
        there = other.corners[k] @ m[:3, :3].T + m[:3, 3]
        return float(
            max((one.low[i] - there.max(axis=0)).max(), (there.min(axis=0) - one.high[i]).max())
        )

    @staticmethod
    def _kept(bump, key, room):
        """The room kept between two faces: none yet for those that touched when it began."""
        keep = bump.keep.setdefault(key, min(APART, max(0.0, room)))
        if room > 2.0 * APART:
            keep = bump.keep[key] = APART
        return keep

    def _faces(self, bump, i, k, rel):
        """Look at face i of part 1 and face k of part 2; False when they cross."""
        self.looks += 1
        one, other = bump.one.faces[i][0], bump.other.faces[k][0]
        one.Placement = bump.one.faces[i][1]  # (it may have been the second of another pair)
        other.Placement = rel * bump.other.faces[k][1]
        far, spots, _info = one.distToShape(other)
        self.far = far
        if far > self.near:
            return True
        found = []  # (on part 1, on part 2, the way, the room)
        if far > 1e-7:
            found = [(p, q, (q - p) * (1.0 / far), far) for p, q in _spread(spots)]
        if far <= 1e-7:
            # they touch or cross: the second face drawn into its part tells the way and how much
            inner = bump.other.shrunk(k)
            if inner is None:
                return False
            shell, own, margin = inner
            shell.Placement = rel * own
            far, spots, _info = one.distToShape(shell)
            if far <= 1e-7:
                # (faces that only meet at a corner lie across each other too)
                a, b = bump.pair
                return not self.watch._meet(bump.pair, {a.Name: App.Placement(), b.Name: rel})
            for p, q in _spread(spots):
                # (a face pushes out of its material only: see outline_core.contact; drawn in, it
                # went back by `margin` along its own way out, by less along this one)
                way = (q - p) * (1.0 / far)
                out = _out_at(other, q)
                back = -out.dot(way)
                if _out_at(one, p).dot(way) > 1e-3 and back > 1e-3:
                    left = far - margin * back
                    q = q + out * margin
                    found.append((q - way * left, q, way, left))
        if not found:
            return True
        room = min(f[3] for f in found)
        keep = self._kept(bump, (i, k), room)
        back = rel.inverse()
        for p, q, way, left in found:
            bump.points.append((p, back.multVec(q), way, left, keep, left))
        return room >= -HAIR


def _out_at(face, point):
    """The way out of the material of a face at a point on (or near) it."""
    try:
        return face.normalAt(*face.Surface.parameter(point))
    except Exception:
        return App.Vector()  # (a tip that looks no way: its neighbours tell)


def _spread(spots, most=4):
    """At most `most` of the kernel's nearest points, no two at one place."""
    out = []
    for p, q in spots:
        if all((p - a).Length > 1e-3 for a, _b in out):
            out.append((p, q))
        if len(out) == most:
            break
    return out


def _box_gaps(low1, high1, low2, high2):
    """How far each box of the first list is from each of the second (<= 0: they meet)."""
    import numpy as np

    return np.maximum(
        low1[:, None, :] - high2[None, :, :], low2[None, :, :] - high1[:, None, :]
    ).max(axis=2)


def _array(v):
    import numpy as np

    return np.array([v.x, v.y, v.z])


def _back(places):
    """The inverse of each of (n, 4, 4) places."""
    import numpy as np

    out = np.zeros_like(places)
    out[:, :3, :3] = turn = places[:, :3, :3].transpose(0, 2, 1)
    out[:, :3, 3] = -np.einsum("kij,kj->ki", turn, places[:, :3, 3])
    out[:, 3, 3] = 1.0
    return out


def _matrix(plc):
    import numpy as np

    return np.array(plc.toMatrix().A).reshape(4, 4)


def pairs_between(doc, body_of):
    """The pairs of parts contact can stop when the parts named in `body_of` ({part name: its
    rigid body}) move: parts of different bodies, at least one of them moving, that share an
    active contact set (or any two while Enable All Contact is on)."""
    mode = joints.contact_mode(doc)
    if mode == "off":
        return []
    groups = [joints.parts(doc)] if mode == "all" else [
        [m for m in s.Members if m is not None]
        for s in joints.contact_sets(doc)
        if not getattr(s, "Suppressed", False)
    ]
    pairs, seen = [], set()
    for members in groups:
        for i, a in enumerate(members):
            for b in members[i + 1 :]:
                one, other = body_of.get(a.Name), body_of.get(b.Name)
                if one == other or joints._related(a, b):
                    continue
                key = frozenset((a.Name, b.Name))
                if len(key) == 2 and key not in seen:
                    seen.add(key)
                    pairs.append((a, b))
    return pairs


def moved_by(joint):
    """{part name: its rigid body} of what moves when `joint` is driven: its own component with
    all that hangs on it, what its motion links take along, the parts of a closed loop."""
    from . import joints_reach

    doc = joint.Document
    out = {}
    for tied in joints_reach.tied_joints(joint):
        try:
            part, _side = joints.driven_part(tied)
        except joints.JointError:
            continue
        if joints.in_loop(tied):
            for other in joints._reach(joints._graph(doc), part):
                if not joints.is_grounded(other):
                    out[other.Name] = other.Name
            continue
        for other in [part] + joints.downstream(part, tied):
            out.setdefault(other.Name, tied.Name)
    return out


class StudyRun:
    """A motion study shown step by step from where the components stood when it was opened.
    With contact on the parts push and stop each other: then every step comes from the one
    before it, also when the playhead is dragged past, and a joint held back goes on once its
    line leads away again."""

    @busy.says("Looking which parts can run into each other")
    def __init__(self, doc, data, start):
        self.doc = doc
        self.data = data
        self.start = start
        self.hit = None
        self.hit_step = None  # the first step where a joint is held back, once met
        self.paths = []
        self.done = []  # where everything stands at step 0, 1, 2...: (places, states, hit)
        if joints.contact_mode(doc) != "off":
            joints.apply_placements(doc, start)
            self._read()

    def _read(self):
        """One mechanism.Path for all joints of the study that move together."""
        from . import mechanism

        left = [t[0] for t in joints.study_targets(self.doc, self.data, 0.0)]
        while left:
            path = mechanism.Path(left[0], pairs=None)
            mine = [j for j in left if j.Name in path.mech.core.joints] or left[:1]
            self.paths.append((path, {j.Name for j in mine}))
            left = [j for j in left if j not in mine]
        if not any(path.mech.bumpers for path, _names in self.paths):
            self.paths = []  # (nothing to run into: as without contact)

    def pose(self, step):
        """Everything where the study has it at `step`. Returns the solver's code."""
        step = max(0.0, float(step))
        self.hit = None
        if not self.paths:
            joints.apply_placements(self.doc, self.start)
            return joints.study_pose(self.doc, self.data, step)
        whole = int(step)
        while len(self.done) <= whole:
            if self.done:
                self._stand(self.done[-1])
            hit = self._go(float(len(self.done)))
            if hit is not None and self.hit_step is None:
                self.hit_step = len(self.done)
            states = [path.mech.core.state for path, _names in self.paths]
            self.done.append((joints.placements(self.doc), states, hit))
        self._stand(self.done[whole])
        self.hit = self.done[whole][2]
        if step > whole:
            self.hit = self._go(step)
        return 0

    def _stand(self, then):
        places, states, _hit = then
        joints.apply_placements(self.doc, places)
        for (path, _names), state in zip(self.paths, states):
            if path.mech.core.state is not state:
                path.mech.core.state = state
                if path.mech.bumpers:
                    path.mech.bumpers.forget()
                    path.mech.bumpers.look(path.mech.core.poses())

    def _go(self, step):
        """From where everything stands to the study's values at `step`, as far as the parts
        let it. The pair that is in the way or None."""
        targets = joints.study_targets(self.doc, self.data, step)
        hit = None
        for path, names in self.paths:
            path.go_all([t for t in targets if t[0].Name in names])
            hit = hit or path.hit
        return hit
