# SPDX-License-Identifier: LGPL-2.1-or-later
"""The maths of the VR pointer (fission180/vr_pointer.py; the VR port's design, section 6.3).

In VR the right controller's laser is the mouse. Fission's tools take a mouse position in the
3D view and turn it into a ray with the view's camera. So for each pointer event the 3D view's
camera is briefly swapped for a POINTER CAMERA whose ray through the event's pixel is exactly
the laser (in the design's millimetres), and the event goes to that pixel. Every tool then gets
the laser's ray without knowing VR exists. This module works that camera out; it is pure Python
(no Qt, FreeCAD or Coin) and unit tested (Fission180Tests/unit/test_vr_pointer_core.py).

Words used here:
- a WIDGET pixel is Qt's (x right, y down, in the 3D view's widget);
- a COIN pixel is what Coin and FreeCAD use: Quarter turns widget (x, y) into (x, h - y - 1),
  times the screen's device pixel ratio (whole pixels);
- a pixel's ray: the camera's view volume at (px / W, py / H), stretched by the view's aspect
  as FreeCAD does (View3DInventorViewer::getNormalizedPosition); Coin's own pick does the same
  (checked in the real program by the vr_pointer scenario).

How big a pixel is: FreeCAD picks lines and points within its pick radius (pixels), so the
pointer camera is made so that radius covers pick_mm where the laser hits (a perspective
camera: the right field of view at that distance; an orthographic one: the right height).
Drag handles and their grab zones are measured in pixels too, so they follow the same scale.

The VIRTUAL MOUSE: the pixel the events carry moves the way the laser moves (as seen by the
last pointer camera), because tools tell a click from a drag by how many pixels the mouse moved
between press and release. With no button down it jumps back to the middle when it has drifted
far; with a button down it stays in the view. While a button is down and the laser has not
moved more than SLOP_PX since the press, nothing moves at all: a shaking hand still clicks
exactly where it pressed. A trigger pulled with the whole hand jerks the controller a degree or
two (Luca, 2026-12-12: "it takes two clicks to select a face": the jerk turned the click into a
selection window that found nothing), far more than SLOP_PX: for the first CLICK_S of a press the
laser may turn CLICK_DEG (and its start move CLICK_PICKS pick reaches) and it is still a click
(click_still). Not when the press grabbed a drag handle (an arrow, a disc): that is a drag from
the start, and a slow, precise one must move the handle at once.

DOUBLE CLICKS: Qt makes a double click out of two quick presses of a real mouse only; the
pointer's events are sent by code, so DoubleClick tells them: the same button pressed again within
Qt's double-click time and within DOUBLE_PX of the first press (as that press's camera sees it),
or with the hand's own aim still where it was (hand_still: a shaky hand, the VR round 4). The
second press then goes as a double click (editing a placed sketch dimension needs one; selecting a
curve's chain, ending a line chain).
"""

import math

from . import vr_math as m

SLOP_PX = 4.0  # Coin pixels: a held laser this close to where it pressed has not moved
RECENTRE = 0.25  # share of the view's smaller side: no button down, further than this -> middle
NEAR_SHARE = 0.1  # a perspective pointer camera's near plane: this share of pick_mm
FAR_FACTOR = 1.0e4  # its far plane: this many times the hit distance (or pick_mm)
MAX_HALF = math.tan(math.radians(80.0))  # the widest pointer camera: 160 degrees
MIN_HALF = 1.0e-7
DEFAULT_DEPTH_PICKS = 100.0  # nothing hit yet: take the hit this many pick_mm along the laser
CLICK_S = 0.4  # a press this young ...
CLICK_DEG = 2.0  # ... whose laser turned less than this (a trigger pull's jerk) ...
CLICK_PICKS = 1.0  # ... and whose start moved less than this many pick reaches (6 mm) is still a click
DOUBLE_PX = 6.0  # Coin pixels: a second press this near the first is at the same spot (a double click)
DOUBLE_CLICK_DEG = 1.0  # a shaky hand: the second press's aim turned less than this from the first ...
ZOOM_TILT = 0.3  # the right stick's zoom starts past this tilt
ZOOM_RATE = 1.5  # e-fold of zoom per second at full tilt


