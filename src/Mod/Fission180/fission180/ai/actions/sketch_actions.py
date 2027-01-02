# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI actions that read and edit an existing sketch: draw more in it, read it, add
constraints and dimensions (Fusion's forms of Collinear, Concentric and Midpoint, as
sketch_constrain_tools.py makes them), change and delete, and sketch Text (text.py). A
constraint or dimension that fights the sketch, or says what it says already, is taken out
again and the answer names the constraints it conflicts with or repeats, in the words the
sketch tools use (sketch_explain.py; idea 1 of docs/fission180/dev/cadcraft-lessons.md)."""

import math
import re

import FreeCAD as App

from ... import warn
from .. import bridge_core, change_notes, outlines, person_units, reply, stretch, where_words
from ..executor import UserError, json_result
from . import action, sketch_checks

POS = {"whole": 0, "start": 1, "end": 2, "center": 3}
POS_NAMES = {0: "whole", 1: "start", 2: "end", 3: "center"}
DIMENSION_TYPES = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle")


def _value_text(quantity, doc):
    """A dimension's value as an answer says it: in an inch design with four decimals (FreeCAD
    writes two: a 5/16 in dimension came back as "0.31 in")."""
    from ... import design_units

    if quantity.Unit == App.Units.Length and design_units.design_is_inch(doc):
        return person_units.shown(design_units.length_text(quantity.Value, doc, 6))
    return design_units.neutral_text(quantity)


def _sketch(ctx, ident):
    obj = ctx.resolve(ident, "sketch")
    if obj.TypeId != "Sketcher::SketchObject":
        raise UserError("%r is not a sketch (it is a %s)." % (ident, obj.TypeId.split("::")[-1]))
    return obj


def _local(sketch, point):
    """A design point in the sketch's own x / y."""
    p = sketch.getGlobalPlacement().inverse().multVec(point)
    return [round(p.x, 6), round(p.y, 6)]


def _xy(v):
    return [round(v.x, 6), round(v.y, 6)]


def _geometry_row(sketch, index, geo):
    row = {"index": index, "type": geo.TypeId.replace("Part::Geom", "")}
    row["construction"] = bool(sketch.getConstruction(index))
    row.update(_geometry_fields(geo))
    return row


def _geometry_fields(geo):
    """Where a sketch curve is (sketch coordinates): its ends, centre, radius..."""
    kind = geo.TypeId.replace("Part::Geom", "")
    row = {}
    try:
        if kind == "LineSegment":
            row.update(
                start=_xy(geo.StartPoint), end=_xy(geo.EndPoint), length=round(geo.length(), 6)
            )
        elif kind == "Circle":
            row.update(center=_xy(geo.Center), radius=round(geo.Radius, 6))
        elif kind == "ArcOfCircle":
            row.update(
                center=_xy(geo.Center),
                radius=round(geo.Radius, 6),
                start=_xy(geo.StartPoint),
                end=_xy(geo.EndPoint),
                start_angle=round(math.degrees(geo.FirstParameter), 6),
                end_angle=round(math.degrees(geo.LastParameter), 6),
            )
        elif kind == "Point":
            row.update(point=[round(geo.X, 6), round(geo.Y, 6)])
        elif kind in ("Ellipse", "ArcOfEllipse"):
            row.update(
                center=_xy(geo.Center),
                major=round(geo.MajorRadius, 6),
                minor=round(geo.MinorRadius, 6),
            )
        elif kind == "BSplineCurve":
            from .. import spline_def

            row.update(
                start=_xy(geo.StartPoint),
                end=_xy(geo.EndPoint),
                poles=geo.NbPoles,
                closed=bool(geo.isClosed()),
            )
            # (its definition: create_sketch's control_spline takes it back, the same curve;
            # Luca's NREAL benchmark had no way to read one)
            row.update(
                spline_def.definition(
                    geo, lambda q: [round(q.x, spline_def.DIGITS), round(q.y, spline_def.DIGITS)]
                )
            )
    except Exception:
        pass
    return row


def _list(value):
    try:
        return list(value)
    except Exception:
        return []


@action("get_sketch")
def get_sketch(ctx, args):
    from ... import extrude

    sketch = _sketch(ctx, args["sketch"])
    doc = sketch.Document
    doc.recompute()
    place = sketch.getGlobalPlacement()
    own = place.Rotation.multVec(App.Vector(0, 0, 1))
    # (the sketch's own normal is FreeCAD's, as saved: -Y on the Front plane, where x / y are
    # X / Z. Its offset and a new extrude go the way Fusion's Front plane counts, +Y, as the
    # dialogs and the AI tools do (step rules 6): that is the normal reported, so normal,
    # origin and extrudes_toward agree (the 2026-12-20 report: "normal -Y, origin +0.8,
    # extrudes_toward +Y"); the saved one is given beside it as own_normal)
    normal = own * -1.0 if extrude.on_front_plane(sketch) else own
    toward = own * extrude.new_extrude_side(sketch)
    placement = {
        "origin": [round(v, 6) + 0.0 for v in place.Base],
        "normal": [round(v, 6) + 0.0 for v in normal],
        "x_axis": [round(v, 6) + 0.0 for v in place.Rotation.multVec(App.Vector(1, 0, 0))],
        "y_axis": [round(v, 6) + 0.0 for v in place.Rotation.multVec(App.Vector(0, 1, 0))],
    }
    if (normal - own).Length > 1e-9:
        placement["own_normal"] = [round(v, 6) + 0.0 for v in own]
    info = {
        "id": sketch.Name,
        "label": sketch.Label,
        "placement": placement,
        "extrudes_toward": [round(v, 6) + 0.0 for v in toward],
        "geometry": [_geometry_row(sketch, i, g) for i, g in enumerate(sketch.Geometry)],
        "constraints": [],
    }
    support = sketch.AttachmentSupport
    if support:
        info["on"] = [
            "%s%s" % (obj.Label, ("." + subs[0]) if subs and subs[0] else "")
            for obj, subs in [
                (s[0], list(s[1]) if isinstance(s[1], (list, tuple)) else [s[1]]) for s in support
            ]
        ]
    try:
        from ... import sketch_dimension_names

        dimension_names = sketch_dimension_names.names(sketch)
    except Exception:
        dimension_names = {}
    for i, c in enumerate(sketch.Constraints):
        row = {"index": i, "type": c.Type}
        if c.Name:
            row["name"] = c.Name
        elif dimension_names.get(i):
            # the name Change Parameters shows (d7): formulas and set_sketch_dimension take it
            row["parameter"] = dimension_names[i]
        items = []
        for geo, pos in ((c.First, c.FirstPos), (c.Second, c.SecondPos), (c.Third, c.ThirdPos)):
            if geo is None or geo <= -2000:  # (-2000: FreeCAD's "no curve")
                continue
            items.append({"curve": geo, "point": POS_NAMES.get(pos, str(pos))})
        row["items"] = items
        if c.Type in DIMENSION_TYPES:
            try:
                q = sketch.getDatum(i)
                value = q.Value
                row["value"] = round(
                    math.degrees(value) if c.Type == "Angle" and "rad" in str(q.Unit) else value, 6
                )
                if c.Type == "Angle":
                    row["value"] = round(q.getValueAs("deg").Value, 6)
            except Exception:
                pass
            row["driving"] = bool(c.Driving)
            for path, expr in sketch.ExpressionEngine:
                # (bound with or without the leading dot: parameters.set_expression)
                if path.lstrip(".") in ("Constraints[%d]" % i, "Constraints.%s" % c.Name):
                    from ... import parameters_core

                    row["expression"] = parameters_core.from_freecad(expr, sketch.Name)
        info["constraints"].append(row)
    try:
        dof = sketch.solve()
        info["solver"] = {
            0: "solved",
            -1: "failed",
            -2: "redundant",
            -3: "conflicting",
            -4: "over-constrained",
        }.get(dof, str(dof))
    except Exception:
        pass
    try:
        info["degrees_of_freedom"] = int(
            sketch.getDoF() if hasattr(sketch, "getDoF") else sketch.DoF
        )
    except Exception:
        info["degrees_of_freedom"] = None
    if info["degrees_of_freedom"]:
        info["free_curves"] = _free_places(sketch)
    try:  # Fusion's padlock, as the browser and timeline show it (sketch_explain)
        from ... import sketch_explain

        info["fully_constrained"] = bool(sketch_explain.fully_constrained(sketch))
    except Exception:
        pass
    for key, prop in (
        ("conflicting", "Conflicting"),
        ("redundant", "Redundant"),
        ("malformed", "Malformed"),
    ):
        found = _list(getattr(sketch, prop + "Constraints", []))
        if found:
            info[key + "_constraints"] = [n - 1 for n in found]  # (FreeCAD counts from 1)
    areas = []
    try:
        for face in extrude.areas_unchanged(sketch):
            areas.append({"area_mm2": round(face.Area, 6), "point_inside": _inside(sketch, face)})
    except Exception:
        pass
    info["closed_areas"] = areas
    projected = _projected_rows(sketch)
    if projected:
        info["projected"] = projected
    kept = _kept_rows(sketch)
    if kept:
        info["kept_curves"] = kept
    from . import sketch3d_actions

    in_space = sketch3d_actions.listing(sketch)
    if in_space:
        info["curves_3d"] = in_space
    _page_sketch(info, int(args.get("start", 0)), args.get("limit", reply.CURVES))
    return json_result(info)


def _page_sketch(info, start, limit):
    """The curves and constraints from `start`, at most `limit` of each: a sketch of 500
    curves was 100,000 characters. Their indexes stay their own."""
    for key in ("geometry", "constraints", "closed_areas"):
        rows = info[key]
        shown, _left = reply.page(rows, limit, start if key != "closed_areas" else 0)
        info[key] = [reply.usual(row, construction=False, driving=True) for row in shown]
        if len(shown) < len(rows):
            info["%s_count" % key] = len(rows)
        if key != "closed_areas" and start + len(shown) < len(rows):
            info["more"] = "start: %d reads on" % (start + int(limit))


# -- projected and kept curves: listed, deleted one by one, their link broken (2026-12-18) ------
def _projected_rows(sketch):
    """The sketch's projected (purple) curves: Project's, Intersect's, Include 3D Geometry's
    in the sketch plane, by their index in that list (sketch_delete / sketch_break_link
    projected), with what they come from."""
    import Sketcher

    from ... import sketch_external

    rows = []
    for j, geo in enumerate(list(sketch.ExternalGeo)[2:]):
        # (as_curve: what sketch_constraint and sketch_dimension call it)
        row = {"index": j, "as_curve": -3 - j, "type": geo.TypeId.replace("Part::Geom", "")}
        try:
            facade = Sketcher.ExternalGeometryFacade(geo)
            ref = facade.Ref or ""
            row["profile"] = bool(facade.testFlag("Defining"))
            owner = ref.split(".", 1)[0]
            obj = sketch.Document.getObject(owner) if owner else None
            if obj is not None:
                sub = sketch_external.plain_sub(obj, sketch_external._sub_of(ref, owner))
                row["from"] = "%s.%s" % (owner, sub) if sub else owner
        except Exception:
            pass
        row.update(_geometry_fields(geo))
        rows.append(row)
    return rows


def _kept_sources(sketch):
    """{curves object: kind} of the curve objects the sketch keeps beside it that are taken
    one curve at a time: Included Curves ("included"), Project to Surface's
    ("project_to_surface"), Isoparametric ("isoparametric"), Intersection Curve's."""
    from ... import sketch_companions, sketch_include3d, sketch_intersection
    from ... import sketch_surface_curves, surface_iso

    found = {}
    for obj in sketch_companions.companions(sketch, "ProjectedCurves"):
        if sketch_include3d.is_included(obj):
            found[obj] = "included"
        elif sketch_surface_curves.is_surface_curves(obj):
            found[obj] = "isoparametric" if surface_iso.is_iso(obj) else "project_to_surface"
            if sketch_intersection.is_intersection(obj):
                found[obj] = "intersection_curve"
    return found


def _kept_rows(sketch):
    """The curves the sketch keeps beside it (3D curves that follow the model), each named
    "<object id>.<EdgeN | VertexN>" (sketch_delete / sketch_break_link kept)."""
    from ... import edge_kind, sketch_include3d, sketch_surface_curves

    rows = []
    for obj, kind in _kept_sources(sketch).items():
        try:
            if kind == "included":
                built = sketch_include3d.parts(obj) or {}
                for k, linked, sub in sketch_include3d.links(obj):
                    for j, piece in enumerate(built.get(k, [])):
                        name = sketch_include3d.name_of(obj, k, j)
                        if name is None:
                            continue
                        row = {"curve": "%s.%s" % (obj.Name, name), "kind": kind}
                        row["type"] = (
                            "point" if piece.ShapeType == "Vertex" else edge_kind.kind(piece)
                        )
                        source = getattr(linked, "Name", "?")
                        row["from"] = "%s.%s" % (source, sub.lstrip("?")) if sub else source
                        rows.append(row)
                continue
            for name, shape_kind in sketch_surface_curves.rows(obj):
                rows.append({"curve": "%s.%s" % (obj.Name, name), "kind": kind, "type": shape_kind})
        except Exception as exc:
            warn("get_sketch: %s: %s" % (obj.Label, exc))
    return rows


def _kept_picks(sketch, names, tool):
    """{curves object: [element names]} of `names` ("<object id>.<EdgeN | VertexN>", as
    get_sketch's kept_curves lists them). Raises UserError naming what does not fit."""
    kept = {o.Name: o for o in _kept_sources(sketch)}
    known = {row["curve"] for row in _kept_rows(sketch)}
    out = {}
    for text in names:
        owner, _dot, name = str(text).rpartition(".")
        if owner not in kept or text not in known:
            raise UserError(
                "%s: %s has no kept curve %r (get_sketch lists them under kept_curves)."
                % (tool, sketch.Name, text)
            )
        out.setdefault(kept[owner], []).append(name)
    return out


