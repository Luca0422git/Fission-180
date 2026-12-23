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
from fission180 import render_light as light  # noqa: E402
from fission180 import render_relief as reliefs  # noqa: E402
from fission180 import render_turntable_core as table  # noqa: E402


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
            for count in self.all_of(setup, per_path)[1:]:  # (the first takes four paths, whatever they cost)
                self.assertLessEqual((count - 1) * per_path, max(4.0, 2.5 * setup))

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


class Lamps(unittest.TestCase):
    def test_a_rectangle_s_share(self):
        """Hand numbers: endless it fills all; far away its area over pi d2 (the view factor's limits);
        a square as wide as it is far away: 0.2394 (Howell's catalogue, element to parallel rectangle, a/c =
        b/c = 0.5: 4 x 0.0599)."""
        self.assertAlmostEqual(light.rectangle_share(1e6, 1e6, 1.0), 1.0, 4)
        self.assertAlmostEqual(light.rectangle_share(1.0, 2.0, 1000.0) / (2.0 / np.pi / 1e6), 1.0, 4)
        n = 400  # (and as a sum over the panel)
        x, y = np.meshgrid((np.arange(n) + 0.5) / n - 0.5, (np.arange(n) + 0.5) / n - 0.5)
        self.assertAlmostEqual(light.rectangle_share(1, 1, 1), float((1 / (x * x + y * y + 1) ** 2).mean() / np.pi), 5)

    def test_what_a_lamp_may_be(self):
        for wrong in ({"kind": "sun"}, {"distance": 0}, {"brightness": -1}, {"brightness": float("nan")}, {"at": [1, 2]},
                      {"at": "here"}, {"angle": 180}, {"color": "white"}, {"watts": 3}):  # fmt: skip
            with self.assertRaises(core.RenderError):
                light.lamp(wrong)
        with self.assertRaises(core.RenderError):
            core.changed({}, {"lamps": [{}] * 25})

    def test_names_are_their_own(self):
        made = light.lamps([{}, {}, {"kind": "spot"}, {"name": "Soft Box 2"}])
        self.assertEqual([m["name"] for m in made], ["Soft Box", "Soft Box 2", "Spot", "Soft Box 3"])

    def test_where_it_stands(self):
        for azimuth, elevation, want in ((0, 0, (0, -10, 0)), (90, 0, (10, 0, 0)), (180, 0, (0, 10, 0)), (30, 90, (0, 0, 10))):
            place, shines, side, up = light.frame(light.lamp({"azimuth": azimuth, "elevation": elevation, "distance": 10}))
            np.testing.assert_allclose(place, want, atol=1e-9)
            np.testing.assert_allclose(shines * 10, -np.array(want), atol=1e-9)
            np.testing.assert_allclose(np.cross(side, up), -shines, atol=1e-9)

    def test_a_design_without_lamps_shares_nothing(self):
        core.settings()["lamps"].append({})
        core.settings()["picture"]["name"] = "x"
        self.assertEqual((core.settings()["lamps"], core.settings()["picture"]), ([], {}))


