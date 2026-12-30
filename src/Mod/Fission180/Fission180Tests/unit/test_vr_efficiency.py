# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's frame kept lean (the Quest-native plan's efficiency findings, docs/fission180/quest-native/
efficiency/): the same scene as before, for less work.

- the room, the drawn controllers and the skybox look each Coin field up once, when its node is
  made (pivy's node.field looks it up by name on every use: about 30 us each), and the room does
  not set a field again to the value it already holds (S16-02, E3-10);
- a laser event holds the notifications of FreeCAD's light, which turns with the camera, while
  the camera is swapped (S16-07, E3-06);
- the separators on a drag handle's path are found once per handle, not on every laser event
  (E3-07);
- a printed button's lit texture is painted the first time a button shows it (E3-11);
- the matrix skybox's dome leaves out what its strips hide (E4-03);
- a panel's picture is padded by one transparent texel, not to a power of two (E4-06);
- the laser asks FreeCAD for the 3D view's viewer once and keeps it while it exists (E5-06:
  FreeCAD 1.1.4 keeps 144 bytes per view.graphicsView() call).

Runs without FreeCAD: Coin is a pretend one (FakeNode) that counts look-ups and sets."""

import contextlib
import math
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_controller  # noqa: E402
from fission180 import vr_controller_core as controller_core  # noqa: E402
from fission180 import vr_input as vi  # noqa: E402
from fission180 import vr_panels_core  # noqa: E402
from fission180 import vr_pointer  # noqa: E402
from fission180 import vr_room  # noqa: E402
from fission180 import vr_scene  # noqa: E402
from fission180 import vr_skybox_core as sky  # noqa: E402


# -- a pretend Coin --------------------------------------------------------------------------------
class FakeField:
    def __init__(self, owner, name):
        self.owner, self.name, self.value, self.sets = owner, name, None, 0
        self.connected = False

    def setValue(self, *value):
        self.value = value[0] if len(value) == 1 else tuple(value)
        self.sets += 1
        self.owner.changed(self)

    def setValues(self, start, n, values):
        self.value = list(values)
        self.sets += 1
        self.owner.changed(self)

    def getValue(self):
        if isinstance(self.value, tuple):  # (as pivy's SbVec3f / SbRotation: .getValue() again)
            return types.SimpleNamespace(getValue=lambda: self.value)
        return self.value

    def isConnected(self):
        return self.connected


class _Kind(type):
    """A node class: its enum values are their own names (SoTexture2.MODULATE...)."""

    def __getattr__(cls, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return name

    def getClassTypeId(cls):
        return cls.__name__


class FakeNode(metaclass=_Kind):
    """Fields made on first use; getField counts the look-ups by name (pivy's attribute access
    and getField both are one); a set while notifications are on counts as a notification."""

    lookups = 0
    notifications = 0

    def __init__(self):
        object.__setattr__(self, "_fields", {})
        object.__setattr__(self, "children", [])
        object.__setattr__(self, "notify", True)
        object.__setattr__(self, "refs", 0)

    def getField(self, name):
        FakeNode.lookups += 1
        field = self._fields.get(name)
        if field is None:
            field = self._fields[name] = FakeField(self, name)
        return field

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return self.getField(name)

    def __setattr__(self, name, value):
        self.getField(name).setValue(value)

    def changed(self, _field):
        if self.notify:
            FakeNode.notifications += 1

    def enableNotify(self, on):
        old = self.notify
        object.__setattr__(self, "notify", bool(on))
        return old

    def isOfType(self, kind):
        return any(k.__name__ == kind for k in type(self).__mro__)

    def addChild(self, child):
        self.children.append(child)

    def insertChild(self, child, i):
        self.children.insert(i, child)

    def findChild(self, child):
        return self.children.index(child) if child in self.children else -1

    def removeChild(self, child):
        if isinstance(child, int):
            self.children.pop(child)
        else:
            self.children.remove(child)

    def removeAllChildren(self):
        self.children[:] = []

    def getNumChildren(self):
        return len(self.children)

    def getChild(self, i):
        return self.children[i]

    def ref(self):
        object.__setattr__(self, "refs", self.refs + 1)

    def unref(self):
        object.__setattr__(self, "refs", self.refs - 1)


def fake_coin():
    coin = types.ModuleType("pivy.coin")
    coin.SO_SWITCH_ALL, coin.SO_SWITCH_NONE = -3, -1
    coin.SbVec2s = lambda *a: a
    for name in ("SoNode SoGroup SoSeparator SoTransform SoSwitch SoMaterial SoVertexProperty SoIndexedFaceSet "
                 "SoDirectionalLight SoTranslation SoLightModel SoBaseColor SoDrawStyle SoCoordinate3 "
                 "SoIndexedLineSet SoLineSet SoRotationXYZ SoSphere SoDepthBuffer SoTexture2 SoTextureCoordinate2 "
                 "SoFaceSet SoCylinder SoShapeHints SoPolygonOffset SoScale SoMaterialBinding SoTexture2Transform "
                 "SoRotation SoPerspectiveCamera SoCamera").split():
        setattr(coin, name, _Kind(name, (FakeNode,), {}))
    coin.SoTransformSeparator = _Kind("SoTransformSeparator", (coin.SoSeparator,), {})
    return coin


@contextlib.contextmanager
def pivy_is(coin):
    pivy = types.ModuleType("pivy")
    pivy.coin = coin
    with mock.patch.dict(sys.modules, {"pivy": pivy, "pivy.coin": coin}):
        yield


# -- S16-02, E3-10: the room -----------------------------------------------------------------------
class Kept(unittest.TestCase):
    def test_set_once_for_the_same_value(self):
        node = fake_coin().SoTransform()
        kept = vr_room._Kept(node, "translation")
        field = node.getField("translation")
        kept.set(1.0, 2.0, 3.0)
        kept.set(1.0, 2.0, 3.0)
        self.assertEqual(field.sets, 1, "the same value is not set again")
        self.assertEqual(field.value, (1.0, 2.0, 3.0))
        kept.set(1.0, 2.0, 3.5)
        self.assertEqual((field.sets, field.value), (2, (1.0, 2.0, 3.5)))

    def test_a_set_that_failed_is_tried_again(self):
        node = fake_coin().SoTransform()
        kept = vr_room._Kept(node, "translation")
        field = node.getField("translation")
        with mock.patch.object(field, "setValue", side_effect=RuntimeError("no")):
            with self.assertRaises(RuntimeError):
                kept.set(1.0, 2.0, 3.0)
        kept.set(1.0, 2.0, 3.0)
        self.assertEqual(field.value, (1.0, 2.0, 3.0))

    def test_show_reads_and_sets_the_kept_field(self):
        coin = fake_coin()
        switch = coin.SoSwitch()
        which = vr_room._which(switch)
        which.setValue(coin.SO_SWITCH_NONE)
        before = which.sets
        vr_room._show(coin, which, False)
        self.assertEqual(which.sets, before, "already so: not set")
        vr_room._show(coin, which, True)
        self.assertEqual(which.value, coin.SO_SWITCH_ALL)


GRIP_R = ((0.2, 1.0, -0.3), (0.0, 0.0, 0.0, 1.0))
GRIP_L = ((-0.2, 1.0, -0.3), (0.0, 0.0, 0.0, 1.0))
HEAD = ((0.0, 1.6, 0.0), (0.0, 0.0, 0.0, 1.0))


def _flat(pose):
    return tuple(pose[0]) + tuple(pose[1])


class Ctx:
    """What Room.update / after read of the VR app's Context."""

    def __init__(self):
        self.frame = None
        self.smoothing = "off"
        self.laser = types.SimpleNamespace(origin=None, direction=None, distance=3.0)

    def haptic(self, *_a):
        return True


