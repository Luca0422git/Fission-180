# SPDX-License-Identifier: LGPL-2.1-or-later
"""One curve at a time of a sketch's Project to Surface curves (sketch_project.py) and
Isoparametric curves (surface_iso.py), as Fusion deletes one projected curve, or breaks its
link (right-click > Break Link), and leaves the others (2026-12-18). No Qt.

Each of these objects makes its curves from a list of sources: Project to Surface one
source per sketch curve, edge or point it lands (Along Vector can land one curve in several
pieces), Isoparametric one per place across the face (Single: one; Distributed: Count; a
trimmed face can cut one into pieces). The object keeps, hidden:

- Pieces: how many curves each source gave last time (so a curve of the shape is a source
  and a piece of it);
- Dropped: the curves taken out ("source:piece"), left out of the shape from then on;
- DroppedFor: the settings Dropped was made for (Project to Surface's type and direction;
  Isoparametric's direction, mode, distance and count). Other settings make other curves:
  then they all come back.

Project to Surface takes a source whose curves all went out of its list (Curves), so a
sketch curve deleted later does not leave a gap. When every curve is gone, the object goes.
Break Link makes each curve the sketch's own 3D curve where it is now (as Include 3D
Geometry's, sketch_include3d._as_3d_curve) and takes it out here.
"""

import FreeCAD as App

from . import log

PIECES = "Pieces"
DROPPED = "Dropped"
DROPPED_FOR = "DroppedFor"


def setup(obj, group):
    """The hidden properties (an object saved before they existed gets them)."""
    props = obj.PropertiesList
    # no-tr: begin
    for kind, name, doc in (
        ("App::PropertyIntegerList", PIECES, "How many curves each source gave"),
        ("App::PropertyStringList", DROPPED, "Curves taken out (source:piece)"),
        ("App::PropertyString", DROPPED_FOR, "The settings the curves were taken out with"),
    ):
        # no-tr: end
        if name not in props:
            obj.addProperty(kind, name, group, doc)
            obj.setEditorMode(name, 2)


def _parse(text):
    try:
        s, k = text.split(":")
        return int(s), int(k)
    except Exception:
        return None


def dropped(obj, signature):
    """{(source, piece)} taken out, for these settings (other settings: none)."""
    if getattr(obj, DROPPED_FOR, "") != signature:
        return set()
    found = set()
    for text in getattr(obj, DROPPED, None) or []:
        pair = _parse(text)
        if pair is not None:
            found.add(pair)
    return found


def assemble(obj, per_source, signature):
    """The curves to show from [[pieces] per source]: those not taken out. Keeps Pieces."""
    gone = dropped(obj, signature)
    counts = [len(items) for items in per_source]
    if list(getattr(obj, PIECES, None) or []) != counts:
        setattr(obj, PIECES, counts)
    return [
        p for s, items in enumerate(per_source) for k, p in enumerate(items) if (s, k) not in gone
    ]


def slots(obj, signature):
    """[(source, piece)] of the shape's curves in order, or None when the shape and its
    counts do not agree (an older shape)."""
    gone = dropped(obj, signature)
    out = []
    for s, n in enumerate(getattr(obj, PIECES, None) or []):
        out += [(s, k) for k in range(n) if (s, k) not in gone]
    try:
        subs = list(obj.Shape.SubShapes) if not obj.Shape.isNull() else []
    except Exception:
        return None
    return out if len(out) == len(subs) else None


def is_surface_curves(obj):
    """Project to Surface's or Isoparametric curves of a sketch (one curve at a time)."""
    from . import sketch_companions

    proxy = getattr(obj, "Proxy", None)
    return bool(
        proxy is not None
        and hasattr(proxy, "signature")
        and sketch_companions.is_companion(obj)
        and PIECES in obj.PropertiesList
    )


def _container_matrix(obj):
    try:
        from . import components

        holder = components.container_of(obj)
        if holder is not None:
            return holder.getGlobalPlacement().toMatrix()
    except Exception:
        pass
    return None


def curves(obj):
    """[piece] of the shape, in global coordinates (its component's placement applied)."""
    try:
        subs = list(obj.Shape.SubShapes) if not obj.Shape.isNull() else []
    except Exception:
        return []
    matrix = _container_matrix(obj)
    if matrix is None:
        return subs
    out = []
    for piece in subs:
        piece = piece.copy()
        piece.transformShape(matrix)
        out.append(piece)
    return out


