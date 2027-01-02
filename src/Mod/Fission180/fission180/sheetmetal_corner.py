# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's SHEET METAL > MODIFY > Corner Closure: close the corner where two flanges of a
sheet metal body meet. FreeCAD side, no Qt: the dialog (sheetmetal_corner_ui.py) and the
golden-model builder both call make().

Picks: a Dominant Edge and a Submissive Edge, each an edge of a flange's end at the corner
(where the two flanges face each other). Each flange's end (its wall, and its bend when the
bend ends in the same plane) is taken further in line with the flange (Extend Aligned) until:

* Symmetric Gap: both stop half the Gap short of the corner's bisector (a mitred corner);
  Extend Aligned off takes each end square toward the other flange instead of in line;
* Overlap: the dominant flange runs over the other's end, to its outside face (less
  (1 - Overlap) of the thickness, Flip Overlap swaps which runs over); the submissive one
  stops the Gap short of the dominant's inside face.

Relief: Tear and Arc Weld (no cut: the bends are carried to the mitre with the walls, the Gap
between them: the Arc Weld's seam); Linear Weld and Laser Weld (that, then the seam made
straight on the flat and folded back: sheetmetal_weld); Trim To Bend (whatever lies inside both bend zones is cut away: each bend stops where
the other one starts, the corner stays open under the closed walls; trim_to_bend); or, with
Symmetric Gap, a Round / Square hole cut in the flat state at its Relief Placement
(Intersection, Vertex, or Tangent for a Round): the closed part is laid flat with sm-flat's
unfolder and the cut folded back (corner_relief).
Sources: docs/fission180/dev/research/fusion-sheet-metal.md 2.9 (geometry G).
"""

import FreeCAD as App

from . import bodies, log, sheetmetal_bend as sb, sheetmetal_bend_core as core
from . import merge_faces
from . import sheetmetal_core as sheet_core
from .i18n import tr

V = App.Vector
TYPE = "PartDesign::FeaturePython"
KIND = "SheetMetalCornerClosure"
ALIGNMENTS = [core.CLOSURE_LABELS[k] for k in core.CLOSURE_ALIGNMENTS]
RELIEFS = [core.CLOSURE_RELIEF_LABELS[k] for k in core.CLOSURE_RELIEFS]
PLACEMENTS = [core.CLOSURE_PLACEMENT_LABELS[k] for k in core.CLOSURE_PLACEMENTS]
BUILT_RELIEFS = (
    "tear",
    "trim_to_bend",
    "round",
    "square",
    "linear_weld",
    "arc_weld",
    "laser_weld",
)
CUT_RELIEFS = ("round", "square")
WELD_CUTS = ("linear_weld", "laser_weld")  # sheetmetal_weld: cut on the flat, folded back


def default_options():
    return {
        "alignment": "symmetric",
        "gap": None,  # None: the rule's miter gap
        "overlap": 1.0,
        "flip_overlap": False,
        "extend_aligned": True,
        "relief": "trim_to_bend",  # or tear, round, square
        "relief_size": None,  # None: the rule's 2-bend corner relief size
        "placement": "intersection",  # Round / Square: intersection, tangent or vertex
        # Fusion's "Use rule defaults": the relief's shape, size and placement are the body's
        # rule's 2-bend corner relief, read whenever the step is worked out (the dialog starts
        # with it on, as Fusion's does; an AI or golden step that names a relief does not)
        "rule_defaults": False,
    }


def end_frame(shape, edge_name, thickness):
    """A picked edge at a flange's end: the flange's face it lies on (a face with the sheet
    behind it, T away) and the end face (the other face of the edge, square to it). The same
    keys as sheetmetal_bend.edge_frame. Raises SheetMetalError with the reason."""
    import Part

    try:
        edge = shape.getElement(edge_name)
    except Exception:
        raise sb.SheetMetalError(tr("{edge} is not an edge of the body any more.", edge=edge_name))
    if not isinstance(edge.Curve, (Part.Line, Part.LineSegment)):
        raise sb.SheetMetalError(tr("Pick a straight edge at the end of a flange."))
    faces = [f for f in shape.ancestorsOfType(edge, Part.Face) if sb.is_plane(f)]
    if len(faces) != 2:
        raise sb.SheetMetalError(
            tr("Pick an edge at the end of a flange, where its face meets its end.")
        )
    walls = [f for f in faces if sb.face_thickness(shape, f, thickness)]
    ends = [f for f in faces if f not in walls]
    if len(walls) != 1 or len(ends) != 1:
        raise sb.SheetMetalError(
            tr("Pick an edge at the end of a flange, where its face meets its end.")
        )
    wall, end = walls[0], ends[0]
    n_wall, n_end = sb.plane_normal(wall), sb.plane_normal(end)
    if abs(n_wall.dot(n_end)) > 0.99:
        raise sb.SheetMetalError(
            tr("Pick an edge at the end of a flange, where its face meets its end.")
        )
    start, stop = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
    direction = sb.unit(stop - start)
    # "out": along the flange, away from it at this end (a mitred end's face is slanted;
    # the flange still runs square to the picked edge)
    out = n_wall.cross(direction)
    if out.Length < 1e-9:
        raise sb.SheetMetalError(tr("Pick an edge running across the flange's end."))
    out = sb.unit(out)
    if out.dot(n_end) < 0:
        out = out * -1.0
    return {
        "edge": edge,
        "start": start,
        "end": stop,
        "dir": direction,
        "length": (stop - start).Length,
        "top": wall,
        "normal": n_wall,
        "side": end,
        "out": out,
    }


def _corner_point(fd, fs, thickness, shape=None):
    """Where the two flanges' middle planes meet (3D), and the corner line's direction. With
    `shape` the point is the corner line's at the bends the two flanges start with."""
    line = fd["normal"].cross(fs["normal"])
    if line.Length < 1e-6:
        raise sb.SheetMetalError(tr("The two flanges are parallel: there is no corner to close."))
    dl = sb.unit(line)
    md = fd["start"] - fd["normal"] * (thickness / 2.0)
    ms = fs["start"] - fs["normal"] * (thickness / 2.0)
    # both flanges run out to the corner line: md + s out_d and ms + t out_s, seen along it.
    # (The edges' starts can lie at different heights, the inside edge of one end and the
    # outside edge of the other: on walls that lean the corner then came out in the wrong
    # place unless the look is along the corner line itself.)
    e1 = sb.unit(fd["out"] - dl * fd["out"].dot(dl))
    e2 = dl.cross(e1)
    ud = (fd["out"].dot(e1), 0.0)
    rel = ms - md
    us = (fs["out"].dot(e1), fs["out"].dot(e2))
    meet = core.line_intersection((0.0, 0.0), ud, (rel.dot(e1), rel.dot(e2)), us)
    if meet is None:
        raise sb.SheetMetalError(tr("The two flanges are parallel: there is no corner to close."))
    s, t = meet
    if s < -1e-6 or t < -1e-6:
        raise sb.SheetMetalError(
            tr("Pick the edges at the corner, on the ends of the two flanges that face each other.")
        )
    corner = md + fd["out"] * s
    return (corner if shape is None else _at_the_bends(shape, corner, dl, fd, fs)), dl


