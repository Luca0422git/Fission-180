# SPDX-License-Identifier: LGPL-2.1-or-later
"""The maths of moving an assembly by hand (pure Python: no FreeCAD, no Qt; unit tested in
Fission180Tests/unit/test_motion_core.py). joints_drag.py, joints.py and joints_ui.py turn these
into placements. Spec: docs/fission180/parity/joints.md ("Dragging components", "Motion Link",
"Contact Sets", "Motion Study").

Component Drag (Fusion: press on a component and drag it in the canvas): the mouse gives a
ray (from the eye through the pointer) and the drag holds the point of the component that
was pressed (the grab point). Each joint turns that ray into the joint's own motion:

- a revolute joint turns the component about its axis by the angle the pointer went round
  the axis, seen in the plane of the turn (a dial); when that plane is seen edge-on, the
  grab point goes to the place on its circle nearest the pointer's ray;
- a slider slides it to the point of its line nearest the pointer's ray;
- a cylindrical / pin-slot joint does both (slide first, then the turn);
- a planar joint slides it in its plane under the pointer;
- a ball joint turns it about the ball's centre so the grab point sits under the pointer;
- a free component (no joint) moves in the plane facing the viewer through the grab point.

Vectors are (x, y, z) tuples; rotations 3x3 tuples of rows (see joints_core).
"""

import math

from . import joints_core as core
from .i18n import tr

EDGE_ON = 0.2  # |ray . axis| below this: the plane of a turn is seen nearly edge-on
SAMPLES = 720  # the circle is searched every half degree when seen edge-on


# -- small helpers -------------------------------------------------------------------------------
def unwrap(angle, previous):
    """`angle` (degrees) plus the whole turns that bring it nearest `previous`: a drag that
    goes on round the axis keeps counting (270, 360, 450...)."""
    if previous is None:
        return float(angle)
    turns = round((previous - angle) / 360.0)
    return float(angle + 360.0 * turns)


def ray_plane(ray_o, ray_d, point, normal):
    """Where the ray meets the plane through `point` with `normal`, or None (parallel)."""
    denom = core.dot(ray_d, normal)
    if abs(denom) < 1e-12:
        return None
    t = core.dot(core.vsub(point, ray_o), normal) / denom
    return core.vadd(ray_o, core.vscale(ray_d, t))


def distance_to_ray(p, ray_o, ray_d):
    """Distance from a point to the (infinite) line of the ray."""
    d = core.unit(ray_d)
    w = core.vsub(p, ray_o)
    return core.norm(core.cross(w, d))


def _basis(axis, radial):
    """Unit e1 along `radial` (already across `axis`) and e2 = axis x e1."""
    e1 = core.unit(radial)
    e2 = core.cross(core.unit(axis), e1)
    return e1, e2


# -- the drag of each joint type -------------------------------------------------------------------
def turn_from_ray(center, axis, grab, ray_o, ray_d, previous=0.0):
    """Degrees to turn the component about the line (center, axis) so the grab point follows
    the pointer's ray, counted from where the grab point was (0 = the press), unwrapped near
    `previous` (the angle of the last mouse move). None when the grab point lies on the axis
    (nothing to turn by)."""
    a = core.unit(axis)
    rel = core.vsub(grab, center)
    h = core.dot(rel, a)
    radial = core.vsub(rel, core.vscale(a, h))
    if core.norm(radial) < 1e-9:
        return None
    hub = core.vadd(center, core.vscale(a, h))  # the centre of the grab point's circle
    e1, e2 = _basis(a, radial)
    d = core.unit(ray_d)
    if abs(core.dot(d, a)) >= EDGE_ON:
        q = ray_plane(ray_o, d, hub, a)
        if q is None:
            return previous
        v = core.vsub(q, hub)
        if core.norm(v) < 1e-12:
            return previous
        angle = math.degrees(math.atan2(core.dot(v, e2), core.dot(v, e1)))
        return unwrap(angle, previous)
    # seen edge-on: the point of the circle nearest the ray (of the two that line up with
    # the pointer, the one nearer the last angle)
    radius = core.norm(radial)

    def point_at(deg):
        t = math.radians(deg)
        return core.vadd(
            hub,
            core.vadd(core.vscale(e1, radius * math.cos(t)), core.vscale(e2, radius * math.sin(t))),
        )

    best = []
    for i in range(SAMPLES):
        deg = -180.0 + 360.0 * i / SAMPLES
        best.append((distance_to_ray(point_at(deg), ray_o, d), deg))
    lowest = min(b[0] for b in best)
    slack = max(1e-6, 0.02 * radius)
    # the dips of the distance round the circle (each a place lining up with the pointer)
    count = len(best)
    near = [
        deg
        for i, (dist, deg) in enumerate(best)
        if dist <= lowest + slack and dist <= best[i - 1][0] and dist <= best[(i + 1) % count][0]
    ] or [min(best)[1]]
    prev = previous if previous is not None else 0.0
    chosen = min(near, key=lambda deg: abs(unwrap(deg, prev) - prev))
    # refine around the chosen sample (golden section on the distance)
    lo, hi = chosen - 0.5, chosen + 0.5
    for _ in range(40):
        m1 = lo + (hi - lo) * 0.382
        m2 = lo + (hi - lo) * 0.618
        if distance_to_ray(point_at(m1), ray_o, d) < distance_to_ray(point_at(m2), ray_o, d):
            hi = m2
        else:
            lo = m1
    return unwrap(0.5 * (lo + hi), prev)


