# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of a dragged arrow's snap (drag_snap.py). Pure logic, no FreeCAD."""

from .extrude_to_face_core import WHAT, length_text

PARALLEL = 1e-6  # 1 - |cos| below this: parallel
FLAT = 1e-4  # mm: heights this close are one height; a snap this close to 0 is no snap


def words(what, value):
    """ "Up to the edge: 12.5 mm"."""
    return "Up to %s: %s" % (WHAT.get(what, "the face"), length_text(value))


def one_height(values):
    """The one height of an edge's points, or None when it climbs."""
    values = list(values)
    if not values or max(values) - min(values) > FLAT:
        return None
    return sum(values) / len(values)


def clean(value):
    """The kernel's dust off a height (7.999999999997 is 8); a real 8.1234567 stays."""
    near = round(float(value), 6)
    return near if abs(near - value) < 1e-7 else float(value)


def reachable(what, level, raw):
    """May the arrow, dragged to `raw`, jump to a thing at `level`? Never to where it started
    (0). A corner, an edge or a point is aimed at, so it always may. A face fills much of the
    screen behind the arrow, so only one on the side the arrow is pulled to counts: pulling a
    boss up from its plate must not throw it down onto the plate the mouse passes over."""
    if abs(level) <= FLAT:
        return False
    if what in ("face", "plane"):
        return level * raw > 0
    return True