def _at_the_bends(shape, corner, line, fd, fs):
    """The point of the corner line (corner, line) beside the two bends that start from one
    flat sheet: the reliefs are cut in the bends nearest the corner, and a picked edge starts
    at either of its ends, so the bends of two hems along the walls' tops could be nearer."""
    import Part

    planes = {}  # (0 or 1, axis point, axis) of each flange's bends -> the flat faces beside it
    for face in shape.Faces:
        if not isinstance(face.Surface, Part.Cylinder):
            continue
        axis = sb.unit(face.Surface.Axis)
        for k, frame in enumerate((fd, fs)):
            if abs(abs(axis.dot(frame["out"])) - 1.0) > 1e-6:
                continue
            across = line.cross(axis)
            if across.Length < 1e-6:
                continue
            off = abs((face.Surface.Center - corner).dot(across)) / across.Length
            for edge in face.Edges:
                for other in shape.ancestorsOfType(edge, Part.Face):
                    if sb.is_plane(other):
                        planes.setdefault(k, []).append((off, other, face.Surface.Center, axis))
    best = None
    for off_d, plate_d, centre, axis in planes.get(0, []):
        for off_s, plate_s, _centre, _axis in planes.get(1, []):
            if (best is None or off_d + off_s < best[0] - 1e-6) and plate_d.isSame(plate_s):
                best = (off_d + off_s, centre, axis)
    if best is None:
        return corner
    # the point of the corner line nearest the bend's axis
    _off, centre, axis = best
    rel, along = centre - corner, line.dot(axis)
    return corner + line * ((rel.dot(line) - rel.dot(axis) * along) / (1.0 - along * along))


def _outside(own, other, thickness):
    """(point, normal) of the outside face of the flange `own` at the corner: of its two faces
    the one the other flange runs out through. The same for either edge of its end picked."""
    if own["normal"].dot(other["out"]) >= 0.0:
        return own["start"], own["normal"]
    return own["start"] - own["normal"] * thickness, own["normal"] * -1.0


