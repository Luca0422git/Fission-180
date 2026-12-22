# SPDX-License-Identifier: LGPL-2.1-or-later
"""Big meshes written in pieces: read back they are what they were, and they can be stopped."""

import os
import struct
import tempfile
import unittest
import zipfile

import numpy as np

from fission180 import export_big_core as big
from fission180 import mesh_files_core as files

CUBE = np.array([(x, y, z) for z in (0, 2) for x, y in ((0, 0), (3, 0), (3, 1), (0, 1))], float)
SIDES = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
FACETS = np.array([t for a, b, c, d in SIDES for t in ((a, b, c), (a, c, d))])
BODIES = [('Pièce <1> & "x"', CUBE, FACETS), ("Two", CUBE + (10, 0, 0), FACETS)]


def volume(points, facets):
    a, b, c = (points[facets[:, k]] for k in range(3))
    return float((a * np.cross(b, c)).sum() / 6.0)


class BigFiles(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="fission180-big-")
        self.piece, big.PIECE = big.PIECE, 5  # (many pieces of a small mesh)

    def tearDown(self):
        big.PIECE = self.piece

    def at(self, name):
        return os.path.join(self.folder, name)

    def test_3mf(self):
        told = []
        big.write_3mf(self.at("a.3mf"), BODIES, "inch", 1 / 25.4, told.append)
        points, facets, _facts = files.read_3mf(self.at("a.3mf"))
        self.assertEqual(len(facets), 24)
        points = points * 25.4  # (the numbers as the file has them: inches)
        self.assertAlmostEqual(volume(points, facets), 12.0, places=5)
        self.assertAlmostEqual(points[:, 0].max(), 13.0, places=5)
        model = zipfile.ZipFile(self.at("a.3mf")).read("3D/3dmodel.model").decode("utf-8")
        self.assertIn('unit="inch"', model)
        self.assertIn("name='Pièce &lt;1&gt; &amp; \"x\"'", model)
        self.assertEqual(told[-1], 1.0)
        self.assertEqual(told, sorted(told))

    def test_obj(self):
        big.write_obj(self.at("a.obj"), BODIES, 0.1)
        points, facets = files.read_obj(self.at("a.obj"))
        self.assertAlmostEqual(volume(points, facets), 0.012)
        self.assertIn('o Pièce <1> & "x"', open(self.at("a.obj"), encoding="utf-8").read())

    def test_stl(self):
        big.write_stl(self.at("a.stl"), BODIES)
        data = open(self.at("a.stl"), "rb").read()
        self.assertEqual(struct.unpack("<I", data[80:84])[0], 24)
        self.assertEqual(len(data), 84 + 50 * 24)
        self.assertEqual(struct.unpack("<3f", data[84:96]), (0.0, 0.0, -1.0))

    def test_a_stop_goes_through(self):
        def stop(fraction):
            if fraction > 0.3:
                raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            big.write_obj(self.at("b.obj"), BODIES, 1.0, stop)


if __name__ == "__main__":
    unittest.main()
