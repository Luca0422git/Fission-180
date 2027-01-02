# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pictures of the RENDER workspace (docs/fission180/dev/briefs/track-f.md): the environments that
light a design, reading and writing OpenEXR (what the renderer reads and writes: linear light in
numbers, not a picture for a screen), and the PNG made of it. numpy only: no FreeCAD, no Qt.

The environments are computed here, lamp by lamp: no photograph and no picture of anybody else.
A picture of an environment is a map of all directions: its left and right edges are -X, its middle
+X, the quarter to the left of the middle +Y, the one to the right -Y (a design's front); its top
row is straight up (+Z).
"""

import math
import struct
import zlib

import numpy as np
from .i18n import tr

EXR_MAGIC = b"\x76\x2f\x31\x01"
HALF, FLOAT = 1, 2
ENV_WIDTH = 2048


class PictureError(ValueError):
    """A picture cannot be read or written (the message says why, in a sentence)."""


# -- the screen's curve ------------------------------------------------------------------------
KNEE = 0.8  # light up to here is shown as it is; above it rolls off towards white


def to_linear(color):
    """Screen colours (0..1, what a look stores) as linear light."""
    c = np.clip(np.asarray(color, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_screen(light):
    """Linear light 0..1 as screen colours 0..1 (the sRGB curve)."""
    c = np.clip(np.asarray(light, dtype=np.float32), 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1.0 / 2.4) - 0.055)


def roll_off(light):
    """Light brighter than the screen can show, brought under 1 softly: a lamp's reflection
    keeps its edge instead of becoming a flat white patch. Up to KNEE nothing changes, so a
    red part keeps its red."""
    x = np.maximum(np.asarray(light, dtype=np.float32), 0.0)
    span = 1.0 - KNEE
    return np.where(x <= KNEE, x, KNEE + span * (1.0 - np.exp(-(x - KNEE) / span)))


def developed(rgba, exposure=0.0, background=None, transparent=False):
    """The PNG's pixels (uint8, h x w x 3, or x 4 when transparent) of the renderer's linear
    picture (h x w x 4, colour already multiplied by its alpha). exposure: in stops.
    background: a screen colour put behind what the picture leaves open, or an amount of light
    for every pixel (h x w x 3): the environment as the camera sees it."""
    rgba = np.nan_to_num(np.asarray(rgba, dtype=np.float32), nan=0.0, posinf=1e6, neginf=0.0)
    alpha = np.clip(rgba[..., 3:4], 0.0, 1.0)
    stop = float(2.0 ** float(exposure))
    light = rgba[..., :3] * stop
    if not transparent and background is None:
        return _bytes(to_screen(roll_off(light)))
    # (what covers a pixel by half is developed at its full strength, then laid on by half)
    full = light / np.maximum(alpha, 1e-6)
    seen = to_screen(roll_off(np.where(alpha > 1e-6, full, 0.0)))
    if transparent:
        return np.concatenate([_bytes(seen), _bytes(alpha)], axis=-1)
    # laid on in light, as a camera's pixel would add them up
    if np.ndim(background) == 3:
        behind = roll_off(np.asarray(background, dtype=np.float32) * stop)
    else:
        behind = to_linear(background).astype(np.float32)
    return _bytes(to_screen(np.minimum(1.0, _light_of(seen) * alpha + behind * (1.0 - alpha))))


def _light_of(screen):
    return to_linear(screen).astype(np.float32)


def _bytes(values):
    return (np.clip(values, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)


# -- PNG ------------------------------------------------------------------------------------------
def png_bytes(pixels):
    """A PNG file of uint8 pixels (h x w x 3 or x 4), marked sRGB."""
    pixels = np.asarray(pixels, dtype=np.uint8)
    h, w, channels = pixels.shape
    rows = pixels.reshape(h, w * channels)
    up = rows.copy()
    up[1:] -= rows[:-1]  # (each row as the difference from the one above: packs far better)
    lines = np.concatenate([np.full((h, 1), 2, dtype=np.uint8), up], axis=1)

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    head = struct.pack(">IIBBBBB", w, h, 8, 6 if channels == 4 else 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"sRGB", b"\x00")
        + chunk(b"IDAT", zlib.compress(lines.tobytes(), 6))
        + chunk(b"IEND", b"")
    )


# -- smaller copies ---------------------------------------------------------------------------------
def shrunk(pixels, most):
    """A copy whose longer side has at most `most` pixels: the mean of each square of them."""
    step = max(1, -(-max(pixels.shape[:2]) // int(most)))
    if step == 1:
        return pixels
    h, w = pixels.shape[0] // step * step, pixels.shape[1] // step * step
    cells = pixels[:h, :w].reshape(h // step, step, w // step, step, -1).astype(np.float32)
    return (cells.mean(axis=(1, 3)) + 0.5).astype(np.uint8)


def side_by_side(pictures, most, gap=6):
    """Pictures of one size in rows, from the left and from the top, in one no bigger than
    `most`."""
    across = int(math.ceil(math.sqrt(len(pictures))))
    small = [shrunk(p, max(16, most // across - gap)) for p in pictures]
    h, w, deep = small[0].shape
    down = -(-len(small) // across)
    out = np.full((down * (h + gap) - gap, across * (w + gap) - gap, deep), 255, dtype=np.uint8)
    for i, one in enumerate(small):
        y, x = i // across * (h + gap), i % across * (w + gap)
        out[y : y + h, x : x + w] = one
    return out


# -- OpenEXR ----------------------------------------------------------------------------------------
def write_exr(path, rgb, whole=False):
    """Write linear light (h x w x 3, floats) as an OpenEXR file: 16 bit numbers, packed (whole:
    32 bit ones, for heights, whose small differences count). h x w: one grey channel."""
    rgb = np.clip(np.asarray(rgb, dtype=np.float32), 0.0, 65000.0)
    h, w = rgb.shape[:2]
    names = (b"B", b"G", b"R") if rgb.ndim == 3 else (b"Y",)
    planes = rgb.reshape(h, w, len(names))[:, :, ::-1].astype("<f4" if whole else "<f2")  # B, G, R: channels are stored in this order
    box = struct.pack("<4i", 0, 0, w - 1, h - 1)
    channels = b"".join(n + b"\0" + struct.pack("<iB3xii", FLOAT if whole else HALF, 0, 1, 1) for n in names)
    header = (
        EXR_MAGIC
        + struct.pack("<i", 2)
        + _attribute(b"channels", b"chlist", channels + b"\0")
        + _attribute(b"compression", b"compression", b"\x03")
        + _attribute(b"dataWindow", b"box2i", box)
        + _attribute(b"displayWindow", b"box2i", box)
        + _attribute(b"lineOrder", b"lineOrder", b"\0")
        + _attribute(b"pixelAspectRatio", b"float", struct.pack("<f", 1.0))
        + _attribute(b"screenWindowCenter", b"v2f", struct.pack("<2f", 0.0, 0.0))
        + _attribute(b"screenWindowWidth", b"float", struct.pack("<f", 1.0))
        + b"\0"
    )
    blocks = []
    for top in range(0, h, 16):
        raw = planes[top : top + 16].transpose(0, 2, 1).tobytes()  # line by line, B then G then R
        packed = zlib.compress(_mixed(raw), 4)
        blocks.append((top, packed if len(packed) < len(raw) else raw))
    place = len(header) + 8 * len(blocks)
    table, body = [], []
    for top, data in blocks:
        table.append(struct.pack("<Q", place))
        body.append(struct.pack("<ii", top, len(data)) + data)
        place += 8 + len(data)
    with open(path, "wb") as handle:
        handle.write(header + b"".join(table) + b"".join(body))


def _attribute(name, kind, value):
    return name + b"\0" + kind + b"\0" + struct.pack("<i", len(value)) + value


def _mixed(raw):
    """OpenEXR's order of bytes before packing: the even ones, the odd ones, then each as the
    difference from the one before."""
    data = np.frombuffer(raw, dtype=np.uint8)
    data = np.concatenate([data[0::2], data[1::2]]).astype(np.int16)
    out = data.copy()
    out[1:] = data[1:] - data[:-1] + 128
    return (out & 255).astype(np.uint8).tobytes()


def _unmixed(packed):
    data = np.frombuffer(packed, dtype=np.uint8).astype(np.int64)
    data[1:] -= 128
    data = (np.cumsum(data) & 255).astype(np.uint8)
    half = (len(data) + 1) // 2
    out = np.empty(len(data), dtype=np.uint8)
    out[0::2] = data[:half]
    out[1::2] = data[half:]
    return out.tobytes()


class Shrunk:
    """A picture taken in strip by strip and kept no bigger than `most` pixels wide and high: each
    pixel kept is the mean of those it covers, so no light is lost. (20000 x 10000 pixels at once
    were more memory than most computers have, and Fission 180 ended.)"""

    STRIP = 64  # rows kept at a time

    def __init__(self, height, width, most):
        self.rows_each = max(1, -(-height // most))  # rows that become one
        self.width = min(width, most)
        self.kept, self.waiting, self.count = [], [], 0

    def add(self, rows):
        """Rows from the top down: n x width x 3."""
        self.waiting.append(np.asarray(rows, dtype=np.float32))
        self.count += len(rows)
        if self.count >= self.STRIP * self.rows_each:
            strip = np.concatenate(self.waiting)
            whole = self.STRIP * self.rows_each * (len(strip) // (self.STRIP * self.rows_each))
            for first in range(0, whole, self.STRIP * self.rows_each):
                self._keep(strip[first : first + self.STRIP * self.rows_each])
            self.waiting, self.count = [strip[whole:]], len(strip) - whole

    def _keep(self, strip):
        from .render_light import resized

        self.kept.append(resized(strip, -(-len(strip) // self.rows_each), self.width))

    def picture(self):
        if self.count:
            self._keep(np.concatenate(self.waiting))
        self.waiting, self.count = [], 0
        return np.concatenate(self.kept)


def read_exr(path, most=None):
    """The renderer's picture: h x w x 4 floats (red, green, blue, alpha; alpha 1 when the file
    has none). Reads what the renderer writes: whole lines, not packed or packed with zip.
    most: a person's picture, as big as it likes: red, green, blue, at most so many pixels wide."""
    with open(path, "rb") as handle:
        data = handle.read()
    try:
        return _read_exr(data, most)
    except (struct.error, IndexError, KeyError, ValueError, zlib.error) as exc:
        if isinstance(exc, PictureError):
            raise
        raise PictureError(tr("The renderer's picture cannot be read ({error}).", error=str(exc)))


