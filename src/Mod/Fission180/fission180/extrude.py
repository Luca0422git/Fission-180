# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Extrude on top of PartDesign. No GUI code: the Extrude command and the
golden-model builder both call this module, so they behave the same.

Profiles (what is extruded), a list of (object, sub-element):
  (sketch, "InternalFace2")   one closed region of a sketch, like a Fusion profile. A
                              circle inside a rectangle gives two regions (the ring and
                              the disc); crossing curves split regions too. FreeCAD makes
                              them when the sketch's MakeInternals is on (ensure_regions).
  (sketch, "")                the whole sketch (holes stay holes), as FreeCAD does
  (feature, "Face6")          a flat face of a body
  (sketch, "Edge3")           a sketch curve (thin extrude only: connected curves are one
                              open profile, and the wall follows it)

Options (dict, see DEFAULTS):
  operation    join | cut | intersect | new_body
  start        profile | offset | object      (+ start_offset mm / start_object ref; an
               object start follows the object when an earlier step moves it: a hidden
               ExtrudeStart helper measures the offset on every recompute)
  direction    one_side | two_sides | symmetric
  extent       distance | to_object | all     (side 1; extent2 for side 2)
  distance     mm along the profile normal; negative goes the other way (one side, two
               sides). Symmetric: each side's length ("half") or the total ("whole"),
               see measurement.
  extent_object  (object, sub) where "to_object" ends: a face, a plane, a body or a point
  extend       To Object's Extend choice (Fusion): "face" To Selected Face (the face's surface
               extended, the default for a face), "adjacent" To Adjacent Faces (the face and
               the faces next to it, as they are: the extrusion follows the part's shape
               there), "body" To Body (where the extrusion first meets the body, the
               default for a body), "through" Through Body (on through the body to where
               it leaves it); "" = the default for the object; extend2 for side two
  object_offset  mm past the object along the extrusion (negative: stops short of it);
               object_offset2 for side two (Guess: Fusion measures it along the extrusion)
  taper        degrees, positive widens (Fusion: outward). Every wall leans away from the
               material, like a mold's draft: the holes of the profile narrow under a
               widening taper and widen under a narrowing one (Fusion)
  hole_taper   "fusion" (that rule: every extrude made since 2026-12-17) or "legacy" (the
               holes as they went before: FreeCAD's Pad tapers them "same as outer"); read()
               gives an old extrude "legacy", so editing it keeps its shape
  distance2 / extent2 / extent_object2 / taper2   the second side (two_sides)
  signed_sides  True (the dialog): with Two Sides each distance has its own way, side one along
               the normal, side two against it, a negative one the other way: 10 and -5 is the
               slab from 5 to 10. False (scripts, the AI tools, an extrude made before
               2026-12-21): side two always goes away from side one, whatever its sign
  flip         extent "all": go against the profile normal
  thin         Fusion's Thin Extrude: a wall along the profile's outline (closed areas,
               flat faces) or along open sketch curves, instead of the filled profile
  wall_location  side1 | center | side2: where the wall lies against the outline (side1:
               into a closed profile, on the left of an open curve), wall_thickness its
               thickness (mm); wall_location2 / wall_thickness2 for side two (two_sides)
  apart        a Join that touches nothing yet stays in the body as a piece of its own (a
               converted design whose later step ties the pieces together), instead of a new body
  expressions  {"distance" | "distance2" | "taper" | "taper2": "width * 2"}: values typed as
               a formula of parameters (Fusion's fields take "width", "width*2"); they
               become expressions on the feature, so it follows the parameters
  bodies       the bodies a Join, Cut or Intersect acts on (the dialog's "Bodies to Cut"
               row): a list of bodies, "auto" (every body the extrusion passes through,
               see touched_bodies), or None (an existing extrude keeps its own list; a new
               one acts on the profile's body only, as the first version did)

What is built:
  join / cut     a PartDesign Pad / Pocket in the body the profile belongs to
  new_body       a new PartDesign Body holding a Pad (the first solid of an empty body is
                 simply a Pad there: that already is a new body)
  intersect      Fission 180's ExtrudeFeature: the body keeps what lies inside the extrusion
  thin, tapers PartDesign cannot build (up to an object or a body, a join through All)
                 Fission 180's ExtrudeFeature too, which then joins, cuts or intersects
A hidden PartDesign SubShapeBinder carries the profile into the feature when FreeCAD
cannot link it directly: a start offset, profiles from several sketches, or a profile
in another body. Fusion-only choices (start, measurement, operation, original picks)
are stored as JSON in the feature's hidden "Fission180Extrude" property, so editing the
extrude from the timeline offers them again.

Several bodies (Fusion's extrude acts on every body it passes through, one timeline step):
the feature above is the "lead", in the profile's body when that body takes part, else in
the oldest one that does. Every other body gets a hidden "follower" step that the lead
drives (Fission180Role "ExtrudeFollower", never a timeline step of its own):
  cut / intersect  an ExtrudeFollower (below) that cuts that body with the lead's
                   extrusion, or keeps only what lies inside it
  join             one CombineFeature right after the lead that merges the other bodies
                   into the lead's body; they are then used up (hidden), like Combine's
                   tools
A Join that touches no body at all makes a new body (Fusion). Followers link the lead
("Source"), so edits, formulas and reopened files flow through it.
"""

import json

import FreeCAD as App
from . import merge_faces, stood
from .bodies import has_result, opened, set_shape
from .i18n import known_text, tfmt, tjoin, tr, trn

OPERATIONS = ("join", "cut", "intersect", "new_body", "new_component")
DIRECTIONS = ("one_side", "two_sides", "symmetric")
EXTENTS = ("distance", "to_object", "all")
STARTS = ("profile", "offset", "object")
MEASUREMENTS = ("half", "whole")
EXTENDS = ("face", "adjacent", "body", "through")
# Fission 180's own feature stores the Extend choice as one of these (feature enum).
EXTEND_NAMES = {
    "face": "Selected",
    "adjacent": "Adjacent",
    "body": "Selected",
    "through": "Through",
}
WALL_LOCATIONS = ("side1", "center", "side2")
WALL_NAMES = {"side1": "Side 1", "center": "Center", "side2": "Side 2"}  # feature enum

DEFAULTS = {
    "operation": "join",
    "start": "profile",
    "start_offset": 0.0,
    "start_object": None,
    "direction": "one_side",
    "extent": "distance",
    "distance": 10.0,
    "extent_object": None,
    "extend": "",
    "object_offset": 0.0,
    "taper": 0.0,
    "extent2": "distance",
    "distance2": 10.0,
    "signed_sides": False,
    "extent_object2": None,
    "extend2": "",
    "object_offset2": 0.0,
    "taper2": 0.0,
    "measurement": "whole",
    "flip": False,
    "bodies": None,
    "thin": False,
    "wall_location": "side1",
    "wall_thickness": 1.0,
    "wall_location2": "side1",
    "wall_thickness2": 1.0,
    "hole_taper": "fusion",
}
HOLE_TAPERS = ("fusion", "legacy")
# Fission 180's own feature's HoleTaper property (a file without it: "Legacy")
HOLE_TAPER_NAMES = {"legacy": "Legacy", "fusion": "Fusion"}

META = "Fission180Extrude"
ROLE = "Fission180Role"
FOLLOWER_ROLE = "ExtrudeFollower"  # hidden steps a multi-body extrude drives
INTERSECT_TYPE = "PartDesign::FeaturePython"
PLANE_TYPES = ("App::Plane", "PartDesign::Plane")
Z = App.Vector(0, 0, 1)
TOL = 1e-7


class ExtrudeError(ValueError):
    """The extrude cannot be built as asked; the message says why and what to do."""


class NeedsPick(ExtrudeError):
    """A selection box (To Object, Start: Object) waits for its click: not a mistake, the
    dialog shows it as a hint and keeps the last preview, like Fusion."""


# -- profiles -------------------------------------------------------------------------
def is_sketch(obj):
    return obj is not None and obj.isDerivedFrom("Sketcher::SketchObject")


def is_text(obj):
    """A sketch text (text.py): one profile made of all its letters."""
    return obj is not None and getattr(obj, "Fission180Type", "") == "SketchText"


def ensure_regions(sketch):
    """Turn on the sketch's regions (FreeCAD's MakeInternals): every closed area becomes
    an "InternalFaceN" that a Pad can use as its profile."""
    from . import preview, sketch_area_fill

    sketch_area_fill.install()  # the areas FreeCAD cannot make are added after its compute
    if sketch_area_fill.own_areas(sketch):
        if sketch.InternalShape.isNull():
            with preview.quiet():
                sketch.recompute()  # (Fission 180 makes this sketch's areas: after its compute)
        return
    if not sketch.MakeInternals:
        sketch.MakeInternals = True
        with preview.quiet():  # a sketch FreeCAD cannot make areas from just has none
            sketch.recompute()
        _remember_empty(sketch)
    elif "Touched" in sketch.State and _being_edited(sketch):
        # A sketch open for editing with changes: FreeCAD makes its areas when it is
        # recomputed (Finish Sketch), so they would be the ones from before the changes.
        # (Fission 180 turns the areas on for every new sketch, so the recompute above no
        # longer does this the first time a sketch is looked at.) Only an open sketch:
        # recomputing a touched sketch inside a dialog's undo step threw away the Redo
        # list (sweep_loft_qa_sweep P4).
        with preview.quiet():
            sketch.recompute()
        _remember_empty(sketch)
    elif sketch.InternalShape.isNull() and not sketch.Shape.isNull():
        # A sketch with no closed area (a path, a rib line) never gets an InternalShape: it
        # was recomputed every time a dialog looked for areas, and inside a dialog's undo
        # step that recompute threw away the Redo list (sweep_loft_qa_sweep P4).
        stamp = _stamp(sketch)
        if stamp is not None and _EMPTY.get((sketch.Document.Name, sketch.Name)) == stamp:
            return
        with preview.quiet():
            sketch.recompute()
        _remember_empty(sketch)


_EMPTY = {}  # (document, sketch) -> stamp of a sketch shape that has no closed area


def _being_edited(sketch):
    """True if the sketch is open for editing (only with a GUI; never headless)."""
    try:
        import FreeCADGui as Gui

        gdoc = Gui.getDocument(sketch.Document.Name)
        edit = gdoc.getInEdit() if gdoc is not None else None
        return edit is not None and edit.Object is sketch
    except Exception:
        return False


def _stamp(sketch):
    try:
        from . import shape_id

        return shape_id.of(sketch.Shape)
    except Exception:
        return None


def _remember_empty(sketch):
    try:
        if sketch.InternalShape.isNull():
            _EMPTY[(sketch.Document.Name, sketch.Name)] = _stamp(sketch)
    except Exception:
        pass


def regions(sketch):
    """[(sub-element, face in global coordinates)] for every closed region of a sketch."""
    ensure_regions(sketch)
    placement = stood.place_of(sketch)
    found = []
    for i, face in enumerate(sketch.InternalShape.Faces, start=1):
        face = face.copy()
        face.Placement = placement.multiply(face.Placement)
        found.append(("InternalFace%d" % i, face))
    return found


def areas_unchanged(sketch):
    """The faces of a sketch's closed areas, where they lie, without changing the sketch: the
    ones it has, else worked out from its curves. (regions() computes a sketch that has none
    again, and everything built on it with the next recompute: only for a command that uses
    the areas, not for one that reads the design.)"""
    from . import sketch_area_fill, sketch_regions

    made = getattr(sketch, "InternalShape", None)
    on = getattr(sketch, "MakeInternals", True) or sketch_area_fill.own_areas(sketch)
    if on and made is not None and not made.isNull():
        return [face for _sub, face in regions(sketch)]
    found = sketch_regions.sketch_regions(sketch)
    for face in found:
        face.Placement = stood.place_of(sketch).multiply(face.Placement)
    return found


def forget(doc_name):
    """A design closed: what was kept of its sketches' areas goes (with the shapes held)."""
    for store in (_EMPTY, _FACE_AREAS, _SLIVERS):
        for key in [k for k in store if k[0] == doc_name]:
            store.pop(key, None)


_FACE_AREAS = {}  # (document, sketch) -> (shape stamp, {"InternalFaceN"})


def face_areas(sketch):
    """{"InternalFaceN"} of the sketch's areas that only its projected edges bound (the
    face it lies on, sketch_regions.face_areas): they are left to the face."""
    try:
        if sketch.InternalShape.isNull():
            return set()
        from . import shape_id

        key = (sketch.Document.Name, sketch.Name)
        stamp = (_stamp(sketch), shape_id.of(sketch.InternalShape))
        cached = _FACE_AREAS.get(key)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        from . import sketch_regions

        faces = list(sketch.InternalShape.Faces)
        found = {"InternalFace%d" % (i + 1) for i in sketch_regions.face_areas(sketch, faces)}
        _FACE_AREAS[key] = (stamp, found)
        return found
    except Exception:
        return set()


_SLIVERS = {}  # (document, sketch) -> (shape stamp, {"InternalFaceN"})


def sliver_areas(sketch):
    """{"InternalFaceN"} of the sketch's areas that are no profile: slivers of next to no
    area, left where pattern copies or tangent curves lie on each other (the book's
    carabiner offered 27 "regions", many of them slivers). They keep their numbers (an old
    step may name one); they are only never offered (sketch_area_id_core.slivers)."""
    try:
        if sketch.InternalShape.isNull():
            return set()
        from . import shape_id

        key = (sketch.Document.Name, sketch.Name)
        stamp = (_stamp(sketch), shape_id.of(sketch.InternalShape))
        cached = _SLIVERS.get(key)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        from . import sketch_area_id_core

        faces = list(sketch.InternalShape.Faces)
        thin = sketch_area_id_core.slivers(
            [f.Area for f in faces], [f.OuterWire.Length for f in faces]
        )
        found = {"InternalFace%d" % (i + 1) for i in thin}
        _SLIVERS[key] = (stamp, found)
        return found
    except Exception:
        return set()


def profile_regions(sketch):
    """regions() without the areas only the face's projected edges bound (face_areas) and
    without slivers (sliver_areas): the profiles a click or an automatic pick offers."""
    own = face_areas(sketch) | sliver_areas(sketch)
    return [(sub, face) for sub, face in regions(sketch) if sub not in own]


def taken_by_itself(sketch):
    """The areas ("InternalFaceN") Extrude / Revolve take by themselves from a sketch, or
    []: its one area; with the face's edges projected (Auto project), the areas inside the
    one area the sketch's own curves close (a rectangle drawn from a face's edge, a disc
    on a face, a rectangle over a rim split by its inner edges: what was drawn, as without
    the projected edges), else its one area that is a profile (profile_regions)."""
    named = regions(sketch)
    if len(named) > 1:
        from . import sketch_regions

        local = list(sketch.InternalShape.Faces)
        drawn = sketch_regions.drawn_regions(sketch, local) if len(local) == len(named) else []
        if drawn:
            return [named[i][0] for i in drawn]
        # (a hole of the face is a profile to click, never one taken without a click)
        own = set(sketch_regions.face_areas(sketch, local, holes=True)) if local else set()
        left = {"InternalFace%d" % (i + 1) for i in own}
        named = [r for r in profile_regions(sketch) if r[0] not in left]
    return [named[0][0]] if len(named) == 1 else []


def lost_area(sketch):
    """How much area (mm^2) the sketch's curves close that FreeCAD's own areas
    ("InternalFaceN") leave out: FreeCAD 1.1.4 makes no area where an arc ends tangent on
    the middle of a line (a rectangle drawn over a projected rounded outline), while the
    sketch's shading (sketch_regions) shows it. 0.0 when they agree or on any doubt."""
    try:
        from . import sketch_regions

        if not sketch.MakeInternals or sketch.InternalShape.isNull():
            return 0.0
        made = sum(f.Area for f in sketch.InternalShape.Faces)
        closed = sum(f.Area for f in sketch_regions.sketch_regions(sketch))
        return max(0.0, closed - made) if closed - made > 1e-6 * max(1.0, closed) else 0.0
    except Exception:
        return 0.0


def normalize(profile):
    """Profiles in the list form [(obj, sub), ...] from the forms callers use."""
    if profile is None:
        return []
    items = profile if isinstance(profile, list) else [profile]
    found, seen = [], set()
    for item in items:
        if isinstance(item, tuple):
            obj, subs = item[0], item[1] if len(item) > 1 else ""
            subs = [subs] if isinstance(subs, str) else (list(subs) or [""])
        else:
            obj, subs = item, [""]
        for sub in subs:
            key = (obj.Name, sub)
            if key not in seen:
                seen.add(key)
                found.append((obj, sub))
    return found


def key(profile):
    return (profile[0].Name, profile[1])


def owner_body(obj):
    if obj is None:
        return None
    if obj.TypeId == "PartDesign::Body":
        return obj
    parent = obj.getParentGeoFeatureGroup()
    while parent is not None and parent.TypeId != "PartDesign::Body":
        parent = parent.getParentGeoFeatureGroup()
    return parent


_WHOLE_FACES = {}  # (document, sketch) -> (sketch shape, its faces): the last few asked
WHOLE_FACES_KEPT = 8


def _faces_of_loops(wires):
    """The faces of a whole sketch's closed loops: a loop inside another is a hole in it, and so
    on (FreeCAD's Bullseye face maker, as its Pad does). Loops that cross are one area together
    (two overlapping squares): Bullseye takes the second for a hole of the first when it starts
    inside it, and an extrude of them was empty."""
    import Part

    right = _crossing_areas(wires)
    if right is not None:
        return right
    return list(Part.makeFace(wires, "Part::FaceMakerBullseye").Faces)


def _crossing_areas(wires):
    """The faces of loops that cross where Bullseye gets them wrong, else None."""
    import Part

    if len(wires) < 2:
        return None
    groups = _crossing_groups(wires)
    if len(groups) == len(wires):
        return None
    right = _nested_areas(groups)
    try:
        made = Part.makeFace(wires, "Part::FaceMakerBullseye").Faces
        area = (made[0].multiFuse(made[1:]) if len(made) > 1 else made[0]).Area
        if abs(area - sum(f.Area for f in right)) < 1e-6 * max(1.0, area):
            return None
    except Exception:
        pass
    return right


def _crossing_groups(wires):
    """The loops in groups: those that cross each other (also through others) together."""
    import Part

    group = list(range(len(wires)))
    boxes = [w.BoundBox for w in wires]
    faces, points = {}, {}

    def sides(i, j):
        """(some of loop i is inside loop j, some is outside)"""
        if j not in faces:
            faces[j] = Part.Face(wires[j])
        if i not in points:
            points[i] = [p for e in wires[i].Edges for p in e.discretize(25)]
        inside = outside = False
        for p in points[i]:
            if faces[j].isInside(p, 1e-6, True):
                # (a point on the other loop, a shared side, is neither)
                inside = inside or Part.Vertex(p).distToShape(wires[j])[0] > 1e-5
            else:
                outside = outside or Part.Vertex(p).distToShape(wires[j])[0] > 1e-5
            if inside and outside:
                break
        return inside, outside

    for i in range(len(wires)):
        for j in range(i):
            if group[i] == group[j] or not boxes[i].intersect(boxes[j]):
                continue
            try:
                if wires[i].distToShape(wires[j])[0] > 1e-6:
                    continue
                if all(sides(i, j)) or all(sides(j, i)):
                    old, new = group[i], group[j]
                    group = [new if g == old else g for g in group]
            except Exception:
                continue
    return [[w for w, g in zip(wires, group) if g == k] for k in dict.fromkeys(group)]


def _nested_areas(groups):
    """The faces of groups of loops (_crossing_groups): each group's loops as one area, the
    groups inside it holes in it, the ones inside those areas again."""
    import Part

    areas = []
    for loops in groups:
        area = Part.Face(loops[0])
        if len(loops) > 1:
            area = merge_faces.refined(area.multiFuse([Part.Face(w) for w in loops[1:]]))
        areas.append(area)
    probes = [interior_point(max(a.Faces, key=lambda f: f.Area)) for a in areas]

    def holds(j, i):
        return areas[j].Area > areas[i].Area and any(
            f.isInside(probes[i], 1e-6, False) for f in areas[j].Faces
        )

    around = [{j for j in range(len(areas)) if holds(j, i)} for i in range(len(areas))]
    found = []
    for i, area in enumerate(areas):
        if len(around[i]) % 2:
            continue
        holes = [
            areas[k]
            for k in range(len(areas))
            if i in around[k] and len(around[k]) == len(around[i]) + 1
        ]
        found += (area.cut(holes) if holes else area).Faces
    return found


def _closed_by_a_hair(sketch):
    """The sketch's outlines that miss closing by a hair, closed (sketch_regions.bridges),
    placed as sketch.Shape is. Only its open lines are looked at: an outline that is closed
    already is not made a second time when a loose line nearly touches it."""
    import Part

    from . import sketch_regions

    try:
        back = sketch.Placement.inverse().toMatrix()
        edges = [
            e.transformed(back) for w in sketch.Shape.Wires if not w.isClosed() for e in w.Edges
        ]
        closing = sketch_regions.bridges(edges)
        if not closing:
            return []
        chains = [Part.Wire(chain) for chain in Part.sortEdges(edges + closing)]
        there = sketch.Placement.toMatrix()
        return [w.transformed(there) for w in chains if w.isClosed()]
    except Exception:
        return []


def has_open_line(sketch):
    """True when a curve of the sketch is on no closed outline: FreeCAD's own steps cannot
    take such a sketch whole."""
    try:
        return any(not w.isClosed() for w in sketch.Shape.Wires)
    except Exception:
        return False


def settle_whole(profiles):
    """The profiles with a whole sketch that has an open line in it (one beside the outline
    or across it, or an outline that misses closing by a hair) taken as the areas it covers:
    FreeCAD's steps fail on such a sketch taken whole ("Wire is not closed")."""
    found = []
    for obj, sub in profiles:
        areas = []
        if not sub and is_sketch(obj):
            try:
                if has_open_line(obj):
                    areas = [p for p in expand_whole([(obj, sub)]) if p[1]]
            except Exception:
                areas = []
        found += areas or [(obj, sub)]
    return found


def _whole_sketch_faces(sketch):
    """The faces of the sketch's closed wires (FreeCAD's Bullseye face maker). Kept per
    sketch shape: many tools ask again for the same sketch (a preview at every change), and
    making them takes seconds at a few hundred holes. Handed out as copies, as new as
    before (a caller may move them)."""
    shape = sketch.Shape
    try:
        key = (sketch.Document.Name, sketch.Name)
        kept = _WHOLE_FACES.get(key)
        if kept is not None and kept[0].isSame(shape):
            return [face.copy() for face in kept[1]]
    except Exception:
        key = None
    wires = [w for w in shape.Wires if w.isClosed()]
    if len(wires) < len(shape.Wires):
        wires += _closed_by_a_hair(sketch)
    if not wires:
        return []
    faces = _faces_of_loops(wires)
    if key is not None:
        _WHOLE_FACES.pop(key, None)
        while len(_WHOLE_FACES) >= WHOLE_FACES_KEPT:
            _WHOLE_FACES.pop(next(iter(_WHOLE_FACES)))  # (the oldest)
        _WHOLE_FACES[key] = (shape, [face.copy() for face in faces])
    return faces


def local_faces(obj, sub):
    """Faces of one profile in its body's coordinates."""
    if is_sketch(obj):
        if sub.startswith("Internal"):
            ensure_regions(obj)
        if not sub:
            return _whole_sketch_faces(obj)
    shape = obj.getSubObject(sub) if sub else obj.Shape
    if shape is None or shape.isNull():
        return []
    if not sub and not shape.Faces and getattr(obj, ROLE, "") == "ExtrudeProfile":
        return _binder_faces(shape)
    return list(shape.Faces)


def _binder_faces(shape):
    """The faces of a profile binder that carries its sketches' own lines (MakeFace off,
    _binder): made from its closed wires as a whole sketch's are."""
    wires = [w for w in shape.Wires if w.isClosed()]
    if not wires:
        return []
    return _faces_of_loops(wires)


def _to_global(shape, obj):
    body = owner_body(obj)
    alone = body is None or obj is body
    place = stood.loose_place(obj) if alone else stood.place_of(body)
    if alone and place.isIdentity():
        return shape
    shape = shape.copy()
    shape.Placement = place.multiply(shape.Placement)
    return shape


def global_faces(profiles):
    found = []
    for obj, sub in normalize(profiles):
        found += [_to_global(face, obj) for face in local_faces(obj, sub)]
    return found


# -- curves (thin extrude) --------------------------------------------------------------------
def is_curve(profile):
    """True for a sketch curve picked as a thin extrude's open profile."""
    obj, sub = profile
    return is_sketch(obj) and (sub or "").startswith("Edge")


def local_curves(obj, sub):
    """[(key, edge)] of one profile's curves in its body's coordinates: a sketch curve, or
    the loose curves a hidden profile binder carries (key orders them as drawn)."""
    if is_sketch(obj):
        if not (sub or "").startswith("Edge"):
            return []
        try:
            edge = obj.getSubObject(sub)
        except Exception:
            return []
        if edge is None or edge.isNull() or edge.ShapeType != "Edge":
            return []
        return [((obj.Name, int(sub[4:])), edge)]
    if sub or obj is None or getattr(obj, ROLE, "") != "ExtrudeProfile":
        return []
    shape = obj.Shape
    if shape.isNull():
        return []
    if shape.Faces:
        taken = [e for f in shape.Faces for e in f.Edges]
    else:  # (its sketches' own lines, MakeFace off: the closed loops are its areas)
        taken = [e for w in shape.Wires if w.isClosed() for e in w.Edges]
    free = [e for e in shape.Edges if not any(e.isSame(t) for t in taken)]
    return [((obj.Name, i), e) for i, e in enumerate(free)]


def chain_wires(keyed_edges):
    """Connected curves as wires, each running the way its first-drawn curve runs (so
    "Side 1", on the left of the curve, does not depend on the order of the picks)."""
    import Part

    edges = [e for _k, e in keyed_edges]
    if not edges:
        return []
    try:
        groups = Part.sortEdges(edges, 1e-6)
    except Exception:
        groups = [[e] for e in edges]
    wires = []
    for group in groups:
        try:
            wire = Part.Wire(group)
        except Exception:
            continue
        first = min(
            (k for k, e in keyed_edges if any(_same_edge(e, g) for g in group)),
            default=None,
        )
        drawn = next((e for k, e in keyed_edges if k == first), None)
        if drawn is not None and _runs_against(wire, drawn):
            wire = wire.reversed()
        wires.append(wire)
    return wires


def _same_edge(a, b):
    try:
        if a.isSame(b):
            return True
        u = (a.FirstParameter + a.LastParameter) / 2.0
        v = (b.FirstParameter + b.LastParameter) / 2.0
        return (a.valueAt(u) - b.valueAt(v)).Length < 1e-7 and abs(a.Length - b.Length) < 1e-7
    except Exception:
        return False


def _travel(edge, ordered=None):
    """The way `edge` runs at its middle (its orientation in a wire counts)."""
    mid = (edge.FirstParameter + edge.LastParameter) / 2.0
    tangent = edge.tangentAt(mid)
    if (ordered or edge).Orientation == "Reversed":
        tangent = tangent * -1.0
    return edge.valueAt(mid), tangent


def _runs_against(wire, drawn):
    point, way = _travel(drawn)
    for edge in wire.OrderedEdges:
        mid = (edge.FirstParameter + edge.LastParameter) / 2.0
        if (edge.valueAt(mid) - point).Length < 1e-6:
            return _travel(edge, edge)[1].dot(way) < 0
    return False


def global_wires(profiles):
    """The open curves of a thin extrude's profiles, chained, in global coordinates."""
    keyed = []
    for obj, sub in normalize(profiles):
        keyed += [(k, _to_global(e, obj)) for k, e in local_curves(obj, sub)]
    return chain_wires(keyed)


def section_faces(profiles, options):
    """The faces the extrusion starts from (global): the profile's areas and faces, or the
    walls of a thin extrude (side one's). A face whose outline passes through a corner twice
    (a whole sketch whose loops share a side) is its areas, as Fission 180's own extrude
    feature builds it (extrude_prism.unpinched)."""
    return [face for face, _band in section_walls(profiles, options)]


def section_walls(profiles, options):
    """[(face, band)] of section_faces: band None for a profile's face, else whether the thin
    wall follows a hole's loop (True) or not (False: the outline, an open curve)."""
    from . import extrude_prism

    faces = extrude_prism.unpinched(global_faces(profiles))
    if not options.get("thin"):
        return [(face, None) for face in faces]
    try:
        walls = extrude_prism.thin_walls(
            faces,
            global_wires(profiles),
            profile_normal(profiles),
            options["wall_location"],
            options["wall_thickness"],
        )
    except extrude_prism.PrismError as exc:
        raise ExtrudeError(str(exc))
    return [(w.face, bool(w.hole) and w.curve is None) for w in walls]


def profile_point(profiles):
    """A point on the profile: inside its first area or face, else the middle of its first
    curve (global)."""
    faces = global_faces(profiles)
    if faces:
        return interior_point(faces[0])
    wires = global_wires(profiles)
    if wires:
        edge = wires[0].OrderedEdges[0]
        return edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
    raise ExtrudeError(tr("The profile has no closed area to extrude."))


def face_normal(face):
    """Outward normal at the middle of a face (normalAt already handles Reversed faces)."""
    u0, u1, v0, v1 = face.ParameterRange
    return face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)


def interior_point(face):
    """A point inside the face (a ring's centre of mass is in its hole, that of an L can be on its very edge)."""
    import Part

    center = face.CenterOfMass
    try:
        if face.isInside(center, 1e-6, True):
            if Part.Compound(face.Edges).distToShape(Part.Vertex(center))[0] > 1e-4:
                return center
        u0, u1, v0, v1 = face.ParameterRange
        n = 20
        points, told = {}, {}
        for i in range(n + 1):
            for j in range(n + 1):
                points[(i, j)] = face.valueAt(
                    u0 + (u1 - u0) * i / float(n), v0 + (v1 - v0) * j / float(n)
                )

        def inside(key):
            known = told.get(key)
            if known is None:
                known = told[key] = key in points and bool(face.isInside(points[key], 1e-6, True))
            return known

        # The one nearest the middle (a ring: next to the hole), looked for from the middle
        # out: each isInside costs, and all 441 took 20 ms for each profile (3 s for the
        # Extrude dialog of a sketch with 130). Preferred: a sample whose neighbours are
        # inside too, clear of the edges.
        order = sorted(points, key=lambda k: ((points[k] - center).Length, k))
        around = ((1, 0), (-1, 0), (0, 1), (0, -1))
        for k in order:
            if inside(k) and all(inside((k[0] + a, k[1] + b)) for a, b in around):
                return points[k]
        for k in order:
            if inside(k):
                return points[k]
    except Exception:
        pass
    return center


# -- which way is "plus" on the Front plane ---------------------------------------------------
# Fusion's Front plane (XZ) looks the other way than FreeCAD's: its normal is +Y, away from
# someone looking at the front of the design (a sketch on it has x = X and y = -Z), FreeCAD's
# is -Y. So Fusion's "Extrude -6" of a sketch on the Front plane comes towards you (the book's
# Strandbeest: "towards you") and went away in Fission 180. A sketch that Extrude is used on
# for the first time gets the mark FRONT; from then on its extrudes count their distances
# Fusion's way. Sketches of designs made before (their extrudes were typed FreeCAD's way)
# have no mark and keep FreeCAD's.
FRONT = "Fission180FrontNormal"


def _support_objects(obj):
    for name in ("AttachmentSupport", "Support"):
        try:
            value = getattr(obj, name)
        except Exception:
            continue
        found = []
        for item in value or []:
            try:
                found.append(item[0] if isinstance(item, (tuple, list)) else item)
            except Exception:
                continue
        if found:
            return found
    return []


def is_front_plane(plane):
    """True for the origin's Front (XZ) plane, and for a construction plane made from it
    and parallel to it (an offset plane, also one made from such a plane), looking
    FreeCAD's way (-Y in its body). Fusion's Front plane looks the other way: what is
    built on such a plane counts its distances against the plane's own normal when it
    was made Fusion's way (a sketch: FRONT; a primitive, a coil, an offset plane: the
    "front" they note)."""
    try:
        obj, depth = plane, 0
        while depth < 6:
            if obj.TypeId == "App::Plane":
                return getattr(obj, "Role", "") == "XZ_Plane"
            if obj.TypeId not in ("PartDesign::Plane", "Part::DatumPlane"):
                return False
            normal = obj.Placement.Rotation.multVec(Z)
            if (normal - App.Vector(0, -1, 0)).Length > 1e-6:
                return False
            supports = _support_objects(obj)
            if not supports:
                return False
            obj = supports[0]
            depth += 1
    except Exception:
        return False
    return False


def from_behind(sketch):
    """True for a sketch that lies on a flat face of a body and looks the other way than the
    face: one drawn in an origin plane's axes (create_sketch with plane and face), on a face
    that looks against that plane."""
    try:
        if sketch.MapMode != "FlatFace" or len(sketch.AttachmentSupport) != 1:
            return False
        if not str(sketch.AttachmentSupport[0][1][0]).split(".")[-1].lstrip("?").startswith("Face"):
            return False
        return sketch.AttachmentOffset.Rotation.multVec(Z).z < -1.0 + 1e-9
    except Exception:
        return False


def on_front_plane(sketch):
    """True when the sketch lies on the origin's Front (XZ) plane or on a construction plane
    made from it and parallel to it (an offset plane), looking FreeCAD's way (-Y in its
    body); or on a face from behind, drawn in that plane's axes (from_behind, marked FRONT
    when it is made: it stays so when the face tilts)."""
    try:
        if from_behind(sketch):
            return getattr(sketch, FRONT, False) is True
        normal = sketch.Placement.Rotation.multVec(Z)
        if (normal - App.Vector(0, -1, 0)).Length > 1e-6:
            return False
        supports = _support_objects(sketch)
        return bool(supports) and is_front_plane(supports[0])
    except Exception:
        return False


def fusion_side(sketch):
    """-1.0 for a sketch on the Front plane that counts its extrudes Fusion's way (FRONT),
    else 1.0: what the sketch's own normal is multiplied by."""
    try:
        if getattr(sketch, FRONT, False) and on_front_plane(sketch):
            return -1.0
    except Exception:
        pass
    return 1.0


def adoptable(sketch, lead=None):
    """True when adopt_fusion_side would mark `sketch` now: a sketch on the Front plane, not
    marked yet, that no extrude, rib or web uses (`lead` does not count)."""
    try:
        if not is_sketch(sketch) or FRONT in sketch.PropertiesList:
            return False
        if not on_front_plane(sketch):
            return False
        for user in sketch.InList:
            if user is lead or user.TypeId == "PartDesign::Body":
                continue
            if is_extrude(user) or getattr(user, ROLE, "") == "ExtrudeProfile":
                return False  # an extrude (or its helper) already counts on its direction
            if getattr(user, "Fission180Type", "") in ("Rib", "Web"):
                return False  # a rib's One Side counts on it too (rib.plane_of)
        return True
    except Exception:
        return False


def new_extrude_side(sketch):
    """-1.0 when a positive distance of a NEW extrude of `sketch` (the dialog's, or an AI
    step of rules 6) goes against the sketch's own normal: a sketch on the Front plane that
    counts Fusion's way, or will once extruded (adoptable); else 1.0."""
    if fusion_side(sketch) < 0 or adoptable(sketch):
        return -1.0
    return 1.0


def adopt_fusion_side(sketch, lead=None):
    """Mark a sketch on the Front plane that no step uses yet (`lead`: the extrude or rib
    being made does not count): its extrudes, and the One Side of its ribs and webs, go
    Fusion's way from now on. True when marked."""
    try:
        if not adoptable(sketch, lead):
            return False
        mark_front(sketch)
        return True
    except Exception:
        return False


def mark_front(sketch):
    """Note that the sketch's distances count away from the front (+Y), as on Fusion's Front."""
    if FRONT not in sketch.PropertiesList:
        sketch.addProperty(
            "App::PropertyBool", FRONT, "Fission180", "Plus is away from the front, as in Fusion", 0
        )
        sketch.setEditorMode(FRONT, 2)
    touched = "Touched" in sketch.State
    setattr(sketch, FRONT, True)
    if not touched:
        sketch.purgeTouched()  # a note only: the sketch itself is the same


def profile_normal(profiles, local=False):
    """The Fusion extrude direction for distance > 0: the sketch's normal (turned round for
    a sketch on the Front plane that goes Fusion's way: fusion_side), or the outward
    normal of a picked body face. Global unless local=True (body coordinates)."""
    profiles = normalize(profiles)
    if not profiles:
        raise ExtrudeError(tr("Select a profile first."))
    obj, sub = profiles[0]
    if is_sketch(obj) or is_text(obj):
        placement = obj.Placement if local else stood.place_of(obj)
        normal = placement.Rotation.multVec(Z)
        side = fusion_side(obj) if is_sketch(obj) else 1.0
        return normal * side if side < 0 else normal
    faces = local_faces(obj, sub)
    if not faces:
        raise ExtrudeError(tr("The picked face no longer exists. Pick the profile again."))
    normal = face_normal(faces[0])
    if not local:
        body = owner_body(obj)
        if body is not None and body is not obj:
            normal = stood.place_of(body).Rotation.multVec(normal)
    return normal


def profile_frame(profiles):
    """(a point inside the first profile, its normal), global: where the arrow goes."""
    return profile_point(profiles), profile_normal(profiles)


def check_profiles(profiles, thin=False):
    """Raise ExtrudeError unless the profiles can be extruded together. A thin extrude also
    takes sketch curves (open profiles)."""
    profiles = normalize(profiles)
    if not profiles:
        raise ExtrudeError(tr("Select a profile: click inside a sketch area or on a flat face."))
    if not thin:
        profiles = settle_whole(profiles)
    normal = profile_normal(profiles)
    for obj, sub in profiles:
        if is_curve((obj, sub)):
            if not thin:
                raise ExtrudeError(
                    tr("A sketch curve is a profile of a thin extrude only. Choose Thin Extrude, "
                    "or click inside a closed area.")
                )
            if not local_curves(obj, sub):
                raise ExtrudeError(tr("A curve picked from {sketch} is gone. Pick it again.", sketch=obj.Label))
            own = stood.place_of(obj).Rotation.multVec(Z)
            if abs(abs(own.dot(normal)) - 1.0) > 1e-6:
                raise ExtrudeError(
                    tr("All profiles must lie in parallel planes. Extrude the others separately.")
                )
            continue
        faces = local_faces(obj, sub)
        if not faces:
            from .sketch_open_ends import no_area

            raise ExtrudeError(no_area(obj, "extrude"))
        for face in faces:
            if face.Surface.TypeId != "Part::GeomPlane":
                raise ExtrudeError(tr("Only flat faces can be extruded. Pick a flat face or a sketch."))
            n = _to_global(face, obj)
            if abs(abs(face_normal(n).dot(normal)) - 1.0) > 1e-6:
                raise ExtrudeError(
                    tr("All profiles must lie in parallel planes. Extrude the others separately.")
                )
    return profiles


def expand_whole(profiles):
    """Profiles with every "whole sketch" entry replaced by the sketch areas it covers
    (holes stay out), so a dialog can show and toggle them one by one."""
    from . import sketch_regions

    found = []
    for obj, sub in normalize(profiles):
        if not (is_sketch(obj) and sub == ""):
            found.append((obj, sub))
            continue
        try:
            from . import extrude_prism

            # (areas that share a side in one outline: a point in one of them read as outside,
            # and only one of two squares side by side was taken)
            whole = extrude_prism.unpinched(_whole_sketch_faces(obj))
            whole = [_to_global(f, obj) for f in whole]
            boxes = []  # (looked at first: isInside of every face for every area took longer)
            for w in whole:
                box = w.BoundBox
                box.enlarge(1e-3)
                boxes.append(box)
            for name, face in regions(obj):
                # any point in the area tells (areas never cross the outline)
                point = sketch_regions.inner_point(face) or interior_point(face)
                if any(
                    b.isInside(point) and w.isInside(point, 1e-6, True)
                    for w, b in zip(whole, boxes)
                ):
                    found.append((obj, name))
        except Exception:
            found.append((obj, sub))
    return normalize(found)


def profile_label(profiles):
    """What is picked, by the names the browser and the timeline show ("Sketch 2", not
    FreeCAD's "Sketch001")."""
    from .timeline_ops import shown_label

    profiles = normalize(profiles)
    if not profiles:
        return tr("Nothing selected")
    curves = [p for p in profiles if is_curve(p)]
    if curves:
        names = sorted({shown_label(obj) for obj, _ in profiles})
        areas = len(profiles) - len(curves)
        text = trn("{n} curve", "{n} curves", len(curves))
        if areas:
            text = tjoin(" + ", [text, trn("{n} profile", "{n} profiles", areas)])
        return tfmt("{picked} ({names})", picked=text, names=", ".join(names))
    if len(profiles) == 1:
        obj, sub = profiles[0]
        if is_sketch(obj):
            return (
                tr("{sketch} (whole sketch)", sketch=shown_label(obj))
                if not sub
                else tr("1 profile of {sketch}", sketch=shown_label(obj))
            )
        if is_text(obj):
            return tr("{name} (text)", name=shown_label(obj))
        return tr("1 face of {body}", body=shown_label(obj))
    names = sorted({shown_label(obj) for obj, _ in profiles})
    return trn("{n} profile ({names})", "{n} profiles ({names})", len(profiles), names=", ".join(names))


# -- options ----------------------------------------------------------------------------
def options_with_defaults(options):
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in (options or {}).items() if v is not None or k in merged})
    if merged["operation"] not in OPERATIONS:
        raise ExtrudeError("unknown operation %r" % (merged["operation"],))  # no-tr
    if merged["direction"] not in DIRECTIONS:
        raise ExtrudeError("unknown direction %r" % (merged["direction"],))  # no-tr
    for name in ("extent", "extent2"):
        if merged[name] == "through_all":
            merged[name] = "all"
        if merged[name] not in EXTENTS:
            raise ExtrudeError("unknown extent %r" % (merged[name],))  # no-tr
    if merged["start"] not in STARTS:
        raise ExtrudeError("unknown start %r" % (merged["start"],))  # no-tr
    if merged["measurement"] not in MEASUREMENTS:
        raise ExtrudeError("unknown measurement %r" % (merged["measurement"],))  # no-tr
    merged["thin"] = bool(merged.get("thin"))
    for name in ("wall_location", "wall_location2"):
        if merged[name] not in WALL_LOCATIONS:
            raise ExtrudeError("unknown wall location %r" % (merged[name],))  # no-tr
    for name in ("extend", "extend2"):
        merged[name] = merged.get(name) or ""
        if merged[name] and merged[name] not in EXTENDS:
            raise ExtrudeError("unknown extend %r" % (merged[name],))  # no-tr
    for name in ("object_offset", "object_offset2"):
        merged[name] = float(merged.get(name) or 0.0)
    if merged.get("hole_taper") not in HOLE_TAPERS:
        raise ExtrudeError("unknown hole_taper %r" % (merged.get("hole_taper"),))  # no-tr
    return merged


