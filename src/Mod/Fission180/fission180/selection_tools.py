# SPDX-License-Identifier: LGPL-2.1-or-later
"""SELECT > Selection Tools, the document side: what Invert, Select By Size and Select By
Boundary find (selection_tools_ui.py selects it).

Fusion (Autodesk help, "Selection tools"): Invert deselects what is selected and selects
everything that was not, with the filters as they are; Select By Size takes the bodies whose
bounding box has a size between two values, the size being the distance between its opposite
corners; Select By Boundary takes what lies inside or outside a box, cylinder or sphere, also
what lies partly in it when Intersected is ticked.

Only what is shown is looked at. All lengths are mm, all places design coordinates."""

import math

import FreeCAD as App
import Part

BODY = "PartDesign::Body"
SKETCH = "Sketcher::SketchObject"
KINDS = ("bodies", "components", "faces", "edges", "vertices", "sketch_curves")
SHAPES = ("box", "cylinder", "sphere")
TOLERANCE = 1e-6


def _eye(obj):
    view = getattr(obj, "ViewObject", None)
    return view is None or bool(view.Visibility)


def _parents_shown(obj):
    try:
        parent = obj.getParentGeoFeatureGroup()
        while parent is not None:
            if not _eye(parent):
                return False
            parent = parent.getParentGeoFeatureGroup()
    except Exception:
        return True
    return True


def bodies(doc):
    """The bodies (and imported solids) a person sees."""
    from . import bodies as bodies_mod
    from . import body_visibility

    found = []
    for obj in doc.Objects:
        try:
            if obj.TypeId == BODY:
                if obj.Tip is None or bodies_mod.is_placeholder(obj):
                    continue
                shown = obj.ViewObject is None or body_visibility.body_shown(obj)
            elif obj.TypeId == "Part::Feature" and not getattr(obj, "Fission180Type", ""):
                shown = bool(obj.Shape.Solids) and _eye(obj)
            else:
                continue
            if shown and not obj.Shape.isNull() and _parents_shown(obj):
                found.append(obj)
        except Exception:
            continue
    return found


def components(doc):
    """The components a person sees something of: {component name: [its shown bodies]}."""
    from . import components as components_mod

    found = {}
    for body in bodies(doc):
        comp = components_mod.component_of(body)
        if comp is not None:
            found.setdefault(comp.Name, []).append(body)
    return found


def _elements(obj, short, count):
    return [(obj, "%s%d" % (short, i)) for i in range(1, count + 1)]


def everything(doc, kind, sketch=None):
    """[(object, element name or "")] of every shown thing of a filter kind. `sketch`: the one
    open for editing (its curves only)."""
    if kind == "bodies":
        return [(b, "") for b in bodies(doc)]
    if kind == "components":
        return [(doc.getObject(name), "") for name in components(doc)]
    if kind == "sketch_curves":
        if sketch is not None:
            return [
                (sketch, "Edge%d" % (i + 1))
                for i, geo in enumerate(sketch.Geometry)
                if not isinstance(geo, Part.Point)
            ]
        found = []
        for obj in doc.Objects:
            if obj.TypeId == SKETCH and _eye(obj) and _parents_shown(obj):
                found += _elements(obj, "Edge", len(obj.Shape.Edges))
        return found
    found = []
    for body in bodies(doc):
        holder = body.Tip if body.TypeId == BODY else body
        if kind == "faces":
            found += _elements(holder, "Face", len(body.Shape.Faces))
        elif kind == "vertices":
            found += _elements(holder, "Vertex", len(body.Shape.Vertexes))
        elif kind == "edges":
            from . import seam_edges

            hidden = set()
            try:
                hidden = set(seam_edges.hidden_of(holder, body.Shape))
            except Exception:
                pass
            names = _elements(holder, "Edge", len(body.Shape.Edges))
            found += [pair for i, pair in enumerate(names, 1) if i not in hidden]
    return found


def inverted(doc, picked, kinds, sketch=None):
    """[(object, element)]: everything of `kinds` that is not in `picked` ({(object name,
    element)})."""
    found = []
    for kind in KINDS:
        if kind in kinds:
            found += [
                (obj, short)
                for obj, short in everything(doc, kind, sketch)
                if (obj.Name, short) not in picked
            ]
    return found


# -- by size ---------------------------------------------------------------------------------------
def shape_of(obj):
    """The solid in design coordinates."""
    from . import bodies as bodies_mod

    return bodies_mod.global_shape(obj, copy=False)


def bounds(shape):
    """The exact bounding box (FreeCAD's quick one is that of the triangles on the screen)."""
    return shape.optimalBoundingBox(False, False)


def sizes(doc):
    """[(body, the distance between the opposite corners of its bounding box)]"""
    return [(body, bounds(shape_of(body)).DiagonalLength) for body in bodies(doc)]


