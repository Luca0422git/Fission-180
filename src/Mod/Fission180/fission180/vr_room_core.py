# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR room's pure parts (vr_room.py draws them with Coin).

- the scale label's words: "1:1" in Fission blue ONLY when the world is at exactly true size
  (scale 1.0); any other scale says how big it is ("2.4x", "0.5x") in amber, with as many
  digits as it takes never to read as true size (1.04 is "1.04x", never "1x");
- the floor grid: 2 m x 2 m of 10 cm squares (the size reference on the floor);
- the drawn controllers' ring (our own simple shape, never Meta's models);
- the 10 cm ruler beside the design (in the design's millimetres: it scales with the world, so
  it shows what 10 cm of the design looks like at the scale you see);
- where the scale label floats: above the design's top, over its middle.

No Qt, no FreeCAD, no Coin: unit tested in Fission180Tests/unit/test_vr_room_core.py.
"""

import math

from . import vr_math as m

# VR's own things (panels, menus, the number pad, the drawn controllers, the laser, finger tips)
# are drawn in this front part of the depth buffer, the design and the floor in all of it: so
# they are always in front of the design (a panel behind the design is seen where the laser
# takes it: what you see is what you click; review I1) and still hide each other as they
# should (the laser's dot on a panel, a hand in front of a dialog). The design keeps the whole
# depth range: from 5 cm on its depth is past 0.5 with the eye cameras' 2 cm near plane.
UI_DEPTH = (0.0, 0.5)

TRUE_COLOUR = "#3fa9f5"  # Fission blue (theme.DARK "accent"): true size
SCALED_COLOUR = "#ffb000"  # amber: not true size
LABEL_LIFT = 0.06  # metres between the design's top and the scale label's middle
MAX_DIGITS = 6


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


def box_corners(bmin, bmax):
    return [(x, y, z) for x in (bmin[0], bmax[0]) for y in (bmin[1], bmax[1]) for z in (bmin[2], bmax[2])]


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


def label_spot(world, bmin, bmax):
    """Where the scale label floats (room metres): over the design's middle, LABEL_LIFT above
    its highest corner as the world shows it now."""
    x, y, z = world.position
    if bmin is None or bmax is None:
        return (x, y + LABEL_LIFT, z)
    top = max(world.to_room(c)[1] for c in box_corners(bmin, bmax))
    return (x, top + LABEL_LIFT, z)


def head_light(head_orientation):
    """The light's direction: from the head, a little from above and the right (as the 3D view's
    head light)."""
    return m.normalized(m.qrot(head_orientation, (0.2, -0.3, -1.0)))
