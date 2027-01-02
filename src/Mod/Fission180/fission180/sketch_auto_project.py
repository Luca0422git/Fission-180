# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's "Auto project geometry on active sketch plane": a new sketch on a flat face of
the part starts with the face's edges projected into it, as purple curves that make
profiles with what is drawn against them (Luca: "When sketching on a face of a body, the
edges of the face should already be projected").

FreeCAD projects every edge of a face it is given as one external reference
(SketchObject::addExternal with a face); `defining` makes the curves profile-making.
No Qt here: Create Sketch (sketch_ui.create_sketch) and the golden-model builder use it.
"""

import FreeCAD as App

from . import log
from . import transactions
from .i18n import trn

PARAM = ("User parameter:BaseApp/Preferences/Mod/Fission180/SketchInference", "AutoProject")  # no-tr


def enabled():
    """Preferences > Design > "Auto project geometry on active sketch plane" (Fusion's
    name for it since wave 7; default on: Luca's wish of 2026-10-16, Fusion's own is said
    to be off by default)."""
    try:
        return App.ParamGet(PARAM[0]).GetBool(PARAM[1], True)
    except Exception:
        return True


def auto_project(sketch, target, at=None, compute=None):
    """A sketch on a flat face gets the face's edges as projected (purple) curves that make
    profiles, like Fusion's "Auto project geometry on active sketch plane". One external
    reference to the whole face (FreeCAD projects every edge of a face it is given).

    `target` is the face as it is now, on the earliest step that has it with this outline
    (sketch_ui.create_sketch): a hole drilled in the face later is left out (suppressing or
    deleting it leaves the curves alone, fixsketch_hole D; its edges are projected with P),
    while a face a later Draft or fillet reshaped is projected as it is after it (Luca,
    2026-10-23). `at`: a point of the face (body coordinates), kept so that follow() finds
    the face again when the steps before the sketch change. Never raises: a face that
    cannot be projected (another body's) leaves the sketch without, with a note in the
    log. `compute`: instead of the recompute of the design. Returns the number of curves
    projected."""
    if not target[1].startswith("Face"):
        return 0
    before = len(sketch.ExternalGeo)
    try:
        sketch.addExternal(target[0].Name, target[1], True, False)
        (compute or sketch.Document.recompute)()
    except Exception as exc:
        log("sketch: the face's edges were not projected (%s: %s)" % (target[1], exc))
        return 0
    count = len(sketch.ExternalGeo) - before
    remember(sketch, list(sketch.ExternalGeo)[before:])
    if at is not None:
        remember_anchor(sketch, at)
    log(
        "sketch: %d edge(s) of %s.%s projected (Auto project)" % (count, target[0].Label, target[1])
    )
    return count


PROPERTY = "Fission180AutoProjected"


def remember(sketch, geos):
    """Keep the ids of the curves Auto project made (a hidden property of the sketch, kept
    in the file): the area only they bound is the face itself (sketch_regions.face_areas),
    while curves the person projects with P make profiles as usual."""
    try:
        import Sketcher

        ids = [Sketcher.ExternalGeometryFacade(g).Id for g in geos]
        if PROPERTY not in sketch.PropertiesList:
            sketch.addProperty(
                "App::PropertyIntegerList",
                PROPERTY,
                "Fission180",
                "Ids of the projected curves Auto project made (the face's own edges)",
            )
            sketch.setEditorMode(PROPERTY, 2)
        setattr(sketch, PROPERTY, ids)
    except Exception as exc:
        log("sketch: Auto project ids not kept: %s" % exc)


ANCHOR = "Fission180AutoProjectedAt"


def remember_anchor(sketch, point):
    """Keep the point of the face Create Sketch was clicked on (`point` in body coordinates;
    kept in the sketch's own, so it moves with the face: a hidden property kept in the
    file): follow() finds the face there again."""
    try:
        if ANCHOR not in sketch.PropertiesList:
            sketch.addProperty(
                "App::PropertyVector",
                ANCHOR,
                "Fission180",
                "A point of the face whose edges Auto project made (sketch coordinates)",
            )
            sketch.setEditorMode(ANCHOR, 2)
        setattr(sketch, ANCHOR, sketch.Placement.inverse().multVec(App.Vector(point)))
    except Exception as exc:
        log("sketch: Auto project point not kept: %s" % exc)


def auto_ids(sketch):
    """The ids of the curves Auto project made in this sketch (remember), or set()."""
    try:
        return set(getattr(sketch, PROPERTY, ()) or ())
    except Exception:
        return set()


def auto_curves_left(sketch):
    """True while at least one of the curves Auto project made is still in the sketch
    (also as a "missing reference" copy of a face that is gone for now)."""
    import Sketcher

    ids = set(auto_ids(sketch))
    if not ids:
        return False
    try:
        for geo in list(sketch.ExternalGeo)[2:]:
            if Sketcher.ExternalGeometryFacade(geo).Id in ids:
                return True
    except Exception:
        return True  # (cannot tell: as before)
    return False


def missing_edges(sketch, obj, sub):
    """(edges of the part's element `sub` of `obj` ("FaceN": its edges, "EdgeN": itself)
    that the sketch does not have yet, how many it has; a seam is neither). An edge is in
    the sketch when it is referenced itself or lies on an edge of a projected face or edge
    (Auto project took the face from an earlier step, sketch_ui._earliest: the same edges
    under other names).
    ([], 0) for anything else."""
    from . import edge_faces

    try:
        shape = obj.Shape
        if sub.startswith("Face"):
            names = []
            element = shape.getElement(sub)
            for edge in element.Edges:
                number = edge_faces.edge_number(shape, edge)
                if number is not None:
                    names.append("Edge%d" % number)
        elif sub.startswith("Edge"):
            names = [sub]
        else:
            return [], 0
        # (no seam: a round face's line where it meets itself is no edge in Fusion; seam_edges)
        from . import seam_edges

        seams = seam_edges.hidden_of(obj)
        names = [n for n in names if int(n[4:]) not in seams]
        known = []  # edges the sketch has: (object, edge shape)
        for ref_obj, subs in sketch.ExternalGeometry:
            for ref in subs:
                if ref.startswith("Face"):
                    known += list(ref_obj.Shape.getElement(ref).Edges)
                elif ref.startswith("Edge"):
                    known.append(ref_obj.Shape.getElement(ref))
        missing = []
        known = edge_faces.Near(known)
        for name in names:
            edge = shape.getElement(name)
            first, last = edge.ParameterRange
            points = [edge.valueAt(first + (last - first) * k) for k in (0.0, 0.5, 1.0)]
            if not all(_on(known.near(p), p) for p in points):
                missing.append(name)
        return missing, len(names) - len(missing)
    except Exception:
        return [], 0


def add_edges(sketch, obj, names):
    """Project the part's edges `names` of `obj` into the sketch (defining: they make
    profiles) in one undo step "Project". Returns how many curves came in."""
    doc = sketch.Document
    before = len(sketch.ExternalGeo)
    doc.openTransaction("Project")
    try:
        for name in names:
            sketch.addExternal(obj.Name, name, True, False)
        doc.recompute()
    except Exception:
        transactions.close(doc, abort=True)
        raise
    transactions.close(doc)
    return len(sketch.ExternalGeo) - before


def _on(edges, point, tolerance=1e-6):
    import Part

    vertex = Part.Vertex(point)
    return any(e.distToShape(vertex)[0] <= tolerance for e in edges)


# -- the face as it is at the sketch's place ---------------------------------------------------
def source(sketch):
    """(object, plain sub or None) the curves Auto project made are projected from. The sub
    is None when the link is gone (FreeCAD keeps the curves as "missing reference" copies
    when the face goes: a step before the sketch suppressed or deleted)."""
    import Sketcher

    from . import sketch_external

    ids = auto_ids(sketch)
    if not ids:
        return None, None
    ref, missing = None, False
    for geo in list(sketch.ExternalGeo)[2:]:
        try:
            facade = Sketcher.ExternalGeometryFacade(geo)
            if facade.Id in ids:
                ref = facade.Ref
                break
        except Exception:
            continue
    if not ref:
        return None, None
    try:
        missing = facade.testFlag("Missing")
    except Exception:
        pass
    obj = sketch.Document.getObject(ref.split(".", 1)[0])
    if obj is None or missing:
        return obj, None
    sub = sketch_external._sub_of(ref, obj.Name)
    for linked, subs in sketch.ExternalGeometry or []:
        if linked is obj:
            for s in [subs] if isinstance(subs, str) else list(subs):
                if s == sub or sketch_external.plain_sub(obj, s) == sketch_external.plain_sub(
                    obj, sub
                ):
                    return obj, sketch_external.plain_sub(obj, s)
    return obj, None


def _followable(sketch):
    """The sketch, its body and the step it hangs on, when Auto project's face follows the
    design (a sketch Create Sketch made on a face of its own body), else None."""
    from . import hole

    if ANCHOR not in sketch.PropertiesList or not auto_ids(sketch):
        return None
    if not auto_curves_left(sketch):
        # The person deleted the Auto-projected edges from the sketch: they stay deleted
        # (wave 7, the book parity report: "deleting the auto-projected edges does not
        # stick: Finish Sketch puts them back"; Fusion's projected curves are the
        # person's to delete, forum "Help with unwanted auto projected geometry").
        return None
    if sketch.MapMode != "FlatFace" or not sketch.AttachmentSupport:
        return None
    body = hole.owner_body(sketch)
    attached = sketch.AttachmentSupport[0][0]
    if body is None or hole.owner_body(attached) is not body:
        return None
    if App.GuiUp:
        import FreeCADGui as Gui

        try:
            gdoc = Gui.getDocument(sketch.Document.Name)
            vp = gdoc.getInEdit() if gdoc is not None else None
            if vp is not None and getattr(vp, "Object", None) is sketch:
                return None  # being edited: left alone until it is closed
        except Exception:
            pass
    return body


def _one_link(sketch):
    """True while the curves Auto project made come from one link (the face)."""
    import Sketcher

    ids = auto_ids(sketch)
    refs = set()
    try:
        for geo in list(sketch.ExternalGeo)[2:]:
            facade = Sketcher.ExternalGeometryFacade(geo)
            if facade.Id in ids:
                refs.add(facade.Ref)
    except Exception:
        return True  # (cannot tell: as before)
    if len(refs) != 1:
        return False
    _obj, sub = source(sketch)
    return sub is None or sub.startswith("Face")


# -- deleting some of a face's projected curves --------------------------------------------------
def delete_projected(sketch, wanted):
    """Delete the projected curves whose ids (ExternalGeometryFacade.Id) are in `wanted`,
    and only those, inside the caller's undo step. Returns how many curves went.

    FreeCAD removes a projected curve by removing the link it came from, and a face's link
    (Auto project, P on a face) carries every edge of the face: deleting one edge took them
    all. Fusion deletes only the one. When some but not all curves of a face's link are
    wanted, the link is first split into one link per edge of the face (split_link: the
    curves stay where they are, linked to their edges, with their constraints), then the
    wanted ones are deleted on their own."""
    wanted = set(wanted)
    by_ref = {}
    for _index, ident, ref in _rows(sketch):
        if ident in wanted and ref:
            by_ref.setdefault(ref, set()).add(ident)
    for ref, ids in by_ref.items():
        members = {ident for _i, ident, r in _rows(sketch) if r == ref}
        if members <= ids:
            continue  # the whole link: one delete below takes it
        twins = split_link(sketch, ref)
        if twins is None:
            log("sketch: the projected face could not be split: all its edges are deleted")
            continue
        wanted = (wanted - ids) | {twins[i] for i in ids if i in twins}
    _remember_gone(sketch, wanted)
    gone = 0
    for _ in range(len(wanted) + 1):
        left = [index for index, ident, _ref in _rows(sketch) if ident in wanted]
        if not left:
            break
        before = len(sketch.ExternalGeo)
        sketch.delExternal(-(left[-1] + 1))
        gone += before - len(sketch.ExternalGeo)
    _forget_gone(sketch)
    return gone


GONE = "Fission180AutoProjectedGone"


def _three(curve):
    """Start, middle and end of a curve (sketch coordinates; a point: itself three times)."""
    if hasattr(curve, "X") and not hasattr(curve, "FirstParameter"):
        p = App.Vector(curve.X, curve.Y, 0)
        return [p, p, p]
    first, last = curve.FirstParameter, curve.LastParameter
    return [curve.value(first), curve.value((first + last) / 2.0), curve.value(last)]


def _curve3(a, m, b, segment=False):
    """The line, arc or full circle through start `a`, middle `m` and end `b` (as long as
    its line / circle, or, with `segment`, only from `a` to `b`); None for a point."""
    import Part

    if (a - b).Length < 1e-7:
        if (a - m).Length < 1e-7:
            return None
        return Part.Circle((a + m) * 0.5, App.Vector(0, 0, 1), (a - m).Length * 0.5)
    if (m - (a + b) * 0.5).Length < 1e-7:
        return Part.LineSegment(a, b) if segment else Part.Line(a, b)
    arc = Part.Arc(a, m, b)
    return arc if segment else Part.Circle(arc.Center, App.Vector(0, 0, 1), arc.Radius)


def _remember_gone(sketch, wanted):
    """Keep where the Auto-projected curves deleted one by one were (a hidden property of
    the sketch, kept in the file; start, middle and end of each, sketch coordinates):
    when the face is projected again (_follow_split) the curves lying along them stay
    deleted."""
    try:
        auto = auto_ids(sketch)
        geos = list(sketch.ExternalGeo)
        points = []
        for index, ident, _ref in _rows(sketch):
            if ident in wanted and ident in auto:
                points += _three(geos[index])
        if not points:
            return
        if GONE not in sketch.PropertiesList:
            sketch.addProperty(
                "App::PropertyVectorList",
                GONE,
                "Fission180",
                "Where the Auto-projected edges deleted one by one were (start, middle, end)",
            )
            sketch.setEditorMode(GONE, 2)
        setattr(sketch, GONE, list(getattr(sketch, GONE)) + points)
    except Exception as exc:
        log("sketch: deleted Auto project edges not kept: %s" % exc)


def _gone_curves(sketch):
    """The deleted ones (_remember_gone) as curves, each as long as its line or circle."""
    out = []
    try:
        points = list(getattr(sketch, GONE, []) or [])
    except Exception:
        return out
    for k in range(0, len(points) - 2, 3):
        try:
            out.append(_curve3(*points[k : k + 3]))
        except Exception:
            continue
    return [c for c in out if c is not None]


def _along(curve, gone, tol=1e-6):
    """Does `curve` (sketch coordinates) lie along one of the deleted curves?"""
    import Part

    points = [Part.Vertex(p) for p in _three(curve)]
    for g in gone:
        try:
            # (an infinite line: a long stretch of it)
            if isinstance(g, Part.Line):
                d = g.Direction
                shape = Part.LineSegment(g.Location - d * 1e6, g.Location + d * 1e6).toShape()
            else:
                shape = g.toShape()
        except Exception:
            continue
        if all(shape.distToShape(v)[0] <= tol for v in points):
            return True
    return False


def _same(a, b, tol=1e-6):
    """Two curves on one place (either way round; full circles by centre and radius)."""
    pa, pb = _three(a), _three(b)
    if (pa[0] - pa[2]).Length <= tol and (pb[0] - pb[2]).Length <= tol:
        if hasattr(a, "Radius") and hasattr(b, "Radius"):
            return (a.Center - b.Center).Length <= tol and abs(a.Radius - b.Radius) <= tol
    same = all((p - q).Length <= tol for p, q in zip(pa, pb))
    flipped = all((p - q).Length <= tol for p, q in zip(pa, reversed(pb)))
    return same or flipped


def _face_curves(sketch, target):
    """The edges of `target` (step, "FaceN") as curves in the sketch's coordinates."""
    inverse = sketch.Placement.inverse()
    out = []
    for edge in target[0].Shape.getElement(target[1]).Edges:
        first, last = edge.ParameterRange
        pts = [inverse.multVec(edge.valueAt(first + (last - first) * k)) for k in (0.0, 0.5, 1.0)]
        pts = [App.Vector(p.x, p.y, 0) for p in pts]
        try:
            out.append(_curve3(*pts, segment=True))
        except Exception:
            out.append(None)
    return out


def _follow_split(sketch, want):
    """follow() for a face some of whose projected edges were deleted one by one (each left
    linked to its own edge: delete_projected). Nothing to do while the face at the kept point
    has exactly the curves left plus the deleted ones (a taller block: the edges moved with
    it). Else (its outline changed, an edge is missing, or another face stands there now)
    the face is projected again in their place, as for a whole face (the constraints on the
    curves left move to the new ones: _reproject), and the new curves lying along the
    deleted ones are deleted again. True when the curves changed."""
    import Sketcher

    ids = auto_ids(sketch)
    geos = list(sketch.ExternalGeo)
    left, missing = [], False
    for index, ident, _ref in _rows(sketch):
        if ident in ids:
            left.append(geos[index])
            try:
                missing = missing or Sketcher.ExternalGeometryFacade(geos[index]).testFlag(
                    "Missing"
                )
            except Exception:
                pass
    gone = _gone_curves(sketch)
    face = _face_curves(sketch, want)
    if not missing and None not in face:
        matched = set()
        fits = True
        for curve in face:
            hit = [k for k, c in enumerate(left) if k not in matched and _same(curve, c)]
            if hit:
                matched.add(hit[0])
            elif not _along(curve, gone):
                fits = False
                break
        if fits and len(matched) == len(left):
            return False  # the face is as the curves say
        if _built_on(sketch):
            return False  # (as for a whole face: the areas built on stay)
    if not _reproject(sketch, want):
        return False
    again = [
        ident
        for index, ident, _ref in _rows(sketch)
        if ident in auto_ids(sketch) and _along(list(sketch.ExternalGeo)[index], gone)
    ]
    if again:
        delete_projected(sketch, set(again))
        sketch.recompute()
    return True


def _rows(sketch):
    """[(index in ExternalGeo, facade Id, Ref)] of the sketch's projected curves (not the
    axes)."""
    import Sketcher

    rows = []
    for index, geo in enumerate(list(sketch.ExternalGeo)):
        if index < 2:
            continue
        try:
            facade = Sketcher.ExternalGeometryFacade(geo)
            rows.append((index, facade.Id, facade.Ref or ""))
        except Exception:
            continue
    return rows


def split_link(sketch, ref):
    """Replace the sketch's link `ref` to a face by one link per edge of the face: each
    curve stays where it is (the curve projected from its edge stands in its place), the
    constraints on it move to that curve, the curves Auto project made stay its curves.
    Inside the caller's undo step. Returns {old Id: new Id}, or None when it cannot be done
    (no face, the face is gone, an edge without a curve of its own): then nothing changed."""
    import Sketcher

    from . import edge_faces, sketch_external

    obj = sketch.Document.getObject(ref.split(".", 1)[0])
    if obj is None:
        return None
    sub = sketch_external.plain_sub(obj, sketch_external._sub_of(ref, obj.Name))
    if not sub.startswith("Face"):
        return None
    shape = obj.Shape
    names = []
    for edge in shape.getElement(sub).Edges:
        number = edge_faces.edge_number(shape, edge)
        if number is not None:
            names.append("Edge%d" % number)
    geos = list(sketch.ExternalGeo)
    old, defining = {}, True  # geo id -> (Id, curve)
    for index, ident, r in _rows(sketch):
        if r != ref:
            continue
        facade = Sketcher.ExternalGeometryFacade(geos[index])
        if facade.testFlag("Missing"):
            return None
        old[-(index + 1)] = (ident, geos[index])
        defining = bool(facade.testFlag("Defining"))
    if not names or not old:
        return None
    before = len(sketch.ExternalGeo)
    for name in dict.fromkeys(names):
        sketch.addExternal(obj.Name, name, defining, False)
    sketch.recompute()
    made = list(sketch.ExternalGeo)[before:]
    new = {-(before + k + 1): geo for k, geo in enumerate(made)}
    remap = _twins({g: curve for g, (_i, curve) in old.items()}, new)
    if len(remap) != len(old) or len(new) != len(old):
        # an edge whose curve is not its own: the new links go again, nothing changed
        while len(sketch.ExternalGeo) > before:
            sketch.delExternal(-len(sketch.ExternalGeo))
        return None
    moved = []
    for constraint in sketch.Constraints:
        for attr, pos in (("First", "FirstPos"), ("Second", "SecondPos"), ("Third", "ThirdPos")):
            value = getattr(constraint, attr)
            if value in remap:
                geo_id, swap = remap[value]
                setattr(constraint, attr, geo_id)
                at = int(getattr(constraint, pos))
                if swap and at in (1, 2):
                    setattr(constraint, pos, 3 - at)
        moved.append(constraint)
    sketch.Constraints = moved
    ids = {old[g][0]: Sketcher.ExternalGeometryFacade(new[n]).Id for g, (n, _s) in remap.items()}
    # every curve of the old link goes with one delete (they all come before the new ones)
    sketch.delExternal(max(old))
    if PROPERTY in sketch.PropertiesList:
        try:
            setattr(sketch, PROPERTY, [ids.get(i, i) for i in getattr(sketch, PROPERTY)])
        except Exception as exc:
            log("sketch: Auto project ids not kept: %s" % exc)
    log("sketch: %s.%s's projected edges linked one by one (%d)" % (obj.Label, sub, len(ids)))
    return ids


def _twins(old, new):
    """{old geo id: (new geo id, ends swapped)}: each old curve paired with the new curve
    that lies exactly on it (the same edge projected again), each new curve used once."""
    remap, used = {}, set()
    for old_id, curve in old.items():
        best = None
        for new_id, other in new.items():
            if new_id in used or type(other) is not type(curve):
                continue
            score, swap = _likeness(curve, other)
            if score is None or score > 1e-5:
                continue
            if best is None or score < best[0]:
                best = (score, new_id, swap)
        if best is not None:
            remap[old_id] = (best[1], best[2])
            used.add(best[1])
    return remap


def _forget_gone(sketch):
    """The Auto project ids of deleted curves leave the list (all of them deleted: the list
    stays, so the sketch knows the person deleted them: auto_curves_left)."""
    if PROPERTY not in sketch.PropertiesList:
        return
    try:
        present = {ident for _i, ident, _r in _rows(sketch)}
        ids = list(getattr(sketch, PROPERTY))
        kept = [i for i in ids if i in present]
        if kept and kept != ids:
            setattr(sketch, PROPERTY, kept)
    except Exception as exc:
        log("sketch: Auto project ids not kept: %s" % exc)


def _step_before(body, sketch):
    """The newest solid step before `sketch` in its body: the design at the sketch's place."""
    group = list(body.Group)
    if sketch not in group:
        return None
    for obj in reversed(group[: group.index(sketch)]):
        if "BaseFeature" in obj.PropertiesList:
            try:
                if not obj.Shape.isNull():
                    return obj
            except Exception:
                continue
    return None


def face_now(sketch, body=None, step=None):
    """(step, "FaceN"): the face the sketch's Auto-projected curves should show: where the
    point Create Sketch kept lies, as the design is at the sketch's place in the timeline,
    on the earliest step that has it with this outline (hole.earliest_face). None when it
    cannot tell (the face is gone there): the curves are then left as they are."""
    from . import hole, sketch_external

    body = body or _followable(sketch)
    if body is None:
        return None
    step = step or _step_before(body, sketch)
    if step is None:
        return None
    point = sketch.Placement.multVec(App.Vector(getattr(sketch, ANCHOR)))
    attached, subs = sketch.AttachmentSupport[0]
    try:
        sub = sketch_external.plain_sub(attached, list(subs)[0])
        normal = hole.face_normal_at(attached.Shape.getElement(sub), point)
    except Exception:
        return None
    name = hole.base_face_at(step, point, normal_hint=normal, loose=0.0)
    if name is None:
        return None
    face = step.Shape.getElement(name)
    if face.Surface.TypeId != "Part::GeomPlane":
        return None
    if hole.face_normal_at(face, point).dot(normal) < 1.0 - 1e-9:
        return None
    return hole.earliest_face(step, name, point, same_outline=True)


_CHECKED = {}  # (document, sketch) -> what follow() last found in order (_state)


def forget_curves(sketch):
    """The sketch has no curves from Auto project any more (its plane was changed:
    sketch_plane.redefine), and none a person deleted one by one."""
    for prop in (PROPERTY, GONE):
        if prop in sketch.PropertiesList:
            setattr(sketch, prop, [])


def forget(doc_name):
    """A design closed: what was noted of its sketches goes (with the shapes held)."""
    for key in [k for k in _CHECKED if k[0] == doc_name]:
        _CHECKED.pop(key, None)


def _state(sketch, step):
    try:
        from . import shape_id

        links = [
            (o.Name, tuple([subs] if isinstance(subs, str) else subs))
            for o, subs in sketch.ExternalGeometry or []
        ]
        place = sketch.Placement
        return (
            step.Name,
            shape_id.of(step.Shape),
            tuple(links),
            tuple(place.Base),
            tuple(place.Rotation.Q),
        )
    except Exception:
        return None


def follow(sketch):
    """Auto project's curves show the face as it is at the sketch's place in the timeline,
    as Fusion's projected edges do: when the step they come from is suppressed or deleted,
    or (while nothing is built on the sketch) a step before it reshaped the face, the face
    found at the kept point (face_now) is projected again in their place, and the
    constraints on them move to the new curves that stand in their place. The sketch keeps
    hanging on the step it was made on. True when the curves changed. Never raises."""
    try:
        body = _followable(sketch)
        if body is None:
            return False
        step = _step_before(body, sketch)
        if step is None:
            return False
        memo = (sketch.Document.Name, sketch.Name)
        state = _state(sketch, step)
        if state is not None and _CHECKED.get(memo) == state:
            return False  # nothing changed since it was last found in order
        changed = _follow(sketch, body, step)
        _CHECKED[memo] = None if changed else state
        return changed
    except Exception as exc:
        log("sketch: Auto project's edges of %s not followed: %s" % (sketch.Label, exc))
        return False


def _follow(sketch, body, step):
    from . import hole, picks

    if _back_home(sketch, body):
        return True
    obj, sub = source(sketch)
    if obj is not None and sub is None and not _suppressed(obj):
        # (the step is there, FreeCAD lost the name of its face: the same face, with its holes)
        if picks.found_projected(sketch):
            return True
    want = face_now(sketch, body, step)
    if want is None:
        return False
    if not _one_link(sketch):
        return _follow_split(sketch, want)
    if obj is want[0] and sub == want[1]:
        return False
    if obj is not None and sub is not None and not _suppressed(obj):
        # Still linked: a face of another outline is projected again only while nothing is
        # built on the sketch. The new curves split its areas differently, and an Extrude
        # of one of them lost it (extrude_multibody_edit: a boss on a face an earlier cut
        # was made to reach).
        if _built_on(sketch):
            return False
        try:
            now = want[0].Shape.getElement(want[1])
            if hole.same_outer_boundary(obj.Shape.getElement(sub), now):
                return False
        except Exception:
            pass
    if not _reproject(sketch, want):
        return False
    if obj is not None and _suppressed(obj) and not getattr(sketch, HOME, ""):
        if HOME not in sketch.PropertiesList:
            sketch.addProperty("App::PropertyString", HOME, "Fission180", "Projected from", 28)
        setattr(sketch, HOME, obj.Name)
    return True


HOME = "Fission180AutoProjectedOn"  # the step, switched off now, whose face the sketch projected


def _back_home(sketch, body):
    """The step whose face the sketch projected is switched on again: that face is projected again,
    as before the step was switched off. True when it was."""
    from . import hole

    name = getattr(sketch, HOME, "")
    if not name:
        return False
    home = sketch.Document.getObject(name)
    group = list(body.Group)
    if home is not None and _suppressed(home):
        return False
    setattr(sketch, HOME, "")
    if home not in group or group.index(home) > group.index(sketch) or home.Shape.isNull():
        return False
    if not _one_link(sketch):
        return False
    point = sketch.Placement.multVec(App.Vector(getattr(sketch, ANCHOR)))
    up = sketch.Placement.Rotation.multVec(App.Vector(0, 0, 1))
    face = hole.base_face_at(home, point, normal_hint=up, loose=0.0)
    if face is None or source(sketch) == (home, face):
        return False
    return _reproject(sketch, (home, face))


def _built_on(sketch):
    """True when another object uses the sketch (an Extrude of it, a sketch projecting it)."""
    try:
        body = sketch.getParentGeoFeatureGroup()
        return any(o is not body for o in sketch.InList)
    except Exception:
        return True


def _suppressed(obj):
    return bool(getattr(obj, "Suppressed", False))


def follow_all(doc):
    """follow() every sketch of `doc` that keeps Create Sketch's point; returns the sketches
    whose curves changed (timeline_ops.settle runs it after every recompute)."""
    changed = []
    for obj in list(doc.Objects):
        try:
            if not obj.TypeId.startswith("Sketcher::SketchObject"):
                continue
            if ANCHOR in obj.PropertiesList and follow(obj):
                changed.append(obj)
        except Exception:
            continue
    if changed:
        log(
            "sketch: the projected face of %s follows the design"
            % ", ".join(o.Label for o in changed)
        )
    return changed


def soft_links(doc):
    """{(sketch name, step name)}: a sketch's only link to a step being the face Auto project
    took from it, where the sketch hangs on another step and follows the design (follow):
    suppressing that step leaves the sketch on, with the face as it is without the step (as
    in Fusion, where a sketch stays when its projected edges change; fixsketch_fillet E)."""
    found = set()
    for sketch in list(doc.Objects):
        try:
            if not sketch.TypeId.startswith("Sketcher::SketchObject"):
                continue
            if ANCHOR not in sketch.PropertiesList or _followable(sketch) is None:
                continue
            obj, sub = source(sketch)
            if obj is None or sub is None or obj is sketch.AttachmentSupport[0][0]:
                continue
            links = [
                s
                for linked, subs in sketch.ExternalGeometry or []
                if linked is obj
                for s in ([subs] if isinstance(subs, str) else list(subs))
            ]
            if len(links) == 1:
                found.add((sketch.Name, obj.Name))
        except Exception:
            continue
    return found


def _reproject(sketch, target):
    """Project `target` (step, "FaceN") in place of the curves Auto project made. Each
    constraint on an old curve moves to the new curve that stands in its place (the same
    side of the face: on the same line or parallel to it, the same circle; a line the
    other way round swaps its ends), so what was drawn on the face's corners follows them;
    a constraint on a curve with no such new curve goes, and the sketch says so (LOST_SIZES).
    True when done."""
    ids = auto_ids(sketch)
    old = [-(index + 1) for index, ident, _ref in _rows(sketch) if ident in ids]
    done = put_in_place(sketch, old, target[0], target[1], True, False, recompute=True)
    if done is None:
        return False
    made, moved, dropped = done
    sketch.recompute()
    log(
        "sketch: %s projects %s.%s again (%d curve(s), %d constraint(s) moved, %d dropped)"
        % (sketch.Label, target[0].Label, target[1], made, moved, dropped)
    )
    return True


def put_in_place(sketch, old, obj, name, defining, crossing, recompute=False):
    """Project the element `name` of `obj` in place of the projected curves `old` (their numbers,
    -3 the first): what was sized from or tied to each old curve goes to the new one that stands
    where it stood. (curves made, moved, constraints that had no such curve), or None when nothing
    was projected."""
    import Sketcher

    from . import projected_curves, sketch_sides

    sides = sketch_sides.noted(sketch) or sketch_sides.sides_of(sketch)
    geos = list(sketch.ExternalGeo)
    links = {}  # reference -> its numbers
    for number in old:
        facade = Sketcher.ExternalGeometryFacade(geos[-number - 1])
        links.setdefault(facade.Ref, []).append(number)
    idents = {n: Sketcher.ExternalGeometryFacade(geos[-n - 1]).Id for n in old}
    before = len(geos)
    sketch.addExternal(obj.Name, name, bool(defining), bool(crossing))
    if recompute:
        sketch.recompute()
    made = list(sketch.ExternalGeo)[before:]
    if not made:
        return None
    new = {-(before + k + 1): geo for k, geo in enumerate(made)}
    if len(old) == 1 and len(new) == 1:
        remap = {old[0]: (next(iter(new)), _other_way(geos[-old[0] - 1], made[0]))}
    else:
        remap = _pairs({n: geos[-n - 1] for n in old}, new)
    kept, dropped, gone = [], 0, set()
    for i, constraint in enumerate(sketch.Constraints):
        refs = [getattr(constraint, a) for a in ("First", "Second", "Third")]
        if any(r in idents and r not in remap for r in refs):
            dropped += constraint.Type != "InternalAlignment"
            gone.add(i)
            continue
        for attr, pos in (("First", "FirstPos"), ("Second", "SecondPos"), ("Third", "ThirdPos")):
            value = getattr(constraint, attr)
            if value in remap:
                geo_id, swap = remap[value]
                setattr(constraint, attr, geo_id)
                at = getattr(constraint, pos)
                if swap and at in (1, 2):
                    setattr(constraint, pos, 3 - at)
        kept.append(constraint)
    projected_curves.went(sketch, sketch.Constraints, gone, sides=sides)
    if gone:
        left = [sides.get(i) for i in range(len(kept) + len(gone)) if i not in gone]
        sketch_sides.renumbered(sketch, {i: side for i, side in enumerate(left) if side})
    sketch.Constraints = kept
    new_ids = [Sketcher.ExternalGeometryFacade(g).Id for g in made]
    ids = auto_ids(sketch)
    # FreeCAD deletes every curve of a link with one of them: once per old link, from the
    # link whose first curve comes last (a delete renumbers only the curves after it)
    for geo_id in sorted(max(group) for group in links.values()):
        sketch.delExternal(geo_id)
    if ids & set(idents.values()):
        rest = [i for i in getattr(sketch, PROPERTY) if i not in idents.values()]
        setattr(sketch, PROPERTY, rest + new_ids)
    if dropped:
        _say_dropped(sketch, dropped)
    return len(made), len(remap), dropped


LOST_SIZES = "Fission180LostSizes"  # "how many went, how many constraints were left"


def _say_dropped(sketch, count):
    if LOST_SIZES not in sketch.PropertiesList:
        sketch.addProperty("App::PropertyString", LOST_SIZES, "Fission180", "Its lost sizes", 28)
    setattr(sketch, LOST_SIZES, "%d %d" % (count + _lost_sizes(sketch), len(sketch.Constraints)))


def _lost_sizes(sketch):
    text = getattr(sketch, LOST_SIZES, "")
    return int(text.split()[0]) if text else 0


def sizes_gone(sketch):
    """The words for a sketch whose sizes or ties to an edge of the part went with that edge, until
    something is constrained in it again, or ""."""
    text = getattr(sketch, LOST_SIZES, "")
    if not text or len(sketch.Constraints) != int(text.split()[1]):
        return ""
    many = _lost_sizes(sketch)
    return trn(
        "A size or tie went with an edge of the part that is gone: what was placed by it stays where it was. "
        "Edit the sketch and give the size again.",
        "{n} sizes or ties went with an edge of the part that is gone: what was placed by them stays where it "
        "was. Edit the sketch and give the size again.",
        many,
    )


def _other_way(a, b):
    """Two lines that run against each other (their ends change places)."""
    try:
        return (a.EndPoint - a.StartPoint).dot(b.EndPoint - b.StartPoint) < 0
    except Exception:
        return False


def _pairs(old, new):
    """{old geo id: (new geo id, swap ends)}: each old curve paired with the new curve of
    its kind nearest to it (_likeness), the closest pairs first, each new curve used once,
    none further away than half the new outline's size."""
    import Part

    try:
        cap = 0.5 * Part.Compound([g.toShape() for g in new.values()]).BoundBox.DiagonalLength
    except Exception:
        cap = float("inf")
    candidates = []
    for old_id, curve in old.items():
        for new_id, other in new.items():
            if type(other) is not type(curve):
                continue
            score, swap = _likeness(curve, other)
            if score is not None and score <= cap:
                candidates.append((score, old_id, new_id, swap))
    candidates.sort(key=lambda c: c[0])
    remap, used = {}, set()
    for _score, old_id, new_id, swap in candidates:
        if old_id not in remap and new_id not in used:
            remap[old_id] = (new_id, swap)
            used.add(new_id)
    return remap


def _likeness(a, b):
    """(how far apart, swapped) for two curves of one kind: lines must be parallel (how far
    apart: the gap between their lines and between their middles), circles and arcs are
    compared by centre and radius; (None, False) for two lines that cross."""
    import Part

    if isinstance(a, Part.LineSegment):
        da, db = a.EndPoint - a.StartPoint, b.EndPoint - b.StartPoint
        if da.Length < 1e-9 or db.Length < 1e-9:
            return None, False
        da.normalize()
        db.normalize()
        if da.cross(db).Length > 1e-6:
            return None, False
        gap = (b.StartPoint - a.StartPoint).cross(da).Length
        middle = (a.StartPoint + a.EndPoint - b.StartPoint - b.EndPoint) * 0.5
        return gap + middle.Length, da.dot(db) < 0
    if isinstance(a, (Part.Circle, Part.ArcOfCircle)):
        score = (a.Center - b.Center).Length + abs(a.Radius - b.Radius)
        if isinstance(a, Part.ArcOfCircle):
            score += (_middle(a) - _middle(b)).Length
        return score, False
    if isinstance(a, Part.Point):
        return (App.Vector(a.X, a.Y, a.Z) - App.Vector(b.X, b.Y, b.Z)).Length, False
    try:
        return (_middle(a) - _middle(b)).Length, False
    except Exception:
        return None, False


def _middle(curve):
    return curve.value((curve.FirstParameter + curve.LastParameter) / 2.0)
