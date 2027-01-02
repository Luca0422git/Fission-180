# SPDX-License-Identifier: LGPL-2.1-or-later
"""An MP4 video (H.264) written without any encoder program or library (Publish Video of the
ANIMATION workspace): plain Python and numpy, both of which ship with FreeCAD on Windows and
Linux. No FreeCAD, no Qt: unit tested.

Why our own: FreeCAD's Windows build has no FFmpeg library, no Qt Multimedia and no ffmpeg
program (docs/fission180/parity/animation.md), so until now MP4 needed ffmpeg installed.
H.264 is what every player plays (Windows' Media Player and Photos, phones, browsers, VLC).

What is written (ITU-T H.264, Constrained Baseline profile, CAVLC, no deblocking filter):

    key frames (IDR)   every macroblock Intra 16x16 with DC prediction
    other frames (P)   each macroblock either skipped (unchanged from the frame before) or
                       predicted from the frame before, moved by its motion (whole pixels,
                       found by a small diamond search where it changed), with its
                       difference coded; a frame that is the same as the one before is coded
                       finer (REFINE lower QP), which cleans up what the coarser step left
                       (a faint ghost where a part was) at once and then costs nothing

That is plain, and it suits a CAD animation (a still background, parts that move): what does
not change costs almost nothing. Every frame is also decoded here exactly as a player does
(`H264Encoder.recon`), which is what the next frame is predicted from, so nothing drifts; the
tests decode the file with ffmpeg and require the same pixels, bit for bit.

    writer = Mp4Writer(path, width, height, fps)
    writer.add(rgb_bytes, stride=None)   # once per frame: RGB, 3 bytes a pixel, rows top first
    writer.close()
    mp4_info(path)                        # {"codec", "width", "height", "frames", "fps", ...}
"""

import re
import struct

import numpy as np
from .i18n import tr

MAX_WIDTH = 4096  # what Windows' own H.264 decoder plays (Media Foundation: 4096 x 2304)
MAX_HEIGHT = 2304
DEFAULT_QP = 22
MOTION_RANGE = 32  # how far (pixels) a macroblock's motion is looked for; 0: no search
REFINE = 12  # how much finer a frame the same as the one before is coded (QP steps)


class VideoError(Exception):
    pass


# -- the tables of the standard (H.264 9.2, 8.5) ----------------------------------------------
# coeff_token: [table][total_coeff * 4 + trailing_ones] -> (length, bits); tables for
# 0 <= nC < 2, 2 <= nC < 4, 4 <= nC < 8; nC >= 8 is a 6-bit code (made below).
_CT_LEN = (
    (
        1, 0, 0, 0,
        6, 2, 0, 0, 8, 6, 3, 0, 9, 8, 7, 5, 10, 9, 8, 6,
        11, 10, 9, 7, 13, 11, 10, 8, 13, 13, 11, 9, 13, 13, 13, 10,
        14, 14, 13, 11, 14, 14, 14, 13, 15, 15, 14, 14, 15, 15, 15, 14,
        16, 15, 15, 15, 16, 16, 16, 15, 16, 16, 16, 16, 16, 16, 16, 16,
    ),
    (
        2, 0, 0, 0,
        6, 2, 0, 0, 6, 5, 3, 0, 7, 6, 6, 4, 8, 6, 6, 4,
        8, 7, 7, 5, 9, 8, 8, 6, 11, 9, 9, 6, 11, 11, 11, 7,
        12, 11, 11, 9, 12, 12, 12, 11, 12, 12, 12, 11, 13, 13, 13, 12,
        13, 13, 13, 13, 13, 14, 13, 13, 14, 14, 14, 13, 14, 14, 14, 14,
    ),
    (
        4, 0, 0, 0,
        6, 4, 0, 0, 6, 5, 4, 0, 6, 5, 5, 4, 7, 5, 5, 4,
        7, 5, 5, 4, 7, 6, 6, 4, 7, 6, 6, 4, 8, 7, 7, 5,
        8, 8, 7, 6, 9, 8, 8, 7, 9, 9, 8, 8, 9, 9, 9, 8,
        10, 9, 9, 9, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10,
    ),
)
_CT_BITS = (
    (
        1, 0, 0, 0,
        5, 1, 0, 0, 7, 4, 1, 0, 7, 6, 5, 3, 7, 6, 5, 3,
        7, 6, 5, 4, 15, 6, 5, 4, 11, 14, 5, 4, 8, 10, 13, 4,
        15, 14, 9, 4, 11, 10, 13, 12, 15, 14, 9, 12, 11, 10, 13, 8,
        15, 1, 9, 12, 11, 14, 13, 8, 7, 10, 9, 12, 4, 6, 5, 8,
    ),
    (
        3, 0, 0, 0,
        11, 2, 0, 0, 7, 7, 3, 0, 7, 10, 9, 5, 7, 6, 5, 4,
        4, 6, 5, 6, 7, 6, 5, 8, 15, 6, 5, 4, 11, 14, 13, 4,
        15, 10, 9, 4, 11, 14, 13, 12, 8, 10, 9, 8, 15, 14, 13, 12,
        11, 10, 9, 12, 7, 11, 6, 8, 9, 8, 10, 1, 7, 6, 5, 4,
    ),
    (
        15, 0, 0, 0,
        15, 14, 0, 0, 11, 15, 13, 0, 8, 12, 14, 12, 15, 10, 11, 11,
        11, 8, 9, 10, 9, 14, 13, 9, 8, 10, 9, 8, 15, 14, 13, 13,
        11, 14, 10, 12, 15, 10, 13, 12, 11, 14, 9, 12, 8, 10, 13, 8,
        13, 7, 9, 12, 9, 12, 11, 10, 5, 8, 7, 6, 1, 4, 3, 2,
    ),
)
# chroma DC (nC == -1): [total_coeff * 4 + trailing_ones]
_CDC_LEN = (2, 0, 0, 0, 6, 1, 0, 0, 6, 6, 3, 0, 6, 7, 7, 6, 6, 8, 8, 7)
_CDC_BITS = (1, 0, 0, 0, 7, 1, 0, 0, 4, 6, 1, 0, 3, 3, 2, 5, 2, 3, 2, 0)
# total_zeros of 4x4 blocks: [total_coeff - 1][total_zeros]
_TZ_LEN = (
    (1, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 9),
    (3, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 6, 6, 6, 6),
    (4, 3, 3, 3, 4, 4, 3, 3, 4, 5, 5, 6, 5, 6),
    (5, 3, 4, 4, 3, 3, 3, 4, 3, 4, 5, 5, 5),
    (4, 4, 4, 3, 3, 3, 3, 3, 4, 5, 4, 5),
    (6, 5, 3, 3, 3, 3, 3, 3, 4, 3, 6),
    (6, 5, 3, 3, 3, 2, 3, 4, 3, 6),
    (6, 4, 5, 3, 2, 2, 3, 3, 6),
    (6, 6, 4, 2, 2, 3, 2, 5),
    (5, 5, 3, 2, 2, 2, 4),
    (4, 4, 3, 3, 1, 3),
    (4, 4, 2, 1, 3),
    (3, 3, 1, 2),
    (2, 2, 1),
    (1, 1),
)
_TZ_BITS = (
    (1, 3, 2, 3, 2, 3, 2, 3, 2, 3, 2, 3, 2, 3, 2, 1),
    (7, 6, 5, 4, 3, 5, 4, 3, 2, 3, 2, 3, 2, 1, 0),
    (5, 7, 6, 5, 4, 3, 4, 3, 2, 3, 2, 1, 1, 0),
    (3, 7, 5, 4, 6, 5, 4, 3, 3, 2, 2, 1, 0),
    (5, 4, 3, 7, 6, 5, 4, 3, 2, 1, 1, 0),
    (1, 1, 7, 6, 5, 4, 3, 2, 1, 1, 0),
    (1, 1, 5, 4, 3, 3, 2, 1, 1, 0),
    (1, 1, 1, 3, 3, 2, 2, 1, 0),
    (1, 0, 1, 3, 2, 1, 1, 1),
    (1, 0, 1, 3, 2, 1, 1),
    (0, 1, 1, 2, 1, 3),
    (0, 1, 1, 1, 1),
    (0, 1, 1, 1),
    (0, 1, 1),
    (0, 1),
)
# total_zeros of chroma DC blocks: [total_coeff - 1][total_zeros]
_TZ_CDC_LEN = ((1, 2, 3, 3), (1, 2, 2), (1, 1))
_TZ_CDC_BITS = ((1, 1, 1, 0), (1, 1, 0), (1, 0))
# run_before: [min(zeros_left, 7) - 1][run_before]
_RUN_LEN = (
    (1, 1),
    (1, 2, 2),
    (2, 2, 2, 2),
    (2, 2, 2, 3, 3),
    (2, 2, 3, 3, 3, 3),
    (2, 3, 3, 3, 3, 3, 3),
    (3, 3, 3, 3, 3, 3, 3, 4, 5, 6, 7, 8, 9, 10, 11),
)
_RUN_BITS = (
    (1, 0),
    (1, 1, 0),
    (3, 2, 1, 0),
    (3, 2, 1, 1, 0),
    (3, 2, 3, 2, 1, 0),
    (3, 0, 1, 3, 2, 5, 4),
    (7, 6, 5, 4, 3, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1),
)
# coded_block_pattern of inter macroblocks: codeNum -> cbp (chroma 4:2:0)
_GOLOMB_TO_INTER_CBP = (
    0, 16, 1, 2, 4, 8, 32, 3, 5, 10, 12, 15, 47, 7, 11, 13,
    14, 6, 9, 31, 35, 37, 42, 44, 33, 34, 36, 40, 39, 43, 45, 46,
    17, 18, 20, 24, 19, 21, 26, 28, 23, 27, 29, 30, 22, 25, 38, 41,
)
_INTER_CBP_CODE = {cbp: code for code, cbp in enumerate(_GOLOMB_TO_INTER_CBP)}
# chroma QP from luma QP (chroma_qp_index_offset 0)
_CHROMA_QP = list(range(30)) + [
    29, 30, 31, 32, 32, 33, 34, 34, 35, 35, 36, 36, 37, 37, 37, 38, 38, 38, 39, 39, 39, 39,
]
# 4x4 zig-zag scan: scan position -> raster index
ZIGZAG = np.array((0, 1, 4, 8, 5, 2, 3, 6, 9, 12, 13, 10, 7, 11, 14, 15))
# quantisation (MF) and scaling (v) by qP % 6, for the position classes a / b / c
_MF = ((13107, 5243, 8066), (11916, 4660, 7490), (10082, 4194, 6554),
       (9362, 3647, 5825), (8192, 3355, 5243), (7282, 2893, 4559))
