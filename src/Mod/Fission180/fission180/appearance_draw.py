# SPDX-License-Identifier: LGPL-2.1-or-later
"""A textured look in the 3D view: the pattern (appearance_textures.py) laid over a step's
faces. GUI only (Coin through pivy), no Qt.

FreeCAD's own face drawing takes no texture coordinates (a texture put before it shows as
one flat tint), so the pattern is drawn by a second, plain face set on the very same
triangles, a hair in front of the faces, never picked: the pattern in its colours
(appearance_textures.inks: a wood's grain a deeper, warmer brown of the look's colour, or the
look's own Pattern colour) with its strength as alpha, lit by the same light as the faces
(the step's own normals), so a grain line on a face in shadow is in shadow too. The faces
below keep their colour, their shine and the highlight of a hovered or selected face, which
all show through the pattern. The node sits inside the step's own display (its "FlatRoot"),
so it follows the step's eye, its place, its display mode and the copies of its component.

Where the pattern lands is appearance_mapping.py: under Automatic a wood grain is cut from one
solid block (no seam where faces meet) and a free-form face is mapped on one plane (no seam
inside it).

Honest limits: bumps, roughness maps, reflections and cut-outs (a mesh's holes are drawn
dark, not open) belong to rendering.
"""

from . import appearance_mapping as mapping
from . import appearance_textures as textures
from . import warn

NODE = "Fission180LookTexture"
# A step drawn with more triangles than this gets its pattern a moment after its last change
# (LATER) instead of at once: working out a big part's pattern takes a noticeable moment, and
# a dialog's live preview changes the part at every step of a drag.
BIG = 6000
LATER = None  # set by appearance_ui: LATER(key, fn) runs fn shortly after the last call for key
# (tests, diagnostics) how often a big part's pattern was put off, and how often a pattern
# was worked out: while a big part is dragged the first grows, the second does not
COUNTS = {"later": 0, "laid": 0}
_STAMPS = {}  # (document, step) -> what the step's pattern was last built from
# (document, step) of every step a pattern was ever put on in this session (until its design
# closes): only update() puts one there, so a step not in it has none, and asking a step with
# no look whether it has one needs no walk through its Coin nodes (after every recompute that
# walk ran for every step of every body with a look: 0.5 s for 40 bodies)
_DRAWN = set()
_TEXTURES = {}  # (pattern, dark, light) -> its Coin texture node (shared by the steps showing it)
_TEXTURES_KEPT = 48


def _named(node, name):
    """The first node called `name` under `node` (depth first), or None."""
    try:
        if node.getName().getString() == name:
            return node
        count = node.getNumChildren() if hasattr(node, "getNumChildren") else 0
    except Exception:
        return None
    for index in range(count):
        found = _named(node.getChild(index), name)
        if found is not None:
            return found
    return None


def _type(node):
    try:
        return node.getTypeId().getName().getString()
    except Exception:
        return ""


def _flat_root(vobj):
    try:
        return _named(vobj.RootNode, "FlatRoot")
    except Exception:
        return None


def _normals(flat):
    """The normals FreeCAD lights the step's faces with (one per point of the faces, in the
    order of the coordinates), or None."""
    for index in range(flat.getNumChildren()):
        child = flat.getChild(index)
        if _type(child) == "Normal":
            return child
    return None


def _display_nodes(vobj, flat):
    """(the coordinates node, the faces node) FreeCAD draws the step with, or None."""
    root = vobj.RootNode
    coords = None
    for index in range(root.getNumChildren()):
        child = root.getChild(index)
        if _type(child) == "Coordinate3":
            coords = child
            break
    faces = None
    for index in range(flat.getNumChildren()):
        child = flat.getChild(index)
        if _type(child) == "SoBrepFaceSet":
            faces = child
            break
    if coords is None or faces is None:
        return None
    return coords, faces


def _display(nodes):
    """(points, corner indices, triangles per face) of the triangles FreeCAD draws for the
    step. Points are (x, y, z) in the step's own coordinates."""
    coords, faces = nodes
    points = [p.getValue() for p in coords.point.getValues()]
    corners = list(faces.coordIndex.getValues())
    parts = list(faces.partIndex.getValues())
    return points, corners, parts


