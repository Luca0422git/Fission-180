# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR shows the design as the 3D view does (VR round 2, workstream W1 "Scene";
docs/superpowers/plans/2026-12-12-vr-round-2.md). Luca, 2026-12-12: "None of the in-workspace UI
models load: no arrows (Move, Extrude), no construction planes, the axis tool has no way to
revolve ... They exist, I just can't see them."

VR draws the 3D view's own scene graph (vr_room's world) with eye cameras of its own. Some of what
the desktop shows is not in that scene graph but in how FreeCAD's viewer draws it; this module
does that part for VR, around each picture (drawing(), which vr_view puts round
Fission180XR.render()) and each VR pointer event (picking(), which vr_pointer puts round each
event), and puts everything back afterwards without telling Coin (the desktop does not redraw for
it and draws exactly as before):

1. The on-top layer. FreeCAD draws So3DAnnotation nodes (Fission's drag arrows and angle discs,
   the Move tool, Create Sketch's plane squares: handle_look.top_root) in a pass of its own after
   the design (View3DInventorViewer::renderScene sets So3DAnnotation::render for it). Any other
   drawing, VR's eyes too, only queues them for a pass that never comes. While VR draws, that flag
   is set (found in FreeCAD's library: _OnTopFlag), so they are drawn where they are; the ON_TOP
   node handle_look.top_root puts in each of Fission's (it does nothing on the desktop) puts them
   in front of the design (vr_scene_core.ON_TOP_RANGE), as the desktop's own pass does.
2. Pixel-sized handles. FreeCAD's SoShapeScale works out one pixel in the camera's world (room
   metres in VR) and applies it in its own units (the design's millimetres): handles came out
   about 1000 times too small. (Multiplying its scaleFactor does not do: Coin works the size out
   by projecting an offset that many screen widths away, which is far from linear.) While VR
   draws, each one is switched to a plain scale of 1 and a scale of ours inside it (PIXELS) gives
   it vr_scene_core.mm_per_px at its centre: one handle pixel is DEG_PER_PX degrees in the
   headset. The same size is what VR's pointer events use: the SoShapeScales hold it then
   (picking(): FreeCAD's own picks, datum planes) and Fission's handle maths gets it through
   pointer.pixel_mm (handle_look.mm_per_px, handle_look.reach_px). So the laser grabs what is
   drawn. A joint's origins (origin_marker: one SoShapeScale each; FreeCAD's own SoSwitchMarker: four) are done another
   way, because a big assembly has hundreds of them (it cost 27 ms of every picture on a PC and
   20 ms of every look of the laser; the headset has 14 ms a picture): _Markers.
3. The depth test. FreeCAD's 3D view draws with OpenGL's GL_LESS; VR's eyes start with GL_LEQUAL.
   FreeCAD draws a preselected (or selected) face's colour first and the face over it at the very
   same depth: with LEQUAL the face covered its own highlight (Luca: "the face under the pointer
   does not highlight (its edges do)"). The world (the design) is drawn with GL_LESS: two
   SoDepthBuffer nodes at its start (DEPTH_TEST), in the room for the whole session.
4. See-through things. FreeCAD's 3D view sorts see-through shapes triangle by triangle
   (SORTED_OBJECT_SORTED_TRIANGLE_BLEND); VR's eyes sorted them object by object. A finished
   sketch's areas and Extrude's picked profile then covered the sketch's lines, which showed as a
   few dots (Luca: "Sketches don't show their lines", his picture). The world is drawn the
   desktop's way (an SoTransparencyType node at its start).
5. Dimension values. FreeCAD's dimension labels (Gui::SoDatumLabel: a sketch's dimensions, a
   sketch tool's value lines) size their text, the gap in their line and their arrows in pixels
   of the camera's focal point (SoDatumLabel::getScaleFactor: one eye pixel at the camera's focal
   distance, in the camera's world, taken as the design's mm). VR's eye cameras keep Coin's 5 m:
   a label pixel came out 0.005 mm, the text a speck, a dimension two lines and a bar (Luca,
   2026-12-13: "the measurement lines ... does not have a value attached to them. So they just
   appear like white rectangles next to my sketch"). While VR draws, an SoCallback at the start
   of the world (LABELS) gives the design the focal distance vr_scene_core.label_focal: a label
   pixel is a handle pixel (DEG_PER_PX degrees) at the labels' middle. A label also decides
   which way round to draw its text from its sketch's normal (the design's) and the camera's
   direction (the room's): VR gives each label its normal in the room while it draws, so the
   value never shows mirrored. A sketch's constraint icons are moved off their lines by a unit
   FreeCAD works out from the camera too (SoZoomTranslation: 0.02 of the view's height, at the
   world's origin): in VR they sat on their lines; while VR draws, each move is made at VR's
   unit (vr_scene_core.icon_unit_mm).

Never lets an exception out: one line in the report view, VR draws on without it.
"""

import contextlib
import math
import sys
import time

from . import handle_look_core, log, origin_marker, pointer, sketch_ready, warn
from . import vr_math as m
from . import vr_scene_core as core
from . import vr_scene_find

REFRESH_S = 3.0  # how often the scene is searched again anyway (a handle shown by a switch)
LAST_CHILD_EVERY = 5  # pictures: how often the scene's last child is looked at (a handle swapped)
READY_S = 0.001  # in a quiet picture, for what the first sketch needs (one icon at least: some take a few ms)
PROBE_M = 1.0  # the probe's distance in front of the head (metres)
PIXELS = "Fission180VrPixels"  # the name of the scale VR puts in a handle while it draws
DEPTH_TEST = "Fission180VrDepthTest"  # the nodes at the start of the world: GL_LESS, as FreeCAD
SEE_THROUGH = "Fission180VrSeeThrough"  # ... and see-through shapes sorted as FreeCAD's 3D view does
LABELS = "Fission180VrLabels"  # ... and dimension labels told VR's focal distance (an SoCallback)
MARKERS = "Fission180VrMarkers"  # the one scale all the joints' origins share while VR runs (_Markers)
LABEL_TYPE = "SoDatumLabel"  # FreeCAD's dimension label (Gui::SoDatumLabel)
SHIFT_TYPE = "SoZoomTranslation"  # where Sketcher draws a constraint icon
# what is looked for in the design's scene (Scene._look_through)
QUESTIONS = KITS, ON_TOP, LABELS_SHOWN, SHIFTS = "handle", "on-top node", "dimension label", "constraint icon"  # no-tr

_STATE = {"scene": None, "told": set()}


def _once(key, text):
    if key in _STATE["told"]:
        return
    _STATE["told"].add(key)
    warn("VR scene: %s" % text)


# -- FreeCAD's on-top pass flag ------------------------------------------------------------------
class _OnTopFlag:
    """So3DAnnotation::render, a static bool of FreeCAD's Gui library (exported: GuiExport), as a
    ctypes value. None where it cannot be found (another build's names): the on-top layer then
    stays out of VR, as before (one line in the report view)."""

    SYMBOLS = (
        "_ZN3Gui14So3DAnnotation6renderE",  # GCC / Clang (Linux, macOS)
        "?render@So3DAnnotation@Gui@@2_NA",  # MSVC (Windows)
    )

    def __init__(self):
        self.value = None
        self.where = ""
        try:
            self.value, self.where = self._find()
        except Exception as exc:
            self.value, self.where = None, str(exc)

    def _libraries(self):
        import ctypes

        if sys.platform.startswith("win"):
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.GetModuleHandleW.restype = ctypes.c_void_p
            kernel.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
            for name in ("FreeCADGui.dll", "FreeCADGuiD.dll"):
                handle = kernel.GetModuleHandleW(name)
                if handle:
                    yield name, ctypes.CDLL(name, handle=handle)
            return
        yield "the program", ctypes.CDLL(None)  # (its libraries' exported names too)  # no-tr
        for name in ("libFreeCADGui.so", "libFreeCADGui.dylib"):
            try:
                yield name, ctypes.CDLL(name)
            except OSError:
                continue

    def _find(self):
        import ctypes

        for where, library in self._libraries():
            for symbol in self.SYMBOLS:
                try:
                    return ctypes.c_bool.in_dll(library, symbol), where
                except (ValueError, AttributeError, OSError):
                    continue
        return None, "So3DAnnotation::render is not in FreeCAD's library"  # no-tr

    @contextlib.contextmanager
    def on(self):
        """FreeCAD's on-top pass flag set while the block runs (as it was afterwards)."""
        flag = self.value
        if flag is None:
            yield
            return
        before = bool(flag.value)
        flag.value = True
        try:
            yield
        finally:
            flag.value = before


_FLAG = {"flag": None}


def _on_top_flag():
    if _FLAG["flag"] is None:
        _FLAG["flag"] = _OnTopFlag()
        if _FLAG["flag"].value is None:
            _once("flag", "drag arrows and plane squares cannot be drawn in VR in this build (%s)" % _FLAG["flag"].where)  # no-tr
    return _FLAG["flag"]


# -- the handles: FreeCAD's SoShapeScale -----------------------------------------------------------
def _private_parts(kit, coin):
    """An SoShapeScale's private parts (Coin's getPart refuses them): its top separator and the
    SoScale in it, before the shape (SoAxisCrossKit.cpp's catalog)."""
    children = kit.getChildren()
    top = children[0] if children is not None and children.getLength() else None
    if top is None or not top.isOfType(coin.SoSeparator.getClassTypeId()):
        raise ValueError("an SoShapeScale without its separator")  # no-tr
    for i in range(top.getNumChildren()):
        child = top.getChild(i)
        if child.isOfType(coin.SoScale.getClassTypeId()):
            return top, child
    raise ValueError("an SoShapeScale without its scale")  # no-tr


class _Kit:
    """An SoShapeScale of the design's scene, and what VR puts in it while it draws: a group of
    an SoCallback (so no separator above caches the handle: its size changes on every picture
    without Coin being told) and the scale it is drawn at (PIXELS)."""

    def __init__(self, kit, path, coin):
        self.kit = kit
        self.top, self.inner = _private_parts(kit, coin)
        self.path = path.copy()  # from the scene's root: where its centre is
        # (Coin shortens it when a node on it is taken out: counted with the kits' insides)
        self.full = coin.cast(self.path, "SoFullPath")
        self.length = self.full.getLength()
        self.group = coin.SoGroup()
        self.group.setName(PIXELS)
        self.group.addChild(coin.SoCallback())
        self.scale = coin.SoScale()
        self.group.addChild(self.scale)
        self.drawn = None  # the scale VR drew it with (the design's mm per unit of its shape)
        for node in (self.kit, self.top, self.inner, self.path, self.group):
            node.ref()  # (pivy does not hold what a search found: kept alive while it is used)
        # the fields used on every picture, looked up once (pivy's kit.field looks it up by name
        # each time: most of this module's time per picture)
        self.size = kit.getField("scaleFactor")
        self.active = kit.getField("active")
        self.inner_scale = self.inner.getField("scaleFactor")
        self.caching = self.top.getField("renderCaching")
        self.our_scale = self.scale.getField("scaleFactor")
        self.whole = False  # whether it is all of a joint's origin (origin_marker's), not a quarter (FreeCAD's)
        self.marker = self._marker(coin)
        # the separators on its path and its own top, with their pickCulling fields (picking()
        # switches their culling off for each laser event), found once: valid while the path keeps
        # its length (it holds those nodes; Coin shortens it when one is taken out or replaced)
        try:
            self.culling = self._separators(coin, self.length)
        except Exception:
            self.culling = None  # (picking() looks them up itself, as before)

    def _marker(self, coin):
        """What it is a part of, for _Markers: (the key of the node above it, its size), when that
        is an SoAnnotation of an object of the design (origin_marker's or FreeCAD's SoSwitchMarker: a
        joint's origin); None for anything else (a handle, a datum plane)."""
        above = self.full.getNode(self.length - 2) if self.length > 2 else None
        if above is None or not above.isOfType(coin.SoAnnotation.getClassTypeId()):
            return None
        self.whole = above.getName().getString() == origin_marker.NAME
        names = (self.full.getNode(i).getTypeId().getName().getString() for i in range(self.length - 2))
        return (_key(above), float(self.size.getValue())) if "SoFCSelectionRoot" in names else None

    def _separators(self, coin, length):
        out = []
        for node in [self.full.getNode(i) for i in range(length)] + [self.top]:
            if node is not None and node.isOfType(coin.SoSeparator.getClassTypeId()):
                out.append((_key(node), node, node.getField("pickCulling")))
        return out

    def separators(self, coin):
        """(key, separator, its pickCulling field) on its path, then its top: as found when it
        was made, or looked up again (as then) when the path changed since."""
        if self.culling is not None and self.full.getLength() == self.length:
            return self.culling
        return self._separators(coin, self.full.getLength())

    def centre(self, coin, action):
        """Where its centre is (the design's mm), as the scene has it now (action: an
        SoGetMatrixAction)."""
        action.apply(self.path)
        return tuple(action.getMatrix().multVecMatrix(coin.SbVec3f(0.0, 0.0, 0.0)).getValue())

    def release(self):
        for node in (self.group, self.path, self.inner, self.top, self.kit):
            try:
                node.unref()
            except Exception:
                pass


class _Markers:
    """The joints' origins: many SoShapeScales, each at a size that changes with every picture.
    Unlike a handle they are left as they are: each works its own size out as it is drawn, in
    FreeCAD's compiled code, one EYE pixel in the room's metres (all it knows). What is missing is
    the same for all of them, handle pixels per eye pixel times the design's millimetres in a metre
    of the room, and it is one scale (MARKERS) that they all share: one number set for each
    picture, whatever their number. Between pictures it is 1: the desktop draws them as ever.

    While VR runs they do not tell Coin of what changes inside them (their size, on every picture:
    the desktop would draw again for it), and the real mouse finds them on the desktop's view only
    right after that has drawn. For a look of the laser (picking) only the origins it passes
    near are given the size VR draws them at, the others are a speck."""

    SPECK = 1e-3
    PLACES_S = 0.5  # seconds
    MARGIN = 1.5  # an origin counts as near up to this many times its own size from the laser

    def __init__(self, coin, matrix):
        self.coin = coin
        self.matrix = matrix  # an SoGetMatrixAction
        self.node = coin.SoGroup()
        self.node.setName(MARKERS)
        self.node.addChild(coin.SoCallback())  # (no separator above caches them: as in _Kit)
        scale = coin.SoScale()
        self.node.addChild(scale)
        self.node.ref()
        for node in (self.node, scale):
            node.enableNotify(False)
        self.scale = scale.getField("scaleFactor")
        self.groups = {}  # _Kit.marker -> ([_Kit], how far the shapes reach from the centre, in their units)
        self.caching = {}  # the key of a kit's node -> its own renderCaching, put back when it is given back
        self._places = None  # (the scene's node id, when, places()'s answer)

    def __len__(self):
        return len(self.groups)

    def take(self, groups):
        """These ({_Kit.marker: [_Kit]}) from now on; those not among them are given back."""
        for key in [k for k, (kits, _reach) in self.groups.items() if groups.get(k) != kits]:  # (the very same ones)
            self._give_back(self.groups.pop(key)[0])
        for key, kits in groups.items():
            if key not in self.groups:
                for kit in kits:
                    self._put_in(kit)
                self.groups[key] = (kits, max(self._reach(kit) for kit in kits))
        self._places = None

    def _put_in(self, kit):
        kit.kit.enableNotify(False)
        self.caching.setdefault(_key(kit.kit), kit.caching.getValue())
        kit.caching.setValue(self.coin.SoSeparator.OFF)
        if kit.top.findChild(self.node) < 0:
            kit.top.insertChild(self.node, kit.top.findChild(kit.inner) + 1)

    def _give_back(self, kits):
        for kit in kits:
            try:
                index = kit.top.findChild(self.node)
                if index >= 0:
                    kit.top.removeChild(index)
                kit.caching.setValue(self.caching.pop(_key(kit.kit), self.coin.SoSeparator.AUTO))
            finally:
                kit.kit.enableNotify(True)
                kit.kit.touch()  # (the desktop draws it, at its own size)

    def _reach(self, kit):
        if kit.whole:
            return origin_marker.REACH  # (the corner of its box is further out than anything in it)
        action = self.coin.SoGetBoundingBoxAction(self.coin.SbViewportRegion(100, 100))
        action.apply(kit.kit.getPart("shape", False))
        box = action.getBoundingBox()
        if box.isEmpty():
            return 1.0
        return max(self.coin.SbVec3f(corner).length() for corner in (
            [x, y, z] for x in (box.getMin()[0], box.getMax()[0]) for y in (box.getMin()[1], box.getMax()[1])
            for z in (box.getMin()[2], box.getMax()[2])))

    def drawing(self, factor):
        """factor: the design's mm of one handle pixel over the room's metres of one eye pixel
        there (the same at any distance); None: the desktop's."""
        value = 1.0 if factor is None else factor
        self.scale.setValue(value, value, value)

    def places(self, scene_id, now):
        """[(_Kit.marker, where that origin is)], one for each place and turn: the joints of parts
        that share an origin draw theirs on the same spot, and the laser needs one of them. Worked
        out again when Coin says that something in the scene changed (its node id; a face that
        lights up is a change too, so at most every PLACES_S)."""
        if self._places is None or (self._places[0] != scene_id and not 0.0 <= now - self._places[1] < self.PLACES_S):
            found, taken = [], set()
            for key, (kits, _reach) in self.groups.items():
                if kits[0].full.getLength() != kits[0].length:
                    continue  # (deleted meanwhile: the next search finds that out)
                self.matrix.apply(kits[0].path)
                rows = self.matrix.getMatrix().getValue()
                place = (key[1], tuple(round(float(value), 4) for row in rows for value in row))
                if place not in taken:
                    taken.add(place)
                    found.append((key, tuple(float(c) for c in rows[3][:3])))
            self._places = (scene_id, now, found)
        return self._places[2]

    def near(self, ray, pixel_mm, places):
        """[(kit, the scale VR draws it with)] of the origins (places()) the laser passes near; ray:
        (origin, direction, how far round it a pick reaches) in the design's mm, None: all."""
        out = []
        for key, centre in places:
            kits, reach = self.groups[key]
            drawn = pixel_mm(centre) * key[1]
            if ray is not None:
                away = m.sub(centre, ray[0])
                along = max(m.dot(away, ray[1]), 0.0)
                off = m.length(m.sub(away, m.mul(ray[1], along)))
                if off > drawn * reach * self.MARGIN + ray[2]:
                    continue
            out += [(kit, drawn) for kit in kits]
        return out

    def release(self):
        for kits, _reach in self.groups.values():
            try:
                self._give_back(kits)
            except Exception as exc:
                _once("markers", "putting a joint's origin back: %s" % exc)  # no-tr
        self.groups, self._places = {}, None


def _unref(paths):
    for path in paths:
        try:
            path.unref()
        except Exception:
            pass


def _key(node):
    try:
        return int(node.this)
    except Exception:
        return id(node)


def _vec(field):
    return tuple(float(c) for c in field.getValue().getValue())


class _Band:
    """An ON_TOP node of handle_look.top_root and its fields (looked up once)."""

    NAMES = ("test", "write", "function", "range")

    def __init__(self, node):
        self.node = node
        node.ref()
        # (getField: pivy's node.write is SoNode.write, not the field)
        self.fields = [node.getField(name) for name in self.NAMES]

    def release(self):
        try:
            self.node.unref()
        except Exception:
            pass


class _Placed:
    """A node of a sketch drawn in the design's scene, the path it was found by (Coin shortens it
    when FreeCAD builds the sketch's nodes again: moved()) and where it is (`at`, the design's
    mm: VR sizes the sketch's pixels for there)."""

    def __init__(self, node, path, coin):
        self.node = node
        self.path = path.copy()
        self.full = coin.cast(self.path, "SoFullPath")
        self.length = self.full.getLength()
        for one in (self.node, self.path):
            one.ref()
        self.at = None
        self.fields = ()  # what VR writes while it draws
        self.values = ()  # ... and what FreeCAD had in them (Scene._sketch_before)

    def read(self):
        self.values = tuple(map(_vec, self.fields))

    def moved(self):
        return self.full.getLength() != self.length

    def release(self):
        for one in (self.path, self.node):
            try:
                one.unref()
            except Exception:
                pass


class _Label(_Placed):
    """A dimension label (Gui::SoDatumLabel), at its points' middle. While VR draws, its normal
    is the room's (the text not mirrored)."""

    def __init__(self, node, path, coin, action):
        super().__init__(node, path, coin)
        self.norm = node.getField("norm")
        self.fields = (self.norm,)
        try:
            points = node.getField("pnts").getValues()
            if points:
                action.apply(self.path)
                matrix = action.getMatrix()
                self.at = core.middle(tuple(matrix.multVecMatrix(p).getValue()) for p in points)
        except Exception as exc:
            _once("label at", "where a dimension is: %s" % exc)  # no-tr


class _Shift(_Placed):
    """Where a sketch's constraint icon is drawn (Sketcher's SoZoomTranslation): at abPos, moved
    by translation's x and y times a unit FreeCAD works out from the camera
    (SoZoomTranslation::calculateScaleFactor: 0.02 of the view's height in pixels, from the view
    volume at the world's origin; in VR the room's metres taken as mm, so the icons sat on their
    lines). While VR draws, the move is put in abPos at VR's unit (vr_scene_core.icon_unit_mm)
    and translation keeps only its z. `at`: where the icon was when found (None for one that
    does nothing: an icon's unused second place)."""

    def __init__(self, node, path, coin, action):
        super().__init__(node, path, coin)
        self.ab = node.getField("abPos")
        self.rel = node.getField("translation")
        self.fields = (self.ab, self.rel)
        try:
            ab, rel = _vec(self.ab), _vec(self.rel)
            if self.length > 1 and (any(ab) or rel[0] or rel[1]):
                parent = self.path.copy(0, self.length - 1)  # (its separator: abPos is in its space)
                parent.ref()
                try:
                    action.apply(parent)
                    self.at = tuple(action.getMatrix().multVecMatrix(coin.SbVec3f(*ab)).getValue())
                finally:
                    parent.unref()
        except Exception as exc:
            _once("icon at", "where a constraint icon is: %s" % exc)  # no-tr


def _focal(data, action):
    """The LABELS node's callback (Coin calls it for each action through the world): the
    focal distance data[0] (None: the eye camera's own) for the dimension labels in the world.
    data = [focal, pivy's coin, SoFocalDistanceElement's stack index]. Never raises."""
    try:
        focal = data[0]
        if focal is None:
            return
        state = action.getState()
        if state is not None and state.isElementEnabled(data[2]):
            data[1].SoFocalDistanceElement.set(state, None, float(focal))
    except Exception as exc:
        _once("focal", "dimension values cannot be sized for VR: %s" % exc)  # no-tr


def _in_edit():
    """(document, object) of what is open for editing (a sketch), or None."""
    try:
        import FreeCADGui as Gui

        doc = Gui.ActiveDocument
        edit = doc.getInEdit() if doc is not None else None
        obj = getattr(edit, "Object", None)
        return (obj.Document.Name, obj.Name) if obj is not None else None
    except Exception:
        return None


class Scene:
    """What this module changes in one VR session: found in the 3D view's scene (kits, on-top
    nodes), put right for each picture and each pointer event."""

    def __init__(self, ctx):
        from pivy import coin

        self.coin = coin
        self.ctx = ctx
        self.kits = []
        self.bands = []
        self.labels = []
        self.shifts = []
        self._middle = None  # (labels, shifts, the middle of each: _middles)
        self._whole = None  # the scene's number (Coin's node id) when all paths were looked at last ...
        self._read_at = None  # ... and when the labels' and icons' values were read
        self.found = None  # (scene key, its number of children), its last child, when, in edit
        self._found_id = None  # the scene's node id then (Coin gives it a new one when anything in it changes)
        self._pictures = 0
        self.head = None  # (position, forward) of the head for the last picture
        self.world = None  # the world (vr_math.World copy) of the last picture
        eye = (getattr(ctx, "info", None) or {}).get("eye") or (None,)
        self.tan_per_px = core.default_tan_per_px(eye[0])
        self.measured = False
        self.probe = None
        self.probe_at = None
        self._probe_set = None  # where the probe was put last
        self._matrix = coin.SoGetMatrixAction(coin.SbViewportRegion(100, 100))
        self.markers = _Markers(coin, self._matrix)
        self.finder = None  # vr_scene_find.Finder: what was found where (made when the scene is first searched)
        self._kit_type = coin.SoType.fromName("SoShapeScale")
        self._label_type = coin.SoType.fromName(LABEL_TYPE)
        self._shift_type = coin.SoType.fromName(SHIFT_TYPE)  # (bad until the Sketcher is loaded)
        # the LABELS node, in the world (after world_nodes) while the scene shows dimension
        # labels (an SoCallback: no separator above it caches), and its data: the focal
        # distance while VR draws (None otherwise)
        self.focal = [None, coin, coin.SoFocalDistanceElement.getClassStackIndex()]
        self.labels_node = coin.SoCallback()
        self.labels_node.setName(LABELS)
        self.labels_node.setCallback(_focal, self.focal)
        self.labels_node.ref()
        self.world_nodes = []  # what this module put at the start of the world
        self._add_probe()
        self._add_world_nodes()

    # -- set up ------------------------------------------------------------------------------
    def _add_probe(self):
        """An SoShapeScale of one pixel PROBE_M in front of the head in the room: after a
        picture it holds the width of one eye pixel there (the report view says how big an eye
        pixel is; the tests compare a handle's size in the eye's picture with it)."""
        coin = self.coin
        if self._kit_type.isBad():
            return
        sep = coin.SoSeparator()
        self.probe_at = coin.SoTranslation()
        sep.addChild(self.probe_at)
        kit = self._kit_type.createInstance()
        kit.setPart("shape", coin.SoSeparator())
        kit.scaleFactor.setValue(1.0)
        sep.addChild(kit)
        scale = _private_parts(kit, coin)[1]
        self.ctx.room.root.addChild(sep)
        self.probe = (sep, scale.getField("scaleFactor"), self.probe_at.getField("translation"))

    def _world_nodes(self):
        """The nodes at the start of the world (the design), in order: the depth test FreeCAD's
        3D view draws with (GL_LESS; two nodes: Coin sends the depth function to OpenGL only
        when it changes, and it takes GL_LESS, its default, to be in use already), and the way
        it sorts see-through shapes (View3DInventorViewer: SORTED_OBJECT_SORTED_TRIANGLE_BLEND)."""
        coin = self.coin
        nodes = []
        for function in (coin.SoDepthBuffer.LEQUAL, coin.SoDepthBuffer.LESS):
            node = coin.SoDepthBuffer()
            node.setName(DEPTH_TEST)
            node.getField("function").setValue(function)
            nodes.append(node)
        sorting = coin.SoTransparencyType()
        sorting.setName(SEE_THROUGH)
        sorting.value.setValue(coin.SoTransparencyType.SORTED_OBJECT_SORTED_TRIANGLE_BLEND)
        nodes.append(sorting)
        return nodes

    def _add_world_nodes(self):
        world = self.ctx.room.world_node
        self.world_nodes = self._world_nodes()
        for node in reversed(self.world_nodes):
            world.insertChild(node, 0)

    def alive(self):
        room = getattr(self.ctx, "room", None)
        return room is not None and room.scene is not None and self.ctx.view is not None

    def shows(self, view):
        """True when `view` is the 3D view VR shows."""
        shown = self.ctx.view if self.alive() else None
        if shown is None or view is None:
            return False
        if view is shown:
            return True
        try:
            return bool(view == shown)
        except Exception:
            return False

    # -- finding the nodes ---------------------------------------------------------------------
    def _search(self, node, kind=None, name=None, everywhere=False, find=None):
        """Full paths (from `node`) to what is looked for: copies the caller owns (ref'd: they
        outlive the search; _unref them)."""
        coin = self.coin
        action = coin.SoSearchAction()
        if find is not None:
            action.setNode(find)
        elif kind is not None:
            action.setType(kind)
        else:
            action.setName(coin.SbName(name))
        action.setInterest(coin.SoSearchAction.FIRST if find is not None else coin.SoSearchAction.ALL)
        action.setSearchingAll(everywhere)
        was = coin.SoBaseKit.isSearchingChildren()
        coin.SoBaseKit.setSearchingChildren(True)  # (handles are parts of Coin's draggers)
        try:
            action.apply(node)
        finally:
            coin.SoBaseKit.setSearchingChildren(was)
        if find is not None:
            found = [action.getPath()] if action.getPath() is not None else []
        else:
            paths = action.getPaths()
            found = [paths[i] for i in range(paths.getLength())]
        copies = []
        for path in found:  # (the search's own paths go with it)
            copy = path.copy()
            copy.ref()
            copies.append(coin.cast(copy, "SoFullPath"))
        return copies

    def _look_through(self, node):
        """All of a branch of the scene, for vr_scene_find.Finder: {question: [(way down from `node`, what was found)]}."""
        coin, found, used = self.coin, {question: [] for question in QUESTIONS}, []

        def note(question, path, inside=None):
            way = tuple(path.getIndex(i) for i in range(1, path.getLength()))
            if inside is not None:  # (a dragger's path, then the part's inside it)
                way += tuple(inside.getIndex(i) for i in range(1, inside.getLength()))
            found[question].append((way, (inside or path).getTail()))

        def search(node, **what):
            paths = self._search(node, **what)
            used.extend(paths)
            return paths

        if node.getChildren() is None:  # a single node: a search of it finds itself or nothing
            if node.getName().getString() == handle_look_core.ON_TOP_NAME:
                found[ON_TOP].append(((), node))
            for question, kind in ((LABELS_SHOWN, self._label_type), (SHIFTS, self._shift_type)):
                if not kind.isBad() and node.isOfType(kind):
                    found[question].append(((), node))
            return found
        try:
            if not self._kit_type.isBad():
                for path in search(node, kind=self._kit_type):
                    note(KITS, path)
                for dragger in search(node, kind=coin.SoDragger.getClassTypeId()):
                    for inside in search(dragger.getTail(), kind=self._kit_type, everywhere=True):
                        note(KITS, dragger, inside)
            for path in search(node, name=handle_look_core.ON_TOP_NAME, everywhere=True):
                note(ON_TOP, path)
            for question, kind in ((LABELS_SHOWN, self._label_type), (SHIFTS, self._shift_type)):
                for path in search(node, kind=kind) if not kind.isBad() else ():  # (those shown)
                    note(question, path)
        finally:
            _unref(used)
        return found

    def _path_to(self, scene, way):
        """The path from the scene down `way`; the caller owns it (_unref)."""
        path = self.coin.SoPath(scene)
        path.ref()
        full = self.coin.cast(path, "SoFullPath")
        for number in way:
            full.append(number)
        return full

    def _find(self, scene):
        """The kits drawn (a dragger's parts all: a grab swaps them), Fission's on-top nodes and
        the sketch's dimension labels and constraint icons shown. Those found last time are kept
        as they were (their fields looked up once)."""
        coin = self.coin
        many = [kit for kits, _reach in self.markers.groups.values() for kit in kits]
        kept = dict((_key(kit.kit), kit) for kit in self.kits + many)
        kept_bands = dict((_key(band.node), band) for band in self.bands)
        kept_placed = dict((_key(one.node), one) for one in self.labels + self.shifts)
        used = []
        if self._shift_type.isBad():  # (the Sketcher loads when a sketch is first opened)
            self._shift_type = coin.SoType.fromName(SHIFT_TYPE)
            if not self._shift_type.isBad():
                self.finder = None  # (what is known of the scene does not say where these are)
        if self.finder is None:
            self.finder = vr_scene_find.Finder(self._look_through, _key, QUESTIONS, everywhere=(ON_TOP,))

        def those(question, known, make):
            """One for each node found: the one of last time, or a new one."""
            out, seen = [], set()
            for way, node in found[question]:
                key = _key(node)
                if key in seen:
                    continue
                seen.add(key)
                one = known.pop(key, None)
                if one is not None and question != ON_TOP and one.full.getLength() != one.length:
                    known[key], one = one, None  # (Coin cut its path: it was taken out and put back. Let go below)
                if one is None:
                    path = self._path_to(scene, way)
                    used.append(path)
                    try:
                        one = make(node, path)
                    except Exception as exc:
                        _once(question, "a %s VR cannot size: %s" % (question, exc))  # no-tr
                        continue
                out.append(one)
            return out

        try:
            found = self.finder.find(scene)
            kits = those(KITS, kept, lambda node, path: _Kit(node, path, coin))
            bands = those(ON_TOP, kept_bands, lambda node, path: _Band(node))
            labels = those(LABELS_SHOWN, kept_placed, lambda node, path: _Label(node, path, coin, self._matrix))
            shifts = those(SHIFTS, kept_placed, lambda node, path: _Shift(node, path, coin, self._matrix))
            groups = {}
            for kit in kits:
                if kit.marker is not None:
                    groups.setdefault(kit.marker, []).append(kit)
            groups = {marker: parts for marker, parts in groups.items() if len(parts) > 1 or parts[0].whole}
            self.markers.take(groups)  # (gives back those not found again, before they are let go below)
            kits = [kit for kit in kits if kit.marker not in groups]
        finally:
            _unref(used)
        self.kits, self.bands = list(kept.values()), list(kept_bands.values())
        self.labels, self.shifts = list(kept_placed.values()), []
        self._drop()  # (the ones not found again)
        self.kits, self.bands, self.labels, self.shifts = kits, bands, labels, shifts

    def _drop(self):
        """Let go of the nodes found last time (a handle closed meanwhile is freed now)."""
        kits, bands, placed = self.kits, self.bands, self.labels + self.shifts
        self.kits, self.bands, self.labels, self.shifts = [], [], [], []
        self._middle = self._read_at = None
        for kit in kits:
            kit.release()
        for band in bands:
            band.release()
        for one in placed:
            one.release()

    def _let_go(self):
        """Every node found, the joints' origins too, as the desktop has them."""
        many = [kit for kits, _reach in self.markers.groups.values() for kit in kits]
        self.markers.release()
        for kit in many:
            kit.release()
        self._drop()

    def _refresh(self, now):
        scene = self.ctx.room.scene if self.alive() else None
        if scene is None:
            self._let_go()
            self.found = None
            if getattr(self.ctx, "room", None) is not None:
                self._place_labels_node(False)
            return
        count = scene.getNumChildren()
        key = (_key(scene), count, handle_look_core.shown_count())  # (a handle switched on: at once)
        self._pictures += 1
        last = self.found[1] if self.found is not None else None
        edit = self.found[3] if self.found is not None else None
        if self._pictures % LAST_CHILD_EVERY == 0 or self.found is None:
            last = _key(scene.getChild(count - 1)) if count else None
            edit = _in_edit()  # (a sketch opened or closed: its dimensions come or go)
        # a handle is added at the end of the scene (the count or the last child changes), one
        # taken out shortens the paths through it (a dragger's rebuilt part too; a sketch's
        # dimensions, which FreeCAD builds again after each change)
        number = scene.getNodeId()  # (nothing in the scene changes without a new one)
        if (self.found is not None and self.found[0] == key and self.found[1] == last
                and self.found[3] == edit
                and (now - self.found[2] < REFRESH_S or number == self._found_id)
                and (number == self._whole
                     or (all(kit.full.getLength() == kit.length for kit in self.kits)
                         and not any(one.moved() for one in self.labels + self.shifts)))):
            if number == self._found_id:
                self._beforehand(scene)
            self._whole = number
            return
        self._find(scene)
        self.found = (key, last, now, edit)
        self._found_id = self._whole = scene.getNodeId()
        self._place_labels_node(bool(self.labels))

    def _beforehand(self, scene):
        """A quiet picture (nothing in the scene changed): a little of what would hold a later picture is done now, one
        thing after the other: the design is looked into, then what the first sketch of a session needs is made ready."""
        try:
            if self.finder.know_more(scene):
                return
        except Exception as exc:  # (then it is looked into when it changes, as before)
            self.finder.ahead = False
            _once("know more", "looking into the design beforehand: %s" % exc)  # no-tr
        sketch_ready.get_ready(READY_S)

    def _place_labels_node(self, wanted):
        """The LABELS node in the world (after this module's nodes at its start) only while the
        scene shows dimension labels."""
        world = self.ctx.room.world_node
        if self.labels_node is None or world is None:
            return
        index = world.findChild(self.labels_node)
        if wanted and index < 0:
            world.insertChild(self.labels_node, len(self.world_nodes))
        elif not wanted and index >= 0:
            world.removeChild(index)

    # -- a picture ---------------------------------------------------------------------------------
    @contextlib.contextmanager
    def drawing(self):
        """Around Fission180XR.render(): the scene as VR should draw it, put back afterwards."""
        undo = []
        flag = _on_top_flag()
        try:
            self._before(undo)
        except Exception as exc:
            _once("before", "getting the design ready to draw: %s" % exc)  # no-tr
        try:
            with flag.on():
                yield
        finally:
            try:
                self._after(undo)
            except Exception as exc:
                _once("after", "putting the design back after drawing: %s" % exc)  # no-tr

    def _before(self, undo):
        self._refresh(time.monotonic())
        ctx = self.ctx
        frame = getattr(ctx, "frame", None)
        head = getattr(frame, "head", None)
        if head is not None:
            forward = m.forward(head[1])
            self.head = (tuple(head[0]), forward)
            if self.probe is not None:
                at = m.add(head[0], m.mul(forward, PROBE_M))
                if at != self._probe_set:  # (the same place is not set again: Coin would tell the room)
                    self.probe[2].setValue(*at)
                    self._probe_set = at
        self.world = ctx.world.copy()
        coin = self.coin
        view = ctx.view
        if len(self.markers):
            self.markers.drawing(core.mm_per_px(1.0, self.world.scale) / self.tan_per_px)
        for kit in self.kits:
            per_px = self.pixel_mm(view, kit.centre(coin, self._matrix))
            if per_px is None:
                continue
            size = per_px * float(kit.size.getValue())
            notes = (kit.kit.enableNotify(False), kit.inner.enableNotify(False), kit.top.enableNotify(False))
            entry = (kit, notes, _vec(kit.inner_scale), kit.caching.getValue(), kit.active.getValue())
            undo.append(entry)
            kit.our_scale.setValue(size, size, size)
            kit.top.insertChild(kit.group, kit.top.findChild(kit.inner) + 1)
            kit.active.setValue(False)  # (its own scale: 1, ours gives the size)
            kit.caching.setValue(coin.SoSeparator.OFF)
            kit.drawn = size
        lo, hi = core.ON_TOP_RANGE
        values = (True, True, coin.SoDepthBuffer.LESS)
        for band in self.bands:
            note = band.node.enableNotify(False)
            undo.append((band, note))
            for field, value in zip(band.fields, values):
                field.setValue(value)
            band.fields[3].setValue(lo, hi)
            for field in band.fields:
                field.setIgnored(False)
        self._sketch_before(undo)

    def _sketch_before(self, undo):
        """A sketch's pixel-sized things as VR draws them: the dimension labels (sized for the
        middle of their points by the focal distance the LABELS node gives them; each with its
        normal in the room, the right way round) and the constraint icons' offsets from their
        lines (sized for the icons' middle)."""
        if not self.labels and not self.shifts:
            return
        # (what they are is read when something in the scene changed. Coin gives the scene no new number for what VR
        # writes and puts back with the notices off. Hundreds of constraints were read in each picture)
        if self._read_at != self._whole:
            for one in self.labels + self.shifts:
                one.read()
            self._read_at = self._whole
        world, head = self.world, self.head
        if head is not None:
            at, icons = self._middles()
            if at is not None:
                depth = core.depth_ahead(world.to_room(at), head[0], head[1])
                self.focal[0] = core.label_focal(depth, world.scale, self.tan_per_px)
            if icons is not None and self.shifts:
                depth = core.depth_ahead(world.to_room(icons), head[0], head[1])
                unit = core.icon_unit_mm(depth, world.scale)
                for shift in self.shifts:
                    ab, rel = shift.values
                    if rel[0] == 0.0 and rel[1] == 0.0:
                        continue  # (no move: an icon's unused second place)
                    note = shift.node.enableNotify(False)
                    undo.append((shift, note, ab, rel))
                    shift.ab.setValue(ab[0] + rel[0] * unit, ab[1] + rel[1] * unit, ab[2])
                    shift.rel.setValue(0.0, 0.0, rel[2])
        turned = {}
        for label in self.labels:
            (norm,) = label.values
            if norm not in turned:
                turned[norm] = world.dir_to_room(norm)
            note = label.node.enableNotify(False)
            undo.append((label, note, norm))
            label.norm.setValue(*turned[norm])

    def _middles(self):
        """(the middle of the labels, that of the icons), the design's mm."""
        placed = self.labels, self.shifts
        if self._middle is None or self._middle[0] is not placed[0] or self._middle[1] is not placed[1]:
            at, icons = (core.middle(one.at for one in some if one.at is not None) for some in placed)
            self._middle = placed + (at, icons or at)
        return self._middle[2:]

    def _after(self, undo):
        self.focal[0] = None  # (the eye camera's own again: the LABELS node does nothing)
        self.markers.drawing(None)
        problem = None
        for entry in reversed(undo):
            try:
                if isinstance(entry[0], _Label):
                    label, note, norm = entry
                    try:
                        label.norm.setValue(*norm)
                    finally:
                        label.node.enableNotify(note)
                    continue
                if isinstance(entry[0], _Shift):
                    shift, note, ab, rel = entry
                    try:
                        shift.ab.setValue(*ab)
                        shift.rel.setValue(*rel)
                    finally:
                        shift.node.enableNotify(note)
                    continue
                if isinstance(entry[0], _Band):
                    from . import handle_look

                    band, note = entry
                    try:
                        handle_look.band_off(band.fields)
                    finally:
                        band.node.enableNotify(note)
                    continue
                kit, notes, scale, caching, active = entry
                try:
                    index = kit.top.findChild(kit.group)
                    if index >= 0:
                        kit.top.removeChild(index)
                    kit.active.setValue(active)
                    kit.inner_scale.setValue(*scale)
                    kit.caching.setValue(caching)
                finally:  # (told again whatever happened above: Coin must hear of its changes)
                    kit.kit.enableNotify(notes[0])
                    kit.inner.enableNotify(notes[1])
                    kit.top.enableNotify(notes[2])
            except Exception as exc:  # (the others are put back all the same)
                problem = exc
        if problem is not None:
            _once("restore", "putting a handle or a sketch's dimension or icon back after drawing: %s" % problem)  # no-tr
        if self.probe is not None and self.head is not None:
            value = self.probe[1].getValue()[0]
            tan = core.measured_tan_per_px(value, PROBE_M)
            if tan is not None:
                if not self.measured:
                    log("VR: one eye pixel is %.3f degrees; a handle pixel is drawn %.2f degrees"
                        % (math.degrees(math.atan(tan)), core.DEG_PER_PX))
                self.measured = True
                self.tan_per_px = tan

    # -- a pointer event -------------------------------------------------------------------------
    def _cull_not(self, kit, seen, culled):
        """The separators above `kit` do not cull this pick (picking); culled: what to put back."""
        for key, node, field in kit.separators(self.coin):
            if key in seen:
                continue
            seen.add(key)
            note = node.enableNotify(False)
            culled.append((node, note, field, field.getValue()))
            field.setValue(self.coin.SoSeparator.OFF)

    @contextlib.contextmanager
    def picking(self, view, ray=None):
        """Around a VR pointer event in `view`: the SoShapeScales hold what VR drew (FreeCAD picks
        them at that size), put back afterwards. ray: the laser ((origin, direction, how far round
        it a pick reaches), the design's mm): only the joints' origins near it count. The
        separators above each of them do not cull the pick by their bounding boxes meanwhile: those
        were cached at the desktop's size and Coin is not told of the change, so a pick on the part
        of a handle VR draws bigger than the desktop would be skipped."""
        coin = self.coin
        undo = []
        culled = []
        try:
            if self.shows(view):
                seen = set()
                for kit in self.kits:
                    if kit.drawn is None:
                        continue
                    note = kit.inner.enableNotify(False)
                    undo.append((kit, note, _vec(kit.inner_scale)))
                    kit.inner_scale.setValue(kit.drawn, kit.drawn, kit.drawn)
                    self._cull_not(kit, seen, culled)
                if len(self.markers) and self.head is not None:
                    speck = self.markers.SPECK
                    self.markers.drawing(speck)
                    places = self.markers.places(self.ctx.room.scene.getNodeId(), time.monotonic())
                    for kit, drawn in self.markers.near(ray, self._pixel_mm_of(), places):
                        note = kit.inner.enableNotify(False)
                        undo.append((kit, note, _vec(kit.inner_scale)))
                        kit.inner_scale.setValue(drawn / speck, drawn / speck, drawn / speck)
                        self._cull_not(kit, seen, culled)
        except Exception as exc:
            _once("picking", "a VR pointer event at the drawn handles' size: %s" % exc)  # no-tr
        try:
            yield
        finally:
            for node, note, field, value in reversed(culled):
                try:
                    field.setValue(value)
                except Exception as exc:
                    _once("culled", "after a VR pointer event: %s" % exc)  # no-tr
                finally:
                    node.enableNotify(note)
            self.markers.drawing(None)
            for kit, note, scale in reversed(undo):
                try:
                    kit.inner_scale.setValue(*scale)
                except Exception as exc:
                    _once("picked", "after a VR pointer event: %s" % exc)  # no-tr
                finally:
                    kit.inner.enableNotify(note)

    def _pixel_mm_of(self):
        """pixel_mm for many points of the view VR shows: a function of the point alone."""
        scale = self.world.scale
        eye, ahead = self.world.to_design(self.head[0]), self.world.dir_to_design(self.head[1])
        per_mm = 1.0 / self.world.mm_per_m()
        return lambda point: core.mm_per_px(m.dot(m.sub(point, eye), ahead) * per_mm, scale)

    def pixel_mm(self, view, point):
        """The design's mm one handle pixel covers at `point` (mm) as VR draws it, or None (not
        the view VR shows, nothing drawn yet)."""
        if self.head is None or self.world is None or not self.shows(view):
            return None
        room = self.world.to_room(tuple(float(c) for c in point))
        depth = core.depth_ahead(room, self.head[0], self.head[1])
        return core.mm_per_px(depth, self.world.scale)

    def flat_side(self, view, point, pixels, lo_m, hi_m):
        """vr_scene_core.flat_side at `point` (mm), or None as pixel_mm."""
        if self.head is None or self.world is None or not self.shows(view):
            return None
        room = self.world.to_room(tuple(float(c) for c in point))
        depth = core.depth_ahead(room, self.head[0], self.head[1])
        return core.flat_side(depth, self.world.scale, pixels, lo_m, hi_m)

    def axes(self, view, point):
        """vr_scene_core.seen_axes at `point` (mm) as directions of the design, or None as pixel_mm."""
        if self.head is None or self.world is None or not self.shows(view):
            return None
        room = self.world.to_room(tuple(float(c) for c in point))
        return tuple(self.world.dir_to_design(axis) for axis in core.seen_axes(room, self.head[0]))

    def close(self):
        try:
            if self.probe is not None:
                root = self.ctx.room.root
                if root.findChild(self.probe[0]) >= 0:
                    root.removeChild(self.probe[0])
            world = self.ctx.room.world_node
            for node in self.world_nodes + [self.labels_node]:
                if node is not None and world.findChild(node) >= 0:
                    world.removeChild(node)
            self.world_nodes = []
        except Exception:
            pass
        self.focal[0] = None
        self._let_go()
        self.probe = None
        node, self.labels_node = self.labels_node, None
        try:
            if node is not None:
                node.unref()
        except Exception:
            pass


# -- what vr_view and vr_pointer call ----------------------------------------------------------------
def _scene_for(ctx):
    scene = _STATE["scene"]
    if scene is not None and scene.ctx is ctx:
        return scene
    if scene is not None:
        scene.close()
        _STATE["scene"] = None
        pointer.set_pixel_size(None)
        pointer.set_flat_side(None)
        pointer.set_axes(None)
    if ctx is None:
        return None
    try:
        scene = Scene(ctx)
    except Exception as exc:
        _once("start", "VR draws the design without its on-top layer and pixel sizes: %s" % exc)  # no-tr
        return None
    _STATE["scene"] = scene
    pointer.set_pixel_size(pixel_mm)
    pointer.set_flat_side(flat_side)
    pointer.set_axes(axes)
    return scene


def close():
    """vr_view, when VR stops: the scene forgets the stopped VR (its room, its textures) and the
    desktop's handles go back to the desktop alone (VR's pixel size no longer asked)."""
    scene, _STATE["scene"] = _STATE["scene"], None
    try:
        if scene is not None:
            scene.close()
    except Exception as exc:
        _once("close", "closing VR's scene: %s" % exc)  # no-tr
    finally:
        pointer.set_pixel_size(None)
        pointer.set_flat_side(None)
        pointer.set_axes(None)


def drawing(ctx):
    """vr_view, around Fission180XR.render() of the session `ctx`."""
    try:
        scene = _scene_for(ctx)
    except Exception as exc:
        _once("drawing", str(exc))
        scene = None
    return scene.drawing() if scene is not None else contextlib.nullcontext()


def picking(view, ray=None):
    """vr_pointer, around each event it sends to `view`; ray: its laser (Scene.picking)."""
    scene = _STATE["scene"]
    return scene.picking(view, ray) if scene is not None else contextlib.nullcontext()


def pixel_mm(view, point):
    """The design's mm one handle pixel covers at `point` of `view` as VR draws it, or None."""
    scene = _STATE["scene"]
    if scene is None:
        return None
    try:
        return scene.pixel_mm(view, point)
    except Exception as exc:
        _once("pixel", "a handle's size in VR: %s" % exc)  # no-tr
        return None


def flat_side(view, point, pixels, lo_m, hi_m):
    """The design's mm of something flat at `point` of `view` as VR sizes it, or None."""
    scene = _STATE["scene"]
    return scene.flat_side(view, point, pixels, lo_m, hi_m) if scene is not None else None


def axes(view, point):
    """(right, up) of the design at `point` of `view` as the headset sees them, or None."""
    scene = _STATE["scene"]
    return scene.axes(view, point) if scene is not None else None