def name_of(obj, i):
    """ "EdgeN" / "VertexN" of curve `i` of the shape (what selection names it by), or None."""
    try:
        subs = list(obj.Shape.SubShapes)
        piece = subs[i]
    except Exception:
        return None
    items = obj.Shape.Vertexes if piece.ShapeType == "Vertex" else obj.Shape.Edges
    kind = "Vertex" if piece.ShapeType == "Vertex" else "Edge"
    for n, item in enumerate(items, start=1):
        if item.isSame(piece):
            return "%s%d" % (kind, n)
    return None


def index_of(obj, name):
    """The curve number in the shape of element `name`, or None (a corner where two of its
    curves meet is no curve of its own)."""
    try:
        target = obj.Shape.getElement(name)
        subs = list(obj.Shape.SubShapes)
    except Exception:
        return None
    for i, piece in enumerate(subs):
        if piece.ShapeType == target.ShapeType and piece.isSame(target):
            return i
    return None


def remove(sketch, obj, indexes):
    """Take curves `indexes` (numbers in the shape) out; the others stay as they are. The
    object goes when none is left. Returns how many went. No undo step of its own."""
    import Part

    signature = obj.Proxy.signature(obj)
    order = slots(obj, signature)
    if order is None:
        obj.recompute()
        order = slots(obj, signature)
    if order is None:
        return 0
    picks = {order[i] for i in indexes if 0 <= i < len(order)}
    if not picks:
        return 0
    gone = dropped(obj, signature) | picks
    counts = list(getattr(obj, PIECES, None) or [])
    if all((s, k) in gone for s, n in enumerate(counts) for k in range(n)):
        name = obj.Label
        obj.Document.removeObject(obj.Name)
        log("%s: the last curve of %s deleted: it goes" % (name, sketch.Label))
        return len(picks)
    whole = {s for s, n in enumerate(counts) if n and all((s, k) in gone for k in range(n))}
    forget = getattr(obj.Proxy, "forget", None)
    remap = forget(obj, whole) if whole and forget is not None else None
    if remap is not None:
        # (the sources whose curves all went left the object's list: the others renumbered)
        gone = {(remap[s], k) for s, k in gone if s in remap}
        counts = [n for s, n in enumerate(counts) if s in remap]
    kept_shapes = [p for p, slot in zip(obj.Shape.SubShapes, order) if slot not in picks]
    setattr(obj, PIECES, counts)
    setattr(obj, DROPPED_FOR, signature)
    setattr(obj, DROPPED, ["%d:%d" % pair for pair in sorted(gone)])
    obj.Shape = Part.makeCompound(kept_shapes) if kept_shapes else Part.Shape()
    obj.recompute()
    log("%s: %d curve(s) taken out of %s" % (obj.Label, len(picks), sketch.Label))
    return len(picks)


def break_links(sketch, obj, indexes):
    """Break Link: curves `indexes` become the sketch's own 3D curves where they are now
    (no longer following the faces) and leave here. Returns how many were made."""
    from . import sketch_include3d

    pieces = curves(obj)
    inverse = sketch.getGlobalPlacement().inverse()
    made, used = 0, []
    for i in sorted(set(indexes)):
        if 0 <= i < len(pieces) and sketch_include3d._as_3d_curve(sketch, pieces[i], inverse):
            made += 1
            used.append(i)
    if used:
        label = obj.Label
        remove(sketch, obj, used)
        log("%s: Break Link: %d curve(s) of %s" % (label, made, sketch.Label))
    return made


def rows(obj):
    """[(element name, kind)] of the curves, in order (the AI's get_sketch)."""
    from . import edge_kind

    out = []
    try:
        subs = list(obj.Shape.SubShapes) if not obj.Shape.isNull() else []
    except Exception:
        return out
    for i, piece in enumerate(subs):
        name = name_of(obj, i)
        if name is None:
            continue
        kind = "point" if piece.ShapeType == "Vertex" else edge_kind.kind(piece)
        out.append((name, kind))
    return out


def signature_text(*values):
    """Settings as one string (floats rounded, so a saved and reopened design agrees)."""
    parts = []
    for v in values:
        if isinstance(v, float):
            parts.append("%.6g" % v)
        elif isinstance(v, App.Vector):
            parts.append(",".join("%.6g" % c for c in (v.x, v.y, v.z)))
        else:
            parts.append(str(v))
    return "|".join(parts)
