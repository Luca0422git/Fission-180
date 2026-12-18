# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawing dimensions that keep measuring the same edge of the part (pure maths, no FreeCAD).

A drawing dimension points at an element of a view by its number ("Edge6"). When a part
moves (Drive Joints, a joint, a drag, Move) the view is drawn again and its elements are
numbered again: "Edge6" can then be another edge (the bug hunt of 2026-12-18: a 20 mm
dimension read 0). TechDraw only re-attaches to an edge of exactly the old 2D shape, which a
moved part never has. Fission 180 remembers which edge or vertex of which body each
reference shows (its "source"), with where the body stood then; when the body has moved,
the reference goes to the view element the source is seen as now (drawing_track.py).

Elements are compared as `drawing.edge_info` describes them, in the view's unscaled
coordinates: {"kind": "line", "p1", "p2"}, {"kind": "circle" | "arc", "center",
"radius"} (an arc also "ends"), {"kind": "vertex", "point"}.
"""

import json
import math

TOL = 1e-4  # mm on the view (unscaled): the same element drawn again lands on it exactly


def _close(a, b, tol=TOL):
    return math.hypot(a[0] - b[0], a[1] - b[1]) <= tol


def same(seen, wanted, tol=TOL):
    """Is the view element `seen` the projection `wanted` (both element descriptions)?"""
    if seen is None or wanted is None:
        return False
    a, b = seen.get("kind"), wanted.get("kind")
    if b == "line":
        if a != "line":
            return False
        p, q = seen["p1"], seen["p2"]
        r, s = wanted["p1"], wanted["p2"]
        return (_close(p, r, tol) and _close(q, s, tol)) or (_close(p, s, tol) and _close(q, r, tol))
    if b in ("circle", "arc"):
        if a not in ("circle", "arc") or (a == "circle") != (b == "circle"):
            return False
        if not _close(seen["center"], wanted["center"], tol):
            return False
        if abs(seen["radius"] - wanted["radius"]) > tol:
            return False
        ends = wanted.get("ends")
        if b == "arc" and ends and seen.get("ends"):
            e, f = seen["ends"], ends
            return (_close(e[0], f[0], tol) and _close(e[1], f[1], tol)) or (
                _close(e[0], f[1], tol) and _close(e[1], f[0], tol)
            )
        return True
    if b == "vertex":
        return a == "vertex" and _close(seen["point"], wanted["point"], tol)
    return False


def find(elements, wanted, tol=TOL):
    """Names of the view elements [(name, description)] that are the projection `wanted`."""
    return [name for name, info in elements if same(info, wanted, tol)]


def degenerate(wanted, tol=TOL):
    """A projection that is no element of the view (a line seen end on, a zero circle)."""
    if wanted is None:
        return True
    if wanted["kind"] == "line":
        return _close(wanted["p1"], wanted["p2"], tol)
    if wanted["kind"] in ("circle", "arc"):
        return wanted["radius"] <= tol
    return False


def same_place(a, b, tol=1e-7):
    """Two placements stored as [x, y, z, q0, q1, q2, q3] are the same (a quaternion and
    its negative are one rotation)."""
    if not a or not b or len(a) != 7 or len(b) != 7:
        return False
    if any(abs(x - y) > tol for x, y in zip(a[:3], b[:3])):
        return False
    q, r = a[3:], b[3:]
    return all(abs(x - y) <= tol for x, y in zip(q, r)) or all(
        abs(x + y) <= tol for x, y in zip(q, r)
    )


def encode(body, element, kind, size, place, flip=None):
    """The stored source of one reference. flip: the view draws the line from the source's
    second end to its first (TechDraw matches a line by its ends in order)."""
    found = {"body": body, "element": element, "kind": kind, "size": size, "place": list(place)}
    if flip is not None:
        found["flip"] = bool(flip)
    return json.dumps(found, sort_keys=True)


def flipped(seen, wanted):
    """True when the view's line `seen` runs the other way from the projection `wanted`."""
    if seen is None or wanted is None or seen.get("kind") != "line" or wanted.get("kind") != "line":
        return None
    a = (seen["p2"][0] - seen["p1"][0], seen["p2"][1] - seen["p1"][1])
    b = (wanted["p2"][0] - wanted["p1"][0], wanted["p2"][1] - wanted["p1"][1])
    return a[0] * b[0] + a[1] * b[1] < 0


def decode(text):
    """The source stored by encode(), or None (an empty or unreadable entry)."""
    if not text:
        return None
    try:
        found = json.loads(text)
    except ValueError:
        return None
    if not isinstance(found, dict) or not found.get("body") or not found.get("element"):
        return None
    return found
