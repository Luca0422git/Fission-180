# SPDX-License-Identifier: LGPL-2.1-or-later
"""shape_checks.volume: a shape's Volume kept for the last few shapes (the Hole dialog's
"misses the part" check after every preview, sweep S06-02). Runs without FreeCAD (stand-in
shapes that count how often their volume is computed)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import shape_checks  # noqa: E402


class Shape:
    """A stand-in: `tshape` and `orientation` play OpenCASCADE's identity (hashCode ignores
    the orientation, isEqual does not)."""

    def __init__(self, tshape, volume, orientation="Forward", hash_fails=False):
        self.tshape, self.orientation, self._volume = tshape, orientation, volume
        self.hash_fails = hash_fails
        self.ShapeType = "Solid"
        self.reads = 0

    def hashCode(self):
        if self.hash_fails:
            raise RuntimeError("no hash")
        return hash(self.tshape) & 0x7FFFFFFF

    def isEqual(self, other):
        return self.tshape is other.tshape and self.orientation == other.orientation

    @property
    def Volume(self):
        self.reads += 1
        return self._volume if self.orientation == "Forward" else -self._volume


class VolumeTests(unittest.TestCase):
    def setUp(self):
        shape_checks._VOLUMES.clear()

    def test_the_same_shape_is_measured_once(self):
        part = object()
        a, b = Shape(part, 12.5), Shape(part, 12.5)  # two reads of one object's Shape
        self.assertEqual(shape_checks.volume(a), 12.5)
        self.assertEqual(shape_checks.volume(b), 12.5)
        self.assertEqual((a.reads, b.reads), (1, 0))

    def test_a_reversed_shape_is_measured_again(self):
        part = object()
        self.assertEqual(shape_checks.volume(Shape(part, 3.0)), 3.0)
        flipped = Shape(part, 3.0, orientation="Reversed")
        self.assertEqual(shape_checks.volume(flipped), -3.0)
        self.assertEqual(flipped.reads, 1)

    def test_another_shape_is_measured(self):
        self.assertEqual(shape_checks.volume(Shape(object(), 1.0)), 1.0)
        other = Shape(object(), 2.0)
        self.assertEqual(shape_checks.volume(other), 2.0)
        self.assertEqual(other.reads, 1)

    def test_keeps_the_last_eight(self):
        shapes = [Shape(object(), float(i)) for i in range(10)]
        for s in shapes:
            shape_checks.volume(s)
        self.assertEqual(len(shape_checks._VOLUMES), shape_checks._KEEP_VOLUMES)
        shape_checks.volume(shapes[0])  # the oldest went
        shape_checks.volume(shapes[9])  # the newest stayed
        self.assertEqual((shapes[0].reads, shapes[9].reads), (2, 1))

    def test_a_shape_without_a_hash_is_measured_each_time(self):
        s = Shape(object(), 4.0, hash_fails=True)
        self.assertEqual(shape_checks.volume(s), 4.0)
        self.assertEqual(shape_checks.volume(s), 4.0)
        self.assertEqual(s.reads, 2)


if __name__ == "__main__":
    unittest.main()
