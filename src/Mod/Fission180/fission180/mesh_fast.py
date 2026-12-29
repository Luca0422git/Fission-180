# SPDX-License-Identifier: LGPL-2.1-or-later
"""Big mesh bodies drawn fast (known issue "a mesh of millions of triangles is slow").

FreeCAD draws a mesh body as one Coin face set. Every frame it hands the graphics driver every
corner of every triangle one by one, and every mouse move over the body tries the pointer's line
on every triangle: at 4 million triangles a second a frame and more for each mouse move.

A body of FROM triangles or more gets a second set of nodes beside FreeCAD's own, in a switch:

    switch  0  FreeCAD's coordinates and face set, as they were
            1  one buffer of corners and flat normals (it goes to the graphics card once), and
               the triangles in small pieces that share it, neighbours together: a piece off the
               screen is skipped, and a pick only tries the pieces its line goes through

Both draw the same triangles with the same flat normals, so the picture stays the same. The
colour, the selection's tint, the display mode and the transparency still come from FreeCAD's
nodes above the switch; only a body with a colour for each face (face groups) gets a third
buffer of colours, which stands beside FreeCAD's material (_colour_places).

FreeCAD keeps writing to its own nodes when the mesh changes: sensors hear that, the switch goes
back to 0 at once, and the pieces are made anew before the next frame. What this module does not
understand (smooth shading, an unknown colouring) stays FreeCAD's to draw. No FreeCAD file is
changed. Never lets an exception out.
"""

import ctypes

from . import log, memory_back, mesh_fast_core as core, warn

FROM = 20000  # triangles: smaller bodies are left alone
LEAF = None  # triangles in a piece (None: by the body's size)
KEEP_HIDDEN = 8000000  # triangles kept ready of hidden bodies, together (the steps before)
SWITCH = "Fission180FastMesh"
COLOURS = "Fission180FastMeshColours"
MESH_TYPES = ("Mesh::Feature", "Mesh::FeaturePython")
COUNTS = {"built": 0, "coloured": 0, "native": 0, "dropped": 0}  # (tests, diagnostics)
_STATE = {
    "on": False,
    "observer": None,
    "drawings": {},  # (document, object) -> _Drawing
    "pending": set(),
    "armed": False,
    "turn": 0,
}


# -- Coin's numbers as numpy arrays ---------------------------------------------------------------
def _address(pointer):
    return int(getattr(pointer, "this", pointer))


def _array(field, count, kind):
    """The memory of a Coin field as a numpy array of `count` numbers, no copy. It is only good
    while the field keeps its size. Reading this way changes nothing: startEditing() only hands
    out the address, and only finishEditing() tells the scene."""
    import numpy as np

    kind = np.dtype(kind)
    if not count:
        return np.zeros(0, dtype=kind)
    memory = (ctypes.c_char * (count * kind.itemsize)).from_address(_address(field.startEditing()))
    return np.frombuffer(memory, dtype=kind)


def _points(node):
    return _array(node.point, 3 * node.point.getNum(), "<f4").reshape(-1, 3)


def _faces(node):
    """(m, 4) corner numbers of FreeCAD's face set, the fourth always -1; None when it is not
    made of triangles only."""
    count = node.coordIndex.getNum()
    if count % 4:
        return None
    index = _array(node.coordIndex, count, "<i4").reshape(-1, 4)
    return index if (index[:, 3] == -1).all() else None


