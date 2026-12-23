# SPDX-License-Identifier: LGPL-2.1-or-later
"""The RENDER workspace's arithmetic (fission180/render_core.py): settings, materials, the camera, the
scene file, the renderer's words. The renderer itself: headless/render_check.py."""

import math
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as tree

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import numpy as np  # noqa: E402

from fission180 import render_core as core  # noqa: E402

CUBE = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], dtype=float)
CUBE_TRIANGLES = np.array(
    [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1]]
    + [[2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
)


class SceneSettings(unittest.TestCase):
    def test_what_is_stored_and_no_sense_is_the_default(self):
        got = core.settings({"environment": "moon", "exposure": 1, "gone": 4, "rotation": "x"})
        self.assertEqual(got, dict(core.settings(), exposure=1.0))

    def test_the_defaults_are_not_shared(self):
        core.settings()["color"][0] = 0.0
        self.assertEqual(core.settings()["color"], [1.0, 1.0, 1.0])

    def test_colors(self):
        self.assertEqual(core.changed({}, {"color": "#ff0080"})["color"], [1.0, 0.0, 128 / 255.0])
        self.assertEqual(core.changed({}, {"color": (0, 0.5, 1)})["color"], [0.0, 0.5, 1.0])
        for wrong in ("white", "#fff", [1, 2, 3], [1, 1], None, 5):
            with self.assertRaises(core.RenderError):
                core.changed({}, {"color": wrong})

    def test_a_refusal_changes_nothing_and_says_what_is_allowed(self):
        now = core.settings()
        with self.assertRaises(core.RenderError) as caught:
            core.changed(now, {"exposure": 2, "brightness": float("nan")})
        self.assertIn("between 0 and 1000 %", str(caught.exception))
        self.assertEqual(now, core.settings())

    def test_every_setting_has_a_name(self):
        self.assertEqual(set(core.NAMES), set(core.DEFAULTS))
        self.assertEqual(set(core.LIMITS), set(core.UNITS))


class PictureSize(unittest.TestCase):
    def test_limits(self):
        self.assertEqual(core.picture_size("640", 480.4), (640, 480))
        for size in ((15, 100), (8001, 100), (8000, 8000), ("a", 1), (float("inf"), 1)):
            with self.assertRaises(core.RenderError):
                core.picture_size(*size)

    def test_the_shape_gives_the_height(self):
        self.assertEqual(core.height_for(1920, "16:9"), 1080)
        self.assertEqual(core.height_for(1000, "2:3"), 1500)
        self.assertEqual(core.height_for(1000, "view", (800, 400)), 500)


class Materials(unittest.TestCase):
    def test_kinds(self):
        def of(**look):
            return core.material(dict({"color": (0.5, 0.5, 0.5), "shininess": 0.9}, **look))

        self.assertEqual(of(group="Metal", key="chrome")["metallic"], 1.0)
        self.assertEqual(of(group="Metal", key="steel_rusty")["metallic"], 0.0)
        self.assertEqual(of(group="Paint")["coat"], 1.0)
        self.assertEqual(of(group="Paint", shininess=0.1)["coat"], 0.0)
        glass = of(group="Glass", transparency=0.8)
        self.assertEqual((glass["transmission"], glass["ior"], glass["roughness"]), (1.0, 1.52, 0.0))
        self.assertGreater(of(group="Glass", transparency=0.8, shininess=0.3)["roughness"], 0.2)
        wax = of(group="Other", transparency=0.15)
        self.assertTrue(0.2 < wax["transmission"] < 0.5, "wax is no glass: %s" % wax["transmission"])
        self.assertEqual(of(group="Other", transparency=0.55)["transmission"], 1.0)
        self.assertGreater(of(emissive=1.0)["glow"], 0.0)

    def test_colours_are_light_not_screen_numbers(self):
        got = core.material({"color": (0.5, 0.0, 1.0), "shininess": 0.0})["color"]
        self.assertAlmostEqual(got[0], 0.21404, 4)
        self.assertEqual([round(c, 6) for c in got[1:]], [0.0, 1.0])

    def test_shinier_is_smoother(self):
        rough = [core.roughness(s / 10.0) for s in range(11)]
        self.assertEqual(rough, sorted(rough, reverse=True))
        self.assertLess(rough[-1], 0.03)


class Cameras(unittest.TestCase):
    def test_project(self):
        flat = core.Camera("orthographic", (0, -10, 0), (0, 1, 0), (0, 0, 1), 4.0)
        got = flat.project([(0, 0, 0), (2, 5, 0), (0, 0, 2)], 200, 100)
        np.testing.assert_allclose(got, [(100, 50), (150, 50), (100, 0)])
        deep = core.Camera("perspective", (0, -10, 0), (0, 1, 0), (0, 0, 1), math.radians(90))
        got = deep.project([(0, 0, 0), (10, 0, 0), (10, 10, 0)], 200, 100)
        np.testing.assert_allclose(got, [(100, 50), (150, 50), (125, 50)])

    def test_where_a_pixel_looks(self):
        """The other way round of project: a point far along a pixel's direction is in it."""
        for kind, extent in (("perspective", 0.7), ("orthographic", 20.0)):
            camera = core.Camera(kind, (3.0, -40.0, 9.0), (0.1, 1.0, -0.3), (0, 0, 1), extent)
            looks = camera.looks(64, 40)
            self.assertEqual(looks.shape, (40, 64, 3))
            np.testing.assert_allclose(camera.looks(64, 40, 8, 20), looks[8:20])
            for row, column in ((0, 0), (39, 63), (12, 50)):
                point = camera.position + 100.0 * looks[row, column]
                at = [column + 0.5, row + 0.5] if kind == "perspective" else [32.0, 20.0]
                np.testing.assert_allclose(camera.project([point], 64, 40)[0], at, atol=1e-6)

    def test_another_lens_shows_the_middle_at_the_same_size(self):
        middle = np.array([3.0, 4.0, 5.0])
        camera = core.Camera("orthographic", (50, -60, 70), (-1, 1, -1), (0, 0, 1), 80.0)
        for kind, lens in (("perspective", 20.0), ("perspective", 200.0), ("orthographic", 50.0)):
            other = camera.changed(kind, lens, middle)
            self.assertAlmostEqual(other.seen(middle), 80.0, 6)
            np.testing.assert_allclose(
                other.project([middle], 640, 480), camera.project([middle], 640, 480), atol=1e-6
            )

    def test_a_lens_keeps_in_the_picture_what_the_view_shows(self):
        low, high = (-60.0, -45.0, -8.0), (60.0, 45.0, 42.0)
        corners = [(x, y, z) for x in (-60, 60) for y in (-45, 45) for z in (-8, 42)]
        middle, size = (0.0, 0.0, 17.0), (1280, 800)

        def far_out(camera):  # (how far out the farthest corner is; 1: at the picture's edge)
            half = np.array(size) / 2.0
            return np.abs((camera.project(corners, *size) - half) / half).max()

        view = core.Camera("orthographic", (300, -300, 317), (-1, 1, -1), (0, 0, 1), 100.0)
        view = core.Camera("orthographic", view.position, view.forward, view.up,
                           100.0 * far_out(view) * core.FIT)  # (fitted to the board)
        self.assertAlmostEqual(far_out(view), 1.0 / core.FIT, places=6)
        for lens in (15, 50, 200):
            plain = view.changed("perspective", lens, middle)
            kept = view.changed("perspective", lens, middle, (low, high), size)
            self.assertGreater(far_out(plain), 1.0 / core.FIT)
            self.assertAlmostEqual(far_out(kept), 1.0 / core.FIT, places=6)  # (no farther than needed)
            np.testing.assert_allclose(kept.forward, view.forward, atol=1e-12)
        # close to one corner: the others were not in the picture, the camera does not run away
        near = core.Camera("orthographic", view.position, view.forward, view.up, 5.0)
        a, b = near.changed("perspective", 50, middle), near.changed(
            "perspective", 50, middle, (low, high), size)
        np.testing.assert_allclose(a.position, b.position, atol=1e-9)

    def test_fitted_fills_the_picture_and_stands_in_its_middle(self):
        chance, needles = np.random.default_rng(4), 0
        for n in range(200):
            points = chance.normal(size=(40, 3)) * chance.uniform(0.01, 300, 3) + chance.normal(size=3) * 900
            size = tuple(int(v) for v in chance.integers(50, 2000, 2))
            kind = ("orthographic", "perspective")[n % 2]
            aim = chance.normal(size=3)
            start = core.Camera(kind, chance.normal(size=3) * 500, aim, (0.1, 0.2, 1.0),
                                chance.uniform(0.1, 1.4) if n % 2 else 77.0)
            found = start.fitted(points, size)
            np.testing.assert_allclose(found.forward, start.forward, atol=1e-12)
            at = found.project(points, *size) / np.array(size) * 2.0 - 1.0  # (-1..1: the picture)
            np.testing.assert_allclose(at.min(axis=0), -at.max(axis=0), atol=1e-6)
            near = min(found.depth(p) for p in points)
            self.assertGreater(near if n % 2 else 1.0, 0.0)
            deep = max(found.depth(p) for p in points) - near
            if n % 2 and near < 0.021 * max(deep, 1e-6):
                self.assertLess(at.max(), 1.0 / core.FIT)  # (a needle seen from its end: not onto its tip)
                needles += 1
                continue
            self.assertAlmostEqual(at.max(), 1.0 / core.FIT, places=6)  # (full, but for the room round it)
        self.assertLess(needles, 20)
        # one point, and a line seen from its end: a camera all the same
        for few in ([(5.0, 5.0, 5.0)], [(0.0, 0.0, z) for z in range(9)]):
            for kind, extent in (("orthographic", 9.0), ("perspective", 0.8)):
                camera = core.Camera(kind, (0, 0, 50), (0, 0, -1), (0, 1, 0), extent).fitted(few, (640, 480))
                np.testing.assert_allclose(camera.project(few[:1], 640, 480)[0], (320, 240), atol=1e-6)

    def test_a_lens_and_its_angle(self):
        self.assertAlmostEqual(core.focal_length(core.field_of_view(85.0)), 85.0)
        self.assertAlmostEqual(math.degrees(core.field_of_view(50.0)), 26.99, 2)

    def test_zoomed(self):
        middle = (0.0, 0.0, 0.0)
        for kind, extent in (("orthographic", 10.0), ("perspective", 0.8)):
            camera = core.Camera(kind, (0, -30, 0), (0, 1, 0), (0, 0, 1), extent)
            a = camera.project([(1, 0, 0)], 400, 400)[0][0] - 200
            b = camera.zoomed(2.0, middle).project([(1, 0, 0)], 400, 400)[0][0] - 200
            self.assertAlmostEqual(b / a, 2.0, 6)

    def test_a_view_that_shows_nothing_is_refused(self):
        with self.assertRaises(core.RenderError):
            core.Camera("orthographic", (0, 0, 0), (0, 0, 0), (0, 0, 1), 1.0)
        with self.assertRaises(core.RenderError):
            core.Camera("orthographic", (0, 0, 0), (0, 1, 0), (0, 0, 1), 0.0)


class Normals(unittest.TestCase):
    def test_a_cube_stays_a_cube(self):
        points, triangles, normals = core.corner_normals(CUBE, CUBE_TRIANGLES)
        self.assertEqual(len(points), 24)
        flat = np.cross(points[triangles[:, 1]] - points[triangles[:, 0]],
                        points[triangles[:, 2]] - points[triangles[:, 0]])
        flat /= np.linalg.norm(flat, axis=1, keepdims=True)
        for corner in range(3):
            np.testing.assert_allclose(normals[triangles[:, corner]], flat, atol=1e-9)

    def test_a_ball_becomes_round(self):
        rows, columns = 24, 48
        u, a = np.meshgrid(np.linspace(0.05, np.pi - 0.05, rows), np.arange(columns) * 2 * np.pi / columns,
                           indexing="ij")
        points = np.stack([np.sin(u) * np.cos(a), np.sin(u) * np.sin(a), np.cos(u)], axis=2).reshape(-1, 3)
        triangles = []
        for r in range(rows - 1):
            for c in range(columns):
                p, q = r * columns + c, r * columns + (c + 1) % columns
                triangles += [(p, p + columns, q), (q, p + columns, q + columns)]
        got, _triangles, normals = core.corner_normals(points, triangles)
        self.assertEqual(len(got), len(points))
        cos = np.einsum("ij,ij->i", normals, got)
        inner = np.abs(got[:, 2]) < 0.95
        self.assertGreater(cos[inner].min(), 0.995)


class SectionCut(unittest.TestCase):
    """core.clipped: what a Section Analysis leaves (sizes by the formulas of a school book)."""

    @staticmethod
    def area(points, triangles):
        a, b, c = (points[triangles[:, i]] for i in range(3))
        return np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2.0

    def test_a_cube(self):
        for level in (0.25, 0.6):
            points, triangles, normals, uvs = core.clipped(
                CUBE, CUBE_TRIANGLES, CUBE - 0.5, None, (9, 9, level), (0, 0, 1)
            )
            self.assertIsNone(uvs)
            used = points[np.unique(triangles)]
            self.assertAlmostEqual(used[:, 2].max(), level)
            self.assertAlmostEqual(self.area(points, triangles), 1.0 + 4.0 * level)  # floor and walls
            self.assertEqual(len(points), len(normals))

    def test_the_way_round_and_the_pattern_stay(self):
        corners = np.array([[0, 0, 0], [4, 0, 0], [0, 4, 0]], dtype=float)
        up = np.tile([0.0, 0.0, 1.0], (3, 1))
        for turn in range(3):
            triangle = np.roll([[0, 1, 2]], turn, axis=1)
            for away in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (1, 1, 0)):
                points, triangles, _n, uvs = core.clipped(
                    corners, triangle, up, corners[triangle[0], :2], (1, 1, 0), away
                )
                a, b, c = (points[triangles[:, i]] for i in range(3))
                self.assertTrue((np.cross(b - a, c - a)[:, 2] > 0).all())
                np.testing.assert_allclose(uvs, points[triangles.ravel(), :2], atol=1e-12)

    def test_all_of_it_and_nothing(self):
        whole = core.clipped(CUBE, CUBE_TRIANGLES, CUBE, None, (0, 0, 2), (0, 0, 1))
        self.assertEqual(whole[1].tolist(), CUBE_TRIANGLES.tolist())
        self.assertEqual(len(core.clipped(CUBE, CUBE_TRIANGLES, CUBE, None, (0, 0, -1), (0, 0, 1))[1]), 0)


