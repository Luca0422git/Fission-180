# SPDX-License-Identifier: LGPL-2.1-or-later
"""Selection rules inside an open sketch (no FreeCAD, no Qt: unit tested).

Fusion (Autodesk Community and Fusion's sketch course "Selecting sketch chained
entities"): a double-click on a sketch curve selects the chain of curves joined to it
end to end, without a window selection. Fission 180's rule: every curve reachable from the
clicked one through shared end points (branches too), of the same kind as the clicked
curve (normal, construction or projected: Guess, a construction line touching a profile
is not part of the profile's chain). A closed curve (circle, ellipse, closed spline) is
a chain of its own.

A box drag in the sketch (FreeCAD's own window / crossing box): Fusion's modifiers, the
same as on the part (parity/selection.md): a plain box replaces the selection, Shift adds,
Ctrl adds what was not selected and removes what was.

A click on a curve, point or dimension (Autodesk "Selection in Fusion", the book parity
report of 2026-11-10): a plain click makes it the selection, replacing what was selected;
Ctrl adds what was not selected and removes what was; Shift only adds. FreeCAD's sketch
toggles on every click, whatever the keys (a plain click on a second curve added it). While
a command collects curves (Rectangular Pattern waiting for its curves and Enter) a plain
click adds, as in Fusion's selection boxes.
"""

import math

TOL = 1e-6


def _close(a, b, tol):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


def _cell(point, size):
    """The grid cell an end point falls in, or None when it has none: not a finite number, or
    so far out that rounding could put it two cells away from a point within the tolerance."""
    try:
        x, y = point[0] / size, point[1] / size
        if abs(x) < 1e15 and abs(y) < 1e15:
            return math.floor(x), math.floor(y)
    except Exception:
        pass
    return None


def chain(curves, start, tol=TOL):
    """The keys of the chain of `start`, in the order they are reached (start first).

    curves: {key: (kind, ends)}; ends: the (x, y) end points of an open curve, [] for a
    closed one. Only curves of start's kind join the chain."""
    if start not in curves:
        return []
    kind, _ends = curves[start]
    # A reached curve is tested only against the curves with an end point in the grid cells
    # round its own end points (testing every curve of the sketch for each reached one took
    # 1.5 s for a 2,000-curve outline). The cells are twice the tolerance wide, so two end
    # points within the tolerance lie in the same or neighbouring cells. The curves found are
    # added in the order of `curves`, as when every curve was tested.
    size = 2.0 * tol if tol > 0 else 1.0
    order = {}  # the curves that can join, with their place in `curves`
    cells = {}
    for place, (key, (other_kind, other_ends)) in enumerate(curves.items()):
        if other_kind != kind or not other_ends:
            continue
        order[key] = place
        for point in other_ends:
            cells.setdefault(_cell(point, size), []).append(key)
    nowhere = cells.get(None, [])  # (an end point with no cell: tested against every curve)
    found = [start]
    seen = {start}
    frontier = [start]
    while frontier:
        nxt = []
        for key in frontier:
            ends = curves[key][1]
            if not ends:
                continue
            near = set(nowhere)
            for point in ends:
                cell = _cell(point, size)
                if cell is None:
                    near = order
                    break
                cx, cy = cell
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        near.update(cells.get((cx + dx, cy + dy), ()))
            for other in sorted(near, key=order.__getitem__):
                if other in seen:
                    continue
                if any(_close(a, b, tol) for a in ends for b in curves[other][1]):
                    seen.add(other)
                    found.append(other)
                    nxt.append(other)
        frontier = nxt
    return found


def box_plan(shift, ctrl):
    """What a box drag does with the selection: "replace", "add" or "toggle"."""
    if ctrl:
        return "toggle"
    if shift:
        return "add"
    return "replace"


def toggled(before, boxed):
    """Ctrl + box: what was selected and not boxed, plus what was boxed and not selected
    (in a stable order: the old ones first)."""
    boxed_set = set(boxed)
    before_set = set(before)
    return [k for k in before if k not in boxed_set] + [k for k in boxed if k not in before_set]


def click_plan(shift, ctrl, collecting):
    """What a click on something does with the selection: "replace", "add" or "toggle"."""
    if ctrl:
        return "toggle"
    if shift:
        return "add"
    return "toggle" if collecting else "replace"


def after_click(before, clicked, plan):
    """The selection after a click: `before` what was selected when the button went down,
    `clicked` what the click was on (one curve or point; several dimensions drawn on one
    another), in a stable order (what stays first)."""
    clicked = list(dict.fromkeys(clicked))
    if plan == "replace":
        return clicked
    if plan == "add":
        return list(before) + [k for k in clicked if k not in before]
    return toggled(before, clicked)
