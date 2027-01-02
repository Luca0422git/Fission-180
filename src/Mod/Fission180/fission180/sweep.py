# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Sweep on top of PartDesign. No GUI code: the Sweep command and the golden-model
builder both call this module, so they behave the same.

Profiles (what is swept), a list of (object, sub-element), as for Extrude and Revolve:
  (sketch, "InternalFace2")   one closed area of a sketch
  (sketch, "")                the whole sketch
  (feature, "Face6")          a flat face of a body
Path and guide rail: lists of curve references (sketch or part edges, see curves.py).
Path + Guide Surface passes the guide surface's faces of the part, (feature, "FaceN"),
where the guide rail goes (rail_refs).

Options (dict, see DEFAULTS):
  type         single | rail | surface   Fusion's Single Path / Path + Guide Rail /
               Path + Guide Surface (the profile keeps its angle to the surface's faces: the
               surface's normal turns it; only Distance applies, like Fusion's)
  distance     0..1   how far along the path the sweep goes from the profile (side one,
                       towards the path's end; the whole path when the profile is at an end)
  distance2    0..1   side two, when the profile sits inside the path (single path only)
  taper        degrees: the sweep widens (+) or narrows (-) along the path, like an extrude
               taper: a side of the profile at distance R from the path tilts by the angle
  twist        degrees the profile turns round the path from one end to the other
  orientation  perpendicular | parallel   the profile stays square to the path, or keeps its
               own direction (translated only)
  scaling      scale | stretch | none     Path + Guide Rail: the profile grows with the rail
               evenly, only towards the rail, or not at all (the rail only turns it)
  operation    join | cut | intersect | new_body
  expressions  {"distance": formula, ...}: values typed as a parameter or a formula ("share",
               "share / 2"; Distance and Distance Two are plain numbers, Taper and Twist
               angles); they become expressions on the sweep, so the sweep follows the
               parameter later (Fusion: every value field takes a formula)

What is built:
  FreeCAD's own AdditivePipe / SubtractivePipe whenever it builds exactly the same thing
  (a single path, the whole path, no taper, no twist, join / cut / new body, everything in
  the body); otherwise Fission 180's SweepFeature, which sweeps with OpenCASCADE directly: the
  path trimmed to the distance, the taper as a scaled end section, the twist with a guide
  curve wound round the path, the guide rail with its scaling, and Intersect.
Fusion-only choices are stored as JSON in the hidden "Fission180Sweep" property, so editing
the sweep from the timeline offers them again.
"""

import json
import math

import FreeCAD as App

from . import curves, extrude, stood
from . import mass_exact, merge_faces
from .bodies import has_result, opened, set_shape
from .i18n import tfmt, tr

TYPES = ("single", "rail", "surface")
RAIL_EXTENTS = ("perpendicular", "full")
RAIL_EXTENT_NAMES = {"perpendicular": tr("Perpendicular to Path"), "full": tr("Full Extents")}
ORIENTATIONS = ("perpendicular", "parallel")
SCALINGS = ("scale", "stretch", "none")
OPERATIONS = ("join", "cut", "intersect", "new_body", "new_component")

DEFAULTS = {
    "type": "single",
    "operation": "join",
    "distance": 1.0,
    "distance2": 1.0,
    "taper": 0.0,
    "twist": 0.0,
    "orientation": "perpendicular",
    "scaling": "scale",
    "rail_extent": "perpendicular",
    "chain": True,
    "bodies": None,  # Objects To Cut: a list, "auto", None (as for Extrude and Revolve)
}

META = "Fission180Sweep"
ROLE = "Fission180Role"
FP_TYPE = "PartDesign::FeaturePython"
NATIVE = ("PartDesign::AdditivePipe", "PartDesign::SubtractivePipe")
TOL = 1e-7
END_TOL = 1e-4  # mm: a profile this near a path end sits at that end
STATIONS = 9  # sections along a guide rail that does not keep a straight course
SQUARE_STATIONS = 25  # ... that is met square to the path (square_rail)
FINE = 144  # places along the path where square_rail looks for the rail
TRANSITION_RIGHT_CORNER = 1  # sharp path corners are mitred, like Fusion's sweep


class SweepError(ValueError):
    """The sweep cannot be built as asked; the message says why and what to do."""


owner_body = extrude.owner_body
is_sketch = extrude.is_sketch
normalize = extrude.normalize
key = extrude.key


# -- options -------------------------------------------------------------------------------
def options_with_defaults(options):
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in (options or {}).items() if v is not None})
    for name, allowed in (
        ("type", TYPES),
        ("orientation", ORIENTATIONS),
        ("scaling", SCALINGS),
        ("rail_extent", RAIL_EXTENTS),
        ("operation", OPERATIONS),
    ):
        if merged[name] not in allowed:
            raise SweepError("unknown %s %r" % (name, merged[name]))  # no-tr
    for name in ("distance", "distance2", "taper", "twist"):
        merged[name] = float(merged[name])
    merged["chain"] = bool(merged["chain"])
    merged["expressions"] = {
        k: str(v).strip()
        for k, v in dict(merged.get("expressions") or {}).items()
        if k in FORMULAS and v and str(v).strip()
    }
    return merged


# -- formulas ------------------------------------------------------------------------------------
# field -> (property of Fission 180's sweep, the field's unit for extrude.evaluate, its name)
FORMULAS = {
    "distance": ("Distance", "", tr("Distance")),
    "distance2": ("Distance2", "", tr("Distance Two")),
    "taper": ("TaperAngle", "deg", tr("Taper Angle")),
    "twist": ("TwistAngle", "deg", tr("Twist Angle")),
}


def _formula_used(key, options):
    """Taper and Twist apply to a single-path sweep only, Twist not with Parallel (their
    fields are hidden or greyed then): a formula left in them is not used."""
    if key in ("taper", "twist") and options["type"] != "single":
        return False
    return not (key == "twist" and options["orientation"] == "parallel")


def evaluate_formulas(doc, options):
    """options with each value typed as a formula worked out now (the preview and the
    checks use it; the formula itself goes on the sweep as an expression)."""
    typed = options.get("expressions") or {}
    if not typed:
        return options
    options = dict(options)
    typed = {k: v for k, v in typed.items() if _formula_used(k, options)}
    options["expressions"] = typed
    for key, text in typed.items():
        prop, unit, words = FORMULAS[key]
        try:
            options[key] = extrude.evaluate(doc, text, unit)
        except extrude.ExtrudeError as exc:
            raise SweepError(tfmt("{name}: {error}", name=words, error=str(exc)))
    return options


def _apply_expressions(feature, options):
    """Formulas typed in the dialog become expressions on Fission 180's sweep; a value typed
    as a plain number (or dragged) removes the formula again."""
    from . import preview

    typed = options.get("expressions") or {}
    for key, (prop, _unit, _words) in FORMULAS.items():
        preview.set_formula(feature, prop, typed.get(key, ""))


def formulas_of(feature):
    """{"distance": formula, ...} driving an existing sweep (bare parameter names)."""
    from . import preview

    found = {}
    for key, (prop, _unit, _words) in FORMULAS.items():
        text = preview.formula_of(feature, prop)
        if text:
            found[key] = text
    return found


def check_options(options):
    for name, words in (("distance", tr("Distance")), ("distance2", tr("Distance Two"))):
        value = options[name]
        if value < -1e-9 or value > 1.0 + 1e-9:
            raise SweepError(tr("{name} goes from 0 to 1 (the whole path).", name=words))
    if abs(options["taper"]) >= 89.0:
        raise SweepError(tr("The taper angle must be between -89 and 89 degrees."))
    if abs(options["twist"]) > 3600.0 + 1e-9:
        raise SweepError(tr("The twist angle can be at most 10 turns (3600 degrees)."))


def single(options):
    return options["type"] == "single"


# -- profiles ---------------------------------------------------------------------------------
def check_profiles(profiles):
    profiles = extrude.settle_whole(normalize(profiles))
    if not profiles:
        raise SweepError(tr("Select a profile: click inside a sketch area or on a flat face."))
    for obj, sub in profiles:
        faces = extrude.local_faces(obj, sub)
        if not faces:
            from .sketch_open_ends import no_area

            raise SweepError(no_area(obj, "sweep"))
        for face in faces:
            if face.Surface.TypeId != "Part::GeomPlane":
                raise SweepError(tr("Only flat faces can be swept. Pick a flat face or a sketch."))
    return profiles


def profile_faces(profiles):
    return extrude.global_faces(profiles)


def _profile_normal(face):
    return extrude.face_normal(face)


# -- the path ---------------------------------------------------------------------------------
def make_path(refs, start_near=None):
    if not curves.normalize(refs):
        raise SweepError(tr("Select a path: click a sketch line or an edge of the part."))
    try:
        return curves.Path(curves.refs_edges(refs), start_near=start_near)
    except curves.CurveError as exc:
        raise SweepError(str(exc))


def station(path, faces):
    """Length along the path where the profile sits: where the path crosses the profile's
    plane (the crossing nearest the profile), else the path point nearest the profile."""
    import Part

    face = faces[0]
    center = extrude.interior_point(face)
    normal = _profile_normal(face)
    reach = path.wire().BoundBox.DiagonalLength + face.BoundBox.DiagonalLength + 10.0
    reach += (path.start - center).Length
    best = None
    try:
        plane = Part.Plane(center, normal).toShape(-reach, reach, -reach, reach)
        hits = path.wire().section(plane).Vertexes
        for vertex in hits:
            d = (vertex.Point - center).Length
            if best is None or d < best[0]:
                best = (d, vertex.Point)
    except Exception:
        best = None
    point = best[1] if best is not None else None
    if point is None:
        try:
            point = path.wire().distToShape(Part.Vertex(center))[1][0][0]
        except Exception:
            point = path.start
    return path.length_at(point), point


class Plan:
    """Where and how far the sweep goes along the path (the dialog shows Distance Two only
    when there is a side two, and puts its handles at the ends)."""

    def __init__(self, path, s_p, options):
        self.path = path
        self.s_p = s_p
        self.length = path.length
        self.closed = path.closed
        self.at_start = s_p <= END_TOL
        self.at_end = (path.length - s_p) <= END_TOL
        self.two_sides = not self.closed and not self.at_start and not self.at_end
        d1, d2 = options["distance"], options["distance2"]
        if self.closed:
            self.side1 = d1 * path.length
            self.side2 = 0.0
        elif self.at_end:
            self.side1 = d1 * path.length  # from the end back towards the start
            self.side2 = 0.0
        elif self.at_start:
            self.side1 = d1 * path.length
            self.side2 = 0.0
        else:
            self.side1 = d1 * (path.length - s_p)
            self.side2 = d2 * s_p if single(options) else s_p
        if self.side1 + self.side2 < 1e-6:
            raise SweepError(tr("The distance is 0: nothing would be swept. Make it bigger."))

    def forward(self):
        """The path running from the profile along side one."""
        if self.closed:
            return self.path.restarted(self.s_p)
        if self.at_end:
            return self.path.reversed()
        return self.path

    def start(self):
        """Length (on forward()) where the profile sits."""
        if self.closed or self.at_end:
            return 0.0
        return self.s_p

    def side_paths(self):
        """[(path starting at the profile, sign)] one per side that has length."""
        fwd = self.forward()
        start = self.start()
        sides = []
        if self.side1 > 1e-6:
            sides.append((fwd.sub(start, start + self.side1), 1.0))
        if self.side2 > 1e-6:
            sides.append((fwd.sub(start, start - self.side2), -1.0))
        return sides

    def whole(self):
        """(path covering both sides, lengths before / after the profile on it)."""
        fwd = self.forward()
        start = self.start()
        return fwd.sub(start - self.side2, start + self.side1)

    def end_points(self):
        """{"distance": end of side one, "distance2": end of side two} (global points)."""
        fwd = self.forward()
        start = self.start()
        found = {"distance": fwd.point_at(start + self.side1)}
        if self.two_sides:
            found["distance2"] = fwd.point_at(start - self.side2)
        return found


def _check_crossing(path, s_p, faces):
    """A path that runs along the profile's own plane sweeps nothing (a flat sliver)."""
    try:
        tangent = path.tangent_at(s_p)
        normal = _profile_normal(faces[0])
        along = abs(tangent.dot(normal)) / max(tangent.Length * normal.Length, 1e-12)
    except Exception:
        return
    if along < 1e-3:
        raise SweepError(
            tr("The path lies in the profile's plane, so nothing would be swept. Draw the path "
            "in a sketch on another plane, so that it runs through the profile.")
        )


def plan(profiles, path_refs, options, rail_refs=()):
    """Where the sweep goes (Plan): with a guide rail, on the part of the path it uses (its
    handles sit where the sweep ends)."""
    options = options_with_defaults(options)
    layout = _layout(profiles, path_refs, options)[0]
    if options["type"] == "rail" and curves.normalize(rail_refs or ()):
        try:
            return _with_rail(layout, _rail_path(rail_refs, layout.path), options)[0]
        except (SweepError, curves.CurveError):
            pass  # (the rail does not fit the path: the sweep itself says why)
    return layout


def _rail_path(rail_refs, path):
    if not curves.normalize(rail_refs):
        raise SweepError(tr("Select a guide rail: click a sketch line or an edge of the part."))
    try:
        rail = curves.Path(curves.refs_edges(rail_refs), start_near=path.start)
    except curves.CurveError as exc:
        raise SweepError(tr("Guide rail: {error}", error=str(exc)))
    if rail.closed != path.closed:
        raise SweepError(tr("The guide rail must be open or closed like the path."))
    return rail


def _with_rail(layout, rail, options):
    """(the Plan on the part of the path a guide rail leaves it, the rail beside it, whether
    the profile meets the rail in its own plane). Fusion's Extent: Perpendicular to Path stops
    square to the path where the shorter of the two ends (a rail 1.5 times as high as the path
    leaned the end of the part over: 46 mm high for 30); Full Extents runs both to their ends,
    the rail spread over the path when it ends at another height."""
    path = layout.path
    if path.closed:
        return layout, rail, False
    if options["rail_extent"] == "full":
        return layout, rail, level_ends(path, rail, layout.at_end)
    from . import surface_geom

    at = path.point_at(layout.s_p)
    path, rail = surface_geom.rail_extent(path, rail, {}, at_end=layout.at_end)
    return Plan(path, path.length_at(at), options), rail, True


def level_ends(path, rail, at_end=False):
    """True when `rail` ends in the plane square to `path` at the path's end. at_end: the
    sweep runs back from there, so its other end counts."""
    end, last = (rail.start, path.start) if at_end else (rail.end, path.end)
    along = path.tangent_at(0.0 if at_end else path.length)
    return abs((end - last).dot(along)) < 1e-3 * max(1.0, path.length)


def _layout(profiles, path_refs, options):
    """(Plan, the profile's faces)."""
    faces = profile_faces(check_profiles(profiles))
    path = make_path(path_refs)
    s_p, _point = station(path, faces)
    _check_crossing(path, s_p, faces)
    return Plan(path, s_p, options), faces


def check_path(profiles, path_refs, options):
    """Raise SweepError when the path bends too tightly for the profile (check_bends)."""
    if not single(options):
        return  # (a guide turns the profile its own way: check_sound)
    faces = profile_faces(profiles)
    path = make_path(path_refs)
    s_p, _point = station(path, faces)
    layout = Plan(path, s_p, options)
    sides = layout.side_paths()
    total = sum(spine.length for spine, _sign in sides)
    for spine, _sign in sides:
        check_bends(faces, spine, options, options["twist"] * spine.length / total)


# -- sweeping ---------------------------------------------------------------------------------
def _solid(shape):
    """The solid of a MakePipeShell result, outward facing."""
    import Part

    solids = list(shape.Solids) if shape.ShapeType != "Solid" else [shape]
    if not solids:
        try:
            # makeShell / makeSolid: FreeCAD 1.1's Part.Solid() constructor lets its error
            # pass every except clause.
            solids = [Part.makeSolid(Part.makeShell(shape.Faces))]
        except Exception:
            raise SweepError(tr("The sweep does not close into a solid. Check the profile."))
    solid = solids[0]
    if solid.Volume < 0:
        solid = solid.copy()
        solid.reverse()
    return solid


def _pipe(spine, sections, orientation, aux=None):
    """OpenCASCADE's sweep of `sections` (wires of one closed profile curve, at their own
    places along the spine) along the spine wire. A round section (one closed edge) past a
    sharp corner with a curve on one side comes out broken (a piece missing, not valid): cut
    into arcs it comes out right, not always with the same cuts, so they are tried in turn."""
    whole = _pipe_once(spine, sections, orientation, aux)
    if not curves.curved_corner(spine.Edges) or not any(is_round(w) for w in sections):
        return whole
    if whole.isValid():
        return whole
    for count, turn in ROUND_CUTS:
        try:
            solid = _pipe_once(
                spine, [cut_round(w, count, turn) for w in sections], orientation, aux
            )
            if solid.isValid():
                return solid
        except Exception:
            continue
    return whole  # (_sweep_side refuses it)


ROUND_CUTS = ((2, 0.0), (4, 0.125), (2, 0.25), (4, 0.0), (2, 0.125), (3, 0.0))
CORNER = (
    tr("The profile cannot be carried round a sharp corner of this path. Round that corner in the "
    "sketch (Fillet), or pick the curves up to the corner only (Chain Selection off).")
)


SHRUNK = (
    tr("The taper angle shrinks the profile to nothing before the end of the path. "
    "Use a smaller angle or a shorter distance.")
)


TOUCHES = (
    tr("The guide rail meets the path, where the profile would shrink to nothing. "
    "Shorten the distance or use Profile Scaling None.")
)


def is_round(wire):
    """True for a circle, an ellipse, a closed spline: an outline of one edge."""
    return len(wire.Edges) == 1 and wire.isClosed()


def cut_round(wire, count, turn=0.0):
    """An outline of one closed edge as `count` pieces, the first cut `turn` (a share of the
    whole round) past the edge's own start."""
    import Part

    if not is_round(wire):
        return wire
    edge = wire.Edges[0]
    a, b = edge.FirstParameter, edge.LastParameter
    if edge.Curve.TypeId not in ("Part::GeomCircle", "Part::GeomEllipse"):
        turn = 0.0  # (a spline's piece cannot run past its start)
    at = [a + (b - a) * (turn + k / count) for k in range(count + 1)]
    return Part.Wire([edge.Curve.toShape(u, v) for u, v in zip(at, at[1:])])


def as_splines(wire):
    """The wire with each of its curves as a spline, in the same place."""
    import Part

    return Part.Wire(
        [e.Curve.toBSpline(e.FirstParameter, e.LastParameter).toShape() for e in wire.Edges]
    )


def _pipe_once(spine, sections, orientation, aux=None):
    """One try, and with a guide rail a second one with path and rail as splines: OpenCASCADE
    loses its place on a straight path at some lengths ("Approx_CurvlinFunc::GetUParameter":
    a rail of 20 mm at 75, 90 and 95 % was refused, 80 % was not, 2026-12-22)."""
    try:
        return _pipe_try(spine, sections, orientation, aux)
    except SweepError:
        if aux is None:
            raise
        try:
            return _pipe_try(as_splines(spine), sections, orientation, as_splines(aux))
        except Exception:
            pass
        raise  # (the first reason)


def _pipe_try(spine, sections, orientation, aux=None):
    import Part

    try:
        mk = Part.BRepOffsetAPI.MakePipeShell(spine)
        mk.setTolerance(1e-6, 1e-4, 1e-2)
        mk.setTransitionMode(TRANSITION_RIGHT_CORNER)
        if aux is not None:
            mk.setAuxiliarySpine(aux, True, 0)
        elif orientation == "parallel":
            mk.setTrihedronMode(App.Vector(0, 0, 0), App.Vector(0, 0, 1))
        else:
            mk.setFrenetMode(False)
        for section in sections:
            mk.add(section, False, False)
        if not mk.isReady():
            raise SweepError(tr("The sweep cannot be set up with this profile and path."))
        mk.build()
        if not mk.makeSolid():
            raise SweepError(tr("The sweep does not close into a solid. Check the profile."))
        return _solid(mk.shape())
    except SweepError:
        raise
    except Exception as exc:
        raise SweepError(
            tr("The profile cannot follow this path ({error}). A path that turns sharper than the "
            "profile is wide often causes this.", error=str(exc) or type(exc).__name__)
        )


def _transported(spine, wire, orientation, aux, count):
    """The profile wire carried along the spine: `count` sections at even lengths."""
    import Part

    try:
        mk = Part.BRepOffsetAPI.MakePipeShell(spine)
        mk.setTolerance(1e-6, 1e-4, 1e-2)
        mk.setTransitionMode(TRANSITION_RIGHT_CORNER)
        if aux is not None:
            mk.setAuxiliarySpine(aux, True, 0)
        elif orientation == "parallel":
            mk.setTrihedronMode(App.Vector(0, 0, 0), App.Vector(0, 0, 1))
        else:
            mk.setFrenetMode(False)
        mk.add(wire, False, False)
        return list(mk.simulate(count))
    except Exception as exc:
        raise SweepError(tr("The profile cannot follow this path ({error}).", error=str(exc)))


def _wires_of(face):
    outer = face.OuterWire
    inner = [w for w in face.Wires if not w.isSame(outer)]
    return outer, inner


def _stretch(wire, center, direction, factor):
    """`wire` stretched by `factor` along `direction` (unit) about `center`."""
    u = App.Vector(direction)
    m = App.Matrix()
    for i in range(3):
        for j in range(3):
            _set(m, i, j, (1.0 if i == j else 0.0) + (factor - 1.0) * u[i] * u[j])
    shift = center - m.multVec(center)
    m.A14, m.A24, m.A34 = shift.x, shift.y, shift.z
    return wire.transformGeometry(m)


def _set(matrix, i, j, value):
    setattr(matrix, "A%d%d" % (i + 1, j + 1), value)


def _scaled(wire, center, factor):
    w = wire.copy()
    w.scale(factor, center)
    return w


def _inradius(face, point):
    """Distance from the path point to the profile's outline (what a taper tilts)."""
    import Part

    try:
        r = face.OuterWire.distToShape(Part.Vertex(point))[0]
    except Exception:
        r = 0.0
    if r < 1e-6:
        r = math.sqrt(max(face.Area, 1e-12) / math.pi)
    return r


def _face_sweep(face, spine, orientation, aux=None, sections_for=None):
    """Solid swept by one profile face (holes stay holes). sections_for(wire) gives the
    sections of one closed curve of the face (default: just that curve)."""
    outer, inner = _wires_of(face)
    pick = sections_for or (lambda w: [w])
    solid = _pipe(spine, pick(outer), orientation, aux)
    for wire in inner:
        hole = _pipe(spine, pick(wire), orientation, aux)
        solid = solid.cut(hole)
    return solid


def _twist_aux(spine, turn, faces):
    radius = max(1.0, max(f.BoundBox.DiagonalLength for f in faces))
    return curves.twist_guide(spine, turn, radius)


def _taper_sections(spine, orientation, aux, factor_end, start_point):
    end_point = spine.end

    def sections(wire):
        end = _transported(spine.wire(), wire, orientation, aux, 2)[-1]
        return [wire, _scaled(end, end_point, factor_end)]

    return sections


def _corner(before, after):
    """True where a path turns sharply from the unit direction `before` to `after`."""
    return before.dot(after) < math.cos(math.radians(0.5))


def _mitre(point, before, after):
    """A function that moves a point along `before` onto the plane halfway between the two
    directions at a path's corner `point`: where the two legs' walls meet."""
    n = before + after
    along = n.dot(before)
    if along < 1e-3:
        raise SweepError(tr("The path turns straight back on itself. Draw a wider turn."))
    return lambda q: q - before * (n.dot(q - point) / along)


CURVE_SAMPLES = 24  # places along a curved piece of the path where its bend is looked at


def _outline(face):
    """Points of the face's outline: every corner, and its curves closely."""
    points = []
    for edge in face.OuterWire.Edges:
        points += edge.discretize(2 if curves.is_line(edge) else 145)
    return points


def check_bends(faces, spine, options, turn):
    """Raise SweepError when the sweep would run through itself: a bend or a corner tighter
    than the profile is wide there (its inner side would run backwards), also a line between
    corners that is too short for the profile. OpenCASCADE builds it, broken or folded. (The
    inner side may stand still in a bend's middle.) Vectors only."""
    if options["orientation"] == "parallel":
        return  # (_check_corners)
    factor_end = 1.0
    if abs(options["taper"]) > 1e-9:
        tan = math.tan(math.radians(options["taper"]))
        factor_end += spine.length * tan / _inradius(faces[0], spine.start)
    stops = []  # (point, direction before, direction after, length from the start, edge)
    for i, edge in enumerate(spine.edges):
        first, last = edge.FirstParameter, edge.LastParameter
        count = 1 if curves.is_line(edge) else CURVE_SAMPLES
        for k in range(count + 1):
            u = first + (last - first) * k / float(count)
            way = App.Vector(edge.tangentAt(u)).normalize()
            at = spine.starts[i] + spine.lengths[i] * k / float(count)
            if k == 0 and stops:
                stops[-1] = (stops[-1][0], stops[-1][1], way, at, i)
            else:
                stops.append((edge.valueAt(u), way, way, at, i))
    start = stops[0][0]
    outline = [p - start for f in faces for p in _outline(f)]
    size = max(p.Length for p in outline) * max(1.0, factor_end)
    rotation = App.Rotation()
    before = None
    for k, (center, came, goes, at, _edge) in enumerate(stops):
        line = k > 0 and curves.is_line(spine.edges[stops[k - 1][4]])
        if k:
            rotation = App.Rotation(stops[k - 1][2], came).multiply(rotation)
        factor = 1.0 + (factor_end - 1.0) * at / spine.length
        spin = App.Rotation(came, turn * at / spine.length) if abs(turn) > 1e-9 else None
        square = []  # the outline there, square to the path
        for p in outline:
            q = rotation.multVec(p * factor)
            square.append(spin.multVec(q) if spin is not None else q)
        # (cut at a corner, and square to the way on: a curve's first steps are shorter than the
        # cut is deep, so a curve is looked at between square outlines)
        cut = leaving = square
        if _corner(came, goes) and 0 < k < len(stops) - 1:
            cut = [_mitre(App.Vector(), came, goes)(q) for q in square]
            bend = App.Rotation(came, goes)
            leaving = [bend.multVec(q) for q in square]
            rotation = bend.multiply(rotation)
        if before is not None:
            way = center - stops[k - 1][0]
            if way.Length > 1e-9:
                step = way.Length
                way.normalize()
                pairs = zip(before[0], cut) if line else zip(before[1], square)
                if min((b - a).dot(way) for a, b in pairs) + step < -1e-6 * (1.0 + size):
                    raise SweepError(
                        tr("The path bends tighter than the profile is wide, so the sweep would run "
                        "through itself. Make the bend wider or the profile smaller.")
                    )
        before = (cut, leaving)


def check_sound(tool):
    """Raise SweepError when the swept solid is broken (it was taken, and the steps after it
    then failed or gave wrong volumes)."""
    if tool.isNull() or not tool.isValid():
        raise SweepError(
            tr("The sweep runs into itself or does not close. Round the path's corners (Fillet in "
            "its sketch), or make the profile smaller.")
        )


def square_rail(spine, rail):
    """Where the planes square to `spine` (a curves.Path) meet `rail`: the lengths along the
    rail at FINE + 1 even lengths of the spine. None when the rail does not pass through all
    of them on its way (it is shorter, or turns back), or the pair is closed or straight.

    A profile led square to the path reaches the rail in its own plane. Taken at the same
    share of the two lengths instead (until 2026-12-22), a vase swept up a straight path with
    an arc for its rail was up to 5 mm too wide: the rail is longer than the path."""
    if spine.closed or rail.closed or _straight_pair(spine, rail):
        return None
    if curves.sharp_corner(spine.edges):
        return None
    slack = 1e-4 * max(1.0, spine.length)
    step = rail.length / 400.0
    r = 0.0
    found = []
    for k in range(FINE + 1):
        s = spine.length * k / float(FINE)
        point, tangent = spine.point_at(s), spine.tangent_at(s)

        def ahead(at):
            return (rail.point_at(at) - point).dot(tangent)

        here = ahead(r)
        if here > slack:
            return None  # the rail starts ahead of the profile, or turns back
        low = r
        while here < 0:
            if r >= rail.length:
                break
            low, r = r, min(rail.length, r + step)
            here = ahead(r)
        if here < -slack:
            return None  # it ends before the path does
        if here > 0:
            high = r
            for _i in range(40):
                middle = 0.5 * (low + high)
                if ahead(middle) < 0:
                    low = middle
                else:
                    high = middle
            r = high
        found.append(r)
    return found


def square_guide(spine, rail, square):
    """The curve that turns the profile the way the rail lies (square_rail) for OpenCASCADE's
    sweep, which reads it at the same share of its length as the spine: it runs a hair beside
    the spine, on the rail's side, so that the two shares are the same place."""
    import Part

    beside = max(0.1, 0.01 * spine.length)
    points = []
    for k in range(0, FINE + 1, 4):
        s = spine.length * k / float(FINE)
        point, tangent = spine.point_at(s), spine.tangent_at(s)
        away = rail.point_at(square[k]) - point
        away = away - tangent * away.dot(tangent)
        if away.Length < 1e-6:
            raise SweepError(TOUCHES)
        points.append(point + away.normalize() * beside)
    line = Part.makeLine(points[0], points[-1])
    if all(line.distToShape(Part.Vertex(p))[0] < 1e-7 for p in points[1:-1]):
        return Part.Wire([line])
    curve = Part.BSplineCurve()
    curve.interpolate(points)
    return Part.Wire([curve.toShape()])


def _spread(square, count):
    """`count` of the places of square_rail (indices), closer together where the rail runs
    away from the path fast: even in the two curves' lengths together."""
    whole = max(square[-1] - square[0], 1e-9)
    last = len(square) - 1
    share = [0.5 * (k / float(last) + (r - square[0]) / whole) for k, r in enumerate(square)]
    picked = []
    k = 0
    for i in range(count):
        want = i / float(count - 1)
        while k < last and abs(share[k + 1] - want) <= abs(share[k] - want):
            k += 1
        if not picked or picked[-1] != k:
            picked.append(k)
    if picked[-1] != last:
        picked[-1] = last
    return picked


def _rail_sections(spine, rail, orientation, mode, count, square=None):
    """Sections for Path + Guide Rail with Scale / Stretch: the profile carried along,
    resized at each station so it keeps reaching the rail. square: where the rail is met
    square to the path (square_rail); without it, at the same share of its length."""
    p0 = spine.start
    q0 = rail.start
    t0 = spine.tangent_at(0.0)
    d0 = (q0 - p0) - t0 * (q0 - p0).dot(t0)
    if d0.Length < 1e-6:
        raise SweepError(
            tr("The guide rail touches the path at the profile, so the profile cannot be scaled "
            "to it. Use Profile Scaling None, or move the rail.")
        )
    factors = []
    if square is None:
        places = [k / float(count - 1) for k in range(count)]
        along = [rail.length * share for share in places]
    else:
        picked = _spread(square, SQUARE_STATIONS)
        places = [k / float(FINE) for k in picked]
        along = [square[k] for k in picked]
    for share, reach in zip(places, along):
        s = spine.length * share
        p = spine.point_at(s)
        q = rail.point_at(reach)
        t = spine.tangent_at(s)
        d = (q - p) - t * (q - p).dot(t)
        if d.Length < 1e-6:
            raise SweepError(TOUCHES)
        factor = d.Length / d0.Length
        direction = App.Vector(d)
        direction.normalize()
        factors.append((p, direction, factor))

    def sections(wire):
        if square is None:
            carried = _transported(spine.wire(), wire, orientation, rail.wire(), count)
        else:
            guide = square_guide(spine, rail, square)
            every = _transported(spine.wire(), wire, orientation, guide, FINE + 1)
            carried = [every[k] for k in picked]
        found = [wire]
        for (p, direction, factor), section in list(zip(factors, carried))[1:]:
            if mode == "scale":
                found.append(_scaled(section, p, factor))
            else:
                found.append(_stretch(section, p, direction, factor))
        return found

    return sections


def _turned_by(spine, guide):
    """True when `guide` (a curves.Path beside `spine`, at the same share of its length) turns
    the profile about the path on the way. A rail in the path's own plane, for one, does not:
    round a sharp corner it only looks so, as its length to the corner differs."""
    legs = curves.legs(spine.edges)
    others = curves.legs(guide.edges)
    paired = len(legs) == len(others)
    first = None
    old = None
    normal = None
    done = 0.0
    done2 = 0.0
    for i, leg in enumerate(legs):
        length = sum(e.Length for e in leg)
        length2 = sum(e.Length for e in others[i]) if paired else 0.0
        for k in range(1, 8):
            s = done + length * k / 8.0
            t = spine.tangent_at(s)
            if old is None:
                normal = curves.any_normal(t)
            else:
                axis = old.cross(t)
                if axis.Length > 1e-12:
                    angle = math.atan2(axis.Length, old.dot(t))
                    normal = _turned(normal, axis.normalize(), angle)
            old = t
            at = done2 + length2 * k / 8.0 if paired else guide.length * s / spine.length
            d = guide.point_at(at) - spine.point_at(s)
            d = d - t * d.dot(t)
            if d.Length < 1e-3:
                continue
            d.normalize()
            way = (d.dot(normal), d.dot(t.cross(normal)))
            if first is None:
                first = way
            elif abs(first[0] * way[1] - first[1] * way[0]) > 2e-3:
                return True
        done += length
        done2 += length2
    return False


def _check_corners(faces, spine, options, turn, guide):
    """Raise SweepError for what cannot be carried round a sharp corner of the path: the kernel
    builds it, but bent out of shape or with a leg of the path missing."""
    if options["orientation"] == "parallel":
        normal = faces[0].normalAt(0, 0)
        for edge in spine.edges:
            a, b = edge.FirstParameter, edge.LastParameter
            if all(abs(edge.tangentAt(a + (b - a) * k / 8.0).dot(normal)) < 1e-6
                   for k in range(9)):  # fmt: skip
                raise SweepError(
                    tr("With Orientation Parallel the profile does not turn, so it cannot follow the "
                    "part of the path that runs in the profile's own plane. Use Orientation "
                    "Perpendicular, or leave that part of the path out.")
                )
    if abs(turn) > 1e-9 or (guide is not None and _turned_by(spine, guide)):
        raise SweepError(
            tr("The profile cannot be turned (by a twist, a guide rail or a guide surface) on a path "
            "with a sharp corner. Round the corner in the sketch (Fillet), or sweep along the "
            "path alone.")
        )


def _straight_pair(path, rail):
    return path.is_straight() and rail.is_straight()


def _turned(v, axis, angle):
    """v turned about the unit axis by angle (radians)."""
    c, s = math.cos(angle), math.sin(angle)
    return v * c + axis.cross(v) * s + axis * (axis.dot(v) * (1.0 - c))


class FoldError(SweepError):
    """The path bends tighter than the profile is wide."""


def check_folds(spine, wires, turn=0.0):
    """Raise FoldError when the profile, carried square to the path, runs backwards through
    itself: the path bends round a centre that lies inside the profile (its radius smaller
    than the profile reaches that way). OpenCASCADE builds that all the same, inside out: a
    5 mm round swept round a 3 mm bend had -740 mm3 and the step said it was made. `spine`:
    the curves.Path from the profile on; `wires`: the profile's curves; `turn`: the twist in
    degrees over the whole path."""
    start = spine.start
    points = [p - start for w in wires for e in w.Edges for p in e.discretize(Number=40)]
    done = 0.0
    old = None
    for edge in spine.wire().OrderedEdges:
        a, b = edge.FirstParameter, edge.LastParameter
        reverse = edge.Orientation == "Reversed"
        line = edge.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment")
        count = 1 if line else 32
        for k in range(count + 1):
            u = b - (b - a) * k / count if reverse else a + (b - a) * k / count
            t = edge.tangentAt(u).normalize() * (-1.0 if reverse else 1.0)
            if old is not None:
                axis = old.cross(t)
                if axis.Length > 1e-12:
                    angle = math.atan2(axis.Length, old.dot(t))
                    axis.normalize()
                    points = [_turned(p, axis, angle) for p in points]
            old = t
            if line:
                continue
            try:
                bend = edge.curvatureAt(u)
                if bend < 1e-9:
                    continue
                inward = (edge.centerOfCurvatureAt(u) - edge.valueAt(u)).normalize()
            except Exception:
                continue
            here = points
            if abs(turn) > 1e-9:
                share = (done + edge.Length * k / count) / max(spine.length, 1e-9)
                here = [_turned(p, t, math.radians(turn) * share) for p in points]
            reach = max(p.dot(inward) for p in here)
            if reach * bend > 1.0 + 1e-3:
                sizes = {"radius": "%.2f" % (1.0 / bend), "reach": "%.2f" % reach}
                error = FoldError(
                    tr("The path bends tighter than the profile is wide: its radius is {radius} mm "
                    "there and the profile reaches {reach} mm to the inside of the bend, so the "
                    "sweep would run through itself. Make the bend rounder or the profile "
                    "smaller.", **sizes)
                )
                error.of_a_step = tr(
                    "The path bends tighter than the profile is wide: its radius is {radius} mm "
                    "there and the profile reaches {reach} mm to the inside of the bend, so the "
                    "sweep now runs through itself. Make the bend rounder or the profile "
                    "smaller.", **sizes
                )
                raise error
        done += edge.Length


def _check_sides(faces, layout, options):
    """check_folds on each side of the profile (a single path, the profile square to it)."""
    if not single(options) or options["orientation"] != "perpendicular":
        return
    wires = [w for f in faces for w in _wires_of(f)[:1]]
    for spine, sign in layout.side_paths():
        share = sign * spine.length / (layout.side1 + layout.side2)
        check_folds(spine, wires, options["twist"] * share)


def folded(feature):
    """Why a sweep that is there runs through itself now, or "": its path or its profile was
    changed in an earlier step, and FreeCAD builds that without a word, inside out (a 5 mm
    round whose bend went from 8 to 3 mm: -740 mm3, 2026-12-21). It keeps being built (older
    designs would lose their part); the timeline shows this in yellow (idle_steps.py)."""
    profiles, path_refs, _rail, options = read(feature)
    if feature.TypeId in NATIVE:
        # what FreeCAD follows now (it keeps the names of the sketch's curves up to date)
        path_refs = curves.normalize(_links([feature.Spine])) or path_refs
    if not single(options):
        return ""
    try:
        layout, faces = _layout(profiles, path_refs, options)
        _check_sides(faces, layout, options)
    except FoldError as exc:
        return exc.of_a_step
    except Exception:
        return ""  # (what else is wrong is the step's own error)
    return ""


def _sweep_side(faces, spine, options, turn, rail=None, surface=None, corners=True, square=None):
    """Solid of one side: `spine` starts at the profile. corners: see tool_shape."""
    if not corners or not curves.sharp_corner(spine.edges):
        return _side_solid(faces, spine, options, turn, rail, surface, square)
    guide = rail
    if surface is not None:
        size = max(1.0, max(f.BoundBox.DiagonalLength for f in faces))
        guide = curves.Path(_surface_aux(spine, surface, size).Edges, start_near=spine.start)
    _check_corners(faces, spine, options, turn, guide)
    # (a guide that turns nothing only sizes the profile: led by it the profile would shrink
    # towards the corner)
    sizes = _corner_sizes(faces, spine, options, rail)
    if sizes is None:
        solid = _side_solid(faces, spine, dict(options, taper=0.0), 0.0)
    elif all(curves.is_line(e) for e in spine.edges) and not spine.closed:
        solid = _fuse([_mitred(face, spine, sizes) for face in faces])
    else:
        raise SweepError(CORNER)  # (a changing size there: the kernel's is out of shape)
    if not solid.isValid():
        raise SweepError(CORNER)
    return solid


def _corner_sizes(faces, spine, options, rail):
    """How a taper or a guide rail sizes the profile at the ends of the path's edges:
    [(factor, the direction it is stretched in or None)]; None when it keeps its size."""
    at = [spine.starts[i] + spine.lengths[i] for i in range(len(spine.edges))]
    if rail is None or options["scaling"] == "none":
        if abs(options["taper"]) < 1e-9 or rail is not None:
            return None
        slope = math.tan(math.radians(options["taper"])) / _inradius(faces[0], spine.start)
        sizes = [(1.0 + s * slope, None) for s in at]
        if min(f for f, _d in sizes) <= 1e-3:
            raise SweepError(SHRUNK)
        return sizes
    paired = len(rail.edges) == len(spine.edges)
    offsets = []
    for i in range(-1, len(at)):
        s = at[i] if i >= 0 else 0.0
        t = spine.tangent_at(0.0) if i < 0 else curves.end_tangent(spine.edges[i])
        r = rail.starts[i] + rail.lengths[i] if paired else rail.length * s / spine.length
        d = rail.point_at(r if i >= 0 else 0.0) - spine.point_at(s)
        offsets.append(d - t * d.dot(t))
    if min(d.Length for d in offsets) < 1e-6:
        raise SweepError(TOUCHES)
    first = offsets[0].Length
    if all(abs(d.Length / first - 1.0) < 1e-4 for d in offsets[1:]):
        return None
    stretched = options["scaling"] == "stretch"
    return [(d.Length / first, App.Vector(d).normalize() if stretched else None)
            for d in offsets[1:]]  # fmt: skip


def _mitred(face, spine, sizes):
    """The profile led along a path of straight lines, mitred at the corners, with the size of
    `sizes` at the end of each line: every line's piece is a loft between its two cuts."""
    import Part

    def solid_of(wire):
        ends = []
        flat = _moved(wire, App.Matrix())  # square to the line it is on, in its first size
        for i, (edge, (factor, direction)) in enumerate(zip(spine.edges, sizes)):
            t = curves.end_tangent(edge)
            corner = edge.valueAt(edge.LastParameter)
            flat_end = _moved(flat, _shift(corner - edge.valueAt(edge.FirstParameter)))
            if direction is None:
                sized = _scaled(flat_end, corner, factor)
            else:
                sized = _stretch(flat_end, corner, direction, factor)
            if i + 1 == len(spine.edges):
                ends.append(sized)
                break
            after = spine.edges[i + 1].tangentAt(spine.edges[i + 1].FirstParameter)
            across = (t + after).normalize()
            cut = App.Matrix()  # along the line onto the plane halfway between the two lines
            for a in range(3):
                for b in range(3):
                    _set(cut, a, b, (1.0 if a == b else 0.0) - t[a] * across[b] / t.dot(across))
            ends.append(_moved(sized, _about(cut, corner)))
            axis = t.cross(after)
            if axis.Length > 1e-12:
                turn = App.Rotation(axis, math.degrees(math.atan2(axis.Length, t.dot(after))))
                flat = _moved(flat_end, _about(turn.toMatrix(), corner))
            else:
                flat = flat_end
        wires = [_moved(wire, App.Matrix())] + ends
        return _fuse([_solid(Part.makeLoft([a, b], True, True)) for a, b in zip(wires, wires[1:])])

    outer, inner = _wires_of(face)
    solid = solid_of(outer)
    for wire in inner:
        solid = solid.cut(solid_of(wire))
    return solid


def _moved(wire, matrix):
    """(as splines, always, so that two cuts of one profile run alike and loft straight)"""
    return wire.transformGeometry(matrix)


def _shift(vector):
    matrix = App.Matrix()
    matrix.move(vector)
    return matrix


def _about(matrix, point):
    """`matrix` (a turn or a squeeze) about `point`."""
    back = _shift(point * -1.0)
    return _shift(point).multiply(matrix).multiply(back)


def _side_solid(faces, spine, options, turn, rail=None, surface=None, square=None):
    orientation = options["orientation"]
    aux = None
    sections_for = None
    if surface is not None:
        size = max(1.0, max(f.BoundBox.DiagonalLength for f in faces))
        aux = _surface_aux(spine, surface, size)
    elif rail is not None:
        aux = rail.wire() if square is None else square_guide(spine, rail, square)
        if options["scaling"] != "none":
            count = 2 if _straight_pair(spine, rail) else STATIONS
            sections_for = _rail_sections(
                spine, rail, orientation, options["scaling"], count, square
            )
    else:
        if abs(turn) > 1e-9 and orientation == "perpendicular":
            aux = _twist_aux(spine, turn, faces)
        if abs(options["taper"]) > 1e-9:
            tan = math.tan(math.radians(options["taper"]))
            radius = _inradius(faces[0], spine.start)
            factor = 1.0 + spine.length * tan / radius
            if factor <= 1e-3:
                raise SweepError(SHRUNK)
            sections_for = _taper_sections(spine, orientation, aux, factor, spine.start)
    solids = [_face_sweep(face, spine.wire(), orientation, aux, sections_for) for face in faces]
    return _fuse(solids)


def _fuse(solids):
    if not solids:
        raise SweepError(tr("The sweep is empty."))
    if len(solids) == 1:
        return solids[0]
    result = solids[0].multiFuse(solids[1:])
    try:
        result = merge_faces.refined(result)
    except Exception:
        pass
    return result


def tool_shape(profiles, path_refs, rail_refs, options, folds=False, corners=True, follow=True):
    """The swept solid (global coordinates), as the preview adds or removes it. folds: True
    builds a sweep that runs through itself too (a step of an older design keeps its shape).
    corners: False builds a taper, twist or guide rail past a sharp corner of the path as before
    2026-12-21, bent out of shape there (the same reason); True mitres it or refuses. follow:
    False leads a guide rail as before 2026-12-22 (rail_beside), for the same reason."""
    options = options_with_defaults(options)
    check_options(options)
    layout, faces = _layout(profiles, path_refs, options)
    path = layout.path
    rail = None
    surface = None
    if options["type"] == "surface":
        surface = guide_faces(rail_refs)
    elif not single(options):
        rail = _rail_path(rail_refs, path)
        if follow:
            layout, rail, follow = _with_rail(layout, rail, options)
            path = layout.path
    turn = options["twist"] if single(options) else 0.0
    if not folds:
        _check_sides(faces, layout, options)
    split = abs(options["taper"]) > 1e-9 and single(options)
    split = split or (rail is not None and options["scaling"] != "none")
    if not layout.two_sides or not split:
        spine = layout.whole() if layout.two_sides else layout.side_paths()[0][0]
        rail_part, square = None, None
        if rail is not None:
            rail_part, square = rail_beside(rail, path, layout, spine, follow=follow)
        return _sweep_side(faces, spine, options, turn, rail_part, surface, corners, square)
    total = layout.side1 + layout.side2
    pieces = []
    for spine, sign in layout.side_paths():
        part_turn = turn * spine.length / total
        rail_part, square = None, None
        if rail is not None:
            rail_part, square = rail_beside(rail, path, layout, spine, sign, follow)
        pieces.append(
            _sweep_side(faces, spine, options, part_turn, rail_part, surface, corners, square)
        )
    return _fuse(pieces)


def guide_faces(refs):
    """The guide surface's faces (global), from (feature, "FaceN") picks."""
    found = []
    for obj, sub in refs or []:
        if obj is None or not str(sub).startswith("Face"):
            continue
        try:
            found.append(curves.to_global(obj.Shape.getElement(sub), obj))
        except Exception:
            raise SweepError(tr("A face of the guide surface is gone. Pick the surface again."))
    if not found:
        raise SweepError(tr("Select a guide surface: click the Guide Surface box, then a face."))
    return found


def _surface_aux(spine, guide, size):
    """Path + Guide Surface: a guide curve `size` off the path along the surface's normal
    (square to the path). OpenCASCADE's auxiliary-spine sweep turns the profile with it, so
    the profile keeps the angle it has to the surface at the start."""
    import Part

    count = max(48, 24 * len(spine.edges))
    points, params = [], []
    for s, x, t in spine.samples(count):
        n = _surface_normal(guide, x)
        n = n - t * n.dot(t)
        if n.Length < 1e-9:
            raise SweepError(
                tr("The path runs square into the guide surface. The path must run along it.")
            )
        n.normalize()
        points.append(x + n * size)
        params.append(s / spine.length)
    curve = Part.BSplineCurve()
    curve.interpolate(Points=points, Parameters=params)
    return Part.Wire(curve.toShape())


def _surface_normal(guide, point):
    """The normal (out of the part) of the guide face nearest `point`."""
    import Part

    best = None
    for face in guide:
        dist, pairs, _info = face.distToShape(Part.Vertex(point))
        if best is None or dist < best[0]:
            best = (dist, face, pairs[0][0])
    _dist, face, near = best
    u, v = face.Surface.parameter(near)
    return face.normalAt(u, v)


def rail_beside(rail, path, layout, spine, sign=1.0, follow=True):
    """(the part of `rail` that runs beside `spine`, square_rail of the two or None): met
    square to the path where the rail passes the whole path; else, and with follow False (a
    step of an older design), at the same share of its length."""
    part = _rail_part(rail, path, layout, spine, sign)
    if not follow or path.closed or rail.closed or _straight_pair(path, rail):
        return part, None
    forward = rail.reversed() if layout.at_end else rail
    places = square_rail(layout.forward(), forward)
    if places is None:
        return part, None
    whole = layout.two_sides and abs(spine.length - (layout.side1 + layout.side2)) < 1e-6
    start = layout.start() - (layout.side2 if whole else 0.0)
    ends = []
    for s in (start, start + (spine.length if whole or sign > 0 else -spine.length)):
        ends.append(_met_at(layout.forward(), forward, places, s))
    met = forward.sub(*ends)
    square = square_rail(spine, met)
    return (part, None) if square is None else (met, square)


def _met_at(path, rail, places, s):
    """The length along `rail` where the plane square to `path` at length s crosses it;
    places: square_rail of the two."""
    s = min(max(s, 0.0), path.length)
    point, tangent = path.point_at(s), path.tangent_at(s)
    share = s / path.length * FINE
    k = min(int(share), FINE - 1)
    low, high = places[k], places[k + 1]
    for _i in range(50):
        middle = 0.5 * (low + high)
        if (rail.point_at(middle) - point).dot(tangent) < 0:
            low = middle
        else:
            high = middle
    return 0.5 * (low + high)


def _rail_part(rail, path, layout, spine, sign=1.0):
    """The part of the rail that runs beside `spine` (same share of its length)."""
    fwd_rail = rail
    if layout.at_end:
        fwd_rail = rail.reversed()
    if layout.closed:
        ratio = layout.s_p / path.length
        fwd_rail = rail.restarted(ratio * rail.length)
    scale = fwd_rail.length / path.length
    start = layout.start() * scale
    if layout.two_sides and abs(spine.length - (layout.side1 + layout.side2)) < 1e-6:
        return fwd_rail.sub(start - layout.side2 * scale, start + layout.side1 * scale)
    if sign > 0:
        return fwd_rail.sub(start, start + spine.length * scale)
    return fwd_rail.sub(start, start - spine.length * scale)


def auto_operation(base_shape, profiles, path_refs, rail_refs, options):
    """Fusion: sweeping into material becomes a cut, out of it a join (a new body when there
    is no solid yet)."""
    if base_shape is None or base_shape.isNull() or not base_shape.Solids:
        return "new_body"
    try:
        tool = tool_shape(profiles, path_refs, rail_refs, options)
        inside, whole = (sum(map(mass_exact.signed, s.Solids)) for s in (base_shape.common(tool), tool))
        outside = whole - inside
        if inside < 1e-9 and base_shape.distToShape(tool)[0] > 1e-6:
            return "new_body"  # Fusion: a sweep that does not touch the part is a new body
    except Exception:
        return "join"
    return "cut" if inside > outside + 1e-6 * max(1.0, whole) else "join"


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
        feature.addProperty("App::PropertyString", META, "Fission180", "Fusion sweep options", 0)
        feature.setEditorMode(META, 2)
    text = json.dumps(meta, sort_keys=True)
    if getattr(feature, META) != text:
        setattr(feature, META, text)


def is_own(obj):
    return (
        obj is not None and getattr(obj, "Fission180Type", "") == "Sweep" and obj.TypeId == FP_TYPE
    )


def is_sweep(obj):
    return obj is not None and (obj.TypeId in NATIVE or is_own(obj))


# -- Fission 180's own sweep feature -------------------------------------------------------------
def _set_enum(obj, prop, items):
    extrude._set_enum(obj, prop, items)


class SweepFeature:
    """Sweep with what FreeCAD's Pipe cannot do: distance, taper, twist, guide rail scaling,
    Intersect, profiles or paths from other bodies. Saved documents store
    "fission180.sweep.SweepFeature": keep the name stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, group="Sweep"):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, group, doc)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        add("App::PropertyLinkSubListGlobal", "Profiles", "The profiles that are swept")
        add("App::PropertyLinkSubListGlobal", "Path", "The curves the profiles follow")
        add("App::PropertyLinkSubListGlobal", "GuideRail", "Path + Guide Rail: the rail")
        if add("App::PropertyEnumeration", "Operation", "Join, cut or intersect"):
            obj.Operation = ["Join", "Cut", "Intersect"]
        if add("App::PropertyEnumeration", "SweepType", "Single path or path + guide rail"):
            obj.SweepType = list(TYPE_NAMES.values())
        elif "Path + Guide Surface" not in obj.getEnumerationsOfProperty("SweepType"):
            kept = obj.SweepType
            obj.SweepType = list(TYPE_NAMES.values())  # a sweep from before guide surfaces
            obj.SweepType = kept
        if add("App::PropertyFloatConstraint", "Distance", "Share of the path (side one)"):
            obj.Distance = (1.0, 0.0, 1.0, 0.05)
        if add("App::PropertyFloatConstraint", "Distance2", "Share of the path (side two)"):
            obj.Distance2 = (1.0, 0.0, 1.0, 0.05)
        add("App::PropertyAngle", "TaperAngle", "Taper angle (+ widens)")
        add("App::PropertyAngle", "TwistAngle", "Turn of the profile along the path")
        if add("App::PropertyEnumeration", "Orientation", "Square to the path or parallel"):
            obj.Orientation = ["Perpendicular", "Parallel"]
        if add("App::PropertyEnumeration", "ProfileScaling", "Guide rail: how the profile grows"):
            obj.ProfileScaling = ["Scale", "Stretch", "None"]
        if add("App::PropertyEnumeration", "RailExtent", "Guide rail: where the sweep ends"):
            obj.RailExtent = list(RAIL_EXTENT_NAMES.values())
        if add("App::PropertyBool", "Refine", "Merge coplanar faces, like Fusion"):
            obj.Refine = True
        # (off in a sweep of an older design until it is edited: tool_shape's `corners`)
        if add("App::PropertyBool", "MitredCorners", "Sharp corners of the path are mitred"):
            obj.setEditorMode("MitredCorners", 2)
        # (the same: tool_shape's `follow`)
        if add("App::PropertyBool", "FollowsRail", "The guide rail is met square to the path"):
            obj.setEditorMode("FollowsRail", 2)
        # no-tr: end
        if "Fission180Type" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)
            obj.Fission180Type = "Sweep"

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)
        opened(obj)

    @stood.step
    def execute(self, obj):
        base = obj.BaseFeature
        has_base = (
            base is not None
            and not base.Shape.isNull()
            and base.Shape.countElement("Solid") > 0  # counted, no list of solids made
        )
        operation = obj.Operation
        if not has_base and operation != "Join":
            if operation == "Cut":
                raise SweepError(tr("Cut needs a solid before it in the timeline."))
            raise SweepError(tr("Intersect needs a solid before it in the timeline."))
        options = fp_options(obj)
        curves.refind(obj, LINKS)  # a picked edge / face of the part FreeCAD lost
        profiles = _links(obj.Profiles)
        path = _links(obj.Path)
        rail = _links(obj.GuideRail)
        corners = bool(getattr(obj, "MitredCorners", False))
        follow = bool(getattr(obj, "FollowsRail", False))
        tool = tool_shape(profiles, path, rail, options, folds=True, corners=corners, follow=follow)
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
        if result.isNull() or not result.Solids or result.Volume < TOL:
            if operation == "Cut":
                raise SweepError(tr("This cut would remove the whole body."))
            if operation == "Intersect":
                raise SweepError(
                    tr("The sweep does not overlap the body, so Intersect would leave nothing.")
                )
            raise SweepError(tr("The sweep has no volume. Check that the path crosses the profile."))
        if operation == "Cut" and abs(result.Volume - base.Shape.Volume) < 1e-9:
            raise SweepError(tr("The cut does not touch the body. Move the profile or the path."))
        set_shape(obj, result.Solids[0] if len(result.Solids) == 1 else result)
        curves.remember(obj, LINKS)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


LINKS = ("Profiles", "Path", "GuideRail")
TYPE_NAMES = {
    "single": tr("Single Path"),
    "rail": tr("Path + Guide Rail"),
    "surface": tr("Path + Guide Surface"),
}


def _links(value):
    found = []
    for linked, subs in value or []:
        if linked is None:
            continue
        for sub in subs or [""]:
            found.append((linked, sub))
    return found


def fp_options(obj):
    return {
        "type": {name: key for key, name in TYPE_NAMES.items()}.get(obj.SweepType, "single"),
        "operation": obj.Operation.lower(),
        "distance": float(obj.Distance),
        "distance2": float(obj.Distance2),
        "taper": obj.TaperAngle.Value,
        "twist": obj.TwistAngle.Value,
        "orientation": obj.Orientation.lower(),
        "scaling": obj.ProfileScaling.lower(),
        "rail_extent": _rail_extent_of(obj),
    }


def _rail_extent_of(obj):
    """(a step of a design from before the choice spread its rail over the path: Full Extents)"""
    name = getattr(obj, "RailExtent", "") if getattr(obj, "FollowsRail", False) else ""
    return {v: k for k, v in RAIL_EXTENT_NAMES.items()}.get(name, "full")


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .sweep_ui import ViewProviderSweep

        ViewProviderSweep(obj.ViewObject)
    except Exception:
        pass


# -- which FreeCAD feature ----------------------------------------------------------------------
def _native_profile(profiles, body):
    """Profile value for FreeCAD's Pipe (a sketch, or (feature, [face])), or None when its
    Pipe cannot take these profiles as they are."""
    objs = {obj.Name for obj, _ in profiles}
    if len(objs) != 1:
        return None
    obj = profiles[0][0]
    if owner_body(obj) is not body or obj is body:
        return None
    if is_sketch(obj):
        if extrude.split_profiles([(obj, "")]):
            return None  # loops that cross or share a side: FreeCAD takes a wrong area
        if extrude.has_open_line(obj):
            return None  # (FreeCAD's Pipe takes the whole sketch and fails on the open line)
        try:
            whole = {k for k in (extrude.key(p) for p in extrude.expand_whole([(obj, "")]))}
            picked = {extrude.key(p) for p in extrude.expand_whole(profiles)}
        except Exception:
            return None
        return obj if whole == picked and whole else None
    # A face of the part: Fission 180's sweep, which finds the face again when FreeCAD loses its
    # name after an earlier step is edited (FreeCAD's Pipe then just fails).
    return None


def _native_curves(refs, body):
    refs = curves.normalize(refs)
    if not refs or len({obj.Name for obj, _ in refs}) != 1:
        return None
    obj = refs[0][0]
    if owner_body(obj) is not body or obj is body:
        return None
    if not is_sketch(obj):
        return None  # edges of the part: Fission 180's sweep (it finds a lost edge again)
    return (obj, [sub for _, sub in refs])


def _round_past_a_corner(profiles, path_refs):
    try:
        if not curves.curved_corner(curves.refs_edges(path_refs)):
            return False
        return any(is_round(w) for face in profile_faces(profiles) for w in face.Wires)
    except Exception:
        return False


def native_type(profiles, path_refs, options, body, two_sides):
    """FreeCAD's own Pipe type when it builds exactly this sweep, else None."""
    if body is None or not single(options):
        return None
    if options["operation"] not in ("join", "cut", "new_body", "new_component"):
        return None
    if abs(options["taper"]) > 1e-9 or abs(options["twist"]) > 1e-9:
        return None
    if options.get("expressions"):
        return None  # a value that follows a parameter needs Fission 180's sweep's property
    if abs(options["distance"] - 1.0) > 1e-9:
        return None
    if two_sides and abs(options["distance2"] - 1.0) > 1e-9:
        return None
    if _native_profile(profiles, body) is None or _native_curves(path_refs, body) is None:
        return None
    if _round_past_a_corner(profiles, path_refs):
        return None  # (FreeCAD's Pipe builds a broken solid without a word)
    return "PartDesign::SubtractivePipe" if options["operation"] == "cut" else NATIVE[0]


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
    body = owner_body(profiles[0][0])
    if body is None:
        raise SweepError(tr("The profile must belong to a body. Use Create Sketch first."))
    return body


def apart(base, tool):
    """True when the tool solid does not even touch the part (both global): no shared
    volume and a gap between them. Errors count as touching (the Join stays a Join)."""
    try:
        if base.common(tool).Volume > 1e-9:
            return False
        return base.distToShape(tool)[0] > 1e-6
    except Exception:
        return False


def base_global(body, feature=None):
    """The solid `body` has where `feature` goes (before it, or at the end), in global
    coordinates; None when the body has no solid there yet."""
    if body is None:
        return None
    before = feature if feature is not None and owner_body(feature) is body else None
    tip = before.BaseFeature if before is not None else body.Tip
    if tip is None or tip.Shape.isNull() or not tip.Shape.Solids:
        return None
    shape = tip.Shape.copy()
    shape.Placement = stood.place_of(body).multiply(shape.Placement)
    return shape


def _target(feature, profiles, options, participants=None):
    """(target body or None for 'make a new one', source body)."""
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


def _two_sides(profiles, path_refs, options):
    try:
        return plan(profiles, path_refs, options).two_sides
    except Exception:
        return False


@stood.asked_for("feature")
def build(profiles, path_refs, rail_refs, options, name="Sweep", feature=None, hide=True):
    """Create the sweep, or rebuild `feature` with new picks/options. Returns the feature (a
    different object when its kind had to change). hide=False keeps the sketches visible
    (the dialog hides them on OK, like Fusion)."""
    profiles = check_profiles(profiles)
    options = options_with_defaults(options)
    options = evaluate_formulas(profiles[0][0].Document, options)
    check_options(options)
    path_refs = curves.normalize(path_refs)
    rail_refs = curves.normalize(rail_refs) if not single(options) else []
    from .extrude_bodies import (
        _show_only_tip,
        ends_body,
        merge_tip,
        nothing_touched,
        participants_of,
        sync_followers,
    )

    # Fails early with the reason (no path, path in pieces, ...): nothing is built then.
    tool = tool_shape(profiles, path_refs, rail_refs, options)
    check_path(profiles, path_refs, options)
    check_sound(tool)
    participants = participants_of(feature, profiles[0][0].Document, options, lambda: tool)
    if participants is not None and not participants:
        if options["operation"] != "join":
            raise SweepError(nothing_touched(options, "sweep"))
        options = dict(options, operation="new_body")  # a Join touching nothing
        participants = None
    elif participants is None and options["operation"] == "join":
        # Fusion: a Join that does not touch the part makes a new body (never a lump).
        base = base_global(_source_body(profiles), feature)
        if base is not None and apart(base, tool):
            options = dict(options, operation="new_body")
    target, src = _target(feature, profiles, options, participants)
    two = _two_sides(profiles, path_refs, options)
    native = native_type(profiles, path_refs, options, target, two) if target else None
    type_id = native or FP_TYPE
    if feature is not None:
        same = feature.TypeId == type_id and (type_id != FP_TYPE or is_own(feature))
        if owner_body(feature) is target and same:
            _update(feature, profiles, path_refs, rail_refs, options, hide)
            sync_followers(feature, participants, options)
            if participants is not None:
                _show_only_tip(target)
            return feature
        # Rebuilt in its own body, later steps are moved onto the new step (relink_users
        # below); only a move to another body cannot take them along.
        blocking = [] if owner_body(feature) is target else extrude.dependents(feature)
        if blocking:
            raise SweepError(
                tr("{feature} is used by {names}, so it cannot move to a new body. Use Join, or make a new "
                "sweep.", feature=feature.Label, names=", ".join(o.Label for o in blocking))
            )
    old_meta = load_meta(feature) if feature is not None else {}
    created = None
    if target is None:
        target = created = _new_body(src, options["operation"] == "new_component")
        type_id = FP_TYPE  # the profile and path stay in their own body
    elif old_meta.get("created_body") == target.Name:
        created = target
    before = feature if (feature is not None and owner_body(feature) is target) else None
    was_tip = before is not None and ends_body(target, before)
    new, after = _insert_lead(target, type_id, name, before, feature, created)
    if type_id == FP_TYPE:
        SweepFeature(new)
        _attach_view_provider(new)
    _save_meta(new, {"created_body": created.Name if created is not None else None})
    try:
        _update(new, profiles, path_refs, rail_refs, options, hide)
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


def _insert_lead(target, type_id, name, before, feature, created):
    """(the new step, the step it went after or None): an edited step that moves to another
    body (Objects To Cut) goes in at its own place in time there, not at that body's end."""
    after = None
    if feature is not None and before is None and created is None:
        from .extrude_bodies import insert_point, place_in

        after = place_in(target, feature)
        if after is target.Tip:
            after = None
    if after is not None:
        new = target.Document.addObject(type_id, name)
        target.insertObject(new, insert_point(target, after, feature), True)
    else:
        new = _insert(target, type_id, name, before)
    if feature is not None:
        extrude._keep_timeline_place(new, feature)
    return new, after


def _set_tip(target, new, before, after, was_tip):
    if (before is None and after is None) or was_tip:
        target.Tip = new
    elif after is not None:
        from .extrude_bodies import _show_only_tip

        _show_only_tip(target)


def _update(feature, profiles, path_refs, rail_refs, options, hide=True):
    from . import sketch_area_id, sketch_profile_keep

    body = owner_body(feature)
    carriers = sketch_profile_keep.carriers_of(feature)
    if feature.TypeId in NATIVE:
        profile = _native_profile(profiles, body)
        spine = _native_curves(path_refs, body)
        if profile is None or spine is None:
            raise SweepError("internal: these picks need Fission 180's own sweep")  # no-tr
        if feature.Profile != (profile if isinstance(profile, tuple) else (profile, [""])):
            feature.Profile = profile
        feature.Spine = spine
        feature.SpineTangent = False
        mode = "Fixed" if options["orientation"] == "parallel" else "Standard"
        if feature.Mode != mode:
            feature.Mode = mode
        if feature.Transition != "Right corner":
            feature.Transition = "Right corner"  # no-tr
        if feature.Transformation != "Constant":
            feature.Transformation = "Constant"
        feature.Refine = True
    else:
        feature.Profiles = [(obj, [sub]) for obj, sub in profiles]
        feature.Path = [(obj, [sub]) for obj, sub in path_refs]
        feature.GuideRail = [(obj, [sub]) for obj, sub in rail_refs]
        operation = {"cut": "Cut", "intersect": "Intersect"}.get(options["operation"], "Join")
        if feature.Operation != operation:
            feature.Operation = operation
        sweep_type = TYPE_NAMES[options["type"]]
        if feature.SweepType != sweep_type:
            feature.SweepType = sweep_type
        feature.Distance = max(0.0, min(1.0, options["distance"]))
        feature.Distance2 = max(0.0, min(1.0, options["distance2"]))
        feature.TaperAngle = options["taper"]
        feature.TwistAngle = options["twist"]
        orientation = options["orientation"].capitalize()
        if feature.Orientation != orientation:
            feature.Orientation = orientation
        scaling = options["scaling"].capitalize()
        if feature.ProfileScaling != scaling:
            feature.ProfileScaling = scaling
        feature.RailExtent = RAIL_EXTENT_NAMES[options["rail_extent"]]
        feature.Refine = True
        feature.MitredCorners = True
        feature.FollowsRail = True
        _apply_expressions(feature, options)
    meta = load_meta(feature)
    before_profiles = meta.get("profiles")
    meta.update(
        {
            "v": 1,
            "operation": options["operation"],
            "type": options["type"],
            "distance": options["distance"],
            "distance2": options["distance2"],
            "taper": options["taper"],
            "twist": options["twist"],
            "orientation": options["orientation"],
            "scaling": options["scaling"],
            "rail_extent": options["rail_extent"],
            "chain": options["chain"],
            "profiles": _refs_json(profiles),
            "path": _refs_json(path_refs),
            "rail": _refs_json(rail_refs),
        }
    )
    _save_meta(feature, meta)
    sketch_area_id.picked_again(feature, before_profiles, meta["profiles"])
    sketch_profile_keep.note(feature, profiles, carriers)
    if hide:
        hide_sketches(profiles, path_refs, rail_refs)


def hide_sketches(profiles, path_refs=(), rail_refs=()):
    """Fusion hides the sketches a feature used."""
    if not App.GuiUp:
        return
    for obj, _ in list(profiles) + list(path_refs) + list(rail_refs):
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


def make(profiles, path_refs, options, rail_refs=None, name="Sweep"):
    """New sweep with Fusion-style options."""
    return build(normalize(profiles), path_refs, rail_refs or [], options, name)


def update(feature, profiles=None, path_refs=None, rail_refs=None, options=None):
    """Rebuild an existing sweep; what is not given stays as it is."""
    old_profiles, old_path, old_rail, old_options = read(feature)
    merged = dict(old_options)
    merged.update(options or {})
    if options and "expressions" not in options:
        # A plain value given for a field that followed a formula: the value wins (as a
        # number typed over a formula in the dialog).
        merged["expressions"] = {
            k: v for k, v in (old_options.get("expressions") or {}).items() if k not in options
        }
    return build(
        normalize(profiles) if profiles is not None else old_profiles,
        path_refs if path_refs is not None else old_path,
        rail_refs if rail_refs is not None else old_rail,
        merged,
        feature=feature,
    )


# -- reading back --------------------------------------------------------------------------------
def read(feature):
    """(profiles, path refs, rail refs, options) of an existing sweep, as the dialog shows
    them (a FreeCAD-made Pipe is read from its own properties)."""
    meta = load_meta(feature)
    doc = feature.Document
    options = dict(DEFAULTS)
    for name in DEFAULTS:
        if name in meta:
            options[name] = meta[name]
    if is_own(feature):
        options.update(fp_options(feature))
        if meta.get("operation") in ("new_body", "new_component"):
            options["operation"] = meta["operation"]
        profiles = _links(feature.Profiles)
        path_refs = _links(feature.Path)
        rail_refs = _links(feature.GuideRail)
        options["bodies"] = _stored_bodies(feature)
        options["expressions"] = formulas_of(feature)
        return profiles, path_refs, rail_refs, options_with_defaults(options)
    made = meta.get("operation")
    options["operation"] = (
        "cut"
        if feature.TypeId == "PartDesign::SubtractivePipe"
        else (made if made in ("new_body", "new_component") else "join")
    )
    options["type"] = "single"
    options["orientation"] = "parallel" if feature.Mode == "Fixed" else "perpendicular"
    options["taper"] = 0.0
    options["twist"] = 0.0
    options["distance"] = 1.0
    options["distance2"] = 1.0
    profiles = _refs_load(doc, meta.get("profiles"))
    if not profiles:
        value = feature.Profile
        obj = value[0] if isinstance(value, tuple) else value
        subs = [s for s in (list(value[1]) if isinstance(value, tuple) else []) if s]
        if obj is not None:
            profiles = [(obj, s) for s in subs] if subs and not is_sketch(obj) else [(obj, "")]
    path_refs = _refs_load(doc, meta.get("path"))
    if not path_refs and feature.Spine:
        obj, subs = feature.Spine[0], list(feature.Spine[1] or [])
        if obj is not None:
            path_refs = curves.normalize([(obj, s) for s in subs] if subs else [(obj, "")])
    options["bodies"] = _stored_bodies(feature)
    return profiles, path_refs, [], options_with_defaults(options)


def _stored_bodies(feature):
    from .extrude_bodies import stored_bodies

    return stored_bodies(feature)
