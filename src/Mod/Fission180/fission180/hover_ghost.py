# SPDX-License-Identifier: LGPL-2.1-or-later
"""A faint, see-through ghost of a hidden body while its browser row is hovered (Luca,
2026-10-26: "If i hover over a body in the browser that is hidden, I should get a preview of
that body in the workspace. A ghost body if you will.").

The browser lights a shown body up through FreeCAD's preselection, which only colours what
is drawn. A hidden body, component or mesh body gets a temporary Coin node instead: its
faces, light blue and see-through, unclickable, in the 3D view's scene graph. Nothing else
changes: no document or view property is touched (FreeCAD records those in the undo history
and in the file). A body the timeline marker stands before has no solid there and gets no
ghost; neither does a component the marker hid. The tessellation is kept per object until
its shape or place changes, so hovering up and down a big design stays quick.
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import warn
from .neon_scene_core import Live

COLOUR = Live((0.45, 0.62, 0.92), "hover")
TRANSPARENCY = 0.72
DEFLECTION = 0.002  # of the shape's size: coarse is fine for a ghost
_STATE = {"node": None, "view": None, "object": None}
_CACHE = {}  # (document, object) -> (key, coin node, size: its number of face indices)
_LIMIT = 40
# The kept ghosts together hold at most this many face indices (4 a triangle, ~16 MB in
# Coin): a ghost of a big part held about 2 MB per 200 holes (efficiency sweep S06-03), and
# 40 of them could take hundreds of MB. The oldest go first; a dropped ghost is built again,
# the same, on its next hover.
_BUDGET = 4000000


def current():
    """The object whose ghost is shown, or None (tests)."""
    return _STATE["object"]


def node():
    """The ghost's Coin node in the scene graph, or None (tests)."""
    return _STATE["node"]


def _rolled_back(obj):
    try:
        from . import timeline_ops

        return bool(getattr(obj, timeline_ops.ROLLED_HIDDEN, False))
    except Exception:
        return False


def _visible(obj):
    """True when `obj` is drawn as it is (no ghost needed). A body shown only to draw one of
    its sketches (body_visibility.py: the body on, its solid hidden) counts as hidden: the
    browser shows it hidden, and hovering its row shows its ghost (Luca, 2026-11-10)."""
    try:
        from . import body_visibility

        return obj.ViewObject is not None and body_visibility.drawn(obj)
    except Exception:
        return False


def _placed(obj, copied=True, big=True):
    """(shape or mesh in design coordinates, key) of one solid thing, or (None, None).
    `copied` False: (None, key) without the copy, enough to find a kept ghost (copying the
    whole body on every hover took 7-49 ms on big plates: efficiency sweep S06-04). `big`:
    a mesh body of very many triangles as a _BigMesh, which only _build_counted can draw."""
    try:
        place = obj.getGlobalPlacement()
    except Exception:
        place = App.Placement()
    if obj.TypeId == "PartDesign::Body" and getattr(obj, "Tip", None) is None:
        return None, None  # the marker stands before its first step: nothing exists yet
    mesh = getattr(obj, "Mesh", None)
    if mesh is not None and obj.isDerivedFrom("Mesh::Feature"):
        # (the area: Smooth and Direct Edit's moves keep the number of faces)
        size = (mesh.CountFacets, mesh.CountPoints, round(mesh.Area, 6))
        key = ("mesh", obj.Name, size, tuple(place.toMatrix().A))
        if not copied:
            return None, key
        drawn = _big_mesh(obj, place) if big else None
        if drawn is not None:
            return drawn, key
        copy = mesh.copy()
        copy.Placement = place
        return copy, key
    shape = getattr(obj, "Shape", None)
    # counted, not listed: shape.Faces makes a list of every face
    if shape is None or shape.isNull() or not (shape.countElement("Face") or shape.Solids):
        return None, None
    from . import shape_id

    key = ("shape", obj.Name, shape_id.of(shape), tuple(place.toMatrix().A))
    if not copied:
        return None, key
    # (with the triangles it is drawn by: made again, they took 0.26 s for each body)
    copy = shape.copy(False, True)
    copy.Placement = place
    return copy, key


class _BigMesh:
    """A mesh body of very many triangles, placed: drawn by mesh_fast's node (the lists of
    points and triangles made below took half a minute for 4 million)."""

    def __init__(self, node, place, count):
        self.node, self.place, self.count = node, place, count


def _big_mesh(obj, place):
    from . import mesh_fast

    node = mesh_fast.node_of(obj)
    return None if node is None else _BigMesh(node, place, obj.Mesh.CountFacets)