def object_kind(ref):
    """What a To Object pick is: "plane" (an origin or construction plane, a flat face's
    plane is a face), "face", "point" (a corner, extrude_to_point.py) or "body" (a whole
    solid), or "" for nothing."""
    if not ref or ref[0] is None:
        return ""
    obj, sub = ref
    if (sub or "").startswith("Vertex"):
        return "point"
    if obj.TypeId in PLANE_TYPES:
        return "plane"
    if sub and sub.startswith("Face"):
        return "face"
    if not sub:
        try:
            if obj.Shape.Solids:
                return "body"
        except Exception:
            pass
    return "face"


def extend_choices(ref):
    """Fusion's Extend choices for a To Object pick: a face [face, adjacent], a body [body,
    through], a plane none (a plane is endless)."""
    kind = object_kind(ref)
    if kind == "face":
        # (a piece of a smooth skin, as a finished form's: the skin round about it, as seen)
        from . import extrude_smooth

        if ref[1] and extrude_smooth.is_piece(ref[0].Shape, ref[1]):
            return ["adjacent"]
        return ["face", "adjacent"]
    if kind == "body":
        return ["body", "through"]
    return []


def extend_of(options, side=1):
    """The Extend choice in use for a side (the object's default when none was made)."""
    suffix = "" if side == 1 else "2"
    ref = options.get("extent_object" + suffix)
    choices = extend_choices(ref)
    if not choices:
        return ""
    wanted = options.get("extend" + suffix) or ""
    if wanted in choices:
        return wanted
    return choices[0]