def slide_from_ray(grab, axis, ray_o, ray_d):
    """How far (mm, along the unit axis) to slide so the grab point is the point of its line
    nearest the pointer's ray; None when the line is seen end-on (the ray runs along it)."""
    a = core.unit(axis)
    d = core.unit(ray_d)
    w0 = core.vsub(grab, ray_o)
    b = core.dot(a, d)
    denom = 1.0 - b * b
    if denom < 1e-6:
        return None
    return (b * core.dot(d, w0) - core.dot(a, w0)) / denom


def plane_move_from_ray(grab, normal, ray_o, ray_d):
    """The move (a vector in the plane through the grab point) that puts the grab point under
    the pointer; None when the plane is seen edge-on."""
    q = ray_plane(ray_o, core.unit(ray_d), grab, core.unit(normal))
    if q is None:
        return None
    move = core.vsub(q, grab)
    n = core.unit(normal)
    return core.vsub(move, core.vscale(n, core.dot(move, n)))  # exactly in the plane


def free_move_from_ray(grab, view_dir, ray_o, ray_d):
    """A component held by nothing moves in the plane facing the viewer (Fusion)."""
    return plane_move_from_ray(grab, view_dir, ray_o, ray_d)


def ball_turn_from_ray(center, grab, ray_o, ray_d):
    """The smallest rotation (3x3) about the ball's centre that takes the grab point to the
    point of its sphere nearest the pointer's ray; identity when the grab point is the
    centre."""
    r0 = core.vsub(grab, center)
    radius = core.norm(r0)
    if radius < 1e-9:
        return core.IDENTITY
    d = core.unit(ray_d)
    # nearest point of the ray to the centre, then onto the sphere (front hit when it cuts)
    w = core.vsub(center, ray_o)
    t = core.dot(w, d)
    closest = core.vadd(ray_o, core.vscale(d, t))
    off = core.vsub(closest, center)
    gap = core.norm(off)
    if gap < radius:
        back = math.sqrt(max(0.0, radius * radius - gap * gap))
        target = core.vadd(ray_o, core.vscale(d, t - back))
    elif gap > 1e-12:
        target = core.vadd(center, core.vscale(off, radius / gap))
    else:
        return core.IDENTITY
    return rotation_between(r0, core.vsub(target, center))


def rotation_between(a, b):
    """The smallest rotation taking direction a onto direction b."""
    ua, ub = core.unit(a), core.unit(b)
    c = max(-1.0, min(1.0, core.dot(ua, ub)))
    axis = core.cross(ua, ub)
    if core.norm(axis) < 1e-12:
        if c > 0:
            return core.IDENTITY
        pick = core.X if abs(ua[0]) < 0.9 else core.Y
        axis = core.cross(ua, pick)
        return core.rot_axis_angle(axis, 180.0)
    return core.rot_axis_angle(axis, math.degrees(math.acos(c)))


DRAG_KIND = {
    "revolute": "turn",
    "slider": "slide",
    "cylindrical": "turn+slide",
    "pinslot": "turn+slide",
    "planar": "plane",
    "ball": "ball",
    "rigid": None,
}


# -- motion links ----------------------------------------------------------------------------------
class LinkError(ValueError):
    """A motion link Fusion would refuse; the text says what to do."""


