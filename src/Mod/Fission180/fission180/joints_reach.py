# SPDX-License-Identifier: LGPL-2.1-or-later
"""How far a joint can go: a closed loop (a four-bar linkage) driven or dragged past the
place its other joints let it reach stops there, as in Fusion.

FreeCAD's solver places a loop anew every time, wherever it can close it. Asked for a place
the loop cannot reach it gave back any other one, often the mirrored one (a rocker that
reaches 57 degrees, asked for 90, flipped over to 233). So a joint of a loop goes there in
steps small enough that no component turns more than TURN degrees in one: a step the solver
cannot hold, or one that throws a component further however small it is made, is past the end
of the way, and everything stays at the last good place (motion_core.walk).

Each step starts where the last ones were heading: the arms of a parallelogram lie in line
twice a turn, where it could go on as a parallelogram or cross over, and it goes on.

A LoopPath remembers the places it went through: dragged past the end and back, the loop
goes back the way it came (at the very end, where two links lie in line, it could fold
either way), and a pointer still further out costs no solve at all.
Spec: docs/fission180/parity/joints.md, "Driving"."""

import math

from . import joints, log, motion_core, warn

STEP_ANGLE = 10.0  # degrees the driven joint turns in one step at most
TURN = 15.0  # degrees any component may turn in one step; more is halved, or a flip
TINY_ANGLE = 0.01  # how close to the end of its way a joint stops: degrees ...
TINY_SLIDE = 0.001  # ... and mm
KEPT = 500  # places a path remembers
SAME = 1e-9


def tied_joints(joint):
    """`joint` and the joints its motion links take along, in turn."""
    found, queue = {joint.Name: joint}, [joint]
    while queue:
        for link in joints.links_of(queue.pop()):
            for other in (link.Joint1, link.Joint2):
                if other is not None and other.Name not in found:
                    found[other.Name] = other
                    queue.append(other)
    return list(found.values())


def loops(joint):
    """True when driving `joint` moves a closed loop: its own, or that of a joint a motion
    link takes along."""
    try:
        return any(joints.in_loop(j) for j in tied_joints(joint))
    except Exception:
        return False


def _turns(doc):
    """{part name: its global rotation} of every part the solver can move."""
    found = {}
    for link in joints.active_links(doc):
        for part in (joints.part1(link), joints.part2(link)):
            if part.Name not in found:
                found[part.Name] = joints.global_placement(part).Rotation
    return found


def _most_turned(before, after):
    """The largest angle (degrees) a part turned between two _turns."""
    most = 0.0
    for name, rotation in after.items():
        was = before.get(name)
        if was is not None:
            angle = abs(was.inverted().multiply(rotation).Angle) * 57.29577951308232
            most = max(most, min(angle, abs(360.0 - angle)))
    return most


def _outside(joint, slack=1e-3):
    """How far (degrees or mm) the joint stands outside its limits; 0 inside."""
    angle, slide = joints.value(joint)
    limits = joints.limits(joint)
    out = 0.0
    for has, now, kind in (
        (joints.has_angle(joint), angle, "angle"),
        (joints.has_slide(joint), slide, "slide"),
    ):
        if has:
            low, high = limits[kind]["min"], limits[kind]["max"]
            out = max(out, abs(joints.core.clamp(now, low, high) - now))
    return out if out > slack else 0.0


def _heading(doc, was, now, ratio):
    """Every part that stands where `now` says goes on as it went from `was` to `now` (both
    joints.placements), `ratio` times as far: the solver starts from there."""
    import FreeCAD as App

    for name, there in now.items():
        before = was.get(name)
        if name == joints.ANGLES_KEY or before is None or before == there:
            continue
        part = doc.getObject(name)
        a, b = joints._plc_from_list(before), joints._plc_from_list(there)
        if part is None or joints.is_grounded(part) or not joints.same_place(part.Placement, b):
            continue  # (a driven part has been put; a grounded one never goes anywhere)
        turn = b.Rotation.multiply(a.Rotation.inverted())
        axis, angle = turn.Axis, turn.Angle * 57.29577951308232
        if angle > 180.0:
            angle -= 360.0
        share = ratio if abs(angle * ratio) <= TURN else math.copysign(TURN / abs(angle), ratio)
        part.Placement = App.Placement(
            b.Base + (b.Base - a.Base) * share,
            App.Rotation(axis, angle * share).multiply(b.Rotation),
        )


