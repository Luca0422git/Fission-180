# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Sketch > Create > Project / Include > Intersection Curve (no Qt).

Fusion (Autodesk help "Project and include geometry in sketches", and the forum's "Intersection
Curve from two splines" and "Project a sketch along a curve to another plane"; read as search
excerpts, the pages cannot be opened from here): pick sketch curves, then the curves of another
sketch or faces to intersect them with; the result is a 3D sketch curve. Two sketch curves: where the
two meet when each is stretched along its own sketch's normal (a side view and a top view of
one bent wire give the wire). A face: where the stretched curve runs through it. The two may not
lie in one sketch.

FreeCAD's sketches are flat, so the curves are kept as the sketch's Project to Surface curves are:
an "Intersection Curves" object that belongs to the sketch (sketch_companions.py), follows its
sources when they change, and gives up or frees one curve at a time (sketch_surface_curves.py).
"""

import FreeCAD as App

from . import log, warn

KIND = "ProjectedCurves"  # (its Fission180Type: linked, purple, part of its sketch)
LABEL = "Intersection Curves"
GROUP = "Intersection Curve"
PURPLE = (0.75, 0.52, 0.99)
PARALLEL = 1e-6


class IntersectionError(ValueError):
    """The reason, in words for the person."""


def is_sketch(obj):
    return getattr(obj, "TypeId", "") == "Sketcher::SketchObject"


def normal_of(obj):
    """The normal of a sketch in space."""
    return obj.getGlobalPlacement().Rotation.multVec(App.Vector(0, 0, 1))


def names_of(links):
    """[(object, sub-element)] of a link list, one by one."""
    out = []
    for obj, subs in links or []:
        for sub in [subs] if isinstance(subs, str) else list(subs or []):
            if obj is not None and sub:
                out.append((obj, sub))
    return out


def _element(obj, sub):
    from .hole_common import global_shape

    shape = None if sub.startswith("?") else global_shape(obj, sub.rsplit(".", 1)[-1])
    if shape is None:
        raise IntersectionError(
            "%s of %s is not there any more: pick it again" % (sub.lstrip("?"), obj.Label)
        )
    return shape


def _wall(edge, normal, reach):
    """The face a sketch curve sweeps along its sketch's normal, `reach` both ways."""
    low = edge.copy()
    low.translate(normal * -reach)
    return low.extrude(normal * (2.0 * reach))


def check(first, second):
    """Refuse what cannot give a curve, in words. first, second: [(object, sub)]."""
    if not first:
        raise IntersectionError("click the curve of a sketch first")
    if not second:
        raise IntersectionError("click a curve of another sketch, or a face, to intersect it with")
    for obj, sub in first:
        if not is_sketch(obj) or not sub.lstrip("?").startswith("Edge"):
            raise IntersectionError("the first set takes the curves of a sketch")
    ways = [(obj, normal_of(obj)) for obj, _sub in first]
    for obj, sub in second:
        if is_sketch(obj):
            for other, way in ways:
                if other is obj:
                    raise IntersectionError(
                        "both curves are in %s: the second must be in another sketch" % obj.Label
                    )
                if way.cross(normal_of(obj)).Length < PARALLEL:
                    raise IntersectionError(
                        "%s and %s face the same way, so their curves never cross in space: use a "
                        "sketch on a plane at an angle to it" % (other.Label, obj.Label)
                    )
        elif not sub.lstrip("?").startswith("Face"):
            raise IntersectionError("the second set takes the curves of another sketch, or faces")


def intersect(first, second):
    """[[edges] for each of `first`]: the intersection curves, in global coordinates. Raises
    IntersectionError with the reason."""
    check(first, second)
    curves = [(_element(o, s), normal_of(o)) for o, s in first]
    targets = [(_element(o, s), normal_of(o) if is_sketch(o) else None) for o, s in second]
    box = App.BoundBox()
    for shape, _n in curves + targets:
        box.add(shape.BoundBox)
    reach = 2.0 * box.DiagonalLength + 1.0
    faces = []
    for shape, normal in targets:
        faces += [shape] if normal is None else _wall(shape, normal, reach).Faces
    out = []
    for edge, normal in curves:
        found = []
        for wall in _wall(edge, normal, reach).Faces:
            for face in faces:
                cut = wall.section(face)
                found += [e for e in cut.Edges if e.Length > 1e-6]
        out.append(_joined(found))
    if not any(out):
        raise IntersectionError("they do not cross: no curve")
    return out


