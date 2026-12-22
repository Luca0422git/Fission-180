# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Sketch > Create > Project / Include > Intersection Curve, the document side (no Qt).

Fusion: "creates a 3D sketch by intersecting the selected sketch geometry with the selected faces or
other sketch geometry" (help.autodesk.com, SKT-INTERSECTION-CURVE; the dialog takes the sketch
curves, then the faces, planes or curves to meet; two curves cannot be of the same sketch). A sketch
curve stands for the wall it makes square to its sketch, both ways: a line seen from the front and
an arc seen from the side give the one curve in space that looks like both.

The result is a companion of the open sketch (sketch_companions.py, of the kind of Project to
Surface's curves: purple, drawn, hidden, listed and deleted with the sketch, picked one by one by
sketch_surface_curves.py): it is worked out again when a curve or a face changes.
"""

import FreeCAD as App

from . import log, warn

LABEL = "Intersection Curves"
TITLE = "Intersection Curve"
GROUP = "Intersection Curve"
PURPLE = (0.75, 0.52, 0.99)


def is_sketch(obj):
    return getattr(obj, "TypeId", "").startswith("Sketcher::SketchObject")


def is_plane(obj):
    from . import sketch_include3d

    return getattr(obj, "TypeId", "") in sketch_include3d.PLANE_TYPES


# -- geometry (design coordinates) ----------------------------------------------------------------
def wall(edge, normal, reach):
    """The face a sketch curve makes square to its sketch, `reach` to each side."""
    import Part

    n = App.Vector(normal)
    n.normalize()
    start = edge.copy()
    start.translate(n * -reach)
    out = start.extrude(n * (2 * reach))
    return out if out.Faces else Part.Shape()


def cross(curves, targets):
    """[[edges] per curve]: where the walls of `curves` [(edge, normal)] meet `targets`, each
    ("face", face), ("curve", edge, normal) or ("plane", point, normal). A corner where they only
    touch gives nothing. Raises ValueError with the reason when nothing meets."""
    import Part

    if not curves:
        raise ValueError("pick a sketch curve first")
    if not targets:
        raise ValueError("pick the faces or the other sketch's curves it meets")
    box = App.BoundBox()
    for edge, _n in curves:
        box.add(edge.BoundBox)
    for target in targets:
        if target[0] != "plane":
            box.add(target[1].BoundBox)
    reach = 2.0 * box.DiagonalLength + 10.0
    for edge, normal in curves:
        for target in targets:
            if target[0] == "curve" and _parallel(normal, target[2]):
                raise ValueError(
                    "the two curves are drawn on parallel planes, so they give no single curve "
                    "in space. Pick a curve of a sketch that stands across this one"
                )
    tools = []
    for target in targets:
        if target[0] == "face":
            tools.append(target[1])
        elif target[0] == "curve":
            tools.append(wall(target[1], target[2], reach))
        else:
            n = App.Vector(target[2])
            n.normalize()
            middle = box.Center - n * (box.Center - App.Vector(target[1])).dot(n)
            x = n.cross(App.Vector(1, 0, 0))
            if x.Length < 1e-3:
                x = n.cross(App.Vector(0, 1, 0))
            x.normalize()
            side = 2 * reach
            corner = middle - (x + n.cross(x)) * (side / 2)
            tools.append(Part.makePlane(side, side, corner, n, x))
    out = []
    for edge, normal in curves:
        sheet = wall(edge, normal, reach)
        found = []
        for tool in tools:
            section = sheet.section(tool)
            found += [e for e in section.Edges if e.Length > 1e-6]
        out.append(_once(found))
    if not any(out):
        raise ValueError("they do not meet anywhere")
    return out


def _parallel(a, b):
    a, b = App.Vector(a), App.Vector(b)
    return a.cross(b).Length <= 1e-9 * a.Length * b.Length


def _once(edges):
    """Each edge once (the edge two picked faces share is found on both)."""
    out = []
    for edge in edges:
        middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
        if not any(
            abs(o.Length - edge.Length) < 1e-6 and (m - middle).Length < 1e-6 for o, m in out
        ):
            out.append((edge, middle))
    return [e for e, _m in out]


# -- what is picked -------------------------------------------------------------------------------
def read_curve(obj, sub, owner=None):
    """(edge, its sketch's normal) of a sketch curve in design coordinates, or None."""
    from . import sketch_include3d, sketch_places

    if not is_sketch(obj):
        return None
    if owner is None:
        edge, moved = sketch_include3d.element(obj, sub), None
    else:
        edge = sketch_places.element(owner, obj, sub)
        moved = sketch_places.correction(owner, obj, sub)
    if edge is None or edge.ShapeType != "Edge":
        return None
    place = obj.getGlobalPlacement()
    if moved is not None:
        place = moved.multiply(place)
    return edge, place.Rotation.multVec(App.Vector(0, 0, 1))


def read_target(obj, sub, owner=None):
    """What a pick is for cross(), or None."""
    from . import construct, sketch_include3d, sketch_places

    if is_plane(obj):
        base, normal = construct.plane_of((obj, ""))[:2]
        base, normal = App.Vector(base), App.Vector(normal)
        moved = sketch_places.correction(owner, obj, "") if owner is not None else None
        if moved is not None:
            base, normal = moved.multVec(base), moved.Rotation.multVec(normal)
        return "plane", base, normal
    if is_sketch(obj):
        found = read_curve(obj, sub, owner)
        return ("curve",) + found if found is not None else None
    if owner is None:
        shape = sketch_include3d.element(obj, sub)
    else:
        shape = sketch_places.element(owner, obj, sub)
    return ("face", shape) if shape is not None and shape.ShapeType == "Face" else None


def _flat(links):
    return [
        (o, s) for o, subs in links or [] for s in ([subs] if isinstance(subs, str) else subs or [""])
    ]


def _grouped(items):
    """[(object, (subs))] of [(object, sub)], neighbours of the same object together (the order
    of the picks stays: the curves are counted in it)."""
    out = []
    for obj, sub in items:
        if out and out[-1][0] is obj:
            out[-1][1].append(sub)
        else:
            out.append((obj, [sub]))
    return [(o, tuple(subs)) for o, subs in out]


def check_picks(curves, targets):
    """The reason these picks cannot be used, or ""."""
    if any(is_sketch(t) and any(t is c for c, _s in curves) for t, _s in targets):
        return "both curves are of the same sketch: pick a curve of another sketch, or a face"
    return ""


# -- the feature ----------------------------------------------------------------------------------
class IntersectionCurves:
    """FeaturePython proxy (saved as "fission180.sketch_cross.IntersectionCurves": keep it)."""

    def __init__(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def setup(self, obj):
        from . import sketch_surface_curves

        for name, doc in (
            ("Curves", "The sketch curves"),
            ("Targets", "The faces, planes or curves of another sketch they meet"),
        ):
            if name not in obj.PropertiesList:
                obj.addProperty("App::PropertyLinkSubListGlobal", name, GROUP, doc)
        obj.setEditorMode("Placement", 2)
        sketch_surface_curves.setup(obj, GROUP)

    def onDocumentRestored(self, obj):
        self.setup(obj)

    def signature(self, obj):
        """(what its curves were taken out for, sketch_surface_curves: other targets make others)"""
        return "|".join("%s.%s" % (o.Name, s) for o, s in _flat(obj.Targets))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def execute(self, obj):
        import Part

        from . import curves, sketch_places, sketch_surface_curves

        curves.refind(obj, ("Targets",))
        lines = [read_curve(o, s, obj) for o, s in _flat(obj.Curves)]
        targets = [read_target(o, s, obj) for o, s in _flat(obj.Targets)]
        if not any(lines) or not any(targets):
            raise ValueError(
                "Intersection Curve: what it was made from is gone. Delete it and make it again."
            )
        try:
            made = cross([c for c in lines if c], [t for t in targets if t])
        except ValueError as exc:
            raise ValueError("Intersection Curve: %s." % exc)
        made = iter(made)
        per_curve = [next(made) if c else [] for c in lines]
        shapes = sketch_surface_curves.assemble(obj, per_curve, self.signature(obj))
        shapes = [sketch_places.for_home(obj, s) for s in shapes]
        obj.Shape = Part.makeCompound(shapes) if shapes else Part.Shape()
        curves.remember(obj, ("Targets",))


class ViewIntersectionCurves:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        from . import ui_icon_path

        return ui_icon_path("sk_intersection_curve")

    def dumps(self):
        return None

    def loads(self, state):
        return None


def preview(curves, targets):
    """The curves the picks [(object, sub)] give (design coordinates). Raises ValueError."""
    reason = check_picks(curves, targets)
    if reason:
        raise ValueError(reason)
    lines = [c for c in (read_curve(o, s) for o, s in curves) if c]
    found = [t for t in (read_target(o, s) for o, s in targets) if t]
    return [e for items in cross(lines, found) for e in items]


def make(sketch, curves, targets):
    """The Intersection Curves companion of `sketch` for the picks [(object, sub)]. Raises
    ValueError with the reason (nothing is left behind). No undo step of its own."""
    from . import components, sketch_companions, sketch_external

    for obj, _sub in list(curves) + list(targets):
        if obj is not sketch and sketch_external.later(sketch, obj):
            raise sketch_external.NotYet(
                "%s is made after this sketch in the timeline, so it does not exist yet where "
                "the sketch is" % obj.Label
            )
    preview(curves, targets)  # (worked out first: a feature that fails leaves errors behind)
    doc = sketch.Document
    obj = doc.addObject("Part::FeaturePython", "IntersectionCurves")
    IntersectionCurves(obj)
    sketch_companions.adopt(obj, sketch, "ProjectedCurves")
    if App.GuiUp:
        try:
            ViewIntersectionCurves(obj.ViewObject)
            obj.ViewObject.LineColor = PURPLE
            obj.ViewObject.LineWidth = 2.0
        except Exception as exc:
            warn("Intersection Curve: %s" % exc)
    obj.Label = LABEL
    obj.Curves = _grouped(curves)
    obj.Targets = _grouped(targets)
    holder = components.container_of(sketch)
    if holder is not None:
        holder.addObject(obj)
    obj.recompute()
    if "Invalid" in obj.State or obj.Shape.isNull() or not obj.Shape.Edges:
        doc.removeObject(obj.Name)
        raise ValueError("the curve could not be made")
    log("Intersection Curve: %d curve(s) in %s" % (len(obj.Shape.Edges), sketch.Label))
    return obj


def is_intersection(obj):
    return isinstance(getattr(obj, "Proxy", None), IntersectionCurves)
