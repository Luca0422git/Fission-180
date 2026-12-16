# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Home page in VR, as plain arithmetic (vr_home.py shows it; unit tested without FreeCAD in
Fission180Tests/unit/test_vr_home_core.py).

Luca (2026-12-14, in the Quest 3): "There's no home screen. So having a home tab is kind of
useless. That also means I can't create a new sketch or select a current one."

The Home page is too big to hold on the left controller as a dialog is, and it is a place you
look at for a while (your designs, New design), not a question to answer: in VR it is a SCREEN,
a live picture of the desktop's own Home page put in the room in front of you once, when it
appears, and left there (Luca: "I don't want it to follow my gaze"). The grips move the design's
world, never a screen; when Home goes and comes back it is placed again where you look then.
The design behind Home keeps its world meanwhile: back on it, it is where it was (BeforeHome).

- straight ahead, HOME_DISTANCE from the eyes, its middle a little under them, upright (its top
  edge level), facing the eyes;
- as big as it can be while Fission's 13 px text stays readable (fit, HOME_PX_PER_M) and the
  page stays inside about 70 degrees of the view (HOME_MAX_W). Nothing else is in front then:
  the design's world is empty while Home is the tab in front, as on the desktop (vr_view).

screen_pose, fit and Placement are for any such screen (not only Home).

Words: a pose is (position, rotation) in metres in the room; a panel's picture faces its +Z.
"""

from . import vr_math as m

UP = (0.0, 1.0, 0.0)

HOME_DISTANCE = 1.0  # metres from the eyes
HOME_DROP = 0.12  # its middle this far under the eyes
HOME_PX_PER_M = 1100.0  # at least: 13 px text is 11.8 mm, 0.68 degrees at 1 m
HOME_MAX_W = 1.4  # 70 degrees of the view at HOME_DISTANCE (a 2000 px page: 13 px text 0.52 deg)
HOME_MAX_H = 0.8

GRAB_EVERY = 0.1  # a screen's picture is grabbed at most 10 times a second (a big grab is slow)
FOLLOW_EVERY_S = 0.5  # how often VR looks which design is in front (vr_view)
# QUEST HOOK (fission180/quest_shell.py sets it False; True on a PC): the Home page as a screen in
# VR. The Quest-native app has its own start in VR instead (the start card with no design in
# front, the ≡ menu's Recent page in Home's place: quest_shell), so there the Home tab is never
# shown in VR and VR shows the design behind it, as before the VR round 4 (nothing twice).
HOME_SCREEN = True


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


def home_pose(head_pose):
    return screen_pose(head_pose, HOME_DISTANCE, HOME_DROP)


def fit(px_w, px_h, px_per_m, max_w, max_h):
    """(width_m, height_m, pixels per metre) of a picture px_w x px_h: px_per_m pixels a metre,
    or more when it would be wider than max_w or taller than max_h."""
    px_w, px_h = max(float(px_w), 1.0), max(float(px_h), 1.0)
    density = max(float(px_per_m), px_w / float(max_w), px_h / float(max_h))
    return px_w / density, px_h / density, density


class Placement:
    """A screen's place: worked out by place(head pose) the first frame it is wanted with the
    head seen, then kept; not wanted: forgotten (placed afresh when it comes back). fresh: it
    was placed in this update."""

    def __init__(self, place):
        self._place = place
        self.pose = None
        self.fresh = False

    def update(self, wanted, head_pose):
        self.fresh = False
        if not wanted:
            self.pose = None
            return None
        if self.pose is None and head_pose is not None:
            self.pose = self._place(head_pose)
            self.fresh = True
        return self.pose

    def forget(self):
        self.pose = None


def follow_due(now, followed, every, home, home_before):
    """VR looks again which design is in front (vr_view._follow_view): every `every` seconds
    (followed: when it looked last, None: never), and at once when the Home tab came to the
    front or went (the Home page or the design is shown from that frame on)."""
    if followed is None or home != home_before or now < followed:
        return True
    return now - followed >= every


class BeforeHome:
    """The design VR showed when Home came to the front, kept with where its world was (the review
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
