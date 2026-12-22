# SPDX-License-Identifier: LGPL-2.1-or-later
"""The maths of how VR draws the design's pixel-sized things (fission180/vr_scene.py; VR round 2,
workstream W1 "Scene").

FreeCAD's SoShapeScale (drag arrows, angle discs, the Move tool, datum planes) draws its shape
`scaleFactor` screen pixels big: it works out one pixel as a length in the units of the camera's
world and scales its shape by that length in its own units. On the desktop both are the design's
millimetres. In VR the camera's world is the room (metres) and the design sits under vr_room's
world transform (millimetres x 0.001 x the zoom), so the pixel came out about 1000 times too
small: the handles were there, too small to see.

While VR draws, each SoShapeScale is given mm_per_px() at its centre instead (vr_scene.py): one
handle pixel is DEG_PER_PX degrees in the headset, whatever the eyes' resolution (an eye pixel,
measured with a probe of VR's own: tan_per_px, the width of one eye pixel one metre in front of
the eye, is only reported). So a handle drawn N pixels on the desktop is N x DEG_PER_PX degrees
in the headset: Extrude's 32 px arrow about 2.6 degrees (2 cm at 45 cm). (Multiplying the
scaleFactor by 1000 would not do: Coin works the size out by projecting an offset of
scaleFactor screen pixels, which for a thousand screen widths is far from linear.)

mm_per_px() gives the same size for Fission's own handle maths (where to grab, how long an arrow
is), so what the laser grabs is what is drawn.

FreeCAD's dimension labels (SoDatumLabel: a sketch's dimensions) work their pixel out another
way, from the camera's focal distance (one eye pixel that far ahead), and the eye cameras keep
Coin's 5 m: label_focal() is the focal distance VR gives them instead, so a label pixel is a
handle pixel too (Luca, 2026-12-13: the dimensions showed no values).

No FreeCAD, no Coin: unit tested in Fission180Tests/unit/test_vr_scene_core.py.
"""

import math

from . import vr_math as m

DEG_PER_PX = 0.08  # (call) one handle pixel in the headset (a desktop pixel is ~0.025 degrees)
DEFAULT_FOV_TAN = 2.4  # an eye's view before it is measured: ~100 degrees wide (tan 50 x 2)
DEFAULT_EYE_PX = 2000
MIN_TAN_PER_PX = 1e-5  # what a measured eye pixel must be (0.0006 .. 2.9 degrees)
MAX_TAN_PER_PX = 0.05
MIN_DEPTH_M = 0.02  # the eye cameras' near plane: nothing is drawn nearer
# Fission's on-top layer (handle_look.top_root: the handles, Create Sketch's squares) in VR: in
# this part of the depth buffer, after the design's (which has all of it) and before VR's own
# panels (vr_room_core.UI_DEPTH, 0 .. 0.5): over the design, as on the desktop (FreeCAD draws
# that layer in a pass of its own with the depth buffer cleared), under VR's panels.
ON_TOP_RANGE = (0.5, 0.75)
# a sketch constraint icon's offset from its line: FreeCAD's unit is 0.02 of the 3D view's height
# (20 pixels of a 1000-pixel view); in VR a unit is this many handle pixels
ICON_UNIT_PX = 20.0


def target_tan(deg_per_px=DEG_PER_PX):
    """One handle pixel's width one metre in front of the eye (metres)."""
    return math.tan(math.radians(float(deg_per_px)))


def default_tan_per_px(eye_width=None):
    """An eye pixel's width one metre ahead before it is measured: a view ~100 degrees wide
    across `eye_width` pixels."""
    try:
        width = float(eye_width)
    except (TypeError, ValueError):
        width = 0.0
    if width <= 0.0:
        width = float(DEFAULT_EYE_PX)
    return DEFAULT_FOV_TAN / width


def measured_tan_per_px(probe_value, depth_m):
    """An eye pixel's width one metre ahead from VR's probe (an SoShapeScale of one pixel that
    many metres in front of the eye: it holds the pixel's width there). None when it makes no
    sense (not drawn yet, behind the eye, absurd)."""
    try:
        value, depth = float(probe_value), float(depth_m)
    except (TypeError, ValueError):
        return None
    if depth <= MIN_DEPTH_M or not value > 0.0 or math.isinf(value):
        return None
    tan = value / depth
    if not MIN_TAN_PER_PX <= tan <= MAX_TAN_PER_PX:
        return None
    return tan


