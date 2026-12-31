# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR port's maths (docs/superpowers/plans/2026-12-11-vr-port.md, contract C2).

Pure Python: no Qt, no FreeCAD, no Coin, so it is unit tested on its own
(Fission180Tests/unit/test_vr_math.py).

Words used here:
- the ROOM is OpenXR's space: metres, +Y up, -Z straight ahead when you start;
- the DESIGN is Fission's: millimetres, +Z up (CAD's up);
- the WORLD is where the design sits in the room: a position (where the design's middle is), a
  turn, and a scale. Scale 1.0 is TRUE SIZE: 1 mm of the design is 1 mm in the room.
- a rotation is a unit quaternion (x, y, z, w); a pose is (position, rotation).

WorldGrab is the VR view's "hold it in your hands" (it worked in Luca's Quest 3 on 2026-12-11),
now moving the whole world with the grips: one hand carries it as if glued to the hand, two
hands pulled apart or together zoom it about the point between them and turn it, and near true
size it snaps to exactly 1:1.

WEIGHT (Luca, 2026-12-13: "Instead of the controllers being smoothed, the workspace should lag
behind the movement of the controller. Same thing with the pointer. The pointer should have
weight to it"): the world (WorldGrab) and the laser's direction (SteadyDirection, whose weight
falls as the hand turns faster; WeightedDirection before 2026-12-21) follow the hands with a
weight, a time in seconds. What is left of the way closes as exp(-t / weight) (a
first-order lag, follow_part): never past where it is going, a held target reached on the same
path at 72, 90 or 120 frames a second, and behind a hand moving steadily it trails by the hand's
speed times the weight. Once what is left is too small to see it is closed at once, so it
settles EXACTLY there. Weight 0: no lag at all.
"""

import math

# -- vectors -----------------------------------------------------------------------------------


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def length(a):
    return math.sqrt(dot(a, a))


def normalized(a):
    n = length(a)
    return mul(a, 1.0 / n) if n > 1e-12 else (0.0, 0.0, 0.0)


def lerp(a, b, t):
    return add(a, mul(sub(b, a), t))


# -- rotations ---------------------------------------------------------------------------------


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def qconj(q):
    return (-q[0], -q[1], -q[2], q[3])


def qnormalized(q):
    n = math.sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3])
    if n < 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    return (q[0] / n, q[1] / n, q[2] / n, q[3] / n)


def qrot(q, v):
    """v turned by q (v' = q v q*, written out)."""
    u = (q[0], q[1], q[2])
    t = mul(cross(u, v), 2.0)
    return add(add(v, mul(t, q[3])), cross(u, t))


def axis_angle(axis, angle):
    a = normalized(axis)
    s = math.sin(angle / 2.0)
    return (a[0] * s, a[1] * s, a[2] * s, math.cos(angle / 2.0))


def between(frm, to):
    """The shortest rotation that turns direction frm into direction to."""
    a, b = normalized(frm), normalized(to)
    d = dot(a, b)
    if d > 1.0 - 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    if d < -1.0 + 1e-12:  # opposite: half a turn about any axis square to a
        axis = cross((1.0, 0.0, 0.0), a)
        if length(axis) < 1e-6:
            axis = cross((0.0, 1.0, 0.0), a)
        return axis_angle(axis, math.pi)
    c = cross(a, b)
    return qnormalized((c[0], c[1], c[2], 1.0 + d))


def forward(q):
    """Where a thing turned by q points: OpenXR's forward is -Z (the laser of an aim pose)."""
    return qrot(q, (0.0, 0.0, -1.0))


def qangle(a, b):
    """How far (radians) the turn b is from the turn a (unit quaternions)."""
    d = abs(a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3])
    return 2.0 * math.acos(min(d, 1.0))


