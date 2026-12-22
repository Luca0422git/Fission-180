# SPDX-License-Identifier: LGPL-2.1-or-later
"""Contact sets while things move: do two parts run into each other where they stand now?
(Fusion: Enable Contact Sets / Enable All Contact stop a drag, a drive, an animation or a motion
study where the parts touch.)

joints.overlapping answers that for two parts from nothing; a Watcher is for a whole move: it
reads each part's solids once and then only moves them, and it tells which pairs can touch
when many bodies move against each other (a mechanism). A Way is one joint driven again and
again, a StudyRun a motion study played, with contact on. Spec: parity/joints.md, "Contact"."""

import FreeCAD as App

from . import joints, motion_core, warn

TOUCH = 1e-3  # mm: nearer than this is touching, and touching is allowed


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
                    self.solids[part.Name] = _Solid(part)
            self.pairs.append((a, b))
        self.pairs = [p for p in self.pairs if not self._meet(p, None)]

        #: the thinnest part the move can run into: it is looked at often enough not to miss it
        self.thin = min(
            [min(self.solids[a.Name].thin, self.solids[b.Name].thin) for a, b in self.pairs]
            or [0.0]
        )

    def __bool__(self):
        return bool(self.pairs)

    def reach(self, point):
        """How far from `point` the farthest corner of the parts minded is."""
        names = {p.Name for pair in self.pairs for p in pair}
        return max([self.solids[n].reach(point) for n in names] or [0.0])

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
            far = sa.distToShape(sb)[0]
            if far > TOUCH:
                self.room = min(room, far)
                return False
            common = sa.common(sb)
            return joints._volume(common) > max(1e-6, 1e-5 * min(a.volume, b.volume))
        except Exception as exc:
            warn("contact of %s and %s: %s" % (pair[0].Label, pair[1].Label, exc))
            return False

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


class Way:
    """One joint of an open chain driven again and again (a drag, Drive Joints, an animation)
    with contact on: go(angle, slide) as joints_reach.LoopPath's. It remembers how far the way
    was found free and where it ends, so going there again costs nothing."""

    def __init__(self, joint, watch, place=None):
        self.joint = joint
        self.doc = joint.Document
        self.watch = watch
        self.place = place
        self.hit = None
        self.start = joints.placements(self.doc)
        self.zero = joints.value(joint)
        self.free = [0.0, 0.0]  # how far it was found free, down and up from the start
        self.ends = [None, None]  # (how far, the pair that touches there), once met
        self.motion = None
        hub = joints.jcs_global(joint, 1).Base
        self.reach = watch.reach(hub)
        # (nothing a motion link takes along: then no part goes further than the way says)
        self.alone = not joints.links_of(joint)

    def _put(self, angle, slide):
        joints.apply_placements(self.doc, self.start)
        if self.place is not None:
            self.place(self.joint, angle, slide)
            joints.follow_links(self.joint)
        else:
            joints.drive(self.joint, angle, slide, do_solve=False)

    def _way(self, turned, slid):
        """How far (mm) any part goes at most."""
        return abs(turned) * 0.017453292519943295 * self.reach + abs(slid)

    def go(self, angle=None, slide=None):
        """The joint at `angle` / `slide` (already inside its limits), or where the parts
        touch on the way there. Returns (angle, slide) as it reads now."""
        self.hit = None
        a0, s0 = self.zero
        both = angle is not None and slide is not None
        motion = "both" if both else ("angle" if slide is None else "slide")
        if angle is None and slide is None:
            return joints.value(self.joint)
        if both or (self.motion is not None and self.motion != motion):
            da = 0.0 if angle is None else angle - a0
            ds = 0.0 if slide is None else slide - s0

            def put(f):
                self._put(
                    None if angle is None else a0 + da * f, None if slide is None else s0 + ds * f
                )

            self.hit = self._walk(put, self._way(da, ds))
        else:
            self.motion = motion
            zero = a0 if motion == "angle" else s0
            far = (angle if motion == "angle" else slide) - zero
            up = 1 if far >= 0.0 else 0
            sign = 1.0 if up else -1.0

            def at(distance):
                value = zero + sign * distance
                self._put(*((value, None) if motion == "angle" else (None, value)))

            far = abs(far)
            if self.ends[up] is not None and far >= self.ends[up][0]:
                far, self.hit = self.ends[up]
                at(far)
            elif far <= self.free[up]:
                at(far)
            else:
                begun = self.free[up]
                more = far - begun
                way = self._way(more, 0.0) if motion == "angle" else more
                hit = self._walk(lambda f: at(begun + more * f), way)
                reached = begun + more * self.gone
                self.free[up] = reached
                if hit is not None:
                    self.ends[up], self.hit = (reached, hit), hit
        if joints.solve(self.doc, hold=self.joint) != 0:
            joints.solve(self.doc)
        return joints.value(self.joint)

    def _walk(self, put, way):
        """put(f) for the f nearest 1 that is free; the pair that touches beyond it or None."""
        touched = []

        def stuck(f):
            put(f)
            pair = self.watch.blocked()
            if pair is not None:
                touched[:] = [pair]
            return pair is not None

        def room():
            return 0.98 * self.watch.room / max(way, 1e-9)

        pieces = motion_core.pieces_for(way, self.watch.thin)
        self.gone = motion_core.first_touch(stuck, pieces, room=room if self.alone else None)
        if self.gone < 1.0:
            put(self.gone)
            return touched[0]
        return None


