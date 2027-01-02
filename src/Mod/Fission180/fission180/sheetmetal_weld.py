# SPDX-License-Identifier: LGPL-2.1-or-later
"""Weld corner reliefs (Linear Weld, Arc Weld, Laser Weld) in the folded part. FreeCAD side,
no Qt; the maths and the reading of Fusion's shapes are in sheetmetal_weld_core.

Both places that close a 2-bend corner call weld_corners():

* an edge Flange whose corners are mitred (sheetmetal_flange.compute), with the rule's 2-bend
  Relief Shape or the flange's own Corner Relief override;
* a Corner Closure step (sheetmetal_corner.closure_shape) whose Relief is a weld shape.

Their corners already carry the bends to the mitre (the Arc Weld's seam). For Linear and
Laser Weld each of the corner's two bends gets a cutting tool built in the folded part: a
shell around the bend's axis from just inside to just outside the sheet, from the straight
seam (an axial position in proportion to the angle: weld_core.chord_at) out past the mitre,
kept on the bend's own side of the gap; Laser Weld adds a round through the sheet where the
seams start. One cut of the part with every corner's tools. (The first version laid the part
flat, cut there and folded the cut back: about 1 s a corner; this is about 0.1 s.)
"""

import math

import FreeCAD as App

from . import log, sheetmetal_bend as sb, sheetmetal_weld_core as core
from . import merge_faces
from .i18n import tr

V = App.Vector
RULED = False  # the tool's sides between sections: one smooth surface (6 faces a tool: the cut
# is a quarter faster than with flat pieces, and the flat's seams are one edge each)


class WeldError(ValueError):
    """A weld corner that cannot be made, with the reason in plain words."""


def _bends_near(solid, point, normal, reach):
    """[(centre, axis, [faces])]: the bends (cylindrical faces grouped by axis) whose axis is
    square to `normal` and passes within reach of point, nearest first."""
    import Part

    groups = []
    for face in solid.Faces:
        surface = face.Surface
        if not isinstance(surface, Part.Cylinder):
            continue
        axis = sb.unit(V(surface.Axis))
        if abs(axis.dot(normal)) > 1e-6:
            continue
        centre = V(surface.Center)
        rel = point - centre
        if (rel - axis * rel.dot(axis)).Length > reach:
            continue
        for g_centre, g_axis, faces in groups:
            off = centre - g_centre
            if (
                abs(abs(axis.dot(g_axis)) - 1.0) < 1e-9
                and (off - g_axis * off.dot(g_axis)).Length < 1e-6
            ):
                faces.append(face)
                break
        else:
            groups.append((centre, axis, [face]))

    def distance(group):
        rel = point - group[0]
        return (rel - group[1] * rel.dot(group[1])).Length

    groups.sort(key=distance)
    return groups


def _bend_frame(solid, centre, axis, faces, normal, point):
    """(start direction, turn, angle, inner radius, seam point, seam normal) of a bend: its
    radial direction where it starts (toward the sheet it is bent from), the way it turns
    (+1 / -1 about axis), its angle, its inner radius and the plane of its end at this corner
    (the end face nearest the corner, outward normal). Raises WeldError."""
    import Part

    radials = []
    for face in faces:
        for vertex in face.Vertexes:
            rel = vertex.Point - centre
            rel = rel - axis * rel.dot(axis)
            if rel.Length > 1e-9:
                radials.append(sb.unit(rel))
    starts = [r for r in radials if abs(abs(r.dot(normal)) - 1.0) < 1e-6]
    if not starts:
        raise WeldError(tr("the bend at the corner does not start from the sheet"))
    rho0 = starts[0]
    best = 0.0
    for r in radials:
        ang = math.atan2(axis.dot(rho0.cross(r)), rho0.dot(r))
        if abs(ang) > abs(best):
            best = ang
    if abs(best) < 1e-6:
        raise WeldError(tr("the bend at the corner has no angle"))
    radius = min(f.Surface.Radius for f in faces)
    seam = None
    for face in faces:
        for edge in face.Edges:
            for other in solid.ancestorsOfType(edge, Part.Face):
                if not isinstance(other.Surface, Part.Plane):
                    continue
                n = V(other.normalAt(0, 0))
                if abs(n.dot(axis)) < 1e-3:
                    continue  # a face along the bend (the wall or the sheet), not its end
                d = other.distToShape(Part.Vertex(point))[0]
                if seam is None or d < seam[2]:
                    seam = (V(other.Vertexes[0].Point), sb.unit(n), d)
    if seam is None:
        raise WeldError(tr("the bend's end at the corner was not found"))
    return rho0, (1.0 if best > 0 else -1.0), abs(best), radius, seam[0], seam[1]


def _turned(axis, rho0, sign, angle):
    return App.Rotation(axis, math.degrees(sign * angle)).multVec(rho0)


