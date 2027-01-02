# SPDX-License-Identifier: LGPL-2.1-or-later
"""Decal (INSERT > Decal), the document side (no Qt): a picture laid on a face of a body, flat
or curved, that follows the body. decal_ui.py is the dialog and the drawing; the maths without
FreeCAD is decal_core.py. Spec and sources: docs/fission180/parity/misc.md.

A decal is an App::FeaturePython (Fission180Type "Decal", a step in the timeline after the step
whose face it is on; in the body's component, in the browser's Decals folder) holding:
  Body / FaceName      the body and the face (followed when the body changes: see follow())
  Anchor               the decal's frame on the face (origin, the face's outward normal as Z),
                       in the coordinates of the body's shape (its component's)
  BodyPlace            the body's own placement when the decal was computed: a body moved by
                       its placement since (a joint) is drawn moved (decal_ui), no recompute
  FaceRecord           the face as it was at the last good compute (where its surface's own
                       frame stood under the decal, its corners, area): how the face moved
                       since is found from it, and the decal moves the same way
  Surface              Plane, Cylinder (the picture wraps round the axis) or Other (laid
                       straight onto the frame's plane)
  ImageFile            the picture, kept inside the design file
  Opacity, ChainFaces, XDistance, YDistance, ZAngle, ScaleX, ScaleY, BaseWidth,
  BaseHeight, FlipHorizontal, FlipVertical
  MeshPoints / MeshUV / MeshNormals / MeshTriangles: the face's triangles cut to the
                       picture (what is drawn), rebuilt by every recompute.
Saved documents store "fission180.decal.DecalFeature": keep the name.
"""

import json
import math
import os

import FreeCAD as App

from . import bodies, change_log, log
from . import decal_core as core
from .i18n import tr

TYPE = "Decal"
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp")
OPTION_PROPS = {
    "opacity": "Opacity",
    "chain": "ChainFaces",
    "dx": "XDistance",
    "dy": "YDistance",
    "angle": "ZAngle",
    "scale_x": "ScaleX",
    "scale_y": "ScaleY",
    "flip_h": "FlipHorizontal",
    "flip_v": "FlipVertical",
}
TANGENT_DEG = 2.0  # faces meeting within this angle are one surface for Chain Faces
RECORD = "FaceRecord"
GONE = (
    tr("The face this decal was on is gone (a step removed or replaced it). Double-click the "
    "decal and click a face to put it there, or delete it.")
)


class DecalError(ValueError):
    """A decal that cannot be laid as asked; the message says why and what to try."""


def _v(p):
    return (p.x, p.y, p.z)


def _vec(t):
    return App.Vector(t[0], t[1], t[2])


# How the drawn triangles were cut out of the face. 1 (no number saved): until 2026-12-21, a round
# face could show a stripe of the picture on its far side.
MESH_RULE = "MeshRule"
RULE = 2


