# SPDX-License-Identifier: LGPL-2.1-or-later
"""How far apart the lines of an open sketch's adaptive grid are in VR (vr_grid.py): plain
numbers, no Qt, no FreeCAD (the unit tests load it alone).

FreeCAD's adaptive sketch grid (ViewProviderGridExtension::computeGridSize) has the spacing
base x sub^n that keeps two lines at least `threshold` screen pixels apart. In VR nothing is on
a screen: the lines are kept GAP_MIN_M apart in the room instead, so the grid gets finer as the
design is zoomed up and coarser as it is made small, as on the desktop."""

import math

# two lines of a new grid are at least this far apart in the room (10 mm lines at true size; never
# nearer than a snap reaches, so a point on a crossing is not pulled to the next line)
GAP_MIN_M = 0.010
KEEP = 0.8  # the grid shown is kept down to this part of GAP_MIN_M (no flicker at the limit)
# a sketch's two axis lines run this far in the room beyond its origin and the laser: a little past
# the grid (about 0.3 m each way), not through the whole room
AXIS_REACH_M = 0.6
FILL = 0.6  # how much of FreeCAD's range for a spacing the grid's camera uses (over 1 / sub, up to 1)


def spacing(scale, base, sub, shown=None):
    """The spacing (the design's mm) at the world's `scale` (1.0: true size): the smallest
    base x sub^n whose lines are GAP_MIN_M apart in the room. shown: the spacing on show, kept
    while it still fits. None when a number makes no sense."""
    try:
        scale, base = float(scale), float(base)
        sub = int(sub)
        if not (scale > 0.0 and base > 0.0 and math.isfinite(scale) and math.isfinite(base)):
            return None
    except (TypeError, ValueError):
        return None
    sub = 10 if sub <= 1 else sub  # (as FreeCAD)
    least = GAP_MIN_M * 1000.0 / scale
    if shown and KEEP * least <= shown < least * sub:
        ratio = math.log(shown / base) / math.log(sub)
        if abs(ratio - round(ratio)) < 1e-6:  # (still one of this grid's spacings)
            return shown
    return base * sub ** math.ceil(math.log(least / base) / math.log(sub) - 1e-9)


def camera_span(step, width_px, height_px, threshold):
    """The size (mm) of the longer side of the view for which FreeCAD's sum gives `step`, or None."""
    count = int(max(width_px, height_px) / max(int(threshold), 1))
    if count <= 0 or not step or step <= 0:
        return None
    return step * count * FILL


def axis_box(scale, spot=None, shown=None):
    """How far a sketch's two axis lines run at the world's `scale`: (x0, x1, y0, y1) in the
    design's mm. AXIS_REACH_M of the room beyond the sketch's origin, and beyond `spot` (where the
    laser meets the sketch, or None). shown: the box on show, kept while it still reaches half as
    far and is not twice too long. None when a number makes no sense."""
    try:
        reach = AXIS_REACH_M * 1000.0 / float(scale)
        x, y = (float(spot[0]), float(spot[1])) if spot is not None else (0.0, 0.0)
        if not all(math.isfinite(n) for n in (reach, x, y)) or reach <= 0.0:
            return None
    except (TypeError, ValueError, ZeroDivisionError):
        return None

    def box(far):
        return (min(0.0, x) - far, max(0.0, x) + far, min(0.0, y) - far, max(0.0, y) + far)

    if shown is not None:
        near, wide = box(0.5 * reach), box(reach)
        if (shown[0] <= near[0] and shown[1] >= near[1] and shown[2] <= near[2] and shown[3] >= near[3]
                and shown[1] - shown[0] <= 2.0 * (wide[1] - wide[0])
                and shown[3] - shown[2] <= 2.0 * (wide[3] - wide[2])):
            return shown
    return box(reach)