def _face_kinds(shape):
    """What each face is, for the Automatic projection (appearance_mapping.triangle_uvs)."""
    kinds = []
    for face in shape.Faces:
        kind = None
        try:
            surface = face.Surface
            name = surface.TypeId
            if name == "Part::GeomPlane":
                kind = None  # the triangle's own normal says it (and which side is out)
            elif name == "Part::GeomCylinder":
                c, a = surface.Center, surface.Axis
                kind = ("cylinder", (c.x, c.y, c.z), (a.x, a.y, a.z), float(surface.Radius))
            elif name == "Part::GeomToroid":
                c, a = surface.Center, surface.Axis
                kind = (
                    "torus",
                    (c.x, c.y, c.z),
                    (a.x, a.y, a.z),
                    float(surface.MajorRadius),
                    float(surface.MinorRadius),
                )
            elif name in ("Part::GeomCone", "Part::GeomSphere", "Part::GeomSurfaceOfRevolution"):
                kind = _turned(face, surface, name)
        except Exception:
            kind = None
        kinds.append(kind)
    return kinds


def _whole_rounds(shape):
    """For each face: True when it is a whole round (a shaft, a ring, a ball: three quarters
    of a turn or more), which Automatic wraps round its axis; a part of one (a fillet, a
    rounded corner) blends with the faces beside it instead."""
    out = []
    for face in shape.Faces:
        whole = False
        try:
            name = face.Surface.TypeId
            u0, u1, v0, v1 = face.ParameterRange
            enough = 1.5 * 3.141592653589793
            if name == "Part::GeomToroid":
                whole = (u1 - u0) >= enough and (v1 - v0) >= enough
            elif name in (
                "Part::GeomCylinder",
                "Part::GeomCone",
                "Part::GeomSphere",
                "Part::GeomSurfaceOfRevolution",
            ):
                whole = (u1 - u0) >= enough
        except Exception:
            whole = False
        out.append(whole)
    return out


def _turned(face, surface, name):
    """A face turned round an axis (a cone, a ball, a lathe shape) wraps like a cylinder of
    the radius it has at its middle: ("cylinder", point on the axis, direction, radius)."""
    if name == "Part::GeomSurfaceOfRevolution":
        origin, axis = surface.Location, surface.Direction
    else:
        origin, axis = surface.Center, surface.Axis
    u0, u1, v0, v1 = face.ParameterRange
    middle = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    away = middle - origin
    radius = (away - axis * away.dot(axis)).Length
    if radius < 1e-6:
        return None
    return ("cylinder", (origin.x, origin.y, origin.z), (axis.x, axis.y, axis.z), float(radius))


def inks(group):
    """(dark, light) colours a group's pattern is drawn in (appearance_textures.inks)."""
    return textures.inks(
        group["texture"], group.get("color") or (0.5, 0.5, 0.5), group.get("pattern_color")
    )


def _texture(name, dark, light):
    from pivy import coin

    key = (
        name,
        tuple(int(round(c * 255)) for c in dark),
        tuple(int(round(c * 255)) for c in light),
    )
    node = _TEXTURES.get(key)
    if node is not None:
        return node
    data = textures.colored_pixels(name, dark, light)
    if data is None:
        return None
    node = coin.SoTexture2()
    node.image.setValue(coin.SbVec2s(textures.SIZE, textures.SIZE), 4, data)
    node.model = coin.SoTexture2.MODULATE
    node.wrapS = coin.SoTexture2.REPEAT
    node.wrapT = coin.SoTexture2.REPEAT
    node.ref()  # ours: kept while steps come and go
    if len(_TEXTURES) >= _TEXTURES_KEPT:  # (a step still showing a dropped one keeps it)
        _TEXTURES.pop(next(iter(_TEXTURES))).unref()
    _TEXTURES[key] = node
    return node