class RoomFrame(unittest.TestCase):
    """Room.update / after with a still head and still controllers: after the first frames, no
    field is looked up by name and none is set (nothing in the room tells Coin it changed)."""

    def setUp(self):
        self.coin = fake_coin()
        patches = contextlib.ExitStack()
        self.addCleanup(patches.close)
        patches.enter_context(pivy_is(self.coin))
        for module in (vr_room, vr_controller):
            patches.enter_context(mock.patch.object(module, "warn", lambda *_a: None))
        self.room = vr_room.Room(None)
        self.ctx = Ctx()
        self.time = 1.0

    def frame(self, head=HEAD, left=GRIP_L, right=GRIP_R):
        self.time += 1.0 / 72.0
        d = vi.frame_dict(self.time, head=_flat(head),
                          left=vi.hand_dict(grip=_flat(left), aim=_flat(left)),
                          right=vi.hand_dict(grip=_flat(right), aim=_flat(right)))
        self.ctx.frame = vi.read(d, self.ctx.frame)
        self.ctx.laser.origin, self.ctx.laser.direction = right[0], (0.0, 0.0, -1.0)
        self.room.update(self.ctx)
        self.room.after(self.ctx)

    def test_no_lookup_and_no_set_while_nothing_moves(self):
        for _ in range(40):  # (the look is read again every 30 frames: past it)
            self.frame()
        FakeNode.lookups = FakeNode.notifications = 0
        for _ in range(5):
            self.frame()
        self.assertEqual(FakeNode.lookups, 0, "every field the frame sets was looked up once, when made")
        self.assertEqual(FakeNode.notifications, 0, "a still head and still hands: nothing set again")

    def test_what_moves_is_set(self):
        for _ in range(3):
            self.frame()
        FakeNode.lookups = 0
        moved = ((0.25, 1.0, -0.3), GRIP_R[1])
        self.frame(right=moved)
        transform = self.room._follow[1].transform
        self.assertEqual(transform.getField("translation").value, (0.25, 1.0, -0.3))
        self.assertEqual(transform.getField("rotation").value, (0.0, 0.0, 0.0, 1.0))
        laser = self.room.laser_line.getField("point").value
        self.assertEqual(laser[0], (0.25, 1.0, -0.3), "the laser starts at the moved controller")
        self.assertEqual(self.room._follow[1].switch.getField("whichChild").value, self.coin.SO_SWITCH_ALL)

    def test_a_hand_put_away_and_back(self):
        self.frame()
        self.time += 0.1
        self.ctx.frame = vi.read(vi.frame_dict(self.time, head=_flat(HEAD)), self.ctx.frame)
        self.room.update(self.ctx)
        self.assertEqual(self.room._follow[1].switch.getField("whichChild").value, self.coin.SO_SWITCH_NONE)
        self.frame()
        self.assertEqual(self.room._follow[1].switch.getField("whichChild").value, self.coin.SO_SWITCH_ALL)
        self.assertEqual(self.room._follow[1].transform.getField("translation").value, GRIP_R[0])


