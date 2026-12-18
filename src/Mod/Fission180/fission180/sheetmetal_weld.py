# SPDX-License-Identifier: LGPL-2.1-or-later
"""Weld corner reliefs (Linear Weld, Arc Weld, Laser Weld) in the folded part. FreeCAD side,
no Qt; the 2D maths and the reading of Fusion's shapes are in sheetmetal_weld_core.

Both places that close a 2-bend corner call weld_corners():

* an edge Flange whose corners are mitred (sheetmetal_flange.compute), with the rule's 2-bend
  Relief Shape or the flange's own Corner Relief override;
* a Corner Closure step (sheetmetal_corner.closure_shape) whose Relief is a weld shape.

Their corners already carry the bends to the mitre (the Arc Weld's seam). For Linear and
Laser Weld the part is laid flat once (sm-flat's unfolder), every corner's cut is made on the
flat (weld_core.weld_cut) and the cuts are folded back onto the bends (sm-flat's refold), so
the folded part and its flat pattern hold the same corner.
"""

import FreeCAD as App

from . import log, sheetmetal_bend as sb, sheetmetal_weld_core as core

V = App.Vector


class WeldError(ValueError):
    """A weld corner that cannot be made, with the reason in plain words."""


def _sheet_faces(solid, normal, thickness):
    """[(name, face)] of the sheet's wide flat faces square to `normal`, largest first."""
    found = []
    for i, face in enumerate(solid.Faces, start=1):
        if not sb.is_plane(face) or abs(abs(sb.plane_normal(face).dot(normal)) - 1.0) > 1e-6:
            continue
        if not sb.face_thickness(solid, face, thickness):
            continue
        found.append(("Face%d" % i, face))
    found.sort(key=lambda item: -item[1].Area)
    return found


def _flat_face(flat, normal, plane_point):
    """The laid-flat solid's face in the stationary plane (through plane_point)."""
    best = None
    for face in flat.Faces:
        if not sb.is_plane(face) or abs(abs(sb.plane_normal(face).dot(normal)) - 1.0) > 1e-6:
            continue
        if abs((face.Vertexes[0].Point - plane_point).dot(normal)) > 1e-4:
            continue
        if best is None or face.Area > best.Area:
            best = face
    return best


def _lay_flat(solid, normal, thickness, k_factor):
    """[(result, face)] of the unfolder from the sheet's two largest faces square to normal
    (its two sides, when both lay flat), or raises WeldError with the reason."""
    from . import sheetmetal_unfold as uf

    reason = "no flat sheet square to the corner"
    found = []
    for name, face in _sheet_faces(solid, normal, thickness)[:2]:
        try:
            found.append((uf.unfold(solid, name, k_factor), face))
        except uf.UnfoldError as exc:
            reason = str(exc)
    if not found:
        raise WeldError("the part could not be laid flat (%s)" % reason)
    # the flat lies its stationary side's outline through the whole thickness: the cut is
    # made on the larger one (where a mitre is bevelled, the side whose seams reach
    # further), so it holds the material of both sides it must take away
    found.sort(key=lambda item: -item[0].shape.Volume)
    return found


def _corner_cut(face, corner, bend_a, bend_b, flat, thickness):
    """(polygon, circle) of weld_core.weld_cut on one face of the flat (2D, corner frame)."""
    edges = []
    for edge in face.Edges:
        if len(edge.Vertexes) == 2:
            edges.append((flat(edge.Vertexes[0].Point), flat(edge.Vertexes[1].Point)))
    reach = 0.0
    for bend in (bend_a, bend_b):
        width = (bend.end[0] - bend.start[0]).Length
        reach = max(reach, 3.0 * width + 4.0 * thickness + float(corner["gap"]))
    seams = []
    for bend in (bend_a, bend_b):
        seam = core.find_seam(
            edges,
            flat(bend.start[0]),
            flat(bend.end[0]),
            flat(bend.centre[1] - bend.centre[0], False),
            (0.0, 0.0),
            reach,
        )
        if seam is None:
            raise WeldError("the bends' seam at the corner was not found on the flat")
        seams.append(seam)
    vertex = core.line_crossing(
        flat(bend_a.start[0]),
        flat(bend_a.centre[1] - bend_a.centre[0], False),
        flat(bend_b.start[0]),
        flat(bend_b.centre[1] - bend_b.centre[0], False),
    )
    if vertex is None:
        raise WeldError("the two bends do not meet at the corner")
    return core.weld_cut(seams[0], seams[1], vertex, corner["kind"], corner["gap"]), reach