def _pieces(obj):
    """The solid things a ghost of `obj` shows: a body, a mesh body, a solid, or each one
    of them inside a component."""
    if obj.TypeId == "App::Part":
        found = []
        for child in obj.OutListRecursive:
            if child.TypeId == "PartDesign::Body" or child.isDerivedFrom("Mesh::Feature"):
                found.append(child)
            elif child.isDerivedFrom("Part::Feature") and child.getParentGeoFeatureGroup() in (
                obj,
                None,
            ):
                try:
                    from . import bodies

                    if bodies.body_of(child) is None and child.Shape.Solids:
                        found.append(child)
                except Exception:
                    pass
        return found
    return [obj]


def _faces(placed, least=0.01):
    """(points, triangles) of a shape or mesh; `least`: no finer than this (mm)."""
    if hasattr(placed, "Topology") and hasattr(placed, "CountFacets"):
        points, facets = placed.Topology
        return points, facets
    from . import surface_analysis

    size = max(placed.BoundBox.DiagonalLength, 1e-3)
    return surface_analysis.drawn_shape(placed, max(size * DEFLECTION, least))


def local_pieces(obj, kept):
    """[(where it stands, Coin node in its own coordinates)] of what a ghost of `obj` shows, to
    draw the same parts at several places or again and again (a joint's limits: joints_limit_drag;
    triangles made for each ghost took a minute for a subassembly of 100 bodies). `kept`: the
    caller's {name: (key, node)}, a node is made again only when its shape changed; `drop`
    gives them back. Bodies that are hidden have no ghost beside ones that show."""
    out = []
    least = None
    pieces = _pieces(obj)
    for piece in [p for p in pieces if _visible(p)] or pieces:
        _none, key = _placed(piece, copied=False)
        if key is None:
            continue
        found = kept.get(piece.Name)
        if found is None or not _same_but_place(found[0], key):
            shape, _key = _placed(piece)
            if shape is None:
                continue
            if isinstance(shape, _BigMesh):
                node = shape.node
            else:
                shape.Placement = App.Placement()
                if least is None:  # (a small ball in a big subassembly needs no 240,000)
                    least = max(0.01, 0.25 * DEFLECTION * _biggest(obj))
                node = _triangles(shape, least)[0]
                if node is None:
                    continue
            node.ref()
            if found is not None:
                found[1].unref()
            found = kept[piece.Name] = (key, node)
        try:
            place = piece.getGlobalPlacement()
        except Exception:
            place = App.Placement()
        out.append((place, found[1]))
    return out


def _same_but_place(one, other):
    """Whether two keys of _placed mean the same shape, wherever it stands (a body that was moved
    by itself has the place in its shape too)."""
    if one[:2] != other[:2]:
        return False
    if one[0] == "shape":
        return bool(one[2].shape.isPartner(other[2].shape))
    return one[2] == other[2]


def _biggest(obj):
    """The size (mm) of the biggest part `obj` shows."""
    sizes = [0.0]
    for piece in _pieces(obj):
        try:
            sizes.append(piece.Shape.BoundBox.DiagonalLength)
        except Exception:
            pass
    return max(size for size in sizes if size < 1e9)


def drop(kept):
    """Let go of local_pieces' nodes."""
    for _key, node in kept.values():
        try:
            node.unref()
        except Exception:
            pass
    kept.clear()


def build_local(pieces, colour=COLOUR, transparency=TRANSPARENCY):
    """A ghost of local_pieces' [(place, node)], or None."""
    if not pieces:
        return None
    sep = _empty(colour, transparency)
    for place, node in pieces:
        sep.addChild(_moved(place, node))
    return sep


def build(pieces, colour=COLOUR, transparency=TRANSPARENCY):
    """A see-through, unclickable Coin node of placed shapes / meshes (not yet in a view; the
    caller adds it to a scene graph and takes it out again), or None."""
    return _build(pieces, colour, transparency)


def _build(pieces, colour=COLOUR, transparency=TRANSPARENCY):
    return _build_counted(pieces, colour, transparency)[0]


def _empty(colour, transparency):
    """A ghost's node with its look and nothing in it yet."""
    from pivy import coin

    sep = coin.SoSeparator()
    sep.setName("Fission180HoverGhost")
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    sep.addChild(pick)
    hints = coin.SoShapeHints()
    hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
    hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
    sep.addChild(hints)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*colour)
    material.emissiveColor.setValue(*(c * 0.35 for c in colour))
    material.transparency.setValue(transparency)
    sep.addChild(material)
    return sep


def _moved(place, node):
    """`node`, drawn at `place`."""
    from pivy import coin

    group = coin.SoSeparator()
    move = coin.SoMatrixTransform()
    a = place.toMatrix().A
    move.matrix.setValue(*[a[4 * column + row] for row in range(4) for column in range(4)])
    group.addChild(move)
    group.addChild(node)
    return group