def _joined(edges):
    """The edges end to end, each once (two faces that share an edge give it twice)."""
    import Part

    if len(edges) < 2:
        return edges
    kept = []
    for e in edges:
        middle = e.valueAt((e.FirstParameter + e.LastParameter) / 2.0)
        for k in kept:
            if abs(k.Length - e.Length) < 1e-5 and k.distToShape(Part.Vertex(middle))[0] < 1e-5:
                break
        else:
            kept.append(e)
    out = []
    for chain in Part.sortEdges(kept):
        out += chain
    return out


class IntersectionCurves:
    """FeaturePython proxy (saved as "fission180.sketch_intersection.IntersectionCurves": keep it
    and the property names)."""

    def __init__(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def setup(self, obj):
        for name, doc in (
            ("First", "Sketch curves"),
            ("Second", "Curves of another sketch, or faces, they are intersected with"),
        ):
            if name not in obj.PropertiesList:
                obj.addProperty("App::PropertyLinkSubListGlobal", name, GROUP, doc)
        try:
            obj.setEditorMode("Placement", 2)
        except Exception:
            pass
        from . import sketch_surface_curves

        sketch_surface_curves.setup(obj, GROUP)

    def onDocumentRestored(self, obj):
        self.setup(obj)

    def signature(self, obj):
        """What its curves were taken out for (sketch_surface_curves): other picks, other
        curves."""
        picks = ["%s.%s" % (o.Name, s) for o, s in names_of(obj.First)]
        return " ".join(picks) + "|%d" % len(names_of(obj.Second))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def execute(self, obj):
        import Part

        from . import curves, sketch_include3d, sketch_surface_curves

        if any(s.startswith("?") for _o, s in names_of(obj.First) + names_of(obj.Second)):
            curves.refind(obj, ("First", "Second"))  # (a face FreeCAD lost the name of)
        per_curve = intersect(names_of(obj.First), names_of(obj.Second))
        to_local = sketch_include3d._to_container(obj)
        if to_local is not None:
            for edges in per_curve:
                for e in edges:
                    e.transformShape(to_local)
        shapes = sketch_surface_curves.assemble(obj, per_curve, self.signature(obj))
        obj.Shape = Part.makeCompound(shapes) if shapes else Part.Shape()
        curves.remember(obj, ("First", "Second"))


class ViewIntersectionCurves:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        from . import ui_icon_path

        return ui_icon_path("sk_intersect")

    def dumps(self):
        return None

    def loads(self, state):
        return None


def is_intersection(obj):
    return isinstance(getattr(obj, "Proxy", None), IntersectionCurves)


def grouped(items):
    """[(object, (subs))] from [(object, sub)] in pick order."""
    out = []
    for obj, sub in items:
        for entry in out:
            if entry[0] is obj:
                entry[1].append(sub)
                break
        else:
            out.append((obj, [sub]))
    return [(o, tuple(s)) for o, s in out]


def make(sketch, first, second, obj=None):
    """The Intersection Curves of the open `sketch` from the picks [(object, sub)], or `obj`
    changed to them; inside the caller's undo step. Raises IntersectionError with the reason
    (nothing new is left behind)."""
    from . import components, sketch_companions

    count = sum(len(e) for e in intersect(first, second))  # (worked out first: no failed step)
    doc = sketch.Document
    new = obj is None
    if new:
        obj = doc.addObject("Part::FeaturePython", "IntersectionCurves")
        IntersectionCurves(obj)
        sketch_companions.adopt(obj, sketch, KIND)
        obj.Label = LABEL
        if App.GuiUp:
            try:
                ViewIntersectionCurves(obj.ViewObject)
                obj.ViewObject.LineColor = PURPLE
                obj.ViewObject.LineWidth = 2.0
            except Exception as exc:
                warn("Intersection Curve: %s" % exc)
        try:
            holder = components.container_of(sketch)
            if holder is not None:
                holder.addObject(obj)
        except Exception as exc:
            warn("Intersection Curve: %s" % exc)
    obj.First = grouped(first)
    obj.Second = grouped(second)
    obj.recompute()
    if "Invalid" in obj.State or obj.Shape.isNull() or not obj.Shape.Edges:
        if new:
            doc.removeObject(obj.Name)
        raise IntersectionError("they do not cross: no curve")
    log("Intersection Curve: %d curve(s) in %s" % (count, sketch.Label))
    return obj
