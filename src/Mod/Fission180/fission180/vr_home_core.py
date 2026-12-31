# SPDX-License-Identifier: LGPL-2.1-or-later
"""The big flat screens in VR, as plain arithmetic (vr_home.py shows them; unit tested without
FreeCAD in Fission180Tests/unit/test_vr_home_core.py): the Home page, a drawing's sheet, a schematic, a
2D board, the library editor.

Luca (2026-12-14, in the Quest 3): "There's no home screen. So having a home tab is kind of
useless. That also means I can't create a new sketch or select a current one." And 2026-12-31: "for
any of the big flat screen scenarios, have the screen start off in front of you, but allow the user to
move and resize the screen just as they would with the objects and workspace. that way users can make
the screen as big or as small as they want".

Such a page is too big to hold on the left controller as a dialog is, and it is a place you look at
for a while, not a question to answer: in VR it is a SCREEN, a live picture of the desktop's own page
in the room. There is one, whichever page is in front:

- it comes straight ahead, HOME_DISTANCE from the eyes, its middle a little under them, upright (its
  top edge level), facing the eyes, and never follows the head (Luca: "I don't want it to follow my
  gaze");
- its normal size is as big as it can be while Fission's 13 px text stays readable (fit,
  HOME_PX_PER_M) and the page stays inside about 70 degrees of the view (HOME_MAX_W);
- THE GRIPS HOLD IT AS THEY HOLD THE DESIGN (ScreenGrab is vr_math.WorldGrab, the same feel and the
  same weight): one grip moves and turns it, both move it and make it bigger or smaller, and near its
  normal size it clicks into it. One thing differs. The design grows about the point between the hands,
  which pushes what is far off further away: a screen a metre away, twice as big, would be nearly twice as far and
  look hardly bigger. A screen grows about its own spot in front of the hands: it stays as far away
  as it was, and twice as big looks twice as big, its buttons too;
- wide limits (SCREEN_MIN, SCREEN_MAX times the normal size), and it is never carried further than
  SCREEN_FAR from the eyes; "Reset to true size" on the \u2261 menu brings it back in front at its normal
  size (ScreenPlace.reset);
- from one flat page to another it stays where it is; when it comes back after a design (the 3D view)
  it is straight ahead again, as big and as far away as you last had it, also the next time Fission
  runs (ScreenPlace.chosen, read_size).

The design behind keeps its world meanwhile: back on it, it is where it was (BeforeHome). Nothing
else is in front then: the design's world is empty while a flat page is the tab in front (vr_view).

Its picture is as fine as the eye can use at the size and distance it has (picture_ratio), what the
laser reaches on a circuit is the same angle at every size (laser_reach_px), and the left stick moves
the page inside it (pan_px).

Words: a pose is (position, rotation) in metres in the room; a panel's picture faces its +Z.
"""

import math

from . import vr_math as m

UP = (0.0, 1.0, 0.0)

HOME_DISTANCE = 1.0  # metres from the eyes
HOME_DROP = 0.12  # its middle this far under the eyes
HOME_PX_PER_M = 1100.0  # at least: 13 px text is 11.8 mm, 0.68 degrees at 1 m
HOME_MAX_W = 1.4  # 70 degrees of the view at HOME_DISTANCE (a 2000 px page: 13 px text 0.52 deg)
HOME_MAX_H = 0.8

SCREEN_MIN, SCREEN_MAX = 0.15, 6.0  # times its normal size: 21 cm to 8.4 m wide
SCREEN_NEAR, SCREEN_FAR = 0.35, 6.0  # metres from the eyes: how near it comes back, how far it can be carried
KEEP_S = 1.5  # seconds: gone for less than this (a new circuit's 3D view before its schematic) it keeps its place

GRAB_EVERY = 0.1  # a screen's picture is grabbed at most 10 times a second (a big grab is slow)
FOLLOW_EVERY_S = 0.5  # how often VR looks which design is in front (vr_view)


