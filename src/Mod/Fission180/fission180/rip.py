# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's sheet metal Rip (MODIFY > Rip), FreeCAD only, no Qt.

A rip opens a closed or overlapping sheet (a tube, a box) so it can be laid flat:

- Face: the whole face is cut away through the thickness (a bend face or a corner face):
  the flanges either side come apart there.
- Along Edge: a gap of the given width, through the thickness, centred on the plane that
  halves the corner at a sharp edge where two walls meet.
- Between Points: a straight slot of the given width between two points on one face (a
  vertex, or an edge with an offset along it from the edge's start).

    tool(shape, spec)            the solid cut away (spec: see DEFAULTS)
    build(shape, spec)           the shape with the rip
    make(body, base, spec)       a Rip step at the marker
"""

import FreeCAD as App
import Part

from . import kernel_offset
from . import bodies, sheetmetal
from . import sheetmetal_unfold as unfolder
from . import merge_faces, some_picks
from .i18n import tr, trn

RIP_TYPE = "Rip"
FP_TYPE = "PartDesign::FeaturePython"
TYPES = ("face", "edge", "points")
LABELS = {"face": tr("Face"), "edge": tr("Along Edge"), "points": tr("Between Points")}
PICKED = {"face": ("Face",), "edge": ("Edge",), "points": ("Point1", "Point2")}  # (the links each type goes by)
DEFAULTS = {
    "type": "edge",
    "face": "",
    "edge": "",
    "point1": "",
    "point2": "",
    "offset1": 0.0,
    "offset2": 0.0,
    "gap": 1.0,
}


class RipError(ValueError):
    """A refusal with the reason."""


def _element(shape, name):
    try:
        return shape.getElement(name)
    except Exception:
        raise RipError(tr("{name} is not on the body any more: pick it again", name=name))


def _thickness(shape, face):
    try:
        return unfolder.thickness_at(shape.Solids[0], face)
    except unfolder.UnfoldError as exc:
        raise RipError(str(exc))


def _point(shape, name, offset):
    """A picked vertex, or a point on a picked edge at offset from its start."""
    item = _element(shape, name)
    if name.startswith("Vertex"):
        return item.Point
    if name.startswith("Edge"):
        length = item.Length
        if offset < 0 or offset > length + 1e-9:
            raise RipError(tr("the offset {offset} mm is off {name} ({length} mm long)", offset="%.3f" % offset, name=name, length="%.3f" % length))
        return item.valueAt(item.getParameterByLength(offset))
    raise RipError(tr("a rip point is a vertex or an edge (with an offset)"))


def _face_slab(solid, face):
    T = _thickness(solid, face)
    if unfolder.is_planar(face):
        n = unfolder.normal_at(face, unfolder.inner_point(face))
        return face.extrude(n * (-T))
    try:
        slab = kernel_offset.offset(face, -T, 1e-6, fill=True)
        if slab.Volume < 0:
            slab.reverse()
        return slab
    except Exception as exc:
        raise RipError(tr("that face could not be ripped: {error}", error=str(exc)))


def _edge_tool(solid, edge, gap):
    if not isinstance(edge.Curve, (Part.Line, Part.LineSegment)):
        raise RipError(tr("Along Edge rips a straight edge where two walls meet"))
    faces = solid.ancestorsOfType(edge, Part.Face)
    if len(faces) < 2:
        raise RipError(tr("that edge is not where two faces meet"))
    mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
    n1 = unfolder.normal_at(faces[0], mid)
    n2 = unfolder.normal_at(faces[1], mid)
    if n1.dot(n2) > 1 - 1e-6:
        # where a wall runs into a bend: a slot of the gap's width centred on that line,
        # straight through the sheet, the whole length of the edge
        return _points_tool(solid, edge.Vertexes[0].Point, edge.Vertexes[-1].Point, gap)
    d = edge.Vertexes[-1].Point - edge.Vertexes[0].Point
    d.normalize()
    m = n1 - n2
    m = m - d * m.dot(d)
    m.normalize()
    q = d.cross(m)
    T = min(_thickness(solid, faces[0]), _thickness(solid, faces[1]))
    depth = 2.5 * T + gap
    p0 = edge.Vertexes[0].Point
    length = (edge.Vertexes[-1].Point - p0).Length
    origin = p0 - m * (gap / 2.0) - q * depth
    box = _box(origin, d, m, q, length, gap, 2 * depth)
    other = _opposite_fold(solid, edge, n1, n2, T)
    if other is None:
        return box
    # the fold's line on the sheet's other skin: where it leaves the slot (the facets of a
    # Brake Form lofted flange fan out, so the two skins' fold lines are not parallel), the
    # slot would leave a bridge of sheet and the part stays closed: cut from one skin's line
    # to the other's instead
    o0, o1 = other
    if (o0 - p0).dot(d) > (o1 - p0).dot(d):
        o0, o1 = o1, o0
    p1 = edge.Vertexes[-1].Point
    off = max(abs((o - p0).dot(m)) for o in (o0, o1))
    if off <= gap / 2.0 - 1e-6:
        return box
    return _slab_between(p0, p1, o0, o1, gap, T)


def _opposite_fold(solid, edge, n1, n2, T):
    """(start, end) of the fold's line on the sheet's other skin: the straight edge between
    two flat faces facing away from the picked edge's two faces (outward normals -n1, -n2),
    within a few thicknesses; None when there is none (an edge where a wall meets a bend, a
    corner of two walls whose skins' lines run parallel is found too)."""
    mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
    best = None
    for other in solid.Edges:
        if other.isSame(edge) or not isinstance(other.Curve, (Part.Line, Part.LineSegment)):
            continue
        omid = other.valueAt(0.5 * (other.FirstParameter + other.LastParameter))
        dist = (omid - mid).Length
        if dist > 4.0 * T or (best is not None and dist >= best[0]):
            continue
        faces = solid.ancestorsOfType(other, Part.Face)
        if len(faces) != 2 or not all(isinstance(f.Surface, Part.Plane) for f in faces):
            continue
        normals = [unfolder.normal_at(f, omid) for f in faces]
        hits = 0
        for n in (n1, n2):
            if any(k.dot(n) < -1.0 + 1e-3 for k in normals):
                hits += 1
        if hits == 2:
            best = (dist, other.Vertexes[0].Point, other.Vertexes[-1].Point)
    return None if best is None else (best[1], best[2])


def _slab_between(p0, p1, o0, o1, gap, T):
    """A slab the gap wide from the fold's line p0-p1 on one skin to o0-o1 on the other,
    carried a thickness past both (out of the sheet) and no further along the lines."""
    reach = 1.0 + 2.0 * T / max(1e-9, ((o0 - p0).Length + (o1 - p1).Length) / 2.0)
    # half the gap past the lines' ends: thickening tilts the slab's ends by about that much
    along = p1 - p0
    along.normalize()
    p0, p1 = p0 - along * (gap / 2.0), p1 + along * (gap / 2.0)
    o0, o1 = o0 - along * (gap / 2.0), o1 + along * (gap / 2.0)
    corners = [
        p0 - (o0 - p0) * reach,
        p0 + (o0 - p0) * (1.0 + reach),
        p1 + (o1 - p1) * (1.0 + reach),
        p1 - (o1 - p1) * reach,
    ]
    n = (corners[2] - corners[0]).cross(corners[3] - corners[1])
    n.normalize()
    # a ruled surface through the two skins' lines (twisted a little where they are not
    # parallel), thickened the gap, half each side
    shifted = [c - n * (gap / 2.0) for c in corners]
    face = Part.makeRuledSurface(
        Part.LineSegment(shifted[0], shifted[3]).toShape(),
        Part.LineSegment(shifted[1], shifted[2]).toShape(),
    )
    slab = kernel_offset.offset(face, gap, 1e-6, fill=True)
    if slab.Volume < 0:
        slab.reverse()
    if not slab.isValid() or abs(slab.Volume) < 1e-9:
        raise RipError(tr("the rip along that fold could not be made"))
    return slab


def _box(origin, u, v, w, lu, lv, lw):
    """A box at origin with edges lu, lv, lw along the unit vectors u, v, w."""
    pts = [origin, origin + u * lu, origin + u * lu + v * lv, origin + v * lv, origin]
    face = Part.Face(Part.makePolygon(pts))
    return face.extrude(w * lw)


def _common_face(solid, p1, p2):
    best = None
    for face in solid.Faces:
        if (
            face.distToShape(Part.Vertex(p1))[0] < 1e-4
            and face.distToShape(Part.Vertex(p2))[0] < 1e-4
        ):
            if best is None or (unfolder.is_planar(face) and not unfolder.is_planar(best)):
                best = face
    return best


def _points_tool(solid, p1, p2, gap):
    if (p2 - p1).Length < 1e-6:
        raise RipError(tr("the two rip points are the same point"))
    face = _common_face(solid, p1, p2)
    if face is None:
        raise RipError(tr("point 2 is not on the same face as point 1"))
    mid = (p1 + p2) * 0.5
    n = unfolder.normal_at(face, _on(face, mid))
    u = p2 - p1
    u = u - n * u.dot(n)
    if u.Length < 1e-6:
        raise RipError(tr("the rip line runs into the sheet; pick points on its face"))
    length = u.Length
    u.normalize()
    w = n.cross(u)
    T = _thickness(solid, face)
    margin = 0.01
    origin = p1 - u * margin - w * (gap / 2.0) + n * margin
    return _box(origin, u, w, -n, length + 2 * margin, gap, T + 2 * margin)


def _on(face, point):
    """The point of the face nearest to point."""
    dist, pairs, _info = face.distToShape(Part.Vertex(point))
    return pairs[0][0] if pairs else point


def tool(shape, spec):
    """The solid a rip cuts away."""
    spec = dict(DEFAULTS, **(spec or {}))
    if shape is None or shape.isNull() or len(shape.Solids) != 1:
        raise RipError(tr("Rip needs one sheet metal solid"))
    solid = shape.Solids[0]
    kind = spec["type"]
    gap = float(spec["gap"])
    if kind != "face" and gap <= 0:
        raise RipError(tr("the gap must be more than 0"))
    if kind == "face":
        if not spec["face"]:
            raise RipError(tr("pick the face to rip away"))
        return _face_slab(solid, _element(solid, spec["face"]))
    if kind == "edge":
        if not spec["edge"]:
            raise RipError(tr("pick the edge to rip along"))
        return _edge_tool(solid, _element(solid, spec["edge"]), gap)
    if kind == "points":
        if not spec["point1"] or not spec["point2"]:
            raise RipError(tr("pick two points on one face (vertices, or edges with offsets)"))
        p1 = _point(solid, spec["point1"], float(spec["offset1"]))
        p2 = _point(solid, spec["point2"], float(spec["offset2"]))
        return _points_tool(solid, p1, p2, gap)
    raise RipError("unknown rip type %s" % kind)  # no-tr


def build(shape, spec):
    cutter = tool(shape, spec)
    out = shape.cut(cutter)
    try:
        out = merge_faces.refined(out)
    except Exception:
        pass
    solids = out.Solids
    if not solids:
        raise RipError(tr("the rip removes the whole body"))
    if len(solids) > 1:
        raise RipError(
            trn(
                "the rip would cut the body in {n} piece: a rip only opens a closed shape",
                "the rip would cut the body in {n} pieces: a rip only opens a closed shape",
                len(solids),
            )
        )
    if abs(solids[0].Volume - shape.Volume) < 1e-6:
        raise RipError(tr("the rip cuts nothing there"))
    return solids[0]


def default_gap(body):
    try:
        if body is not None and sheetmetal.is_sheet_metal_body(body):
            return float(sheetmetal.rule_for_body(body)["miter_gap"])
    except Exception:
        pass
    return DEFAULTS["gap"]


# -- the step ---------------------------------------------------------------------------------
class RipFeature:
    """Saved files store "fission180.rip.RipFeature": never rename."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc, group="Rip"):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, group, doc)
                return True
            return False

        # no-tr: begin (property descriptions stay English)
        if add("App::PropertyEnumeration", "RipType", "Face, Along Edge or Between Points"):
            obj.RipType = [LABELS[t] for t in TYPES]
            obj.RipType = LABELS["edge"]
        add("App::PropertyLinkSub", "Face", "Face rip: the face")
        add("App::PropertyLinkSub", "Edge", "Along Edge: the edge")
        add("App::PropertyLinkSub", "Point1", "Between Points: point 1 (vertex or edge)")
        add("App::PropertyLinkSub", "Point2", "Between Points: point 2 (vertex or edge)")
        add("App::PropertyLength", "Offset1", "Offset of point 1 along its edge")
        add("App::PropertyLength", "Offset2", "Offset of point 2 along its edge")
        if add("App::PropertyLength", "Gap", "Width of the rip"):
            obj.Gap = DEFAULTS["gap"]
        # no-tr: end
        bodies.mark(obj, RIP_TYPE)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        try:
            base = obj.BaseFeature
            if base is None or base.Shape.isNull():
                raise RipError(tr("Rip needs a sheet metal body before it in the timeline"))
            spec = spec_of(obj)
            gone = some_picks.lost_pick(obj, *PICKED[spec["type"]])
            if gone:
                raise RipError(tr("{gone} is not on the body any more: pick it again", gone=gone))
            obj.Shape = build(base.Shape, spec)
        except Exception:
            bodies.pass_through(obj)
            raise

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _sub(link):
    if not link:
        return ""
    subs = link[1]
    if isinstance(subs, str):
        subs = [subs]
    subs = [s for s in subs or [] if s]
    return subs[0].lstrip("?") if subs else ""


def spec_of(obj):
    kind = next((t for t in TYPES if LABELS[t] == obj.RipType), "edge")
    return {
        "type": kind,
        "face": _sub(obj.Face),
        "edge": _sub(obj.Edge),
        "point1": _sub(obj.Point1),
        "point2": _sub(obj.Point2),
        "offset1": obj.Offset1.Value,
        "offset2": obj.Offset2.Value,
        "gap": obj.Gap.Value,
    }


def apply(step, base, spec):
    spec = dict(DEFAULTS, **(spec or {}))
    step.RipType = LABELS[spec["type"]]
    for prop, key in (
        ("Face", "face"),
        ("Edge", "edge"),
        ("Point1", "point1"),
        ("Point2", "point2"),
    ):
        value = (base, [spec[key]]) if spec[key] else None
        setattr(step, prop, value)
    step.Offset1 = float(spec["offset1"])
    step.Offset2 = float(spec["offset2"])
    step.Gap = max(float(spec["gap"]), 1e-6)
    step.touch()


def make(body, base, spec, name="Rip"):
    if body is None or not sheetmetal.is_sheet_metal_body(body):
        raise RipError(tr("Rip works on sheet metal: use Convert to Sheet Metal first"))
    step = bodies.insert_after_tip(body, FP_TYPE, name)
    RipFeature(step)
    step.BaseFeature = base
    if App.GuiUp:
        try:
            from .unfold_ui import ViewProviderFlatStep

            ViewProviderFlatStep(step.ViewObject, "rip")
        except Exception:
            pass
    apply(step, base, spec)
    return step
