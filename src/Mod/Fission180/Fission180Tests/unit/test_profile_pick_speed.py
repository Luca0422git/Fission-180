# SPDX-License-Identifier: LGPL-2.1-or-later
"""The profile picker's faster mouse moves and lighter shading (fission180/profile_pick.py),
with a fake FreeCAD (no window):

* S10-03: the region under the mouse is the same region, at the same point, as the code before
  found it (each region's plane and area read once; the mouse ray found once per move, not
  once per region);
* S10-08: a region seen through the part (through=True) draws the region's own coordinate and
  triangle nodes again under its own material, and the face is tessellated once."""

import math
import os
import random
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Vec:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = float(x), float(y), float(z)

    def dot(self, o):
        return (self.x * o.x) + (self.y * o.y) + (self.z * o.z)

    def __sub__(self, o):
        return Vec(self.x - o.x, self.y - o.y, self.z - o.z)

    def __add__(self, o):
        return Vec(self.x + o.x, self.y + o.y, self.z + o.z)

    def __mul__(self, f):
        return Vec(self.x * f, self.y * f, self.z * f)

    def normalize(self):
        length = math.sqrt(self.dot(self))
        self.x, self.y, self.z = self.x / length, self.y / length, self.z / length
        return self

    def key(self):
        return (self.x, self.y, self.z)


class View:
    """A fake 3D view: the mouse ray of a pixel; counts how often it is asked."""

    def __init__(self, perspective):
        self.perspective = perspective
        self.asked = 0

    def getPoint(self, position):
        self.asked += 1
        return Vec(position[0] * 0.5, position[1] * 0.5, 100.0)

    def getCameraType(self):
        return "Perspective" if self.perspective else "Orthographic"

    def getCameraNode(self):
        value = types.SimpleNamespace(getValue=lambda: (3.0, -2.0, 400.0))
        position = types.SimpleNamespace(getValue=lambda: value)
        return types.SimpleNamespace(position=position)

    def getViewDirection(self):
        return Vec(0.1, -0.05, -1.0).normalize()


class Region:
    """A flat sketch area: a disc in a plane; counts reads of Surface, CenterOfMass, Area."""

    def __init__(self, center, radius, normal, area_hair=0.0):
        self.c, self.r, self.n = center, radius, normal.normalize()
        self.reads = {"Surface": 0, "CenterOfMass": 0, "Area": 0}
        self.area = math.pi * radius * radius + area_hair

    @property
    def Surface(self):
        self.reads["Surface"] += 1
        return types.SimpleNamespace(Axis=self.n)

    @property
    def CenterOfMass(self):
        self.reads["CenterOfMass"] += 1
        return self.c

    @property
    def Area(self):
        self.reads["Area"] += 1
        return self.area

    def isInside(self, point, tol, _check):
        d = point - self.c
        return abs(d.dot(self.n)) < 1e-6 + tol and math.sqrt(d.dot(d)) <= self.r + tol


def _old_region_hit(module, view, regions, position):
    """ProfilePicker._region_hit before S10-03."""
    best = None
    for region in regions:
        face = region[2]
        hit = module.ray_hit_t(view, position, face)
        if hit is None:
            continue
        point, _t = hit
        if module.inside(face, point) and (best is None or face.Area < best[0][2].Area):
            best = (region, point)
    return best


class _Node:
    def __init__(self, kind):
        self.kind, self.children = kind, []
        self.values = {}

    def addChild(self, node):
        self.children.append(node)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        field = types.SimpleNamespace()
        field.setValue = lambda *a: self.values.__setitem__(name, a)
        field.setValues = lambda *a: self.values.__setitem__(name, a)
        return field