def _projected_indexes(sketch, indexes, tool):
    count = max(0, len(sketch.ExternalGeo) - 2)
    for index in indexes:
        if index >= count:
            raise UserError(
                "%s: %s has no projected curve %d (it has %d: get_sketch lists them under "
                "projected)." % (tool, sketch.Name, index, count)
            )
    return sorted(set(indexes))


def _take_kept(sketch, picks, break_link):
    """Delete (or Break Link) the kept curves `picks` {object: [names]}. Returns how many."""
    from ... import sketch_include3d, sketch_surface_curves

    done = 0
    for obj, names in picks.items():
        if sketch_include3d.is_included(obj):
            chosen = {sketch_include3d.piece_of(obj, n) for n in names} - {None}
            if break_link:
                done += sketch_include3d.break_links(sketch, obj, chosen)
            else:
                done += sketch_include3d.remove_pieces(sketch, obj, chosen)
            continue
        indexes = [sketch_surface_curves.index_of(obj, n) for n in names]
        indexes = [i for i in indexes if i is not None]
        if break_link:
            done += sketch_surface_curves.break_links(sketch, obj, indexes)
        else:
            done += sketch_surface_curves.remove(sketch, obj, indexes)
    return done


def _inside(sketch, face):
    """A point inside a sketch area, in sketch coordinates (for regions)."""
    try:
        points, triangles = face.tessellate(0.5)
        best = None
        for a, b, c in triangles:
            pa, pb, pc = points[a], points[b], points[c]
            area = ((pb - pa).cross(pc - pa)).Length
            if best is None or area > best[0]:
                best = (area, (pa + pb + pc) * (1.0 / 3.0))
        if best is not None:
            return _local(sketch, best[1])
    except Exception:
        pass
    return _local(sketch, face.CenterOfMass)


def _changed(ctx, sketch, work):
    """ctx.change(work) (one undo step). When it is refused, the curves lie exactly where they
    were: FreeCAD's solver starts again from where the failed try left them, so the recompute
    after taking it back moved the loose ones (a slot by 0.5 mm, for a refused Extend)."""
    from ... import sketch_geometry

    shot = sketch_geometry.snapshot(sketch)
    try:
        return ctx.change(work)
    except BaseException:
        try:
            if len(sketch.Geometry) == len(shot) and sketch_geometry.moved(sketch, shot):
                sketch_geometry.restore(sketch, shot)
                sketch.Document.recompute()
        except Exception as exc:
            warn("AI sketch: the curves were not put back: %s" % exc)
        raise


# -- drawing ------------------------------------------------------------------------------------
@action("add_to_sketch")
def add_to_sketch(ctx, args):
    from .. import formulas
    from ..ops import core
    from ..ops.sweep_loft_ops import draw_curves

    sketch = _sketch(ctx, args["sketch"])
    doc = sketch.Document
    construction = bool(args.get("construction"))

    notes = []
    held = {c.Name.split(".", 1)[0] for c in sketch.Constraints if c.Name}
    for item in args.get("geometry") or []:
        if item.get("name") in held and not {"line", "polyline"} & set(item):
            raise UserError(
                "%s has dimensions called %s.<something> already (get_sketch lists them): give the "
                "new shape another name." % (sketch.Name, item["name"])
            )
    # (unnamed shapes' dimensions are called g<number>.width...: a number not used yet. The
    # count of the constraints alone came round again after some were deleted, and the shape was
    # refused: "Duplicate constraint not allowed")
    taken = [int(n[1:]) for n in held if n[:1] == "g" and n[1:].isdigit()]
    number = max([len(sketch.Constraints)] + [n + 1 for n in taken])

    def work(merge=True):
        first = len(sketch.Geometry)
        left = ctx.untied = dict(ctx.formulas)  # (a parameter given as a size drives it)
        full = later = None
        if args.get("dimensions", "sizes") != "none" and not construction:
            full = outlines.Full(args.get("dimensions", "sizes"), left, notes)
            later = outlines.Full(args.get("dimensions", "sizes"), left, notes)
        if args.get("geometry"):
            core.draw(sketch, args["geometry"], first_index=number, notes=notes, full=full)
            formulas.bind_geometry(sketch, args["geometry"], left, number)
        if args.get("curves"):
            draw_curves(sketch, args["curves"], "add_to_sketch", full=later)
        added = list(range(first, len(sketch.Geometry)))
        if construction:
            for index in added:
                sketch.setConstruction(index, True)
        merged = _merge_twins(sketch, added) if merge else []
        for part in (full, later):  # (lines merged into others: joined only, as drawn)
            if part is not None and merged:
                core.join_curves(sketch, first)
                break
            if part is not None:
                part.finish(sketch)
                formulas.bind_tied(sketch, part.tied, left)
        added = list(range(first, len(sketch.Geometry)))
        doc.recompute()
        if "Invalid" in list(sketch.State):
            raise UserError(_invalid(sketch))
        return added, merged

    before = _broken(doc)
    added, merged = _change_merged(ctx, sketch, work)
    said = "".join(" " + note for note in dict.fromkeys(notes + merged))
    own = {
        item.get("name") or "g%d" % (i + number) for i, item in enumerate(args.get("geometry") or [])
    }
    said += where_words.size_words(sketch, said, own or {""})
    return ctx.done(
        "Done: %s. New curves %s in %s.%s" % (ctx.title, _span(added), sketch.Name, said),
        doc,
        before,
    )


def _merge_twins(sketch, added, guides_too=False):
    """A new line along a line already there gives up the stretch they share, as the SKETCH
    tab's Line and rectangles do (sketch_used_up.merge: no two lines on top of each other,
    2026-12-15). Returns what was done, in sentences. Raises MergeRefused."""
    from ... import sketch_used_up

    try:
        return sketch_used_up.merge(sketch, added, guides_too)[1]
    except sketch_used_up.MergeRefused:
        raise
    except Exception as exc:  # (never lose the drawing over it: it is drawn as given)
        warn("add to sketch: merging the new lines: %s" % exc)
        raise sketch_used_up.MergeRefused(str(exc))


def _change_merged(ctx, sketch, work):
    """_changed(ctx, sketch, work) (one undo step); when merging the new lines would leave the sketch
    worse (sketch_used_up.MergeRefused), it is all taken back and done again without the
    merge, and the answer says the line stays as given. Returns work's (added, sentences)."""
    from ... import sketch_used_up

    try:
        return _changed(ctx, sketch, work)
    except sketch_used_up.MergeRefused as exc:
        added, merged = _changed(ctx, sketch, lambda: work(False))
        return added, merged + [
            "A new line runs along a line already there and stays as given: taking out the "
            "stretch they share %s." % exc
        ]


def _span(indexes):
    if not indexes:
        return "(none)"
    if len(indexes) == 1:
        return str(indexes[0])
    return "%d to %d" % (indexes[0], indexes[-1])


def _broken(doc):
    from ..executor import _broken as broken

    return broken(doc)


def _invalid(sketch):
    """Why a change left the sketch invalid, in words (it is then taken back): conflicting,
    redundant or broken constraints, numbered from 0 as get_sketch numbers them (2026-12-16:
    it always said "conflicting", also of a redundant constraint)."""
    head = "Not done: it would leave the sketch invalid"
    try:
        from ... import sketch_explain

        sketch.solve()
        for found, what in (
            (sketch.ConflictingConstraints, "conflicting constraint%s %s: they cannot all be met"),
            (sketch.RedundantConstraints, "redundant constraint%s %s: the others already say it"),
            (
                getattr(sketch, "PartiallyRedundantConstraints", []),
                "partly redundant constraint%s %s: the others already say part of it",
            ),
            (sketch.MalformedConstraints, "broken constraint%s %s"),
        ):
            found = sorted(i - 1 for i in found or [] if i > 0)
            if not found:
                continue
            numbers = ", ".join("#%d" % i for i in found)
            text, _n = sketch_explain.words(sketch, found)
            text = sketch_checks.with_indexes(sketch, text)
            named = (" (%s)" % text) if text else ""
            return "%s, with %s." % (
                head, what % ("" if len(found) == 1 else "s", numbers + named)
            )
    except Exception as exc:
        warn("AI: %s" % exc)
    return head + " (the solver found no solution)."


# -- constraints --------------------------------------------------------------------------------
def _ref(item):
    return int(item["curve"]), POS[item.get("point", "whole")]


def _con(*args):
    import Sketcher

    return Sketcher.Constraint(*args)


def _constraint(sketch, kind, refs):
    """The Sketcher constraints of a kind for its items (looked at: sketch_checks)."""
    g1, p1 = refs[0]
    g2, p2 = refs[1] if len(refs) > 1 else (None, 0)
    if kind == "coincident":
        if p1 and p2:
            return [_con("Coincident", g1, p1, g2, p2)]
        if p1 or p2:
            point, curve = ((g1, p1), g2) if p1 else ((g2, p2), g1)
            return [_con("PointOnObject", point[0], point[1], curve)]
        raise UserError(
            "coincident needs at least one point (start, end or center): two whole curves "
            "cannot be made coincident (collinear, concentric or tangent may be meant)."
        )
    if kind == "point_on":
        if not p1 or p2:
            raise UserError("point_on takes a point first, then a whole curve.")
        return [_con("PointOnObject", g1, p1, g2)]
    if kind in ("horizontal", "vertical"):
        word = kind.capitalize()
        if len(refs) == 1:
            return [_con(word, g1)]
        if not (p1 and p2):
            raise UserError(
                "%s of two items needs two points (start, end or center); one line alone takes "
                "it whole." % kind
            )
        return [_con(word, g1, p1, g2, p2)]
    if kind in ("parallel", "equal", "collinear"):
        word = {"collinear": "Tangent"}.get(kind, kind.capitalize())
        return [_con(word, g1, g2)]  # (FreeCAD's line-line tangency is collinearity)
    if kind in ("tangent", "smooth", "perpendicular"):
        word = "Perpendicular" if kind == "perpendicular" else "Tangent"
        if p1 and p2:
            return [_con(word, g1, p1, g2, p2)]
        if p1:
            return [_con(word, g1, p1, g2)]
        return [_con(word, g1, g2)]
    if kind == "concentric":
        return [_con("Coincident", g1, 3, g2, 3)]
    if kind == "midpoint":  # (of a line; an arc's: _by_tool)
        return [_con("Symmetric", g2, 1, g2, 2, g1, p1)]
    if kind == "symmetric":  # (two points; whole curves: _by_tool)
        g3, p3 = refs[2]
        if p3:
            return [_con("Symmetric", g1, p1, g2, p2, g3, p3)]
        return [_con("Symmetric", g1, p1, g2, p2, g3)]
    if kind == "fix":
        if not p1:
            return [_con("Block", g1)]
        # (from the origin, as the SKETCH tab's Fix makes it: Unfix looks for it so. As
        # "point 0 at x" it could never be unfixed: the AI sketch hunt, 2026-12-21)
        point = sketch.getPoint(g1, p1)
        return [
            _con("DistanceX", -1, 1, g1, p1, point.x),
            _con("DistanceY", -1, 1, g1, p1, point.y),
        ]
    raise UserError("Unknown constraint %r." % kind)


def _by_tool(sketch, kind, refs):
    """The SKETCH tab's own tool for what FreeCAD has no single constraint for: a point at an
    arc's middle, two curves mirrored, a spline or ellipse touching a curve. None: a plain
    constraint does it (_constraint)."""
    from ... import sketch_constrain_tools as tools

    cls = None
    if kind == "midpoint" and sketch_checks.kind_of(sketch, refs[1][0]) not in sketch_checks.LINE:
        cls = tools.Midpoint
    elif kind == "symmetric" and not refs[0][1]:
        cls = tools.Symmetry
    elif kind in ("tangent", "smooth", "perpendicular"):
        cls = tools.Perpendicular if kind == "perpendicular" else tools.Tangent
        if refs[0][1]:
            # the ends given: a join (Coincident) that is there already gives way to it, as in
            # the SKETCH tab (it was refused: "the Coincident already makes it so")
            form = _constraint(sketch, kind, refs)

            class _AtEnds(cls):
                replace_first = True

                def forms(self, _picks):
                    return [form]

            cls = _AtEnds
    if cls is None:
        return None
    tool = _tool(cls, sketch)
    del tool.note  # (_tool's text hid the class's note())
    return tool


def _constrain_by_tool(ctx, sketch, tool, refs):
    """tool.constrain_one, as its last click does: (constraints added, the tool's note).
    Raises UserError with its words."""
    from ... import sketch_constrain_tools as tools

    count = len(sketch.Constraints)
    try:
        outcome = tool.constrain_one(refs)
    except tools.TakeBack as exc:
        outcome = exc.outcome
    except ValueError as exc:
        raise UserError("%s: %s" % (tool.title, str(exc).rstrip(".") + "."))
    if outcome is None or not outcome.ok:
        text = outcome.text if outcome is not None else "%s: could not be added." % tool.title
        raise UserError(
            _explained(ctx, sketch, text, outcome.culprits if outcome is not None else [])
        )
    now = len(sketch.Constraints)
    if now > count:
        return list(range(count, now)), outcome.note or ""
    return [now - 1], (
        "it takes the place of constraints that said the same: indexes have moved, call "
        "get_sketch again"
    )


def _check_items(sketch, items, beside=False):
    """beside: its projected curves too, -3 and down (get_sketch: as_curve)."""
    count = len(sketch.Geometry)
    for item in items:
        curve = int(item["curve"])
        projected = max(0, len(sketch.ExternalGeo) - 2) if beside else 0
        if curve >= count or curve < -2 - projected:
            more = ", down to %d its projected curves" % (-2 - projected) if projected else ""
            raise UserError(
                "The sketch has no curve %d (it has %s; -1 / -2 are its x / y "
                "axes%s)." % (curve, _count_said(count), more)
            )


