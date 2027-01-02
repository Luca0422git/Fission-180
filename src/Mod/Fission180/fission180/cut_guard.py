# SPDX-License-Identifier: LGPL-2.1-or-later
"""A cut that left material in place, a join that left its body out: found right after the step, and made again.

OpenCASCADE now and then does nothing at all where two round walls cross at an unlucky angle, and calls the part right: a
slot through a hollow part took nothing, one hole of four was not there (random parts, 2026-12-31: 2 of 1069). What lies
deep inside the tool of a cut is never in the part after it, and what lies deep inside a joined body always is, whatever
the part was before: so some places in each tool are asked for in the result (left_wrong), a few milliseconds.

A wrong step gets another tolerance of its own first (FreeCAD's FuzzyTolerance: the step stays FreeCAD's, with its names
for edges and faces). Where none helps, the boolean is made tool by tool, each also in halves split at another angle each
time (repaired); as OpenCASCADE may also do part of it only, a result counts when two ways take or add the same volume and
no edge of it is loose (a hole's tip 0.03 mm from a round: at half the angles 0.1 to 40 mm3 too much or too little went,
and each of those results had an edge known to 0.13 mm only).

The other way round, a cut also took what it should have left (a window through a hollow part, 2026-12-31): no face of a
right cut lies inside its tool, and none outside the part it was made in (misplaced).

A face that the step made and that FreeCAD calls broken (the tip of a hole 0.03 mm from the part's outside) is put right the
same way: what stands on it would fail sooner or later. So is a step that is right but for a corner or an edge which
OpenCASCADE knows only roughly (loose: to 7 and to 27 mm, in parts of 60 mm): the next cuts there came out wrong. Merging the
flat pieces of such a step makes that corner rough in the steps before it as well (they share it), and nothing can be made
right on those: they are computed once more first (_undamaged).

All of it is limited by how much is looked at and tried, not by the clock: with 15 seconds for a step a tunnel through
crossing holes came out right here and wrong on a busier computer (2027-01-01). The clock is only the last resort of the
repair. No Qt."""

import time

import FreeCAD as App
import Part

from . import inside_solid, shape_box, shape_read

CUTS = ("PartDesign::Pocket", "PartDesign::Hole", "PartDesign::Groove")
JOINS = ("PartDesign::Pad", "PartDesign::Revolution")
MOST_FACES = 2000  # of the part: beyond that it is not looked at (30 ms to read it in)
MOST_TOOLS = 40  # holes in one step that are looked at
PLACES = 6  # looked at in each tool ...
TRIES = 24  # ... of so many in the box that it and the part share
CLOSER = 60  # places, when a result made again is looked at
DEEP = 2e-3  # mm: so far inside the tool, a place is not on its wall
SAME = 2e-3  # two ways took the same, within this share of it
FUZZY = (0.0, 1e-6, 1e-5, 1e-4)
TURNS = (20.0, 65.0, 110.0, 155.0, 5.0, 35.0, 80.0, 125.0, 170.0)  # degrees: where a tool is split lengthwise
LOOSE = 0.03  # mm: an edge that OpenCASCADE knows no better than this, where the part had none such, is a wrong cut's
ROUGH = 0.1  # mm: a step that makes one no better known than this is made again
WORK = 8000  # so much is tried for a whole step, then it stays as it was: a way costs the part's faces and ...
A_WAY = 30  # ... this (about 15 seconds in all; a part of thirty faces that came out right took 540)
SPEND_S = 120.0  # seconds, the last resort: nothing else is begun after that
MOST_LOOKED = 150  # new faces of a step that are looked at (a third of a millisecond each), for each of two questions
MIDDLES = ((0.5, 0.5), (0.3, 0.6), (0.7, 0.2), (0.15, 0.15), (0.85, 0.85), (0.2, 0.8), (0.8, 0.3))  # of a face, tried in turn
ONE_BY_ONE, HALVES = "with the tools one by one", "with its tool in halves"  # no-tr
FREE_FORM = "with its tool's cones as free-form faces"  # (OpenCASCADE misses where two cones of parallel axes meet)  # no-tr
_busy = set()
_LEFT = {}  # (design, step): how roughly its corners were known when it was made


def _spread(count):
    """Places in a unit box, evenly spread, the same every time (Halton)."""
    for number in range(1, count + 1):
        found = []
        for root in (2, 3, 5):
            left, share, value = number, 1.0, 0.0
            while left:
                share /= root
                left, digit = divmod(left, root)
                value += digit * share
            found.append(value)
        yield found


