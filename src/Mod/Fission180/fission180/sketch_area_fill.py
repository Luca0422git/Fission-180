# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch areas FreeCAD could not make, added by Fission 180.

FreeCAD 1.1.4 makes a sketch's areas ("InternalFaceN", its MakeInternals option) with a
wire joiner that gives up on some layouts and then makes no area at all: a line through
a circle inside a rectangle or on a face (Luca: a line across the face to find its
middle, a circle on it; Extrude then found nothing to pick and took the whole face), or
an arc ending tangent in the middle of a line. Fusion makes every closed area a profile.

Fission 180 already finds every area itself (sketch_regions, the sketch shading). Right
after FreeCAD computes a sketch, this module adds the areas FreeCAD left out to the
sketch's InternalShape. The areas FreeCAD made keep their numbers and come first, so
existing extrudes keep their profiles; Extrude, Revolve, Press Pull and the shading read
the added ones like FreeCAD's own. Nothing in the sketch itself changes, and the file
opens in FreeCAD without Fission 180 (the areas are saved with it).

No Qt: also used headless (the golden models), installed by extrude.ensure_regions.
"""

import FreeCAD as App

MAX_EDGES = 1000  # (0.4 s a compute) larger sketches are left as FreeCAD made them (time)
TOL = 1e-6
AREA_TOL = 1e-7  # mm2: as sketch_regions leaves out
# A sketch whose areas FreeCAD's area maker could not make at all (its wire joiner gave up:
# three rectangles drawn side by side in an L, 2026-12-18): Fission 180 makes them all from
# then on, and FreeCAD is no longer asked (MakeInternals off), so its "Condition failed" and
# "Failed to make face for sketch" lines are not printed on every recompute of it.
OWN = "Fission180Areas"
_JUST = set()  # (document, sketch) taken over for lines over each other, and not computed since


def own_areas(sketch):
    """True when Fission 180 makes all of this sketch's areas itself (OWN)."""
    return bool(getattr(sketch, OWN, False))


def _take_over(sketch):
    """FreeCAD made none of the sketch's areas and Fission 180 finds some: Fission 180 makes
    them from now on (OWN on, MakeInternals off). Its numbers stay: when FreeCAD makes none,
    the areas are Fission 180's, in its order, already."""
    if OWN not in sketch.PropertiesList:
        sketch.addProperty(
            "App::PropertyBool", OWN, "Fission180", "Fission 180 makes this sketch's areas", 0
        )
        sketch.setEditorMode(OWN, 2)
    setattr(sketch, OWN, True)
    sketch.MakeInternals = False


def _give_back(sketch):
    """The lines that lay over each other do no more, and the sketch was not computed in between: a line drawn along
    another one, which becomes one with it a moment later (sketch_infer). FreeCAD makes its areas as before; else they
    had no names from then on, and what is made from them was built at every change of the sketch."""
    _JUST.discard((sketch.Document.Name, sketch.Name))
    setattr(sketch, OWN, False)
    sketch.MakeInternals = True


def _boxed(faces):
    out = []
    for face in faces:
        box = face.BoundBox
        box.enlarge(10 * TOL)
        out.append((face, box))
    return out


def _holds(entry, point):
    face, box = entry
    return box.isInside(point) and face.isInside(point, TOL, True)


def _same_area(a, b):
    # (relative 1e-4: the area of a spline face cut into pieces differs from the whole
    # one's in the 6th digit)
    return abs(a - b) <= 1e-4 * max(a, b) + 1e-9


def _broken(face):
    """True for a face that is no area at all: nothing in it (left where two circles touch)
    or not a valid face (a spline that crosses itself: its area came out negative)."""
    try:
        return face.Area <= AREA_TOL or not face.isValid()
    except Exception:
        return True


_FOUND = {}  # (document, sketch) -> (what is drawn in it, the areas that encloses)


def _enclosed(sketch):
    """[(area, a point inside it)] of the sketch's curves, None when there are none or too many. Kept until a curve
    changes: a rebuild computes every sketch again, and this was the longest part of it after FreeCAD's own. Nothing
    is given these faces but copies: the steps make a shape they are given looser (sketch_tolerance)."""
    import hashlib

    from . import sketch_regions, sketch_ui

    try:
        drawn = hashlib.sha256()
        for prop in ("Geometry", "ExternalGeo"):  # (which are construction, and which projected ones count, is in these)
            content = sketch_ui._content(sketch, prop)
            drawn.update(b"%d " % len(content) + content)
        drawn = drawn.digest()
    except Exception as exc:
        from . import warn

        warn("the areas of %s are not kept: %s" % (sketch.Label, exc))
        drawn = None  # (then they are looked for each time)
    key = sketch.Document.Name, sketch.Name
    kept = _FOUND.get(key)
    if kept is None or drawn is None or kept[0] != drawn:
        edges = sketch_regions.sketch_edges(sketch)
        found = None
        if edges and len(edges) <= MAX_EDGES:
            found = [(face, sketch_regions.inner_point(face)) for face in sketch_regions.regions(edges)]
            found = [(face, point) for face, point in found if point is not None]
        kept = _FOUND[key] = (drawn, found)
    return kept[1]