class ProfilePickSpeed(unittest.TestCase):
    def setUp(self):
        self._saved = dict(sys.modules)
        fc = types.ModuleType("FreeCAD")
        fc.Vector = Vec
        gui = types.ModuleType("FreeCADGui")
        sys.modules.update({"FreeCAD": fc, "FreeCADGui": gui})
        for name in list(sys.modules):
            if name == "fission180" or name.startswith("fission180."):
                del sys.modules[name]
        sys.path.insert(0, ROOT)
        from fission180 import profile_pick

        self.pp = profile_pick

    def tearDown(self):
        sys.path.remove(ROOT)
        for name in list(sys.modules):
            if name not in self._saved:
                del sys.modules[name]
        sys.modules.update(self._saved)

    def _picker(self, view, regions):
        picker = self.pp.ProfilePicker.__new__(self.pp.ProfilePicker)
        picker.view = view
        picker.regions = [("sketch", "Face%d" % i, f, None) for i, f in enumerate(regions)]
        picker._planes, picker._areas = {}, {}
        return picker

    def test_the_same_region_and_point_and_one_ray_a_move(self):
        rng = random.Random(5)
        hits = 0
        for perspective in (False, True):
            for _ in range(40):
                regions = []
                for _i in range(rng.randint(1, 12)):
                    normal = rng.choice(
                        (Vec(0, 0, 1), Vec(0, 0, -1), Vec(0.2, 0.1, 1), Vec(1, 0, 0))
                    )
                    centre = Vec(rng.uniform(0, 60), rng.uniform(0, 60), rng.choice((0.0, 5.0)))
                    regions.append(
                        Region(centre, rng.uniform(2, 30), normal, rng.choice((0.0, 1e-12)))
                    )
                view = View(perspective)
                picker = self._picker(view, regions)
                for _move in range(15):
                    position = (rng.uniform(-20, 140), rng.uniform(-20, 140))
                    old = _old_region_hit(self.pp, view, picker.regions, position)
                    view.asked = 0
                    new = picker._region_hit(position)
                    self.assertEqual(view.asked, 1)  # the mouse ray found once for all regions
                    self.assertEqual(old is None, new is None)
                    if old is not None:
                        hits += 1
                        self.assertIs(new[0], old[0])
                        self.assertEqual(new[1].key(), old[1].key())
                    near_old = self._old_near(view, picker.regions, position)
                    near_new = picker._region_near(position)
                    self.assertEqual(near_old is None, near_new is None)
                    if near_old is not None:
                        self.assertIs(near_new[0], near_old[0])
        self.assertGreater(hits, 100)  # most moves were over a region

    def test_each_region_read_once_for_all_moves(self):
        rng = random.Random(9)
        regions = [
            Region(
                Vec(rng.uniform(0, 60), rng.uniform(0, 60), 0.0), rng.uniform(5, 40), Vec(0, 0, 1)
            )
            for _ in range(20)
        ]
        picker = self._picker(View(False), regions)
        for _move in range(200):
            position = (rng.uniform(-20, 140), rng.uniform(-20, 140))
            picker._region_hit(position)
            picker._region_near(position)
        for face in regions:
            # (the plane: Surface twice, as "has it an Axis?" then ".Axis"; then the centre)
            self.assertEqual(face.reads["Surface"], 2)
            self.assertEqual(face.reads["CenterOfMass"], 1)
            self.assertLessEqual(face.reads["Area"], 1)

    def _old_near(self, view, regions, position):
        x, y = float(position[0]), float(position[1])
        best = None
        for reach in (2, self.pp.NEAR_PIXELS):
            for dx, dy in (
                (reach, 0),
                (-reach, 0),
                (0, reach),
                (0, -reach),
                (reach, reach),
                (reach, -reach),
                (-reach, reach),
                (-reach, -reach),
            ):
                hit = _old_region_hit(self.pp, view, regions, (x + dx, y + dy))
                if hit is not None and (best is None or hit[0][2].Area < best[0][2].Area):
                    best = hit
            if best is not None:
                return best
        return None

    def test_no_region_no_ray(self):
        view = View(False)
        picker = self._picker(view, [])
        self.assertIsNone(picker._region_hit((10, 10)))
        self.assertEqual(view.asked, 0)

    def test_the_see_through_copy_shares_the_regions_nodes(self):
        coin = types.SimpleNamespace(
            SoSeparator=lambda: _Node("sep"),
            SoMaterial=lambda: _Node("material"),
            SoCoordinate3=lambda: _Node("coords"),
            SoIndexedFaceSet=lambda: _Node("faces"),
        )
        tessellated = []

        class Area:
            def __init__(self, n):
                self.n = n

            def tessellate(self, _tol):
                tessellated.append(self.n)
                points = [Vec(0, 0, 0), Vec(1, 0, 0), Vec(1, 1, 0), Vec(0, 1, 0)]
                return points, [(0, 1, 2), (0, 2, 3)]

        picker = self.pp.ProfilePicker.__new__(self.pp.ProfilePicker)
        picker.coin = coin
        picker.root = _Node("root")
        picker.ghost_root = _Node("ghosts")
        picker.regions, picker.region_nodes, picker.ghosts = [], [], []
        areas = [Area(i) for i in range(3)]
        for area in areas:
            picker.regions.append(("sketch", "Face", area, picker._add_region(area)))
            picker._add_ghost(area)
        self.assertEqual(tessellated, [0, 1, 2])  # once each
        for i, sep in enumerate(picker.root.children):
            ghost = picker.ghost_root.children[i]
            self.assertEqual([n.kind for n in ghost.children], ["material", "coords", "faces"])
            self.assertIs(ghost.children[1], sep.children[1])  # the same coordinates
            self.assertIs(ghost.children[2], sep.children[2])  # the same triangles
            self.assertIsNot(ghost.children[0], sep.children[0])  # its own material
            self.assertIs(picker.ghosts[i], ghost.children[0])
            self.assertEqual(
                sep.children[2].values["coordIndex"], (0, 8, [0, 1, 2, -1, 0, 2, 3, -1])
            )
            self.assertEqual(
                ghost.children[0].values["transparency"], (self.pp.GHOST_TRANSPARENCY,)
            )
        # set_through on a picker made without it: the ghosts are made from the kept nodes
        picker.through = False
        picker.ghost_root = None
        picker.hovered = None
        picker.selected = set()
        coin.SoAnnotation = lambda: _Node("ghosts")
        coin.SoMaterialBinding = lambda: types.SimpleNamespace(OVERALL=0, value=None)
        coin.SoMaterialBinding.OVERALL = 0
        picker._paint = lambda region, hovered=False: None
        picker.set_through()
        self.assertEqual(tessellated, [0, 1, 2])
        ghosts = picker.ghost_root.children[1:]
        self.assertEqual(len(ghosts), 3)
        for i, ghost in enumerate(ghosts):
            self.assertIs(ghost.children[1], picker.region_nodes[i][0])
            self.assertIs(ghost.children[2], picker.region_nodes[i][1])


if __name__ == "__main__":
    unittest.main()