def _triangles(display, wanted):
    """(face number, corner index of its first corner, [three points]) of every triangle
    of the faces wanted (None: all)."""
    points, corners, parts = display
    corner = 0
    for face_index, count in enumerate(parts):
        take = wanted is None or face_index in wanted
        for _triangle in range(count):
            if corner + 2 >= len(corners):
                return
            if take:
                try:
                    tri = [points[corners[corner + i]] for i in range(3)]
                except IndexError:
                    tri = None
                if tri is not None:
                    yield face_index, corner, tri
            corner += 4  # three corners and the -1 that ends a triangle


def mapped(group, display, kinds, box, normals=None, whole=None):
    """The layers one pattern is drawn in on the faces of `display` ((points, corner
    indices, triangles per face) as FreeCAD draws a step): [{"key": what projection,
    "points", "uvs", "normals": three per triangle, "alphas": how much of the pattern shows
    at each corner (None: all of it), "triangles": the triangles in it}]. Where the pattern
    lands is appearance_mapping. Under Automatic a pattern other than a wood grain is drawn
    in up to three layers, one per projection along the body's axes, blended where a face
    looks along two of them (appearance_mapping.axis_weights). No Coin: the headless checks
    run it on real solids (texture_seams_check.py).

    group["legacy"]: a body saved before appearance_mapping.VERSION 2: its first arithmetic,
    exactly (one layer, each triangle of a face that is not round on its own plane).
    whole: for each face, True when it is a whole round (_whole_rounds); None: all are."""
    wanted = group.get("faces")  # None: every face
    options = mapping.with_defaults(group.get("map"))
    size = mapping.repeat_mm(
        textures.tile_mm(group["texture"]), group.get("scale", 100.0), options["scale"]
    )
    rotation = float(group.get("rotation", 0.0) or 0.0)
    middle, reach, extent = box
    automatic = options["projection"] == "automatic"
    legacy = bool(group.get("legacy"))
    solid = None
    if automatic and not legacy and textures.is_solid(group["texture"]):
        solid = mapping.solid_axes(extent)
    blend = automatic and not legacy and solid is None
    layers = {}

    def layer(key, blended):
        found = layers.get(key)
        if found is None:
            found = layers[key] = {
                "key": key,
                "points": [],
                "uvs": [],
                "normals": [],
                "alphas": [] if blended else None,
                "triangles": 0,
                "faces": [],  # the face number of each triangle
            }
        return found

    _points, corners, _parts = display
    for face_index, corner, tri in _triangles(display, wanted):
        kind = kinds[face_index] if face_index < len(kinds) else None
        corner_normals = _corner_normals(normals, corners, corner, tri)
        if blend and kind is not None and whole is not None:
            if face_index >= len(whole) or not whole[face_index]:
                kind = None  # a part of a round (a fillet): blended like its neighbours
        if blend and kind is None:
            flat = mapping.triangle_normal(*tri)
            weights = [dict(mapping.axis_weights(n)) for n in corner_normals]
            for index in range(3):
                alphas = [w.get(index, 0.0) for w in weights]
                if max(alphas) < mapping.BLEND_FLOOR:
                    continue
                axis = mapping.signed_axis(index, flat)
                uvs = mapping.triangle_uvs(
                    tri, options, size, rotation, ("plane", axis), middle, reach
                )
                part = layer(("axis",) + axis, True)
                part["points"].extend(tri)
                part["uvs"].extend(uvs)
                part["normals"].extend(corner_normals)
                part["alphas"].extend(alphas)
                part["triangles"] += 1
                part["faces"].append(face_index)
            continue
        face = kind
        if face is None and automatic:
            face = ("plane", mapping.triangle_normal(*tri))  # (the first arithmetic)
        uvs = mapping.triangle_uvs(
            tri, options, size, rotation, face, middle, reach, solid=solid, legacy=legacy
        )
        part = layer(("main",), False)
        part["points"].extend(tri)
        part["uvs"].extend(uvs)
        part["normals"].extend(corner_normals)
        part["triangles"] += 1
        part["faces"].append(face_index)
    out = sorted(layers.values(), key=lambda item: item["key"])
    for item in out:  # a layer that shows wholly everywhere needs no blending
        if item["alphas"] is not None and min(item["alphas"]) > 0.999:
            item["alphas"] = None
    return out


