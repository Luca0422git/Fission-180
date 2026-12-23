# SPDX-License-Identifier: LGPL-2.1-or-later
"""The RENDER workspace's pictures (fission180/render_images.py): the light's file, the renderer's file,
the PNG, the screen's curve, the environments. Plain Python and numpy."""

import os
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import numpy as np  # noqa: E402

from fission180 import render_images as images  # noqa: E402


def png_pixels(data):
    """A PNG's pixels, read with nothing of ours (chunks, their checks, the row filters)."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    at, packed = 8, b""
    while at < len(data):
        size, tag = struct.unpack_from(">I4s", data, at)
        body = data[at + 8 : at + 8 + size]
        assert struct.unpack_from(">I", data, at + 8 + size)[0] == zlib.crc32(tag + body)
        if tag == b"IHDR":
            w, h, _depth, kind = struct.unpack_from(">IIBB", body)
        elif tag == b"IDAT":
            packed += body
        at += 12 + size
    channels = {2: 3, 6: 4}[kind]
    raw = np.frombuffer(zlib.decompress(packed), dtype=np.uint8).reshape(h, 1 + w * channels)
    assert set(raw[:, 0]) == {2}  # (each row as the difference from the one above)
    return np.cumsum(raw[:, 1:].astype(np.int64), axis=0).astype(np.uint8).reshape(h, w, channels)


class Files(unittest.TestCase):
    def test_exr_there_and_back(self):
        rng = np.random.RandomState(5)
        for size in ((1, 1), (15, 7), (16, 16), (33, 50)):
            light = rng.rand(size[0], size[1], 3) * 40.0
            light[0, 0] = (0.0, 1e6, -3.0)  # (more than the file can hold, and less than nothing)
            with tempfile.TemporaryDirectory() as folder:
                path = os.path.join(folder, "light.exr")
                images.write_exr(path, light)
                got = images.read_exr(path)
            self.assertEqual(got.shape, size + (4,))
            np.testing.assert_allclose(got[..., :3], np.clip(light, 0, 65000), rtol=1e-3, atol=1e-6)
            self.assertTrue((got[..., 3] == 1.0).all())

    def test_a_broken_file_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.exr")
            images.write_exr(path, np.random.rand(40, 40, 3))
            with open(path, "rb") as handle:
                whole = handle.read()
            for data in (b"", b"no picture", whole[:200], whole[: len(whole) // 2], whole[:-3]):
                with open(path, "wb") as handle:
                    handle.write(data)
                with self.assertRaises(images.PictureError):
                    images.read_exr(path)

    def test_png(self):
        rng = np.random.RandomState(6)
        for channels in (3, 4):
            pixels = rng.randint(0, 256, (21, 13, channels)).astype(np.uint8)
            np.testing.assert_array_equal(png_pixels(images.png_bytes(pixels)), pixels)


class Developing(unittest.TestCase):
    def test_the_screen_curve(self):
        self.assertAlmostEqual(float(images.to_screen(0.21404)), 0.5, 3)
        values = np.linspace(0, 1, 100)
        np.testing.assert_allclose(images.to_linear(images.to_screen(values)), values, atol=1e-5)

    def test_colours_stay_and_lamps_roll_off(self):
        light = np.array([0.0, 0.3, images.KNEE])
        np.testing.assert_allclose(images.roll_off(light), light, atol=1e-6)
        bright = images.roll_off(np.array([0.9, 1.0, 2.0, 50.0]))
        self.assertTrue((np.diff(bright) > 0).all() and bright[-1] <= 1.0)

    def test_the_environment_behind_the_design(self):
        """Looked up by direction, between its pixels, round the back too; laid behind as light."""
        d = images.directions(64)
        light = np.stack([d[..., 0] + 1.0, d[..., 1] + 1.0, d[..., 2] + 1.0], axis=2) * 0.3
        np.testing.assert_allclose(images.seen(light, d), light, atol=1e-5)
        between = np.array([[[-0.999, 0.02, 0.04], [0.6, 0.0, 0.8], [0.0, 0.0, 1.0]]])
        between /= np.linalg.norm(between, axis=2, keepdims=True)
        np.testing.assert_allclose(images.seen(light, between), (between + 1.0) * 0.3, atol=0.02)
        half = np.array([[[0.1, 0.1, 0.1, 0.5], [0.0, 0.0, 0.0, 0.0]]], dtype=np.float32)
        behind = np.array([[[0.2, 0.2, 0.2], [0.25, 0.25, 0.25]]])
        got = images.to_linear(images.developed(half, 1.0, behind)[0, :, 0] / 255.0)
        np.testing.assert_allclose(got, [0.2 + 0.2, 0.5], atol=0.005)  # (one stop up)

    def test_background_and_alpha(self):
        # red covering half a pixel; nothing; red covering all of it
        rgba = np.array([[[0.25, 0, 0, 0.5], [0, 0, 0, 0], [0.5, 0, 0, 1]]], dtype=np.float32)
        red = images.developed(rgba, transparent=True)[0]
        self.assertEqual(list(red[:, 3]), [128, 0, 255])
        self.assertEqual(red[0, 0], red[2, 0])  # (the same red, half as much of it)
        on_blue = images.developed(rgba, background=(0.0, 0.0, 1.0))[0]
        self.assertEqual(list(on_blue[1]), [0, 0, 255])
        self.assertEqual(list(on_blue[2]), [red[2, 0], 0, 0])
        half = images.to_linear(on_blue[0] / 255.0)
        np.testing.assert_allclose(half, [0.25, 0.0, 0.5], atol=0.005)

    def test_exposure_is_in_stops(self):
        rgba = np.array([[[0.1, 0.1, 0.1, 1.0]]], dtype=np.float32)
        got = [images.to_linear(images.developed(rgba, e)[0, 0, 0] / 255.0) for e in (0.0, 1.0, 2.0)]
        self.assertAlmostEqual(float(got[1] / got[0]), 2.0, 1)
        self.assertAlmostEqual(float(got[2] / got[0]), 4.0, 1)


class Environments(unittest.TestCase):
    def test_a_white_ground_is_as_bright_as_said(self):
        for key, (_name, _tip, _maker, level) in images.ENVIRONMENTS.items():
            light = images.environment(key, 256)
            self.assertEqual(light.shape, (128, 256, 3), key)
            self.assertTrue(np.isfinite(light).all() and light.min() >= 0.0, key)
            self.assertAlmostEqual(images.ground_light(light), level or 1.0, 2, key)

    def test_turned_all_the_way_is_the_same(self):
        for key in images.ENVIRONMENT_KEYS:
            light = images.environment(key, 128)
            np.testing.assert_array_equal(images.environment(key, 128, 360.0), light)
            self.assertAlmostEqual(
                images.ground_light(images.environment(key, 128, 90.0)), images.ground_light(light), 4
            )

    def test_a_turn_is_counter_clockwise_from_above(self):
        """The low sun's direction, before and after a quarter turn."""
        d = images.directions(360)

        def sun(turn):
            light = images.environment("evening", 360, turn).sum(axis=2)
            return d[np.unravel_index(np.argmax(light), light.shape)]

        x, y, z = sun(0.0)
        got = sun(90.0)
        np.testing.assert_allclose(got, (-y, x, z), atol=0.03)

    def test_an_unknown_one(self):
        with self.assertRaises(images.PictureError):
            images.environment("moon")


if __name__ == "__main__":
    unittest.main()