def heading(head_rotation):
    """The flat direction the head looks along (its forward with no height); straight up or down:
    the room's -Z."""
    fwd = m.forward(head_rotation)
    fwd = (fwd[0], 0.0, fwd[2])
    if m.length(fwd) < 1e-6:
        return (0.0, 0.0, -1.0)
    return m.normalized(fwd)


def screen_pose(head_pose, distance, drop=0.0, right=0.0):
    """Where a screen goes in the room: `distance` metres from the eyes along the head's flat
    heading turned `right` radians to the right, its middle `drop` metres under the eyes, its
    picture facing the eyes, upright (its top edge level)."""
    eye = tuple(float(c) for c in head_pose[0])
    direction = m.qrot(m.axis_angle(UP, -float(right)), heading(head_pose[1]))
    centre = m.add(m.add(eye, m.mul(direction, float(distance))), (0.0, -float(drop), 0.0))
    z = m.normalized(m.sub(eye, centre))
    x = m.cross(UP, z)
    if m.length(x) < 1e-9:  # (the eyes straight above: cannot happen with a distance)
        x = (1.0, 0.0, 0.0)
    x = m.normalized(x)
    y = m.cross(z, x)
    return centre, m.from_axes(x, y, z)


def home_pose(head_pose, distance=HOME_DISTANCE):
    """Straight ahead, `distance` away, as much below the eyes to the eye as at HOME_DISTANCE."""
    return screen_pose(head_pose, distance, HOME_DROP * distance / HOME_DISTANCE)


def fit(px_w, px_h, px_per_m, max_w, max_h):
    """(width_m, height_m, pixels per metre) of a picture px_w x px_h: px_per_m pixels a metre,
    or more when it would be wider than max_w or taller than max_h."""
    px_w, px_h = max(float(px_w), 1.0), max(float(px_h), 1.0)
    density = max(float(px_per_m), px_w / float(max_w), px_h / float(max_h))
    return px_w / density, px_h / density, density


class ScreenGrab(m.WorldGrab):
    """The grips on a big screen: vr_math.WorldGrab with the screen's own limits, growing about the
    screen's own spot in front of the hands (see the module's text). eyes: where the head is, for SCREEN_FAR."""

    MIN_SCALE, MAX_SCALE = SCREEN_MIN, SCREEN_MAX
    eyes = None

    def _between(self, middle, turn, zoom):
        there = m.sub(self._start.position, self._start_middle)
        normal = m.qrot(self._start.orientation, (0.0, 0.0, 1.0))
        ahead = m.mul(normal, m.dot(there, normal))  # (from the hands to the screen's plane: never stretched)
        spot = m.add(middle, m.qrot(turn, ahead))
        return m.add(spot, m.qrot(turn, m.mul(m.sub(there, ahead), zoom))), spot

    def _limit(self, target):
        if self.eyes is None:
            return
        away = m.sub(target.position, self.eyes)
        far = m.length(away)
        if far > SCREEN_FAR:
            target.position = m.add(self.eyes, m.mul(away, SCREEN_FAR / far))


def read_size(text):
    """(times its normal size, metres from the eyes) as ScreenPlace.chosen() wrote them, kept within
    the limits; the normal ones for anything else."""
    try:
        scale, distance = (float(part) for part in str(text).split(","))
        if not (math.isfinite(scale) and math.isfinite(distance)):
            raise ValueError(text)
    except ValueError:
        return 1.0, HOME_DISTANCE
    scale = m.WorldGrab.snap(min(max(scale, SCREEN_MIN), SCREEN_MAX))
    return scale, min(max(distance, SCREEN_NEAR), SCREEN_FAR)