class DecalFeature:
    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, hidden=False, output=False):
            if name in obj.PropertiesList:
                return False
            status = (4 if hidden else 0) | (8 if output else 0)
            obj.addProperty(kind, name, "Decal", doc, status)
            return True

        # no-tr: begin (property descriptions stay English)
        add("App::PropertyLinkGlobal", "Body", "The body the decal is on")
        add("App::PropertyString", "FaceName", "The face it is on (found again when renamed)")
        add("App::PropertyPlacement", "Anchor", "Its frame on the face", True)
        if add("App::PropertyEnumeration", "Surface", "How the picture lies on the face"):
            obj.Surface = ["Plane", "Cylinder", "Other"]
        add("App::PropertyVector", "AxisPoint", "Cylinder axis point", True)
        add("App::PropertyVector", "AxisDirection", "Cylinder axis", True)
        add("App::PropertyFloat", "Radius", "Cylinder radius", True)
        add("App::PropertyFileIncluded", "ImageFile", "The picture, kept inside the design")
        add("App::PropertyInteger", "PixelWidth", "The picture's width in pixels", True)
        add("App::PropertyInteger", "PixelHeight", "The picture's height in pixels", True)
        if add("App::PropertyInteger", "Opacity", "0 (clear) .. 100 (solid)"):
            obj.Opacity = 100
        if add("App::PropertyBool", "ChainFaces", "Wraps onto the faces tangent to it"):
            obj.ChainFaces = True
        add("App::PropertyFloat", "XDistance", "Moved along the frame's X (mm)")
        add("App::PropertyFloat", "YDistance", "Moved along the frame's Y (mm)")
        add("App::PropertyFloat", "ZAngle", "Turned about the face's normal (degrees)")
        if add("App::PropertyFloat", "ScaleX", "Width factor"):
            obj.ScaleX = 1.0
        if add("App::PropertyFloat", "ScaleY", "Height factor"):
            obj.ScaleY = 1.0
        add("App::PropertyFloat", "BaseWidth", "Width at scale 1 (mm)", True)
        add("App::PropertyFloat", "BaseHeight", "Height at scale 1 (mm)", True)
        add("App::PropertyBool", "FlipHorizontal", "Mirrored left-right")
        add("App::PropertyBool", "FlipVertical", "Mirrored top-bottom")
        add("App::PropertyVectorList", "MeshPoints", "What is drawn", True, True)
        add("App::PropertyVectorList", "MeshUV", "Picture coordinates", True, True)
        add("App::PropertyVectorList", "MeshNormals", "Normals", True, True)
        add("App::PropertyIntegerList", "MeshTriangles", "Triangles", True, True)
        add("App::PropertyInteger", MESH_RULE, "How what is drawn was cut", True, True)
        add("App::PropertyString", RECORD, "The face at the last compute (followed)", True, True)
        add("App::PropertyPlacement", "BodyPlace", "The body's placement then", True, True)
        # no-tr: end
        bodies.mark(obj, TYPE)

    def onDocumentRestored(self, obj):
        old = "BodyPlace" not in obj.PropertiesList
        self.ensure_properties(obj)
        try:
            body = obj.Body
            if old and body is not None and bodies.alive(body):
                # saved before decals followed their body: computed where the body stood
                obj.BodyPlace = App.Placement(body.Placement)
            if not getattr(obj, RECORD, ""):
                remember_face(obj)  # saved before faces were followed: its face as saved
        except Exception as exc:
            log("decal %s: not brought up to date: %s" % (obj.Label, exc))

    def execute(self, obj):
        build(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


# -- the face ------------------------------------------------------------------------------------
def body_shape(body):
    """The body's solid as it is now (in its component's coordinates)."""
    if body is None or not bodies.alive(body):
        raise DecalError(tr("The body of this decal is gone (deleted?). Delete the decal."))
    shape = body.Shape
    if shape.isNull() or not shape.Faces:
        raise DecalError(tr("{body} has no faces to put the decal on.", body=body.Label))
    return shape


def drawn_place(obj):
    """How the decal's coordinates (its body's shape's when it was computed) lie in the ones
    it is drawn in (its own component's): the way the body moved by its own placement since
    (a joint or Component Drag moves a body at the root that way, without a recompute: the
    picture goes along at once), and the way from the body's component to the decal's when
    they differ."""
    from . import components

    body = obj.Body
    if body is None or not bodies.alive(body):
        return App.Placement()
    place = drawn_place_in_home(obj)
    own = components.container_of(obj)
    home = components.container_of(body)
    if own is not home:
        start = home.getGlobalPlacement() if home is not None else App.Placement()
        end = own.getGlobalPlacement() if own is not None else App.Placement()
        place = end.inverse().multiply(start).multiply(place)
    return place


def copy_places(obj):
    """Where the decal is drawn again: on each copy of its body in an instance of its
    component (Copy / Paste, Move's Create Copy, a component pattern: instances.py), as
    placements in the coordinates it is drawn in. A decal belongs to its component, so every
    occurrence of the component shows it."""
    from . import components, instances

    body = obj.Body
    if body is None or not bodies.alive(body):
        return []
    own = components.container_of(obj)
    home = components.container_of(body)
    to_own = own.getGlobalPlacement().inverse() if own is not None else App.Placement()
    start = home.getGlobalPlacement() if home is not None else App.Placement()
    start = start.multiply(drawn_place_in_home(obj))
    places = []
    for feature in body.InList:
        try:
            if not instances.is_copy_feature(feature) or feature.Source is not body:
                continue
            copy = instances.copy_body(feature)
            if copy is None or not _shown(copy):
                continue
            pattern = feature.Pattern
            if pattern is not None:  # the copy is the source's solid moved by the pattern
                moves = list(getattr(pattern, "Moves", []) or [])
                if feature.Index >= len(moves):
                    continue
                world = moves[feature.Index]
            else:  # the source's solid in its component, put where the copy's component is
                root = feature.Root
                back = root.getGlobalPlacement().inverse() if root is not None else None
                world = copy.getGlobalPlacement()
                if back is not None:
                    world = world.multiply(back)
            places.append(to_own.multiply(world).multiply(start))
        except Exception:
            continue
    return places


def _shown(obj):
    """The object and every component it is in are shown."""
    from . import components

    current = obj
    while current is not None:
        if not getattr(current, "Visibility", True):
            return False
        current = components.container_of(current)
    return True


def on_original(body, face_name, point):
    """A face clicked on a copy of a component is its original's face: the decal belongs to the
    component, so every copy shows it (as every change in Fusion's component does). (body, face
    name, point) of the original; as given when `body` is no copy."""
    from . import instances

    for _step in range(20):
        source = instances.source_body(body)
        if source is None or not bodies.alive(source):
            break
        try:
            here = body_shape(body).getElement(face_name)
            there = body_shape(source).getElement(face_name)
            if abs(here.Area - there.Area) > 1e-6 * max(1.0, there.Area):
                break
            uv = here.Surface.parameter(App.Vector(point))
            back = _surface_frame(there, uv).multiply(_surface_frame(here, uv).inverse())
            moved = back.multVec(App.Vector(point))
            if there.distToShape(_point_shape(moved))[0] > _tolerance(there):
                break
        except Exception:
            break
        body, point = source, moved
    return body, face_name, point


def copies_of(obj):
    """The components that show this decal because they are copies of its own (the browser lists
    it under each)."""
    from . import components, instances

    body = obj.Body
    found = []
    if body is None or not bodies.alive(body):
        return found
    for feature in body.InList:
        try:
            if instances.is_copy_feature(feature) and feature.Source is body:
                owner = components.container_of(instances.copy_body(feature))
                if owner is not None and owner not in found:
                    found.append(owner)
        except Exception:
            continue
    return found


def drawn_place_in_home(obj):
    """How the decal's coordinates lie in its body's component's: the way the body moved
    by its own placement since the decal was computed."""
    body = obj.Body
    then = getattr(obj, "BodyPlace", None)
    if body is None or then is None:
        return App.Placement()
    return body.Placement.multiply(then.inverse())


def global_place(obj):
    """How the decal's coordinates lie in the design (the handles are drawn with it)."""
    from . import components

    own = components.container_of(obj)
    start = own.getGlobalPlacement() if own is not None else App.Placement()
    return start.multiply(drawn_place(obj))


def at_point(body, point):
    """The shown decal whose picture lies on `body` at `point` (its component's coordinates), the
    last one laid first, or None. (The picture itself is never picked in the 3D view: it lies on
    a face.)"""
    for obj in reversed(decals(body.Document)):
        try:
            if obj.Body is not body or not obj.ViewObject.Visibility or not obj.MeshPoints:
                continue
            here = drawn_place_in_home(obj).inverse().multVec(App.Vector(point))
            corners, flat = obj.MeshPoints, obj.MeshTriangles
            reach = max(0.05, 1e-3 * body_shape(body).BoundBox.DiagonalLength)
            for i in range(0, len(flat), 3):
                if core.in_triangle(here, [corners[n] for n in flat[i : i + 3]], reach):
                    return obj
        except Exception:
            continue
    return None


def _normal_at(face, point):
    return normal_function(face)(point)


def normal_function(face):
    """point (App.Vector) -> the face's outward normal there. The face's surface is read once:
    `face.Surface` and `face.normalAt` each go over every edge of the face (the bounds of its
    parameters) on each call, 3 ms on a plate face with 400 holes, so asking them for each
    corner of the decal's mesh took five minutes (54,000 corners); the surface's own normal,
    turned for a reversed face, is the same vector (edge_faces.normal_function)."""
    from . import edge_faces

    return edge_faces.normal_function(face)


# The angle (radians) a curve may turn between two corners of the decal's mesh: the one the
# 3D view draws a body with (FreeCAD's AngularDeflection, 28.5 degrees). Part's tessellate()
# takes 0.1 rad: 63 corners round every hole instead of 13, 9 s instead of 1 s on a plate face
# with 400 holes, and the face meshed a second time after the 3D view had meshed it.
MESH_ANGLE = 0.5


_MESHES = []  # [(face key, face, tolerance, (vertices, triangles))], newest last


def face_mesh(face, tolerance, angle=MESH_ANGLE):
    """(vertices [App.Vector], triangles [(a, b, c)]) of `face`, `tolerance` mm from it and
    `angle` radians. Kept for the last few faces: each change in the decal's dialog rebuilds it
    on the same face (the kept face cannot be reused meanwhile, so the same hash code and
    isSame are the same face, as in _mass). The triangulation also stays on the face
    (OpenCASCADE stores it in the shape), so the 3D view takes it as it is."""
    try:
        key = (face.hashCode(), round(float(tolerance), 9), round(float(angle), 9))
        for k, kept, _tol, found in _MESHES:
            if k == key and kept.isSame(face):
                return list(found[0]), list(found[1])
    except Exception:
        key = None
    found = _face_mesh(face, tolerance, angle)
    if key is not None:
        _MESHES.append((key, face, tolerance, found))
        del _MESHES[:-8]
    return list(found[0]), list(found[1])


def _face_mesh(face, tolerance, angle):
    try:
        import MeshPart

        mesh = MeshPart.meshFromShape(
            Shape=face,
            LinearDeflection=float(tolerance),
            AngularDeflection=float(angle),
            Relative=False,
        )
        points, facets = mesh.Topology
        if facets:
            return list(points), [tuple(int(i) for i in t) for t in facets]
    except Exception:
        pass
    return face.tessellate(tolerance)  # without MeshPart: Part's own (finer, slower)


def surface_kind(face):
    name = type(face.Surface).__name__
    if name == "Plane":
        return "Plane"
    if name == "Cylinder":
        return "Cylinder"
    return "Other"


def _named_faces(shape, hint=""):
    """[(name, face)] of the shape, `hint` first (the face the decal was on last time)."""
    faces = [("Face%d" % (i + 1), f) for i, f in enumerate(shape.Faces)]
    if hint:
        first = [nf for nf in faces if nf[0] == hint]
        faces = first + [nf for nf in faces if nf[0] != hint]
    return faces


def _tolerance(shape):
    return 1e-3 * max(1.0, shape.BoundBox.DiagonalLength)


def _on_surface(face, point, tol):
    """The point lies on the face's surface (inside the face or not: a hole may be under it)."""
    try:
        surface = face.Surface
        return (surface.value(*surface.parameter(point)) - point).Length <= tol
    except Exception:
        return False


def find_face(shape, origin, normal, hint="", slack=0.0):
    """The face the decal's middle sits on: `hint` when it still holds it with the same normal,
    else the face nearest to it with that normal (faces are renamed when the body changes).
    `slack`: how far off the face the middle may be while still on its surface (a hole cut
    under it, the face trimmed). (name, face) or (None, None)."""
    tol = _tolerance(shape)
    best, best_d = (None, None), None
    point = App.Vector(origin)
    for name, face in _named_faces(shape, hint):
        try:
            d = face.distToShape(_point_shape(point))[0]
        except Exception:
            continue
        if d > max(tol, slack) or (d > tol and not _on_surface(face, point, tol)):
            continue
        try:
            if _normal_at(face, point).dot(normal) < 0.99:
                continue
        except Exception:
            continue
        if name == hint and d <= tol:
            return name, face
        if best_d is None or d < best_d - 1e-9:
            best, best_d = (name, face), d
    return best


def _point_shape(point):
    import Part

    return Part.Vertex(point)


def _slack(obj):
    """How far the decal's middle may be off its face (a hole under it): half its smaller side."""
    try:
        return 0.5 * min(obj.BaseWidth * obj.ScaleX, obj.BaseHeight * obj.ScaleY)
    except Exception:
        return 0.0


def _moved_plane(obj, shape, normal, slack=0.0, rec=None):
    """A flat face moved along its normal (pushed / pulled, the body made thicker): the face
    with the same normal under the decal's middle, nearest first. (name, face, the middle
    put onto it) or (None, None, None)."""
    anchor = obj.Anchor
    tol = _tolerance(shape)
    best, best_d = (None, None, None), None
    for name, face in _named_faces(shape, obj.FaceName):
        if surface_kind(face) != "Plane":
            continue
        try:
            fn = _normal_at(face, face.CenterOfMass)
        except Exception:
            continue
        if fn.dot(normal) < 0.9999:
            continue
        offset = (anchor.Base - face.CenterOfMass).dot(fn)
        projected = anchor.Base - fn * offset
        try:
            if face.distToShape(_point_shape(projected))[0] > max(tol, slack):
                continue
        except Exception:
            continue
        if best_d is None or abs(offset) < best_d - 1e-9:
            if not _is_other(obj, rec, name):
                best, best_d = (name, face, projected), abs(offset)
    return best


def _resized_cylinder(obj, shape, slack=0.0):
    """A cylinder made thicker or thinner (Press Pull on its side, a new radius): the face on
    a cylinder about the same axis under the decal's middle. (name, face, the middle put onto
    it, the new radius) or (None, None, None, None)."""
    if obj.Radius <= 0:
        return None, None, None, None
    tol = _tolerance(shape)
    axis = App.Vector(obj.AxisDirection).normalize()
    base = App.Vector(obj.AxisPoint)
    rel = obj.Anchor.Base - base
    radial = rel - axis * rel.dot(axis)
    if radial.Length < 1e-9:
        return None, None, None, None
    radial.normalize()
    best, best_d = (None, None, None, None), None
    for name, face in _named_faces(shape, obj.FaceName):
        if surface_kind(face) != "Cylinder":
            continue
        surface = face.Surface
        if abs(App.Vector(surface.Axis).normalize().dot(axis)) < 0.9999:
            continue
        off = App.Vector(surface.Center) - base
        if (off - axis * off.dot(axis)).Length > tol:
            continue  # not the same axis
        point = base + axis * rel.dot(axis) + radial * surface.Radius
        try:
            if face.distToShape(_point_shape(point))[0] > max(tol, slack):
                continue
            outward = _normal_at(face, point)
        except Exception:
            continue
        side = obj.Anchor.Rotation.multVec(App.Vector(0, 0, 1))
        if outward.dot(side) < 0.99:
            continue
        change = abs(surface.Radius - obj.Radius)
        if best_d is None or change < best_d - 1e-9:
            best, best_d = (name, face, point, surface.Radius), change
    return best


# -- following the face ----------------------------------------------------------------------
def _frame(origin, x, z):
    """A placement at `origin` whose Z is `z` and whose X is `x` laid square to it."""
    z = App.Vector(z).normalize()
    x = App.Vector(x) - z * App.Vector(x).dot(z)
    if x.Length < 1e-9:
        x = App.Vector(1, 0, 0) if abs(z.x) < 0.9 else App.Vector(0, 1, 0)
        x = x - z * x.dot(z)
    x.normalize()
    y = z.cross(x)
    matrix = App.Matrix(
        x.x, y.x, z.x, origin.x, x.y, y.y, z.y, origin.y, x.z, y.z, z.z, origin.z, 0, 0, 0, 1
    )
    return App.Placement(matrix)


def _surface_frame(face, uv):
    """The frame the face's own surface has at the parameters `uv`: its point there, its
    first parameter direction and its normal. A move of the shape (Move/Copy, a moved
    component's body) moves this frame with it and keeps the parameters."""
    surface = face.Surface
    u, v = uv
    du, dv = surface.tangent(u, v)
    x = du if du.Length > 1e-9 else dv
    return _frame(surface.value(u, v), x, surface.normal(u, v))


def _plc_list(place):
    q = place.Rotation.Q
    return [place.Base.x, place.Base.y, place.Base.z, q[0], q[1], q[2], q[3]]


def _plc(values):
    return App.Placement(App.Vector(*values[:3]), App.Rotation(*values[3:7]))


def face_record(face, point, shape=None):
    """What is remembered of the face the decal lies on (all in the body shape's coordinates):
    the surface's frame under the decal's middle `point` and its parameters there, the face's
    middle, area, corners and outward normal; the body's volume and middle (`shape`)."""
    uv = face.Surface.parameter(point)
    corners = [_v(p.Point) for p in face.Vertexes]
    rec = {
        "v": 1,
        "mapped": _mapped_name(shape, face),
        "faces": _build_of(shape),
        "kind": surface_kind(face),
        "uv": [uv[0], uv[1]],
        "frame": _plc_list(_surface_frame(face, uv)),
        "com": _v(face.CenterOfMass),
        "area": face.Area,
        "normal": _v(face.normalAt(uv[0], uv[1])),
        "corners": corners[:24],
        "count": len(corners),
    }
    mass = _mass(shape) if shape is not None else None
    if mass is not None:
        rec["bvol"], rec["bcom"] = mass[0], _v(mass[1])
    return rec


_MASSES = []  # [(shape key, shape, (volume, middle) or None)], newest last


def _mass(shape):
    """(volume, middle) of the body's solids, or None. Kept for the last few shapes: every
    rebuild of a decal weighs its body, which is the same shape while only the decal changes
    (each step of its dialog). The kept shape cannot be reused meanwhile, so the same hash
    code and isSame are the same shape (at the same place)."""
    try:
        key = (shape.hashCode(), shape.ShapeType)
        for k, kept, mass in _MASSES:
            if k == key and kept.isSame(shape):
                return mass if mass is None else (mass[0], App.Vector(mass[1]))
    except Exception:
        return None
    mass = _weigh(shape)
    _MASSES.append((key, shape, mass))
    del _MASSES[:-4]
    return mass if mass is None else (mass[0], App.Vector(mass[1]))


def _weigh(shape):
    """(volume, middle) of the body's solids, or None."""
    try:
        solids = list(shape.Solids)
        volumes = [s.Volume for s in solids]  # (each solid's volume integrated once)
        total = sum(volumes)
        if not solids or total <= 1e-12:
            return None
        middle = App.Vector()
        for s, volume in zip(solids, volumes):
            middle = middle + s.CenterOfMass * (volume / total)
        return total, middle
    except Exception:
        return None


def _mapped_name(shape, face):
    """FreeCAD's name of the face in the design's history (it stays when the step that made the
    face changes), "" when it has none (a single primitive)."""
    if shape is None:
        return ""
    try:
        for i, other in enumerate(shape.Faces):
            if other.isSame(face):
                return _mapped_at(shape, "Face%d" % (i + 1))
    except Exception:
        pass
    return ""


def _mapped_at(shape, name):
    try:
        mapped = shape.getElementMappedName(name)
        if isinstance(mapped, (tuple, list)):
            mapped = mapped[0]
        # ("?Face6": a step that lost the names, a Move; it says no more than the number)
        return mapped if mapped and mapped != name and not mapped.startswith("?") else ""
    except Exception:
        return ""


def _build_of(shape):
    """How the body is put together (each face's kind and number of corners, in order): while
    this stays, a face without a name of its own keeps its number."""
    import zlib

    if shape is None:
        return ""
    parts = ["%s%d" % (surface_kind(f)[:1], len(f.Vertexes)) for f in shape.Faces]
    return "%d:%08x" % (len(parts), zlib.crc32(" ".join(parts).encode("ascii")))


def _same_by_history(obj, rec, shape):
    """The remembered face by its name in the design's history: the step that made it may have
    moved it and changed its shape at once (a sketch edited, a box made longer and put
    elsewhere). (name, face) or (None, None)."""
    if "mapped" not in rec:
        return None, None  # (saved before this was remembered)
    faces = _named_faces(shape)
    if rec["mapped"]:
        for name, face in faces:
            if _mapped_at(shape, name) == rec["mapped"] and surface_kind(face) == rec["kind"]:
                return name, face
        return None, None
    # a primitive's faces have no names of their own: they keep their numbers
    if rec.get("faces") == _build_of(shape) and not any(_mapped_at(shape, n) for n, _f in faces):
        for name, face in faces:
            if name == obj.FaceName and surface_kind(face) == rec["kind"]:
                return name, face
    return None, None


def _reshaped(obj, rec, face):
    """Where the decal goes on its face when that moved and changed shape in one step: the way
    the face's middle moved (a picture in the middle stays in the middle), turned as its surface
    turned; on a cylinder at the same angle, its new radius. ("reshaped", (placement of the
    move, the new middle of the decal, cylinder or None)), or None."""
    try:
        turned = _surface_frame(face, rec["uv"]).Rotation.multiply(
            _plc(rec["frame"]).Rotation.inverted()
        )
        was = _vec(rec["normal"])
        surface = face.Surface
        base = App.Vector(obj.Anchor.Base)
        offset = base - _vec(rec["com"])
        middle = App.Vector(face.CenterOfMass)
        if rec["kind"] == "Plane":
            now = _normal_at(face, middle)
            if now.dot(was) > 0.999999:  # (not turned: the surface's own X may start elsewhere)
                turned = App.Rotation()
            elif turned.multVec(was).dot(now) < 0.9999:
                turned = App.Rotation(was, now)
        elif rec["kind"] == "Cylinder":
            axis = App.Vector(surface.Axis).normalize()
            old = App.Vector(obj.AxisDirection).normalize()
            if abs(axis.dot(old)) > 0.999999:
                turned = App.Rotation()
            along = turned.multVec(old).normalize()
            radial = base - obj.AxisPoint
            height = offset.dot(old)
            radial = turned.multVec(radial - old * radial.dot(old)).normalize()
            foot = App.Vector(surface.Center)
            foot = foot + along * ((middle - foot).dot(along) + height)
            point = foot + radial * surface.Radius
            if face.distToShape(_point_shape(point))[0] > 1e-3 + _slack(obj):
                foot = foot - along * height
                point = foot + radial * surface.Radius
            return "reshaped", (turned, _onto(face, point), (foot, along, surface.Radius))
        return "reshaped", (turned, _onto(face, middle + turned.multVec(offset)), None)
    except Exception:
        return None


def _onto(face, point):
    """The point, or the nearest one on the face when it is beside it."""
    found = face.distToShape(_point_shape(point))
    return App.Vector(point) if found[0] <= 1e-7 else App.Vector(found[1][0][0])


def _by_history(obj, rec, shape):
    """follow()'s answer for the face found by its name in the history: under the decal still
    (cut or grown in place, pushed along its normal, thicker), else moved and changed at once."""
    name, face = _same_by_history(obj, rec, shape)
    if face is None:
        return None, None, None
    _n, same, how = _in_place(obj, face)
    if same is None:
        how = _reshaped(obj, rec, face)
    return (name, face, how) if how is not None else (None, None, None)


def _record(obj):
    try:
        data = json.loads(getattr(obj, RECORD, "") or "{}")
        return data if data.get("v") == 1 else None
    except Exception:
        return None


def _congruent(rec, face, place, tol):
    """`face` is the remembered face moved by `place`: the same kind and area, its middle,
    corners and normal where `place` takes the remembered ones."""
    if surface_kind(face) != rec["kind"]:
        return False
    if abs(face.Area - rec["area"]) > 1e-5 * max(rec["area"], 1e-9) + 1e-9:
        return False
    if (place.multVec(_vec(rec["com"])) - face.CenterOfMass).Length > tol:
        return False
    have = [p.Point for p in face.Vertexes]
    if len(have) != rec.get("count", len(have)):
        return False
    for corner in rec["corners"]:
        moved = place.multVec(_vec(corner))
        if not any((moved - p).Length <= tol for p in have):
            return False
    try:  # facing the same way under the decal's middle
        point = place.multVec(_plc(rec["frame"]).Base)
        u, v = face.Surface.parameter(point)
        if place.Rotation.multVec(_vec(rec["normal"])).dot(face.normalAt(u, v)) < 0.9999:
            return False
    except Exception:
        return False
    return True


def _rigid(rec, face, tol):
    """How the remembered face was moved to become `face` (a placement), or None when `face`
    is not the remembered face moved (another face, or the face changed shape)."""
    if surface_kind(face) != rec["kind"]:
        return None
    if abs(face.Area - rec["area"]) > 1e-5 * max(rec["area"], 1e-9) + 1e-9:
        return None
    try:
        place = _surface_frame(face, rec["uv"]).multiply(_plc(rec["frame"]).inverse())
    except Exception:
        return None
    return place if _congruent(rec, face, place, tol) else None


def _likeliest(obj, rec, shape, movers, tol):
    """The face among those the remembered face could have become (a box's top and bottom are
    alike: a turn takes one onto the other): (name, face, placement, the body moved as a
    whole). When the body moved as a whole (the same volume, its middle moved the same way:
    Move/Copy, a placement) the face of the same name, which a move keeps; else the least
    motion (a face pushed out along its normal does not turn)."""
    whole = None
    if "bvol" in rec:
        mass = _mass(shape)
        if mass is not None and abs(mass[0] - rec["bvol"]) <= 1e-6 * max(rec["bvol"], 1e-9):
            whole = mass[1]

    def together(place):
        return whole is not None and (place.multVec(_vec(rec["bcom"])) - whole).Length <= tol

    def key(mover):
        name, _face, place = mover
        moved = together(place)
        return (
            0 if moved else 1,
            0 if moved and name == obj.FaceName else 1,
            round(place.Rotation.Angle, 6),
            place.Base.Length,
        )

    name, face, place = min(movers, key=key)
    return name, face, place, together(place)


def follow(obj, shape):
    """The face the decal is stuck to in `shape` (its body as it is now) and how that face
    moved since the decal was last computed: (name, face, how) with how one of
      ("same", None)               the face did not move (renamed, cut or grown in place)
      ("moved", placement)         the face moved as a whole (the body moved, the face
                                   pushed out unchanged): the decal moves the same way
      ("plane", point)             a flat face pushed or pulled along its normal (changed)
      ("cylinder", (point, r))     a cylinder made thicker or thinner
      ("reshaped", (turn, point, cylinder or None))  it moved and changed shape in one step
    or (None, None, None) when the face is gone."""
    rec = _record(obj)
    tol = _tolerance(shape)
    faces = _named_faces(shape, obj.FaceName)
    if rec is not None:
        identity = App.Placement()
        for name, face in faces:  # the same face where it was
            try:
                if _congruent(rec, face, identity, tol):
                    return name, face, ("same", None)
            except Exception:
                continue
        movers = []
        for name, face in faces:  # the same face, moved
            place = _rigid(rec, face, tol)
            if place is not None and not _is_other(obj, rec, name):
                movers.append((name, face, place))
        if movers:
            name, face, place, whole = _likeliest(obj, rec, shape, movers, tol)
            if whole or place.Rotation.Angle < 1e-9:
                return name, face, ("moved", place)
            # Turned, though the body did not move as a whole: a face rebuilt by a later
            # step whose surface starts elsewhere (a pushed face does not turn). Where the
            # decal sits is trusted first; the turn only when nothing else fits.
            found = _by_history(obj, rec, shape)
            if found[1] is None:
                found = _in_place(obj, shape, rec)
            return found if found[1] is not None else (name, face, ("moved", place))
        found = _by_history(obj, rec, shape)
        if found[1] is not None:
            return found
    return _in_place(obj, shape, rec)


def _is_other(obj, rec, name):
    """True when a face is known to be another one than the decal's (refind.made_otherwise)."""
    from . import refind

    try:
        return bool(rec) and refind.made_otherwise(obj.Body, name, rec.get("made"))
    except Exception:
        return False


def _in_place(obj, shape, rec=None):
    """follow() without a remembered face, or when it does not tell: the face under the
    decal's middle, a flat face pushed / pulled under it, a cylinder made thicker / thinner."""
    anchor = obj.Anchor
    normal = anchor.Rotation.multVec(App.Vector(0, 0, 1))
    slack = _slack(obj)
    name, face = find_face(shape, anchor.Base, normal, obj.FaceName, slack)
    if face is not None:
        return name, face, ("same", None)
    if obj.Surface == "Plane":
        name, face, point = _moved_plane(obj, shape, normal, slack, rec)
        if face is not None:
            return name, face, ("plane", point)
    if obj.Surface == "Cylinder":
        name, face, point, radius = _resized_cylinder(obj, shape, slack)
        if face is not None:
            return name, face, ("cylinder", (point, radius))
    return None, None, None


def _take(obj, how):
    """Move the decal's frame (and its cylinder) the way its face moved."""
    kind, data = how
    anchor = obj.Anchor
    if kind == "moved":
        if data.isIdentity():
            return
        obj.Anchor = data.multiply(anchor)
        if obj.Surface == "Cylinder":
            obj.AxisPoint = data.multVec(obj.AxisPoint)
            obj.AxisDirection = data.Rotation.multVec(obj.AxisDirection)
    elif kind == "plane":
        obj.Anchor = App.Placement(data, anchor.Rotation)
    elif kind == "cylinder":
        point, radius = data
        obj.Anchor = App.Placement(point, anchor.Rotation)
        obj.Radius = float(radius)
    elif kind == "reshaped":
        turned, point, cylinder = data
        obj.Anchor = App.Placement(point, turned.multiply(anchor.Rotation))
        if cylinder is not None:
            obj.AxisPoint, obj.AxisDirection, obj.Radius = cylinder


def stale(obj):
    """True when the decal does not match its body any more and must be computed again: its
    face moved or changed since it was computed, or a red decal whose face is back."""
    try:
        shape = body_shape(obj.Body)
        _name, face, how = follow(obj, shape)
    except Exception:
        return False
    red = "Invalid" in list(obj.State)
    if red or not obj.MeshPoints:
        # red with its face back; or not drawn and not red (a redo that took its face away
        # restores the empty mesh, not the red mark): computed again, it is flagged
        return face is not None or not red
    return face is None or how[0] != "same"


def remember_face(obj, face=None, shape=None):
    """Store where the decal's face is now (FaceRecord), for follow() the next time."""
    if face is None:
        shape = shape if shape is not None else body_shape(obj.Body)
        normal = obj.Anchor.Rotation.multVec(App.Vector(0, 0, 1))
        _name, face = find_face(shape, obj.Anchor.Base, normal, obj.FaceName, _slack(obj))
        if face is None:
            return False
    if shape is None:
        shape = body_shape(obj.Body)
    rec = face_record(face, obj.Anchor.Base, shape)
    try:
        from . import refind

        name = next("Face%d" % i for i, f in enumerate(shape.Faces, 1) if f.isSame(face))
        rec["made"] = refind.made_note(obj.Body, name)
    except Exception:
        pass
    text = json.dumps(rec, sort_keys=True)
    if getattr(obj, RECORD, "") != text:
        setattr(obj, RECORD, text)
    return True


def chained(shape, face):
    """The faces reached from `face` across edges where they meet tangentially (Chain Faces)."""
    from . import edge_faces

    done = {face.hashCode()}
    found = [face]
    queue = [face]
    limit = math.cos(math.radians(TANGENT_DEG))
    # the faces on each side of an edge, read once (shape.ancestorsOfType builds that map of
    # the whole shape on every call: 0.9 s for a face with 400 holes)
    neighbours = edge_faces.EdgeFaces(shape).faces
    while queue:
        current = queue.pop()
        try:
            here = normal_function(current)
        except Exception:
            continue
        for edge in current.Edges:
            mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
            for other in neighbours(edge):
                if other.hashCode() in done:
                    continue
                try:
                    if here(mid).dot(_normal_at(other, mid)) < limit:
                        continue
                except Exception:
                    continue
                done.add(other.hashCode())
                found.append(other)  # (one of the shape's own faces already)
                queue.append(other)
    return found


# -- the frame -----------------------------------------------------------------------------------
def frame_at(face, point, turn=None):
    """(Anchor placement, surface kind, cylinder data or None) of a decal laid at `point` of
    `face`: Z = the outward normal there; on a wall the picture stands upright. `turn`: the
    rotation from the face's coordinates (its body's own) to the design's, whose up the
    picture takes."""
    turn = turn if turn is not None else App.Rotation()
    back = turn.inverted()
    up = back.multVec(App.Vector(0, 0, 1))
    right = back.multVec(App.Vector(1, 0, 0))
    normal = _normal_at(face, point)
    kind = surface_kind(face)
    cylinder = None
    if kind == "Cylinder":
        surface = face.Surface
        axis = App.Vector(surface.Axis).normalize()
        seen = turn.multVec(axis)  # as the design sees it
        if seen.z < -1e-9 or (
            abs(seen.z) < 1e-9 and (seen.y < -1e-9 or abs(seen.y) < 1e-9 and seen.x < 0)
        ):
            axis = axis * -1.0  # the picture's up along +Z (or +Y / +X)
        y = axis
        x = y.cross(normal).normalize()
        cylinder = {"point": App.Vector(surface.Center), "axis": axis, "radius": surface.Radius}
    else:
        hint = core.upright_hint(_v(normal), _v(up), _v(right))
        x_t, y_t, _z = core.frame_axes(_v(normal), hint)
        x, y = _vec(x_t), _vec(y_t)
    z = normal
    matrix = App.Matrix(x.x, y.x, z.x, 0, x.y, y.y, z.y, 0, x.z, y.z, z.z, 0, 0, 0, 0, 1)
    return App.Placement(App.Vector(point), App.Placement(matrix).Rotation), kind, cylinder


def face_size(face, kind, cylinder=None):
    """The smaller side of the face (mm) for the picture's first size."""
    box = face.BoundBox
    sides = sorted([box.XLength, box.YLength, box.ZLength])
    if kind == "Cylinder" and cylinder:
        height = abs(sides[-1]) if sides else 0.0
        return min(math.pi * cylinder["radius"], height or 2 * cylinder["radius"])
    return sides[1] if sides[1] > 1e-6 else sides[2]


# -- the mesh ------------------------------------------------------------------------------------
def options(obj):
    return {
        "dx": float(obj.XDistance),
        "dy": float(obj.YDistance),
        "angle": float(obj.ZAngle),
        "scale_x": float(obj.ScaleX),
        "scale_y": float(obj.ScaleY),
        "flip_h": bool(obj.FlipHorizontal),
        "flip_v": bool(obj.FlipVertical),
        "width": float(obj.BaseWidth),
        "height": float(obj.BaseHeight),
    }


def _on_cylinder(obj):
    return obj.Surface == "Cylinder" and obj.Radius > 0


def uv_function(obj):
    """point -> picture (u, v) for the decal's surface when it is laid straight onto the
    frame's plane (a cylinder's: round_function)."""
    anchor = obj.Anchor
    origin = _v(anchor.Base)
    x = _v(anchor.Rotation.multVec(App.Vector(1, 0, 0)))
    y = _v(anchor.Rotation.multVec(App.Vector(0, 1, 0)))
    opts = options(obj)

    def uv(p):
        u, v = core.flat_coords(p, origin, x, y)
        return core.placed(u, v, opts)

    return uv


def round_function(obj):
    """corners of a triangle -> their picture (u, v)s on the decal's cylinder
    (decal_core.round_uvs)."""
    anchor = obj.Anchor
    origin = anchor.Base
    x = anchor.Rotation.multVec(App.Vector(1, 0, 0))
    y = anchor.Rotation.multVec(App.Vector(0, 1, 0))
    axis = App.Vector(obj.AxisDirection)
    tangent = axis.cross((origin - obj.AxisPoint) - axis * (origin - obj.AxisPoint).dot(axis))
    sign_u = 1.0 if tangent.dot(x) >= 0 else -1.0
    sign_v = 1.0 if axis.dot(y) >= 0 else -1.0
    start, centre_point, along, radius = _v(origin), _v(obj.AxisPoint), _v(axis), obj.Radius
    opts = options(obj)

    def coords(p):
        u, v = core.cylinder_coords(p, start, centre_point, along, radius)
        return u * sign_u, v * sign_v

    return lambda corners: core.round_uvs(corners, coords, 2 * math.pi * radius, opts)


def facing_function(obj):
    """(corners, normals) of a triangle -> it looks the picture's way: along the frame's
    normal, on a cylinder out from the axis (in, for a hole's wall). With Chain Faces a box
    rounded all over is one surface: a picture on its top was laid on its bottom too."""
    anchor = obj.Anchor
    normal = anchor.Rotation.multVec(App.Vector(0, 0, 1))
    if not _on_cylinder(obj):
        ahead = _v(normal)
        return lambda _corners, normals: core.looks_along(normals, ahead)
    axis = App.Vector(obj.AxisDirection)
    middle = App.Vector(obj.AxisPoint)

    def out_from_axis(point):
        rel = point - middle
        return rel - axis * rel.dot(axis)

    side = 1.0 if out_from_axis(anchor.Base).dot(normal) >= 0 else -1.0

    def looks(corners, normals):
        radial = out_from_axis(sum((_vec(p) for p in corners), App.Vector()) * (1.0 / 3.0)) * side
        if radial.Length < 1e-9:
            return False
        return core.looks_along(normals, _v(radial.normalize()))

    return looks


def mesh(obj, shape=None):
    """(points, uv, normals, triangles) of the decal on its body as it is now, its frame
    moved the way its face moved (follow()); DecalError when its face is gone. Returns the
    face too: (points, uv, normals, triangles, face)."""
    shape = shape if shape is not None else body_shape(obj.Body)
    name, face, how = follow(obj, shape)
    if face is None:
        raise DecalError(GONE)
    _take(obj, how)
    if name != obj.FaceName:
        obj.FaceName = name
    anchor = obj.Anchor
    normal = anchor.Rotation.multVec(App.Vector(0, 0, 1))
    faces = chained(shape, face) if obj.ChainFaces else [face]
    uv_of = uv_function(obj)
    uvs_of = round_function(obj) if _on_cylinder(obj) else None
    looks = facing_function(obj)
    size = max(obj.BaseWidth * obj.ScaleX, obj.BaseHeight * obj.ScaleY, 1.0)
    from . import display_detail

    tolerance = max(0.002, size / 1000.0)
    tolerance, angle = display_detail.mesh_as(obj.Body, tolerance, MESH_ANGLE)
    points, uvs, normals, tris = [], [], [], []
    for f in faces:
        try:
            verts, triangles = face_mesh(f, tolerance, angle)
        except Exception:
            continue
        if not triangles:
            continue
        try:
            outward = normal_function(f)
        except Exception:
            outward = None

        def normal_of(p, outward=outward):
            try:
                return _v(outward(_vec(p)))
            except Exception:
                return _v(normal)

        pts = [_v(p) for p in verts]
        p2, uv2, n2, t2 = core.cover(pts, triangles, uv_of, normal_of, uvs_of, looks)
        base = len(points)
        points += p2
        uvs += uv2
        normals += n2
        tris += [(a + base, b + base, c + base) for a, b, c in t2]
    lift = max(0.005, 1e-4 * shape.BoundBox.DiagonalLength)
    points = core.lifted(points, normals, lift)
    return points, uvs, normals, tris, face


def build(obj):
    """Recompute the drawn mesh (FeaturePython execute). A decal whose face is gone is not
    drawn (and its step is red with the reason)."""
    try:
        points, uvs, normals, tris, face = mesh(obj)
    except DecalError:
        _set_mesh(obj, [], [], [], [])
        raise
    _set_mesh(obj, points, uvs, normals, tris)
    remember_face(obj, face)
    then = getattr(obj, "BodyPlace", None)
    if then is not None and not then.isSame(obj.Body.Placement, 1e-12):
        obj.BodyPlace = App.Placement(obj.Body.Placement)  # the mesh is where the body is now


def renew(doc):
    """The pictures of a design saved with an older way of cutting them, cut again as it is
    opened (they kept their fault until their body was computed again). Returns how many."""
    count = 0
    for obj in decals(doc):
        if getattr(obj, MESH_RULE, RULE) >= RULE or not obj.MeshPoints:
            continue
        try:
            found = mesh(obj)
        except Exception as exc:
            log("decal %s: its picture stays as it was saved: %s" % (obj.Label, exc))
            continue
        waiting = "Touched" in obj.State
        _set_mesh(obj, *found[:4])
        if not obj.BodyPlace.isSame(obj.Body.Placement, 1e-12):
            obj.BodyPlace = App.Placement(obj.Body.Placement)  # (cut where the body is now)
        if not waiting:
            obj.purgeTouched()
        count += 1
    return count


def _set_mesh(obj, points, uvs, normals, tris):
    flat = []
    for tri in tris:
        flat += list(tri)
    if not points and not obj.MeshPoints:
        return  # nothing drawn already: no change (an undo step stays clean)
    if getattr(obj, MESH_RULE, RULE) != RULE:
        setattr(obj, MESH_RULE, RULE)
    obj.MeshPoints = [_vec(p) for p in points]
    obj.MeshUV = [App.Vector(u, v, 0) for u, v in uvs]
    obj.MeshNormals = [_vec(n) for n in normals]
    obj.MeshTriangles = flat


# -- making one ----------------------------------------------------------------------------------
def _laid(body, face_name, point):
    """(face, Anchor, surface kind, cylinder data) of a decal laid on `face_name` of `body`
    where `point` (the body's component's coordinates, a click) is."""
    from . import components

    shape = body_shape(body)
    try:
        face = shape.getElement(face_name)
    except Exception:
        raise DecalError(tr("Click a face of a body.")) from None
    point = App.Vector(point)
    try:
        point = face.Surface.value(*face.Surface.parameter(point))  # exactly on the face
    except Exception:
        pass
    home = components.container_of(body)
    turn = home.getGlobalPlacement().Rotation if home is not None else App.Rotation()
    anchor, kind, cylinder = frame_at(face, point, turn)
    return face, anchor, kind, cylinder


def _set_frame(obj, face_name, anchor, kind, cylinder):
    obj.FaceName = face_name
    obj.Anchor = anchor
    obj.Surface = kind
    if cylinder:
        obj.AxisPoint = cylinder["point"]
        obj.AxisDirection = cylinder["axis"]
        obj.Radius = cylinder["radius"]


def make(body, face_name, point, image_path, pixels, label=None):
    """A decal on `face_name` of `body` at `point` (the body's component's coordinates) with
    the picture `image_path` of `pixels` (w, h). Returns it (recomputed)."""
    if not image_path or not os.path.isfile(image_path):
        raise DecalError(tr("The image was not found: {file}", file=image_path or tr("(no file)")))
    if os.path.splitext(image_path)[1].lower() not in IMAGE_EXTENSIONS:
        raise DecalError(tr("Choose a PNG, JPEG, TIFF or BMP image."))
    face, anchor, kind, cylinder = _laid(body, face_name, point)
    doc = body.Document
    obj = doc.addObject("App::FeaturePython", "Decal")
    DecalFeature(obj)
    obj.Label = label or unique_label(doc, os.path.splitext(os.path.basename(image_path))[0])
    obj.Body = body
    _set_frame(obj, face_name, anchor, kind, cylinder)
    obj.ImageFile = image_path
    obj.PixelWidth, obj.PixelHeight = int(pixels[0]), int(pixels[1])
    width, height = core.default_size(pixels, face_size(face, kind, cylinder))
    obj.BaseWidth, obj.BaseHeight = float(width), float(height)
    try:  # in the body's component, like the body (the browser lists it there)
        from . import components

        container = components.container_of(body)
        if container is not None:
            container.addObject(obj)
    except Exception:
        pass
    obj.recompute()
    log(
        "decal %s on %s %s (%s, %.1f x %.1f mm)"
        % (obj.Label, body.Label, face_name, kind, width, height)
    )
    return obj


def relay(obj, body, face_name, point):
    """Put a decal onto another face (Edit Decal, a face clicked: its own face was deleted, or
    the user wants it elsewhere). The picture keeps its options and size; its middle goes
    where the face was clicked (X / Y Distance back to 0)."""
    _face, anchor, kind, cylinder = _laid(body, face_name, point)
    if obj.Body is not body:
        obj.Body = body
    _set_frame(obj, face_name, anchor, kind, cylinder)
    obj.XDistance = 0.0
    obj.YDistance = 0.0
    setattr(obj, RECORD, "")  # found again where it was clicked, then followed from there
    carry(body)
    log("decal %s put on %s %s (%s)" % (obj.Label, body.Label, face_name, kind))
    return obj


def carry(body):
    """A body put into another component takes its decals along (a decal belongs to its
    body's component and is drawn in it: Fusion's decal moves with the component). Returns
    how many moved."""
    from . import components

    if body is None or not bodies.alive(body):
        return 0
    target = components.container_of(body)
    moved = 0
    for obj in decals(body.Document):
        if obj.Body is not body:
            continue
        current = components.container_of(obj)
        if current is target:
            continue
        try:
            if current is not None:
                current.removeObject(obj)
            if target is not None:
                target.addObject(obj)
            moved += 1
        except Exception as exc:
            log("decal %s: not moved with %s: %s" % (obj.Label, body.Label, exc))
    if moved:
        log(
            "%d decal(s) moved with %s to %s"
            % (moved, body.Label, target.Label if target is not None else "the root")
        )
    return moved


def unique_label(doc, base):
    """The picture's name; "name (2)", "name (3)"... when another decal has it."""
    taken = {o.Label for o in decals(doc)}
    if base not in taken:
        return base
    n = 2
    while "%s (%d)" % (base, n) in taken:
        n += 1
    return "%s (%d)" % (base, n)


def set_options(obj, **values):
    """Write dialog values (keys of OPTION_PROPS) and rebuild the mesh."""
    for key, value in values.items():
        prop = OPTION_PROPS[key]
        current = getattr(obj, prop)
        if prop in ("ChainFaces", "FlipHorizontal", "FlipVertical"):
            value = bool(value)
        elif prop == "Opacity":
            value = int(max(0, min(100, round(value))))
        else:
            value = float(value)
            if prop in ("ScaleX", "ScaleY"):
                value = max(1e-4, value)
        if current != value:
            setattr(obj, prop, value)


def option_values(obj):
    return {key: getattr(obj, prop) for key, prop in OPTION_PROPS.items()}


def centre(obj):
    """Where the decal's middle is on the face, and the directions of its X / Y / normal there
    (the handles are drawn from these)."""
    anchor = obj.Anchor
    rot = anchor.Rotation
    x = rot.multVec(App.Vector(1, 0, 0))
    y = rot.multVec(App.Vector(0, 1, 0))
    z = rot.multVec(App.Vector(0, 0, 1))
    if obj.Surface == "Cylinder" and obj.Radius > 0:
        axis = App.Vector(obj.AxisDirection)
        sign_v = 1.0 if axis.dot(y) >= 0 else -1.0
        radial0 = anchor.Base - obj.AxisPoint
        radial0 = radial0 - axis * radial0.dot(axis)
        tangent = axis.cross(radial0)
        sign_u = 1.0 if tangent.dot(x) >= 0 else -1.0
        angle = sign_u * obj.XDistance / obj.Radius
        turn = App.Rotation(axis, math.degrees(angle))
        radial = turn.multVec(radial0)
        point = obj.AxisPoint + axis * ((anchor.Base - obj.AxisPoint).dot(axis)) + radial
        point = point + axis * (obj.YDistance * sign_v)
        z = App.Vector(radial).normalize() * (1.0 if radial0.dot(z) >= 0 else -1.0)
        x = turn.multVec(x)
        return point, x, y, z
    return anchor.Base + x * obj.XDistance + y * obj.YDistance, x, y, z


def is_decal(obj):
    return bodies.kind(obj) == TYPE


def decals(doc):
    """The decals of `doc`. Asked on every move of a body or component (decal_ui's watch):
    the list is kept (change_log), and only the App::FeaturePython objects are looked at for it
    (a decal is one), not every object of the design (a VEX robot of 300 parts has 6000 objects:
    opening it asked 3500 times, two minutes of the opening; speed, beta 3)."""
    return change_log.of_kind(doc, TYPE) if doc is not None else []


def summary(obj):
    return json.dumps(
        {
            "face": obj.FaceName,
            "surface": obj.Surface,
            "size": [round(obj.BaseWidth * obj.ScaleX, 3), round(obj.BaseHeight * obj.ScaleY, 3)],
            "triangles": len(obj.MeshTriangles) // 3,
        }
    )


def covered_area(obj):
    pts = [_v(p) for p in obj.MeshPoints]
    flat = list(obj.MeshTriangles)
    tris = [tuple(flat[i : i + 3]) for i in range(0, len(flat), 3)]
    return core.area(pts, tris)