# -- a drawn controller's part: its fields (S16-02), its lit texture asked for (E3-11) -------------
def _printed_part():
    model = controller_core.load("right")
    for part in model.parts:
        if controller_core.printed(part) and part.uvs:
            return part
    raise AssertionError("the model has a printed button")


class PartFields(unittest.TestCase):
    def setUp(self):
        self.coin = fake_coin()
        self.ready = []
        lit = {controller_core.TOUCHED: self.coin.SoTexture2(), controller_core.PRESSED: self.coin.SoTexture2()}
        self.part = vr_controller._PartNode(self.coin, _printed_part(), self.coin.SoTexture2(), lit,
                                            self.ready.append)
        self.part.colour((0.5, 0.5, 0.5), (0.3, 0.3, 0.3))

    def test_glow_and_move_look_nothing_up(self):
        FakeNode.lookups = 0
        self.part.glow(controller_core.PRESSED, (0.2, 0.6, 1.0))
        self.part.move(((0.0, 0.0, 0.001), (0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0)))
        self.part.glow(0.0, (0.2, 0.6, 1.0))
        self.assertEqual(FakeNode.lookups, 0)

    def test_a_printed_button_asks_for_its_lit_texture_first(self):
        which = self.part.textured.getField("whichChild")
        self.part.glow(controller_core.TOUCHED, (0.2, 0.6, 1.0))
        self.assertEqual((self.ready, which.value), ([controller_core.TOUCHED], 1))
        self.part.glow(controller_core.PRESSED, (0.2, 0.6, 1.0))
        self.assertEqual((self.ready[-1], which.value), (controller_core.PRESSED, 2))
        self.part.glow(0.0, (0.2, 0.6, 1.0))
        self.assertEqual((len(self.ready), which.value), (2, 0), "at rest: nothing asked, the texture back")


