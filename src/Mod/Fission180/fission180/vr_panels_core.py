# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pure logic of VR's flat panels (docs/superpowers/plans/2026-12-11-vr-port.md, Task 4).

In VR, Fission's browser, timeline, dialogs and menus are shown as flat pictures ("panels")
floating in the room or held on the left controller. The right controller's laser is the mouse
on them. This file has the parts that are plain arithmetic, so they are unit tested without
FreeCAD (Fission180Tests/unit/test_vr_panels_core.py):

- where the laser meets a panel (plane_hit), and which panel it meets first (nearest);
- Router: which panel gets the laser's moves and the buttons each frame. The rule that matters
  most: a press that starts on a panel is released on that same panel, even when the laser has
  moved off it (a real mouse does the same: the widget you pressed keeps the mouse), and a press
  that starts in the 3D scene never ends on a panel;
- WheelStepper: the right thumbstick pushed up / down as a mouse wheel (one step at once, then
  one every 0.15 s while it stays pushed);
- Clicks: two quick presses on the same spot are a double click;
- where panels go: dialogs, messages, pop-up menus and lists on the left side of the left
  controller, side by side (left_stack), a pop-up of another panel on that panel (on_anchor), the
  X panel (browser + timeline) as an L on the controller's right; all static to the controller.