def slerp(a, b, t):
    """The turn t of the way from a to b (unit quaternions, the shortest way)."""
    d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]
    if d < 0.0:
        b, d = (-b[0], -b[1], -b[2], -b[3]), -d
    if d > 1.0 - 1e-9:  # (a two-hundredth of a degree apart or less: a straight blend is exact enough)
        return qnormalized(tuple(x + (y - x) * t for x, y in zip(a, b)))
    theta = math.acos(min(d, 1.0))
    s = math.sin(theta)
    wa, wb = math.sin((1.0 - t) * theta) / s, math.sin(t * theta) / s
    return qnormalized(tuple(wa * x + wb * y for x, y in zip(a, b)))


def from_axes(x, y, z):
    """The rotation whose local x, y, z axes are the given (unit, square) directions."""
    m00, m01, m02 = x[0], y[0], z[0]
    m10, m11, m12 = x[1], y[1], z[1]
    m20, m21, m22 = x[2], y[2], z[2]
    trace = m00 + m11 + m22
    if trace > 0:
        s = math.sqrt(trace + 1.0) * 2
        q = ((m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s, 0.25 * s)
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2
        q = (0.25 * s, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s)
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2
        q = ((m01 + m10) / s, 0.25 * s, (m12 + m21) / s, (m02 - m20) / s)
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2
        q = ((m02 + m20) / s, (m12 + m21) / s, 0.25 * s, (m10 - m01) / s)
    return qnormalized(q)


# -- poses -------------------------------------------------------------------------------------


def pose_from7(t):
    """(x, y, z, qx, qy, qz, qw) from Fission180XR as a pose; None stays None."""
    if t is None:
        return None
    return ((float(t[0]), float(t[1]), float(t[2])), (float(t[3]), float(t[4]), float(t[5]), float(t[6])))


def pose_apply(p, v):
    """A point given in the pose's own frame, in the frame the pose is given in."""
    return add(p[0], qrot(p[1], v))


def pose_mul(a, b):
    """b given in a's frame, as a pose in a's parent frame."""
    return (pose_apply(a, b[0]), qnormalized(qmul(a[1], b[1])))


def pose_inverse(p):
    inv = qconj(p[1])
    return (qrot(inv, mul(p[0], -1.0)), inv)


# -- rays --------------------------------------------------------------------------------------


def ray_plane(origin, direction, point, normal):
    """How far along the ray (in direction's units) it meets the plane; None when parallel or
    behind the ray's start."""
    denom = dot(direction, normal)
    if abs(denom) < 1e-12:
        return None
    t = dot(sub(point, origin), normal) / denom
    return t if t >= 0.0 else None


def ray_quad(origin, direction, pose, width, height):
    """Where a ray meets a flat rectangle (a panel): the rectangle is centred on pose, lies in
    its local XY plane (x right, y up) and faces +Z. Returns (distance, u, v), u and v from 0 to
    1 starting at the top-left corner, or None when the ray misses it."""
    normal = qrot(pose[1], (0.0, 0.0, 1.0))
    t = ray_plane(origin, direction, pose[0], normal)
    if t is None:
        return None
    hit = add(origin, mul(direction, t))
    local = qrot(qconj(pose[1]), sub(hit, pose[0]))
    u = local[0] / width + 0.5
    v = 0.5 - local[1] / height
    if 0.0 <= u <= 1.0 and 0.0 <= v <= 1.0:
        return (t, u, v)
    return None


def billboard(position, head_position):
    """A turn for something at position that faces the head (+Z towards it) and stays level
    (no roll: its x axis stays horizontal)."""
    z = normalized(sub(head_position, position))
    if length(z) < 1e-9:
        return (0.0, 0.0, 0.0, 1.0)
    x = cross((0.0, 1.0, 0.0), z)
    if length(x) < 1e-6:  # looking straight up or down at it
        x = (1.0, 0.0, 0.0)
    x = normalized(x)
    y = cross(z, x)
    return from_axes(x, y, z)


# -- the world ---------------------------------------------------------------------------------


def _upright(v):
    """Design axes to room axes: CAD's +Z (up) becomes the room's +Y, CAD's +Y goes away (-Z)."""
    return (v[0], v[2], -v[1])


def _down(v):
    """Room axes back to design axes (the inverse of _upright)."""
    return (v[0], -v[2], v[1])


class World:
    """Where the design is in the room. position: where the design's middle (centre_mm) is, in
    room metres; orientation: its turn; scale: 1.0 is true size."""

    def __init__(self):
        self.position = (0.0, 0.0, 0.0)
        self.orientation = (0.0, 0.0, 0.0, 1.0)
        self.scale = 1.0
        self.centre_mm = (0.0, 0.0, 0.0)

    def _m(self):
        return self.scale * 0.001  # room metres per design millimetre

    def to_room(self, p_mm):
        local = mul(_upright(sub(p_mm, self.centre_mm)), self._m())
        return add(self.position, qrot(self.orientation, local))

    def to_design(self, p_room):
        local = qrot(qconj(self.orientation), sub(p_room, self.position))
        return add(self.centre_mm, mul(_down(local), 1.0 / self._m()))

    def dir_to_design(self, d_room):
        return normalized(_down(qrot(qconj(self.orientation), d_room)))

    def dir_to_room(self, d_mm):
        return normalized(qrot(self.orientation, _upright(d_mm)))

    def mm_per_m(self):
        """Millimetres of the design in one metre of the room, at this scale."""
        return 1000.0 / self.scale

    def copy(self):
        w = World()
        w.position, w.orientation, w.scale, w.centre_mm = self.position, self.orientation, self.scale, self.centre_mm
        return w

    def state(self):
        """(position, orientation, scale, centre_mm): equal states, the same place."""
        return (tuple(self.position), tuple(self.orientation), float(self.scale), tuple(self.centre_mm))

    def take(self, other):
        """Exactly where `other` is."""
        self.position, self.orientation = other.position, other.orientation
        self.scale, self.centre_mm = other.scale, other.centre_mm


# -- weight (see the module's text) ------------------------------------------------------------
SETTLED_M = 1e-5  # metres of the room: closer than this is there (a hundredth of a millimetre)
SETTLED_RAD = 1e-5  # radians: a turn this small is there (a hundredth of a millimetre a metre out)
SETTLED_SCALE = 1e-6  # a scale this close (a millionth) is there


def follow_part(dt, weight):
    """The part (0..1) of what is left of the way that a thing with this weight (seconds)
    closes in dt seconds: 1 - exp(-dt / weight). No weight: all of it; no time: nothing."""
    if weight <= 0.0:
        return 1.0
    if dt <= 0.0:
        return 0.0
    return 1.0 - math.exp(-dt / weight)


def follow_direction(direction, target, part):
    """`direction` (a unit vector) turned the `part` (0..1) of the way to `target` along the
    shortest way; exactly the target (made unit) once what is left is too small to see."""
    target = normalized(target)
    gap = math.acos(max(-1.0, min(1.0, dot(direction, target))))
    if part >= 1.0 or gap * (1.0 - part) < SETTLED_RAD:
        return target
    if part <= 0.0:
        return direction
    axis = cross(direction, target)
    if length(axis) < 1e-9:  # (half a turn apart: any axis square to it)
        axis = cross(direction, (1.0, 0.0, 0.0))
        if length(axis) < 1e-6:
            axis = cross(direction, (0.0, 1.0, 0.0))
    return normalized(qrot(axis_angle(axis, gap * part), direction))


class WeightedDirection:
    """A direction that follows another with weight (the laser's: Luca, "the pointer should
    have weight to it. Slightly lag behind where the controller is actually pointing").
    update(target, dt, weight) -> the direction now (unit). It starts exactly at the first
    target, and again after a None (nothing to follow: the laser was gone)."""

    def __init__(self):
        self.direction = None

    def update(self, target, dt, weight):
        if target is None:
            self.direction = None
        elif self.direction is None:
            self.direction = normalized(target)
        else:
            self.direction = follow_direction(self.direction, target, follow_part(dt, weight))
        return self.direction


# -- the steady laser: a weight that falls as the hand speeds up -------------------------------
# Luca on the Quest (2026-12-21): "sketching is a bit twitchy ... any slight movement of the
# pointer makes it twitch around". A fixed weight lets a still hand's tremor through (cut only
# 5 to 7 times) and a heavier one would drag behind every real move. SteadyDirection is the One
# Euro filter (Casiez, Roussel and Vogel, CHI 2012) on a direction: its weight is `weight`
# (seconds) while the hand is still and falls as the hand turns faster, so a still hand's
# tremor is cut hard and a quick sweep is followed at once.
STEADY_BETA = 5.0  # how fast the weight falls: its cut-off frequency rises this many Hz per radian a second
STEADY_SPEED_HZ = 1.0  # the cut-off of the hand's own speed as the filter reads it (Hz)


def steady_weight(weight, speed):
    """The weight (seconds) of a SteadyDirection of rest weight `weight` behind a hand turning at
    `speed` (radians a second): the One Euro filter's cut-off, 1 / (2 pi weight) at rest, rises by
    STEADY_BETA Hz per radian a second. No weight: none at any speed."""
    if weight <= 0.0:
        return 0.0
    cutoff = 1.0 / (2.0 * math.pi * weight) + STEADY_BETA * max(float(speed), 0.0)
    return 1.0 / (2.0 * math.pi * cutoff)


class PullHold:
    """The laser while the finger closes the trigger: pulling it turns the controller by up to a
    degree before the press counts, so a click landed beside what was aimed at ("the Heisenberg
    effect of spatial interaction", Bowman et al. 2001; Wolf et al., CHI 2020). From the first
    touch of the trigger (TOUCH) until the press has gone out, the laser stays where it was BACK_S
    earlier. Not longer than HOLD_S (a finger that rests on the trigger does not stop the laser),
    and not while the hand turns more than TURN_DEG (it goes somewhere)."""

    TOUCH = 0.05  # of the trigger's way, past where the finger rests on it
    REST_S = 0.5  # how slowly a finger that stays pulled a little counts as resting there
    CLOSED = 0.55  # vr_input.PRESS: the press counts from here
    BACK_S = 0.03
    HOLD_S = 0.25
    TURN_DEG = 2.0

    def __init__(self):
        self._trail = []  # [(seconds ago, origin, direction)] with the finger off the trigger
        self._held = None  # (origin, direction, the hand's direction then)
        self._since = 0.0
        self._armed = True  # the trigger was let go since the last hold
        self._rest = 0.0  # how far the resting finger holds the trigger

    def update(self, origin, direction, hand, trigger, dt):
        """(origin, direction) of the laser this frame. hand: the unsmoothed aim direction."""
        if origin is None:
            self.__init__()
            return None, None
        dt = max(float(dt), 0.0)
        if trigger < self._rest:
            self._rest = float(trigger)
        elif trigger < self.CLOSED:
            self._rest += (trigger - self._rest) * follow_part(dt, self.REST_S)
        if trigger < self._rest + self.TOUCH:
            self._held, self._armed = None, True
            self._trail = [(ago + dt, o, d) for ago, o, d in self._trail if ago + dt <= 3 * self.BACK_S]
            self._trail.append((0.0, origin, direction))
            return origin, direction
        if self._armed:
            self._armed, self._since = False, 0.0
            older = [(o, d) for ago, o, d in self._trail if ago + dt >= self.BACK_S]
            newest = (self._trail[-1][1:] if self._trail else None)
            found = older[-1] if older else newest
            self._held = found + (hand,) if found is not None else None
            self._trail = []
        if self._held is None:
            return origin, direction
        self._since += dt
        turned = dot(self._held[2], normalized(hand)) < math.cos(math.radians(self.TURN_DEG))
        if self._since > self.HOLD_S or turned:
            self._held = None
            return origin, direction
        held = self._held
        if trigger > self.CLOSED:
            self._held = None  # (the press goes out this frame; then the press itself holds still)
        return held[0], held[1]


class SteadyPoint:
    """The hand's place without its tremor, for the laser's ray: it follows with `weight`
    (seconds), and never lies further than LIMIT metres from the hand, so a moving hand is
    followed at once and the ray still starts at the controller. A tremor of 0.4 mm moved the
    laser's end by 1 mm at arm's length, whatever was done to its direction (2026-12-22)."""

    LIMIT = 0.0015

    def __init__(self):
        self.point = None

    def update(self, target, dt, weight):
        """The place now, or None for None (the next one starts afresh)."""
        if target is None:
            self.point = None
            return None
        target = tuple(float(c) for c in target)
        if self.point is None or weight <= 0.0:
            self.point = target
            return target
        now = add(self.point, mul(sub(target, self.point), follow_part(dt, weight)))
        off = sub(now, target)
        far = length(off)
        if far > self.LIMIT:
            now = add(target, mul(off, self.LIMIT / far))
        self.point = now
        return now


class SteadyDirection:
    """A direction that follows another with a weight that falls as the other turns faster (the
    One Euro filter, see steady_weight): update(target, dt, weight) -> the direction now (unit),
    weight being the rest weight (seconds; 0: exactly the target). It starts exactly at the first
    target, and again after a None (nothing to follow: the laser was gone). dt is the frame's
    time (never the wall clock); dt 0 changes nothing. `speed`: the hand's turning speed as the
    filter reads it (radians a second, smoothed at STEADY_SPEED_HZ)."""

    def __init__(self):
        self.direction = None
        self.speed = 0.0
        self._aim = None  # the last target (unit)
        self._turn = (0.0, 0.0, 0.0)  # its smoothed change a second (a vector square to it)

    def update(self, target, dt, weight):
        if target is None:
            self.direction = self._aim = None
            self._turn, self.speed = (0.0, 0.0, 0.0), 0.0
            return None
        aim = normalized(target)
        if self.direction is None or weight <= 0.0:
            self.direction = self._aim = aim
            self._turn, self.speed = (0.0, 0.0, 0.0), 0.0
            return self.direction
        if dt <= 0.0:
            return self.direction
        turn = mul(sub(aim, self._aim), 1.0 / dt)
        part = follow_part(dt, 1.0 / (2.0 * math.pi * STEADY_SPEED_HZ))
        self._turn = add(self._turn, mul(sub(turn, self._turn), part))
        self._aim = aim
        self.speed = length(self._turn)
        self.direction = follow_direction(self.direction, target, follow_part(dt, steady_weight(weight, self.speed)))
        return self.direction


def follow_world(shown, target, pivot, part):
    """Moves the World `shown` the `part` (0..1) of the way to the World `target` (the same
    design) about the room point `pivot` (where the hands hold it): the turn and the zoom
    between them happen round the pivot (a turn of the hand swings the world round the hand, a
    two-handed zoom grows it about the point between the hands), the rest is a straight move.
    Exactly the target once what is left is too small to see. True when it is the target."""
    if part >= 1.0 or shown.centre_mm != target.centre_mm:
        shown.take(target)
        return True
    if part > 0.0:
        zoom = target.scale / shown.scale
        turn = qnormalized(qmul(target.orientation, qconj(shown.orientation)))
        # target = shown taken by the map x -> zoom * turn(x - shown.position) + target.position;
        # about the pivot that is a turn and a zoom round it plus `drift` (where the pivot goes)
        drift = sub(add(target.position, mul(qrot(turn, sub(pivot, shown.position)), zoom)), pivot)
        turn_part = slerp((0.0, 0.0, 0.0, 1.0), turn, part)
        zoom_part = zoom**part
        shown.position = add(add(pivot, mul(qrot(turn_part, sub(shown.position, pivot)), zoom_part)), mul(drift, part))
        shown.orientation = qnormalized(qmul(turn_part, shown.orientation))
        shown.scale = shown.scale * zoom_part
    if (length(sub(shown.position, target.position)) < SETTLED_M
            and qangle(shown.orientation, target.orientation) < SETTLED_RAD
            and abs(shown.scale / target.scale - 1.0) < SETTLED_SCALE):
        shown.take(target)
        return True
    return False


class WorldGrab:
    """Moving the world with the hands (the grips; with hand tracking, the pinch).

    - one hand holding: the world moves and turns with that hand, as if glued to it;
    - two hands holding: pulling them apart or together zooms the world about the point between
      them, and turning the line between them turns it;
    - near true size the zoom snaps to exactly 1:1 (the whole point is judging real size);
    - when a hand starts or stops holding, the current pose becomes the new start, so the world
      never jumps.
    update(hands, dt): hands = [(holding, pose) for the left hand, the same for the right]; a pose
    may be None for a hand that is not seen (it then does not hold); dt: the seconds since the
    update before (the VR frame's time).

    With weight (seconds, the VR setting Smoothing: vr_settings_core.smoothing_weights) the hands
    move the TARGET (where the world should be) and `world`, the world as seen (and picked), follows
    it with that weight about the hands (follow_world): it lags behind and settles exactly at the
    target, also after the hands let go. What you see near true size clicks into exactly 1:1 as
    well (`snapped`: the update it did, for a buzz). Weight 0: the world is the target, every
    update. Something else may move the world between updates (the right stick's zoom_about): the
    target is moved the same way, so the world settles on from there and a grab carries on from
    there."""

    MIN_SCALE = 0.02
    MAX_SCALE = 50.0
    SNAP_BAND = 0.06  # within 6 % of true size: exactly 1:1

    def __init__(self, world, weight=0.0):
        self.world = world  # as seen
        self.target = world.copy()  # where the hands put it
        self.weight = float(weight)
        self.snapped = False  # True only on the update the world (as seen) snapped to exactly 1:1 (a buzz)
        self._count = 0
        self._held = (False, False)
        self._start = None
        self._offset_rot = (0.0, 0.0, 0.0, 1.0)
        self._offset_pos = (0.0, 0.0, 0.0)
        self._start_distance = 0.0
        self._start_dir = (1.0, 0.0, 0.0)
        self._start_middle = (0.0, 0.0, 0.0)
        self._pivot = world.position  # where the hands hold it (the last place they did)
        self._left = world.state()  # the world as the last update left it

    @staticmethod
    def snap(scale):
        return 1.0 if abs(scale - 1.0) < WorldGrab.SNAP_BAND else scale

    def holding(self):
        return self._count

    def settled(self):
        """The world (as seen) is exactly where the hands put it."""
        return self.world.state() == self.target.state()

    def update(self, hands, dt=0.0):
        self.snapped = False
        self._moved_by_others()
        held = tuple(bool(h[0]) and h[1] is not None for h in hands)
        count = int(held[0]) + int(held[1])
        if count != self._count or held != self._held:
            self._begin(hands, held, count)
        t = self.target
        if count == 1:
            pose = hands[0][1] if held[0] else hands[1][1]
            t.orientation = qnormalized(qmul(pose[1], self._offset_rot))
            t.position = add(pose[0], qrot(pose[1], self._offset_pos))
            self._pivot = pose[0]
        elif count == 2:
            a, b = hands[0][1][0], hands[1][1][0]
            distance = length(sub(b, a))
            start_scale = self._start.scale
            scale = start_scale * distance / self._start_distance if self._start_distance > 1e-4 else start_scale
            scale = self.snap(min(max(scale, self.MIN_SCALE), self.MAX_SCALE))
            turn = between(self._start_dir, sub(b, a))
            middle = mul(add(a, b), 0.5)
            t.scale = scale
            t.orientation = qnormalized(qmul(turn, self._start.orientation))
            t.position, self._pivot = self._between(middle, turn, scale / start_scale)
        self._limit(t)
        w = self.world
        before = w.scale
        follow_world(w, t, self._pivot, follow_part(dt, self.weight))
        if t.scale == 1.0 and w.scale != 1.0 and abs(w.scale - 1.0) < self.SNAP_BAND:
            zoom_about(w, self._pivot, 1.0 / w.scale)  # (what you see clicks into true size too)
        self.snapped = w.scale == 1.0 and before != 1.0
        self._left = w.state()

    def _between(self, middle, turn, zoom):
        """(where the world is, the point it turned and grew about) with both hands holding it: `middle`,
        the point between them now; the turn and the zoom since they took hold."""
        return add(middle, qrot(turn, mul(sub(self._start.position, self._start_middle), zoom))), middle

    def _limit(self, target):
        """(vr_home_core.ScreenGrab: a big screen is never carried out of sight; the world goes anywhere.)"""

    def _moved_by_others(self):
        """The world was moved since the last update by something else (the right stick's zoom):
        the target is moved the same way, and a grab starts again from there."""
        w, left = self.world, self._left
        if w.state() == left:
            return
        position, orientation, scale, centre = left
        if left == self.target.state() or w.centre_mm != centre:
            self.target = w.copy()  # (it was where the hands put it: it is now here)
        else:
            t = self.target
            turn = qnormalized(qmul(w.orientation, qconj(orientation)))
            zoom = w.scale / scale
            t.position = add(w.position, mul(qrot(turn, sub(t.position, position)), zoom))
            t.orientation = qnormalized(qmul(turn, t.orientation))
            t.scale = t.scale * zoom
        self._count = -1  # (a hand holding takes hold again, of the target as it is now)

    def _begin(self, hands, held, count):
        self._count = count
        self._held = held
        t = self.target
        self._start = t.copy()
        if count == 1:
            pose = hands[0][1] if held[0] else hands[1][1]
            inv = qconj(pose[1])
            self._offset_rot = qnormalized(qmul(inv, t.orientation))
            self._offset_pos = qrot(inv, sub(t.position, pose[0]))
        elif count == 2:
            a, b = hands[0][1][0], hands[1][1][0]
            self._start_distance = length(sub(b, a))
            self._start_dir = sub(b, a)
            self._start_middle = mul(add(a, b), 0.5)


def zoom_about(world, room_point, factor):
    """Zooms the world by factor (the right thumbstick) so the design point now at room_point
    stays there; snaps to 1:1 and keeps within WorldGrab's limits."""
    design_point = world.to_design(room_point)
    scale = WorldGrab.snap(min(max(world.scale * factor, WorldGrab.MIN_SCALE), WorldGrab.MAX_SCALE))
    world.scale = scale
    world.position = add(world.position, sub(room_point, world.to_room(design_point)))


def place_in_front(world, head_pose, size_mm):
    """At the start and on reset: true size, the design's middle about 35 cm + half its size in
    front of the eyes and a little lower, facing you (turned with the head's heading only,
    never tilted)."""
    fwd = forward(head_pose[1])
    fwd = (fwd[0], 0.0, fwd[2])
    if length(fwd) < 1e-3:
        fwd = (0.0, 0.0, -1.0)
    fwd = normalized(fwd)
    distance = 0.35 + 0.0005 * min(max(float(size_mm), 0.0), 1500.0)
    world.scale = 1.0
    world.position = add(add(head_pose[0], mul(fwd, distance)), (0.0, -0.15, 0.0))
    world.orientation = axis_angle((0.0, 1.0, 0.0), math.atan2(-fwd[0], -fwd[2]))


FIT_SIZE_M = 0.45  # what Fit makes the design's longest side in the room


def fit_in_front(world, head_pose, size_mm):
    """Fit in VR: as place_in_front (the design's middle in front of you, facing you), but as big
    as suits looking at it: its longest side FIT_SIZE_M, whatever its true size; true size when
    that is about it (WorldGrab.snap)."""
    size_mm = max(float(size_mm), 1e-6)
    place_in_front(world, head_pose, 1000.0 * FIT_SIZE_M)
    scale = 1000.0 * FIT_SIZE_M / size_mm
    world.scale = WorldGrab.snap(min(max(scale, WorldGrab.MIN_SCALE), WorldGrab.MAX_SCALE))


def floor_height(floor, head_pose):
    """The floor's height in the room: 0 when the headset knows it ("headset"), else a guess
    1.5 m under the head (info()["floor"] == "guess")."""
    if floor == "guess" and head_pose is not None:
        return head_pose[0][1] - 1.5
    return 0.0
