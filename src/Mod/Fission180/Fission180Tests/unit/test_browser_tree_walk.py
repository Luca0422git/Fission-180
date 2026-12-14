# SPDX-License-Identifier: LGPL-2.1-or-later
"""browser_core.tree_items: the browser's (and the materials list's) walk over a Qt tree
without a QTreeWidgetItemIterator (PySide kept every iterator alive, memory E5-07). It must give
the iterator's order: a parent before its children, top to bottom. Runs without FreeCAD or Qt
(stand-in tree items)."""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import browser_core as core  # noqa: E402


class Item:
    def __init__(self, name):
        self.name = name
        self.kids = []

    def childCount(self):
        return len(self.kids)

    def child(self, j):
        return self.kids[j]


class Tree:
    def __init__(self):
        self.top = []

    def topLevelItemCount(self):
        return len(self.top)

    def topLevelItem(self, i):
        return self.top[i]


def preorder(tree):
    """What QTreeWidgetItemIterator gives (Qt: the next item is the first child, else the
    next sibling, else the parent's next sibling)."""
    out = []

    def visit(item):
        out.append(item.name)
        for kid in item.kids:
            visit(kid)

    for item in tree.top:
        visit(item)
    return out


def random_tree(seed, size):
    rng = random.Random(seed)
    tree = Tree()
    items = []
    for i in range(size):
        item = Item("r%d" % i)
        if items and rng.random() < 0.8:
            rng.choice(items).kids.append(item)
        else:
            tree.top.append(item)
        items.append(item)
    return tree


class TreeWalkTests(unittest.TestCase):
    def test_empty_tree(self):
        self.assertEqual(list(core.tree_items(Tree())), [])

    def test_parent_before_children_top_to_bottom(self):
        tree = Tree()
        a, b, a1, a2, a1x, b1 = (Item(n) for n in ("a", "b", "a1", "a2", "a1x", "b1"))
        a.kids = [a1, a2]
        a1.kids = [a1x]
        b.kids = [b1]
        tree.top = [a, b]
        self.assertEqual(
            [i.name for i in core.tree_items(tree)], ["a", "a1", "a1x", "a2", "b", "b1"]
        )

    def test_same_order_as_the_iterator_on_random_trees(self):
        for seed in range(40):
            tree = random_tree(seed, seed * 7)
            self.assertEqual([i.name for i in core.tree_items(tree)], preorder(tree), seed)

    def test_a_walk_left_early_reads_no_further(self):
        """item_for / row stop at the first match: the walk is lazy."""
        tree = Tree()
        reads = []

        class Counted(Item):
            def childCount(self):
                reads.append(self.name)
                return super().childCount()

        tree.top = [Counted("a"), Counted("b"), Counted("c")]
        walk = core.tree_items(tree)
        self.assertEqual(next(walk).name, "a")
        walk.close()
        self.assertEqual(reads, [])


if __name__ == "__main__":
    unittest.main()