def _end_prism(face, way, big, along_flange=True):
    """The flange's end face swept `big` along `way`. A slanted (mitred) end is swept from its
    outline seen along `way`, starting behind it inside the flange: its bend's end is then an
    arc swept along the bend's axis, a true cylinder (an elliptic arc swept would not lay
    flat). Other ends, and ends taken square to the other flange, are swept as they are."""
    import Part

    if not along_flange or abs(abs(sb.plane_normal(face).dot(way)) - 1.0) < 1e-6:
        return face.extrude(way * big)
    lo = None
    for edge in face.Edges:
        for k in range(9):
            t = edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) * k / 8.0
            d = edge.valueAt(t).dot(way)
            lo = d if lo is None else min(lo, d)

    def flat(p):
        return p - way * (p.dot(way) - lo)

    edges = []
    try:
        for edge in face.OuterWire.OrderedEdges:
            a, b = flat(edge.Vertexes[0].Point), flat(edge.Vertexes[-1].Point)
            if (b - a).Length < 1e-7:
                continue
            if isinstance(edge.Curve, (Part.Line, Part.LineSegment)):
                edges.append(Part.LineSegment(a, b).toShape())
                continue
            m = flat(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
            if ((m - a).cross(b - a)).Length < 1e-9:
                edges.append(Part.LineSegment(a, b).toShape())
            else:
                edges.append(Part.Arc(a, m, b).toShape())
        section = Part.Face(Part.Wire(Part.__sortEdges__(edges)))
        if not section.isValid() or section.Area < 1e-9:
            raise ValueError("no section")  # no-tr
    except Exception:
        return face.extrude(way * big)
    return section.extrude(way * big)


def closure_shape(
    shape, dominant, submissive, options, thickness, miter_gap, k_factor=0.44, relief_size=None
):
    """The body's solid with the corner closed (and its relief cut). Raises
    sb.SheetMetalError."""
    relief = options.get("relief", "trim_to_bend")
    if relief not in BUILT_RELIEFS:
        raise sb.SheetMetalError(
            tr("{relief} corner relief is not available yet in Fission 180; use Trim To Bend or Tear.", relief=core.CLOSURE_RELIEF_LABELS.get(relief, relief))
        )
    if dominant == submissive:
        raise sb.SheetMetalError(tr("Pick two different edges, one on each flange."))
    fd = end_frame(shape, dominant, thickness)
    fs = end_frame(shape, submissive, thickness)
    if fd["side"].isSame(fs["side"]):
        raise sb.SheetMetalError(tr("Both edges are on the same flange end; pick one on each flange."))
    gap = options.get("gap")
    gap = sheet_core.seam_gap(miter_gap if gap is None else gap)
    alignment = options.get("alignment", "symmetric")
    if options.get("flip_overlap") and alignment == "overlap":
        fd, fs = fs, fd
    corner, _dl = _corner_point(fd, fs, thickness, shape)
    aligned = bool(options.get("extend_aligned", True))
    # the way each end is taken: in line with its flange (Extend Aligned), or square to the
    # other flange (straight toward it, across its face)
    way = {}
    for fr, other in ((fd, fs), (fs, fd)):
        if aligned:
            way[id(fr)] = fr["out"]
        else:
            toward = other["normal"] * (1.0 if other["normal"].dot(fr["out"]) > 0 else -1.0)
            way[id(fr)] = toward
    big = shape.BoundBox.DiagonalLength * 2.0 + 10.0
    pieces = []
    if alignment == "symmetric":
        reach = core.closure_reach("symmetric", gap, thickness)
        # the plane halving the corner: it holds the corner line, also where the two walls
        # lean at different angles
        m = sb.unit(_outside(fd, fs, thickness)[1] - _outside(fs, fd, thickness)[1])
        for fr, sign in ((fd, 1.0), (fs, -1.0)):
            prism = _end_prism(fr["side"], way[id(fr)], big, aligned)
            normal = m * sign
            ydir = fr["normal"].cross(normal)
            if ydir.Length < 1e-9:
                ydir = normal.cross(fr["out"])
            keep = sb.frame_box(
                corner + normal * reach,
                normal,
                sb.unit(ydir),
                sb.unit(normal.cross(sb.unit(ydir))),
                0.0,
                big,
                -big,
                big,
                -big,
                big,
            )
            pieces.append(prism.common(keep))
    elif alignment == "overlap":
        overlap = float(options.get("overlap", 1.0))
        # the dominant runs to the other's outside face (less (1 - overlap) T), the submissive
        # stops the gap short of the dominant's inside face: both follow the other flange's
        # own faces, so the corner closes over its whole height on walls that lean too
        for fr, other, short in (
            (fd, fs, core.closure_reach("overlap", gap, thickness, overlap, True)),
            (fs, fd, core.closure_reach("overlap", gap, thickness, overlap, False)),
        ):
            prism = _end_prism(fr["side"], way[id(fr)], big, aligned)
            point, normal = _outside(other, fr, thickness)
            ydir = sb.unit(normal.cross(_dl))
            keep = sb.frame_box(
                point - normal * short, normal, ydir, normal.cross(ydir),
                -big, 0.0, -big, big, -big, big,
            )
            piece = prism.common(keep)
            pieces.append(_without_floor(shape, piece, fr, other, corner, thickness, big))
    else:
        raise sb.SheetMetalError("Alignment must be Symmetric Gap or Overlap.")  # no-tr
    pieces = [p for p in pieces if not p.isNull() and p.Volume > 1e-9]
    if not pieces and relief not in ("trim_to_bend",) + CUT_RELIEFS + WELD_CUTS:
        # a corner already closed to this gap (two flanges mitred by Flange) can still get
        # its relief: only a Tear there changes nothing
        raise sb.SheetMetalError(tr("The corner is already closed this far; nothing to add."))
    size = relief_size if relief_size is not None else options.get("relief_size")
    size = float(size or 4 * thickness)
    if relief in CUT_RELIEFS + WELD_CUTS and alignment == "overlap":
        raise sb.SheetMetalError(
            tr("An overlapped corner lies over itself when laid flat, so a {relief} relief cannot be "
            "cut there: use Trim To Bend, Tear or Arc Weld, or Symmetric Gap.", relief=core.CLOSURE_RELIEF_LABELS.get(relief, relief))
        )
    merged = sb.fuse_all(shape, pieces)
    closed = sb.one_solid(merged, tr("This corner closure"))
    if relief == "trim_to_bend":
        closed = trim_to_bend(closed, fd, fs, corner, thickness)
    if not aligned and any((way[id(fr)] - fr["out"]).Length > 1e-6 for fr in (fd, fs)):
        # flanges not square to each other: an end taken square toward the other flange meets
        # its own flange in a sharp fold, which the flat pattern cannot lay flat (QA)
        reason = _lays_flat_any(closed, thickness, k_factor)
        if reason:
            log("corner closure, Extend Aligned off: does not lay flat: %s" % reason)
            raise sb.SheetMetalError(
                tr("With Extend Aligned off these flange ends would meet their flanges in a sharp "
                "fold, which cannot be laid flat: turn Extend Aligned on.")
            )
    if relief in CUT_RELIEFS and alignment != "overlap":
        try:
            closed = corner_relief(
                closed,
                corner,
                _dl,
                relief,
                size,
                thickness,
                k_factor,
                options.get("placement") or "intersection",
            )
        except sb.SheetMetalError:
            raise
        except Exception as exc:  # an OpenCASCADE failure: say so, with what to try
            raise sb.SheetMetalError(
                tr("The corner relief could not be cut here ({error}): try another Relief Placement "
                "or a different Relief Size.", error=str(exc))
            )
    if relief in WELD_CUTS:
        from . import sheetmetal_weld as weld

        try:
            closed = weld.weld_corners(
                closed,
                [{"point": corner, "normal": _dl, "shape": relief, "gap": gap}],
                thickness,
                k_factor,
            )
        except weld.WeldError as exc:
            raise sb.SheetMetalError(
                tr("The {relief} seam could not be cut here ({error}): try Arc Weld or Tear.", relief=core.CLOSURE_RELIEF_LABELS.get(relief, relief), error=str(exc))
            )
    return closed


def _without_floor(shape, piece, own, other, corner, thickness, big):
    """An Overlap end piece without the floor it carries under the other flange's bend. In a
    notched corner a flange's end lies in one plane with the notch's side, so the floor goes on
    with the flange: that fills the notch, and must stop where the other bend starts. It ran on
    under that bend, a lump of metal in the folded part that made it overlap itself on the flat
    (no flat pattern of an overlapped corner)."""
    if piece.isNull() or piece.Volume < 1e-9:
        return piece
    try:
        zone = _bend_wedge(shape, other, corner, thickness, big).cut(
            _bend_wedge(shape, own, corner, thickness, big)
        )
        # (what lies past the bend's start in the floor's own layer; the wall above it stays)
        return piece.cut(zone)
    except sb.SheetMetalError:
        return piece  # (no bend at an end: no floor under one)


def _bend_wedge(shape, frame, corner, thickness, along=None):
    """The zone of the flange's bend nearest the corner, as a solid: the sector between the
    bend's start and end planes (both through its axis), out to three times the bend's outer
    radius and as far (or `along`) along the axis either side of the corner."""
    import Part

    found = []
    for face in shape.Faces:
        surf = face.Surface
        if not isinstance(surf, Part.Cylinder):
            continue
        axis = sb.unit(surf.Axis)
        if abs(abs(axis.dot(frame["out"])) - 1.0) > 1e-6:
            continue
        rel = corner - surf.Center
        found.append(((rel - axis * rel.dot(axis)).Length, face))
    if not found:
        raise sb.SheetMetalError(
            tr("No bend was found at the end of a flange at this corner: nothing to trim to.")
        )
    # the bend's whole face: a strip of it an end piece left beside the corner is as near, and
    # turns only part of the way (the corner was then not trimmed, by the luck of the rounding)
    nearest = min(dist for dist, _face in found)
    face = max(
        (f for dist, f in found if dist < nearest + 1e-4),
        key=lambda f: f.ParameterRange[1] - f.ParameterRange[0],
    )
    surf = face.Surface
    axis = sb.unit(surf.Axis)
    u0, u1, v0, _v1 = face.ParameterRange
    reach = 3.0 * (surf.Radius + thickness)
    along = along or reach
    foot = surf.Center + axis * (corner - surf.Center).dot(axis) - axis * along
    rays = []
    for u in (u0, 0.5 * (u0 + u1), u1):
        rel = surf.value(u, v0) - surf.Center
        rays.append(sb.unit(rel - axis * rel.dot(axis)))
    points = [foot] + [foot + ray * reach for ray in rays]
    sector = Part.Face(Part.makePolygon(points + points[:1]))
    return sector.extrude(axis * (2.0 * along))


def trim_to_bend(solid, fd, fs, corner, thickness):
    """Trim To Bend: cut away whatever lies inside both flanges' bend zones at the corner, so
    each bend stops where the other one starts (in the flat state: the patch between both
    bends' start and end lines)."""
    try:
        tool = _bend_wedge(solid, fd, corner, thickness).common(
            _bend_wedge(solid, fs, corner, thickness)
        )
        if tool.isNull() or tool.Volume < 1e-9:
            return solid
        out = solid.cut(tool)
        try:
            out = merge_faces.refined(out)
        except Exception:
            pass
    except sb.SheetMetalError:
        raise
    except Exception as exc:  # an OpenCASCADE failure: say so
        raise sb.SheetMetalError(tr("The corner could not be trimmed to the bends here ({error}).", error=str(exc)))
    return sb.one_solid(out, tr("Trimming this corner to the bends"))


def _bend_2d(bend, origin, e1, e2):
    """A bend laid flat by the unfolder as relief_centre wants it, in the 2D frame (origin,
    e1, e2) of the stationary face: a point on its centre line, the line's direction, the unit
    vector from its start (stationary side) toward its end, half its width."""
    a, b = bend.centre
    s0 = bend.start[0]
    s1 = bend.end[0]
    direction = sb.unit(b - a)
    across = (s1 - s0) - direction * (s1 - s0).dot(direction)
    half = across.Length / 2.0
    outward = sb.unit(across) if across.Length > 1e-9 else e2

    def flat(v, point=True):
        if point:
            v = v - origin
        return (v.dot(e1), v.dot(e2))

    return (flat(a), flat(direction, False), flat(outward, False), half)


def _flat_bases(solid, line_dir, thickness):
    """The flat faces of the sheet square to the corner line (the sheet both flanges are
    bent from), largest first: [(name, face)]."""
    found = []
    for i, face in enumerate(solid.Faces, start=1):
        if not sb.is_plane(face) or abs(abs(sb.plane_normal(face).dot(line_dir)) - 1) > 1e-6:
            continue
        if not sb.face_thickness(solid, face, thickness):
            continue
        found.append(("Face%d" % i, face))
    found.sort(key=lambda item: -item[1].Area)
    return found


def _lays_flat_any(solid, thickness, k_factor):
    """None when the unfolder lays the solid flat from one of its two largest sheet faces
    (any orientation), else the reason."""
    from . import sheetmetal_unfold as uf

    faces = [
        ("Face%d" % i, face)
        for i, face in enumerate(solid.Faces, start=1)
        if sb.is_plane(face) and sb.face_thickness(solid, face, thickness)
    ]
    faces.sort(key=lambda item: -item[1].Area)
    reason = tr("no flat sheet left")
    for name, _face in faces[:2]:
        try:
            uf.unfold(solid, name, k_factor)
            return None
        except Exception as exc:
            reason = str(exc)
    return reason


def _lays_flat(solid, line_dir, thickness, k_factor):
    """None when the unfolder lays the solid flat from one of its two largest sheet faces
    (top or bottom), else the reason."""
    from . import sheetmetal_unfold as uf

    reason = tr("no flat sheet left")
    for name, _face in _flat_bases(solid, line_dir, thickness)[:2]:
        try:
            uf.unfold(solid, name, k_factor)
            return None
        except Exception as exc:
            reason = str(exc)
    return reason


def corner_bends(result, normal, plane_point, corner, thickness):
    """(crossing, direction, bend_a, bend_b): the two bends of an unfolded part (sm-flat's
    unfolder Result) whose centre lines cross nearest to `corner` (3D, projected onto the
    stationary plane through plane_point with unit `normal`), where they cross, and bend a's
    centre line direction. Raises SheetMetalError when no two bends meet there."""
    target = corner - normal * (corner - plane_point).dot(normal)
    best = None
    bends = [bend for bend in result.bends if (bend.centre[1] - bend.centre[0]).Length > 1e-9]
    for i in range(len(bends)):
        for j in range(i + 1, len(bends)):
            pa, pb = bends[i].centre[0], bends[j].centre[0]
            da = sb.unit(bends[i].centre[1] - pa)
            db = sb.unit(bends[j].centre[1] - pb)
            if abs(da.dot(db)) > 1.0 - 1e-6:
                continue
            e1 = da
            e2 = normal.cross(e1)
            meet = core.line_intersection(
                (0.0, 0.0),
                (1.0, 0.0),
                ((pb - pa).dot(e1), (pb - pa).dot(e2)),
                (db.dot(e1), db.dot(e2)),
            )
            if meet is None:
                continue
            point = pa + da * meet[0]
            gap = (point - target).Length
            if best is None or gap < best[0]:
                best = (gap, point, da, bends[i], bends[j])
    if (
        not bends
        or best is None
        or best[0] > 4.0 * (thickness + max(b.inner_radius for b in result.bends))
    ):
        raise sb.SheetMetalError(tr("The two flanges' bends do not meet at this corner."))
    return best[1], best[2], best[3], best[4]


def _direct_relief(solid, corner, line_dir, shape_kind, size, thickness, k_factor, placement):
    """The relief cut straight into the folded corner (sheetmetal_relief: the flat's hole
    mapped onto the plate, both bends and both walls, no unfold / refold), or None when that
    cannot be built here (then the part is laid flat as before). Laying the part flat
    refused corners whose flat overlaps itself (between two hemmed flanges); the direct cut
    needs only the two bends."""
    from . import sheetmetal_relief as relief

    try:
        tools = relief.corner_tools(
            solid,
            {
                "point": corner,
                "normal": line_dir,
                "shape": shape_kind,
                "size": size,
                "placement": placement,
            },
            thickness,
            k_factor,
        )
    except Exception as exc:
        log("corner relief: not cut directly (%s), laying the part flat" % exc)
        return None
    if not tools:
        return None
    try:
        out = solid.cut(tools)
    except Exception as exc:
        log("corner relief: direct cut failed (%s), laying the part flat" % exc)
        return None
    kept = [x for x in out.Solids if x.Volume > 1e-3 * thickness**3]
    if len(kept) != 1:
        return None
    cut = kept[0]
    taken = solid.Volume - cut.Volume
    if taken < 1e-6 or not cut.isValid():
        return None
    try:
        cut = merge_faces.refined(cut)
    except Exception:
        pass
    log("corner relief: cut directly, %.4f mm3" % taken)
    return cut


def corner_relief(
    solid, corner, line_dir, shape_kind, size, thickness, k_factor, placement="intersection"
):
    """Cut a 2-bend corner relief where the two bends meet: the part is laid flat (sm-flat's
    unfolder), a circle of diameter `size` (Round) or a square of side `size` (Square) is cut
    at the Relief Placement (Intersection: where the two bends' centre lines cross; Vertex:
    where both bends start on the flat side; Tangent: a Round touching the far side of both
    bend zones; core.relief_centre), and the cut is folded back onto the bends and walls (the
    unfolder's refold). Raises SheetMetalError."""
    import Part

    from . import sheetmetal_unfold as uf

    if size <= 0:
        raise sb.SheetMetalError(tr("The relief size must be more than 0."))
    if placement == "tangent" and shape_kind == "square":
        raise sb.SheetMetalError(
            tr("Tangent placement is for a Round relief only; use Intersection or Vertex.")
        )
    direct = _direct_relief(
        solid, corner, line_dir, shape_kind, size, thickness, k_factor, placement
    )
    if direct is not None:
        return direct
    bases = _flat_bases(solid, line_dir, thickness)
    base = bases[0] if bases else None
    if base is None:
        # the corner line is not square to a flat sheet: no sheet joins the bends, or the
        # flanges are bent at another angle than 90 degrees (Fission 180 cuts the relief only
        # where the corner line stands square to the sheet)
        raise sb.SheetMetalError(
            tr("A Round or Square relief can be cut only where both flanges stand square (90°) on "
            "one flat sheet: use Trim To Bend or Tear at this corner.")
        )
    try:
        result = uf.unfold(solid, base[0], k_factor)
    except uf.UnfoldError as exc:
        raise sb.SheetMetalError(tr("The corner relief needs the part laid flat: {error}", error=str(exc)))
    normal = sb.plane_normal(base[1])
    plane_point = base[1].Vertexes[0].Point
    crossing, da, bend_a, bend_b = corner_bends(result, normal, plane_point, corner, thickness)
    e2 = normal.cross(da)
    flat_a = _bend_2d(bend_a, crossing, da, e2)
    flat_b = _bend_2d(bend_b, crossing, da, e2)
    reach = thickness * 4.0
    try:
        x, y = core.relief_centre(placement, flat_a, flat_b, size, shape_kind)
    except ValueError as exc:
        raise sb.SheetMetalError(str(exc))
    if shape_kind == "round":
        centre = crossing + da * x + e2 * y
        tool = Part.makeCylinder(size / 2.0, 2 * reach, centre - normal * reach, normal)
    else:
        centre = crossing + da * x + e2 * y
        corner_pt = centre - da * (size / 2.0) - e2 * (size / 2.0) - normal * reach
        tool = sb.frame_box(corner_pt, da, e2, normal, 0, size, 0, size, 0, 2 * reach)
    flat_after = result.shape.cut(tool)
    if abs(flat_after.Volume - result.shape.Volume) < 1e-9:
        return solid
    try:
        out = uf.refold(solid, result, flat_after)
    except uf.UnfoldError as exc:
        raise sb.SheetMetalError(tr("The corner relief could not be folded back: {error}", error=str(exc)))
    except Exception as exc:  # an OpenCASCADE failure while folding the cut back
        raise sb.SheetMetalError(
            tr("The corner relief could not be folded back here ({error}): try another Relief "
            "Placement or a different Relief Size.", error=str(exc))
        )
    # folding the cut back at a mitred corner can leave specks of material (far below a
    # thousandth of the sheet's thickness cubed) beside the mitre: drop them
    solids = list(out.Solids)
    kept = [s for s in solids if s.Volume > 1e-3 * thickness**3]
    if len(solids) > 1 and len(kept) == 1:
        log("corner relief: %d specks left by the refold dropped" % (len(solids) - 1))
        out = kept[0]
    elif len(kept) > 1:
        raise sb.SheetMetalError(
            tr("This corner relief would split the body into {count} pieces here: try another Relief "
            "Placement or a smaller Relief Size.", count=len(kept))
        )
    cut = sb.one_solid(out, tr("This corner relief"))
    if cut.Volume > solid.Volume + 1e-6:
        # the boolean failed on touching geometry and the cut came back as added
        # material: refuse rather than build it
        raise sb.SheetMetalError(
            tr("The corner relief could not be cut cleanly at this placement: try another "
            "Relief Placement or Relief Size.")
        )
    # the corner must still lay flat (flat walls and round bends only)
    reason = _lays_flat(cut, line_dir, thickness, k_factor)
    if reason:
        raise sb.SheetMetalError(
            tr("With this relief the corner could not be laid flat any more ({reason}): try another "
            "Relief Placement or Relief Size.", reason=reason)
        )
    return cut


class CornerClosureFeature:
    """Saved in files as "fission180.sheetmetal_corner.CornerClosureFeature": keep the name."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Corner Closure", doc)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        add("App::PropertyLinkSub", "DominantEdge", "Edge of the dominant flange's end")
        add("App::PropertyLinkSub", "SubmissiveEdge", "Edge of the submissive flange's end")
        if add("App::PropertyEnumeration", "Alignment", "Symmetric Gap or Overlap"):
            obj.Alignment = ALIGNMENTS
            obj.Alignment = ALIGNMENTS[0]
        if add("App::PropertyBool", "UseRuleGap", "Gap from the rule's miter gap"):
            obj.UseRuleGap = True
        add("App::PropertyLength", "Gap", "Corner gap when not the rule's")
        if add("App::PropertyFloat", "Overlap", "0 = no overlap, 1 = full thickness"):
            obj.Overlap = 1.0
        add("App::PropertyBool", "FlipOverlap", "The other flange runs over")
        if add("App::PropertyBool", "ExtendAligned", "Extend in line with the flanges"):
            obj.ExtendAligned = True
        if add("App::PropertyEnumeration", "Relief", "Corner relief shape"):
            obj.Relief = RELIEFS
            obj.Relief = core.CLOSURE_RELIEF_LABELS["trim_to_bend"]
        elif list(obj.getEnumerationsOfProperty("Relief") or []) != RELIEFS:
            # a step saved before Tear was added: offer today's list, keep its choice
            current = str(obj.Relief)
            obj.Relief = RELIEFS
            obj.Relief = current if current in RELIEFS else RELIEFS[-1]
        if add("App::PropertyBool", "UseRuleRelief", "Relief size from the rule"):
            obj.UseRuleRelief = True
        if add("App::PropertyLength", "ReliefSize", "Round: diameter, Square: side"):
            obj.ReliefSize = 4.0
        if add("App::PropertyEnumeration", "ReliefPlacement", "Where the relief is centred"):
            obj.ReliefPlacement = PLACEMENTS
            obj.ReliefPlacement = PLACEMENTS[0]
        add(
            "App::PropertyBool",
            "UseRuleDefaults",
            "Relief shape, size and placement from the rule's 2-bend corner relief",
        )
        if add("App::PropertyBool", "Refine", "Merge faces that end up in one plane"):
            obj.Refine = True
        if add("App::PropertyVectorList", PICKED, "Where the picked edges were last"):
            obj.setEditorMode(PICKED, 2)
        # no-tr: end
        bodies.mark(obj, KIND)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)
        remember_picks(obj)
        show_used(obj)

    def onChanged(self, obj, prop):
        if prop in ("Alignment", "UseRuleGap", "Relief", "UseRuleRelief", "UseRuleDefaults"):
            show_used(obj)

    def execute(self, obj):
        try:
            obj.Shape = build(obj)
        except Exception:
            bodies.pass_through(obj)
            raise

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def show_used(obj):
    """Only the values the step's choices use are shown (property editor, the timeline's
    Change Parameters), like the dialog's rows: a Gap typed there while the rule's gap is
    used changed nothing."""
    try:
        overlap = str(obj.Alignment) == core.CLOSURE_LABELS["overlap"]
        rule = bool(getattr(obj, "UseRuleDefaults", False))
        cut = _key(str(obj.Relief), core.CLOSURE_RELIEF_LABELS) in CUT_RELIEFS and not rule
        obj.setEditorMode("Relief", 2 if rule else 0)
        obj.setEditorMode("Gap", 2 if obj.UseRuleGap else 0)
        obj.setEditorMode("Overlap", 0 if overlap else 2)
        obj.setEditorMode("FlipOverlap", 0 if overlap else 2)
        obj.setEditorMode("ReliefPlacement", 0 if cut else 2)
        obj.setEditorMode("UseRuleRelief", 0 if cut else 2)
        obj.setEditorMode("ReliefSize", 0 if cut and not obj.UseRuleRelief else 2)
    except Exception:
        pass


def _key(label, table):
    for key, text in table.items():
        if text == label:
            return key
    return label.lower()


def options_of(obj):
    return {
        "alignment": _key(str(obj.Alignment), core.CLOSURE_LABELS),
        "gap": None if obj.UseRuleGap else float(obj.Gap),
        "overlap": float(obj.Overlap),
        "flip_overlap": bool(obj.FlipOverlap),
        "extend_aligned": bool(obj.ExtendAligned),
        "relief": _key(str(obj.Relief), core.CLOSURE_RELIEF_LABELS),
        "relief_size": None if obj.UseRuleRelief else float(obj.ReliefSize),
        "placement": _key(str(obj.ReliefPlacement), core.CLOSURE_PLACEMENT_LABELS),
        "rule_defaults": bool(getattr(obj, "UseRuleDefaults", False)),
    }


PICKED = "PickedLines"  # the ends of the dominant and the submissive edge, two points each


def remember_picks(obj):
    """Where the two picked edges are, while the step before still has them by name (also when a
    design is opened: nothing is computed yet)."""
    try:
        points = []
        for link in (obj.DominantEdge, obj.SubmissiveEdge):
            edge = link[0].Shape.getElement(link[1][0])
            points += [edge.Vertexes[0].Point, edge.Vertexes[-1].Point]
        if [tuple(p) for p in getattr(obj, PICKED)] != [tuple(p) for p in points]:
            setattr(obj, PICKED, points)
    except Exception:
        pass  # (an edge is gone: where it was stays known)


def find_picks(obj):
    """A picked edge whose name is gone from the step before is taken again where it was. (Designs
    from before 0.1.0-beta.4.5.1: the flange before gets its corner relief in the folded part once
    it is computed again, its edges get other names, and the closure turned red.)"""
    points = list(getattr(obj, PICKED, None) or [])
    if len(points) != 4:
        return
    for name, ends in (("DominantEdge", points[:2]), ("SubmissiveEdge", points[2:])):
        link = getattr(obj, name)
        if not link or not link[1]:
            continue
        shape = link[0].Shape
        try:
            if shape.getElement(link[1][0]) is not None:
                continue
        except Exception:
            pass
        found = _on_line(shape, *ends)
        if found is not None:
            setattr(obj, name, (link[0], [found]))
            log("corner closure: %s taken again where it was (%s)" % (name, found))


def _same_edge(shape, edge):
    """The name of shape's straight edge on the same line as edge and overlapping it most."""
    return _on_line(shape, edge.Vertexes[0].Point, edge.Vertexes[-1].Point)


