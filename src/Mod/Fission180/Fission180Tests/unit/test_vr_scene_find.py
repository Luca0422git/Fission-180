# SPDX-License-Identifier: LGPL-2.1-or-later
"""vr_scene_find.Finder on a made-up scene that changes at random: it finds what a search of the whole scene finds, in
the same order, and searches only the branches that changed."""
import itertools
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_scene_find as find  # noqa: E402

IDS = itertools.count(1)


class Name:
    def __init__(self, text):
        self.text = text

    def getName(self):
        return self

    def getString(self):
        return self.text


class Field:
    def __init__(self, value):
        self.value = value

    def getValue(self):
        return self.value


class Node:
    """As Coin's: any change gives it, and all above it, a new id."""

    def __init__(self, kind="Separator", children=(), which=find.ALL):
        self.kind, self.children, self.above, self.whichChild = kind, [], set(), Field(which)
        self.id = next(IDS)
        for child in children:
            self.put(len(self.children), child)

    def getTypeId(self):
        return Name(self.kind)

    def getNodeId(self):
        return self.id

    def getNumChildren(self):
        return len(self.children)

    def getChild(self, i):
        return self.children[i]

    def getChildren(self):  # (Coin's nodes that hold others have a list of them, the single ones None)
        return self.children or None

    def touch(self):
        self.id = next(IDS)
        for one in list(self.above):
            one.touch()

    def put(self, i, child):
        self.children.insert(i, child)
        child.above.add(self)
        self.touch()

    def take(self, i):
        child = self.children.pop(i)
        if child not in self.children:
            child.above.discard(self)
        self.touch()
        return child

    def show(self, which):
        self.whichChild.value = which
        self.touch()


def search(node):
    """All that is in a node: handles that are shown, on-top nodes everywhere (also inside a kit)."""
    found = {"handle": [], "on top": []}

    def walk(one, way, shown):
        if one.kind == "Handle" and shown:
            found["handle"].append((way, one))
        if one.kind == "OnTop":
            found["on top"].append((way, one))
        which = one.whichChild.value if one.kind == "Switch" else find.ALL
        for i, child in enumerate(one.children):
            walk(child, way + (i,), shown and which in (find.ALL, i))

    walk(node, (), True)
    return found


def finder():
    return find.Finder(search, id, ("handle", "on top"), everywhere=("on top",))


def part():
    """As FreeCAD's: a place, and a switch with the ways to show it."""
    ways = [Node("Group", [Node("Material"), Node("Handle"), Node("OnTop")]), Node("SoFCSelection", [Node("Shape")])]
    return Node("SoFCSelectionRoot", [Node("Transform"), Node("Switch", ways, which=0)])


def component(parts):
    return Node("Separator", [Node("Transform"), Node("Switch", [Node("Group", parts)], which=0)])


def everything(root):
    out, todo = [], [root]
    while todo:
        out.append(todo.pop())
        todo += out[-1].children
    return out


class FinderTests(unittest.TestCase):
    def same(self, one, scene, what=""):
        self.assertEqual(one.find(scene), search(scene), what)

    def test_nothing_changed_nothing_searched(self):
        scene, one = Node("Separator", [component([part() for _ in range(20)]) for _ in range(12)]), finder()
        self.same(one, scene)
        self.assertEqual(one.searched, 1)
        self.same(one, scene)
        self.assertEqual(one.searched, 1)

    def test_only_the_changed_part_is_searched(self):
        scene, one = Node("Separator", [component([part() for _ in range(20)]) for _ in range(12)]), finder()
        self.same(one, scene)
        lit = scene.children[3].children[1].children[0].children[7]
        for _ in range(4):  # (down to the part, one list of parts at a time)
            lit.children[1].children[1].children[0].touch()
            self.same(one, scene)
        seen = []
        one.search = lambda node: seen.append(node) or search(node)
        lit.children[1].children[1].children[0].touch()
        self.same(one, scene)
        inside = everything(lit)
        self.assertTrue(seen and all(node in inside for node in seen), [node.kind for node in seen])

    def test_a_switch(self):
        """A way to show that was not shown is searched when it is, and its on-top nodes are found all along."""
        ways = [Node("Group", [Node("Handle")]), Node("Group", [Node("Handle"), Node("OnTop")])]
        scene, one = Node("Separator", [Node("Switch", ways, which=0), Node("Handle")]), finder()
        self.same(one, scene)
        for which in (1, -1, 0, find.ALL, 1, -1, find.ALL, find.INHERITED, 0):
            scene.children[0].show(which)
            self.same(one, scene, which)
            ways[1].put(0, Node("Handle"))
            self.same(one, scene, which)

    def test_kits_are_searched_whole(self):
        """The children of a kit are not listed: a change in one has all of it searched."""
        kit = Node("Dragger", [Node("Group", [Node("Handle")])])
        scene, one = Node("Separator", [kit, Node("Handle")]), finder()
        self.same(one, scene)
        kit.children[0].put(0, Node("Handle"))
        self.same(one, scene)
        self.assertNotIn(id(kit.children[0]), one.branches)

    def test_random_changes(self):
        for seed in range(60):
            rnd = random.Random(seed)
            scene = Node("Separator", [component([part() for _ in range(rnd.randint(0, 12))]) for _ in range(rnd.randint(1, 12))])
            one, out = finder(), []
            for step in range(60):
                for _ in range(rnd.randint(0, 3)):
                    nodes = [n for n in everything(scene) if n.kind not in ("Handle", "OnTop", "Material", "Transform", "Shape")]
                    node, what = rnd.choice(nodes), rnd.randint(0, 6)
                    if what == 0 and node.children:
                        out.append(node.take(rnd.randrange(len(node.children))))
                    elif what == 1 and out and node not in everything(out[-1]):
                        node.put(rnd.randint(0, len(node.children)), out.pop())  # (back, elsewhere)
                    elif what == 2:
                        node.put(rnd.randint(0, len(node.children)), rnd.choice((part, lambda: component([part()]), lambda: Node("Handle")))())
                    elif what == 3 and node.kind == "Switch":
                        node.show(rnd.choice((-1, 0, 1, find.ALL, find.INHERITED)))
                    elif what == 4 and len(node.children) > 1:
                        node.put(0, node.take(len(node.children) - 1))
                    elif what == 5 and node.children:  # (one node in two places)
                        node.put(0, rnd.choice(node.children))
                    else:
                        node.touch()
                self.same(one, scene, (seed, step))

    def test_begun_anew_when_too_many_are_known(self):
        scene, one = Node("Separator", [part() for _ in range(3)]), finder()
        many, find.MANY = find.MANY, 2
        try:
            for _ in range(3):
                scene.children[0].touch()
                self.same(one, scene)
        finally:
            find.MANY = many


if __name__ == "__main__":
    unittest.main()