# Fusion's names of the constraint tools (the titles sketch_explain's messages start with)
TITLES = {
    "coincident": "Coincident",
    "point_on": "Coincident",
    "symmetric": "Symmetry",
    "smooth": "Smooth",
    "fix": "Fix",
}


def _title(kind):
    return TITLES.get(kind, kind.replace("_", " ").capitalize())


def _explained(ctx, sketch, text, culprits):
    """sketch_explain's message for an AI answer: the culprits by index too (the AI deletes
    or changes them by index); highlighted in the window, as the dialogs do."""
    from ... import sketch_explain, sketch_explain_core

    if ctx.host.gui and culprits and _shown(sketch):
        try:
            sketch_explain.highlight(sketch, culprits)
        except Exception as exc:
            warn("AI sketch: the culprits were not highlighted (%s)" % exc)
    else:
        # (headless, or a sketch nobody can see: hidden after an extrude, its body hidden;
        # the rings and the selection would show nothing, review X6)
        text = text.replace(sketch_explain_core.SHOWN, "")
    text = sketch_checks.with_indexes(sketch, text)
    if culprits:
        text = text.rstrip().rstrip(".") + (
            " (constraint%s %s of %s: get_sketch lists them, sketch_delete removes one)."
            % ("s" if len(culprits) > 1 else "", ", ".join(str(i) for i in culprits), sketch.Name)
        )
        if getattr(ctx, "tool", "") == "sketch_dimension":
            # (a dimension asked for a size another dimension sets: the AI wanted that size,
            # or a formula on it; set_sketch_dimension changes the one there is)
            text = text.rstrip(".") + (
                ". To change that size or drive it with a formula, give it set_sketch_dimension "
                '{"sketch": "%s", "index": %d, "value" or "expression"}.' % (sketch.Name, culprits[0])
            )
    return text


def _shown(sketch):
    """True when the person can see the sketch in the window: open in edit, or shown with
    every container above it (a body, a component) shown."""
    from ... import bodies

    try:
        import FreeCADGui as Gui

        gdoc = Gui.getDocument(sketch.Document.Name)
        editing = gdoc.getInEdit() if gdoc is not None else None
        if editing is not None and getattr(editing, "Object", None) == sketch:
            return True
        if not bodies.is_shown(sketch):
            return False
        parent = sketch.getParentGeoFeatureGroup()
        while parent is not None:
            if not bodies.is_shown(parent):
                return False
            parent = parent.getParentGeoFeatureGroup()
        return True
    except Exception:
        return False


def _listed(sketch, new):
    """The constraints the last solve called redundant, apart from `new`, on the curves
    connected to them (sketch_explain.component)."""
    from ... import sketch_explain

    _conflicting, redundant = sketch_explain.bad_sets(sketch)
    near = sketch_explain.component(sketch, new)
    return sorted(i for i in redundant if i not in new and i in near)


def _unmet(sketch, title, added):
    """The solver found no way to meet the constraints `added` and names nothing they fight:
    what else is on those curves, as the place to look, or that nothing is (it always said
    they do "not fit the sketch's other constraints", also in a sketch without any)."""
    from ... import sketch_explain, sketch_explain_core

    near = set()
    for index in added:
        near |= set(sketch_explain._neighbours(sketch, index))
    words, _count = sketch_explain.words(sketch, sorted(near - set(added)))
    if words:
        return sketch_explain_core.refused_unmet(title, words)
    return (
        "%s: not added, the solver finds no way to meet it with these curves as they are. "
        "Nothing else holds them: check the items and the value, or draw the curves nearer to "
        "where they should end up first." % title
    )


def _add_checked(ctx, sketch, constraints, title):
    """Add constraints; if one conflicts with the sketch or says what it says already, take
    them out again and say which constraints it fights or repeats, in the words the
    sketch's own tools use (sketch_explain)."""
    from ... import sketch_explain

    first = len(sketch.Constraints)
    before = sketch.solve()
    sketch.addConstraint(constraints)
    added = list(range(first, len(sketch.Constraints)))
    finding = sketch_explain.check_new(sketch, added, probe=True)
    code = sketch.solve() if not finding else -1
    if not finding and code != 0 and before == 0:
        # the solver failed without listing the new ones (two fixed circles made
        # concentric: it lists the Blocks): the others it lists are what they fight
        culprits = sketch_explain.conflict_culprits(sketch, added) or _listed(sketch, added)
        if culprits:
            finding = sketch_explain.Finding("conflict", added, culprits)
    if finding or (code != 0 and before == 0):
        text = ""
        if finding:
            sketch_explain.log_finding("AI " + title, sketch, finding)
            text = sketch_explain.refusal(sketch, title, finding)
            if finding.kind == "conflict" and not finding.culprits:
                text = _unmet(sketch, title, added)
            text = _explained(ctx, sketch, text, finding.culprits)
        for index in sorted(added, reverse=True):
            sketch.delConstraint(index)
        sketch.solve()
        error = UserError(
            text
            or "%s: not added, it does not fit the sketch's other constraints "
            "(over-constrained)." % title
        )
        error.finding = finding
        raise error
    return added


class _AlreadySo(Exception):
    """The dimension asked for is there already: nothing to do (its words)."""


def _give_way(ctx, sketch, constraints, title, now=None, formula=None):
    """_add_checked, where what an outline got by itself (outlines.define) gives way to what is
    asked for: the dimension that says the same is taken out for it (an L drawn with its
    thickness as a side, then "that side is t"); else all of it, and what still fits is put
    back. Returns (constraints added, a sentence or ""). now: what the new dimension measures
    at present; formula: the one it is to follow."""
    try:
        return _add_checked(ctx, sketch, constraints, title), ""
    except UserError as exc:
        refused = exc
    own = {
        i: c.Name for i, c in outlines.own(sketch).items() if not _in_a_formula(sketch, c.Name)
    }
    finding = getattr(refused, "finding", None)
    sizes = [i for i in own if sketch.Constraints[i].Type in DIMENSION_TYPES]
    if now is None and finding and finding.kind == "redundant":
        if not set(sizes) & set(finding.culprits):
            raise refused  # (its shape says so already, not a dimension)
    if now is not None:
        same = [
            i
            for i, c in enumerate(sketch.Constraints)
            if c.Type in DIMENSION_TYPES
            and c.Type != "Angle"
            and abs(abs(sketch.getDatum(i).Value) - abs(now)) < 1e-6
        ]
        if formula is not None:
            held = dict(sketch.ExpressionEngine)
            for i in same:
                name = sketch.Constraints[i].Name
                text = held.get(".Constraints[%d]" % i) or held.get("Constraints[%d]" % i)
                text = text or held.get(".Constraints.%s" % name) or held.get("Constraints." + name)
                if text and _bare_formula(text) == _bare_formula(formula):
                    raise _AlreadySo("%s = %s" % (name or "constraint %d" % i, formula))
        # (by name: one tried and put back gets a new number, and so do those after it)
        for name in [own[i] for i in sizes if i in same]:
            took = outlines.take_out(sketch, [name])
            try:
                added = _add_checked(ctx, sketch, constraints, title)
            except UserError:
                outlines.put_back(sketch, took)
                continue
            return added, " It takes the place of the outline's own %s." % name
    again = lambda: (_add_checked(ctx, sketch, constraints, title), "")
    return _all_give_way(sketch, again, refused)


def _all_give_way(sketch, again, refused):
    """Everything an outline got by itself taken out, what was asked for tried `again` (->
    (constraints added, a note)), and what still fits put back. `refused` is raised when it
    does not fit even so."""
    own = [c.Name for c in outlines.own(sketch).values() if not _in_a_formula(sketch, c.Name)]
    if not own:
        raise refused
    took = outlines.take_out(sketch, own)
    try:
        added, said = again()
    except UserError:
        outlines.put_back(sketch, took)
        raise refused
    gone = outlines.put_back(sketch, took)
    sketch.Document.recompute()  # (a formula among the new ones is worked out only here)
    if sketch.solve() != 0:
        gone = [row[0] for row in outlines.take_out(sketch, own)] + gone
        sketch.Document.recompute()
        if sketch.solve() != 0:
            raise refused
    if gone:
        said += " The outline's own %s gave way to it." % ", ".join(gone[:6])
    return added, said


def _bare_formula(text):
    """A formula without spaces, brackets and the parameters' table: "<<Parameters>>.t" = "t"."""
    return re.sub(r"<<[^>]*>>\.|\b[A-Za-z_]\w*\.(?=[A-Za-z_])|\bF180_|[\s()]", "", str(text)).lower()


def _in_a_formula(sketch, name):
    """Whether a formula somewhere uses this constraint by its name, or drives it."""
    if not name:
        return False
    for obj in sketch.Document.Objects:
        for path, text in getattr(obj, "ExpressionEngine", None) or []:
            if "Constraints.%s" % name in text or (obj is sketch and path.endswith(name)):
                return True
    return False


def _tool_constraint(ctx, sketch, kind, items):
    """Curvature and Fix/Unfix's unfix by the SKETCH tab's own tools
    (sketch_constrain_tools.Curvature.constrain, Fix._unfix). Returns (constraints added,
    the tool's note)."""
    from ... import sketch_constrain_tools as tools

    picks = sketch_checks.constraint(sketch, kind, [_ref(i) for i in items])
    first = len(sketch.Constraints)
    if kind == "unfix":
        tool = _tool(tools.Fix, sketch)
        item = picks[0]
        if not tool.is_fixed(item) and not item[1] and tool.is_fixed((item[0], 1)):
            item = (item[0], 1)  # (a sketch point locked by its two distances)
        if not tool.is_fixed(item):
            raise UserError(
                "Unfix: %s is not fixed (get_sketch lists the constraints: a fixed curve has a "
                "Block, a fixed point a DistanceX and a DistanceY from the origin)."
                % sketch_checks.said_item(sketch, item)
            )
        tools.Fix._unfix(tool, item)
        return [], "freed"
    tool = _tool(tools.Curvature, sketch)
    kinds = [tool.kind_of(p) for p in picks]
    if not any(k in tools.SPLINE for k in kinds) or any(p[1] for p in picks):
        raise UserError(
            "curvature takes a spline and the line, arc or spline it joins (whole curves)."
        )
    try:
        note = tools.Curvature.constrain(tool, picks)
    except ValueError as exc:
        raise UserError("Curvature: %s." % exc)
    added = list(range(first, len(sketch.Constraints)))
    code = sketch.solve()
    if code != 0:
        for index in sorted(added, reverse=True):
            sketch.delConstraint(index)
        sketch.solve()
        raise UserError("Curvature: not added, it does not fit the sketch's other constraints.")
    return added, note or ""


def _free_places(sketch, most=12):
    """The curves that can still move or change size (FreeCAD tells the curve; which of its
    ends it gives is not reliable: a line whose end moves is listed by its start)."""
    try:
        found = sorted({g for g, _pos in sketch.getGeometryWithDependentParameters() if g >= 0})
    except Exception:
        return []
    return found if len(found) <= most else found[:most]


def _freedom(sketch):
    """What is left to say about a sketch after a constraint or dimension: an agent cannot see
    the curves turn from blue to black."""
    try:
        left = int(sketch.getDoF() if hasattr(sketch, "getDoF") else sketch.DoF)
    except Exception:
        return ""
    if left <= 0:
        return " %s is fully constrained now." % sketch.Name
    places = _free_places(sketch)
    return " %s has %d degree%s of freedom left%s." % (
        sketch.Name,
        left,
        "" if left == 1 else "s",
        " (curves still free: %s)" % ", ".join(map(str, places)) if places else "",
    )


@action("sketch_constraint")
def sketch_constraint(ctx, args):
    sketch = _sketch(ctx, args["sketch"])
    _check_items(sketch, args["items"], beside=True)
    doc = sketch.Document
    if args["kind"] in ("curvature", "unfix"):

        def own():
            added, note = _tool_constraint(ctx, sketch, args["kind"], args["items"])
            doc.recompute()
            return added, note

        before = _broken(doc)
        added, note = _changed(ctx, sketch, own)
        return ctx.done(
            "Done: %s%s%s."
            % (
                ctx.title,
                (
                    (", constraint %s of %s" % (_span(added), sketch.Name))
                    if added
                    else " in %s" % sketch.Name
                ),
                (" (%s)" % note.strip().rstrip(".")) if note and note != "freed" else "",
            ),
            doc,
            before,
        )

    kind = args["kind"]
    refs = sketch_checks.constraint(sketch, kind, [_ref(i) for i in args["items"]])

    def work():
        solved = sketch.solve() == 0  # (in the undo step: a solve moves loose curves a little)
        tool = _by_tool(sketch, kind, refs)
        if tool is not None:
            try:
                added, said = _constrain_by_tool(ctx, sketch, tool, refs)
            except UserError as refused:
                again = lambda: _constrain_by_tool(ctx, sketch, _by_tool(sketch, kind, refs), refs)
                added, said = _all_give_way(sketch, again, refused)
        else:
            added, said = _give_way(ctx, sketch, _constraint(sketch, kind, refs), _title(kind))
        doc.recompute()
        if solved and sketch.solve() != 0:
            # (it fitted when it was tried, and not when the sketch was solved again: a sketch
            # that conflicts was answered with "Done")
            raise UserError(_invalid(sketch))
        return added, said

    before = _broken(doc)
    added, said = _changed(ctx, sketch, work)
    note = " (tangent: the solver keeps G1 here)" if kind == "smooth" else ""
    if said:
        note += " (%s)" % said.strip().rstrip(".")
    return ctx.done(
        "Done: %s%s, constraint %s of %s.%s"
        % (ctx.title, note, _span(added), sketch.Name, _freedom(sketch)),
        doc,
        before,
    )