def link_ratio(value1, value2, reverse=False):
    """How much joint 2 moves per unit of joint 1 (Fusion: joint 1 moving `value1` moves
    joint 2 by `value2`; Reverse turns the second the other way)."""
    if abs(value1) < 1e-12:
        raise LinkError(tr("The first joint's value cannot be 0: type how far it moves."))
    ratio = float(value2) / float(value1)
    return -ratio if reverse else ratio


def link_note(label1, label2, motion1, motion2, ratio, unit="mm", mm_per_unit=1.0, same=False):
    """What the Motion Link dialog says its values mean, in the design's units (it said
    millimetres in an inch design: the book's Pizza Cutter, "slides 1.27 mm for each turn"
    for the 0.05 in typed). `ratio`: joint 2's motion per unit of joint 1's, as stored
    (millimetres and degrees); `unit` / `mm_per_unit`: the design's length unit."""
    per = float(mm_per_unit) if mm_per_unit else 1.0
    size1 = 1.0 if motion1 == "angle" else per  # one shown unit of each motion, as stored
    size2 = 1.0 if motion2 == "angle" else per
    shown = float(ratio) * size1 / size2
    unit1 = "deg" if motion1 == "angle" else unit
    unit2 = "deg" if motion2 == "angle" else unit
    amount = "%.4g" % shown
    if same and motion1 == "angle":
        return tr(
            "{joint} slides {turn} {unit} for each turn ({amount} {unit} for each degree it turns).",
            joint=label1,
            turn="%.4g" % (shown * 360.0),
            unit=unit2,
            amount=amount,
        )
    if same:
        return tr("{joint} turns {amount} deg for each {unit} it slides.", joint=label1, amount=amount, unit=unit1)
    return tr(
        "{second} moves {amount} {second_unit} for each {first_unit} {first} moves.",
        second=label2,
        amount=amount,
        second_unit=unit2,
        first_unit=unit1,
        first=label1,
    )


def link_offset(ratio, now1, now2):
    """The offset that keeps both joints where they are when the link is made:
    value2 = ratio * value1 + offset."""
    return float(now2) - ratio * float(now1)


def linked_value(value1, ratio, offset):
    return ratio * float(value1) + offset


def unlinked_value(value2, ratio, offset):
    """Joint 1's value for joint 2 at `value2` (a link drives both ways)."""
    if abs(ratio) < 1e-12:
        return None
    return (float(value2) - offset) / ratio


# -- contact: stop where the parts touch -----------------------------------------------------------
def last_free(blocked, steps=14):
    """The largest fraction f in [0, 1] of a move for which blocked(f) is False, given that
    the move's start (0) is free: 1.0 when the whole move is free, else found by halving
    (blocked is a test of the parts' overlap at that fraction)."""
    if not blocked(1.0):
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(steps):
        mid = 0.5 * (lo + hi)
        if blocked(mid):
            hi = mid
        else:
            lo = mid
    return lo


def first_touch(blocked, pieces=1, steps=12, start=0.0, room=None):
    """The largest fraction reached of a move from `start` (free) to 1 that is looked at in
    `pieces` parts, so that nothing thinner than a part is jumped over: 1.0 when none of them
    is blocked, else the place just before the first that is, found by halving. `room()`: how much further
    (as a fraction) it is surely free from the place just looked at."""
    piece = (1.0 - start) / max(1, int(pieces))
    good = float(start)
    while good < 1.0:
        at = good + max(piece, room() if room is not None and good > start else 0.0)
        at = 1.0 if at > 1.0 - 1e-9 else at
        if not blocked(at):
            good = at
            continue
        bad = at
        for _ in range(steps):
            mid = 0.5 * (good + bad)
            if blocked(mid):
                bad = mid
            else:
                good = mid
        break
    return good


def pieces_for(way, thin, most=90):
    """How many parts a move of `way` mm is looked at in past things `thin` mm thick."""
    if way <= 0.0:
        return 1
    return int(min(most, max(1, math.ceil(way / max(0.4 * thin, 1e-3)))))


def boxes_meet(a, b, tol=0.0):
    """Two boxes (xmin, ymin, zmin, xmax, ymax, zmax) overlap or touch (within tol)."""
    return all(a[i] <= b[i + 3] + tol and b[i] <= a[i + 3] + tol for i in range(3))