def _group(coin, group, display, kinds, box, normals=None, whole=None):
    """The Coin nodes of one pattern on some faces of a step (one separator per layer of
    mapped(), under one separator for the pattern), or None (nothing to draw). box:
    (middle, reach, extent) of the step's solid; normals: FreeCAD's normals of the step's
    points (the pattern is lit as the faces are), or None."""
    texture = _texture(group["texture"], *inks(group))
    if texture is None:
        return None
    layers = mapped(group, display, kinds, box, normals, whole)
    if not layers:
        return None
    clear = max(0.0, min(1.0, float(group.get("transparency", 0.0))))
    sep = coin.SoSeparator()
    info = coin.SoInfo()  # (drawn(): how many triangles the pattern covers)
    info.string = "triangles %d" % _covered(layers)  # no-tr
    sep.addChild(info)
    sep.addChild(texture)
    for number, item in enumerate(layers):
        sep.addChild(_layer(coin, item, clear, number))
    return sep


def _covered(layers):
    """How many triangles the layers cover (a blended triangle is in two or three)."""
    seen = set()
    for item in layers:
        pts = item["points"]
        for i in range(0, len(pts), 3):
            seen.add((tuple(pts[i]), tuple(pts[i + 1]), tuple(pts[i + 2])))
    return len(seen)


def _layer(coin, item, clear, number):
    points, uvs, normals, alphas = item["points"], item["uvs"], item["normals"], item["alphas"]
    sep = coin.SoSeparator()
    if number:  # each layer a hair further in front: blended layers do not fight
        offset = coin.SoPolygonOffset()
        offset.factor = -2.0
        offset.units = -2.0 - number
        sep.addChild(offset)
    material = coin.SoMaterial()  # lit as the faces are (appearance.material_of): no shine
    material.ambientColor.setValue(0.25, 0.25, 0.25)
    material.specularColor.setValue(0.0, 0.0, 0.0)
    material.emissiveColor.setValue(0.0, 0.0, 0.0)
    if alphas is None:
        material.diffuseColor.setValue(1.0, 1.0, 1.0)
        material.transparency.setValue(clear)
    else:
        material.diffuseColor.setValues(0, len(alphas), [(1.0, 1.0, 1.0)] * len(alphas))
        see = [1.0 - (1.0 - clear) * max(0.0, min(1.0, a)) for a in alphas]
        material.transparency.setValues(0, len(see), see)
        bind = coin.SoMaterialBinding()
        bind.value = coin.SoMaterialBinding.PER_VERTEX_INDEXED
        sep.addChild(bind)
    sep.addChild(material)
    uv = coin.SoTextureCoordinate2()
    uv.point.setValues(0, len(uvs), uvs)
    sep.addChild(uv)
    normal = coin.SoNormal()
    normal.vector.setValues(0, len(normals), normals)
    sep.addChild(normal)
    nbind = coin.SoNormalBinding()
    nbind.value = coin.SoNormalBinding.PER_VERTEX_INDEXED
    sep.addChild(nbind)
    binding = coin.SoTextureCoordinateBinding()
    binding.value = coin.SoTextureCoordinateBinding.PER_VERTEX_INDEXED
    sep.addChild(binding)
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(points), points)
    sep.addChild(coords)
    faces = coin.SoIndexedFaceSet()
    index = []
    for i in range(0, len(points), 3):
        index += [i, i + 1, i + 2, -1]
    faces.coordIndex.setValues(0, len(index), index)
    sep.addChild(faces)
    return sep


def _corner_normals(normals, corners, corner, tri):
    """The normals of one triangle's three corners: FreeCAD's own (smooth on a curved face)
    where it has them, else the triangle's."""
    out = []
    flat = None
    for i in range(3):
        n = None
        if normals is not None:
            try:
                n = normals[corners[corner + i]]
            except IndexError:
                n = None
        if n is None or abs(n[0]) + abs(n[1]) + abs(n[2]) < 1e-9:
            if flat is None:
                flat = mapping.triangle_normal(*tri)
            n = flat
        out.append(n)
    return out