@action("sketch_autoconstrain")
def sketch_autoconstrain(ctx, args):
    """SKETCH > CONSTRAINTS > AutoConstrain (sketch_autoconstrain.py): the results listed
    (preview), or one of them added."""
    from ... import sketch_autoconstrain as engine

    sketch = _sketch(ctx, args["sketch"])
    doc = sketch.Document
    datum = (-1, 1)
    if args.get("datum"):
        _check_items(sketch, [args["datum"]], beside=True)
        datum = tuple(_ref(args["datum"]))
        if not datum[1]:
            raise UserError("datum is a point: give the curve's point too (start, end, center).")
    tolerance = float(args.get("tolerance", 0.0))
    wanted = args.get("result", "best")
    before = _broken(doc)

    def work():
        try:
            results = engine.propose(
                sketch, datum, tolerance, fix_splines=bool(args.get("fix_splines"))
            )
        except engine.AutoConstrainError as exc:
            raise UserError("AutoConstrain: %s." % exc)
        found = [r for r in results if wanted in ("best", r.style)]
        if not found:
            raise UserError(
                "AutoConstrain has no %s result here (it is left out when it says the same as "
                "another, and symmetric when the drawing has no two equal halves). There are: "
                "%s." % (wanted, ", ".join(r.style for r in results))
            )
        if args.get("preview"):
            return results, None
        try:
            engine.apply(sketch, found[0])
        except engine.AutoConstrainError as exc:
            raise UserError("AutoConstrain: %s." % exc)
        doc.recompute()
        return results, found[0]

    if args.get("preview"):
        results, _none = work()
        return ctx.done(
            "AutoConstrain could add to %s (nothing is changed): %s"
            % (sketch.Name, " ".join("%s: %s" % (r.style, r.text) for r in results)),
            doc,
            before,
        )
    _results, result = _changed(ctx, sketch, work)
    text = "Done: AutoConstrain (%s): %s" % (result.style, result.text)
    if result.left:
        text += " Still free to move: %s." % engine.curve_words(sketch, result.loose)
    if result.moved:
        text += " Curves moved a little (Modify Geometry): %s." % ", ".join(
            str(g) for g in sorted(result.moved)
        )
    return ctx.done(text, doc, before)


def _point(sketch, ref):
    g, p = ref
    if g == -1 and p in (0, 1):
        return App.Vector(0, 0, 0)
    return sketch.getPoint(g, p if p else 1)


def _measured(sketch, kind, refs):
    """What a new dimension measures now (its starting value when a formula drives it)."""
    if kind in ("radius", "diameter"):
        geo = sketch.Geometry[refs[0][0]]
        return geo.Radius * (2.0 if kind == "diameter" else 1.0)
    if kind == "angle":
        if len(refs) == 1 and sketch_checks.kind_of(sketch, refs[0][0]) == "ArcOfCircle":
            geo = sketch.Geometry[refs[0][0]]  # (how far it goes round)
            return math.degrees(geo.LastParameter - geo.FirstParameter)

        def direction(g):
            if g == -1:
                return App.Vector(1, 0, 0)
            if g == -2:
                return App.Vector(0, 1, 0)
            geo = sketch.Geometry[g]
            return geo.EndPoint - geo.StartPoint

        a = direction(refs[0][0])
        b = direction(refs[1][0]) if len(refs) > 1 else App.Vector(1, 0, 0)
        return math.degrees(a.getAngle(b))
    if len(refs) == 1:
        geo = sketch.Geometry[refs[0][0]]
        delta = geo.EndPoint - geo.StartPoint
    elif refs[1][1] == 0:  # a point and a line, a circle or an axis
        point = _point(sketch, refs[0])
        if refs[1][0] < 0:
            return abs(point.y if refs[1][0] == -1 else point.x)
        geo = sketch.Geometry[refs[1][0]]
        if hasattr(geo, "Radius"):
            return abs((point - geo.Center).Length - geo.Radius)
        line = geo.EndPoint - geo.StartPoint
        foot = geo.StartPoint + line * ((point - geo.StartPoint).dot(line) / line.dot(line))
        delta = point - foot
        return delta.Length
    else:
        delta = _point(sketch, refs[1]) - _point(sketch, refs[0])
    if kind == "distance_x":
        return delta.x
    if kind == "distance_y":
        return delta.y
    return delta.Length


def _count_said(count):
    return "none" if not count else ("only 0" if count == 1 else "0 to %d" % (count - 1))


def _dimension(kind, refs, value):
    word = {
        "distance": "Distance",
        "distance_x": "DistanceX",
        "distance_y": "DistanceY",
        "radius": "Radius",
        "diameter": "Diameter",
        "angle": "Angle",
    }[kind]
    if kind == "angle":
        value = math.radians(value)
        if len(refs) == 1:
            return _con("Angle", refs[0][0], value)
        return _con("Angle", refs[0][0], refs[1][0], value)
    if kind in ("radius", "diameter"):
        return _con(word, refs[0][0], value)
    if len(refs) == 1:
        if refs[0][1]:
            raise UserError("a %s of one item takes a whole line" % kind)
        if kind in ("distance_x", "distance_y"):
            # from the line's start to its end (the same signed value), as FreeCAD's and
            # Fission's own dimension tools make it: FreeCAD's sketch fillet turns a DistanceX /
            # DistanceY of the line itself round when the corner is the line's start
            # (sketch_fillet_tool.keep_directions), and the shape turned over (2026-12-15)
            line = refs[0][0]
            return _con(word, line, 1, line, 2, value)
        return _con(word, refs[0][0], value)
    (g1, p1), (g2, p2) = refs
    if not p1:
        raise UserError("the first item of a distance is a point (start, end or center)")
    if not p2:
        if kind != "distance":
            raise UserError("%s between a point and a line: give two points" % kind)
        return _con("Distance", g1, p1, g2, value)
    if g1 == -1 and p1 == 0:
        p1 = 1
    return _con(word, g1, p1, g2, p2, value)


def _formula_value(doc, text, angle):
    """What a formula for a dimension gives now (mm or degrees). Raises ParameterError with
    what is wrong with it, UserError when it gives no number (a division by 0)."""
    from ... import parameters

    value = parameters.read(doc, text, "angle" if angle else "length", unit="mm").value
    if value is None or not math.isfinite(value):
        raise UserError(
            "%s gives no number now (it divides by zero): change the formula or the parameters "
            "in it." % text.strip()
        )
    return value


@action("sketch_dimension")
def sketch_dimension(ctx, args):
    from ... import parameters

    sketch = _sketch(ctx, args["sketch"])
    _check_items(sketch, args["items"], beside=True)
    kind = args["kind"]
    refs = sketch_checks.dimension(sketch, kind, [_ref(i) for i in args["items"]])
    doc = sketch.Document
    arc = kind == "angle" and len(refs) == 1 and sketch_checks.kind_of(
        sketch, refs[0][0]
    ) == "ArcOfCircle"
    if args.get("name"):
        sketch_checks.free_name(sketch, args["name"], "sketch_dimension")
    if "value" in args:
        value = float(args["value"])
        sketch_checks.size(kind, value, arc)
    else:
        # (the formula first: a wrong one was answered with what the dimension fights)
        sketch_checks.size(kind, _formula_value(doc, args["expression"], kind == "angle"), arc)
        value = _measured(sketch, kind, refs)
    now = None if kind == "angle" else _measured(sketch, kind, refs)
    gave_way = []

    def work():
        new = [_dimension(kind, refs, value)]
        added, note = _give_way(ctx, sketch, new, "Dimension", now, args.get("expression"))
        gave_way.append(note)
        index = added[0]
        if args.get("name"):
            sketch.renameConstraint(index, args["name"])
        if args.get("expression"):
            parameters._set(
                sketch, ".Constraints[%d]" % index, args["expression"], parameters.user_names(doc)
            )
        doc.recompute()
        if "Invalid" in list(sketch.State):
            raise UserError("The sketch could not take that dimension.")
        return index

    before = _broken(doc)
    were = change_notes.sketch_points(sketch)
    try:
        index = _changed(ctx, sketch, work)
    except _AlreadySo as exc:
        return bridge_core.result(
            "Done already: %s in %s, nothing was changed." % (exc, sketch.Name)
        )
    shown = sketch.getDatum(index)
    return ctx.done(
        "Done: %s, constraint %d of %s = %s.%s%s"
        % (
            ctx.title,
            index,
            sketch.Name,
            _value_text(shown, doc),
            _freedom(sketch),
            "".join(gave_way) + change_notes.moved_words(sketch, were, index),
        ),
        doc,
        before,
    )


def _dimension_change(ctx, sketch, args):
    """One change of set_sketch_dimension, checked: {"index", "said", "put", "conflict"}. put()
    gives the dimension its value or formula (no recompute); conflict() is the refusal in
    words when the sketch cannot take it."""
    from ... import parameters

    doc = sketch.Document
    if "constraint" in args:
        found = [i for i, c in enumerate(sketch.Constraints) if c.Name == args["constraint"]]
        if not found:
            # (also the name Change Parameters shows for an unnamed one: d7)
            from ... import sketch_dimension_names

            found = [
                i
                for i, name in sorted(sketch_dimension_names.names(sketch).items())
                if name == args["constraint"]
            ]
        if not found:
            names = [c.Name for c in sketch.Constraints if c.Name]
            raise UserError(
                "%s has no dimension called %r (named ones: %s)."
                % (sketch.Name, args["constraint"], ", ".join(names) or "none")
            )
        index = found[0]
    else:
        index = int(args["index"])
        if index >= len(sketch.Constraints):
            raise UserError(
                "%s has no constraint %d (it has %s: get_sketch lists them)."
                % (sketch.Name, index, _count_said(len(sketch.Constraints)))
            )
    c = sketch.Constraints[index]
    if c.Type not in DIMENSION_TYPES:
        raise UserError(
            "Constraint %d is a %s, not a dimension: it has no value to change (get_sketch lists "
            "the dimensions with their value; sketch_dimension adds one)." % (index, c.Type)
        )
    path = ".Constraints[%d]" % index

    from ... import sketch_explain_core

    offset = sketch_explain_core.is_offset(c.Type, c.First, c.Second)
    wanted = None
    if "value" in args:
        wanted = float(args["value"])
    elif args["expression"].strip():
        try:
            # (a formula is checked as a typed number is: the report's negative expression
            # on an offset's dimension left the sketch failing to solve)
            kind = "angle" if c.Type == "Angle" else "length"
            wanted = parameters.read(doc, args["expression"], kind, unit="mm").value
        except Exception:
            wanted = None  # (parameters._set says what is wrong with it)
        if wanted is not None and not math.isfinite(wanted):
            _formula_value(doc, args["expression"], c.Type == "Angle")
    if wanted is not None and c.Type == "Angle":
        sketch_checks.size("angle", wanted, c.Second in (None, -2000) and c.First >= 0
                           and sketch_checks.kind_of(sketch, c.First) == "ArcOfCircle")
    if wanted is not None and sketch_explain_core.bad_size(c.Type, wanted, offset):
        if _offset_dimension(sketch, c):
            raise UserError(
                "Dimension %d is the distance of an offset: it must be more than 0 (this "
                "gives %g mm). To put the offset on the other side, delete its curves "
                "(sketch_delete) and offset again with the distance of the other sign."
                % (index, wanted)
            )
        if "value" in args:
            raise UserError("The value must be more than 0.")
        raise UserError(
            "The value must be more than 0 (%s gives %g)." % (args["expression"].strip(), wanted)
        )

    def conflict():
        """The value does not fit: name what it fights (FreeCAD's failed solve still knows),
        in the words of the dimension box (sketch_explain)."""
        from ... import sketch_explain

        try:
            culprits = sketch_explain.conflict_culprits(sketch, [index])
        except Exception:
            culprits = []
        if not culprits:
            return UserError(
                "The sketch cannot take that value (it would break its other constraints)."
            )
        words, _count = sketch_explain.words(sketch, culprits)
        text = sketch_explain_core.value_conflict(words)
        return UserError(_explained(ctx, sketch, text, culprits))

    def put():
        if "value" in args:
            parameters.set_expression(sketch, path, None)
            unit = "deg" if c.Type == "Angle" else "mm"
            try:
                sketch.setDatum(index, App.Units.Quantity("%r %s" % (float(args["value"]), unit)))
            except Exception:
                raise conflict()  # (FreeCAD: "Negative datum values are not valid")
        elif args["expression"].strip():
            parameters._set(sketch, path, args["expression"], parameters.user_names(doc))
        else:
            parameters.set_expression(sketch, path, None)

    was = _value_text(sketch.getDatum(index), sketch.Document)

    def said():
        name = c.Name or _dimension_name(sketch, index) or "dimension %d" % index
        now = _value_text(sketch.getDatum(index), sketch.Document)
        return "%s = %s%s" % (name, now, "" if now == was else " (was %s)" % was)

    return {"index": index, "said": said, "put": put, "conflict": conflict}


def _put_all(changes):
    """Every change in turn; one that only fits after another waits for it (a width that must
    grow before the hole's distance in it can)."""
    waiting = list(changes)
    while waiting:
        refused = []
        for change in waiting:
            try:
                change["put"]()
            except UserError as exc:
                refused.append((change, exc))
        if len(refused) == len(waiting):
            raise refused[0][1]
        waiting = [change for change, _exc in refused]