# -- motion study ----------------------------------------------------------------------------------
STUDY_STEPS = 100  # Fusion's motion study counts steps 0 to 100
STUDY_MODES = ("once", "loop", "pingpong")
STUDY_MODE_LABELS = {"once": tr("Play Once"), "loop": tr("Loop", about="play it over and over"), "pingpong": tr("Ping-Pong", about="play it forth and back")}
STEPS_PER_SECOND = 25.0  # at speed 1


def study_value(keys, step):
    """A joint's value at `step` from its key points [(step, value)]: straight lines between
    the points, flat before the first and after the last; None without points."""
    points = sorted((float(s), float(v)) for s, v in keys or [])
    if not points:
        return None
    if step <= points[0][0]:
        return points[0][1]
    for (s0, v0), (s1, v1) in zip(points, points[1:]):
        if s0 <= step <= s1:
            if s1 - s0 < 1e-12:
                return v1
            return v0 + (v1 - v0) * (step - s0) / (s1 - s0)
    return points[-1][1]


def study_step(seconds, steps=STUDY_STEPS, speed=1.0, mode="once"):
    """(step, done) of a playing study after `seconds`: Play Once runs 0..steps and stops,
    Loop starts again at 0, Ping-Pong goes back and forth."""
    steps = max(1, int(steps))
    travelled = max(0.0, seconds) * STEPS_PER_SECOND * max(0.05, float(speed))
    if mode == "loop":
        return travelled % steps, False
    if mode == "pingpong":
        phase = travelled % (2 * steps)
        return (phase if phase <= steps else 2 * steps - phase), False
    if travelled >= steps:
        return float(steps), True
    return travelled, False


def video_steps(fps, speed=1.0, steps=STUDY_STEPS):
    """The study's step at each frame of a video of one Play Once at `speed` (Fusion renders
    a motion study into a video): frame i at i / fps seconds, the last frame on the end."""
    fps = max(1, int(fps))
    steps = max(1, int(steps))
    rate = STEPS_PER_SECOND * max(0.05, float(speed))
    count = int(math.ceil(steps / rate * fps)) + 1
    return [min(float(steps), i * rate / fps) for i in range(count)]


def set_key(keys, step, value):
    """Key points with the one at `step` set to `value` (added or replaced), sorted."""
    out = [(float(s), float(v)) for s, v in keys or [] if abs(float(s) - float(step)) > 1e-9]
    out.append((float(step), float(value)))
    return sorted(out)


def drop_key(keys, step):
    return [(float(s), float(v)) for s, v in keys or [] if abs(float(s) - float(step)) > 1e-9]


# -- a closed loop: step by step, so it stops at its reach -----------------------------------------
def walk(try_at, cap=1.0, tiny=1e-3, most=2000):
    """Go from 0 towards 1 in steps try_at(f) accepts; returns the last fraction reached.

    try_at(f) puts everything at the fraction f of the move, starting from the last one it
    accepted, and answers 0 when it does not hold there (the caller puts the parts back),
    else how many times longer the next step may be. Steps are at most `cap`, halved when one
    is refused (too large, or past what the loop can reach). A refused place is asked once more from
    close by before it counts as the end: a solver can fail there only because the step was
    long. Ends within `tiny` of the last place that can be reached."""
    at, step, wall = 0.0, float(cap), None
    for _ in range(most):
        if at >= 1.0:
            break
        goal = min(at + step, 1.0)
        if goal > 1.0 - 1e-12:
            goal = 1.0
        if wall is not None and goal > at:
            goal = min(goal, wall if wall - at <= tiny else 0.5 * (at + wall))
        longer = try_at(goal)
        if longer:
            step = min((goal - at) * min(max(float(longer), 0.5), 4.0), cap)
            at = goal
            if wall is not None and at >= wall:
                wall = None
        else:
            if goal - at <= tiny * (1.0 + 1e-9):
                break
            wall = goal
            step = 0.5 * (goal - at)
    return at


# -- a joint whose own two motions are tied (Fusion's Link with Same Joint: a screw) --------------
def tied_values(ratio, offset, first=None, second=None, lead="first"):
    """The two motions of one joint tied by following = ratio x leading + offset: given the
    leading motion's value (`first`), the following one's (`second`) or both (then `lead`
    says which one counts), both values. (None, None) when neither is given; a zero ratio
    cannot be read backwards, the leading value then stays as given."""
    if first is None and second is None:
        return None, None
    if second is None or (first is not None and lead == "first"):
        return float(first), linked_value(first, ratio, offset)
    back = unlinked_value(second, ratio, offset)
    return (float(first) if back is None and first is not None else back), float(second)