# -- E3-11: the lit textures, painted when first shown ---------------------------------------------
class LitTextures(unittest.TestCase):
    def controller(self):
        coin = fake_coin()
        c = vr_controller.Controller.__new__(vr_controller.Controller)
        c.coin, c.side, c._told = coin, "right", set()
        c.model = controller_core.load("right")
        c.image, c.table = object(), [(i, i, i) for i in range(256)]
        c.texture = coin.SoTexture2()
        c.lit_textures = {controller_core.TOUCHED: coin.SoTexture2(), controller_core.PRESSED: coin.SoTexture2()}
        c.lit_colours, c.lit_painted, c.texture_colours = {}, {}, None
        c.filled = []
        c._fill = lambda texture, colours: c.filled.append((texture, colours))
        return c

    def test_a_look_paints_only_the_texture_shown(self):
        c = self.controller()
        c._paint(controller_core.colours("dark", {}))
        self.assertEqual([t for t, _ in c.filled], [c.texture], "the lit ones wait for a button")
        self.assertEqual(set(c.lit_colours), {controller_core.TOUCHED, controller_core.PRESSED},
                         "their colours are known (the tests and the key check read them)")

    def test_painted_once_when_first_shown_and_again_after_a_new_look(self):
        c = self.controller()
        c._paint(controller_core.colours("dark", {}))
        c.filled[:] = []
        c._lit_ready(controller_core.PRESSED)
        c._lit_ready(controller_core.PRESSED)
        self.assertEqual(c.filled, [(c.lit_textures[controller_core.PRESSED], c.lit_colours[controller_core.PRESSED])])
        c._paint(controller_core.colours("light", {}))
        c.filled[:] = []
        c._lit_ready(controller_core.PRESSED)
        self.assertEqual(c.filled, [(c.lit_textures[controller_core.PRESSED], c.lit_colours[controller_core.PRESSED])],
                         "the new look's lit colours")
        c._lit_ready(controller_core.TOUCHED)
        self.assertEqual(len(c.filled), 2)

    def test_a_failed_paint_is_told_once_and_never_raises(self):
        c = self.controller()
        c._paint(controller_core.colours("dark", {}))
        told = []

        def broken(_texture, _colours):
            raise MemoryError("no room")

        c._fill = broken
        with mock.patch.object(vr_controller, "warn", told.append):
            c._lit_ready(controller_core.TOUCHED)
            c._lit_ready(controller_core.TOUCHED)
        self.assertEqual(len(told), 1, told)


# -- S16-07, E3-06: FreeCAD's light held during a camera swap --------------------------------------
class View:
    """A 3D view whose scene is laid out as FreeCAD's (View3DInventorViewer: the light's rotation
    first in the first SoTransformSeparator, connected to the camera's orientation)."""

    def __init__(self, coin, connected=True, layout=True):
        self.camera = coin.SoPerspectiveCamera()
        for name, value in (("position", (0.0, 0.0, 10.0)), ("orientation", (0.0, 0.0, 0.0, 1.0)),
                            ("nearDistance", 1.0), ("farDistance", 100.0), ("focalDistance", 10.0),
                            ("heightAngle", 0.7)):
            self.camera.getField(name).setValue(value)
        self.root = coin.SoSeparator()
        self.rotation = coin.SoRotation()
        self.rotation.getField("rotation").connected = connected
        light = coin.SoTransformSeparator() if layout else coin.SoSeparator()
        light.addChild(self.rotation)
        self.root.addChild(light)
        self.root.addChild(coin.SoSeparator())
        self.scene_calls = 0

    def getCameraNode(self):
        return self.camera

    def getSceneGraph(self):
        self.scene_calls += 1
        return self.root


def camera():
    return types.SimpleNamespace(position=(1.0, 2.0, 3.0), orientation=(0.0, 0.0, 0.0, 1.0), near=0.5,
                                 far=50.0, focal=5.0, perspective=True, height_angle=lambda: 0.1)


