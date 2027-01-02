# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Loft on top of PartDesign. No GUI code: the Loft command and the golden-model
builder both call this module, so they behave the same.

Profiles, in the order they are lofted through, a list of (object, sub-element):
  (sketch, "InternalFace2")   one closed area of a sketch
  (sketch, "")                the whole sketch
  (feature, "Face6")          a flat face of a body
  (sketch, "Vertex3")         a point (only as the first or the last profile: a dome / cone)
  (origin / construction point, "")   the same, a point of its own
Rails and the centerline are curve references (sketch or part edges, see curves.py).

Options (dict, see DEFAULTS):
  guide      rails | centerline    Fusion's Guide Type
  closed     the last profile lofts back to the first (a ring of profiles)
  operation  join | cut | intersect | new_body | new_component
  start_condition, end_condition    how the loft leaves the first / meets the last profile:
             free (Fusion's Connected / Sharp) | direction (a sketch profile) | tangent |
             curvature (a face of a body) | point_tangent (a point: a dome); see
             loft_ends.py. Not with rails, a centerline or Closed.
  start_weight, end_weight          Takeoff / Tangency Weight (default 1)
  start_angle, end_angle            Takeoff Angle in degrees (Direction, default 0)
             With rails or a centerline the conditions bend the loft between the end
             profile and Fission 180's first station only (the rails lead it elsewhere; Fusion
             users report Direction has little effect with rails). On a closed loft only the
             first profile takes one (Direction): the loop passes through it that way.
  start_points  per profile where its outline starts: [number of its curve, share of that
             curve 0..1], or None (Fission 180 chooses): the starts of all profiles loft to each
             other (Fusion's draggable points, against a twist). None: nobody moved one.
  fine_rails    one or two rails between profiles that turn: Fission 180's own skin
                (loft_skin.py), exact; lofts made before 2026-12-23 keep the eight fitted
                sections they were made with (up to 1 % off).
  smooth_close  a closed loft passes smoothly through its first profile, as Fusion's does.
             False: a closed loft made before Fission 180 did that (OpenCASCADE's loft turns a
             corner there); it keeps its shape.
  merge      Fusion's Tangent Edges Merge: profile edges joined smoothly loft into one side
             face (loft_ends.merged_wire); off (Fusion's Keep, Fission 180's default): one face
             per profile edge. OpenCASCADE measures the volume of such a merged spline side
             several % wrong (a slot lofted to the same slot: 8822 instead of 8356 mm^3, its
             mesh 8355; golden sf_loft_merge_slot_volume records it), which is why Fission 180
             starts with Keep.

What is built:
  FreeCAD's own AdditiveLoft / SubtractiveLoft when it builds exactly the same thing (no
  rails, no centerline, join / cut / new body, everything in the body);
  otherwise Fission 180's LoftFeature: OpenCASCADE's loft through the profiles, a sweep through
  them along the centerline, or a loft through extra sections fitted to one or two rails
  (between two profiles the sections are moved, turned and scaled so they touch the rails);
  or Fission 180's own skin (loft_skin.py): three rails or more, a closed loft, start points.