def _read_exr(data, most=None):
    if data[:4] != EXR_MAGIC:
        raise PictureError(tr("The renderer's picture is not an OpenEXR file."))
    if struct.unpack_from("<i", data, 4)[0] & 0x1A00:
        raise PictureError(tr("The renderer's picture is an OpenEXR file of a kind not read here."))
    at, found = 8, {}
    while data[at] != 0:
        end = data.index(b"\0", at)
        name, at = data[at:end], end + 1
        at = data.index(b"\0", at) + 1  # (its type: the name says enough)
        size = struct.unpack_from("<i", data, at)[0]
        found[name], at = data[at + 4 : at + 4 + size], at + 4 + size
    at += 1
    packing = found[b"compression"][0]
    lines = {0: 1, 2: 1, 3: 16}.get(packing)
    if lines is None:
        raise PictureError(tr("The renderer's picture is packed in a way not read here ({packing}).", packing="%d" % (packing),))
    x0, y0, x1, y1 = struct.unpack("<4i", found[b"dataWindow"])
    w, h = x1 - x0 + 1, y1 - y0 + 1
    if w < 1 or h < 1 or w > 65536 or h > 65536:
        raise PictureError(tr("The renderer's picture has no sensible size."))
    channels, pos, listed = [], 0, found[b"channels"]
    while listed[pos] != 0:
        end = listed.index(b"\0", pos)
        kind = struct.unpack_from("<i", listed, end + 1)[0]
        channels.append((listed[pos:end].decode("ascii"), {HALF: "<f2", FLOAT: "<f4"}[kind]))
        pos = end + 17
    sizes = [np.dtype(kind).itemsize * w for _name, kind in channels]
    shrunk = Shrunk(h, w, most) if most else None
    out = np.ones((h if shrunk is None else lines, w, 4), dtype=np.float32)
    count = (h + lines - 1) // lines
    for offset in struct.unpack_from("<%dQ" % count, data, at):
        top, size = struct.unpack_from("<ii", data, offset)
        block = data[offset + 8 : offset + 8 + size]
        rows = min(lines, h - (top - y0))
        whole = rows * sum(sizes)
        if packing and size < whole:
            block = _unmixed(zlib.decompress(block))
        if len(block) != whole:
            raise PictureError(tr("The renderer's picture is cut off."))
        pos, at_row = 0, top - y0 if shrunk is None else 0
        for row in range(rows):
            for (name, kind), size in zip(channels, sizes):
                if name in "RGBA":
                    out[at_row + row, :, "RGBA".index(name)] = np.frombuffer(
                        block, dtype=kind, count=w, offset=pos
                    )
                pos += size
        if shrunk is not None:
            shrunk.add(np.nan_to_num(out[:rows, :, :3], nan=0.0, posinf=65000.0, neginf=0.0).copy())
    return out if shrunk is None else shrunk.picture()


