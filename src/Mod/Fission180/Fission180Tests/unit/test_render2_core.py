# SPDX-License-Identifier: LGPL-2.1-or-later
"""The arithmetic of the RENDER workspace's second version (docs/fission180/dev/briefs/track-f2.md): the
passes of the picture in the 3D view, the patterns' heights and the scene file's nodes for them. With the
renderer: headless/render2_check.py."""

import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as tree

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import numpy as np  # noqa: E402

from fission180 import appearance_textures as textures  # noqa: E402
from fission180 import render_core as core  # noqa: E402
from fission180 import render_images as images  # noqa: E402
from fission180 import render_relief as reliefs  # noqa: E402


class Passes(unittest.TestCase):
    def all_of(self, setup, per_path, limit=640):
        done, passes = 0, []
        while True:
            count = core.next_pass(done, setup, per_path, limit)
            if not count:
                return passes
            passes.append(count)
            done += count
            self.assertLess(len(passes), 2000)

    def test_they_double_and_end_exactly(self):
        self.assertEqual(self.all_of(0.5, 0.001), [4, 4, 8, 16, 32, 64, 128, 256, 128])
        for limit in (1, 3, 50, 640):
            self.assertEqual(sum(self.all_of(0.5, 0.01, limit)), limit)

    def test_no_pass_keeps_a_person_waiting(self):
        for setup, per_path in ((0.3, 0.05), (20.0, 0.2), (0.3, 9.0)):
            for count in self.all_of(setup, per_path):
                self.assertLessEqual((count - 1) * per_path, max(4.0, 4.0 * setup))

    def test_the_fineness_in_words(self):
        said = [core.fineness(n) for n in (0, 47, 48, 160, 639, 640)]
        self.assertEqual(said, ["rough", "rough", "as fine as Draft"] + ["as fine as Standard"] * 2 + ["as fine as Final"])

    def test_a_big_view_is_made_smaller_in_its_shape(self):
        self.assertEqual(core.live_size(1200, 800), (1200, 800))
        width, height = core.live_size(3840, 2160)
        self.assertLessEqual(width * height, core.LIVE_AREA)
        self.assertGreater(width * height, 0.98 * core.LIVE_AREA)
        self.assertAlmostEqual(width / height, 16 / 9, 2)


class Heights(unittest.TestCase):
    def test_every_relief_is_a_pattern_and_repeats_without_a_seam(self):
        self.assertEqual(set(reliefs.MAKERS), set(reliefs.RELIEFS))
        for name in reliefs.names():
            self.assertTrue(textures.exists(name), name)
            h = reliefs.heights(name, 512)
            self.assertGreater(float(h.max()) - float(h.min()), 0.5, name)
            for axis in (0, 1):  # (from the last row to the first no bigger a step than elsewhere)
                steps = np.abs(np.diff(h, axis=axis))
                seam = np.abs(np.take(h, 0, axis) - np.take(h, -1, axis))
                self.assertLessEqual(float(seam.mean()), 2.5 * float(steps.mean(axis=1 - axis).max()) + 1e-6, name)

    def test_what_is_drawn_dark_is_deep(self):
        for name in ("knurl", "leather", "leather_coarse", "mesh", "foam", "speckle"):
            drawn = np.array(textures._values(name, 128)).reshape(128, 128)
            got = np.corrcoef(drawn.ravel(), reliefs.heights(name, 128).ravel())[0, 1]
            self.assertGreater(got, 0.7, name)

    def test_the_knurl_has_grooves_of_90_degrees(self):
        size, tile = 2048, textures.tile_mm("knurl")
        h = reliefs.heights("knurl", size).astype(float) * reliefs.RELIEFS["knurl"][0]
        dy, dx = np.gradient(h, tile / size)
        slope = np.degrees(np.arctan(np.hypot(dx, dy)))
        self.assertAlmostEqual(float(np.median(slope)), 45.0, delta=0.2)

    def test_the_grid_is_the_pattern_s_own(self):
        u, v = reliefs._grid(16)
        own = textures.Lattice(5, 7, 3)
        want = [[own.at(u[r, c], v[r, c]) for c in range(16)] for r in range(16)]
        np.testing.assert_allclose(reliefs._lattice(5, 7, 3, u, v), want, atol=1e-12)

    def test_a_wood_keeps_the_rings_the_view_draws(self):
        for name in reliefs.WOODS:
            drawn = np.array(textures._values(name, 128)).reshape(128, 128)
            self.assertGreater(np.corrcoef(drawn.ravel(), reliefs.grain(name, 128).ravel())[0, 1], 0.6, name)
        self.assertIsNone(reliefs.grain("knurl"))

    def test_a_height_file_keeps_small_differences(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "h.exr")
            values = 0.9 + np.arange(40 * 30).reshape(40, 30) * 1e-6
            images.write_exr(path, values, whole=True)
            with open(path, "rb") as handle:
                data = handle.read()
            self.assertIn(b"Y\0\x02\0\0\0", data)  # (one channel, 32 bit)