class Surroundings(unittest.TestCase):
    def test_smaller_loses_no_light(self):
        rng = np.random.RandomState(3)
        pixels = rng.rand(37, 91, 3).astype(np.float32)
        for shape in ((10, 20), (37, 91), (60, 200), (1, 1)):
            out = light.resized(pixels, *shape)
            self.assertEqual(out.shape, shape + (3,))
            self.assertAlmostEqual(float(out.mean()), float(pixels.mean()), 5)

    def test_every_shape_of_picture(self):
        for height, width in ((64, 128), (40, 400), (90, 120), (200, 80), (2, 2), (30, 57)):
            for ordinary in (False, True):
                around, show = light.surroundings(np.full((height, width, 3), 0.25, np.float32), ordinary)
                self.assertEqual(around.shape[1], 2 * around.shape[0], (height, width))
                self.assertAlmostEqual(images.ground_light(around), 1.0, 3)
                self.assertAlmostEqual(show, 0.25 if ordinary else 1.0, 2)  # (white paper is white; a photo as it is)

    def test_a_photo_stands_behind_the_design_and_mirrored_in_front(self):
        photo = np.full((90, 120, 3), 0.2, np.float32)
        photo[:, :30] = (0.9, 0.0, 0.0)  # (red at its left)
        around, _show = light.surroundings(photo)
        middle = around[around.shape[0] // 2]
        wide = len(middle)
        self.assertGreater(middle[2][0], 5 * middle[2][1])  # (its left edge is at -X)
        self.assertGreater(middle[-3][0], 5 * middle[-3][1])  # (and so is the mirror image's: no edge)
        self.assertLess(middle[wide // 2][0], 1.5 * middle[wide // 2][1])
        np.testing.assert_allclose(around, around[:, ::-1], atol=1e-3)

    def test_no_light_no_picture_no_sense(self):
        for wrong in (np.zeros((10, 20, 3)), np.ones((1, 9, 3))):
            with self.assertRaises(images.PictureError):
                light.surroundings(wrong)
        odd = np.ones((16, 32, 3), np.float32)
        odd[3, 3], odd[4, 4], odd[5, 5] = np.nan, np.inf, -4.0
        self.assertTrue(np.isfinite(light.surroundings(odd)[0]).all())
        for wrong in (b"", b"#?RADIANCE\n\n", b"#?RADIANCE\n\n-Y 9 +X 9\n1234", b"GIF89a", b"#?RADIANCE\n\n+X 3 -Y 3\n" + b"1" * 36):
            with self.assertRaises(images.PictureError):
                light.read_hdr(wrong)

    def test_a_flat_hdr_file(self):
        """Not packed: red 0.5 (128/256 x 2^0), and black."""
        data = b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 1 +X 2\n" + bytes((128, 0, 0, 128, 0, 0, 0, 0))
        got = light.read_hdr(data)
        self.assertEqual(got.shape, (1, 2, 3))
        self.assertAlmostEqual(float(got[0, 0, 0]), 0.5, 2)
        self.assertEqual(float(got[0, 1].max()), 0.0)


class Focus(unittest.TestCase):
    camera = core.Camera("perspective", (0, -400, 0), (0, 1, 0), (0, 0, 1), core.field_of_view(50.0))

    def test_the_opening_is_length_over_number(self):
        scene = core.settings({"blur": True, "f_number": 2.0, "focus": [5, 100, 7]})
        radius, away = core.lens(self.camera, scene, (0, 0, 0))
        self.assertAlmostEqual(radius, 12.5)
        self.assertAlmostEqual(away, 500.0)
        self.assertIsNone(core.lens(self.camera, core.settings({"focus": [0, 0, 0]}), (0, 0, 0)))

    def test_points(self):
        self.assertEqual(core.changed({}, {"focus": (1, 2, 3)})["focus"], [1.0, 2.0, 3.0])
        self.assertEqual(core.changed({}, {"focus": None})["focus"], [])
        for wrong in ([1, 2], "abc", [1, 2, float("nan")], 5):
            with self.assertRaises(core.RenderError):
                core.changed({}, {"focus": wrong})

    def test_a_disc_keeps_the_light(self):
        picture = np.zeros((41, 61, 3), np.float32)
        picture[20, 30] = 1.0
        out = images.out_of_focus(picture, 5.0)
        self.assertEqual(out.shape, (31, 51, 3))
        self.assertAlmostEqual(float(out[..., 0].sum()), 1.0, 4)
        self.assertAlmostEqual(float(out[15, 25, 0]), 1 / (np.pi * 25), 2)
        self.assertLess(float(out[15, 32, 0]), 1e-6)


class Turning(unittest.TestCase):
    def test_round_the_other_way(self):
        """The camera and the lamps gone round by -90 see the design as they would see it turned by +90."""
        camera = core.Camera("perspective", (30, -100, 40), (-0.2, 1.0, -0.3), (0, 0, 1), 0.6)
        lamp = light.lamp({"at": [4, 5, 6], "azimuth": 30, "elevation": 20, "distance": 50})
        scene = core.settings({"lamps": [lamp], "rotation": 10, "blur": True, "focus": [1, 2, 3]})
        middle = np.array([10.0, 20.0, 5.0])
        turned, seen = table.turned(camera, scene, middle, 90.0)
        quarter = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]])  # (the design, turned by +90)
        points = np.random.RandomState(2).rand(20, 3) * 30
        really = (points - middle) @ quarter.T + middle
        np.testing.assert_allclose(turned.project(points, 300, 200), camera.project(really, 300, 200), atol=1e-6)
        here, there = light.frame(seen["lamps"][0])[0], light.frame(lamp)[0]
        np.testing.assert_allclose((here - middle) @ quarter.T + middle, there, atol=1e-6)
        self.assertEqual(seen["rotation"], -80.0)
        self.assertEqual((scene["rotation"], scene["lamps"][0]["azimuth"]), (10.0, 30.0))  # (its own untouched)

    def test_times_in_words(self):
        said = [table.in_words(s) for s in (0.2, 1.2, 7, 43, 89, 100, 60 * 89, 3600 * 1.5, 3600 * 2, 3600 * 5.17)]
        self.assertEqual(said, ["1 second", "1 second", "7 seconds", "45 seconds", "90 seconds", "2 minutes", "89 minutes",
                                "1 hour 30 minutes", "2 hours", "5 hours 10 minutes"])  # fmt: skip