def way_for(joint):
    """A Way for a joint contact can stop, or None (contact is off, nothing in its way)."""
    doc = joint.Document
    if joints.contact_mode(doc) == "off" or not joints.motions_of(joint):
        return None
    watch = Watcher(pairs_between(doc, moved_by(joint)))
    return Way(joint, watch) if watch else None


class StudyRun:
    """A motion study shown step by step from where the components stood when it was opened.
    With contact on the parts stop where they touch: then every step comes from the one before
    it, also when the playhead is dragged past, and a joint held back goes on once its line
    leads away again."""

    def __init__(self, doc, data, start):
        self.doc = doc
        self.data = data
        self.start = start
        self.hit = None
        self.hit_step = None  # the first step where parts touch, once met
        self.done = [start]  # where everything stands at step 0, 1, 2...
        self.hits = [None]
        self.watch = None
        if joints.contact_mode(doc) != "off":
            joints.apply_placements(doc, start)
            fixed = {
                g.ObjectToGround.Name for g in joints.grounds(doc) if g.ObjectToGround is not None
            }
            moving = {
                p.Name: p.Name
                for link in joints.active_links(doc)
                for p in (joints.part1(link), joints.part2(link))
                if p.Name not in fixed
            }
            watch = Watcher(pairs_between(doc, moving))
            self.watch = watch if watch else None

    def pose(self, step):
        """Everything where the study has it at `step`. Returns the solver's code."""
        step = max(0.0, float(step))
        self.hit = None
        if self.watch is None:
            joints.apply_placements(self.doc, self.start)
            return joints.study_pose(self.doc, self.data, step)
        if len(self.done) == 1 and self.hits == [None]:
            joints.apply_placements(self.doc, self.start)
            self.hits = [self._go(0.0)]
            self.done = [joints.placements(self.doc)]
        whole = int(step)
        while len(self.done) <= whole:
            joints.apply_placements(self.doc, self.done[-1])
            hit = self._go(float(len(self.done)))
            if hit is not None and self.hit_step is None:
                self.hit_step = len(self.done)
            self.hits.append(hit)
            self.done.append(joints.placements(self.doc))
        joints.apply_placements(self.doc, self.done[whole])
        self.hit = self.hits[whole]
        if step > whole:
            self.hit = self._go(step)
        return 0

    def _go(self, step):
        """From where everything stands to the study's values at `step`, as far as the parts
        let it: all joints together, then each joint alone. The pair that touches or None."""
        targets = joints.study_targets(self.doc, self.data, step)
        hit = self._towards(targets)
        if hit is not None and len(targets) > 1:
            for target in targets:
                self._towards([target])
        return hit

    def _towards(self, targets):
        now = [joints.value(t[0]) for t in targets]
        here = joints.placements(self.doc)
        way = 0.0
        for (joint, angle, slide), (a0, s0) in zip(targets, now):
            if angle is not None:
                hub = joints.jcs_global(joint, 1).Base
                way += abs(angle - a0) * 0.017453292519943295 * self.watch.reach(hub)
            if slide is not None:
                way += abs(slide - s0)
        if way < 1e-9:
            return None
        touched = []

        def stuck(f):
            joints.apply_placements(self.doc, here)
            joints.pose_joints(
                self.doc,
                [
                    (
                        joint,
                        None if angle is None else a0 + (angle - a0) * f,
                        None if slide is None else s0 + (slide - s0) * f,
                    )
                    for (joint, angle, slide), (a0, s0) in zip(targets, now)
                ],
            )
            pair = self.watch.blocked()
            if pair is not None:
                touched[:] = [pair]
            return pair is not None

        gone = motion_core.first_touch(stuck, motion_core.pieces_for(way, self.watch.thin), 9)
        if gone < 1.0:
            stuck(gone)
            return touched[0]
        return None
