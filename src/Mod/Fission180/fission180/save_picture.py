# SPDX-License-Identifier: LGPL-2.1-or-later
"""The picture a design has on Home, made by Fission itself where FreeCAD makes none.

On a PC FreeCAD draws the 3D view once more, off the screen, at every save and puts that picture into the design's file
(thumbnails/Thumbnail.png). In Quest mode, and on a phone, that is switched off: it would draw in a second OpenGL
context (quest_gl.at_init). FreeCAD then writes no picture at all, not even the one the file had: a design saved there
was a plain cube on Home, and one from the PC lost its picture (2026-12-31).

So design_save.save() asks here, and puts what it gets into the file while it packs it (no second writing):

    look = take(doc)      on the window's thread: copies of what the 3D view holds of the design as it is shown (points,
                          triangles, edges, colours, places). No shape is meshed for it and nothing is drawn by the
                          graphics card.
    png = look.png()      on the save's worker thread: the design from its Home side, drawn with numpy
                          (ai/render_core.py, which also makes the pictures of My Library and of the AI without a window),
                          on the background a PC's picture has. Nothing to draw, or something went wrong: the picture the
                          file had before.

Neon Lights does not show in it, as on a PC: its nodes stand beside FreeCAD's, whose colours are read. It never
stops a save: take() and png() never raise.
"""

import time

from . import log, warn

ENTRY = "thumbnails/Thumbnail.png"  # where FreeCAD keeps a design's picture in its file
SETTINGS = "User parameter:BaseApp/Preferences/Document"  # no-tr
TAKE_S = 1.0  # longer than that a save does not wait for the scene to be read: no new picture then (2 ms a body on a PC)
MOST_TRIANGLES = 3000000  # (more are not drawn: the picture before stays)
MOST_LINES = 400000  # pieces of edges: without them beyond that, the faces alone
SKETCH = (110, 170, 240)
EDGE = (24, 27, 32)
OURS = ("Fission180", "SciForge")  # what the names of nodes Fission put into the scene begin with
STATE = {"made": 0, "kept": 0, "costs": None}  # tests, diagnostics: costs = (ms to take, ms to draw, triangles)


def wanted():
    """True when a save has no picture of FreeCAD's because Quest mode or a phone switched it off (a person who switched it
    off on a PC gets none)."""
    from . import quest_gl

    return quest_gl.STATE["thumbnail_was"] is not None


def take(doc, before=""):
    """What png() needs of the design as it is on the screen now, or None when FreeCAD makes the picture itself. before:
    the file the design was saved in until now."""
    try:
        if not wanted():
            return None
    except Exception:
        return None
    look = Look(before)
    try:
        started = time.perf_counter()
        look.size = size()
        look.background = _background()
        look.axes = _axes(doc)
        _read(doc, look, started + TAKE_S)
        look.took = time.perf_counter() - started
    except Exception as exc:
        look.meshes, look.lines = [], []
        warn("the design's picture: %s" % exc)
    return look


def size():
    """How many pixels wide and high, as FreeCAD's own (Gui/Document.cpp)."""
    import FreeCAD as App

    return min(512, max(64, App.ParamGet(SETTINGS).GetInt("ThumbnailSize", 256)))


def _background():
    from . import theme

    text = theme.DARK["view"].lstrip("#")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def _axes(doc):
    from . import front
    from .ai import render_core

    return render_core.camera("iso", *front.eye(doc, "iso"))


class Look:
    """meshes: {"points", "triangles", "color", "transparency", "place"}; lines: {"points", "pairs", "color", "place"}
    (numpy arrays; place: a 4 x 4 matrix, points in its rows)."""

    def __init__(self, before=""):
        self.before = str(before or "")
        self.meshes, self.lines = [], []
        self.size, self.background, self.axes = 256, (42, 42, 42), None
        self.took = 0.0

    def png(self):
        """The picture's bytes, or None. Any thread."""
        try:
            data = self._draw()
            if data:
                STATE["made"] += 1
                return data
        except Exception as exc:
            warn("the design's picture could not be drawn: %s" % exc)
        return self._before()

    def _draw(self):
        from .ai import render_core

        triangles = sum(len(mesh["triangles"]) for mesh in self.meshes)
        if not triangles and not self.lines or triangles > MOST_TRIANGLES:
            return None
        started = time.perf_counter()
        lines = self.lines if sum(len(line["pairs"]) for line in self.lines) <= MOST_LINES else []
        png, _info = render_core.render(
            together(self.meshes), together(lines), self.size, self.size,
            background=self.background, triad=False, axes=self.axes,
        )  # fmt: skip
        costs = (1000.0 * self.took, 1000.0 * (time.perf_counter() - started), triangles)
        if STATE["costs"] is None or costs[0] + costs[1] > 2.0 * sum(STATE["costs"][:2]):
            log("the design's picture: %.0f ms to read the view, %.0f ms to draw, %d triangles" % costs)
        STATE["costs"] = costs
        return png

    def _before(self):
        from . import versions

        data = versions.thumbnail_bytes(self.before) if self.before else None
        if data:
            STATE["kept"] += 1
        return data