def _on_line(shape, a, b):
    """The name of shape's straight edge on the line from a to b that overlaps it most, or None."""
    import Part

    d = b - a
    if d.Length < 1e-9:
        return None
    d.normalize()
    best = None
    for i, other in enumerate(shape.Edges, start=1):
        if not isinstance(other.Curve, (Part.Line, Part.LineSegment)):
            continue
        p, q = other.Vertexes[0].Point, other.Vertexes[-1].Point
        off = [(x - a) - d * (x - a).dot(d) for x in (p, q)]
        if any(o.Length > 1e-6 for o in off):
            continue
        lo = max(min((p - a).dot(d), (q - a).dot(d)), 0.0)
        hi = min(max((p - a).dot(d), (q - a).dot(d)), (b - a).Length)
        if hi - lo > 1e-6 and (best is None or hi - lo > best[0]):
            best = (hi - lo, "Edge%d" % i)
    return None if best is None else best[1]


def _without_flange_reliefs(obj, body, shape, d, s, thickness):
    """(shape, d, s): the part with what an edge Flange's 2-bend corner relief took at this
    closure's corner put back (in Fusion a Corner Closure decides its corner's relief: the
    flange's is replaced by the closure's own), the picked edges named on it."""
    from . import sheetmetal_flange as flange

    try:
        fd = end_frame(shape, d[1][0], thickness)
        fs = end_frame(shape, s[1][0], thickness)
        corner, line = _corner_point(fd, fs, thickness, shape)
    except Exception:
        return shape, d, s  # closure_shape says what is wrong with the picks
    try:
        steps = list(body.Group)
        earlier = steps[: steps.index(obj)] if obj in steps else []
    except Exception:
        earlier = []
    reach = 4.0 * thickness + 10.0
    fills = []
    for step in earlier:
        try:
            if flange.is_flange(step):
                piece = flange.relief_material(step, corner, reach, line)
                if piece is not None:
                    fills.append(piece)
        except Exception as exc:
            log("corner closure: the flange relief at the corner not read: %s" % exc)
    if not fills:
        return shape, d, s
    try:
        filled = merge_faces.refined(shape.fuse(fills))
        if len(filled.Solids) != 1:
            return shape, d, s
        filled = filled.Solids[0]
    except Exception as exc:
        log("corner closure: the flange relief not put back: %s" % exc)
        return shape, d, s
    names = [_same_edge(filled, fr["edge"]) for fr in (fd, fs)]
    if not all(names):
        return shape, d, s
    log(
        "corner closure: the flange's corner relief put back (%.4f mm3)"
        % (filled.Volume - shape.Volume)
    )
    return filled, (d[0], [names[0]]), (s[0], [names[1]])


