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
import re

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


ROUND = ("circle", "arc")


def kin(seen, was):
    """Two descriptions of the same kind of element (a circle cut into an arc is one)."""
    if seen is None or was is None:
        return False
    a, b = seen.get("kind"), was.get("kind")
    return a == b or (a in ROUND and b in ROUND)


def changed_into(elements, was, tol=TOL):
    """The one element that lies on `was` and is only longer, shorter (a line), or bigger,
    smaller (round, the same centre); None when there is none, or a line was cut in pieces."""
    hits = []
    for name, info in elements:
        if not kin(info, was):
            continue
        if was["kind"] in ROUND:
            if _close(info["center"], was["center"], tol):
                hits.append((abs(info["radius"] - was["radius"]), name))
            continue
        if was["kind"] != "line":
            return None
        (x1, y1), (x2, y2) = was["p1"], was["p2"]
        length = math.hypot(x2 - x1, y2 - y1)
        if length <= tol:
            return None
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        ends = [(p[0] - x1, p[1] - y1) for p in (info["p1"], info["p2"])]
        if any(abs(dx * uy - dy * ux) > tol for dx, dy in ends):
            continue
        t = sorted(dx * ux + dy * uy for dx, dy in ends)
        if min(t[1], length) - max(t[0], 0.0) > tol:
            hits.append(((round(t[0], 3), round(t[1], 3)), name))
    if not hits:
        return None
    if was["kind"] == "line" and len({key for key, _n in hits}) > 1:
        return None
    return min(hits)[1]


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


KNOWN_BY = ("root", "geo", "count", "rec")  # what tells the element apart (identify())


def encode(body, element, kind, size, place, flip=None, **known):
    """The stored source of one reference. flip: the view draws the line from the source's
    second end to its first (TechDraw matches a line by its ends in order). known: what tells
    the element apart from the part's others once its number changed (KNOWN_BY)."""
    found = {"body": body, "element": element, "kind": kind, "size": size, "place": list(place)}
    if flip is not None:
        found["flip"] = bool(flip)
    for key in KNOWN_BY:
        if known.get(key) is not None:
            found[key] = known[key]
    return json.dumps(found, sort_keys=True)


# -- which element of the part it is, once the part has other steps ---------------------------
# "Edge7" is a number: with a boss added, "Edge7" was the boss's circle and the hole's 10 mm
# dimension said 6 (drawings bug hunt 2026-12-21). FreeCAD also names an element by its
# history ("Edge3;:M;CUT;:H-8db:7,E;:H8db,E;:H8dc,E"): each step that leaves it alone only adds
# ":H<step>,E", so without those the name stays the same whatever steps come before or after.
_PASSED = re.compile(r"^:H[0-9a-f]+,[A-Z]$")


def root(mapped):
    """An element's history name without the steps that left it as it was ("" for none).
    (The first mark, right after the name, says whose element it was: it stays.)"""
    parts = (mapped or "").split(";")
    if not parts[0]:
        return ""
    return ";".join(p for i, p in enumerate(parts) if i < 2 or not _PASSED.match(p))


def by_root(wanted, roots):
    """The name of the one element of `roots` {name: root()} that is `wanted`, or what a
    later step made of it (trimmed by a fillet), or what it was before a step that is gone;
    None when there is none, or several (an edge cut in two)."""
    if not wanted:
        return None
    hits = [name for name, r in roots.items() if r == wanted]
    if hits:
        return hits[0] if len(hits) == 1 else None
    hits = [name for name, r in roots.items() if r.startswith(wanted + ";:M")]
    if hits:
        return hits[0] if len(hits) == 1 else None
    hits = [name for name, r in roots.items() if r and wanted.startswith(r + ";:M")]
    return hits[0] if len(hits) == 1 else None


def same_numbers(a, b, tol=1e-6):
    """Two lists of numbers (an element's place in its part) are the same."""
    return bool(a) and bool(b) and len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


# What a dimension of each kind can measure (TechDraw reports "2d reference is a Line" on
# every update for a diameter whose reference is a line now).
LENGTHS = ("Distance", "DistanceX", "DistanceY")


def corners_do(dim_type, kinds):
    """A length along one straight edge can be taken between the edge's two corners when the
    edge itself is gone (cut in two by a notch): the same length."""
    return dim_type in LENGTHS and list(kinds) == ["line"]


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
