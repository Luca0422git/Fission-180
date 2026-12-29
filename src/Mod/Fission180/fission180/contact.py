# SPDX-License-Identifier: LGPL-2.1-or-later
"""Contact sets while things move: do two parts run into each other where they stand now?
(Fusion: Enable Contact Sets / Enable All Contact stop a drag, a drive, an animation or a motion
study where the parts touch.)

joints.overlapping answers that for two parts from nothing; a Watcher is for a whole move: it
reads each part's solids once and then only moves them, and it tells which pairs can touch
when many bodies move against each other (a mechanism). Bumpers are parts that push each other
(Geneva drives, ratchets, cams), a StudyRun is a motion study played with contact
on. Spec: parity/joints.md, "Contact Sets" and "Contact that pushes"."""

import math
import weakref

import FreeCAD as App

from . import busy, joints, warn

TOUCH = 1e-3  # mm: nearer than this is touching, and touching is allowed
NEAR_BOX = 0.05  # mm: faces whose boxes are further apart than this never touch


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
        self._boxes = None
        # {another _Solid: (where this one stood from it, whether it was drawn into it)}
        self.drawn = weakref.WeakKeyDictionary()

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
        self.ignored = [p for p in self._close(self.pairs) if self._drawn(p)]
        drawn = {id(p) for p in self.ignored}
        self.pairs = [p for p in self.pairs if id(p) not in drawn]

        #: the thinnest part the move can run into: it is looked at often enough not to miss it
        self.thin = min(
            [min(self.solids[a.Name].thin, self.solids[b.Name].thin) for a, b in self.pairs]
            or [0.0]
        )

    def __bool__(self):
        return bool(self.pairs)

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
        """Whether two parts are drawn into each other where they stand (blocked, without asking how
        far apart they are, which takes much longer than what they have in common)."""
        a, b = (self.solids[p.Name] for p in pair)
        if a.empty or b.empty:
            return False
        pa, pb = joints.global_placement(a.part), joints.global_placement(b.part)
        seen = pb.inverse() * pa
        known = a.drawn.get(b)
        if known is not None and joints.same_place(known[0], seen, 1e-9):
            return known[1]
        try:
            if max(a.gap(seen, b), b.gap(pa.inverse() * pb, a)) > TOUCH:
                answer = False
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
        for i, k in near[np.argsort(gaps[near[:, 0], near[:, 1]], kind="stable")]:
            far = min(far, ones[i].distToShape(others[k])[0])
            if far <= TOUCH:
                break
        return far

    def blocked(self, places=None):
        """The first pair that runs into each other (`places`: {part name: design placement} of
        those that are not where the document has them), or None."""
        self.hit = None
        self.room = float("inf")
        for index, pair in enumerate(self.pairs):
            if self._meet(pair, places):
                # (the pair that touched is asked first next time: a held drag stays quick)
                self.pairs.insert(0, self.pairs.pop(index))
                self.hit = pair
                break
        return self.hit


def ignored_text(watch):
    """What to say about parts that overlapped before anything moved; "" when there are none."""
    if watch is None or not watch.ignored:
        return ""
    a, b = watch.ignored[0]
    more = len(watch.ignored) - 1
    return "%s and %s already overlap%s, so contact does not count between them." % (
        a.Label,
        b.Label,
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

        back = solid.home.inverse()
        self.part = solid.part
        self.faces, corners, ways = [], [], []
        for face in solid.shape.Faces:
            face = face.copy()
            face.Placement = back * face.Placement  # (in the part's own frame)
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

        skins = {name: _Skin(s) for name, s in watch.solids.items() if not s.empty}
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
        self.last = [None] * len(self.skins)
        self.boxes = np.zeros((2, len(self.skins), 3))  # the corners of their boxes then
        self.packed = None
        self.busy = []
        self.room = 0.0  # how far things may go before any two that were far apart come near
        self.looks = 0
        self.turn = 0  # (counts look and forget: what `rows` says changes with them)

    def __bool__(self):
        return bool(self.bumps)

    def forget(self):
        self.turn += 1
        for bump in self.bumps:
            bump.points, bump.seen = [], None
        self.busy = []
        self.had[:] = -float("inf")

    def stride(self):
        """How far (mm) anything may go before it is looked at again."""
        return max(0.8 * self.near, 0.45 * self.room)

    def balls(self, poses):
        """([(body, its middle, how far it reaches)] of each part, the pairs as two lists of
        numbers into it): to say how far a step moves the parts against each other."""
        places = self.places(poses)
        balls = [
            (self.body_of(s.part.Name), _array(places[s.part.Name].multVec(s.middle)), s.radius)
            for s in self.skins
        ]
        return balls, self.first, self.second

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

    def look(self, poses):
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
        left = np.maximum(self.had - (gone - self.then), apart)
        near = np.nonzero(left <= self.near)[0]
        good, self.room = True, float(np.min(left, where=left > self.near, initial=np.inf))
        self.busy = []
        for k in near:
            bump = self.bumps[k]
            pa, pb = places[bump.pair[0].Name], places[bump.pair[1].Name]
            if bump.seen is None or moved[one[k]] or moved[other[k]]:
                rel = pa.inverse() * pb
                if bump.seen is None or not joints.same_place(bump.seen[0], rel, 1e-9):
                    bump.seen = (rel, *self._look_at(bump, rel))
            _rel, fine, room = bump.seen
            good = good and fine
            self.room = min(self.room, room)
            self.then[k] = gone[k]
            self.had[k] = room if room > self.near else -np.inf
            if bump.points:
                self.busy.append(bump)
        return good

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
        for i, k in zip(*np.nonzero(gaps <= self.near)):
            if not self._faces(bump, int(i), int(k), rel):
                good = False
        return good, 0.0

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
