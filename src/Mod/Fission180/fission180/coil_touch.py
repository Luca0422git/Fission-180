# SPDX-License-Identifier: LGPL-2.1-or-later
"""A coil's round wire that only touches the part: wound on a rod with the coil's diameter the rod's own ("Outside"), or
lying in a bore, or a flat spiral lying on a face.

OpenCASCADE's join and cut of two bodies that meet along a line are wrong, each time in another way and often "valid"
(found 2026-12-30; plain FreeCAD does the same): a wire on a rod came out 19 to 940 mm3 short, and a cut that should take
nothing took 16 mm3 or gave the rod 34 more.

That it touches is told by its sizes (touches). Then the wire is taken a hair nearer to the axis or further from it (HAIRS),
which joins it soundly, or leaves it apart, and the answer has to prove itself (_Pieces): the boolean cuts both bodies into
pieces, the part's pieces must add up to the part and the wire's to the wire, and what comes out has the volume and the
area that follow. A cut takes nothing where the wire only touches. When no hair gives that, the part stays as it was
before the step, and the step says so in yellow. Asked right after each compute of a coil (picks.Keeper), and by its steps
in other bodies (primitive_bodies.py). No Qt.

A wire that goes half into the part is not looked at here: its join and cut are right, and merging their faces is cured in
FreeCAD's own Refine (docs/fission180/core-patches.md, 81)."""

import FreeCAD as App

from . import log, shape_checks, shape_read
from .i18n import tr

WARNING = "Fission180Warning"  # (timeline_ops.WARNING)
KINDS = {"PartDesign::AdditiveHelix": "join", "PartDesign::SubtractiveHelix": "cut"}
META = "Fission180Coil"  # (coil.META)

NEAR = 1e-5  # mm: so near its place the wire touches
HAIRS = (1e-4, 3e-4, 1e-3, 2e-3)  # mm: so much nearer or further it is taken, the least that does (2e-3 did everywhere)
REL = 1e-6  # the pieces add up to a body within this share of it...
OFF = 2e-4  # mm: ...and as if the wire's faces lay so far beside their place (the curves where round walls meet are fitted)
SAME = 1e-5  # a merge changes the volume and the area by no more than this share

WAYS = {
    "join": tr(
        "The coil only touches the part along a line, and OpenCASCADE cannot join the two that way, so the part is as it "
        "was before this step. Let the coil go 0.01 mm into the part, or keep it that far away from it."
    ),
    "cut": tr(
        "The coil only touches the part along a line, and OpenCASCADE cannot cut the two that way, so the part is as it "
        "was before this step. Let the coil go 0.01 mm into the part, or keep it that far away from it."
    ),
    "intersect": tr(
        "The coil only touches the part along a line, and OpenCASCADE cannot intersect the two that way, so the part is "
        "as it was before this step. Let the coil go 0.01 mm into the part, or keep it that far away from it."
    ),
}


class _Said:
    """SAID % "join": the whole sentence for that operation."""

    def __mod__(self, how):
        return WAYS[how]


SAID = _Said()
NOTHING = (
    tr("The coil only touches the part along a line, so Intersect would leave nothing of it. The part is as it was before "
    "this step.")
)
WORDS = ("join", "cut", "intersect")
_COUNTS = {"touching": 0, "refused": 0}  # (tests read them)


def put_right(obj):
    """`obj` was just computed: a coil whose round wire only touches the part gets the right shape. (Called for every
    computed object: any other is told by its type.)"""
    how = KINDS.get(obj.TypeId)
    if how is None or META not in obj.PropertiesList or "Invalid" in obj.State or getattr(obj, "Suppressed", False):
        return
    base, tool = getattr(obj, "BaseFeature", None), obj.AddSubShape
    if base is None or not base.Shape.Solids or tool.isNull() or not tool.Solids or not touches(obj, base.Shape):
        return _say(obj, "")
    if getattr(obj, "Outside", False):
        how = "intersect"
    tool = tool.copy(False)
    tool.Placement = obj.Placement.multiply(tool.Placement)
    from . import timeline_ops

    shape = result(obj, base.Shape, tool, how)
    said = SAID % how if shape is None else "" if shape.Solids else NOTHING
    if said:
        log("%s: %s" % (obj.Label, said))
        shape = base.Shape
    elif getattr(obj, "Refine", False):
        shape = _merged(shape)
    obj.Shape = timeline_ops.shape_at(shape, obj.Placement)
    return _say(obj, said)