@action("set_sketch_dimension")
def set_sketch_dimension(ctx, args):
    from ... import parameters

    sketch = _sketch(ctx, args["sketch"])
    doc = sketch.Document
    wanted = args["set"] if "set" in args else [args]
    changes = [_dimension_change(ctx, sketch, one) for one in wanted]
    twice = [c for i, c in enumerate(changes) if c["index"] in [x["index"] for x in changes[:i]]]
    if twice:
        raise UserError("%s is given twice in set." % twice[0]["said"]().split(" = ")[0])

    def work():
        solved_before = sketch.solve() == 0
        _put_all(changes)
        doc.recompute()
        if "Invalid" in list(sketch.State) or (solved_before and sketch.solve() != 0):
            raise changes[-1]["conflict"]()
        held = parameters.keep_sketches(doc, shots)
        if held:
            raise UserError(held)

    shots = parameters._sketch_shots(doc)
    before = _broken(doc)
    were = change_notes.sketch_points(sketch)
    places = change_notes.places(doc)
    _changed(ctx, sketch, work)
    moved = ""
    if len(changes) == 1:
        index = changes[0]["index"]
        moved = change_notes.moved_words(sketch, were, index)
        moved = moved or change_notes.stayed_near_words(doc, places, sketch, index)
    return ctx.done(
        "Done: %s.%s" % (", ".join(c["said"]() for c in changes), moved),
        doc,
        before,
    )


def _drop_repeated(sketch):
    """After a delete: FreeCAD ties what is left at a corner to each other, and a constraint
    can then say what others say (the sketch was left invalid, "It has a redundant
    constraint"). Those go too, the ones that are no dimension. Returns the sentence saying
    so, or ""."""
    gone = []
    for _ in range(8):
        if sketch.solve() == 0 or sketch.ConflictingConstraints:
            break
        cons = sketch.Constraints
        found = [
            i - 1
            for i in sketch.RedundantConstraints
            if 0 < i <= len(cons) and cons[i - 1].Type not in DIMENSION_TYPES
        ]
        if not found:
            break
        gone.append(cons[max(found)].Type)
        sketch.delConstraint(max(found))
    if not gone:
        return ""
    return " Of these, %s went because the others say the same now." % ", ".join(gone)


@action("sketch_delete")
def sketch_delete(ctx, args):
    sketch = _sketch(ctx, args["sketch"])
    doc = sketch.Document
    curves = sorted(set(args.get("curves") or []))
    constraints = sorted(set(args.get("constraints") or []), reverse=True)
    # projected (purple) curves and kept 3D curves one by one, as Delete in the window
    projected = _projected_indexes(sketch, args.get("projected") or [], "sketch_delete")
    kept = _kept_picks(sketch, args.get("kept") or [], "sketch_delete")
    for index in curves:
        if index >= len(sketch.Geometry):
            raise UserError(
                "%s has no curve %d (it has %s: get_sketch lists them)."
                % (sketch.Name, index, _count_said(len(sketch.Geometry)))
            )
    for index in constraints:
        if index >= len(sketch.Constraints):
            raise UserError(
                "%s has no constraint %d (it has %s: get_sketch lists them)."
                % (sketch.Name, index, _count_said(len(sketch.Constraints)))
            )
    # a point held at an arc's middle goes as one constraint, its hidden helpers with it
    # (sketch_arc_middle.delete_also, as Delete in the window)
    from ... import sketch_arc_middle, sketch_dimension_names

    # the dimensions' names kept first: the ones after a deleted one keep theirs
    sketch_dimension_names.keep(sketch)
    from ... import parameters

    gone_dims = [
        i
        for i, c in enumerate(sketch.Constraints)
        if c.Type in sketch_dimension_names.DIMENSION_TYPES
        and (i in constraints or {c.First, c.Second, c.Third} & set(curves))
    ]
    refused = parameters.refuse_dimension_delete(sketch, gone_dims) if gone_dims else ""
    if refused:
        raise UserError("Not deleted: %s" % refused)

    names = ["Edge%d" % (i + 1) for i in curves] + ["Constraint%d" % (i + 1) for i in constraints]
    extra = sketch_arc_middle.delete_also(sketch, names)
    curves = sorted(set(curves) | {int(n[4:]) - 1 for n in extra if n.startswith("Edge")})
    constraints = sorted(
        set(constraints) | {int(n[10:]) - 1 for n in extra if n.startswith("Constraint")},
        reverse=True,
    )

    taken = {}

    before_count = (len(sketch.Geometry), len(sketch.Constraints))

    def work():
        from ... import sketch_external

        solved = sketch.solve() == 0
        for index in constraints:
            sketch.delConstraint(index)
        if curves:
            sketch.delGeometries(curves)
        if projected:
            taken["projected"] = sketch_external.take_curves(sketch, projected)[0]
        if kept:
            taken["kept"] = _take_kept(sketch, kept, break_link=False)
        if solved:
            taken["repeated"] = _drop_repeated(sketch)
        doc.recompute()

    before = _broken(doc)
    _changed(ctx, sketch, work)
    # (what really went: a curve takes the constraints on it along; "0 constraint(s)" was said)
    words = "%d curve(s) and %d constraint(s)" % (
        max(len(curves), before_count[0] - len(sketch.Geometry)),
        max(len(constraints), before_count[1] - len(sketch.Constraints)),
    )
    if projected or kept:
        words += ", %d projected curve(s) and %d kept curve(s)" % (
            taken.get("projected", 0),
            taken.get("kept", 0),
        )
    return ctx.done(
        "Done: deleted %s of %s.%s Indexes have moved: call get_sketch again."
        % (words, sketch.Name, taken.get("repeated") or ""),
        doc,
        before,
    )


@action("sketch_break_link")
def sketch_break_link(ctx, args):
    """Fusion's right-click > Break Link: projected curves become the sketch's own curves
    where they are, kept 3D curves (included, Project to Surface, Isoparametric) the
    sketch's own 3D curves; they no longer follow the model."""
    from ... import sketch3d, sketch_external

    sketch = _sketch(ctx, args["sketch"])
    doc = sketch.Document
    projected = _projected_indexes(sketch, args.get("projected") or [], "sketch_break_link")
    kept = _kept_picks(sketch, args.get("kept") or [], "sketch_break_link")
    made = {}

    def work():
        if projected:
            made["own"] = sketch_external.take_curves(sketch, projected, keep_as_own=True)[1]
        if kept:
            made["kept"] = _take_kept(sketch, kept, break_link=True)
        doc.recompute()
        if not made.get("own") and not made.get("kept"):
            raise UserError("sketch_break_link: nothing became %s's own." % sketch.Name)

    before = _broken(doc)
    _changed(ctx, sketch, work)
    parts = []
    if projected:
        own = made.get("own") or []
        parts.append(
            "%d projected curve(s) became its own curves (%s)"
            % (len(own), ", ".join("curve %d" % n for n in own) or "none")
        )
    if kept:
        found = sketch3d.curves_of(sketch)
        parts.append(
            "%d kept curve(s) became its own 3D curves%s"
            % (made.get("kept", 0), " (in %s)" % found.Name if found is not None else "")
        )
    return ctx.done(
        "Done: Break Link in %s: %s; they no longer follow the model. Indexes have moved: "
        "call get_sketch again." % (sketch.Name, "; ".join(parts)),
        doc,
        before,
    )


@action("sketch_text")
def sketch_text(ctx, args):
    from ... import text, text_core

    sketch = _sketch(ctx, args["sketch"])
    doc = sketch.Document
    spec = text.default_spec()
    for key in (
        "text",
        "height",
        "font",
        "bold",
        "italic",
        "angle",
        "h_align",
        "v_align",
        "spacing",
        "width",
        "frame_height",
    ):
        if key in args:
            spec[key] = args[key]
    spec["corner"] = tuple(args.get("corner", (0.0, 0.0)))
    if "path" in args:
        index = args["path"]["curve"]
        if index >= sketch.GeometryCount:
            raise UserError(
                "%s has no curve %d to write along (get_sketch lists them)." % (sketch.Label, index)
            )
        spec["type"] = "path"
        spec["path_id"] = text.geo_id(sketch, index)
        spec["above"] = args["path"].get("side", "above") == "above"
    note = ""
    if args.get("font"):
        # (a font that is not on this computer is replaced: the answer said nothing of it)
        try:
            used = text.resolve_font(spec["font"], spec["bold"], spec["italic"])[3]
            if text.resolve_font(spec["font"], spec["bold"], spec["italic"])[4]:
                note = (
                    " The font %r is not installed on this computer: the text uses %r."
                    % (spec["font"], used)
                )
        except text.TextError as exc:
            raise UserError(str(exc))
    if not spec.get("width") or not spec.get("frame_height"):
        try:
            info = text.resolve_font(spec["font"], spec["bold"], spec["italic"])[0]
            # (what it says, not what was typed: a formula's quotes made the frame too wide)
            words = text_core.evaluate(spec["text"], text.parameter_lookup(doc))
            width, height = text_core.text_extent(words, info, spec["height"], spec["spacing"])
        except Exception:
            width, height = 10.0 * spec["height"], 1.5 * spec["height"]
        spec["width"] = spec.get("width") or width
        spec["frame_height"] = spec.get("frame_height") or height

    def work():
        try:
            obj = text.make(sketch, spec, ctx.new_id("Text"))
        except text.TextError as exc:
            raise UserError(str(exc))
        doc.recompute()
        if "Invalid" in list(obj.State):
            raise UserError("The text could not be made: %s" % obj.getStatusString())
        return obj

    before = _broken(doc)
    obj = _changed(ctx, sketch, work)
    return ctx.done(
        "Done: %s. Its id is %r: extrude it with profile %r.%s%s"
        % (ctx.title, obj.Name, obj.Name, change_notes.text_words(obj, sketch), note),
        doc,
        before,
    )


# -- wave 8 (ai-design): the SKETCH tab's own tools ------------------------------------------------
# Each tool of the SKETCH tab is a class of sketch_draw_tools.py, sketch_fillet_tool.py ...
# whose build() turns the clicks and the typed values into curves and constraints (through
# sketch_build.py, which runs headless too). The AI's call makes the tool object without its
# window part (no __init__: no view, no panel, no value boxes on screen), gives it the clicks
# and values build() reads, and calls build() and the tool's own way of adding the extra
# constraints (sketch_explain.add_checked): the same shapes and ties as a person's clicks.
class _Field:
    def __init__(self, name, typed):
        self.name = name
        self.typed = typed
        self.value = typed
        self.anchor = None


class _Boxes:
    """The value boxes a drawing tool reads (sketch_draw.Boxes): the AI's values, as typed."""

    def __init__(self, typed):
        self.fields = [_Field(k, v) for k, v in typed.items() if v is not None]
        self.typing = None

    def field(self, name):
        for f in self.fields:
            if f.name == name:
                return f
        return None

    def typed(self, name):
        f = self.field(name)
        return f.typed if f is not None else None


class _NoView:
    """The 3D view of a sketch session for a sketch that is not open: a tool that made hidden
    helper lines asks the view to keep them unseen (sketch_helpers.made); with the sketch
    closed there is nothing drawn to hide (sketch_helpers.opened hides them when it opens)."""

    def getSceneGraph(self):
        from pivy import coin

        return coin.SoSeparator()


class _NoSession:
    view = _NoView()
    gl = None


def _tool(cls, sketch, **attrs):
    tool = object.__new__(cls)
    tool.sketch = sketch
    tool.doc = sketch.Document
    tool.snaps = []
    tool.boxes = _Boxes({})
    tool.picks = []
    tool.step = 0
    tool.session = _NoSession()
    tool.made = None
    tool.note = ""
    tool.active = False
    for key, value in attrs.items():
        setattr(tool, key, value)
    return tool


def _snap(point, key=None):
    from ... import sketch_draw

    return sketch_draw.Snap((float(point[0]), float(point[1])), key=key)


def _xy2(p):
    return (float(p[0]), float(p[1]))


DRAW_CLASSES = {
    "midpoint_line": "MidpointLine",
    "rectangle_3point": "ThreePointRectangle",
    "circle_2point": "TwoPointCircle",
    "circle_2tangent": "TwoTangentCircle",
    "circle_3tangent": "ThreeTangentCircle",
    "tangent_arc": "TangentArc",
    "edge_polygon": "EdgePolygon",
    "slot_center_to_center": "CenterToCenterSlot",
    "slot_overall": "OverallSlot",
    "slot_center_point": "CenterPointSlot",
    "arc_slot": "ThreePointArcSlot",
    "arc_slot_center_point": "ThreePointArcSlot",
    "conic": "ConicCurve",
}
DIRECTED = ("midpoint_line", "rectangle_3point", "edge_polygon") + tuple(
    k for k in DRAW_CLASSES if k.startswith("slot_")
)


