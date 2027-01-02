# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Sketch > Create > Project / Include > Spun Profile, the document side (no Qt).

Fusion (help.autodesk.com, SKT-PROJECT-SPUN-PROFILE): the outline a part sweeps when it is spun
about an axis, projected onto the sketch as purple geometry, for turning and for modelling what
must clear a part that turns. Its choices: the geometry, the axis, the tolerance (how far the
profile may lie from the geometry) and Flip (the other side of the axis). An axis beside the
sketch plane is moved onto it (Project Axis).

A hidden helper before the sketch in its body (SpunProfile, listed nowhere: the role of
components.py's references) is a flat face with that outline in the sketch plane, worked out again
when the part changes; the sketch projects the face, so its curves are the sketch's own purple
curves and close a profile. The outline is worked out by sketch_spun_core.py from slices of the
part square to the axis.
"""

import math

import FreeCAD as App

from . import log, warn
from . import sketch_spun_core as core
from .i18n import tr

TITLE = "Spun Profile"  # no-tr (a name stored in designs)
TOLERANCE = 0.01


class Slices:
    """The ranges of distance from the z axis that solids sweep at a height."""

    def __init__(self, shape):
        self.known = {}
        self.solids = [_Solid(s) for s in shape.Solids]

    def levels(self):
        """The heights where an edge or a face begins or ends."""
        return [z for solid in self.solids for z in solid.levels]

    def corners(self):
        return [
            (math.hypot(v.X, v.Y), v.Z) for solid in self.solids for v in solid.shape.Vertexes
        ]

    def __call__(self, z):
        if z not in self.known:
            self.known[z] = core.merged([r for solid in self.solids for r in solid.at(z)])
        return self.known[z]


def _heights(part):
    try:
        box = part.optimalBoundingBox(False)
    except Exception:
        box = part.BoundBox
    return box.ZMin, box.ZMax


class _Solid:
    """One solid cut at any height. A face that stands upright and has only upright edges between
    two levels is cut the same way all along: it is cut once there (a plate with 42 holes:
    63 s before, 11 s since)."""

    def __init__(self, shape):
        import Part

        self.shape = shape
        self.faces = [(f, _heights(f), _upright(f)) for f in shape.Faces]
        heights = [h for _f, h, _u in self.faces] + [_heights(e) for e in shape.Edges]
        self.levels = core._once(sorted(z for pair in heights for z in pair), 1e-6)
        box = shape.BoundBox
        size = 2 * box.DiagonalLength + 10
        corner = App.Vector(box.Center.x - size / 2, box.Center.y - size / 2, 0)
        self.plane = Part.makePlane(size, size, corner)
        self.spans = {}

    def at(self, z):
        from bisect import bisect

        span = bisect(self.levels, z)
        if not 0 < span < len(self.levels):
            return []
        if span not in self.spans:
            self.spans[span] = self._span(self.levels[span - 1], self.levels[span])
        steady, others = self.spans[span]
        ends = steady + (self._cut(others, z) if others else [])
        if not ends:
            return []
        joined = []
        for a, b in sorted(ends):  # (the edges of one ring touch, so their ranges do)
            if joined and a <= joined[-1][1] + 1e-7:
                joined[-1] = (joined[-1][0], max(joined[-1][1], b))
            else:
                joined.append((a, b))
        out = list(joined)
        # the rings no edge touches: wholly in the part, or wholly out of it
        gaps = [(0.0, joined[0][0])] + [(p[1], q[0]) for p, q in zip(joined, joined[1:])]
        for a, b in gaps:
            if b - a > core.MEET and self.shape.isInside(
                App.Vector((a + b) / 2, 0, z), 1e-7, False
            ):
                out.append((a, b))
        return out

    def _span(self, low, high):
        """(ranges of the faces cut the same all along, the other faces) between two levels."""
        middle = (low + high) / 2
        steady, others = [], []
        for face, (z0, z1), upright in self.faces:
            if not z0 < middle < z1:
                continue
            if upright and all(
                _is_upright_line(e) for e in face.Edges if _crosses(e.BoundBox, middle)
            ):
                steady.append(face)
            else:
                others.append(face)
        return (self._cut(steady, middle) if steady else []), others

    def _cut(self, faces, z):
        import Part

        plane = self.plane.copy()
        plane.translate(App.Vector(0, 0, z))
        section = Part.makeCompound(faces).section(plane)
        return [reach(e) for e in section.Edges]


def _crosses(box, z):
    return box.ZMin < z < box.ZMax


def _is_upright_line(edge):
    a, b = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
    return (
        edge.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment")
        and math.hypot(b.x - a.x, b.y - a.y) < 1e-9
    )


def _upright(face):
    surface = face.Surface
    if surface.TypeId == "Part::GeomPlane":
        return abs(surface.Axis.z) < 1e-12
    if surface.TypeId == "Part::GeomCylinder":
        return math.hypot(surface.Axis.x, surface.Axis.y) < 1e-12
    return False


def reach(edge):
    """(nearest, furthest) distance of a level edge from the z axis."""
    t0, t1 = edge.FirstParameter, edge.LastParameter

    def r(t):
        p = edge.valueAt(t)
        return math.hypot(p.x, p.y)

    found = [r(t0), r(t1)]
    curve = edge.Curve
    kind = curve.TypeId
    if kind in ("Part::GeomLine", "Part::GeomLineSegment"):
        a, b = edge.valueAt(t0), edge.valueAt(t1)
        dx, dy = b.x - a.x, b.y - a.y
        size = dx * dx + dy * dy
        if size > 0:
            f = -(a.x * dx + a.y * dy) / size
            if 0 < f < 1:
                found.append(math.hypot(a.x + dx * f, a.y + dy * f))
        return min(found), max(found)
    if kind == "Part::GeomCircle":
        c = curve.Center
        away = math.hypot(c.x, c.y)
        if away < 1e-9:
            return curve.Radius, curve.Radius
        for sign in (1, -1):
            k = 1 + sign * curve.Radius / away
            spot = App.Vector(c.x * k, c.y * k, c.z)
            t = curve.parameter(spot)
            if any(t0 - 1e-9 <= t + turn <= t1 + 1e-9 for turn in (0, 2 * math.pi, -2 * math.pi)):
                found.append(math.hypot(spot.x, spot.y))
        return min(found), max(found)
    count = 24
    ts = [t0 + (t1 - t0) * n / count for n in range(count + 1)]
    rs = [r(t) for t in ts]
    for sign in (1, -1):
        n = max(range(count + 1), key=lambda k: sign * rs[k])
        a, b = ts[max(0, n - 1)], ts[min(count, n + 1)]
        for _turn in range(40):  # (golden section: the one hill between its neighbours)
            c, d = b - (b - a) * 0.6180339887, a + (b - a) * 0.6180339887
            if sign * r(c) > sign * r(d):
                b = d
            else:
                a = c
        found.append(r((a + b) / 2))
    return min(found + rs), max(found + rs)


def profile(shape, base, direction, tolerance=TOLERANCE):
    """The outline pieces (sketch_spun_core.outline) of `shape` spun about the axis; the heights
    are measured along `direction` from `base`."""
    turn = App.Placement(App.Vector(base), App.Rotation(App.Vector(0, 0, 1), App.Vector(direction)))
    local = shape.copy()
    local.transformShape(turn.inverse().toMatrix())
    if not local.Solids:
        raise ValueError(tr("it has no solid to spin"))
    found = Slices(local)
    return core.outline(found, found.levels(), max(float(tolerance), 1e-4), found.corners())


def face(pieces, base, along, across):
    """The outline as a flat face: heights along `along` from `base`, distances along `across`."""
    import Part

    def at(p):
        return base + across * p[0] + along * p[1]

    edges = []
    for piece in pieces:
        if piece[0] == "line":
            edges.append(Part.LineSegment(at(piece[1]), at(piece[2])).toShape())
        else:
            edges.append(Part.Arc(at(piece[1]), at(piece[2]), at(piece[3])).toShape())
    if not edges:
        raise ValueError(tr("nothing is swept"))
    wires = [Part.Wire(group) for group in Part.sortEdges(edges)]
    made = Part.makeFace(wires, "Part::FaceMakerBullseye")
    if made.Area < 1e-9:
        raise ValueError(tr("nothing is swept"))
    return made


def axis_of(obj, sub, owner=None):
    """(point, direction) in design coordinates of what is picked as the axis (an edge, a line of
    another sketch, a round face, a construction or origin axis), or None."""
    from . import construct, sketch_include3d, sketch_places

    if sketch_include3d.is_axis(obj):
        base, way, _length = construct.line_of((obj, ""))
        moved = sketch_places.correction(owner, obj, "") if owner is not None else None
        if moved is not None:
            base, way = moved.multVec(base), moved.Rotation.multVec(way)
        return App.Vector(base), App.Vector(way).normalize()
    if owner is None:
        shape = sketch_include3d.element(obj, sub)
    else:
        shape = sketch_places.element(owner, obj, sub)
    if shape is None:
        return None
    if shape.ShapeType == "Edge":
        a, b = shape.valueAt(shape.FirstParameter), shape.valueAt(shape.LastParameter)
        if (b - a).Length > 1e-9 and abs((b - a).Length - shape.Length) < 1e-6 * shape.Length:
            return a, (b - a).normalize()
        curve = shape.Curve
        if curve.TypeId == "Part::GeomCircle":
            return App.Vector(curve.Center), App.Vector(curve.Axis)
        return None
    if shape.ShapeType == "Face" and hasattr(shape.Surface, "Axis"):
        surface = shape.Surface
        if surface.TypeId == "Part::GeomPlane":
            return None
        centre = getattr(surface, "Center", None) or getattr(surface, "Apex", None)
        return (App.Vector(centre), App.Vector(surface.Axis)) if centre is not None else None
    return None


OWN = {"H_Axis": "H", "V_Axis": "V"}  # the sketch's own axes, as FreeCAD names them


def own_axis(place, which):
    """(point, direction) of the horizontal or vertical axis of the sketch at `place`."""
    way = App.Vector(1, 0, 0) if which == "H" else App.Vector(0, 1, 0)
    return App.Vector(place.Base), place.Rotation.multVec(way)


def in_plane(axis, place, flip=False):
    """(point, along, across): the axis moved onto the sketch plane `place` and the way the profile
    lies from it. Raises ValueError when the axis stands across the plane."""
    base, along = axis
    normal = place.Rotation.multVec(App.Vector(0, 0, 1))
    if abs(along.dot(normal)) > 1e-6:
        raise ValueError(tr("the axis does not run along the sketch plane"))
    base = base - normal * (base - place.Base).dot(normal)
    across = along.cross(normal)
    across.normalize()
    return base, along, across * (-1 if flip else 1)


def solid_of(obj, owner=None):
    from . import bodies, sketch_places

    shape = bodies.global_shape(obj)
    moved = sketch_places.correction(owner, obj, "") if owner is not None else None
    if moved is not None:
        shape.transformShape(moved.toMatrix())
    return shape


def compute(shapes, axis, place, tolerance=TOLERANCE, flip=False):
    """The flat face of the spun profile (design coordinates). Raises ValueError."""
    import Part

    base, along, across = in_plane(axis, place, flip)
    pieces = profile(Part.makeCompound(shapes), axis[0], axis[1], tolerance)
    return face(pieces, base, along, across)


# -- the helper -----------------------------------------------------------------------------------
DRAWN_AT = "Fission180DrawnAt"  # hidden: how far from its right place an older program drew the outline
DRAWN_TEXT = (
    tr("Its spun profile was made with an earlier version, which drew it away from its axis. It stays there, for what was "
    "made on it since. To put it right, delete the profile's curves and make it again.")
)


class SpunProfile:
    """FeaturePython proxy (saved as "fission180.sketch_spun.SpunProfile": keep it)."""

    def __init__(self, obj):
        obj.Proxy = self
        self.setup(obj)
        _note_drawn(obj, App.Placement())

    def setup(self, obj):
        # no-tr: begin
        for kind, name, doc, value in (
            ("App::PropertyLinkListGlobal", "Parts", "The parts that are spun", None),
            ("App::PropertyLinkSubGlobal", "Axis", "The axis they are spun about", None),
            ("App::PropertyString", "OwnAxis", "H or V: an axis of the sketch itself", None),
            ("App::PropertyPlacement", "Plane", "The sketch's plane (its body's coordinates)", None),
            ("App::PropertyLength", "Tolerance", "How far the profile may lie from them", TOLERANCE),
            ("App::PropertyBool", "Flip", "The other side of the axis", None),
        ):
            # no-tr: end
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, TITLE, doc)
                if value is not None:
                    setattr(obj, name, value)

    def onDocumentRestored(self, obj):
        from . import sketch_places

        self.setup(obj)
        if DRAWN_AT not in obj.PropertiesList:
            self.saved_in = sketch_places._standing(sketch_places.parent(obj))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def execute(self, obj):
        from . import curves, sketch_places

        curves.refind(obj, ("Axis",))
        parts = [p for p in obj.Parts if p is not None]
        link = obj.Axis
        home = sketch_places._standing(sketch_places.parent(obj))
        if obj.OwnAxis:
            axis = own_axis(home.multiply(obj.Plane), obj.OwnAxis)
        elif link and link[0]:
            axis = axis_of(link[0], link[1][0] if link[1] else "", obj)
        else:
            axis = None
        if not parts or axis is None:
            return  # (what it was made from is gone: the profile stays as it was)
        try:
            made = compute(
                [solid_of(p, obj) for p in parts],
                axis,
                home.multiply(obj.Plane),
                obj.Tolerance.Value,
                obj.Flip,
            )
        except ValueError as exc:
            raise ValueError(tr("Spun Profile: {error}.", error=str(exc)))
        # (the geometry itself: FreeCAD drops the place of a shape that is set while a step is computed)
        made.transformShape(home.inverse().toMatrix(), True)
        if DRAWN_AT not in obj.PropertiesList:
            _note_drawn(obj, _older_place(obj.Shape, made, getattr(self, "saved_in", None)))
        if not getattr(obj, DRAWN_AT).isIdentity():
            made.transformShape(getattr(obj, DRAWN_AT).toMatrix(), True)
        obj.Shape = made
        curves.remember(obj, ("Axis",))
        taken = sum(
            len(subs) for s in obj.InList for o, subs in getattr(s, "ExternalGeometry", None) or []
            if o is obj
        )
        if taken and taken != len(made.Faces):
            warn(
                "Spun Profile: the part now sweeps %d separate areas, the sketch has %d of them. "
                "Delete the profile's curves and make it again to have them all."
                % (len(made.Faces), taken)
            )


def _note_drawn(obj, place):
    obj.addProperty("App::PropertyPlacement", DRAWN_AT, "Fission180", "Where an older version drew it", 4 | 8 | 16)
    if not place.isIdentity():
        setattr(obj, DRAWN_AT, place)
        log("%s: drawn too far off by an earlier version, and left there (make it again to put it right)" % obj.Label)


def _older_place(was, right, home):
    """Until 2026-12-30 an outline stood in its body where it stands in the design: too far by the body's place, in a
    body that was moved. In a design saved so it stays there, for what was made on it since (a Fillet, a Hole). Returns
    that place (none: it was right). `was` is the outline as it was saved, `right` as it is now, `home` where the body
    stood when the design was opened. The place is how the one lies to the other; when something before it was changed
    first, so that they differ in form too, it is the body's when `was` is nearer to that."""
    if was.isNull() or not was.Vertexes:
        return App.Placement()
    a, b = ([v.Point for v in shape.Vertexes] for shape in (right, was))
    if len(a) == len(b) > 2:
        aside = max(range(len(a)), key=lambda n: (a[1] - a[0]).cross(a[n] - a[0]).Length)
        place = _frame(b, aside).multiply(_frame(a, aside).inverse())
        if all((place.multVec(p) - q).Length < 1e-4 for p, q in zip(a, b)):
            return App.Placement() if place.isIdentity(1e-6) else place
    if home is None or home.isIdentity():
        return App.Placement()
    far = right.copy()
    far.transformShape(home.toMatrix(), True)
    return home if _apart(was, far) < _apart(was, right) else App.Placement()


def _frame(points, aside):
    """The place told by the first two of `points` and one that is not in line with them."""
    along = points[1] - points[0]
    return App.Placement(points[0], App.Rotation(along, App.Vector(), along.cross(points[aside] - points[0]), "ZXY"))


def _apart(one, other):
    """How far the ends of two shapes' boxes are from each other."""
    a, b = one.BoundBox, other.BoundBox
    return max(abs(getattr(a, end) - getattr(b, end)) for end in ("XMin", "YMin", "ZMin", "XMax", "YMax", "ZMax"))


def preview(sketch, parts, axis, tolerance=TOLERANCE, flip=False):
    """The outline the picks give now (design coordinates), nothing made. Raises ValueError."""
    place = sketch.getGlobalPlacement()
    own = OWN.get(axis[1], "") if axis[0] is sketch else ""
    way = own_axis(place, own) if own else axis_of(*axis)
    if way is None:
        raise ValueError(tr("the axis has to be a straight edge, a round face or an axis"))
    return compute([solid_of(p) for p in parts], way, place, tolerance, flip)


def make(sketch, parts, axis, tolerance=TOLERANCE, flip=False):
    """The spun profile of `parts` (bodies' steps) about `axis` (object, sub name) in the open
    sketch. Returns the number of curves it brought. Raises ValueError with the reason. No undo
    step of its own."""
    from . import components, sketch_external, sketch_places

    if not parts:
        raise ValueError(tr("pick the body that is spun"))
    if axis is None:
        raise ValueError(tr("pick the axis it is spun about"))
    own = OWN.get(axis[1], "") if axis[0] is sketch else ""
    for obj in list(parts) + ([] if own else [axis[0]]):
        if obj is sketch:
            raise ValueError(
                tr("the axis cannot be a line of this sketch itself. Pick one of its two axes, an edge, "
                "a round face or a line of another sketch")
            )
        if sketch_external.later(sketch, obj):
            raise sketch_external.NotYet(
                tr("{step} is made after this sketch in the timeline, so it does not exist yet where "
                "the sketch is", step=obj.Label)
            )
    way = own_axis(sketch.getGlobalPlacement(), own) if own else axis_of(*axis)
    if way is None:
        raise ValueError(tr("the axis has to be a straight edge, a round face or an axis"))
    compute([solid_of(p) for p in parts], way, sketch.getGlobalPlacement(), tolerance, flip)
    doc = sketch.Document
    body = components.body_of(sketch)
    ref = doc.addObject(components.REF_OBJECT, "SpunProfile")
    SpunProfile(ref)
    if components.ROLE_PROP not in ref.PropertiesList:
        ref.addProperty("App::PropertyString", components.ROLE_PROP, "Fission180", "Helper of", 0)
    setattr(ref, components.ROLE_PROP, components.REF_ROLE)
    ref.setEditorMode(components.ROLE_PROP, 2)
    if body is not None:
        body.insertObject(ref, sketch, False)
    else:
        holder = components.container_of(sketch)
        if holder is not None:
            holder.addObject(ref)
    ref.Label = TITLE
    if App.GuiUp:
        try:
            ref.ViewObject.Proxy = 0
            ref.ViewObject.Visibility = False
            if "ShowInTree" in ref.ViewObject.PropertiesList:
                ref.ViewObject.ShowInTree = False
        except Exception as exc:
            warn("Spun Profile: %s" % exc)
    home = sketch_places._standing(sketch_places.parent(ref))
    ref.Plane = home.inverse().multiply(sketch.getGlobalPlacement())
    ref.Parts = list(parts)
    if own:
        ref.OwnAxis = own
    else:
        ref.Axis = (axis[0], [axis[1]] if axis[1] else [])
    ref.Tolerance = float(tolerance)
    ref.Flip = bool(flip)
    ref.recompute()
    if "Invalid" in ref.State or ref.Shape.isNull():
        doc.removeObject(ref.Name)
        raise ValueError(tr("the profile could not be made"))
    before = len(sketch.ExternalGeo)
    try:
        for n in range(1, len(ref.Shape.Faces) + 1):  # (each separate area)
            sketch.addExternal(ref.Name, "Face%d" % n, True, False)
    except Exception as exc:
        doc.removeObject(ref.Name)
        raise ValueError(tr("the profile cannot be projected here: {error}", error=str(exc)))
    added = len(sketch.ExternalGeo) - before
    log("Spun Profile: %d curve(s) in %s" % (added, sketch.Label))
    return added


def words(sketch):
    """What the timeline says (in yellow) of a sketch with an outline that an older program drew too far off, or ""."""
    for obj in {obj for obj, _subs in sketch.ExternalGeometry}:
        if is_spun(obj) and not getattr(obj, DRAWN_AT, App.Placement()).isIdentity():
            return DRAWN_TEXT
    return ""


def is_spun(obj):
    return isinstance(getattr(obj, "Proxy", None), SpunProfile)