def mm_per_px(depth_m, world_scale, deg_per_px=DEG_PER_PX):
    """The design's millimetres one handle pixel covers in VR at a point depth_m metres in front of
    the eye (along where the head looks): what VR's SoShapeScale draws there."""
    depth = max(float(depth_m), MIN_DEPTH_M)
    scale = max(float(world_scale), 1e-9)
    return target_tan(deg_per_px) * depth * 1000.0 / scale


def flat_side(depth_m, world_scale, pixels, lo_m, hi_m):
    """The design's mm of something flat `pixels` handle pixels across at depth_m, at least lo_m
    and at most hi_m metres of the room (Create Sketch's plane squares: as big seen from near as
    from far, never a speck in the hand nor a wall)."""
    per_px = mm_per_px(depth_m, world_scale)
    room_mm = 1000.0 / max(float(world_scale), 1e-9)  # (the design's mm in a metre of the room)
    return min(max(per_px * float(pixels), lo_m * room_mm), hi_m * room_mm)


def seen_axes(point_room, head_position):
    """(right, up) as unit vectors of the room for something beside `point_room`, seen from the
    head: level and upright however the head leans (away from it for a point straight below)."""
    away = m.sub(point_room, head_position)
    right = m.cross(away, (0.0, 1.0, 0.0))
    if m.length(right) < 1e-3 * max(m.length(away), 1e-9):
        return (1.0, 0.0, 0.0), (0.0, 0.0, -1.0 if away[1] <= 0.0 else 1.0)
    right = m.normalized(right)
    return right, m.normalized(m.cross(right, away))


def depth_ahead(point_room, head_position, head_forward):
    """How far the room point is in front of the head, along where it looks (metres)."""
    return sum((p - h) * f for p, h, f in zip(point_room, head_position, head_forward))


def label_focal(depth_m, world_scale, tan_per_px, deg_per_px=DEG_PER_PX):
    """The focal distance (room metres) VR's eyes give FreeCAD's dimension labels (SoDatumLabel:
    a sketch's dimensions, a sketch tool's value lines). A label sizes its text, gaps and arrows
    in pixels of the camera's focal point (SoDatumLabel::getScaleFactor: one eye pixel `focal`
    metres ahead, i.e. focal x tan_per_px, taken as the design's mm). The eye cameras keep
    Coin's 5 m: a label pixel came out 0.005 mm, the text a speck, the dimension a bare
    rectangle (Luca, 2026-12-13). With this focal distance a label pixel is mm_per_px() at
    depth_m: a handle pixel, deg_per_px degrees there. None without a sensible eye pixel."""
    try:
        tan = float(tan_per_px)
    except (TypeError, ValueError):
        return None
    if not tan > 0.0 or math.isinf(tan):
        return None
    return mm_per_px(depth_m, world_scale, deg_per_px) / tan


def icon_unit_mm(depth_m, world_scale):
    """The design's mm of one unit of a sketch constraint icon's offset from its line, in VR at
    depth_m: ICON_UNIT_PX handle pixels. (FreeCAD's SoZoomTranslation makes a unit 0.02 of the
    3D view's height, worked out from the camera; with VR's camera in the room's metres it came
    out ~1000 times too small: the icons sat on their lines.)"""
    return ICON_UNIT_PX * mm_per_px(depth_m, world_scale)


def middle(points):
    """The mean of the points (x, y, z), or None for none."""
    points = list(points)
    if not points:
        return None
    n = float(len(points))
    return tuple(sum(p[i] for p in points) / n for i in range(3))


def stretch(vr_mm, camera_mm):
    """How many of a camera's pixels one of VR's handle pixels is (both in mm at the same point):
    a grab reach given in pixels is this many times wider for the VR pointer's camera. 1.0 when
    either is unknown."""
    try:
        vr, cam = float(vr_mm), float(camera_mm)
    except (TypeError, ValueError):
        return 1.0
    if not (vr > 0.0 and cam > 0.0) or math.isinf(vr) or math.isinf(cam):
        return 1.0
    return vr / cam