class LightHeld(unittest.TestCase):
    def setUp(self):
        self.coin = fake_coin()
        self.coin.SoPerspectiveCamera = _Kind("SoPerspectiveCamera", (self.coin.SoCamera,), {})
        patches = contextlib.ExitStack()
        self.addCleanup(patches.close)
        patches.enter_context(pivy_is(self.coin))
        patches.enter_context(mock.patch.dict(vr_pointer._LIGHT, {"view": None, "rotation": None}))

    def test_held_while_the_camera_is_swapped(self):
        view = View(self.coin)
        with vr_pointer.swapped_camera(view, camera()) as node:
            self.assertIs(node, view.camera)
            self.assertFalse(view.rotation.notify, "the light's turn tells nobody meanwhile")
            self.assertFalse(view.camera.notify)
            self.assertEqual(view.camera.getField("position").value, (1.0, 2.0, 3.0))
        self.assertTrue(view.rotation.notify and view.camera.notify)
        self.assertEqual(view.camera.getField("position").value, (0.0, 0.0, 10.0), "the camera as it was")

    def test_held_also_when_the_block_raises_and_when_nested(self):
        view = View(self.coin)
        with self.assertRaises(KeyError):
            with vr_pointer.swapped_camera(view, camera()):
                with vr_pointer.swapped_camera(view, camera()):
                    self.assertFalse(view.rotation.notify)
                self.assertFalse(view.rotation.notify, "the inner swap gives back what it found")
                raise KeyError("a handler failed")
        self.assertTrue(view.rotation.notify)

    def test_found_once_per_view(self):
        view = View(self.coin)
        for _ in range(3):
            with vr_pointer.swapped_camera(view, camera()):
                pass
        self.assertEqual(view.scene_calls, 1)
        self.assertEqual(view.rotation.refs, 1, "kept alive while kept")
        other = View(self.coin)
        with vr_pointer.swapped_camera(other, camera()):
            self.assertFalse(other.rotation.notify)
        self.assertEqual((view.rotation.refs, other.rotation.refs), (0, 1), "the old view's let go")

    def test_another_layout_swaps_as_before(self):
        for view in (View(self.coin, connected=False), View(self.coin, layout=False)):
            with vr_pointer.swapped_camera(view, camera()):
                self.assertTrue(view.rotation.notify, "not FreeCAD's light: left alone")
            self.assertEqual(view.camera.getField("position").value, (0.0, 0.0, 10.0))


# -- quiet pictures: what would hold a later one is done beforehand --------------------------------
class Beforehand(unittest.TestCase):
    def pictures(self, know_more, count=6):
        """What `count` quiet pictures do, each a string."""
        did = []

        class Finder:
            ahead = None

            def know_more(self, _scene):
                if self.ahead is False:
                    return False
                did[-1] += "design "
                return know_more(len(did))

        one = vr_scene.Scene.__new__(vr_scene.Scene)
        one.finder = Finder()
        with mock.patch.object(vr_scene.sketch_ready, "get_ready", lambda _s: did.__setitem__(-1, did[-1] + "sketch ")), \
                mock.patch.object(vr_scene, "warn"):
            for _ in range(count):
                did.append("")
                one._beforehand(None)
        return [each.split() for each in did]

    def test_one_thing_in_a_picture(self):
        did = self.pictures(lambda number: number < 4)
        self.assertEqual(did, [["design"]] * 3 + [["design", "sketch"]] * 3, "the design first, till all is known")

    def test_a_design_that_cannot_be_looked_into(self):
        def fails(_number):
            raise RuntimeError("no such child")

        self.assertEqual(self.pictures(fails, 3), [["design", "sketch"], ["sketch"], ["sketch"]], "tried once")


# -- E3-07: a handle's separators, found once ------------------------------------------------------
class FakePath:
    def __init__(self, nodes):
        self.nodes = list(nodes)
        self.gets = 0

    def getLength(self):
        return len(self.nodes)

    def getNode(self, i):
        self.gets += 1
        return self.nodes[i]