"""

import json

import FreeCAD as App

from . import curves, extrude, loft_ends, stood, warn
from . import merge_faces
from .bodies import has_result, opened, set_shape
from .i18n import tr, trn

GUIDES = ("rails", "centerline")
OPERATIONS = ("join", "cut", "intersect", "new_body", "new_component")
DEFAULTS = {
    "operation": "join",
    "guide": "rails",
    "closed": False,
    "chain": True,
    "start_condition": "free",
    "start_weight": 1.0,
    "start_angle": 0.0,
    "end_condition": "free",
    "end_weight": 1.0,
    "end_angle": 0.0,
    "merge": False,
    "start_points": None,
    "smooth_close": True,
    "fine_rails": True,
    "bodies": None,  # Objects To Cut: a list, "auto", None (as for Extrude and Revolve)
}
END_KEYS = tuple(k for k in DEFAULTS if k.startswith(("start_", "end_")))


def _stored_bodies(feature):
    from .extrude_bodies import stored_bodies

    return stored_bodies(feature)


META = "Fission180Loft"
FP_TYPE = "PartDesign::FeaturePython"
NATIVE = ("PartDesign::AdditiveLoft", "PartDesign::SubtractiveLoft")
TOL = 1e-7
RAIL_STATIONS = 8  # extra sections between two profiles when rails guide the loft

owner_body = extrude.owner_body
is_sketch = extrude.is_sketch


class LoftError(ValueError):
    """The loft cannot be built as asked; the message says why and what to do."""


# -- options --------------------------------------------------------------------------------
def options_with_defaults(options):
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in (options or {}).items() if v is not None})
    if merged["guide"] not in GUIDES:
        raise LoftError("unknown guide type %r" % (merged["guide"],))  # no-tr
    if merged["operation"] not in OPERATIONS:
        raise LoftError("unknown operation %r" % (merged["operation"],))  # no-tr
    for name in ("closed", "chain", "merge", "smooth_close", "fine_rails"):
        merged[name] = bool(merged[name])
    for end in ("start", "end"):
        if merged[end + "_condition"] not in loft_ends.core.CONDITIONS:
            raise LoftError("unknown end condition %r" % (merged[end + "_condition"],))  # no-tr
        for name in ("_weight", "_angle"):
            try:
                merged[end + name] = float(merged[end + name])
            except (TypeError, ValueError):
                raise LoftError("the %s %s must be a number" % (end, name[1:]))  # no-tr
    return merged


def started(options):
    """True when a start point of a profile was moved."""
    return any(s is not None for s in options.get("start_points") or [])


def key(profile):
    return (profile[0].Name, profile[1])


def normalize(profiles):
    """Profiles in order, without repeats (the order is the loft's order)."""
    found, seen = [], set()
    for item in profiles or []:
        obj, sub = item[0], item[1] if len(item) > 1 else ""
        if obj is None:
            continue
        k = (obj.Name, sub)
        if k not in seen:
            seen.add(k)
            found.append((obj, sub))
    return found


def is_point_object(obj):
    """The origin point or a construction point (CONSTRUCT > Point ...)."""
    from . import profile_pick

    return profile_pick.is_point_object(obj)


def is_point(profile):
    """A profile that is a point: a vertex of a sketch or of the part, the origin point or
    a construction point (the book's surfboard lofts to the origin: wave 7)."""
    return profile[1].startswith("Vertex") or is_point_object(profile[0])


def point_of(profile):
    """Where a point profile is (design coordinates), or None when it is gone."""
    obj, sub = profile
    try:
        if is_point_object(obj):
            return App.Vector(stood.place_of(obj).Base)
        vertex = obj.Shape.getElement(sub)
        return curves.to_global(vertex, obj).Point
    except Exception:
        return None


# -- sections ---------------------------------------------------------------------------------
class Section:
    """One profile in global coordinates: its closed wires (outer first) or a point."""

    def __init__(self, profile, joined=None):
        """joined: the face (global) of several areas that are one (_joined_areas)."""
        obj, sub = profile
        self.profile = profile
        self.point = None
        self.wires = []
        self.face = None
        if is_point(profile):
            self.point = point_of(profile)
            if self.point is None:
                raise LoftError(tr("A point picked as a profile is gone. Pick it again."))
            return
        if joined is not None:
            faces = [joined]
        else:
            faces = [extrude._to_global(f, obj) for f in extrude.local_faces(obj, sub)]
        if not faces:
            from .sketch_open_ends import no_area

            raise LoftError(no_area(obj, "loft"))
        if len(faces) > 1:
            raise LoftError(
                trn(
                    "{sketch} has {n} separate area; a loft goes through one area per profile. Pick the areas one at a time.",
                    "{sketch} has {n} separate areas; a loft goes through one area per profile. Pick the areas one at a time.",
                    len(faces), sketch=obj.Label,
                )
            )
        face = faces[0]
        if face.Surface.TypeId != "Part::GeomPlane":
            raise LoftError(tr("Only flat faces can be lofted. Pick a flat face or a sketch."))
        self.face = face
        outer = face.OuterWire
        self.wires = [outer] + [w for w in face.Wires if not w.isSame(outer)]

    @property
    def center(self):
        return self.point if self.point is not None else self.face.CenterOfMass

    @property
    def normal(self):
        if self.face is None:
            return None
        return extrude.face_normal(self.face)


def _joined_areas(profiles):
    """The sections, one for each profile, except that areas of one sketch next to each other
    in the list that make one area together are one section: an area a line was drawn across
    later is linked as its pieces (sketch_area_id), and a loft from one piece to the other
    was a wrong shape without a word."""
    found, k = [], 0
    while k < len(profiles):
        obj = profiles[k][0]
        end = k + 1
        if is_sketch(obj) and profiles[k][1].startswith("Internal"):
            while (
                end < len(profiles)
                and profiles[end][0] is obj
                and profiles[end][1].startswith("Internal")
            ):
                end += 1
        joined = _one_area(profiles[k:end]) if end - k > 1 else None
        if joined is not None:
            section = Section(profiles[k], joined)
            found.append(section)
        else:
            found += [Section(p) for p in profiles[k:end]]
        k = end
    return found


def _one_area(profiles):
    """The one flat face the areas make together (global), or None."""
    try:
        faces = [
            extrude._to_global(f, obj) for obj, sub in profiles for f in extrude.local_faces(obj, sub)
        ]
        joined = merge_faces.refined(faces[0].multiFuse(faces[1:]))
        return joined.Faces[0] if len(joined.Faces) == 1 else None
    except Exception:
        return None


def sections_of(profiles):
    profiles = normalize(profiles)
    if len(profiles) < 2:
        raise LoftError(tr("Pick at least two profiles, in the order the loft goes through them."))
    sections = _joined_areas(profiles)
    if len(sections) < 2:
        raise LoftError(tr("Pick at least two profiles, in the order the loft goes through them."))
    for i, sec in enumerate(sections):
        if sec.point is not None and 0 < i < len(sections) - 1:
            raise LoftError(tr("A point can only be the first or the last profile of a loft."))
    shaped = [s for s in sections if s.point is None]
    if not shaped:
        raise LoftError(tr("A loft needs at least one profile with an area, not only points."))
    count = len(shaped[0].wires)
    for sec in shaped[1:]:
        if len(sec.wires) != count:
            raise LoftError(
                tr("Every profile needs the same number of holes ({profile} has {holes}, {other} has {other_holes}).",
                    profile=shaped[0].profile[0].Label,
                    holes=count - 1,
                    other=sec.profile[0].Label,
                    other_holes=len(sec.wires) - 1,
                )
            )
    for a, b in zip(sections, sections[1:]):
        if (a.center - b.center).Length < 1e-6 and _coplanar(a, b):
            raise LoftError(
                tr("Two profiles lie on top of each other. Pick profiles in different places.")
            )
    return sections


def _coplanar(a, b):
    if a.normal is None or b.normal is None:
        return False
    return (
        abs(abs(a.normal.dot(b.normal)) - 1.0) < 1e-9
        and abs((b.center - a.center).dot(a.normal)) < 1e-6
    )


def check_folds(sections, closed):
    """Raise LoftError when the loft would come straight back through itself: profiles picked
    out of order (0, 40, 20 mm up), or Closed on profiles that stand in one line. OpenCASCADE
    builds it, inside out or overlapping. Coming back inside the way out (a cup) is fine."""
    import Part

    closed = closed and len(sections) > 2  # (two: tool_shape says what a closed loft needs)
    order = list(sections) + (list(sections[:2]) if closed else [])
    for a, b, c in zip(order, order[1:], order[2:]):
        out, back = b.center - a.center, c.center - b.center
        if out.Length < 1e-6 or back.Length < 1e-6:
            continue
        if out.dot(back) > -0.9999 * out.Length * back.Length:
            continue
        inside = False
        if c.point is None:
            try:
                way = Part.makeLoft([_ends(a, 0), _ends(b, 0)], True, True, False)
                inside = all(way.isInside(p, 1e-4, False) for p in c.wires[0].discretize(24))
            except Exception:
                pass
        if not inside:
            raise LoftError(
                tr("The loft would come back through itself: these profiles stand in one line, so it cannot be Closed.")
                if closed and (c is sections[0] or c is sections[1] or b is sections[-1])
                else tr("The loft would come back through itself. Pick the profiles in the order they stand.")
            )


def check_sound(tool, sections, centerline=False):
    """Raise LoftError when the lofted solid is broken, flat, or along a centerline does not
    reach its profiles: a line that stopped at 20 mm made a loft of 20 mm between profiles 30 mm
    apart (OpenCASCADE moves the profile to the line's end)."""
    if tool.isNull() or not tool.isValid():
        raise LoftError(
            tr("The loft runs into itself. Pick the profiles in the order they stand, or move "
            "them further apart.")
        )
    size = tool.BoundBox.DiagonalLength
    if tool.Volume < 1e-9 * tool.Area * size:
        raise LoftError(
            tr("The loft comes out flat, with nothing inside: the centerline must leave the profiles, not run "
               "along them.")
            if centerline
            else tr("The loft comes out flat, with nothing inside: its profiles lie in one plane. Pick profiles that "
                    "stand apart.")
        )
    if not centerline:
        return
    for i, section in enumerate(sections):
        if section.point is None:
            points = section.wires[0].discretize(12)
        else:
            points = [section.point]
        if max(tool.distToShape(_vertex(p))[0] for p in points) > max(1e-2, 1e-3 * size):
            raise LoftError(
                tr("The loft along this centerline does not reach profile {profile}: the centerline must "
                "run from the first profile to the last.", profile=i + 1)
            )


def check_profiles(profiles):
    sections_of(profiles)
    return extrude.settle_whole(normalize(profiles))


# -- building the solid -------------------------------------------------------------------------
def _ends(section, index, merge=False):
    """What OpenCASCADE lofts through for this section: a wire or a vertex (merge: its runs
    of tangent edges joined into one edge each, Fusion's Tangent Edges Merge)."""
    import Part

    if section.point is not None:
        return Part.Vertex(section.point)
    if merge:
        return loft_ends.merged_wire(section.wires[index])
    return section.wires[index]


def _solid(shape):
    import Part

    if shape.ShapeType == "Solid":
        solid = shape
    elif shape.Solids:
        solid = shape.Solids[0]
    else:
        try:
            # makeShell / makeSolid: FreeCAD 1.1's Part.Solid() constructor lets its error
            # pass every except clause.
            solid = Part.makeSolid(Part.makeShell(shape.Faces))
        except Exception:
            raise LoftError(tr("The loft does not close into a solid. Check the profiles."))
    if solid.Volume < 0:
        solid = solid.copy()
        solid.reverse()
    return solid


def _thru(items, closed):
    import Part

    try:
        shape = Part.makeLoft(items, True, False, closed)
    except Exception as exc:
        warn("loft: %s" % (str(exc) or type(exc).__name__))
        raise LoftError(
            tr("The profiles cannot be lofted. Check that they stand apart, face the same way and "
            "do not cross each other.")
        )
    return _solid(shape)


def _along(centerline, items, stations=0):
    """The loft along the centerline (its sections held square to it). stations > 0: the
    `stations` sections OpenCASCADE's sweep passes through instead (for end conditions)."""
    import Part

    try:
        mk = Part.BRepOffsetAPI.MakePipeShell(centerline.wire())
        mk.setTolerance(1e-6, 1e-4, 1e-2)
        mk.setFrenetMode(False)
        for item in items:
            mk.add(item, False, False)
        if not mk.isReady():
            raise LoftError(tr("The loft cannot follow this centerline."))
        if stations:
            return _simulated(mk, stations)
        mk.build()
        if not mk.makeSolid():
            raise LoftError(tr("The loft does not close into a solid along the centerline."))
        return _solid(mk.shape())
    except LoftError:
        raise
    except Exception as exc:
        raise LoftError(
            tr("The profiles cannot follow this centerline ({error}). The centerline must run through "
            "the profiles' order.", error=(str(exc) or type(exc).__name__))
        )


def _plane_hit(path, center, normal):
    """Point where a curve crosses the plane (center, normal), nearest the center, or None."""
    import Part

    reach = path.wire().BoundBox.DiagonalLength + (path.start - center).Length + 100.0
    plane = Part.Plane(center, normal).toShape(-reach, reach, -reach, reach)
    try:
        hits = [x.Point for x in path.wire().section(plane).Vertexes]
    except Exception:
        hits = []
    if not hits:
        return None
    return min(hits, key=lambda p: (p - center).Length)


def _similarity(c1, c2, r1, r2, normal):
    """Matrix of the turn + uniform scale about `normal` + move taking c1 -> r1, c2 -> r2
    (all points in one plane square to `normal`)."""
    import math

    a = c2 - c1
    b = r2 - r1
    if a.Length < 1e-9:
        m = App.Matrix()
        m.move(r1 - c1)
        return m
    scale = b.Length / a.Length
    an, bn = App.Vector(a), App.Vector(b)
    an.normalize()
    bn.normalize()
    angle = math.atan2(an.cross(bn).dot(normal), an.dot(bn))
    rot = App.Rotation(normal, math.degrees(angle))
    m = App.Placement(App.Vector(), rot).toMatrix()
    m.scale(scale, scale, scale)
    shift = r1 - m.multVec(c1)
    m.move(shift)
    return m


def _simulated(mk, count):
    """The sections a pipe shell passes through at `count` places (wires)."""
    found = loft_ends.simulated(mk, count)
    if len(found) < 2:
        raise LoftError(tr("The loft cannot follow this centerline."))
    return found


def _rail_loft(sections, rails, merge=False, options=None):
    """A loft through the profiles plus extra sections that touch the rails (options with
    end conditions: those bend its ends, loft_ends.thru_rows)."""
    if any(len(s.wires) > 1 for s in sections):
        raise LoftError(tr("Rails work with profiles without holes. Cut the holes afterwards."))
    normal = App.Vector(sections[0].normal)
    if _turning(sections):
        return _rail_loft_turning(sections, rails, merge, options)
    origin = sections[0].center
    heights = [(s.center - origin).dot(normal) for s in sections]
    steps = [b - a for a, b in zip(heights, heights[1:])]
    if any(abs(d) < 1e-6 for d in steps) or (
        any(d > 0 for d in steps) and any(d < 0 for d in steps)
    ):
        raise LoftError(tr("With rails, the profiles must follow each other in one direction."))
    contacts = []
    for j, rail in enumerate(rails):
        row = []
        for i, s in enumerate(sections):
            hit = _plane_hit(rail, s.center, normal)
            if hit is None or s.wires[0].distToShape(_vertex(hit))[0] > 1e-3:
                raise LoftError(
                    tr("Rail {rail} does not touch profile {profile}. A rail must run through every profile.", rail=j + 1, profile=i + 1)
                )
            row.append(s.wires[0].distToShape(_vertex(hit))[1][0][0])
        contacts.append(row)
    wires = [_ends(s, 0, merge) for s in sections]
    base = _thru(wires, False)
    items = []
    kinds = []  # the profile it is (an index), or None for a station
    for i in range(len(sections) - 1):
        items.append(wires[i])
        kinds.append(i)
        for k in range(1, RAIL_STATIONS + 1):
            t = k / float(RAIL_STATIONS + 1)
            h = heights[i] + (heights[i + 1] - heights[i]) * t
            level = origin.dot(normal) + h
            try:
                cut = base.slice(normal, level)
            except Exception:
                cut = []
            if not cut:
                continue
            wire = max(cut, key=lambda w: w.BoundBox.DiagonalLength)
            pairs = []
            for j, rail in enumerate(rails):
                guess = contacts[j][i] + (contacts[j][i + 1] - contacts[j][i]) * t
                on_wire = wire.distToShape(_vertex(guess))[1][0][0]
                target = _plane_hit(rail, guess, normal)
                if target is None:
                    raise LoftError(tr("Rail {rail} stops between two profiles.", rail=j + 1))
                pairs.append((on_wire, target))
            if len(pairs) == 1:
                m = App.Matrix()
                m.move(pairs[0][1] - pairs[0][0])
            else:
                m = _similarity(pairs[0][0], pairs[1][0], pairs[0][1], pairs[1][1], normal)
            items.append(wire.transformGeometry(m))
            kinds.append(None)
    items.append(wires[-1])
    kinds.append(len(sections) - 1)
    if options is not None and loft_ends.active(options):
        return _with_ends(sections, items, kinds, options)
    return _thru(items, False)


def _turning(sections):
    """The profiles stand in planes that are not parallel."""
    normals = [s.normal for s in sections if s.point is None]
    return any(abs(abs(n.dot(normals[0])) - 1.0) > 1e-6 for n in normals[1:])


def _rail_loft_turning(sections, rails, merge=False, options=None):
    """Rails between profiles in planes that are not parallel (a loft that turns): sections
    of the plain loft between each pair of profiles, moved, turned and (two rails) stretched
    toward the rails so that they touch them (the surface loft's way,
    surface_geom._rail_stations)."""
    from . import surface_core
    from . import surface_geom

    wires = [_ends(s, 0, merge) for s in sections]
    try:
        items, kinds = surface_geom._rail_stations(wires, rails)
    except surface_core.SurfaceError as exc:
        raise LoftError(str(exc))
    if options is not None and loft_ends.active(options):
        return _with_ends(sections, items, kinds, options)
    return _thru([loft_ends.as_wire(w) for w in items], False)


def _with_ends(sections, items, kinds, options):
    """The loft through `items` (profiles and stations) with the end conditions of the first
    and the last profile."""
    rows = []
    for item, kind in zip(items, kinds):
        if kind is None:
            rows.append(loft_ends.station_row(item))
        else:
            row = loft_ends.profile_row(sections[kind])
            if row.point is None:
                row.item = loft_ends.polynomial_wire(loft_ends.as_wire(item))
            rows.append(row)
    try:
        return loft_ends.thru_rows(
            rows,
            sections[0],
            sections[-1],
            options,
            solid=True,
            first_next=sections[1],
            last_next=sections[-2],
        )
    except loft_ends.EndError as exc:
        raise LoftError(str(exc))


def _vertex(point):
    import Part

    return Part.Vertex(point)


def tool_shape(profiles, rail_refs, centerline_refs, options):
    """The lofted solid (global coordinates)."""
    options = options_with_defaults(options)
    sections = sections_of(profiles)
    if options["closed"]:
        options = dict(options, end_condition="free")  # the loop has no last end
    guide = options["guide"]
    ends = loft_ends.active(options)
    merge = options["merge"]
    centerline = guide == "centerline" and bool(curves.normalize(centerline_refs))
    rails = guide == "rails" and bool(curves.normalize(rail_refs))
    if options["closed"] and len(sections) < 3:
        raise LoftError(tr("A closed loft needs at least three profiles."))
    if ends:
        try:
            loft_ends.check(sections, options, closed=options["closed"])
        except loft_ends.EndError as exc:
            raise LoftError(str(exc))
    count = len(sections[[s.point is None for s in sections].index(True)].wires)
    groups = _rail_groups(rail_refs, sections[0].center) if rails else []
    tips = [s.point for s in sections if s.point is not None]
    if groups and tips:
        from . import loft_skin

        groups = loft_skin.split_at_points(groups, tips)
    if (
        len(groups) > 2
        or (groups and any(s.point is not None for s in sections))
        or (groups and options["fine_rails"] and _turning(sections))
        or started(options)
        or (options["closed"] and (rails or centerline or options["smooth_close"]))
    ):
        return _skin_loft(profiles, sections, groups, centerline_refs if centerline else [], options)
    if centerline:
        try:
            line = curves.Path(curves.refs_edges(centerline_refs), start_near=sections[0].center)
            line = loft_ends.between_profiles(line, sections[0].center, sections[-1].center)
        except curves.CurveError as exc:
            raise LoftError(tr("Centerline: {error}", error=exc))
        if not ends:
            solids = [_along(line, [_ends(s, k, merge) for s in sections]) for k in range(count)]
            return _holes(solids)
        solids = []
        for k in range(count):
            items = [_ends(s, k, merge) for s in sections]
            total = RAIL_STATIONS * (len(sections) - 1) + len(sections)
            stations = _along(line, items, stations=total)
            kinds = [None] * len(stations)
            stations[0], stations[-1] = items[0], items[-1]
            kinds[0], kinds[-1] = 0, len(sections) - 1
            solids.append(_with_ends(sections, stations, kinds, options))
        return _holes(solids)
    if rails:
        return _rail_loft(sections, groups, merge, options if ends else None)
    if ends:
        try:
            if options["closed"]:
                solids = [_closed_with_ends(sections, k, options, merge) for k in range(count)]
            else:
                solids = [loft_ends.thru(sections, k, options, merge) for k in range(count)]
        except loft_ends.EndError as exc:
            raise LoftError(str(exc))
        return _holes(solids)
    solids = [
        _thru([_ends(s, k, merge) for s in sections], options["closed"]) for k in range(count)
    ]
    return _holes(solids)


def _skin_loft(profiles, sections, rails, centerline_refs, options):
    """The lofts of Fission 180's own skin (loft_skin.py): three rails or more, a closed loft
    (its rails or centerline too), start points."""
    from . import loft_skin

    closed = options["closed"]
    if rails and any(len(s.wires) > 1 for s in sections):
        raise LoftError(tr("Rails work with profiles without holes. Cut the holes afterwards."))
    line = None
    if centerline_refs:
        try:
            line = curves.Path(curves.refs_edges(centerline_refs), start_near=sections[0].center)
            if not closed:
                line = loft_ends.between_profiles(line, sections[0].center, sections[-1].center)
        except curves.CurveError as exc:
            raise LoftError(tr("Centerline: {error}", error=exc))
    starts = starts_of(profiles, sections, options)
    count = len(next(s for s in sections if s.point is None).wires)
    try:
        ends = None
        if loft_ends.active(options):
            first = loft_ends._end_rule(sections[0], sections[1], options, "start")
            if closed:
                ends = (first, first)  # through the first profile again, the same way
            else:
                ends = (first, loft_ends._end_rule(sections[-1], sections[-2], options, "end"))
        solids = []
        for k in range(count):
            shapes = skin_profiles(sections, k, options["merge"])
            # (the start points are those of the outlines; holes find their own)
            solids.append(
                loft_skin.loft(shapes, rails, line, starts if k == 0 else None, closed, ends)
            )
    except (loft_skin.SkinError, loft_ends.EndError, curves.CurveError) as exc:
        raise LoftError(str(exc))
    return _holes(solids)


def skin_profiles(sections, index=0, merge=False):
    """The sections as loft_skin.py takes them (their wire `index`)."""
    from . import loft_skin

    return [
        (
            loft_skin.Profile(point=s.point)
            if s.point is not None
            else loft_skin.Profile(s.wires[index], normal=s.normal, merge=merge)
        )
        for s in sections
    ]


def starts_of(profiles, sections, options):
    """The start point of every section (several areas of a sketch can be one section)."""
    starts = options.get("start_points") or []
    names = [key(p) for p in normalize(profiles)]
    if len(starts) != len(names):
        return None  # (the profiles changed since: nobody's start points)
    by_name = dict(zip(names, starts))
    return [by_name.get(key(s.profile)) for s in sections]


def start_at_point(profile, point):
    """The start point [curve number, share of it] nearest `point` (design coordinates) on a
    profile's outline, for the option start_points."""
    from . import loft_skin

    section = Section(profile)
    if section.point is not None:
        return None
    return loft_skin.start_at(loft_skin.Profile(section.wires[0]), point)


def start_places(profiles, options):
    """For every profile (sketch areas, faces) with a closed outline its loft_skin.Profile and
    the start point of its outline: [(profile, Profile, point)], where somebody put it or where
    Fission 180 lofts from. For the dots of the Loft dialog; [] when the profiles do not loft."""
    from . import loft_skin

    options = options_with_defaults(options)
    sections = sections_of(profiles)
    starts = starts_of(profiles, sections, options) or [None] * len(sections)
    shapes = skin_profiles(sections)
    natural = loft_skin.natural_places(skin_profiles(sections), options["closed"])
    found = []
    for section, shape, start, point in zip(sections, shapes, starts, natural):
        if shape.path is None:
            continue
        share = loft_skin.start_share(shape, start)
        if share is not None:
            point = shape.at(share)[0]
        found.append((section.profile, shape, point))
    return found


def _closed_with_ends(sections, index, options, merge):
    """A closed loft whose first profile sets the direction it passes through it with."""
    rows = [loft_ends.profile_row(s, index, merge) for s in sections]
    rows.append(rows[0])
    return loft_ends.thru_rows(
        rows, sections[0], sections[0], options, solid=True, closed=True, first_next=sections[1]
    )


def _holes(solids):
    solid = solids[0]
    for hole in solids[1:]:
        solid = solid.cut(hole)
    return solid


def _rail_groups(rail_refs, near):
    """Each connected run of rail curves is one rail (a Path)."""
    import Part

    edges = curves.refs_edges(rail_refs)
    try:
        groups = Part.sortEdges(edges, 1e-5)
    except Exception:
        groups = [edges]
    paths = []
    for group in groups:
        try:
            paths.append(curves.Path(group, start_near=near))
        except curves.CurveError as exc:
            raise LoftError(tr("Rail: {error}", error=exc))
    return paths


def auto_operation(base_shape, profiles, rail_refs, centerline_refs, options):
    if base_shape is None or base_shape.isNull() or not base_shape.Solids:
        return "new_body"
    try:
        tool = tool_shape(profiles, rail_refs, centerline_refs, options)
        inside = base_shape.common(tool).Volume
        outside = tool.Volume - inside
        if inside < 1e-9 and base_shape.distToShape(tool)[0] > 1e-6:
            return "new_body"  # Fusion: a loft that does not touch the part is a new body
    except Exception:
        return "join"
    return "cut" if inside > outside + 1e-6 * max(1.0, tool.Volume) else "join"


# -- meta ---------------------------------------------------------------------------------------
def _refs_json(refs):
    return [[obj.Name, sub] for obj, sub in refs or [] if obj is not None]


def _refs_load(doc, data):
    found = []
    for name, sub in data or []:
        obj = doc.getObject(name)
        if obj is not None:
            found.append((obj, sub))
    return found


def load_meta(feature):
    try:
        text = getattr(feature, META, "")
        return json.loads(text) if text else {}
    except Exception:
        return {}


def _save_meta(feature, meta):
    if META not in feature.PropertiesList:
        feature.addProperty("App::PropertyString", META, "Fission180", "Fusion loft options", 0)
        feature.setEditorMode(META, 2)
    text = json.dumps(meta, sort_keys=True)
    if getattr(feature, META) != text:
        setattr(feature, META, text)


def is_own(obj):
    return (
        obj is not None and getattr(obj, "Fission180Type", "") == "Loft" and obj.TypeId == FP_TYPE
    )


def is_loft(obj):
    return obj is not None and (obj.TypeId in NATIVE or is_own(obj))


# -- Fission 180's own loft feature ------------------------------------------------------------------
class LoftFeature:
    """Loft with what FreeCAD's Loft cannot do: rails, a centerline, Intersect, profiles
    from other bodies. Saved documents store
    "fission180.loft.LoftFeature": keep the name stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, group="Loft"):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, group, doc)
                return True
            return False

        # no-tr: begin (what FreeCAD keeps with the property)
        add("App::PropertyLinkSubListGlobal", "Profiles", "The profiles, in loft order")
        add("App::PropertyLinkSubListGlobal", "Rails", "Rails the loft follows")
        add("App::PropertyLinkSubListGlobal", "Centerline", "Centerline the loft follows")
        if add("App::PropertyEnumeration", "GuideType", "Rails or centerline"):
            obj.GuideType = ["Rails", "Centerline"]
        if add("App::PropertyEnumeration", "Operation", "Join, cut or intersect"):
            obj.Operation = ["Join", "Cut", "Intersect"]
        add("App::PropertyBool", "Closed", "Loft the last profile back to the first")
        add("App::PropertyBool", "MergeTangentEdges", "One side face per run of tangent edges")
        if add("App::PropertyBool", "Refine", "Merge coplanar faces, like Fusion"):
            obj.Refine = True
        for end, what in (("Start", "leaves the first"), ("End", "meets the last")):
            if add("App::PropertyEnumeration", end + "Condition", "How the loft %s profile" % what):
                setattr(obj, end + "Condition", list(loft_ends.core.CONDITIONS))
            if add("App::PropertyFloat", end + "Weight", "Takeoff / Tangency Weight"):
                setattr(obj, end + "Weight", 1.0)
            add("App::PropertyAngle", end + "Angle", "Takeoff Angle (Direction)")
        # no-tr: end
        if "Fission180Type" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)
            obj.Fission180Type = "Loft"

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)
        opened(obj)

    @stood.step
    def execute(self, obj):
        base = obj.BaseFeature
        has_base = base is not None and not base.Shape.isNull() and bool(base.Shape.Solids)
        operation = obj.Operation
        if not has_base and operation != "Join":
            raise LoftError(
                tr("Cut needs a solid before it in the timeline.")
                if operation == "Cut"
                else tr("Intersect needs a solid before it in the timeline.")
            )
        options = fp_options(obj)
        renamed = curves.refind(obj, LINKS)  # a picked face / edge of the part FreeCAD lost
        if renamed:
            meta = load_meta(obj)
            meta["profiles"] = [
                [name, renamed.get((name, sub.lstrip("?")), sub)] for name, sub in meta.get("profiles") or []
            ]
            _save_meta(obj, meta)
        tool = tool_shape(ordered_profiles(obj), _links(obj.Rails), _links(obj.Centerline), options)
        body = owner_body(obj)
        if body is not None:
            inverse = stood.place_of(body).inverse()
            if not inverse.isIdentity():
                tool = tool.copy()
                tool.transformShape(inverse.toMatrix(), True)
        if not has_base:
            result = tool
        elif operation == "Intersect":
            result = base.Shape.common(tool)
        elif operation == "Cut":
            result = base.Shape.cut(tool)
        else:
            result = base.Shape.fuse(tool)
        if obj.Refine:
            try:
                result = merge_faces.refined(result)
            except Exception:
                pass
            if result.ShapeType == "Solid" and result.Volume < 0:
                # removeSplitter can hand back a sewn loft (end conditions) turned inside out
                result = result.copy()
                result.reverse()
        if result.isNull() or not result.Solids or result.Volume < TOL:
            if operation == "Cut":
                raise LoftError(tr("This cut would remove the whole body."))
            if operation == "Intersect":
                raise LoftError(
                    tr("The loft does not overlap the body, so Intersect would leave nothing.")
                )
            raise LoftError(tr("The loft has no volume. Check the profiles."))
        if operation == "Cut" and abs(result.Volume - base.Shape.Volume) < 1e-9:
            raise LoftError(tr("The cut does not touch the body. Move the profiles."))
        set_shape(obj, result.Solids[0] if len(result.Solids) == 1 else result)
        curves.remember(obj, LINKS)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


LINKS = ("Profiles", "Rails", "Centerline")


def _links(value):
    found = []
    for linked, subs in value or []:
        if linked is None:
            continue
        for sub in subs or [""]:
            found.append((linked, sub))
    return found


def ordered_profiles(obj):
    """The loft feature's profiles in loft order. FreeCAD's link list groups the entries of one
    object together, so the order is kept in the meta too."""
    linked = _links(obj.Profiles)
    order = load_meta(obj).get("profiles")
    if not order:
        return linked
    by_key = {(o.Name, s): (o, s) for o, s in linked}
    ordered = [by_key.get((name, sub)) for name, sub in order]
    if len(ordered) == len(linked) and all(p is not None for p in ordered):
        return ordered
    return linked


def fp_options(obj):
    options = {
        "guide": obj.GuideType.lower(),
        "operation": obj.Operation.lower(),
        "closed": bool(obj.Closed),
        "merge": bool(getattr(obj, "MergeTangentEdges", False)),
    }
    meta = load_meta(obj)
    options["start_points"] = meta.get("start_points")
    options["smooth_close"] = bool(meta.get("smooth_close", not options["closed"]))
    options["fine_rails"] = bool(meta.get("fine_rails", options["guide"] != "rails"))
    for end in ("start", "end"):
        cap = end.capitalize()
        if hasattr(obj, cap + "Condition"):
            options[end + "_condition"] = getattr(obj, cap + "Condition")
            options[end + "_weight"] = float(getattr(obj, cap + "Weight"))
            options[end + "_angle"] = float(getattr(obj, cap + "Angle").Value)
    return options


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .loft_ui import ViewProviderLoft

        ViewProviderLoft(obj.ViewObject)
    except Exception:
        pass


# -- which FreeCAD feature ------------------------------------------------------------------------
def _native_section(profile, body):
    """A profile as FreeCAD's Loft takes it, or None."""
    obj, sub = profile
    if owner_body(obj) is not body or obj is body:
        return None
    if is_point(profile):
        return (obj, [sub]) if is_sketch(obj) and sub.startswith("Vertex") else None
    if is_sketch(obj):
        if extrude.has_open_line(obj):
            return None  # (FreeCAD's Loft takes the whole sketch and fails on the open line)
        try:
            whole = {extrude.key(p) for p in extrude.expand_whole([(obj, "")])}
            picked = {extrude.key(p) for p in extrude.expand_whole([profile])}
        except Exception:
            return None
        return (obj, [""]) if whole == picked and len(whole) == 1 else None
    # A face of the part: Fission 180's loft, which finds the face again when FreeCAD loses its
    # name after an earlier step is edited (FreeCAD's Loft then just fails).
    return None


def native_type(profiles, rail_refs, centerline_refs, options, body):
    if body is None:
        return None
    if options["operation"] not in ("join", "cut", "new_body", "new_component"):
        return None
    if loft_ends.active(options):
        return None  # FreeCAD's Loft has no end conditions
    if options.get("merge"):
        return None  # nor Tangent Edges Merge
    if started(options) or (options["closed"] and options["smooth_close"]):
        return None  # nor start points, and its closed loft has a corner at the first profile
    if options["guide"] == "rails" and curves.normalize(rail_refs):
        return None
    if options["guide"] == "centerline" and curves.normalize(centerline_refs):
        return None
    profiles = normalize(profiles)
    if len({p[0].Name for p in profiles}) != len(profiles):
        return None  # two profiles from one sketch: FreeCAD's Loft takes whole sketches
    if any(_native_section(p, body) is None for p in profiles):
        return None
    return "PartDesign::SubtractiveLoft" if options["operation"] == "cut" else NATIVE[0]


# -- building -----------------------------------------------------------------------------------
def _has_solid(body, before=None):
    tip = before.BaseFeature if before is not None else body.Tip
    return tip is not None and not tip.Shape.isNull() and bool(tip.Shape.Solids)


def _insert(body, type_id, name, before=None):
    if before is not None:
        obj = body.Document.addObject(type_id, name)
        body.insertObject(obj, before, False)
        return obj
    return body.newObject(type_id, name)


def _source_body(profiles):
    for obj, _ in profiles:
        body = owner_body(obj)
        if body is not None:
            return body
    raise LoftError(tr("The profiles must belong to a body. Use Create Sketch first."))


def _target(feature, profiles, options, participants=None):
    src = _source_body(profiles)
    meta = load_meta(feature) if feature is not None else {}
    created = None
    if feature is not None and meta.get("created_body"):
        created = feature.Document.getObject(meta["created_body"])
    if created is not None:
        from .components_core import same_new

        if not same_new(meta.get("operation"), options["operation"]):
            created = None  # New Body <-> New Component: the result moves (made again)
    if options["operation"] in ("new_body", "new_component"):
        if created is not None:
            return created, src
        if options["operation"] == "new_component":
            return None, src  # always a new component with a new body in it
        if feature is not None and owner_body(feature) is src and not has_result(src, feature):
            return src, src
        if feature is None and not has_result(src):
            return src, src
        return None, src
    if participants:
        from .extrude_bodies import lead_body

        return lead_body(src, participants), src  # Objects To Cut: one of them leads
    return src, src


def _new_body(src_body, component=False):
    """A new body beside the source body (New Body), or inside a new component (New
    Component)."""
    from . import components

    return components.body_for_new(src_body, component)


@stood.asked_for("feature")
def build(profiles, rail_refs, centerline_refs, options, name="Loft", feature=None, hide=True):
    """Create the loft, or rebuild `feature`. Returns the feature (a different object when
    its kind had to change)."""
    profiles = check_profiles(profiles)
    options = options_with_defaults(options)
    rail_refs = curves.normalize(rail_refs) if options["guide"] == "rails" else []
    centerline_refs = curves.normalize(centerline_refs) if options["guide"] == "centerline" else []
    from .extrude_bodies import (
        _show_only_tip,
        ends_body,
        merge_tip,
        nothing_touched,
        participants_of,
        sync_followers,
    )

    if not rail_refs and not centerline_refs:
        check_folds(sections_of(profiles), options["closed"])
    tool = tool_shape(profiles, rail_refs, centerline_refs, options)  # fails early (reason)
    check_sound(tool, sections_of(profiles), bool(centerline_refs))
    participants = participants_of(feature, profiles[0][0].Document, options, lambda: tool)
    if participants is not None and not participants:
        if options["operation"] != "join":
            raise LoftError(nothing_touched(options, "loft"))
        options = dict(options, operation="new_body")  # a Join touching nothing
        participants = None
    elif participants is None and options["operation"] == "join":
        # Fusion: a Join that does not touch the part makes a new body (never a lump).
        from .sweep import apart, base_global

        base = base_global(_source_body(profiles), feature)
        if base is not None and apart(base, tool):
            options = dict(options, operation="new_body")
    target, src = _target(feature, profiles, options, participants)
    native = native_type(profiles, rail_refs, centerline_refs, options, target) if target else None
    type_id = native or FP_TYPE
    if feature is not None:
        same = feature.TypeId == type_id and (type_id != FP_TYPE or is_own(feature))
        if owner_body(feature) is target and same:
            _update(feature, profiles, rail_refs, centerline_refs, options, hide)
            sync_followers(feature, participants, options)
            if participants is not None:
                _show_only_tip(target)
            return feature
        # Rebuilt in its own body, later steps are moved onto the new step (relink_users
        # below); only a move to another body cannot take them along.
        blocking = [] if owner_body(feature) is target else extrude.dependents(feature)
        if blocking:
            raise LoftError(
                tr("{step} is used by {steps}, so it cannot move to a new body. Use Join, or make a new "
                "loft.", step=feature.Label, steps=", ".join(o.Label for o in blocking))
            )
    old_meta = load_meta(feature) if feature is not None else {}
    created = None
    if target is None:
        target = created = _new_body(src, options["operation"] == "new_component")
        type_id = FP_TYPE
    elif old_meta.get("created_body") == target.Name:
        created = target
    before = feature if (feature is not None and owner_body(feature) is target) else None
    was_tip = before is not None and ends_body(target, before)
    from .sweep import _insert_lead, _set_tip

    new, after = _insert_lead(target, type_id, name, before, feature, created)
    if type_id == FP_TYPE:
        LoftFeature(new)
        _attach_view_provider(new)
    _save_meta(new, {"created_body": created.Name if created is not None else None})
    try:
        _update(new, profiles, rail_refs, centerline_refs, options, hide)
    except Exception:
        _remove(new, keep_body=created is None or before is not None)
        raise
    # The other bodies' steps follow the new lead (before the old one goes, with its links).
    sync_followers(new, participants, options, old=feature)
    if before is not None and curves.computed(new):
        curves.relink_users(feature, new)
    if feature is not None:
        label = feature.Label
        old_body = owner_body(feature)
        _remove(feature, keep_body=old_body is target)
        new.Label = label
        if old_body is not None and old_body is not target:
            extrude.show_tip(old_body)
    _set_tip(target, new, before, after, was_tip)
    merge_tip(new)
    if participants is not None:
        _show_only_tip(target)  # a removed merge or old step left the body's end hidden
    return new


def _update(feature, profiles, rail_refs, centerline_refs, options, hide=True):
    from . import sketch_area_id, sketch_profile_keep

    body = owner_body(feature)
    carriers = sketch_profile_keep.carriers_of(feature)
    if feature.TypeId in NATIVE:
        native = [_native_section(p, body) for p in profiles]
        if any(n is None for n in native):
            raise LoftError("internal: these profiles need Fission 180's own loft")  # no-tr
        first = native[0]
        feature.Profile = first if first[1] != [""] else first[0]
        feature.Sections = [(o, subs) if subs != [""] else (o, "") for o, subs in native[1:]]
        if feature.Closed != options["closed"]:
            feature.Closed = options["closed"]
        if feature.Ruled:
            feature.Ruled = False
        feature.Refine = True
    else:
        feature.Profiles = [(obj, [sub]) for obj, sub in profiles]
        feature.Rails = [(obj, [sub]) for obj, sub in rail_refs]
        feature.Centerline = [(obj, [sub]) for obj, sub in centerline_refs]
        guide = "Rails" if options["guide"] == "rails" else "Centerline"
        if feature.GuideType != guide:
            feature.GuideType = guide
        operation = {"cut": "Cut", "intersect": "Intersect"}.get(options["operation"], "Join")
        if feature.Operation != operation:
            feature.Operation = operation
        if feature.Closed != options["closed"]:
            feature.Closed = options["closed"]
        if bool(getattr(feature, "MergeTangentEdges", False)) != options["merge"]:
            feature.MergeTangentEdges = options["merge"]
        feature.Refine = True
        driven = {path for path, _expr in feature.ExpressionEngine}  # a formula drives it
        for end in ("start", "end"):
            cap = end.capitalize()
            if getattr(feature, cap + "Condition") != options[end + "_condition"]:
                setattr(feature, cap + "Condition", options[end + "_condition"])
            weight, angle = cap + "Weight", cap + "Angle"
            if (
                weight not in driven
                and abs(getattr(feature, weight) - options[end + "_weight"]) > 1e-12
            ):
                setattr(feature, weight, options[end + "_weight"])
            if (
                angle not in driven
                and abs(getattr(feature, angle).Value - options[end + "_angle"]) > 1e-12
            ):
                setattr(feature, angle, options[end + "_angle"])
    meta = load_meta(feature)
    before_profiles = meta.get("profiles")
    meta.update(
        {
            "v": 1,
            "operation": options["operation"],
            "guide": options["guide"],
            "closed": options["closed"],
            "merge": options["merge"],
            "chain": options["chain"],
            "start_points": options["start_points"] if started(options) else None,
            "smooth_close": options["smooth_close"],
            "fine_rails": options["fine_rails"],
            "profiles": _refs_json(profiles),
            "rails": _refs_json(rail_refs),
            "centerline": _refs_json(centerline_refs),
        }
    )
    meta.update({k: options[k] for k in END_KEYS})
    _save_meta(feature, meta)
    sketch_area_id.picked_again(feature, before_profiles, meta["profiles"])
    sketch_profile_keep.note(feature, profiles, carriers)
    if hide:
        hide_sketches(profiles, rail_refs, centerline_refs)


def hide_sketches(profiles, rail_refs=(), centerline_refs=()):
    if not App.GuiUp:
        return
    for obj, _ in list(profiles) + list(rail_refs) + list(centerline_refs):
        if is_sketch(obj):
            try:
                obj.ViewObject.Visibility = False
            except Exception:
                pass


def _delete(obj):
    doc = obj.Document
    body = owner_body(obj)
    try:
        if body is not None and body is not obj:
            body.removeObject(obj)
    except Exception:
        pass
    try:
        doc.removeObject(obj.Name)
    except Exception:
        pass


def _remove(feature, keep_body=True):
    from . import sketch_profile_keep
    from .extrude_bodies import followers_of, remove_follower

    meta = load_meta(feature)
    doc = feature.Document
    body = owner_body(feature)
    was_tip = body is not None and body.Tip is feature
    for follower in followers_of(feature):  # its steps in other bodies go too
        remove_follower(follower)
    carriers = sketch_profile_keep.carriers_of(feature)
    _delete(feature)
    sketch_profile_keep.release(carriers)
    if not keep_body and body is not None and meta.get("created_body") == body.Name:
        rest = [o for o in body.Group if o.TypeId != "App::Origin"]
        if not rest:
            from . import components

            container = components.container_of(body)
            body.removeObjectsFromDocument()
            doc.removeObject(body.Name)
            components.drop_if_empty(container)  # a New Component that failed
            return
    if was_tip:
        extrude.show_tip(body)


def remove(feature):
    _remove(feature, keep_body=False)


def make(profiles, options=None, rail_refs=None, centerline_refs=None, name="Loft"):
    """New loft through `profiles` (in order) with Fusion-style options."""
    return build(normalize(profiles), rail_refs or [], centerline_refs or [], options or {}, name)


def update(feature, profiles=None, rail_refs=None, centerline_refs=None, options=None):
    old_profiles, old_rails, old_line, old_options = read(feature)
    merged = dict(old_options)
    merged.update(options or {})
    return build(
        normalize(profiles) if profiles is not None else old_profiles,
        rail_refs if rail_refs is not None else old_rails,
        centerline_refs if centerline_refs is not None else old_line,
        merged,
        feature=feature,
    )


# -- reading back ----------------------------------------------------------------------------------
def read(feature):
    """(profiles in order, rail refs, centerline refs, options) of an existing loft."""
    meta = load_meta(feature)
    doc = feature.Document
    options = dict(DEFAULTS)
    for name in DEFAULTS:
        if name in meta:
            options[name] = meta[name]
    profiles = _refs_load(doc, meta.get("profiles"))
    if is_own(feature):
        options.update(fp_options(feature))
        if meta.get("operation") in ("new_body", "new_component"):
            options["operation"] = meta["operation"]
        if not profiles:
            profiles = _links(feature.Profiles)
        options["bodies"] = _stored_bodies(feature)
        return (
            profiles,
            _links(feature.Rails),
            _links(feature.Centerline),
            options_with_defaults(options),
        )
    made = meta.get("operation")
    options["operation"] = (
        "cut"
        if feature.TypeId == "PartDesign::SubtractiveLoft"
        else (made if made in ("new_body", "new_component") else "join")
    )
    options["closed"] = bool(feature.Closed)
    options["smooth_close"] = bool(meta.get("smooth_close", not options["closed"]))
    options["fine_rails"] = bool(meta.get("fine_rails", options["guide"] != "rails"))
    if not profiles:
        items = []
        value = feature.Profile
        if isinstance(value, tuple):
            items.append((value[0], list(value[1] or [])))
        elif value is not None:
            items.append((value, []))
        for obj, subs in feature.Sections:
            items.append((obj, list(subs or [])))
        for obj, subs in items:
            if obj is None:
                continue
            subs = [s for s in subs if s]
            if subs:
                profiles += [(obj, s) for s in subs]
            else:
                profiles.append((obj, ""))
    options["bodies"] = _stored_bodies(feature)
    return profiles, [], [], options_with_defaults(options)