def _holder(coin):
    holder = coin.SoSeparator()
    holder.setName(NODE)
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    holder.addChild(pick)
    offset = coin.SoPolygonOffset()  # a hair in front of the faces it lies on
    offset.factor = -2.0
    offset.units = -2.0
    holder.addChild(offset)
    hints = coin.SoShapeHints()
    hints.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING
    holder.addChild(hints)
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.PHONG  # lit like the faces below (by their normals)
    holder.addChild(light)
    bind = coin.SoMaterialBinding()
    bind.value = coin.SoMaterialBinding.OVERALL
    holder.addChild(bind)
    return holder


def _existing(flat):
    for index in range(flat.getNumChildren()):
        child = flat.getChild(index)
        try:
            if child.getName().getString() == NODE:
                return index
        except Exception:
            continue
    return -1


def clear(step):
    """Take the pattern off a step's display."""
    try:
        _STAMPS.pop((step.Document.Name, step.Name), None)
        vobj = step.ViewObject
        flat = _flat_root(vobj) if vobj is not None else None
        if flat is None:
            return
        index = _existing(flat)
        if index >= 0:
            flat.removeChild(index)
    except Exception as exc:
        warn("look texture: %s" % exc)


def update(step, groups, stamp, now=False):
    """Draw the patterns `groups` on a step, or none.

    groups: [{"texture": name, "scale": %, "rotation": degrees, "faces": None (all) or a set
    of face numbers, "map": the body's Texture Map Controls, "transparency": 0..1}].
    stamp: anything that changes when the groups or the step's solid do; the same stamp as
    last time does nothing. now: also a big part's pattern at once. Returns True when
    something is drawn."""
    key = (step.Document.Name, step.Name)
    if not groups:
        if key in _STAMPS or (key in _DRAWN and _has_node(step)):
            clear(step)
        return False
    vobj = step.ViewObject
    if vobj is None:
        return False
    flat = _flat_root(vobj)
    if flat is None:
        return False
    nodes = _display_nodes(vobj, flat)
    if nodes is None:
        return False
    # (the counts are read first: reading every point of a big part takes a moment, and
    # nearly every call finds the pattern drawn already)
    asked = stamp
    stamp = (stamp, nodes[0].point.getNum(), nodes[1].coordIndex.getNum())
    if _STAMPS.get(key) == stamp and _existing(flat) >= 0:
        return True
    if not now and LATER is not None and nodes[1].coordIndex.getNum() // 4 > BIG:
        index = _existing(flat)
        if index >= 0:  # the old pattern no longer fits: plain until the new one is laid
            flat.removeChild(index)
        _STAMPS.pop(key, None)
        COUNTS["later"] += 1
        LATER(key, lambda: _update_later(key, groups, asked))
        return False
    COUNTS["laid"] += 1
    display = _display(nodes)
    from pivy import coin

    try:
        shape = step.Shape
        kinds = _face_kinds(shape)
        whole = _whole_rounds(shape)
        middle, reach, extent = body_box(shape)
    except Exception:
        kinds, whole, middle, reach, extent = [], None, (0.0, 0.0, 0.0), 1.0, (1.0, 1.0, 1.0)
    normals = None
    try:
        found = _normals(flat)
        if found is not None:
            normals = [n.getValue() for n in found.vector.getValues()]
    except Exception:
        normals = None
    holder = _holder(coin)
    drawn = 0
    for group in groups:
        try:
            node = _group(coin, group, display, kinds, (middle, reach, extent), normals, whole)
        except Exception as exc:
            warn("look texture %s: %s" % (group.get("texture"), exc))
            node = None
        if node is not None:
            holder.addChild(node)
            drawn += 1
    index = _existing(flat)
    if index >= 0:
        flat.removeChild(index)
    if not drawn:
        _STAMPS.pop(key, None)
        return False
    flat.addChild(holder)
    _DRAWN.add(key)
    _STAMPS[key] = stamp
    return True


