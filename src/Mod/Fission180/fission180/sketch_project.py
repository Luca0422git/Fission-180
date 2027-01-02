# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Project to Surface (no Qt): sketch curves, edges or points projected onto
faces of a body, as 3D curves.

Fusion keeps the projected curves in the active sketch (its sketches can hold 3D
curves). FreeCAD's sketches are flat, so Fission 180 keeps them in an object of their own,
"Projected Curves", that follows its faces and curves when they change (a parametric
feature: Fission 180's FeaturePython, recomputed with the design) and belongs to the sketch
(sketch_companions.py): listed under it in the browser, shown and hidden with it, part
of its timeline step, deleted with it.

Projection types (Fusion's): Closest Point puts every point of a curve on the nearest
point of the faces; Along Vector shoots the curves along a direction (the sketch's
normal unless another is given) and keeps the side of the faces they meet first.
"""

import FreeCAD as App

from . import log, warn
from .i18n import tr

TYPES = ("Closest Point", "Along Vector")  # no-tr (stored; the tool shows them translated)
SAMPLES = 64  # points per curve for Closest Point (the curve through them is a B-spline)


def _edges(obj, subs):
    """The edges (and points as vertices) of a linked object and its sub-elements (design
    coordinates)."""
    from . import sketch_include3d

    shape = obj.Shape
    if not subs:
        return list(shape.Edges) or list(shape.Vertexes)
    out = []
    for name in subs:
        try:
            out.append(sketch_include3d.element(obj, name).copy())
        except Exception as exc:
            warn("Project to Surface: %s.%s: %s" % (obj.Label, name, exc))
    return out


def _faces(links, owner=None):
    """The linked faces in design coordinates (for the curves `owner`: where their part
    stood when they were picked, sketch_places.py)."""
    from . import sketch_include3d, sketch_places

    faces = []
    for obj, subs in links:
        for name in subs or []:
            if owner is None:
                element = sketch_include3d.element(obj, name)
            else:
                element = sketch_places.element(owner, obj, name)
            if element is not None and element.ShapeType == "Face":
                faces.append(element)
    return faces


def project(faces, sources, kind, direction=None):
    """The projected shapes (edges and vertices) of `sources` (edges / vertices) on
    `faces` (Part faces). Raises ValueError with the reason when nothing lands."""
    return [p for items in project_each(faces, sources, kind, direction) for p in items]


def project_each(faces, sources, kind, direction=None):
    """[[projected shapes] per source] (a source None: none). Raises ValueError with the
    reason when nothing lands at all."""
    import Part

    if not faces:
        raise ValueError(tr("pick at least one face to project onto"))
    if not sources:
        raise ValueError(tr("pick the curves to project"))
    target = faces[0] if len(faces) == 1 else Part.makeCompound(faces)
    out = []
    for source in sources:
        landed = []
        if source is None:
            pass
        elif source.ShapeType == "Vertex":
            dist, pairs, _info = target.distToShape(source)
            if pairs:
                landed.append(Part.Vertex(pairs[0][0]))
        elif kind == TYPES[1]:
            landed += _along(target, source, direction)
        else:
            curve = _closest(target, source)
            if curve is not None:
                landed.append(curve)
        out.append(landed)
    if not any(out):
        raise ValueError(tr("the curves do not land on the faces"))
    return out


def sources(obj):
    """[(object, sub-element name, shape or None)] of a Projected Curves' Curves, one per
    curve or point (a link with no sub-element: each edge of the object, else each point)."""
    from . import sketch_places

    out = []
    for linked, subs in obj.Curves:
        if linked is None:
            continue
        names = [s for s in ([subs] if isinstance(subs, str) else list(subs or [])) if s]
        if not names:
            shape = linked.Shape
            if shape.Edges:
                names = ["Edge%d" % (i + 1) for i in range(len(shape.Edges))]
            else:
                names = ["Vertex%d" % (i + 1) for i in range(len(shape.Vertexes))]
        for name in names:
            element = sketch_places.element(obj, linked, name)
            if element is None:
                warn("Project to Surface: %s has no %s any more" % (linked.Label, name))
            out.append((linked, name, element))
    return out


def _closest(target, edge):
    """Closest Point: the curve through the nearest face point of each sample."""
    import Part

    first, last = edge.FirstParameter, edge.LastParameter
    closed = edge.isClosed()
    count = SAMPLES if not closed else SAMPLES + 1
    points = []
    for i in range(count):
        t = first + (last - first) * i / float(SAMPLES)
        p = edge.valueAt(t)
        _dist, pairs, _info = target.distToShape(Part.Vertex(p))
        if not pairs:
            continue
        q = pairs[0][0]
        if not points or (q - points[-1]).Length > 1e-7:
            points.append(q)
    if closed and len(points) > 2 and (points[0] - points[-1]).Length < 1e-6:
        points = points[:-1]
    if len(points) < 2:
        return None
    curve = Part.BSplineCurve()
    curve.interpolate(points, PeriodicFlag=closed and len(points) > 2)
    return curve.toShape()


def _along(target, edge, direction):
    """Along Vector: the edge shot along `direction`; only the hits on the side the
    curve meets first (a cylinder would also be hit on its far side)."""
    import Part

    d = App.Vector(direction if direction is not None else App.Vector(0, 0, -1))
    if d.Length < 1e-12:
        raise ValueError(tr("the projection direction has no length"))
    d.normalize()
    try:
        result = target.makeParallelProjection(edge, d)
    except Part.OCCError:
        # OCC answers "neither wire nor edge" when nothing lands
        return []
    hits = list(result.Edges)
    if not hits:
        return []
    origin = edge.valueAt(edge.FirstParameter)

    def depth(e):
        mid = e.valueAt((e.FirstParameter + e.LastParameter) / 2.0)
        return (mid - origin).dot(d)

    depths = [depth(e) for e in hits]
    near, far = min(depths), max(depths)
    if far - near > 1e-3:
        cut = (near + far) / 2.0
        hits = [e for e, z in zip(hits, depths) if z <= cut]
    return hits


# -- the feature ---------------------------------------------------------------------------
class ProjectedCurves:
    """FeaturePython proxy: the projected curves of Curves on Faces."""

    def __init__(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def setup(self, obj):
        props = obj.PropertiesList
        if "Faces" not in props:
            obj.addProperty(
                "App::PropertyLinkSubListGlobal",
                "Faces",
                "Project to Surface",
                "Faces to project onto",
            )
        if "Curves" not in props:
            obj.addProperty(
                "App::PropertyLinkSubListGlobal",
                "Curves",
                "Project to Surface",
                "Sketch curves, edges or points to project",
            )
        if "Type" not in props:
            obj.addProperty(
                "App::PropertyEnumeration", "Type", "Project to Surface", "Projection type"
            )
            obj.Type = list(TYPES)
        if "Direction" not in props:
            obj.addProperty(
                "App::PropertyVector",
                "Direction",
                "Project to Surface",
                "Direction for Along Vector (the sketch's normal pointing at the faces), as its "
                "body or component sees it",
            )
            obj.Direction = App.Vector(0, 0, -1)
        if "Along" not in props:
            obj.addProperty(
                "App::PropertyLinkSubGlobal",
                "Along",
                "Project to Surface",
                "Edge, sketch line, axis, face or plane that gives the direction (none: Direction)",
            )
        obj.setEditorMode("Placement", 2)
        from . import sketch_surface_curves

        sketch_surface_curves.setup(obj, "Project to Surface")  # no-tr

    def onDocumentRestored(self, obj):
        self.setup(obj)
        _upgrade(obj)

    def signature(self, obj):
        """The settings its curves were taken out with (sketch_surface_curves)."""
        from . import sketch_surface_curves

        along = obj.Along
        picked = ("%s.%s" % (along[0].Name, "".join(along[1])),) if along and along[0] else ()
        return sketch_surface_curves.signature_text(obj.Type, App.Vector(obj.Direction), *picked)

    def forget(self, obj, whole):
        """Sources `whole` (numbers) leave Curves: every curve of them was taken out.
        Returns {old number: new number} of the others."""
        found = sources(obj)
        remap, keep = {}, []
        for s, (linked, name, _shape) in enumerate(found):
            if s in whole:
                continue
            remap[s] = len(remap)
            if keep and keep[-1][0] is linked:
                keep[-1][1].append(name)
            else:
                keep.append((linked, [name]))
        obj.Curves = [(o, tuple(names)) for o, names in keep]
        return remap

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def execute(self, obj):
        import Part

        from . import curves, sketch_places, sketch_surface_curves

        curves.refind(obj, ("Faces", "Curves", "Along"))  # (what FreeCAD lost, found where it was)
        faces = _faces(obj.Faces, obj)
        if not faces:
            raise ValueError(
                tr("the faces these curves lie on are gone. Delete the curves and project again")
            )
        found = [shape for _o, _n, shape in sources(obj)]
        per_source = project_each(faces, found, obj.Type, direction_now(obj))
        # (curves deleted one by one stay out: sketch_surface_curves)
        shapes = sketch_surface_curves.assemble(obj, per_source, self.signature(obj))
        shapes = [sketch_places.for_home(obj, s) for s in shapes]
        obj.Shape = Part.makeCompound(shapes) if shapes else Part.Shape()
        curves.remember(obj, ("Faces", "Curves", "Along"))


class ViewProjectedCurves:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        from . import ui_icon_path

        return ui_icon_path("sk_project")

    def dumps(self):
        return None

    def loads(self, state):
        return None


def _upgrade(obj):
    """Projected Curves saved before they belonged to their sketch (sketch-2): the sketch
    whose curves they project becomes their owner."""
    from . import sketch_companions

    try:
        if sketch_companions.is_companion(obj):
            return
        for linked, _subs in obj.Curves:
            if linked is not None and linked.TypeId == "Sketcher::SketchObject":
                sketch_companions.adopt(obj, linked, "ProjectedCurves")
                return
    except Exception as exc:
        warn("Project to Surface: %s" % exc)


def direction_of(obj, sub, owner=None):
    """The direction (design coordinates) an edge, a sketch line, an axis (along it), a face or a
    plane (square to it) gives, or None: a curved edge or face gives none. `owner`: the
    projected curves it is for (sketch_places.py)."""
    from . import construct, sketch_include3d, sketch_places

    if getattr(obj, "TypeId", "") in sketch_include3d.PLANE_TYPES:
        way = App.Vector(construct.plane_of((obj, ""))[1])
        moved = sketch_places.correction(owner, obj, "") if owner is not None else None
        return moved.Rotation.multVec(way) if moved is not None else way
    if owner is None:
        shape = sketch_include3d.element(obj, sub)
    else:
        shape = sketch_places.element(owner, obj, sub)
    if shape is None or shape.ShapeType not in ("Edge", "Face"):
        return None
    if shape.ShapeType == "Edge":
        way = shape.valueAt(shape.LastParameter) - shape.valueAt(shape.FirstParameter)
        if way.Length < 1e-9 or abs(way.Length - shape.Length) > 1e-6 * shape.Length:
            return None
        return way
    if shape.Surface.TypeId != "Part::GeomPlane":
        return None
    u0, u1, v0, v1 = shape.ParameterRange
    return shape.normalAt((u0 + u1) / 2, (v0 + v1) / 2)


def towards(way, faces, curves):
    """`way` turned to point from the curves at the faces (an edge picked has no sense of its
    own, and the side the curves meet first is kept)."""
    try:
        there = sum((f.CenterOfMass for f in faces), App.Vector()) * (1.0 / len(faces))
        here = sum((_middle(c) for c in curves), App.Vector()) * (1.0 / len(curves))
        return way * -1 if (there - here).dot(way) < 0 else way
    except Exception:
        return way


def _middle(shape):
    return shape.Point if shape.ShapeType == "Vertex" else shape.CenterOfMass


def direction_now(obj):
    """Along Vector's direction in design coordinates."""
    from . import sketch_places

    along = obj.Along
    if along and along[0] is not None:
        sub = along[1][0] if along[1] else ""
        way = direction_of(along[0], sub, obj)
        if way is None:
            raise ValueError(tr("what gave the projection direction is gone"))
        found = [s for _o, _n, s in sources(obj) if s is not None]
        return towards(way, _faces(obj.Faces, obj), found)
    home = sketch_places._standing(sketch_places.home_of(obj))
    return home.Rotation.multVec(App.Vector(obj.Direction))


def preview(faces, curves, kind=TYPES[0], direction=None, along=None):
    """The curves the picks give now (design coordinates), nothing made. Raises ValueError."""
    found = []
    for linked, subs in curves:
        found += _edges(linked, subs)
    targets = _faces(faces)
    if along is not None:
        way = direction_of(*along)
        if way is None:
            raise ValueError(tr("pick a straight edge, an axis or a flat face for the direction"))
        direction = towards(way, targets, found)
    return project(targets, found, kind, direction)


def make(sketch, faces, curves, kind=TYPES[0], direction=None, along=None):
    """Add a "Projected Curves" object for the open sketch: `faces` and `curves` are
    [(object, [sub names])]. `direction` (design coordinates) or `along` (object, sub name: an
    edge, axis, face or plane it follows) is for Along Vector. The object goes into the
    sketch's component. Returns it; raises ValueError (nothing landed) after removing it
    again."""
    from . import components, sketch_places

    # worked out first: a feature that fails its first recompute leaves errors behind
    preview(faces, curves, kind, direction, along)
    doc = sketch.Document
    obj = doc.addObject("Part::FeaturePython", "ProjectedCurves")
    ProjectedCurves(obj)
    from . import sketch_companions

    sketch_companions.adopt(obj, sketch, "ProjectedCurves")  # part of the sketch (Fusion)
    if App.GuiUp:
        try:
            ViewProjectedCurves(obj.ViewObject)
            obj.ViewObject.LineColor = (0.75, 0.52, 0.99)  # projected purple, as in sketches
            obj.ViewObject.PointColor = (0.75, 0.52, 0.99)
            obj.ViewObject.LineWidth = 2.0
        except Exception as exc:
            warn("Project to Surface: %s" % exc)
    obj.Label = "Projected Curves"
    obj.Faces = [(o, tuple(s)) for o, s in faces]
    obj.Curves = [(o, tuple(s)) for o, s in curves]
    obj.Type = kind
    if direction is not None:
        home = sketch_places._standing(sketch_places.home_of(obj))
        obj.Direction = home.Rotation.inverted().multVec(App.Vector(direction))
    if along is not None:
        obj.Along = (along[0], [along[1]])
    try:
        component = components.container_of(sketch)
        if component is not None:
            component.addObject(obj)
    except Exception as exc:
        warn("Project to Surface: %s" % exc)
    obj.recompute()
    if "Invalid" in obj.State or obj.Shape.isNull() or not (obj.Shape.Edges or obj.Shape.Vertexes):
        doc.removeObject(obj.Name)
        raise ValueError(tr("the curves do not land on the faces"))
    log(
        "Project to Surface: %d curve(s), %d point(s) on %d face(s) (%s)"
        % (
            len(obj.Shape.Edges),
            len(obj.Shape.Vertexes) if not obj.Shape.Edges else 0,
            len(faces),
            kind,
        )
    )
    return obj


def sketch_edge_name(sketch, geo):
    """The name ("EdgeN") in the sketch's shape of its curve `geo`. The sketch numbers
    its curves with the construction curves counted (Edge3 in the sketch editor is curve
    2), its shape leaves construction curves out. None for a construction curve or a
    point."""
    import Part

    g = sketch.Geometry[geo]
    if sketch.getConstruction(geo) or isinstance(g, Part.Point):
        return None
    try:
        edge = g.toShape()
    except Exception:
        return None
    edge.Placement = sketch.Placement
    probes = [
        edge.valueAt(edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) * f)
        for f in (0.0, 0.37, 1.0)
    ]
    for k, candidate in enumerate(sketch.Shape.Edges):
        if abs(candidate.Length - edge.Length) > 1e-6:
            continue
        if all(candidate.distToShape(Part.Vertex(p))[0] < 1e-6 for p in probes):
            return "Edge%d" % (k + 1)
    return None


def sketch_normal_towards(sketch, faces):
    """The sketch's normal, turned to point at the faces (Along Vector's default)."""
    from . import sketch_include3d

    placement = sketch.getGlobalPlacement()
    normal = placement.Rotation.multVec(App.Vector(0, 0, 1))
    try:
        centre = App.Vector()
        n = 0
        for obj, subs in faces:
            for name in subs:
                centre += sketch_include3d.element(obj, name).CenterOfMass
                n += 1
        if n:
            centre = centre * (1.0 / n)
            if (centre - placement.Base).dot(normal) < 0:
                normal = normal * -1
    except Exception:
        pass
    return normal