class Separators(unittest.TestCase):
    def kit(self, coin, nodes):
        kit = vr_scene._Kit.__new__(vr_scene._Kit)
        kit.full = FakePath(nodes)
        kit.length = kit.full.getLength()
        kit.top = coin.SoSeparator()
        kit.culling = kit._separators(coin, kit.length)
        return kit

    def test_found_once_while_the_path_holds(self):
        coin = fake_coin()
        root, group, sep, shape = coin.SoSeparator(), coin.SoGroup(), coin.SoSeparator(), coin.SoScale()
        kit = self.kit(coin, [root, group, sep, shape])
        kit.full.gets = FakeNode.lookups = 0
        found = kit.separators(coin)
        self.assertEqual([n for _k, n, _f in found], [root, sep, kit.top], "the separators in order, then its top")
        self.assertTrue(all(f is n.getField("pickCulling") for _k, n, f in found))
        FakeNode.lookups = 0
        kit.separators(coin)
        self.assertEqual((kit.full.gets, FakeNode.lookups), (0, 0), "nothing walked or looked up again")

    def test_walked_again_when_the_path_was_shortened(self):
        coin = fake_coin()
        root, sep, shape = coin.SoSeparator(), coin.SoSeparator(), coin.SoScale()
        kit = self.kit(coin, [root, sep, shape])
        kit.full.nodes = [root]  # (a node on it was taken out: Coin truncates the path)
        self.assertEqual([n for _k, n, _f in kit.separators(coin)], [root, kit.top], "as the old walk found")

    def test_a_failed_look_up_leaves_it_to_the_walk(self):
        coin = fake_coin()
        kit = vr_scene._Kit.__new__(vr_scene._Kit)
        kit.full, kit.top, kit.length = FakePath([coin.SoSeparator()]), coin.SoSeparator(), 1
        kit.culling = None
        self.assertEqual(len(kit.separators(coin)), 2)


# -- E4-03: the matrix's dome without what the strips hide -----------------------------------------
def _wall_hit(eye, point):
    """Where the ray from eye to point crosses the strips' wall (a 32-sided prism, sky.strips):
    (t along the ray, height there), or None."""
    best = None
    for corners, _uv in sky.strips():
        (x0, _y0, z0), (x1, _y1, z1) = corners[0], corners[1]
        dx, dz = point[0] - eye[0], point[2] - eye[2]
        ex, ez = x1 - x0, z1 - z0
        det = dx * (-ez) - dz * (-ex)
        if abs(det) < 1e-12:
            continue
        rx, rz = x0 - eye[0], z0 - eye[2]
        t = (rx * (-ez) - rz * (-ex)) / det
        s = (dx * rz - dz * rx) / det
        if 0.0 < t < 1.0 and -1e-9 <= s <= 1.0 + 1e-9 and (best is None or t < best[0]):
            best = (t, eye[1] + t * (point[1] - eye[1]))
    return best


class MatrixDome(unittest.TestCase):
    def test_the_hidden_band_lies_inside_the_strips(self):
        low, high = sky.matrix_hidden()
        top = math.degrees(math.atan2(sky.MATRIX_SPAN[1], sky.MATRIX_RADIUS))
        bottom = math.degrees(math.atan2(sky.MATRIX_SPAN[0], sky.MATRIX_RADIUS))
        self.assertGreater(sky.MATRIX_HIDDEN_MARGIN, 0.0)
        self.assertTrue(bottom < low < 0.0 < high < top, (bottom, low, high, top))

    def test_two_thirds_of_the_dome_left_out(self):
        points, kept, elevations = sky.matrix_dome()
        full = sky.dome(sky.RADIUS, sky.AROUND, latitudes=sky.LATITUDES)
        self.assertEqual((points, elevations), (full[0], full[2]), "the same points and colours")
        self.assertEqual((len(full[1]), len(kept)), (384, 128))
        self.assertTrue(set(kept) <= set(full[1]))
        self.assertEqual(sky.triangles("matrix"), 128 + 2 * sky.STRIPS)
        self.assertEqual(sky.triangles("gradient"), 384, "the other skies keep their whole dome")

    def test_every_triangle_left_out_is_behind_the_strips(self):
        """Seen from either eye and from a head up to a metre off the sky's middle (the sky follows
        the head every frame), every corner, edge middle and middle of each triangle left out is
        behind the strips' wall (opaque, drawn after the dome with no depth test): the same
        picture without it."""
        points, kept, _e = sky.matrix_dome()
        dropped = [t for t in sky.dome(sky.RADIUS, sky.AROUND, latitudes=sky.LATITUDES)[1] if t not in set(kept)]
        bottom, top = sky.MATRIX_SPAN
        for eye in ((0.0, 0.0, 0.0), (0.032, 0.0, 0.0), (-0.032, 0.0, 0.0), (0.0, 0.3, 0.0), (0.0, -0.3, 0.0),
                    (0.5, 0.0, 0.5), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0)):
            for tri in dropped:
                a, b, c = (points[i] for i in tri)
                mids = [tuple((p[k] + q[k]) / 2.0 for k in range(3)) for p, q in ((a, b), (b, c), (c, a))]
                middle = tuple((a[k] + b[k] + c[k]) / 3.0 for k in range(3))
                for sample in [a, b, c] + mids + [middle]:
                    hit = _wall_hit(eye, sample)
                    self.assertIsNotNone(hit, (eye, sample))
                    self.assertTrue(bottom <= hit[1] <= top, (eye, sample, hit))


