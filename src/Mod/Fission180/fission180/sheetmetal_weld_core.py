# SPDX-License-Identifier: LGPL-2.1-or-later
"""Weld corner reliefs, the pure 2D part (no FreeCAD, no Qt; unit tested).

Fusion's 2-bend corner relief shapes include three "weld" corners: Linear Weld, Arc Weld and
Laser Weld (research fusion-sheet-metal.md 3.1 and 4.6: the rule's Relief Shape, the
Flange's Corner Relief override and Corner Closure's Relief). They are closed corners: the
two bends run on to the corner and meet there with the Miter/Rip/Seam Gap between them, so
the seam can be welded. They differ in the shape of the seam on the flat pattern:

* Arc Weld: the two bends are cut on the corner's mitre plane (gap / 2 either side of the
  bisector). Laid flat, each bend's end is a curve ("two splines separated by the gap",
  A[R1]); in the folded part the seam is the mitre itself.
* Linear Weld: each bend's end is a straight line on the flat, from where its bend starts at
  the corner to where its wall's mitre begins ("straight edges that close to the gap",
  G(Inv)); folded, the seam is open a little in the middle of the bends (a weld fills it).
* Laser Weld: Linear Weld's straight seams, and where they start (the inner corner of the two
  bends) a round of the gap's diameter tangent to both ("a tangent arc sized to the gap",
  G(Inv)), so the cut has no sharp inside point.

Fission 180 builds every weld corner from the Arc Weld (sm-forming's mitred flanges and
sm-more's Corner Closure already carry the bends to the mitre) and, for Linear and Laser,
cuts the difference on the flat and folds it back (sm-flat's refold). This module finds that
cut from the flat's outline in the frame of the corner: origin where the two bend centre
lines cross, x along bend a's centre line.
"""

import math

WELD_SHAPES = ("linear_weld", "arc_weld", "laser_weld")
CUT_WELDS = ("linear_weld", "laser_weld")  # cut on the flat and folded back
LABELS = {"linear_weld": "Linear Weld", "arc_weld": "Arc Weld", "laser_weld": "Laser Weld"}


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _len(v):
    return math.hypot(v[0], v[1])


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def distance_to_line(p, a, d):
    """Distance from p to the line through a with direction d (any length)."""
    n = _len(d)
    if n < 1e-12:
        return _len(_sub(p, a))
    return abs(_cross(_sub(p, a), d)) / n


def line_crossing(a, da, b, db):
    """Where the lines a + s da and b + t db cross, None when parallel."""
    den = _cross(da, db)
    if abs(den) < 1e-12:
        return None
    s = _cross(_sub(b, a), db) / den
    return (a[0] + da[0] * s, a[1] + da[1] * s)


def find_seam(edges, start, end, direction, near, reach, tol=1e-3):
    """The seam of one bend at the corner: (on the start line, on the end line), the two
    ends of the flat outline's edge that runs across the bend's zone (from its start line
    to its end line) within `reach` of `near`, or None.

    edges: [(p, q)] the outline edges' end points (2D); start / end: a point on the bend's
    start / end line; direction: the lines' direction."""
    best = None
    for p, q in edges:
        for a, b in ((p, q), (q, p)):
            if distance_to_line(a, start, direction) > tol:
                continue
            if distance_to_line(b, end, direction) > tol:
                continue
            da, db = _len(_sub(a, near)), _len(_sub(b, near))
            if da > reach or db > reach:
                continue
            score = da + db
            if best is None or score < best[0]:
                best = (score, a, b)
    return None if best is None else (best[1], best[2])


def dedupe(points, tol=1e-6):
    """The polygon's points without repeats next to each other (the first and last too)."""
    out = []
    for p in points:
        if not out or _len(_sub(p, out[-1])) > tol:
            out.append(tuple(p))
    while len(out) > 1 and _len(_sub(out[0], out[-1])) <= tol:
        out.pop()
    return out


def polygon_area(points):
    """Signed area (counter-clockwise positive)."""
    total = 0.0
    for i in range(len(points)):
        a, b = points[i], points[(i + 1) % len(points)]
        total += a[0] * b[1] - b[0] * a[1]
    return total / 2.0


def weld_cut(seam_a, seam_b, vertex, kind, gap):
    """What Linear / Laser Weld cut from the flat at one corner (2D, corner frame):
    (polygon, circle). polygon: the region between the two bends' straight chords (seam
    start to seam end) and the corner where both bends start; cutting it leaves each bend's
    end straight. circle: (centre, diameter) of Laser Weld's round where the seams start,
    else None. seam_a / seam_b: (start point, end point) from find_seam; vertex: where the
    two bends' start lines cross. Raises ValueError for another kind."""
    if kind not in CUT_WELDS:
        raise ValueError("%s is not cut on the flat" % LABELS.get(kind, kind))
    va, pa = seam_a
    vb, pb = seam_b
    polygon = dedupe([va, pa, pb, vb, vertex])
    if len(polygon) < 3 or abs(polygon_area(polygon)) < 1e-12:
        polygon = None
    circle = None
    if kind == "laser_weld":
        width = _len(_sub(va, vb))
        size = max(float(gap), width)
        if size > 1e-6:
            centre = ((va[0] + vb[0]) / 2.0, (va[1] + vb[1]) / 2.0)
            circle = (centre, size)
    return polygon, circle