class DamagedAndHuge(unittest.TestCase):
    """A person's picture is as big and as broken as it likes (2026-12-23, track F's second check)."""

    @staticmethod
    def hdr(width, height, head=b"#?RADIANCE\n\n", size=None):
        row = np.tile(np.array([[128, 64, 32, 129]], np.uint8), (width, 1)).tobytes()
        return head + (size or b"-Y %d +X %d\n" % (height, width)) + row * height

    def test_a_big_one_is_made_small_and_loses_no_light(self):
        random = np.random.default_rng(1)
        whole = random.random((900, 1700, 3), dtype=np.float32)
        shrunk = images.Shrunk(900, 1700, 400)
        for first in range(0, 900, 37):
            shrunk.add(whole[first : first + 37])
        small = shrunk.picture()
        self.assertLessEqual(max(small.shape[:2]), 400)
        np.testing.assert_allclose(small.mean(axis=(0, 1), dtype=float), whole.mean(axis=(0, 1), dtype=float), rtol=1e-5)
        np.testing.assert_allclose(small[0].mean(axis=0), whole[:3].mean(axis=(0, 1)), rtol=1e-5)

    def test_headers(self):
        right = light.read_hdr(self.hdr(64, 32))
        self.assertEqual(right.shape, (32, 64, 3))
        np.testing.assert_allclose(right[0, 0], (128.5 / 128, 64.5 / 128, 32.5 / 128), rtol=1e-6)
        for head in (b"#?RADIANCE\nEXPOSURE=1.0.0\n\n", b"#?RADIANCE\nEXPOSURE=0\n\n"):
            np.testing.assert_allclose(light.read_hdr(self.hdr(64, 32, head)), right)
        np.testing.assert_allclose(light.read_hdr(self.hdr(64, 32, b"#?RADIANCE\nEXPOSURE=2\n\n")), right / 2.0)
        windows = self.hdr(64, 32, b"#?RADIANCE\r\n\r\n", b"-Y 32 +X 64\r\n")
        np.testing.assert_allclose(light.read_hdr(windows), right)
        for size, word in ((b"rubbish\n", "damaged"), (b"+X 64 -Y 32\n", "side"), (b"-Y 900 +X 64\n", "cut off")):
            with self.assertRaisesRegex(images.PictureError, word):
                light.read_hdr(self.hdr(64, 32, size=size))


if __name__ == "__main__":
    unittest.main()