def _bend_tool(centre, axis, frame, thickness, mid_point, mid_normal):
    """The cutting tool of one bend (see the module), ending on the plane halfway between the
    corner's two bends (mid_point, mid_normal: either way), and its seam's start on the bend's
    inside face (for Laser Weld)."""
    import Part

    rho0, sign, sweep, radius, plane_point, plane_normal = frame
    chords = []
    for r in (radius, radius + thickness):
        ends = []
        for angle in (0.0, sweep):
            p = centre + _turned(axis, rho0, sign, angle) * r
            t = core.plane_crossing(tuple(p), tuple(axis), tuple(plane_point), tuple(plane_normal))
            if t is None:
                raise WeldError(tr("the bend's end runs along the bend"))
            ends.append(t)
        chords.append(tuple(ends))
    toward = 1.0 if plane_normal.dot(axis) > 0 else -1.0
    chord = core.inner_chord(chords, toward)
    angles = core.sections(sweep)
    # the tool's sides between two sections are flat: they cut corners off the cylinders,
    # so they start far enough inside and outside the sheet to cover it all the same
    half_step = 0.5 * (angles[1] - angles[0])
    margin = 0.02 + 1.5 * (radius + thickness) * (1.0 - math.cos(half_step))
    r1, r2 = max(0.0, radius - margin), radius + thickness + margin
    wires = []
    for angle in angles:
        s = core.chord_at(chord, angle, sweep)
        d = _turned(axis, rho0, sign, angle)
        q = []
        for r in (r1, r2):
            base = centre + d * r
            far = core.plane_crossing(tuple(base), tuple(axis), tuple(mid_point), tuple(mid_normal))
            if far is None or toward * (far - s) <= 0:
                raise WeldError(tr("the seam lies beyond the middle of the gap"))
            q.append((base + axis * s, base + axis * far))
        pts = [q[0][0], q[1][0], q[1][1], q[0][1]]
        wires.append(Part.makePolygon(pts + pts[:1]))
    tool = Part.makeLoft(wires, True, RULED)
    start = centre + rho0 * radius + axis * chords[0][0]
    return tool, start


def corner_tools(solid, corner, thickness):
    """The cutting tools of one Linear / Laser Weld corner (a list). Raises WeldError."""
    import Part

    point = V(corner["point"])
    normal = sb.unit(V(corner["normal"]))
    reach = 8.0 * thickness + 20.0
    groups = _bends_near(solid, point, normal, reach)
    if len(groups) < 2:
        raise WeldError(tr("the two bends of the corner were not found"))
    (ca, aa, fa), (cb, ab, fb) = groups[0], groups[1]
    if abs(aa.dot(ab)) > 1.0 - 1e-6:
        raise WeldError(tr("the two bends nearest the corner are parallel"))
    frame_a = _bend_frame(solid, ca, aa, fa, normal, point)
    frame_b = _bend_frame(solid, cb, ab, fb, normal, point)
    # each bend's tool stays on its own side of the gap: it ends on the plane halfway between
    # the two bends' end faces
    pa, na = frame_a[4], frame_a[5]
    pb = frame_b[4]
    half = 0.5 * (pb - pa).dot(na)
    mid = pa + na * half
    # a quarter of the half gap short of the middle (empty there): two tools touching face to
    # face make the cut twice as slow
    short = na * (0.25 * half)
    tool_a, start_a = _bend_tool(ca, aa, frame_a, thickness, mid - short, na)
    tool_b, start_b = _bend_tool(cb, ab, frame_b, thickness, mid + short, na)
    tools = [tool_a, tool_b]
    if corner["shape"] == "laser_weld":
        centre, diameter = core.laser_round(tuple(start_a), tuple(start_b), corner["gap"])
        c = V(*centre)
        side = 1.0 if (ca - c).dot(normal) > 0 else -1.0
        base = c - normal * side * (2.0 * thickness)
        tools.append(Part.makeCylinder(diameter / 2.0, 4.0 * thickness, base, normal * side))
    return [t for t in tools if not t.isNull() and t.Volume > 1e-12]


def weld_corners(solid, corners, thickness, k_factor=None):
    """The solid with its Linear / Laser Weld corners cut (Arc Weld corners are the mitred
    corner as it is). corners: dicts with point (V: the corner, near where its two bends
    start), normal (V: square to the sheet the two flanges are bent from), shape (a weld
    shape key) and gap (mm, the seam's width). k_factor is not needed (kept for callers).
    Raises WeldError."""
    todo = [c for c in corners if c.get("shape") in core.CUT_WELDS]
    if not todo:
        return solid
    tools = []
    for corner in todo:
        tools.extend(corner_tools(solid, corner, thickness))
    if not tools:
        return solid
    try:
        out = solid.cut(tools)
    except Exception as exc:
        raise WeldError(tr("the seam could not be cut ({error})", error=str(exc)))
    kept = [s for s in out.Solids if s.Volume > 1e-3 * thickness**3]
    if len(kept) != 1:
        raise WeldError(tr("the seam would split the part into {count} pieces", count=len(kept)))
    out = kept[0]
    taken = solid.Volume - out.Volume
    if taken < 1e-9:
        raise WeldError(tr("the seam could not be cut (nothing was taken)"))
    try:
        out = merge_faces.refined(out)
    except Exception:
        pass
    log("weld corners: %d cut, %.4f mm3 taken from the bends" % (len(todo), taken))
    from .sheetmetal_relief import unnamed

    return unnamed(out)  # names after throw-away tools change at every recompute