def _zones(bends, normal, low, height, big):
    """The two bends' zones on the flat as one solid (strips between their start and end
    lines, long past the corner)."""
    import Part

    zones = None
    for bend in bends:
        s0, s1 = bend.start
        along = sb.unit(s1 - s0)
        across = bend.end[0] - s0
        across = across - along * across.dot(along)
        pts = [
            s0 - along * big + low,
            s1 + along * big + low,
            s1 + along * big + across + low,
            s0 - along * big + across + low,
        ]
        strip = Part.Face(Part.makePolygon(pts + pts[:1])).extrude(normal * height)
        zones = strip if zones is None else zones.fuse(strip)
    return zones


def _tools(flats, corners, thickness):
    """The flat's cut solids for every corner (a list), in the space of the first unfolder
    result. The seam is found on both sides of the sheet (each laid flat from its own face:
    the mitre is bevelled through the thickness, so the two sides' seams differ); both cuts
    go square through the sheet, so the flat pattern shows straight seams whichever face it
    is laid out from (where a wall's mitre is bevelled, the far side's seam meets its wall
    by a step the bevel's width along the bend's end line)."""
    import Part

    from . import sheetmetal_corner as closure

    result, face = flats[0]
    normal = sb.plane_normal(face)
    plane_point = face.Vertexes[0].Point
    other = None
    far = -1.0  # the side of the stationary plane the sheet lies on
    for res, fc in flats[1:]:
        depth = (fc.Vertexes[0].Point - plane_point).dot(normal)
        if abs(abs(depth) - thickness) < 1e-4:
            other = (res, fc)
            far = 1.0 if depth > 0 else -1.0
    if other is None:
        for fc in result.shape.Faces:
            if sb.is_plane(fc) and abs(abs(sb.plane_normal(fc).dot(normal)) - 1.0) < 1e-6:
                depth = (fc.Vertexes[0].Point - plane_point).dot(normal)
                if abs(abs(depth) - thickness) < 1e-4:
                    far = 1.0 if depth > 0 else -1.0
    tools = []
    for corner in corners:
        if corner["kind"] not in core.CUT_WELDS:
            continue
        sides = []
        for res, fc in [(result, face)] + ([other] if other else []):
            point = fc.Vertexes[0].Point
            flat_face = _flat_face(res.shape, normal, point)
            if flat_face is None:
                raise WeldError("the laid-flat part has no face in the sheet's plane")
            try:
                found = closure.corner_bends(res, normal, point, corner["point"], thickness)
            except sb.SheetMetalError as exc:
                raise WeldError(str(exc))
            sides.append((flat_face, found))
        crossing, da, bend_a, bend_b = sides[0][1]
        e1 = sb.unit(da)
        e2 = normal.cross(e1)

        def flat(v, point=True, origin=crossing, e1=e1, e2=e2):
            if point:
                v = v - origin
            return (v.dot(e1), v.dot(e2))

        def space(p, depth, origin=crossing, e1=e1, e2=e2):
            return origin + e1 * p[0] + e2 * p[1] + normal * depth

        (near_poly, circle), reach = _corner_cut(sides[0][0], corner, bend_a, bend_b, flat, thickness)
        far_poly = None
        if len(sides) > 1:
            _c, _d, fa, fb = sides[1][1]
            (far_poly, _circle), _r = _corner_cut(sides[1][0], corner, fa, fb, flat, thickness)
        low = normal * (-far * 3.0 * thickness)
        # sm-flat's refold folds cuts square to the sheet (radial in the bends): both sides'
        # cuts are made square, so each side's seam is the straighter of the two chords
        polys = [p for p in (near_poly, far_poly) if p is not None]
        if polys:
            zones = _zones((bend_a, bend_b), normal * far, low, 6.0 * thickness, 4.0 * reach)
        for poly in polys:
            pts = [space(p, 0.0) + low for p in poly]
            prism = Part.Face(Part.makePolygon(pts + pts[:1])).extrude(
                normal * (far * 6.0 * thickness)
            )
            piece = prism.common(zones)
            if piece.Volume > 1e-9:
                tools.append(piece)
        if circle is not None:
            centre, size = circle
            tools.append(
                Part.makeCylinder(size / 2.0, 6 * thickness, space(centre, 0.0) + low, normal * far)
            )
    return tools


