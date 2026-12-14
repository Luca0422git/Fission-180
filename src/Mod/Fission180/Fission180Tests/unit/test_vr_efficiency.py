# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's frame kept lean (the Quest-native plan's efficiency findings, docs/fission180/quest-native/
efficiency/): the same scene as before, for less work.

- a printed button's lit texture is painted the first time a button shows it (E3-11);

Runs without FreeCAD: Coin is a pretend one (FakeNode) that counts look-ups and sets."""

import contextlib
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_controller  # noqa: E402
from fission180 import vr_controller_core as controller_core  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
