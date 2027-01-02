# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Include 3D Geometry, the document side (no Qt): edges, corners and faces of the
design brought into a sketch at their place in space, as reference curves that follow them.

Fusion (SKETCH > CREATE > Project / Include > Include 3D Geometry): the picked edges and
vertices (a face: its edges) come into the active sketch where they are in space, not
flattened onto the sketch plane as Project does. They are linked (purple: they follow the
model when it changes) and make no profile. It needs no 3D Sketch box: that box is for the
line and spline tools, which then snap to the included points and edges, so a 3D line can
join a point of one face to a point of another anywhere in space (Luca, 2026-12-17: "be able
to project a surface that's outside the original sketch plane ... connect two faces together
in a sketch").

FreeCAD's sketches are flat (Fission 180 brought every included edge in flattened, through
FreeCAD's Project tool, until 2026-12-17). Now:

- an element that lies in the sketch plane comes in as before, as the sketch's own reference
  curves (FreeCAD's external geometry, made by FreeCAD's tool): the sketch's tools snap to it
  and dimension from it;
- an element that leaves the plane is kept in a companion object of the sketch, "Included
  Curves" (sketch_companions.py, of the kind of Project to Surface's "Projected Curves":
  listed under the sketch, shown, hidden and deleted with it, part of its timeline step,
  hidden by Show Projected Geometries, saved with the file): a parametric feature that links
  the picked elements (Elements) and draws their edges where they are now, in the sketch's
  projected purple.

A 3D point of the sketch (sketch3d.py) placed on a point of an included edge (an end, the
middle, a centre) is tied to it (sketch3d_core.include_tie): it follows when the model
changes.