# -- E4-06: a panel's texture ----------------------------------------------------------------------
class PanelTexture(unittest.TestCase):
    def test_one_transparent_texel_more_unless_a_power_of_two(self):
        cases = {416: 417, 643: 644, 560: 561, 1120: 1121, 43: 44, 256: 256, 512: 512, 4: 4, 1: 1, 4095: 4096,
                 4096: 4096, 3: 4, 2: 2}
        for n, want in cases.items():
            self.assertEqual(vr_panels_core.texture_side(n), want, n)

    def test_far_smaller_than_the_powers_of_two(self):
        fan = vr_panels_core.texture_side(560) * vr_panels_core.texture_side(1120)
        self.assertLess(fan, 0.31 * 1024 * 2048)


# -- E5-06: the laser's 3D view widget, its wrapper kept -------------------------------------------
QT_ALIVE = vr_pointer._qt_alive  # (the real check, before a test puts a stand-in there)


class Widget:
    def __init__(self, name):
        self.name, self.alive = name, True


class Viewer(Widget):
    def __init__(self):
        super().__init__("viewer")
        self.gl = Widget("gl")

    def viewport(self):
        return self.gl


class ViewWithViewer:
    """A FreeCAD 3D view: graphicsView() gives its viewer (FreeCAD 1.1.4 keeps 144 bytes per call)."""

    def __init__(self):
        self.viewer = Viewer()
        self.asked = 0

    def graphicsView(self):
        self.asked += 1
        return self.viewer


class ViewerKept(unittest.TestCase):
    """vr_pointer.Pointer.widget(): the view's viewer asked for once and kept while it exists
    (shiboken's isValid: a stand-in here), its drawing widget read from it each time."""

    def setUp(self):
        patcher = mock.patch.object(vr_pointer, "_qt_alive", lambda obj: bool(getattr(obj, "alive", False)))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.view = ViewWithViewer()
        self.pointer = vr_pointer.Pointer(self.view)

    def test_asked_once_while_the_viewer_lives(self):
        for _ in range(50):
            self.assertIs(self.pointer.widget(), self.view.viewer.gl)
        self.assertEqual(self.view.asked, 1)

    def test_a_new_drawing_widget_is_seen_at_once(self):
        self.pointer.widget()
        self.view.viewer.gl = Widget("another gl")  # (Qt's viewport replaced: read each time)
        self.assertIs(self.pointer.widget(), self.view.viewer.gl)
        self.assertEqual(self.view.asked, 1)

    def test_a_deleted_viewer_is_asked_for_anew(self):
        self.pointer.widget()
        self.view.viewer.alive = False
        self.view.viewer = Viewer()
        self.assertIs(self.pointer.widget(), self.view.viewer.gl)
        self.assertEqual(self.view.asked, 2)

    def test_a_view_that_is_gone_gives_none_and_keeps_nothing(self):
        self.pointer.widget()
        self.view.viewer.alive = False

        def gone():
            raise RuntimeError("the view was closed")

        self.view.graphicsView = gone
        self.assertIsNone(self.pointer.widget())
        self.assertIsNone(self.pointer._viewer)

    def test_not_a_qt_object_is_asked_for_each_time_as_before(self):
        with mock.patch.object(vr_pointer, "_qt_alive", lambda obj: False):
            for _ in range(3):
                self.pointer.widget()
        self.assertEqual(self.view.asked, 3)

    def test_the_real_check_says_no_without_shiboken(self):
        with mock.patch.dict(sys.modules, {"shiboken6": None}):  # (no shiboken: the import fails)
            self.assertFalse(QT_ALIVE(self.view.viewer))


if __name__ == "__main__":
    unittest.main()