def adjacent_names(shape, face_name):
    """The face and the faces sharing an edge with it ("FaceN" names of `shape`): Fusion's
    To Adjacent Faces ends the extrusion on all of them as they are. Of a smooth skin the faces that
    touch it at a corner too (extrude_smooth)."""
    from . import edge_faces, extrude_smooth

    face = shape.getElement(face_name)
    names = [face_name]
    sides = edge_faces.of(shape)
    for edge in face.Edges:
        for other in sides.faces(edge):
            number = sides.number(other)
            if number is not None and "Face%d" % number not in names:
                names.append("Face%d" % number)
    if extrude_smooth.is_piece(shape, face_name):
        names += [n for n in extrude_smooth.beside(shape, face_name) if n not in names]
    return names


def _wide_target(shape, sub, extend):
    """(the whole smooth skin the picked face is a piece of, and the faces it ends at; the picked face),
    or None (extrude_prism.build)."""
    from . import extrude_smooth

    if extend != "adjacent" or not sub.startswith("Face") or not extrude_smooth.is_piece(shape, sub):
        return None
    import Part

    names = extrude_smooth.skin(shape, sub)
    names += [n for n in adjacent_names(shape, sub) if n not in names]
    return Part.Compound([shape.getElement(n) for n in names]), shape.getElement(sub)


def _side_target(shape, sub, extend):
    """The shape a side ends on: the picked face (or body), or for To Adjacent Faces the
    face and its neighbours as one compound (never extended)."""
    import Part

    if extend == "adjacent" and sub.startswith("Face"):
        names = adjacent_names(shape, sub)
        return Part.Compound([shape.getElement(n) for n in names])
    return shape.getElement(sub) if sub else shape


def thin_spec(options):
    """The prism builder's "thin" entry (extrude_prism.build), or None."""
    if not options.get("thin"):
        return None
    two = options["direction"] == "two_sides"
    return {
        "location": options["wall_location"],
        "thickness": float(options["wall_thickness"]),
        "location2": options["wall_location2" if two else "wall_location"],
        "thickness2": float(options["wall_thickness2" if two else "wall_thickness"]),
    }


def taper_possible(options, extent):
    """True if a taper can be built with this extent. Always: what PartDesign's Pad and
    Pocket cannot taper (up to an object, a join through All) Fission 180's own extrude
    feature builds (see own_feature_needed)."""
    return True


def native_taper(operation, extent):
    """True if PartDesign tapers this extent itself: Distance, and a cut's All (ThroughAll).
    FreeCAD's Pad and Pocket silently ignore a taper up to a face, and a Pad's UpToLast."""
    return extent == "distance" or (extent == "all" and operation == "cut")


def own_feature_needed(options):
    """True when the extrude is Fission 180's own feature instead of a Pad/Pocket: Intersect,
    thin extrudes (PartDesign has no thin Pad) and tapers PartDesign cannot build (Fusion
    tapers every extent)."""
    if options["operation"] == "intersect" or options.get("thin"):
        return True
    if options.get("own_join") and options["operation"] == "join":
        return True  # FreeCAD's Pad lost the body when it joined this one (_lost_body)
    if options.get("merge_profiles"):
        return True  # touching profiles tapered as one outline (tapers_as_one)
    if options.get("split_profiles"):
        return True  # a whole sketch whose own loops share a side (split_profiles)
    if options.get("side2_within"):
        return True  # what lies between the ends of two sides that go the same way
    if options.get("taper_holes"):
        return True  # holes against the outline's taper (tapers_holes): Pad cannot
    sides = [("extent", "taper", 1)]
    if options["direction"] == "two_sides":
        sides.append(("extent2", "taper2", 2))
    for extent, taper, side in sides:
        if abs(float(options[taper])) > 1e-9 and not native_taper(
            options["operation"], options[extent]
        ):
            return True
        if options[extent] == "to_object":
            # Fusion's To Adjacent Faces, Through Body and an offset from the object: Pad and
            # Pocket have none of them (their "up to face" extends the face).
            suffix = "" if side == 1 else "2"
            if extend_of(options, side) in ("adjacent", "through"):
                return True
            if abs(float(options.get("object_offset" + suffix) or 0.0)) > 1e-9:
                return True
    return False


def tapers_holes(profiles, options):
    """True when the extrude has (or may get, by a formula) a taper, follows Fusion's rule
    for holes (hole_taper "fusion": every wall leans away from the material) and a profile
    has a hole: FreeCAD's Pad and Pocket taper a hole the same way as the outline ("same as
    outer"), so Fission 180's own feature builds it. A thin wall is that feature already."""
    if options.get("thin") or options.get("hole_taper", "fusion") != "fusion":
        return False
    keys = ["taper"] + (["taper2"] if options.get("direction") == "two_sides" else [])
    formulas = options.get("expressions") or {}
    if not any(abs(float(options.get(k) or 0.0)) > 1e-9 or formulas.get(k) for k in keys):
        return False
    try:
        return any(len(face.Wires) > 1 for face in global_faces(profiles))
    except Exception:
        return False