def _stiff(joint):
    from . import mechanism

    try:
        return mechanism.stiff(joint)
    except Exception as exc:
        warn("%s: %s" % (joint.Label, exc))
        return False


def go(doc, targets, keep=None, pairs=(), place=None, arrived=None, before=None):
    """Drive joints of closed loops to their values together, as far as the loops let them:
    `targets` [(joint, angle or None, slide or None)], inside their limits. `pairs`: contact
    pairs that stop the way too. `place(joint, angle, slide)` moves the joint's own component
    (joints.place_joint by default); `arrived()` is called after each good step; `before`:
    (fraction, places) of a place it went through before, to go on in the same way. Returns
    (fraction of the way gone, the pair of parts that touched or None)."""
    from . import contact

    if not isinstance(pairs, contact.Watcher):
        pairs = contact.Watcher(pairs)
    starts = [joints.value(j) for j, _a, _s in targets]
    ways = []
    for (joint, angle, slide), (a0, s0) in zip(targets, starts):
        ways.append((0.0 if angle is None else angle - a0, 0.0 if slide is None else slide - s0))
    for (joint, _angle, _slide), (a, s) in zip(targets, ways):
        # (FreeCAD's solver was asked a dozen times for a step so small that it could be made: slow in a
        # big design, and again for each frame of an animation)
        if max(abs(a), abs(s)) > SAME and _stiff(joint):
            return 0.0, None
    far_turn = max([abs(a) for a, _s in ways] or [0.0])
    far_slide = max([abs(s) for _a, s in ways] or [0.0])
    cap = 1.0 if far_turn <= STEP_ANGLE else STEP_ANGLE / far_turn
    if pairs:  # (not over something thin that stands in the way)
        hub = joints.jcs_global(targets[0][0], 1).Base
        way = math.radians(far_turn) * pairs.reach(hub) + far_slide
        cap = min(cap, 1.0 / motion_core.pieces_for(way, pairs.thin))
    tiny = 1.0 / max(1.0, far_turn / TINY_ANGLE, far_slide / TINY_SLIDE)
    held = {j.Name: j for t in targets for j in tied_joints(t[0])}
    others = [
        j
        for j in joints.joints(doc)
        if j.Name not in held
        and not getattr(j, "Suppressed", False)
        and not joints.rolled_back(j)
        and not joints.lost_reference(j)
        and any(
            v is not None for lim in joints.limits(j).values() for v in (lim["min"], lim["max"])
        )
        and not _outside(j)
    ]
    state = {
        "places": joints.placements(doc),
        "turns": _turns(doc),
        "at": 0.0,
        "before": before,
        "hit": None,
    }

    def put(fraction):
        for (joint, angle, slide), (a0, s0), (da, ds) in zip(targets, starts, ways):
            a = None if angle is None else a0 + da * fraction
            s = None if slide is None else s0 + ds * fraction
            if place is not None:
                place(joint, a, s)
            else:
                part, side = joints.driven_part(joint)
                joints.place_joint(joint, a, s, side, part)
            joints.follow_links(joint)

    def there(fraction):
        for (joint, angle, slide), (a0, s0), (da, ds) in zip(targets, starts, ways):
            now = joints.value(joint)
            if angle is not None and abs(now[0] - (a0 + da * fraction)) > 1e-3:
                return False
            if slide is not None and abs(now[1] - (s0 + ds * fraction)) > 1e-3:
                return False
        return True

    def try_at(fraction):
        state["hit"] = None
        put(fraction)
        if state["before"] is not None:
            at, places = state["before"]
            ratio = (fraction - state["at"]) / (state["at"] - at)
            _heading(doc, places, state["places"], ratio)
        good = joints.solve(doc, keep=keep, hold=[t[0] for t in targets], quiet=True) == 0
        good = good and there(fraction)
        if good:
            turns = _turns(doc)
            turned = _most_turned(state["turns"], turns)
            good = turned <= TURN
        if good and any(_outside(j) for j in others):
            good = False  # another joint of the loop is at its limit: that stops it too
        if good and pairs:
            state["hit"] = pairs.blocked()
            good = state["hit"] is None
        if not good:
            joints.apply_placements(doc, state["places"])
            return 0
        state["before"] = (state["at"], state["places"])
        state["places"], state["turns"], state["at"] = joints.placements(doc), turns, fraction
        if arrived is not None:
            arrived()
        return 0.8 * TURN / max(turned, 1e-3)

    gone = motion_core.walk(try_at, cap, tiny)
    return gone, state["hit"]