def _draw_with_tool(sketch, args, construction):
    """build() of the SKETCH tool for the kind: (curves made before, the constraints kept)."""
    import Part

    from ... import sketch_draw_core as core
    from ... import sketch_draw_tools as tools

    kind = args["kind"]
    cls = getattr(tools, DRAW_CLASSES[kind])
    points = [_xy2(p) for p in args["points"]]
    angle = math.radians(args["angle"]) if "angle" in args else None
    typed = {
        "length": args.get("length"),
        "angle": angle,
        "width": args.get("width"),
        "diameter": args.get("diameter"),
        "radius": args.get("radius"),
        "sides": args.get("sides"),
        "rho": args.get("rho"),
    }
    if kind in DIRECTED and (typed["length"] is not None or angle is not None):
        # a typed length or angle moves the second click (the tool's adjust / end_from)
        if kind == "midpoint_line":
            ends = core.midpoint_line(points[0], points[1], typed["length"], angle)
            if ends is None:
                raise UserError("midpoint_line: the end is on the middle.")
            points[1] = ends[1]
        else:
            moved = core.direction_point(points[0], points[1], typed["length"], angle)
            if moved is None:
                raise UserError("%s: the second point is on the first." % kind)
            points[1] = moved
    if kind == "circle_2point" and typed["diameter"] is not None:
        # a typed diameter keeps the direction a -> b and moves b (the tool's adjust)
        found = core.circle_2point(points[0], points[1], typed["diameter"])
        if found is None:
            raise UserError("circle_2point: the two points are one.")
        centre = found[0]
        points[1] = (2.0 * centre[0] - points[0][0], 2.0 * centre[1] - points[0][1])
    if kind == "edge_polygon":
        cls.sides = int(args["sides"])  # (the tool remembers the sides last used)
    snaps = [_snap(p) for p in points]
    picks = []
    if kind in ("circle_2tangent", "circle_3tangent"):
        picks = [int(g) for g in args["lines"]]
        for g in picks:
            if g >= 0 and sketch.Geometry[g].TypeId != "Part::GeomLineSegment":
                raise UserError(
                    "%s touches lines: %s is not one." % (kind, sketch_checks.said(sketch, g))
                )
    if kind == "tangent_arc":
        start = args["from"]
        key = sketch_checks.checked_ref(sketch, (int(start["curve"]), POS[start["point"]]))
        if sketch_checks.kind_of(sketch, key[0]) not in ("LineSegment", "ArcOfCircle"):
            raise UserError(
                "tangent_arc leaves the start or end of a line or an arc: %s is neither."
                % sketch_checks.said(sketch, key[0])
            )
        snaps = [_snap(_xy_of(sketch, key), key=key), _snap(points[0])]
    if kind.startswith("slot_"):
        snaps.append(_snap(points[1]))  # (the width click: the width is typed)
    if kind == "arc_slot":  # [end, through, end] -> the tool's clicks: end, end, through, width
        snaps = [_snap(points[0]), _snap(points[2]), _snap(points[1]), _snap(points[2])]
    if kind == "arc_slot_center_point":
        # FreeCAD's Center Point Arc Slot (centre, start, end direction), counter-clockwise, as
        # the three point arc slot's clicks: start, end, the arc's middle
        c, a, d = points
        r = math.hypot(a[0] - c[0], a[1] - c[1])
        a1 = math.atan2(a[1] - c[1], a[0] - c[0])
        a2 = math.atan2(d[1] - c[1], d[0] - c[0])
        while a2 <= a1 + 1e-9:
            a2 += 2.0 * math.pi
        if r <= 1e-9 or a2 - a1 >= 2.0 * math.pi - 1e-6:
            raise UserError(
                "arc_slot_center_point: %s. It takes [arc centre, start, a point in the end's "
                "direction], the end in another direction than the start."
                % ("the start is on the centre" if r <= 1e-9 else "the arc has no length")
            )
        end = (c[0] + r * math.cos(a2), c[1] + r * math.sin(a2))
        middle = (c[0] + r * math.cos(0.5 * (a1 + a2)), c[1] + r * math.sin(0.5 * (a1 + a2)))
        snaps = [_snap(a), _snap(end), _snap(middle), _snap(end)]
    tool = _tool(cls, sketch, snaps=snaps, picks=picks, boxes=_Boxes(typed))
    tool.step = len(snaps)
    if kind == "tangent_arc" and tool._start(snaps[0]) is None:
        raise UserError("tangent_arc: from must be the start or end of a line or arc.")
    try:
        found = {
            "circle_2tangent": lambda: tool.circle(snaps[-1]),
            "circle_3tangent": lambda: tool.circle(snaps[-1]),
            "tangent_arc": lambda: tool.arc(snaps[-1]),
            "arc_slot": lambda: tool.slot(snaps[-1]),
            "arc_slot_center_point": lambda: tool.slot(snaps[-1]),
        }.get(kind, lambda: True)()
    except Exception:
        found = None
    if found is None:
        raise _makes_none(kind)
    try:
        ours = cls.build(tool, construction) or []
    except (ZeroDivisionError, TypeError, Part.OCCError):
        raise _makes_none(kind)
    except ValueError as exc:
        if "unpack" in str(exc):  # (Python's words: the tool's shape is None)
            raise _makes_none(kind)
        raise UserError("%s: %s." % (kind, str(exc).rstrip(".")))
    return ours


# why a SKETCH tool finds no shape for its clicks
WHY_NONE = {
    "circle_2tangent": "the two lines must cross or run side by side (not lie on each other)",
    "circle_3tangent": "the three lines must not all be parallel or run through one point",
    "tangent_arc": "the end must lie off the straight on from the curve it leaves",
    "arc_slot": "the points must not be in one line, and the width must be less than twice the "
    "arc's radius",
    "arc_slot_center_point": "the width must be less than twice the arc's radius",
    "rectangle_3point": "the first two points must differ, and the third lie off their line (or "
    "give width)",
}


def _makes_none(kind):
    from ..catalog import sketch_tools

    why = WHY_NONE.get(kind, "look for points given twice or all in one line")
    return UserError(
        "%s: these values make no %s: %s. Its points are %s."
        % (kind, sketch_tools.DRAW_TITLES[kind], why, sketch_tools.DRAW_POINTS[kind][2])
    )


def _draw_own(sketch, args, construction):
    """The SKETCH tab's FreeCAD tools (3-Point Circle, 3-Point Arc, Ellipse, the splines):
    the geometry FreeCAD's own tools add."""
    import Part

    from ... import sketch_build as build
    from ... import sketch_draw_core as core

    kind = args["kind"]
    pts = [_xy2(p) for p in args["points"]]
    out = []
    if kind == "circle_3point":
        found = core.circle_3point(*pts)
        if found is None:
            raise UserError("circle_3point: the three points are in a line.")
        made = build.add_circle(sketch, found[0], found[1], construction)
        for p in pts:  # (FreeCAD's 3-point circle passes through its clicks)
            out.append(_con("PointOnObject", _add_point(sketch, p), 1, made["circle"]))
        return out
    if kind == "arc_3point":
        found = core.arc_through(pts[0], pts[1], pts[2])
        if found is None:
            raise UserError("arc_3point: the three points are in a line.")
        centre, r, a1, a2 = found
        index = sketch.addGeometry(build._arc(centre, r, a1, a2), construction)
        if "radius" in args:
            out.append(_con("Radius", index, float(args["radius"])))
        return out
    if kind == "ellipse":
        centre, major, minor = (App.Vector(p[0], p[1], 0) for p in pts)
        a = (major - centre).Length
        u = major - centre
        if a <= 1e-9:
            raise UserError("ellipse: the major axis end is on the centre.")
        u.normalize()
        b = abs((minor - centre).dot(App.Vector(-u.y, u.x, 0)))
        if b <= 1e-9 or b > a + 1e-9:
            raise UserError(
                "ellipse: the minor axis end must lie off the major axis, nearer than its end "
                "(the minor radius is at most the major one)."
            )
        minor_end = centre + App.Vector(-u.y, u.x, 0) * b
        index = sketch.addGeometry(Part.Ellipse(major, minor_end, centre), construction)
        sketch.exposeInternalGeometry(index)  # (FreeCAD's ellipse tool shows its axes)
        return out
    vectors = [App.Vector(p[0], p[1], 0) for p in pts]
    spline = Part.BSplineCurve()
    if kind == "control_point_spline":
        spline.buildFromPoles(vectors, False, min(3, len(vectors) - 1))
    elif len(vectors) >= 4 and (vectors[-1] - vectors[0]).Length <= 1e-7:
        # the last point on the first: a closed spline, smooth all round (Fusion: a click on
        # the start point closes a fit point spline, and a closed spline is periodic; it was
        # open there, a kink at a joint Trim took for an end: the sketch bug hunt, 2026-12-18)
        spline.interpolate(vectors[:-1], PeriodicFlag=True)
    else:
        spline.interpolate(vectors)
    from ... import sketch_spline_edit

    index = sketch.addGeometry(spline, construction)
    sketch_spline_edit.expose(sketch, index)  # (the control points, as FreeCAD's spline tools)
    return out


def _add_point(sketch, p):
    import Part

    return sketch.addGeometry(Part.Point(App.Vector(p[0], p[1], 0)), True)


def _xy_of(sketch, key):
    p = _point(sketch, key)
    return (p.x, p.y)


@action("sketch_draw")
def sketch_draw(ctx, args):
    from ... import sketch_explain

    sketch = _sketch(ctx, args["sketch"])
    doc = sketch.Document
    construction = bool(args.get("construction"))
    if "lines" in args or "from" in args:
        _check_items(
            sketch,
            [{"curve": g} for g in args.get("lines") or []]
            + ([{"curve": args["from"]["curve"]}] if "from" in args else []),
        )

    kept = []

    def work(merge=True):
        first = len(sketch.Geometry)
        kind = args["kind"]
        if kind in DRAW_CLASSES:
            ours = _draw_with_tool(sketch, args, construction)
        else:
            ours = _draw_own(sketch, args, construction)
        kept[:] = sketch_explain.add_checked(sketch, ours) if ours else []
        sketch.solve()
        merged = []
        if merge and _absorbs_twins(kind):  # (as the tool's click does: DrawTool.make)
            merged = _merge_twins(
                sketch, list(range(first, len(sketch.Geometry))), _absorbs_twins(kind, "guides")
            )
        doc.recompute()
        if "Invalid" in list(sketch.State):
            raise UserError(_invalid(sketch))
        return list(range(first, len(sketch.Geometry))), merged

    before = _broken(doc)
    added, merged = _change_merged(ctx, sketch, work)
    said = "".join(" " + note for note in merged)
    return ctx.done(
        "Done: %s. New curves %s in %s (%d constraint%s from the values given).%s"
        % (
            ctx.title, _span(added), sketch.Name, len(kept), "" if len(kept) == 1 else "s", said
        ),
        doc,
        before,
    )


def _absorbs_twins(kind, what="twins"):
    """The SKETCH tool of this sketch_draw kind gives up a stretch it shares with a line
    already there (DrawTool.absorbs_twins: the 3-Point Rectangle, Midpoint Line, Edge
    Polygon); what="guides": a construction side too (DrawTool.absorbs_guides)."""
    from ... import sketch_draw_tools as tools

    name = DRAW_CLASSES.get(kind)
    return bool(name and getattr(getattr(tools, name, None), "absorbs_" + what, False))


# -- MODIFY ---------------------------------------------------------------------------------------
def _curves_at(sketch, point, kinds=("Part::GeomLineSegment", "Part::GeomArcOfCircle")):
    found = []
    for i, g in enumerate(sketch.Geometry):
        if g.TypeId not in kinds or sketch.getConstruction(i):
            continue
        for end in (g.StartPoint, g.EndPoint):
            if math.hypot(end.x - point[0], end.y - point[1]) <= 1e-6:
                found.append(i)
                break
    return found


def _corner(sketch, point, what, splines=False):
    kinds = ("Part::GeomLineSegment", "Part::GeomArcOfCircle")
    if splines:  # (a fillet takes a spline too since 2026-12-18; a chamfer does not)
        kinds += ("Part::GeomBSplineCurve",)
    found = _curves_at(sketch, point, kinds)
    if len(found) != 2:
        raise UserError(
            "%s: %d %s end at [%g, %g] (a corner is where exactly two meet; "
            "get_sketch gives their ends)."
            % (what, len(found), "lines, arcs or splines" if splines else "lines or arcs",
               point[0], point[1])
        )
    return found


def _curve_near(sketch, point, what):
    import Part

    vertex = Part.Vertex(App.Vector(point[0], point[1], 0))
    best = None
    for index, g in enumerate(sketch.Geometry):
        if g.TypeId == "Part::GeomPoint":
            continue
        d = g.toShape().distToShape(vertex)[0]
        if best is None or d < best[1]:
            best = (index, d)
    if best is None or best[1] > 1e-3:
        raise UserError("%s: no curve passes through [%g, %g]." % (what, point[0], point[1]))
    return best[0]


def _different(points):
    """The points, each corner once: the same one given twice was rounded twice (its own new
    corners, by the picks of the old one)."""
    out = []
    for p in points:
        if not any(math.hypot(p[0] - q[0], p[1] - q[1]) <= 1e-6 for q in out):
            out.append(p)
    return out


def _fillet(sketch, args, construction):
    from ... import sketch_fillet_tool as tools

    corners = []
    for p in _different(args["points"]):
        picks = _corner(sketch, p, "fillet", splines=True)
        # the curves' middles for two lines (FreeCAD's corner fillet); points next to the
        # corner for a line and an arc: the middles took the line's other crossing with the
        # arc's circle when it was nearer (2026-12-15: sized there and refused)
        refs = tools.corner_refs(sketch, picks, [_xy2(p)]) or [
            tools.middle(sketch.Geometry[g]) for g in picks
        ]
        corners.append((picks, refs))
    tool = _tool(tools.SketchFillet, sketch, corners=corners, _make_radius=float(args["radius"]))
    try:
        tools.SketchFillet.build(tool, construction)
    except tools.OtherCorner as exc:
        raise UserError("fillet: %s." % exc)
    except (RuntimeError, ValueError) as exc:
        said = str(exc).rstrip(".")
        if "Not able to fillet" in said:  # (FreeCAD's words, with its curve numbers)
            said = "a radius of %g mm does not fit between these curves" % float(args["radius"])
        if "smaller" not in said and "more than 0" not in said:
            said += " (a smaller radius may fit)"
        raise UserError("fillet: %s." % said)
    made = tool.made or {}
    text = "fillet arcs %s, radius %g mm" % (made.get("arcs"), float(args["radius"]))
    for sentence in tools.SketchFillet.words(tool):
        text += "; " + sentence[0].lower() + sentence[1:].rstrip(".")
    return text