# -- environments --------------------------------------------------------------------------------
def directions(width):
    """The unit direction of every pixel of a map `width` wide (h x w x 3)."""
    height = width // 2
    theta = math.pi * (np.arange(height) + 0.5) / height
    phi = math.pi - 2.0 * math.pi * (np.arange(width) + 0.5) / width
    down = np.sin(theta)[:, None]
    out = np.empty((height, width, 3), dtype=np.float32)
    out[..., 0] = down * np.cos(phi)[None, :]
    out[..., 1] = down * np.sin(phi)[None, :]
    out[..., 2] = np.cos(theta)[:, None]
    return out


def seen(light, d):
    """The environment `light` in the directions d (... x 3, unit), between its pixels."""
    height, width = light.shape[:2]
    x = (math.pi - np.arctan2(d[..., 1], d[..., 0])) / (2.0 * math.pi) * width - 0.5
    y = np.arccos(np.clip(d[..., 2], -1.0, 1.0)) / math.pi * height - 0.5
    left, top = np.floor(x), np.floor(y)
    right, down = (x - left)[..., None], (y - top)[..., None]
    c0 = left.astype(np.int64) % width
    r0 = top.astype(np.int64)
    c1, r1 = (c0 + 1) % width, np.clip(r0 + 1, 0, height - 1)
    r0 = np.clip(r0, 0, height - 1)
    upper = light[r0, c0] * (1.0 - right) + light[r0, c1] * right
    lower = light[r1, c0] * (1.0 - right) + light[r1, c1] * right
    return (upper * (1.0 - down) + lower * down).astype(np.float32)


