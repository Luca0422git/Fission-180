# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR room's pure parts (vr_room.py draws them with Coin).

- the scale label's words: "1:1" in Fission blue ONLY when the world is at exactly true size
  (scale 1.0); any other scale says how big it is ("2.4x", "0.5x") in amber, with as many
  digits as it takes never to read as true size (1.04 is "1.04x", never "1x");
- the floor grid: 2 m x 2 m of 10 cm squares (the size reference on the floor), shown only in
  the View workspace (Luca, 2026-12-12: it fights the sketch planes while building);
- the drawn controllers' ring (our own simple shape, never Meta's models);
- the 10 cm ruler beside the design (in the design's millimetres: it scales with the world, so
  it shows what 10 cm of the design looks like at the scale you see);
- where the scale label sits: a small status display on the right controller (Luca,
  2026-12-12: the floating one "gets in the way ... anchor that to the right controller");
- the laser's dot: 2.4 mm (Luca, 2026-12-12: "shrunk down maybe 60%" from 6 mm);
- the busy note ("Saving a version of Turntable..."): a level card in front of where you look,
  facing you, drawn before work that holds up VR's frames (vr_view.busy_note).

No Qt, no FreeCAD, no Coin: unit tested in Fission180Tests/unit/test_vr_room_core.py.
"""

import math

from . import vr_math as m
from . import vr_menus_core

# VR's own things (panels, menus, the number pad, the drawn controllers, the laser, finger tips)
# are drawn in this front part of the depth buffer, the design and the floor in all of it: so
# they are always in front of the design (a panel behind the design is seen where the laser
# takes it: what you see is what you click; review I1) and still hide each other as they
# should (the laser's dot on a panel, a hand in front of a dialog). The design keeps the whole
# depth range: from 5 cm on its depth is past 0.5 with the eye cameras' 2 cm near plane.
UI_DEPTH = (0.0, 0.5)

TRUE_COLOUR = "#3fa9f5"  # Fission blue (theme.DARK "accent"): true size
SCALED_COLOUR = "#ffb000"  # amber: not true size
MAX_DIGITS = 6

# The status display (the scale) on the right controller, in its grip space (OpenXR's grip pose:
# -Z along the handle, where the controller points; +Y over the knuckles; metres): over the
# back of the controller, towards the wrist (the laser starts in front), turned as the left
# controller's palette is (vr_menus_core.PALETTE_FRAME: facing you, leaned 20 degrees towards
# your eyes), so it is read with the controller held the same way (Luca, 2026-12-13: "viewable at
# a more reasonable angle like my left controller"; at 45 degrees he had to tip it forward).
STATUS_HEIGHT = 0.02  # metres: the text's height
STATUS_AT = (0.0, 0.05, 0.045)
LASER_DOT_RADIUS = 0.0024  # metres (was 6 mm)

# The busy note (vr_view.busy_note): while Fission is busy (FreeCAD saving a big design holds the
# window's thread: no VR frame for seconds), the headset keeps showing the last picture; the note
# in it says why (Luca, 2026-12-14: "Closing out of design freezes the whole program"). A card
# NOTE_HEIGHT high, NOTE_DISTANCE in front of the head, a little low, level and facing you.
NOTE_HEIGHT = 0.04  # metres (about 40 cm wide for "Saving a version of Turntable...")
NOTE_DISTANCE = 0.6
NOTE_DROP = 0.08  # metres under the eyes
NOTE_COLOUR = "#101418"  # dark text ...
NOTE_BACKING = "#ffb000"  # ... on amber (SCALED_COLOUR: "something is not as usual")


def scale_text(scale):
    """What the scale label says. "1:1" only for exactly 1.0."""
    s = float(scale)
    if s == 1.0:
        return "1:1"
    if s >= 10.0:
        text = "%d" % int(round(s))
    elif s >= 1.0:
        text = ("%.1f" % s).rstrip("0").rstrip(".")
    else:
        text = "%.2g" % s
        if "e" in text:  # (tiny: never happens within the zoom limits)
            text = "%.4f" % s
    digits = 1
    while float(text) == 1.0 and digits <= MAX_DIGITS:  # never reads as true size
        digits += 1
        text = ("%.*f" % (digits, s)).rstrip("0").rstrip(".")
    if float(text) == 1.0:
        text = repr(s)  # (closer than a millionth: all its digits, still not "1")
    return text + "x"


def scale_label(scale, true_colour=TRUE_COLOUR, scaled_colour=SCALED_COLOUR):
    """(text, colour) of the scale label (the colours: the look's, vr_look)."""
    return scale_text(scale), (true_colour if float(scale) == 1.0 else scaled_colour)


def grid_lines(half=1.0, step=0.1):
    """The floor grid's lines as ((x0, z0), (x1, z1)) in metres around the grid's middle."""
    n = int(round(half / step))
    lines = []
    for i in range(-n, n + 1):
        a = step * i
        lines.append(((a, -half), (a, half)))
        lines.append(((-half, a), (half, a)))
    return lines


def ring_mesh(radius, tube, around=24, sides=8):
    """A ring (a torus) lying flat in the XZ plane around the origin: (points, quads)."""
    points = []
    for i in range(around):
        a = 2.0 * math.pi * i / around
        ca, sa = math.cos(a), math.sin(a)
        for j in range(sides):
            b = 2.0 * math.pi * j / sides
            r = radius + tube * math.cos(b)
            points.append((r * ca, tube * math.sin(b), r * sa))
    faces = []
    for i in range(around):
        i2 = (i + 1) % around
        for j in range(sides):
            j2 = (j + 1) % sides
            faces.append((i * sides + j, i2 * sides + j, i2 * sides + j2, i * sides + j2))
    return points, faces


def ruler(bmin, bmax, gap=20.0, length=100.0):
    """The 10 cm ruler, in the design's millimetres: along the design's X, starting `gap` mm
    right of the design, at its front (lowest Y) and its bottom (lowest Z). ticks: (x along the
    ruler, length) every centimetre, longer at 0, 5 and 10 cm."""
    start = (bmax[0] + gap, bmin[1], bmin[2])
    end = (start[0] + length, start[1], start[2])
    ticks = []
    for i in range(11):
        size = 8.0 if i in (0, 10) else 6.0 if i == 5 else 4.0
        ticks.append((start[0] + length * i / 10.0, size))
    return {"start": start, "end": end, "ticks": ticks, "text": "10 cm"}


def status_pose():
    """Where the status display sits on the right controller: (position, orientation) in the
    grip's space. Its text faces +Z before the turn: turned as the left controller's palette."""
    return STATUS_AT, vr_menus_core.PALETTE_FRAME[1]


def note_pose(head):
    """Where the busy note sits for this head pose ((position), (orientation)): NOTE_DISTANCE
    ahead where the head looks (level), NOTE_DROP under the eyes, its text (facing +Z before the
    turn) turned to face you, upright. Looking straight up or down: ahead of the room's -Z."""
    position, turn = head
    ahead = m.forward(turn)
    flat = (ahead[0], 0.0, ahead[2])
    flat = m.normalized(flat) if m.length(flat) > 1e-6 else (0.0, 0.0, -1.0)
    at = m.add(m.add(tuple(position), m.mul(flat, NOTE_DISTANCE)), (0.0, -NOTE_DROP, 0.0))
    return at, m.between((0.0, 0.0, 1.0), m.mul(flat, -1.0))


def ruler_shown(in_view):
    """The 10 cm ruler beside the design, not in the View workspace (only the bodies there)."""
    return not in_view


def grid_shown(on_floor, in_view):
    """The floor grid is drawn once it is on the floor, and only in the View workspace."""
    return bool(on_floor) and bool(in_view)


def head_light(head_orientation):
    """The light's direction: from the head, a little from above and the right (as the 3D view's
    head light)."""
    return m.normalized(m.qrot(head_orientation, (0.2, -0.3, -1.0)))
