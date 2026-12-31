# SPDX-License-Identifier: LGPL-2.1-or-later
"""save_picture: the design's picture for Home where FreeCAD makes none (Quest mode, a phone), its numbers and its way
into the file. What it reads from a real 3D view: quest_pages_steps' QP7."""

import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

try:
    import numpy as np
except ImportError:  # (FreeCAD and the CI's Python have numpy)
    np = None

from fission180 import design_save as ds  # noqa: E402
from fission180 import quest_gl, save_picture as sp, versions  # noqa: E402
from fission180.ai import render_core as rc  # noqa: E402
from Fission180Tests.unit.test_design_save import Doc  # noqa: E402

BACK = (42, 42, 42)


def square(z=0.0, colour=(200, 0, 0), size=10.0, **more):
    """A square seen from the top, its middle at 0, 0."""
    s = size / 2.0
    return dict({"points": [(-s, -s, z), (s, -s, z), (s, s, z), (-s, s, z)], "triangles": [(0, 1, 2), (0, 2, 3)],
                 "color": colour}, **more)  # fmt: skip


def look(*meshes, lines=(), before=""):
    found = sp.Look(before)
    found.meshes = [dict(m, triangles=np.array(m["triangles"])) for m in meshes]
    found.lines, found.size, found.background, found.axes = list(lines), 64, BACK, rc.camera("top")
    return found


@unittest.skipIf(np is None, "numpy is not there")
class Numbers(unittest.TestCase):
    def test_triangles_of_coins_list(self):
        self.assertEqual(sp.corners([0, 1, 2, -1, 0, 2, 3, -1]).tolist(), [[0, 1, 2], [0, 2, 3]])
        self.assertIsNone(sp.corners([0, 1, 2, 3, -1]))
        self.assertIsNone(sp.corners([0, 1, 2, 3, -1, 0, 1, -1]))

    def test_pieces_of_coins_lines(self):
        self.assertEqual(sp.pairs([0, 1, 2, -1, 5, 6, -1]).tolist(), [[0, 1], [1, 2], [5, 6]])
        self.assertEqual(sp.pairs([0, 1, 2]).tolist(), [[0, 1], [1, 2]])  # (no -1 at the end)
        for nothing in ([], [-1], [3, -1], [-1, -1]):
            self.assertEqual(len(sp.pairs(nothing)), 0)

    def test_colours(self):
        triangles = np.array([(0, 1, 2), (0, 2, 3), (3, 2, 1)])
        red, blue, green = (1, 0, 0), (0, 0, 1), (0, 1, 0)
        self.assertEqual(sp.colours([red], [2, 1], triangles, 4), (255.0, 0.0, 0.0))
        self.assertEqual(sp.colours([red, red], [2, 1], triangles, 4), (255.0, 0.0, 0.0))
        self.assertEqual(sp.colours([red, blue], [2, 1], triangles, 4)[:, 2].tolist(), [0, 0, 255])  # each face
        self.assertEqual(sp.colours([red, blue, green], None, triangles, 4)[:, 1].tolist(), [0, 0, 255])  # each triangle
        self.assertEqual(sp.colours([red, red, red, blue], None, triangles, 4)[:, 2].tolist(), [0, 0, 255])  # each point
        self.assertEqual(sp.colours([red, blue], None, triangles, 4), (255.0, 0.0, 0.0))  # (fits nothing: the first)
        self.assertEqual(len(sp.colours([], None, triangles, 4)), 3)

    def test_places(self):
        turned = [[0, 1, 0, 0], [-1, 0, 0, 0], [0, 0, 1, 0], [5, 6, 7, 1]]  # (x goes to y, then moved)
        self.assertEqual(sp.placed({"points": [(1, 0, 0)], "place": turned})["points"].tolist(), [[5, 7, 7]])
        self.assertEqual(sp.placed({"points": [(1, 0, 0)]})["points"].tolist(), [[1, 0, 0]])