def out_of_focus(light, radius):
    """A picture (h x w x 3) blurred as a lens blurs what is far away: each point becomes an even disc
    of this radius (pixels). The outermost `ceil(radius)` rows and columns are used up: the
    result is that much smaller on every side."""
    edge = int(math.ceil(radius))
    if edge < 1:
        return light
    y, x = np.mgrid[-edge : edge + 1, -edge : edge + 1]
    disc = np.clip(radius + 0.5 - np.hypot(x, y), 0.0, 1.0)
    disc /= disc.sum()
    height, width = light.shape[:2]
    shape = [_easy(height + 2 * edge), _easy(width + 2 * edge)]
    wave = np.fft.rfft2(disc, s=shape)
    out = np.empty((height - 2 * edge, width - 2 * edge, 3), dtype=np.float32)
    for channel in range(3):
        whole = np.fft.irfft2(np.fft.rfft2(light[..., channel], s=shape) * wave, s=shape)
        out[..., channel] = whole[2 * edge : height, 2 * edge : width]
    return np.maximum(out, 0.0)


def _easy(count):
    """The next number a Fourier transform is quick with (only factors 2, 3 and 5)."""
    while True:
        left = count
        for factor in (2, 3, 5):
            while left % factor == 0:
                left //= factor
        if left == 1:
            return count
        count += 1