def rule_relief(options, rule):
    """The options with Use Rule Defaults applied: the relief's shape, size and placement are
    the rule's 2-bend corner relief (a Square takes Intersection: the rule's Tangent is for a
    Round)."""
    if not options.get("rule_defaults"):
        return options
    out = dict(options)
    shape = rule.get("corner_relief_2bend_shape", "round")
    out["relief"] = shape if shape in core.CLOSURE_RELIEFS else "trim_to_bend"
    out["relief_size"] = float(rule["corner_relief_2bend_size"])
    place = rule.get("corner_relief_2bend_placement", "intersection")
    if shape != "round" and place == "tangent":
        place = "intersection"
    out["placement"] = place if place in core.CLOSURE_PLACEMENTS else "intersection"
    return out


def build(obj):
    base = obj.BaseFeature
    if base is None or base.Shape.isNull() or not base.Shape.Solids:
        raise sb.SheetMetalError(tr("There is no sheet before this step."))
    body = bodies.body_of(obj)
    thickness, _r, k_factor, rule = sb.rule_values(body)
    find_picks(obj)
    remember_picks(obj)
    d, s = obj.DominantEdge, obj.SubmissiveEdge
    if not d or not d[1] or not s or not s[1]:
        raise sb.SheetMetalError(tr("Pick the Dominant Edge and the Submissive Edge."))
    shape = bodies.shape_before(obj)
    shape, d, s = _without_flange_reliefs(obj, body, shape, d, s, thickness)
    opts = rule_relief(options_of(obj), rule)
    size = opts.get("relief_size")
    if size is None:
        size = float(rule["corner_relief_2bend_size"])
    result = closure_shape(
        shape,
        d[1][0],
        s[1][0],
        opts,
        thickness,
        float(rule["miter_gap"]),
        k_factor=k_factor,
        relief_size=size,
    )
    if obj.Refine:
        try:
            result = merge_faces.refined(result)
        except Exception:
            pass
    from .sheetmetal_relief import unnamed

    # its cuts and fills are made with throw-away tools whose element names change at every
    # recompute (a sketch on a closed wall lost its edges after a rule edit): no names, the
    # faces' numbers instead
    return unnamed(result)