def _chamfer(sketch, args, construction):
    from ... import sketch_chamfer_tool as tools

    words = []
    kind = "equal"
    if "distance2" in args:
        kind = "two_distances"
    elif "angle" in args:
        kind = "distance_angle"
    last = tools.SketchChamfer.kind
    tools.SketchChamfer.kind = kind  # (the tool's type; put back after)
    try:
        for p in _different(args["points"]):
            picks = tuple(_corner(sketch, p, "chamfer"))
            values = {
                "distance": float(args["distance"]),
                "distance2": float(args.get("distance2", args["distance"])),
                # the catalogue and the panel give degrees; the tool works in radians (as its
                # own Angle box converts: SketchChamfer.set_value). 2026-12-15: angle 45 went
                # in as 45 radians and was refused ("between 0 and 90 degrees")
                "angle": math.radians(float(args.get("angle", 45.0))),
            }
            tool = _tool(
                tools.SketchChamfer,
                sketch,
                picks=picks,
                keeps=(None, None),
                values=values,
                typed={k: True for k in values},
                limits=None,
            )
            tool.corner_hint = (float(p[0]), float(p[1]))  # (a D shape: the corner asked for)
            now = tool._compute()
            if not now.get("ok"):
                raise UserError(
                    "chamfer at %s: %s" % (list(p), now.get("error") or "it does not fit")
                )
            tool._making = now
            tools.SketchChamfer.build(tool, construction)
            words.append("line %s" % (tool.made or {}).get("line"))
            if tool.note:
                words.append(tool.note)
            words += [w.rstrip(".") for w in (tool.made or {}).get("stayed") or []]
    except (RuntimeError, ValueError) as exc:
        raise UserError("chamfer: %s." % str(exc).rstrip("."))
    finally:
        tools.SketchChamfer.kind = last
    return "chamfer %s" % "; ".join(str(w) for w in words)


def _extend(sketch, args, construction):
    from ... import sketch_build as build

    done = []
    for p in args["points"]:
        geo = _curve_near(sketch, p, "extend")
        plan = build.extend_plan(sketch, geo, _xy2(p))
        if plan is None:
            raise UserError(
                "extend: curve %d does not meet another curve beyond its end near [%g, %g] "
                "(lines, arcs and open splines grow)." % (geo, p[0], p[1])
            )
        from ... import sketch_spline_edit

        try:
            grew = build.extend_curve(sketch, geo, plan)
        except sketch_spline_edit.SplineEditError as exc:
            raise UserError("extend: curve %d: %s." % (geo, exc))
        except (RuntimeError, ValueError) as exc:  # ("Not able to extend geometry with id : (1)")
            warn("AI: extend: %s" % exc)
            grew = False
        if not grew:
            raise UserError(
                "extend: curve %d cannot grow there: its dimensions or constraints hold that end "
                "where it is (get_sketch lists them; sketch_delete takes one out)." % geo
            )
        done.append("curve %d to [%.6g, %.6g]" % (geo, plan[1][0], plan[1][1]))
    return "extended %s" % "; ".join(done)


def _break(sketch, args, construction):
    from ... import sketch_build as build

    done = []
    for p in args["points"]:
        geo = _curve_near(sketch, p, "break")
        cuts = build.break_curve(sketch, geo, _xy2(p))
        if not cuts:
            raise UserError(
                "break: curve %d crosses no other curve near [%g, %g]: nothing to break at."
                % (geo, p[0], p[1])
            )
        done.append("curve %d at %d point%s" % (geo, cuts, "" if cuts == 1 else "s"))
    return "broke %s" % "; ".join(done)


def _offset(sketch, args, construction):
    from ... import sketch_offset_core
    from ... import sketch_offset_tool as tools

    d = float(args["distance"])
    if abs(d) <= 1e-9:
        raise UserError("offset: distance must not be 0.")
    last = tools.SketchOffset.direction
    tools.SketchOffset.direction = tools.SYMMETRIC if args.get("both_sides") else tools.ONE_SIDE
    try:
        tool = _tool(
            tools.SketchOffset,
            sketch,
            curves=_once(args["curves"]),
            _model=None,
        )
        # what cannot be offset is refused, never left out without a word (the sketch bug hunt,
        # 2026-12-18: an open loop was made)
        bad = [g for g in tool.curves if not tools.SketchOffset._usable(tool, g)]
        if bad:
            raise UserError(
                "offset: only curves can be offset (curve%s %s %s not); "
                "leave %s out to offset the rest."
                % (
                    "s" if len(bad) > 1 else "",
                    ", ".join(str(g) for g in bad),
                    "are" if len(bad) > 1 else "is",
                    "them" if len(bad) > 1 else "it",
                )
            )
        try:
            # (its sign says the side, as in the Offset tool's Distance)
            tool._pending = (d, tools.SketchOffset.results(tool, d))
            tools.SketchOffset.build(tool, construction)
        except sketch_offset_core.OffsetError as exc:
            raise UserError("offset: %s. Give a smaller distance." % str(exc).rstrip("."))
    finally:
        tools.SketchOffset.direction = last
    made = tool.made or {}
    words = "offset curves %s" % made.get("curves")
    if made.get("fixed"):
        words += FIXED
    dimension = made.get("dimension")
    if dimension is not None:
        # (the 2026-12-20 report: "the offset step does not say what its driving dimension
        # is called; I had to provoke an error to learn 'd169'")
        name = _dimension_name(sketch, dimension)
        words += "; its distance (%g mm) is dimension %d%s (set_sketch_dimension index %d%s)" % (
            abs(d),
            dimension,
            (", %s" % name) if name else "",
            dimension,
            ("; a formula can use %s" % name) if name else "",
        )
    return words


# (OCC's 2D offset made these chains until 2026-12-21: past an ellipse's tightest bend it gave
# dozens of short lines; the Offset tool's own refuses that)
FIXED = (
    ", fixed in place: with a spline or an ellipse in the chain the offset does not follow later "
    "edits of the original and has no dimension (FreeCAD's sketch cannot tie a curve at a "
    "distance from a spline); delete and offset again after changing it"
)


def _dimension_name(sketch, index):
    """The name Change Parameters gives dimension `index` of `sketch` (d7, or the name it was
    given), or ""."""
    try:
        from ... import sketch_dimension_names

        return sketch_dimension_names.name_of(sketch, index) or ""
    except Exception:
        return ""


def _offset_dimension(sketch, c):
    """True when constraint `c` is the distance of a sketch Offset: the length of one of the
    offset's square helper lines (sketch_offset_build), which work unseen."""
    try:
        from ... import sketch_helpers

        return (
            c.Type == "Distance"
            and c.Second in (None, -2000)
            and c.First in sketch_helpers.hidden(sketch)
        )
    except Exception:
        return False


@action("sketch_modify")
def sketch_modify(ctx, args):
    sketch = _sketch(ctx, args["sketch"])
    doc = sketch.Document
    if args.get("curves"):
        _check_items(sketch, [{"curve": g} for g in args["curves"]])
    kind = args["kind"]
    from ... import parameters, sketch_dimension_names

    sketch_dimension_names.keep(sketch)  # (names kept first: none moves with a change)
    uses = parameters.dimension_uses(sketch)  # (a dimension a formula uses may not go)

    def work():
        first = len(sketch.Geometry)
        if kind == "toggle_construction":
            picked = _once(args["curves"])
            facades = sketch.GeometryFacadeList
            for g in picked:
                if facades[g].InternalType not in ("None", ""):
                    raise UserError(
                        "toggle_construction: curve %d is a helper of a spline or an ellipse (a "
                        "control point or an axis), always construction. Give the curve itself." % g
                    )
            for g in picked:
                sketch.toggleConstruction(g)
            words = "curves %s now %s" % (
                picked,
                ", ".join(
                    "construction" if sketch.getConstruction(g) else "normal" for g in picked
                ),
            )
        else:
            words = {
                "fillet": _fillet,
                "chamfer": _chamfer,
                "extend": _extend,
                "break": _break,
                "offset": _offset,
            }[kind](sketch, args, False)
        sketch.solve()
        refused = parameters.taken_away(sketch, uses)
        if refused:
            raise UserError("Not done: %s" % refused)
        parameters.carry_names(sketch, uses)  # (a dimension FreeCAD moved keeps its name)
        doc.recompute()
        if "Invalid" in list(sketch.State):
            raise UserError(_invalid(sketch))
        return words, list(range(first, len(sketch.Geometry)))

    before = _broken(doc)
    words, added = _changed(ctx, sketch, work)
    return ctx.done(
        "Done: %s: %s. New curves %s in %s." % (ctx.title, words, _span(added), sketch.Name),
        doc,
        before,
    )


# -- mirror, patterns, move ------------------------------------------------------------------------
def _once(curves):
    """Curve indexes, each once: one given twice was copied twice, the copies on each other
    (and made construction and back again)."""
    return list(dict.fromkeys(int(g) for g in curves))


def _pattern(sketch, args):
    from ... import sketch_pattern_core
    from ... import sketch_pattern_tool as tools

    kind = args["kind"]
    curves = _once(args["curves"])
    if kind == "rectangular":
        cls = tools.SketchRectangularPattern
        for key in ("direction", "direction2"):
            if key in args:
                _check_items(sketch, [{"curve": args[key]}])
                if sketch_checks.kind_of(sketch, int(args[key])) != "LineSegment":
                    raise UserError(
                        "rectangular pattern: %s is a line's index (-1 the x axis, -2 the y "
                        "axis): %s is not a line."
                        % (key, sketch_checks.said(sketch, int(args[key])))
                    )
        values = {
            "distribution": args.get("distribution", "extent"),
            "quantity": int(args["quantity"]),
            "distance": float(args["distance"]),
            "direction_type": "one",
            "quantity2": int(args.get("quantity2", 1)),
            "distance2": float(args.get("distance2", 20.0)),
            "direction_type2": "one",
        }
        tool = _tool(
            cls,
            sketch,
            objects=curves,
            values=values,
            directions={
                tools.DIRECTION: int(args.get("direction", -1)),
                tools.DIRECTION2: int(args.get("direction2", -2)),
            },
            suppressed=set(),
        )
    else:
        key = sketch_checks.checked_ref(sketch, _ref(args["center"]))
        centre = (0.0, 0.0) if key == (-1, 1) else _xy_of(sketch, key)
        if all(
            sketch_checks.kind_of(sketch, g) == "Circle"
            and math.hypot(
                sketch.Geometry[g].Center.x - centre[0], sketch.Geometry[g].Center.y - centre[1]
            )
            <= 1e-6
            for g in curves
        ):
            raise UserError(
                "circular pattern: a circle turned about its own centre stays where it is: every "
                "copy would lie on it. Give another center."
            )

        class _Circular(tools.SketchCircularPattern):
            def center_point(self):
                return centre

        values = {
            "circular_type": args.get("circular_type", "full"),
            "quantity": int(args["quantity"]),
            "angle": float(args.get("angle", 360.0)),
        }
        tool = _tool(_Circular, sketch, objects=curves, values=values, center=key, suppressed=set())
    try:
        tool.moves_now = sketch_pattern_core.unique_moves(type(tool).moves(tool))
    except Exception as exc:
        raise UserError("%s pattern: %s" % (kind, exc))
    if not tool.moves_now:
        raise UserError(
            "%s pattern: these values make no copies: quantity counts the originals too, so give "
            "2 or more." % kind
        )
    tool.kind = cls.kind if kind == "rectangular" else "circular"
    tool.title = "Rectangular Pattern" if kind == "rectangular" else "Circular Pattern"
    shape = type(tool).build(tool, False) or []
    return tool, shape


@action("sketch_pattern")
def sketch_pattern(ctx, args):
    from ... import sketch_explain

    sketch = _sketch(ctx, args["sketch"])
    doc = sketch.Document
    items = [{"curve": g} for g in args["curves"]]
    if "line" in args:
        items.append({"curve": args["line"]})
    if "center" in args:
        items.append(args["center"])
    _check_items(sketch, items)
    kind = args["kind"]

    def work():
        first = len(sketch.Geometry)
        note = ""
        if kind == "mirror":
            from ... import sketch_mirror_tool as tools

            if int(args["line"]) >= 0 and not sketch.Geometry[int(args["line"])].TypeId.endswith(
                "LineSegment"
            ):
                raise UserError(
                    "mirror: line must be a line to mirror about (-1 the x axis, -2 the y axis): "
                    "%s is not one." % sketch_checks.said(sketch, int(args["line"]))
                )
            tool = _tool(
                tools.SketchMirror,
                sketch,
                mirror_line=int(args["line"]),
                objects=_once(args["curves"]),
            )
            ties = tools.SketchMirror.build(tool, False)
            sketch_explain.add_checked(sketch, ties)
            landed = tools.SketchMirror.landed_note(tool, numbers=True)
            if landed:  # what was tied to the curves there already (or that nothing could be)
                note = " " + landed
        elif kind == "move_copy":
            from ... import sketch_move_tool as tools

            tool = _tool(tools.SketchMove, sketch)
            # (with what belongs to them: a spline's points, an ellipse's axes...)
            ids = tools.moving_group(sketch, _once(args["curves"]))
            pivot = _xy2(args.get("about", (0.0, 0.0)))
            mover = tools.SketchMove._copy if args.get("copy") else tools.SketchMove._move
            by = [float(args.get(key, 0)) for key in ("dx", "dy", "rotate")]
            try:
                result = None
                if not args.get("copy") and not by[2]:
                    result = stretch.move(sketch, tool, ids, by[0], by[1])
                result = result or mover(
                    tool,
                    ids,
                    pivot,
                    *by,
                )
            except RuntimeError as exc:
                raise UserError("move_copy: %s." % exc)
            if result.get("dropped"):
                note = " Ties to curves that did not move were dropped: %s." % ", ".join(
                    result["dropped"]
                )
        else:
            tool, shape = _pattern(sketch, args)
            if shape:
                sketch_explain.add_checked(sketch, shape)
        sketch.solve()
        doc.recompute()
        if "Invalid" in list(sketch.State):
            raise UserError(_invalid(sketch))
        return list(range(first, len(sketch.Geometry))), note

    before = _broken(doc)
    added, note = _changed(ctx, sketch, work)
    moved = " (moved: curves %s)" % args["curves"] if kind == "move_copy" and not added else ""
    return ctx.done(
        "Done: %s. New curves %s in %s%s.%s" % (ctx.title, _span(added), sketch.Name, moved, note),
        doc,
        before,
    )