def _triangles(placed, least=0.01):
    """(the Coin node of a shape's or mesh's triangles or None, how many face indices)."""
    from pivy import coin

    points, triangles = _faces(placed, least)
    if not points or not triangles:
        return None, 0
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(points), [(p.x, p.y, p.z) for p in points])
    index = [i for tri in triangles for i in (int(tri[0]), int(tri[1]), int(tri[2]), -1)]
    faces = coin.SoIndexedFaceSet()
    faces.coordIndex.setValues(0, len(index), index)
    group = coin.SoSeparator()
    group.addChild(coords)
    group.addChild(faces)
    return group, len(index)


def _build_counted(pieces, colour=COLOUR, transparency=TRANSPARENCY):
    """(_build's node or None, how many face indices it holds)."""
    sep = _empty(colour, transparency)
    drawn = size = 0
    for placed in pieces:
        if isinstance(placed, _BigMesh):
            group, count = _moved(placed.place, placed.node), 4 * placed.count
        else:
            group, count = _triangles(placed)
            if group is None:
                continue
        sep.addChild(group)
        drawn += 1
        size += count
    return (sep, size) if drawn else (None, 0)


def _ghost_of(obj):
    """The Coin node of `obj`'s ghost (kept until its shapes or places change), or None."""
    pieces, keys = [], []
    for piece in _pieces(obj):
        if piece is not obj and obj.TypeId == "App::Part" and _rolled_back(piece):
            continue
        _none, key = _placed(piece, copied=False)
        if key is not None:
            pieces.append(piece)
            keys.append(key)
    if not pieces:
        return None
    key = tuple(keys)
    memo = (obj.Document.Name, obj.Name)
    found = _CACHE.get(memo)
    if found is not None and found[0] == key:
        return found[1]
    placed = []  # copied only now, for a ghost not kept
    for piece in pieces:
        shape, _key = _placed(piece)
        if shape is not None:
            placed.append(shape)
    built, size = _build_counted(placed)
    if built is None:
        return None
    built.ref()  # kept alive between hovers (the cache owns it)
    if found is not None:
        try:
            found[1].unref()
        except Exception:
            pass
    _CACHE[memo] = (key, built, size)
    _trim(memo)
    return built


def _trim(keep):
    """Drop the oldest kept ghosts (never `keep`, the one just built) while more than _LIMIT
    are kept or together they hold more than _BUDGET face indices."""
    total = sum(entry[2] for entry in _CACHE.values())
    for old in list(_CACHE):
        if len(_CACHE) <= _LIMIT and total <= _BUDGET:
            return
        if old == keep:
            continue
        entry = _CACHE.pop(old)
        total -= entry[2]
        try:
            entry[1].unref()
        except Exception:
            pass


def wanted(obj):
    """True when hovering `obj`'s row shows a ghost: a hidden body, component, mesh body or
    loose solid that exists at the marker's place."""
    try:
        if obj is None or obj.Document is None or _visible(obj) or _rolled_back(obj):
            return False
        if obj.TypeId in ("PartDesign::Body", "App::Part"):
            return True
        if obj.isDerivedFrom("Mesh::Feature"):
            return True
        if obj.isDerivedFrom("Part::Feature") and obj.getParentGeoFeatureGroup() is None:
            from . import bodies

            return bodies.body_of(obj) is None and bool(obj.Shape.Solids)
    except Exception:
        return False
    return False


def show(obj):
    """Show `obj`'s ghost (and no other) when it is wanted; hide any ghost otherwise. Never
    raises."""
    try:
        if obj is not None and obj is _STATE["object"] and _STATE["node"] is not None:
            return
        hide()
        if not wanted(obj):
            return
        gdoc = Gui.getDocument(obj.Document.Name)
        view = gdoc.ActiveView if gdoc is not None else None
        if view is None or not hasattr(view, "getSceneGraph"):
            return
        ghost = _ghost_of(obj)
        if ghost is None:
            return
        view.getSceneGraph().addChild(ghost)
        _STATE.update(node=ghost, view=view, object=obj)
    except Exception as exc:
        warn("hover ghost: %s" % exc)


def hide():
    """Take the ghost out of the 3D view, if one is shown. Never raises."""
    ghost, view = _STATE["node"], _STATE["view"]
    _STATE.update(node=None, view=None, object=None)
    if ghost is None or view is None:
        return
    try:
        view.getSceneGraph().removeChild(ghost)
    except Exception:
        pass


def forget(doc_name=None):
    """Drop the kept ghosts (of one document, or all): bodies_gui calls it when a design is
    closed, so the ghosts' meshes do not stay for the session (efficiency sweep S06-03). The
    ghost shown goes too when it is one of them."""
    shown = _STATE["object"]
    try:
        shown_doc = shown.Document.Name if shown is not None else None
    except Exception:
        shown_doc = None  # its design is going: take the ghost out
    if doc_name is None or shown_doc is None or shown_doc == doc_name:
        hide()
    for memo in [m for m in _CACHE if doc_name is None or m[0] == doc_name]:
        try:
            _CACHE.pop(memo)[1].unref()
        except Exception:
            pass