def apply(obj, base, dominant, submissive, options):
    obj.DominantEdge = (base, [dominant])
    obj.SubmissiveEdge = (base, [submissive])
    obj.Alignment = core.CLOSURE_LABELS[options.get("alignment", "symmetric")]
    gap = options.get("gap")
    obj.UseRuleGap = gap is None
    if gap is not None:
        obj.Gap = float(gap)
    obj.Overlap = float(options.get("overlap", 1.0))
    obj.FlipOverlap = bool(options.get("flip_overlap", False))
    obj.ExtendAligned = bool(options.get("extend_aligned", True))
    obj.Relief = core.CLOSURE_RELIEF_LABELS[options.get("relief", "trim_to_bend")]
    size = options.get("relief_size")
    obj.UseRuleRelief = size is None
    if size is not None:
        obj.ReliefSize = float(size)
    obj.ReliefPlacement = core.CLOSURE_PLACEMENT_LABELS[options.get("placement") or "intersection"]
    obj.UseRuleDefaults = bool(options.get("rule_defaults", False))


def make(body, base, dominant, submissive, options=None, name="CornerClosure"):
    opts = default_options()
    opts.update(options or {})
    obj = bodies.insert_after_tip(body, TYPE, name)
    CornerClosureFeature(obj)
    obj.BaseFeature = base
    apply(obj, base, dominant, submissive, opts)
    _view(obj)
    log("corner closure %s made" % obj.Name)
    return obj


def read(obj):
    d, s = obj.DominantEdge, obj.SubmissiveEdge
    return (
        obj.BaseFeature,
        d[1][0] if d and d[1] else "",
        s[1][0] if s and s[1] else "",
        options_of(obj),
    )


def _view(obj):
    if not App.GuiUp:
        return
    try:
        from . import sheetmetal_corner_ui

        sheetmetal_corner_ui.ViewProviderCornerClosure(obj.ViewObject)
    except Exception:
        pass