def tapers_as_one(profiles, options):
    """True when the extrude has a taper and some of its profiles touch: Fusion tapers them
    as one outline (extrude_prism.merged_faces), which FreeCAD's Pad and Pocket cannot (they
    lean every face by itself), so Fission 180's own extrude feature builds it. A whole sketch
    whose loops share a side comes as one face that passes through a corner twice: its areas
    count (extrude_prism.unpinched), as they are what the feature builds."""
    tapers = [options.get("taper", 0.0)]
    if options.get("direction") == "two_sides":
        tapers.append(options.get("taper2", 0.0))
    if options.get("thin") or not any(abs(float(t or 0.0)) > 1e-9 for t in tapers):
        return False
    try:
        from . import extrude_prism

        faces = extrude_prism.unpinched(global_faces(profiles))
        return len(faces) > 1 and len(extrude_prism.merged_faces(faces)) < len(faces)
    except Exception:
        return False


def split_profiles(profiles):
    """True when a whole sketch among the profiles has loops that share a side (two
    rectangles drawn side by side in it): its lines run as one outline up the shared side
    and back down it, and FreeCAD's Pad / Pocket extrude the face made of that outline as it
    is (a solid with a doubled inside wall, self-intersecting; a Pocket of it cut nothing).
    Fission 180's own extrude feature splits it into its areas (extrude_prism.unpinched),
    so such an extrude is built by it. Several whole sketches that only touch each other
    do not count: their binder keeps each sketch's lines apart (_binder)."""
    try:
        from . import extrude_prism

        for obj, sub in normalize(profiles):
            if sub or not is_sketch(obj):
                continue
            if extrude_prism.unpinch_changes(_whole_sketch_faces(obj)):
                return True
            loops = [w for w in obj.Shape.Wires if w.isClosed()]
            if _crossing_areas(loops) is not None:
                return True  # loops that cross (_faces_of_loops): Pad would take a wrong area
    except Exception:
        return False
    return False


def curved_face(ref):
    """True when a To Object pick is a face that is not flat (a cylinder, a sphere...)."""
    if object_kind(ref) != "face":
        return False
    try:
        faces = _ref_shape(ref).Faces
    except Exception:
        return False
    return any(face.Surface.TypeId != "Part::GeomPlane" for face in faces)


def curved_elsewhere(options, target):
    """True when a side ends To Object on a curved face of another body than `target` (the
    body the extrude goes in; None: a new one). FreeCAD's Pad / Pocket "up to face" ends in
    the wrong place there (a post up to a cylinder of another body went through it: 22494
    mm^3 instead of 4753, golden extrude_to_cylinder_face); Fission 180's own feature ends
    exactly on the face. A curved face of the same body is right with the Pad, which stays
    (an older Pad with later steps on it could not change its kind)."""
    sides = [("extent", "")]
    if options["direction"] == "two_sides":
        sides.append(("extent2", "2"))
    for extent, suffix in sides:
        ref = options.get("extent_object" + suffix)
        if options[extent] != "to_object" or not curved_face(ref):
            continue
        if target is None or owner_body(ref[0]) is not target:
            return True
    return False


def check_options(options):
    """Raise ExtrudeError for values Fusion's dialog would reject."""
    sides = [("extent", "distance", "extent_object", "taper", False)]
    if options["direction"] == "two_sides":
        sides.append(("extent2", "distance2", "extent_object2", "taper2", True))
    for extent, distance, target, taper, second in sides:
        if options[extent] == "distance" and abs(float(options[distance])) < 1e-6:
            raise ExtrudeError(
                tr("The distance (side two) must not be zero.")
                if second
                else tr("The distance must not be zero.")
            )
        if options[extent] == "to_object" and options.get(target) is None:
            raise NeedsPick(
                tr("Click the face, plane or body to extrude to (side two).")
                if second
                else tr("Click the face, plane or body to extrude to.")
            )
        if abs(float(options[taper])) >= 89.9:
            raise ExtrudeError(
                tr("The taper angle (side two) must be between -89.9 and 89.9 degrees.")
                if second
                else tr("The taper angle must be between -89.9 and 89.9 degrees.")
            )
    if options["extent"] == "distance" and side_two_within(options):
        if abs(float(options["distance"]) + float(options["distance2"])) < 1e-6:
            raise ExtrudeError(
                tr("Both sides end in the same place, so nothing is left between them. Change one "
                "of the distances.")
            )
    if options.get("thin"):
        if float(options["wall_thickness"]) < 1e-6:
            raise ExtrudeError(tr("The wall thickness must be more than zero."))
        if options["direction"] == "two_sides" and float(options["wall_thickness2"]) < 1e-6:
            raise ExtrudeError(tr("The wall thickness (side two) must be more than zero."))
    if options["direction"] == "symmetric" and options["extent"] == "to_object":
        raise ExtrudeError(tr("Symmetric extrudes go a distance or through all."))
    if options["start"] == "object" and options.get("start_object") is None:
        raise NeedsPick(tr("Click the face or plane the extrusion starts from."))


def feature_type(operation, options=None):
    """FreeCAD type of the feature an operation (with these options) builds."""
    if operation == "intersect" or (options is not None and own_feature_needed(options)):
        return INTERSECT_TYPE
    if operation == "cut":
        return "PartDesign::Pocket"
    return "PartDesign::Pad"


# The operation of Fission 180's own extrude feature (its "Operation" property).
OWN_OPERATIONS = {
    "intersect": "Intersect",
    "join": "Join",
    "new_body": "Join",
    "new_component": "Join",
    "cut": "Cut",
}


def _ref_shape(ref):
    obj, sub = ref
    if sub:
        return obj.getSubObject(sub)
    return obj.Shape


def _ref_global(ref):
    obj, sub = ref
    shape = obj.getSubObject(sub) if sub else obj.Shape
    if obj.TypeId in PLANE_TYPES:
        shape = obj.Shape.copy()
        shape.Placement = stood.place_of(obj)
        return shape
    return _to_global(shape, obj)


def _plane_of_ref(ref):
    """(point, normal) of a flat face or plane reference (global), or None."""
    shape = _ref_global(ref)
    if shape is None or shape.isNull():
        return None
    faces = shape.Faces
    if len(faces) != 1 or faces[0].Surface.TypeId != "Part::GeomPlane":
        return None
    return faces[0].CenterOfMass, face_normal(faces[0])


def start_offset_of(profiles, options):
    """Signed start offset along the profile normal (mm)."""
    if options["start"] == "offset":
        return float(options["start_offset"])
    if options["start"] == "object":
        if not options.get("start_object"):
            raise NeedsPick(tr("Click the face or plane the extrusion starts from."))
        plane = _plane_of_ref(options["start_object"])
        if plane is None:
            raise ExtrudeError(tr("Start from a flat face or a plane."))
        point, normal = plane
        n = profile_normal(profiles)
        if abs(abs(normal.dot(n)) - 1.0) > 1e-6:
            raise ExtrudeError(
                tr("The start face must be parallel to the profile. Pick a parallel face or plane.")
            )
        origin = profile_point(profiles)
        return (point - origin).dot(n)
    return 0.0


def side_of(ref, profiles, options):
    """+1 if the object lies along the profile normal, else -1 (To Object picks the side)."""
    shape = _ref_global(ref)
    origin = profile_point(profiles)
    origin = origin + profile_normal(profiles) * start_offset_of(profiles, options)
    n = profile_normal(profiles)
    if shape is None or shape.isNull():
        return 1.0
    if shape.Faces and len(shape.Faces) == 1:
        target = shape.Faces[0].CenterOfMass
    else:
        target = shape.BoundBox.Center
    if shape.Faces and len(shape.Faces) == 1 and shape.Faces[0].Surface.TypeId == "Part::GeomPlane":
        plane = shape.Faces[0]
        normal = face_normal(plane)
        denom = n.dot(normal)
        if abs(denom) > 1e-9:  # where the profile normal line meets the plane
            t = (plane.CenterOfMass - origin).dot(normal) / denom
            return 1.0 if t >= 0 else -1.0
    return 1.0 if (target - origin).dot(n) >= 0 else -1.0


def side_two_within(options, sign=None):
    """True when side two goes the same way as side one (signed_sides): the extrusion is then
    what lies between their two ends. `sign`: side one's way, when it does not go a distance."""
    if not options.get("signed_sides") or options["direction"] != "two_sides":
        return False
    if options["extent2"] != "distance":
        return False
    if sign is None:
        sign = 1.0 if float(options["distance"]) >= 0 else -1.0
    return float(options["distance2"]) * sign < 0


def signed_sides(options):
    """The options with each side's distance in its own way (the dialog's), whatever way they
    were given or stored."""
    if options.get("signed_sides"):
        return options
    options = dict(options, signed_sides=True)
    if options["direction"] == "two_sides" and float(options["distance"]) < 0:
        options["distance2"] = -abs(float(options["distance2"]))
    return options


def _sign1(profiles, options):
    if options["direction"] == "symmetric":
        return 1.0
    if options["extent"] == "to_object":
        return side_of(options["extent_object"], profiles, options)
    sign = 1.0 if float(options["distance"]) >= 0 else -1.0
    if options["extent"] == "all" and options.get("flip"):
        sign = -sign  # "All" keeps the side the distance was on; Flip turns it round
    return sign


# -- meta --------------------------------------------------------------------------------
def hole_mode(options):
    """The prism builder's HOLES for an extrude with these options: "fusion", or for an
    extrude made before 2026-12-17 (hole_taper "legacy") what built it: Fission 180's own
    feature "legacy", FreeCAD's Pad / Pocket "outer" (same as outer)."""
    if options.get("hole_taper", "fusion") == "fusion":
        return "fusion"
    try:
        return "legacy" if own_feature_needed(options_with_defaults(options)) else "outer"
    except Exception:
        return "outer"


def hole_rule(feature):
    """The prism builder's HOLES of Fission 180's own feature: "fusion" or "legacy" (made
    before 2026-12-17, or no such property)."""
    return "fusion" if getattr(feature, "HoleTaper", "Legacy") == "Fusion" else "legacy"


def _ref_json(ref):
    if not ref:
        return None
    return [ref[0].Name, ref[1]]


def _ref_load(doc, data):
    if not data:
        return None
    obj = doc.getObject(data[0])
    return (obj, data[1]) if obj is not None else None


def load_meta(feature):
    try:
        text = getattr(feature, META, "")
        return json.loads(text) if text else {}
    except Exception:
        return {}


def _save_meta(feature, meta):
    if META not in feature.PropertiesList:
        feature.addProperty("App::PropertyString", META, "Fission180", "Fusion extrude options", 0)
        feature.setEditorMode(META, 2)  # hidden
    text = json.dumps(meta, sort_keys=True)
    if getattr(feature, META) != text:
        setattr(feature, META, text)


def _mark(obj, role):
    if ROLE not in obj.PropertiesList:
        obj.addProperty(
            "App::PropertyString", ROLE, "Fission180", "What Fission 180 made this for", 0
        )
        obj.setEditorMode(ROLE, 2)
    setattr(obj, ROLE, role)


def is_helper(obj):
    return getattr(obj, ROLE, "") in ("ExtrudeProfile", "ExtrudeRef", START_ROLE, FOLLOWER_ROLE)


# -- Start: Object follows the object ------------------------------------------------------
START_ROLE = "ExtrudeStart"
START_TYPE = "Part::Part2DObjectPython"  # a Body takes only sketch-like helpers


class ExtrudeStart:
    """Fusion's Start: Object keeps the extrusion starting on its object when an earlier
    step moves that face or plane. The start offset is the profile's binder's placement
    (_binder); this hidden helper (in the body, just before the binder) measures the offset
    from the profile to the object on every recompute, and the binder's Placement is an
    expression on its Shift. A Start: Offset typed as a formula uses it too, without an object:
    its Typed property carries the formula. Saved documents store "fission180.extrude.ExtrudeStart": keep the
    name and the properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Extrude Start", doc)

        # no-tr: begin
        add("App::PropertyLinkSubListGlobal", "Profiles", "The profiles that are extruded")
        add(
            "App::PropertyLinkSubGlobal", "StartObject", "The face or plane the extrusion starts on"
        )
        add("App::PropertyDistance", "Offset", "From the profile to the object (worked out)")
        add("App::PropertyPlacement", "Shift", "The profile moved onto the object (body coords)")
        add("App::PropertyDistance", "Typed", "Start: Offset that follows a formula")
        # no-tr: end
        for name in ("Offset", "Shift"):
            try:
                obj.setPropertyStatus(name, "Output")
            except Exception:
                pass

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        import Part

        profiles = []
        for linked, subs in obj.Profiles:
            for sub in subs or [""]:
                profiles.append((linked, sub))
        link = obj.StartObject
        if profiles and follows_typed(obj):
            offset = obj.Typed.Value
        else:
            if not profiles or not link or link[0] is None:
                raise ExtrudeError(tr("The extrusion's start object is gone. Edit it and pick one."))
            ref = (link[0], (list(link[1]) or [""])[0])
            offset = start_offset_of(profiles, {"start": "object", "start_object": ref})
        if abs(obj.Offset.Value - offset) > 1e-12:
            obj.Offset = offset
        body = owner_body(obj)
        rot = stood.place_of(body).Rotation if body is not None else App.Rotation()
        shift = App.Placement(
            rot.inverted().multVec(profile_normal(profiles) * offset), App.Rotation()
        )
        if not obj.Shift.isSame(shift, 1e-12):
            obj.Shift = shift
        a = profile_point(profiles)
        obj.Shape = Part.Vertex(a + profile_normal(profiles) * offset)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def follows_typed(helper):
    """True for an ExtrudeStart that carries a Start: Offset's formula (no object)."""
    return "Typed" in dict(helper.ExpressionEngine)


def _start_helper(body, feature, binder, profiles, ref, existing=None, typed=None):
    """The ExtrudeStart helper that keeps `binder` on the start object (made or updated), or
    without one (`ref` None) at `typed`: (offset, its formula in FreeCAD's spelling)."""
    helper = existing
    if helper is None:
        helper = body.Document.addObject(START_TYPE, "ExtrudeStart")
        ExtrudeStart(helper)
        body.insertObject(helper, binder, False)  # just before the binder
        _mark(helper, START_ROLE)
        try:
            if App.GuiUp:
                helper.ViewObject.Visibility = False
                if "ShowInTree" in helper.ViewObject.PropertiesList:
                    helper.ViewObject.ShowInTree = False
        except Exception:
            pass
    links = {}
    order = []
    for obj, sub in profiles:
        if obj.Name not in links:
            links[obj.Name] = (obj, [])
            order.append(obj.Name)
        if sub:
            links[obj.Name][1].append(sub)
    helper.Profiles = [(links[n][0], links[n][1] or [""]) for n in order]
    helper.StartObject = (ref[0], [ref[1]] if ref[1] else []) if ref else None
    if typed is not None:
        helper.Typed = typed[0]
        helper.setExpression("Typed", typed[1])
    elif follows_typed(helper):
        helper.setExpression("Typed", None)
    helper.Label = "%s start" % feature.Label
    helper.recompute()
    expr = "%s.Shift" % helper.Name
    if dict(binder.ExpressionEngine).get("Placement") != expr:
        binder.setExpression("Placement", expr)
    return helper


# -- the intersect feature -----------------------------------------------------------------
def _set_enum(obj, prop, items):
    """(Re)set an enumeration's choices, keeping its value (older files lack new ones)."""
    try:
        current = getattr(obj, prop)
    except Exception:
        current = None
    try:
        if list(obj.getEnumerationsOfProperty(prop) or []) == list(items):
            return
    except Exception:
        pass
    setattr(obj, prop, list(items))
    if current in items:
        setattr(obj, prop, current)