def body_box(shape):
    """(middle, reach, extent) of a solid's box: its middle, half its diagonal and its x, y,
    z lengths (where patterns are measured from; Texture Map Controls' handles too)."""
    box = shape.BoundBox
    middle = (box.Center.x, box.Center.y, box.Center.z)
    reach = max(1e-6, box.DiagonalLength / 2.0)
    extent = (box.XLength, box.YLength, box.ZLength)
    return middle, reach, extent


def _update_later(key, groups, stamp):
    """A big part's pattern, a moment after its last change (LATER)."""
    try:
        import FreeCAD as App

        if key[0] not in App.listDocuments():
            return
        step = App.getDocument(key[0]).getObject(key[1])
        if step is None or step.ViewObject is None or not step.ViewObject.Visibility:
            return
        update(step, groups, stamp, now=True)
    except Exception as exc:
        warn("look texture: %s" % exc)


def _has_node(step):
    try:
        flat = _flat_root(step.ViewObject)
        return flat is not None and _existing(flat) >= 0
    except Exception:
        return False


def drawn(step):
    """(patterns drawn, triangles drawn) on a step's display now (tests, diagnostics)."""
    try:
        groups = triangles = 0
        for group in _groups(step):
            groups += 1
            for j in range(group.getNumChildren()):
                node = group.getChild(j)
                if _type(node) == "Info":
                    triangles += int(str(node.string.getValue().getString()).split()[-1])
        return groups, triangles
    except Exception:
        return 0, 0


def forget(doc_name):
    for key in [k for k in _STAMPS if k[0] == doc_name]:
        _STAMPS.pop(key, None)
    for key in [k for k in _DRAWN if k[0] == doc_name]:
        _DRAWN.discard(key)


def _groups(step):
    """The Coin separators of the patterns drawn on a step."""
    try:
        flat = _flat_root(step.ViewObject)
        index = _existing(flat) if flat is not None else -1
        if index < 0:
            return []
        holder = flat.getChild(index)
        found = [holder.getChild(i) for i in range(holder.getNumChildren())]
        return [node for node in found if _type(node) == "Separator"]
    except Exception:
        return []


def _layers(group):
    return [
        group.getChild(i)
        for i in range(group.getNumChildren())
        if _type(group.getChild(i)) == "Separator"
    ]


def _layer_data(layer):
    """(points, uvs, transparencies, material) of one drawn layer."""
    points, coords, see, material = [], [], [], None
    for i in range(layer.getNumChildren()):
        node = layer.getChild(i)
        kind = _type(node)
        if kind == "TextureCoordinate2":
            coords = [tuple(p.getValue()) for p in node.point.getValues()]
        elif kind == "Coordinate3":
            points = [tuple(p.getValue()) for p in node.point.getValues()]
        elif kind == "Material":
            material = node
            see = [float(t) for t in node.transparency.getValues()]
    return points, coords, see, material


def drawn_points(step):
    """[(point, (u, v), layer number, how much shows there 0..1)] of every corner a pattern
    is drawn on, all patterns (tests: where two faces meet, every layer shows the same spot
    of the pattern as strongly on both, or not)."""
    out = []
    number = 0
    for group in _groups(step):
        for layer in _layers(group):
            points, coords, see, _material = _layer_data(layer)
            for index, (point, uv) in enumerate(zip(points, coords)):
                clear = see[index] if index < len(see) else (see[0] if see else 0.0)
                out.append((point, uv, number, 1.0 - clear))
            number += 1
    return out


def uvs(step):
    """Every texture coordinate (u, v) drawn on a step, all patterns and layers (tests)."""
    out = []
    for group in _groups(step):
        for layer in _layers(group):
            out += _layer_data(layer)[1]
    return out


def transparency(step):
    """How see-through the first pattern on a step is drawn where it shows fully (0..1), or
    None (tests)."""
    for group in _groups(step):
        for layer in _layers(group):
            see = _layer_data(layer)[2]
            if see:
                return min(see)
    return None