# -- numbers ------------------------------------------------------------------------------------------
def placed(item):
    """The mesh or lines with their points where they are in the design."""
    import numpy as np

    points = np.asarray(item["points"], dtype=float).reshape(-1, 3)
    place = item.get("place")
    if place is not None:
        place = np.asarray(place, dtype=float)
        points = points @ place[:3, :3] + place[3, :3]
    return dict(item, points=points)


def together(items):
    """The meshes (or lines) as few big ones, each where it is in the design: a design of 300 bodies is drawn in one go. Lines
    of one colour together; meshes that are see-through alike, with a colour for each triangle."""
    import numpy as np

    groups = {}
    for item in items:
        groups.setdefault(item.get("transparency", 0.0) if "triangles" in item else item["color"], []).append(placed(item))
    found = []
    for key, group in groups.items():
        what = "triangles" if "triangles" in group[0] else "pairs"
        first = np.cumsum([0] + [len(item["points"]) for item in group])
        one = {"points": np.concatenate([item["points"] for item in group]),
               what: np.concatenate([np.asarray(item[what]) + n for item, n in zip(group, first)])}  # fmt: skip
        if what == "pairs":
            one["color"] = key
        else:
            one["transparency"] = key
            one["color"] = np.concatenate(
                [np.broadcast_to(np.asarray(item["color"], dtype=float), (len(item[what]), 3)) for item in group])
        found.append(one)
    return found


def corners(index):
    """Coin's list of corner numbers, a -1 after each face, as triangles (n, 3). None: not triangles only."""
    import numpy as np

    index = np.asarray(index)
    if len(index) % 4:
        return None
    rows = index.reshape(-1, 4)
    return rows[:, :3] if (rows[:, 3] < 0).all() else None


def pairs(index):
    """Coin's list of point numbers of polylines, -1 between them, as the pieces (n, 2) they are made of."""
    import numpy as np

    index = np.asarray(index)
    if len(index) < 2:
        return np.zeros((0, 2), dtype=np.int64)
    both = (index[:-1] >= 0) & (index[1:] >= 0)
    return np.column_stack((index[:-1][both], index[1:][both]))


def colours(found, parts, triangles, points):
    """A colour (0..255) for all, or one for each triangle, of the material's colours `found` (n, 3; 0..1): one for each
    part (parts: how many triangles each has), each triangle, each point, or one for all."""
    import numpy as np

    found = 255.0 * np.clip(np.asarray(found, dtype=float).reshape(-1, 3), 0.0, 1.0)
    if len(found) == 0:
        return (168, 180, 196)
    if len(found) == 1 or (found == found[0]).all():
        return tuple(found[0])
    if parts is not None and len(found) == len(parts) and int(np.sum(parts)) == len(triangles):
        return np.repeat(found, np.asarray(parts), axis=0)
    if len(found) == len(triangles):
        return found
    if len(found) == points:
        return found[triangles[:, 0]]
    return tuple(found[0])


