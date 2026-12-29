# SPDX-License-Identifier: LGPL-2.1-or-later
"""The maths of a whole mechanism moving at once (numpy only: no FreeCAD, no Qt; unit tested
in Fission180Tests/unit/test_mechanism_core.py). mechanism.py reads a design into it.
Spec: docs/fission180/parity/joints.md, "Dragging a mechanism".

Fusion's Component Drag moves everything that hangs together: pull the hand of a robot arm and
all its joints turn, pull the rod of a crank and the crank goes round. Here a mechanism is

- bodies (parts that rigid joints hold together are one body), one of them fixed;
- joints; a tree of them reaches every body from the fixed one, and their motions (an angle, a
  slide...) are the unknowns, so those joints can never come apart and never flip;
- closures: the joints left over (a four-bar linkage has one), motion links, locked joints and
  contact between tangent faces, as equations between the unknowns;
- limits, as bounds a motion stops at.

A goal (the grabbed point under the pointer, or joints at given values) is approached in small
steps, each corrected until every closure holds again. So the mechanism always goes a way it
could really go: it cannot jump into its mirrored place, it stops where the pull no longer
moves it nearer, and what the goal leaves open stays as it stood when the button went down.

Everything is counted in mm: an angle of t radians counts as t * size (`size`: about how
large the mechanism is), so that turning and sliding weigh alike.
"""

import math

import numpy as np

TURN = math.radians(8.0)  # the most any body turns in one step
TOUCHING = 0.01  # mm: parts this near to what is kept between them push
FLAT = 1e-3  # singular values below this share of the largest count as 0
MOTIONS = {
    "rigid": (),
    "revolute": ("angle",),
    "slider": ("slide",),
    "cylindrical": ("angle", "slide"),
    "pinslot": ("angle", "slide"),
    "planar": ("x", "y", "angle"),
    "ball": ("rx", "ry", "rz"),
    "float": ("x", "y", "z"),  # held by nothing: it goes anywhere, facing the same way
}
AXES = {"x": 0, "y": 1, "z": 2}


def frame(origin=(0.0, 0.0, 0.0), rot=None):
    """A place as a 4 x 4 matrix."""
    out = np.eye(4)
    if rot is not None:
        out[:3, :3] = rot
    out[:3, 3] = origin
    return out


def inverse(f):
    out = np.eye(4)
    out[:3, :3] = f[:3, :3].T
    out[:3, 3] = -f[:3, :3].T @ f[:3, 3]
    return out


def cross(a, b):
    return np.array(
        [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    )


def turn(vector):
    """The rotation about `vector` by its length (radians)."""
    angle = math.sqrt(float(vector @ vector))
    if angle < 1e-15:
        return np.eye(3)
    x, y, z = vector / angle
    k = np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])
    return np.eye(3) + math.sin(angle) * k + (1.0 - math.cos(angle)) * (k @ k)


def turn_z(angle):
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def spun(rot):
    """The rotation vector (radians) of a rotation matrix."""
    v = 0.5 * np.array([rot[2, 1] - rot[1, 2], rot[0, 2] - rot[2, 0], rot[1, 0] - rot[0, 1]])
    s = math.sqrt(float(v @ v))
    c = 0.5 * (rot[0, 0] + rot[1, 1] + rot[2, 2] - 1.0)
    angle = math.atan2(s, c)
    if s < 1e-12:
        if c > 0:
            return v
        i = int(np.argmax(np.diag(rot)))  # half a turn
        axis = rot[:, i] + np.eye(3)[:, i]
        return axis / np.linalg.norm(axis) * math.pi
    return v * (angle / s)


class Joint:
    """One joint: component 1 is body `a`, component 2 body `b`; `fa`, `fb` the joint origins
    seen from their bodies (4 x 4), so that both coincide when every motion reads 0.
    `slide`: the axis of joint origin 2 a Pin-Slot slides along. `limits`: {motion: (low,
    high)} in degrees and mm. `angle`: the angle it reads now, whole turns included."""

    def __init__(self, name, kind, a, b, fa, fb, slide="z", limits=None, angle=None, locked=False):
        self.name = name
        self.kind = kind
        self.a = a
        self.b = b
        self.fa = np.asarray(fa, dtype=float)
        self.fb = np.asarray(fb, dtype=float)
        self.slide = AXES[slide]
        self.limits = dict(limits or {})
        self.angle = angle
        self.locked = bool(locked)
        self.first = None  # index of its first unknown (a joint of the tree)
        self.count = 0
        self.child = None  # "a" / "b": which side hangs on the other (a joint of the tree)


class Link:
    """A motion link: motion2 of joint2 = ratio * motion1 of joint1 + offset (degrees, mm)."""

    def __init__(self, joint1, motion1, joint2, motion2, ratio, offset):
        self.joint1, self.motion1 = joint1, motion1
        self.joint2, self.motion2 = joint2, motion2
        self.ratio, self.offset = float(ratio), float(offset)


class State:
    """Where a mechanism stands for one set of unknowns."""

    __slots__ = ("q", "balls", "poses", "twists", "closures", "named", "bumps")

    def __init__(self, q, balls):
        self.q = q
        self.balls = balls
        self.closures = None  # (what must hold there, worked out once)
        self.named = None  # (Mechanism.poses)
        self.bumps = None  # (Mechanism._bumps: after which look, what it said)