def behind(sky, camera, size, radius):
    """The environment behind the design in a picture of this size (width, height), out of focus by
    `radius` pixels. A very wide blur is worked out on a smaller picture: nobody sees its pixels."""
    width, height = size
    less = 1 if radius < 24.0 else int(radius // 12.0)
    if less > 1:
        small = (max(2, -(-width // less)), max(2, -(-height // less)))
        rough = behind(sky, camera, small, radius * min(small) / float(min(size)))
        x = (np.arange(width) + 0.5) * small[0] / width - 0.5
        y = (np.arange(height) + 0.5) * small[1] / height - 0.5
        return _between(rough, x, y)
    edge = int(math.ceil(radius))
    looks = camera.looks(width, height, -edge, height + edge, beside=edge)
    return out_of_focus(seen(sky, looks), radius)


def _between(picture, x, y):
    """A picture looked up between its pixels, for whole rows and columns."""
    height, width = picture.shape[:2]
    c0, r0 = np.clip(np.floor(x), 0, width - 1).astype(int), np.clip(np.floor(y), 0, height - 1).astype(int)
    c1, r1 = np.minimum(c0 + 1, width - 1), np.minimum(r0 + 1, height - 1)
    right, down = np.clip(x - c0, 0, 1)[None, :, None], np.clip(y - r0, 0, 1)[:, None, None]
    upper = picture[r0][:, c0] * (1 - right) + picture[r0][:, c1] * right
    lower = picture[r1][:, c0] * (1 - right) + picture[r1][:, c1] * right
    return (upper * (1 - down) + lower * down).astype(np.float32)


def _step(low, high, value):
    t = np.clip((value - low) / (high - low), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _towards(azimuth, elevation):
    """(forward, right, up) of a lamp seen from the design: azimuth in degrees from the
    design's front (-Y), counted to the right (+X); elevation above the ground."""
    a, e = math.radians(azimuth), math.radians(elevation)
    f = np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
    side = np.array([math.cos(a), math.sin(a), 0.0])
    return f, side, np.cross(side, f)


def _box(d, azimuth, elevation, width, height, edge=0.06):
    """How much of a softbox (a flat, rounded, evenly lit panel) each direction meets, 0..1.
    width and height in degrees as seen from the design."""
    f, side, up = _towards(azimuth, elevation)
    ahead = d @ f
    safe = np.where(ahead > 1e-3, ahead, 1.0)
    x = np.abs((d @ side) / safe) / math.tan(math.radians(width / 2.0))
    y = np.abs((d @ up) / safe) / math.tan(math.radians(height / 2.0))
    far = np.power(np.power(x, 8.0) + np.power(y, 8.0), 1.0 / 8.0)
    lit = 1.0 - _step(1.0 - edge, 1.0 + edge, far)
    # a real softbox is a little brighter in its middle
    return np.where(ahead > 1e-3, lit * (1.0 - 0.25 * np.clip(x * x + y * y, 0.0, 1.0)), 0.0)


def _disc(d, azimuth, elevation, size, edge=0.15):
    f, _side, _up = _towards(azimuth, elevation)
    angle = np.degrees(np.arccos(np.clip(d @ f, -1.0, 1.0)))
    return 1.0 - _step(size / 2.0 * (1.0 - edge), size / 2.0 * (1.0 + edge), angle)


def _lit(shape, *lamps):
    out = np.zeros(shape + (3,), dtype=np.float32)
    for amount, color in lamps:
        out += np.asarray(amount, dtype=np.float32)[..., None] * np.asarray(color, dtype=np.float32)
    return out


def _room(d, floor, wall, ceiling):
    """A plain room's light: the colour of what is below, around and above, blending."""
    z = d[..., 2]
    low, high = _step(-0.35, 0.05, z), _step(0.1, 0.9, z)
    floor, wall, ceiling = (np.asarray(c, dtype=np.float32) for c in (floor, wall, ceiling))
    out = floor + (wall - floor) * low[..., None]
    return out + (ceiling - out) * high[..., None]


def _studio(d):
    # (a light floor and walls: metal shows what is around it, and most designs are steel)
    out = _room(d, (0.70, 0.70, 0.71), (0.66, 0.66, 0.67), (0.62, 0.62, 0.63))
    return out + _lit(
        d.shape[:2],
        (_box(d, -48, 42, 52, 44), (6.0, 5.9, 5.7)),  # the key light: front left, high
        (_box(d, 62, 22, 34, 60), (2.4, 2.5, 2.6)),  # the fill: right, tall, weaker
        (_box(d, 170, 38, 64, 20), (4.4, 4.5, 4.7)),  # the rim light: behind, wide
        (_box(d, 0, 88, 70, 50), (2.2, 2.2, 2.2)),  # the ceiling panel
    )


def _even(d):
    return np.ones(d.shape, dtype=np.float32)


def _sky(d, zenith, horizon, ground, haze=3.0):
    z = d[..., 2]
    up = 1.0 - np.exp(-haze * np.clip(z, 0.0, 1.0))
    zenith, horizon, ground = (np.asarray(c, dtype=np.float32) for c in (zenith, horizon, ground))
    out = horizon + (zenith - horizon) * up[..., None]
    return out + (ground - out) * (1.0 - _step(-0.03, 0.01, z))[..., None]


def _around(d, azimuth, elevation, power, color):
    """The glow of the sky round the sun."""
    f, _side, _up = _towards(azimuth, elevation)
    glow = np.power(np.clip(d @ f, 0.0, 1.0), power) * (d[..., 2] > 0.0)
    return _lit(d.shape[:2], (glow, color))


def _day(d):
    # (sun and sky together make white paper white, as a camera set to daylight sees it; the
    # sky alone, in the shadow, is bluish)
    out = _sky(d, (0.28, 0.43, 0.74), (0.80, 0.90, 1.02), (0.30, 0.28, 0.25))
    out += _around(d, -40, 48, 60.0, (1.2, 1.1, 0.9))
    return out + _lit(d.shape[:2], (_disc(d, -40, 48, 2.6), (1840.0, 1610.0, 1140.0)))


def _overcast(d):
    # the sky of a clouded day: three times as bright above as at the horizon
    z = np.clip(d[..., 2], 0.0, 1.0)
    sky = ((1.0 + 2.0 * z) / 3.0)[..., None] * np.array([1.0, 1.03, 1.08], dtype=np.float32)
    ground = np.array([0.22, 0.21, 0.20], dtype=np.float32)
    return (ground + (sky - ground) * _step(-0.03, 0.02, d[..., 2])[..., None]).astype(np.float32)


def _evening(d):
    out = _sky(d, (0.14, 0.18, 0.27), (1.00, 0.62, 0.36), (0.14, 0.12, 0.10), haze=2.2)
    out += _around(d, -62, 11, 14.0, (1.5, 0.85, 0.38))
    return out + _lit(d.shape[:2], (_disc(d, -62, 11, 4.0), (480.0, 330.0, 170.0)))


def _dark(d):
    out = _room(d, (0.012, 0.012, 0.014), (0.02, 0.02, 0.024), (0.03, 0.03, 0.035))
    return out + _lit(
        d.shape[:2],
        (_box(d, 145, 30, 16, 70), (9.0, 9.3, 10.0)),  # an edge light behind right
        (_box(d, -140, 30, 16, 70), (9.0, 9.3, 10.0)),  # and behind left
        (_box(d, -10, 78, 40, 24), (4.0, 3.9, 3.7)),  # a small panel above
    )


def _strips(d):
    out = _room(d, (0.20, 0.20, 0.21), (0.26, 0.26, 0.27), (0.22, 0.22, 0.23))
    lamps = [(_box(d, 0, 90 - tilt, 9, 110, 0.12), (7.5, 7.5, 7.5)) for tilt in (0,)]
    for azimuth in (-90, 90):  # tubes on both sides of the middle one, all running front to back
        for elevation in (64, 40):
            lamps.append((_box(d, azimuth, elevation, 110, 8, 0.12), (7.5, 7.5, 7.6)))
    return out + _lit(d.shape[:2], *lamps)


# key: (name, what it is good for, its maker, how bright a white ground is under it)
ENVIRONMENTS = {
    "studio": (tr("Studio Softboxes"), tr("Soft lamps in a grey room: good for nearly everything"), _studio, 1.0),
    "even": (tr("Even White"), tr("The same light from everywhere: no shadows to speak of"), _even, None),
    "strips": (tr("Light Tubes"), tr("Long lamps above: shows the shape of shiny parts"), _strips, 0.95),
    "dark": (tr("Dark Studio"), tr("Light from behind in a dark room: bright edges"), _dark, 0.55),
    "day": (tr("Sunny Day"), tr("A clear sky and the sun: hard shadows"), _day, 1.0),
    "overcast": (tr("Cloudy Day"), tr("A white sky: soft shadows, true colours"), _overcast, 1.0),
    "evening": (tr("Evening Sun"), tr("A low, warm sun: long shadows"), _evening, 0.8),
}
ENVIRONMENT_KEYS = tuple(ENVIRONMENTS)


def environment(key, width=ENV_WIDTH, rotation=0.0):
    """The light from every direction (width/2 x width x 3, linear). Each environment is set so
    that a white ground under it is about as bright as white paper. rotation: degrees, turned
    counter-clockwise seen from above."""
    if key not in ENVIRONMENTS:
        raise PictureError(tr("There is no environment called {key}.", key=key))
    _label, _tip, make, level = ENVIRONMENTS[key]
    d = directions(int(width))
    light = np.asarray(make(d), dtype=np.float32)
    if level is not None:
        light = light * float(level / max(1e-9, ground_light(light, d)))
    return turned(light, rotation)


def turned(light, rotation):
    """An environment turned by `rotation` degrees, counter-clockwise seen from above."""
    turn = int(round(float(rotation) / 360.0 * light.shape[1])) % light.shape[1]
    return np.roll(light, -turn, axis=1) if turn else light


def ground_light(light, d=None):
    """How bright a white, dull, level ground is under an environment (its light from above,
    weighted by the angle it falls at, over pi)."""
    if d is None:
        d = directions(light.shape[1])
    height, width = light.shape[:2]
    theta = math.pi * (np.arange(height) + 0.5) / height
    size = (2.0 * math.pi / width) * (math.pi / height) * np.sin(theta)
    weight = np.clip(d[..., 2], 0.0, 1.0) * size[:, None]
    return float((light.mean(axis=2) * weight).sum() / math.pi)
