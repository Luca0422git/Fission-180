# SPDX-License-Identifier: LGPL-2.1-or-later
"""Weld corner reliefs, the pure part (no FreeCAD, no Qt; unit tested).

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
sm-more's Corner Closure already carry the bends to the mitre). For Linear and Laser Weld
each bend is then cut directly in the folded part (sheetmetal_weld): a bend laid flat turns
its angle into length (the neutral layer's), so a straight line on the flat is, in the
folded bend, an axial position that changes in proportion to the angle (a helix). Where the
seam starts and ends on each face is where the mitre plane crosses the bend's start and end
lines on that face; the cut goes square through the sheet along the inner of the two faces'
chords, so either face laid flat shows a straight seam.
"""

import math
from .i18n import tr

WELD_SHAPES = ("linear_weld", "arc_weld", "laser_weld")
CUT_WELDS = ("linear_weld", "laser_weld")  # cut into the bends of the closed corner
LABELS = {"linear_weld": tr("Linear Weld"), "arc_weld": tr("Arc Weld"), "laser_weld": tr("Laser Weld")}
SECTION_DEGREES = 15.0  # the cut surface is made of one ruled piece per this much bend


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def plane_crossing(point, direction, plane_point, plane_normal):
    """t where point + t direction meets the plane, None when it runs along it."""
    den = _dot(direction, plane_normal)
    if abs(den) < 1e-12:
        return None
    rel = (plane_point[0] - point[0], plane_point[1] - point[1], plane_point[2] - point[2])
    return _dot(rel, plane_normal) / den


def inner_chord(chords, toward):
    """(start, end) axial positions of the cut: of the faces' chords [(s at the start line, s
    at the end line)], the one farther from the corner at each end (toward: +1 when the corner
    lies at larger axial positions, -1 when at smaller). A cut square through the sheet along
    it leaves every face's seam straight."""
    pick = min if toward > 0 else max
    return pick(c[0] for c in chords), pick(c[1] for c in chords)


def chord_at(chord, angle, sweep):
    """The axial position of the straight seam at `angle` (radians from the bend's start)
    of a bend of `sweep` radians: in proportion, as the flat lays angle out as length."""
    if sweep <= 0:
        return chord[0]
    return chord[0] + (chord[1] - chord[0]) * angle / sweep


def sections(sweep):
    """The angles (radians, 0 .. sweep) of the cut's sections: one every SECTION_DEGREES
    (at least 4 pieces). The cut's surface between two sections is ruled; its pieces lie
    outside the sheet but where they cross it, so only the seam's axial position matters."""
    count = max(4, int(math.ceil(math.degrees(sweep) / SECTION_DEGREES)))
    return [sweep * i / count for i in range(count + 1)]


def laser_round(start_a, start_b, gap):
    """(centre, diameter) of Laser Weld's round where the two seams start (on the sheet's
    face, the two seams' start points start_a and start_b): between them, as wide as they are
    apart (the gap where the mitre crosses the sheet), at least the gap."""
    centre = tuple((start_a[k] + start_b[k]) / 2.0 for k in range(3))
    width = math.sqrt(sum((start_a[k] - start_b[k]) ** 2 for k in range(3)))
    return centre, max(float(gap), width)