def between(measured, low, high):
    """The bodies of sizes() from `low` to `high` mm, both included."""
    low, high = min(low, high), max(low, high)
    slack = 1e-6 * max(1.0, high)
    return [body for body, size in measured if low - slack <= size <= high + slack]


# -- by boundary -----------------------------------------------------------------------------------
class Boundary:
    """A box, cylinder or sphere round `centre`. `size`: the box's (x, y, z); `axis` ("X", "Y",
    "Z"), `radius` and `height`: the cylinder's; `radius`: the sphere's."""

    def __init__(self, shape, centre, size=(10, 10, 10), radius=5.0, height=10.0, axis="Z"):
        if shape not in SHAPES:
            raise ValueError("unknown boundary %r" % (shape,))  # no-tr
        self.shape, self.centre = shape, App.Vector(*centre)
        self.size = tuple(float(v) for v in size)
        self.radius, self.height, self.axis = float(radius), float(height), axis
        self._solid = None

    def is_empty(self):
        if self.shape == "box":
            return min(self.size) <= TOLERANCE
        if self.shape == "cylinder" and self.height <= TOLERANCE:
            return True
        return self.radius <= TOLERANCE

    def _axis(self):
        return App.Vector(*[1.0 if a == self.axis else 0.0 for a in "XYZ"])

    def solid(self):
        if self._solid is None:
            c = self.centre
            if self.shape == "box":
                x, y, z = self.size
                corner = c - App.Vector(x / 2.0, y / 2.0, z / 2.0)
                self._solid = Part.makeBox(x, y, z, corner)
            elif self.shape == "sphere":
                self._solid = Part.makeSphere(self.radius, c)
            else:
                foot = c - self._axis() * (self.height / 2.0)
                self._solid = Part.makeCylinder(self.radius, self.height, foot, self._axis())
        return self._solid

    def _holds_point(self, p):
        away = p - self.centre
        if self.shape == "box":
            return all(abs(a) <= s / 2.0 + TOLERANCE for a, s in zip(away, self.size))
        if self.shape == "sphere":
            return away.Length <= self.radius + TOLERANCE
        along = away.dot(self._axis())
        across = (away - self._axis() * along).Length
        return abs(along) <= self.height / 2.0 + TOLERANCE and across <= self.radius + TOLERANCE

    def place(self, shape):
        """ "inside", "crossed" (partly in it) or "outside"."""
        box = bounds(shape)
        corners = [box.getPoint(i) for i in range(8)]
        if all(self._holds_point(p) for p in corners):
            return "inside"
        if not self.solid().BoundBox.intersect(box):
            return "outside"
        if self.shape != "box" and all(self._holds_point(v.Point) for v in shape.Vertexes):
            fine = max(box.DiagonalLength / 500.0, 1e-3)
            if all(self._holds_point(p) for p in shape.tessellate(fine)[0]):
                return "inside"
        near = self.solid().distToShape(shape)[0] <= TOLERANCE
        return "crossed" if near or shape.isInside(self.centre, TOLERANCE, True) else "outside"

    def outline(self):
        """Its edges as lists of points (the preview)."""
        lines = []
        solid = self.solid()
        edges = list(solid.Edges)
        if self.shape == "sphere":
            edges = [
                Part.makeCircle(self.radius, self.centre, App.Vector(*n))
                for n in ((1, 0, 0), (0, 1, 0), (0, 0, 1))
            ]
        for edge in edges:
            if not edge.Curve or edge.Length < TOLERANCE:
                continue
            count = 2 if edge.Curve.TypeId == "Part::GeomLine" else 49
            lines.append(edge.discretize(count))
        return lines


def by_boundary(found_bodies, boundary, inside=True, intersected=False):
    """The bodies wholly inside (or wholly outside) the boundary; `intersected`: those partly
    in it too. `found_bodies`: [(body, its shape in design coordinates)]."""
    if boundary.is_empty():
        return []
    wanted = {"inside" if inside else "outside"} | ({"crossed"} if intersected else set())
    return [body for body, shape in found_bodies if boundary.place(shape) in wanted]


def around(shapes):
    """(centre, (x, y, z) size) of the box round all these shapes."""
    box = App.BoundBox()
    for shape in shapes:
        box.add(bounds(shape))
    if not box.isValid():
        return App.Vector(0, 0, 0), (10.0, 10.0, 10.0)
    return box.Center, (box.XLength, box.YLength, box.ZLength)


def radius_round(size, axis=None):
    """The radius of the sphere (or, along `axis`, the cylinder) round a box of that size."""
    across = [s for s, a in zip(size, "XYZ") if a != axis]
    return math.sqrt(sum(s * s for s in across)) / 2.0
