# SPDX-License-Identifier: LGPL-2.1-or-later
"""A revolve's Join and Cut, checked (as an extrude's are: boolean_guard.py).

A revolve is FreeCAD's own step, and FreeCAD takes what OpenCASCADE answers. With one side of a block
turned once around an edge of it, where the turned body lies on three faces of the block, the Join
came out as the block alone, or as less than that, with no word (2026-12-23: 33,829 or 19,990 mm3
instead of 97,186).

So every revolve is judged as soon as it is computed, before the steps after it (picks.Keeper). One
that cannot be right is done again with the turned body in wedges, cut where the part's own flat faces
through the axis are. When no way gives a right answer the part stays as it was before the step, and the
step says so in yellow.
"""

import math

import FreeCAD as App

from . import log
from .i18n import tr

OPERATIONS = {"PartDesign::Revolution": "join", "PartDesign::Groove": "cut"}
WARNING = "Fission180Warning"  # (timeline_ops.WARNING)
SAID = {
    "join": tr(
        "OpenCASCADE cannot join to the part what is turned here, so the part is as it was before this step. Edit it: "
        "another angle, or a profile or an axis 0.01 mm beside this one."
    ),
    "cut": tr(
        "OpenCASCADE cannot cut from the part what is turned here, so the part is as it was before this step. Edit it: "
        "another angle, or a profile or an axis 0.01 mm beside this one."
    ),
}


def put_right(obj):
    """`obj` was computed: a revolve whose Join or Cut is wrong gets the right shape."""
    operation = OPERATIONS.get(obj.TypeId)
    if operation is None or "Fission180Revolve" not in obj.PropertiesList:
        return
    base = getattr(obj, "BaseFeature", None)
    if getattr(obj, "Suppressed", False) or base is None or not base.Shape.Solids:
        return _say(obj, "")
    if obj.AddSubShape.isNull() or not obj.AddSubShape.Solids or obj.Shape.isNull():
        return None
    from . import boolean_guard as guard

    tool = obj.AddSubShape.copy()
    tool.Placement = obj.Placement.multiply(tool.Placement)
    problems = _wrong(obj.Shape, guard._Facts(base.Shape, [tool]), operation)
    if not problems:
        return _say(obj, "")
    shape = _again(obj, base.Shape, tool, operation)
    if shape is not None and not shape.Solids:
        return None  # (a cut that takes the whole part: revolve.problem and idle_steps say so)
    log(
        "%s: %s; %s"
        % (obj.Label, problems[0], "done in wedges" if shape is not None else "no other way found")
    )
    from . import timeline_ops

    obj.Shape = timeline_ops.shape_at(base.Shape if shape is None else shape, obj.Placement)
    return _say(obj, SAID[operation] if shape is None else "")


def _say(obj, text):
    now = getattr(obj, WARNING, "")
    if now == text or (not text and now not in SAID.values()):
        return
    if WARNING not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", WARNING, "Fission180", "Why it is yellow", 4 | 16)  # no-tr
    setattr(obj, WARNING, text)