Second round (2026-12-17): origin and construction points and axes are included whole (an
axis as a line across the solid it is shown with); a sketch edited from the timeline takes an
element as it is at its place (sketch_external.at_sketch: Fusion rolls the timeline back);
one included curve can be deleted (remove_pieces) or turned into the sketch's own 3D curve
(break_links: Fusion's Break Link), the ties of 3D points following.
"""

import FreeCAD as App

from . import log, warn
from . import sketch3d_core as core
from .i18n import tr

KIND = "ProjectedCurves"  # (Fusion draws included geometry as projected: linked, purple)
LABEL = "Included Curves"  # no-tr
PURPLE = (0.75, 0.52, 0.99)  # the sketch's projected purple (sketch_project.py)
SAMPLES = 9  # points along an edge to tell whether it lies in the sketch plane
TITLE = tr("Include 3D Geometry")


def _tuple(v):
    return (float(v.x), float(v.y), float(v.z))


# -- the elements ----------------------------------------------------------------------------
POINT_TYPES = ("App::Point", "PartDesign::Point", "Part::DatumPoint")
AXIS_TYPES = ("App::Line", "PartDesign::Line", "Part::DatumLine")
PLANE_TYPES = ("App::Plane", "PartDesign::Plane", "Part::DatumPlane")
AXIS_DEFAULT = 50.0  # mm each way: an axis shown with nothing solid around it
AXIS_MARGIN = 0.1  # an axis reaches this share past the solid it is shown with (each end)


def is_point(obj):
    return getattr(obj, "TypeId", "") in POINT_TYPES


def is_axis(obj):
    return getattr(obj, "TypeId", "") in AXIS_TYPES


def is_work_geometry(obj):
    """An origin or construction point or axis (included whole: no sub-element)."""
    return is_point(obj) or is_axis(obj)


def element(obj, sub, size_by=None):
    """Element `sub` ("EdgeN", "VertexN", "FaceN") of `obj` in global coordinates (a copy),
    or None. An origin or construction point: its point (a vertex); an axis: a line through
    the solid it is shown with (_axis_edge; `size_by`: that solid's step, else its body's
    Tip)."""
    try:
        if is_point(obj):
            import Part

            from . import construct

            return Part.Vertex(construct.point_of((obj, "")))
        if is_axis(obj):
            return _axis_edge(obj, size_by)
        from . import hole_common

        return hole_common.global_shape(obj, sub)
    except Exception:
        return None


def _axis_edge(obj, size_by=None):
    """An axis as a line of a sensible length: FreeCAD draws a construction or origin axis
    across the solid of its body (its bounding box seen along the axis, a little past each
    end); the included line is that stretch (`size_by`: the step whose solid it is, the
    body as it is at the sketch: size_step). With no solid there: AXIS_DEFAULT each way
    from the axis's own point."""
    import Part

    from . import construct

    base, direction, _length = construct.line_of((obj, ""))
    low = high = None
    box = _shown_with(obj, size_by)
    if box is not None:
        ts = [
            (App.Vector(x, y, z) - base).dot(direction)
            for x in (box.XMin, box.XMax)
            for y in (box.YMin, box.YMax)
            for z in (box.ZMin, box.ZMax)
        ]
        low, high = min(ts), max(ts)
        span = high - low
        if span > 1e-6:
            low, high = low - AXIS_MARGIN * span, high + AXIS_MARGIN * span
        else:
            low = high = None
    if low is None:
        low, high = -AXIS_DEFAULT, AXIS_DEFAULT
    return Part.LineSegment(base + direction * low, base + direction * high).toShape()


def _shown_with(obj, size_by=None):
    """The global bounding box of the solid the axis is drawn with (step `size_by`, else its
    body's Tip; False: nothing solid there), or None."""
    if size_by is False:
        return None
    try:
        from . import construct

        body = construct.owner_body(obj)
        tip = getattr(body, "Tip", None) if body is not None else None
        if size_by is not None and body is not None:
            tip = size_by if size_by in body.Group else None
        if tip is None or tip.Shape.isNull() or not tip.Shape.Solids:
            return None
        shape = tip.Shape.copy()
        shape.transformShape(body.getGlobalPlacement().toMatrix())
        box = shape.BoundBox
        return box if box.isValid() else None
    except Exception:
        return None


# -- an included axis follows its body (2026-12-18) -------------------------------------------
SIZED_BY = "SizedBy"  # the solid steps the included axes are sized by (one per body)


def size_step(sketch, axis):
    """The step whose solid an included `axis` of `sketch` is drawn across: its body as it is
    at the sketch's place in the timeline (sketch_external.design_step: Fusion rolls the
    timeline back to a sketch edited from it); False when its body has nothing solid there
    yet (the axis gets its default length); None when it is in no body."""
    try:
        from . import construct, sketch_external

        body = construct.owner_body(axis)
        if body is None:
            return None
        found, step = sketch_external.design_step(sketch, body)
        if found is None:
            step = getattr(body, "Tip", None)
        if step is None or "BaseFeature" not in step.PropertiesList:
            return False
        return _before_failures(step)
    except Exception:
        return None


def _failed(obj):
    state = list(getattr(obj, "State", []) or [])
    return "Invalid" in state or "Error" in state


def _before_failures(step):
    """`step`, or the newest step before it (BaseFeature) that a recompute does not skip;
    False when there is none. FreeCAD skips everything that depends on a step in error (a
    Chamfer whose edge is gone): an Included Curves object linked to such a step (SizedBy)
    was never computed again, so an included point or axis no longer followed when moved,
    nor did the included edges (Fusion: a step in error adds nothing, and the body is as
    it was before it; timeline_ops._pass_through_failures)."""
    doc = step.Document
    skipped = set()
    for obj in doc.Objects:
        if _failed(obj):
            skipped.add(obj.Name)
            skipped.update(o.Name for o in obj.InListRecursive)
    seen = set()
    while step is not None and step.Name in skipped and step.Name not in seen:
        seen.add(step.Name)
        step = getattr(step, "BaseFeature", None)
    return step if step is not None and step.Name not in skipped else False


def _size_of(obj, axis):
    """The step an included axis of Included Curves `obj` is sized by: the one in SizedBy of
    its body (follow_sizes keeps it), else worked out now."""
    from . import construct, sketch_companions

    body = construct.owner_body(axis)
    if body is None:
        return None
    for step in getattr(obj, SIZED_BY, None) or []:
        if step is not None and step in body.Group:
            return step
    sketch = sketch_companions.owner(obj)
    return size_step(sketch, axis) if sketch is not None else None


def _wanted_sizes(obj):
    """[step] an Included Curves object's axes are sized by (none that would make a loop)."""
    from . import sketch_companions

    axes = [linked for _k, linked, _sub in links(obj) if is_axis(linked)]
    sketch = sketch_companions.owner(obj) if axes else None
    if sketch is None:
        return []
    try:
        users = {o.Name for o in obj.InListRecursive}
    except Exception:
        users = set()
    out = []
    for linked in axes:
        step = size_step(sketch, linked)
        if not step or step is obj or step.Name in users or step in out:
            continue
        out.append(step)
    return out


def follow_sizes(doc):
    """Included axes follow the solid they are drawn across: each Included Curves object links
    (SizedBy, hidden) the step of each body its axes are sized by, so a change of that step
    recomputes them; when the step itself changes (the timeline moved, the axis deleted) the
    link follows. True when a link changed (recompute then). Never raises."""
    changed = False
    try:
        from . import change_log

        for obj in change_log.typed(doc):
            if not is_included(obj):
                continue
            if _set_sizes(obj):
                obj.touch()
                changed = True
    except Exception as exc:
        warn("Include 3D Geometry: included axes: %s" % exc)
    return changed


def _set_sizes(obj):
    """SizedBy as the axes of `obj` want it now. True when it changed."""
    wanted = _wanted_sizes(obj)
    now = list(getattr(obj, SIZED_BY, None) or [])
    if [o.Name for o in now if o is not None] == [o.Name for o in wanted]:
        return False
    _setup_sizes(obj)
    setattr(obj, SIZED_BY, wanted)
    return True


def _setup_sizes(obj):
    if SIZED_BY not in obj.PropertiesList:
        obj.addProperty(
            "App::PropertyLinkListGlobal",
            SIZED_BY,
            "Include 3D Geometry",
            "The solid each included axis is drawn across (its body at the sketch)",
        )
        obj.setEditorMode(SIZED_BY, 2)


def pieces(shape):
    """What an element brings into the sketch: an edge itself, a face its edges (its outline:
    not a seam, where a round face meets itself, nor a degenerated edge at a pole), a corner
    its vertex."""
    from . import edge_kind

    kind = shape.ShapeType
    if kind == "Vertex":
        return [shape]
    if kind == "Edge":
        return [] if edge_kind.is_degenerate(shape) else [shape]
    edges = [e for e in shape.Edges if not edge_kind.is_degenerate(e)]
    if kind == "Face":
        try:
            ordered = [e for w in shape.Wires for e in w.OrderedEdges]
            edges = [e for e in edges if sum(1 for o in ordered if o.isSame(e)) < 2]
        except Exception:
            pass
    return edges or list(shape.Vertexes)


def _sample(piece):
    from . import edge_kind

    if piece.ShapeType == "Vertex":
        return [_tuple(piece.Point)]
    return edge_kind.points(piece, SAMPLES) + [_tuple(v.Point) for v in piece.Vertexes]


def leaves_plane(sketch, obj, sub):
    """True when element `sub` of `obj` leaves the sketch's plane (Include 3D Geometry keeps
    it at its place in space), False when it lies in it (it comes in as the sketch's own
    reference curves, as Project's), None when it cannot be read."""
    shape = element(obj, sub, size_step(sketch, obj) if is_axis(obj) else None)
    if shape is None:
        return None
    try:
        inverse = sketch.getGlobalPlacement().inverse()
        points = []
        for piece in pieces(shape):
            points += [_tuple(inverse.multVec(App.Vector(*p))) for p in _sample(piece)]
    except Exception:
        return None
    return core.leaves_plane(points)


# -- the feature -----------------------------------------------------------------------------
PIECES = "Pieces"  # how many edges (or corners) each picked element gave, in the shape's order


class IncludedCurves:
    """FeaturePython proxy: the picked elements (Elements) at their place in space. Saved
    documents store "fission180.sketch_include3d.IncludedCurves": keep the name and the
    property names stable.

    FreeCAD 1.1.4 loses the name of some elements when the part changes, for its own
    projections too (parity/sketch.md: an upright edge or a top corner of a pad made taller
    becomes "?Edge5"). Fusion follows them. Here where each picked element is gets remembered
    after every good compute (curves.remember), and an element FreeCAD lost is found again by
    refind.py's rule (the same kind, facing the same way, and only when there is no doubt
    which one it is: curves.refind); otherwise its curves stay where they were (as FreeCAD
    keeps a lost projection) and the Report view says so. (Until 2026-12-18 the element at
    the lost name's number was taken when it was of the same kind: after an edit that
    renumbered them, another edge of the same kind.)"""

    def __init__(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def setup(self, obj):
        props = obj.PropertiesList
        if "Elements" not in props:
            obj.addProperty(
                "App::PropertyLinkSubListGlobal",
                "Elements",
                "Include 3D Geometry",
                "Edges, corners and faces of the design kept in the sketch at their place "
                "in space (a face: its edges)",
            )
        if PIECES not in props:
            obj.addProperty(
                "App::PropertyIntegerList",
                PIECES,
                "Include 3D Geometry",
                "How many edges or corners each element gave (in the order of the shape)",
            )
            obj.setEditorMode(PIECES, 2)
        obj.setEditorMode("Placement", 2)

    def onDocumentRestored(self, obj):
        self.setup(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def execute(self, obj):
        import Part

        from . import curves

        if any(sub.startswith("?") for _k, _o, sub in links(obj)):
            curves.refind(obj, ("Elements",))  # found again where it was (refind.py)
        shapes, counts, lost = [], [], []
        to_local = _to_container(obj)
        before = parts(obj) or {}
        for k, linked, sub in links(obj):
            found = _pieces_of(linked, sub, to_local, obj)
            if found is None:
                found = list(before.get(k, []))
                lost.append("%s.%s" % (getattr(linked, "Label", "?"), sub.lstrip("?")))
            shapes += found
            counts.append(len(found))
        if lost:
            warn(
                "Include 3D Geometry: %s not found on the changed part: kept where it was "
                "in %s (include it again to link it again)" % (", ".join(lost[:5]), obj.Label)
            )
        if list(getattr(obj, PIECES, []) or []) != counts:
            setattr(obj, PIECES, counts)
        obj.Shape = Part.makeCompound(shapes) if shapes else Part.Shape()
        if not lost:
            curves.remember(obj, ("Elements",))  # where each one is, for the next edit


def _pieces_of(linked, sub, to_local, owner=None):
    """The pieces of element `sub` of `linked` in the coordinates of the companion's
    component, or None when FreeCAD has no such element. `owner`: the Included Curves object
    (an axis is drawn across its body as it is at the sketch: _size_of)."""
    if linked is None or sub.startswith("?") or (not sub and not is_work_geometry(linked)):
        return None
    size_by = _size_of(owner, linked) if owner is not None and is_axis(linked) else None
    if owner is not None:
        from . import sketch_places  # (a part moved since: where it stood when it was picked)

        shape = sketch_places.element(owner, linked, sub, size_by)
    else:
        shape = element(linked, sub, size_by)
    if shape is None:
        return None
    if to_local is not None:
        shape.transformShape(to_local)
    return pieces(shape)


def parts(obj):
    """{link number: [pieces]} of the shape as last built (coordinates of the companion's
    component), or None when the shape and its counts do not agree (an older shape)."""
    try:
        counts = list(getattr(obj, PIECES, []) or [])
        shape = obj.Shape
        subs = list(shape.SubShapes) if not shape.isNull() else []
    except Exception:
        return None
    if not counts or sum(counts) != len(subs) or any(n < 0 for n in counts):
        return None
    out, at = {}, 0
    for k, n in enumerate(counts):
        out[k] = subs[at : at + n]
        at += n
    return out


class ViewIncludedCurves:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object
        _over_edges(vobj)

    def getIcon(self):
        from . import ui_icon_path

        return ui_icon_path("sk_project")

    def dumps(self):
        return None

    def loads(self, state):
        return None


OVER_EDGES = "Fission180IncludedOverEdges"
# the part of the depth buffer the included curves are drawn in: a hair nearer than the part
# (1e-5 of the view's depth: 0.003 mm in a 300 mm scene, 0.1 mm in a 10 m one)
OVER_EDGES_RANGE = (0.0, 1.0 - 1e-5)


def _over_edges(vobj):
    """An included curve lies exactly on an edge of the part, and the part's black edge, at the
    very same depth, hid the purple curve (only its corner dots showed). Drawn a hair nearer
    (OVER_EDGES_RANGE, and GL_LEQUAL), it shows over the edge it came from, as Fusion draws
    included geometry; faces in front of it still hide it. The depth test and writing are
    left as they are (VR sets them for the whole design)."""
    try:
        from pivy import coin

        root = vobj.RootNode
        for i in range(root.getNumChildren()):
            if root.getChild(i).getName().getString() == OVER_EDGES:
                return
        band = coin.SoDepthBuffer()
        band.setName(OVER_EDGES)
        for name in ("test", "write"):
            band.getField(name).setIgnored(True)  # (getField: pivy's band.write is SoNode.write)
        band.getField("function").setValue(coin.SoDepthBuffer.LEQUAL)
        band.getField("range").setValue(*OVER_EDGES_RANGE)
        root.insertChild(band, 0)
    except Exception as exc:
        warn("Include 3D Geometry: %s" % exc)


def _to_container(obj):
    """The matrix from global coordinates to those of the component `obj` sits in (None at
    the root): its shape is drawn in that component."""
    try:
        from . import components

        holder = components.container_of(obj)
        if holder is None:
            return None
        place = holder.getGlobalPlacement()
        return None if place.isIdentity() else place.inverse().toMatrix()
    except Exception:
        return None


def links(obj):
    """[(link number, object, sub-element)] of the picked elements, in the order picked."""
    out = []
    try:
        for linked, subs in obj.Elements or []:
            for sub in [subs] if isinstance(subs, str) else list(subs):
                out.append((len(out), linked, sub))
    except Exception:
        pass
    return out


def is_included(obj):
    from . import sketch_companions

    return isinstance(getattr(obj, "Proxy", None), IncludedCurves) and bool(
        sketch_companions.is_companion(obj)
    )


def curves_of(sketch):
    """The sketch's Included Curves object, or None."""
    from . import sketch_companions

    for obj in sketch_companions.companions(sketch, KIND):
        if is_included(obj):
            return obj
    return None


def ensure(sketch):
    """The sketch's Included Curves object, made when there is none (no transaction here)."""
    from . import components, sketch_companions

    obj = curves_of(sketch)
    if obj is not None:
        return obj
    doc = sketch.Document
    obj = doc.addObject("Part::FeaturePython", "IncludedCurves")
    IncludedCurves(obj)
    sketch_companions.adopt(obj, sketch, KIND)
    obj.Label = LABEL
    if App.GuiUp:
        try:
            ViewIncludedCurves(obj.ViewObject)
            obj.ViewObject.LineColor = PURPLE
            obj.ViewObject.PointColor = PURPLE
            obj.ViewObject.LineWidth = 2.0
            obj.ViewObject.PointSize = 5.0
        except Exception as exc:
            warn("Include 3D Geometry: %s" % exc)
    try:
        holder = components.container_of(sketch)
        if holder is not None:
            holder.addObject(obj)
    except Exception as exc:
        warn("Include 3D Geometry: %s" % exc)
    return obj


def _same_place(old, new, tol=1e-6):
    """True when two lists of pieces lie in the same places (the same ends, in order)."""
    if not old or len(old) != len(new):
        return False
    for a, b in zip(old, new):
        pa = [v.Point for v in a.Vertexes]
        pb = [v.Point for v in b.Vertexes]
        if len(pa) != len(pb) or any((p - q).Length > tol for p, q in zip(pa, pb)):
            return False
    return True


def _has(obj, linked, sub):
    return any(o is linked and s == sub for _k, o, s in links(obj))


def include(sketch, obj, sub):
    """Bring element `sub` ("EdgeN", "VertexN", "FaceN") of `obj` into `sketch` at its place
    in space (the sketch's Included Curves, made on first use). Returns the number of edges
    (or corners) it brought: 0 when it is in already. Raises ValueError with a sentence for
    the person. No undo step of its own."""
    from . import sketch_companions, sketch_external, sketch_places

    if obj is None or obj is sketch or sketch_companions.owner(obj) is sketch:
        raise ValueError(tr("that is in this sketch already."))
    if getattr(obj, "TypeId", "") in PLANE_TYPES:
        raise ValueError(tr("it takes edges, corners, faces, points and axes, not planes."))
    if is_work_geometry(obj):
        sub = ""  # (a point or an axis is linked whole)
        if sketch_external.later(sketch, obj):
            raise sketch_external.NotYet(
                tr("{feature} is made after this sketch in the timeline, so it does not exist yet "
                "where the sketch is.", feature=obj.Label)
            )
    else:
        kind = "".join(c for c in (sub or "") if c.isalpha())
        if kind not in ("Face", "Edge", "Vertex"):
            raise ValueError(tr("it takes edges, corners, faces, points and axes."))
        # Fusion rolls the timeline back to a sketch edited from it: the element as it is
        # at the sketch's place (sketch_external.NotYet, a ValueError, when it is not there)
        obj, sub = sketch_external.at_sketch(sketch, obj, sub)
    shape = element(obj, sub, size_step(sketch, obj) if is_axis(obj) else None)
    if shape is None:
        if not sub:
            raise ValueError(tr("{body} has no shape any more.", body=obj.Label))
        raise ValueError(tr("{body} has no {element} any more.", body=obj.Label, element=sub))
    brought = pieces(shape)
    if not brought:
        raise ValueError(tr("{element} of {body} has no edge to bring in.", element=sub, body=obj.Label))
    found = curves_of(sketch)
    if found is not None and _has(found, obj, sub):
        if not sketch_places.picked(found, obj, sub):
            return 0
        found.touch()
        found.recompute()  # (its part was moved since: taken where it is seen now)
        return len(brought)
    found = ensure(sketch)
    before = list(found.Elements)
    flat = links(found)
    built = parts(found) or {}
    local = _pieces_of(obj, sub, _to_container(found), found) or []
    again = [
        k
        for k, o, s in flat
        if o is obj
        and s.startswith("?")
        and s.lstrip("?") == sub
        and _same_place(built.get(k, []), local)
    ]
    if again:
        # an element whose name FreeCAD lost (not found again for sure), picked again: it
        # is linked again in its place (its number in the list stays: the 3D points tied
        # to it stay tied), not brought in twice
        found.Elements = [(o, sub if k == again[0] else s) for k, o, s in flat]
    else:
        found.Elements = before + [(obj, sub)]
    if is_axis(obj):
        _set_sizes(found)  # (the axis follows its body's solid at the sketch)
    found.recompute()
    if found.Shape.isNull() or "Invalid" in found.State:
        found.Elements = before  # (the caller's undo step goes too)
        found.recompute()
        raise ValueError(tr("{element} of {body} could not be brought in.", element=sub, body=obj.Label))
    log(
        "Include 3D Geometry: %s.%s in %s at its place in space (%d %s)"
        % (
            obj.Label,
            sub or "(whole)",
            sketch.Label,
            len(brought),
            "corner" if brought[0].ShapeType == "Vertex" else "edge(s)",
        )
    )
    return len(brought)


# -- points to snap to, and ties ------------------------------------------------------------
def sketch_axes(sketch):
    """The sketch's X, Y and Z in global coordinates (a circle's quadrants follow them)."""
    rot = sketch.getGlobalPlacement().Rotation
    return tuple(_tuple(rot.multVec(App.Vector(*a))) for a in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))


def _on_piece(piece, p, tol):
    import Part

    try:
        return piece.distToShape(Part.Vertex(App.Vector(*p)))[0] <= tol
    except Exception:
        return False


def _spot_points(piece, axes=None):
    """[(spot, global point)] of one piece (sketch3d_core.edge_spots); axes: the sketch's
    (sketch_axes), for a circle's or an arc's quadrants (Fusion snaps to them)."""
    from . import edge_kind

    if piece.ShapeType == "Vertex":
        return [("s", _tuple(piece.Point))]
    t0, t1 = piece.FirstParameter, piece.LastParameter
    start, end = _tuple(piece.valueAt(t0)), _tuple(piece.valueAt(t1))
    middle = None
    try:
        middle = _tuple(piece.discretize(Number=3)[1])
    except Exception:
        pass
    centre = None
    quarters = []
    found = edge_kind.describe(piece).circle()
    if found is not None:
        centre = tuple(found[0])
        if axes is not None:
            tol = 1e-6 * max(1.0, found[2])
            quarters = [
                (spot, p)
                for spot, p in core.quadrants(centre, found[2], found[1], *axes)
                if _on_piece(piece, p, tol)
            ]
    return core.edge_spots(start, end, middle, centre, quadrants=quarters)


def _built_pieces(obj):
    """{link number: [pieces]} where the included curves are now, in global coordinates: the
    shape as built (a lost name found again, or kept where it was, as drawn), else (a shape
    whose counts do not agree) the elements read again."""
    found = parts(obj)
    holder = None
    try:
        from . import components

        holder = components.container_of(obj)
    except Exception:
        pass
    if found is None:
        out = {}
        for k, linked, sub in links(obj):
            size_by = _size_of(obj, linked) if is_axis(linked) else None
            shape = element(linked, sub, size_by) if linked is not None else None
            out[k] = pieces(shape) if shape is not None else []
        return out
    if holder is None:
        return found
    matrix = holder.getGlobalPlacement().toMatrix()
    out = {}
    for k, items in found.items():
        moved = []
        for piece in items:
            piece = piece.copy()
            piece.transformShape(matrix)
            moved.append(piece)
        out[k] = moved
    return out


def spots(sketch):
    """[(point in sketch coordinates, tie)] of the sketch's included edges and corners: where
    a 3D line or spline point snaps, and the tie that keeps it there."""
    obj = curves_of(sketch)
    if obj is None:
        return []
    out = []
    try:
        inverse = sketch.getGlobalPlacement().inverse()
        axes = sketch_axes(sketch)
        built = _built_pieces(obj)
    except Exception:
        return []
    for k, linked, _sub in links(obj):
        source = getattr(linked, "Name", "")
        for j, piece in enumerate(built.get(k, [])):
            try:
                found = _spot_points(piece, axes)
            except Exception:
                continue
            for spot, p in found:
                local = _tuple(inverse.multVec(App.Vector(*p)))
                out.append((local, core.include_tie(obj.Name, k, j, spot, source)))
    return out


def snap_edges(sketch):
    """The sketch's included edges where they are now, in sketch coordinates: a 3D line's
    point lands on one under the pointer (Fusion: anywhere along it, whatever plane the
    line draws on)."""
    obj = curves_of(sketch)
    if obj is None:
        return []
    try:
        matrix = sketch.getGlobalPlacement().inverse().toMatrix()
        built = _built_pieces(obj)
    except Exception:
        return []
    out = []
    for items in built.values():
        for piece in items:
            if piece.ShapeType != "Edge":
                continue
            try:
                piece = piece.copy()
                piece.transformShape(matrix)
                out.append(piece)
            except Exception:
                pass
    return out


def tie_point(sketch, tie):
    """The point (sketch coordinates) a tie to included geometry names, where the included
    curve is now, or None (the element is gone: the 3D point stays where it was)."""
    parsed = core.parse_include_tie(tie)
    if parsed is None:
        return None
    name, k, j, spot, source = parsed
    try:
        from . import sketch_companions

        obj = sketch.Document.getObject(name)
        if obj is None or not is_included(obj) or sketch_companions.owner(obj) is not sketch:
            return None
        found = links(obj)
        if k >= len(found):
            return None
        _k, linked, _sub = found[k]
        if linked is None or (source and linked.Name != source):
            return None
        items = _built_pieces(obj).get(k, [])
        if j >= len(items):
            return None
        for name_, p in _spot_points(items[j], sketch_axes(sketch)):
            if name_ == spot:
                place = sketch.getGlobalPlacement().inverse()
                return _tuple(place.multVec(App.Vector(*p)))
    except Exception:
        return None
    return None


def owner_of_tie(sketch, tie):
    """The Included Curves object a tie names (for the 3D curves' link to it), or None."""
    parsed = core.parse_include_tie(tie)
    if parsed is None:
        return None
    try:
        obj = sketch.Document.getObject(parsed[0])
    except Exception:
        return None
    return obj if obj is not None and is_included(obj) else None


# -- one included curve: deleted, or its link broken (2026-12-17) -----------------------------
def piece_of(obj, sub):
    """(link number, piece number) of element `sub` ("EdgeN", "VertexN") of the Included
    Curves' shape, or None (a corner where included edges meet is no piece of its own)."""
    found = parts(obj)
    if found is None:
        return None
    try:
        target = obj.Shape.getElement(sub)
    except Exception:
        return None
    for k in sorted(found):
        for j, piece in enumerate(found[k]):
            if piece.ShapeType == target.ShapeType and piece.isSame(target):
                return k, j
    return None


def name_of(obj, k, j):
    """The element name ("EdgeN" / "VertexN") of piece (k, j) in the Included Curves' shape,
    or None (what selection and the tests name it by)."""
    found = parts(obj)
    if found is None or k not in found or not 0 <= j < len(found[k]):
        return None
    piece = found[k][j]
    items = obj.Shape.Vertexes if piece.ShapeType == "Vertex" else obj.Shape.Edges
    kind = "Vertex" if piece.ShapeType == "Vertex" else "Edge"
    for i, item in enumerate(items, start=1):
        if item.isSame(piece):
            return "%s%d" % (kind, i)
    return None


def _piece_names(linked, sub):
    """The names in `linked`'s own shape of the pieces element `sub` gives (a face: its
    edges), in the order of pieces(); None when they cannot all be named."""
    try:
        element_ = linked.Shape.getElement(sub)
        edges = list(linked.Shape.Edges)
    except Exception:
        return None
    out = []
    for piece in pieces(element_):
        if piece.ShapeType != "Edge":
            return None
        found = [i for i, e in enumerate(edges, start=1) if e.isSame(piece)]
        if not found:
            return None
        out.append("Edge%d" % found[0])
    return out


def remove_pieces(sketch, obj, picks):
    """Take the included curves `picks` {(link number, piece number)} out of the sketch, the
    others staying linked as they are (a face loses one edge: its other edges stay, each
    linked on its own). A 3D point tied to a curve that goes keeps the place it has now and
    is free; the other ties follow the new numbers. The object goes when nothing is left.
    Returns how many curves (and corners) went. No undo step of its own."""
    from . import sketch3d

    import Part

    picks = set(picks)
    flat = links(obj)
    built = parts(obj) or {}
    new_links, whole, single, gone, spilled = [], {}, {}, 0, 0
    kept = []  # the pieces of each new link as they are drawn now (a lost element's too)
    for k, linked, sub in flat:
        items = built.get(k, [])
        drop = {j for kk, j in picks if kk == k and 0 <= j < len(items)}
        if not drop:
            whole[k] = len(new_links)
            new_links.append((linked, sub))
            kept.append(list(items))
            continue
        names = None
        if len(drop) < len(items) and not sub.startswith("?"):
            names = _piece_names(linked, sub)
            if names is not None and len(names) != len(items):
                names = None
        if names is None:
            gone += len(items)  # every curve of it (or FreeCAD lost its name: all go)
            spilled += len(items) - len(drop)
            continue
        for j, name in enumerate(names):
            if j in drop:
                gone += 1
                continue
            single[(k, j)] = len(new_links)
            new_links.append((linked, name))
            kept.append([items[j]])
    if not gone:
        return 0

    def change(tie):
        parsed = core.parse_include_tie(tie)
        if parsed is None or parsed[0] != obj.Name:
            return tie
        _name, k, j, spot, source = parsed
        if not new_links:
            return ""
        if k in whole:
            return core.include_tie(obj.Name, whole[k], j, spot, source)
        if (k, j) in single:
            return core.include_tie(obj.Name, single[(k, j)], 0, spot, source)
        return ""

    sketch3d.retie(sketch3d.curves_of(sketch), sketch, change)
    if not new_links:
        obj.Document.removeObject(obj.Name)
    else:
        # the shape as it is now, in the new order first: a lost element's curves are kept
        # by its new number (execute reads them from the shape and Pieces)
        shapes = [piece for items in kept for piece in items]
        setattr(obj, PIECES, [len(items) for items in kept])
        obj.Shape = Part.makeCompound(shapes) if shapes else Part.Shape()
        obj.Elements = new_links
        _set_sizes(obj)  # (an axis gone: its body no longer sizes anything here)
        obj.recompute()
    curves = sketch3d.curves_of(sketch)
    if curves is not None:
        curves.recompute()
    log(
        "Include 3D Geometry: %d included curve(s) taken out of %s%s"
        % (
            gone,
            sketch.Label,
            (" (%d more: FreeCAD lost their element's name)" % spilled) if spilled else "",
        )
    )
    return gone


def break_links(sketch, obj, picks):
    """Fusion's Break Link: the included curves `picks` {(link number, piece number)} become
    the sketch's own 3D curves where they are now (sketch3d: a line, an arc or a circle
    exactly, any other curve as a spline through points along it, a corner as a point) and
    no longer follow the model. 3D points tied to them keep their place (and meet the new
    curves there). Returns how many curves were made. No undo step of its own."""
    built = _built_pieces(obj)
    inverse = sketch.getGlobalPlacement().inverse()
    made = 0
    for k, j in sorted(picks):
        items = built.get(k, [])
        if not 0 <= j < len(items):
            continue
        if _as_3d_curve(sketch, items[j], inverse):
            made += 1
    if made:
        remove_pieces(sketch, obj, picks)
        log("Include 3D Geometry: Break Link: %d curve(s) of %s" % (made, sketch.Label))
    return made


# points along a curve that is no line, arc or circle (Break Link): enough that the chords
# stay within SPLINE_DEFLECTION of it (the spline through them is far closer), within bounds
SPLINE_DEFLECTION = 0.002  # mm
SPLINE_POINTS = (33, 400)


def _as_3d_curve(sketch, piece, inverse):
    """Piece (global coordinates) -> one 3D curve of the sketch (sketch coordinates)."""
    from . import edge_kind, sketch3d

    def local(p):
        return _tuple(inverse.multVec(App.Vector(p)))

    if piece.ShapeType == "Vertex":
        sketch3d.add_point(sketch, local(piece.Point))
        return True
    if edge_kind.is_degenerate(piece):
        return False
    t0, t1 = piece.FirstParameter, piece.LastParameter
    start, end = piece.valueAt(t0), piece.valueAt(t1)
    closed = (start - end).Length <= 1e-7
    kind = edge_kind.kind(piece)
    if kind == "line":
        sketch3d.add_line(sketch, local(start), local(end))
        return True
    if kind == "circle":
        if closed:
            a, b, c = (piece.valueAt(t0 + (t1 - t0) * f) for f in (0.0, 1.0 / 3.0, 2.0 / 3.0))
            sketch3d.add_arc(sketch, local(a), local(b), local(c), closed=True)
        else:
            mid = piece.valueAt((t0 + t1) / 2.0)
            sketch3d.add_arc(sketch, local(start), local(mid), local(end))
        return True
    low, high = SPLINE_POINTS
    try:
        count = len(piece.discretize(Deflection=SPLINE_DEFLECTION))
    except Exception:
        count = low
    points = [local(p) for p in piece.discretize(Number=max(low, min(high, count)))]
    if closed:
        sketch3d.add_closed_spline(sketch, points[:-1])
    else:
        sketch3d.add_spline(sketch, points)
    return True
