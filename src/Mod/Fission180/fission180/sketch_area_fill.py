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

MAX_EDGES = 400  # larger sketches are left as FreeCAD made them (time)
TOL = 1e-6
# A sketch whose areas FreeCAD's area maker could not make at all (its wire joiner gave up:
# three rectangles drawn side by side in an L, 2026-12-18): Fission 180 makes them all from
# then on, and FreeCAD is no longer asked (MakeInternals off), so its "Condition failed" and
# "Failed to make face for sketch" lines are not printed on every recompute of it.
OWN = "Fission180Areas"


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


def missing_areas(sketch):
    """The faces (sketch coordinates) of the areas the sketch's curves close that its
    InternalShape lacks; [] when FreeCAD made them all (or on any doubt)."""
    from . import sketch_regions

    edges = sketch_regions.sketch_edges(sketch)
    if not edges or len(edges) > MAX_EDGES:
        return []
    shape = sketch.InternalShape
    have = [] if shape.isNull() else list(shape.Faces)
    # (wave 8, ai-speed) each area's box first: a face holds a point only when its box, grown
    # by TOL, does; the exact test of every face against every area took 2 s per compute of
    # a sketch of 320 circles (and create_sketch computes it several times)
    boxes = []
    for h in have:
        box = h.BoundBox
        box.enlarge(10 * TOL)
        boxes.append((h, box))
    found = []
    for face in sketch_regions.regions(edges):
        point = sketch_regions.inner_point(face)
        if point is None:
            continue
        if not any(box.isInside(point) and h.isInside(point, TOL, True) for h, box in boxes):
            found.append(face)
    return found


def complete(sketch):
    """Add the areas FreeCAD did not make to the sketch's InternalShape. Returns how many
    were added. The sketch is not marked as changed by it."""
    import Part

    own = own_areas(sketch)
    if not own and not getattr(sketch, "MakeInternals", False):
        return 0
    state = getattr(sketch, "State", [])
    if "Invalid" in state or "Error" in state:
        return 0
    missing = missing_areas(sketch)
    if not missing:
        return 0
    touched = "Touched" in state
    shape = sketch.InternalShape
    if not own and (shape.isNull() or not shape.Faces):
        _take_over(sketch)  # (FreeCAD gave up on all of it: it is not asked again)
    sketch.InternalShape = Part.Compound(([] if shape.isNull() else [shape]) + missing)
    if not touched:
        sketch.purgeTouched()
    return len(missing)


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


class Filler:
    """Document observer: completes every sketch's areas right after FreeCAD computed it,
    before the steps that use them are computed; a sketch whose lines lie over each other
    gets its areas from Fission 180 before FreeCAD tries (overlapping_lines)."""

    def slotChangedObject(self, obj, prop):
        if prop != "Geometry":
            return
        try:
            if not obj.isDerivedFrom("Sketcher::SketchObject") or own_areas(obj):
                return
            if not getattr(obj, "MakeInternals", False) or len(obj.Geometry) > MAX_EDGES:
                return
            if overlapping_lines(obj):
                _take_over(obj)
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
            if obj.isDerivedFrom("Sketcher::SketchObject"):
                own = own_areas(obj)  # (then it makes all of them on every compute: no word)
                added = complete(obj)
                if added and not own:
                    from . import log

                    log(
                        "sketch areas: FreeCAD could not make %d area%s of %s; Fission 180 "
                        "added %s" % (added, "" if added == 1 else "s", obj.Label,
                                      "it" if added == 1 else "them")
                    )
        except Exception as exc:
            from . import warn

            warn("sketch areas of %s: %s" % (getattr(obj, "Label", "?"), exc))


_filler = {"observer": None}


def install():
    """Watch every document (once)."""
    if _filler["observer"] is None:
        _filler["observer"] = Filler()
        App.addDocumentObserver(_filler["observer"])
    try:  # the steps that use the areas follow them when their numbers change
        from . import sketch_area_id

        sketch_area_id.install()
    except Exception as exc:
        from . import warn

        warn("sketch areas: %s" % exc)