def corrected_areas(sketch):
    """The sketch's areas (sketch coordinates) as they should be, or None when FreeCAD's
    (its InternalShape) are right or on any doubt. FreeCAD's areas keep their places
    (existing steps keep their numbers); after them come the areas FreeCAD left out. One of
    FreeCAD's that is wrong is mended in its place: a circle touching another from inside
    made the whole big disc (over the small one: Fusion's area is the crescent), and two
    circles touching from outside made each disc twice. A face that is no area (_broken) is
    left out. A FreeCAD area that does not
    consist of the areas Fission 180 finds (a doubt) is kept as it is."""
    regions = _enclosed(sketch)
    if not regions:
        return None
    shape = sketch.InternalShape
    have = [] if shape.isNull() else list(shape.Faces)
    # (wave 8, ai-speed) each area's box first: a face holds a point only when its box,
    # grown by TOL, does; the exact test of every face against every area took 2 s per
    # compute of a sketch of 320 circles (and create_sketch computes it several times)
    boxed = _boxed(have)
    inside = [[r for r, (_f, p) in enumerate(regions) if _holds(entry, p)] for entry in boxed]
    used, out, changed = set(), [], False
    for h, entry in enumerate(boxed):
        face = entry[0]
        found = inside[h]
        if len(found) == 1 and found[0] not in used and _same_area(
            face.Area, regions[found[0]][0].Area
        ):
            used.add(found[0])
            out.append(face)
            continue
        if _broken(face):
            changed = True  # (what it covers comes after the others)
            continue
        made_of = sum(regions[r][0].Area for r in found)
        if not found or not _same_area(face.Area, made_of):
            out.append(face)  # (not made of Fission 180's areas: left as FreeCAD made it)
            used.update(found)
            continue
        changed = True
        fresh = sorted((r for r in found if r not in used), key=lambda r: -regions[r][0].Area)
        if fresh:  # mended in its place: the largest area it covers that is not taken yet
            used.add(fresh[0])
            out.append(regions[fresh[0]][0].copy())
        # (else a copy of areas already there: left out)
    for r, (face, _p) in enumerate(regions):
        if r not in used:  # (an area FreeCAD left out)
            out.append(face.copy())
            changed = True
    return out if changed else None


def complete(sketch):
    """Add the areas FreeCAD did not make to the sketch's InternalShape, and mend the ones
    it made wrong (corrected_areas). Returns how many areas were added or mended. The
    sketch is not marked as changed by it."""
    import Part

    own = own_areas(sketch)
    if not own and not getattr(sketch, "MakeInternals", False):
        return 0
    state = getattr(sketch, "State", [])
    if "Invalid" in state or "Error" in state:
        return 0
    shape = sketch.InternalShape
    before = [] if shape.isNull() else list(shape.Faces)
    areas = corrected_areas(sketch)
    if areas is None:
        return 0
    touched = "Touched" in state
    if not own and not before:
        _take_over(sketch)  # (FreeCAD gave up on all of it: it is not asked again)
    sketch.InternalShape = Part.Compound(areas)
    if not touched:
        sketch.purgeTouched()
    kept = sum(1 for a in areas if any(a.isSame(b) for b in before))
    return max(1, len(areas) - kept)


def overlapping_lines(sketch):
    """True when two of the sketch's lines lie over each other along a piece of their length
    (a side two rectangles share, drawn twice): FreeCAD's area maker gives up on such sketches
    with an error in red ("Condition failed", then "Failed to make face for sketch"), and
    Fission 180 makes their areas instead (_take_over, before FreeCAD tries)."""
    import math

    import Part

    groups = {}
    for i, geo in enumerate(sketch.Geometry):
        if not isinstance(geo, Part.LineSegment):
            continue
        try:
            if sketch.getConstruction(i):
                continue
        except Exception:
            pass
        a, b = geo.StartPoint, geo.EndPoint
        d = b - a
        if d.Length < TOL:
            continue
        angle = math.atan2(d.y, d.x) % math.pi
        if angle > math.pi - 1e-9:
            angle = 0.0  # (a line drawn the other way: the same direction)
        n = App.Vector(-math.sin(angle), math.cos(angle), 0)
        u = App.Vector(math.cos(angle), math.sin(angle), 0)
        key = (round(angle, 6), round(a.dot(n), 5))
        lo, hi = sorted((a.dot(u), b.dot(u)))
        groups.setdefault(key, []).append((lo, hi))
    for spans in groups.values():
        spans.sort()
        reach = None
        for lo, hi in spans:
            if reach is not None and lo < reach - 1e-5:
                return True
            reach = hi if reach is None else max(reach, hi)
    return False