def _say(obj, text):
    now = getattr(obj, WARNING, "")
    if now == text or (not text and now not in [NOTHING] + [SAID % word for word in WORDS]):
        return
    if WARNING not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", WARNING, "Fission180", "Why it is yellow", 4 | 16)
    setattr(obj, WARNING, text)


def _merged(shape):
    from . import merge_faces

    merged = merge_faces.refined(shape)  # (it merges a copy)
    volume, area = _volume(shape.Solids), shape.Area
    if (abs(_volume(merged.Solids) - volume) <= SAME * volume and abs(merged.Area - area) <= SAME * area
            and merged.isValid()):
        return merged
    return shape


# -- does it only touch? ----------------------------------------------------------------------------
def _axis(coil, place):
    where = coil.Placement if place is None else place.multiply(coil.Placement)
    return where.multVec(coil.Base), where.Rotation.multVec(coil.Axis)


def touches(coil, shape, place=None):
    """The round wall of `shape` with the coil's axis that the coil's round wire lies along, or the flat face that a flat
    spiral of it lies on, by their sizes; None: it does not only touch. `place`: from the coil's body to where `shape` is."""
    if coil.TypeId not in KINDS or META not in coil.PropertiesList or not coil.Profile:
        return None
    rings = _rings(coil.Profile[0].Shape)
    if not rings or abs(coil.Angle.Value) > 1e-9:
        return None
    foot, axis = _axis(coil, place)
    flat = abs(coil.Height.Value) < 1e-9
    reach = []  # how far from the axis, or along it, the wire reaches
    for points in rings:
        points = [(point if place is None else place.multVec(point)) - foot for point in points]
        far = [point.dot(axis) if flat else point.cross(axis).Length for point in points]
        reach += [min(far), max(far)]
    surface = shape_read.of("Surface", "Face")
    for face in shape.Faces:
        wall = surface(face)
        if wall.TypeId != ("Part::GeomPlane" if flat else "Part::GeomCylinder") or wall.Axis.cross(axis).Length > 1e-6:
            continue
        if flat:
            at = (wall.Position - foot).dot(axis)
        elif (wall.Center - foot).cross(axis).Length > NEAR:
            continue
        else:
            at = wall.Radius
        if min(abs(at - one) for one in reach) <= NEAR:
            return wall
    return None


def _rings(profile):
    """The points of each round edge of the section nearest to the axis and furthest from it, and all round it: the section
    stands on the axis' plane, and its own x points away from the axis, its y along it."""
    out = []
    turn = profile.Placement.Rotation
    for edge in profile.Edges:
        curve = shape_read.of("Curve", "Edge")(edge)
        if curve.TypeId == "Part::GeomCircle":
            ways = [turn.multVec(App.Vector(*way)) for way in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))]
            out.append([curve.Center + way * curve.Radius for way in ways])
        elif curve.TypeId == "Part::GeomBSplineCurve":  # (round square to the wire: coil.wire_outline, 72 points)
            first, last = edge.ParameterRange
            out.append([edge.valueAt(first + (last - first) * i / 72.0) for i in range(72)])
    return out


