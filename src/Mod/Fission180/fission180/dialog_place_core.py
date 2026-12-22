# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a dialog dragged by its title may stand (dialog_place.py): numbers only, unit tested."""

NEAR = 24  # px from its usual place within which it goes back to it
LEAST_HEIGHT = 160  # px of the panel that always show (the title, OK, a first value)


def place(home, area, at):
    """(x, y, width, height) for the panel put at `at` (x, y) in the 3D view's area. home: where
    FreeCAD puts it; area: (x, y, width, height). Pure numbers (unit tests)."""
    x, y, w, h = home
    if at is None or max(abs(at[0] - x), abs(at[1] - y)) <= NEAR:
        return home
    left, top, wide, high = area
    bottom = y + h
    new_x = max(left, min(at[0], left + wide - w))
    new_y = max(top, min(at[1], bottom - min(LEAST_HEIGHT, h)))
    return new_x, new_y, w, bottom - new_y