def _wrong(shape, facts, operation):
    from . import boolean_guard as guard

    return guard.judge(shape, facts, operation, pieces=False, budget=guard.BUDGET // 2)[0]


def _again(obj, base, tool, operation):
    """The Join or Cut done with the turned body in wedges, or None when that is wrong each time.

    An answer counts when its volume is what the wedges have in common with the part make it, of this
    way of cutting them and of another one: a wedge OpenCASCADE does not see in the part is missing in
    both the common volume and the answer."""

    turned = _turned(obj)
    if turned is None:
        return None
    ways, tried = [], set()
    for cuts in _cuts(base, *turned):
        try:
            parts = _wedges(tool, cuts, *turned)
            if not parts:
                continue
            right = _right(base, parts, operation)
            alike = [k for k, way in enumerate(ways) if _agree(right, way[1])]
            ways.append((parts, right))
            for k in alike + [len(ways) - 1] if alike else ():
                if k not in tried:
                    tried.add(k)
                    shape = _in_wedges(obj, base, *ways[k], operation, len(turned[0]))
                    if shape is not None:
                        return shape
        except Exception as exc:
            log("%s: in wedges at %s: %s" % (obj.Label, cuts, exc))
    return None


def _in_wedges(obj, base, parts, right, operation, profiles):
    """The Join or Cut done with these wedges, or None when it is not what is `right`."""
    from . import boolean_guard as guard
    from . import merge_faces

    facts, most = guard._Facts(base, parts), len(base.Solids) + profiles

    def sound(shape):
        if operation == "join" and len(shape.Solids) > most or not shape.isValid():
            return False
        return _agree(right, (guard._volume(shape), lambda: guard._exact_volume(shape)))

    for fuzzy, one_by_one in ((0.0, False), (guard.FUZZY[0], False), (0.0, True)):
        try:
            shape = guard._do(base, parts, operation, fuzzy, one_by_one)
            # (judged by the wedges: with the whole turned body the same boolean fails in the check)
            if not sound(shape) or _wrong(shape, facts, operation):
                continue
            if not shape.Solids or not obj.Refine:
                return shape
            # (the wedges' flat sides are no edges of the part. refined() merges a copy: merging
            # `shape` itself broke it)
            plain = merge_faces.refined(shape)
            return plain if sound(plain) else shape
        except Exception as exc:
            log("%s: in %d wedges: %s" % (obj.Label, len(parts), exc))
    return None


def _right(base, parts, operation):
    """(the volume the answer has, a function that measures it exactly), by what each wedge has in
    common with the part."""
    from . import boolean_guard as guard

    shared = [base.common(part) for part in parts]

    def total(volume):
        found = volume(base) - sum(volume(shape) for shape in shared)
        return found + (sum(volume(part) for part in parts) if operation == "join" else 0.0)

    return total(guard._volume), lambda: total(guard._exact_volume)


def _agree(one, other):
    """Two (volume, function that measures it exactly) are the same. FreeCAD's own volume of a face
    with curved sides is up to 0.3 % off: measured exactly before they are called different."""
    from . import boolean_guard as guard

    def same(a, b):
        return abs(a - b) <= guard.REL * max(a, b, 1.0)

    return same(one[0], other[0]) or (
        abs(one[0] - other[0]) <= 0.02 * max(one[0], other[0]) and same(one[1](), other[1]())
    )


def _turned(obj):
    """(profile faces, a point of the axis, its direction, square to it towards the profile, degrees
    the profile is turned first, degrees it sweeps then), in the coordinates of the body; or None.
    """
    from . import revolve

    profiles, axis, _options = revolve.read(obj)
    if axis is None:
        return None
    point, way = revolve.axis_line(axis)
    faces = [face.copy() for face in revolve.global_faces(profiles)]
    body = revolve.owner_body(obj)
    home = body.getGlobalPlacement().inverse() if body is not None else App.Placement()
    for face in faces:
        face.Placement = home.multiply(face.Placement)
    point, way = home.multVec(point), home.Rotation.multVec(way)
    out = faces[0].CenterOfMass - point
    out = out - way * out.dot(way)
    if out.Length < 1e-6:
        return None
    sign, angle = -1.0 if obj.Reversed else 1.0, obj.Angle.Value
    if obj.Type == "TwoAngles":
        first, sweep = -sign * obj.Angle2.Value, sign * (angle + obj.Angle2.Value)
    elif obj.Midplane:
        first, sweep = -angle / 2.0, angle
    else:
        first, sweep = 0.0, sign * angle
    return faces, point, way, out.normalize(), first, sweep


def _cuts(base, _faces, point, way, out, _first, _sweep):
    """Where the turned body is cut in wedges, degrees from the profile: what works is where the
    part's own flat faces through the axis are, else every 90 or 45 degrees from the profile."""
    own = {0.0}
    for face in base.Faces:
        if face.Surface.TypeId != "Part::GeomPlane":
            continue
        normal, on = face.Surface.Axis, face.Surface.Position
        if abs(normal.dot(way)) > 1e-7 or abs((on - point).dot(normal)) > 1e-6:
            continue
        side = way.cross(normal)
        own.add(round(math.degrees(math.atan2(way.dot(out.cross(side)), out.dot(side))) % 180.0, 7))
    own = {(a + half) % 360.0 for a in own for half in (0.0, 180.0)}
    square = own | {0.0, 90.0, 180.0, 270.0}
    ways = []
    thirds = {(a + turn) % 360.0 for a in own for turn in (0.0, 60.0, 120.0, 180.0, 240.0, 300.0)}
    for one in (
        own,
        square,
        square | {45.0, 135.0, 225.0, 315.0},
        thirds,
        own | {30.0, 100.0, 200.0},
    ):
        one = sorted(one)
        if one not in ways:
            ways.append(one)
    return ways


def _wedges(tool, cuts, faces, point, way, _out, first, sweep):
    """The turned body in wedges between `cuts`; [] when they are not all of it."""
    low, high = min(first, first + sweep), max(first, first + sweep)
    if high - low > 360.0 - 1e-9:
        low, high = 0.0, 360.0
    inside = {a + turn for a in cuts for turn in (-720.0, -360.0, 0.0, 360.0)}
    stops = [low] + sorted(a for a in inside if low + 1e-3 < a < high - 1e-3) + [high]
    parts = []
    for a, b in zip(stops, stops[1:]):
        for face in faces:
            one = face.copy()
            one.rotate(point, way, a % 360.0)  # (-270 and 90 differ by a rounding, and that counts)
            parts += one.revolve(point, way, b - a).Solids
    # by Pappus: the area times the way of its middle (measured, a body turned 300 degrees to both sides
    # was 78,649 mm3 instead of 69,456)
    whole = 0.0
    for face in faces:
        arm = face.CenterOfMass - point
        whole += face.Area * (arm - way * arm.dot(way)).Length * math.radians(high - low)
    made = sum(p.Volume for p in parts)
    if min([p.Volume for p in parts] or [0.0]) <= 0 or abs(made - whole) > 1e-4 * whole:
        return []
    if abs(sum(s.Volume for s in tool.Solids) - whole) > 1e-4 * whole:
        return parts
    there, here = App.Vector(), App.Vector()  # (as much of it, and in the same place)
    for solid in tool.Solids:
        there += solid.CenterOfMass * (solid.Volume / whole)
    for part in parts:
        here += part.CenterOfMass * (part.Volume / made)
    return parts if (here - there).Length < 1e-4 * tool.BoundBox.DiagonalLength else []