# -- the 3D view's scene ---------------------------------------------------------------------------------
def _read(doc, look, until):
    """What the design's 3D view shows of bodies, mesh bodies and sketches: the switches of what is hidden are off, so
    Coin's search does not find it. (Asking Coin for a node costs about 0.08 ms, on the headset more: as few as can be.)"""
    from pivy import coin

    from . import display_ui, mesh_fast

    views = display_ui.views(doc)
    if not views:
        return
    root = views[0].getSceneGraph()
    where = coin.SoGetMatrixAction(coin.SbViewportRegion(100, 100))
    faced = set()  # the points that have faces: their edges are a body's, others a sketch's
    for path in _paths(coin, root, name=mesh_fast.SWITCH):
        native = path.getTail().getChild(0)  # (FreeCAD's own points and triangles, whichever is drawn)
        points, material = _points_and_material(coin, path)
        _mesh(look, path, native.getChild(0), material, native.getChild(1), where, faced)
        _in_time(until)
    for kind in ("SoBrepFaceSet", "SoFCIndexedFaceSet"):  # (a profile's area, a tool's preview... are plain face sets)
        for path in _paths(coin, root, kind=kind):
            if kind == "SoFCIndexedFaceSet" and _under(path, mesh_fast.SWITCH):
                continue
            points, material = _points_and_material(coin, path)
            _mesh(look, path, points, material, path.getTail(), where, faced)
            _in_time(until)
    for path in _paths(coin, root, kind="SoBrepEdgeSet"):
        points, _material = _points_and_material(coin, path, material=False)
        found = pairs(_whole(path.getTail().coordIndex))
        if points is not None and len(found):
            look.lines.append({
                "points": mesh_fast._points(points).copy(), "pairs": found, "place": _place(where, path),
                "color": EDGE if _address(points) in faced else SKETCH,
            })  # fmt: skip
        _in_time(until)


def _in_time(until):
    if time.perf_counter() > until:
        raise TimeoutError("the design is too big to read its picture in %.1f s; the one before stays" % TAKE_S)  # no-tr


def _paths(coin, root, kind=None, name=None):
    """The paths to what is shown of a kind (its type's name) or of a name."""
    search = coin.SoSearchAction()
    if kind is not None:
        kind = coin.SoType.fromName(coin.SbName(kind))
        if kind.isBad():
            return []  # (FreeCAD's part with such nodes was not needed yet)
        search.setType(kind)
    if name is not None:
        search.setName(coin.SbName(name))
    search.setInterest(coin.SoSearchAction.ALL)
    search.apply(root)
    found = search.getPaths()
    return [found[i].copy() for i in range(found.getLength())]


def _address(node):
    return int(node.this)


def _under(path, name):
    return any(path.getNode(i).getName().getString() == name for i in range(path.getLength() - 1))


def _points_and_material(coin, path, material=True):
    """The points a face or edge set at the path's end is made of (the last before it) and FreeCAD's material for it (the
    first of the nearest group with one: it stands there, or in a switch, with the texture); None for what is not there."""
    points = found = None
    any_points = coin.SoSearchAction()
    any_points.setType(coin.SoCoordinate3.getClassTypeId())
    for i in range(path.getLength() - 2, -1, -1):
        group, end = path.getNode(i), path.getIndex(i + 1)
        if material and found is None:
            found = _material(coin, group, end)
        if points is None:
            any_points.apply(group)  # (one question, instead of one for each node of a group without)
            if any_points.getPath() is not None:
                back = (group.getChild(k) for k in range(end - 1, -1, -1))
                points = next((node for node in back if isinstance(node, coin.SoCoordinate3)), None)
        if points is not None and (found is not None or not material):
            break
    return points, found


def _material(coin, group, end):
    for k in range(end):
        node = group.getChild(k)
        if isinstance(node, coin.SoSwitch) and node.getNumChildren():
            node = node.getChild(0)
        if isinstance(node, coin.SoMaterial) and not node.getName().getString().startswith(OURS):
            return node
    return None


def _place(where, path):
    where.apply(path)
    return where.getMatrix().getValue()


def _whole(field):
    from . import mesh_fast

    return mesh_fast._array(field, field.getNum(), "<i4").copy()


def _mesh(look, path, points, material, faces, where, faced):
    from . import mesh_fast

    if points is None:
        return
    triangles = corners(_whole(faces.coordIndex))
    corner = mesh_fast._points(points)
    if triangles is None or not len(triangles) or triangles.min() < 0 or triangles.max() >= len(corner):
        return
    parts = None
    field = faces.getField("partIndex")
    if field is not None and field.getNum():
        parts = _whole(field)
    colour, through = (168, 180, 196), 0.0
    if material is not None:
        field = material.diffuseColor
        found = mesh_fast._array(field, 3 * field.getNum(), "<f4").reshape(-1, 3)
        colour = colours(found, parts, triangles, len(corner))
        field = material.transparency
        found = mesh_fast._array(field, field.getNum(), "<f4")
        through = float(found.min()) if len(found) else 0.0  # (one for each face: a window in a solid body stays closed)
    faced.add(_address(points))
    if through >= 0.99:
        return  # (not to be seen: its edges alone)
    look.meshes.append({
        "points": corner.copy(), "triangles": triangles, "color": colour, "transparency": round(through, 2),
        "place": _place(where, path),
    })  # fmt: skip