Words: a pose is (position, rotation) in metres; a panel's own frame has x to the right, y up,
and its front (the picture) facing +Z. u, v go from 0 to 1 across the panel, starting at its
top-left corner (like pixels on a screen).
"""

import math

from . import vr_math as m

NO_TURN = (0.0, 0.0, 0.0, 1.0)

# -- a panel's picture as a texture ---------------------------------------------------------------
def texture_side(n):
    """A side (pixels) of a panel's picture as uploaded into its texture: as it is when a power
    of two, else one texel more, a transparent row or column. The right and top edges blend into
    it exactly as they did into the padding up to the next power of two that pictures used to
    get (Coin and gl4es take textures of any size; that padding took up to three times the
    memory and the upload)."""
    n = max(int(n), 1)
    return n if n & (n - 1) == 0 else n + 1


def tiles(width, height, side):
    """How a picture of width x height pixels is cut into pieces of about `side`: [(left, top, right, bottom)],
    row by row. [None]: it stays whole (side None, or a picture no bigger)."""
    if not side or (width <= side and height <= side):
        return [None]

    def cuts(length):
        n = max(int(math.ceil(length / float(side) - 0.25)), 1)  # (rather a piece a quarter bigger than a sliver)
        return [int(round(length * i / float(n))) for i in range(n + 1)]

    xs, ys = cuts(width), cuts(height)
    return [(x0, y0, x1, y1) for y0, y1 in zip(ys, ys[1:]) for x0, x1 in zip(xs, xs[1:])]


# -- the laser on a panel ------------------------------------------------------------------------

AIM_BACK = 0.4  # tests: how far in front of a panel aim_ray starts the laser (metres)


def plane_hit(origin, direction, pose, width, height):
    """Where the ray meets the panel's plane: (distance, u, v). u and v are NOT limited to the
    panel (a press held while the laser moved off still needs a spot); None when the ray runs
    parallel to the panel or points away from it."""
    normal = m.qrot(pose[1], (0.0, 0.0, 1.0))
    t = m.ray_plane(origin, direction, pose[0], normal)
    if t is None:
        return None
    hit = m.add(origin, m.mul(direction, t))
    local = m.qrot(m.qconj(pose[1]), m.sub(hit, pose[0]))
    return (t, local[0] / width + 0.5, 0.5 - local[1] / height)


def inside(u, v):
    return 0.0 <= u <= 1.0 and 0.0 <= v <= 1.0


def nearest(hits):
    """hits: [(key, distance, u, v)]: the nearest one, or None."""
    best = None
    for hit in hits:
        if best is None or hit[1] < best[1]:
            best = hit
    return best


SEEN_ALPHA = 26  # (of 255) a picture's pixel fainter than this is see-through
SEEN_REACH_M = 0.008  # so near something that is seen, a gap still belongs to the panel


def seen_near(alpha_at, u, v, width, height, reach=SEEN_REACH_M):
    """True when the panel (width x height metres) shows something at u, v or within `reach`
    metres of it (the thin gaps between a palette's tools are still the palette).
    alpha_at(u, v) -> 0..255: how solid the picture is there."""
    du, dv = reach / max(width, 1e-6), reach / max(height, 1e-6)
    for i, j in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)):
        a, b = u + i * du, v + j * dv
        if inside(a, b) and alpha_at(a, b) >= SEEN_ALPHA:
            return True
    return False


def pixels(u, v, w_px, h_px):
    """u, v as pixels of a w_px x h_px picture."""
    return (u * w_px, v * h_px)


def region_pixel(u, v, region):
    """u, v as a pixel of a widget whose part region = (x, y, w, h) the panel shows."""
    return (region[0] + u * region[2], region[1] + v * region[3])


def panel_point(pose, width, height, u, v):
    """The room point at u, v on a panel."""
    return m.pose_apply(pose, ((u - 0.5) * width, (0.5 - v) * height, 0.0))


def aim_ray(pose, width, height, u, v, back=AIM_BACK):
    """A laser (origin, direction) that hits the panel at u, v straight on, from `back` metres
    in front of it (tests and pretend controllers)."""
    point = panel_point(pose, width, height, u, v)
    normal = m.qrot(pose[1], (0.0, 0.0, 1.0))
    return m.add(point, m.mul(normal, back)), m.mul(normal, -1.0)


# -- who gets the laser's moves and buttons -------------------------------------------------------

BUTTONS = ("left", "right")


class Router:
    """Decides each frame which panel gets what, like Qt does for a real mouse.

    frame(hit, down, project, blocked) -> (events, claim):
      hit      (key, x, y, distance) of the nearest panel under the laser, or None;
      down     {"left": bool, "right": bool}: the right trigger and A this frame;
      project  project(key) -> (x, y, distance) where the laser meets that panel's plane, or
               None: asked for the panel that holds a press while the laser is off it;
      blocked  another layer owns the laser this frame (no new hover or press is ours; a
               press already held still ends here).
    events: ("leave", key), ("hover", key, x, y), ("press", key, button, x, y),
            ("release", key, button, x, y), in order;
    claim: the laser's distance when the panels own the laser this frame, else None.
    """

    def __init__(self):
        self.hovered = None
        self.captured = {}  # button -> key of the panel it was pressed on
        self.outside = set()  # buttons held since a press that was not on a panel
        self.last = {}  # key -> (x, y, distance): the last spot on that panel
        self._down = dict.fromkeys(BUTTONS, False)

    def owner(self):
        """The panel that holds a press now (it gets every move until the release), or None."""
        for button in BUTTONS:
            if button in self.captured:
                return self.captured[button]
        return None

    def frame(self, hit, down, project, blocked=False):
        events = []
        claim = None
        owner = self.owner()
        if owner is not None:
            spot = None
            try:
                spot = project(owner)
            except Exception:
                spot = None
            if spot is None:
                spot = self.last.get(owner, (0.0, 0.0, None))
            else:
                self.last[owner] = spot
            if self.hovered not in (None, owner):
                events.append(("leave", self.hovered))
            self.hovered = owner
            events.append(("hover", owner, spot[0], spot[1]))
            claim = spot[2]
        elif self.outside or blocked or hit is None:
            if self.hovered is not None:
                events.append(("leave", self.hovered))
                self.hovered = None
        else:
            key, x, y, distance = hit
            if self.hovered != key:
                if self.hovered is not None:
                    events.append(("leave", self.hovered))
                self.hovered = key
            events.append(("hover", key, x, y))
            self.last[key] = (x, y, distance)
            claim = distance
        for button in BUTTONS:
            now, was = bool(down.get(button)), self._down[button]
            self._down[button] = now
            if now and not was:
                target = self.owner() or self.hovered
                if target is None:
                    self.outside.add(button)
                    continue
                x, y, distance = self.last.get(target, (0.0, 0.0, None))
                self.captured[button] = target
                events.append(("press", target, button, x, y))
                if claim is None:
                    claim = distance
            elif was and not now:
                if button in self.captured:
                    key = self.captured.pop(button)
                    x, y, distance = self.last.get(key, (0.0, 0.0, None))
                    events.append(("release", key, button, x, y))
                    if claim is None:
                        claim = distance
                else:
                    self.outside.discard(button)
        if claim is None and (self.captured or any(e[0] == "release" for e in events)):
            claim = 0.0  # (owned with no known distance: still never the 3D scene's)
        return events, claim

    def forget(self, key):
        """A panel went away: nothing more goes to it (it released its own widgets)."""
        for button in [b for b, k in self.captured.items() if k == key]:
            del self.captured[button]
            self.outside.add(button)  # (the button is still held: its release is nobody's)
        if self.hovered == key:
            self.hovered = None
        self.last.pop(key, None)

    def release_all(self):
        """VR ends: every held press is released where it was, then the laser leaves."""
        events = []
        for button in BUTTONS:
            key = self.captured.pop(button, None)
            if key is not None:
                x, y, _d = self.last.get(key, (0.0, 0.0, None))
                events.append(("release", key, button, x, y))
        if self.hovered is not None:
            events.append(("leave", self.hovered))
            self.hovered = None
        self.outside.clear()
        self._down = dict.fromkeys(BUTTONS, False)
        return events


class PictureFirst:
    """After Fission was away for a while (a sketch opened, a step computed) the headset gets its next picture
    first, and a panel's new picture (a big one takes 0.06 s) comes in the one after. Never twice running: where every
    picture takes that long, the panels still follow."""

    AWAY_S = 0.15

    def __init__(self):
        self._ended, self._put_off = None, False

    def put_off(self, now):
        """True: no panel's picture in this one. now: when this picture's turn came."""
        self._put_off = self._ended is not None and now - self._ended > self.AWAY_S and not self._put_off
        return self._put_off

    def ended(self, now):
        self._ended = now


class WheelStepper:
    """The right thumbstick pushed up or down as a mouse wheel: one step as soon as it is pushed
    past THRESHOLD, then one every EVERY seconds while it stays pushed. +1 is up (pushed away:
    the wheel turned away from you, which scrolls up)."""

    THRESHOLD = 0.6
    EVERY = 0.15

    def __init__(self):
        self._next = None

    def reset(self):
        self._next = None

    def update(self, y, now):
        if abs(y) <= self.THRESHOLD:
            self._next = None
            return 0
        if self._next is None or now >= self._next - 1e-9:
            self._next = (now if self._next is None else self._next) + self.EVERY
            if self._next <= now:  # (a long pause: no burst of steps to catch up)
                self._next = now + self.EVERY
            return 1 if y > 0 else -1
        return 0


# A trigger pulled with the whole hand moves the laser a little (vr_pointer_core: up to ~2
# degrees). Two pulls this close on the panel (metres) are still one double click (Home's tiles
# and the browser's sketches open with a double-click: Luca, 2026-12-14, "I can't create a new
# sketch or select a current one").
DOUBLE_SLOP_M = 0.015


def double_slop(width_px, width_m):
    """DOUBLE_SLOP_M in the pixels of a widget width_px wide shown width_m metres wide (never
    less than Clicks.SLOP)."""
    if width_px <= 0 or width_m <= 0:
        return Clicks.SLOP
    return max(Clicks.SLOP, DOUBLE_SLOP_M * float(width_px) / float(width_m))


STILL_S = 0.4  # a press this young ...
STILL_PX = 3.0  # (what a hand on a mouse never does without meaning it, at any age)


def held_still(moved_px, held_s, slop_px):
    """True while a press on a big screen is a click, not a drag yet: a trigger pull jerks the laser (as
    vr_pointer_core.click_still for the 3D view), and a jerk of a few pixels moved a drawing's view or a part of
    a schematic that was only clicked. slop_px: what a jerk comes to there (vr_home_core.laser_reach_px)."""
    return moved_px <= STILL_PX or (0.0 <= held_s < STILL_S and moved_px <= slop_px)


class Clicks:
    """Two presses of the same button on the same panel, close together in time and place, are
    a double click (Qt then sends a double-click event after the second press). now: the VR
    frame's time (the panels layer's clock: a test drives it); slop: how far apart the two may
    be (pixels; SLOP at least). at: where this press is to be delivered: a double click's
    second press lands on the first one's spot (a jerk of the laser never makes it a double
    click on the next row)."""

    SLOP = 6.0  # pixels

    def __init__(self):
        self._last = None
        self.at = None

    def press(self, now, key, button, x, y, interval_s, slop=None):
        slop = self.SLOP if slop is None else max(float(slop), self.SLOP)
        last = self._last
        double = (
            last is not None
            and last[1] == key
            and last[2] == button
            and 0.0 <= now - last[0] <= interval_s
            and abs(x - last[3]) <= slop
            and abs(y - last[4]) <= slop
        )
        self.at = (last[3], last[4]) if double else (x, y)
        self._last = None if double else (now, key, button, x, y)
        return double


# -- where dialogs go: on the left controller (round 2, Luca 2026-12-12) ---------------------------
# "I would like them to be connected to my left controller. If we could align that box to the left
# side of the left controller ... I want all the dialog boxes and options to be anchored to the
# left controller ... I don't want it to follow my gaze": every dialog, message, pop-up menu and
# list sits on the left side of the left controller, static to it (no turning to face the head).

_S = math.sqrt(0.5)
# The plane things on the left controller lie in, in its own space (the Y palette's plane,
# vr_menus_core.DEFAULT_FRAME): a little above the grip, facing up and back (towards the eyes of
# someone looking at their left hand), x to the controller's right, its top forward.
READ_FRAME = ((0.0, 0.03, 0.0), m.from_axes((1.0, 0.0, 0.0), (0.0, _S, -_S), (0.0, _S, _S)))
LEFT_GAP = 0.05  # from the controller to the nearest dialog's right edge (metres)
LEFT_TOP = 0.12  # the dialogs' top edges, up the plane from the controller
LEFT_STACK_GAP = 0.02  # between two dialogs side by side
LEFT_TURN = math.radians(20.0)  # each turned towards the controller's right (where the head is)
DIALOG_MAX_H = 0.30  # a taller dialog is shown smaller (more pixels per metre)


def left_stack(sizes, frame=READ_FRAME):
    """The poses, in the left controller's space, of panels of sizes [(width, height)] side by
    side on the left of the controller, the first nearest it: in the plane `frame`, their tops in
    a line LEFT_TOP up it, each one's right edge in the plane and the panel turned LEFT_TURN about
    its upright towards the controller's right (where the head is when it is held normally).
    Nothing here knows the head: they move and turn with the controller only."""
    turn = m.axis_angle((0.0, 1.0, 0.0), LEFT_TURN)
    across, depth = math.cos(LEFT_TURN), math.sin(LEFT_TURN)
    poses = []
    right = -LEFT_GAP
    for width, height in sizes:
        middle = (right - width * across / 2.0, LEFT_TOP - height / 2.0, width * depth / 2.0)
        poses.append(m.pose_mul(frame, (middle, turn)))
        right = middle[0] - width * across / 2.0 - LEFT_STACK_GAP
    return poses


def fit_density(px_height, px_per_m, max_height=DIALOG_MAX_H):
    """The pixels per metre for a picture px_height tall: px_per_m, or more for a tall one so it
    is at most max_height metres tall."""
    return max(float(px_per_m), float(px_height) / float(max_height))


def on_anchor(anchor_pose, anchor_px, px_per_m, top_left_px, size_px, lift=0.012):
    """A pop-up that opened over another mirrored window (a menu from the browser, a combo
    box's list from a dialog): in that panel's plane, where it is on the desktop relative to
    that window, `lift` metres in front of it. anchor_px: the anchor's (w, h) in pixels;
    top_left_px: the pop-up's top-left relative to the anchor's top-left; size_px its (w, h)."""
    cx = top_left_px[0] + size_px[0] / 2.0 - anchor_px[0] / 2.0
    cy = top_left_px[1] + size_px[1] / 2.0 - anchor_px[1] / 2.0
    local = (cx / px_per_m, -cy / px_per_m, lift)
    return m.pose_mul(anchor_pose, (local, NO_TURN))


# -- the X panel: browser and timeline as an L beside the left hand (Luca's sketch 1) -------------

X_WIDTH = 0.40  # the timeline across the top, at most this wide (metres)
X_GAP = 0.008  # between the timeline and the browser
BROWSER_PX_PER_M = 2000.0  # 13 px text is 6.5 mm: readable at arm's length
BROWSER_MAX_H = 0.34
ANIMATION_PX_PER_M = 1600.0  # the ANIMATION workspace's timeline: its bars and buttons are smaller than a browser's row
X_RIGHT = 0.06  # the L's top-left corner: right of the hand,
X_ABOVE = 0.03  # the browser's bottom this far up the plane from it


def x_sizes(timeline_px, browser_px, timeline_density=None):
    """((w, h) of the timeline, (w, h) of the browser) in metres, for their sizes in pixels.
    The browser keeps BROWSER_PX_PER_M (smaller only when it would be taller than
    BROWSER_MAX_H); the timeline shares that size per pixel (or has its own, timeline_density
    pixels a metre), but is never wider than X_WIDTH."""
    bw, bh = max(float(browser_px[0]), 1.0), max(float(browser_px[1]), 1.0)
    density = max(BROWSER_PX_PER_M, bh / BROWSER_MAX_H)
    tw, th = max(float(timeline_px[0]), 1.0), max(float(timeline_px[1]), 1.0)
    width = min(X_WIDTH, tw / float(timeline_density or density))
    return (width, th * width / tw), (bw / density, bh / density)


def x_layout(corner, timeline_m, browser_m, gap=X_GAP):
    """The poses of the timeline and the browser panels, given the pose of the L's top-left
    corner (both in the same parent space): the timeline along the top, the browser under its
    left end."""
    tw, th = timeline_m
    bw, bh = browser_m
    timeline = m.pose_mul(corner, ((tw / 2.0, -th / 2.0, 0.0), NO_TURN))
    browser = m.pose_mul(corner, ((bw / 2.0, -th - gap - bh / 2.0, 0.0), NO_TURN))
    return timeline, browser


def x_frame(l_height, frame=READ_FRAME):
    """The pose of the L's top-left corner in the left controller's space: right of the
    controller and above it (the browser's bottom X_ABOVE up the plane `frame`), in that plane.
    Static to the controller: it never turns to face the head (round 2, Luca)."""
    return m.pose_mul(frame, ((X_RIGHT, X_ABOVE + l_height, 0.0), NO_TURN))


# -- windows that need a typed name ----------------------------------------------------------------

TYPED_NAME_KINDS = ("save_file", "text_input")


def needs_typed_name(kind):
    """Save As (a file dialog that saves) and a question that asks for a text get the note "Type
    the name on the keyboard" (VR's text keyboard on the left controller, vr_keyboard, comes for
    the name field; spec 8b had names on the real keyboard)."""
    return kind in TYPED_NAME_KINDS
