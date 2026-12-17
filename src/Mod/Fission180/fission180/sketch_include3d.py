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
"""

import FreeCAD as App

from . import log, warn
from . import sketch3d_core as core

KIND = "ProjectedCurves"  # (Fusion draws included geometry as projected: linked, purple)
LABEL = "Included Curves"
PURPLE = (0.75, 0.52, 0.99)  # the sketch's projected purple (sketch_project.py)
SAMPLES = 9  # points along an edge to tell whether it lies in the sketch plane
TITLE = "Include 3D Geometry"


def _tuple(v):
    return (float(v.x), float(v.y), float(v.z))


# -- the elements ----------------------------------------------------------------------------
def element(obj, sub):
    """Element `sub` ("EdgeN", "VertexN", "FaceN") of `obj` in global coordinates (a copy),
    or None."""
    from . import hole_common

    try:
        return hole_common.global_shape(obj, sub)
    except Exception:
        return None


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
    shape = element(obj, sub)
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


def _built_on(obj, sketch):
    """True when `obj` is built on `sketch` (it comes after the sketch in the timeline and
    uses it): the sketch cannot include it (Fusion's timeline has no such reference)."""
    target = obj
    if getattr(obj, "TypeId", "") == "PartDesign::Body":
        target = getattr(obj, "Tip", None)
        if target is None or target is sketch:
            return False
    try:
        return target is sketch or sketch in target.OutListRecursive
    except Exception:
        return False


# -- the feature -----------------------------------------------------------------------------
PIECES = "Pieces"  # how many edges (or corners) each picked element gave, in the shape's order


class IncludedCurves:
    """FeaturePython proxy: the picked elements (Elements) at their place in space. Saved
    documents store "fission180.sketch_include3d.IncludedCurves": keep the name and the
    property names stable.

    FreeCAD 1.1.4 loses the name of some elements when the part changes, for its own
    projections too (parity/sketch.md: an upright edge or a top corner of a pad made taller
    becomes "?Edge5"). Fusion follows them. Here an element FreeCAD lost is found again by
    its old number when the element there now is of the same kind and gives as many edges
    of the same kinds as before (a change of size keeps the numbers); otherwise its curves
    stay where they were (as FreeCAD keeps a lost projection) and the Report view says so."""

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

        shapes, counts, lost, renumbered = [], [], [], []
        to_local = _to_container(obj)
        before = parts(obj) or {}
        for k, linked, sub in links(obj):
            found = _pieces_of(linked, sub, to_local)
            if found is None and sub.startswith("?"):
                found = _same_number(linked, sub, to_local, before.get(k))
                if found is not None:
                    renumbered.append("%s.%s" % (getattr(linked, "Label", "?"), sub.lstrip("?")))
            if found is None:
                found = list(before.get(k, []))
                lost.append("%s.%s" % (getattr(linked, "Label", "?"), sub.lstrip("?")))
            shapes += found
            counts.append(len(found))
        if renumbered:
            log(
                "Include 3D Geometry: FreeCAD lost the name of %s; found again by its number"
                % ", ".join(renumbered[:5])
            )
        if lost:
            warn(
                "Include 3D Geometry: %s not found on the changed part: kept where it was "
                "in %s (include it again to link it again)" % (", ".join(lost[:5]), obj.Label)
            )
        if list(getattr(obj, PIECES, []) or []) != counts:
            setattr(obj, PIECES, counts)
        obj.Shape = Part.makeCompound(shapes) if shapes else Part.Shape()


def _pieces_of(linked, sub, to_local):
    """The pieces of element `sub` of `linked` in the coordinates of the companion's
    component, or None when FreeCAD has no such element."""
    if linked is None or not sub or sub.startswith("?"):
        return None
    shape = element(linked, sub)
    if shape is None:
        return None
    if to_local is not None:
        shape.transformShape(to_local)
    return pieces(shape)


def _kind(piece):
    from . import edge_kind

    if piece.ShapeType == "Vertex":
        return "vertex"
    return edge_kind.kind(piece)


def _same_number(linked, sub, to_local, old):
    """The pieces of the element at the number FreeCAD lost ("?Edge5": Edge5 now) when they
    are like the ones before (as many, the same kinds, in order), else None."""
    if not old:
        return None
    found = _pieces_of(linked, sub.lstrip("?"), to_local)
    if found is None or len(found) != len(old):
        return None
    if [_kind(p) for p in found] != [_kind(p) for p in old]:
        return None
    return found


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
    from . import sketch_companions

    kind = "".join(c for c in (sub or "") if c.isalpha())
    if kind not in ("Face", "Edge", "Vertex"):
        raise ValueError("it takes edges, corners and faces.")
    if obj is None or obj is sketch or sketch_companions.owner(obj) is sketch:
        raise ValueError("that is in this sketch already.")
    shape = element(obj, sub)
    if shape is None:
        raise ValueError("%s has no %s any more." % (obj.Label, sub))
    brought = pieces(shape)
    if not brought:
        raise ValueError("%s of %s has no edge to bring in." % (sub, obj.Label))
    if _built_on(obj, sketch):
        raise ValueError(
            "%s is built on this sketch, so the sketch cannot include it (make a new sketch "
            "for it)." % obj.Label
        )
    found = curves_of(sketch)
    if found is not None and _has(found, obj, sub):
        return 0
    found = ensure(sketch)
    before = list(found.Elements)
    flat = links(found)
    built = parts(found) or {}
    local = _pieces_of(obj, sub, _to_container(found)) or []
    again = [
        k
        for k, o, s in flat
        if o is obj
        and s.startswith("?")
        and s.lstrip("?") == sub
        and _same_place(built.get(k, []), local)
    ]
    if again:
        # an element whose name FreeCAD lost (found again by its number), picked again: it
        # is linked again in its place (its number in the list stays: the 3D points tied
        # to it stay tied), not brought in twice
        found.Elements = [(o, sub if k == again[0] else s) for k, o, s in flat]
    else:
        found.Elements = before + [(obj, sub)]
    found.recompute()
    if found.Shape.isNull() or "Invalid" in found.State:
        found.Elements = before  # (the caller's undo step goes too)
        found.recompute()
        raise ValueError("%s of %s could not be brought in." % (sub, obj.Label))
    log(
        "Include 3D Geometry: %s.%s in %s at its place in space (%d %s)"
        % (
            obj.Label,
            sub,
            sketch.Label,
            len(brought),
            "corner" if brought[0].ShapeType == "Vertex" else "edge(s)",
        )
    )
    return len(brought)


# -- points to snap to, and ties ------------------------------------------------------------
def _spot_points(piece):
    """[(spot, global point)] of one piece (sketch3d_core.edge_spots)."""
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
    found = edge_kind.describe(piece).circle()
    if found is not None:
        centre = tuple(found[0])
    return core.edge_spots(start, end, middle, centre)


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
            shape = element(linked, sub) if linked is not None else None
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
        built = _built_pieces(obj)
    except Exception:
        return []
    for k, linked, _sub in links(obj):
        source = getattr(linked, "Name", "")
        for j, piece in enumerate(built.get(k, [])):
            try:
                found = _spot_points(piece)
            except Exception:
                continue
            for spot, p in found:
                local = _tuple(inverse.multVec(App.Vector(*p)))
                out.append((local, core.include_tie(obj.Name, k, j, spot, source)))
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
        for name_, p in _spot_points(items[j]):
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