class SceneFile(unittest.TestCase):
    def scene(self, low=(0, 0, 0), high=(1, 1, 1)):
        scene = core.Scene(low, high)
        scene.add_material("red", core.material({"color": (1, 0, 0), "shininess": 0.2}))
        scene.add_mesh(np.array(CUBE) * (np.array(high) - low) + low, CUBE_TRIANGLES, None, "red")
        return scene

    def camera(self, scene, kind="orthographic"):
        extent = 3.0 * scene.reach if kind == "orthographic" else 0.6
        place = scene.middle - np.array([0, 5 * scene.reach, 0])
        return core.Camera(kind, place, (0, 1, 0), (0, 0, 1), extent)

    def test_it_is_xml_and_has_everything(self):
        scene = self.scene()
        root = tree.fromstring(scene.text(self.camera(scene), (320, 200), core.settings()))
        self.assertEqual(root.find("transform/camera").get("width"), "320")
        ground, cube = [s for s in root.findall("state") if s.find("mesh") is not None]
        self.assertEqual(ground.get("object"), "ground")
        self.assertEqual(cube.get("shader"), "red")
        self.assertEqual(len(cube.find("mesh").get("verts").split()), 36)
        self.assertEqual(root.find("background").get("transparent"), "true")

    def test_the_light_is_looked_for(self):
        """Without this lamp, with this shader, a sun gives specks and no shadow (measured with the
        real renderer; its flat camera is called orthograph: another word is a perspective)."""
        scene = self.scene()
        root = tree.fromstring(scene.text(self.camera(scene), (99, 99), core.settings()))
        lamp = [s for s in root.findall("state") if s.find("light") is not None][0]
        self.assertEqual(lamp.get("shader"), "default_background")
        self.assertEqual(lamp.find("light").get("light_type"), "background")
        self.assertEqual(lamp.find("light").get("use_mis"), "true")
        self.assertEqual(root.find("transform/camera").get("camera_type"), "orthograph")

    def test_pictures_on_a_body_keep_their_colours(self):
        """A pattern's or a decal's file holds screen colours: read as amounts of light (what the
        renderer does when nothing is said) they came out pale, measured on 2026-12-23."""
        scene = self.scene()
        wood = core.material({"color": (0.5, 0.3, 0.1), "texture": "wood_oak"})
        scene.add_material("wood", wood, "wood.png")
        scene.add_decal("sign", "sign.png", 0.5)
        root = tree.fromstring(scene.text(self.camera(scene), (99, 99), core.settings()))
        looks = {s.get("name"): s for s in root.findall("shader")}
        for name, file in (("wood", "wood.png"), ("sign", "sign.png")):
            picture = looks[name].find("image_texture")
            self.assertEqual(picture.get("filename"), file)
            self.assertEqual(picture.get("colorspace"), "__builtin_srgb")
        self.assertEqual(float(looks["sign"].find("math").get("value2")), 0.5)
        # (the renderer's own words; one it does not know is taken as "periodic", without a word)
        self.assertEqual(looks["wood"].find("image_texture").get("extension"), "periodic")
        self.assertEqual(looks["sign"].find("image_texture").get("extension"), "clamp")

    def test_many_numbers_are_all_there(self):
        """(They are written in blocks, so that the window keeps moving.)"""
        values = np.arange(2 * core.BLOCK + 7)
        self.assertEqual([int(v) for v in core._ints(values).split()], values.tolist())
        self.assertEqual([float(v) for v in core._floats(values).split()], values.tolist())

    def test_far_away_and_tiny_is_the_same_scene(self):
        """No 32 bit trouble: a 0.1 mm cube a kilometre from the origin is the cube at 0."""
        here = self.scene()
        away = self.scene((1e6, 1e6, 1e6), (1e6 + 0.1, 1e6 + 0.1, 1e6 + 0.1))
        points = [
            [float(v) for v in tree.fromstring(s.text(self.camera(s), (99, 99), core.settings()))
             .findall("state/mesh")[1].get("P").split()] for s in (here, away)
        ]
        np.testing.assert_allclose(points[0], points[1], atol=1e-6)

    def test_no_ground_from_below_or_when_it_is_off(self):
        scene = self.scene()
        below = core.Camera("perspective", (0, 0, -9), (0, 0.1, 1), (0, 1, 0), 0.5)
        up = core.Camera("orthographic", (0, 0, -9), (0, 0.1, 1), (0, 1, 0), 5.0)
        for camera, settings in (
            (below, core.settings()), (up, core.settings()),
            (self.camera(scene), core.settings({"ground": False})),
        ):
            self.assertNotIn("shadow_catcher=", scene.text(camera, (99, 99), settings).replace(
                "approximate_shadow_catcher=", ""))

    def test_the_camera_stands_outside_the_design(self):
        scene = self.scene()
        inside = core.Camera("orthographic", scene.middle, (0, 1, 0), (0, 0, 1), 3.0)
        moved = inside.outside(scene.middle, scene.reach)
        self.assertGreater(moved.depth(scene.middle), 2.0 * scene.reach)
        np.testing.assert_allclose(moved.project(CUBE, 100, 100), inside.project(CUBE, 100, 100))