class Mechanism:
    """See the top of this file. `poses`: {body: 4 x 4}; `fixed`: the body that stays;
    `contacts`: callables(poses) -> [(gap, body1, body2, point, normal)] that must have gap 0
    (the normal points from body 1 to body 2). `bumpers`: parts that push each other (contact
    sets), an object with rows(poses) -> (rooms, bodies 1, bodies 2, points, normals, rooms kept, which
    pair, the pairs), one of each per point, from
    what it knows, and look(poses) -> True when nothing runs into anything there (else it knows more and
    rows says it). `springs`: {(joint name, motion): value} a joint goes back to by itself."""

    def __init__(
        self, poses, fixed, joints, links=(), size=None, contacts=(), bumpers=None, springs=None
    ):
        self.start_poses = {k: np.asarray(v, dtype=float) for k, v in poses.items()}
        self.fixed = fixed
        self.joints = {j.name: j for j in joints}
        self.links = list(links)
        self.contacts = list(contacts)
        self.bumpers = bumpers
        self.cut = False  # whether the last step was cut short (_try)
        self.pressed = []  # the pairs of parts that held the last step back
        self.size = float(size or self._measure())
        self.tree, self.closing, self.n = [], [], 0
        self._plant()
        self.lost = [b for b in self.start_poses if b not in self.index]
        q = np.zeros(self.n)
        balls = {}
        for joint in self.tree:
            rel = inverse(self.start_poses[joint.b] @ joint.fb) @ (
                self.start_poses[joint.a] @ joint.fa
            )
            motions = MOTIONS[joint.kind]
            for i, motion in enumerate(motions):
                if motion == "angle":
                    q[joint.first + i] = self._read_angle(joint, rel) * self.size
                elif motion == "slide":
                    q[joint.first + i] = rel[joint.slide, 3]
                elif motion in ("x", "y", "z"):
                    q[joint.first + i] = rel[AXES[motion], 3]
            if joint.kind == "ball":
                balls[joint.name] = rel[:3, :3].copy()
        self.near = {}  # last angle of each closing joint (radians, whole turns counted)
        for joint in self.closing:
            if "angle" in MOTIONS[joint.kind]:
                rel = inverse(self.start_poses[joint.b] @ joint.fb) @ (
                    self.start_poses[joint.a] @ joint.fa
                )
                self.near[joint.name] = self._read_angle(joint, rel)
        self.low = np.full(self.n, -np.inf)
        self.high = np.full(self.n, np.inf)
        self.locks = []
        self.bounds = []  # limits of closing joints: (joint, motion, low, high)
        self.state = self._state(q, balls)
        self._read_limits()
        self.tangent = None  # the directions it could last move in
        self.nullity = None
        ok, state = self._correct(self.state)
        if ok:
            self.state = state
        self.closed = ok
        self.rest = self.state.q.copy()
        #: which unknowns go back to `rest` when nothing holds them (see drawn_by)
        self.homing = np.ones(self.n)
        self.springs = dict(springs or {})
        for (name, motion), value in self.springs.items():
            joint = self.joints.get(name)
            if joint is not None and joint.first is not None:
                i = joint.first + MOTIONS[joint.kind].index(motion)
                self.rest[i] = value * self._scale(motion)
        self.damping = 1e-3
        self.stuck = None  # (where no way on was found, what was left of the goal there)

    # -- reading the mechanism ---------------------------------------------------------------
    def _measure(self):
        points = [p[:3, 3] for p in self.start_poses.values()]
        for j in self.joints.values():
            points.append((self.start_poses[j.a] @ j.fa)[:3, 3])
            points.append((self.start_poses[j.b] @ j.fb)[:3, 3])
        points = np.array(points)
        return max(1.0, 0.5 * float(np.linalg.norm(points.max(axis=0) - points.min(axis=0))))

    @staticmethod
    def _read_angle(joint, rel):
        angle = math.atan2(rel[1, 0], rel[0, 0])
        if joint.angle is not None:
            known = math.radians(joint.angle)
            angle += 2.0 * math.pi * round((known - angle) / (2.0 * math.pi))
        return angle

    def _plant(self):
        """The tree: from the fixed body outwards, the nearest bodies first."""
        self.index = {self.fixed: 0}
        self.order = [self.fixed]
        used = set()
        queue = [self.fixed]
        while queue:
            body = queue.pop(0)
            for joint in self.joints.values():
                if joint.name in used or body not in (joint.a, joint.b) or joint.a == joint.b:
                    continue
                other = joint.b if joint.a == body else joint.a
                if other in self.index:
                    continue
                used.add(joint.name)
                joint.child = "a" if other == joint.a else "b"
                joint.first = self.n
                joint.count = len(MOTIONS[joint.kind])
                self.n += joint.count
                self.tree.append(joint)
                self.index[other] = len(self.order)
                self.order.append(other)
                queue.append(other)
        self.closing = [
            j
            for j in self.joints.values()
            if j.name not in used and j.a in self.index and j.a != j.b
        ]
        self._plan()

    def _read_limits(self):
        for joint in self.joints.values():
            if joint.a not in self.index:
                continue
            motions = MOTIONS[joint.kind]
            if joint.locked:
                if joint.kind == "ball":
                    if joint.first is not None:
                        self.locks.append(("still", joint, None, None))
                    continue
                for motion in motions:
                    now, _row = self.motion(joint, motion, self.state)
                    self.locks.append(("value", joint, motion, now))
                continue
            for motion in motions:
                low, high = joint.limits.get(motion, (None, None))
                if low is None and high is None:
                    continue
                scale = self._scale(motion)
                low = -np.inf if low is None else low * scale
                high = np.inf if high is None else high * scale
                now, _row = self.motion(joint, motion, self.state)
                if low > high:
                    low, high = high, low
                # (standing outside: it may come back in, not go further out)
                low, high = min(low, now), max(high, now)
                if joint.first is not None:
                    i = joint.first + motions.index(motion)
                    self.low[i], self.high[i] = low, high
                else:
                    self.bounds.append((joint, motion, low, high))

    def _scale(self, motion):
        """Counted units per degree / mm."""
        return math.radians(1.0) * self.size if motion == "angle" else 1.0

    # -- where everything is -------------------------------------------------------------------
    def _state(self, q, balls):
        state = State(q, balls)
        count = len(self.order)
        poses = np.empty((count, 4, 4))
        poses[0] = self.start_poses[self.fixed]
        axes, tips = np.zeros((self.n, 3)), np.zeros((self.n, 3))  # what each unknown turns about
        for joint, up, down, to_a, to_b, from_child in self.plan:
            rel, first = np.eye(4), joint.first
            kind = joint.kind
            if kind == "revolute":
                rel[:3, :3] = turn_z(q[first] / self.size)
            elif kind == "slider":
                rel[joint.slide, 3] = q[first]
            elif kind in ("cylindrical", "pinslot"):
                rel[:3, :3] = turn_z(q[first] / self.size)
                rel[joint.slide, 3] = q[first + 1]
            elif kind == "planar":
                rel[:3, :3] = turn_z(q[first + 2] / self.size)
                rel[0, 3], rel[1, 3] = q[first], q[first + 1]
            elif kind == "ball":
                rel[:3, :3] = balls[joint.name]
            elif kind == "float":
                rel[:3, 3] = q[first : first + 3]
            if joint.child == "a":
                base = poses[up] @ to_b
                tip = base @ rel
                poses[down] = tip @ from_child
            else:
                tip = poses[up] @ to_a
                base = tip @ inverse(rel)
                poses[down] = base @ from_child
            for k, axis in enumerate(joint.along, first):
                if axis is None:  # (a ball turns about the design's own axes)
                    axes[k, k - first] = 1.0
                else:
                    axes[k] = base[:3, axis]
                tips[k] = tip[:3, 3]
        # each body moves by the unknowns of the joints on its way to the ground
        ways = (axes * self.signs[:, None]).T
        x, y, z = tips.T
        a, b, c = spin = ways * self.spins  # (0 for one that slides)
        columns = np.empty((6, self.n))
        columns[:3] = spin
        columns[3:] = ways * self.slides
        columns[3] += y * c - z * b
        columns[4] += z * a - x * c
        columns[5] += x * b - y * a
        state.poses, state.twists = poses, columns[None] * self.carried[:, None, :]
        return state

    def _plan(self):
        """What _state needs of the tree, worked out once."""
        self.plan = []
        self.signs, turns = np.ones(self.n), np.zeros(self.n, dtype=bool)
        self.carried = np.zeros((len(self.order), self.n))
        for joint in self.tree:
            up, down = (joint.b, joint.a) if joint.child == "a" else (joint.a, joint.b)
            up, down = self.index[up], self.index[down]
            own = slice(joint.first, joint.first + joint.count)
            self.carried[down] = self.carried[up]
            self.carried[down, own] = 1.0
            self.signs[own] = 1.0 if joint.child == "a" else -1.0
            motions = MOTIONS[joint.kind]
            turns[own] = [m in ("angle", "rx", "ry", "rz") for m in motions]
            joint.along = [{"angle": 2, "slide": joint.slide}.get(m, AXES.get(m)) for m in motions]
            from_child = inverse(joint.fa if joint.child == "a" else joint.fb)
            self.plan.append((joint, up, down, joint.fa, joint.fb, from_child))
        self.spins, self.slides = np.where(turns, 1.0 / self.size, 0.0), np.where(turns, 0.0, 1.0)

    def pose(self, body, state=None):
        return (state or self.state).poses[self.index[body]]

    def pose_twist(self, body):
        """How `body` moves per unknown (6 x n: turning, then sliding)."""
        return self.state.twists[self.index[body]]

    def poses(self, state=None):
        state = state or self.state
        if state.named is None:  # (one dict for each state: it is known by what it is)
            state.named = {b: state.poses[i] for b, i in self.index.items()}
        return state.named

    @staticmethod
    def _speed(twist, point):
        """How a point of a body with these twists moves per unknown (3 x n)."""
        w, v = twist[:3], twist[3:]
        x, y, z = point
        out = v.copy()
        out[0] += w[1] * z - w[2] * y
        out[1] += w[2] * x - w[0] * z
        out[2] += w[0] * y - w[1] * x
        return out

    def motion(self, joint, motion, state=None):
        """(value, its change per unknown) of one motion of a joint, in counted units."""
        state = state or self.state
        if joint.first is not None:
            i = joint.first + MOTIONS[joint.kind].index(motion)
            row = np.zeros(self.n)
            row[i] = 1.0
            return state.q[i], row
        a, b = self.index[joint.a], self.index[joint.b]
        fa, fb = state.poses[a] @ joint.fa, state.poses[b] @ joint.fb
        if motion == "angle":
            rel = fb[:3, :3].T @ fa[:3, 0]
            angle = math.atan2(rel[1], rel[0])
            near = self.near[joint.name]
            angle += 2.0 * math.pi * round((near - angle) / (2.0 * math.pi))
            row = fb[:3, 2] @ (state.twists[a][:3] - state.twists[b][:3])
            return angle * self.size, row * self.size
        k = joint.slide if motion == "slide" else AXES[motion]
        axis = fb[:3, k]
        p = fa[:3, 3]
        gone = self._speed(state.twists[a], p) - self._speed(state.twists[b], p)
        return float(axis @ (p - fb[:3, 3])), axis @ gone

    def value(self, name, motion, state=None):
        """What a joint's motion reads: degrees (whole turns counted) or mm."""
        got, _row = self.motion(self.joints[name], motion, state)
        return got / self._scale(motion)

    # -- the equations ---------------------------------------------------------------------------
    def _closures(self, state):
        """(residuals, their change per unknown) of everything that must hold."""
        if state.closures is None:
            state.closures = self._work_out(state)
        return state.closures

    def _held_by(self, joint, state):
        """(residuals, their change per unknown) of what a joint demands of its two bodies."""
        rest, rows = [], []
        a, b = self.index[joint.a], self.index[joint.b]
        fa, fb = state.poses[a] @ joint.fa, state.poses[b] @ joint.fb
        back = fb[:3, :3].T
        p = fa[:3, 3]
        kind = joint.kind
        free = {
            "slider": (joint.slide,),
            "cylindrical": (joint.slide,),
            "pinslot": (joint.slide,),
            "planar": (0, 1),
        }.get(kind, ())
        keep = [k for k in range(3) if k not in free]
        r = back @ (p - fb[:3, 3])
        gone = back @ (self._speed(state.twists[a], p) - self._speed(state.twists[b], p))
        rest.extend(r[keep])
        rows.extend(gone[keep])
        if kind == "ball":
            return rest, rows
        spin = state.twists[a][:3] - state.twists[b][:3]
        if kind in ("slider", "rigid"):
            rest.extend(spun(back @ fa[:3, :3]) * self.size)
            rows.extend(back @ spin * self.size)
        else:
            z = fa[:3, 2]
            lean = back @ z
            if lean[2] < 0.0:  # turned over: never a place to settle in
                off = math.hypot(lean[0], lean[1])
                lean = lean / off * 2.0 if off > 1e-9 else np.array([2.0, 0.0, 0.0])
            move = np.array([cross(spin[:, i], z) for i in range(self.n)]).T
            rest.extend(lean[:2] * self.size)
            rows.extend((back @ move)[:2] * self.size)
        return rest, rows

    def _work_out(self, state):
        rest, rows = [], []
        for joint in self.closing:
            r, g = self._held_by(joint, state)
            rest.extend(r)
            rows.extend(g)
        for link in self.links:
            v1, g1 = self.motion(self.joints[link.joint1], link.motion1, state)
            v2, g2 = self.motion(self.joints[link.joint2], link.motion2, state)
            s1, s2 = self._scale(link.motion1), self._scale(link.motion2)
            ratio = link.ratio * s2 / s1
            weigh = 1.0 / max(1.0, abs(ratio))
            rest.append((v2 - ratio * v1 - link.offset * s2) * weigh)
            rows.append((g2 - ratio * g1) * weigh)
        for how, joint, motion, held in self.locks:
            if how == "still":
                for i in range(joint.count):
                    row = np.zeros(self.n)
                    row[joint.first + i] = 1.0
                    rest.append(0.0)
                    rows.append(row)
            else:
                now, row = self.motion(joint, motion, state)
                rest.append(now - held)
                rows.append(row)
        if self.contacts:
            gaps, moves = self.gaps(self.contacts, state)
            rest.extend(gaps)
            rows.extend(moves)
        if not rest:
            return np.zeros(0), np.zeros((0, self.n))
        return np.array(rest, dtype=float), np.array(rows, dtype=float).reshape(-1, self.n)

    def gaps(self, contacts, state=None):
        """(the gap of each contact, its change per unknown)."""
        state = state or self.state
        poses = self.poses(state)
        gaps, rows = [], []
        for contact in contacts:
            for gap, one, other, point, normal in contact(poses):
                if one not in self.index or other not in self.index:
                    continue
                ta, tb = state.twists[self.index[one]], state.twists[self.index[other]]
                gaps.append(gap)
                rows.append(normal @ (self._speed(tb, point) - self._speed(ta, point)))
        return gaps, rows

    def drawn_by(self, body):
        """From now on a goal on `body`: what no joint chains to it stands where it was pushed
        to (it does not follow back), but for the joints with a spring."""
        chain, grown = {body}, True
        while grown:
            grown = False
            for joint in self.joints.values():
                ends = {joint.a, joint.b}
                if ends & (chain - {self.fixed}) and not ends <= chain:
                    chain |= ends
                    grown = True
        for joint in self.tree:
            mine = bool({joint.a, joint.b} & (chain - {self.fixed}))
            self.homing[joint.first : joint.first + joint.count] = 1.0 if mine else 0.0
        for name, motion in self.springs:
            joint = self.joints.get(name)
            if joint is not None and joint.first is not None:
                self.homing[joint.first + MOTIONS[joint.kind].index(motion)] = 1.0

    def let_go(self):
        """No goal any more: everything stays where it is but for the joints with a spring."""
        self.homing[:] = 0.0
        for name, motion in self.springs:
            joint = self.joints.get(name)
            if joint is not None and joint.first is not None:
                self.homing[joint.first + MOTIONS[joint.kind].index(motion)] = 1.0

    def _bumps(self, state):
        """[(row, room left, which pair)] of the parts close to each other."""
        if self.bumpers is None:
            return []
        if state.bumps is not None and state.bumps[0] == self.bumpers.turn:
            return state.bumps[1]
        out = []
        room, one, other, point, normal, keep, which, pairs = self.bumpers.rows(self.poses(state))
        if len(room):
            ta = state.twists[[self.index[b] for b in one]]
            gone = state.twists[[self.index[b] for b in other]] - ta
            lever = np.concatenate([np.cross(point, normal), normal], axis=1)
            rows = np.einsum("ki,kij->kj", lever, gone)
            speed = np.sqrt(np.einsum("kj,kj->k", rows, rows))
            # what is kept between them shrinks beside a hinge as the way there does: a lid that
            # stopped a hair short right at its hinge would stand open at its other end
            fastest = np.zeros(len(pairs))
            np.maximum.at(fastest, which, speed)
            room = room - keep * speed / np.maximum(fastest[which], 1e-12)
            # (two parts that stand still against each other have no say)
            out = [(rows[k], room[k], pairs[which[k]]) for k in np.nonzero(speed > 1e-12)[0]]
        state.bumps = (self.bumpers.turn, out)
        return out

    def _at_bounds(self, state, tol=1e-9):
        """[(row, side)] of every limit the state stands at or beyond: side -1 low, 1 high;
        with how far beyond (>= 0)."""
        out = []
        for i in np.nonzero((state.q <= self.low + tol) | (state.q >= self.high - tol))[0]:
            row = np.zeros(self.n)
            row[i] = 1.0
            if state.q[i] <= self.low[i] + tol:
                out.append((row, -1, self.low[i] - state.q[i]))
            if state.q[i] >= self.high[i] - tol:
                out.append((row, 1, self.high[i] - state.q[i]))
        for joint, motion, low, high in self.bounds:
            now, row = self.motion(joint, motion, state)
            if now <= low + tol:
                out.append((row, -1, low - now))
            if now >= high - tol:
                out.append((row, 1, high - now))
        for row, room, pair in self._bumps(state):
            if room <= TOUCHING and float(np.abs(row).max()) > 1e-9:
                out.append((row, -1, -room, pair))
        return out

    def _moved(self, state, step):
        """The state after the unknowns change by `step`."""
        balls = state.balls
        if balls:
            balls = dict(balls)
            for joint in self.tree:
                if joint.kind == "ball":
                    w = step[joint.first : joint.first + 3] / self.size
                    base = (state.poses[self.index[joint.b]] @ joint.fb)[:3, :3]
                    balls[joint.name] = turn(base.T @ w) @ balls[joint.name]
        return self._state(state.q + step, balls)

    def _turned(self, one, other):
        """The most any body turned between two states (radians)."""
        c = 0.5 * (np.einsum("bij,bij->b", one.poses[:, :3, :3], other.poses[:, :3, :3]) - 1.0)
        return math.acos(max(-1.0, min(1.0, float(c.min()))))

    def _correct(self, state, tries=14, tol=None):
        """(True, the state next to `state` where every closure holds and every limit is kept),
        or (False, state)."""
        tol = 1e-9 * self.size if tol is None else tol
        enough = 1e-6 * self.size  # (a design's joints are never placed to the last digit)
        last = None
        for _ in range(tries):
            r, rows = self._closures(state)
            beyond = [b for b in self._at_bounds(state) if b[1] * b[2] < 0.0]
            worst = float(np.abs(r).max()) if len(r) else 0.0
            out = max([abs(b[2]) for b in beyond] or [0.0])
            if worst <= tol and out <= tol:
                return True, state
            if last is not None and max(worst, out) > 0.5 * last and max(worst, out) <= enough:
                return True, state  # (as good as it gets)
            last = max(worst, out)
            if beyond:
                r = np.concatenate([r, [-b[2] for b in beyond]])
                rows = np.vstack([rows, [b[0] for b in beyond]])
            step = -least(rows, r)
            size = float(np.abs(step).max()) if self.n else 0.0
            if size > 0.5 * self.size:
                return False, state
            state = self._moved(state, step)
        r, _rows = self._closures(state)
        worst = float(np.abs(r).max()) if len(r) else 0.0
        out = max([abs(b[2]) for b in self._at_bounds(state) if b[1] * b[2] < 0.0] or [0.0])
        return max(worst, out) <= enough, state

    def _wakes(self, state, step):
        """Whether a step moves parts against each other that did not move so far, and may touch."""
        if not float(np.abs(step).max()) > 1e-9 * self.size:
            return False
        going = state.twists @ step
        if not self.bumpers.wake({body: going[k] for body, k in self.index.items()}):
            return False
        self.bumpers.look(self.poses(state))
        return True

    def _apart(self, state):
        """_correct, and no part run into another: what was looked at and found too close is
        pushed out of the way, as far as its joints let it."""
        return self._cleared(*self._correct(state))

    def _cleared(self, ok, state):
        """The looking of `_apart`, from what `_correct` said."""
        if self.bumpers is None:
            return ok, state
        for _ in range(4):
            if not ok:
                return False, state
            if self.bumpers.look(self.poses(state)):
                return True, state
            ok, state = self._correct(state)
        return False, state

    def settle_apart(self):
        """Look closely at where it stands, and push apart what runs into each other there; False
        when that cannot be done."""
        ok, state = self._apart(self.state)
        if ok:
            self.state = state
        return ok

    def _ways(self, state, held=()):
        """The directions (columns) it can move in with every closure kept; `held`: rows of
        limits that must not move either."""
        _r, rows = self._closures(state)
        ways = nullspace(rows, self.n)
        if self.nullity is None or ways.shape[1] < self.nullity:
            self.nullity = ways.shape[1]
        if ways.shape[1] > self.nullity and self.tangent is not None:
            # links in line: here it could fold another way too; it goes on as it came
            ways = self.tangent
        else:
            self.tangent = ways
        if len(held):
            inner = nullspace(np.array(held) @ ways, ways.shape[1])
            ways = ways @ inner
        return ways

    # -- moving ------------------------------------------------------------------------------------
    def remember(self):
        """Where it stands and what it learnt on the way there (go_back)."""
        return self.state, dict(self.near), self.tangent, self.nullity, self.damping, self.stuck

    def go_back(self, then):
        """As it was at `remember`: the same goal is reached the very same way."""
        self.state, near, self.tangent, self.nullity, self.damping, self.stuck = then
        self.near = dict(near)

    def go(self, goal, free=None, most=120, stride=None, whole=None):
        """Move towards `goal`, a callable(state) -> (residuals in mm, their change per unknown),
        as near as the mechanism can come. `free(poses)`: False where it must not go (parts
        that run into each other): the way ends there; it is asked at least every `stride` mm
        (with bumpers: a callable that says it for the next step). `whole`: how many steps that were
        not cut short by `stride` are enough (it creeps nearer without end).
        Returns "there", "end" (it comes no
        nearer) or "blocked"."""
        if self.n == 0:
            return "end"
        if stride is not None:
            most = max(most, 600)
        state = came = self.state
        e, jac = goal(state)
        cost = float(e @ e)
        tiny = (1e-7 * self.size) ** 2
        small = 1e-7 * self.size
        settle = 0.4 * self.size  # how much of what the goal leaves open may move at once
        if self.springs:
            settle = float("inf")
        damping, escapes, quiet = self.damping, 0, 0
        self.pressed = []
        answer = "end"
        for _ in range(most):
            step, primary = self._step(state, e, jac, damping, settle)
            while self.bumpers is not None and self._wakes(state, step):
                step, primary = self._step(state, e, jac, damping, settle)
            size = float(np.abs(step).max())
            if size <= small or (cost <= tiny and size <= 1e-5 * self.size):
                if cost <= tiny:
                    answer = "there"
                    break
                # as near as this way leads: is it only balanced there (a crank in line)?
                found = None
                # (on the rough way there it is left to the close look that follows)
                rough = self.bumpers is not None and self.bumpers.rough
                if escapes < 3 and not rough and not self._still_stuck(state, e):
                    found = self._escape(state, goal, cost)
                if found is None:
                    self.stuck = (state.q, e)
                    break
                escapes += 1
                following = found
            else:
                ok, following = self._try(state, step, stride)
                if whole is not None and not self.cut:
                    whole -= 1
                    if whole < 0:
                        break
                if not ok:
                    damping = max(damping * 8.0, 1e-3)
                    if damping > 1e9:
                        break
                    continue
            e2, jac2 = goal(following)
            cost2 = float(e2 @ e2)
            slack = 1e-9 * cost + tiny
            if not primary:
                slack += (1e-5 * self.size) ** 2
            if cost2 > cost + slack:
                damping = max(damping * 6.0, 1e-3)
                if not self.springs:  # (what goes home bends the way: less of that)
                    settle = 0.25 * min(settle, size)
                if damping > 1e9:
                    break
                continue
            if free is not None and not free(self.poses(following)):
                state = self._touch(state, following, free)
                answer = "blocked"
                break
            settle = max(0.0, settle - (0.0 if primary else size))
            if primary:
                damping = max(damping * 0.25, 1e-9)
            for joint in self.closing:
                if joint.name in self.near:
                    now, _row = self.motion(joint, "angle", following)
                    self.near[joint.name] = now / self.size
            if not primary:
                quiet += 1
                if quiet > 60:  # (springs that come home a little at a time)
                    state = following
                    break
            state, e, jac, cost = following, e2, jac2, cost2
        if answer == "end":
            state = self._back_off(state, came, goal, cost)
        if answer == "end" and self.bumpers is not None:
            # what stands in the way: the parts the goal would still push into each other
            wish, _primary = self._step(state, e, jac, 1e-3, 0.0, blind=True)
            for again in (False, True):
                if again:  # (the last look may have been at a place it could not go to)
                    self.bumpers.look(self.poses(state))
                for row, room, pair in self._bumps(state):
                    if room < 0.02 and float(row @ wish) < -1e-9 and pair not in self.pressed:
                        self.pressed.append(pair)
                if self.pressed:
                    break
        self.damping = min(max(damping, 1e-6), 10.0)
        self.state = state
        return answer

    def _back_off(self, state, came, goal, cost):
        """At the end of a closed loop's reach two links lie in line, and from there it could go
        back either way: a hair on this side of it, it goes back the way it came."""
        if self.nullity != 1 or not self.closing or self._at_bounds(state, 1e-6 * self.size):
            return state
        _r, rows = self._closures(state)
        ways = nullspace(rows, self.n)
        if ways.shape[1] != 1:
            return state
        way = ways[:, 0]
        if float(np.linalg.norm(goal(state)[1] @ way)) > 0.03 * float(np.abs(way).max()):
            return state  # (it still moves what is pulled: only the pull has no more to give)
        toward = float(way @ (came.q - state.q))
        most = float(np.linalg.norm(state.twists[:, :3] @ way, axis=1).max())
        if abs(toward) < 1e-9 or most < 1e-12:
            return state
        ok, there = self._apart(
            self._moved(state, way * math.copysign(math.radians(0.4) / most, toward))
        )
        if not ok:
            return state
        e, _jac = goal(there)
        worse = math.sqrt(float(e @ e)) - math.sqrt(cost)
        return there if worse < 1.5e-4 * self.size else state

    def _step(self, state, e, jac, damping, settle, blind=False):
        """(the next step, whether it brings the goal nearer): limits it would push past are
        held."""
        edges = self._at_bounds(state, 1e-9 * self.size)
        if blind:
            edges = [edge for edge in edges if len(edge) == 3]
        held = []
        full = np.zeros(self.n)
        primary = True
        for _ in range(len(edges) + 1):
            ways = self._ways(state, [h[0] for h in held])
            if ways.shape[1] == 0:
                return np.zeros(self.n), True
            j = jac @ ways
            pull = j.T @ e
            u, s, vt = np.linalg.svd(j, full_matrices=False)
            y = -vt.T @ ((s / (s * s + damping)) * (u.T @ e))
            full = ways @ y
            primary = (
                float(np.abs(full).max()) > 1e-6 * self.size
                and float(np.abs(pull).max()) > 1e-9 * self.size
            )
            if settle > 0.0:
                # what the goal leaves open goes back towards where it stood at the start
                solid = vt[s > 1e-2 * max(1.0, float(s.max()) if len(s) else 1.0)]
                home = ways.T @ self._home(state)
                home = home - solid.T @ (solid @ home)
                away = float(np.abs(home).max()) if len(home) else 0.0
                if away > 1e-7 * self.size:
                    share = min(0.5, settle / away, 0.1 * self.size / away)
                    full = full + ways @ home * share
            wrong = [
                h
                for h in edges
                if not any(h is g for g in held) and float(h[0] @ full) * h[1] > 1e-12 * self.size
            ]
            if not wrong:
                break
            held.append(max(wrong, key=lambda h: float(h[0] @ full) * h[1]))
        return full, primary

    def _home(self, state):
        away = (self.rest - state.q) * self.homing
        for joint in self.tree:
            if joint.kind == "ball":
                away[joint.first : joint.first + 3] = 0.0
        return away

    def _try(self, state, step, stride=None):
        """(True, the state after `step` or the part of it that is one safe step)."""
        most = float(np.linalg.norm(state.twists[:, :3] @ step, axis=1).max())
        share = 1.0 if most <= TURN else TURN / most
        far = float(np.abs(step).max())
        share = min(share, 0.5 * self.size / far if far > 0 else 1.0)
        if stride is not None and far > 0:
            share = min(share, self._short_enough(state, step, stride))
        self.cut = share < 1.0
        # not past the first limit on the way: it is stood on, then the rest goes on
        ahead = state.q + step * share
        for i in range(self.n):
            for bound, beyond in (
                (self.low[i], ahead[i] < self.low[i]),
                (self.high[i], ahead[i] > self.high[i]),
            ):
                if beyond and abs(step[i]) > 1e-15:
                    part = (bound - state.q[i]) / step[i]
                    if 1e-6 < part < share:
                        share = part
        for joint, motion, low, high in self.bounds:
            now, row = self.motion(joint, motion, state)
            rate = float(row @ step)
            for bound in (low, high):
                if abs(rate) > 1e-15 and np.isfinite(bound):
                    part = (bound - now) / rate
                    if 1e-6 < part < share:
                        share = part
        for row, room, _pair in self._bumps(state):  # (up to where parts touch, then on pushing)
            rate = float(row @ step)
            if rate < -1e-12 and room > TOUCHING:
                part = room / -rate
                if 1e-6 < part < share:
                    share = part
        for _ in range(12):
            ok, following = self._apart(self._moved(state, step * share))
            if ok and self._turned(state, following) <= 1.8 * TURN:
                gone = float(np.abs(following.q - state.q).max())
                if gone <= 3.0 * float(np.abs(step * share).max()) + 1e-6 * self.size:
                    return True, following
            if self.bumpers is not None and self.bumpers.watch.later:
                # (what was seen of the parts there says nothing true of where they stand)
                self.bumpers.look(self.poses(state))
            share *= 0.4
            if share * far < 1e-7 * self.size:
                break
        return False, state

    def _short_enough(self, state, step, stride):
        """The part of a step in which nothing goes further than `stride` mm."""
        if self.bumpers is None:
            return stride / float(np.abs(step).max())
        going = state.twists @ step
        return self.bumpers.share(
            self.poses(state), {body: going[k] for body, k in self.index.items()}
        )

    def _still_stuck(self, state, e):
        """Whether it stands where it found no way on the last time (between parts it cannot push,
        with the pointer drawing on the same way): looking again on every move takes long."""
        if self.stuck is None or self.bumpers is None:
            return False
        q, was = self.stuck
        if len(was) != len(e) or float(np.abs(q - state.q).max()) > 1e-4 * self.size:
            return False
        both = float(np.linalg.norm(was) * np.linalg.norm(e))
        return both > 0.0 and float(was @ e) > 0.9 * both

    def _escape(self, state, goal, cost):
        """A place just beside that is nearer the goal when no direction leads there at once
        (a piston at the end of its stroke pulled back, an arm stretched out pulled in), or
        None. Of two as good, the one towards where the mechanism stood at the start."""
        _r, rows = self._closures(state)
        ways = nullspace(rows, self.n)
        if not 0 < ways.shape[1] <= 6:
            return None
        home = self._home(state)

        def left(there):
            e, _jac = goal(there)
            return float(e @ e)

        def gone(there, step):
            return float(np.abs(there.q - state.q).max()) >= 0.2 * float(np.abs(step).max())

        slack = 1e-6 * cost + (1e-6 * self.size) ** 2
        tries = [ways[:, i] for i in range(ways.shape[1])]
        if ways.shape[1] == 2:
            tries += [ways @ np.array([1.0, 1.0]), ways @ np.array([1.0, -1.0])]
        best = None
        for n, way in enumerate(tries):
            most = float(np.linalg.norm(state.twists[:, :3] @ way, axis=1).max())
            far = float(np.abs(way).max())
            reach = min(math.radians(3.0) / most if most > 1e-12 else 1e9, 0.02 * self.size / far)
            for sign in (1.0, -1.0):
                step = way * reach * sign
                ok, there = self._correct(self._moved(state, step))
                if self.bumpers is not None:
                    # (a look at the parts takes long in a big design, and says no more where it leads
                    # away from the goal, or back to where it stands because they are in the way. The last
                    # place is looked at all the same: from what is seen there the next move finds its way
                    # past a part that can give way)
                    away = left(there) - cost > slack
                    if ways.shape[1] == 1:
                        if away or not gone(there, step):
                            continue
                    elif away and (n < len(tries) - 1 or sign > 0.0):
                        continue
                    ok, there = self._cleared(ok, there)
                if not ok or self._turned(state, there) > TURN:
                    continue
                if not gone(there, step):
                    continue
                now = left(there)
                if cost - now <= slack:
                    continue
                toward = float((there.q - state.q) @ home)
                if (
                    best is None
                    or now < best[0] - 0.02 * (cost - best[0])
                    or (now < best[0] + 0.02 * (cost - best[0]) and toward > best[1] + 1e-9)
                ):
                    best = (now, toward, there)
        if best is None:
            return None
        self.tangent = None
        return best[2]

    def _touch(self, state, following, free):
        """The last free place on the way from `state` (free) to `following` (not)."""
        way = following.q - state.q
        good, low, high = state, 0.0, 1.0
        for _ in range(10):
            mid = 0.5 * (low + high)
            ok, there = self._correct(self._moved(state, way * mid))
            if ok and free(self.poses(there)):
                good, low = there, mid
            else:
                high = mid
        return good

    # -- goals ---------------------------------------------------------------------------------------
    def grab(self, body, point, origin, direction):
        """The goal of a drag: the point of `body` that is at `point` (design coordinates, in
        the pose the body has at the start) on the pointer's ray."""
        at = (inverse(self.start_poses[body]) @ np.append(np.asarray(point, float), 1.0))[:3]
        k = self.index[body]
        o = np.asarray(origin, dtype=float)
        d = np.asarray(direction, dtype=float)
        d = d / np.linalg.norm(d)
        side = np.eye(3)[int(np.argmin(np.abs(d)))]
        e1 = cross(d, side)
        e1 = e1 / np.linalg.norm(e1)
        across = np.array([e1, cross(d, e1)])

        def goal(state):
            pose = state.poses[k]
            p = pose[:3, :3] @ at + pose[:3, 3]
            return across @ (p - o), across @ self._speed(state.twists[k], p)

        return goal

    def nothing(self):
        """The goal of letting go: only the springs are left."""
        none = np.zeros(1), np.zeros((1, self.n))
        return lambda state: none

    def at_values(self, targets):
        """The goal of a drive: [(joint name, motion, value in degrees or mm)]."""
        wanted = [(self.joints[n], m, float(v) * self._scale(m)) for n, m, v in targets]

        def goal(state):
            got = [self.motion(j, m, state) for j, m, _v in wanted]
            return (
                np.array([g[0] - w[2] for g, w in zip(got, wanted)]),
                np.array([g[1] for g in got]).reshape(-1, self.n),
            )

        return goal

    def joining(self, joints):
        """The goal that brings joints together that are not among the mechanism's own: [Joint]."""

        def goal(state):
            rest, rows = [], []
            for joint in joints:
                r, g = self._held_by(joint, state)
                rest.extend(r)
                rows.extend(g)
            return np.array(rest, dtype=float), np.array(rows, dtype=float).reshape(len(rest), self.n)

        return goal

    def shaken(self, seed):
        """Another place this mechanism can stand in, to try again from: its joints turned and
        slid by some amounts (the same ones for the same `seed`)."""
        rnd = np.random.RandomState(seed)
        span = np.zeros(self.n)
        for joint in self.tree:
            for k, motion in enumerate(MOTIONS[joint.kind]):
                turns = motion in ("angle", "rx", "ry", "rz")
                span[joint.first + k] = self.size * (math.pi if turns else 0.3)
        ok, state = self._correct(self._moved(self.state, rnd.uniform(-1.0, 1.0, self.n) * span))
        return state if ok else None

    def closing_up(self, contacts):
        """The goal that brings every one of `contacts` to a gap of 0."""

        def goal(state):
            gaps, rows = self.gaps(contacts, state)
            return np.array(gaps, dtype=float), np.array(rows, dtype=float).reshape(-1, self.n)

        return goal

    def freedoms(self, body):
        """How many independent ways `body` can move (0: it is held)."""
        if self.n == 0 or body not in self.index:
            return 0
        _r, rows = self._closures(self.state)
        ways = nullspace(rows, self.n)
        twist = self.state.twists[self.index[body]].copy()
        twist[:3] *= self.size
        return rank(twist @ ways)


def nullspace(rows, n):
    """Orthonormal directions (columns) no row changes along."""
    if len(rows) == 0 or n == 0:
        return np.eye(n)
    _u, s, vt = np.linalg.svd(rows, full_matrices=True)
    top = float(s[0]) if len(s) else 0.0
    if top < 1e-12:
        return np.eye(n)
    return vt[int(np.sum(s > FLAT * top)) :].T


def rank(m):
    if m.size == 0:
        return 0
    s = np.linalg.svd(m, compute_uv=False)
    return int(np.sum(s > 1e-6 * max(1.0, float(s[0]))))


def least(rows, r):
    """The smallest step x with rows @ x = r (as nearly as can be)."""
    u, s, vt = np.linalg.svd(rows, full_matrices=False)
    if not len(s) or s[0] < 1e-12:
        return np.zeros(rows.shape[1])
    good = s > FLAT * s[0]
    return vt[good].T @ ((u[:, good].T @ r) / s[good])