_V = ((10, 16, 13), (11, 18, 14), (13, 20, 16), (14, 23, 18), (16, 25, 20), (18, 29, 23))


def _classes():
    cls = np.empty((4, 4), dtype=np.int64)
    for i in range(4):
        for j in range(4):
            if i % 2 == 0 and j % 2 == 0:
                cls[i, j] = 0
            elif i % 2 == 1 and j % 2 == 1:
                cls[i, j] = 1
            else:
                cls[i, j] = 2
    return cls


_CLS = _classes()
MF = [np.array(m, dtype=np.int64)[_CLS] for m in _MF]
V = [np.array(v, dtype=np.int64)[_CLS] for v in _V]
_CF = np.array(((1, 1, 1, 1), (2, 1, -1, -2), (1, -1, -1, 1), (1, -2, 2, -1)), dtype=np.int64)
_H4 = np.array(((1, 1, 1, 1), (1, 1, -1, -1), (1, -1, -1, 1), (1, -1, 1, -1)), dtype=np.int64)
_H2 = np.array(((1, 1), (1, -1)), dtype=np.int64)
# luma4x4BlkIdx -> (x, y) of the block in 4x4 units inside its macroblock
BLK_XY = tuple(((i // 4) % 2 * 2 + (i % 4) % 2, (i // 4) // 2 * 2 + (i % 4) // 2) for i in range(16))
LEVEL_LIMIT = 2047  # |level| that CAVLC of the Baseline profile can always code


def chroma_qp(qp):
    return _CHROMA_QP[max(0, min(51, qp))]


def coeff_token_code(nc, total, ones):
    """(length, bits) of a coeff_token."""
    if nc == -1:
        i = total * 4 + ones
        return _CDC_LEN[i], _CDC_BITS[i]
    if nc >= 8:
        return 6, (3 if total == 0 else ((total - 1) << 2) | ones)
    table = 0 if nc < 2 else (1 if nc < 4 else 2)
    i = total * 4 + ones
    return _CT_LEN[table][i], _CT_BITS[table][i]


def code_tables():
    """Every variable-length code table, as {name: [(length, bits)]} (tests check that each
    one is prefix-free)."""
    out = {}
    for t in range(3):
        out["coeff_token_%d" % t] = [
            (_CT_LEN[t][i], _CT_BITS[t][i]) for i in range(68) if (i // 4) >= (i % 4)
        ]
    out["coeff_token_chroma_dc"] = [
        (_CDC_LEN[i], _CDC_BITS[i]) for i in range(20) if (i // 4) >= (i % 4)
    ]
    for t in range(15):
        out["total_zeros_%d" % (t + 1)] = list(zip(_TZ_LEN[t], _TZ_BITS[t]))
    for t in range(3):
        out["total_zeros_chroma_dc_%d" % (t + 1)] = list(zip(_TZ_CDC_LEN[t], _TZ_CDC_BITS[t]))
    for t in range(7):
        out["run_before_%d" % (t + 1)] = list(zip(_RUN_LEN[t], _RUN_BITS[t]))
    return out


# -- bits ---------------------------------------------------------------------------------------
class BitWriter:
    def __init__(self):
        self.acc = 0
        self.n = 0
        self.out = bytearray()

    def u(self, nbits, value):
        if nbits <= 0:
            return
        self.acc = (self.acc << nbits) | (value & ((1 << nbits) - 1))
        self.n += nbits
        if self.n >= 64:
            keep = self.n % 8
            self.out += (self.acc >> keep).to_bytes((self.n - keep) // 8, "big")
            self.acc &= (1 << keep) - 1
            self.n = keep

    def ue(self, value):
        x = value + 1
        self.u(2 * x.bit_length() - 1, x)

    def se(self, value):
        self.ue(2 * value - 1 if value > 0 else -2 * value)

    def trailing(self):
        """rbsp_trailing_bits: a 1, then zeros to the byte."""
        self.u(1, 1)
        if self.n % 8:
            self.u(8 - self.n % 8, 0)
        return self.bytes()

    def bytes(self):
        if self.n % 8:
            raise ValueError("not at a byte")  # no-tr
        return bytes(self.out) + (self.acc.to_bytes(self.n // 8, "big") if self.n else b"")


_EMULATION = re.compile(b"\x00\x00(?=[\x00-\x03])")


def nal(nal_ref_idc, nal_type, rbsp):
    """A NAL unit (without start code): header byte and the RBSP with emulation prevention."""
    return bytes((nal_ref_idc << 5 | nal_type,)) + _EMULATION.sub(b"\x00\x00\x03", rbsp)


# -- CAVLC ---------------------------------------------------------------------------------------
def residual_block(bits, coeffs, nc, max_num):
    """Write one residual block (CAVLC, 9.2) of `coeffs` (scan order, len == max_num) with the
    context nC. Returns TotalCoeff."""
    nonzero = [i for i, c in enumerate(coeffs) if c]
    total = len(nonzero)
    if total == 0:
        length, code = coeff_token_code(nc, 0, 0)
        bits.u(length, code)
        return 0
    levels = [coeffs[i] for i in reversed(nonzero)]  # highest frequency first
    ones = 0
    for value in levels:
        if ones < 3 and (value == 1 or value == -1):
            ones += 1
        else:
            break
    length, code = coeff_token_code(nc, total, ones)
    bits.u(length, code)
    for k in range(ones):
        bits.u(1, 1 if levels[k] < 0 else 0)
    suffix = 1 if (total > 10 and ones < 3) else 0
    for k in range(ones, total):
        value = levels[k]
        code = 2 * value - 2 if value > 0 else -2 * value - 1
        if k == ones and ones < 3:
            code -= 2
        if suffix == 0:
            if code < 14:
                bits.u(code + 1, 1)
            elif code < 30:
                bits.u(15, 1)
                bits.u(4, code - 14)
            else:
                bits.u(16, 1)
                bits.u(12, code - 30)
        else:
            if code < (15 << suffix):
                bits.u((code >> suffix) + 1, 1)
                bits.u(suffix, code & ((1 << suffix) - 1))
            else:
                bits.u(16, 1)
                bits.u(12, code - (15 << suffix))
        if suffix == 0:
            suffix = 1
        if abs(value) > (3 << (suffix - 1)) and suffix < 6:
            suffix += 1
    zeros = nonzero[-1] + 1 - total
    if total < max_num:
        if max_num == 4:
            t = total - 1
            bits.u(_TZ_CDC_LEN[t][zeros], _TZ_CDC_BITS[t][zeros])
        else:
            t = total - 1
            bits.u(_TZ_LEN[t][zeros], _TZ_BITS[t][zeros])
    left = zeros
    for k in range(total - 1):
        if left <= 0:
            break
        run = nonzero[total - 1 - k] - nonzero[total - 2 - k] - 1
        t = min(left, 7) - 1
        bits.u(_RUN_LEN[t][run], _RUN_BITS[t][run])
        left -= run
    return total


# -- transforms ----------------------------------------------------------------------------------
def forward4(x):
    """The 4x4 core transform of the last two axes (integer)."""
    return np.matmul(np.matmul(_CF, x), _CF.T)


def inverse4(d):
    """The decoder's 4x4 inverse transform (8.5.12.2), exact integer arithmetic, of the last
    two axes; returns (h + 32) >> 6."""
    d = d.astype(np.int64)
    d0, d1, d2, d3 = d[..., 0], d[..., 1], d[..., 2], d[..., 3]
    e0, e1 = d0 + d2, d0 - d2
    e2, e3 = (d1 >> 1) - d3, d1 + (d3 >> 1)
    f = np.stack((e0 + e3, e1 + e2, e1 - e2, e0 - e3), axis=-1)
    f0, f1, f2, f3 = f[..., 0, :], f[..., 1, :], f[..., 2, :], f[..., 3, :]
    g0, g1 = f0 + f2, f0 - f2
    g2, g3 = (f1 >> 1) - f3, f1 + (f3 >> 1)
    h = np.stack((g0 + g3, g1 + g2, g1 - g2, g0 - g3), axis=-2)
    return (h + 32) >> 6


def quant(w, qp, intra):
    """Levels of transform coefficients (any leading axes, 4x4 last)."""
    qbits = 15 + qp // 6
    f = (1 << qbits) // (3 if intra else 6)
    z = (np.abs(w) * MF[qp % 6] + f) >> qbits
    z = np.minimum(z, LEVEL_LIMIT)
    return np.where(w < 0, -z, z)


def dequant(z, qp):
    return (z * V[qp % 6]) << (qp // 6)


def _quant_dc(y, qp, intra, mf00):
    qbits = 15 + qp // 6
    f = (1 << qbits) // (3 if intra else 6)
    z = (np.abs(y) * mf00 + 2 * f) >> (qbits + 1)
    z = np.minimum(z, LEVEL_LIMIT)
    return np.where(y < 0, -z, z)


def luma_dc_levels(dc, qp):
    """Intra 16x16: the 4x4 DC coefficients of a macroblock's blocks -> their levels."""
    y = np.matmul(np.matmul(_H4, dc), _H4) >> 1
    return _quant_dc(y, qp, True, _MF[qp % 6][0])


def luma_dc_dequant(levels, qp):
    """8.5.10: the decoder's DC values of the 16 blocks from their levels."""
    f = np.matmul(np.matmul(_H4, levels), _H4)
    ls = 16 * _V[qp % 6][0]
    if qp >= 36:
        return (f * ls) << (qp // 6 - 6)
    return (f * ls + (1 << (5 - qp // 6))) >> (6 - qp // 6)


def chroma_dc_levels(dc, qpc, intra):
    y = np.matmul(np.matmul(_H2, dc), _H2)
    return _quant_dc(y, qpc, intra, _MF[qpc % 6][0])


def chroma_dc_dequant(levels, qpc):
    """8.5.11 (4:2:0)."""
    f = np.matmul(np.matmul(_H2, levels), _H2)
    return ((f * (16 * _V[qpc % 6][0])) << (qpc // 6)) >> 5


def blocks(plane):
    """(rows, cols) plane -> (rows/4, cols/4, 4, 4)."""
    h, w = plane.shape
    return plane.reshape(h // 4, 4, w // 4, 4).swapaxes(1, 2)


def unblocks(b):
    r, c = b.shape[:2]
    return b.swapaxes(1, 2).reshape(r * 4, c * 4)


# -- colour ----------------------------------------------------------------------------------------
def rgb_to_yuv420(rgb, mb_w, mb_h):
    """RGB (h, w, 3) uint8 -> Y, Cb, Cr planes (int64) padded to whole macroblocks by repeating
    the last row and column. BT.709, limited range (what the stream says)."""
    h, w = rgb.shape[:2]
    pw, ph = mb_w * 16, mb_h * 16
    if pw != w or ph != h:
        rgb = np.pad(rgb, ((0, ph - h), (0, pw - w), (0, 0)), mode="edge")
    f = rgb.astype(np.float32) / 255.0
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    cb = (b - y) / 1.8556
    cr = (r - y) / 1.5748
    yy = np.clip(np.rint(16.0 + 219.0 * y), 0, 255).astype(np.int64)
    cb = cb.reshape(ph // 2, 2, pw // 2, 2).mean(axis=(1, 3))
    cr = cr.reshape(ph // 2, 2, pw // 2, 2).mean(axis=(1, 3))
    cbb = np.clip(np.rint(128.0 + 224.0 * cb), 0, 255).astype(np.int64)
    crr = np.clip(np.rint(128.0 + 224.0 * cr), 0, 255).astype(np.int64)
    return yy, cbb, crr


# -- the encoder -----------------------------------------------------------------------------------
def level_idc(mb_w, mb_h, fps):
    frame = mb_w * mb_h
    rate = frame * fps
    for level, max_fs, max_rate in (
        (30, 1620, 40500), (31, 3600, 108000), (32, 5120, 216000), (40, 8192, 245760),
        (42, 8704, 522240), (50, 22080, 589824), (51, 36864, 983040), (52, 36864, 2073600),
    ):
        if frame <= max_fs and rate <= max_rate:
            return level
    return 52


class H264Encoder:
    """Frames in, NAL units out (each frame one slice). `recon` holds the decoded picture of
    the last frame (Y, Cb, Cr, padded), as any decoder gets it."""

    def __init__(self, width, height, fps=24, qp=DEFAULT_QP, gop=None):
        if width < 2 or height < 2 or width % 2 or height % 2:
            raise VideoError(tr("An MP4 video needs an even width and height."))
        if width > MAX_WIDTH or height > MAX_HEIGHT:
            raise VideoError(
                tr("An MP4 video can be at most {width} x {height} pixels (what Windows plays).", width="%d" % MAX_WIDTH, height="%d" % MAX_HEIGHT)
            )
        self.width, self.height = int(width), int(height)
        self.fps = max(1, int(fps))
        self.qp = max(10, min(40, int(qp)))
        self.qpc = chroma_qp(self.qp)
        self.mb_w = (self.width + 15) // 16
        self.mb_h = (self.height + 15) // 16
        self.gop = int(gop) if gop else max(1, 2 * self.fps)
        self.level = level_idc(self.mb_w, self.mb_h, self.fps)
        self.count = 0
        self.frame_num = 0
        self.idr_id = 0
        self.recon = None
        self.last = None  # the planes of the frame before (to see a frame that is the same)
        self.sps = self._sps()
        self.pps = self._pps()

    # parameter sets
    def _sps(self):
        b = BitWriter()
        b.u(8, 66)  # profile_idc: Baseline
        b.u(8, 0xC0)  # constraint_set0 and constraint_set1: Constrained Baseline
        b.u(8, self.level)
        b.ue(0)  # seq_parameter_set_id
        b.ue(4)  # log2_max_frame_num_minus4: frame_num has 8 bits
        b.ue(2)  # pic_order_cnt_type 2: shown in the order decoded
        b.ue(1)  # max_num_ref_frames
        b.u(1, 0)  # gaps_in_frame_num_value_allowed_flag
        b.ue(self.mb_w - 1)
        b.ue(self.mb_h - 1)
        b.u(1, 1)  # frame_mbs_only_flag
        b.u(1, 1)  # direct_8x8_inference_flag
        crop_r = (self.mb_w * 16 - self.width) // 2
        crop_b = (self.mb_h * 16 - self.height) // 2
        if crop_r or crop_b:
            b.u(1, 1)
            b.ue(0)
            b.ue(crop_r)
            b.ue(0)
            b.ue(crop_b)
        else:
            b.u(1, 0)
        b.u(1, 1)  # vui_parameters_present_flag
        b.u(1, 0)  # aspect_ratio_info_present_flag
        b.u(1, 0)  # overscan_info_present_flag
        b.u(1, 1)  # video_signal_type_present_flag
        b.u(3, 5)  # video_format: unspecified
        b.u(1, 0)  # video_full_range_flag: limited
        b.u(1, 1)  # colour_description_present_flag
        b.u(8, 1)  # colour_primaries BT.709
        b.u(8, 1)  # transfer_characteristics BT.709
        b.u(8, 1)  # matrix_coefficients BT.709
        b.u(1, 0)  # chroma_loc_info_present_flag
        b.u(1, 0)  # timing_info_present_flag (the MP4 has the timing)
        b.u(1, 0)  # nal_hrd_parameters_present_flag
        b.u(1, 0)  # vcl_hrd_parameters_present_flag
        b.u(1, 0)  # pic_struct_present_flag
        b.u(1, 1)  # bitstream_restriction_flag
        b.u(1, 1)  # motion_vectors_over_pic_boundaries_flag
        b.ue(0)  # max_bytes_per_pic_denom
        b.ue(0)  # max_bits_per_mb_denom
        b.ue(16)  # log2_max_mv_length_horizontal
        b.ue(16)  # log2_max_mv_length_vertical
        b.ue(0)  # max_num_reorder_frames: shown as soon as decoded
        b.ue(1)  # max_dec_frame_buffering
        return nal(3, 7, b.trailing())

    def _pps(self):
        b = BitWriter()
        b.ue(0)  # pic_parameter_set_id
        b.ue(0)  # seq_parameter_set_id
        b.u(1, 0)  # entropy_coding_mode_flag: CAVLC
        b.u(1, 0)  # bottom_field_pic_order_in_frame_present_flag
        b.ue(0)  # num_slice_groups_minus1
        b.ue(0)  # num_ref_idx_l0_default_active_minus1
        b.ue(0)  # num_ref_idx_l1_default_active_minus1
        b.u(1, 0)  # weighted_pred_flag
        b.u(2, 0)  # weighted_bipred_idc
        b.se(self.qp - 26)  # pic_init_qp_minus26
        b.se(0)  # pic_init_qs_minus26
        b.se(0)  # chroma_qp_index_offset
        b.u(1, 1)  # deblocking_filter_control_present_flag
        b.u(1, 0)  # constrained_intra_pred_flag
        b.u(1, 0)  # redundant_pic_cnt_present_flag
        return nal(3, 8, b.trailing())

    def _slice_header(self, b, idr, qp=None):
        b.ue(0)  # first_mb_in_slice
        b.ue(7 if idr else 5)  # slice_type I / P (every slice of the picture alike)
        b.ue(0)  # pic_parameter_set_id
        b.u(8, self.frame_num & 0xFF)
        if idr:
            b.ue(self.idr_id)
        else:
            b.u(1, 0)  # num_ref_idx_active_override_flag
            b.u(1, 0)  # ref_pic_list_modification_flag_l0
        if idr:
            b.u(1, 0)  # no_output_of_prior_pics_flag
            b.u(1, 0)  # long_term_reference_flag
        else:
            b.u(1, 0)  # adaptive_ref_pic_marking_mode_flag
        b.se((self.qp if qp is None else qp) - self.qp)  # slice_qp_delta (the PPS has the QP)
        b.ue(1)  # disable_deblocking_filter_idc: off

    def encode(self, rgb):
        """One frame (RGB uint8 array, height x width x 3) -> (NAL units, is key frame)."""
        rgb = np.asarray(rgb, dtype=np.uint8)
        if rgb.shape != (self.height, self.width, 3):
            raise VideoError(
                tr("A frame is {size}, the video is {width} x {height}.", size=rgb.shape[:2], width="%d" % self.width, height="%d" % self.height)
            )
        planes = rgb_to_yuv420(rgb, self.mb_w, self.mb_h)
        idr = self.recon is None or self.count % self.gop == 0
        if idr:
            self.frame_num = 0
            data = self._intra_frame(planes)
            unit = nal(3, 5, data)
            self.idr_id = (self.idr_id + 1) % 2
        else:
            self.frame_num = (self.frame_num + 1) % 256
            same = self.last is not None and all(
                (p == q).all() for p, q in zip(planes, self.last)
            )
            qp = max(10, self.qp - REFINE) if same else self.qp
            unit = nal(2, 1, self._inter_frame(planes, qp))
        self.last = planes
        self.count += 1
        return [unit], idr

    # -- key frames: Intra 16x16, DC prediction -------------------------------------------------
    def _intra_frame(self, planes):
        src_y, src_cb, src_cr = planes
        qp, qpc = self.qp, self.qpc
        rec_y = np.zeros_like(src_y)
        rec_c = [np.zeros_like(src_cb), np.zeros_like(src_cr)]
        nz_y = np.zeros((self.mb_h * 4, self.mb_w * 4), dtype=np.int64)
        nz_c = [np.zeros((self.mb_h * 2, self.mb_w * 2), dtype=np.int64) for _ in range(2)]
        b = BitWriter()
        self._slice_header(b, True)
        for my in range(self.mb_h):
            for mx in range(self.mb_w):
                y0, x0 = my * 16, mx * 16
                # luma prediction (8.3.3, DC)
                left = mx > 0
                top = my > 0
                if left and top:
                    p = (
                        int(rec_y[y0 - 1, x0 : x0 + 16].sum())
                        + int(rec_y[y0 : y0 + 16, x0 - 1].sum())
                        + 16
                    ) >> 5
                elif left:
                    p = (int(rec_y[y0 : y0 + 16, x0 - 1].sum()) + 8) >> 4
                elif top:
                    p = (int(rec_y[y0 - 1, x0 : x0 + 16].sum()) + 8) >> 4
                else:
                    p = 128
                res = src_y[y0 : y0 + 16, x0 : x0 + 16] - p
                w = forward4(blocks(res))  # (4, 4, 4, 4): [by, bx]
                dc_levels = luma_dc_levels(w[:, :, 0, 0], qp)
                ac = quant(w, qp, True)
                ac[:, :, 0, 0] = 0
                d = dequant(ac, qp)
                d[:, :, 0, 0] = luma_dc_dequant(dc_levels, qp)
                rec_y[y0 : y0 + 16, x0 : x0 + 16] = np.clip(unblocks(inverse4(d)) + p, 0, 255)
                cbp_luma = 15 if ac.any() else 0
                # chroma (8.3.4, DC per 4x4 block)
                c_levels = []
                for k in range(2):
                    src = (src_cb, src_cr)[k]
                    rec = rec_c[k]
                    cy0, cx0 = my * 8, mx * 8
                    pred = np.empty((8, 8), dtype=np.int64)
                    for byk in range(2):
                        for bxk in range(2):
                            pred[byk * 4 : byk * 4 + 4, bxk * 4 : bxk * 4 + 4] = _chroma_dc_pred(
                                rec, cx0, cy0, bxk * 4, byk * 4, left, top
                            )
                    res = src[cy0 : cy0 + 8, cx0 : cx0 + 8] - pred
                    w = forward4(blocks(res))  # (2, 2, 4, 4)
                    dcl = chroma_dc_levels(w[:, :, 0, 0], qpc, True)
                    acl = quant(w, qpc, True)
                    acl[:, :, 0, 0] = 0
                    dd = dequant(acl, qpc)
                    dd[:, :, 0, 0] = chroma_dc_dequant(dcl, qpc)
                    rec[cy0 : cy0 + 8, cx0 : cx0 + 8] = np.clip(unblocks(inverse4(dd)) + pred, 0, 255)
                    c_levels.append((dcl, acl))
                if any(acl.any() for _dcl, acl in c_levels):
                    cbp_chroma = 2
                elif any(dcl.any() for dcl, _acl in c_levels):
                    cbp_chroma = 1
                else:
                    cbp_chroma = 0
                # macroblock_layer
                b.ue(1 + 2 + 4 * cbp_chroma + (12 if cbp_luma else 0))  # I_16x16, pred DC
                b.ue(0)  # intra_chroma_pred_mode: DC
                b.se(0)  # mb_qp_delta
                nc = _nc(nz_y, mx * 4, my * 4)
                residual_block(b, [int(v) for v in dc_levels.reshape(16)[ZIGZAG]], nc, 16)
                for blk in range(16):
                    bx, by = BLK_XY[blk]
                    gx, gy = mx * 4 + bx, my * 4 + by
                    if cbp_luma:
                        coeffs = [int(v) for v in ac[by, bx].reshape(16)[ZIGZAG][1:]]
                        nz_y[gy, gx] = residual_block(b, coeffs, _nc(nz_y, gx, gy), 15)
                    else:
                        nz_y[gy, gx] = 0
                self._chroma_residual(b, c_levels, cbp_chroma, nz_c, mx, my)
        self.recon = (rec_y, rec_c[0], rec_c[1])
        return b.trailing()

    def _chroma_residual(self, b, c_levels, cbp_chroma, nz_c, mx, my):
        if cbp_chroma:
            for dcl, _acl in c_levels:
                residual_block(b, [int(v) for v in dcl.reshape(4)], -1, 4)
        for k in range(2):
            acl = c_levels[k][1]
            for blk in range(4):
                bx, by = blk % 2, blk // 2
                gx, gy = mx * 2 + bx, my * 2 + by
                if cbp_chroma == 2:
                    coeffs = [int(v) for v in acl[by, bx].reshape(16)[ZIGZAG][1:]]
                    nz_c[k][gy, gx] = residual_block(b, coeffs, _nc(nz_c[k], gx, gy), 15)
                else:
                    nz_c[k][gy, gx] = 0

    # -- other frames: skip, or the same place of the frame before plus the difference ----------
    def _inter_frame(self, planes, qp):
        qpc = chroma_qp(qp)
        ref = self.recon
        mb_h, mb_w = self.mb_h, self.mb_w
        mvs = self._motion(planes[0], ref[0])  # (mb_h, mb_w, 2): whole pixels, even
        pred = _predict(ref, mvs, mb_h, mb_w)
        # luma: every 4x4 block at once
        w = forward4(blocks(planes[0] - pred[0]))
        lv_y = quant(w, qp, False)
        rec_y = np.clip(pred[0] + unblocks(inverse4(dequant(lv_y, qp))), 0, 255)
        rec_c, lv_c = [], []
        for k in (1, 2):
            w = forward4(blocks(planes[k] - pred[k]))  # (mb_h*2, mb_w*2, 4, 4)
            dc = w[:, :, 0, 0].reshape(mb_h, 2, mb_w, 2).swapaxes(1, 2)
            dcl = chroma_dc_levels(dc, qpc, False)  # (mb_h, mb_w, 2, 2)
            acl = quant(w, qpc, False)
            acl[:, :, 0, 0] = 0
            dd = dequant(acl, qpc)
            dd[:, :, 0, 0] = chroma_dc_dequant(dcl, qpc).swapaxes(1, 2).reshape(
                mb_h * 2, mb_w * 2
            )
            rec_c.append(np.clip(pred[k] + unblocks(inverse4(dd)), 0, 255))
            lv_c.append((dcl, acl))
        # (levels that change no pixel of the prediction are not worth their bits)
        same = _mb_same(rec_y, pred[0], 16, mb_h, mb_w)
        for k in (1, 2):
            same &= _mb_same(rec_c[k - 1], pred[k], 8, mb_h, mb_w)
        if same.any():
            ly = lv_y.reshape(mb_h, 4, mb_w, 4, 4, 4)
            ly[same[:, None, :, None].repeat(4, 1).repeat(4, 3)] = 0
            for dcl, acl in lv_c:
                dcl[same] = 0
                ac = acl.reshape(mb_h, 2, mb_w, 2, 4, 4)
                ac[same[:, None, :, None].repeat(2, 1).repeat(2, 3)] = 0
        self.recon = (rec_y, rec_c[0], rec_c[1])
        self.mvs = mvs
        # what each macroblock has to code
        y_any = (lv_y != 0).any(axis=(2, 3))  # (mb_h*4, mb_w*4)
        y8 = y_any.reshape(mb_h, 2, 2, mb_w, 2, 2).any(axis=(2, 5))  # [my, i, mx, j]
        c_dc = np.zeros((mb_h, mb_w), dtype=bool)
        c_ac = np.zeros((mb_h, mb_w), dtype=bool)
        for dcl, acl in lv_c:
            c_dc |= (dcl != 0).any(axis=(2, 3))
            c_ac |= (acl != 0).any(axis=(2, 3)).reshape(mb_h, 2, mb_w, 2).any(axis=(1, 3))
        residual = y8.any(axis=(1, 3)) | c_dc | c_ac
        nz_y = np.zeros((mb_h * 4, mb_w * 4), dtype=np.int64)
        nz_c = [np.zeros((mb_h * 2, mb_w * 2), dtype=np.int64) for _ in range(2)]
        quarter = [[(int(v[0]) * 4, int(v[1]) * 4) for v in row] for row in mvs]
        b = BitWriter()
        self._slice_header(b, False, qp)
        skip = 0
        for my in range(mb_h):
            for mx in range(mb_w):
                mv = quarter[my][mx]
                if not residual[my, mx] and mv == _skip_mv(quarter, mx, my, mb_w):
                    skip += 1
                    continue
                b.ue(skip)  # mb_skip_run
                skip = 0
                cbp_luma = 0
                for i8 in range(4):
                    if y8[my, i8 // 2, mx, i8 % 2]:
                        cbp_luma |= 1 << i8
                cbp_chroma = 2 if c_ac[my, mx] else (1 if c_dc[my, mx] else 0)
                mvp = _mv_pred(quarter, mx, my, mb_w)
                b.ue(0)  # mb_type P_L0_16x16
                b.se(mv[0] - mvp[0])  # mvd_l0 x (quarter pixels)
                b.se(mv[1] - mvp[1])  # mvd_l0 y
                b.ue(_INTER_CBP_CODE[cbp_luma | (cbp_chroma << 4)])
                if cbp_luma or cbp_chroma:
                    b.se(0)  # mb_qp_delta
                for blk in range(16):
                    bx, by = BLK_XY[blk]
                    gx, gy = mx * 4 + bx, my * 4 + by
                    if cbp_luma & (1 << (blk // 4)):
                        coeffs = [int(v) for v in lv_y[gy, gx].reshape(16)[ZIGZAG]]
                        nz_y[gy, gx] = residual_block(b, coeffs, _nc(nz_y, gx, gy), 16)
                levels = [
                    (lv_c[k][0][my, mx], lv_c[k][1][my * 2 : my * 2 + 2, mx * 2 : mx * 2 + 2])
                    for k in range(2)
                ]
                self._chroma_residual(b, levels, cbp_chroma, nz_c, mx, my)
        if skip:
            b.ue(skip)
        return b.trailing()

    # -- motion ---------------------------------------------------------------------------------
    def _motion(self, src, ref):
        """A motion (whole pixels, both even, so chroma needs no in-between samples) for each
        macroblock: a small diamond search around the likely ones, only where the macroblock
        changed. 0 where nothing moved."""
        mb_h, mb_w = self.mb_h, self.mb_w
        mvs = np.zeros((mb_h, mb_w, 2), dtype=np.int64)
        if not MOTION_RANGE:
            return mvs
        r = MOTION_RANGE
        pad = np.pad(ref, r, mode="edge")
        last = getattr(self, "mvs", None)
        for my in range(mb_h):
            for mx in range(mb_w):
                y0, x0 = my * 16, mx * 16
                block = src[y0 : y0 + 16, x0 : x0 + 16]
                seen = {}

                def cost(dx, dy):
                    key = (dx, dy)
                    if key not in seen:
                        if abs(dx) > r or abs(dy) > r:
                            seen[key] = None
                        else:
                            area = pad[y0 + r + dy : y0 + r + dy + 16, x0 + r + dx : x0 + r + dx + 16]
                            # (a small price for each pixel moved: still parts stay still)
                            seen[key] = int(np.abs(block - area).sum()) + 4 * (abs(dx) + abs(dy))
                    return seen[key]

                if cost(0, 0) <= 512:  # (barely changed: a refinement, not a motion)
                    continue
                starts = [(0, 0)]
                if mx > 0:
                    starts.append(tuple(mvs[my, mx - 1]))
                if my > 0:
                    starts.append(tuple(mvs[my - 1, mx]))
                if last is not None and last.shape == mvs.shape:
                    starts.append(tuple(last[my, mx]))
                best = min((s for s in starts if cost(*s) is not None), key=lambda s: cost(*s))
                for step in (8, 4, 2):
                    for _round in range(16):
                        moved = False
                        for ddx, ddy in ((step, 0), (-step, 0), (0, step), (0, -step)):
                            c = (best[0] + ddx, best[1] + ddy)
                            if cost(*c) is not None and cost(*c) < cost(*best):
                                best, moved = c, True
                        if not moved:
                            break
                mvs[my, mx] = best
        return mvs


def _predict(ref, mvs, mb_h, mb_w):
    """The prediction of every macroblock from the frame before, moved by its motion; samples
    outside the picture are its edge ones, as a decoder takes them (8.4.2.2)."""
    if not mvs.any():
        return ref
    r = int(np.abs(mvs).max())
    out = []
    for k, plane in enumerate(ref):
        size = 16 if k == 0 else 8
        div = 1 if k == 0 else 2
        pr = r // div + 1
        pad = np.pad(plane, pr, mode="edge")
        pred = plane.copy()
        for my, mx in zip(*np.nonzero(mvs.any(axis=2))):  # (the others stay where they are)
            dx, dy = int(mvs[my, mx, 0]) // div, int(mvs[my, mx, 1]) // div
            y0, x0 = my * size, mx * size
            pred[y0 : y0 + size, x0 : x0 + size] = pad[
                y0 + pr + dy : y0 + pr + dy + size, x0 + pr + dx : x0 + pr + dx + size
            ]
        out.append(pred)
    return tuple(out)


def _neighbour(quarter, mx, my, mb_w):
    """(available, motion) of a macroblock (every macroblock of a P picture here is inter
    with reference 0)."""
    if mx < 0 or my < 0 or mx >= mb_w:
        return False, (0, 0)
    return True, quarter[my][mx]


def _mv_pred(quarter, mx, my, mb_w):
    """8.4.1.3: the predicted motion of a 16x16 partition (median of left, above and above
    right, or above left when above right is not there)."""
    a_ok, a = _neighbour(quarter, mx - 1, my, mb_w)
    b_ok, b = _neighbour(quarter, mx, my - 1, mb_w)
    c_ok, c = _neighbour(quarter, mx + 1, my - 1, mb_w)
    if not c_ok:
        c_ok, c = _neighbour(quarter, mx - 1, my - 1, mb_w)
    if not b_ok and not c_ok and a_ok:
        b_ok, b, c_ok, c = a_ok, a, a_ok, a
    found = [ok for ok in (a_ok, b_ok, c_ok)]
    if found.count(True) == 1:
        return (a, b, c)[found.index(True)]
    return (sorted((a[0], b[0], c[0]))[1], sorted((a[1], b[1], c[1]))[1])


def _skip_mv(quarter, mx, my, mb_w):
    """8.4.1.1: the motion a P_Skip macroblock takes."""
    a_ok, a = _neighbour(quarter, mx - 1, my, mb_w)
    b_ok, b = _neighbour(quarter, mx, my - 1, mb_w)
    if not a_ok or not b_ok or a == (0, 0) or b == (0, 0):
        return (0, 0)
    return _mv_pred(quarter, mx, my, mb_w)


def _mb_same(a, b, size, mb_h, mb_w):
    """(mb_h, mb_w) booleans: where two planes are equal macroblock by macroblock."""
    return (a == b).reshape(mb_h, size, mb_w, size).all(axis=(1, 3))


def _nc(nz, gx, gy):
    """nC of the block at (gx, gy) of a picture's block grid (9.2.1; one slice per picture, so a
    block is available when it is in the picture)."""
    if gx > 0 and gy > 0:
        return (int(nz[gy, gx - 1]) + int(nz[gy - 1, gx]) + 1) >> 1
    if gx > 0:
        return int(nz[gy, gx - 1])
    if gy > 0:
        return int(nz[gy - 1, gx])
    return 0


def _chroma_dc_pred(rec, cx0, cy0, xo, yo, left, top):
    """8.3.4.1-3: DC prediction of the chroma 4x4 block at (xo, yo) of the macroblock."""
    s_top = int(rec[cy0 - 1, cx0 + xo : cx0 + xo + 4].sum()) if top else None
    s_left = int(rec[cy0 + yo : cy0 + yo + 4, cx0 - 1].sum()) if left else None
    if (xo == 0 and yo == 0) or (xo > 0 and yo > 0):
        if s_top is not None and s_left is not None:
            return (s_top + s_left + 4) >> 3
        if s_left is not None:
            return (s_left + 2) >> 2
        if s_top is not None:
            return (s_top + 2) >> 2
        return 128
    if xo > 0:  # and yo == 0
        if s_top is not None:
            return (s_top + 2) >> 2
        if s_left is not None:
            return (s_left + 2) >> 2
        return 128
    if s_left is not None:  # xo == 0, yo > 0
        return (s_left + 2) >> 2
    if s_top is not None:
        return (s_top + 2) >> 2
    return 128


# -- the MP4 file ----------------------------------------------------------------------------------
def _box(kind, *parts):
    payload = b"".join(parts)
    return struct.pack(">I", 8 + len(payload)) + kind + payload


def _full(kind, version, flags, *parts):
    return _box(kind, struct.pack(">I", (version << 24) | flags), *parts)


_MATRIX = struct.pack(">9I", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)


class Mp4Writer:
    """An MP4 with one H.264 video track. Frames go to the file as they come (the 'mdat');
    close() writes the index ('moov')."""

    def __init__(self, path, width, height, fps, qp=DEFAULT_QP):
        if fps < 1:
            raise VideoError(tr("A video needs at least one frame a second."))
        self.encoder = H264Encoder(width, height, fps, qp)
        self.path = path
        self.width, self.height, self.fps = int(width), int(height), int(fps)
        self.sizes = []
        self.keys = []
        self.closed = False
        self.handle = open(path, "wb")
        self.handle.write(_box(b"ftyp", b"isom", struct.pack(">I", 512), b"isomiso2avc1mp41"))
        self._mdat_at = self.handle.tell()
        self.handle.write(struct.pack(">I", 0) + b"mdat")

    def add(self, rgb, stride=None):
        """One more frame: RGB bytes (3 a pixel, rows from the top; `stride` bytes a row when
        rows are padded) or an array height x width x 3."""
        if self.closed:
            raise VideoError(tr("The video is already finished."))
        if isinstance(rgb, np.ndarray):
            frame = rgb
        else:
            row = stride or self.width * 3
            data = np.frombuffer(rgb, dtype=np.uint8)
            if data.size < row * (self.height - 1) + self.width * 3:
                raise VideoError(tr("A frame has fewer pixels than the video."))
            if data.size < row * self.height:
                data = np.concatenate((data, np.zeros(row * self.height - data.size, np.uint8)))
            frame = data[: row * self.height].reshape(self.height, row)[:, : self.width * 3]
            frame = frame.reshape(self.height, self.width, 3)
        units, key = self.encoder.encode(frame)
        sample = b"".join(struct.pack(">I", len(u)) + u for u in units)
        self.handle.write(sample)
        self.sizes.append(len(sample))
        if key:
            self.keys.append(len(self.sizes))

    def close(self):
        if self.closed:
            return
        self.closed = True
        h = self.handle
        try:
            end = h.tell()
            if end - self._mdat_at >= 2 ** 32:
                raise VideoError(tr("The video is larger than 4 GB: make it smaller or shorter."))
            h.write(self._moov())
            h.seek(self._mdat_at)
            h.write(struct.pack(">I", end - self._mdat_at))
        finally:
            h.close()

    def abort(self):
        self.closed = True
        try:
            self.handle.close()
        except Exception:
            pass

    def _moov(self):
        n = len(self.sizes)
        scale = self.fps * 1000
        duration = n * 1000  # in the track's time scale (a frame is 1000)
        movie_ms = int(round(n * 1000.0 / self.fps))
        enc = self.encoder
        sps, pps = enc.sps, enc.pps
        mvhd = _full(
            b"mvhd", 0, 0,
            struct.pack(">IIII", 0, 0, 1000, movie_ms),
            struct.pack(">IH", 0x10000, 0x100), b"\0" * 10, _MATRIX, b"\0" * 24,
            struct.pack(">I", 2),
        )
        tkhd = _full(
            b"tkhd", 0, 3,
            struct.pack(">IIIII", 0, 0, 1, 0, movie_ms), b"\0" * 8,
            struct.pack(">hhhH", 0, 0, 0, 0), _MATRIX,
            struct.pack(">II", self.width << 16, self.height << 16),
        )
        mdhd = _full(b"mdhd", 0, 0, struct.pack(">IIIIHH", 0, 0, scale, duration, 0x55C4, 0))
        hdlr = _full(b"hdlr", 0, 0, struct.pack(">I", 0), b"vide", b"\0" * 12, b"VideoHandler\0")
        avcc = _box(
            b"avcC",
            bytes((1, sps[1], sps[2], sps[3], 0xFF, 0xE1)), struct.pack(">H", len(sps)), sps,
            bytes((1,)), struct.pack(">H", len(pps)), pps,
        )
        avc1 = _box(
            b"avc1",
            b"\0" * 6, struct.pack(">H", 1), b"\0" * 16,
            struct.pack(">HHIIIH", self.width, self.height, 0x480000, 0x480000, 0, 1),
            bytes((12,)) + b"Fission 180".ljust(31, b"\0"),
            struct.pack(">Hh", 0x18, -1), avcc,
        )
        stsd = _full(b"stsd", 0, 0, struct.pack(">I", 1), avc1)
        stts = _full(b"stts", 0, 0, struct.pack(">III", 1, n, 1000))
        stss = _full(b"stss", 0, 0, struct.pack(">I", len(self.keys)),
                     b"".join(struct.pack(">I", k) for k in self.keys))
        stsc = _full(b"stsc", 0, 0, struct.pack(">IIII", 1, 1, n, 1))
        stsz = _full(b"stsz", 0, 0, struct.pack(">II", 0, n),
                     b"".join(struct.pack(">I", s) for s in self.sizes))
        stco = _full(b"stco", 0, 0, struct.pack(">II", 1, self._mdat_at + 8))
        stbl = _box(b"stbl", stsd, stts, stss, stsc, stsz, stco)
        vmhd = _full(b"vmhd", 0, 1, b"\0" * 8)
        dinf = _box(b"dinf", _full(b"dref", 0, 0, struct.pack(">I", 1), _full(b"url ", 0, 1)))
        minf = _box(b"minf", vmhd, dinf, stbl)
        mdia = _box(b"mdia", mdhd, hdlr, minf)
        trak = _box(b"trak", tkhd, mdia)
        return _box(b"moov", mvhd, trak)


def _walk(data, start, end):
    at = start
    while at + 8 <= end:
        (size,) = struct.unpack(">I", data[at : at + 4])
        if size < 8 or at + size > end:
            raise VideoError("a damaged box at byte %d" % at)  # no-tr
        yield data[at + 4 : at + 8], at + 8, at + size
        at += size


def mp4_info(path):
    """What an MP4 written by Mp4Writer holds: {"codec", "width", "height", "frames", "fps",
    "keys" (sync samples, from 1), "sizes", "samples_in_file"}. VideoError when it is not."""
    with open(path, "rb") as handle:
        data = handle.read()
    if data[4:8] != b"ftyp":
        raise VideoError("%s is not an MP4 file." % path)  # no-tr
    info = {"codec": None, "width": 0, "height": 0, "frames": 0, "fps": 0.0, "keys": [],
            "sizes": [], "samples_in_file": False, "mdat": None, "offsets": []}
    containers = {b"moov", b"trak", b"mdia", b"minf", b"stbl"}

    def visit(start, end):
        for kind, a, b in _walk(data, start, end):
            if kind in containers:
                visit(a, b)
            elif kind == b"mdat":
                info["mdat"] = (a, b)
            elif kind == b"mdhd":
                info["timescale"] = struct.unpack(">I", data[a + 12 : a + 16])[0]
            elif kind == b"stsd":
                entry = a + 8
                info["codec"] = data[entry + 4 : entry + 8].decode("ascii", "replace")
                info["width"], info["height"] = struct.unpack(">HH", data[entry + 32 : entry + 36])
            elif kind == b"stts":
                count, delta = struct.unpack(">II", data[a + 8 : a + 16])
                info["delta"] = delta
            elif kind == b"stss":
                (n,) = struct.unpack(">I", data[a + 4 : a + 8])
                info["keys"] = list(struct.unpack(">%dI" % n, data[a + 8 : a + 8 + 4 * n]))
            elif kind == b"stsz":
                (n,) = struct.unpack(">I", data[a + 8 : a + 12])
                info["sizes"] = list(struct.unpack(">%dI" % n, data[a + 12 : a + 12 + 4 * n]))
            elif kind == b"stco":
                (n,) = struct.unpack(">I", data[a + 4 : a + 8])
                info["offsets"] = list(struct.unpack(">%dI" % n, data[a + 8 : a + 8 + 4 * n]))

    visit(0, len(data))
    info["frames"] = len(info["sizes"])
    if info.get("timescale") and info.get("delta"):
        info["fps"] = info["timescale"] / float(info["delta"])
    if info["mdat"] and info["offsets"]:
        start = info["offsets"][0]
        info["samples_in_file"] = (
            info["mdat"][0] <= start and start + sum(info["sizes"]) <= info["mdat"][1]
        )
    return info
