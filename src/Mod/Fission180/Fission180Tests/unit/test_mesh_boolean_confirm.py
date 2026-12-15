# SPDX-License-Identifier: LGPL-2.1-or-later
"""Mesh Combine checks a result "as if nothing was done" with another facet order
(fission180/mesh.py _boolean, _did_nothing): FreeCAD's mesh booleans once gave a closed,
uncut body for a Cut (CI 2026-12-15: mesh_boolean_check, Cut 1000 for 880), and their answer
for the same facets varies between runs. Stand-in meshes, no FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import mesh  # noqa: E402


class Box:
    def __init__(self, lo, hi):
        self.XMin, self.YMin, self.ZMin = lo
        self.XMax, self.YMax, self.ZMax = hi


class FakeMesh:
    """A closed (or open) mesh of a given volume; its booleans answer from a shared queue."""

    def __init__(self, volume, box=((0, 0, 0), (10, 10, 10)), solid=True, facets=12, answers=None):
        self.Volume = volume
        self.BoundBox = Box(*box)
        self.CountFacets = facets
        self._solid = solid
        self.answers = answers if answers is not None else []
        self.calls = []

    def isSolid(self):
        return self._solid

    def _next(self, what):
        self.calls.append(what)
        return self.answers.pop(0)

    def difference(self, other):
        return self._next("Cut")

    def unite(self, other):
        return self._next("Join")

    def intersect(self, other):
        return self._next("Intersect")


def closed(volume):
    return FakeMesh(volume)


def empty():
    return FakeMesh(0.0, facets=0)


def opened(volume):
    return FakeMesh(volume, solid=False)


class BooleanConfirm(unittest.TestCase):
    def setUp(self):
        self._contact, self._reordered = mesh._contact, mesh._reordered
        mesh._contact = lambda a, b: None
        mesh._reordered = lambda m, k: m  # (the same stand-in: its queue gives the next answer)
        self.answers = []
        self.cube = FakeMesh(1000.0, answers=self.answers)
        self.bar = FakeMesh(360.0, box=((5, 2, 2), (15, 8, 8)), answers=self.answers)

    def tearDown(self):
        mesh._contact, mesh._reordered = self._contact, self._reordered

    def calls(self):
        return len(self.cube.calls) + len(self.bar.calls)

    def test_cut_left_whole_is_computed_again(self):
        self.answers += [closed(1000.0), closed(880.0)]
        self.assertEqual(mesh._boolean(self.cube, self.bar, "Cut").Volume, 880.0)
        self.assertEqual(self.calls(), 2)

    def test_a_real_nothing_is_kept_when_another_order_agrees(self):
        self.answers += [closed(1000.0), closed(1000.0)]
        self.assertEqual(mesh._boolean(self.cube, self.bar, "Cut").Volume, 1000.0)
        self.assertEqual(self.calls(), 2)

    def test_bodies_apart_need_no_second_order(self):
        far = FakeMesh(360.0, box=((50, 50, 50), (60, 60, 60)), answers=self.answers)
        self.answers += [closed(1000.0)]
        self.assertEqual(mesh._boolean(self.cube, far, "Cut").Volume, 1000.0)
        self.assertEqual(len(self.cube.calls) + len(far.calls), 1)

    def test_empty_intersect_is_computed_again(self):
        self.answers += [empty(), closed(180.0)]
        self.assertEqual(mesh._boolean(self.cube, self.bar, "Intersect").Volume, 180.0)

    def test_join_of_both_volumes_is_computed_again(self):
        self.answers += [closed(1360.0), closed(1180.0)]
        self.assertEqual(mesh._boolean(self.cube, self.bar, "Join").Volume, 1180.0)

    def test_a_changed_result_is_taken_at_once(self):
        self.answers += [closed(880.0)]
        self.assertEqual(mesh._boolean(self.cube, self.bar, "Cut").Volume, 880.0)
        self.assertEqual(self.calls(), 1)

    def test_nothing_then_only_open_results_keeps_the_first_as_before(self):
        self.answers += [closed(1000.0)] + [opened(900.0)] * (mesh.BOOLEAN_TRIES - 1)
        self.assertEqual(mesh._boolean(self.cube, self.bar, "Cut").Volume, 1000.0)
        self.assertEqual(self.calls(), mesh.BOOLEAN_TRIES)

    def test_did_nothing_never_raises(self):
        self.assertFalse(mesh._did_nothing(object(), self.cube, self.bar, "Cut"))
        self.assertFalse(mesh._boxes_meet(object(), self.bar))


if __name__ == "__main__":
    unittest.main()