class LoopPath:
    """One joint of a closed loop on its way: go(angle, slide) again and again (a drag, a
    slider, an animation), always along the same way (see the top of this file)."""

    def __init__(self, joint, keep=None, place=None, pairs=()):
        from . import contact

        self.joint = joint
        self.doc = joint.Document
        self.keep = keep
        self.place = place
        self.pairs = pairs if isinstance(pairs, contact.Watcher) else contact.Watcher(pairs)
        self.hit = None  # the parts that touch where it stands (contact sets on)
        self.known = []  # [(value, places)] along the way
        self.motion = None  # "angle" / "slide": the motion those values are of
        self.gap = 2.0  # how far apart the places it remembers are
        self.ends = [None, None]  # the lowest and highest value it can reach, once met
        self.hits = [None, None]

    def _now(self):
        return joints.value(self.joint)[0 if self.motion == "angle" else 1]

    def _remember(self):
        now = self._now()
        if len(self.known) < KEPT and all(abs(now - v) > self.gap for v, _p in self.known):
            self.known.append((now, joints.placements(self.doc)))

    def _recall(self, target):
        """Stand at the known place nearest to `target`."""
        best = min(self.known, key=lambda k: abs(k[0] - target))
        joints.apply_placements(self.doc, best[1])

    def _before(self, start, target):
        """(fraction, places) of the known place next to `start`, seen from there as part of
        the way to `target`; None when there is none close by."""
        near = [k for k in self.known if 0.1 * self.gap < abs(k[0] - start) < 8.0 * self.gap]
        if not near:
            return None
        value, places = min(near, key=lambda k: abs(k[0] - start))
        return (value - start) / (target - start), places

    def go(self, angle=None, slide=None):
        """The joint at `angle` / `slide` (already inside its limits), or as near as the loop
        lets it. Returns (angle, slide) as it reads now."""
        joint = self.joint
        motion = "angle" if slide is None else ("slide" if angle is None else None)
        if angle is None and slide is None:
            return joints.value(joint)
        if motion is None or (self.motion is not None and motion != self.motion):
            # both motions asked at once (a Cylindrical joint): from where it stands
            _gone, self.hit = go(
                self.doc, [(joint, angle, slide)], self.keep, self.pairs, self.place
            )
            return joints.value(joint)
        self.motion = motion
        target = float(angle if motion == "angle" else slide)
        if not self.known:
            if motion == "slide":
                self.gap = joints.part_size(joints.part1(joint)) / 100.0
            self.known.append((self._now(), joints.placements(self.doc)))
        low, high = self.ends
        self.hit = None
        if low is not None and target <= low:
            self.hit, target = self.hits[0], low
        elif high is not None and target >= high:
            self.hit, target = self.hits[1], high
        self._recall(target)
        start = self._now()
        if abs(start - target) <= SAME:
            return joints.value(joint)
        asked = (target, None) if motion == "angle" else (None, target)
        gone, hit = go(
            self.doc,
            [(joint,) + asked],
            self.keep,
            self.pairs,
            self.place,
            arrived=self._remember,
            before=self._before(start, target),
        )
        if gone < 1.0:
            end = 1 if target > start else 0
            now = self._now()
            self.ends[end], self.hits[end], self.hit = now, hit, hit
            self.known.append((now, joints.placements(self.doc)))
            log(
                "%s goes no further than %.4g %s%s"
                % (
                    joint.Label,
                    now,
                    "degrees" if motion == "angle" else "mm",
                    "" if hit is None else " (%s and %s touch)" % (hit[0].Label, hit[1].Label),
                )
            )
        return joints.value(joint)