@unittest.skipIf(np is None, "numpy is not there")
class Drawn(unittest.TestCase):
    def pixels(self, *meshes, **more):
        return np.array(rc.png_pixels(look(*meshes, **more).png()), dtype=float)

    def test_colour_background_and_size(self):
        seen = self.pixels(square())
        self.assertEqual(seen.shape, (64, 64, 3))
        self.assertEqual(tuple(seen[1, 1]), BACK)
        self.assertGreater(seen[32, 32, 0], 120)
        self.assertEqual(tuple(seen[32, 32, 1:]), (0, 0))

    def test_what_is_nearer_covers(self):
        seen = self.pixels(square(5.0, (0, 200, 0), 4.0), square(0.0))
        self.assertGreater(seen[32, 32, 1], 100)
        self.assertGreater(seen[32, 8, 0], 100)

    def test_a_colour_for_each_triangle(self):
        seen = self.pixels(square(colour=np.array([(200, 0, 0), (0, 0, 200)])))
        self.assertGreater(seen[50, 45, 0], 100)
        self.assertGreater(seen[14, 19, 2], 100)

    def test_see_through(self):
        inside, glass = square(0.0, (200, 0, 0), 4.0), square(5.0, (0, 0, 200), transparency=0.5)
        for order in ((inside, glass), (glass, inside)):
            seen = self.pixels(*order)
            self.assertGreater(seen[32, 32, 0], 40)  # (the red one through the blue one)
            self.assertGreater(seen[32, 32, 2], 40)
        only = self.pixels(square(5.0, (0, 0, 200)))
        self.assertLess(self.pixels(glass)[32, 32, 2], only[32, 32, 2])

    def test_edges_and_a_sketch(self):
        frame = {"points": square()["points"], "pairs": [(0, 1), (2, 3)], "color": (255, 255, 255)}
        seen = self.pixels(lines=[frame])
        self.assertGreater(seen.max(), 120)
        self.assertEqual(tuple(seen[32, 32]), BACK)
        hidden = dict(frame, points=[(x * 0.5, y * 0.5, -5.0) for x, y, _z in frame["points"]])
        self.assertTrue((self.pixels(square(), lines=[hidden]) == self.pixels(square())).all())

    def test_the_same_design_the_same_bytes(self):
        self.assertEqual(look(square()).png(), look(square()).png())


class Asked(unittest.TestCase):
    """When a save asks for a picture, and what it does when there is none."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.path = os.path.join(self.folder, "Mine.FCStd")

    def quest(self, on=True):
        patch = mock.patch.dict(quest_gl.STATE, thumbnail_was=True if on else None)
        patch.start()
        self.addCleanup(patch.stop)

    def saved(self, doc, png, path=None):
        """The picture in the file after a save in which `png` was drawn."""
        with mock.patch.object(sp, "_read"), mock.patch.object(sp, "size", return_value=64), \
                mock.patch.object(sp, "_axes", return_value=None), \
                mock.patch.object(sp.Look, "_draw", side_effect=png if isinstance(png, Exception) else [png]):  # fmt: skip
            ds.save(doc, path or self.path).done()
        self.assertTrue(ds.whole(doc.FileName))
        self.assertEqual(ds.damage(doc.FileName), "")
        return versions.thumbnail_bytes(doc.FileName)

    def test_a_pc_leaves_it_to_freecad(self):
        self.quest(False)
        with mock.patch.object(sp.Look, "_draw") as drawn:
            self.assertIsNone(sp.take(Doc(self.path)))
            ds.save(Doc(self.path), self.path).done()
        drawn.assert_not_called()
        self.assertIsNone(versions.thumbnail_bytes(self.path))

    def test_it_is_in_the_file(self):
        self.quest()
        self.assertEqual(self.saved(Doc(self.path), b"PNG one" * 300), b"PNG one" * 300)
        self.assertEqual(self.saved(Doc(self.path, "two"), b"PNG two"), b"PNG two")
        with zipfile.ZipFile(self.path) as archive:
            names = archive.namelist()
        self.assertEqual(names, ["Document.xml", "Box.Shape.brp", sp.ENTRY])  # (FreeCAD reads them in its order)

    def test_the_one_before_stays_when_there_is_no_new_one(self):
        self.quest()
        doc = Doc(self.path)
        self.saved(doc, b"from the PC")
        with mock.patch("fission180.save_picture.warn"):
            self.assertEqual(self.saved(doc, None), b"from the PC")
            self.assertEqual(self.saved(doc, ValueError("no")), b"from the PC")
            self.assertEqual(self.saved(doc, None, os.path.join(self.folder, "Other.FCStd")), b"from the PC")  # Save As

    def test_never_in_the_way_of_a_save(self):
        self.quest()
        with mock.patch("fission180.save_picture.warn") as warned, \
                mock.patch.object(sp, "size", side_effect=RuntimeError("no view")):  # fmt: skip
            ds.save(Doc(self.path), self.path).done()
        self.assertTrue(warned.called)
        self.assertTrue(ds.whole(self.path))
        self.assertIsNone(versions.thumbnail_bytes(self.path))

    def test_a_copy_for_a_person_has_it_too(self):
        self.quest()
        target = os.path.join(self.folder, "Copy.FCStd")
        made = sp.Look()
        with mock.patch.object(sp, "take", return_value=made), mock.patch.object(made, "png", return_value=b"PNG"):
            ds.write_copy(Doc(self.path), target, self.path, picture=True)
            self.assertEqual(versions.thumbnail_bytes(target), b"PNG")
            ds.write_copy(Doc(self.path), target, self.path)  # (a recovery copy: none)
            self.assertIsNone(versions.thumbnail_bytes(target))


if __name__ == "__main__":
    unittest.main()