# -- the join, the cut ------------------------------------------------------------------------------------
def result(coil, base, tool, how, place=None):
    """`base` joined with the coil's solid `tool` that only touches it (or cut by it, or what they share), or None when no
    way is right. A join that leaves the two apart is none (OK would refuse it as two pieces); no more than a hair in common
    is nothing (a cut leaves `base` itself, an intersect an empty shape)."""
    import Part

    _COUNTS["touching"] += 1
    pieces, away = len(base.Solids), set()
    for hair in HAIRS:
        for way, moved in enumerate(_beside(coil, tool, hair, place)):
            if way in away:
                continue
            held = _Pieces(base, moved, how)
            if not held.sound:
                continue
            if how != "join" and held.taken <= 2.0 * hair * tool.Area:
                return base if how == "cut" else Part.Shape()
            made = held.shape(base, moved)
            if made is None:
                continue
            if how != "join" or len(made.Solids) <= pieces:
                return made
            if held.taken <= 0.0:
                away.add(way)  # (that way the wire goes off the part)
    _COUNTS["refused"] += 1
    return None


def _beside(coil, tool, hair, place):
    """The wire so much nearer to its axis, then further from it; a flat spiral that much down, then up."""
    foot, axis = _axis(coil, place)
    if abs(coil.Height.Value) < 1e-9:
        for way in (-1.0, 1.0):
            yield tool.translated(axis * (way * hair))
        return
    foot = foot + axis * axis.dot(tool.BoundBox.Center - foot)
    reach = max(((edge.Vertexes[0].Point - foot).cross(axis).Length for edge in tool.Edges if edge.Vertexes), default=1.0)
    for way in (-1.0, 1.0):
        yield tool.scaled(1.0 + way * hair / max(reach, hair), foot)


class _Pieces:
    """Both bodies cut into pieces by each other (one boolean), and what comes out of the step by them."""

    def __init__(self, base, tool, how):
        self.how, self.sound, self.keep = how, False, []
        solids, own = base.Solids, tool.Solids
        try:  # (given solid by solid: of a compound it does not say what became of it)
            _all, became = solids[0].generalFuse(solids[1:] + own)
        except Exception as exc:
            log("coil: %s" % exc)
            return
        # (one that nothing cuts comes back as nothing: it is whole)
        became = [[one for piece in now for one in piece.Solids] or [was] for was, now in zip(solids + own, became)]
        mine, its = [sum(some, []) for some in (became[:len(solids)], became[len(solids):])]
        both = [one for one in its if _among(one, mine)]
        whole, part, self.taken = shape_checks.volume(base), _volume(own), _volume(both)
        self.room = REL * max(whole, part) + OFF * tool.Area
        self.sound = abs(_volume(mine) - whole) <= self.room and abs(_volume(its) - part) <= self.room
        if how == "join":
            self.keep, self.volume = mine + [one for one in its if not _among(one, both)], whole + part - self.taken
        elif how == "cut":
            self.keep, self.volume = [one for one in mine if not _among(one, both)], whole - self.taken
        else:
            self.keep, self.volume = both, self.taken
        self.skin = _skin(self.keep)
        self.area = sum(face.Area for face in self.skin)

    def shape(self, base, tool):
        """What comes out, or None: of the pieces' own outside, or by a boolean of its own that agrees with them."""
        import Part

        ways = [lambda: Part.Solid(Part.Shell(self.skin)), lambda: Part.makeCompound(self.keep),
                lambda: {"join": base.fuse, "cut": base.cut, "intersect": base.common}[self.how](tool)]
        for way in ways if self.how == "join" else ways[1:]:
            try:
                made = way()
                made = made.Solids[0] if len(made.Solids) == 1 else made
                if (made.Solids and abs(_volume(made.Solids) - self.volume) <= self.room
                        and abs(made.Area - self.area) <= SAME * max(1.0, self.area) and made.isValid()):
                    return made
            except Exception:
                continue
        return None


def _among(solid, others):
    return any(solid.isSame(one) for one in others)


def _volume(solids):
    return sum(solid.Volume for solid in solids)


def _skin(solids):
    """The faces that only one of the solids has: the outside when they are one."""
    seen = {}
    for solid in solids:
        for face in solid.Faces:
            like = seen.setdefault(face.hashCode(), [])
            for one in like:
                if one[0].isSame(face):
                    one[1] += 1
                    break
            else:
                like.append([face, 1])
    return [face for like in seen.values() for face, times in like if times == 1]