class Viewport:
    """The 3D view's size: W x H Coin pixels (what FreeCAD's view.getSize() gives), the
    screen's device pixel ratio, and the widget's own size (Qt pixels; worked out from the
    ratio when not given)."""

    def __init__(self, width, height, ratio=1.0, widget=None):
        self.W = max(int(width), 1)
        self.H = max(int(height), 1)
        self.ratio = float(ratio) or 1.0
        if widget is None:
            widget = (int(round(self.W / self.ratio)), int(round(self.H / self.ratio)))
        self.w = max(int(widget[0]), 1)
        self.h = max(int(widget[1]), 1)

    def widget_size(self):
        return (self.w, self.h)

    def centre(self):
        """The widget pixel in the middle of the view."""
        return (self.w // 2, self.h // 2)

    def coin(self, x, y):
        """Widget pixel -> Coin pixel, as Quarter makes it (Gui/Quarter/Mouse.cpp)."""
        return (int(int(x) * self.ratio), int((self.h - int(y) - 1) * self.ratio))

    def normalized(self, x, y):
        """Widget pixel -> the normalized point of the camera's view volume (FreeCAD's
        getNormalizedPosition: the longer side is stretched by the aspect)."""
        cx, cy = self.coin(x, y)
        nx, ny = cx / float(self.W), cy / float(self.H)
        aspect = self.W / float(self.H)
        if aspect > 1.0:
            nx = (nx - 0.5) * aspect + 0.5
        elif aspect < 1.0:
            ny = (ny - 0.5) / aspect + 0.5
        return (nx, ny)

    def from_normalized(self, nx, ny):
        """The inverse of normalized(), as a widget pixel with fractions."""
        aspect = self.W / float(self.H)
        if aspect > 1.0:
            nx = (nx - 0.5) / aspect + 0.5
        elif aspect < 1.0:
            ny = (ny - 0.5) * aspect + 0.5
        cx, cy = nx * self.W, ny * self.H
        return (cx / self.ratio, self.h - 1.0 - cy / self.ratio)

    def clamp(self, x, y):
        return (min(max(int(x), 0), self.w - 1), min(max(int(y), 0), self.h - 1))


class Camera:
    """A pointer camera, as Coin's camera fields hold it: kind ("perspective" or
    "orthographic"), position (mm), orientation (quaternion x, y, z, w; it looks along its own
    -Z, its +Y up), half (perspective: tan of half the height angle; orthographic: half the
    height in mm), aspect (the camera's aspectRatio field), near, far, focal (mm)."""

    def __init__(self, kind, position, orientation, half, aspect, near, far, focal):
        self.kind = kind
        self.position = tuple(position)
        self.orientation = tuple(orientation)
        self.half = float(half)
        self.aspect = float(aspect)
        self.near = float(near)
        self.far = float(far)
        self.focal = float(focal)

    @property
    def perspective(self):
        return self.kind == "perspective"

    def height_angle(self):
        return 2.0 * math.atan(self.half)

    def height(self):
        return 2.0 * self.half

    def _uv(self, vp, x, y):
        nx, ny = vp.normalized(x, y)
        return 2.0 * nx - 1.0, 2.0 * ny - 1.0

    def ray(self, vp, x, y):
        """(start, direction) of the widget pixel's ray: start on the near plane."""
        u, v = self._uv(vp, x, y)
        q = self.orientation
        if self.perspective:
            local = (u * self.half * self.aspect, v * self.half, -1.0)
            start = m.add(self.position, m.qrot(q, m.mul(local, self.near)))
            return start, m.normalized(m.qrot(q, local))
        local = (u * self.half * self.aspect, v * self.half, -self.near)
        return m.add(self.position, m.qrot(q, local)), m.normalized(m.qrot(q, (0.0, 0.0, -1.0)))

    def project(self, vp, point):
        """The widget pixel (with fractions) where the design point is, or None behind."""
        local = m.qrot(m.qconj(self.orientation), m.sub(point, self.position))
        if self.perspective:
            depth = -local[2]
            if depth <= 1e-12:
                return None
            u = local[0] / (depth * self.half * self.aspect)
            v = local[1] / (depth * self.half)
        else:
            u = local[0] / (self.half * self.aspect)
            v = local[1] / self.half
        return vp.from_normalized((u + 1.0) / 2.0, (v + 1.0) / 2.0)

    def mm_per_px(self, vp, point):
        """Millimetres one Coin pixel covers at the design point."""
        if self.perspective:
            local = m.qrot(m.qconj(self.orientation), m.sub(point, self.position))
            depth = max(-local[2], 0.0)
            return 2.0 * depth * self.half / min(vp.W, vp.H)
        return 2.0 * self.half / min(vp.W, vp.H)


def carry_up(up, direction):
    """The camera's up for a laser along direction: the last up, made square to the laser (so
    the picture does not roll as the laser turns); the design's +Z, +Y or +X when that fails."""
    for candidate in (up, (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)):
        if candidate is None:
            continue
        side = m.sub(candidate, m.mul(direction, m.dot(candidate, direction)))
        if m.length(side) > 0.1:
            return m.normalized(side)
    return (0.0, 1.0, 0.0)


def camera_for(kind, origin, direction, pick_mm, pick_radius_px, depth, vp, pixel, up=None, aspect=1.0):
    """The pointer camera whose ray through widget `pixel` starts at origin (the controller, in
    the design's mm) and runs along direction (the laser), sized so that pick_radius_px Coin
    pixels cover pick_mm at depth mm along the laser (where it hits)."""
    d = m.normalized(direction)
    up = carry_up(up if up is not None else (0.0, 0.0, 1.0), d)
    size = max(float(pick_mm), 1e-9) / max(float(pick_radius_px), 1e-6)  # mm a pixel at the hit
    side = min(vp.W, vp.H)
    depth = max(float(depth), 1e-9)
    z = m.mul(d, -1.0)
    base = m.from_axes(m.cross(up, z), up, z)  # looks along the laser, up kept
    u, v = (2.0 * c - 1.0 for c in vp.normalized(*pixel))
    if kind == "perspective":
        half = min(max(size * side / (2.0 * depth), MIN_HALF), MAX_HALF)
        local = (u * half * aspect, v * half, -1.0)
        # turned so the pixel's ray, not the middle's, runs along the laser
        orientation = m.qnormalized(m.qmul(base, m.between(local, (0.0, 0.0, -1.0))))
        position = tuple(origin)
        near = max(float(pick_mm) * NEAR_SHARE, 1e-6)
    else:
        half = size * side / 2.0
        orientation = base
        # moved sideways so the pixel's ray, not the middle's, starts at the controller
        position = m.sub(origin, m.qrot(base, (u * half * aspect, v * half, 0.0)))
        near = 0.0
    far = max(depth, float(pick_mm)) * FAR_FACTOR
    return Camera(kind, position, orientation, half, aspect, near, far, depth)


def default_depth(pick_mm):
    return float(pick_mm) * DEFAULT_DEPTH_PICKS


def next_pixel(camera, vp, origin, direction, depth, held=False):
    """Where the virtual mouse goes for the laser (origin, direction): the pixel the last
    pointer camera sees the laser's point at `depth` (the last hit) on. With no button held it
    jumps back to the middle once far from it; it always stays in the view."""
    if camera is None:
        return vp.centre()
    target = m.add(origin, m.mul(m.normalized(direction), depth))
    seen = camera.project(vp, target)
    if seen is None:
        return vp.centre()
    x, y = int(round(seen[0])), int(round(seen[1]))
    if not held:
        cx, cy = vp.centre()
        if math.hypot(x - cx, y - cy) > RECENTRE * min(vp.w, vp.h):
            return (cx, cy)
    return vp.clamp(x, y)


def within_slop(camera, vp, pixel, origin, direction, depth, slop_px=SLOP_PX):
    """True while the laser's point at depth is still within slop_px (SLOP_PX) of pixel, as the
    camera of the press sees it (a held laser that has not really moved)."""
    if camera is None:
        return False
    target = m.add(origin, m.mul(m.normalized(direction), depth))
    seen = camera.project(vp, target)
    if seen is None:
        return False
    return math.hypot(seen[0] - pixel[0], seen[1] - pixel[1]) * vp.ratio <= slop_px


class DoubleClick:
    """Tells the press that makes a double click, by Qt's rule for a real mouse (a press sent by
    code never gets one from Qt): the same button pressed again less than the double-click time
    (interval_s) after the first, near where the first went down. The press after a double click
    starts afresh: a third quick press is a single click again, as with Qt."""

    def __init__(self):
        self.last = None  # (time, button, spot) of the last press that was not a double click

    def press(self, now, button, interval_s, spot=None, near=None):
        """True when this press (`button` at time `now`) is the second of a double click. spot:
        where this press went (kept for the next press); near(spot of the first press) -> True
        when this press is near it (None: near enough)."""
        last = self.last
        double = (
            last is not None
            and last[1] == button
            and 0.0 <= float(now) - last[0] < float(interval_s)
            and (near is None or bool(near(last[2])))
        )
        self.last = None if double else (float(now), button, spot)
        return double

    def reset(self):
        """The laser left the view (or VR ended): the next press is a single click."""
        self.last = None


def click_still(start, start_direction, origin, direction, pick_mm, held_s, on_handle=False):
    """True while a press is a click whatever the pixels say: held less than CLICK_S, the laser
    turned less than CLICK_DEG and its start moved less than CLICK_PICKS * pick_mm since the press
    (start, start_direction: the laser then). A real drag turns or moves further, or lasts.
    on_handle: the press grabbed a drag handle (an arrow, a disc): a drag from the start, never
    held back (a slow, precise drag of less than CLICK_DEG froze for CLICK_S, then jumped); only
    a press on a face or on empty space is forgiven the trigger's jerk."""
    if on_handle:
        return False
    if start is None or start_direction is None or not 0.0 <= float(held_s) < CLICK_S:
        return False
    cos_turn = m.dot(m.normalized(start_direction), m.normalized(direction))
    if cos_turn < math.cos(math.radians(CLICK_DEG)):
        return False
    return m.length(m.sub(origin, start)) <= CLICK_PICKS * max(float(pick_mm), 0.0)


def press_holds(camera, vp, pixel, start, start_direction, origin, direction, pick_mm, depth, held_s,
                on_handle=False):
    """True while a press stays where it went (frozen at `pixel`: a click, not yet a drag),
    judged by the HAND's own aim, never by the drawn laser: the drawn laser has weight
    (vr_math.SteadyDirection) and may still be catching up with a hand that stopped dead and
    pressed; that press is a click (2026-12-13). (start, start_direction): the hand's aim at the
    press; (origin, direction): the hand's aim now (the design's mm). It holds while the hand's
    aim is within SLOP_PX of where it pointed at the press (as the press's camera sees it, at
    `depth`), or the press is still a click by click_still (young, turned and moved little; never
    on a drag handle). start None: the aim now against `pixel` (within_slop) alone."""
    if start is None or start_direction is None:
        return within_slop(camera, vp, pixel, origin, direction, depth)
    at_press = camera.project(vp, m.add(start, m.mul(m.normalized(start_direction), depth))) if camera else None
    if at_press is not None and within_slop(camera, vp, at_press, origin, direction, depth):
        return True
    return click_still(start, start_direction, origin, direction, pick_mm, held_s, on_handle)


def hand_still(first, origin, direction, pick_mm):
    """True when the hand's aim at a second press is where it was at the first (the VR round 4:
    a laser in a hand is shakier than a mouse on a desk; DoubleClick's near() takes this too, so
    a press whose drawn laser landed a little further than DOUBLE_PX is still a double click):
    turned less than DOUBLE_CLICK_DEG and moved less than CLICK_PICKS pick reaches (half a click's
    own forgiveness, click_still: two quick Shift clicks on neighbouring edges stay two clicks).
    first: (hand origin mm, hand direction) at the first press, or None; (origin, direction): the
    hand's aim now (the design's mm)."""
    if first is None or origin is None or direction is None:
        return False
    start, start_direction = first
    if start is None or start_direction is None:
        return False
    if m.dot(m.normalized(start_direction), m.normalized(direction)) < math.cos(math.radians(DOUBLE_CLICK_DEG)):
        return False
    return m.length(m.sub(origin, start)) <= CLICK_PICKS * max(float(pick_mm), 0.0)


def zoom_factor(stick_y, dt):
    """The right stick's zoom of the VR world this frame (pushed away: bigger), or None while
    the stick is near the middle."""
    if abs(stick_y) <= ZOOM_TILT:
        return None
    return math.exp(float(stick_y) * float(dt) * ZOOM_RATE)


# -- where the laser rested before it went onto a panel -----------------------------------------
# Going from the design to a VR panel (the number pad on the left hand) the laser sweeps across
# the 3D view, and every frame of that sweep moved what follows the pointer (a sketch tool's
# shape: FreeCAD's rectangle then took its direction from wherever the sweep left it, Luca
# 2026-12-12). When the laser lands on a panel the view gets one more move: back where it rested.
FAST_DEG_S = 40.0  # the laser turning faster than this (degrees a second) is on its way somewhere
FAST_M_S = 0.4  # ... or the hand moving faster than this (room metres a second)
TRAIL_S = 1.0  # how far back the trail of the laser in the view goes (seconds)


def _fast(before, after, fast_deg_s, fast_m_s, mm_per_m):
    dt = max(float(after[0]) - float(before[0]), 1e-3)
    turn = math.degrees(math.acos(max(-1.0, min(1.0, m.dot(m.normalized(before[2]), m.normalized(after[2]))))))
    moved = m.length(m.sub(after[1], before[1])) / float(mm_per_m)
    return turn / dt > fast_deg_s or moved / dt > fast_m_s


CARRY_M_S = 0.12  # the design under the laser goes by faster than this (room metres a second): it is carried
CARRY_ZOOM = 0.25  # ... or grows or shrinks faster than this (e-folds a second)
CARRY_S = 0.1  # ... and still counts as carried this long after it


def carried(before, after, point, dt):
    """Whether the world (the design's place in the room: vr_math.World) went from `before` to `after`, `dt`
    seconds apart, faster than a hand that holds the design still lets it: the spot of the design that is at
    `point` now (room metres) came from too far away, or the scale changed too fast."""
    if dt <= 0.0 or before.state() == after.state():
        return False
    if abs(math.log(after.scale / before.scale)) > CARRY_ZOOM * dt:
        return True
    was = before.to_room(after.to_design(point))
    return math.dist(was, point) > CARRY_M_S * dt


def rest_sample(trail, fast_deg_s=FAST_DEG_S, fast_m_s=FAST_M_S, mm_per_m=1000.0):
    """trail: [(time, origin_mm, direction, pick_mm)], oldest first: the laser in the 3D view,
    frame by frame. The newest sample the laser came to slowly (it turned slower than fast_deg_s
    and the hand moved slower than fast_m_s since the one before): where it rested before a
    quick move at the end; the newest itself when it ends slowly; the oldest when it moved
    quickly all along; None for an empty trail."""
    if not trail:
        return None
    for i in range(len(trail) - 1, 0, -1):
        if not _fast(trail[i - 1], trail[i], fast_deg_s, fast_m_s, mm_per_m):
            return trail[i]
    return trail[0]


def ray_meets_box(origin, direction, box, reach=None):
    """True when the ray from `origin` along `direction` passes through the box
    (xmin, ymin, zmin, xmax, ymax, zmax), in front of the origin (the slab test), and begins to
    within `reach` (None: however far; direction one unit long)."""
    t_near, t_far = 0.0, float("inf") if reach is None else float(reach)
    for axis in range(3):
        o, d = float(origin[axis]), float(direction[axis])
        low, high = float(box[axis]), float(box[axis + 3])
        if abs(d) < 1e-12:
            if o < low or o > high:
                return False
            continue
        t1, t2 = (low - o) / d, (high - o) / d
        if t1 > t2:
            t1, t2 = t2, t1
        t_near, t_far = max(t_near, t1), min(t_far, t2)
        if t_near > t_far:
            return False
    return True


# -- how far round the laser a pick reaches ------------------------------------------------------
PICK_ANGLE = 0.008  # of the distance: about half a degree, what a hand's shake needs
PICK_LEAST_M, PICK_MOST_M = 0.003, 0.012


def pick_reach(hit_m, unknown):
    """Metres round the laser a pick reaches, `hit_m` metres away (None: nothing was hit yet:
    `unknown`). An edge within it wins over the face beside it: with 6 mm everywhere a face under
    12 mm across, held near, could not be picked at all ("That is an edge."). In steps of a quarter
    millimetre, so a laser held still keeps its reach."""
    if hit_m is None:
        return unknown
    return round(min(max(hit_m * PICK_ANGLE, PICK_LEAST_M), PICK_MOST_M) * 4000.0) / 4000.0