def _cut_and_refold(solid, flats, todo, thickness):
    """(the folded solid with the cuts, the volume the flat lost) or (None, 0) when there is
    nothing to cut. Raises WeldError."""
    from . import sheetmetal_unfold as uf

    result = flats[0][0]
    tools = _tools(flats, todo, thickness)
    if not tools:
        return None, 0.0
    flat_after = result.shape.cut(tools)
    lost_flat = result.shape.Volume - flat_after.Volume
    if lost_flat < 1e-9:
        return None, 0.0
    try:
        out = uf.refold(solid, result, flat_after)
    except uf.UnfoldError as exc:
        raise WeldError("the seam could not be folded back (%s)" % exc)
    except Exception as exc:  # an OpenCASCADE failure while folding the cut back
        raise WeldError("the seam could not be folded back (%s)" % exc)
    solids = list(out.Solids)
    kept = [s for s in solids if s.Volume > 1e-3 * thickness**3]
    if len(solids) > 1 and len(kept) == 1:
        log("weld corner: %d specks left by the refold dropped" % (len(solids) - 1))
        out = kept[0]
    elif len(kept) != 1:
        raise WeldError("the seam would split the part into %d pieces" % len(kept))
    elif len(solids) == 1:
        out = solids[0]
    if out.Volume > solid.Volume + 1e-6:
        raise WeldError("the seam could not be cut cleanly")
    return out, lost_flat


def weld_corners(solid, corners, thickness, k_factor):
    """The solid with its Linear / Laser Weld corners cut (Arc Weld corners are the mitred
    corner as it is). corners: dicts with point (V: the corner where the two bends start,
    on or near the sheet), normal (V: square to the sheet the two flanges are bent from),
    shape (a weld shape key) and gap (mm, the seam's width). Raises WeldError."""
    todo = [dict(c, kind=c.get("shape")) for c in corners if c.get("shape") in core.CUT_WELDS]
    if not todo:
        return solid
    flats = _lay_flat(solid, sb.unit(todo[0]["normal"]), thickness, k_factor)
    reason = "nothing to cut"
    # sm-flat's refold can fold a cut back from one side of the sheet and silently not from
    # the other (seen with the bends' inside face as the stationary side): the folded part
    # must lose about what the flat lost, else the other side is tried
    for order in (flats, list(reversed(flats))):
        try:
            out, lost_flat = _cut_and_refold(solid, order, todo, thickness)
        except WeldError as exc:
            reason = str(exc)
            continue
        if out is None:
            return solid
        lost = solid.Volume - out.Volume
        log("weld corner: the flat lost %.4f mm3, the folded part %.4f" % (lost_flat, lost))
        if lost >= 0.5 * lost_flat:
            break
        reason = "the cut was not folded back onto the bends"
        log("weld corner: refold from this side took %.4f of %.4f mm3" % (lost, lost_flat))
        if len(flats) < 2:
            break
    else:
        raise WeldError(reason)
    if out is None or solid.Volume - out.Volume < 0.5 * lost_flat:
        raise WeldError(reason)
    log(
        "weld corners: %d cut, %.4f mm3 taken from the bends"
        % (len(todo), solid.Volume - out.Volume)
    )
    return out