def _trusted(points, faces, coords, shape):
    """The arrays really are Coin's numbers: a few of them read the slow, sure way."""
    for i in {0, len(points) // 2, len(points) - 1}:
        if tuple(coords.point[i].getValue()) != tuple(float(x) for x in points[i]):
            return False
    for i in {0, len(faces) // 2, len(faces) - 1}:
        if any(int(shape.coordIndex[4 * i + k]) != int(faces[i, k]) for k in range(4)):
            return False
    return 0 <= int(faces[:, :3].min()) and int(faces[:, :3].max()) < len(points)


def _pieces_node(points, faces, order):
    """A separator that draws the triangles, in `order`: the buffers, then the pieces."""
    from pivy import coin

    size = len(faces)
    corners, normals = coin.SoCoordinate3(), coin.SoNormal()
    # one triangle more, never drawn, in front of the others: a selected body takes one colour
    # for all, the buffer's first, which has to be FreeCAD's first (_Drawing._colour)
    corners.point.setNum(3 * size + 3)
    normals.vector.setNum(3 * size + 3)
    places = _array(corners.point, 9 * size + 9, "<f4").reshape(-1, 3, 3)
    ways = _array(normals.vector, 9 * size + 9, "<f4").reshape(-1, 3, 3)
    core.fill_corners(points, faces, order, places[1:], ways[1:])
    places[0], ways[0] = places[1], ways[1]
    corners.point.finishEditing()
    normals.vector.finishEditing()
    top = coin.SoSeparator()
    # a see-through body: its pieces are sorted by distance, not all its triangles each frame
    blend = coin.SoTransparencyType()
    blend.value = coin.SoTransparencyType.SORTED_OBJECT_BLEND
    bind = coin.SoNormalBinding()
    bind.value = coin.SoNormalBinding.PER_VERTEX
    for node in (blend, corners, normals, bind):
        top.addChild(node)
    for together in core.pieces(size, LEAF):
        group = coin.SoSeparator()
        for first, count in together:
            piece = coin.SoFaceSet()
            piece.startIndex = 3 * first + 3
            sides = piece.numVertices  # (each look-up of a node's field costs pivy 0.1 ms)
            sides.setNum(count)
            _array(sides, count, "<i4")[:] = 3
            sides.finishEditing()
            box = coin.SoSeparator()
            box.addChild(piece)
            group.addChild(box)
        top.addChild(group)
    # Coin leaves a piece out of a pick only when it knows the piece's box, and it learns the boxes as
    # the desktop's view sets its clipping planes, at each picture. In a headset that view never draws:
    # every move of the laser tried all the triangles (a lattice of 1.1 million: 3.4 pictures a second).
    coin.SoGetBoundingBoxAction(coin.SbViewportRegion(100, 100)).apply(top)
    return top


# -- one body -------------------------------------------------------------------------------------
class _Drawing:
    """The fast nodes of one mesh body, beside FreeCAD's."""

    def __init__(self, obj):
        self.key = (obj.Document.Name, obj.Name)
        self.sensors = []
        self.held = []
        self.switch = self.fast = self.order = self.later = None
        self.places = []  # the switches holding the colour buffer, and its nodes
        self.groups = []  # the display modes' groups those switches stand in
        self.packed = None
        self.stale = True
        self.seen_colours = None
        self.count = 0
        self.used = 0

    # FreeCAD's nodes ........................................................................
    def attach(self, vobj):
        """Finds FreeCAD's nodes and stands the switch in their place. False when the display
        is not built the way this module knows."""
        from pivy import coin

        self.root = _address(vobj.RootNode)
        search = coin.SoSearchAction()
        search.setType(coin.SoIndexedFaceSet.getClassTypeId())
        search.setInterest(coin.SoSearchAction.FIRST)
        search.setSearchingAll(True)
        search.apply(vobj.RootNode)
        path = search.getPath()
        if path is None or path.getLength() < 2:
            return False
        parent, shape = path.getNodeFromTail(1), path.getTail()
        at = parent.findChild(shape)
        coords = parent.getChild(at - 1) if at > 0 else None
        if coords is None or not coords.isOfType(coin.SoCoordinate3.getClassTypeId()):
            return False
        looks = self._look_nodes(coin, vobj)
        if looks is None:
            return False
        self.parent, self.coords, self.shape = parent, coords, shape
        self.hints, self.material, self.binding, groups = looks
        native = coin.SoGroup()
        native.addChild(coords)
        native.addChild(shape)
        self.switch = coin.SoSwitch()
        self.switch.setName(coin.SbName(SWITCH))
        self.switch.addChild(native)
        self.switch.whichChild = 0
        self._hold(
            parent, coords, shape, self.hints, self.material, self.binding, self.switch, *groups
        )
        parent.removeChild(at)
        parent.replaceChild(at - 1, self.switch)
        self.groups = groups
        self.later = coin.SoOneShotSensor(_later, self.key)
        for field in (coords.point, shape.coordIndex):
            sensor = coin.SoFieldSensor(_shape_changed, self.key)
            sensor.setPriority(0)  # at once: nothing may pick or draw the old triangles
            sensor.attach(field)
            self.sensors.append(sensor)
        for node in (self.material, self.binding, self.hints):
            sensor = coin.SoNodeSensor(_look_changed, self.key)
            sensor.setPriority(0)
            sensor.attach(node)
            self.sensors.append(sensor)
        return True

    @staticmethod
    def _look_nodes(coin, vobj):
        """(shape hints, material, material binding, the display modes' groups that use them)
        of ViewProviderMesh: the faces' material always stands right before its binding."""
        modes = vobj.SwitchNode
        hints = material = binding = None
        groups = []
        for i in range(modes.getNumChildren()):
            group = modes.getChild(i)
            if not group.isOfType(coin.SoGroup.getClassTypeId()):
                continue
            nodes = [group.getChild(k) for k in range(group.getNumChildren())]
            for k in range(1, len(nodes)):
                if not (
                    nodes[k].isOfType(coin.SoMaterialBinding.getClassTypeId())
                    and nodes[k - 1].isOfType(coin.SoMaterial.getClassTypeId())
                ):
                    continue
                if binding is None:
                    binding, material = nodes[k], nodes[k - 1]
                    for node in nodes[:k]:
                        if node.isOfType(coin.SoShapeHints.getClassTypeId()):
                            hints = node
                if _address(nodes[k]) == _address(binding):
                    groups.append(group)
                break
        return (hints, material, binding, groups) if hints is not None else None

    def _hold(self, *nodes):
        for node in nodes:
            node.ref()
            self.held.append(node)

    def close(self):
        """FreeCAD's nodes back as they were; nothing of this module is left."""
        for sensor in self.sensors:
            sensor.detach()
        self.sensors = []
        if self.later is not None and self.later.isScheduled():
            self.later.unschedule()
        self.later = None
        if self.switch is not None:
            at = self.parent.findChild(self.switch)
            if at >= 0:
                self.parent.replaceChild(at, self.coords)
                self.parent.insertChild(self.shape, at + 1)
        self._drop_colours()
        for node in self.held:
            node.unref()
        self.held = []
        self.switch = self.fast = self.order = None
        self.parent = self.coords = self.shape = None
        self.hints = self.material = self.binding = None
        self.groups = []

    # what it draws ..........................................................................
    def native(self):
        """FreeCAD's own face set is drawn and picked."""
        if self.switch is not None and self.switch.whichChild.getValue() != 0:
            self.switch.whichChild = 0
        self._show_colours(False)

    def drop(self):
        """Forgets the fast nodes (a hidden body, a body that got small)."""
        self.native()
        if self.fast is not None:
            self.switch.removeChild(1)
            COUNTS["dropped"] += 1
        self.fast = self.order = None
        self._drop_colours()
        self.stale, self.count = True, 0

    def schedule(self):
        if self.later is not None and not self.later.isScheduled():
            self.later.schedule()

    def update(self, obj):
        """Makes what is missing, then draws the fast nodes; before the next frame."""
        size = self.shape.coordIndex.getNum() // 4
        if size < FROM:
            self.drop()
            return
        self.used = _STATE["turn"] = _STATE["turn"] + 1
        if self.stale and not _shown(obj):
            self.native()
            return  # (made when it is shown)
        if self.hints.creaseAngle.getValue() > 0:  # smooth shading: FreeCAD's to draw
            self.native()
            return
        if self.stale and not self._build(size):
            self.drop()
            COUNTS["native"] += 1
            return
        if not self._colour():
            self.native()
            COUNTS["native"] += 1
            return
        if self.switch.whichChild.getValue() != 1:
            self.switch.whichChild = 1
        _trim()

    def _build(self, size):
        """The buffers and the pieces. False when FreeCAD's nodes are not what is expected."""
        points, index = _points(self.coords), _faces(self.shape)
        if index is None or not _trusted(points, index, self.coords, self.shape):
            return False
        faces = index[:, :3]
        order = core.near_order(points, faces)
        if self.fast is not None:
            self.switch.removeChild(1)
            self.fast = None
        top = _pieces_node(points, faces, order)
        self.switch.addChild(top)
        self.fast, self.order, self.count = top, order, size
        self.stale, self.seen_colours = False, None
        COUNTS["built"] += 1
        memory_back.soon()
        return True

    # a colour for each face .................................................................
    def one_colour(self):
        from pivy import coin

        kinds = coin.SoMaterialBinding
        return self.binding.value.getValue() in (kinds.OVERALL, kinds.DEFAULT)

    def _colour(self):
        """The colour buffer for a body whose faces (or points) have their own colours. False
        when the colouring is not understood."""
        from pivy import coin

        kinds = coin.SoMaterialBinding
        bound = self.binding.value.getValue()
        colours = self.material.diffuseColor.getNum()
        if self.one_colour():
            self._show_colours(False)
            return True
        if bound in (kinds.PER_FACE, kinds.PER_FACE_INDEXED) and colours == self.count:
            by_corner = False
        elif bound in (kinds.PER_VERTEX, kinds.PER_VERTEX_INDEXED) and (
            colours == self.coords.point.getNum()
        ):
            by_corner = True
        else:
            return False
        if self.material.transparency.getNum() > 1:
            return False
        clear = self.material.transparency[0] if self.material.transparency.getNum() else 0.0
        rgb = _array(self.material.diffuseColor, 3 * colours, "<f4")
        packed = core.packed_colours(rgb, clear)
        same = self.seen_colours is not None and (
            len(packed) == len(self.seen_colours) and (packed == self.seen_colours).all()
        )
        if not same:
            if self.packed is None:
                self._place_colours(coin)
            field = self.packed.orderedRGBA
            field.setNum(3 * self.count + 3)
            out = _array(field, 3 * self.count + 3, "<u4")
            out[:3] = packed[0]
            core.fill_colours(packed, _faces(self.shape)[:, :3], self.order, out[3:], by_corner)
            field.finishEditing()
            self.seen_colours = packed
            COUNTS["coloured"] += 1
        self._show_colours(True)
        return True

    def coloured(self):
        return any(place.whichChild.getValue() != -1 for place in self.places)

    def _show_colours(self, on):
        for place in self.places:
            if place.whichChild.getValue() != (-3 if on else -1):
                place.whichChild = -3 if on else -1

    def _place_colours(self, coin):
        """The colour buffer goes right behind FreeCAD's material and binding, in each display
        mode that uses them: not beside the triangles, where the wire frame's lines would take
        the faces' colours too."""
        self.packed = coin.SoPackedColor()
        bind = coin.SoMaterialBinding()
        bind.value = coin.SoMaterialBinding.PER_VERTEX
        for group in self.groups:
            place = coin.SoSwitch()
            place.setName(coin.SbName(COLOURS))
            place.addChild(self.packed)
            place.addChild(bind)
            place.whichChild = -1
            place.ref()
            group.insertChild(place, group.findChild(self.binding) + 1)
            self.places.append(place)

    def _drop_colours(self):
        for place, group in zip(self.places, self.groups):
            at = group.findChild(place)
            if at >= 0:
                group.removeChild(at)
            place.unref()
        self.places, self.packed, self.seen_colours = [], None, None


def _shown(obj):
    """Whether the body can be on the screen: shown itself, or through a copy of it."""
    try:
        if obj.ViewObject.Visibility:
            return True
        return any(other.TypeId.startswith("App::Link") for other in obj.InList)
    except Exception:
        return True


def _trim():
    """The buffers of bodies hidden longest ago go when together they are too many (a design
    keeps the mesh of every step, all but the last one hidden)."""
    import FreeCAD as App

    waiting, total = [], 0
    for (doc, name), drawing in _STATE["drawings"].items():
        if drawing.fast is None:
            continue
        obj = App.getDocument(doc).getObject(name) if doc in App.listDocuments() else None
        if obj is not None and not _shown(obj):
            waiting.append(drawing)
            total += drawing.count
    for drawing in sorted(waiting, key=lambda d: d.used):
        if total <= KEEP_HIDDEN:
            break
        total -= drawing.count
        drawing.drop()


# -- hearing changes ------------------------------------------------------------------------------
def _shape_changed(key, _sensor):
    """FreeCAD writes a new mesh: its own nodes until the pieces are made again."""
    try:
        drawing = _STATE["drawings"].get(key)
        if drawing is not None:
            drawing.stale = True
            drawing.native()
            drawing.schedule()
    except Exception as exc:
        warn("fast meshes: %s" % exc)


def _look_changed(key, _sensor):
    try:
        drawing = _STATE["drawings"].get(key)
        if drawing is not None:
            if not drawing.one_colour() or drawing.coloured():
                drawing.native()  # (a picture taken before the sensors ran had wrong colours)
            drawing.schedule()
    except Exception as exc:
        warn("fast meshes: %s" % exc)


def _later(key, _sensor):
    drawing = _STATE["drawings"].get(key)
    if drawing is None or not _STATE["on"]:
        return
    try:
        import FreeCAD as App

        obj = App.getDocument(key[0]).getObject(key[1])
        if obj is not None:
            drawing.update(obj)
    except Exception as exc:  # (no memory for the buffers, ...): FreeCAD draws it as before
        try:
            drawing.drop()
        except Exception:
            pass
        warn("fast meshes: %s is drawn the slow way: %s" % (key[1], exc))


def _forget(key):
    drawing = _STATE["drawings"].pop(key, None)
    if drawing is not None:
        try:
            drawing.close()
        except Exception as exc:
            warn("fast meshes: %s" % exc)


def consider(obj, now=False):
    """A big mesh body gets its fast nodes before the next frame (`now`: at once); anything
    else is left alone."""
    try:
        if not _STATE["on"] or obj.TypeId not in MESH_TYPES:
            return
        key = (obj.Document.Name, obj.Name)
        drawing = _STATE["drawings"].get(key)
        if drawing is None and obj.Mesh.CountFacets < FROM:
            return
        vobj = obj.ViewObject
        if vobj is None or getattr(vobj, "RootNode", None) is None:
            return
        if drawing is not None:
            if drawing.root == _address(vobj.RootNode):
                if now and drawing.stale:
                    _later(key, None)
                else:
                    drawing.schedule()
                return
            _forget(key)
        drawing = _Drawing(obj)
        _STATE["drawings"][key] = drawing
        if not drawing.attach(vobj):
            _forget(key)
            return
        _later(key, None)  # at once: FreeCAD's nodes are not drawn even for one frame
    except Exception as exc:
        warn("fast meshes: %s" % exc)


def watch(doc):
    try:
        for obj in list(doc.Objects):
            consider(obj)
    except Exception as exc:
        warn("fast meshes: %s" % exc)


def _soon(doc):
    try:
        _STATE["pending"].add(doc.Name)
        if not _STATE["armed"]:
            from .compat import QtCore

            _STATE["armed"] = True
            QtCore.QTimer.singleShot(0, _run)
    except Exception:
        pass


def _run():
    _STATE["armed"] = False
    names, _STATE["pending"] = _STATE["pending"], set()
    try:
        import FreeCAD as App

        for name in names:
            if name in App.listDocuments():
                watch(App.getDocument(name))
    except Exception as exc:
        warn("fast meshes: %s" % exc)


class _Watch:
    def slotCreatedObject(self, obj):
        try:
            if obj.TypeId in MESH_TYPES:
                _soon(obj.Document)
        except Exception:
            pass

    slotChangedObjectProperties = ("Mesh", "Visibility")

    def slotChangedObject(self, obj, prop):
        try:
            if prop not in ("Mesh", "Visibility") or obj.TypeId not in MESH_TYPES:
                return
            if getattr(obj.Document, "Restoring", False):
                # a design being read: FreeCAD opens the eyes last, and may draw the view
                # right after, before Coin's sensors run (9 s for 4 million triangles)
                if prop == "Visibility" and obj.Visibility:
                    consider(obj, now=True)
                return
            if prop == "Mesh" or (obj.Document.Name, obj.Name) in _STATE["drawings"]:
                consider(obj)
        except Exception:
            pass

    def slotDeletedObject(self, obj):
        try:
            _forget((obj.Document.Name, obj.Name))
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            for key in [k for k in _STATE["drawings"] if k[0] == doc.Name]:
                _forget(key)
        except Exception:
            pass

    def slotUndoDocument(self, doc):
        _soon(doc)

    def slotRedoDocument(self, doc):
        _soon(doc)


# -- for the others -------------------------------------------------------------------------------
def drawing_of(obj):
    """The _Drawing of a body that is drawn fast now, or None."""
    try:
        drawing = _STATE["drawings"].get((obj.Document.Name, obj.Name))
        if drawing is not None and drawing.fast is not None and not drawing.stale:
            return drawing
    except Exception:
        pass
    return None


def arrays(obj):
    """(points, triangles) of a mesh body as numpy arrays of their own, in the body's own
    place: from the display when it holds them (no time at all), else from FreeCAD's file form
    of the mesh, four times faster than Mesh.Topology. None when neither can be read."""
    import numpy as np

    try:
        key = (obj.Document.Name, obj.Name)
        drawing = _STATE["drawings"].get(key)
        if drawing is not None and drawing.shape is not None:
            points, index = _points(drawing.coords), _faces(drawing.shape)
            if index is not None and len(index) == obj.Mesh.CountFacets:
                return np.array(points), np.array(index[:, :3])
    except Exception as exc:
        log("fast meshes: %s" % exc)
    return stored_arrays(obj)


def order_of(obj):
    """The order the body's triangles are drawn in (neighbours together: mesh_fast_core.near_order),
    or None when it is not drawn by this module as it is now."""
    drawing = _STATE["drawings"].get((obj.Document.Name, obj.Name))
    if drawing is None or drawing.stale or drawing.count != obj.Mesh.CountFacets:
        return None
    return drawing.order


def stored_arrays(obj):
    """The same from the mesh as FreeCAD writes it to a file: a header of 272 bytes, the points
    (3 numbers), the triangles (3 points and 3 neighbours)."""
    import io
    import zipfile

    import numpy as np

    try:
        count, size = obj.Mesh.CountPoints, obj.Mesh.CountFacets
        with zipfile.ZipFile(io.BytesIO(obj.dumpPropertyContent("Mesh", Compression=0))) as pack:
            data = pack.read("MeshKernel.bms")
        if len(data) != 272 + 12 * count + 24 * size + 24:
            return None
        points = np.frombuffer(data, "<f4", 3 * count, 272).reshape(-1, 3)
        faces = np.frombuffer(data, "<u4", 6 * size, 272 + 12 * count).reshape(-1, 6)[:, :3]
        if size and int(faces.max()) >= count:
            return None
        return points, faces.astype(np.int32)
    except Exception as exc:
        log("fast meshes: %s" % exc)
        return None


def node_of(obj):
    """A node that draws a big mesh body's triangles in its own place, for a ghost of it: the
    one it is drawn with (its buffers are on the graphics card already), else a new one. None:
    a small body, or one that cannot be read."""
    if not _STATE["on"] or obj.Mesh.CountFacets < FROM:
        return None
    drawing = drawing_of(obj)
    if drawing is not None:
        return drawing.fast
    numbers = arrays(obj)
    if numbers is None:
        return None
    return _pieces_node(*numbers, core.near_order(*numbers))


def marks_node(points, faces):
    """A node that draws many triangles (neighbours together), for a mark over a body; None:
    few, or this way of drawing is off."""
    if not _STATE["on"] or len(faces) < FROM:
        return None
    import numpy as np

    return _pieces_node(points, faces, np.arange(len(faces)))


def _usable():
    """Coin may keep buffers on the graphics card, unless FreeCAD's own "Use OpenGL VBO"
    preference is on (it then turns Coin's off, Application.cpp)."""
    import FreeCAD as App

    view = App.ParamGet("User parameter:BaseApp/Preferences/View")
    return not view.GetBool("UseVBO", False)


def enable():
    """Fission 180's interface is on: big mesh bodies are drawn the fast way."""
    try:
        import FreeCAD as App

        import numpy  # noqa: F401  (without it: FreeCAD's drawing)

        if not _usable():
            log("fast meshes: off (the preference Use OpenGL VBO is on)")
            return
        _STATE["on"] = True
        if _STATE["observer"] is None:
            from . import doc_opened

            _STATE["observer"] = _Watch()
            App.addDocumentObserver(_STATE["observer"])
            doc_opened.on_opened(watch)
        for doc in App.listDocuments().values():
            watch(doc)
    except Exception as exc:
        warn("fast meshes: %s" % exc)


def disable():
    """FreeCAD draws every mesh again (its own tools read which face of its set was clicked)."""
    _STATE["on"] = False
    for key in list(_STATE["drawings"]):
        _forget(key)
