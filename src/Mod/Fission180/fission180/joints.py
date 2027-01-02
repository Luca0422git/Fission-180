# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's joints on FreeCAD 1.1.4's Assembly solver: the document side (no Qt; the dialogs
are in joints_ui.py, the maths in joints_core.py). Spec: docs/fission180/parity/joints.md.

How it fits FreeCAD (the component contract of the spec):

- The parts a joint moves are the topmost objects of the design: a PartDesign::Body at the
  document root, an App::Part component at the root (its bodies move with it), or a
  Part::Feature solid at the root. Motion is a change of that object's Placement.
- One hidden Assembly::AssemblyObject ("Fission180Assembly") holds the joints in its Joints
  group; it owns no body or component (the solver reads each part's Placement through the
  joint's references). It is made on the first joint, ground or rigid group.
- A joint is an App::FeaturePython with the proxy JointProxy below, a subclass of FreeCAD's
  own JointObject.Joint, so the C++ solver treats it as one of its own; Fission 180 keeps its
  Fusion-side data (type, the two snaps, offsets, axes, limits' rest) in extra properties and
  computes the two joint coordinate systems (Placement1/2) itself, Fusion's way.
- Planar rides on FreeCAD's Distance joint between two flat faces (distance 0); Pin-Slot adds
  a hidden helper joint (Distance 0 between a point and a plane) that keeps the pin on the
  slot's line. Rigid groups are hidden Fixed helper joints between the members.
"""

import contextlib
import json
import math

import FreeCAD as App

from . import bodies, change_log, edge_kind, flat_faces, in_pieces, joints_core as core, log, motion_core, seam_edges
from . import stood as where_stood
from . import taken_over, warn
from .i18n import tjoin, tr

ASSEMBLY_NAME = "Fission180Assembly"
ASSEMBLY_LABEL = "Assembly"  # no-tr
TYPE_PROP = "Fission180Type"
JOINT_TYPES = ("Joint", "AsBuiltJoint")  # Fission180Type of the joints a person made
HELPER_ROLE = "JointHelper"
MEMBER_ROLE = "RigidGroupMember"
PROPS = {
    "fusion": "Fission180JointType",  # rigid / revolute / ...
    "snap1": "Fission180Snap1",  # JSON: where joint origin 1 is on component 1
    "snap2": "Fission180Snap2",
    "offset": "Fission180Offset",  # JSON: {"x", "y", "z", "angle", "flip"}
    "axes": "Fission180Axes",  # JSON: {"rotate": "z", "slide": "x"}
    "rest": "Fission180Rest",  # JSON: {"angle": v or None, "slide": v or None}
    "parent": "Fission180Parent",  # helper joints: the joint / rigid group they serve
    "role": "Fission180Role",  # helpers: JointHelper / RigidGroupMember
    "baseline": "Fission180Baseline",  # on the assembly: the placements after the last joint
    "placements": "Fission180Placements",  # on a Position step
}
_ASSEMBLY_TYPE = "Assembly::AssemblyObject"

# FreeCAD's own joint classes (Mod/Assembly, in every FreeCAD 1.1). The proxy below must be a
# subclass of FreeCAD's Joint at import time: a reopened file makes the proxy without
# calling __init__.
try:
    import JointObject as _JointObject
    import UtilsAssembly as _UtilsAssembly

    _JointBase = _JointObject.Joint
except Exception as _exc:  # pragma: no cover - only outside FreeCAD
    _JointObject = _UtilsAssembly = None
    _JointBase = object
    warn("FreeCAD's Assembly joints are not available: %s" % _exc)


JointError = core.JointError  # one error type for the maths and the document side


def _utils():
    if _UtilsAssembly is None:
        raise JointError(tr("FreeCAD's Assembly workbench is missing: joints cannot be made."))
    return _UtilsAssembly


def _joint_module():
    if _JointObject is None:
        raise JointError(tr("FreeCAD's Assembly workbench is missing: joints cannot be made."))
    return _JointObject


# -- placements <-> frames -------------------------------------------------------------------------
def to_frame(plc):
    m = plc.toMatrix()
    return (
        (m.A14, m.A24, m.A34),
        ((m.A11, m.A12, m.A13), (m.A21, m.A22, m.A23), (m.A31, m.A32, m.A33)),
    )


def from_frame(f):
    o, r = f
    return App.Placement(
        App.Matrix(
            r[0][0],
            r[0][1],
            r[0][2],
            o[0],
            r[1][0],
            r[1][1],
            r[1][2],
            o[1],
            r[2][0],
            r[2][1],
            r[2][2],
            o[2],
            0.0,
            0.0,
            0.0,
            1.0,
        )
    )


def _plc_list(plc):
    q = plc.Rotation.Q
    return [plc.Base.x, plc.Base.y, plc.Base.z, q[0], q[1], q[2], q[3]]


def _plc_from_list(values):
    x, y, z, q0, q1, q2, q3 = values
    return App.Placement(App.Vector(x, y, z), App.Rotation(q0, q1, q2, q3))


def _tuple(v):
    return (float(v.x), float(v.y), float(v.z))


# -- the hidden assembly ---------------------------------------------------------------------------
def assembly(doc, create=False):
    """The design's hidden assembly root (made when `create`), or None."""
    if doc is None:
        return None
    obj = doc.getObject(ASSEMBLY_NAME)  # (by name first: a robot has 6000 objects)
    if obj is not None and obj.TypeId == _ASSEMBLY_TYPE:
        return obj
    try:
        found = doc.findObjects(_ASSEMBLY_TYPE)
    except Exception:
        found = doc.Objects
    for obj in found:  # a file whose assembly got another name
        if obj.TypeId == _ASSEMBLY_TYPE and getattr(obj, TYPE_PROP, "") == "Assembly":
            return obj
    if not create:
        return None
    asm = doc.addObject(_ASSEMBLY_TYPE, ASSEMBLY_NAME)
    asm.Label = ASSEMBLY_LABEL
    asm.Type = "Assembly"
    bodies.mark(asm, "Assembly")
    bodies.hide_from_timeline(asm)
    group = asm.newObject("Assembly::JointGroup", "Joints")
    bodies.hide_from_timeline(group)
    bodies.add_prop(asm, "App::PropertyString", PROPS["baseline"], "Fission180")
    if asm.ViewObject is not None:
        try:
            asm.ViewObject.Visibility = True  # the joints draw through it
        except Exception:
            pass
    log("hidden assembly root made for the joints")
    return asm


def joint_group(doc, create=False):
    asm = assembly(doc, create)
    if asm is None:
        return None
    for obj in asm.OutList:
        if obj.TypeId == "Assembly::JointGroup":
            return obj
    group = asm.newObject("Assembly::JointGroup", "Joints")
    bodies.hide_from_timeline(group)
    return group


def is_assembly_piece(obj):
    """The hidden assembly, its groups and its joints: never shown as bodies or steps."""
    try:
        if obj.TypeId in (_ASSEMBLY_TYPE, "Assembly::JointGroup"):
            return True
        return obj.TypeId == "App::FeaturePython" and hasattr(obj, "JointType")
    except Exception:
        return False


# -- parts (what a joint moves) --------------------------------------------------------------------
def is_part(obj):
    """A thing a joint can move: a component (an App::Part, nested ones too: Fusion moves a
    nested component on its own), a body at the root, a solid at the root. A body inside a
    component moves with its component."""
    try:
        if obj is None or is_assembly_piece(obj):
            return False
        if obj.TypeId == "App::Part":
            # (wave 7, components-2) a row inside a copy of a subassembly is no part of
            # its own: the copy moves as one, as it did when it held its bodies flat;
            # except inside a PASTED copy, where it moves on its own (Fusion: every
            # occurrence of a subassembly is flexible) and so is jointed on its own too
            from . import components

            if not components.is_holder(obj):
                return True
            from . import instances

            return instances.moves_on_its_own(obj)
        if obj.getParentGeoFeatureGroup() is not None:
            return False
        if obj.TypeId == "PartDesign::Body":
            return True
        if getattr(obj, TYPE_PROP, "") or getattr(obj, "Fission180Role", ""):
            return False  # a Fission 180 step outside the bodies (a copy's Move...), not a part
        if obj.isDerivedFrom("Part::Feature") and not obj.isDerivedFrom("Part::Datum"):
            return not obj.TypeId.startswith("Sketcher") and bool(obj.Shape.Solids)
    except Exception:
        return False
    return False


def parts(doc):
    return list(_TIED.ask(doc, "parts", lambda: [o for o in doc.Objects if is_part(o)]))


def container_of(part):
    """The component a part sits in (a nested component's parent), or None at the root."""
    try:
        return part.getParentGeoFeatureGroup()
    except Exception:
        return None


def parent_global(part):
    """Where the frame a part's own Placement is written in stands (identity at the root)."""
    container = container_of(part)
    if container is None:
        return App.Placement()
    try:
        return container.getGlobalPlacement()
    except Exception:
        return App.Placement()


def global_placement(part):
    """A part's placement in design coordinates (a nested component's includes its
    parents')."""
    return parent_global(part) * part.Placement


def same_place(a, b, tol=1e-12):
    """True when two placements are the same to the last digits. Not Placement.isSame: its
    tolerance is on the rotations' dot product, so isSame(p, 1e-7) calls two placements the
    same when they are up to 0.036 degrees apart (2 x sqrt(tol) radians). Putting the parts
    back after a joint's animation went through it: a last frame that close to the start
    was left standing (the shaft found turned 0.0175 to 0.03 degrees after OK and after
    Undo on the slow CI machine: vex_shaft, vex_qa_real, CI #307 and #324)."""
    try:
        qa, qb = a.Rotation.Q, b.Rotation.Q
        if (a.Base - b.Base).Length > tol:
            return False
        same = max(abs(x - y) for x, y in zip(qa, qb)) <= tol
        return same or max(abs(x + y) for x, y in zip(qa, qb)) <= tol  # q and -q: one turn
    except Exception:
        return False


def set_global_placement(part, plc):
    """Put a part at a placement given in design coordinates."""
    local = parent_global(part).inverse() * plc
    if not same_place(part.Placement, local):
        part.Placement = local


def ancestors(part):
    """The components a part sits in, nearest first."""
    out = []
    current = container_of(part)
    guard = 0
    while current is not None and guard < 30:
        guard += 1
        out.append(current)
        current = container_of(current)
    return out


def part_within(obj, holder):
    """True when `obj` sits inside `holder` (a step in a body, a body in a component)."""
    return any(a is holder for a in ancestors(obj))


def top_movers(targets):
    """The targets that do not sit inside another target (those move with their parent:
    moving them too would move them twice)."""
    names = {t.Name for t in targets}
    return [t for t in targets if not any(a.Name in names for a in ancestors(t))]


def part_of(obj):
    """The part (see is_part) that `obj` belongs to: itself, its body, the component it is
    in (the nearest one: a nested component is a part of its own); None for things outside
    any part."""
    seen = 0
    current = obj
    while current is not None and seen < 20:
        seen += 1
        if is_part(current):
            return current
        try:
            parent = current.getParentGeoFeatureGroup()
        except Exception:
            parent = None
        if parent is None:
            # a feature at the root of a body is found through InList (sketches, datums)
            try:
                owners = [o for o in current.InList if o.TypeId == "PartDesign::Body"]
            except Exception:
                owners = []
            parent = owners[0] if owners else None
        current = parent
    return None


def _path(part, obj):
    """Object names from `part` down to `obj` (not including the part), dotted + "."."""
    names = []
    current = obj
    guard = 0
    while current is not None and current is not part and guard < 20:
        guard += 1
        names.append(current.Name)
        try:
            current = current.getParentGeoFeatureGroup()
        except Exception:
            current = None
    names.reverse()
    return "".join(n + "." for n in names)


def reference(part, obj, element):
    """FreeCAD's joint reference for an element of `obj` inside `part`: [part, [sub, sub]]."""
    sub = _path(part, obj) + (element or "")
    return [part, [sub, sub]]


def shape_owner(ref):
    """The object whose Shape holds the referenced element (a body, a solid, a datum)."""
    try:
        return _utils().getObject(ref)
    except Exception:
        return None


def element_name(sub):
    return (sub or "").split(".")[-1]


def global_of(ref):
    """Global placement of the referenced object (FreeCAD's convention: the JCS placements
    are relative to it)."""
    try:
        return _utils().getGlobalPlacement(ref)
    except Exception:
        return App.Placement()


def geometry(obj):
    """(shape, to_local): the object's geometry and the placement that takes a point of that
    shape into the object's own coordinates (FreeCAD's Placement1/2 are relative to the
    object). A body's Tip shape is already in body coordinates and never depends on where
    the body stands: a body's placed Shape can lag behind its Placement for a moment after a
    move, and a joint origin computed from that lag landed in the wrong place. A loose
    solid's shape is given without its placement, which is the same thing: read with it, a
    turned solid's hole had its X along the design's again, so a hinge on it always read 0
    degrees, and a moved solid's faces were looked for where they had been."""
    if obj.TypeId == "PartDesign::Body":
        tip = obj.Tip
        try:
            if tip is not None and not tip.Shape.isNull():
                return tip.Shape, App.Placement()
        except Exception:
            pass
    from . import hole_snaps

    return hole_snaps._base(obj.Shape), App.Placement()


# -- picks (what a click means) --------------------------------------------------------------------
class Pick:
    """A click on a component: the part it moves, the object whose shape was hit, the
    element ("Face6", "Edge2", "Vertex3", "" for a whole object or a datum), the FreeCAD
    reference, and the global point clicked (or None)."""

    def __init__(self, part, obj, element, point=None):
        self.part = part
        self.obj = obj
        self.element = element or ""
        self.point = point
        self.ref = reference(part, obj, self.element)

    def __repr__(self):
        return "Pick(%s, %s, %r)" % (self.part.Label, self.obj.Label, self.element)

    def is_datum(self):
        return _is_datum(self.obj)


def _is_datum(obj):
    try:
        return obj.isDerivedFrom("App::LocalCoordinateSystem") or obj.isDerivedFrom("Part::Datum")
    except Exception:
        return False


def _resolve_sub(root, sub):
    """(object, element) of a selection path: "Pad.Face6" on a body is the body's Face6,
    "Body001.Box001.Face5" on a component is Body001's Face5, "Box.JointOrigin." (or a
    datum's axis) is the joint-origin datum itself."""
    doc = root.Document
    names = sub.split(".") if sub else [""]
    element = names[-1]
    obj = root
    for name in names[:-1]:
        child = doc.getObject(name)
        if child is None:
            break
        if child.isDerivedFrom("PartDesign::Feature"):
            continue  # a body's step (its Tip): the element belongs to the body
        obj = child
    try:
        if obj.isDerivedFrom("App::DatumElement"):
            parent = obj.getParent()
            if parent is not None:
                obj = parent
    except Exception:
        pass
    if _is_datum(obj) or not element.startswith(("Face", "Edge", "Vertex")):
        element = ""
    return obj, element


def resolve_selection(root, sub, point=None):
    """A FreeCAD selection entry (root object, sub-element path, picked point) as a Pick, or
    None when it is not on a part (the hidden assembly, a joint's own marker, a sketch)."""
    if root is None or is_assembly_piece(root):
        return None
    obj, element = _resolve_sub(root, sub or "")
    part = part_of(obj) or part_of(root)
    if part is None:
        return None
    if obj is part and obj.TypeId == "App::Part":
        return None  # a component clicked without a body under the mouse
    pnt = App.Vector(point) if point is not None else None
    return Pick(part, obj, element, pnt)


def any_element_ref(part, but=None):
    """A reference to some element of a part, for joints whose placement Fission 180 stores
    itself (as-built, rigid groups): FreeCAD wants an element name in every reference. Not on
    `but` (an object that is being deleted)."""
    candidates = [part]
    try:
        if part.TypeId == "App::Part":
            # (only what is in it: a copy of a sub-assembly links the original's bodies too, and
            # a joint on the copy named one of those)
            inside = [o for o in part.OutListRecursive if part_within(o, part)]
            # its own bodies first: a body of a nested component moves with that one, and a
            # reference through it would drag this component's place along
            own = [o for o in inside if part_of(o) is part]
            rest = [o for o in inside if o not in own]
            candidates = [
                o
                for group in (own, rest)
                for o in [x for x in group if x.TypeId == "PartDesign::Body"]
                + [x for x in group if x.isDerivedFrom("Part::Feature")]
            ]
    except Exception:
        pass
    for obj in candidates:
        try:
            if but is not None and (obj is but or part_within(obj, but)):
                continue
            if obj.Shape.Vertexes:
                return reference(part, obj, "Vertex1")
        except Exception:
            continue
    raise JointError(tr("{part} has no geometry to joint.", part=part.Label))


def planar_face_ref(pick):
    """A reference to a flat face of the picked object (the picked face when it is flat): the
    solver's planar constraint (Planar, Pin-Slot) needs one on each side."""
    shape = pick.obj.Shape
    if pick.element.startswith("Face"):
        face = shape.getElement(pick.element)
        if face is not None and flat_faces.flat(face):
            return pick.ref
    for i, face in enumerate(shape.Faces):
        if flat_faces.flat(face):
            return reference(pick.part, pick.obj, "Face%d" % (i + 1))
    raise JointError(
        tr("{part} has no flat face: a Planar or Pin-Slot joint needs one on each component.", part=pick.part.Label)
    )


# -- snap points -----------------------------------------------------------------------------------
def _face_frame(face):
    """(point, Z, X hint) of a face's centre snap in shape coordinates."""
    surface = flat_faces.surface(face)  # (a B-spline wall that is flat: its plane)
    kind = surface.TypeId
    if kind == "Part::GeomPlane":
        centre = face.CenterOfMass
        u, v = face.Surface.parameter(centre)
        normal = face.normalAt(u, v)
        hint = _longest_edge_direction(face) or App.Vector(
            surface.Rotation.multVec(App.Vector(1, 0, 0))
        )
        return centre, normal, hint
    if kind in ("Part::GeomCylinder", "Part::GeomCone"):
        axis = App.Vector(surface.Axis)
        rel = face.CenterOfGravity - surface.Center
        centre = surface.Center + axis * rel.dot(axis) / max(axis.Length**2, 1e-12)
        return centre, axis, None
    if kind == "Part::GeomTorus":
        return App.Vector(surface.Center), App.Vector(surface.Axis), None
    if kind == RING and all(_closed(edge) for edge in face.Edges):
        # (FreeCAD's name for a torus is GeomToroid: the line above never matched.) A whole
        # ring, an O-ring: its centre, the joint origin's Z along the ring's axis
        return App.Vector(surface.Center), App.Vector(surface.Axis), None
    if kind == "Part::GeomSphere":
        return App.Vector(surface.Center), App.Vector(0, 0, 1), None
    centre = face.CenterOfMass
    try:
        u, v = face.Surface.parameter(centre)
        normal = face.normalAt(u, v)
    except Exception:
        normal = App.Vector(0, 0, 1)
    return centre, normal, None


def _longest_edge_direction(face):
    """The direction of a face's longest straight edge (the X hint of its snaps). A face
    with many holes (VEX metal: hundreds of edges) is not walked edge by edge: an inner
    outline whose box is shorter than the longest outer edge cannot hold a longer one."""
    wires = []
    try:
        outer = face.OuterWire
        wires = [outer] + [w for w in face.Wires if not w.isSame(outer)]
    except Exception:
        wires = []
    if len(wires) < 2:
        edges = face.Edges
    else:
        edges = list(wires[0].Edges)
        best = max((e.Length for e in edges if edge_kind.is_straight(e)), default=0.0)
        for wire in wires[1:]:
            try:
                if wire.BoundBox.DiagonalLength >= best - 1e-9:
                    edges.extend(wire.Edges)
            except Exception:
                edges.extend(wire.Edges)
    best = None
    for edge in edges:
        if edge_kind.is_straight(edge) and (best is None or edge.Length > best.Length):
            best = edge
    if best is None:
        return None
    return best.valueAt(best.LastParameter) - best.valueAt(best.FirstParameter)


def _is_circle(edge):
    return edge_kind.type_id(edge) == "Part::GeomCircle"


def _circle_axis(edge):
    return App.Vector(edge.Curve.Axis)


def _edge_frame(edge):
    """(Z, X hint) of an edge's snaps in shape coordinates."""
    if _is_circle(edge):
        return _circle_axis(edge), None
    direction = edge.valueAt(edge.LastParameter) - edge.valueAt(edge.FirstParameter)
    if direction.Length < 1e-9:
        direction = App.Vector(0, 0, 1)
    return direction, None


def _snap(kind, at, point, z, hint):
    return {"kind": kind, "at": at, "point": point, "z": z, "hint": hint}


KEPT_PLACES = 8  # the places of one shape whose snaps are kept (a drag gives a new one a step)


def _shape_snaps(shape, element):
    """Snap points of an element in the shape's coordinates: dicts with kind, at (the shape
    element the snap sits on), point, z (the joint origin's Z), hint (its X); a hole's
    centre also carries "loop" (what finds the hole again). Worked out once per shape and
    element (hole_snaps: an index of the shape, Fission 180's hole centres)."""
    from . import hole_snaps

    # The index is one for a shape wherever it stands (a loose solid that moved, copies of one
    # part), the snaps are in the shape's coordinates, its placement included: kept for each
    # place. Kept for the shape alone, a loose solid's joint origin stayed where the solid was
    # first looked at, and the joint put the solid in the wrong place.
    try:
        places = hole_snaps.index_for(shape).__dict__.setdefault("_keypoints", {})
        place = tuple(shape.Placement.Matrix.A)
        if place not in places:
            while len(places) >= KEPT_PLACES:
                places.pop(next(iter(places)))
            places[place] = {}
        kept = places[place]
    except Exception:
        kept = {}
    if element not in kept:
        kept[element] = _keypoints(shape, element, hole_snaps.snaps(shape, element))
    return kept[element]


# What Fusion shows as snap points are the keypoints a person sees. The modelling kernel adds
# points of its own: a full circle has one "corner" where it starts and ends (its seam vertex)
# and a "middle" opposite it, a full cylinder has a seam line with a middle and two ends.
# Offered as snaps they were the dots nearest the pointer on a round edge or face, so a click
# there took "(corner)" or "(midpoint)" and the part landed off the axis (the book parity
# report: Fire Piston, Hot End, Pizza Cutter). They are left out: a round edge offers its
# centre, wherever on it the pointer is, as Fusion does; an arc keeps its ends and middle and
# offers its centre unless the pointer is right on one of those.
ROUND_FACES = ("Part::GeomCylinder", "Part::GeomCone")


def _closed(edge):
    try:
        return bool(edge.Closed) or len(edge.Vertexes) < 2
    except Exception:
        return False


def _keypoints(shape, element, snaps):
    try:
        el = shape.getElement(element)
    except Exception:
        return snaps
    try:
        if element.startswith("Edge"):
            return _edge_keypoints(shape, el, snaps)
        if element.startswith("Face"):
            return _face_keypoints(shape, el, snaps)
    except Exception as exc:
        warn("joint snap points: %s" % exc)
    return snaps


RING = "Part::GeomToroid"  # FreeCAD's name for a torus


def _off_axis(surface, point):
    """How far `point` is from the axis of a torus (or any surface with Center and Axis)."""
    axis = App.Vector(surface.Axis)
    rel = App.Vector(point) - App.Vector(surface.Center)
    return (rel - axis * (rel.dot(axis) / max(axis.Length**2, 1e-12))).Length


def _ring_of(shape, edge):
    """The torus an edge is the cross-section circle of (the seam an O-ring's round face
    starts and ends at), or None. That circle's own centre lies in the ring's material,
    off the ring's axis."""
    try:
        if not _is_circle(edge):
            return None
        import Part

        for face in shape.ancestorsOfType(edge, Part.Face):
            surface = face.Surface
            if surface.TypeId != RING:
                continue
            if _off_axis(surface, edge.Curve.Center) > 1e-6:
                return surface
    except Exception:
        pass
    return None


def _edge_keypoints(shape, edge, snaps):
    out = []
    round_edge = _is_circle(edge)
    closed = _closed(edge)
    # (wave 7, the book replay) the Fire Piston's O-rings: the pointer on the line where an
    # O-ring's round face starts and ends lit the centre of the ring's cross-section, a
    # point inside the rubber: the O-ring was joined off the axis (the book parity report,
    # line 1716). Such a circle offers the centre of the ring, on the ring's axis.
    ring = _ring_of(shape, edge) if round_edge else None
    for snap in snaps:
        kind = snap["kind"]
        if closed and kind in ("midpoint", "vertex"):
            continue  # the circle's seam and the point opposite it: not corners one sees
        if kind == "circle" and ring is not None:
            reach = float(ring.MajorRadius) + float(ring.MinorRadius)
            snap = dict(snap, point=App.Vector(ring.Center), z=App.Vector(ring.Axis), reach=reach)
        elif kind == "circle" and round_edge:
            snap = dict(snap, reach=float(edge.Curve.Radius))  # lit from all along the edge
        elif kind == "loop":
            snap = _true_loop(shape, snap)
        out.append(snap)
    return out or snaps


def _point_key(point):
    return (round(point.x, 6), round(point.y, 6), round(point.z, 6))


def _face_keypoints(shape, face, snaps):
    ghosts = set()  # seam ends and seam middles of this face, the lone corner of a full circle
    real = set()  # corners an open edge (not a seam) ends at
    round_face = face.Surface.TypeId in ROUND_FACES
    try:
        for edge in face.Edges:
            if _closed(edge):
                ghosts.update(_point_key(v.Point) for v in edge.Vertexes)
            elif round_face and seam_edges.is_seam(edge, face):
                ghosts.update(_point_key(v.Point) for v in edge.Vertexes)
                middle = 0.5 * (edge.FirstParameter + edge.LastParameter)
                ghosts.add(_point_key(edge.valueAt(middle)))
            else:
                real.update(_point_key(v.Point) for v in edge.Vertexes)
    except Exception:
        ghosts = set()
    ghosts -= real
    # (wave 7, the book replay) a ring's round face (an O-ring): its only keypoints are on
    # the ring's axis. The centre of its cross-section circle (the seam of the face) is a
    # point inside the material: with the pointer near it the O-ring was joined off the axis.
    ring = face.Surface if face.Surface.TypeId == RING else None
    out = []
    for snap in snaps:
        kind = snap["kind"]
        if ghosts and kind in ("vertex", "midpoint") and _point_key(snap["point"]) in ghosts:
            continue
        if ring is not None and kind == "circle" and _off_axis(ring, snap["point"]) > 1e-6:
            continue
        if kind == "loop":
            snap = _true_loop(shape, snap)
        out.append(snap)
    return out or snaps


def _true_loop(shape, snap):
    """A hole's centre (the centre of area of its outline on the face) put on the hole's
    axis when the hole is round but its outline is not quite: a modelled thread runs out
    through the rim and pulls the centre of area off the axis (0.37 mm on the book's pizza
    cutter bolt hole). Round = every arc of the outline is of one circle, it has no straight
    side, and that circle's centre is near the centre of area."""
    loop = snap.get("loop") or {}
    try:
        face = shape.getElement(loop.get("face") or "")
        first = shape.getElement(loop.get("edge") or "")
        wire = None
        for candidate in face.Wires:
            if any(e.isSame(first) for e in candidate.Edges):
                wire = candidate
                break
        if wire is None:
            return snap
        centre = radius = None
        other = False
        for edge in wire.Edges:
            kind = edge.Curve.TypeId
            if kind == "Part::GeomCircle":
                c, r = App.Vector(edge.Curve.Center), float(edge.Curve.Radius)
                if centre is None:
                    centre, radius = c, r
                elif (c - centre).Length > 1e-6 or abs(r - radius) > 1e-6:
                    return snap  # arcs of different circles (a slot): the centre of area
            elif kind in ("Part::GeomLine", "Part::GeomLineSegment") or edge_kind.is_straight(edge):
                return snap
            else:
                other = True
        if centre is None or not other:
            return snap  # a plain circle is its own centre already
        normal = App.Vector(*loop["n"])
        on_face = App.Vector(snap["point"])
        centre = centre - normal * (centre - on_face).dot(normal)  # in the face's plane
        if (centre - on_face).Length > 0.5 * max(radius, 1e-9):
            return snap
        return dict(snap, point=centre)
    except Exception:
        return snap


HOLE_KINDS = ("loop", "hole_top", "hole_mid", "hole_bottom")
NEAR = 48  # a face with more snaps than this (VEX metal) offers those around the pointer


class Candidates(list):
    """snap_candidates' result: `partial` when only the snaps around `anchor` (a global
    point) were kept, `reach` how far from it they go."""

    partial = False
    anchor = None
    reach = 0.0


def _find_snap(shape, element, kind, at, record=None):
    """The snap of `kind` sitting on `at` among the element's snaps; a hole's centre is
    checked against the hole the record remembers and, when the element's names moved on
    (an edit renumbered the faces and edges), found again by where it is, its size and
    its direction. None when there is no such snap."""
    snaps = _shape_snaps(shape, element) if element else []
    chosen = None
    for s in snaps:
        if s["kind"] == kind and s["at"] == at:
            chosen = s
            break
    if kind in HOLE_KINDS and record and record.get("loop"):
        from . import hole_snaps, hole_snaps_core

        if chosen is None or not hole_snaps_core.same_loop(
            record["loop"], chosen.get("loop") or {}
        ):
            found = hole_snaps.refind(shape, record)
            if found is None:
                found = hole_snaps.stored_snap(record, shape)
                if found is not None:
                    log("a joint's hole is gone: it stays where the hole was")
            elif found.get("kind") == "loop":
                found = _true_loop(shape, found)
            chosen = found
    return chosen


def _frame_from(point, z, hint):
    """A core frame from a point, a Z direction (None: like the component's axes) and an X
    hint, all in one coordinate system."""
    if z is None:
        return core.frame(_tuple(point))
    try:
        rot = core.rot_from_z(_tuple(z), None if hint is None else _tuple(hint))
    except core.JointError:
        rot = core.IDENTITY
    return (_tuple(point), rot)


def snap_candidates(pick):
    """Fusion's snap points for the element under the mouse, in global coordinates:
    [{"kind", "at", "point" (App.Vector), "frame" (App.Placement)}], the first the one a
    joint origin takes when the mouse is on none in particular (the centre). A face with
    very many (a VEX plate: thousands of corners and edge middles) gives its centre and the
    NEAR ones nearest the picked point (`partial`)."""
    if pick.is_datum():
        plc = global_of(pick.ref)
        return Candidates(
            [{"kind": "origin", "at": "", "point": App.Vector(plc.Base), "frame": plc}]
        )
    if not pick.element:
        return Candidates()
    try:
        shape, to_local = geometry(pick.obj)
    except Exception:
        return Candidates()
    G = global_of(pick.ref)
    to_global = G * to_local
    snaps = _shape_snaps(shape, pick.element)
    out = Candidates()
    if len(snaps) > NEAR and pick.point is not None:
        target = to_global.inverse().multVec(pick.point)
        order = sorted(range(1, len(snaps)), key=lambda i: (snaps[i]["point"] - target).Length)
        kept = order[: NEAR - 1]
        out.partial = True
        out.anchor = App.Vector(pick.point)
        out.reach = (snaps[kept[-1]]["point"] - target).Length if kept else 0.0
        snaps = [snaps[0]] + [snaps[i] for i in sorted(kept)]
    from . import hole_snaps_core

    radii = [float((s.get("loop") or {}).get("r", 0.0) or s.get("reach", 0.0)) for s in snaps]
    keep, reach = hole_snaps_core.dedupe_with_reach(
        [_tuple(s["point"]) for s in snaps], radii, 1e-7
    )
    for i in keep:
        snap = snaps[i]
        plc = to_global * from_frame(_frame_from(snap["point"], snap["z"], snap["hint"]))
        found = {
            "kind": snap["kind"],
            "at": snap["at"],
            "point": App.Vector(plc.Base),
            "frame": plc,
            "oriented": snap["z"] is not None,  # a bare corner has no direction
        }
        if snap.get("loop"):
            found["loop"] = snap["loop"]
        if reach.get(i):
            # how far the hole reaches around its centre (the hover takes it from there); a
            # face's centre that is also a hole's centre (a gear's square bore) reaches as far
            found["radius"] = reach[i]
        out.append(found)
    return out


def nearest_snap(candidates, point):
    if not candidates:
        return None
    if point is None:
        return candidates[0]
    index = core.nearest([_tuple(c["point"]) for c in candidates], _tuple(point))
    return candidates[index]


def snap_record(pick, snap):
    """What a joint stores about one side: enough to find the place again on new geometry
    (the element, the snap kind, the shape element the snap sits on; for the Between Two
    Faces and Two Edge Intersection modes, the faces / edges as well)."""
    if snap.get("record"):
        return _with_places(dict(snap["record"]), pick)
    record = {"kind": snap["kind"], "element": pick.element, "at": snap.get("at", "")}
    if snap.get("loop") and snap["kind"] in HOLE_KINDS:
        record["loop"] = _json_ready(snap["loop"])  # finds the same hole after an edit
    try:
        # where the snap is on the shape: finds the same corner or edge middle again when
        # an edit numbers the face's edges anew (the snap's own "at" is then another one)
        if snap.get("point") is not None and pick.element:
            _shape, to_local = geometry(pick.obj)
            to_shape = (global_of(pick.ref) * to_local).inverse()
            record["p"] = list(_tuple(to_shape.multVec(App.Vector(snap["point"]))))
    except Exception:
        pass
    return _with_places(record, pick)


def _with_places(record, pick):
    """`record` with the place and shape of its elements, from the first moment on: a step added
    to the part before anything else had looked at the joint numbered the edges anew, and the
    joint went to the edge that got the number (2026-12-23)."""
    if record.get("kind") in ("asbuilt", "origin") or record.get("sigs"):
        return record
    try:
        shape, _to_local = geometry(pick.obj)
        sigs = {name: made_signature(pick.obj, shape, name) for name in _record_elements(record)}
        sigs = {name: sig for name, sig in sigs.items() if sig is not None}
        if sigs:
            record["sigs"], record["count"] = sigs, _counts(shape)
            if pick.obj.TypeId != "PartDesign::Body":
                record["own"] = True
    except Exception:
        pass
    return record


def _snap_of_record(shape, element, record):
    """The snap of `element` a stored record means: the one of its kind on its `at`, else
    (an edit numbered the edges anew) the one of its kind nearest where it was ("p"). None
    when the element has no such snap."""
    kind = record.get("kind")
    if not record.get("p") or kind in HOLE_KINDS:
        return _find_snap(shape, element, kind, record.get("at", ""), record)
    same = [x for x in (_shape_snaps(shape, element) if element else []) if x["kind"] == kind]
    where = App.Vector(*record["p"])
    near = min(same, key=lambda x: (x["point"] - where).Length) if same else None
    if near is not None and (near["point"] - where).Length <= 1e-6:
        return near  # right where it was, whatever its edge is called now
    chosen = _find_snap(shape, element, kind, record.get("at", ""), record)
    return chosen if chosen is not None else near


def _remember_snap(shape, record):
    """Keep a simple snap's `at` and place ("p") in line with the shape as it is now.
    True when the record changed."""
    kind = record.get("kind")
    element = record.get("element", "")
    if kind in ("asbuilt", "origin", "twofaces", "twoedges", None) or not element:
        return False
    if kind in HOLE_KINDS:
        return False
    chosen = _snap_of_record(shape, element, record)
    if chosen is None:
        return False
    changed = False
    place = list(_tuple(chosen["point"]))
    old = record.get("p")
    if not old or max(abs(a - b) for a, b in zip(old, place)) > 1e-9:
        record["p"] = place
        changed = True
    if chosen.get("at", "") != record.get("at", ""):
        record["at"] = chosen.get("at", "")
        changed = True
    return changed


def _json_ready(value):
    """A JSON-ready copy (tuples and vectors as lists)."""
    if isinstance(value, dict):
        return {k: _json_ready(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(v) for v in value]
    if isinstance(value, App.Vector):
        return [value.x, value.y, value.z]
    return value


# -- references that follow the geometry -------------------------------------------------------
# A joint names its elements as FreeCAD numbers them on the body as it is ("Face6"). A later
# step on that body (a fillet, Luca 2026-10-26) numbers them anew: FreeCAD marks the reference
# lost ("?Face6") and the joint fails, or another face takes the number and the component
# jumps. Fusion finds the same face again. So each side keeps, per element, where it lies and
# how (its signature, in the shape's own coordinates), and repair_references finds the element
# there again on the new shape.
SIG_TOL = 1e-4


def _vec(values):
    return App.Vector(*values)


def _face_point(face):
    """A point that lies on the face (its centre of mass can be in a hole of it)."""
    centre = face.CenterOfMass
    try:
        u, v = face.Surface.parameter(centre)
        on = face.valueAt(u, v)
        if face.isInside(on, 1e-6, True):
            return on
        u0, u1, v0, v1 = face.ParameterRange
        for i in range(1, 6):
            for k in range(1, 6):
                p = face.valueAt(u0 + (u1 - u0) * i / 6.0, v0 + (v1 - v0) * k / 6.0)
                if face.isInside(p, 1e-6, True):
                    return p
    except Exception:
        pass
    return centre


def element_signature(shape, element):
    """{"type", ...}: where `element` of `shape` lies and how, or None."""
    try:
        el = shape.getElement(element)
    except Exception:
        return None
    kind = element.rstrip("0123456789")
    try:
        if kind == "Face":
            point = _face_point(el)
            u, v = el.Surface.parameter(point)
            sig = {
                "type": "Face",
                "surface": el.Surface.TypeId,
                "point": list(_tuple(point)),
                "normal": list(_tuple(el.normalAt(u, v))),
            }
            if el.Surface.TypeId in ("Part::GeomCylinder", "Part::GeomCone"):
                sig["axis"] = list(_tuple(el.Surface.Axis))
                sig["centre"] = list(_tuple(el.Surface.Center))
                if el.Surface.TypeId == "Part::GeomCylinder":
                    sig["radius"] = float(el.Surface.Radius)
            return sig
        if kind == "Edge":
            mid = el.valueAt(0.5 * (el.FirstParameter + el.LastParameter))
            sig = {"type": "Edge", "curve": el.Curve.TypeId, "point": list(_tuple(mid))}
            if _is_circle(el):
                sig["centre"] = list(_tuple(el.Curve.Center))
                sig["axis"] = list(_tuple(el.Curve.Axis))
                sig["radius"] = float(el.Curve.Radius)
            else:
                middle = 0.5 * (el.FirstParameter + el.LastParameter)
                sig["dir"] = list(_tuple(el.tangentAt(middle)))
            return sig
        if kind == "Vertex":
            sig = {"type": "Vertex", "point": list(_tuple(el.Point))}
            normals = _corner_normals(shape, el)
            return dict(sig, corner=normals) if len(normals) >= 3 else sig
    except Exception:
        return None
    return None


def made_signature(obj, shape, element):
    """element_signature() of an element of `obj`, and what made it (refind.made_note): so that another
    face that happens to be the most alike is not taken for it."""
    sig = element_signature(shape, element)
    if sig is not None:
        try:
            from . import refind

            note = refind.made_note(obj, element)
            if note:
                sig["made"] = note
        except Exception:
            pass
    return sig


def _made_otherwise(obj, name, sig):
    from . import refind

    try:
        return obj is not None and refind.made_otherwise(obj, name, sig.get("made"))
    except Exception:
        return False


def _fits(shape, element, sig):
    """True when `element` of `shape` is the one `sig` describes (a face may have grown or
    shrunk: a later step trimmed it, but it stays in its place and faces the same way)."""
    import Part

    other = element_signature(shape, element)
    if other is None or sig is None or other["type"] != sig["type"]:
        return False
    try:
        el = shape.getElement(element)
        point = _vec(sig["point"])
        if sig["type"] == "Face":
            if other["surface"] != sig["surface"]:
                return False
            if el.distToShape(Part.Vertex(point))[0] > SIG_TOL:
                return False
            if sig["surface"] == "Part::GeomPlane":
                return _vec(other["normal"]).dot(_vec(sig["normal"])) > 1.0 - 1e-6
            return True
        if sig["type"] == "Edge":
            if other["curve"] != sig["curve"]:
                return False
            if "radius" in sig:
                return (
                    (_vec(other.get("centre", (0, 0, 0))) - _vec(sig["centre"])).Length <= SIG_TOL
                    and abs(other.get("radius", 0.0) - sig["radius"]) <= SIG_TOL
                    and abs(_vec(other["axis"]).dot(_vec(sig["axis"]))) > 1.0 - 1e-6
                )
            if el.distToShape(Part.Vertex(point))[0] > SIG_TOL:
                return False
            if "dir" in sig and "dir" in other:
                return abs(_vec(other["dir"]).dot(_vec(sig["dir"]))) > 1.0 - 1e-6
            return True
        return (_vec(other["point"]) - point).Length <= SIG_TOL
    except Exception:
        return False


def find_element(shape, sig):
    """The name of the element of `shape` that `sig` describes, or None."""
    if not sig:
        return None
    kind = sig.get("type")
    items = {"Face": shape.Faces, "Edge": shape.Edges, "Vertex": shape.Vertexes}.get(kind, [])
    for i in range(1, len(items) + 1):
        name = "%s%d" % (kind, i)
        if _fits(shape, name, sig):
            return name
    return None


# How alike an element must be to be taken for the one a joint was made on after an edit
# changed it (a fillet shortened the edge, a dimension moved the face): the same kind of
# surface or curve, facing or running about the same way, about the same size if round, and
# no farther from where it was than a quarter of the part's size. The same rule the other
# features' picks follow (picks.py / curves.refind).
ALIKE_DOT = 0.9
ALIKE_REACH = 0.25
ALIKE_RADIUS = 0.34


def likeness(shape, element, sig, size=None):
    """How far `element` of `shape` is from what `sig` describes (a distance in mm, smaller
    is more alike), or None when it is not the same sort of thing at all."""
    import Part

    other = element_signature(shape, element)
    if other is None or not sig or other["type"] != sig.get("type"):
        return None
    try:
        if size is None:
            size = max(float(shape.BoundBox.DiagonalLength), 1e-6)
        reach = ALIKE_REACH * size
        el = shape.getElement(element)
        point = _vec(sig["point"])
        if sig["type"] == "Vertex":
            d = (_vec(other["point"]) - point).Length
            return d if d <= reach else None
        if sig["type"] == "Face":
            if other["surface"] != sig["surface"]:
                return None
            if sig["surface"] == "Part::GeomPlane":
                if _vec(other["normal"]).dot(_vec(sig["normal"])) < ALIKE_DOT:
                    return None
            penalty = 0.0
            if "axis" in sig and "axis" in other:
                if abs(_vec(other["axis"]).dot(_vec(sig["axis"]))) < ALIKE_DOT:
                    return None
                if "radius" in sig and "radius" in other:
                    off = abs(other["radius"] - sig["radius"])
                    if off > ALIKE_RADIUS * max(sig["radius"], 1e-9):
                        return None
                    penalty = off
            d = el.distToShape(Part.Vertex(point))[0]
            return d + penalty if d <= reach else None
        if other["curve"] != sig["curve"]:
            return None
        if "radius" in sig:
            if abs(_vec(other["axis"]).dot(_vec(sig["axis"]))) < ALIKE_DOT:
                return None
            off = abs(other.get("radius", 0.0) - sig["radius"])
            if off > ALIKE_RADIUS * max(sig["radius"], 1e-9):
                return None
            d = (_vec(other["centre"]) - _vec(sig["centre"])).Length
            # (a joint is on its centre: of the two rims a bevel makes of one, the one there. Told
            # apart by neither, one joint of a linkage went 0.5 mm in, 2026-12-23)
            return d + 0.25 * off if d <= reach else None
        if "dir" in sig and "dir" in other:
            if abs(_vec(other["dir"]).dot(_vec(sig["dir"]))) < ALIKE_DOT:
                return None
        d = el.distToShape(Part.Vertex(point))[0]
        return d if d <= reach else None
    except Exception:
        return None


def _same_kind(shape, element, sig):
    """True when `element` is the same kind of thing `sig` describes (a flat face, a round
    edge...): a name FreeCAD kept through an edit that now names another kind of element
    names another element."""
    other = element_signature(shape, element)
    if other is None or not sig or other.get("type") != sig.get("type"):
        return False
    return other.get("surface") == sig.get("surface") and other.get("curve") == sig.get("curve")


def _counts(shape):
    return [len(shape.Faces), len(shape.Edges), len(shape.Vertexes)]


def _same_way(shape, element, sig):
    """True when `element` faces (or runs) the way `sig` says, as well as being its kind."""
    if not _same_kind(shape, element, sig):
        return False
    other = element_signature(shape, element) or {}
    for key in ("normal", "axis", "dir"):
        if key in sig and key in other:
            dot = _vec(other[key]).dot(_vec(sig[key]))
            if (dot if key == "normal" else abs(dot)) < ALIKE_DOT:
                return False
    return True


def _corner_normals(shape, vertex):
    """The normals of the flat faces that meet at a corner, in a fixed order."""
    import Part

    found = []
    for face in shape.ancestorsOfType(vertex, Part.Face):
        if face.Surface.TypeId == "Part::GeomPlane":
            found.append([round(c, 4) + 0.0 for c in _tuple(face.normalAt(0.0, 0.0))])
    return sorted(found)


def _same_corner(shape, element, sig):
    """True when `element` is a corner between flat faces that look the same ways as those at
    the one `sig` describes."""
    normals = sig.get("corner") or []
    if len(normals) < 3 or sig.get("type") != "Vertex":
        return False
    return (element_signature(shape, element) or {}).get("corner") == normals


def find_alike(shape, sig, obj=None):
    """The element of `shape` most like what `sig` describes (likeness), or None, also when
    another one is about as alike (refind.clear_best: the joint then says its reference is
    lost, "pick it again", rather than jump onto the wrong face). `obj`: whose shape it is; its elements
    that are known to be made by something else are left out."""
    from . import refind

    if not sig:
        return None
    kind = sig.get("type")
    items = {"Face": shape.Faces, "Edge": shape.Edges, "Vertex": shape.Vertexes}.get(kind, [])
    try:
        size = max(float(shape.BoundBox.DiagonalLength), 1e-6)
    except Exception:
        size = None
    scored = []
    for i in range(1, len(items) + 1):
        name = "%s%d" % (kind, i)
        score = likeness(shape, name, sig, size)
        if score is not None and not _made_otherwise(obj, name, sig):
            scored.append((score, name))
    return refind.clear_best(_one_per_axis(shape, scored))


AXIS_TOL = 1e-3  # (mm) round elements whose axes are this close share one axis line


def _axis_line(shape, name):
    """(a point, direction) of the axis of a round element (a circle, a cylinder, a cone),
    or None."""
    sig = element_signature(shape, name)
    if not sig or "axis" not in sig or "centre" not in sig:
        return None
    return _vec(sig["centre"]), _vec(sig["axis"])


def _same_line(one, other):
    (c1, a1), (c2, a2) = one, other
    if abs(a1.dot(a2)) < 1.0 - 1e-6:
        return False
    off = c2 - c1
    return (off - a1 * off.dot(a1)).Length <= AXIS_TOL


def _one_per_axis(shape, scored):
    """[(score, name)] with only the most alike of the round elements on one axis line: the
    rims of one hole or one counterbore are one place, not rivals, so refind.clear_best weighs
    places (two holes, two faces) against each other. Without this a hole moved 6.7 mm in a
    10 mm plate lost its screw's joint: its top rim 6.7 mm away, its counterbore floor 7.5."""
    kept, lines = [], []
    for score, name in sorted(scored, key=lambda pair: pair[0]):
        try:
            line = _axis_line(shape, name)
        except Exception:
            line = None
        if line is not None:
            if any(_same_line(line, other) for other in lines):
                continue
            lines.append(line)
        kept.append((score, name))
    return kept


def _record_elements(record):
    names = []
    for name in (
        [record.get("element", "")]
        + list(record.get("faces") or [])
        + list(record.get("edges") or [])
    ):
        if name and name not in names:
            names.append(name)
    return names


def _owner_and_path(ref):
    """(the object whose shape holds the referenced element, the sub path before the
    element) of a joint reference, also when the element itself is lost ("?Face6")."""
    part = ref[0]
    subs = list(ref[1]) if len(ref) > 1 else []
    sub = subs[0] if subs else ""
    path = sub[: len(sub) - len(element_name(sub))]
    obj = part
    for name in [n for n in path.split(".") if n]:
        child = part.Document.getObject(name)
        if child is None:
            return None, path
        if child.isDerivedFrom("PartDesign::Feature"):
            continue
        obj = child
    return obj, path


def _own_reference(joint, index):
    """A side that keeps its place on its component, and names an element that is not in that
    component (until 2026-12-22: the original's, for a copy of a sub-assembly), names one that is,
    its joint origin where it stands. True when the reference changed."""
    prop = "Reference1" if index == 0 else "Reference2"
    key = PROPS["snap1" if index == 0 else "snap2"]
    ref = getattr(joint, prop, None)
    if not ref or ref[0] is None or ref[0].TypeId != "App::Part":
        return False
    record = _json(joint, key)
    if record.get("kind") != "asbuilt":
        return False
    first = ref[0].Document.getObject((ref[1][0] if ref[1] else "").split(".")[0])
    if first is None or part_within(first, ref[0]):
        return False
    frame = jcs_global(joint, index)
    new = any_element_ref(ref[0])
    record["local"] = _plc_list(global_of(new).inverse() * frame)
    record["frame"] = _plc_list(frame)
    _set_json(joint, key, record)
    setattr(joint, prop, new)
    log("joint %s: tied to %s itself now, not to its original" % (joint.Label, ref[0].Label))
    return True


def _repair_as_built(joint, index):
    """A side that keeps its place on its component only needs some element of it to name
    (FreeCAD wants one in every reference): when the one it names is gone (its "Vertex1"
    went with an edit), it names another. True when the reference changed."""
    prop = "Reference1" if index == 0 else "Reference2"
    key = PROPS["snap1" if index == 0 else "snap2"]
    if _own_reference(joint, index):
        return True
    ref = getattr(joint, prop, None)
    obj, path = _owner_and_path(ref)
    if obj is None:
        return False
    subs = list(ref[1])
    name = element_name(subs[0]) if subs else ""
    try:
        shape = obj.Shape
        if shape.isNull():
            return False
        if name and not name.startswith("?"):
            try:
                if shape.getElement(name) is not None:
                    return False
            except Exception:
                pass
    except Exception:
        return False
    record = _json(joint, key)
    if not record.get("local"):
        # the joint origin as it last stood on this component (the stored placement)
        record["local"] = _plc_list(joint.Placement1 if index == 0 else joint.Placement2)
        _set_json(joint, key, record)
    wanted = "Face" if getattr(joint, "JointType", "") == "Distance" else "Vertex"
    new = None
    if wanted == "Face":
        for i, face in enumerate(shape.Faces):
            if face.Surface.TypeId == "Part::GeomPlane":
                new = "Face%d" % (i + 1)
                break
    if new is None and shape.Vertexes:
        new = "Vertex1"
    if new is None or new == name:
        return False
    setattr(joint, prop, [ref[0], [path + new for _s in subs] or [path + new, path + new]])
    log("joint %s: its reference on %s names %s now" % (joint.Label, obj.Label, new))
    return True


_SOUND = {}  # (design, joint, side) -> (the shape, the reference, the record) found in order


def _in_order(joint, index):
    """What repair_side looked at, when nothing of it changed since it last found the side in
    order (None otherwise), and the key and state to remember. (After every change of a design
    each side of each joint was measured anew: 0.8 s in an assembly of 50 joints.)"""
    prop = "Reference1" if index == 0 else "Reference2"
    ref = getattr(joint, prop, None)
    if not ref:
        return False, None, None
    obj, _path_down = _owner_and_path(ref)
    if obj is None:
        return False, None, None
    shape, _to_local = geometry(obj)
    text = getattr(joint, PROPS["snap1" if index == 0 else "snap2"], "")
    key = (joint.Document.Name, joint.Name, index)
    now = (shape, (obj.Name, tuple(ref[1])), text)
    old = _SOUND.get(key)
    same = old is not None and old[1:] == now[1:] and old[0].isEqual(shape)
    return same, key, now


def forget_order(doc_names):
    """Drop what is remembered of designs that are closed (`doc_names`: the open ones)."""
    for key in [k for k in _SOUND if k[0] not in doc_names]:
        del _SOUND[key]


def repair_side(joint, index):
    """_repair_side, unless the side was in order and neither its shape, its reference nor its
    record changed since."""
    try:
        same, key, _now = _in_order(joint, index)
    except Exception:
        same, key = False, None
    if same:
        return False
    moved = _repair_side(joint, index)
    if key is not None:
        _SOUND.pop(key, None)
        if not moved:
            try:
                _same, key, now = _in_order(joint, index)
                record = _json(joint, PROPS["snap1" if index == 0 else "snap2"])
                if key is not None and not now[0].isNull() and not record.get("lost"):
                    _SOUND[key] = now
            except Exception:
                pass
    return moved


def _followed(shape, name):
    """True when FreeCAD follows this element by a name of its own, through its body's history."""
    try:
        text = shape.getElementMappedName(name)
        return isinstance(text, str) and text not in ("", name) and not text.startswith("?")
    except Exception:
        return False


def _told(shape, record, subs, sigs):
    """{the element the side was made on: the one FreeCAD followed it to}, when the reference names
    another element now than the record does and nothing stands where that one was. The record's own
    name is another element's by then: looked for by place, the pin in the top of a hole went to its
    bottom when a linked part came back thicker, without a word (2026-12-23)."""
    old = record.get("element", "")
    new = element_name(subs[0]) if subs else ""
    if not old or not new or new == old or new in sigs or old not in sigs:
        return {}
    if not _followed(shape, new) or not _same_kind(shape, new, sigs[old]):
        return {}
    there = find_element(shape, sigs[old])
    if there not in (None, new) and not taken_over.knows(shape, new):
        return {}
    return {old: new}


def _repair_side(joint, index):
    """Make one side of a joint name the elements it was made on, on the shape as it is now
    (see above), and remember where they are now for the next edit. An element whose name
    is lost, or now belongs to something else, is looked for where it was: exactly, then
    the most alike (find_alike). True when the reference was changed."""
    from . import picks

    prop = "Reference1" if index == 0 else "Reference2"
    key = PROPS["snap1" if index == 0 else "snap2"]
    ref = getattr(joint, prop, None)
    record = _json(joint, key)
    if not ref or record.get("kind") == "origin":
        return False
    if record.get("kind") == "asbuilt":
        return _repair_as_built(joint, index)
    obj, path = _owner_and_path(ref)
    if obj is None or picks.half_built(obj):
        return False
    try:
        shape, _to_local = geometry(obj)
        if shape.isNull():
            return False
    except Exception:
        return False
    sigs = dict(record.get("sigs") or {})
    if (
        obj.TypeId != "PartDesign::Body"
        and not record.get("own")
        and not any("?" in (sub or "") for sub in ref[1])
    ):
        # kept before 2026-12-21 for a loose solid: places in the design, not on the solid
        # (see geometry): they say nothing once it moved, so they are taken again
        sigs, record["own"] = {}, True
        record.pop("p", None)
    subs = list(ref[1])
    wanted = _record_elements(record)
    # (FreeCAD writes another number to a name it lost, "?Face3" for what was Face5: the record knows)
    strange = {
        element_name(sub).lstrip("?")
        for sub in subs
        if "?" in (sub or "") and element_name(sub).lstrip("?") not in wanted
    }
    # (a Planar joint names a flat face beside the element it was picked on: that is in "sigs" only)
    beside = [name for name in sigs if name not in wanted] if strange else []
    wanted += beside
    for sub in subs:
        name = element_name(sub).lstrip("?")
        if name and name not in wanted:
            wanted.append(name)
    rename, changed, gone = _told(shape, record, subs, sigs), False, False
    # a part with as many faces, edges and corners as before is the same part with other sizes:
    # its elements kept their names (a primitive box has no history FreeCAD follows: made
    # twice as high, its top face was "gone" and the joint on it lost)
    counts = _counts(shape)
    same_count = record.get("count") == counts
    for name in wanted:
        if name in rename:
            continue
        sig = sigs.get(name)
        lost = any(element_name(s) == "?" + name for s in subs)
        if sig is None:
            # an element named before signatures were kept: its own place now, while it is
            # still found (a lost one cannot be told without it)
            if not lost:
                sig = made_signature(obj, shape, name)
                if sig is not None:
                    sigs[name] = sig
                    changed = True
            continue
        if not lost and _fits(shape, name, sig):
            continue
        found = find_element(shape, sig)
        if found is None:
            if not lost and (
                likeness(shape, name, sig) is not None
                or (_followed(shape, name) and _same_kind(shape, name, sig))
                or (same_count and _same_way(shape, name, sig))
            ):
                # the same element, changed by an edit: FreeCAD kept its name (it follows
                # the names through the body's history), or it still looks like itself.
                # Where it is now is what the next edit is compared with
                fresh = made_signature(obj, shape, name)
                if fresh is not None and fresh != sig:
                    sigs[name] = fresh
                    changed = True
                continue
            found = find_alike(shape, sig, obj)
        if found is None and lost and same_count and _same_corner(shape, name, sig):
            found = name  # (a corner a resize moved far: FreeCAD lost its name, 2026-12-23)
        if found is None:
            # gone for good, or its name now belongs to something else: the joint says so
            # (note_lost) and stays where it is, rather than jump onto another face
            gone = True
            continue
        if found == name and not lost:
            continue
        rename[name] = found
    if not gone and not same_count:
        record["count"] = counts
        changed = True
    if bool(record.get("lost")) != gone:
        if gone:
            record["lost"] = True
        else:
            record.pop("lost", None)
        changed = True
    strange -= set(rename)
    if rename or (strange and not gone):
        for old, new in rename.items():
            sigs[new] = made_signature(obj, shape, new) or sigs.get(old)
            if new != old:
                sigs.pop(old, None)
        record["element"] = rename.get(record.get("element", ""), record.get("element", ""))
        for list_key in ("faces", "edges"):
            if record.get(list_key):
                record[list_key] = [rename.get(n, n) for n in record[list_key]]
        own = [rename.get(name, name) for name in beside] or _record_elements(record)
        new_subs = []
        for sub in subs:
            name = element_name(sub).lstrip("?")
            if name in strange:
                new_subs.append(path + own[0] if own else sub)
            else:
                new_subs.append(path + rename.get(name, name))
        log(
            "joint %s: %s found again on %s (%s)"
            % (joint.Label, ", ".join(rename), obj.Label, ", ".join(rename.values()))
        )
        record["sigs"] = sigs
        _remember_snap(shape, record)
        _set_json(joint, key, record)
        setattr(joint, prop, [ref[0], new_subs])
        return True
    if not any(element_name(x).startswith("?") for x in subs) and _remember_snap(shape, record):
        changed = True
    if changed:
        record["sigs"] = sigs
        _set_json(joint, key, record)
    return False


def repair_references(doc, skip=None):
    """repair_side on both sides of every joint that is not rolled back; the joints whose
    references moved. `skip`: a joint left alone (the one an open dialog edits)."""
    fixed = []
    forget_order(App.listDocuments())
    links = [o for o in _python_objects(doc) if getattr(o, PROPS["role"], "") == MEMBER_ROLE]
    for joint in joints(doc) + links:
        try:
            if joint is skip or getattr(joint, "Suppressed", False) or rolled_back(joint):
                continue
            moved = False
            for index in (0, 1):
                if repair_side(joint, index):
                    moved = True
            if not lost_reference(joint):
                freeze_as_built(joint)
            if moved and lost_reference(joint):
                continue  # still lost somewhere: leave its helper alone
            if moved:
                fixed.append(joint)
                if is_joint(joint):
                    sync_helper(joint)
        except Exception as exc:
            warn("joint %s: references not repaired: %s" % (getattr(joint, "Label", "?"), exc))
    return fixed


WARNING_PROP = "Fission180Warning"  # timeline_ops.WARNING: the step's yellow note


def lost_text(joint, as_built=False):
    """What a joint with a lost reference says (the timeline's note, the dialogs; as_built:
    in the As-Built Joint dialog)."""
    sides = []
    for index, ref in enumerate((joint.Reference1, joint.Reference2)):
        try:
            if ref and lost_side(joint, index):
                sides.append(ref[0].Label)
        except Exception:
            continue
    if as_built and sides:
        return tr(
            "{joint} lost the face or edge it was made on (on {components}): a later change removed it. Its "
            "components stay where they are. Click its position again (a snap point on one of the two "
            "components).",
            joint=joint.Label,
            components=core.and_list(sides),
        )
    if as_built:
        return tr(
            "{joint} lost the face or edge it was made on (on a component): a later change removed it. Its "
            "components stay where they are. Click its position again (a snap point on one of the two "
            "components).",
            joint=joint.Label,
        )
    if sides:
        return tr(
            "{joint} lost the face or edge it was made on (on {components}): a later change removed it. Its "
            "components stay where they are. Right-click it > Edit Joint and pick that side again.",
            joint=joint.Label,
            components=core.and_list(sides),
        )
    return tr(
        "{joint} lost the face or edge it was made on (on a component): a later change removed it. Its "
        "components stay where they are. Right-click it > Edit Joint and pick that side again.",
        joint=joint.Label,
    )


def note_lost(doc):
    """Say on each joint step whose reference is lost that it is (the timeline shows the
    note in yellow), and take the note away once the reference is found or picked again.
    Returns the joints that are lost now."""
    lost = []
    for joint in joints(doc):
        try:
            text = ""
            if (
                not getattr(joint, "Suppressed", False)
                and not rolled_back(joint)
                and lost_reference(joint)
            ):
                text = lost_text(joint)
                lost.append(joint)
            if text or WARNING_PROP in joint.PropertiesList:
                bodies.add_prop(joint, "App::PropertyString", WARNING_PROP, "Fission180")
                if getattr(joint, WARNING_PROP) != text:
                    setattr(joint, WARNING_PROP, text)
        except Exception as exc:
            warn("joint %s: %s" % (getattr(joint, "Label", "?"), exc))
    return lost


# -- position modes: Between Two Faces, Two Edge Intersection -------------------------------------
def _plane_of(shape, element):
    face = shape.getElement(element) if element.startswith("Face") else None
    if face is None or not flat_faces.flat(face):
        raise JointError(tr("Between Two Faces needs flat faces: pick a flat face."))
    centre = face.CenterOfMass
    u, v = face.Surface.parameter(centre)
    return centre, face.normalAt(u, v)


def _line_of(shape, element, toward=None):
    """(point, direction) of an edge's line; an arc gives its tangent at the end nearer
    `toward` (Fusion's Two Edge Intersection is often used on rounded corners)."""
    edge = shape.getElement(element) if element.startswith("Edge") else None
    if edge is None:
        raise JointError(tr("Two Edge Intersection needs two edges: pick an edge."))
    kind = edge_kind.type_id(edge)
    if kind == "Part::GeomLine" or kind == "Part::GeomLineSegment":
        a = edge.valueAt(edge.FirstParameter)
        b = edge.valueAt(edge.LastParameter)
        return a, b - a
    if kind in ("Part::GeomCircle", "Part::GeomEllipse", "Part::GeomBSplineCurve"):
        ends = (edge.FirstParameter, edge.LastParameter)
        if toward is not None:
            ends = sorted(ends, key=lambda t: (edge.valueAt(t) - toward).Length)
        t = ends[0]
        return edge.valueAt(t), edge.tangentAt(t)
    raise JointError(tr("Two Edge Intersection takes straight edges or arcs."))


def _edge_centre(shape, element):
    edge = shape.getElement(element)
    return edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))


def _shared_face_normal(shape, e1, e2):
    """The outward normal of a flat face both edges bound, or None."""
    try:
        a, b = shape.getElement(e1), shape.getElement(e2)
        for face in shape.Faces:
            if not flat_faces.flat(face):
                continue
            names = [x for x in face.Edges]
            if any(x.isSame(a) for x in names) and any(x.isSame(b) for x in names):
                u, v = face.Surface.parameter(face.CenterOfMass)
                return face.normalAt(u, v)
    except Exception:
        pass
    return None


def _chosen_snap(shape, element, kind, at, record=None):
    chosen = _find_snap(shape, element, kind, at, record)
    if chosen is not None:
        return chosen
    snaps = _shape_snaps(shape, element) if element else []
    return snaps[0] if snaps else None


def mode_frame(shape, record):
    """(point, z, x hint) in the shape's coordinates of a Between Two Faces or Two Edge
    Intersection position, from the elements stored in its record."""
    mode = record.get("kind")
    if mode == "twofaces":
        faces = record.get("faces") or []
        if len(faces) != 2:
            raise JointError(tr("Between Two Faces needs two faces."))
        p1, n1 = _plane_of(shape, faces[0])
        p2, n2 = _plane_of(shape, faces[1])
        point, normal = core.midplane(_tuple(p1), _tuple(n1), _tuple(p2), _tuple(n2))
        snap = _chosen_snap(
            shape,
            record.get("element", ""),
            record.get("snap"),
            record.get("at"),
            {"kind": record.get("snap"), "loop": record.get("loop")},
        )
        where = _tuple(snap["point"]) if snap is not None else point
        on_plane = core.project_to_plane(where, point, normal)
        hint = snap["hint"] if snap is not None else None
        return App.Vector(*on_plane), App.Vector(*normal), hint
    if mode == "twoedges":
        edges = record.get("edges") or []
        if len(edges) != 2:
            raise JointError(tr("Two Edge Intersection needs two edges."))
        c1, c2 = _edge_centre(shape, edges[0]), _edge_centre(shape, edges[1])
        a1, d1 = _line_of(shape, edges[0], toward=c2)
        a2, d2 = _line_of(shape, edges[1], toward=c1)
        point, _gap = core.line_intersection(_tuple(a1), _tuple(d1), _tuple(a2), _tuple(d2))
        z = d1.cross(d2)
        if z.Length < 1e-9:
            raise JointError(tr("The two edges are parallel: they never meet. Pick two edges that do."))
        face_normal = _shared_face_normal(shape, edges[0], edges[1])
        if face_normal is not None and z.dot(face_normal) < 0:
            z = z * -1
        return App.Vector(*point), z, d1
    return None


def mode_snap(mode, picks, snap_pick=None, snap=None):
    """The joint origin of a Between Two Faces position (two face picks, then a snap on
    the same body: the snap is brought onto the plane between the faces) or of a Two Edge
    Intersection (two edge picks), as a snap dict the dialogs use like a simple snap."""
    if len(picks) != 2 or any(p is None for p in picks):
        raise JointError(tr("Pick two faces.") if mode == "twofaces" else tr("Pick two edges."))
    first, second = picks
    if first.obj is not second.obj:
        raise JointError(tr("Pick both on one body ({body}).", body=first.obj.Label))
    if first.element == second.element:
        raise JointError(
            tr("Pick two different faces.") if mode == "twofaces" else tr("Pick two different edges.")
        )
    if mode == "twofaces":
        if snap_pick is None or snap is None:
            raise JointError(tr("Pick a snap point: the joint origin goes there, between the faces."))
        if snap_pick.obj is not first.obj:
            raise JointError(
                tr("Pick the snap point on {body}, where the two faces are.", body=first.obj.Label)
            )
        record = {
            "kind": "twofaces",
            "faces": [first.element, second.element],
            "element": snap_pick.element,
            "snap": snap.get("kind"),
            "at": snap.get("at", ""),
        }
        if snap.get("loop"):
            record["loop"] = _json_ready(snap["loop"])
    else:
        record = {"kind": "twoedges", "edges": [first.element, second.element], "element": ""}
    shape, to_local = geometry(first.obj)
    point, z, hint = mode_frame(shape, record)
    local = to_local * from_frame(_frame_from(point, z, hint))
    plc = global_of(first.ref) * local
    return {
        "kind": mode,
        "at": record.get("at", ""),
        "point": App.Vector(plc.Base),
        "frame": plc,
        "oriented": True,
        "record": record,
        "pick": first,
    }


def mode_candidates(face_picks, pick):
    """The snap points of `pick` brought onto the plane between two faces (the hover of a
    Between Two Faces snap): [] when the faces give no plane."""
    try:
        first, second = face_picks
        if pick.obj is not first.obj:
            return []
        out = []
        for c in snap_candidates(pick):
            snap = mode_snap("twofaces", face_picks, pick, c)
            out.append(dict(snap, kind=c["kind"], at=c.get("at", "")))
        return out
    except Exception:
        return []


def as_built_record(plc, ref=None):
    """A side whose place is stored once, where it was (as-built joints, rigid groups):
    `plc` is the joint origin in design coordinates; with `ref` (the side's reference) it is
    also kept relative to the referenced object ("local"), which is what the joint uses from
    then on: the joint origin belongs to its component and goes where the component goes.
    (Until wave 7 only the place in the design was kept and worked out again against the
    component's place at every recompute: a component that had moved since, by a drag, a
    Move or another joint, silently took a new place in the joint, and a rigid group let go
    of its members.)"""
    record = {"kind": "asbuilt", "element": "", "at": "", "frame": _plc_list(plc)}
    if ref is not None:
        record["local"] = _plc_list(global_of(ref).inverse() * plc)
    return record


def freeze_as_built(joint):
    """An as-built side saved before its place was kept relative to its component takes the
    place the joint has now (Placement1 / 2, as last computed). True when a record changed."""
    changed = False
    for index in (0, 1):
        key = PROPS["snap1" if index == 0 else "snap2"]
        record = _json(joint, key)
        if record.get("kind") != "asbuilt" or record.get("local"):
            continue
        ref = joint.Reference1 if index == 0 else joint.Reference2
        if not ref or lost_reference(joint):
            continue
        plc = joint.Placement1 if index == 0 else joint.Placement2
        record["local"] = _plc_list(plc)
        _set_json(joint, key, record)
        changed = True
    return changed


def local_placement(ref, record):
    """Placement1/2 (relative to the referenced object, FreeCAD's convention) for a stored
    snap on the current geometry. An as-built record gives its stored global place."""
    if not record:
        return App.Placement()
    if record.get("turned"):  # (turn_axis_over: its Z the other way)
        return local_placement(ref, dict(record, turned=False)) * from_frame(
            core.flip_frame(core.frame())
        )
    kind = record.get("kind")
    if kind == "asbuilt":
        if record.get("local"):
            return _plc_from_list(record["local"])
        return global_of(ref).inverse() * _plc_from_list(record["frame"])
    if kind == "origin":
        return App.Placement()  # the datum itself is the joint origin
    obj = shape_owner(ref)
    if obj is None:
        return App.Placement()
    try:
        shape, to_local = geometry(obj)
    except Exception:
        return App.Placement()
    if kind in ("twofaces", "twoedges"):
        try:
            point, z, hint = mode_frame(shape, record)
        except Exception as exc:
            warn("joint origin: %s" % exc)
            return App.Placement()
        if record.get("x"):
            hint = to_local.inverse().Rotation.multVec(App.Vector(*record["x"]))
        return to_local * from_frame(_frame_from(point, z, hint))
    element = record.get("element") or element_name(ref[1][0])
    chosen = _snap_of_record(shape, element, record)
    if chosen is None:  # the element changed: fall back to its centre
        snaps = _shape_snaps(shape, element)
        chosen = snaps[0] if snaps else None
    if chosen is None:
        return App.Placement()
    hint = chosen["hint"]
    if record.get("x") and chosen["z"] is not None:
        # the X the joint was made with (keeps the component's heading): stored relative to
        # the object, the snap maths work in the shape's coordinates
        hint = to_local.inverse().Rotation.multVec(App.Vector(*record["x"]))
    z = chosen["z"]
    if record.get("z") and z is not None and (element.startswith("Edge") or kind == "circle"):
        # an edge's own direction is whichever way the kernel made it: the same rim of a
        # rebuilt part can run the other way round, which turned its joint upside down
        if z.dot(to_local.inverse().Rotation.multVec(App.Vector(*record["z"]))) < 0:
            z = z * -1.0
    local = _frame_from(chosen["point"], z, hint)
    return to_local * from_frame(local)


def set_heading(joint, index, x_global):
    """Store, for one side, the X axis (global direction) its joint origin must have, so
    the component keeps the heading it was mated with."""
    ref = joint.Reference1 if index == 0 else joint.Reference2
    key = PROPS["snap1" if index == 0 else "snap2"]
    record = _json(joint, key)
    if record.get("kind") in ("asbuilt", "origin") or not ref:
        return
    local = global_of(ref).Rotation.inverted().multVec(App.Vector(x_global))
    record["x"] = [local.x, local.y, local.z]
    _set_json(joint, key, record)


# -- the joint object ------------------------------------------------------------------------------
def _json(obj, prop, default=None):
    try:
        text = getattr(obj, prop, "") or ""
        return json.loads(text) if text else (default if default is not None else {})
    except Exception:
        return default if default is not None else {}


def _set_json(obj, prop, value):
    text = json.dumps(value, sort_keys=True)
    if getattr(obj, prop, None) != text:
        setattr(obj, prop, text)


def _add_props(joint):
    bodies.add_prop(joint, "App::PropertyString", TYPE_PROP, "Base")
    for key in ("fusion", "snap1", "snap2", "offset", "axes", "rest", "role"):
        bodies.add_prop(joint, "App::PropertyString", PROPS[key], "Fission180")
    # global scope: a rigid group's helpers (in the assembly) link the group at the root
    bodies.add_prop(joint, "App::PropertyLinkGlobal", PROPS["parent"], "Fission180")


# -- joints follow the history marker --------------------------------------------------------------
# A joint is a feature of the timeline, and in Fusion every feature after the history marker
# is rolled back: it does nothing until the marker passes it again. Editing a step rolls the
# marker to it (edit_rollback), so while an early joint is edited the later components are
# not there yet and the later joints have nothing to hold on to. Until wave 7 those joints
# were still solved and checked: "Broken link in Reference1", "the joints cannot all be
# satisfied together", and OK refused in the dialog of the joint being edited (the book
# parity report's bugs 11, 12 and 14). Now a rolled-back joint is left out of everything
# (active_links, the solver, the checks) and says nothing in the Report view.
ROLLS_PROP = "Fission180Rolls"  # timeline_ops.ROLLS: a step outside the bodies that rolls back
MARKER_PROP = "MarkerBefore"  # timeline_ops.MARKER_PROP: the step right after the history marker
_ROLLED = {}  # document name -> frozenset of the names of the rolled-back joint steps
_SOLVER_HIDES = [0]  # > 0 while _only_active switches joints off for FreeCAD's solver


def mark_rolling(obj):
    """Tell the timeline this step (a joint, a rigid group, a motion link) rolls back with
    the history marker, like a component does. Not the hidden helpers: they go by the step
    they serve."""
    try:
        if getattr(obj, PROPS["role"], ""):
            return
        bodies.add_prop(obj, "App::PropertyBool", ROLLS_PROP, "Base")
        if not getattr(obj, ROLLS_PROP):
            setattr(obj, ROLLS_PROP, True)
    except Exception as exc:
        warn("joints: %s" % exc)


def place_step(obj):
    """A joint (rigid group, motion link) made while the timeline is rolled back goes in at
    the history marker, as every new step does in Fusion: after the rolled-back steps the
    marker would switch it off at once (timeline_ops.place_root_step)."""
    try:
        from . import timeline_ops

        timeline_ops.place_root_step(obj)
    except Exception as exc:
        warn("joints: %s" % exc)
    forget_marker(obj.Document)


def forget_marker(doc=None):
    """The history marker (or the list of steps) changed: look again next time."""
    try:
        if doc is None:
            _ROLLED.clear()
        else:
            _ROLLED.pop(doc.Name, None)
    except Exception:
        _ROLLED.clear()


def rolled_back_names(doc):
    """Names of the joint steps (joints, rigid groups, motion links) the history marker
    stands before. Kept until the marker or the steps change (forget_marker)."""
    try:
        name = doc.Name
    except Exception:
        return frozenset()
    found = _ROLLED.get(name)
    if found is None:
        found = frozenset()
        try:
            if any(getattr(o, ROLLS_PROP, False) for o in _python_objects(doc)):
                from . import timeline_ops

                # (at the end, where it nearly always stands, nothing is before it: reading the
                # whole timeline to say so made the first move of every drag wait)
                if not timeline_ops._marker_surely_at_end(doc):
                    tl = timeline_ops.timeline(doc, deps=False)
                    found = frozenset(i.name for i in tl.items if i.state == "rolled_back")
        except Exception as exc:
            warn("joints: could not read the history marker: %s" % exc)
        _ROLLED[name] = found
    return found


def _step_of(obj):
    """The timeline step a joint object belongs to: a hidden helper's joint or rigid group,
    else itself."""
    try:
        if getattr(obj, PROPS["role"], "") in (HELPER_ROLE, MEMBER_ROLE):
            return getattr(obj, PROPS["parent"], None) or obj
    except Exception:
        pass
    return obj


def rolled_back(obj):
    """True while the history marker stands before this joint (or its rigid group, or the
    joint a helper serves): it does nothing, as in Fusion."""
    try:
        rolled = rolled_back_names(obj.Document)
        return bool(rolled) and _step_of(obj).Name in rolled
    except Exception:
        return False


LOST_MARK = '"lost": true'  # no-tr: in a side's snap record: its element is gone (repair_side)


def lost_side(joint, index):
    """True when side `index` of the joint lost what it was made on: FreeCAD no longer
    finds the element its reference names ("?Face6"), or the name now belongs to something
    else and the element was not found again (the record's "lost")."""
    try:
        ref = joint.Reference1 if index == 0 else joint.Reference2
        if ref and len(ref) > 1 and any("?" in (sub or "") for sub in ref[1]):
            return True
        text = getattr(joint, PROPS["snap1" if index == 0 else "snap2"], "") or ""
        return LOST_MARK in text
    except Exception:
        return False


def lost_reference(joint):
    """True when a side of the joint lost the face or edge it was made on: the joint cannot
    follow its geometry until it is found again (repair_references) or picked again."""
    return lost_side(joint, 0) or lost_side(joint, 1)


def lost_joints(doc):
    """The joints a person made that are neither rolled back nor switched off and have lost
    a reference (their components stay where they are until it is picked again)."""
    return [
        j
        for j in joints(doc)
        if not getattr(j, "Suppressed", False) and not rolled_back(j) and lost_reference(j)
    ]


class _only_active:
    """While entered, FreeCAD's solver does not see the joints Fission 180 leaves out: rolled
    back by the history marker, or with a lost reference. FreeCAD skips a joint that is
    Suppressed; they are, for that moment, and are not left marked to be computed for it."""

    def __init__(self, doc):
        self.off = []
        try:
            rolled = rolled_back_names(doc)
            for obj in _python_objects(doc):
                if not (is_joint(obj) or is_helper(obj)) or getattr(obj, "Suppressed", False):
                    continue
                if (rolled and _step_of(obj).Name in rolled) or lost_reference(obj):
                    self.off.append(obj)
        except Exception as exc:
            warn("joints: %s" % exc)

    def __enter__(self):
        _SOLVER_HIDES[0] += 1
        self.clean = [obj for obj in self.off if "Touched" not in obj.State]
        for obj in self.off:
            try:
                obj.Suppressed = True
            except Exception:
                pass
        return self

    def __exit__(self, *exc):
        for obj in self.off:
            try:
                obj.Suppressed = False
                if any(obj is c for c in self.clean):
                    obj.purgeTouched()
            except Exception:
                pass
        _SOLVER_HIDES[0] -= 1
        return False


_RENAMED = []  # (references_wait)
_IN_TURN = {}  # {design's name: the joints whose references got other names while FreeCAD computes it (computed_late)}


def computed_late(doc):
    """A design was computed. When a body gets another shape, FreeCAD gives the faces picked on it their new names, in
    the joints too: each joint was computed at that moment, and again in its turn (every joint of the body twice, in each
    preview). Now it waits for its turn, and what had none (only a part of the design was computed, or something the
    joint stands on failed) is computed here."""
    for name in sorted(_IN_TURN.pop(doc.Name, ())):
        joint = doc.getObject(name)
        if joint is not None and "Touched" in joint.State:
            joint.recompute()


_WRITTEN = {}  # {design's name: {(joint, reference) written in the undo step that is open}}


def before_taken_back(doc):
    """The open undo step is about to be taken back (Cancel). Beside the element's name a reference holds a longer name
    of it, by which FreeCAD finds it when the body changes. FreeCAD puts a reference back only when the short one is
    another now: the long one of a joint stayed as it was with the marker at an earlier step, and the next change of the
    body did not find it (each such joint was repaired and computed three times in every later preview, and the design
    was not as it was). With one of its two elements less it is put back whole."""
    written = _WRITTEN.pop(doc.Name, None)
    if not written or not doc.HasPendingTransaction:  # (what is written outside an undo step stays)
        return
    try:
        with references_wait():
            for name, prop in sorted(written):
                joint = doc.getObject(name)
                ref = getattr(joint, prop, None) if joint is not None else None
                if ref and ref[0] is not None and len(ref[1]) > 1:
                    setattr(joint, prop, [ref[0], list(ref[1])[:1]])
    except Exception as exc:
        warn("the joints' references as they were: %s" % exc)


@contextlib.contextmanager
def references_wait():
    """Bodies are made one after the other in this block. FreeCAD gives the faces picked on each their names on its new
    shape, in the joints too, and a joint then looked where it is at once, twice for one between two of them. The
    block gets the set of their names: they are to be computed after it."""
    _RENAMED.append(set())
    try:
        yield _RENAMED[-1]
    finally:
        _RENAMED.pop()


class JointProxy(_JointBase):
    """Fission 180's joint: FreeCAD's JointObject.Joint with Fusion's joint-origin rules.
    Saved in files as "fission180.joints.JointProxy": keep the name."""

    def __init__(self, joint, fusion_type, fission180_type="Joint", role=""):
        _add_props(joint)
        setattr(joint, TYPE_PROP, fission180_type)
        setattr(joint, PROPS["fusion"], fusion_type)
        setattr(joint, PROPS["role"], role)
        if not getattr(joint, PROPS["offset"]):
            _set_json(joint, PROPS["offset"], default_offset())
        if not getattr(joint, PROPS["axes"]):
            _set_json(joint, PROPS["axes"], default_axes(fusion_type))
        if not getattr(joint, PROPS["rest"]):
            _set_json(joint, PROPS["rest"], {"angle": None, "slide": None})
        index = _joint_module().JointTypes.index(core.FREECAD_TYPE[fusion_type])
        _JointBase.__init__(self, joint, index)
        mark_rolling(joint)

    def onDocumentRestored(self, joint):
        _add_props(joint)
        mark_rolling(joint)
        forget_marker(joint.Document)
        _JointBase.onDocumentRestored(self, joint)

    def onChanged(self, joint, prop):
        if App.isRestoring():
            return
        if getattr(joint.Document, "Transacting", False):
            # Undo and Redo put every property back themselves, one after the other: worked
            # out half way (a Pin-Slot's helper has no joint yet), the joint origins were
            # wrong and stayed so: after Undo and Redo the pin no longer slid in its slot
            return
        if prop in ("Reference1", "Reference2"):
            if joint.Document.HasPendingTransaction:
                _WRITTEN.setdefault(joint.Document.Name, set()).add((joint.Name, prop))
            if (joint.Document.Name, joint.Name) in _GOING:
                return
            if _RENAMED:
                _RENAMED[-1].add(joint.Name)
                return
            if joint.Document.Recomputing and _DELETE_WATCH["observer"] is not None:
                _IN_TURN.setdefault(joint.Document.Name, set()).add(joint.Name)
                return
            try:
                joint.recompute()
            except Exception:
                pass
        elif prop == "Suppressed" and _SOLVER_HIDES[0]:
            return  # _only_active: off for the solver for a moment, not by the person
        elif prop == "Suppressed" and getattr(joint, PROPS["role"], "") == "":
            # a Pin-Slot's hidden slot joint is off whenever the joint is (the timeline's
            # Suppress sets only the joint)
            for helper in helpers_of(joint):
                try:
                    if bool(helper.Suppressed) != bool(joint.Suppressed):
                        helper.Suppressed = bool(joint.Suppressed)
                except Exception:
                    pass

    def findPlacement(self, joint, ref, index=0):
        try:
            if ref is None:
                return App.Placement()
            if not _utils().isRefValid(ref, 1) or rolled_back(joint) or lost_side(joint, index):
                # its element is lost, or the marker stands before it (its body may not be
                # there yet): the joint origin stays where it last was on its component
                return App.Placement(joint.Placement1 if index == 0 else joint.Placement2)
            role = getattr(joint, PROPS["role"], "")
            if role == HELPER_ROLE:
                return helper_placement(joint, index)
            record = _json(joint, PROPS["snap1" if index == 0 else "snap2"])
            plc = local_placement(ref, record)
            f = to_frame(plc)
            if index == 0:
                # the solver makes the two stored joint origins coincide: joint origin 1 is
                # stored with Fusion's offsets, Angle and mating (faces against each other)
                # taken out, so that the component itself ends up where Fusion puts it
                f = core.compose(f, stored_offset(joint))
            axis = motion_axis(joint)
            if axis != "z":
                f = core.to_motion_axis(f, axis)
            if index == 0 and _HOLD:
                held = _HOLD.get(joint.Name)
                if held is not None:
                    f = core.compose(f, held)  # held at its value for this solve (_holding)
            return from_frame(f)
        except Exception as exc:
            warn("joint %s: could not place its joint origin: %s" % (joint.Label, exc))
            return App.Placement()

    def execute(self, joint):
        # FreeCAD raises "Broken link in: Reference1" for a lost element (a traceback in the
        # Report view at every recompute). Fission 180 says it on the step instead
        # (note_lost) and finds the element again where it can (repair_references).
        if rolled_back(joint) or lost_reference(joint):
            return
        if getattr(joint.Document, "Recomputing", False):
            _keep_stand(joint)  # the geometry may have changed: how it stood before that
        _JointBase.execute(self, joint)

    def redrawJointPlacements(self, joint):
        # A design saved without a window (the AI connector) has no view providers until the window has given
        # them (joints_ui.attach_views); FreeCAD's own asks the number that stands there, and the joint failed.
        proxy = getattr(getattr(joint, "ViewObject", None), "Proxy", None)
        if hasattr(proxy, "redrawJointPlacements"):
            proxy.redrawJointPlacements(joint)

    def dumps(self):
        return None

    def loads(self, state):
        return None


def default_offset():
    return {"x": 0.0, "y": 0.0, "z": 0.0, "angle": 0.0, "flip": False, "mate": True}


def default_axes(fusion_type):
    axes = {"rotate": "z", "slide": "z"}
    if fusion_type == "pinslot":
        axes["slide"] = "x"
    return axes


def fusion_type(joint):
    return getattr(joint, PROPS["fusion"], "") or "rigid"


def motion_axis(joint):
    """The joint origin axis FreeCAD moves about (Z after this turn): the Rotate axis of a
    Revolute / Cylindrical, the Normal of a Planar, the Slide axis of a Slider."""
    axes = _json(joint, PROPS["axes"], default_axes(fusion_type(joint)))
    kind = fusion_type(joint)
    if kind in ("revolute", "cylindrical", "planar"):
        return axes.get("rotate", "z")
    if kind == "slider":
        return axes.get("slide", "z")
    return "z"


def offsets(joint):
    data = default_offset()
    data.update(_json(joint, PROPS["offset"]))
    return data


def is_joint(obj):
    try:
        return obj.TypeId == "App::FeaturePython" and getattr(obj, TYPE_PROP, "") in JOINT_TYPES
    except Exception:
        return False


def is_helper(obj):
    try:
        return obj.TypeId == "App::FeaturePython" and getattr(obj, PROPS["role"], "") in (
            HELPER_ROLE,
            MEMBER_ROLE,
        )
    except Exception:
        return False


def _python_objects(doc):
    """The App::FeaturePython objects of a design (joints, their helpers and grounds are),
    from FreeCAD's own filter instead of every object: a VEX robot of 300 parts has 6000
    objects, and a drive step looked at all of them a dozen times (speed, beta 3)."""
    try:
        return doc.findObjects("App::FeaturePython")
    except Exception:
        return doc.Objects


def joints(doc):
    """The joints a person made, oldest first."""
    return sorted((o for o in _python_objects(doc) if is_joint(o)), key=lambda o: o.ID)


def helpers_of(parent):
    try:
        return [
            o
            for o in _python_objects(parent.Document)
            if is_helper(o) and getattr(o, PROPS["parent"], None) is parent
        ]
    except Exception:
        return []


def part1(joint):
    return joint.Reference1[0] if joint.Reference1 else None


def part2(joint):
    return joint.Reference2[0] if joint.Reference2 else None


def jcs_global(joint, index):
    """Joint origin 1 or 2 as a global placement."""
    ref = joint.Reference1 if index == 0 else joint.Reference2
    plc = joint.Placement1 if index == 0 else joint.Placement2
    if not ref:
        return App.Placement()
    return _utils().getJcsGlobalPlc(plc, ref)


def label_for(doc, fusion_type):
    return "%s %d" % (  # stays-english
        core.TITLES[fusion_type],
        core.label_number([j.Label for j in joints(doc)], core.TITLES[fusion_type]),
    )


# -- making joints ---------------------------------------------------------------------------------
def _new_joint_object(doc, fusion_type, fission180_type="Joint", role="", label=None):
    group = joint_group(doc, create=True)
    joint = group.newObject("App::FeaturePython", "Joint")
    joint.Label = label or label_for(doc, fusion_type)
    JointProxy(joint, fusion_type, fission180_type, role)
    if role:
        bodies.hide_from_timeline(joint)
    else:
        place_step(joint)
    return joint


def _check_two_parts(pick1, pick2):
    if pick1 is None or pick2 is None:
        raise JointError(tr("Pick a point on each of two components."))
    if pick1.part is pick2.part:
        raise JointError(
            tr("Both picks are on {part}. Pick a point on another component.", part=pick1.part.Label)
        )


def create_joint(doc, fusion_type, pick1, snap1, pick2, snap2, offset=None, axes=None):
    """A Fusion Joint: component 1 (pick1 / snap1) moves onto component 2 (pick2 / snap2).
    Returns the joint. The caller holds the undo step."""
    _check_two_parts(pick1, pick2)
    if fusion_type not in core.JOINT_TYPES:
        raise JointError(tr("Unknown joint type {kind}.", kind="%r" % (fusion_type,),))
    joint = _new_joint_object(doc, fusion_type)
    _set_json(joint, PROPS["snap1"], snap_record(pick1, snap1))
    _set_json(joint, PROPS["snap2"], snap_record(pick2, snap2))
    data = dict(default_offset(), **(offset or {}))
    # faces mate (Z against each other); a bare corner has no face: the axes start the same
    # way (a corner picked on a face takes the face's direction and mates)
    data["mate"] = bool(snap1.get("oriented", True) and snap2.get("oriented", True))
    _set_json(joint, PROPS["offset"], data)
    if axes:
        _set_json(joint, PROPS["axes"], dict(default_axes(fusion_type), **axes))
    set_references(joint, pick1, pick2)
    return joint


def set_references(joint, pick1, pick2):
    """Point the joint at its two components (Planar / Pin-Slot need flat faces for the
    solver; the snaps keep the joint origins where they were picked) and make the helper."""
    kind = fusion_type(joint)
    if kind in ("planar", "pinslot"):
        ref1, ref2 = planar_face_ref(pick1), planar_face_ref(pick2)
    else:
        ref1, ref2 = pick1.ref, pick2.ref
    joint.Reference1 = ref1
    joint.Reference2 = ref2
    joint.Placement1 = joint.Proxy.findPlacement(joint, ref1, 0)
    joint.Placement2 = joint.Proxy.findPlacement(joint, ref2, 1)
    sync_helper(joint)


def set_type(joint, fusion_type, pick1=None, pick2=None):
    """Change the type of an existing joint (the Motion tab's Type)."""
    if fusion_type not in core.JOINT_TYPES:
        raise JointError(tr("Unknown joint type {kind}.", kind="%r" % (fusion_type,),))
    old = getattr(joint, PROPS["fusion"], "")
    if fusion_type == old:
        return
    setattr(joint, PROPS["fusion"], fusion_type)
    joint.JointType = core.FREECAD_TYPE[fusion_type]
    if joint.Label.startswith(core.TITLES.get(old, "") + " "):
        joint.Label = label_for(joint.Document, fusion_type)  # "Rigid 1" -> "Revolute 1"
    axes = _json(joint, PROPS["axes"], {})
    merged = default_axes(fusion_type)
    merged.update({k: v for k, v in axes.items() if v in ("x", "y", "z")})
    if fusion_type == "pinslot" and merged.get("slide") == "z":
        merged["slide"] = "x"
    _set_json(joint, PROPS["axes"], merged)
    if fusion_type in ("planar", "pinslot"):
        if pick1 is not None and pick2 is not None:
            joint.Reference1 = planar_face_ref(pick1)
            joint.Reference2 = planar_face_ref(pick2)
        joint.Distance = 0.0
    elif pick1 is not None and pick2 is not None:
        joint.Reference1, joint.Reference2 = pick1.ref, pick2.ref
    refresh_placements(joint)
    sync_helper(joint)


def refresh_placements(joint):
    joint.Placement1 = joint.Proxy.findPlacement(joint, joint.Reference1, 0)
    joint.Placement2 = joint.Proxy.findPlacement(joint, joint.Reference2, 1)


def set_offset(joint, **values):
    data = offsets(joint)
    for key, value in values.items():
        if key not in data:
            raise JointError(tr("Unknown offset {name}.", name="%r" % (key,),))
        data[key] = bool(value) if key in ("flip", "mate") else float(value)
    _set_json(joint, PROPS["offset"], data)


# Offset X / Y / Z and Angle typed as a parameter or formula (Fusion: the joint follows the
# parameter): an expression on a property of its own on the joint (made only for the values
# that have one); follow_offset_formulas puts the part where the offsets now take it.
OFFSET_FORMULAS = {
    "x": ("Fission180FormulaX", "App::PropertyDistance"),
    "y": ("Fission180FormulaY", "App::PropertyDistance"),
    "z": ("Fission180FormulaZ", "App::PropertyDistance"),
    "angle": ("Fission180FormulaAngle", "App::PropertyAngle"),
}


def offset_formula_values(joint):
    """{offset key: the value its formula gives now} for the offsets that follow one."""
    found = {}
    try:
        engine = dict(joint.ExpressionEngine)
        names = joint.PropertiesList
    except Exception:
        return found
    for key, (prop, _kind) in OFFSET_FORMULAS.items():
        if prop in names and prop in engine:
            value = getattr(joint, prop)
            found[key] = float(getattr(value, "Value", value))
    return found


def offset_formulas(joint):
    """{offset key: the formula (bare parameter names)} of the offsets that follow one."""
    from . import preview

    out = {}
    for key in offset_formula_values(joint):
        text = preview.formula_of(joint, OFFSET_FORMULAS[key][0])
        if text:
            out[key] = text
    return out


def set_offset_formulas(joint, formulas, values=None):
    """Bind each offset typed as a parameter or formula (``formulas``: {key: text}) to the
    joint as an expression; an offset that is a plain number again loses its expression.
    ``values``: the offsets' values now (the property starts there)."""
    from . import preview

    formulas = {k: (v or "").strip() for k, v in (formulas or {}).items()}
    data = offsets(joint)
    engine = dict(joint.ExpressionEngine)
    for key, (prop, kind) in OFFSET_FORMULAS.items():
        text = formulas.get(key, "")
        if text:
            if prop not in joint.PropertiesList:
                joint.addProperty(kind, prop, "Fission180", "Offset %s, following its formula" % key)
            if prop not in engine:
                setattr(joint, prop, float((values or data).get(key, data[key])))
            preview.set_formula(joint, prop, text)
        elif prop in joint.PropertiesList and prop in engine:
            joint.setExpression(prop, None)
    if any(formulas.values()):
        try:  # (without the GUI nothing else looks after a recompute)
            from . import pattern

            pattern.install_count_watch()
        except Exception:
            pass


def follow_offset_formulas(doc):
    """Joints whose Offset X / Y / Z or Angle follow a parameter: where the parameter took
    them since (Change Parameters, an undo), the offsets are set to the formulas' values and
    the part is put there again, as an edit of the offset in the dialog does. True when a
    joint changed (the caller recomputes). Never raises."""
    changed = False
    before = None
    moved_origins = False
    for origin in joint_origins(doc):
        try:
            data = offsets(origin)
            if any(abs(v - data[k]) > 1e-9 for k, v in offset_formula_values(origin).items()):
                place_joint_origin(origin)
                moved_origins = True
        except Exception as exc:
            warn("%s: could not follow its offsets: %s" % (getattr(origin, "Label", "joint origin"), exc))
    for joint in joints(doc):
        try:
            values = offset_formula_values(joint)
            if not values or bool(getattr(joint, "Suppressed", False)) or rolled_back(joint):
                continue
            data = offsets(joint)
            moved = {k: v for k, v in values.items() if abs(v - data[k]) > 1e-9}
            if not moved:
                continue
            if before is None:
                before = {p.Name: App.Placement(p.Placement) for p in parts(doc)}
            set_offset(joint, **moved)
            align(joint)
            log("%s follows its offsets: %s" % (
                joint.Label, ", ".join("%s %g" % (k, v) for k, v in sorted(moved.items()))))
            changed = True
        except Exception as exc:
            warn("%s: could not follow its offsets: %s" % (getattr(joint, "Label", "joint"), exc))
    if moved_origins:  # (a joint origin's own offsets: its joints follow it, as in joints_ui's watch)
        try:
            follow_geometry(doc)
            if needs_solve(doc):
                solve(doc)
            changed = True
        except Exception as exc:
            warn("joint origins: %s" % exc)
    if changed and before:
        # where the joints put the parts now is where they belong (a model change, as an
        # edit of the joint: no pending move for Capture Position / Revert to ask about)
        try:
            moved_parts = [
                p for p in parts(doc)
                if p.Name in before and not p.Placement.isSame(before[p.Name], 1e-9)
            ]
            accept_places(doc, moved_parts)
        except Exception as exc:
            warn("joint offsets: %s" % exc)
    return changed


def set_axes(joint, **values):
    data = _json(joint, PROPS["axes"], default_axes(fusion_type(joint)))
    for key, value in values.items():
        if value not in ("x", "y", "z"):
            raise JointError(tr("Unknown axis {name}.", name="%r" % (value,),))
        data[key] = value
    _set_json(joint, PROPS["axes"], data)
    refresh_placements(joint)
    sync_helper(joint)


# -- the Pin-Slot helper ---------------------------------------------------------------------------
def helper_placement(helper, index):
    """The hidden point-in-plane joint of a Pin-Slot: the pin's point on side 1, on side 2
    the plane through the joint origin whose normal is the in-plane axis the slot does not
    slide along."""
    parent = getattr(helper, PROPS["parent"], None)
    if parent is None or not _utils().isRefValid(parent.Reference1, 1):
        return App.Placement()
    # FreeCAD's solver puts the face first in a point-to-plane Distance joint and swaps the
    # references of a joint that has them the other way round: go by the element, not the
    # side
    ref = helper.Reference1 if index == 0 else helper.Reference2
    element = element_name(ref[1][0]) if _utils().isRefValid(ref, 1) else ""
    if element.startswith("Vertex"):
        return App.Placement(parent.Placement1)  # the pin's point, on component 1
    axes = _json(parent, PROPS["axes"], default_axes("pinslot"))
    slide = axes.get("slide", "x")
    normal = "y" if slide == "x" else "x"
    return from_frame(core.to_motion_axis(to_frame(parent.Placement2), normal))


def sync_helper(joint):
    """Make, update or remove the Pin-Slot helper of a joint."""
    doc = joint.Document
    existing = [h for h in helpers_of(joint) if getattr(h, PROPS["role"], "") == HELPER_ROLE]
    if fusion_type(joint) != "pinslot":
        for h in existing:
            doc.removeObject(h.Name)
        return None
    helper = existing[0] if existing else None
    if helper is None:
        helper = _new_joint_object(
            doc, "planar", "Helper", HELPER_ROLE, label=joint.Label + " slot"
        )
        setattr(helper, PROPS["parent"], joint)
        helper.Visibility = False
    helper.JointType = "Distance"
    helper.Distance = 0.0
    p1, p2 = part1(joint), part2(joint)
    if p1 is None or p2 is None:
        return helper
    # the flat face of component 2 first, then a point of the pin's object (any vertex): that
    # is what tells FreeCAD's solver "point in plane", in the order it keeps
    obj1 = shape_owner(joint.Reference1)
    helper.Reference1 = joint.Reference2
    helper.Reference2 = reference(p1, obj1, "Vertex1") if obj1 is not None else joint.Reference1
    helper.Placement1 = helper_placement(helper, 0)
    helper.Placement2 = helper_placement(helper, 1)
    helper.Suppressed = bool(getattr(joint, "Suppressed", False))
    return helper


# -- grounding -------------------------------------------------------------------------------------
AUTO_GROUND_ROLE = "AutoGround"


def _is_ground_object(o):
    try:
        return o.TypeId == "App::FeaturePython" and "ObjectToGround" in o.PropertiesList
    except Exception:
        return False


def is_auto_ground(o):
    """Fission 180's hidden helper that holds a free group of jointed parts only while the
    solver runs (FreeCAD's solver needs a fixed part; Fusion's joints need none)."""
    return _is_ground_object(o) and getattr(o, PROPS["role"], "") == AUTO_GROUND_ROLE


def grounds(doc):
    """The grounds a person made (Ground on a component's menu)."""
    return [o for o in _python_objects(doc) if _is_ground_object(o) and not is_auto_ground(o)]


def auto_grounds(doc):
    return sorted((o for o in _python_objects(doc) if is_auto_ground(o)), key=lambda o: o.ID)


def ground_of(part):
    for g in grounds(part.Document):
        if g.ObjectToGround is part:
            return g
    return None


def held_parts(doc):
    """[(part, why)] of every part a ground holds (why: _holds), the grounds looked at once.
    (Asking ground_of for each part looks at all of them each time.)"""
    found = {}
    for g in grounds(doc):
        part = g.ObjectToGround
        if part is not None and part.Name not in found:  # (the first one counts: ground_of)
            found[part.Name] = (part, _holds(g))
    return list(found.values())


def is_grounded(part):
    return part is not None and ground_of(part) is not None


def ground(part):
    """Ground a part: it never moves. Returns the ground object (existing or new)."""
    if not is_part(part):
        raise JointError(tr("{part} is not a component or body that joints can move.", part=part.Label))
    found = ground_of(part)
    if found is not None:
        _hold(part, GROUNDED, True)
        return found
    return _make_ground(part)


def _make_ground(part):
    doc = part.Document
    group = joint_group(doc, create=True)
    obj = group.newObject("App::FeaturePython", "Ground")
    obj.Label = "Ground %s" % part.Label
    _joint_module().GroundedJoint(obj, part)
    bodies.mark(obj, "Ground")
    bodies.hide_from_timeline(obj)
    log("%s grounded" % part.Label)
    return obj


def unground(part):
    if not _hold(part, GROUNDED, False):
        return False
    log("%s ungrounded" % part.Label)
    return True


# -- Pin (Fusion's old Ground: the component keeps its place in the design itself, whatever is
# around it; Ground to Parent only ties it to the component it is in, which may move) -------------
HOLDS = "Fission180Holds"  # on a Ground: why it is there (no such property: grounded to its parent)
GROUNDED, PINNED, AROUND = "parent", "pin", "around"  # AROUND: it holds a pinned component


def _holds(obj):
    if obj is None:
        return set()
    if HOLDS not in obj.PropertiesList:
        return {GROUNDED}
    return set(getattr(obj, HOLDS))


def _hold(part, reason, on):
    """Add or take away one reason a component does not move; without any it is free."""
    obj = ground_of(part)
    now = _holds(obj)
    wanted = now | {reason} if on else now - {reason}
    if wanted == now:
        return False
    if not wanted:
        obj.Document.removeObject(obj.Name)
        return True
    if obj is None:
        obj = _make_ground(part)
    bodies.add_prop(obj, "App::PropertyStringList", HOLDS, "Fission180")
    setattr(obj, HOLDS, sorted(wanted))
    return True


def is_pinned(part):
    return part is not None and PINNED in _holds(ground_of(part))


def is_grounded_to_parent(part):
    return part is not None and GROUNDED in _holds(ground_of(part))


def pin(part, on=True):
    """Pin or unpin a component (the caller holds the undo step). True when that changed it."""
    if on and not is_part(part):
        raise JointError(tr("{part} is not a component or body that joints can move.", part=part.Label))
    changed = _hold(part, PINNED, on)
    if changed:
        _hold_around_pinned(part.Document)
        log("%s %s" % (part.Label, "pinned" if on else "unpinned"))
    return changed


def _hold_around_pinned(doc):
    """The components a pinned one is in do not move either: it would go along."""
    pinned = [g.ObjectToGround for g in grounds(doc) if PINNED in _holds(g)]
    around = {a.Name for p in pinned if p is not None for a in ancestors(p)}
    for ground_ in grounds(doc):
        part = ground_.ObjectToGround
        if part is not None and AROUND in _holds(ground_) and part.Name not in around:
            _hold(part, AROUND, False)
    for name in around:
        _hold(doc.getObject(name), AROUND, True)


def held_text(part):
    """Why a grounded or pinned component does not move, and what to do."""
    why = _holds(ground_of(part))
    if PINNED in why:
        return (
            tr("{part} is pinned, so it cannot move. Right-click it in the browser > Unpin.", part=part.Label)
        )
    if GROUNDED in why:
        return (
            tr("{part} is grounded to its parent, so it cannot move. Right-click it in the "
            "browser > Unground From Parent.", part=part.Label)
        )
    inside = [
        g.ObjectToGround
        for g in grounds(part.Document)
        if PINNED in _holds(g) and part in ancestors(g.ObjectToGround)
    ]
    if inside:
        return tr(
            "{component} is pinned, so {part} around it cannot move. Unpin it first.",
            component=inside[0].Label,
            part=part.Label,
        )
    return tr("A component in it is pinned, so {part} around it cannot move. Unpin it first.", part=part.Label)


def _with_helpers(joint):
    return [] if joint is None else [joint] + helpers_of(joint)


class _Tied:
    """What ties the components of a design together (which joints work, what hangs on what), kept until
    something changes but where a component stands: every frame of an animation, a drag or a driven
    joint worked all of it out again, six times. Who gets an answer only reads it."""

    def __init__(self):
        self._of = {}  # design -> [change_log.number, {question: answer}]
        change_log._KEEPERS.append(self)

    def ask(self, doc, question, work):
        now = change_log.number(doc, errors=False, places=False)
        if now is None:
            return work()
        held = self._of.get(doc.Name)
        if held is None or held[0] != now:
            held = self._of[doc.Name] = [now, {}]
        if question not in held[1]:
            answer = work()
            if change_log.number(doc, errors=False, places=False) != now:
                return answer
            held[1][question] = answer
        return held[1][question]

    def forget(self, doc_name=None):
        if doc_name is None:
            self._of.clear()
        else:
            self._of.pop(doc_name, None)


_TIED = _Tied()


def connected(part, excluding=None):
    """True when joints chain the part to a grounded part (excluding one joint and its helpers, if
    given). FreeCAD's isPartConnected says the same, but a joint is left out there only by suppressing
    it for that moment: a question changed the design, and left the joint marked to be computed."""
    return part.Name in _held(part.Document, excluding)


def _held(doc, excluding=None):
    """{name: part} of the grounded parts and all that joints chain to them (see connected)."""
    question = "held", excluding.Name if excluding is not None else None
    return _TIED.ask(doc, question, lambda: _held_now(doc, excluding))


def _held_now(doc, excluding):
    if assembly(doc) is None:
        return {}
    pairs, held = _joints_between(doc, excluding=excluding), {}
    for g in grounds(doc):
        if g.ObjectToGround is not None and g.ObjectToGround.Name not in held:
            held.update(_reachable(g.ObjectToGround, pairs))
    return held


def _joints_between(doc, excluding=None):
    """[(part a, part b)] for every active joint (helpers included), except `excluding`
    and its helpers."""
    pairs = []
    skipped = _with_helpers(excluding)
    for obj in active_links(doc):
        if any(obj is x for x in skipped):
            continue
        pairs.append((part1(obj), part2(obj)))
    return pairs


def _reachable(start, pairs):
    seen = {start.Name: start}
    queue = [start]
    while queue:
        current = queue.pop()
        for a, b in pairs:
            for x, y in ((a, b), (b, a)):
                if x is current and y.Name not in seen:
                    seen[y.Name] = y
                    queue.append(y)
    return seen


def downstream(part, joint):
    """The parts that hang on `part` through other joints and are not held by the ground
    themselves: they move with it (FreeCAD's getDownstreamParts, in Python)."""
    question = "downstream", part.Name, joint.Name if joint is not None else None
    return list(_TIED.ask(part.Document, question, lambda: _downstream(part, joint)))


def _downstream(part, joint):
    doc = part.Document
    held = _held(doc, joint)
    hanging = _reachable(part, _joints_between(doc, excluding=joint))
    return [p for name, p in hanging.items() if name not in held and p is not part]


def moving_side(joint):
    """Which component a new / edited joint moves: component 1 unless something holds it
    and component 2 is free; None when both are held (the solver decides)."""
    p1, p2 = part1(joint), part2(joint)
    if p1 is None or p2 is None:
        return None
    # a component jointed to one inside it: the inner one moves, whichever was picked first
    # (moving the outer one takes the inner one along: the joint never changed)
    for inner, outer, side in ((p1, p2, 0), (p2, p1, 1)):
        if part_within(inner, outer):
            return None if connected(inner, excluding=joint) else side
    if not connected(p1, excluding=joint):
        return 0
    if not connected(p2, excluding=joint):
        return 1
    return None


def move_part(part, transform, joint=None):
    """Apply a global transform (App.Placement) to a part and whatever hangs on it."""
    targets = [part] + (downstream(part, joint) if joint is not None else [])
    move_parts(targets, transform)


def move_parts(targets, transform):
    """Apply a global transform to parts (a part inside another one moves with it, unless its
    own joints hold it to something that does not move)."""
    movers = top_movers(targets)
    held = _held_inside(movers, targets)
    for target in movers:
        set_global_placement(target, transform * global_placement(target))
    for part, stood in sorted(held, key=lambda h: _depth(h[0])):
        set_global_placement(part, stood)


def riding(doc, targets):
    """[(part, the turned round place of what it is in, where it stands)] when `targets` can move as one block and
    leave every joint as it is: all that is jointed to one of them is among them. () when something else has a say:
    a joint to another part or one that does not hold, a tangent relationship."""
    from . import tangent

    movers = top_movers(targets)
    if not movers or tangent.tangents(doc) or _held_inside(movers, targets) or not _all_exact(doc):
        return ()
    names = {part.Name for part in movers}

    def goes(part):
        return part.Name in names or any(a.Name in names for a in ancestors(part))

    if any(goes(part1(link)) != goes(part2(link)) for link in active_links(doc)):
        return ()
    return [(part, parent_global(part).inverse(), global_placement(part)) for part in movers]


def ride(block, transform):
    """The parts of riding() moved by `transform` from where they stood then: each is put there once. A drag of a big
    group set every part back first and asked every joint of the design after it, for each move of the mouse."""
    for part, back, stood in block:
        place = back * (transform * stood)
        if not same_place(part.Placement, place):
            part.Placement = place


def _held_inside(movers, targets):
    """[(part, its place)] of the parts inside `movers` that do not go along: jointed only to
    parts that stay. A mirrored finger made into a component inside the finger it came from, on
    a hinge of its own, was carried round the other finger's hinge, and the solver then put it
    back on its own at any angle (31 degrees for -30)."""
    doc = next((m.Document for m in movers), None)
    if doc is None:
        return []
    names = {t.Name for t in targets}
    moving = {m.Name for m in movers} | names
    inside = {}
    links = [(part1(j), part2(j)) for j in active_links(doc)]
    for pair in links:
        for part in pair:
            if part.Name not in moving and any(a.Name in moving for a in ancestors(part)):
                inside[part.Name] = part
    held = {}
    again = bool(inside)
    while again:
        again = False
        for name, part in inside.items():
            if name in held:
                continue
            others = [b if a is part else a for a, b in links if part in (a, b)]
            goes = [
                o
                for o in others
                if o.Name not in held
                and (o.Name in moving or any(a.Name in moving for a in ancestors(o)))
            ]
            stays = [o for o in others if o not in goes]
            if stays and not goes:
                held[name] = part
                again = True
    return [(part, App.Placement(global_placement(part))) for part in held.values()]


def mates(joint):
    """Whether the two joint origins' Z axes end up against each other: Fusion mates faces
    and Flip turns that over; a bare corner has no face to mate, so there the axes start the
    same way (the offset record's "mate" says which rule applies)."""
    data = offsets(joint)
    return bool(data.get("mate", True)) != bool(data["flip"])


def stored_offset(joint):
    """See joints_core.stored_offset: offsets, Angle and mating folded into joint origin 1."""
    data = offsets(joint)
    return core.stored_offset((data["x"], data["y"], data["z"]), data["angle"], mates(joint))


def _plain(frame, joint):
    """A stored joint origin without the Motion-tab axis turn (both sides share it)."""
    axis = motion_axis(joint)
    if axis == "z":
        return frame
    return (frame[0], core.rot_mul(frame[1], core.rot_transpose(core.AXIS_TO_Z[axis])))


def align(joint, first=False):
    """Place the moving component so the two stored joint origins coincide (that is where
    Fusion's offsets, Angle and Flip put component 1), then solve. `first`: the joint is
    new, so the component keeps its heading (no spin about the joint axis) and that heading
    becomes the joint's X. Returns the solver's result code (0 = fine)."""
    if not first and where_stood.crossing(joint.Document):
        try:
            _drag_back(joint)
        except Exception as exc:
            warn("joint %s: %s" % (getattr(joint, "Label", "?"), exc))
    with where_stood.caused_by(joint.Document, joint, joint=True):
        return _align(joint, first)


def _drag_back(joint):
    """An edit of a joint also puts a part that was dragged along it back to 0. That is no part of what the edit does to
    the steps after the joint (stood.py), so it is done first: the part goes where the joint's values from before the
    edit have it."""
    seat, side = _json(joint, SEATED_PROP), moving_side(joint)
    if not seat or side is None or seat.get("key", "").split("|")[3:] != _seat_key(joint).split("|")[3:]:
        return  # (never seated, held on both sides, or it joins something else now)
    refs = ((seat["p1"], joint.Reference1), (seat["p2"], joint.Reference2))
    one, two = [to_frame(_utils().getJcsGlobalPlc(_plc_from_list(place), ref)) for place, ref in refs]
    by = from_frame(core.mate_transform(one, two) if side == 0 else core.mate_transform(two, one))
    if not by.isIdentity(1e-9):
        move_part(part1(joint) if side == 0 else part2(joint), by, joint)


def _align(joint, first):
    refresh_placements(joint)
    store_angle(joint, None)  # the joint starts counting again from where it is put
    side = moving_side(joint)
    if side is not None:
        jcs1 = to_frame(jcs_global(joint, 0))
        jcs2 = to_frame(jcs_global(joint, 1))
        if side == 0:
            T = core.mate_transform(jcs1, jcs2)
            if first:
                T = core.keep_heading(T, jcs2[0], core.axis_of(_plain(jcs2, joint)[1], 2))
            move_part(part1(joint), from_frame(T), joint)
            if first:
                # joint origin 1's own X: the one that makes the stored frames coincide
                own = core.own_frame(_plain(jcs2, joint), *_offset_args(joint))
                set_heading(joint, 0, core.axis_of(own[1], 0))
                refresh_placements(joint)
        else:
            # component 2 is the free one: it comes to joint origin 1 instead
            T = core.mate_transform(jcs2, jcs1)
            if first:
                T = core.keep_heading(T, jcs1[0], core.axis_of(_plain(jcs1, joint)[1], 2))
            move_part(part2(joint), from_frame(T), joint)
            if first:
                set_heading(joint, 1, core.axis_of(_plain(jcs1, joint)[1], 0))
                refresh_placements(joint)
    sync_helper(joint)
    mark_seated(joint)
    if is_locked(joint):
        keep_lock_here(joint)
    return solve(joint.Document)


# -- a joint keeps its value when the geometry under it changes ------------------------------------
# Fusion: a joint's value is part of the design. A plate made longer or higher takes along
# what is jointed to it: the part turned 30 degrees stays at 30 degrees, a lid on a slider
# stays as far from the face as it was. FreeCAD's solver only looks for the nearest place
# that satisfies the joint: the part turned on the way (30 became 69 degrees), and a slider's
# part did not move at all and ended inside the plate. So a joint remembers the two joint
# origins (on their components) its parts were last put for; when a rebuild moved them, the
# free component is put where it stands to the new ones as it stood to the old.
SEATED_PROP = "Fission180Seated"  # JSON: {"key", "p1", "p2"}


def _seat_key(joint):
    """What the joint is made of (type, offsets, axes, components): a change of that is an
    edit of the joint, which places its components itself."""
    out = [fusion_type(joint)] + [getattr(joint, PROPS[k], "") for k in ("offset", "axes")]
    for ref in (joint.Reference1, joint.Reference2):
        if ref and ref[0] is not None:
            sub = ref[1][0] if len(ref) > 1 and ref[1] else ""
            out += [ref[0].Name, sub[: len(sub) - len(element_name(sub))]]
    return "|".join(out)


def mark_seated(joint):
    """The joint's components stand for its joint origins as they are now."""
    try:
        if SEATED_PROP not in joint.PropertiesList:  # (4: hidden, 8: writing it touches nothing)
            joint.addProperty("App::PropertyString", SEATED_PROP, "Fission180", "", 4 | 8)
        _set_json(
            joint,
            SEATED_PROP,
            {
                "key": _seat_key(joint),
                "p1": _plc_list(joint.Placement1),
                "p2": _plc_list(joint.Placement2),
            },
        )
    except Exception as exc:
        warn("joint %s: %s" % (getattr(joint, "Label", "?"), exc))


def _keep_stand(joint):
    """Before a rebuild works the joint origins out on geometry that may have changed: a joint
    without the memory of how it stood (made before 2026-12-21) gets it from the origins as
    they still are. So does each side's Z (see local_placement) and X: on a flat face it was the direction of the longest
    edge, and a plate made longer than it is wide turned its jointed part by 90 degrees."""
    try:
        if getattr(joint, PROPS["role"], ""):
            return
        if joint.Placement1.isIdentity() and joint.Placement2.isIdentity():
            return  # (never worked out yet)
        if not _json(joint, SEATED_PROP):
            mark_seated(joint)
        for index, key in ((0, PROPS["snap1"]), (1, PROPS["snap2"])):
            record = _json(joint, key)
            if not record or record.get("kind") in ("asbuilt", "origin"):
                continue
            if record.get("x") and record.get("z"):
                continue
            f = _plain(to_frame(joint.Placement1 if index == 0 else joint.Placement2), joint)
            if index == 0:
                f = core.own_frame(f, *_offset_args(joint))
            if record.get("turned"):
                f = core.flip_frame(f)
            record.setdefault("x", list(core.axis_of(f[1], 0)))
            record.setdefault("z", list(core.axis_of(f[1], 2)))
            _set_json(joint, key, record)
    except Exception as exc:
        warn("joint %s: %s" % (getattr(joint, "Label", "?"), exc))


def _stays_as_built(joint, old1, old2):
    """An As-built Joint with a motion joins two components where they stand. One of its joint
    origins sits on geometry (a hole, the middle of an edge), the other is that same place kept
    on the second component. When a rebuild moves the geometry (`old1` / `old2`: the joint
    origins before it), the joint origin goes there and the kept place goes along, so that at 0
    the components stand where they were modelled. It went the other way round: a drawer slide
    whose members grew from 300 to 400 mm shifted its middle member back by half of that, out of
    the cabinet member. True when done; the joint's value is the caller's (follow_geometry): the
    kept place was once taken along in the design, not on its component, and a box made longer
    with its lid open closed 45 mm off (blind round 2). (Not for a Rigid one: a screw held on its
    hole's edge goes with the hole.)"""
    if getattr(joint, TYPE_PROP, "") != "AsBuiltJoint" or fusion_type(joint) == "rigid":
        return False
    records = [_json(joint, PROPS["snap1"], {}), _json(joint, PROPS["snap2"], {})]
    kept = [i for i in (0, 1) if records[i].get("kind") == "asbuilt" and records[i].get("local")]
    if len(kept) != 1:
        return False
    index = kept[0]
    refs = (joint.Reference1, joint.Reference2)
    live = 1 - index

    def plain(placement):
        return from_frame(_plain(to_frame(placement), joint))

    was, stood = plain((old1, old2)[live]), plain((old1, old2)[index])
    now = stood * (was.inverse() * plain((joint.Placement1, joint.Placement2)[live]))
    if records[index].get("turned"):
        now = now * from_frame(core.flip_frame(core.frame()))
    records[index]["local"] = _plc_list(now)
    records[index]["frame"] = _plc_list(global_of(refs[index]) * now)
    _set_json(joint, PROPS["snap1" if index == 0 else "snap2"], records[index])
    refresh_placements(joint)
    log("%s: its joint origin moved with its geometry, the components stay" % joint.Label)
    return True


def follow_geometry(doc, skip=None):
    """After a rebuild: the free component of every joint whose joint origins moved on their
    components goes along, the joint keeping its value (see above). `skip`: a joint left
    alone (the one an open dialog edits). Joints in a closed loop are the solver's. Returns
    the parts that moved."""
    with _by_geometry(doc):
        return _follow_geometry(doc, skip)


def _by_geometry(doc):
    """What moves in this block moves because a joint's origin did on its component: a step after the joint goes along
    (stood.py). Nothing of the kind when no origin moved: a part a person dragged that the solver takes back."""
    for joint in joints(doc):
        seat = _json(joint, SEATED_PROP)
        if seat and seat.get("key") == _seat_key(joint) and not rolled_back(joint):
            old = [_plc_from_list(seat[key]) for key in ("p1", "p2")]
            if not (same_place(old[0], joint.Placement1, 1e-9) and same_place(old[1], joint.Placement2, 1e-9)):
                return where_stood.caused_by(doc, joint=True)
    return contextlib.nullcontext()


def _follow_geometry(doc, skip):
    before = None
    for joint in joints(doc):
        try:
            if joint is skip or getattr(joint, "Suppressed", False) or rolled_back(joint):
                continue
            if lost_reference(joint) or part1(joint) is None or part2(joint) is None:
                continue
            seat = _json(joint, SEATED_PROP)
            if not seat or seat.get("key") != _seat_key(joint):
                mark_seated(joint)
                continue
            old1, old2 = _plc_from_list(seat["p1"]), _plc_from_list(seat["p2"])
            if same_place(old1, joint.Placement1, 1e-9) and same_place(
                old2, joint.Placement2, 1e-9
            ):
                continue
            _stays_as_built(joint, old1, old2)
            side = None if in_loop(joint) else moving_side(joint)
            if side is not None:
                stood = core.relative(
                    to_frame(_utils().getJcsGlobalPlc(old1, joint.Reference1)),
                    to_frame(_utils().getJcsGlobalPlc(old2, joint.Reference2)),
                )
                jcs1, jcs2 = to_frame(jcs_global(joint, 0)), to_frame(jcs_global(joint, 1))
                T = core.compose(core.compose(jcs2, stood), core.inverse(jcs1))
                places = [(p, App.Placement(p.Placement)) for p in parts(doc)]
                move_part(
                    part1(joint) if side == 0 else part2(joint),
                    from_frame(T if side == 0 else core.inverse(T)),
                    joint,
                )
                if satisfied(joint):
                    before = places if before is None else before
                else:
                    _put_back(places)  # (it did not hold before either: the solver's)
            mark_seated(joint)
        except Exception as exc:
            warn("joint %s: %s" % (getattr(joint, "Label", "?"), exc))
    moved = [p for p, was in before or () if not same_place(p.Placement, was, 1e-9)]
    if moved:
        try:  # where a change of the model put a part is where it belongs (no pending move),
            # unless it had been moved and not captured before
            stored = last_positions(doc)
            was = {p.Name: place for p, place in before}
            accept_places(
                doc,
                [
                    p
                    for p in moved
                    if p.Name in stored
                    and was[p.Name].isSame(_plc_from_list(stored[p.Name]), 1e-6)
                ],
            )
        except Exception as exc:
            warn("joints: %s" % exc)
        log("joints keep their values: %s moved along" % ", ".join(p.Label for p in moved))
    return moved


def after_rebuild(doc, now=False):
    """Without the window: what joints_ui.Watch does a moment after a rebuild (joints find their
    faces again, parts go along with the geometry they are joined at, the rest is solved). Nobody
    did it there: a design changed by the command line or an AI kept its parts where they were
    until the next drive, which then moved them by surprise. Quick when there are no joints.
    `now`: with the window too, for who reads the design before its watch comes round."""
    if (App.GuiUp and not now) or assembly(doc) is None:
        return
    from . import moved_parts

    step = moved_parts.Step(doc)
    try:
        if repair_references(doc):
            doc.recompute()
        note_lost(doc)
        for _round in range(ROUNDS):
            if parts_follow(doc, step):
                break
        moved_parts.ties_alone(doc)
    except Exception as exc:
        warn("joints after a rebuild: %s" % exc)
    finally:
        step.drop()


ROUNDS = 3  # (a joint on a copy of a part that moved moves the next part, and that one's copies)


def parts_follow(doc, step, skip=None):
    """The parts go along with what they are joined at, and what is built from where they stand with them: a Mirror or
    a pattern of a part stayed at its old place when a change of a size moved the part, until something else was
    computed (2026-12-29). `step`: a moved_parts.Step begun before the joints were looked at. True when nothing had
    to be computed. `skip`: as for follow_geometry."""
    from . import preview

    with _by_geometry(doc):
        follow_geometry(doc, skip=skip)
        if needs_solve(doc):
            solve(doc)
    if step.settle(more=True):
        return True
    preview.recompute(doc)
    return False


def own_solver_off():
    """Without the window: FreeCAD's own solve at every recompute off, as theme.VIEWER_SETTINGS
    has it in the window. It reads the place of a component inside another as a place in the
    design and put such a component back turned at random."""
    try:
        group = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
        if group.GetBool("SolveOnRecompute", True):
            group.SetBool("SolveOnRecompute", False)
    except Exception as exc:
        warn("the Assembly settings: %s" % exc)


def _offset_args(joint):
    data = offsets(joint)
    return (data["x"], data["y"], data["z"]), data["angle"], mates(joint)


def own_jcs1(joint):
    """Component 1's own joint origin (where Fusion draws its triad), global."""
    return from_frame(
        core.own_frame(_plain(to_frame(jcs_global(joint, 0)), joint), *_offset_args(joint))
    )


_LAST_GROUNDED = []  # the labels of the two grounded components a joint pulls at, if any
_LAST_BROKEN = []  # labels of the joints the last solve could not satisfy
_LAST_FLIP = [False]  # whether the one that does not hold would when flipped
_LAST_RIVALS = []  # labels of the joints those cannot hold together with, when known


def satisfied(joint, tol=1e-4, lean=1e-6):
    """True when the joint's two (stored) joint origins sit as its type demands. FreeCAD's
    solver reports success on a flipped or torn arrangement when joints fight each other
    (its equations accept a half turn), so every solve is checked against this. `tol` mm, `lean`:
    1 - the cosine of how far two axes may be apart."""
    try:
        j1, j2 = jcs_global(joint, 0), jcs_global(joint, 1)
    except Exception:
        return True
    zv = App.Vector(0, 0, 1)
    xv = App.Vector(1, 0, 0)
    d = j1.Base - j2.Base
    z1, z2 = j1.Rotation.multVec(zv), j2.Rotation.multVec(zv)
    x1, x2 = j1.Rotation.multVec(xv), j2.Rotation.multVec(xv)

    def same(a, b):
        return a.dot(b) > 1.0 - lean

    def on_axis():
        return (d - z2 * d.dot(z2)).Length < tol

    kind = getattr(joint, "JointType", "")
    if is_locked(joint):
        rel = from_frame(core.relative(to_frame(j1), to_frame(j2)))
        held = _plc_from_list(locked_at(joint)["place"])
        turned = held.Rotation.inverted().multiply(rel.Rotation).Angle
        return (rel.Base - held.Base).Length < tol and min(
            turned, 2 * math.pi - turned
        ) < math.sqrt(2.0 * lean) + 1e-9
    if kind == "Fixed":
        return d.Length < tol and same(z1, z2) and same(x1, x2)
    if kind == "Revolute":
        return d.Length < tol and same(z1, z2)
    if kind == "Cylindrical":
        return same(z1, z2) and on_axis()
    if kind == "Slider":
        return same(z1, z2) and same(x1, x2) and on_axis()
    if kind == "Ball":
        return d.Length < tol
    if kind == "Distance":
        if getattr(joint, PROPS["role"], "") == HELPER_ROLE:
            # a point (on a vertex) in a plane (on a face), whichever side each is on
            first = element_name(joint.Reference1[1][0]) if joint.Reference1 else ""
            plane, point = (j2, j1) if first.startswith("Vertex") else (j1, j2)
            return abs((point.Base - plane.Base).dot(plane.Rotation.multVec(zv))) < tol
        return same(z1, z2) and abs(d.dot(z2)) < tol
    return True


def active_links(doc):
    """The joints and helpers the solver works on (not suppressed, both sides there)."""
    return list(_TIED.ask(doc, "links", lambda: _active_links(doc)))


def _active_links(doc):
    out = []
    rolled = rolled_back_names(doc)
    for obj in _python_objects(doc):
        if not (is_joint(obj) or is_helper(obj)) or getattr(obj, "Suppressed", False):
            continue
        if rolled and _step_of(obj).Name in rolled:
            continue  # the history marker stands before it: it does nothing (Fusion)
        if lost_reference(obj):
            continue  # it cannot follow its geometry: its components stay where they are
        p1, p2 = part1(obj), part2(obj)
        if p1 is not None and p2 is not None and p1 is not p2:
            out.append(obj)
    return out


def broken_joints(doc):
    """The active joints (and helpers) the current placements do not satisfy."""
    found = []
    for obj in active_links(doc):
        if not satisfied(obj):
            parent = getattr(obj, PROPS["parent"], None) if is_helper(obj) else None
            found.append(parent if parent is not None else obj)
    return found


def clusters(doc, excluding=None):
    """The groups of parts that active joints chain together: [[part, ...]], each with the
    joints / helpers inside it, oldest first: [(parts, links)]."""
    skipped = {o.Name for o in _with_helpers(excluding)}
    links = sorted((j for j in active_links(doc) if j.Name not in skipped), key=lambda o: o.ID)
    owner = {}

    def find(name):
        while owner.get(name, name) != name:
            name = owner[name]
        return name

    objects = {}
    for j in links:
        a, b = part1(j), part2(j)
        objects[a.Name], objects[b.Name] = a, b
        ra, rb = find(a.Name), find(b.Name)
        if ra != rb:
            owner[ra] = rb
    groups = {}
    for name, obj in objects.items():
        groups.setdefault(find(name), ([], []))[0].append(obj)
    for j in links:
        groups[find(part1(j).Name)][1].append(j)
    return [g for g in groups.values()]


def free_anchors(doc, keep=None):
    """For every group of jointed parts that no ground holds, the part that stays put while
    the solver runs: `keep` when it is in the group (the part being dragged around it), else
    component 2 of the group's oldest joint (what the first joint put component 1 onto)."""
    held = {g.ObjectToGround.Name for g in grounds(doc) if g.ObjectToGround is not None}
    anchors = []
    for members, links in clusters(doc):
        names = {m.Name for m in members}
        if names & held:
            continue
        if keep is not None and keep.Name in names:
            anchors.append(keep)
        elif links:
            anchors.append(_group_anchor(members, links))
    return anchors


def _group_anchor(members, links):
    """What a free group of jointed parts hangs on: component 2 of its oldest joint, or the
    member that one sits in (a component does not hang on a part inside it)."""
    anchor = part2(links[0])
    names = {m.Name for m in members}
    for outer in ancestors(anchor):
        if outer.Name in names:
            anchor = outer
    return anchor


def anchor_of(part):
    """The part a free group of jointed parts is held by (see free_anchors), or None when
    the part is grounded, held by a ground through joints, or not jointed at all."""
    doc = part.Document
    held = {g.ObjectToGround.Name for g in grounds(doc) if g.ObjectToGround is not None}
    for members, links in clusters(doc):
        names = {m.Name for m in members}
        if part.Name in names:
            if names & held or not links:
                return None
            return _group_anchor(members, links)
    return None


def takes_part_in_assembly(part):
    """A root body or solid is moved by hand only when it stands in for a component in the
    assembly (jointed, grounded, in a rigid group or a contact set): Fusion drags
    components, never bodies, and a drag on a plain body draws a selection box."""
    if part is None:
        return False
    if part.TypeId == "App::Part":
        return True
    doc = part.Document
    if is_grounded(part):
        return True
    for j in active_links(doc):
        if part1(j) is part or part2(j) is part:
            return True
    for group in rigid_groups(doc) + contact_sets(doc):
        if any(m is part for m in group.Members):
            return True
    from . import tangent

    return bool(tangent.of_part(part))


def _graph(doc):
    """{part name: [(other part, link)]} over the active joints and rigid-group links (a
    Pin-Slot's slot helper rides with its joint)."""
    return _TIED.ask(doc, "graph", lambda: _graph_now(doc))


def _graph_now(doc):
    graph = {}
    for link in active_links(doc):
        if getattr(link, PROPS["role"], "") == HELPER_ROLE:
            continue
        a, b = part1(link), part2(link)
        graph.setdefault(a.Name, []).append((b, link))
        graph.setdefault(b.Name, []).append((a, link))
    return graph


def _chain_to(graph, start, goals):
    """The shortest chain of links from `start` to one of `goals` (names): [(link, from,
    to)], or None."""
    if start.Name in goals:
        return []
    queue = [start]
    back = {start.Name: None}
    while queue:
        current = queue.pop(0)
        for other, link in graph.get(current.Name, []):
            if other.Name in back:
                continue
            back[other.Name] = (current, link, other)
            if other.Name in goals:
                chain = []
                step = back[other.Name]
                while step is not None:
                    chain.append((step[1], step[0], step[2]))
                    step = back[step[0].Name]
                return list(reversed(chain))
            queue.append(other)
    return None


def _reach(graph, start, cut=None, stop=()):
    """The parts reachable from `start` without crossing link `cut` nor going past parts
    named in `stop`."""
    seen = {start.Name: start}
    queue = [start]
    while queue:
        current = queue.pop()
        if current.Name in stop and current is not start:
            continue
        for other, link in graph.get(current.Name, []):
            if cut is not None and link is cut:
                continue
            if other.Name not in seen:
                seen[other.Name] = other
                queue.append(other)
    return list(seen.values())


def drag_plan(part):
    """What a canvas drag of `part` moves (Fusion's Component Drag), as a dict:

    - {"kind": "held", "why": text}: it cannot move (grounded, or held to a ground by
      rigid joints only);
    - {"kind": "free", "movers": [parts]}: nothing holds it (no joint), or it is the part a
      free group of jointed parts hangs on: it moves (with the group) in the view plane;
    - {"kind": "joint", "joint": J, "side": 0 / 1, "movers": [parts], "anchor": part}: it
      moves along joint J, the first joint with a motion on its way to the ground (or to
      the part its free group hangs on); `side` is the side of J that moves."""
    doc = part.Document
    if is_grounded(part):
        return {
            "kind": "held",
            "why": held_text(part),
        }
    graph = _graph(doc)
    held = {g.ObjectToGround.Name for g in grounds(doc) if g.ObjectToGround is not None}
    group = _reach(graph, part)
    names = {p.Name for p in group}
    anchor = None
    if not names & held:
        if len(group) == 1:
            return {"kind": "free", "movers": [part]}
        anchor = anchor_of(part)
        if anchor is None or anchor is part:
            return {"kind": "free", "movers": group}
        goals = {anchor.Name}
    else:
        goals = names & held
    chain = _chain_to(graph, part, goals)
    if chain is None:
        return {"kind": "free", "movers": [part]}
    locked = None
    for link, near, far in chain:
        if link.JointType == "Fixed" or fusion_type(link) == "rigid":
            continue
        if is_locked(link):
            locked = locked or link
            continue
        movers = [p for p in _reach(graph, near, cut=link, stop=goals) if p.Name not in goals]
        if any(p.Name in held for p in movers):
            movers = [near]
        side = 0 if part1(link) is near else 1
        return {"kind": "joint", "joint": link, "side": side, "movers": movers, "anchor": anchor}
    if anchor is not None:
        return {"kind": "free", "movers": group}
    if locked is not None:
        return {"kind": "held", "why": locked_text(locked)}
    return {
        "kind": "held",
        "why": tr("{part} is held by rigid joints to a grounded component: it does not move.", part=part.Label),
    }


def _hold_free_groups(doc, keep=None):
    """Point Fission 180's hidden auto grounds at the anchors of the free groups (made when
    there are not enough of them yet). Returns the auto grounds in use."""
    anchors = free_anchors(doc, keep)
    pool = auto_grounds(doc)
    while len(pool) < len(anchors):
        group = joint_group(doc, create=True)
        obj = group.newObject("App::FeaturePython", "AutoGround")
        obj.Label = "Free group anchor"
        _joint_module().GroundedJoint(obj, None)
        bodies.add_prop(obj, "App::PropertyString", PROPS["role"], "Fission180")
        setattr(obj, PROPS["role"], AUTO_GROUND_ROLE)
        bodies.hide_from_timeline(obj)
        pool.append(obj)
    for index, obj in enumerate(pool):
        target = anchors[index] if index < len(anchors) else None
        if obj.ObjectToGround is not target:
            obj.ObjectToGround = target
    return pool


def _release_free_groups(pool):
    for obj in pool:
        try:
            if obj.ObjectToGround is not None:
                obj.ObjectToGround = None
        except Exception:
            pass


def _depth(part):
    return len(ancestors(part))


def _nested_solver_parts(doc):
    """Parts the solver moves that sit inside a component: FreeCAD's solver takes every
    part's Placement as a place in one frame, so for the solve these hold their place in
    design coordinates (and get their own back after)."""
    found = {}
    for j in active_links(doc):
        for p in (part1(j), part2(j)):
            if p is not None and container_of(p) is not None:
                found[p.Name] = p
    for g in _python_objects(doc):
        if _is_ground_object(g):
            target = getattr(g, "ObjectToGround", None)
            if target is not None and container_of(target) is not None:
                found[target.Name] = target
    return sorted(found.values(), key=_depth)


def riders(doc):
    """[(component, part, [parts])] of the groups of jointed parts that nothing grounds and that
    hang (by `part`) on nothing but the component they sit in."""
    held = {g.ObjectToGround.Name for g in grounds(doc) if g.ObjectToGround is not None}
    found = []
    for members, links in clusters(doc):
        if not links or held & {m.Name for m in members}:
            continue
        anchor = _group_anchor(members, links)
        home = container_of(anchor)
        if home is not None and not any(m is home or part_within(home, m) for m in members):
            found.append((home, anchor, members))
    return found


def _riding_groups(doc):
    """[(component, where it stands, [parts])] of the free groups held for this solve (see
    _hold_free_groups) by a part that sits inside a component: a nut on a screw, both in a
    clamp's arm. Such a group hangs on nothing but its component, so it goes where that goes."""
    anchors = [g.ObjectToGround for g in auto_grounds(doc) if g.ObjectToGround is not None]
    homes = {a.Name: container_of(a) for a in anchors}
    if not any(homes.values()):
        return []
    found = []
    for members, _links in clusters(doc):
        home = next((homes[m.Name] for m in members if homes.get(m.Name) is not None), None)
        if home is None or any(m is home or part_within(home, m) for m in members):
            continue
        found.append((home, global_placement(home), members))
    return sorted(found, key=lambda ride: _depth(ride[0]))


def _ride_along(rides, solved):
    """Put each riding group where its component went (`solved`: {name: place} the solver gave,
    in design coordinates)."""
    for home, stood, members in rides:
        way = global_placement(home) * stood.inverse()
        for p in sorted(members, key=_depth):
            set_global_placement(p, way * solved[p.Name])


def _run_solver(asm, doc):
    nested = _nested_solver_parts(doc)
    rides = _riding_groups(doc) if nested else []
    riding = {p.Name for _home, _stood, members in rides for p in members}
    saved = {p.Name: App.Placement(p.Placement) for p in nested}
    places = {p.Name: global_placement(p) for p in nested}  # before any of them changes
    for p in nested:
        p.Placement = places[p.Name]  # the solver reads it as a place in design coordinates
    try:
        # FreeCAD's solver writes its own red lines to the Report view when it gives up
        # ("<Assembly> AssemblyObject.cpp(170): Solve failed: iterNo > iterMax", "vector::
        # _M_range_check: __n (which is 84) >= this->size()"): a Rigid joint previewed
        # across a closed loop did (the book's Strandbeest, Joint (J) on the last link
        # before its Type is set). The code it returns is what the dialogs explain
        # (solve_message); its own lines are kept out (wave 7, replay-f).
        from . import preview

        with _only_active(doc), preview.quiet():
            return int(asm.solve())
    finally:
        solved = {p.Name: App.Placement(p.Placement) for p in nested}
        for _home, _stood, members in rides:
            for p in members:  # (those at the top of the design too)
                solved.setdefault(p.Name, App.Placement(p.Placement))
        for p in nested:
            p.Placement = saved[p.Name]
        for _round in range(2 if rides else 1):
            for p in nested:  # parents first: their own place is final when a child is set
                if p.Name not in riding:
                    set_global_placement(p, solved[p.Name])
            _ride_along(rides, solved)


# -- a joint held at its value while the solver closes a loop --------------------------------------
# Driving or dragging one joint of a closed loop (a four-bar linkage) moves its component;
# the other links have to follow. FreeCAD's solver is free to satisfy the loop by turning
# the driven joint back instead (the nearest solution), and it did: the crank went nowhere,
# or two links moved and the rocker stayed (the book parity report, Strandbeest). So for
# that solve the driven joint is held where it was put: it counts as rigid at its present
# value (its type Fixed, its joint origin 1 turned back by what the joint reads now), and
# the solver can only move the rest of the loop.
_HOLD = {}  # joint name -> the frame joint origin 1 is composed with while it is held
HOLDABLE = ("Revolute", "Slider", "Cylindrical")


def in_loop(joint):
    """True when the joint's two components are also tied through other joints (a closed
    loop: a four-bar linkage)."""
    try:
        return _TIED.ask(joint.Document, ("loop", joint.Name), lambda: _in_loop(joint))
    except Exception:
        return False


def _in_loop(joint):
    p1, p2 = part1(joint), part2(joint)
    if p1 is None or p2 is None:
        return False
    return any(p is p2 for p in _reach(_graph(joint.Document), p1, cut=joint))


class _holding:
    """While entered, each of `held` (joints in a closed loop) is rigid at its present
    value for FreeCAD's solver."""

    def __init__(self, held):
        self.held = []
        for joint in held or ():
            try:
                if joint is None or getattr(joint, PROPS["role"], ""):
                    continue
                if is_locked(joint) or (
                    getattr(joint, "JointType", "") in HOLDABLE and in_loop(joint)
                ):
                    self.held.append((joint, joint.JointType))
            except Exception:
                continue

    def __enter__(self):
        for joint, kind in self.held:
            try:
                # (at its value exactly: what a solve leaves, up to 0.0001 mm beside
                # the axis, would be kept and add up over the steps of a drag)
                one, other = to_frame(jcs_global(joint, 0)), to_frame(jcs_global(joint, 1))
                angle, slide = core.joint_value(one, other)
                if is_locked(joint):
                    rel = to_frame(_plc_from_list(locked_at(joint)["place"]))
                    if kind == "Revolute":
                        rel = core.motion_frame(core.joint_value(rel, core.frame())[0], 0.0)
                else:
                    rel = core.motion_frame(
                        0.0 if kind == "Slider" else angle, 0.0 if kind == "Revolute" else slide
                    )
                _HOLD[joint.Name] = core.inverse(rel)
                joint.JointType = "Fixed"
                # (FreeCAD's solve reads the stored joint origin; findPlacement adds the
                # same turn should anything work it out again meanwhile)
                joint.Placement1 = from_frame(
                    core.compose(to_frame(joint.Placement1), _HOLD[joint.Name])
                )
            except Exception as exc:
                _HOLD.pop(joint.Name, None)
                warn("joint %s: could not be held: %s" % (joint.Label, exc))
        return self

    def __exit__(self, *exc):
        for joint, kind in self.held:
            try:
                _HOLD.pop(joint.Name, None)
                if joint.JointType != kind:
                    joint.JointType = kind
                refresh_placements(joint)
            except Exception as problem:
                warn("joint %s: %s" % (getattr(joint, "Label", "?"), problem))
        return False


def say_broken(labels):
    """What solve_message then names as fighting each other."""
    _LAST_BROKEN[:] = sorted(set(labels))
    _LAST_GROUNDED[:], _LAST_RIVALS[:], _LAST_FLIP[0] = [], [], False


def _name_the_fight(doc, code):
    """After a solve that failed, with every part where it was: which joints do not hold there,
    and which others they cannot hold together with (solve_message)."""
    from . import mechanism

    try:
        broken, rivals, _LAST_FLIP[0] = mechanism.fight(doc)
        if not broken:
            return code
        if code == -1:
            _LAST_GROUNDED[:] = []
        _LAST_BROKEN[:] = sorted({b.Label for b in broken})
        _LAST_RIVALS[:] = [
            tr("{joint} (locked)", joint=j.Label) if is_locked(j) else j.Label for j in rivals
        ]
        log("%s cannot hold with: %s" % (", ".join(_LAST_BROKEN), ", ".join(_LAST_RIVALS) or "?"))
        return -2
    except Exception as exc:
        warn("joints: which fight: %s" % exc)
        return code


#: with more joints than this, joints that do not hold are brought together by our own solver
#: first: FreeCAD's takes 10 s for 60 parts (minutes for 150) to say that they cannot hold, and
#: the window stands still meanwhile
SOLVER_LINKS = 16


def solve(doc, keep=None, hold=None, quiet=False):
    """Put every component where its joints (_solve_joints) and tangent relationships
    (mechanism.settle) want it; 0 when that worked, see solve_message."""
    _LAST_RIVALS[:], _LAST_FLIP[0] = [], False
    if _all_exact(doc):
        code = 0  # (FreeCAD's solver takes 2 s for 150 parts, to move nothing)
        _LAST_BROKEN[:] = []
    else:
        code = None
        held = list(hold) if isinstance(hold, (list, tuple)) else [hold]
        if keep is None and len(active_links(doc)) > SOLVER_LINKS:
            from . import mechanism

            _LAST_GROUNDED[:] = []
            mended = mechanism.mend(doc, held=held)
            code = 0 if mended else -2 if mended is False else None
            if code == -2:
                _LAST_BROKEN[:] = sorted({b.Label for b in broken_joints(doc)})
                if not quiet:
                    code = _name_the_fight(doc, code)
                return code
        if code is None:
            code = _solve_joints(doc, keep, hold, quiet)
    if code in (-1, -2) and not quiet:
        from . import mechanism

        if mechanism.mend(doc):
            log("the joints hold now")
            code = 0
        else:
            code = _name_the_fight(doc, code)
    if code == 0:
        try:
            from . import mechanism, tangent

            if tangent.tangents(doc):
                stood = placements(doc)
                held = hold if isinstance(hold, (list, tuple)) else [hold]
                code = mechanism.settle(doc, held)
                if code != 0:
                    apply_placements(doc, stood)
        except Exception as exc:
            warn("tangent relationships: %s" % exc)
    return code


def _all_exact(doc):
    """True when every joint holds to the last digits already: nothing is left to solve."""
    if assembly(doc) is None:
        return True
    try:
        return all(satisfied(j, 1e-7, 1e-13) for j in active_links(doc))
    except Exception:
        return False


def _solve_joints(doc, keep=None, hold=None, quiet=False):
    """Run FreeCAD's solver; 0 when it worked (see solve_message): -2 when it said it did
    but the joints are not all satisfied. A group of jointed parts that nothing grounds is
    held by one of its parts for the solve (`keep`, or its oldest joint's component 2).
    `hold`: a joint (or joints) just driven: in a closed loop it stays at its value and
    the rest of the loop follows (see _holding). `quiet`: a try, whose failure is no news
    (joints_reach)."""
    asm = assembly(doc)
    if asm is None:
        return 0
    pool, stood = [], []
    held = hold if isinstance(hold, (list, tuple)) else ([hold] if hold is not None else [])
    try:
        _hold_around_pinned(doc)  # (one was moved into another component, or deleted)
        stood = _standing(doc)
        pool = _hold_free_groups(doc, keep)
        held = list(held) + [j for j in active_links(doc) if is_locked(j) and j not in held]
        with _holding(held):
            code = _run_solver(asm, doc)
        if code == 0:
            _keep_grounded(doc, stood, pool)
    except Exception as exc:
        warn("joints: solve failed: %s" % exc)
        return -1
    finally:
        _release_free_groups(pool)
    if code == -6:
        return 0  # nothing jointed and nothing grounded: nothing to solve
    if code == 0:
        broken = broken_joints(doc)
        _LAST_BROKEN[:] = sorted({b.Label for b in broken})
        if broken:
            if not quiet:
                log("joints the solver could not satisfy: %s" % ", ".join(_LAST_BROKEN))
            _LAST_GROUNDED[:] = next(
                (
                    [part1(b).Label, part2(b).Label]
                    for b in broken
                    if is_joint(b) and is_grounded(part1(b)) and is_grounded(part2(b))
                ),
                [],
            )
            _put_back(stood)
            return -2
    return code


def _keep_grounded(doc, stood, pool):
    """FreeCAD's solver moves the grounded components too: by a hair in a good solve (a visible
    tilt after the hundreds of a drag), by any angle to close a loop that cannot reach so far.
    They go back exactly; the joints on them then tell whether the answer holds. (Only a hair
    that they cannot do without is left.)"""
    fixed = {
        g.ObjectToGround.Name
        for g in list(grounds(doc)) + list(pool)
        if g.ObjectToGround is not None
    }
    moved = [(p, plc, App.Placement(p.Placement)) for p, plc in stood if p.Name in fixed]
    moved = [m for m in moved if not same_place(m[1], m[2])]
    if not moved:
        return
    links = [j for j in active_links(doc) if {part1(j).Name, part2(j).Name} & fixed]
    held = [j for j in links if satisfied(j)]
    for part, plc, _solved in moved:
        part.Placement = plc
    if all(satisfied(j) for j in held):
        return
    if all(same_place(plc, solved, 1e-6) for _part, plc, solved in moved):
        for part, _plc, solved in moved:
            part.Placement = solved


def _standing(doc):
    """[(part, its Placement)] of every part the solver can move."""
    found = {}
    for link in active_links(doc):
        for part in (part1(link), part2(link)):
            found[part.Name] = part
    return [(part, App.Placement(part.Placement)) for part in found.values()]


def _put_back(stood):
    """The solver said it was done and left the parts torn apart (two grounded components a
    joint pulls at were turned into each other, grounded or not, and went further at every
    recompute): they stand where they stood before it."""
    for part, plc in stood:
        try:
            if not same_place(part.Placement, plc):
                part.Placement = plc
        except Exception as exc:
            warn("joints: %s" % exc)


def needs_solve(doc):
    """True when an active joint is not satisfied (geometry changed under it, an undo...)."""
    try:
        if assembly(doc) is None:
            return False
        from . import tangent

        return bool(broken_joints(doc)) or (bool(tangent.tangents(doc)) and bool(tangent.broken(doc)))
    except Exception:
        return False


SOLVE_MESSAGES = {
    0: "",
    -6: tr("No component is grounded, so nothing holds the assembly: ground one (right-click a "
    "body in the browser)."),
    -1: tr("The joints cannot all be satisfied together (one of them fights another). Undo the "
    "last change or suppress a joint."),
}


def solve_message(code):
    if code == 0:
        return ""
    if code == -2 and _LAST_GROUNDED:
        return tr(
            "{first} and {second} are both grounded, so the joint can move neither. Right-click one in the "
            "browser > Unground From Parent.",
            first=_LAST_GROUNDED[0],
            second=_LAST_GROUNDED[1],
        )
    if code == -2:
        return core.fighting(_LAST_BROKEN, _LAST_RIVALS, _LAST_FLIP[0])
    return SOLVE_MESSAGES.get(code, tr("The solver could not place the components (code {code}).", code=code))


# -- values, limits, driving -----------------------------------------------------------------------
def slide_axis(joint):
    """The joint origin 2 axis a slide is measured along: a Pin-Slot's slot, else Z."""
    if fusion_type(joint) == "pinslot":
        return _json(joint, PROPS["axes"], default_axes("pinslot")).get("slide", "x")
    return "z"


ANGLE_PROP = "Fission180Angle"  # the angle a joint was last driven to, whole turns included


def stored_angle(joint):
    try:
        text = getattr(joint, ANGLE_PROP, "") if ANGLE_PROP in joint.PropertiesList else ""
        return float(text) if text not in ("", None) else None
    except Exception:
        return None


def store_angle(joint, angle):
    """Remember the angle (with its whole turns: a joint turned 360 degrees looks the same
    as at 0, but a gear linked to it is one turn further on)."""
    try:
        if angle is None and ANGLE_PROP not in joint.PropertiesList:
            return
        bodies.add_prop(joint, "App::PropertyString", ANGLE_PROP, "Fission180")
        text = "" if angle is None else repr(round(float(angle), 9))
        if getattr(joint, ANGLE_PROP) != text:
            setattr(joint, ANGLE_PROP, text)
    except Exception as exc:
        warn("joint %s: %s" % (getattr(joint, "Label", "?"), exc))


def value(joint):
    """(angle in degrees, slide in mm) of the joint now; the angle counts whole turns from
    where it was last driven (a pinion turned once reads 360, not 0)."""
    angle, slide = core.joint_value(
        to_frame(jcs_global(joint, 0)), to_frame(jcs_global(joint, 1)), slide_axis(joint)
    )
    known = stored_angle(joint)
    if known is not None:
        angle = motion_core.unwrap(angle, known)
    return angle, slide


# Joint limits typed as a parameter or formula (Fusion: "each change you make to joint limits
# has a parameter associated with it"): Minimum / Maximum are expressions on FreeCAD's own
# AngleMin / AngleMax / LengthMin / LengthMax (the solver reads those), Rest one on a property
# of its own; follow_limit_formulas keeps the joint inside limits that a parameter moved.
LIMIT_PROPS = {
    ("angle", "min"): "AngleMin",
    ("angle", "max"): "AngleMax",
    ("slide", "min"): "LengthMin",
    ("slide", "max"): "LengthMax",
}
REST_FORMULAS = {
    "angle": ("Fission180FormulaAngleRest", "App::PropertyAngle"),
    "slide": ("Fission180FormulaSlideRest", "App::PropertyDistance"),
}


def _limit_prop(kind, key):
    if key == "rest":
        return REST_FORMULAS[kind][0]
    return LIMIT_PROPS[(kind, key)]


def limit_formulas(joint):
    """{"angle": {key: formula}, "slide": {...}} of the limits that follow a parameter."""
    from . import preview

    out = {"angle": {}, "slide": {}}
    try:
        engine = dict(joint.ExpressionEngine)
    except Exception:
        return out
    for kind in ("angle", "slide"):
        for key in ("min", "max", "rest"):
            prop = _limit_prop(kind, key)
            if prop in engine and prop in joint.PropertiesList:
                text = preview.formula_of(joint, prop)
                if text:
                    out[kind][key] = text
    return out


def set_limit_formulas(joint, angle=None, slide=None):
    """Bind the limits typed as a parameter or formula (each {key: text}; None leaves that
    kind as it is); a limit without one (a number, or switched off) loses its expression."""
    from . import preview

    any_formula = False
    for kind, formulas in (("angle", angle), ("slide", slide)):
        if formulas is None:
            continue
        lim = limits(joint)[kind]
        engine = dict(joint.ExpressionEngine)
        for key in ("min", "max", "rest"):
            prop = _limit_prop(kind, key)
            text = (formulas.get(key) or "").strip() if lim[key] is not None else ""
            if text:
                any_formula = True
                if key == "rest" and prop not in joint.PropertiesList:
                    joint.addProperty(
                        REST_FORMULAS[kind][1], prop, "Fission180", "Rest, following its formula"
                    )
                    setattr(joint, prop, float(lim["rest"]))
                preview.set_formula(joint, prop, text)
            elif prop in joint.PropertiesList and prop in engine:
                joint.setExpression(prop, None)
    if any_formula:
        try:  # (without the GUI nothing else looks after a recompute)
            from . import pattern

            pattern.install_count_watch()
        except Exception:
            pass


def _rest_formula_value(joint, kind):
    prop = REST_FORMULAS[kind][0]
    try:
        if prop in joint.PropertiesList and prop in dict(joint.ExpressionEngine):
            value = getattr(joint, prop)
            return float(getattr(value, "Value", value))
    except Exception:
        pass
    return None


def follow_limit_formulas(doc):
    """Joints whose limits follow a parameter: one standing outside the limits a parameter
    change gave goes to the nearest one (as Fusion keeps a joint inside its limits). True
    when a part moved (the caller recomputes). Never raises."""
    moved_any = False
    before = None
    for joint in joints(doc):
        try:
            found = limit_formulas(joint)
            if not (found["angle"] or found["slide"]):
                continue
            if bool(getattr(joint, "Suppressed", False)) or rolled_back(joint):
                continue
            if before is None:
                before = {p.Name: App.Placement(p.Placement) for p in parts(doc)}
            if keep_in_limits(joint):
                log("%s stays inside its limits (a parameter changed them)" % joint.Label)
                moved_any = True
        except Exception as exc:
            warn("%s: could not follow its limits: %s" % (getattr(joint, "Label", "joint"), exc))
    if moved_any and before:
        try:  # (a change of the model, as an edit of the limits: no pending move)
            accept_places(
                doc,
                [p for p in parts(doc) if p.Name in before
                 and not p.Placement.isSame(before[p.Name], 1e-9)],
            )
        except Exception as exc:
            warn("joint limits: %s" % exc)
    return moved_any


def limits(joint):
    """{"angle": {"min", "max", "rest"}, "slide": {...}} with None for an unset value."""
    rest = dict(_json(joint, PROPS["rest"], {"angle": None, "slide": None}))
    for kind in ("angle", "slide"):  # a Rest that follows a parameter: as it is now
        if rest.get(kind) is not None:
            follows = _rest_formula_value(joint, kind)
            if follows is not None:
                rest[kind] = follows
    return {
        "angle": {
            "min": joint.AngleMin.Value if joint.EnableAngleMin else None,
            "max": joint.AngleMax.Value if joint.EnableAngleMax else None,
            "rest": rest.get("angle"),
        },
        "slide": {
            "min": joint.LengthMin.Value if joint.EnableLengthMin else None,
            "max": joint.LengthMax.Value if joint.EnableLengthMax else None,
            "rest": rest.get("slide"),
        },
    }


def set_limits(joint, angle=None, slide=None):
    """Set the limits (each a dict with min / max / rest, None = off); the rest must lie
    inside the range."""
    rest = _json(joint, PROPS["rest"], {"angle": None, "slide": None})
    if angle is not None:
        a = core.normalize_limits(angle)
        joint.EnableAngleMin = a["min"] is not None
        joint.EnableAngleMax = a["max"] is not None
        if a["min"] is not None:
            joint.AngleMin = a["min"]
        if a["max"] is not None:
            joint.AngleMax = a["max"]
        rest["angle"] = a["rest"]
    if slide is not None:
        s = core.normalize_limits(slide)
        joint.EnableLengthMin = s["min"] is not None
        joint.EnableLengthMax = s["max"] is not None
        if s["min"] is not None:
            joint.LengthMin = s["min"]
        if s["max"] is not None:
            joint.LengthMax = s["max"]
        rest["slide"] = s["rest"]
    _set_json(joint, PROPS["rest"], rest)


def has_angle(joint):
    return fusion_type(joint) in core.HAS_ANGLE


def has_slide(joint):
    return fusion_type(joint) in core.HAS_DISTANCE


LOCK_PROP = "Fission180Locked"  # Fusion's Lock: the joint stays at the value it has
LOCK_PLACE = "Fission180LockedAt"  # JSON: where that is (locked_at)


def is_locked(joint):
    """True when the joint is locked where it stands (Fusion's Lock): it can be edited, and its
    limits, but nothing moves it until it is unlocked."""
    try:
        return bool(getattr(joint, LOCK_PROP, False))
    except Exception:
        return False


def set_locked(joint, on=True):
    """Lock or unlock a joint (the caller holds the undo step). True when that changed it."""
    if on and fusion_type(joint) == "rigid":
        raise JointError(tr("{joint} is rigid: it has no motion to lock.", joint=joint.Label))
    if is_locked(joint) == bool(on):
        return False
    bodies.add_prop(joint, "App::PropertyBool", LOCK_PROP, "Fission180")
    bodies.add_prop(joint, "App::PropertyString", LOCK_PLACE, "Fission180")
    setattr(joint, LOCK_PROP, bool(on))
    keep_lock_here(joint)
    log("%s %s" % (joint.Label, "locked" if on else "unlocked"))
    return True


def keep_lock_here(joint):
    """A locked joint is locked where it stands now (just locked, or its dialog moved it)."""
    if LOCK_PLACE not in joint.PropertiesList:
        return
    held = {}
    if is_locked(joint):
        angle, slide = value(joint)
        one, other = to_frame(jcs_global(joint, 0)), to_frame(jcs_global(joint, 1))
        held = {
            "place": _plc_list(from_frame(core.relative(one, other))),
            "angle": angle,
            "slide": slide,
        }
    _set_json(joint, LOCK_PLACE, held)


def locked_at(joint):
    """{"place": joint origin 1 seen from joint origin 2, "angle", "slide"} of a locked joint."""
    held = _json(joint, LOCK_PLACE)
    if "place" not in held:
        keep_lock_here(joint)
        held = _json(joint, LOCK_PLACE)
    return held


def locked_text(joint):
    """Why a locked joint does not move, and what to do."""
    return tr("{joint} is locked: right-click it in the browser > Unlock to move it.", joint=joint.Label)


def bounds(joint):
    """limits(joint) as a move finds them: a locked joint stays where it is."""
    out = limits(joint)
    if is_locked(joint):
        held = locked_at(joint)
        angle, slide = held["angle"], held["slide"]
        out["angle"].update(min=angle, max=angle)
        out["slide"].update(min=slide, max=slide)
    return out


def driven_part(joint):
    """The side a drive moves (the free one), with the index of its joint origin. When both
    sides are held by other joints (a closed loop) the side that is not grounded moves and
    the solver carries the rest of the loop."""
    side = moving_side(joint)
    if side is None:
        p1, p2 = part1(joint), part2(joint)
        if is_grounded(p1) and is_grounded(p2):
            raise JointError(
                tr(
                    "{first} and {second} are both grounded: unground one to drive {joint}.",
                    first=p1.Label,
                    second=p2.Label,
                    joint=joint.Label,
                )
            )
        side = 1 if is_grounded(p1) else 0
    return (part1(joint) if side == 0 else part2(joint)), side


def own_link(joint):
    """The active motion link that ties this joint's turn to its own slide (Fusion's Link
    with Same Joint: a Cylindrical joint that screws), or None."""
    try:
        for link in motion_links(joint.Document):
            if link.Joint1 is joint and link.Joint2 is joint:
                if not getattr(link, "Suppressed", False) and not rolled_back(link):
                    return link
    except Exception:
        pass
    return None


def own_ratio(joint):
    """(leading motion, following motion, ratio, offset) of a joint whose own motions are
    tied (following = ratio x leading + offset), or None."""
    link = own_link(joint)
    if link is None:
        return None
    data = link_data(link)
    first = data["motion1"] or "angle"
    second = data["motion2"] or ("slide" if first == "angle" else "angle")
    if first == second:
        return None
    ratio = motion_core.link_ratio(data["value1"], data["value2"], data["reverse"])
    return first, second, ratio, data["offset"]


def tie_own_motions(joint, angle=None, slide=None, lead=None):
    """A joint whose turn and slide are tied (a screw): the motion asked for takes the other
    along. Both asked for: `lead` ("angle" / "slide") says which one counts, else the
    link's first. Returns (angle, slide); unchanged for any other joint."""
    tied = own_ratio(joint)
    if tied is None or (angle is None and slide is None):
        return angle, slide
    first, second, ratio, offset = tied
    values = {"angle": angle, "slide": slide}
    leading = "second" if lead == second and values[second] is not None else "first"
    values[first], values[second] = motion_core.tied_values(
        ratio, offset, values[first], values[second], leading
    )
    return values["angle"], values["slide"]


def past_limits(joint, angle=None, slide=None, got=None):
    """Sentences for the asked angle / slide that lie past the joint's limits, or those of a
    joint its motion links take along (it stops at them): Drive Joints' note and the AI's
    drive_joint answer say the same. `got`: what the joint reads now (value): a closed loop
    that could not follow so far says so too. "" if none."""
    if is_locked(joint):
        return locked_text(joint)
    try:
        lim = reach_limits(joint)
        for side in lim.values():
            side["by"] = {k: j.Label for k, j in side.get("by", {}).items() if j is not None}
        said = []
        for has, asked, kind, unit, index in (
            (has_angle(joint), angle, "angle", "degrees", 0),
            (has_slide(joint), slide, "slide", "mm", 1),
        ):
            if not has or asked is None:
                continue
            text = core.past_limit(asked, lim[kind], unit)
            if not text and got is not None and abs(got[index] - asked) > 1e-3:
                text = tr(
                    "The other joints let {joint} go no further than {reached}: it stops there.",
                    joint=joint.Label,
                    reached=core.amount_text(round(got[index], 3), unit),
                )
            said.append(text)
        return tjoin(" ", [s for s in said if s])
    except Exception as exc:
        warn("joint %s: %s" % (getattr(joint, "Label", "?"), exc))
        return ""


def reach_limits(joint):
    """limits(joint), narrowed to where every joint its motion links take along stays inside
    its own Minimum and Maximum: a follower at its limit stops the joint that leads it (each
    side also says "by": the joint whose limit it is, None for its own)."""
    out = bounds(joint)
    for motion in motions_of(joint):
        low, high = out[motion]["min"], out[motion]["max"]
        if low is not None and high is not None and low > high:
            low, high = high, low
        by = {"min": None, "max": None}
        # (joint, its motion, how far it goes per unit of ours, and where at our 0)
        queue, seen = [(joint, motion, 1.0, 0.0)], {(joint.Name, motion)}
        while queue:
            at, mine, scale, shift = queue.pop(0)
            for link in motion_links(joint.Document):
                if getattr(link, "Suppressed", False) or rolled_back(link):
                    continue
                if link.Joint1 is None or link.Joint2 is None:
                    continue
                if at is joint and link.Joint1 is link.Joint2:
                    continue  # its own turn and slide: tied by clamp_values
                data = link_data(link)
                ratio = motion_core.link_ratio(data["value1"], data["value2"], data["reverse"])
                first = data["motion1"] or default_motion(link.Joint1)
                second = data["motion2"] or default_motion(link.Joint2)
                if link.Joint1 is link.Joint2 and first == second:
                    continue
                if link.Joint1 is at and first == mine:
                    other, theirs = link.Joint2, second
                    k, c = ratio * scale, ratio * shift + data["offset"]
                elif link.Joint2 is at and second == mine and abs(ratio) > 1e-12:
                    other, theirs = link.Joint1, first
                    k, c = scale / ratio, (shift - data["offset"]) / ratio
                else:
                    continue
                if (other.Name, theirs) in seen or abs(k) < 1e-12:
                    continue
                seen.add((other.Name, theirs))
                queue.append((other, theirs, k, c))
                if getattr(other, "Suppressed", False):
                    continue
                lim = bounds(other)[theirs]
                ends = [None if v is None else (v - c) / k for v in (lim["min"], lim["max"])]
                if None not in ends:
                    ends.sort()
                elif k < 0:
                    ends.reverse()
                if ends[0] is not None and (low is None or ends[0] > low):
                    low, by["min"] = ends[0], other
                if ends[1] is not None and (high is None or ends[1] < high):
                    high, by["max"] = ends[1], other
        if low is not None and high is not None and low > high + 1e-9:
            continue  # no place suits them all (a link made outside the limits): its own count
        out[motion].update(min=low, max=high, by=by)
    return out


def clamp_values(joint, angle=None, slide=None, lead=None, links=True):
    """(angle, slide) kept inside the joint's limits, and those of the joints its motion links
    take along (`links`, see reach_limits); None for a motion it does not have. A joint whose
    own motions are tied (tie_own_motions) keeps them tied: a limit reached by one stops the
    other too."""
    lim = reach_limits(joint) if links else bounds(joint)
    tied = own_ratio(joint) is not None and (angle is not None or slide is not None)
    if tied:
        angle, slide = tie_own_motions(joint, angle, slide, lead)

    def inside(a, s):
        if a is not None:
            a = core.clamp(a, lim["angle"]["min"], lim["angle"]["max"])
        if s is not None:
            s = core.clamp(s, lim["slide"]["min"], lim["slide"]["max"])
        return a, s

    wanted = (angle, slide)
    angle, slide = inside(angle, slide)
    if tied and (angle, slide) != wanted:
        # a limit cut one motion short: the other stops with it
        for held in ("slide", "angle"):
            got = {"angle": angle, "slide": slide}
            asked = {"angle": wanted[0], "slide": wanted[1]}
            if got[held] is not None and asked[held] is not None and got[held] != asked[held]:
                kept = {held: got[held]}
                angle, slide = tie_own_motions(
                    joint, kept.get("angle"), kept.get("slide"), lead=held
                )
                angle, slide = inside(angle, slide)
                break
    if not has_angle(joint):
        angle = None
    if not has_slide(joint):
        slide = None
    return angle, slide


def drive(joint, angle=None, slide=None, do_solve=True, links=True, keep=None, path=None):
    """Put the joint at an angle and / or slide (clamped to its limits) by moving the free
    component and whatever hangs on it, then solve so the rest of the chain follows. The
    joints a motion link ties to it follow (`links`). In a closed loop it goes as far as the
    loop lets it (`path`: the joints_reach.LoopPath of a drag or a dialog that drives it again
    and again). Returns (angle, slide) actually set."""
    from . import joints_reach

    angle, slide = clamp_values(joint, angle, slide, links=links)
    part, side = driven_part(joint)
    if do_solve and links and path is None:
        from . import mechanism

        path = mechanism.path_for(joint)
        if path is not None:
            return path.go(angle, slide)
    elif do_solve and links and not isinstance(path, joints_reach.LoopPath):
        return path.go(angle, slide)
    if do_solve and links and joint.JointType in HOLDABLE and joints_reach.loops(joint):
        return (path or joints_reach.LoopPath(joint, keep)).go(angle, slide)
    before = _standing(joint.Document) if do_solve else []
    counted = [(j, stored_angle(j)) for j in joints(joint.Document)] if do_solve else []
    place_joint(joint, angle, slide, side, part)
    if links:
        follow_links(joint)
    if do_solve:
        if solve(joint.Document, keep=keep, hold=joint) != 0:
            # the loop cannot follow that far: the solver brings the joint back to where
            # everything still fits; when nothing does, nothing moved
            if solve(joint.Document, keep=keep) != 0:
                _put_back(before)
                for other, turned in counted:  # (the joints its links took along too)
                    store_angle(other, turned)
    return value(joint)


def lone_side(joint):
    """(part, side) that moves when the joint plays alone (Fusion's Animate Joint, Preview
    Motion): component 1, or component 2 when component 1 is grounded."""
    p1, p2 = part1(joint), part2(joint)
    if is_grounded(p1) and not is_grounded(p2):
        return p2, 1
    return p1, 0


def drive_alone(joint, angle=None, slide=None):
    """Put the joint at an angle and / or slide (within its limits) by moving only its own
    component, as if nothing else held it: no other joint, no motion link, no solve.
    Returns (angle, slide) as the joint reads then."""
    angle, slide = clamp_values(joint, angle, slide, links=False)
    part, side = lone_side(joint)
    place_joint(joint, angle, slide, side, movers=[part])
    return value(joint)


def loop_path(joint):
    """For a dialog or an animation that drives the joint again and again: a
    joints_reach.LoopPath (a closed loop) or a mechanism.Path (tangent faces, a locked joint, parts
    it can push or run into with contact sets on); None when it just goes there."""
    from . import joints_reach, mechanism

    path = mechanism.path_for(joint, pairs=None)
    if path is not None:
        return path
    if joint.JointType not in HOLDABLE or not joints_reach.loops(joint):
        return None
    return joints_reach.LoopPath(joint)


def drive_until_contact(joint, angle=None, slide=None, path=None):
    """drive(), but with contact sets on the parts stop where they touch: the joint goes
    the part of the way it can. `path`: see loop_path. Returns (angle, slide, blocked pair or
    None)."""
    path = path or loop_path(joint)
    if path is None:
        got = drive(joint, angle, slide)
        return got[0], got[1], None
    got = path.go(*clamp_values(joint, angle, slide))
    return got[0], got[1], path.hit


def place_joint(joint, angle=None, slide=None, side=0, part=None, movers=None):
    """Move one side of a joint so it reads `angle` / `slide` (already within limits):
    side 0 moves component 1 (and what hangs on it), side 1 component 2; `movers` (a list
    of parts) replaces what hangs on the moving side."""
    if angle is None and slide is None:
        return
    jcs1 = to_frame(jcs_global(joint, 0))
    jcs2 = to_frame(jcs_global(joint, 1))
    T = core.drive_transform(jcs1, jcs2, angle, slide, slide_axis(joint))
    if side == 1:
        # component 2 moves instead: the same relative motion, the other way round
        T = core.inverse(T)
    if movers is not None:
        move_parts(movers, from_frame(T))
    else:
        if part is None:
            part = part1(joint) if side == 0 else part2(joint)
        move_part(part, from_frame(T), joint)
    if angle is not None:
        store_angle(joint, angle)


# -- motion links ----------------------------------------------------------------------------------
LINK_PROP = "Fission180Link"  # JSON: value1, value2, reverse, motion1, motion2, offset


class MotionLinkProxy:
    """Fusion's Motion Link: two joints whose motions are tied (a gear and a rack). Saved
    as "fission180.joints.MotionLinkProxy": keep the name."""

    def __init__(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def setup(self, obj):
        bodies.add_prop(obj, "App::PropertyLink", "Joint1", "Motion Link", hidden=False)  # no-tr
        bodies.add_prop(obj, "App::PropertyLink", "Joint2", "Motion Link", hidden=False)  # no-tr
        bodies.add_prop(obj, "App::PropertyString", LINK_PROP, "Fission180")
        if not obj.hasExtension("App::SuppressibleExtensionPython"):
            obj.addExtension("App::SuppressibleExtensionPython")
        mark_rolling(obj)

    def onDocumentRestored(self, obj):
        self.setup(obj)

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


def is_motion_link(obj):
    try:
        return getattr(obj, TYPE_PROP, "") == "MotionLink"
    except Exception:
        return False


def motion_links(doc):
    # (App::FeaturePython only: a drive step asks this, and a robot has 6000 objects)
    return sorted((o for o in _python_objects(doc) if is_motion_link(o)), key=lambda o: o.ID)


def motions_of(joint):
    """The motions a joint offers a link: "angle" (degrees) and / or "slide" (mm)."""
    out = []
    if has_angle(joint):
        out.append("angle")
    if has_slide(joint):
        out.append("slide")
    return out


def default_motion(joint):
    kind = fusion_type(joint)
    if kind in ("slider",):
        return "slide"
    motions = motions_of(joint)
    return motions[0] if motions else ""


# A Motion Link's two values typed as a parameter or formula (a ratio from a gear's teeth or
# a pinion's circumference): an expression on a property of its own on the link, its type
# the motion's (an angle or a distance); follow_link_formulas redefines the link with the
# values the formulas give now, the joints staying where they stand (as an edit does).
LINK_FORMULAS = {"value1": "Fission180FormulaValue1", "value2": "Fission180FormulaValue2"}
_LINK_KINDS = {"angle": "App::PropertyAngle", "slide": "App::PropertyDistance"}


def link_formula_values(link):
    """{"value1" / "value2": the value its formula gives now} of the values that follow one."""
    found = {}
    try:
        engine = dict(link.ExpressionEngine)
        names = link.PropertiesList
    except Exception:
        return found
    for key, prop in LINK_FORMULAS.items():
        if prop in names and prop in engine:
            value = getattr(link, prop)
            found[key] = float(getattr(value, "Value", value))
    return found


def link_formulas(link):
    from . import preview

    out = {}
    for key in link_formula_values(link):
        text = preview.formula_of(link, LINK_FORMULAS[key])
        if text:
            out[key] = text
    return out


def set_link_formulas(link, formulas):
    """Bind the link's values typed as a parameter or formula ({"value1": text, ...}); a value
    that is a number again loses its expression. A property of the other motion's kind (the
    joint's motion changed) is made again."""
    from . import preview

    data = _json(link, LINK_PROP)
    any_formula = False
    for index, (key, prop) in enumerate(sorted(LINK_FORMULAS.items()), start=1):
        text = ((formulas or {}).get(key) or "").strip()
        kind = _LINK_KINDS.get(data.get("motion%d" % index) or "angle", "App::PropertyAngle")
        if prop in link.PropertiesList and (
            not text or link.getTypeIdOfProperty(prop) != kind
        ):
            if prop in dict(link.ExpressionEngine):
                link.setExpression(prop, None)
            if text:
                link.removeProperty(prop)
        if not text:
            continue
        any_formula = True
        if prop not in link.PropertiesList:
            link.addProperty(kind, prop, "Fission180", "Joint %d's value, following its formula" % index)
            setattr(link, prop, float(data.get(key, 0.0)))
        preview.set_formula(link, prop, text)
    if any_formula:
        try:  # (without the GUI nothing else looks after a recompute)
            from . import pattern

            pattern.install_count_watch()
        except Exception:
            pass


def follow_link_formulas(doc):
    """Motion links whose values follow a parameter: where a parameter changed them, the link
    is redefined with the new values, both joints staying where they stand (as an edit of
    the link does: the new ratio counts from here). True when a link changed."""
    changed = False
    for link in motion_links(doc):
        try:
            values = link_formula_values(link)
            if not values:
                continue
            data = link_data(link)
            if all(abs(v - data[k]) < 1e-9 for k, v in values.items()):
                continue
            new = dict(data, **values)
            set_motion_link(
                link, link.Joint1, link.Joint2, new["value1"], new["value2"],
                new["reverse"], new["motion1"], new["motion2"],
            )
            log("%s follows its values: %g : %g" % (link.Label, new["value1"], new["value2"]))
            changed = True
        except Exception as exc:
            warn("%s: could not follow its values: %s" % (getattr(link, "Label", "link"), exc))
    return changed


def link_data(link):
    data = {
        "value1": 360.0,
        "value2": 360.0,
        "reverse": False,
        "motion1": "",
        "motion2": "",
        "offset": 0.0,
    }
    data.update(_json(link, LINK_PROP))
    return data


def joint_motion_value(joint, motion):
    angle, slide = value(joint)
    return angle if motion == "angle" else slide


def _check_link(joint1, joint2, motion1, motion2):
    if joint1 is None or joint2 is None:
        raise JointError(tr("Pick two joints to link."))
    if joint1 is joint2:
        # Fusion's Link with Same Joint: one joint's turn tied to its own slide (a screw)
        if len(motions_of(joint1)) < 2:
            raise JointError(
                tr("{joint} has one motion only: Link with Same Joint needs a joint that both turns "
                "and slides (Cylindrical, Pin-Slot).", joint=joint1.Label)
            )
        if motion1 == motion2:
            raise JointError(tr("Link the joint's turn with its slide (two different motions)."))
    for joint, motion in ((joint1, motion1), (joint2, motion2)):
        if fusion_type(joint) == "rigid":
            raise JointError(tr("{joint} is rigid: it has no motion to link.", joint=joint.Label))
        if motion not in motions_of(joint):
            raise JointError(
                tr("{joint} cannot turn.", joint=joint.Label)
                if motion == "angle"
                else tr("{joint} cannot slide.", joint=joint.Label)
            )


def _checked_ratio(value1, value2, reverse):
    """The link's ratio; a JointError that says what to do when the values give none."""
    if not (math.isfinite(float(value1)) and math.isfinite(float(value2))):
        raise JointError(tr("A motion link needs two plain numbers."))
    try:
        return motion_core.link_ratio(value1, value2, reverse)
    except motion_core.LinkError as exc:
        raise JointError(str(exc))


def set_motion_link(link, joint1, joint2, value1, value2, reverse=False, motion1="", motion2=""):
    """(Re)define a motion link; both joints keep where they are now."""
    motion1 = motion1 or default_motion(joint1)
    motion2 = motion2 or default_motion(joint2)
    if joint1 is joint2 and motion1 == motion2:
        motion2 = "slide" if motion1 == "angle" else "angle"
    _check_link(joint1, joint2, motion1, motion2)
    ratio = _checked_ratio(value1, value2, reverse)
    offset = motion_core.link_offset(
        ratio, joint_motion_value(joint1, motion1), joint_motion_value(joint2, motion2)
    )
    link.Joint1 = joint1
    link.Joint2 = joint2
    _set_json(
        link,
        LINK_PROP,
        {
            "value1": float(value1),
            "value2": float(value2),
            "reverse": bool(reverse),
            "motion1": motion1,
            "motion2": motion2,
            "offset": offset,
        },
    )
    return link


def create_motion_link(doc, joint1, joint2, value1, value2, reverse=False, motion1="", motion2=""):
    first = motion1 or (default_motion(joint1) if joint1 is not None else "")
    second = motion2 or (default_motion(joint2) if joint2 is not None else "")
    if joint1 is not None and joint1 is joint2 and first == second:
        second = "slide" if first == "angle" else "angle"
    _check_link(joint1, joint2, first, second)
    _checked_ratio(value1, value2, reverse)  # before anything is made
    joint_group(doc, create=True)
    link = doc.addObject("App::FeaturePython", "MotionLink")
    link.Label = "Motion Link %d" % core.label_number(
        [o.Label for o in motion_links(doc)], "Motion Link"
    )
    MotionLinkProxy(link)
    bodies.mark(link, "MotionLink")
    place_step(link)
    set_motion_link(link, joint1, joint2, value1, value2, reverse, motion1, motion2)
    return link


def links_of(joint):
    """The active motion links that tie `joint` to another one."""
    out = []
    for link in motion_links(joint.Document):
        if getattr(link, "Suppressed", False) or rolled_back(link):
            continue
        if link.Joint1 is joint or link.Joint2 is joint:
            if link.Joint1 is not None and link.Joint2 is not None:
                out.append(link)
    return out


def follow_links(joint, seen=None):
    """The joints tied to `joint` by motion links go where their links say (and theirs in
    turn); nothing is solved here."""
    seen = set(seen or ()) | {joint.Name}
    for link in links_of(joint):
        if link.Joint1 is link.Joint2:
            continue  # its own two motions: tied where its values are set (clamp_values)
        data = link_data(link)
        ratio = motion_core.link_ratio(data["value1"], data["value2"], data["reverse"])
        if link.Joint1 is joint:
            other, motion = link.Joint2, data["motion2"] or default_motion(link.Joint2)
            mine = data["motion1"] or default_motion(joint)
            target = motion_core.linked_value(
                joint_motion_value(joint, mine), ratio, data["offset"]
            )
        else:
            other, motion = link.Joint1, data["motion1"] or default_motion(link.Joint1)
            mine = data["motion2"] or default_motion(joint)
            target = motion_core.unlinked_value(
                joint_motion_value(joint, mine), ratio, data["offset"]
            )
        if other is None or other.Name in seen or target is None:
            continue
        seen.add(other.Name)
        try:
            angle, slide = (target, None) if motion == "angle" else (None, target)
            angle, slide = clamp_values(other, angle, slide, links=False)
            part, side = driven_part(other)
            if part is None:
                continue
            place_joint(other, angle, slide, side, part)
            seen |= follow_links(other, seen)
        except JointError as exc:
            log("motion link %s: %s" % (link.Label, exc))
    return seen


def keep_in_limits(joint):
    """A joint standing outside its limits (they were just set) goes to the nearest one.
    Returns True when it moved."""
    lim = limits(joint)
    angle, slide = value(joint)
    a = core.clamp(angle, lim["angle"]["min"], lim["angle"]["max"]) if has_angle(joint) else None
    s = core.clamp(slide, lim["slide"]["min"], lim["slide"]["max"]) if has_slide(joint) else None
    if (a is None or abs(a - angle) < 1e-9) and (s is None or abs(s - slide) < 1e-9):
        return False
    drive(joint, angle=a, slide=s)
    return True


def has_rest(joint):
    """Whether the joint has a Rest value (go_to_rest would put it there)."""
    lim = limits(joint)
    return (has_angle(joint) and lim["angle"]["rest"] is not None) or (
        has_slide(joint) and lim["slide"]["rest"] is not None
    )


def go_to_rest(joint):
    """Put the joint at its Rest value(s), when set (Fusion: where the motion settles).
    Returns True when it moved."""
    lim = limits(joint)
    angle = lim["angle"]["rest"] if has_angle(joint) else None
    slide = lim["slide"]["rest"] if has_slide(joint) else None
    if angle is None and slide is None:
        return False
    drive(joint, angle=angle, slide=slide)
    return True


def rest_values(doc):
    """{joint name: (angle, slide)} of the active joints that have a Rest value, as they
    read now (taken when a drag starts: see settle_rest)."""
    out = {}
    for joint in joints(doc):
        try:
            if getattr(joint, "Suppressed", False) or rolled_back(joint) or lost_reference(joint):
                continue
            lim = limits(joint)
            if lim["angle"]["rest"] is None and lim["slide"]["rest"] is None:
                continue
            out[joint.Name] = value(joint)
        except Exception:
            continue
    return out


def settle_rest(doc, before=None):
    """Fusion's Rest: a joint with a Rest value goes back to it once nothing moves its
    component any more (a drag is let go). `before` (rest_values at the start of the move):
    only the joints that moved since go back; None: every joint that is away from its rest.
    Returns the joints put back."""
    moved = []
    for joint in joints(doc):
        try:
            if getattr(joint, "Suppressed", False) or rolled_back(joint) or lost_reference(joint):
                continue
            if is_locked(joint):
                continue
            lim = limits(joint)
            angle = lim["angle"]["rest"] if has_angle(joint) else None
            slide = lim["slide"]["rest"] if has_slide(joint) else None
            if angle is None and slide is None:
                continue
            now = value(joint)
            if before is not None:
                was = before.get(joint.Name)
                if was is not None and all(abs(a - b) < 1e-6 for a, b in zip(was, now)):
                    continue  # this drag did not move it: it stays (it was driven there)
            away = (angle is not None and abs(now[0] - angle) > 1e-6) or (
                slide is not None and abs(now[1] - slide) > 1e-6
            )
            if not away:
                continue
            drive(joint, angle=angle, slide=slide, do_solve=False)
            moved.append(joint)
        except JointError as exc:
            log("rest of %s: %s" % (getattr(joint, "Label", "?"), exc))
    if moved:
        solve(doc)
        log("back to rest: %s" % ", ".join(j.Label for j in moved))
    return moved


def wobble(joint, phase, span, alone=False):
    """Move a Ball (pitch / yaw) or Planar (slide in its plane) joint for the preview;
    `alone`: only its own component (see drive_alone)."""
    kind = fusion_type(joint)
    part, side = lone_side(joint) if alone else driven_part(joint)
    jcs1 = to_frame(jcs_global(joint, 0))
    jcs2 = to_frame(jcs_global(joint, 1))
    t = 2.0 * math.pi * phase
    if kind == "ball":
        T = core.wobble_frame(jcs1, jcs2, pitch=20.0 * math.sin(t), yaw=20.0 * math.sin(2 * t))
    elif kind == "planar":
        T = core.slide_frame(jcs1, jcs2, dx=span * math.sin(t), dy=0.5 * span * math.sin(2 * t))
    else:
        return
    if side == 1:
        T = core.inverse(T)  # component 2 moves instead
    if alone:
        move_parts([part], from_frame(T))
    else:
        move_part(part, from_frame(T), joint)


def part_size(part):
    from . import components

    try:
        # (its bodies, not part.Shape: FreeCAD keeps a component's shape, also past an Undo)
        box = App.BoundBox()
        for body in components.present_bodies_in(part.Document, part, recursive=True):
            one = bodies.global_box(body)
            if one is not None:
                box.add(one)
        if not box.isValid():
            box = part.Shape.BoundBox
        return float(box.DiagonalLength) if box.isValid() else 10.0
    except Exception:
        return 10.0


# -- placements of every part (capture / revert) ---------------------------------------------------
# -- contact sets ----------------------------------------------------------------------------------
CONTACT_PROP = "Fission180Contact"  # on the hidden assembly: "off" / "sets" / "all"
CONTACT_MODES = ("off", "sets", "all")


class ContactSetProxy:
    """Fusion's Contact Set: components that stop where they touch while contact sets are
    on. Saved as "fission180.joints.ContactSetProxy": keep the name."""

    def __init__(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def setup(self, obj):
        bodies.add_prop(obj, "App::PropertyLinkList", "Members", "Contact Set", hidden=False)  # no-tr
        if not obj.hasExtension("App::SuppressibleExtensionPython"):
            obj.addExtension("App::SuppressibleExtensionPython")

    def onDocumentRestored(self, obj):
        self.setup(obj)

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


def is_contact_set(obj):
    try:
        return getattr(obj, TYPE_PROP, "") == "ContactSet"
    except Exception:
        return False


def contact_sets(doc):
    return sorted((o for o in _python_objects(doc) if is_contact_set(o)), key=lambda o: o.ID)


def contact_mode(doc):
    asm = assembly(doc)
    mode = getattr(asm, CONTACT_PROP, "off") if asm is not None else "off"
    return mode if mode in CONTACT_MODES else "off"


def set_contact_mode(doc, mode):
    """Fusion's Disable Contact / Enable Contact Sets / Enable All Contact."""
    if mode not in CONTACT_MODES:
        raise JointError(tr("Unknown contact mode {mode}.", mode=repr(mode)))
    asm = assembly(doc, create=True)
    bodies.add_prop(asm, "App::PropertyString", CONTACT_PROP, "Fission180")
    if getattr(asm, CONTACT_PROP) != mode:
        setattr(asm, CONTACT_PROP, mode)


def _each_once(members):
    """The parts among `members`, each once, in their order (a part listed twice was locked to
    itself in a rigid group, and made a set of one)."""
    out = []
    for m in members or ():
        if is_part(m) and not any(m is o for o in out):
            out.append(m)
    return out


def create_contact_set(doc, members):
    members = _each_once(members)
    if len(members) < 2:
        raise JointError(tr("Pick two or more components for a contact set."))
    joint_group(doc, create=True)
    obj = doc.addObject("App::FeaturePython", "ContactSet")
    obj.Label = "Contact Set %d" % core.label_number(
        [o.Label for o in contact_sets(doc)], "Contact Set"
    )
    ContactSetProxy(obj)
    bodies.mark(obj, "ContactSet")
    bodies.hide_from_timeline(obj)  # Fusion keeps them in the browser's Contacts folder
    obj.Members = members
    return obj


def _related(a, b):
    """One part sits inside the other (a nested component): they never collide."""
    return any(x is b for x in ancestors(a)) or any(x is a for x in ancestors(b))


def part_shape(part):
    """A part's solids in design coordinates (a component: all its bodies)."""
    import Part

    if part.TypeId == "App::Part":
        shapes = []
        for obj in _part_objects(part):
            try:
                shape = bodies.global_shape(obj)
                if not shape.isNull() and shape.Solids:
                    shapes.append(shape)
            except Exception:
                continue
        return Part.makeCompound(shapes) if shapes else Part.Shape()
    return bodies.global_shape(part)


def _part_objects(part):
    """The bodies (and loose solids) a part is made of."""
    out = []
    if part.TypeId == "App::Part":
        for obj in part.OutListRecursive:
            try:
                # only what lies INSIDE the part: a pasted or patterned copy links to the
                # component it repeats, whose bodies are in its OutListRecursive too, so a
                # copy's shape held the original's solids as well (a copy "ran into"
                # everything its original touches, and into the original itself; wave 7,
                # replay-f)
                if not _inside(obj, part):
                    continue
                if _is_copy_feature(obj):
                    continue  # the solid a copy body starts from: the body counts it
                if obj.TypeId == "PartDesign::Body" or (
                    obj.isDerivedFrom("Part::Feature")
                    and obj.getParentGeoFeatureGroup() is not None
                    and obj.getParentGeoFeatureGroup().TypeId == "App::Part"
                    and not obj.TypeId.startswith("Sketcher")
                ):
                    out.append(obj)
            except Exception:
                continue
        return out
    return [part]


def part_stamp(part):
    """What part_shape reads, to tell whether a part is still what it was: its bodies, their
    shapes (kept, and compared with isEqual) and where each stands in the part."""
    back = global_placement(part).inverse()
    out = []
    for obj in _part_objects(part):
        parent = obj.getParentGeoFeatureGroup()
        place = back * parent.getGlobalPlacement() if parent is not None else back
        out.append((obj.Name, obj.Shape, place))
    return out


def same_stamp(one, other):
    return len(one) == len(other) and all(
        a[0] == b[0]
        and (a[1].isNull() and b[1].isNull() or a[1].isEqual(b[1]))
        and same_place(a[2], b[2], 1e-9)
        for a, b in zip(one, other)
    )


def _is_copy_feature(obj):
    """An instance's copy feature (instances.InstanceCopy): it stands in the component beside
    the copy body that starts from it, so its solid is the body's (a mirrored or pasted
    copy's shape held each solid twice; wave 7, replay-f)."""
    try:
        from . import instances

        return instances.is_copy_feature(obj)
    except Exception:
        return False


def _inside(obj, part):
    """True when `obj` lies in `part` (directly, or in a component inside it)."""
    try:
        group = obj.getParentGeoFeatureGroup()
        for _ in range(64):
            if group is None:
                return False
            if group is part:
                return True
            group = group.getParentGeoFeatureGroup()
    except Exception:
        pass
    return False


def _volume(shape):
    try:
        return sum(s.Volume for s in shape.Solids)
    except Exception:
        return 0.0


def overlapping(a, b, tol=1e-3):
    """True when two parts' solids run into each other (touching is allowed): a quick test
    of their boxes, then of the solids' distance, then of their common volume."""
    sa, sb = part_shape(a), part_shape(b)
    if sa.isNull() or sb.isNull():
        return False
    ba, bb = sa.BoundBox, sb.BoundBox
    box_a = (ba.XMin, ba.YMin, ba.ZMin, ba.XMax, ba.YMax, ba.ZMax)
    box_b = (bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax)
    if not motion_core.boxes_meet(box_a, box_b, tol):
        return False
    try:
        if sa.distToShape(sb)[0] > tol:
            return False
    except Exception:
        pass
    try:
        common = sa.common(sb)
    except Exception:
        return False
    smallest = min(_volume(sa), _volume(sb))
    return _volume(common) > max(1e-6, 1e-5 * smallest)


# -- motion studies --------------------------------------------------------------------------------
STUDY_PROP = "Fission180Study"  # JSON: joints, keys, steps, mode, speed


class MotionStudyProxy:
    """Fusion's Motion Study: joint values set at steps 0..100, played back. Saved as
    "fission180.joints.MotionStudyProxy": keep the name."""

    def __init__(self, obj):
        obj.Proxy = self
        bodies.add_prop(obj, "App::PropertyString", STUDY_PROP, "Fission180")

    def onDocumentRestored(self, obj):
        bodies.add_prop(obj, "App::PropertyString", STUDY_PROP, "Fission180")

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


def is_motion_study(obj):
    try:
        return getattr(obj, TYPE_PROP, "") == "MotionStudy"
    except Exception:
        return False


def motion_studies(doc):
    return sorted((o for o in _python_objects(doc) if is_motion_study(o)), key=lambda o: o.ID)


def study_data(study):
    data = {
        "joints": [],
        "keys": {},
        "steps": motion_core.STUDY_STEPS,
        "mode": "once",
        "speed": 1.0,
    }
    if study is not None:
        data.update(_json(study, STUDY_PROP))
        # a joint that turned when its key points were set and slides now (its Type changed):
        # 60 degrees are not 60 mm. Its points are left out; back to the old Type, they count
        for name, motion in (data.get("motions") or {}).items():
            joint = study.Document.getObject(name)
            if joint is not None and is_joint(joint) and default_motion(joint) != motion:
                data["keys"] = dict(data["keys"], **{name: []})
    return data


def create_motion_study(doc, data):
    obj = doc.addObject("App::FeaturePython", "MotionStudy")
    obj.Label = "Motion Study %d" % core.label_number(
        [o.Label for o in motion_studies(doc)], "Motion Study"
    )
    MotionStudyProxy(obj)
    bodies.mark(obj, "MotionStudy")
    bodies.hide_from_timeline(obj)  # Fusion lists motion studies at the top of the browser
    set_motion_study(obj, data)
    return obj


def set_motion_study(study, data):
    clean = study_data(None)
    clean.update(data or {})
    clean["joints"] = [n for n in clean["joints"] if study.Document.getObject(n) is not None]
    clean["keys"] = {
        n: [[float(s), float(v)] for s, v in clean["keys"].get(n, [])] for n in clean["joints"]
    }
    clean["motions"] = {n: default_motion(study.Document.getObject(n)) for n in clean["joints"]}
    _set_json(study, STUDY_PROP, clean)


def forget_in_studies(doc, name):
    """A joint is being deleted: every motion study forgets it and its keys (the same undo
    step). The next new joint can get its name, and the study drove that one instead."""
    for study in motion_studies(doc):
        data = dict(study_data(None), **_json(study, STUDY_PROP))
        if name in data["joints"] or name in data["keys"]:
            data["joints"] = [n for n in data["joints"] if n != name]
            for part in ("keys", "motions"):
                data[part] = {n: k for n, k in (data.get(part) or {}).items() if n != name}
            _set_json(study, STUDY_PROP, data)
            log("%s: the deleted joint is out of it" % study.Label)


def study_targets(doc, data, step):
    """[(joint, angle or None, slide or None)] of a study at `step`, within their limits."""
    out = []
    for name in data.get("joints", []):
        joint = doc.getObject(name)
        if joint is None or not is_joint(joint) or getattr(joint, "Suppressed", False):
            continue
        if rolled_back(joint) or lost_reference(joint):
            continue
        target = motion_core.study_value(data.get("keys", {}).get(name, []), step)
        if target is None:
            continue
        angle, slide = (target, None) if default_motion(joint) == "angle" else (None, target)
        out.append((joint,) + clamp_values(joint, angle, slide))
    return out


def study_pose(doc, data, step):
    """Put every joint of a study at its value for `step`; see pose_joints (contact.StudyRun
    plays a study with contact sets on)."""
    return pose_joints(doc, study_targets(doc, data, step))


def pose_joints(doc, targets):
    """Put joints at values together ([(joint, angle or None, slide or None)], within their
    limits; the links follow), then solve. Closed loops go as far as they reach and tangent faces
    stay together: each mechanism goes there as one. Returns the solver's code."""
    from . import joints_reach, mechanism, tangent

    touching = bool(tangent.active(doc))
    driven, left = [], []
    for joint, angle, slide in targets:
        try:
            if touching or (joint.JointType in HOLDABLE and joints_reach.loops(joint)):
                left.append((joint, angle, slide))
            else:
                drive(joint, angle=angle, slide=slide, do_solve=False)
                driven.append(joint)
        except JointError as exc:
            log("motion study: %s" % exc)
    if driven or not left:
        code = solve(doc, hold=driven)
        if code != 0 and driven:
            code = solve(doc)
        if code != 0:
            return code
    while left:
        path = mechanism.Path(left[0][0])
        mine = [t for t in left if t[0].Name in path.mech.core.joints] or left[:1]
        path.go_all(mine)
        left = [t for t in left if t not in mine]
    return solve(doc) if needs_solve(doc) else 0


ANGLES_KEY = "Fission 180:angles"  # no-tr: a key in a placements record: the joints' counted angles


def placements(doc):
    """Where every part stands (its own Placement), plus the angles the joints count."""
    out = {p.Name: _plc_list(p.Placement) for p in parts(doc)}
    angles = {}
    for joint in joints(doc):
        known = stored_angle(joint)
        if known is not None:
            angles[joint.Name] = known
    if angles:
        out[ANGLES_KEY] = angles
    return out


def apply_placements(doc, stored):
    stored = stored or {}
    for name, values in stored.items():
        if name == ANGLES_KEY:
            continue
        obj = doc.getObject(name)
        if obj is not None and is_part(obj):
            plc = _plc_from_list(values)
            if not same_place(obj.Placement, plc):  # (see same_place: never isSame here)
                obj.Placement = plc
    angles = stored.get(ANGLES_KEY, {})
    for joint in joints(doc):
        store_angle(joint, angles.get(joint.Name))


def _note_places(asm, places):
    """The hidden assembly remembers where the parts stand: nothing is computed from it, so it is not left
    marked to be computed (every OK of a joint's dialog did, and the history marker took the long way)."""
    clean = "Touched" not in asm.State
    bodies.add_prop(asm, "App::PropertyString", PROPS["baseline"], "Fission180")
    _set_json(asm, PROPS["baseline"], places)
    if clean:
        asm.purgeTouched()


def save_baseline(doc):
    """Remember where the joints put everything (Revert without a captured position)."""
    asm = assembly(doc)
    if asm is None:
        return
    _note_places(asm, placements(doc))


def is_baseline(doc):
    """Whether everything stands where save_baseline remembers it (saving it again would change nothing)."""
    asm = assembly(doc)
    if asm is None:
        return True
    return getattr(asm, PROPS["baseline"], None) == json.dumps(placements(doc), sort_keys=True)


def baseline(doc):
    asm = assembly(doc)
    return _json(asm, PROPS["baseline"]) if asm is not None else {}


def positions(doc):
    """Captured Position steps, oldest first."""
    return sorted(
        (o for o in _python_objects(doc) if getattr(o, TYPE_PROP, "") == "Position"),
        key=lambda o: o.ID,
    )


def last_positions(doc):
    """The newest captured position's placements over the baseline (a part the capture
    did not know yet, a component dragged for the first time, keeps its baseline place)."""
    stored = dict(baseline(doc))
    found = positions(doc)
    if found:
        stored.update(_json(found[-1], PROPS["placements"]))
    return stored


def remember_places(doc, moving):
    """Before a part moves for the first time (a drag), its place goes into the baseline,
    so Capture Position / Revert know where it came from. Makes the hidden assembly."""
    asm = assembly(doc, create=True)
    known = last_positions(doc)
    base = baseline(doc)
    changed = False
    for part in moving:
        if part.Name not in known:
            base[part.Name] = _plc_list(part.Placement)
            changed = True
    if changed or not base:
        if not base:
            base = placements(doc)
        _note_places(asm, base)


def accept_places(doc, parts):
    """`parts` stand where a step of the timeline put them (an Align of components): that is
    where they belong now, as after a captured move, so Capture Position / Revert keep them
    there and the next joint command does not ask about them (Fusion: Align is a timeline
    step, not a pending move). Only these parts: one dragged elsewhere stays pending.
    Returns True when the design has joints (a baseline to update)."""
    asm = assembly(doc)
    parts = [p for p in parts or () if p is not None]
    if asm is None or not parts:
        return False
    base = baseline(doc)
    for part in parts:
        base[part.Name] = _plc_list(part.Placement)
    _note_places(asm, base)
    found = positions(doc)
    if found:  # the newest captured position says where the parts it knows belong
        stored = _json(found[-1], PROPS["placements"]) or {}
        known = [part for part in parts if part.Name in stored]
        for part in known:
            stored[part.Name] = _plc_list(part.Placement)
        if known:
            _set_json(found[-1], PROPS["placements"], stored)
    return True


def forget_places(doc, name):
    """A part (or a joint) is being deleted: where it stood (the angle it counted) goes out of
    the baseline and the captured positions, in the same undo step. The next new part can get
    its name: it counted as moved, and Revert put it where the deleted one had stood."""
    held = [(asm, PROPS["baseline"]) for asm in (assembly(doc),) if asm is not None]
    held += [(p, PROPS["placements"]) for p in positions(doc)]
    for obj, prop in held:
        stored = _json(obj, prop)
        angles = stored.get(ANGLES_KEY) or {}
        if name not in stored and name not in angles:
            continue
        stored.pop(name, None)
        if angles.pop(name, None) is not None and not angles:
            stored.pop(ANGLES_KEY, None)
        _set_json(obj, prop, stored)


# What the menus ask of a design again and again (which of their tools are grey): kept until something in it
# changes. A part that moves is such a change.
_ASKED = change_log.Once(errors=False, eyes=False)


def positions_dirty(doc, tol=1e-6):
    """True when a part stands elsewhere than the last capture / the joints put it."""
    return _ASKED.ask(doc, lambda: _moved_since(doc, tol), ("moved", tol))


def _moved_since(doc, tol):
    stored = last_positions(doc)
    if not stored:
        return False
    for name, values in stored.items():
        if name == ANGLES_KEY:
            continue
        obj = doc.getObject(name)
        if obj is None or obj.Placement.isSame(_plc_from_list(values), tol):
            continue
        if is_part(obj):
            return True
    return False


def have_motion(doc, at_least=1):
    """True when the design has so many joints with a motion (Revolute, Slider...), counted only that far."""

    def count():
        found = 0
        for obj in _python_objects(doc):
            if is_joint(obj) and fusion_type(obj) != "rigid":
                found += 1
                if found >= at_least:
                    return True
        return False

    return _ASKED.ask(doc, count, ("motion", at_least))


def have_parts(doc, at_least):
    """True when the design has so many parts, counted only that far."""

    def count():
        found = 0
        for obj in doc.Objects:
            if is_part(obj):
                found += 1
                if found >= at_least:
                    return True
        return False

    return _ASKED.ask(doc, count, ("parts", at_least))


class PositionProxy:
    """A captured position (Fusion's Capture Position step). Saved as
    "fission180.joints.PositionProxy": keep the name."""

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


def capture_position(doc):
    """Record where every part stands as a Position step; returns it."""
    if assembly(doc) is None:
        raise JointError(tr("Nothing to capture: there are no joints yet."))
    obj = doc.addObject("App::FeaturePython", "Position")
    obj.Label = "Position %d" % core.label_number([p.Label for p in positions(doc)], "Position")
    PositionProxy(obj)
    bodies.mark(obj, "Position")
    bodies.add_prop(obj, "App::PropertyString", PROPS["placements"], "Fission180")
    _set_json(obj, PROPS["placements"], placements(doc))
    save_baseline(doc)
    return obj


def revert_position(doc):
    """Put every part back where the last capture (or the joints) left it."""
    stored = last_positions(doc)
    if not stored:
        raise JointError(tr("Nothing to revert to: no position was captured."))
    apply_placements(doc, stored)
    return solve(doc)


# -- rigid groups ----------------------------------------------------------------------------------
class RigidGroupProxy:
    """Fusion's Rigid Group: members locked together where they stand; the hidden Fixed
    helper joints do the holding. Saved as "fission180.joints.RigidGroupProxy": keep the
    name."""

    def __init__(self, obj):
        obj.Proxy = self
        bodies.add_prop(obj, "App::PropertyLinkList", "Members", "Rigid Group", hidden=False)  # no-tr
        bodies.add_prop(obj, "App::PropertyBool", "IncludeChildren", "Rigid Group", hidden=False)  # no-tr
        if not obj.hasExtension("App::SuppressibleExtensionPython"):
            obj.addExtension("App::SuppressibleExtensionPython")
        mark_rolling(obj)

    def onDocumentRestored(self, obj):
        self.__init__(obj)

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        if App.isRestoring():
            return
        if prop == "Suppressed":
            for helper in helpers_of(obj):
                try:
                    helper.Suppressed = bool(obj.Suppressed)
                except Exception:
                    pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


def is_rigid_group(obj):
    try:
        return getattr(obj, TYPE_PROP, "") == "RigidGroup"
    except Exception:
        return False


def rigid_groups(doc):
    return sorted((o for o in _python_objects(doc) if is_rigid_group(o)), key=lambda o: o.ID)


def create_rigid_group(doc, members, include_children=True):
    members = _each_once(members)
    if len(members) < 2:
        raise JointError(tr("Pick two or more components for a rigid group."))
    joint_group(doc, create=True)
    obj = doc.addObject("App::FeaturePython", "RigidGroup")
    obj.Label = "Rigid Group %d" % core.label_number(
        [g.Label for g in rigid_groups(doc)], "Rigid Group"
    )
    RigidGroupProxy(obj)
    bodies.mark(obj, "RigidGroup")
    place_step(obj)
    obj.Members = members
    obj.IncludeChildren = bool(include_children)
    rebuild_rigid_group(obj)
    return obj


def rebuild_rigid_group(group, do_solve=True, but=None):
    """Make the hidden Fixed joints between the first member and every other member. Without
    `do_solve` nothing is solved (they are locked where they stand: a member's delete; `but`:
    what is being deleted, nothing is locked by it)."""
    doc = group.Document
    helpers = helpers_of(group)
    members, refs = [], {}
    for member in _each_once(group.Members):
        try:
            refs[member.Name] = any_element_ref(member, but)
            members.append(member)
        except JointError as exc:  # its only body was deleted: nothing to hold it by
            log("%s: %s" % (group.Label, exc))
    if members and _still_locked(group, helpers, members, refs):
        if do_solve:
            solve(doc)
        return
    for helper in helpers:
        doc.removeObject(helper.Name)
    if len(members) < 2:
        return
    anchor = members[0]
    frame = global_placement(anchor)
    for member in members[1:]:
        helper = _new_joint_object(doc, "rigid", "Helper", MEMBER_ROLE, label=group.Label + " link")
        _set_json(helper, PROPS["offset"], dict(default_offset(), mate=False))  # as they stand
        setattr(helper, PROPS["parent"], group)
        helper.Visibility = False
        ref1, ref2 = refs[member.Name], refs[anchor.Name]
        _set_json(helper, PROPS["snap1"], as_built_record(frame, ref1))
        _set_json(helper, PROPS["snap2"], as_built_record(frame, ref2))
        helper.Reference1 = ref1
        helper.Reference2 = ref2
        refresh_placements(helper)
        helper.Suppressed = bool(getattr(group, "Suppressed", False))
    if do_solve:
        solve(doc)


def _still_locked(group, helpers, members, refs):
    """The hidden joints of a rigid group are the ones that would be made again: the same members, held by the same
    places, where they stand. (Its dialog made new ones as it opened, so a look at a group changed the design.)"""
    if len(helpers) != len(members) - 1:
        return False
    frame = global_placement(members[0])
    for member, helper in zip(members[1:], helpers):
        if "Invalid" in helper.State or bool(helper.Suppressed) != bool(getattr(group, "Suppressed", False)):
            return False
        for prop, snap, ref in (
            ("Reference1", "snap1", refs[member.Name]),
            ("Reference2", "snap2", refs[members[0].Name]),
        ):
            there = getattr(helper, prop)
            if not there or there[0] is not ref[0] or list(there[1]) != list(ref[1]):
                return False
            was, now = _json(helper, PROPS[snap]).get("local"), as_built_record(frame, ref)["local"]
            if not was or max(abs(a - b) for a, b in zip(was, now)) > 1e-9:
                return False
    return True


# -- as-built joints -------------------------------------------------------------------------------
def create_as_built_joint(doc, fusion_type, part_a, part_b, origin_pick=None, origin_snap=None):
    """A joint between two components where they stand. `origin_pick` / `origin_snap` give
    the joint origin (the axis of the motion) for every type but Rigid; the side it was
    picked on follows that geometry, the other side keeps the place as built."""
    _check_as_built(fusion_type, part_a, part_b, origin_pick, origin_snap)
    joint = _new_joint_object(doc, fusion_type, "AsBuiltJoint")
    set_as_built(joint, fusion_type, part_a, part_b, origin_pick, origin_snap)
    return joint


def _check_as_built(fusion_type, part_a, part_b, origin_pick, origin_snap):
    if part_a is None or part_b is None:
        raise JointError(tr("Pick two components."))
    if part_a is part_b:
        raise JointError(tr("Both picks are on {part}. Pick two different components.", part=part_a.Label))
    if fusion_type not in core.JOINT_TYPES:
        raise JointError(tr("Unknown joint type {kind}.", kind="%r" % (fusion_type,),))
    if fusion_type != "rigid" and (origin_pick is None or origin_snap is None):
        raise JointError(tr("Pick the joint's position (a snap point) on one of the components."))


def _snap_frame(pick, snap):
    """The global frame of a stored snap (kind + the element it sits on) on today's geometry."""
    if snap.get("frame") is not None:
        return App.Placement(snap["frame"])
    record = snap.get("record") or {}
    if record.get("kind") in ("twofaces", "twoedges"):
        shape, to_local = geometry(pick.obj)
        point, z, hint = mode_frame(shape, record)
        return global_of(pick.ref) * to_local * from_frame(_frame_from(point, z, hint))
    candidates = snap_candidates(pick)
    for c in candidates:
        if c["kind"] == snap.get("kind") and c.get("at", "") == snap.get("at", ""):
            return App.Placement(c["frame"])
    if snap.get("kind") in HOLE_KINDS and pick.element:
        shape, to_local = geometry(pick.obj)
        found = _find_snap(shape, pick.element, snap["kind"], snap.get("at", ""), snap)
        if found is not None:
            frame = _frame_from(found["point"], found["z"], found["hint"])
            return global_of(pick.ref) * to_local * from_frame(frame)
    if candidates:
        return App.Placement(candidates[0]["frame"])
    raise JointError(tr("The joint's position is gone from {part}. Pick it again.", part=pick.part.Label))


def set_as_built(joint, fusion_type, part_a, part_b, origin_pick=None, origin_snap=None):
    """(Re)define an as-built joint in place (Edit keeps the same joint, its place in the
    timeline and its limits): the type, the two components where they stand now and the
    position of its axis."""
    _check_as_built(fusion_type, part_a, part_b, origin_pick, origin_snap)
    old = getattr(joint, PROPS["fusion"], "")
    turned = fusion_type != "rigid" and axis_turned_over(joint)
    setattr(joint, PROPS["fusion"], fusion_type)
    joint.JointType = core.FREECAD_TYPE[fusion_type]
    if old and old != fusion_type and joint.Label.startswith(core.TITLES.get(old, "?") + " "):
        joint.Label = label_for(joint.Document, fusion_type)
    # where they stand: the two joint origins are the same frame, nothing mates or flips
    _set_json(joint, PROPS["offset"], dict(default_offset(), mate=False))
    _set_json(joint, PROPS["axes"], default_axes(fusion_type))
    # the joint origin: the picked snap (global), else component 2's own origin
    if origin_pick is not None and origin_snap is not None:
        frame = _snap_frame(origin_pick, origin_snap)
    else:
        frame = global_placement(part_b)
    refs = []
    for index, part in ((0, part_a), (1, part_b)):
        key = PROPS["snap1" if index == 0 else "snap2"]
        if origin_pick is not None and origin_pick.part is part:
            _set_json(joint, key, snap_record(origin_pick, origin_snap))  # follows geometry
            ref = origin_pick.ref
            if fusion_type in ("planar", "pinslot"):
                ref = _planar_face_of(part, ref)
        else:
            ref = any_element_ref(part)
            if fusion_type in ("planar", "pinslot"):
                ref = _planar_face_of(part, ref)
            # stays on its component, where it is now
            _set_json(joint, key, as_built_record(frame, ref))
        if turned:
            _set_json(joint, key, dict(_json(joint, key), turned=True))
        refs.append(ref)
    if fusion_type in ("planar", "pinslot"):
        joint.Distance = 0.0
    joint.Reference1, joint.Reference2 = refs
    refresh_placements(joint)
    sync_helper(joint)
    mark_seated(joint)
    return joint


def axis_turned_over(joint):
    """Whether an as-built joint's axis was turned over (its positive motion the other way)."""
    return any(_json(joint, PROPS[k], {}).get("turned") for k in ("snap1", "snap2"))


def turn_axis_over(joint, on=True):
    """An as-built joint's axis the other way round: the components stay where they are and a
    positive angle or slide goes the other way (Flip of the AI's edit_joint). A joint made with
    Joint has Flip among its offsets. True when it changed."""
    if getattr(joint, TYPE_PROP, "") != "AsBuiltJoint" or fusion_type(joint) == "rigid":
        raise JointError(tr("{joint} has no axis to turn over.", joint=joint.Label))
    if axis_turned_over(joint) == bool(on):
        return False
    known = stored_angle(joint)
    for key in ("snap1", "snap2"):
        _set_json(joint, PROPS[key], dict(_json(joint, PROPS[key], {}), turned=bool(on)))
    refresh_placements(joint)
    if known is not None:
        store_angle(joint, -known)
    sync_helper(joint)
    mark_seated(joint)
    if is_locked(joint):
        keep_lock_here(joint)
    return True


def _planar_face_of(part, ref):
    obj = shape_owner(ref)
    if obj is None:
        return ref
    pick = Pick(part, obj, element_name(ref[1][0]))
    try:
        return planar_face_ref(pick)
    except JointError:
        return ref


# -- joint origins ---------------------------------------------------------------------------------
def is_joint_origin(obj):
    try:
        return getattr(obj, TYPE_PROP, "") == "JointOrigin"
    except Exception:
        return False


def joint_origins(doc):
    from . import change_log

    return sorted((o for o in change_log.typed(doc) if is_joint_origin(o)), key=lambda o: o.ID)


def create_joint_origin(doc, pick, snap, offset=None):
    """A joint origin on a component at a snap point (plus offsets / angle / flip): a
    coordinate-system datum in the body (or component) that joints can snap to."""
    if pick is None or snap is None:
        raise JointError(tr("Pick a snap point on a component."))
    owner = pick.obj if pick.obj.TypeId == "PartDesign::Body" else pick.part
    if owner.TypeId == "PartDesign::Body":
        obj = owner.newObject("PartDesign::CoordinateSystem", "JointOrigin")
    else:
        obj = owner.newObject("App::LocalCoordinateSystem", "JointOrigin")
    obj.Label = "Joint Origin %d" % core.label_number(
        [o.Label for o in joint_origins(doc)], "Joint Origin"
    )
    bodies.mark(obj, "JointOrigin")
    bodies.add_prop(obj, "App::PropertyString", PROPS["snap1"], "Fission180")
    bodies.add_prop(obj, "App::PropertyString", PROPS["offset"], "Fission180")
    # the object it sits on, by name: a link from inside the body to the body is a cycle
    bodies.add_prop(obj, "App::PropertyString", "Fission180On", "Fission180")
    bodies.add_prop(obj, "App::PropertyString", "Fission180Element", "Fission180")
    if "MapMode" in obj.PropertiesList:
        obj.MapMode = "Deactivated"
    obj.Fission180On = pick.obj.Name
    obj.Fission180Element = pick.element
    _set_json(obj, PROPS["snap1"], snap_record(pick, snap))
    _set_json(obj, PROPS["offset"], dict(default_offset(), **(offset or {})))
    place_joint_origin(obj)
    return obj


def joint_origin_owner(obj):
    name = getattr(obj, "Fission180On", "") or ""
    return obj.Document.getObject(name) if name else None


def place_joint_origin(obj):
    """Put a joint origin at its snap (on the current geometry) with its offsets."""
    on = joint_origin_owner(obj)
    if on is None:
        return
    part = part_of(on) or on
    ref = reference(part, on, getattr(obj, "Fission180Element", ""))
    local = local_placement(ref, _json(obj, PROPS["snap1"]))  # relative to `on`
    data = dict(default_offset(), **_json(obj, PROPS["offset"]))
    follows = offset_formula_values(obj)  # offsets typed as a parameter: as it is now
    if any(abs(v - data[k]) > 1e-9 for k, v in follows.items()):
        data.update(follows)
        _set_json(obj, PROPS["offset"], data)
    f = to_frame(local)
    f = core.compose(
        f, core.frame((data["x"], data["y"], data["z"]), core.rot_axis_angle(core.Z, data["angle"]))
    )
    if data["flip"]:
        f = (f[0], core.rot_mul(f[1], core.FLIP))
    local = from_frame(f)
    # the datum's Placement is relative to its container: the body itself when it sits in
    # one (`on`), else `on`'s own container, where `on` stands at on.Placement
    parent = obj.getParentGeoFeatureGroup()
    if parent is not on:
        local = on.Placement * local
    if not same_place(obj.Placement, local):
        obj.Placement = local


# -- tidying up ------------------------------------------------------------------------------------
def _dead_ref(ref):
    """True when a joint reference lost its part, or the object inside the part whose
    element it names (a body deleted from a component)."""
    try:
        if ref is None or ref[0] is None or ref[0].Document is None:
            return True
        doc = ref[0].Document
        subs = list(ref[1]) if len(ref) > 1 else []
        for name in (subs[0].split(".")[:-1] if subs else []):
            if name and doc.getObject(name) is None:
                return True
        return False
    except Exception:
        return True


def _references(joint, target):
    """True when one of the joint's references is on `target`: the part itself, or a body
    (a nested component) inside the part on the way to the element."""
    for ref in (joint.Reference1, joint.Reference2):
        try:
            if not ref:
                continue
            if ref[0] is target:
                return True
            subs = list(ref[1]) if len(ref) > 1 else []
            if subs and target.Name in subs[0].split(".")[:-1]:
                return True
        except Exception:
            continue
    return False


def joints_of(part):
    """The joints a person made on `part` (a part, or a body or component inside one)."""
    return [j for j in joints(part.Document) if _references(j, part)] if part is not None else []


def links_of_joints(doc, gone):
    """The motion links that tie one of the joints in `gone` (they go with it)."""
    names = {o.Name for o in gone}
    out = []
    for link in motion_links(doc):
        for j in (getattr(link, "Joint1", None), getattr(link, "Joint2", None)):
            if j is not None and j.Name in names and link not in out:
                out.append(link)
    return out


def remove_joints_of(part):
    """Fusion deletes a component's joints with it: the joints, Pin-Slot helpers and
    rigid-group links on `part` (a part, or a body or component inside one), and its
    ground, go now (called while it is being deleted, so it is the same undo step). A rigid
    group left with one member goes too. Returns the names removed."""
    doc = part.Document
    doomed = []
    for obj in _python_objects(doc):  # (joints, their helpers and grounds are of that kind)
        if obj is part:
            continue
        if (is_joint(obj) or is_helper(obj)) and _references(obj, part):
            doomed.append(obj)
            doomed.extend(h for h in helpers_of(obj) if h not in doomed)
        elif "ObjectToGround" in obj.PropertiesList and obj.ObjectToGround is part:
            doomed.append(obj)
    unlocked = []  # rigid groups that lose the member every lock is tied to
    for group in rigid_groups(doc):
        if not any(m is part for m in group.Members):
            if any(o in doomed for o in helpers_of(group)):
                unlocked.append(group)  # a lock was on this body: on another one, if any
            continue
        left = [m for m in group.Members if m is not None and m is not part]
        if len(left) < 2:
            doomed.append(group)
            doomed.extend(h for h in helpers_of(group) if h not in doomed)
        else:
            if group.Members[0] is part:
                unlocked.append(group)
            group.Members = left
    doomed.extend(links_of_joints(doc, doomed))
    from . import tangent

    doomed.extend(tangent.of_part(part))
    for group in contact_sets(doc):
        if any(m is part for m in group.Members):
            left = [m for m in group.Members if m is not None and m is not part]
            if len(left) < 2:
                doomed.append(group)
            else:
                group.Members = left
    names = []
    # (names and labels first: a joint takes its motion links along as it goes, see
    # _DeleteWatch, and an object that is gone has no name to ask for)
    for name, label in [(obj.Name, obj.Label) for obj in doomed]:
        try:
            if doc.getObject(name) is not None:
                doc.removeObject(name)
                names.append(name)
        except Exception as exc:
            warn("joints: could not remove %s: %s" % (label, exc))
    for group in unlocked:
        try:
            rebuild_rigid_group(group, do_solve=False, but=part)
        except Exception as exc:
            warn("%s: could not lock its components again: %s" % (group.Label, exc))
    if names:
        log("joints removed with %s: %s" % (part.Label, ", ".join(names)))
    return names


def _rerooted(ref):
    """`ref` pointed at the part that now holds its body (the body went into or out of a
    component), or None when it is still right (or broken: tidy's business)."""
    try:
        part, subs = ref[0], list(ref[1])
        if part is None or not subs:
            return None
        doc = part.Document
        owner = part
        through = set()  # the components the path names on its way down
        for name in subs[0].split(".")[:-1]:
            obj = doc.getObject(name)
            if obj is None:
                return None
            if obj.isDerivedFrom("PartDesign::Feature"):
                continue
            owner = obj
            if obj.TypeId == "App::Part":
                through.add(obj.Name)
        new_part = part_of(owner)
        if new_part is None:
            return None
        if new_part is not part and new_part.Name in through and _inside(new_part, part):
            # the path itself goes down into a component inside the part: a joint of a
            # subassembly placed on one of its parts (the Robotic Hand's knuckle on the
            # Finger, on its Proximal's face). It is right as it is; a pattern of the
            # Finger moved it onto Proximal, which is grounded to the Finger, and the
            # finger could no longer be driven (wave 7, replay-f)
            return None
        prefix = _path(new_part, owner) if owner is not new_part else ""
        new_subs = [prefix + s.split(".")[-1] for s in subs]
        if new_part is part and new_subs == subs:
            return None
        return [new_part, new_subs]
    except Exception:
        return None


ONE_PART_PROP = "Fission180OnePart"  # switched off by reroot: both its sides are in one part


def reroot(doc):
    """After bodies moved into or out of components (Create Components from Bodies, a drag
    in the browser): the joints, grounds and rigid groups follow them to the part that now
    moves them. A joint whose two sides end up in one component is switched off (Fusion
    joints components, not bodies of one component). Returns the joints changed."""
    changed = []
    for obj in _python_objects(doc):
        if not (is_joint(obj) or is_helper(obj)):
            continue
        for index, prop in enumerate(("Reference1", "Reference2")):
            try:
                _own_reference(obj, index)
            except Exception as exc:
                warn("joint %s: %s" % (obj.Label, exc))
            ref = getattr(obj, prop, None)
            new = _rerooted(ref) if ref else None
            if new is not None:
                setattr(obj, prop, new)
                if obj not in changed:
                    changed.append(obj)
        p1, p2 = part1(obj), part2(obj)
        if obj in changed and getattr(obj, ONE_PART_PROP, False) and p1 is not p2:
            # the body went out again (dragged back): two components, so it holds again
            setattr(obj, ONE_PART_PROP, False)
            owner = getattr(obj, PROPS["parent"], None)
            obj.Suppressed = bool(getattr(owner, "Suppressed", False))
            log("%s joins two components again: it is switched on" % obj.Label)
        if obj in changed and p1 is not None and p1 is p2 and not obj.Suppressed:
            obj.Suppressed = True
            bodies.add_prop(obj, "App::PropertyBool", ONE_PART_PROP, "Fission180")
            setattr(obj, ONE_PART_PROP, True)
            warn("%s joins two bodies of %s now: it is switched off" % (obj.Label, p1.Label))
    for g in grounds(doc):
        target = g.ObjectToGround
        if target is not None and not is_part(target):
            new = part_of(target)
            if new is not None and new is not target:
                g.ObjectToGround = new
    _hold_around_pinned(doc)
    for group in rigid_groups(doc) + contact_sets(doc):
        members, seen = [], set()
        for m in group.Members:
            m = (part_of(m) or m) if m is not None else None
            if m is not None and m.Name not in seen:
                seen.add(m.Name)
                members.append(m)
        if [m.Name for m in members] != [m.Name for m in group.Members if m is not None]:
            group.Members = members
    if changed:
        log("joints follow their bodies: %s" % ", ".join(j.Label for j in changed))
    return changed


_LATER = {}  # design's name -> a body went into or out of a component meanwhile (follow_once)


@contextlib.contextmanager
def follow_once(doc):
    """In this block many bodies go into components (copies are made): the joints follow them once, at its
    end. Every joint was looked at after each body of a copy, twice."""
    mine = doc.Name not in _LATER
    if mine:
        _LATER[doc.Name] = False
    try:
        yield
    finally:
        if mine and _LATER.pop(doc.Name, False):
            try:
                reroot(doc)
            except Exception as exc:
                warn("joints: %s" % exc)


# (design, joint) being deleted: FreeCAD empties its references, and the joint was worked out for each of them once more
_GOING = set()
_BARE = set()  # (design, step) of a component being deleted, whose joints have gone (leaving)


@contextlib.contextmanager
def leaving(component):
    """In this block `component` is deleted with its bodies; what hangs on it goes first, once. The watch below did it for
    each step of a body, for the body and for the component: the locks of a rigid group were made anew at the body, and
    all of them again at the component."""
    from . import components

    doc = component.Document
    if assembly(doc) is not None:
        remove_joints_of(component)
    bare = {(doc.Name, step.Name) for body in components.bodies_in(doc, component) for step in body.Group}
    _BARE.update(bare)
    try:
        with follow_once(doc):
            yield
    finally:
        _BARE.difference_update(bare)


class _DeleteWatch:
    """Removes a part's joints while the part itself is being deleted (same undo step as
    the delete, whoever deletes it: the browser, the timeline, a component's Delete, a
    script), and points joints at the component a jointed body was moved into. Not while
    FreeCAD undoes or redoes: the joints come and go with the step."""

    def __init__(self):
        self.closing = set()  # documents being closed: their objects are torn down

    def slotCreatedDocument(self, doc):
        self.closing.discard(doc.Name)
        forget_marker(doc)

    def slotRecomputedDocument(self, doc):
        try:
            if not in_pieces.unfinished(doc):  # (their turn is still to come)
                computed_late(doc)
        except Exception as exc:
            warn("joints: %s" % exc)

    def slotOpenTransaction(self, doc, _name):
        _WRITTEN.pop(doc.Name, None)

    def slotDeletedDocument(self, doc):
        self.closing.add(doc.Name)
        _IN_TURN.pop(doc.Name, None)
        _WRITTEN.pop(doc.Name, None)
        forget_marker(doc)
        _GOING.difference_update([going for going in _GOING if going[0] == doc.Name])

    # which joints the history marker stands before (rolled_back_names) is kept until the
    # marker moves (a body's Tip, the marker's note in the document's Meta) or the steps
    # change (made, deleted, moved between components, undo, redo, a file opened)
    def slotCreatedObject(self, obj):
        forget_marker(obj.Document)
        _GOING.discard((obj.Document.Name, obj.Name))  # (an Undo brings it back under its name)

    def slotUndoDocument(self, doc):
        forget_marker(doc)

    def slotRedoDocument(self, doc):
        forget_marker(doc)

    def slotChangedDocument(self, doc, prop):
        if prop == "Meta":
            forget_marker(doc)

    slotChangedObjectProperties = ("Tip", "Group", ROLLS_PROP, "Fission180Timeline", MARKER_PROP)

    def slotChangedObject(self, obj, prop):
        try:
            if prop in ("Tip", "Group", ROLLS_PROP, "Fission180Timeline", MARKER_PROP):
                forget_marker(obj.Document)
            if prop != "Group" or obj.TypeId != "App::Part":
                return
            doc = obj.Document
            if doc is None or App.isRestoring() or getattr(doc, "Transacting", False):
                return
            if doc.Name in self.closing:
                return
            if assembly(doc) is None:
                return
            if doc.Name in _LATER:
                _LATER[doc.Name] = True
            else:
                reroot(doc)
        except Exception as exc:
            warn("joints: %s" % exc)

    def slotDeletedObject(self, obj):
        try:
            doc = obj.Document
            forget_marker(doc)
            if doc is None or App.isRestoring() or getattr(doc, "Transacting", False):
                return
            if doc.Name in self.closing or assembly(doc) is None or (doc.Name, obj.Name) in _BARE:
                return
            if is_joint(obj) or is_helper(obj):
                _GOING.add((doc.Name, obj.Name))
            if is_part(obj) or obj.TypeId in ("PartDesign::Body", "App::Part"):
                name = obj.Name
                remove_joints_of(obj)
                forget_places(doc, name)
            elif is_joint(obj) or is_rigid_group(obj):
                # a Pin-Slot's slot joint and a rigid group's links go with it (the timeline
                # and the browser delete only the step itself)
                for helper in helpers_of(obj):
                    if doc.getObject(helper.Name) is not None:
                        doc.removeObject(helper.Name)
                for link in links_of_joints(doc, [obj]):  # a motion link needs both joints
                    if doc.getObject(link.Name) is not None:
                        doc.removeObject(link.Name)
                if is_joint(obj):
                    forget_in_studies(doc, obj.Name)
                    forget_places(doc, obj.Name)
        except Exception as exc:
            warn("joints: %s" % exc)


_DELETE_WATCH = {"observer": None}


def install_delete_watch():
    if _DELETE_WATCH["observer"] is None:
        _DELETE_WATCH["observer"] = _DeleteWatch()
        App.addDocumentObserver(_DELETE_WATCH["observer"])
        if App.GuiUp:
            from . import doc_opened

            # (a file opened or reverted: look again. The slotFinishRestoreDocument this
            # watch had never ran: FreeCAD has no such Python slot)
            doc_opened.on_opened(forget_marker)


def tidy(doc):
    """Remove what lost its purpose: joints whose component is gone (Fusion deletes a
    component's joints with it), helpers whose joint or rigid group is gone, grounds of a
    gone part, rigid groups down to one member. Returns the names removed."""
    removed = []
    for obj in list(doc.Objects):
        try:
            if obj.Document is None:
                continue
            if is_helper(obj) and getattr(obj, PROPS["parent"], None) is None:
                removed.append(obj.Name)
            elif is_joint(obj) or is_helper(obj):
                if _dead_ref(obj.Reference1) or _dead_ref(obj.Reference2):
                    removed.append(obj.Name)
            elif is_auto_ground(obj):
                continue  # Fission 180's own holder: pointed at nothing between solves
            elif "ObjectToGround" in obj.PropertiesList and obj.ObjectToGround is None:
                removed.append(obj.Name)
            elif is_rigid_group(obj):
                members = [m for m in obj.Members if m is not None]
                if len(members) < 2:
                    removed.append(obj.Name)
                elif len(members) != len(obj.Members):
                    obj.Members = members
                    rebuild_rigid_group(obj)
            elif getattr(obj, TYPE_PROP, "") == "Tangent":
                if not obj.Side1 or not obj.Side2 or None in (obj.Side1[0], obj.Side2[0]):
                    removed.append(obj.Name)
            elif is_motion_link(obj):
                if obj.Joint1 is None or obj.Joint2 is None:
                    removed.append(obj.Name)
            elif is_contact_set(obj):
                members = [m for m in obj.Members if m is not None]
                if len(members) < 2:
                    removed.append(obj.Name)
                elif len(members) != len(obj.Members):
                    obj.Members = members
        except Exception as exc:
            warn("joints tidy: %s" % exc)
    for name in removed:
        if doc.getObject(name) is not None:
            doc.removeObject(name)
    if removed:
        log("joints removed with their components: %s" % ", ".join(removed))
    return removed


def delete_joint(joint):
    """Delete a joint with its helpers; the components stay where they are."""
    doc = joint.Document
    for helper in helpers_of(joint):
        doc.removeObject(helper.Name)
    doc.removeObject(joint.Name)


def describe(joint):
    """One line for the browser's tooltip."""
    p1, p2 = part1(joint), part2(joint)
    kind = core.TITLES.get(fusion_type(joint), tr("Joint"))
    names = " - ".join(p.Label for p in (p1, p2) if p is not None)
    if is_locked(joint):
        if names:
            return tr("{kind} joint: {components} (locked)", kind=kind, components=names)
        return tr("{kind} (locked)", kind=kind)
    return tr("{kind} joint: {components}", kind=kind, components=names) if names else kind


try:
    install_delete_watch()
except Exception as _exc:  # never let an import fail the commands
    warn("joints delete watch unavailable: %s" % _exc)