class ExtrudeFeature:
    """Fission 180's own extrude: Intersect (the body keeps what lies inside the extrusion),
    thin extrudes, and Join/Cut with a taper PartDesign cannot build (up to an object or
    a body, a join through All). Saved documents store "fission180.extrude.ExtrudeFeature":
    keep the name stable; files from before "Operation" existed are Intersect extrudes."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, group="Extrude"):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, group, doc)
                return True
            return False

        # no-tr: begin
        add("App::PropertyLinkSubList", "Profiles", "The profiles that are extruded")
        if add("App::PropertyEnumeration", "Operation", "Intersect, join or cut"):
            obj.Operation = ["Intersect", "Join", "Cut"]
        if add("App::PropertyEnumeration", "SideType", "One side, two sides or symmetric"):
            obj.SideType = ["One side", "Two sides", "Symmetric"]
        for suffix in ("", "2"):
            add("App::PropertyEnumeration", "Type" + suffix, "How far the side goes")
            _set_enum(obj, "Type" + suffix, ["Length", "ThroughAll", "UpToFace", "UpToLast"])
            add("App::PropertyLength", "Length" + suffix, "Distance")
            add("App::PropertyAngle", "TaperAngle" + suffix, "Taper angle (+ widens)")
            add("App::PropertyLinkSub", "UpToFace" + suffix, "Face or plane where the side ends")
            if add(
                "App::PropertyEnumeration",
                "Extend" + suffix,
                "To Object: the face extended, the face and its neighbours, or through the body",
            ):
                setattr(obj, "Extend" + suffix, ["Selected", "Adjacent", "Through"])
            add("App::PropertyDistance", "ObjectOffset" + suffix, "Offset past the object")
        add("App::PropertyBool", "Reversed", "Go against the profile's normal")
        add("App::PropertyBool", "SideTwoWithin", "Side two goes the same way as side one")
        add("App::PropertyDistance", "StartOffset", "Start this far from the profile plane")
        if add("App::PropertyBool", "Refine", "Merge coplanar faces, like Fusion"):
            obj.Refine = True
        # Thin extrude (files from before these existed are solid extrudes).
        add("App::PropertyBool", "Thin", "A wall along the profile instead of the area", "Thin")
        for suffix in ("", "2"):
            if add(
                "App::PropertyEnumeration",
                "WallLocation" + suffix,
                "Where the wall lies against the profile",
                "Thin",
            ):
                setattr(obj, "WallLocation" + suffix, [WALL_NAMES[k] for k in WALL_LOCATIONS])
            if add("App::PropertyLength", "WallThickness" + suffix, "Wall thickness", "Thin"):
                setattr(obj, "WallThickness" + suffix, 1.0)
        # How a taper moves the profile's holes: "Fusion" (every wall leans away from the
        # material: a widening taper narrows the holes), set on every extrude made since
        # 2026-12-17; a file made before has none: "Legacy", as it was built (the first
        # value is the one a restored feature gets)
        if add(
            "App::PropertyEnumeration",
            "HoleTaper",
            "How a taper moves the profile's holes (Fusion: against the outline)",
        ):
        # no-tr: end
            obj.HoleTaper = [HOLE_TAPER_NAMES[k] for k in ("legacy", "fusion")]
            obj.setEditorMode("HoleTaper", 2)  # (hidden: the dialog's rule, not a choice)
        if "Fission180Type" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Fission180Type", "Base", "", 4)
            obj.Fission180Type = "Extrude"

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)
        opened(obj)

    @stood.step
    def execute(self, obj):
        from . import extrude_prism as prism

        base = obj.BaseFeature
        has_base = base is not None and not base.Shape.isNull() and bool(base.Shape.Solids)
        operation = getattr(obj, "Operation", "Intersect")
        if not has_base and operation != "Join":
            raise ExtrudeError(
                tr("Cut needs a solid before it in the timeline.")
                if operation == "Cut"
                else tr("Intersect needs a solid before it in the timeline.")
            )
        thin = bool(getattr(obj, "Thin", False))
        faces, curves = [], []
        for linked, subs in obj.Profiles:
            for sub in subs or [""]:
                faces += local_faces(linked, sub)
                if thin:
                    curves += local_curves(linked, sub)
        wires = chain_wires(curves)
        if not faces and not wires:
            raise ExtrudeError(tr("Select a profile to extrude."))
        profiles = [(linked, (subs or [""])[0]) for linked, subs in obj.Profiles]
        normal = _profile_normal_in_body(profiles, obj)

        def target(link, suffix):
            if not link or link[0] is None:
                return None
            linked, subs = link[0], link[1]
            sub = subs[0] if subs else ""
            extend = getattr(obj, "Extend" + suffix, "Selected")
            if extend == "Adjacent" and sub.startswith("Face"):
                return _side_target(linked.Shape, sub, "adjacent")
            return _ref_shape((linked, sub))

        def wide(link, suffix):
            if not link or link[0] is None or getattr(obj, "Extend" + suffix, "") != "Adjacent":
                return None
            return _wide_target(link[0].Shape, (link[1] or [""])[0], "adjacent")

        def extend(suffix):
            value = getattr(obj, "Extend" + suffix, "Selected")
            return {"Adjacent": "adjacent", "Through": "through"}.get(value, "")

        def offset(suffix):
            prop = getattr(obj, "ObjectOffset" + suffix, None)
            return prop.Value if prop is not None else 0.0

        spec = {
            "side_type": obj.SideType,
            "reversed": obj.Reversed,
            "start_offset": obj.StartOffset.Value,
            "type": obj.Type,
            "length": obj.Length.Value,
            "taper": obj.TaperAngle.Value,
            "target": target(obj.UpToFace, ""),
            "wide": lambda: wide(obj.UpToFace, ""),
            "extend": extend(""),
            "offset": offset(""),
            "type2": obj.Type2,
            "length2": obj.Length2.Value,
            "taper2": obj.TaperAngle2.Value,
            "target2": target(obj.UpToFace2, "2"),
            "wide2": lambda: wide(obj.UpToFace2, "2"),
            "extend2": extend("2"),
            "offset2": offset("2"),
            "within": bool(getattr(obj, "SideTwoWithin", False)),
            "holes": hole_rule(obj),
        }
        if thin:
            names = {v: k for k, v in WALL_NAMES.items()}
            spec["thin"] = {
                "location": names.get(obj.WallLocation, "side1"),
                "thickness": obj.WallThickness.Value,
                "location2": names.get(obj.WallLocation2, "side1"),
                "thickness2": obj.WallThickness2.Value,
            }
            if obj.SideType != "Two sides":
                spec["thin"]["location2"] = spec["thin"]["location"]
                spec["thin"]["thickness2"] = spec["thin"]["thickness"]
        self.tool = None
        try:
            tool = prism.build(
                faces, normal, spec, reach=[base.Shape] if has_base else [], wires=wires
            )
            self.tool = tool  # the extruded volume (body coordinates), for the cut preview
            if operation in ("Intersect", "Cut"):
                from . import boolean_guard

                # checked: a cut never adds material... (tried again, else refused)
                try:
                    result = boolean_guard.run(
                        base.Shape,
                        [tool],
                        operation.lower(),
                        what="Extrude",
                        pieces=False,
                        budget=boolean_guard.BUDGET // 2,
                    )
                except boolean_guard.BooleanRefused as exc:
                    raise ExtrudeError(str(exc))
            elif has_base:
                from .extrude_bodies import join_shape

                # (a fin that only lies against the board along a curve: two solids)
                result = join_shape(base.Shape, tool, [e for f in faces for e in f.Edges])
            else:
                result = tool
            if obj.Refine:
                result = merge_faces.refined(result)
        except prism.PrismError as exc:
            raise ExtrudeError(str(exc))
        if result.isNull() or not result.Solids or result.Volume < TOL:
            if operation == "Cut":
                raise ExtrudeError(tr("This cut would remove the whole body."))
            raise ExtrudeError(
                tr("The extrusion does not overlap the body, so Intersect would leave nothing.")
            )
        if len(result.Solids) > 1 and not _allows_pieces(obj):
            raise ExtrudeError(
                trn(
                    "{operation} would leave {n} separate piece; a body holds one solid. "
                    "Change the profile or the distance.",
                    "{operation} would leave {n} separate pieces; a body holds one solid. "
                    "Change the profile or the distance.",
                    len(result.Solids),
                    operation=known_text(operation),
                )
            )
        if operation == "Cut" and abs(result.Volume - base.Shape.Volume) < 1e-9:
            raise ExtrudeError(tr("The cut does not touch the body. Flip it or pick another object."))
        if len(result.Solids) == 1:
            set_shape(obj, result.Solids[0])
        else:
            import Part

            obj.Shape = Part.makeCompound(result.Solids)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _allows_pieces(feature):
    """True when the feature's body may hold several separate solids (FreeCAD 1.1's
    "AllowCompound", on by default; PartDesign's Pad accepts a join that leaves two pieces
    there too, and a thin extrude of a ring is two walls)."""
    body = owner_body(feature)
    return body is None or bool(getattr(body, "AllowCompound", False))


def _profile_normal_in_body(profiles, feature):
    """Profile normal in the coordinates of the feature's body."""
    obj = profiles[0][0]
    if is_helper(obj) or owner_body(obj) is not owner_body(feature):
        normal = _helper_normal(obj, feature)
        if normal is not None:
            return normal
    return profile_normal(profiles, local=True)


def _helper_normal(binder, feature):
    """For a binder-carried profile: the original profile's normal, stored in the meta."""
    meta = load_meta(feature)
    vec = meta.get("normal")
    if vec:
        return App.Vector(*vec)
    return None


def is_intersect(obj):
    return getattr(obj, "Fission180Type", "") == "Extrude" and obj.TypeId == INTERSECT_TYPE


def is_extrude(obj):
    return obj is not None and (
        obj.TypeId in ("PartDesign::Pad", "PartDesign::Pocket") or is_intersect(obj)
    )


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .extrude_ui import ViewProviderExtrude

        ViewProviderExtrude(obj.ViewObject)
    except Exception:
        pass


# -- building ---------------------------------------------------------------------------------
def _has_solid(body, before=None):
    """True if `body` already has a solid where the new feature goes."""
    tip = before.BaseFeature if before is not None else body.Tip
    return tip is not None and not tip.Shape.isNull() and bool(tip.Shape.Solids)


def _links_to(obj, target, skip=("BaseFeature",)):
    for prop in obj.PropertiesList:
        if prop in skip:
            continue
        try:
            kind = obj.getTypeIdOfProperty(prop)
        except Exception:
            continue
        if "Link" not in kind or "Hidden" in kind:
            continue
        try:
            value = getattr(obj, prop)
        except Exception:
            continue
        if _contains(value, target):
            return True
    return False


def _contains(value, target):
    if value is target:
        return True
    if isinstance(value, (list, tuple)):
        return any(_contains(v, target) for v in value)
    return False


def dependents(feature):
    """Later features that use this extrude's own faces/edges (not just its result).

    A fillet/chamfer/draft/shell right after the extrude names its edges or faces on its
    BaseFeature (`Base` is the BaseFeature): that is the history chain, which follows a
    swapped extrude, and timeline_ops.settle() finds those edges again afterwards (as
    timeline_ops.uses() treats it). Counting it blocked Join -> Cut whenever a round came
    next, e.g. an extrude added with the marker rolled back before a fillet."""
    found = []
    for obj in feature.InList:
        if obj.TypeId in ("PartDesign::Body", "App::Part") or is_helper(obj):
            continue
        if any(o is obj for o in found):
            continue  # (InList names an object once per link: "used by Sketch, Sketch")
        skip = ("BaseFeature",)
        if getattr(obj, "BaseFeature", None) is feature and _base_object(obj) is feature:
            skip = ("BaseFeature", "Base")
        if _links_to(obj, feature, skip):
            found.append(obj)
    return found


def _base_object(obj):
    try:
        base = obj.Base
    except Exception:
        return None
    return base[0] if isinstance(base, (list, tuple)) and base else base


def _source_body(profiles):
    body = owner_body(profiles[0][0])
    if body is None:
        raise ExtrudeError(tr("The profile must belong to a body. Use Create Sketch first."))
    return body


def _needs_binder(target_body, profiles, options):
    if options["start"] != "profile":
        return True
    if len({obj.Name for obj, _ in profiles}) != 1:
        return True
    obj = profiles[0][0]
    return owner_body(obj) is not target_body


def _direct_profile(profiles):
    obj = profiles[0][0]
    subs = [sub for _, sub in profiles]
    if "" in subs:
        return obj  # the whole sketch
    return (obj, subs)


def _insert(body, type_id, name, before=None):
    """New feature in `body`: at the timeline marker, or just before `before`. Refused
    (ValueError with the reason) in a body of a component linked to another design."""
    from . import bodies

    bodies.check_editable(body)
    doc = body.Document
    if before is not None:
        obj = doc.addObject(type_id, name)
        body.insertObject(obj, before, False)
        return obj
    obj = body.newObject(type_id, name)
    return obj


FRAME = "Fission180Frame"  # where another body's profile sits in this body (fixed at creation)
FRAME_OF = "Fission180FrameOf"  # the container that frame was taken against
KEPT = "Fission180Kept"  # the copy's place without what its source adds (_place_copy)


def _container(obj):
    """(the body or part holding `obj`, or None at the document root, its global placement)."""
    body = owner_body(obj)
    if body is not None:
        return body, stood.place_of(body)
    parent = obj.getParentGeoFeatureGroup()
    if parent is not None:
        return parent, stood.place_of(parent)
    return None, App.Placement()


def _freeze_frame(binder, body, container, container_placement, like=None):
    """Remember, once, where the profile's container sits in `body`.

    A New Body made from a sketch in another body must stay the same solid when a joint
    later moves either body: with FreeCAD's default (Relative) binding the copied profile
    follows the sketch's *global* position, so the body's own geometry would shift every
    time the solver moved it. The frame is taken when the binder is made and kept through
    later edits, so the body keeps its shape; it is taken again only when the profile moves
    to a different body. like: another copy of the same step (a revolve's profile, for its
    axis): from the same container it is seen from the same place."""
    name = container.Name if container is not None else ""
    if FRAME not in binder.PropertiesList:
        binder.addProperty("App::PropertyPlacement", FRAME, "Fission180", "Profile frame", 0)
        binder.setEditorMode(FRAME, 2)
        binder.addProperty("App::PropertyString", FRAME_OF, "Fission180", "Profile container", 0)
        binder.setEditorMode(FRAME_OF, 2)
    elif getattr(binder, FRAME_OF, None) == name:
        return
    if like is not None and getattr(like, FRAME_OF, None) == name:
        frame = App.Placement(getattr(like, FRAME))
    else:
        frame = stood.place_of(body).inverse().multiply(container_placement)
    setattr(binder, FRAME, frame)
    setattr(binder, FRAME_OF, name)


def frames_now(step):
    """What `step` copies from other parts is taken from where those stand when it is built next (stood.use_now)."""
    for obj in step.OutList:
        if FRAME_OF in obj.PropertiesList:
            setattr(obj, FRAME_OF, "?")


def _frozen_placement(binder, support, container_placement, shift):
    """The place of a non-relative copy, without the source's own placement: frame * start
    shift * where the source's parent sits in the profile's container."""
    frame = getattr(binder, FRAME)
    obj = support[0][0]
    own = stood.place_of(obj).multiply(obj.Placement.inverse())  # obj's parent, global
    local = container_placement.inverse().multiply(own)  # copy -> container coordinates
    local_shift = container_placement.Rotation.inverted().multVec(shift)
    return frame.multiply(App.Placement(local_shift, App.Rotation()).multiply(local))


def _place_copy(binder, support, kept):
    """Place a non-relative copy at `kept`. FreeCAD copies several shapes in their object's
    parent's coordinates, but takes the own placement off a single one (a sketch's, a
    construction plane's): that is put back by an expression, so the copy goes along when its
    source moves inside its own part. As a number it stayed behind: a New Body extruded from a
    sketch on a face stood still when that part grew (2026-12-22)."""
    strip = copied_strip(support)
    obj = support[0][0]
    expr = None
    if (
        not strip.isIdentity(1e-12) or obj.TypeId in PLANE_TYPES or _is_sketch(obj)
    ) and obj.Document is binder.Document:
        if strip.isSame(obj.Placement, 1e-9):
            expr = "%s * %s.Placement" % (KEPT, obj.Name)
    if KEPT not in binder.PropertiesList:
        if expr is None:
            _set_place(binder, kept.multiply(strip), None)
            return
        binder.addProperty("App::PropertyPlacement", KEPT, "Fission180", "Copy's place", 0)
        binder.setEditorMode(KEPT, 2)
    if not getattr(binder, KEPT).isSame(kept, 1e-12):
        setattr(binder, KEPT, kept)
    _set_place(binder, kept.multiply(strip), expr)


def _set_place(binder, place, expr):
    if dict(binder.ExpressionEngine).get("Placement") != expr:
        binder.setExpression("Placement", expr)
    if not binder.Placement.isSame(place, 1e-12):
        binder.Placement = place


