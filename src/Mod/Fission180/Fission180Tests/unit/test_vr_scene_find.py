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
    """Its clock goes on by one second each time it is read: know_more takes one step in a picture."""
    one = find.Finder(search, id, ("handle", "on top"), everywhere=("on top",))
    one.clock = itertools.count().__next__
    return one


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

    def known(self, one, scene, most=5000):
        """All quiet pictures until everything is known; each searches one part at most."""
        for pictures in range(most):
            was = one.searched
            if not one.know_more(scene):
                return pictures
            self.assertLessEqual(one.searched, was + 1)
        self.fail("still not everything known")

    def test_known_beforehand(self):
        """Closing a sketch changes every part of the design at once: each was searched whole then, the first time
        (0.12 s in one picture). After some quiet pictures none is."""
        for shown in (0, -1):  # (parts hidden while they were looked at, too)
            scene, one = Node("Separator", [component([part() for _ in range(20)]) for _ in range(12)]), finder()
            parts = [each for group in scene.children for each in group.children[1].children[0].children]
            for each in parts:
                each.children[1].show(shown)
            self.same(one, scene)
            self.assertGreaterEqual(self.known(one, scene), len(parts))
            for each in parts:
                each.children[1].show(0 if shown else -1)
            seen = []
            one.search = lambda node: seen.append(node) or search(node)
            self.same(one, scene)
            self.known(one, scene)
            self.assertEqual([node.kind for node in seen if node.children], [])

    def test_nothing_is_looked_at_twice(self):
        scene, one = Node("Separator", [component([part() for _ in range(20)]) for _ in range(3)]), finder()
        self.same(one, scene)
        self.known(one, scene)
        one.search = lambda node: self.fail("searched again")
        one.key = lambda node: self.fail("walked again")
        for _ in range(3):
            self.assertFalse(one.know_more(scene))

    def test_a_picture_gives_it_a_millisecond(self):
        """The walk to what is not known yet is long in a big design (0.02 s at once): it stops in the middle too."""
        scene, one = Node("Separator", [component([part() for _ in range(20)]) for _ in range(12)]), finder()
        self.same(one, scene)
        for learnt in (False, True):  # (the second walk finds everything known)
            now, reads = [0.0], [0]

            def clock():  # (each step takes a fifth of the time there is)
                reads[0] += 1
                now[0] += find.SPEND_S / 5.0
                return now[0]

            one.clock = clock
            pictures = 0
            while one.know_more(scene):
                self.assertLessEqual(reads[0], 7)
                reads[0] = 0
                pictures += 1
            self.assertGreater(pictures, 12 * 20 / 7)
            if not learnt:
                scene.touch()
                self.same(one, scene)
                searched = one.searched
        self.assertEqual(one.searched, searched)

    def test_known_beforehand_while_the_scene_changes(self):
        """Whatever changes between two quiet pictures: what is found stays what a search of it all finds."""
        for seed in range(30):
            rnd = random.Random(seed)
            scene, one = Node("Separator", [component([part() for _ in range(rnd.randint(0, 24))]) for _ in range(20)]), finder()
            self.same(one, scene)
            for step in range(40):
                for _ in range(rnd.randint(0, 9)):
                    one.know_more(scene)
                node = rnd.choice([n for n in everything(scene) if n.children])
                what = rnd.randint(0, 3)
                if what == 0:
                    node.take(rnd.randrange(len(node.children)))
                elif what == 1:
                    node.put(0, part())
                elif what == 2 and node.kind == "Switch":
                    node.show(rnd.choice((-1, 0, find.ALL)))
                else:
                    node.touch()
                if rnd.random() < 0.5:  # (a picture in which it changed again before anything was looked for)
                    one.know_more(scene)
                self.same(one, scene, (seed, step))

    def test_the_scene_changed_since_it_was_looked_at(self):
        """The ways down noted then lead elsewhere now, or nowhere (Coin does not forgive a child that is not there):
        nothing is looked into until the scene has been searched again."""
        scene, one = Node("Separator", [part() for _ in range(40)]), finder()
        self.same(one, scene)
        self.assertTrue(one.know_more(scene))
        for _ in range(39):
            scene.take(0)
        was = dict(one.branches)
        self.assertFalse(one.know_more(scene))
        self.assertEqual(one.branches, was)
        self.same(one, scene)
        self.known(one, scene)
        self.same(one, scene)

    def test_another_design_is_known_beforehand_too(self):
        """One opened, or switched to, while VR runs; the first one is still known when it comes back."""
        first, second = (Node("Separator", [part() for _ in range(40)]) for _ in range(2))
        one, seen = finder(), []
        for scene in (first, second):
            self.same(one, scene)
            self.assertGreaterEqual(self.known(one, scene), 40)
        one.search = lambda node: seen.append(node) or search(node)
        for scene in (second, first):
            for each in scene.children:
                each.children[1].show(-1)
            self.same(one, scene)
        self.assertEqual([node.kind for node in seen if node.children], [])

    def test_what_changes_without_a_word_is_looked_at_once(self):
        """VR sizes the joints' origins in each picture with the notices off: the node has a new id, those above it do
        not know. It never counts as known, and was looked at again in every picture for ever."""
        hidden = Node("Switch", [Node("Scale")], which=-1)
        listed = [Node("Scale") for _ in range(20)]
        scene, one = Node("Separator", [hidden] + listed + [part() for _ in range(5)]), finder()
        self.same(one, scene)
        for _ in range(200):
            for node in hidden.children + listed:
                node.id = next(IDS)
            if not one.know_more(scene):
                break
        else:
            self.fail("never at an end")
        for _ in range(3):
            listed[0].id = next(IDS)
            self.assertFalse(one.know_more(scene))
        self.same(one, scene)

    def test_what_is_taken_out_without_a_word(self):
        scene, one = Node("Separator", [part() for _ in range(40)]), finder()
        self.same(one, scene)
        self.assertTrue(one.know_more(scene))
        del scene.children[10:]  # (no new id)
        self.known(one, scene)

    def test_a_very_big_design_is_not_known_beforehand(self):
        """It would only be forgotten (MANY), and learnt again, for ever."""
        scene, one = Node("Separator", [part() for _ in range(40)]), finder()
        many, find.MANY = find.MANY, 60
        try:
            self.same(one, scene)
            self.known(one, scene)
            self.assertLess(len(one.branches), 60)
        finally:
            find.MANY = many

    def test_what_holds_nothing_takes_no_room(self):
        scene, one = Node("Separator", [part() for _ in range(40)]), finder()
        found = one.find(scene)
        self.known(one, scene)
        empty = [branch.found for branch in one.branches.values() if not any(branch.found.values())]
        self.assertGreater(len(empty), 20)
        self.assertEqual(len({id(each) for each in empty}), 1)
        for ways in found.values():  # (what find() gave belongs to who asked)
            ways.append("changed")
        self.assertFalse(any(empty[0].values()))
        self.same(one, scene)

    def test_what_went_is_forgotten(self):
        """A long time in VR: designs closed, parts taken out. What is known does not grow for ever (50000 branches
        known: all begun anew, a search of the whole design in one picture)."""
        one, many, find.MANY = finder(), find.MANY, 2000
        try:
            for _ in range(20):
                scene = Node("Separator", [part() for _ in range(60)])
                self.same(one, scene)
                self.known(one, scene)
                self.assertLess(len(one.branches), 1000)
        finally:
            find.MANY = many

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
