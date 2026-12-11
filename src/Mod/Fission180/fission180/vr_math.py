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


class WorldGrab:
    """Moving the world with the hands (the grips; with hand tracking, the pinch).

    - one hand holding: the world moves and turns with that hand, as if glued to it;
    - two hands holding: pulling them apart or together zooms the world about the point between
      them, and turning the line between them turns it;
    - near true size the zoom snaps to exactly 1:1 (the whole point is judging real size);
    - when a hand starts or stops holding, the current pose becomes the new start, so the world
      never jumps.
    update(hands): hands = [(holding, pose) for the left hand, the same for the right]; a pose
    may be None for a hand that is not seen (it then does not hold)."""

    MIN_SCALE = 0.02
    MAX_SCALE = 50.0
    SNAP_BAND = 0.06  # within 6 % of true size: exactly 1:1

    def __init__(self, world):
        self.world = world
        self.snapped = False  # True only on the update that snapped to exactly 1:1 (a buzz)
        self._count = 0
        self._held = (False, False)
        self._start = None
        self._offset_rot = (0.0, 0.0, 0.0, 1.0)
        self._offset_pos = (0.0, 0.0, 0.0)
        self._start_distance = 0.0
        self._start_dir = (1.0, 0.0, 0.0)
        self._start_middle = (0.0, 0.0, 0.0)

    @staticmethod
    def snap(scale):
        return 1.0 if abs(scale - 1.0) < WorldGrab.SNAP_BAND else scale

    def holding(self):
        return self._count

    def update(self, hands):
        self.snapped = False
        held = tuple(bool(h[0]) and h[1] is not None for h in hands)
        count = int(held[0]) + int(held[1])
        if count != self._count or held != self._held:
            self._begin(hands, held, count)
        w = self.world
        if count == 1:
            pose = hands[0][1] if held[0] else hands[1][1]
            w.orientation = qnormalized(qmul(pose[1], self._offset_rot))
            w.position = add(pose[0], qrot(pose[1], self._offset_pos))
        elif count == 2:
            a, b = hands[0][1][0], hands[1][1][0]
            distance = length(sub(b, a))
            start_scale = self._start.scale
            scale = start_scale * distance / self._start_distance if self._start_distance > 1e-4 else start_scale
            before = w.scale
            scale = self.snap(min(max(scale, self.MIN_SCALE), self.MAX_SCALE))
            turn = between(self._start_dir, sub(b, a))
            middle = mul(add(a, b), 0.5)
            w.scale = scale
            w.orientation = qnormalized(qmul(turn, self._start.orientation))
            w.position = add(middle, qrot(turn, mul(sub(self._start.position, self._start_middle), scale / start_scale)))
            self.snapped = scale == 1.0 and before != 1.0

    def _begin(self, hands, held, count):
        self._count = count
        self._held = held
        self._start = self.world.copy()
        if count == 1:
            pose = hands[0][1] if held[0] else hands[1][1]
            inv = qconj(pose[1])
            self._offset_rot = qnormalized(qmul(inv, self.world.orientation))
            self._offset_pos = qrot(inv, sub(self.world.position, pose[0]))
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


def floor_height(floor, head_pose):
    """The floor's height in the room: 0 when the headset knows it ("headset"), else a guess
    1.5 m under the head (info()["floor"] == "guess")."""
    if floor == "guess" and head_pose is not None:
        return head_pose[0][1] - 1.5
    return 0.0