# -- Project / Include ----------------------------------------------------------------------------
def _uses(body, sketch):
    """Whether a step of `body` (other than the sketch itself) is made from `sketch`."""
    try:
        return any(
            sketch in (getattr(feature, "OutList", None) or ())
            for feature in (getattr(body, "Group", None) or ())
            if feature is not sketch
        )
    except Exception:  # (a half-deleted step: no answer)
        return False


def _model_picks(ctx, sketch, args, element_kinds=("edges", "faces"), faces_for_body=False):
    """[(object, sub-element)] of the model the selectors pick (on body `of`, default the
    sketch's own body): the step that body has at the sketch's place in the timeline
    (sketch_external.design_step; Fusion rolls the whole timeline back to a sketch edited
    from it, so bodies made or changed later are taken as they were then)."""
    from ... import bodies
    from ..ops import selectors

    if args.get("of"):
        body = ctx.body_of(args["of"])
    else:
        body = bodies.body_of(sketch) or ctx.host.find_body(sketch.Document)
    if body is None:
        raise UserError("There is no body to take geometry from: give of.")
    from ... import sketch_external

    at_body, at_step = sketch_external.design_step(sketch, body)
    if at_body is not None and at_step is None and args.get("of") and _uses(body, sketch):
        # a body that does not exist yet at the sketch's place because it is made from the
        # sketch: its edges are tried as before, so each says why it cannot be taken (that
        # step uses the sketch) rather than one note about the whole body. A body made later
        # from something else keeps the note (Use a sketch made after it).
        at_body = None
    if at_body is not None:
        # Fusion rolls the timeline back to a sketch edited from it: the body as it is at
        # the sketch's place (an extrude of the sketch, a later fillet, a body made later:
        # not yet)
        if at_step is None:
            raise UserError(
                "Nothing solid of %s exists yet where %s is in the timeline: there is no "
                "geometry of it to take. Use a sketch made after it (create_sketch), or move "
                "%s after it in the timeline (move_step)." % (body.Label, sketch.Name, sketch.Name)
            )
        source = at_step
    else:
        source = body.Tip if getattr(body, "Tip", None) is not None else body
    if source is sketch or source.Shape.isNull() or not source.Shape.Faces:
        # (the sketch is the tip: the solid before it)
        source = body
    shape = source.Shape
    out = []
    for element in element_kinds:
        if element not in args:
            continue
        try:
            names = selectors.select(shape, args[element], element)
        except (selectors.SelectionError, KeyError, ValueError) as exc:
            raise UserError("The %s selector does not fit %s: %s." % (element, body.Label, exc))
        if not names:
            where = ""
            tip = getattr(body, "Tip", None)
            if source is not body and tip is not None and source is not tip:
                # (the sketch sees its body as it is at its place in the timeline: a later
                # chamfer's edges are not there yet, as in Fusion)
                where = (
                    " as it is where %s stands in the timeline (after %s): what later steps "
                    "make is not there yet" % (sketch.Name, source.Label)
                )
            hint = "" if where else selectors.count_hint(0, 1, element)
            raise UserError(
                "The %s selector picked nothing on %s%s%s." % (element, body.Label, where, hint)
            )
        out += [(source, n) for n in names]
    if args.get("body"):
        if faces_for_body:
            out += [(source, "Face%d" % (i + 1)) for i in range(len(shape.Faces))]
        else:
            out += [(source, "Edge%d" % (i + 1)) for i in range(len(shape.Edges))]
    return out, body


def _not_projected(sketch, obj, sub):
    """Why FreeCAD would not project an edge or face ("Not able to add external shape element
    Face6", also of one that is in the sketch already)."""
    try:
        for held, subs in sketch.ExternalGeometry:
            if held is obj and sub in (subs if isinstance(subs, (list, tuple)) else [subs]):
                return "it is in the sketch already (get_sketch lists it under projected)"
    except Exception as exc:
        warn("sketch_project: %s" % exc)
    return "it cannot be laid flat onto the sketch's plane"


def _spun(ctx, sketch, args):
    """spun_profile: words."""
    from ... import sketch_external, sketch_spun

    body = ctx.body_of(args["of"])
    if body is None:
        raise UserError("spun_profile: %r is no body." % args["of"])
    at_body, at_step = sketch_external.design_step(sketch, body)
    part = at_step if at_body is not None else (getattr(body, "Tip", None) or body)
    if part is None:
        raise UserError(
            "spun_profile: nothing solid of %s exists yet where %s is in the timeline. Use a sketch "
            "made after it." % (body.Label, sketch.Name)
        )
    if args["axis"] in ("H", "V"):
        axis = (sketch, args["axis"] + "_Axis")
    else:
        axis = (ctx.resolve(args["axis"], "axis"), "")
    try:
        count = sketch_spun.make(
            sketch, [part], axis, args.get("tolerance", sketch_spun.TOLERANCE), args.get("flip", False)
        )
    except ValueError as exc:
        raise UserError("spun_profile: %s." % str(exc).rstrip("."))
    sketch.Document.recompute()
    return "%d curves of the outline %s sweeps" % (count, body.Label)


def _intersection_curve(ctx, sketch, args):
    """sketch_project's intersection_curve: (words, the object made)."""
    from ... import sketch_external, sketch_intersection, sketch_project

    def named(source, indexes):
        _check_items(source, [{"curve": g} for g in indexes])
        if source is not sketch and sketch_external.later(sketch, source):
            raise UserError(
                "intersection_curve: %s is made after %s in the timeline, so it does not exist yet "
                "where the sketch is: use a sketch made after both." % (source.Name, sketch.Name)
            )
        out = []
        for g in indexes:
            name = sketch_project.sketch_edge_name(source, int(g))
            if name is None:
                raise UserError(
                    "intersection_curve: curve %d of %s is construction or a point."
                    % (g, source.Name)
                )
            out.append((source, name))
        return out

    source = _sketch(ctx, args["from_sketch"]) if args.get("from_sketch") else sketch
    first = named(source, args["curves"])
    second = []
    if args.get("with_curves"):
        second += named(_sketch(ctx, args["with_sketch"]), args["with_curves"])
    if "faces" in args:
        picks, _body = _model_picks(
            ctx, sketch, {k: args[k] for k in ("faces", "of") if k in args}, ("faces",)
        )
        second += picks
    try:
        made = sketch_intersection.make(sketch, first, second)
    except sketch_intersection.IntersectionError as exc:
        raise UserError("intersection_curve: %s." % exc)
    n = len(made.Shape.Edges)
    return "%d 3D curve%s where they meet" % (n, "" if n == 1 else "s"), made


@action("sketch_project")
def sketch_project(ctx, args):
    from ... import sketch_external

    sketch = _sketch(ctx, args["sketch"])
    doc = sketch.Document
    kind = args["kind"]
    if args.get("curves"):
        source = _sketch(ctx, args["from_sketch"]) if args.get("from_sketch") else sketch
        _check_items(source, [{"curve": g} for g in args["curves"]])

    def work():
        count = len(sketch.ExternalGeo)
        made = None
        if kind == "intersection_curve":
            return _intersection_curve(ctx, sketch, args)
        if kind == "project" and args.get("linked") is False:
            # Projection Link off: the model's edges copied in as the sketch's own curves
            # (they do not follow the model; Luca's NREAL benchmark: "copy edge as sketch curve")
            from ... import hole_common, sketch_copy

            picks, _body = _model_picks(ctx, sketch, args)
            shapes = []
            for obj, sub in picks:
                shape = hole_common.global_shape(obj, sub)
                if shape is not None:
                    shapes.append(shape)
            added = sketch_copy.copy_into(sketch, shapes)
            doc.recompute()
            if not added:
                raise UserError("project: nothing came into %s." % sketch.Name)
            return (
                "%d curve%s copied in (not linked: they stay as they are when the model "
                "changes)" % (len(added), "" if len(added) == 1 else "s"),
                None,
            )
        if kind in ("project", "include_3d", "intersect"):
            from ... import sketch_include3d
            from ..ops import selectors

            picks = []
            if {"edges", "faces", "body"} & set(args):
                picks, _body = _model_picks(ctx, sketch, args, faces_for_body=kind == "intersect")
            for ident in args.get("work") or []:
                # include_3d: construction points and axes, whole (Fusion's work points and
                # axes; in the sketch plane they are the sketch's reference curves)
                obj = ctx.resolve(ident, "construction point or axis")
                if not sketch_include3d.is_work_geometry(obj):
                    raise UserError(
                        "include_3d: %r is no construction point or axis (planes are not "
                        "included)." % ident
                    )
                if sketch_external.later(sketch, obj):
                    raise UserError(
                        "%s: %s is made after %s in the timeline, so it does not exist yet "
                        "where the sketch is." % (kind, obj.Label, sketch.Name)
                    )
                picks.append((obj, ""))
            defining = kind != "include_3d"
            failed = []
            missed = 0  # intersect: elements the sketch's plane does not cut
            in_space = 0  # include_3d: edges / corners kept at their place in space
            for obj, sub in picks:
                try:
                    if kind == "include_3d" and (
                        sketch_include3d.leaves_plane(sketch, obj, sub) is True
                        or (sub == "" and sketch_external.needs_reference(sketch, obj))
                    ):
                        # (Fusion: off the sketch plane it stays where it is, not flattened;
                        # the sketch's Included Curves, sketch_include3d.py)
                        in_space += sketch_include3d.include(sketch, obj, sub)
                    elif sketch_external.needs_reference(sketch, obj):
                        # (another body or component: Project's reference, wave 7; Intersect
                        # too: FreeCAD refused another body's faces, "not allowed as
                        # external geometry of this sketch")
                        sketch_external.project_across(
                            sketch, obj, sub, defining=defining, intersection=kind == "intersect"
                        )
                    elif sketch_external.built_on(obj, sketch):
                        raise ValueError(sketch_external.made_after(obj))
                    else:
                        sketch.addExternal(obj.Name, sub, defining, kind == "intersect")
                except Exception as exc:
                    if kind == "intersect" and "Not able to add external shape" in str(exc):
                        missed += 1  # (FreeCAD's words when the plane does not cut it)
                        continue
                    why = str(exc).rstrip(".")
                    if "Not able to add external shape" in why:
                        why = _not_projected(sketch, obj, sub)
                    failed.append((sub, why))
            if failed and (not args.get("body") or len(failed) + missed == len(picks)):
                # (a whole body: the faces the plane does not cut are passed over)
                raise UserError(
                    "%s: could not come in: %s." % (kind, selectors.grouped_reasons(failed))
                )
            doc.recompute()
            added = len(sketch.ExternalGeo) - count + in_space
            if added <= 0:
                if kind == "intersect":
                    # (a plane that misses the part was answered "projected already?")
                    raise UserError(
                        "intersect: nothing came into %s: its plane does not cut what was "
                        "picked (or that is in it already). query_geometry shows where the "
                        "faces are; get_sketch where the sketch's plane is." % sketch.Name
                    )
                raise UserError(
                    "%s: nothing came into %s (projected already?)." % (kind, sketch.Name)
                )
            words = "%d curve%s" % (added, "" if added == 1 else "s")
            if in_space:
                words += " (%d off the sketch plane kept where %s in space, in its %s)" % (
                    in_space,
                    "it is" if in_space == 1 else "they are",
                    sketch_include3d.LABEL,
                )
            return words, sketch_include3d.curves_of(sketch) if in_space else None
        if kind == "spun_profile":
            return _spun(ctx, sketch, args), None
        picks, _body = _model_picks(
            ctx, sketch, {k: args[k] for k in ("faces", "of") if k in args}, ("faces",)
        )
        if kind == "project_to_surface":
            from ... import sketch_project

            subs = []
            for g in args["curves"]:
                name = sketch_project.sketch_edge_name(sketch, int(g))
                if name is None:
                    raise UserError("project_to_surface: curve %d is construction or a point." % g)
                subs.append(name)
            faces = {}
            for obj, sub in picks:
                faces.setdefault(obj, []).append(sub)
            kind_name = sketch_project.TYPES[0 if args.get("along", "closest") == "closest" else 1]
            try:
                made = sketch_project.make(sketch, list(faces.items()), [(sketch, subs)], kind_name)
            except ValueError as exc:
                raise UserError("project_to_surface: %s." % exc)
            return (
                "%d 3D curve%s on the faces"
                % (
                    len(made.Shape.Edges),
                    "" if len(made.Shape.Edges) == 1 else "s",
                ),
                made,
            )
        from ... import surface_core, surface_iso

        if len(picks) != 1:
            raise UserError("isoparametric takes one face (the selector picked %d)." % len(picks))
        mode = "Distributed" if "count" in args else "Single"
        face = picks[0][0].Shape.getElement(picks[0][1])
        distance = 0.0
        if mode == "Single":
            lengths = surface_iso.lengths(face, args.get("direction", "U"))
            distance = float(args.get("fraction", 0.5)) * (max(lengths) if lengths else 0.0)
        try:
            made = surface_iso.make(
                sketch,
                picks[0],
                args.get("direction", "U"),
                mode,
                distance,
                int(args.get("count", 3)),
            )
        except surface_core.SurfaceError as exc:
            raise UserError("isoparametric: %s" % exc)
        return (
            "%d %s curve%s on %s"
            % (
                len(made.Shape.Edges),
                args.get("direction", "U"),
                "" if len(made.Shape.Edges) == 1 else "s",
                picks[0][1],
            ),
            made,
        )

    before = _broken(doc)
    words, made = _changed(ctx, sketch, work)
    tail = " (id %r)" % made.Name if made is not None else ""
    return ctx.done("Done: %s: %s into %s%s." % (ctx.title, words, sketch.Name, tail), doc, before)
