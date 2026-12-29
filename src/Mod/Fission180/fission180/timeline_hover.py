# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion lights up what a timeline step made while the mouse is over its icon: the faces
an extrude, hole or fillet made, the curves of a sketch, a construction plane.

``made_by(obj)`` works the faces out without Qt (a face of the step's result is the
step's own when no face of its base lies on the same surface); ``HoverLook`` draws them
on top of the 3D view in its own Coin nodes (never FreeCAD's, which FreeCAD may delete).
"""
from . import warn
from .neon_scene_core import Live

COLOR = Live((0.30, 0.62, 0.95), "hover")  # Fusion's hover blue
TOL = 1e-6


def _same_surface(a, b):
    """True if two faces lie on the same plane / cylinder / cone / sphere (a face trimmed
    by a step is still the old face; one the step made has a surface of its own). The rule
    made_by() follows (with _same(), the same tests on values read once)."""
    try:
        sa, sb = a.Surface, b.Surface
    except Exception:
        return False
    if sa.TypeId != sb.TypeId:
        return False
    kind = sa.TypeId
    try:
        if kind == "Part::GeomPlane":
            na, nb = a.normalAt(0, 0), b.normalAt(0, 0)
            if abs(abs(na.dot(nb)) - 1.0) > 1e-7:
                return False
            return abs((a.Vertexes[0].Point - b.Vertexes[0].Point).dot(na)) < 1e-6
        if kind in ("Part::GeomCylinder", "Part::GeomCone", "Part::GeomSphere"):
            if abs(getattr(sa, "Radius", 0) - getattr(sb, "Radius", 0)) > TOL:
                return False
            if (sa.Center - sb.Center).Length > 1e-6 and kind == "Part::GeomSphere":
                return False
            if kind != "Part::GeomSphere":
                axis = sa.Axis
                if abs(abs(axis.dot(sb.Axis)) - 1.0) > 1e-7:
                    return False
                off = sb.Center - sa.Center
                return (off - axis * off.dot(axis)).Length < 1e-6
            return True
    except Exception:
        return False
    # Other surfaces: the same face, by place and size.
    ba, bb = a.BoundBox, b.BoundBox
    return (
        abs(ba.XMin - bb.XMin) < 1e-6
        and abs(ba.XMax - bb.XMax) < 1e-6
        and abs(ba.YMin - bb.YMin) < 1e-6
        and abs(ba.YMax - bb.YMax) < 1e-6
        and abs(ba.ZMin - bb.ZMin) < 1e-6
        and abs(ba.ZMax - bb.ZMax) < 1e-6
        and abs(a.Area - b.Area) < 1e-4
    )


_ROUND = ("Part::GeomCylinder", "Part::GeomCone", "Part::GeomSphere")


class _Face:
    """What _same_surface() reads of a face, read once (each read made a new surface object,
    normal or vertex list, for every pair of faces compared). kind None: the surface cannot
    be read (never the same surface); bad: a plane's normal or a round surface's values
    cannot be read (never the same surface, as _same_surface's try gives). The box and area
    of other surfaces are read when first compared, and raise as _same_surface does."""

    __slots__ = ("face", "kind", "bad", "n", "p", "r", "c", "axis", "_box", "_area")

    def __init__(self, face):
        self.face = face
        self.kind = None
        self.bad = False
        self.n = self.p = self.r = self.c = self.axis = self._box = self._area = None
        try:
            surface = face.Surface
            self.kind = surface.TypeId
        except Exception:
            self.kind = None
            return
        try:
            if self.kind == "Part::GeomPlane":
                self.n = face.normalAt(0, 0)
                try:
                    self.p = face.Vertexes[0].Point
                except Exception:
                    self.p = None  # (compared only after the normals: never the same then)
            elif self.kind in _ROUND:
                self.r = getattr(surface, "Radius", 0)
                self.c = surface.Center
                if self.kind != "Part::GeomSphere":
                    self.axis = surface.Axis
        except Exception:
            self.bad = True

    def box(self):
        if self._box is None:
            self._box = self.face.BoundBox
        return self._box

    def area(self):
        if self._area is None:
            self._area = self.face.Area
        return self._area

    def place(self):
        """A rounded key of where a plane / round surface lies (None for other surfaces): faces
        on the same surface nearly always share it, so they are compared first."""
        if self.bad or self.kind not in ("Part::GeomPlane",) + _ROUND:
            return None
        try:
            if self.kind == "Part::GeomSphere":
                return (self.kind, round(self.r, 4)) + _rounded(self.c, 3)
            direction = self.n if self.kind == "Part::GeomPlane" else self.axis
            sign = next((1.0 if v > 0 else -1.0 for v in direction if abs(v) > 1e-9), 1.0)
            turned = tuple(round(v * sign, 4) for v in direction)
            if self.kind == "Part::GeomPlane":
                offset = None if self.p is None else round(direction.dot(self.p) * sign, 3)
                return (self.kind, turned, offset)
            foot = self.c - direction * self.c.dot(direction)
            return (self.kind, round(self.r, 4), turned) + _rounded(foot, 3)
        except Exception:
            return None


def _rounded(v, digits):
    return (round(v.x, digits), round(v.y, digits), round(v.z, digits))


def _same(a, b):
    """_same_surface(a.face, b.face) with the values read once: the same tests in the same
    order, on the same numbers."""
    if a.kind is None or b.kind is None or a.kind != b.kind:
        return False
    kind = a.kind
    if kind == "Part::GeomPlane":
        if a.bad or b.bad:
            return False
        na, nb = a.n, b.n
        if abs(abs(na.dot(nb)) - 1.0) > 1e-7:
            return False
        if a.p is None or b.p is None:
            return False
        return abs((a.p - b.p).dot(na)) < 1e-6
    if kind in _ROUND:
        if a.bad or b.bad:
            return False
        if abs(a.r - b.r) > TOL:
            return False
        if (a.c - b.c).Length > 1e-6 and kind == "Part::GeomSphere":
            return False
        if kind != "Part::GeomSphere":
            axis = a.axis
            if abs(abs(axis.dot(b.axis)) - 1.0) > 1e-7:
                return False
            off = b.c - a.c
            return (off - axis * off.dot(axis)).Length < 1e-6
        return True
    # Other surfaces: the same face, by place and size.
    ba, bb = a.box(), b.box()
    return (
        abs(ba.XMin - bb.XMin) < 1e-6
        and abs(ba.XMax - bb.XMax) < 1e-6
        and abs(ba.YMin - bb.YMin) < 1e-6
        and abs(ba.YMax - bb.YMax) < 1e-6
        and abs(ba.ZMin - bb.ZMin) < 1e-6
        and abs(ba.ZMax - bb.ZMax) < 1e-6
        and abs(a.area() - b.area()) < 1e-4
    )


def made_by(obj):
    """The faces a solid step made (on its own result), or [] if none can be told."""
    try:
        shape = obj.Shape
        if shape.isNull():
            return []
        base = getattr(obj, "BaseFeature", None)
        base_faces = [] if base is None or base.Shape.isNull() else base.Shape.Faces
    except Exception:
        return []
    # A face is the step's own when no face of its base lies on the same surface. The base's
    # faces are read once and grouped by surface kind (another kind is never the same
    # surface), planes and round ones also by where they lie: a face is compared with the
    # faces at its place first, then (when none of them is it) with every face of its kind
    # in the base's order, as before. The answer does not depend on the order of the tests.
    by_kind, by_place = {}, {}
    for old in base_faces:
        info = _Face(old)
        if info.kind is None:
            continue
        by_kind.setdefault(info.kind, []).append(info)
        key = info.place()
        if key is not None:
            by_place.setdefault(key, []).append(info)
    found = []
    for face in shape.Faces:
        mine = _Face(face)
        key = mine.place()
        if key is not None and any(_same(mine, old) for old in by_place.get(key, ())):
            continue
        if not any(_same(mine, old) for old in by_kind.get(mine.kind, ())):
            found.append(face)
    return found


def lines_of(obj):
    """Edges to light up for a sketch (its curves) or a construction line/plane outline."""
    try:
        shape = obj.Shape
        return [] if shape.isNull() else list(shape.Edges)
    except Exception:
        return []


class HoverLook:
    """The highlight drawn while the mouse is over a timeline step."""

    def __init__(self):
        self.root = None
        self.view = None
        self.name = None

    def show(self, obj):
        """Light up what ``obj`` made; the previous highlight goes."""
        if obj is not None and obj.Name == self.name and self.root is not None:
            return
        self.clear()
        if obj is None:
            return
        try:
            import FreeCADGui as Gui

            gdoc = Gui.getDocument(obj.Document.Name)
            view = gdoc.ActiveView if gdoc is not None else None
            if view is None or not hasattr(view, "getSceneGraph"):
                return
            root = self._build(obj)
            if root is None:
                return
            view.getSceneGraph().addChild(root)
            self.root, self.view, self.name = root, view, obj.Name
        except Exception as exc:
            warn("timeline hover: %s" % exc)

    def clear(self):
        root, view = self.root, self.view
        self.root = self.view = self.name = None
        if root is None:
            return
        try:
            view.getSceneGraph().removeChild(root)
        except Exception:
            pass  # the view is gone (design closed): our nodes went with it

    def _build(self, obj):
        from pivy import coin

        faces, edges = [], []
        if "BaseFeature" in obj.PropertiesList:
            faces = made_by(obj)
        elif obj.TypeId in ("PartDesign::Plane", "Part::DatumPlane"):
            faces = list(obj.Shape.Faces) if not obj.Shape.isNull() else []
        else:
            edges = lines_of(obj)
        if not faces and not edges:
            return None
        root = coin.SoSeparator()
        root.setName("Fission180TimelineHover")
        # Faces are drawn where they are (hidden ones stay hidden), pulled a little towards
        # the eye so they win over the part's own faces; sketch curves on top of the part.
        annotation = coin.SoSeparator() if faces else coin.SoAnnotation()
        root.addChild(annotation)
        if faces:
            offset = coin.SoPolygonOffset()
            offset.factor = -2.0
            offset.units = -2.0
            annotation.addChild(offset)
        # Shapes are in their body's coordinates; the body may have been moved.
        try:
            extra = obj.getGlobalPlacement().multiply(obj.Placement.inverse())
            move = coin.SoTransform()
            move.translation.setValue(extra.Base.x, extra.Base.y, extra.Base.z)
            move.rotation.setValue(*extra.Rotation.Q)
            annotation.addChild(move)
        except Exception:
            pass
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        annotation.addChild(pick)
        material = coin.SoMaterial()
        material.diffuseColor.setValue(*COLOR)
        material.emissiveColor.setValue(*[c * 0.6 for c in COLOR])
        material.transparency.setValue(0.55 if faces else 0.0)
        annotation.addChild(material)
        if faces:
            self._faces(coin, annotation, faces)
        if edges:
            self._edges(coin, annotation, edges)
        return root

    @staticmethod
    def _faces(coin, parent, faces):
        from . import surface_analysis

        points, index = [], []
        for face in faces:
            try:
                # The triangles the part is drawn with, so the two lie on each other. A face with
                # none yet (its body is hidden) is made on a copy: they stayed on the design's own
                # face until the view meshed it again (tens of MB on a detailed part).
                own = face if face.countTriangles() else face.copy(False)
                verts, tris = surface_analysis.drawn_mesh(own, 0.1)
            except Exception:
                continue
            start = len(points)
            points += [(v.x, v.y, v.z) for v in verts]
            for a, b, c in tris:
                index += [start + a, start + b, start + c, -1]
        if not index:
            return
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(points), points)
        mesh = coin.SoIndexedFaceSet()
        mesh.coordIndex.setValues(0, len(index), index)
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING
        parent.addChild(hints)
        parent.addChild(coords)
        parent.addChild(mesh)

    @staticmethod
    def _edges(coin, parent, edges):
        style = coin.SoDrawStyle()
        style.lineWidth = 3
        parent.addChild(style)
        for edge in edges:
            try:
                pts = edge.discretize(Deflection=0.05)
            except Exception:
                continue
            if len(pts) < 2:
                continue
            coords = coin.SoCoordinate3()
            coords.point.setValues(0, len(pts), [(p.x, p.y, p.z) for p in pts])
            line = coin.SoLineSet()
            line.numVertices.setValue(len(pts))
            parent.addChild(coords)
            parent.addChild(line)