def places(tool, box, count=PLACES, tries=TRIES):
    """Up to `count` places deep inside the solid `tool`, in `box`."""
    own = shape_read.of("BoundBox")(tool)
    low = [max(getattr(own, k + "Min"), getattr(box, k + "Min")) for k in "XYZ"]
    high = [min(getattr(own, k + "Max"), getattr(box, k + "Max")) for k in "XYZ"]
    if any(b - a < 4 * DEEP for a, b in zip(low, high)):
        return []
    inside, found = inside_solid.Inside(tool), []
    for shares in _spread(tries):
        point = App.Vector(*(a + (b - a) * share for a, b, share in zip(low, high, shares)))
        if inside.holds(point, DEEP, False):
            found.append(point)
            if len(found) >= count:
                break
    return found


def left_wrong(result, tools, box, cut, count=PLACES, tries=TRIES):
    """Does `result` still hold what a tool took away, or lack what one added? `tools`: solids; `box`: the part's own
    before (a cut), or anything as large as the tools (a join)."""
    solids = [(inside_solid.Inside(solid), shape_box.roomy(solid)) for solid in result.Solids]
    for tool in tools[:MOST_TOOLS]:
        for point in places(tool, box, count, tries):
            held = any(own.isInside(point) and solid.holds(point, 1e-6, not cut) for solid, own in solids)
            if held == cut:
                return True
    return False


def _new_faces(result, base):
    """(the faces of `result` that `base` does not have, those of `base` that are gone)"""
    before = {face.hashCode(): face for face in base.Faces}
    return [face for face in result.Faces if before.pop(face.hashCode(), None) is None], before


def _on(face):
    """A place on `face`, off its edges, or None."""
    u0, u1, v0, v1 = face.ParameterRange
    for across, along in MIDDLES:
        u, v = u0 + (u1 - u0) * across, v0 + (v1 - v0) * along
        if face.isPartOfDomain(u, v):
            return face.valueAt(u, v)
    return None


def misplaced(result, base, tools, cut):
    """Does a face that the step made lie inside a tool or outside the part it was cut from (joined: inside either of the
    two, or on neither)?"""
    if len(tools) > MOST_TOOLS:
        return False
    was, took = ([(inside_solid.Inside(solid), shape_box.roomy(solid)) for solid in solids] for solids in (base.Solids, tools))

    def within(solids, point, on):
        return any(box.isInside(point) and solid.holds(point, DEEP, on) for solid, box in solids)

    def on_a_face(solids, point):
        # (asked before it counts: a place on the side of a cut letter was deep inside the letter, said OpenCASCADE)
        spot = Part.Vertex(point)
        return any(face.distToShape(spot)[0] < DEEP for solid in solids for face in solid.Faces)

    for face in _new_faces(result, base)[0][:MOST_LOOKED]:
        point = _on(face)
        if point is not None:
            inside = [solids for solids, asked in ((tools, took), (base.Solids, was)) if (asked is took or not cut) and within(asked, point, False)]
            if inside and not on_a_face([solid for solids in inside for solid in solids], point):
                return True
            if not within(was, point, True) and (cut or not within(took, point, True)):
                if not on_a_face(base.Solids if cut else base.Solids + tools, point):
                    return True
    return False


def broken(result, base):
    """Is a face that the step made or changed not valid, where those of `base` it was made from are?"""
    new, before = _new_faces(result, base)
    for face in new[:MOST_LOOKED]:
        if not face.isValid():
            return all(old.isValid() for old in before.values())
    return False


def loose(result, base):
    """Did the step leave a corner or an edge that is only known roughly, where `base` had none like it?"""
    return _loosest(result) > max(ROUGH, 1.01 * _loosest(base))


def settle(obj):
    """How the step `obj` was put right ("" when nothing was wrong with it)."""
    how = _settle(obj)
    if not obj.Shape.isNull():
        _LEFT[(obj.Document.Name, obj.Name)] = _loosest(obj.Shape)
    return how


def forget(document):
    """The design of this name is closed."""
    for key in [key for key in _LEFT if key[0] == document]:
        del _LEFT[key]