class TheProgram(unittest.TestCase):
    def test_progress(self):
        self.assertIsNone(core.progress("Loading"))
        self.assertEqual(core.progress("\rProgress 05.25   Sample 1\rProgress 42.50   Sample 2"), 0.425)
        self.assertEqual(core.progress("Progress 100.00   Finished"), 1.0)

    def test_complaint(self):
        self.assertEqual(core.complaint("all\nis well\n"), "")
        self.assertEqual(core.complaint("a\nError: no light\nbye"), "Error: no light")

    def test_find(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(core.find_program(["", None, folder], False))
            inner = os.path.join(folder, "fission180-renderer")
            os.mkdir(inner)
            for name in ("cycles", "cycles.exe"):
                open(os.path.join(inner, name), "w").close()
            self.assertEqual(core.find_program([folder], False), os.path.join(inner, "cycles"))
            self.assertEqual(core.find_program([inner], True), os.path.join(inner, "cycles.exe"))

    def test_command(self):
        got = core.command("cycles", "s.xml", "o.exr", "draft", 2)
        self.assertEqual(got[got.index("--samples") + 1], str(core.samples("draft")))
        self.assertEqual(got[got.index("--threads") + 1], "2")
        with self.assertRaises(core.RenderError):
            core.samples("best")


if __name__ == "__main__":
    unittest.main()