def _is_sketch(obj):
    return obj.isDerivedFrom("Part::Part2DObject")


def copied_strip(support):
    """The placement a non-relative SubShapeBinder takes off what it copies: the own
    placement of a single shape (a whole sketch's, one sketch area's); several shapes are
    copied in their objects' parents' coordinates, nothing taken off."""
    import Part

    if not support or sum(max(1, len(subs)) for _obj, subs in support) != 1:
        return App.Placement()
    obj, subs = support[0]
    try:
        return Part.getShape(obj, subs[0] if subs else "", needSubElement=True).Placement
    except Exception:
        return obj.Placement


def keep_copy_in_place(binder, old_support):
    """A frozen profile binder (another body's sketch, _freeze_frame) whose Support was just
    written again by someone else (sketch_area_id: a whole sketch taken as its areas, areas
    renumbered): its placement was made for the old Support, and FreeCAD copies one shape
    and several shapes in different coordinates. Keep the copy where it was: a whole XZ
    sketch taken as its two areas came out turned 90 degrees about X (2026-12-21)."""
    try:
        if FRAME not in binder.PropertiesList or getattr(binder, "Relative", True):
            return False
        new_support = [(o, tuple(s)) for o, s in binder.Support]
        if KEPT in binder.PropertiesList:
            _place_copy(binder, new_support, App.Placement(getattr(binder, KEPT)))
            return True
        old = copied_strip(old_support)
        new = copied_strip(new_support)
        if old.isSame(new, 1e-12):
            return False
        binder.Placement = binder.Placement.multiply(old.inverse()).multiply(new)
        return True
    except Exception as exc:
        from . import warn

        warn("profile copy of %s: %s" % (getattr(binder, "Label", "?"), exc))
        return False


def copy_support(binder, body, support, offset=None, again=False, like=None):
    """Make `binder` (in `body`) copy `support` [(object, subs)] so that the copy stands where
    the original stands in the design, moved by `offset`. FreeCAD's own way (Relative) reads an
    object linked without its component as if that component stood at the design's origin: an
    Extrude To Object a face of a component that had been moved ended where the part once was,
    a Revolve's New Body in one landed beside its sketch (2026-12-22). again: another pick
    takes the frame anew (something to extrude to, unlike a profile, is where it is now)."""
    shift = App.Vector(offset) if offset is not None else App.Vector()
    container, container_placement = _container(support[0][0])
    cross = container is not body
    if cross:
        if again and FRAME_OF in binder.PropertiesList and list(binder.Support) != support:
            setattr(binder, FRAME_OF, "?")
        _freeze_frame(binder, body, container, container_placement, like)
    if "Relative" in binder.PropertiesList and binder.Relative == cross:
        binder.Relative = not cross  # before Support: setting Support copies at once
    binder.Support = support
    if cross:
        _place_copy(binder, support, _frozen_placement(binder, support, container_placement, shift))
        return
    rot = stood.place_of(body).Rotation
    _set_place(binder, App.Placement(rot.inverted().multVec(shift), App.Rotation()), None)


def _binder(body, feature, sources, offset, existing=None, role="ExtrudeProfile"):
    """A hidden SubShapeBinder in `body`, just before `feature`, copying `sources`."""
    doc = body.Document
    binder = existing
    if binder is None:
        binder = doc.addObject("PartDesign::SubShapeBinder", "ExtrudeProfile")
        body.insertObject(binder, feature, False)
        _mark(binder, role)
        binder.Label = "%s profile" % feature.Label
    sources = list(sources)
    if role == "ExtrudeProfile" and any(
        sub and not sub.startswith("Edge") for _obj, sub in sources
    ):
        # A whole sketch beside a face or an area: the binder would hold that face and the
        # sketch's lines, and FreeCAD's Pad uses the faces of a profile that has any, so the
        # whole sketch was left out (2026-12-18, a script's extrude of a sketch and another
        # sketch's area: 1500 mm3 for 2500). It carries the sketch's areas instead.
        sources = expand_whole(sources)
    grouped = {}
    order = []
    for obj, sub in sources:
        if obj.Name not in grouped:
            grouped[obj.Name] = (obj, [])
            order.append(obj.Name)
        if sub:
            grouped[obj.Name][1].append(sub)
    support = [(grouped[n][0], tuple(grouped[n][1])) for n in order]
    # Several whole sketches: the binder keeps each sketch's own lines, and the Pad / Pocket
    # (or local_faces) makes a face of every loop. With MakeFace on, FreeCAD chains the lines
    # of all the sketches into wires first, so two sketches that share a side became one face
    # whose outline ran up that side and back down it: a self-intersecting Pad, a Pocket that
    # cut nothing, a taper "too steep" (2026-12-17). A binder made before keeps its MakeFace
    # until its extrude is built again (edited).
    whole = sum(1 for _obj, subs in support if not subs)
    if role == "ExtrudeProfile" and "MakeFace" in binder.PropertiesList:
        if binder.MakeFace != (whole < 2):
            binder.MakeFace = whole < 2
    copy_support(binder, body, support, offset, again=role != "ExtrudeProfile")
    try:
        binder.Visibility = False
    except Exception:
        pass
    if App.GuiUp:
        try:
            binder.ViewObject.Visibility = False
            if "ShowInTree" in binder.ViewObject.PropertiesList:
                binder.ViewObject.ShowInTree = False
        except Exception:
            pass
    return binder


def _local_ref(body, feature, ref, helpers, old_refs, extend="", profiles=()):
    """A reference FreeCAD may link from `feature` (same body); otherwise a hidden binder
    (re-used from the last update when there is one). To Adjacent Faces on a face of
    another body: the binder carries the face and its neighbours (linked whole). A point: a
    helper that is the level of it (extrude_to_point.py)."""
    from . import extrude_to_point

    obj, sub = ref
    kept = [h for h in old_refs if extrude_to_point.is_level(h)]
    if extrude_to_point.is_point(ref):
        if kept:
            old_refs.remove(kept[0])
        helper = extrude_to_point.level(body, feature, ref, profiles, kept[0] if kept else None)
        helpers.append(helper)
        return (helper, "Face1")
    old_refs[:] = [h for h in old_refs if h not in kept]
    if obj.TypeId in PLANE_TYPES and owner_body(obj) is body:
        return (obj, "")
    if owner_body(obj) is body:
        if obj is body:
            raise ExtrudeError(tr("Pick a face of the body, a plane, or another body to extrude to."))
        return (obj, sub)
    existing = old_refs.pop(0) if old_refs else None
    sources = [ref]
    adjacent = extend == "adjacent" and sub.startswith("Face")
    if adjacent:
        sources = [(obj, name) for name in adjacent_names(obj.Shape, sub)]
    binder = _binder(body, feature, sources, App.Vector(), existing=existing, role="ExtrudeRef")
    binder.Label = "%s target" % feature.Label
    helpers.append(binder)
    if adjacent:
        return (binder, "")
    # (a plane too is one face: as a whole shape it was refused, "nothing faces the extrusion",
    # when it looks the way the extrusion goes)
    one_face = sub.startswith("Face") or obj.TypeId in PLANE_TYPES
    return (binder, "Face1" if one_face else "")


def _native_normal(feature):
    """The direction FreeCAD's Pad/Pocket extrudes before 'Reversed' (body coordinates)."""
    import Part

    obj, subs = feature.Profile[0], list(feature.Profile[1]) if feature.Profile else []
    if obj.isDerivedFrom("Part::Part2DObject"):
        normal = obj.Placement.Rotation.multVec(Z)
    else:
        shapes = [obj.getSubObject(s) if s else obj.Shape for s in (subs or [""])]
        shapes = [s for s in shapes if s is not None and not s.isNull()]
        compound = shapes[0] if len(shapes) == 1 else Part.Compound(shapes)
        plane = compound.findPlane()
        if plane is not None:
            normal = App.Vector(plane.Axis)
        else:
            normal = face_normal(compound.Faces[0])
    if feature.TypeId == "PartDesign::Pocket":
        normal = normal * -1.0
    return normal


def facing_faces(shape, toward):
    """Names of the faces of `shape` an extrusion going `toward` runs into: those facing back
    at it. FreeCAD's "up to shape" fails on a whole body ("Unable to reach the selected
    shape, please select faces", and an empty face list silently extrudes nothing), so a
    body picked as Fusion's To Object is handed over as these faces."""
    names = []
    for i, face in enumerate(shape.Faces, start=1):
        try:
            if face_normal(face).dot(toward) < -1e-6:
                names.append("Face%d" % i)
        except Exception:
            continue
    return names


def _side_props(feature, suffix, extent, length, taper, ref, cut, toward=None):
    setattr(feature, "TaperAngle" + suffix, float(taper))
    if extent == "distance":
        setattr(feature, "Type" + suffix, "Length")
        setattr(feature, "Length" + suffix, max(abs(float(length)), 1e-6))
    elif extent == "all":
        setattr(feature, "Type" + suffix, "ThroughAll" if cut else "UpToLast")
    else:
        obj, sub = ref
        is_shape = not sub and obj.TypeId not in PLANE_TYPES
        if is_shape and "UpToShape" + suffix in feature.PropertiesList:
            names = facing_faces(obj.Shape, toward) if toward is not None else []
            if not names:
                raise ExtrudeError(
                    tr("Nothing of {body} faces the extrusion in this direction. Flip it, or pick a "
                    "face of it.", body=obj.Label)
                )
            setattr(feature, "Type" + suffix, "UpToShape")
            setattr(feature, "UpToShape" + suffix, [(obj, names)])
        else:
            setattr(feature, "Type" + suffix, "UpToFace")
            setattr(feature, "UpToFace" + suffix, (obj, [sub] if sub else [""]))


def _apply(feature, body, profiles, options, refs):
    """Write the options onto the feature (its Profile/Profiles is already set)."""
    want = profile_normal(profiles, local=False)
    want = stood.place_of(body).Rotation.inverted().multVec(want)
    sign = _sign1(profiles, options)
    direction = options["direction"]
    distance = float(options["distance"])
    if direction == "symmetric":
        length = abs(distance) if options["measurement"] == "whole" else 2.0 * abs(distance)
    else:
        length = abs(distance)
    side_type = {"one_side": "One side", "two_sides": "Two sides", "symmetric": "Symmetric"}[  # no-tr
        direction
    ]
    if is_intersect(feature):
        feature.Operation = OWN_OPERATIONS[options["operation"]]
        feature.SideType = side_type
        if "HoleTaper" not in feature.PropertiesList:
            ExtrudeFeature.ensure_properties(feature)
        rule = HOLE_TAPER_NAMES[options.get("hole_taper", "fusion")]
        if feature.HoleTaper != rule:
            feature.HoleTaper = rule
        feature.Reversed = sign < 0
        feature.SideTwoWithin = side_two_within(options, sign)
        feature.StartOffset = 0.0  # a start offset travels with the profile's binder
        _fp_side(
            feature,
            "",
            options["extent"],
            length,
            options["taper"],
            refs.get(1),
            extend_of(options, 1),
            options["object_offset"],
        )
        if direction == "two_sides":
            _fp_side(
                feature,
                "2",
                options["extent2"],
                options["distance2"],
                options["taper2"],
                refs.get(2),
                extend_of(options, 2),
                options["object_offset2"],
            )
        _fp_thin(feature, options)
        _refine(feature)
        return
    cut = feature.TypeId == "PartDesign::Pocket"
    feature.SideType = side_type
    toward = want * sign  # body coordinates, like a binder's shape
    _side_props(feature, "", options["extent"], length, options["taper"], refs.get(1), cut, toward)
    if direction == "two_sides":
        _side_props(
            feature,
            "2",
            options["extent2"],
            options["distance2"],
            options["taper2"],
            refs.get(2),
            cut,
            toward * -1.0,
        )
    native = _native_normal(feature)
    feature.Reversed = (want * sign).dot(native) < 0
    if hasattr(feature, "Refine"):
        _refine(feature)
    if hasattr(feature, "AllowMultiFace"):
        feature.AllowMultiFace = True


def _refine(feature):
    """Refine on, as every step has it (Fusion shows no seam where two faces lie in one
    plane), unless it was switched off to keep a Split Face before this step split
    (split_face.keep_splits): writing the step again from the dialog must not merge the
    split, to have it found and switched once more at every change."""
    try:
        from . import split_face

        if split_face.kept_unrefined(feature):
            return
    except Exception:
        pass
    feature.Refine = True


def _fp_side(feature, suffix, extent, length, taper, ref, extend="", offset=0.0):
    if ("Extend" + suffix) not in feature.PropertiesList:
        ExtrudeFeature.ensure_properties(feature)
    name = EXTEND_NAMES.get(extend, "Selected") if extent == "to_object" else "Selected"
    if getattr(feature, "Extend" + suffix) != name:
        setattr(feature, "Extend" + suffix, name)
    value = float(offset) if extent == "to_object" else 0.0
    if abs(getattr(feature, "ObjectOffset" + suffix).Value - value) > 1e-12:
        setattr(feature, "ObjectOffset" + suffix, value)
    setattr(feature, "TaperAngle" + suffix, float(taper))
    setattr(feature, "Length" + suffix, max(abs(float(length)), 1e-6))
    if extent == "distance":
        setattr(feature, "Type" + suffix, "Length")
    elif extent == "all":
        # A join goes as far as the part reaches (Pad's UpToLast); a cut through it all.
        join = getattr(feature, "Operation", "Intersect") == "Join"
        setattr(feature, "Type" + suffix, "UpToLast" if join else "ThroughAll")
    else:
        # A flat face or plane, a curved face (its whole surface) or a whole body (where the
        # extrusion first meets it): extrude_prism ends the side there, taper included.
        obj, sub = ref
        setattr(feature, "Type" + suffix, "UpToFace")
        setattr(feature, "UpToFace" + suffix, (obj, [sub] if sub else [""]))


def _fp_thin(feature, options):
    """A thin extrude's wall on Fission 180's own feature (Fusion's Thin Extrude)."""
    if "Thin" not in feature.PropertiesList:
        ExtrudeFeature.ensure_properties(feature)
    thin = bool(options.get("thin"))
    if feature.Thin != thin:
        feature.Thin = thin
    for suffix, location, thickness in (
        ("", "wall_location", "wall_thickness"),
        ("2", "wall_location2", "wall_thickness2"),
    ):
        name = WALL_NAMES[options[location]]
        if getattr(feature, "WallLocation" + suffix) != name:
            setattr(feature, "WallLocation" + suffix, name)
        value = max(float(options[thickness]), 1e-6)
        if abs(getattr(feature, "WallThickness" + suffix).Value - value) > 1e-12:
            setattr(feature, "WallThickness" + suffix, value)


# Dialog value -> the feature property that holds it (Pad, Pocket and Fission 180's own).
EXPRESSION_PROPS = {
    "distance": "Length",
    "distance2": "Length2",
    "taper": "TaperAngle",
    "taper2": "TaperAngle2",
    "wall_thickness": "WallThickness",
    "wall_thickness2": "WallThickness2",
    "object_offset": "ObjectOffset",
    "object_offset2": "ObjectOffset2",
}


def _expression_used(key, options):
    two = options["direction"] == "two_sides"
    if key == "distance":
        return options["extent"] == "distance"
    if key == "distance2":
        return two and options["extent2"] == "distance"
    if key == "taper2":
        return two
    if key == "wall_thickness":
        return bool(options.get("thin"))
    if key == "wall_thickness2":
        return bool(options.get("thin")) and two
    if key == "object_offset":
        return options["extent"] == "to_object"
    if key == "object_offset2":
        return two and options["extent2"] == "to_object"
    return True


def _factor(key, options):
    """What the property holds of a dialog value (parameters_core.with_factor): a negative
    distance is a reversed extrude of the positive length (-1), a symmetric half length is
    half of it (2)."""
    if key == "distance2":
        return -1 if options.get("signed_sides") and float(options["distance2"]) < 0 else 1
    if key != "distance":
        return 1
    if options["direction"] == "symmetric":
        factor = 2 if options["measurement"] == "half" else 1
        return -factor if float(options["distance"]) < 0 else factor
    return -1 if float(options["distance"]) < 0 else 1


def _apply_expressions(feature, options):
    """Formulas typed in the dialog become expressions on the feature's properties; a value
    typed as a plain number (or dragged) removes the formula again."""
    from . import parameters, parameters_core

    typed = options.get("expressions") or {}
    names = parameters.user_names(feature.Document)
    engine = dict(feature.ExpressionEngine)
    for key, prop in EXPRESSION_PROPS.items():
        if prop not in feature.PropertiesList:
            continue
        text = (typed.get(key) or "").strip()
        if text and _expression_used(key, options):
            expr = parameters_core.with_factor(
                parameters_core.to_freecad(text, names), _factor(key, options)
            )
            if engine.get(prop) != expr:
                feature.setExpression(prop, expr)
        elif prop in engine:
            feature.setExpression(prop, None)