def _settle(obj):
    cut = obj.TypeId in CUTS
    if not (cut or obj.TypeId in JOINS) or (obj.Document.Name, obj.Name) in _busy or "Invalid" in obj.State:
        return ""
    base = getattr(obj, "BaseFeature", None)
    if base is None or base.Shape.isNull() or obj.Shape.isNull() or getattr(obj, "Suppressed", False):
        return ""
    tool = getattr(obj, "AddSubShape", None)
    if tool is None or tool.isNull() or obj.Shape.countElement("Face") > MOST_FACES:
        return ""
    from . import pattern

    tool = pattern.add_sub_shape(obj)  # (where it is in the body: FreeCAD keeps it in the step's own directions)
    tools = tool.Solids
    box = base.Shape.BoundBox if cut else tool.BoundBox
    if not tools:
        return ""
    key = (obj.Document.Name, obj.Name)
    if _loosest(obj.Shape) > ROUGH:
        _busy.add(key)
        try:
            _undamaged(base)
        finally:
            _busy.discard(key)
    wrong = left_wrong(obj.Shape, tools, box, cut)
    bad = wrong or broken(obj.Shape, base.Shape) or misplaced(obj.Shape, base.Shape, tools, cut)
    if not (bad or loose(obj.Shape, base.Shape)):
        return ""
    if not base.Shape.isValid():
        return ""
    _busy.add(key)
    try:
        return _again(obj, base, tools, box, cut, wrong, bad)
    finally:
        _busy.discard(key)


def _again(obj, base, tools, box, cut, wrong, bad):
    """(bad: not only `loose`, which nobody needs to hear of when it cannot be helped)"""
    step, base = base, base.Shape
    before, fuzzy = obj.Shape, getattr(obj, "FuzzyTolerance", None)
    did = abs(before.Volume - base.Volume) if wrong else 0.0
    if fuzzy is not None:
        rough, tried = _loosest(before) > ROUGH, False
        for value in FUZZY:
            if rough and not _helps(value, base, tools, box, cut, did):
                continue  # (FreeCAD's own compute would make a corner of the steps before rough once more)
            tried = True
            obj.FuzzyTolerance = value
            obj.recompute()
            if "Invalid" not in obj.State and _right(obj.Shape, base, tools, box, cut, did):
                return "with a tolerance of %g mm" % value  # no-tr
        if tried:
            obj.FuzzyTolerance = fuzzy
            obj.recompute()
            if rough:
                _undamaged(step)
                base = step.Shape
    how, right = repaired(base, tools, cut, obj.Label, did, quiet=not bad)
    if right is None:
        return ""
    from . import merge_faces, pattern

    if getattr(obj, "Refine", False):
        right = merge_faces.refined(right)
    solids, place = right.Solids, obj.Placement
    new = (solids[0] if len(solids) == 1 else right).copy()
    new.Placement = place.inverse().multiply(new.Placement)
    new = pattern._baked(new)
    new.Placement = place  # (its own directions stay what they were)
    obj.Shape = new
    if abs(obj.Shape.Volume - right.Volume) > 1e-6 * abs(right.Volume):
        obj.Shape = before
        return ""
    obj.purgeTouched()
    return how


def _undamaged(step):
    """Computes `step` and those before it anew when they hold a corner that they did not make so rough: a later step's
    merge did it, to the corner they share."""
    rough = []
    while step is not None and not step.Shape.isNull():
        loosest = _loosest(step.Shape)
        if loosest <= ROUGH or loosest <= 1.01 * _LEFT.get((step.Document.Name, step.Name), 0.0):
            break
        rough.append(step)
        step = getattr(step, "BaseFeature", None)
    for step in reversed(rough):
        step.recompute()
        step.purgeTouched()
        _LEFT[(step.Document.Name, step.Name)] = _loosest(step.Shape)


def _helps(value, base, tools, box, cut, did):
    """Is the step right with this tolerance? Tried on a copy."""
    try:
        whole = base.copy()
        return _right(whole.cut(tools, value) if cut else whole.fuse(tools, value), base, tools, box, cut, did)
    except Exception:
        return False


def _right(result, base, tools, box, cut, did):
    """Is it whole, does it hold what it should, and more than the wrong step, whose change was `did`? (What a boolean
    leaves out makes it change less.)"""
    return _changed_enough(result, base, tools, cut, did) and _sound(result, base, tools, box, cut)


def _change(result, base, cut):
    return (base.Volume - result.Volume) * (1 if cut else -1)


def _changed_enough(result, base, tools, cut, did):
    if result.isNull() or not result.Solids:
        return False
    return did * (1 + SAME) < _change(result, base, cut) <= sum(tool.Volume for tool in tools) * (1 + 1e-4)