class Nodes(unittest.TestCase):
    def scene(self, **relief):
        made = core.material({"color": (0.5, 0.5, 0.5), "shininess": 0.5, "group": "Metal"})
        made["relief"] = dict(
            {"file": "h.exr", "turns": None, "depth": 0.6, "duller": 0.0, "stretch": 0.0, "lacquer": False}, **relief
        )
        scene = core.Scene((0, 0, 0), (30, 40, 0))  # (reach 25: 1 mm is 0.04 of the scene)
        scene.add_material("look0", made)
        corners = [(0, 0, 0), (10, 0, 0), (0, 10, 0)]
        scene.add_mesh(corners, [(0, 1, 2)], None, "look0", [(0, 0), (0.5, 0), (0, 0.5)])
        return tree.fromstring(scene.model_text())

    def test_the_depth_is_in_millimetres(self):
        root = self.scene()
        self.assertAlmostEqual(float(root.find("shader/bump").get("distance")), 0.6 / 25.0)
        self.assertIsNone(root.find("shader/tangent"))

    def test_brushed_metal_knows_where_across_is(self):
        root = self.scene(stretch=0.8, turns="t.exr", duller=0.2)
        self.assertEqual(root.find("shader/principled_bsdf").get("anisotropic"), "0.8")
        got = np.array(root.find("state/mesh").get("tangent").split(), float).reshape(-1, 3)
        np.testing.assert_allclose(got, [(0, 1, 0)] * 3)
        self.assertEqual(len(root.findall("shader/image_texture")), 2)

    def test_across_strokes_of_a_turned_and_a_mirrored_pattern(self):
        corners, triangle = [(0, 0, 0), (10, 0, 0), (0, 10, 0)], [(0, 1, 2)]
        turned = core.across_strokes(corners, triangle, [(0, 0), (0, 0.5), (-0.5, 0)])
        np.testing.assert_allclose(turned, [(1, 0, 0)] * 3)
        mirrored = core.across_strokes(corners, triangle, [(0, 0), (-0.5, 0), (0, 0.5)])
        np.testing.assert_allclose(mirrored, [(0, 1, 0)] * 3)
        flat = core.across_strokes(corners, triangle, [(0, 0)] * 3)
        self.assertTrue(np.isfinite(flat).all())

    def test_the_bodies_in_a_file_of_their_own(self):
        scene = core.Scene((0, 0, 0), (1, 1, 1))
        scene.add_material("red", core.material({"color": (1, 0, 0), "shininess": 0.2}))
        scene.add_mesh([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)], None, "red")
        camera = core.Camera("orthographic", (0, 0, 9), (0, 0, -1), (0, 1, 0), 2.0)
        short = tree.fromstring(scene.text(camera, (64, 48), core.settings({"ground": False}), 16, model_file="m.xml"))
        self.assertEqual(short.find("include").get("src"), "m.xml")
        self.assertFalse([s for s in short.findall("state") if s.find("mesh") is not None])
        self.assertEqual(short.find("integrator").get("use_adaptive_sampling"), "false")
        model = tree.fromstring(scene.model_text())
        self.assertEqual([s.get("name") for s in model.findall("shader")], ["red"])
        self.assertIsNotNone(model.find("state/mesh"))


if __name__ == "__main__":
    unittest.main()