def _look_at_cut(obj):
    from . import cut_guard, log, warn

    try:
        how = cut_guard.settle(obj)
        if how:
            log("%s: OpenCASCADE got a part of it wrong or knew it only roughly; made once more, %s" % (obj.Label, how))
    except Exception as exc:
        warn("%s was not looked at: %s" % (getattr(obj, "Label", "a step"), exc))


def _look_at_pattern(obj):
    from . import log, pattern_guard, warn

    try:
        if pattern_guard.settle(obj):
            log("%s: FreeCAD left a part of a copy out; made once more by Fission 180" % obj.Label)
    except Exception as exc:
        warn("the copies of %s were not looked at: %s" % (getattr(obj, "Label", "a pattern"), exc))


class Filler:
    """Document observer: completes every sketch's areas right after FreeCAD computed it,
    before the steps that use them are computed; a sketch whose lines lie over each other
    gets its areas from Fission 180 before FreeCAD tries (overlapping_lines)."""

    slotChangedObjectProperties = ("Geometry",)

    def slotChangedObject(self, obj, prop):
        if prop != "Geometry":
            return
        try:
            if not obj.isDerivedFrom("Sketcher::SketchObject"):
                return
            key = obj.Document.Name, obj.Name
            if own_areas(obj):
                if key in _JUST and not obj.Document.Transacting and not overlapping_lines(obj):
                    _give_back(obj)
                return
            if not getattr(obj, "MakeInternals", False) or len(obj.Geometry) > MAX_EDGES:
                return
            if overlapping_lines(obj):
                _take_over(obj)
                _JUST.add(key)
                from . import log

                log(
                    "sketch areas: %s has lines drawn over each other, which FreeCAD's area "
                    "maker gives up on; Fission 180 makes its areas" % obj.Label
                )
        except Exception as exc:
            from . import warn

            warn("sketch areas of %s: %s" % (getattr(obj, "Label", "?"), exc))

    def slotRecomputedObject(self, obj):
        try:
            if obj.TypeId in ("PartDesign::Pad", "PartDesign::Pocket"):
                from . import refine_guard

                if refine_guard.settle(obj):
                    from . import log

                    log("%s: its flat pieces are not merged, that gave a solid with a fault in it" % obj.Label)
                _look_at_cut(obj)
                return
            if obj.TypeId in ("PartDesign::Hole", "PartDesign::Groove", "PartDesign::Revolution"):
                _look_at_cut(obj)
                return
            if obj.TypeId in ("PartDesign::LinearPattern", "PartDesign::PolarPattern", "PartDesign::Mirrored"):
                _look_at_pattern(obj)
                return
            if obj.isDerivedFrom("Sketcher::SketchObject"):
                _JUST.discard((obj.Document.Name, obj.Name))
                if "Fission180PartdownSketch" in obj.PropertiesList:
                    from .partdown import follow

                    try:
                        follow.refresh(obj)  # (its splines and offsets follow the parameters: before its areas)
                    except Exception as exc:  # (a note that cannot be read: the sketch has its areas all the same)
                        from . import warn

                        warn("%s does not follow the parameters: %s" % (obj.Label, exc))
                own = own_areas(obj)  # (then it makes all of them on every compute: no word)
                added = complete(obj)
                if added and not own:
                    from . import log

                    log(
                        "sketch areas: FreeCAD left out or got wrong %d area%s of %s; "
                        "Fission 180 made %s" % (added, "" if added == 1 else "s", obj.Label,
                                                 "it" if added == 1 else "them")
                    )
        except Exception as exc:
            from . import warn

            warn("the areas of %s: %s" % (getattr(obj, "Label", "?"), exc))

    def slotDeletedDocument(self, doc):
        from . import cut_guard

        cut_guard.forget(doc.Name)
        for key in [k for k in _FOUND if k[0] == doc.Name]:
            del _FOUND[key]
        _JUST.difference_update([k for k in _JUST if k[0] == doc.Name])


_filler = {"observer": None}


def install():
    """Watch every document (once)."""
    if _filler["observer"] is None:
        _filler["observer"] = Filler()
        App.addDocumentObserver(_filler["observer"])
        from . import sketch_tolerance

        sketch_tolerance.install()  # (after the filler: it looks at the areas as they are then)
    try:  # the steps that use the areas follow them when their numbers change
        from . import sketch_area_id

        sketch_area_id.install()
    except Exception as exc:
        from . import warn

        warn("sketch areas: %s" % exc)