def _loosest(shape):
    """How roughly its corners and edges are known, at worst (mm)."""
    return shape.getTolerance(1)


def _sound(result, base, tools, box, cut):
    if result.isNull() or not result.Solids or not result.isValid():
        return False
    if _loosest(result) > max(LOOSE, _loosest(base)):
        return False
    return not (left_wrong(result, tools, box, cut, CLOSER, 4 * CLOSER) or misplaced(result, base, tools, cut))


def _halves(tool, turn):
    """The solid `tool` split lengthwise, along the axis of its round wall (its longest side where it has none): that cut
    right at every angle where the whole round wall took nothing. `turn`: the angle, in degrees."""
    import Part

    walls = [face for face in tool.Faces if type(face.Surface).__name__ in ("Cylinder", "Cone")]
    if walls:
        surface = max(walls, key=lambda face: face.Area).Surface
        axis, at = App.Vector(surface.Axis), App.Vector(surface.Center)
    else:
        size = [getattr(tool.BoundBox, k + "Length") for k in "XYZ"]
        axis, at = App.Vector(*(float(k == size.index(max(size))) for k in range(3))), tool.BoundBox.Center
    across = App.Rotation(axis, turn).multVec(App.Rotation(App.Vector(0, 0, 1), axis).multVec(App.Vector(1, 0, 0)))
    reach = 2.0 * (tool.BoundBox.DiagonalLength + (at - tool.BoundBox.Center).Length)
    knife = Part.Plane(at, across).toShape(-reach, reach, -reach, reach)
    return tool.generalFuse([knife])[0].Solids


def _ways(tool):
    yield ONE_BY_ONE, [tool]
    for turn in TURNS:
        yield HALVES, _halves(tool, turn)
    if any(isinstance(face.Surface, Part.Cone) for face in tool.Faces):
        for turn in (None, *TURNS[:4]):
            pieces = [tool] if turn is None else _halves(tool, turn)
            yield FREE_FORM, [_free_form_cones(piece) for piece in pieces]


def _free_form_cones(tool):
    """`tool` with its cones as free-form faces of the same shape (its cylinders stay what they are: a hole's wall)."""
    faces = [face.toNurbs().Faces[0] if isinstance(face.Surface, Part.Cone) else face for face in tool.Faces]
    whole = Part.Compound([face.copy() for face in faces])
    whole.sewShape(1e-6)
    solid = Part.Solid(whole.Shells[0])
    return solid if solid.Volume > 0 else solid.reversed()


def repaired(base, tools, cut, label="", did=0.0, quiet=False):
    """(how, the shape) of `base` with the solids `tools` cut away or joined on, ("", None) when no way is right (and a
    word about it, unless `quiet`)."""
    from . import warn

    result, work, hows = base, _Work(), []
    for tool in tools:
        how, result = _agreed(result, tool, cut, work)
        if result is None:
            break
        hows.append(how)
    if result is not None and _changed_enough(result, base, tools, cut, did):
        return next((how for how in (FREE_FORM, HALVES) if how in hows), ONE_BY_ONE), result
    if not quiet:
        warn("%s: OpenCASCADE got a part of it wrong, and no other way of making it is sure" % (label or "a cut"))
    return "", None


class _Work:
    """What is left of WORK."""

    def __init__(self):
        self.left, self.end = WORK, time.perf_counter() + SPEND_S

    def another(self, part):
        """May one more way be tried on `part`?"""
        self.left -= A_WAY + part.countElement("Face")
        return self.left >= 0 and time.perf_counter() < self.end


def _agreed(base, tool, cut, work):
    """(how, the shape) of `base` with this one solid cut away or joined on: the first of two ways that come to the same."""
    box, found = base.BoundBox, []
    if not cut:
        box.add(tool.BoundBox)
    for how, pieces in _ways(tool):
        if not work.another(base):
            break
        try:
            result = base
            for piece in pieces:
                result = result.cut(piece) if cut else result.fuse(piece)
            if not _sound(result, base, [tool], box, cut):
                continue
        except Exception:
            continue
        change = _change(result, base, cut)
        if not -1e-6 * tool.Volume <= change <= tool.Volume * (1 + 1e-4):
            continue
        for how_before, before, change_before in found:
            if abs(change - change_before) <= SAME * max(abs(change), abs(change_before)) + 1e-9 * tool.Volume:
                return how_before, before
        found.append((how, result, change))
    return "", None