# FreeCAD's name of a kind of quantity -> what a refusal calls it (others: "a density", in English).
_KINDS = {
    "length": tr("a length"),
    "angle": tr("an angle"),
    "area": tr("an area"),
    "volume": tr("a volume"),
    "mass": tr("a mass"),
    "force": tr("a force"),
    "pressure": tr("a pressure"),
}


def _article(word):
    return ("an " if word[:1].lower() in "aeiou" else "a ") + word


def check_kind(value, unit, text):
    """Fusion's formulas carry units and a field takes only its own kind: a length formula
    ("width", "width / 2") in an angle field, an angle in a distance field or a length in a
    count is refused (FreeCAD would take the bare number: 40 mm read as 40 degrees). A
    formula without a unit counts in the field's unit. Raises ExtrudeError with the reason."""
    if unit not in ("mm", "deg", ""):  # (a DistanceField's units)
        return
    found = getattr(value, "Unit", None)
    if found is None or found == App.Units.Unit():
        return
    wanted = App.Units.Quantity("1 " + unit).Unit if unit else App.Units.Unit()
    if found == wanted:
        return
    kind = (getattr(found, "Type", "") or "").lower()
    kind = _KINDS.get(kind) or (_article(kind) if kind else tr("a value with a unit"))
    if unit == "mm":
        raise ExtrudeError(
            tr("'{formula}' is {kind}, not a length. Type a length, for example 25.", formula=text, kind=kind)
        )
    if unit == "deg":
        raise ExtrudeError(
            tr("'{formula}' is {kind}, not an angle. Type an angle, for example 30.", formula=text, kind=kind)
        )
    raise ExtrudeError(
        tr("'{formula}' is {kind}, not a number. Type a number, for example 3.", formula=text, kind=kind)
    )


def evaluate(doc, text, unit=None):
    """Value of a formula typed in a field ("width * 2", "=width+5 mm"): a float in mm (or
    degrees for an angle). ``unit``: the field's unit ("mm", "deg", "" for a plain number);
    a formula of another kind is refused (check_kind). Raises ExtrudeError with the reason
    when it is no value."""
    from . import parameters, parameters_core

    # (wave 7, params: one reader for every value box. A number without a unit is in the
    # design's units also inside a formula, as in Fusion: parameters.read)
    try:
        return parameters.read(doc, text, unit).value
    except parameters_core.ParameterError as exc:
        raise ExtrudeError(str(exc))


def hide_sketches(profiles):
    """Fusion hides a profile's sketch once the extrude is made (OK), not before: while the
    dialog is open the sketch stays in view (Luca, R6)."""
    if not App.GuiUp:
        return
    for obj, _ in profiles:
        if is_text(obj):
            obj = obj.Sketch  # the text goes with its sketch (text_ui keeps them together)
        if is_sketch(obj):
            try:
                # Only a visible one: setting it again is a change FreeCAD records, and an
                # edit OK'd without a change then left an undo step that did nothing.
                if obj.ViewObject.Visibility:
                    from . import body_visibility

                    # (wave 7, fix-9) a hidden body kept on only to draw this sketch goes
                    # back to plainly hidden with it (its solid ready to show with its eye)
                    body_visibility.show_sketch(obj, False)
            except Exception:
                pass


_hide_sketches = hide_sketches  # first-version name


def _new_body(src_body, component=False):
    """A new body beside the source body (New Body), or inside a new component (New
    Component, Fusion's fifth operation)."""
    from . import components

    return components.body_for_new(src_body, component)


def _structure(feature, profiles, options, participants=None):
    """(target body or None for 'make a new one', feature type, needs binder).
    `participants`: the bodies a multi-body extrude acts on (None: the profile's body)."""
    src = _source_body(profiles)
    meta = load_meta(feature) if feature is not None else {}
    created = None
    if feature is not None and meta.get("created_body"):
        created = feature.Document.getObject(meta["created_body"])
    op = options["operation"]
    if created is not None:
        from .components_core import same_new

        if not same_new(meta.get("operation"), op):
            created = None  # New Body <-> New Component: the result moves (made again)
    if op in ("new_body", "new_component"):
        if created is not None:
            target = created
        elif op == "new_component":
            target = None  # always a new component with a new body in it
        elif feature is not None and owner_body(feature) is src and not has_result(src, feature):
            target = src  # the first solid of a body is already a new body
        elif not has_result(src) and (feature is None or owner_body(feature) is not src):
            # an empty sketch body (a sketch in a new component) holds the new solid; also
            # when the dialog's automatic Join had put the preview in a touched body of
            # another component first (else that empty body stayed beside a second one)
            target = src
        else:
            target = None  # a new body
    elif participants:
        from .extrude_bodies import lead_body

        target = lead_body(src, participants)
    else:
        target = src
    type_id = feature_type(op, options)
    if type_id != INTERSECT_TYPE and curved_elsewhere(options, target):
        type_id = INTERSECT_TYPE  # Fission 180's own feature (see curved_elsewhere)
    if type_id != INTERSECT_TYPE and op == "join" and target is not None:
        from .extrude_bodies import joins_beside

        if joins_beside(profiles, options, target, lead=feature):
            type_id = INTERSECT_TYPE  # two lumps side by side, no fuse (extrude_bodies.beside)
    return target, type_id, src


@stood.asked_for("feature")
def build(profiles, options, name="Extrude", feature=None, hide=True):
    """Create the extrude, or rebuild `feature` with new profiles/options.
    Returns the feature (a different object when its kind had to change). hide=False keeps
    the profile sketches in view (the dialog's preview; it hides them on OK)."""
    from .extrude_bodies import merge_tip, nothing_touched, participants_for, sync_followers

    options = options_with_defaults(options)
    profiles = check_profiles(profiles, thin=options["thin"])
    check_options(options)
    if feature is not None:
        for kept in ("own_join", "apart"):
            if load_meta(feature).get(kept):
                options[kept] = True
    options["merge_profiles"] = tapers_as_one(profiles, options)
    options["split_profiles"] = split_profiles(profiles)
    options["taper_holes"] = tapers_holes(profiles, options)
    options["side2_within"] = side_two_within(options, _sign1(profiles, options))
    participants = participants_for(feature, profiles, options)
    if participants is not None and not participants:
        if options["operation"] == "join":
            # Fusion: a Join that touches no body makes a new body.
            options = dict(options, operation="new_body")
            participants = None
        else:
            raise ExtrudeError(nothing_touched(options, doc=profiles[0][0].Document))
    elif (
        participants is None
        and options["operation"] == "join"
        and not options.get("apart")
        and _joins_nothing(profiles, options, feature)
    ):
        options = dict(options, operation="new_body")  # (no bodies list: scripts, old steps)
    target, type_id, src = _structure(feature, profiles, options, participants)
    if feature is not None:
        same_type = feature.TypeId == type_id and (
            type_id != INTERSECT_TYPE or is_intersect(feature)
        )
        if owner_body(feature) is target and same_type:
            _update(feature, target, profiles, options, hide)
            if hide and _lost_body(feature):
                return build(profiles, dict(options, own_join=True), name, feature, hide)
            sync_followers(feature, participants, options)
            if hide:
                _sync_pieces(feature, options)
            return feature
        # Rebuilt as another kind in its own body (a taper FreeCAD's extrude cannot make,
        # another operation), later steps are moved onto the new step (_move_users below),
        # as Fusion keeps them; only a move to another body cannot take them along.
        blocking = [] if owner_body(feature) is target else dependents(feature)
        if blocking:
            raise ExtrudeError(
                tr("{step} is used by {steps}, and this change moves it to another body, where they "
                "cannot follow it. Make a new extrude instead.", step=feature.Label, steps=", ".join(o.Label for o in blocking))
            )
    old_meta = load_meta(feature) if feature is not None else {}
    created = None
    if target is None:
        target = created = _new_body(src, options["operation"] == "new_component")
    elif old_meta.get("created_body") == target.Name:
        created = target  # still the body this extrude made
    before = feature if (feature is not None and owner_body(feature) is target) else None
    was_tip = before is not None and target.Tip is before
    after = None
    if feature is not None and before is None and created is None:
        # The extrude moves to another body (its sketch's body was left out, or taken
        # back): it goes in at its own place in time there, not after that body's later
        # steps (the timeline would show it jump to the end, its cut would come too late).
        from .extrude_bodies import insert_point, place_in

        after = place_in(target, feature)
        if after is target.Tip:
            after = None
    if after is not None:
        new = feature.Document.addObject(type_id, name)
        target.insertObject(new, insert_point(target, after, feature), True)
    else:
        new = _insert(target, type_id, name, before)
    if feature is not None:
        _keep_timeline_place(new, feature)
    if type_id == INTERSECT_TYPE:
        ExtrudeFeature(new)
        _attach_view_provider(new)
    _save_meta(new, {"created_body": created.Name if created is not None else None})
    try:
        _update(new, target, profiles, options, hide)
    except Exception:
        # Nothing half-made stays behind; the old feature is still there, untouched.
        _remove(new, keep_body=created is None or (feature is not None and before is not None))
        raise
    if hide and feature is None and created is None and _lost_body(new):
        _remove(new)
        return build(profiles, dict(options, own_join=True), name, None, hide)
    # The other bodies' steps follow the new lead (before the old one goes, with its links).
    sync_followers(new, participants, options, old=feature)
    if before is not None:
        _move_users(feature, new)
    if feature is not None:
        from .extrude_bodies import followers_of, is_pieces

        for follower in followers_of(feature):
            if is_pieces(follower) and owner_body(follower) is target:
                follower.Source = new  # its bodies stay theirs (extrude_pieces.sync)
        label = feature.Label
        _remove(feature, keep_body=owner_body(feature) is target)
        new.Label = label
    if (before is None and after is None) or was_tip:
        target.Tip = new
        show_tip(target)
    elif after is not None:
        from .extrude_bodies import _show_only_tip

        _show_only_tip(target)  # the new step is in the middle: the body's end stays shown
    merge_tip(new)
    if hide:
        _sync_pieces(new, options)
    return new


def _lost_body(feature):
    """True when FreeCAD's Pad "joined" the body away: OpenCASCADE's fuse gave nothing back
    (a boss whose round wall lies 4e-6 mm off the round end under it), and FreeCAD calls that
    empty step valid: the whole part was gone, reported as done (2026-12-22). The same with one of
    several areas (two circles that touch: only one of them was there). Fission 180's own
    extrude feature then does it, with a boolean that is checked."""
    if feature.TypeId != "PartDesign::Pad":
        return False
    base = getattr(feature, "BaseFeature", None)
    try:
        several = len((feature.Profile or (None, ()))[1]) > 1
        if not several if base is None else base.Shape.isNull() or not base.Shape.Solids:
            return False
        # (the document's own way for one step: what it built counts, it is not built twice)
        feature.Document.recompute([feature])
        shape = feature.Shape
        if not feature.isValid():
            return False
        return shape.isNull() or not shape.Solids or several and _smaller(shape, feature.AddSubShape)
    except Exception:
        return False


def _smaller(shape, added):
    """A join that is smaller than what it added has lost some of it."""
    from . import boolean_guard as guard

    if guard._volume(shape) >= guard._volume(added) * (1.0 - guard.REL):
        return False
    return guard._exact_volume(shape) < guard._exact_volume(added) * (1.0 - guard.REL)


def _move_users(old, new):
    """The later steps of the body that use `old`'s faces and edges (a sketch on its top, a
    fillet on its edge, a hole's sketch on its face) moved onto `new`, its replacement of
    another kind, before `old` goes. Each face or edge is taken where it is the same one, or
    found again by refind.py's rule, which refuses when in doubt: a step whose face cannot be
    found for sure turns red and says to pick it again (curves.relink_users, sure). Inside
    the caller's undo step. Never raises: a step left on `old` reports its lost link itself."""
    from . import curves
    from .extrude_bodies import followers_of

    try:
        followers = followers_of(old)
        users = [
            o
            for o in old.InList
            if o is not new
            and o.TypeId not in ("PartDesign::Body", "App::Part", "App::Origin")
            and not is_helper(o)
            and not any(o is f for f in followers)
        ]
        if users and curves.computed(new):
            curves.relink_users(old, new, sure=True, users=users)
    except Exception as exc:
        from . import warn

        warn("extrude: later steps not moved onto the new extrude: %s" % exc)


def _sync_pieces(feature, options):
    """A New Body extrude of separate profiles: one body per separate solid
    (extrude_pieces.py). Never fails the extrude itself. Only for a final build (scripts,
    the AI, the dialog's OK): the dialog's preview (hide=False) is rebuilt on every move of
    a drag, and splitting it there rebuilt the solid each time and hid the extrude behind
    the pieces step (live_shapes, CI #26); an existing pieces step follows the preview
    anyway (it recomputes from the extrude)."""
    try:
        from . import extrude_pieces

        # what was built (a Join touching nothing is made as a New Body), else the options'
        operation = load_meta(feature).get("operation") or options.get("operation")
        extrude_pieces.sync(feature, operation)
    except Exception as exc:
        from . import warn

        warn("extrude: separate bodies: %s" % exc)


def _joins_nothing(profiles, options, feature):
    """True when a Join (acting on the profile's body only) would not even touch that
    body's solid: Fusion makes a new body then, it never leaves a separate piece."""
    from .extrude_bodies import in_the_way

    src = _source_body(profiles)
    before = feature if feature is not None and owner_body(feature) is src else None
    if not _has_solid(src, before):
        return False  # the first solid of a body is a new body already
    try:
        found = in_the_way(profiles, options, lead=feature)
    except Exception:
        return False
    if found is None:
        return False  # cannot be told here: as before
    return src not in found[1]


def _keep_timeline_place(new, old):
    """A step rebuilt as a new object (another operation, another body) keeps the place of
    the one it replaces in the timeline, and its timeline group: the timeline orders steps
    by when they were made, and the new object is younger than every later step. Its columns
    in the configuration table go to the new one too."""
    from . import configurations

    configurations.step_replaced(old, new)  # (its columns in the configuration table)
    stood.goes_on(old, new)
    take_timeline_place(new, timeline_place(old))


def timeline_place(step):
    """Where `step` is in the timeline and its group, for take_timeline_place once it is gone; None: unknown."""
    try:
        from . import timeline_ops

        gid = getattr(step, timeline_ops.GROUP, "") or ""
        return float(timeline_ops._key(step)), gid, getattr(step, timeline_ops.GROUP_NAME, "") or ""
    except Exception as exc:
        from . import warn

        warn("extrude: the timeline place was not kept: %s" % exc)
        return None


def take_timeline_place(new, place):
    if place is None:
        return
    try:
        from . import timeline_ops

        key, gid, group = place
        rank = timeline_ops.RANK
        timeline_ops._add_prop(new, "App::PropertyFloat", rank, "Place in the design timeline")  # no-tr
        setattr(new, rank, key)
        if gid:
            timeline_ops._set_group(new, gid, group)
    except Exception as exc:
        from . import warn

        warn("extrude: the timeline place was not kept: %s" % exc)