class ScreenPlace:
    """Where the big screen is and how big (see the module's text). saved: what chosen() last gave (the
    setting). update() each frame, hold() with the grips; `fresh`: it was put in front in this update."""

    def __init__(self, saved=None):
        self.size, self.distance = read_size(saved)  # as it comes next
        self.world = None  # where it is (a vr_math.World: its position, turn and scale), None: nowhere
        self.grab = None
        self.fresh = False
        self._gone = None  # since when it is not wanted
        self._touched = False  # the hands changed it since chosen()

    @property
    def pose(self):
        return (self.world.position, self.world.orientation) if self.world is not None else None

    @property
    def scale(self):
        """Times its normal size, as it is seen now."""
        return self.world.scale if self.world is not None else self.size

    def update(self, wanted, head_pose, now):
        """Its pose, or None (not wanted, or no head seen yet: placed once it is)."""
        self.fresh = False
        if self._gone is not None and not 0.0 <= now - self._gone < KEEP_S:
            self.forget()
        if not wanted:
            if self._gone is None:
                self._gone = now
            return None
        self._gone = None
        if self.world is None and head_pose is not None:
            self._put(head_pose)
        return self.pose

    def _put(self, head_pose):
        self.world = m.World()
        self.world.position, self.world.orientation = home_pose(head_pose, self.distance)
        self.world.scale = self.size
        self.grab = ScreenGrab(self.world)
        self.fresh = True

    def hold(self, hands, dt, head_pose, weight=0.0):
        """A frame of the grips (vr_app_core.grab_hands). True when it just clicked into its normal size (a buzz)."""
        if self.grab is None:
            return False
        self.grab.weight = weight
        if head_pose is not None:
            self.grab.eyes = tuple(head_pose[0])
        self.grab.update(hands, dt)
        if self.grab.holding() > 0:
            target = self.grab.target
            self.size = target.scale
            if head_pose is not None:
                far = m.length(m.sub(target.position, head_pose[0])) / math.hypot(1.0, HOME_DROP / HOME_DISTANCE)
                self.distance = min(max(far, SCREEN_NEAR), SCREEN_FAR)  # (home_pose measures it level)
            self._touched = True
        return self.grab.snapped

    def holding(self):
        return self.grab is not None and self.grab.holding() > 0

    def reset(self, head_pose):
        """Its normal size, straight ahead of you again."""
        self.size, self.distance = 1.0, HOME_DISTANCE
        self._touched = True
        if head_pose is None:
            self.world = self.grab = None  # (placed at the next head pose)
        else:
            self._put(head_pose)

    def chosen(self):
        """The size and distance to keep for the next time (text), once after the hands let go of it
        (or a reset); None when there is nothing new."""
        if not self._touched or self.holding():
            return None
        self._touched = False
        return "%.3f,%.3f" % (self.size, self.distance)

    def forget(self):
        """Gone: straight ahead again when it comes back."""
        self.world = self.grab = self._gone = None


def eye_distance(pose, width_m, height_m, eye):
    """Metres from the eyes to the nearest spot of a screen (its middle at `pose`)."""
    x, y, z = m.qrot(m.qconj(pose[1]), m.sub(eye, pose[0]))
    x -= min(max(x, -width_m / 2.0), width_m / 2.0)
    y -= min(max(y, -height_m / 2.0), height_m / 2.0)
    return m.length((x, y, z))


# -- how fine its picture is -----------------------------------------------------------------------
EYE_PX_PER_DEG = 20.0  # what a Quest 3's picture shows of it (about 25 in the middle of the lens, less around)
RATIOS = (1.0, 1.5, 2.0)  # the picture's pixels for one of the page's
RATIO_SLACK = 1.2  # a picture this much too coarse is still sharp enough
RATIO_HOLD = 1.08  # a finer picture stays until it is this much finer than needed: no switching to and fro
PICTURE_MAX_PX = 5.6e6  # 1540 x 880 at twice as fine: 22 MB of picture
PICTURE_MAX_SIDE = 4096
PIECE_PX = 384  # it is sent in pieces this big, only those that changed (vr_panels.MirrorPanel's tile_px)
MOVING_S = 0.3  # while a stick moves the page (all of its picture changes) and this long after: RATIOS[0]


