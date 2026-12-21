# SPDX-License-Identifier: LGPL-2.1-or-later
"""The hover ghost's kept ghosts (efficiency sweep S06-03, S06-04), with stand-in FreeCAD
objects and Coin nodes, no FreeCAD needed:

- a hover over a row whose ghost is kept finds it from the body's key alone: the body is not
  copied (copying it on every hover took 7-49 ms on big plates); the key is the one the copy
  gave;
- the kept ghosts are bounded by their size (face indices) as well as by their number,
  oldest first, never the one just built;
- forget(design) lets go of that design's ghosts (bodies_gui calls it when a design is
  closed) and takes the shown ghost out only when it is one of them."""

import importlib
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


class Matrix:
    A = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)


class Placement:
    def toMatrix(self):
        return Matrix()


class Shape:
    copies = 0

    def __init__(self, faces=6, code=1234):
        self.faces, self.code = faces, code
        self.Solids = [object()] if faces else []
        self.Placement = None

    def isNull(self):
        return False

    @property
    def Faces(self):
        raise AssertionError("the face list is not needed")

    def countElement(self, kind):
        return self.faces if kind == "Face" else 0

    def hashCode(self):
        return self.code

    def isSame(self, other):
        return self is other

    def copy(self):
        Shape.copies += 1
        return Shape(self.faces, self.code)


class Obj:
    def __init__(self, name, doc="Design", shape=None):
        self.Name = name
        self.TypeId = "Part::Feature"
        self.Shape = shape or Shape()
        self.Document = types.SimpleNamespace(Name=doc)

    def getGlobalPlacement(self):
        return Placement()

    def isDerivedFrom(self, type_id):
        return False


class Node:
    def __init__(self):
        self.refs = 0

    def ref(self):
        self.refs += 1

    def unref(self):
        self.refs -= 1


class HoverGhost(unittest.TestCase):
    NAMES = ("FreeCAD", "FreeCADGui", "fission180.hover_ghost")

    def setUp(self):
        self._saved = {name: sys.modules.get(name) for name in self.NAMES}
        app = types.ModuleType("FreeCAD")
        app.Placement = Placement
        sys.modules["FreeCAD"] = app
        sys.modules["FreeCADGui"] = types.ModuleType("FreeCADGui")
        sys.modules.pop("fission180.hover_ghost", None)
        hover_ghost = importlib.import_module("fission180.hover_ghost")  # fresh, with the stand-ins

        self.hg = hover_ghost
        self.built = []

        def build_counted(pieces, *args):
            node = Node()
            self.built.append((node, pieces))
            return node, 4 * 100 * len(pieces)

        hover_ghost._build_counted = build_counted
        hover_ghost._CACHE.clear()
        Shape.copies = 0

    def tearDown(self):
        self.hg._CACHE.clear()
        for name, module in self._saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        package = sys.modules.get("fission180")
        if package is not None:
            if "fission180.hover_ghost" in sys.modules:
                package.hover_ghost = sys.modules["fission180.hover_ghost"]
            elif hasattr(package, "hover_ghost"):
                del package.hover_ghost

    def test_a_kept_ghost_is_found_without_a_copy(self):
        hg = self.hg
        obj = Obj("Body")
        copy, key = hg._placed(obj)
        self.assertEqual(Shape.copies, 1)
        self.assertEqual(hg._placed(obj, copied=False), (None, key))
        Shape.copies = 0
        node = hg._ghost_of(obj)
        self.assertEqual(Shape.copies, 1)  # built once, from one copy
        self.assertEqual(hg._CACHE[("Design", "Body")][:2], ((key,), node))
        for _ in range(5):
            self.assertIs(hg._ghost_of(obj), node)
        self.assertEqual(Shape.copies, 1)  # no copy on the hovers that find it
        obj.Shape = Shape(code=99)  # a changed body: built anew
        other = hg._ghost_of(obj)
        self.assertIsNot(other, node)
        self.assertEqual(node.refs, 0)
        self.assertEqual(other.refs, 1)

    def test_nothing_to_show(self):
        self.assertIsNone(self.hg._ghost_of(Obj("Empty", shape=Shape(faces=0))))
        self.assertEqual(self.built, [])

    def test_bounded_by_count(self):
        hg = self.hg
        objs = [Obj("Body%d" % i) for i in range(hg._LIMIT + 5)]
        nodes = [hg._ghost_of(o) for o in objs]
        self.assertEqual(len(hg._CACHE), hg._LIMIT)
        self.assertEqual([m[1] for m in hg._CACHE], ["Body%d" % i for i in range(5, hg._LIMIT + 5)])
        self.assertEqual([n.refs for n in nodes[:5]], [0] * 5)

    def test_bounded_by_size(self):
        hg = self.hg
        hg._BUDGET = 1000
        objs = [Obj("Body%d" % i) for i in range(5)]
        for o in objs:
            hg._ghost_of(o)  # 400 indices each
        self.assertEqual([m[1] for m in hg._CACHE], ["Body3", "Body4"])
        hg._BUDGET = 300  # one ghost bigger than the budget: still kept (it is shown)
        hg._ghost_of(Obj("Big"))
        self.assertEqual([m[1] for m in hg._CACHE], ["Big"])

    def test_forget_one_design(self):
        hg = self.hg
        mine, other = Obj("Body", doc="Mine"), Obj("Body", doc="Other")
        a, b = hg._ghost_of(mine), hg._ghost_of(other)
        removed = []
        view = types.SimpleNamespace(
            getSceneGraph=lambda: types.SimpleNamespace(removeChild=removed.append)
        )
        hg._STATE.update(node=b, view=view, object=other)
        hg.forget("Mine")
        self.assertEqual(list(hg._CACHE), [("Other", "Body")])
        self.assertEqual(a.refs, 0)
        self.assertIs(hg.node(), b)  # another design's ghost stays shown
        hg.forget("Other")
        self.assertEqual(hg._CACHE, {})
        self.assertIsNone(hg.node())
        self.assertEqual(removed, [b])


if __name__ == "__main__":
    unittest.main()