def _update(feature, body, profiles, options, hide=True):
    meta = load_meta(feature)
    before_profiles = meta.get("profiles")
    doc = feature.Document
    old_helpers = [doc.getObject(n) for n in meta.get("helpers", [])]
    old_helpers = [h for h in old_helpers if h is not None]
    old_profile = [h for h in old_helpers if getattr(h, ROLE, "") == "ExtrudeProfile"]
    old_refs = [h for h in old_helpers if getattr(h, ROLE, "") == "ExtrudeRef"]
    old_start = [h for h in old_helpers if getattr(h, ROLE, "") == START_ROLE]
    helpers = []
    normal = profile_normal(profiles)
    if _needs_binder(body, profiles, options):
        offset = start_offset_of(profiles, options)
        existing = old_profile[0] if old_profile else None
        if existing is not None and dict(existing.ExpressionEngine).get("Placement"):
            existing.setExpression("Placement", None)  # placed again below
        binder = _binder(body, feature, profiles, normal * offset, existing=existing)
        helpers.append(binder)
        link = binder
        fp_profiles = [(binder, "")]
        same_body = all(owner_body(obj) is body for obj, _sub in profiles)
        if options["start"] == "object" and same_body and options.get("start_object"):
            # Fusion: the extrusion keeps starting on its object when that moves later
            helpers.append(
                _start_helper(
                    body,
                    feature,
                    binder,
                    profiles,
                    options["start_object"],
                    old_start[0] if old_start else None,
                )
            )
        formula = (options.get("expressions") or {}).get("start_offset")
        if options["start"] == "offset" and same_body and formula:
            from . import parameters, parameters_core

            text = parameters_core.to_freecad(formula, parameters.user_names(doc))
            helpers.append(
                _start_helper(
                    body,
                    feature,
                    binder,
                    profiles,
                    None,
                    old_start[0] if old_start else None,
                    typed=(offset, text),
                )
            )
    else:
        link = _direct_profile(profiles)
        fp_profiles = list(profiles)
    if is_intersect(feature):
        feature.Profiles = [(obj, [sub]) for obj, sub in fp_profiles]  # "" = whole object
    else:
        feature.Profile = link
    refs = {}
    for side, opt, ext in ((1, "extent_object", "extent"), (2, "extent_object2", "extent2")):
        if side == 2 and options["direction"] != "two_sides":
            continue
        if options[ext] == "to_object" and options.get(opt) is not None:
            refs[side] = _local_ref(
                body, feature, options[opt], helpers, old_refs, extend_of(options, side), profiles
            )
    # Helpers that are no longer needed go (a profile binder after "start: profile", ...).
    keep = {h.Name for h in helpers}
    for helper in old_helpers:
        if helper.Name not in keep:
            _delete(helper)
    meta["normal"] = list(stood.place_of(body).Rotation.inverted().multVec(normal))
    _save_meta(feature, meta)  # the intersect feature reads the normal when it computes
    _apply(feature, body, profiles, options, refs)
    _apply_expressions(feature, options)
    meta.update(
        {
            "v": 1,
            "operation": options["operation"],
            "start": options["start"],
            "start_offset": float(options["start_offset"]),
            "start_object": _ref_json(options.get("start_object")),
            "measurement": options["measurement"],
            "flip": bool(options.get("flip")),
            "profiles": [[obj.Name, sub] for obj, sub in profiles],
            "extent_object": _ref_json(options.get("extent_object")),
            "extent_object2": _ref_json(options.get("extent_object2")),
            "extend": options.get("extend") or "",
            "extend2": options.get("extend2") or "",
            "object_offset": float(options.get("object_offset") or 0.0),
            "object_offset2": float(options.get("object_offset2") or 0.0),
            "helpers": [h.Name for h in helpers],
            "normal": list(stood.place_of(body).Rotation.inverted().multVec(normal)),
            "hole_taper": options.get("hole_taper", "fusion"),
            "signed_sides": bool(options.get("signed_sides")),
            "negative": float(options["distance"]) < 0,
        }
    )
    for kept in ("own_join", "apart"):
        if options.get(kept):
            meta[kept] = True
    from . import sketch_area_id

    # (picked again: what it took as a whole sketch no longer says what it is)
    sketch_area_id.picked_again(feature, before_profiles, meta["profiles"])
    _save_meta(feature, meta)
    if hide:
        hide_sketches(profiles)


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


def show_tip(body):
    """FreeCAD draws a body through its Tip feature, and a new feature hides the one before
    it. A feature removed by code (FreeCAD's own Delete does this itself) left the new Tip
    hidden: the whole part vanished from the view although it was still there."""
    tip = body.Tip if body is not None else None
    if tip is None:
        return
    try:
        if App.GuiUp and tip.ViewObject is not None:
            tip.ViewObject.Visibility = True
        else:
            tip.Visibility = True
    except Exception:
        pass


def _remove(feature, keep_body=True):
    """Delete an extrude with its helpers (and the body it created, when asked)."""
    meta = load_meta(feature)
    doc = feature.Document
    from .extrude_bodies import followers_of, remove_follower

    for follower in followers_of(feature):  # the steps it drove in other bodies go too
        remove_follower(follower)
    body = owner_body(feature)
    was_tip = body is not None and body.Tip is feature
    helpers = [doc.getObject(n) for n in meta.get("helpers", [])]
    _delete(feature)
    for helper in helpers:
        if helper is not None:
            _delete(helper)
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
        show_tip(body)


def remove(feature):
    _remove(feature, keep_body=False)


def make(body, profile, options, name="Extrude"):
    """New extrude with Fusion-style options. `profile`: a sketch (whole sketch),
    (feature, "FaceN"), (sketch, "InternalFaceN") or a list of those. `body` is used
    when the profile does not say (kept for callers of the first version)."""
    profiles = normalize(profile)
    if not profiles:
        raise ExtrudeError(tr("Select a profile first."))
    feature = build(profiles, options, name)
    return feature


def update(feature, profile, options):
    return build(normalize(profile), options, feature=feature)


# -- reading back ------------------------------------------------------------------------
def profiles_of(feature):
    """The profiles of an existing extrude, as picked (binders resolved)."""
    meta = load_meta(feature)
    doc = feature.Document
    if meta.get("profiles"):
        found = []
        for name, sub in meta["profiles"]:
            obj = doc.getObject(name)
            if obj is not None:
                found.append((obj, sub))
        if found:
            return found
    if is_intersect(feature):
        return [(obj, (subs or [""])[0]) for obj, subs in feature.Profiles]
    value = feature.Profile
    obj = value[0] if isinstance(value, tuple) else value
    subs = [s for s in (list(value[1]) if isinstance(value, tuple) and len(value) > 1 else [])]
    subs = [s for s in subs if s]
    if obj is None:
        return []
    if getattr(obj, ROLE, "") == "ExtrudeProfile":
        found = []
        for linked, linked_subs in obj.Support:
            for sub in linked_subs or [""]:
                found.append((linked, sub))
        return found
    if not subs:
        return [(obj, "")]
    return [(obj, s) for s in subs]


def profile_of(feature):
    """First-version name: the profile in make()'s form."""
    profiles = profiles_of(feature)
    if len(profiles) == 1:
        obj, sub = profiles[0]
        return obj if not sub else (obj, sub)
    return profiles


def read(feature):
    """(profiles, options) of an existing extrude, the way the dialog shows them."""
    meta = load_meta(feature)
    doc = feature.Document
    profiles = profiles_of(feature)
    options = dict(DEFAULTS)
    intersect = is_intersect(feature)
    own = getattr(feature, "Operation", "Intersect") if intersect else None
    cut = feature.TypeId == "PartDesign::Pocket" or own == "Cut"
    if intersect and own == "Intersect":
        operation = "intersect"
    elif cut:
        operation = "cut"
    else:
        made = meta.get("operation")
        operation = made if made in ("new_body", "new_component") else "join"
    options["operation"] = operation
    for name in ("start", "measurement"):
        if meta.get(name) in (STARTS if name == "start" else MEASUREMENTS):
            options[name] = meta[name]
    options["start_offset"] = float(meta.get("start_offset", 0.0))
    options["start_object"] = _ref_load(doc, meta.get("start_object"))
    options["flip"] = bool(meta.get("flip", False))
    options["direction"] = {"Symmetric": "symmetric", "Two sides": "two_sides"}.get(
        feature.SideType, "one_side"
    )

    def extent_of(kind):
        if kind == "Length":
            return "distance"
        if kind in ("ThroughAll", "UpToLast"):
            return "all"
        if kind in ("UpToFace", "UpToShape"):
            return "to_object"
        return "distance"

    options["extent"] = extent_of(feature.Type)
    options["extent2"] = extent_of(feature.Type2)
    options["taper"] = feature.TaperAngle.Value
    options["taper2"] = feature.TaperAngle2.Value
    # the rule its holes were tapered by: an extrude made before 2026-12-17 keeps "legacy"
    if intersect:
        options["hole_taper"] = hole_rule(feature)
    else:
        rule = meta.get("hole_taper")
        options["hole_taper"] = rule if rule in HOLE_TAPERS else "legacy"
    if intersect and bool(getattr(feature, "Thin", False)):
        names = {v: k for k, v in WALL_NAMES.items()}
        options["thin"] = True
        options["wall_location"] = names.get(feature.WallLocation, "side1")
        options["wall_thickness"] = feature.WallThickness.Value
        options["wall_location2"] = names.get(feature.WallLocation2, "side1")
        options["wall_thickness2"] = feature.WallThickness2.Value
    options["extent_object"] = _ref_load(doc, meta.get("extent_object")) or _link_ref(feature, "")
    options["extent_object2"] = _ref_load(doc, meta.get("extent_object2")) or _link_ref(
        feature, "2"
    )
    for name in ("extend", "extend2"):
        options[name] = meta.get(name, "") if meta.get(name, "") in EXTENDS else ""
    for name in ("object_offset", "object_offset2"):
        options[name] = float(meta.get(name, 0.0) or 0.0)
    length = feature.Length.Value
    # Direction actually used, against the profile normal: the sign of the distance.
    sign = 1.0
    try:
        if intersect:
            sign = -1.0 if feature.Reversed else 1.0
        elif profiles:
            body = owner_body(feature)
            want = profile_normal(profiles)
            if body is not None:
                want = stood.place_of(body).Rotation.inverted().multVec(want)
            native = _native_normal(feature)
            used = native * (-1.0 if feature.Reversed else 1.0)
            sign = 1.0 if used.dot(want) >= 0 else -1.0
    except Exception:
        pass
    if options["direction"] == "symmetric":
        sign = -1.0 if meta.get("negative") else 1.0
        options["distance"] = sign * (length if options["measurement"] == "whole" else length / 2.0)
    else:
        options["distance"] = sign * length
    options["flip"] = False  # the sign of the distance already says which side
    side2 = 1.0  # side two's way, as `sign` is side one's
    options["distance2"] = feature.Length2.Value
    options["signed_sides"] = bool(meta.get("signed_sides"))
    if options["signed_sides"]:
        within = bool(getattr(feature, "SideTwoWithin", False))
        side2 = sign * (-1.0 if within else 1.0)
        options["distance2"] *= side2
    try:
        from . import parameters_core

        engine = dict(feature.ExpressionEngine)
        # the ways it was built with (a parameter may have turned a length negative since)
        built = dict(options, distance=sign, distance2=side2)
        options["expressions"] = {
            key: parameters_core.without_factor(
                parameters_core.from_freecad(engine[prop]), _factor(key, built)
            )
            for key, prop in EXPRESSION_PROPS.items()
            if prop in engine
        }
    except Exception:
        options["expressions"] = {}
    if options["start"] == "offset":
        for helper in (doc.getObject(n) for n in meta.get("helpers", [])):
            if helper is None or getattr(helper, ROLE, "") != START_ROLE:
                continue
            text = dict(helper.ExpressionEngine).get("Typed", "")
            if text:
                options["start_offset"] = helper.Typed.Value  # (its parameter may have moved)
                options["expressions"]["start_offset"] = parameters_core.from_freecad(text)
    from .extrude_bodies import stored_bodies

    options["bodies"] = stored_bodies(feature)
    if options["hole_taper"] == "legacy" and not _hole_rule_matters(profiles, options):
        options["hole_taper"] = "fusion"  # (nothing it built depends on it: the rule now)
    return profiles, options


def _hole_rule_matters(profiles, options):
    """True when an extrude's shape depends on how its taper moves holes: a taper (or a
    formula for one) and a profile with a hole, or a thin wall's bands."""
    keys = ["taper"] + (["taper2"] if options.get("direction") == "two_sides" else [])
    formulas = options.get("expressions") or {}
    if not any(abs(float(options.get(k) or 0.0)) > 1e-9 or formulas.get(k) for k in keys):
        return False
    if options.get("thin"):
        return True
    try:
        return any(len(face.Wires) > 1 for face in global_faces(profiles))
    except Exception:
        return True


def _link_ref(feature, suffix):
    if ("UpToFace" + suffix) in feature.PropertiesList:
        kind = getattr(feature, "Type" + suffix, "")
        if kind == "UpToFace":
            link = getattr(feature, "UpToFace" + suffix)
            if link and link[0] is not None:
                sub = link[1][0] if link[1] else ""
                return (link[0], sub)
        if kind == "UpToShape":
            links = getattr(feature, "UpToShape" + suffix)
            if links:
                return (links[0][0], "")
    return None


# -- the cut preview -----------------------------------------------------------------------
def tool_shape(feature):
    """The volume a cut extrude removes material with, in global coordinates, or None:
    what the dialog shows in red while it is open (Fusion's cut preview). A Pocket keeps
    it as AddSubShape; Fission 180's own feature (a tapered cut FreeCAD cannot make) keeps it
    on its proxy. A side going through All stops at the far side of the part, like Fusion's
    preview, instead of reaching as far as FreeCAD extends it."""
    if feature is None:
        return None
    try:
        if is_intersect(feature):
            tool = getattr(getattr(feature, "Proxy", None), "tool", None)
            if tool is None or tool.isNull():
                return None
            shape = tool.copy()
            body = owner_body(feature)
            if body is not None:
                shape.Placement = stood.place_of(body).multiply(shape.Placement)
        else:
            sub = getattr(feature, "AddSubShape", None)
            if sub is None or sub.isNull():
                return None
            shape = sub.copy()
            shape.Placement = stood.place_of(feature).multiply(sub.Placement)
        if shape.isNull() or not shape.Solids:
            return None
        through = _through_all(feature)
        if through:
            shape = _with_far_bodies(feature, shape)
        box = _parts_box(feature) if through else None
        if box is not None:
            import Part

            box.enlarge(max(box.DiagonalLength * 1e-3, 1e-3))
            limit = Part.makeBox(
                box.XLength, box.YLength, box.ZLength, App.Vector(box.XMin, box.YMin, box.ZMin)
            )
            clipped = shape.common(limit)
            if not clipped.isNull() and clipped.Solids:
                shape = clipped
        return shape
    except Exception:
        return None


def _with_far_bodies(feature, shape):
    """A cut through All acts on every body in its way (R8), but the extrude's own tool
    (FreeCAD's) only reaches a little past the sketch's body: the tools its hidden steps in
    the other bodies use (built to reach them) are added, so the red reaches them too."""
    try:
        from . import bodies
        from .extrude_bodies import follower_tool, followers_of, is_merge

        followers = [f for f in followers_of(feature) if not is_merge(f)]
    except Exception:
        return shape
    for follower in followers:
        base = getattr(follower, "BaseFeature", None)
        try:
            if base is None or base.Shape.isNull():
                continue
            more = follower_tool(feature, bodies.global_shape(base))
            if more is not None and not more.isNull() and more.Solids:
                shape = shape.fuse(more)
        except Exception:
            continue
    return shape


def _parts_box(feature):
    """The box around every part the extrude acts on, as they were before it (its own body
    and the bodies it cuts through: R8), in global coordinates; None when there is none."""
    steps = [feature]
    try:
        from .extrude_bodies import followers_of, is_merge

        steps += [f for f in followers_of(feature) if not is_merge(f)]
    except Exception:
        pass
    box = None
    for step in steps:
        base = getattr(step, "BaseFeature", None)
        if base is None or base.Shape.isNull():
            continue
        found = _to_global(base.Shape, base).BoundBox
        if box is None:
            box = found
        else:
            box.add(found)
    return box


def _through_all(feature):
    """True if a side of the extrude goes through All."""
    for prop in ("Type", "Type2"):
        value = str(getattr(feature, prop, ""))
        if value in ("ThroughAll", "UpToLast"):
            return True
    return False


# -- auto operation ----------------------------------------------------------------------
def goes_into_material(base_shape, profiles, distance, options=None):
    """True if extruding the profile by `distance` starts inside existing material, which
    is when Fusion switches the operation to Cut on its own. base_shape is in the body's
    coordinates (a feature's Shape)."""
    if base_shape is None or base_shape.isNull() or not base_shape.Solids:
        return False
    try:
        profiles = normalize(profiles)
        obj, sub = profiles[0]
        faces = local_faces(obj, sub)
        if not faces:
            return False
        point = interior_point(faces[0])
        normal = profile_normal(profiles, local=True)
        if options is not None and options.get("start") != "profile":
            point = point + normal * start_offset_of(profiles, options)
        step = 0.01 if distance >= 0 else -0.01
        return base_shape.isInside(point + normal * step, 1e-7, True)
    except Exception:
        return False


# -- first-version names (golden builder, tests) ----------------------------------------------
def apply(feature, options):
    """Rewrite the options of an existing extrude in place (first-version API)."""
    profiles = profiles_of(feature)
    return build(profiles, options, feature=feature)


def switch(body, feature, options):
    return build(profiles_of(feature), options, feature=feature)