def picture_ratio(px_per_m, distance, page_px, now=1.0):
    """How many pixels of picture for one pixel of the page (one of RATIOS), for a screen with px_per_m of
    the page's pixels a metre, `distance` metres from the eyes, showing page_px (w, h). now: the ratio it has."""
    per_degree = max(float(px_per_m) * float(distance) * math.pi / 180.0, 1e-6)
    needed = EYE_PX_PER_DEG / per_degree
    width, height = (max(float(side), 1.0) for side in page_px)
    fits = [r for r in RATIOS if r == 1.0 or (width * height * r * r <= PICTURE_MAX_PX
                                              and max(width, height) * r <= PICTURE_MAX_SIDE)]
    ratio = next((r for r in fits if r * RATIO_SLACK >= needed), fits[-1])
    if ratio < now and now in fits and needed * RATIO_HOLD > ratio * RATIO_SLACK:
        return now
    return ratio


# -- the laser and the sticks on a flat page ---------------------------------------------------------
REACH_DEG = 0.6  # a pin or a trace this near to the laser is taken: 1 cm on a screen a metre away
REACH_LEAST, REACH_MOST = 6.0, 16.0  # pixels: never less than the mouse's, nor more than a finger's
PAN_DEAD = 0.25  # the left stick this near its middle does nothing
PAN_PX_S = 900.0  # all the way: this many of the page's pixels a second


def laser_reach_px(px_per_m, distance):
    """How near to a pin or a trace the laser takes it, in the page's pixels: REACH_DEG as seen from the
    eyes, whatever the screen's size."""
    return min(max(math.tan(math.radians(REACH_DEG)) * float(distance) * float(px_per_m), REACH_LEAST), REACH_MOST)


def pan_px(stick, dt):
    """(right, down) in pixels: how far the page's window moves over it this frame with the left stick so
    (right: what is to the right comes; pushed away: what is above); None in the middle."""
    x, y = float(stick[0]), float(stick[1])
    tilt = math.hypot(x, y)
    if tilt <= PAN_DEAD:
        return None
    speed = min((tilt - PAN_DEAD) / (1.0 - PAN_DEAD), 1.0) ** 1.5 * PAN_PX_S * min(max(float(dt), 0.0), 0.1) / tilt
    return x * speed, -y * speed


def follow_due(now, followed, every, home, home_before):
    """VR looks again which design is in front (vr_view._follow_view): every `every` seconds
    (followed: when it looked last, None: never), and at once when a flat page (home: which one,
    vr_home.page_in_front) came to the front or went: the screen or the design is shown from that
    frame on."""
    if followed is None or home != home_before or now < followed:
        return True
    return now - followed >= every


class BeforeHome:
    """The design VR showed when Home (or another flat page: a drawing, a schematic) came to the front,
    kept with where its world was (the review
    of round 4: visiting Home reset the design's world, its zoom and where the grips had put it).
    The same design in front again after Home (the same document and the same 3D view) gets that
    world back; another design, or none, is put in front of you afresh, as before. vr_view keeps
    one; `world` is whatever it keeps (vr_room.Room.keep())."""

    def __init__(self):
        self._kept = None  # (document name, its 3D view's scene key, world)

    def leave(self, doc, scene, world):
        """Home came in front of design `doc` (its 3D view's scene key `scene`), its world `world`."""
        self._kept = (doc, scene, world) if doc is not None and scene is not None else None

    def back(self, doc, scene):
        """A design in front again: the world kept for it when it is the one shown before Home,
        else None (it is put in front afresh). Either way forgotten (once)."""
        kept, self._kept = self._kept, None
        if kept is None or doc is None or scene is None or (kept[0], kept[1]) != (doc, scene):
            return None
        return kept[2]

    def forget(self, doc):
        """Design `doc` was closed: nothing is kept for it any more."""
        if self._kept is not None and doc is not None and self._kept[0] == doc:
            self._kept = None

    def kept_for(self):
        """The document a world is kept for, or None (tests)."""
        return self._kept[0] if self._kept is not None else None


def typing_note(focus_inside, kind):
    """The typing note over a screen: the keyboard is in one of its widgets (focus_inside) and
    that is a text box neither VR's keyboard nor the number pad serves (kind "text"; "keyboard":
    VR's text keyboard comes for it, vr_keyboard; "number": the number pad comes for it; None: not
    a box one types into)."""
    return bool(focus_inside) and kind == "text"
