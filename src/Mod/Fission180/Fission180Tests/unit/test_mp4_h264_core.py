# SPDX-License-Identifier: LGPL-2.1-or-later
"""The MP4 (H.264) writer of Publish Video (fission180/mp4_h264_core.py): no FreeCAD needed,
numpy only. With an ffmpeg program on the machine the files are decoded and must give the
pixels the writer itself decoded, bit for bit (every table of the standard is used)."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

try:
    import numpy as np
except ImportError:  # pragma: no cover (numpy comes with FreeCAD)
    np = None
m = None
if np is not None:
    from fission180 import mp4_h264_core as m  # noqa: E402 (a missing module fails)

FFMPEG = shutil.which("ffmpeg")


def _yuv(enc, w, h):
    y, cb, cr = enc.recon
    return np.concatenate(
        (y[:h, :w].ravel(), cb[: h // 2, : w // 2].ravel(), cr[: h // 2, : w // 2].ravel())
    ).astype(np.uint8)


def _pan(w, h, count, step, seed=3):
    """Frames of a random picture sliding by `step` pixels a frame: what is at p in one
    frame was at p + step in the frame before (the motion is `step`)."""
    rng = np.random.default_rng(seed)
    margin = 8 + count * max(abs(step[0]), abs(step[1]))
    big = rng.integers(0, 256, (h + 2 * margin, w + 2 * margin, 3), dtype=np.uint8)
    for i in range(count):
        x, y = margin + i * step[0], margin + i * step[1]
        yield big[y : y + h, x : x + w].copy()


def _decode(path, w, h, fmt="yuv420p"):
    done = subprocess.run(
        [FFMPEG, "-v", "error", "-err_detect", "explode", "-i", path, "-f", "rawvideo",
         "-pix_fmt", fmt, "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300,
    )
    size = w * h * 3 // 2 if fmt == "yuv420p" else w * h * 3
    data = np.frombuffer(done.stdout, np.uint8)
    return done.returncode, done.stderr.decode("utf-8", "replace"), data.reshape(-1, size)


@unittest.skipIf(m is None, "numpy is missing")
class Bits(unittest.TestCase):
    def test_exp_golomb(self):
        b = m.BitWriter()
        for v in (0, 1, 2, 3, 7):
            b.ue(v)
        b.u(5, 0)
        # 1 010 011 00100 0001000 00000 = 1010 0110 0100 0001 0000 0000
        self.assertEqual(b.bytes(), bytes((0xA6, 0x41, 0x00)))
        b = m.BitWriter()
        for v in (1, -1, 2):
            b.se(v)  # codeNum 1, 2, 3: 010 011 00100
        b.u(5, 0)
        self.assertEqual(b.bytes(), bytes((0x4C, 0x80)))

    def test_emulation_prevention(self):
        unit = m.nal(3, 5, b"\x00\x00\x01\x00\x00\x00\x00\x00\x03\x80")
        self.assertEqual(unit, b"\x65\x00\x00\x03\x01\x00\x00\x03\x00\x00\x03\x00\x03\x80")

    def test_every_code_table_is_prefix_free(self):
        for name, codes in m.code_tables().items():
            codes = [(n, b) for n, b in codes if n > 0]
            for i, (n1, b1) in enumerate(codes):
                for j, (n2, b2) in enumerate(codes):
                    if i != j and n1 <= n2:
                        self.assertNotEqual(b2 >> (n2 - n1), b1, "%s: %s and %s" % (name, i, j))
            self.assertLessEqual(sum(2.0 ** -n for n, _b in codes), 1.0, name)

    def test_inter_cbp_table_is_a_permutation(self):
        self.assertEqual(sorted(m._GOLOMB_TO_INTER_CBP), list(range(48)))

    def test_a_residual_block_of_the_standard_example(self):
        # the classic CAVLC example: 0 3 -1 0 / 0 -1 1 0 / 1 0 0 0 / 0 0 0 0 (nC 0)
        coeffs = [0, 3, -1, 0, 0, -1, 1, 0, 1, 0, 0, 0, 0, 0, 0, 0]
        coeffs = [coeffs[i] for i in m.ZIGZAG]
        b = m.BitWriter()
        self.assertEqual(m.residual_block(b, coeffs, 0, 16), 5)
        n = b.n + 8 * len(b.out)
        bits = format(int.from_bytes(bytes(b.out), "big"), "b") if b.out else ""
        text = (bits.zfill(8 * len(b.out)) if b.out else "") + format(b.acc, "b").zfill(b.n)
        self.assertEqual(text, "000010001110010111101101")
        self.assertEqual(n, 24)


@unittest.skipIf(m is None, "numpy is missing")
class Transform(unittest.TestCase):
    def test_quantised_round_trip_is_close(self):
        rng = np.random.default_rng(3)
        x = rng.integers(-60, 60, (50, 4, 4))
        for qp in (10, 22, 34):
            back = m.inverse4(m.dequant(m.quant(m.forward4(x), qp, False), qp))
            self.assertLess(np.abs(back - x).mean(), 0.6 * 2 ** (qp / 6.0))

    def test_level_of_a_size(self):
        self.assertEqual(m.level_idc(80, 45, 24), 31)  # 1280 x 720
        self.assertEqual(m.level_idc(120, 68, 30), 40)  # 1920 x 1080
        self.assertEqual(m.level_idc(256, 144, 60), 52)


@unittest.skipIf(m is None, "numpy is missing")
class File(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="fission180-mp4-")

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.folder, name)

    def test_the_file_holds_every_frame_with_its_key_frames(self):
        path = self.path("a.mp4")
        writer = m.Mp4Writer(path, 50, 30, 12)
        for i in range(30):
            frame = np.full((30, 50, 3), 40, np.uint8)
            frame[5:15, i : i + 10] = (220, 120, 30)
            writer.add(frame.tobytes())
        writer.close()
        info = m.mp4_info(path)
        self.assertEqual(info["codec"], "avc1")
        self.assertEqual((info["width"], info["height"]), (50, 30))
        self.assertEqual(info["frames"], 30)
        self.assertAlmostEqual(info["fps"], 12.0)
        self.assertEqual(info["keys"], [1, 25])  # a key frame every 2 seconds
        self.assertTrue(info["samples_in_file"])

    def test_padded_rows_are_read(self):
        path = self.path("b.mp4")
        writer = m.Mp4Writer(path, 6, 4, 24)
        frame = np.arange(6 * 4 * 3, dtype=np.uint8).reshape(4, 6, 3)
        padded = np.zeros((4, 20), np.uint8)
        padded[:, :18] = frame.reshape(4, 18)
        writer.add(padded.tobytes(), stride=20)
        y1 = writer.encoder.recon[0].copy()
        writer.encoder.recon = None
        writer.add(frame)
        writer.close()
        self.assertTrue((y1 == writer.encoder.recon[0]).all())

    def test_sizes_windows_cannot_play_are_refused(self):
        with self.assertRaises(m.VideoError):
            m.H264Encoder(4098, 720)
        with self.assertRaises(m.VideoError):
            m.H264Encoder(641, 480)

    def test_an_unchanged_frame_costs_almost_nothing(self):
        path = self.path("c.mp4")
        writer = m.Mp4Writer(path, 320, 240, 24)
        frame = np.full((240, 320, 3), 235, np.uint8)
        frame[60:180, 80:240] = (90, 110, 160)  # a part on a plain background
        for _i in range(4):
            writer.add(frame)
        writer.close()
        sizes = m.mp4_info(path)["sizes"]
        self.assertLess(sizes[-1], 40, sizes)  # every macroblock skipped (once made sharp)
        self.assertGreater(sizes[0], 10 * sizes[-1])

    def test_a_still_picture_is_made_sharp_and_then_costs_nothing(self):
        # the key frame's coarse step leaves faint errors along sharp edges; the next frame,
        # the same picture, is coded finer and takes them away (then every block is skipped)
        part = np.full((96, 160, 3), 42, np.uint8)
        part[20:70, 30:70] = (130, 132, 135)
        part[20:70, 70:110] = (160, 165, 170)
        part[20:70, 70] = part[20, 30:110] = part[69, 30:110] = part[20:70, 30] = (5, 5, 5)
        empty = np.full((96, 160, 3), 42, np.uint8)
        writer = m.Mp4Writer(self.path("d.mp4"), 160, 96, 12)
        enc = writer.encoder
        errors = []
        for frame in [part] * 4 + [empty] * 4:
            writer.add(frame)
            want = m.rgb_to_yuv420(frame, enc.mb_w, enc.mb_h)[0]
            errors.append(int(np.abs(enc.recon[0] - want).max()))
        writer.close()
        self.assertGreater(errors[0], 4)  # (the key frame: coarse)
        self.assertLessEqual(max(errors[1:4]), 2, errors)  # sharp from the next frame on
        self.assertLessEqual(max(errors[5:]), 2, errors)  # and again after the part went
        sizes = m.mp4_info(self.path("d.mp4"))["sizes"]
        self.assertLess(sizes[3], 40, sizes)
        self.assertLess(sizes[7], 60, sizes)


    def test_a_moving_picture_is_followed_by_motion(self):
        writer = m.Mp4Writer(self.path("e.mp4"), 112, 80, 24)
        for frame in _pan(112, 80, 4, (4, -2)):
            writer.add(frame)
        writer.close()
        mvs = writer.encoder.mvs[1:-1, 1:-1].reshape(-1, 2)  # (inside: edges may differ)
        found = sum(1 for v in mvs if tuple(v) == (4, -2))
        self.assertGreater(found, 0.9 * len(mvs), mvs)

    def test_motion_makes_a_moving_picture_much_smaller(self):
        sizes = {}
        saved = m.MOTION_RANGE
        try:
            for reach in (0, saved):
                m.MOTION_RANGE = reach
                writer = m.Mp4Writer(self.path("f%d.mp4" % reach), 112, 80, 24)
                for frame in _pan(112, 80, 8, (4, -2)):
                    writer.add(frame)
                writer.close()
                sizes[reach] = sum(m.mp4_info(self.path("f%d.mp4" % reach))["sizes"][1:])
        finally:
            m.MOTION_RANGE = saved
        self.assertLess(sizes[saved] * 2, sizes[0], sizes)


@unittest.skipIf(m is None or FFMPEG is None, "numpy or an ffmpeg program is missing")
class Decoded(unittest.TestCase):
    """What a player sees: ffmpeg decodes the file to exactly the writer's own pictures."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="fission180-mp4-")

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def exact(self, w, h, frames, qp=m.DEFAULT_QP if m else 22, gop=None):
        path = os.path.join(self.folder, "v.mp4")
        writer = m.Mp4Writer(path, w, h, 24, qp=qp)
        if gop:
            writer.encoder.gop = gop
        mine = []
        for frame in frames:
            writer.add(frame)
            mine.append(_yuv(writer.encoder, w, h))
        writer.close()
        code, said, got = _decode(path, w, h)
        self.assertEqual(code, 0, said)
        self.assertEqual(said, "")
        self.assertEqual(len(got), len(mine))
        for i, (a, b) in enumerate(zip(got, mine)):
            self.assertTrue((a == b).all(), "frame %d differs (qp %d, %d x %d)" % (i, qp, w, h))
        return path

    def test_noise_at_every_quality(self):
        rng = np.random.default_rng(1)
        for qp in (10, 22, 40):
            frames = [rng.integers(0, 256, (48, 64, 3), dtype=np.uint8) for _ in range(5)]
            self.exact(64, 48, frames, qp=qp)

    def test_sizes_that_are_not_whole_macroblocks(self):
        rng = np.random.default_rng(2)
        frames = [rng.integers(0, 256, (102, 200, 3), dtype=np.uint8) for _ in range(3)]
        self.exact(200, 102, frames, qp=16)

    def test_a_moving_part_on_a_still_background(self):
        frames = []
        for i in range(30):
            f = np.full((120, 176, 3), 200, np.uint8)
            f[20 + i : 60 + i, 10 + 2 * i : 70 + 2 * i] = (40, 90, 200)
            frames.append(f)
        path = self.exact(176, 120, frames, gop=12)
        self.assertEqual(m.mp4_info(path)["keys"], [1, 13, 25])
        code, _said, rgb = _decode(path, 176, 120, "rgb24")
        shown = rgb[29].reshape(120, 176, 3).astype(int)
        self.assertLess(np.abs(shown[70, 80] - (40, 90, 200)).max(), 6)  # the part, at the end
        self.assertLess(np.abs(shown[5, 5] - (200, 200, 200)).max(), 6)  # the background

    def test_motion_decodes_exactly_also_past_the_edges(self):
        # a slide by an even step (P_Skip takes its neighbours' motion) and an odd one
        self.exact(112, 80, list(_pan(112, 80, 10, (4, -2))))
        self.exact(96, 64, list(_pan(96, 64, 10, (-3, 5), seed=4)))
        frames = []
        for i in range(20):  # a part crossing the picture's edge
            f = np.full((64, 96, 3), 60, np.uint8)
            x = -30 + 8 * i
            f[20:44, max(0, x) : max(0, min(96, x + 30))] = (200, 120, 40)
            frames.append(f)
        self.exact(96, 64, frames)

    def test_every_coeff_token_is_used_and_decodes(self):
        """Levels forced at random (sizes a stream from 8-bit pixels can have) so that every
        entry of every coeff_token table is written: the decoder must agree on each."""
        rng = np.random.default_rng(7)
        used = set()
        real = m.coeff_token_code

        def spy(nc, total, ones):
            used.add(("cdc" if nc == -1 else min(nc, 8) // 2 if nc < 8 else 4, total, ones))
            return real(nc, total, ones)

        def fake(shape, cap):
            n = int(np.prod(shape[:-2])) if len(shape) > 2 else 1
            k = shape[-2] * shape[-1]
            dens = rng.choice([0, 0.05, 0.2, 0.5, 0.8, 1.0], size=n)
            mask = rng.random((n, k)) < dens[:, None]
            vals = np.where(rng.random((n, k)) < 0.15, rng.integers(2, 40, (n, k)), 1)
            vals = np.minimum(vals, cap) * np.where(rng.random((n, k)) < 0.5, -1, 1)
            return np.where(mask, vals, 0).reshape(shape)

        saved = (m.coeff_token_code, m.quant, m.luma_dc_levels, m.chroma_dc_levels)
        m.coeff_token_code = spy
        m.quant = lambda w, qp, intra: fake(w.shape, max(1, 2000 // (29 << (qp // 6))))
        m.luma_dc_levels = lambda dc, qp: fake(dc.shape, max(1, 120 >> (qp // 6)))
        m.chroma_dc_levels = lambda dc, qp, intra: fake(dc.shape, max(1, 400 >> (qp // 6)))
        try:
            for (w, h), qp in (((64, 48), 10), ((128, 64), 20), ((96, 96), 36), ((160, 48), 24)):
                frames = [rng.integers(0, 256, (h, w, 3), dtype=np.uint8) for _ in range(6)]
                self.exact(w, h, frames, qp=qp, gop=3)
        finally:
            m.coeff_token_code, m.quant, m.luma_dc_levels, m.chroma_dc_levels = saved
        tables = {0: "0-1", 1: "2-3", 2: "4-7", 3: "4-7", 4: "8+"}
        missing = []
        for t in (0, 1, 2, 4):
            for total in range(17):
                for ones in range(min(total, 3) + 1):
                    if (t, total, ones) not in used:
                        missing.append((tables[t], total, ones))
        for total in range(5):
            for ones in range(min(total, 3) + 1):
                if ("cdc", total, ones) not in used:
                    missing.append(("chroma DC", total, ones))
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