# -- the Motion Study graph (joint value over the steps) -------------------------------------------
def graph_x(step, width, margin, steps=STUDY_STEPS):
    """The pixel x of a step on a graph `width` wide with `margin` on both sides."""
    span = max(1.0, float(width) - 2.0 * margin)
    return margin + span * min(max(float(step), 0.0), float(steps)) / float(steps)


def graph_step(x, width, margin, steps=STUDY_STEPS):
    """The (whole) step a click at pixel x means."""
    span = max(1.0, float(width) - 2.0 * margin)
    return int(round(min(max((float(x) - margin) / span, 0.0), 1.0) * steps))


def graph_range(keys):
    """(lowest, highest) value of a joint's key points; a flat line gets room around it."""
    values = [float(v) for _s, v in keys] or [0.0]
    low, high = min(values), max(values)
    if high - low < 1e-9:
        pad = max(1.0, abs(low) * 0.1)
        return low - pad, high + pad
    return low, high


def graph_y(value, low, high, height, margin):
    """The pixel y of a value (higher values are higher up) between `low` and `high`."""
    span = max(1.0, float(height) - 2.0 * margin)
    if high - low < 1e-12:
        return margin + span / 2.0
    return margin + span * (1.0 - (float(value) - low) / (high - low))


def graph_line(keys, width, height, margin, steps=STUDY_STEPS, span=None):
    """The pixel points of a joint's line over all steps: flat before its first and after
    its last key point, straight between them (what study_value gives). `span`: the lowest
    and highest value drawn (graph_range's by default)."""
    ordered = sorted((float(a), float(b)) for a, b in keys)
    if not ordered:
        return []
    low, high = span or graph_range(ordered)
    points = []
    if ordered[0][0] > 0:
        points.append((0.0, ordered[0][1]))
    points.extend(ordered)
    if ordered[-1][0] < steps:
        points.append((float(steps), ordered[-1][1]))
    return [
        (graph_x(a, width, margin, steps), graph_y(b, low, high, height, margin)) for a, b in points
    ]


def graph_value(y, low, high, height, margin):
    """The value at pixel y (graph_y the other way round), rounded to what a pixel can tell:
    a drag gives 45, not 44.8717."""
    span = max(1.0, float(height) - 2.0 * margin)
    value = low + (high - low) * (1.0 - (float(y) - margin) / span)
    pixel = abs(high - low) / span
    if pixel <= 0.0:
        return value
    digit = 10.0 ** math.floor(math.log10(pixel))
    grain = next(k * digit for k in (1.0, 2.0, 5.0, 10.0) if k * digit >= pixel * (1.0 - 1e-9))
    return round(round(value / grain) * grain, 9)


def graph_point(lanes, x, y, width, height, margin, near=7.0):
    """The key point under pixel (x, y): (index in `lanes`, its step), or None."""
    best = None
    for index, keys in enumerate(lanes):
        low, high = graph_range(keys)
        for step, value in keys:
            dx = graph_x(step, width, margin) - float(x)
            dy = graph_y(value, low, high, height, margin) - float(y)
            d = math.hypot(dx, dy)
            if d <= near and (best is None or d < best[0]):
                best = (d, index, float(step))
    return None if best is None else best[1:]


def move_key(keys, step, to_step, value, steps=STUDY_STEPS):
    """Key points with the one at `step` moved to (to_step, value): it stays between its
    neighbours (a whole step away from each) and on the graph. Returns (keys, its step)."""
    others = drop_key(keys, step)
    low = max([s for s, _v in others if s < step] or [-1.0]) + 1.0
    high = min([s for s, _v in others if s > step] or [steps + 1.0]) - 1.0
    there = float(min(max(round(float(to_step)), low), high)) if low <= high else float(step)
    return set_key(others, there, value), there


def graph_lane(lanes, step, y, height, margin):
    """Which joint's line a click at pixel y on `step` means: the index in `lanes` (each a
    list of key points) of the line nearest the click there, or None when there is none."""
    best = None
    for index, keys in enumerate(lanes):
        value = study_value(keys, step)
        if value is None:
            continue
        low, high = graph_range(keys)
        d = abs(graph_y(value, low, high, height, margin) - float(y))
        if best is None or d < best[0]:
            best = (d, index)
    return best[1] if best is not None else None
