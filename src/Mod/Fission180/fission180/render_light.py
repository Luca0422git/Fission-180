# SPDX-License-Identifier: LGPL-2.1-or-later
"""The light a person brings (docs/fission180/dev/briefs/track-f2.md, 3): lamps placed in the scene, and a
picture of their own as the design's surroundings. numpy only: no FreeCAD, no Qt.

A lamp is a dict (LAMP): a soft box (an evenly lit panel) or a spot (a cone of light), aimed at a point
of the design. Its `brightness` is measured where it is aimed: 100 % alone makes white paper that lies
there and faces the lamp white, whatever the lamp's size and distance: these change how soft the shadows
are and how fast the light falls off.

A picture becomes a map of all directions, as the computed environments are (render_images)."""

import math
import re

import numpy as np

from . import render_images as images
from .i18n import tr

LAMP = {
    "name": "",
    "kind": "box",
    "at": [0.0, 0.0, 0.0],  # mm: the point of the design it is aimed at
    "azimuth": -40.0,  # degrees from the design's front, to the right
    "elevation": 45.0,  # degrees above the horizon
    "distance": 300.0,  # mm from the lamp to that point
    "width": 200.0,  # mm, a soft box
    "height": 200.0,
    "size": 20.0,  # mm across, a spot
    "angle": 40.0,  # degrees: a spot's cone, from edge to edge
    "brightness": 100.0,  # per cent, where it is aimed
    "color": [1.0, 1.0, 1.0],
    "on": True,
}
KINDS = {"box": tr("Soft Box"), "spot": tr("Spot", about="a lamp with a cone of light")}
LIMITS = {
    "azimuth": (-360.0, 360.0),
    "elevation": (-90.0, 90.0),
    "distance": (0.01, 1e6),
    "width": (0.01, 1e6),
    "height": (0.01, 1e6),
    "size": (0.01, 1e6),
    "angle": (1.0, 170.0),
    "brightness": (0.0, 10000.0),
}
UNITS = {"azimuth": tr("degrees"), "elevation": tr("degrees"), "angle": tr("degrees"), "brightness": "%"}
WORDS = {
    "azimuth": tr("Direction"),
    "elevation": tr("Height Angle"),
    "distance": tr("Distance"),
    "width": tr("Width"),
    "height": tr("Height"),
    "size": tr("Lamp Size"),
    "angle": tr("Beam Angle"),
    "brightness": tr("Brightness"),
}
MOST = 24  # lamps in one scene
SOFT_EDGE = 0.25  # of a spot's cone


def _error(words):
    from .render_core import RenderError

    return RenderError(words)


# -- lamps --------------------------------------------------------------------------------------------
def lamp(changes=None, before=None):
    """A whole lamp: `before` (default: LAMP) with these changes checked and put in."""
    out = {k: list(v) if isinstance(v, list) else v for k, v in dict(LAMP, **(before or {})).items()}
    for key, value in (changes or {}).items():
        if key not in LAMP:
            raise _error(tr("There is no setting of a lamp called {key}: they are {names}.", key=key, names=", ".join(LAMP)))
        if key in LIMITS:
            low, high = LIMITS[key]
            try:
                value = float(value)
            except (TypeError, ValueError):
                value = float("nan")
            if not (math.isfinite(value) and low <= value <= high):
                raise _error(tr("{name} is between {low} and {high} {unit}.", name=WORDS[key], low="%g" % (low,), high="%g" % (high,), unit=UNITS.get(key, "mm")))
        elif key == "kind":
            if value not in KINDS:
                raise _error(tr("A lamp is one of: {kinds}.", kinds=", ".join(KINDS)))
        elif key == "at":
            try:
                value = [float(c) for c in value]
            except (TypeError, ValueError):
                value = []
            if len(value) != 3 or not all(math.isfinite(c) and abs(c) < 1e9 for c in value):
                raise _error(tr("The point a lamp is aimed at is three numbers (x, y, z)."))
        elif key == "color":
            from .render_core import _color

            value = _color(value)
        elif key == "on":
            value = bool(value)
        else:
            value = str(value).strip()[:60]
        out[key] = value
    return out


def lamps(data):
    """A scene's lamps checked; each has a name of its own."""
    if not isinstance(data, (list, tuple)):
        raise _error(tr("The lamps are a list."))
    if len(data) > MOST:
        raise _error(tr("A scene can have {most} lamps.", most="%d" % (MOST),))
    out, names = [], set()
    for entry in data:
        if not isinstance(entry, dict):
            raise _error(tr("A lamp is a set of names and values."))
        made = lamp(entry)
        made["name"] = free_name(made["name"] or KINDS[made["kind"]], names)
        names.add(made["name"])
        out.append(made)
    return out


def free_name(name, taken):
    if name not in taken:
        return name
    stem = re.sub(r" \d+$", "", name)
    number = 2
    while "%s %d" % (stem, number) in taken:
        number += 1
    return "%s %d" % (stem, number)


def frame(made):
    """(where the lamp stands (mm), the direction it shines in, its right, its up)."""
    toward, side, up = images._towards(made["azimuth"], made["elevation"])
    place = np.asarray(made["at"], dtype=np.float64) + toward * float(made["distance"])
    return place, -toward, side, -up  # (images' second direction points down)


def fitting(kind, box, number=0):
    """A new lamp for a design whose box is (low, high): aimed at its middle, a design's size away and
    more; each next one from another side."""
    low, high = np.asarray(box[0], dtype=float), np.asarray(box[1], dtype=float)
    reach = max(1e-3, float(np.linalg.norm(high - low)) / 2.0)

    def round_(x):
        ten = 10.0 ** (math.floor(math.log10(x)) - 1)
        return round(round(x / ten) * ten, 6)

    return lamp({
        "kind": kind,
        "at": [round(float(c), 4) for c in (low + high) / 2.0],
        "azimuth": (-40.0, 50.0, 180.0, 0.0)[number % 4],
        "elevation": (45.0, 30.0, 40.0, 80.0)[number % 4],
        "distance": round_(3.5 * reach),
        "width": round_(1.6 * reach),
        "height": round_(1.6 * reach),
        "size": round_(0.15 * reach),
    })  # fmt: skip


def outline(made):
    """A lamp as lines to draw (lists of points, mm): its panel or its cone, the line it shines along,
    a cross at the point it is aimed at."""
    place, shines, side, up = frame(made)
    at = np.asarray(made["at"], dtype=float)
    lines = [np.array([place, at])]
    if made["kind"] == "box":
        a, b = side * made["width"] / 2.0, up * made["height"] / 2.0
        lines.append(np.array([place - a - b, place + a - b, place + a + b, place - a + b, place - a - b]))
        lines += [np.array([place - a - b, place + a + b]), np.array([place + a - b, place - a + b])]
    else:
        turn = np.linspace(0.0, 2.0 * math.pi, 33)[:, None]
        ring = np.cos(turn) * side + np.sin(turn) * up
        wide = 0.25 * made["distance"]
        lines.append(place + ring * made["size"] / 2.0)
        far = place + shines * wide + ring * wide * math.tan(math.radians(made["angle"]) / 2.0)
        lines.append(far)
        lines += [np.array([place, far[k]]) for k in (0, 8, 16, 24)]
    small = 0.03 * made["distance"]
    lines += [np.array([at - axis * small, at + axis * small]) for axis in np.eye(3)]
    return lines


def rectangle_share(width, height, distance):
    """How much of all that a level surface can see (weighted by the cosine) a rectangle fills that
    faces it, middle over point: the light it gives is its own brightness times this (the view factor
    of a parallel rectangle, any book on heat transfer)."""
    x, y = width / 2.0 / distance, height / 2.0 / distance
    a, b = math.sqrt(1.0 + x * x), math.sqrt(1.0 + y * y)
    return 2.0 / math.pi * (x / a * math.atan(y / a) + y / b * math.atan(x / b))


def lamp_text(made, name, placed, scale):
    """The lamp in the renderer's scene file. placed: points of the design in the scene's own
    measure; scale: how long 1 mm is there."""
    place, shines, side, up = frame(made)
    bright = made["brightness"] / 100.0
    color = [float(c) * bright for c in images.to_linear(made["color"])]
    if made["kind"] == "box":
        # (its light per area; the renderer's unit is pi times that)
        power = math.pi / rectangle_share(made["width"], made["height"], made["distance"])
        shape = 'light_type="area" normalize="false" sizeu="%.7g" sizev="%.7g"' % (  # no-tr
            made["width"] * scale, made["height"] * scale,
        )  # fmt: skip
    else:
        # (white paper is white where the light's strength over its distance squared, over pi, is 1;
        # the renderer's unit is 4 pi times the strength, spread over pi more)
        power = 4.0 * math.pi * math.pi * (made["distance"] * scale) ** 2
        shape = 'light_type="spot" normalize="true" radius="%.7g" angle="%.7g" smooth="%g"' % (  # no-tr
            made["size"] / 2.0 * scale, math.radians(made["angle"]), SOFT_EDGE,
        )  # fmt: skip
    at = np.asarray(placed(place)).reshape(3)
    rows = [list(side) + [0], list(up) + [0], list(-shines) + [0], list(at) + [1]]
    return (
        '<shader name="%s">\n<emission name="glow" color="%s" strength="1" />\n'
        '<connect from="glow emission" to="output surface" />\n</shader>\n'
        '<transform matrix="%s">\n<state shader="%s">\n<light %s strength="%s" use_mis="true" />\n'
        "</state>\n</transform>"
        % (
            name,
            " ".join("%.6g" % c for c in color),
            " ".join("%.9g" % v for row in rows for v in row),
            name,
            shape,
            " ".join(["%.6g" % power] * 3),
        )
    )


# -- a picture as surroundings ---------------------------------------------------------------------------
PICTURE_WIDTH = 2048
READ_WIDTH = 4096  # a bigger picture is made this small while it is read
ROUND = (1.9, 2.1)  # a picture of this shape shows everything all round


def read_hdr(data):
    """A Radiance picture (.hdr): linear light, h x w x 3 (a big one smaller: READ_WIDTH)."""
    if b"\r\n" in data[:200]:  # (its head went through a Windows text program)
        head, blank, rest = data.partition(b"\r\n\r\n")
        line, _end, rest = rest.partition(b"\r\n")
        data = head.replace(b"\r\n", b"\n") + b"\n\n" + line + b"\n" + rest if blank else data
    end = data.find(b"\n\n")
    if not data.startswith((b"#?RADIANCE", b"#?RGBE")) or end < 0:
        raise images.PictureError(tr("The picture is not a Radiance (.hdr) file."))
    head = data[:end].decode("latin-1")
    if "32-bit_rle_xyze" in head:
        raise images.PictureError(tr("This .hdr picture holds XYZ colors, which are not read here: save it as RGB."))
    line_end = data.find(b"\n", end + 2)
    if line_end < 0:
        raise images.PictureError(tr("The .hdr picture is cut off."))
    size = re.fullmatch(rb"([-+])Y (\d+) ([-+])X (\d+)", data[end + 2 : line_end].strip())
    if size is None and re.fullmatch(rb"[-+]X \d+ [-+]Y \d+", data[end + 2 : line_end].strip()):
        raise images.PictureError(tr("This .hdr picture lies on its side, which is not read here."))
    if size is None:
        raise images.PictureError(tr("The .hdr picture is damaged: its size cannot be read."))
    height, width = int(size.group(2)), int(size.group(4))
    if not (0 < height <= 32768 and 0 < width <= 65536):
        raise images.PictureError(tr("The .hdr picture has no sensible size."))
    exposure = 1.0
    for wide in re.findall(r"^EXPOSURE=\s*(\S+)", head, re.M):
        try:
            value = float(wide)
        except ValueError:
            continue
        if math.isfinite(value) and value > 0.0:  # (else it says nothing)
            exposure *= value
    body = np.frombuffer(data, dtype=np.uint8, offset=line_end + 1)
    shrunk = images.Shrunk(height, width, READ_WIDTH)
    try:
        for rgbe in _hdr_rows(body, height, width):
            light = np.ldexp(rgbe[..., :3].astype(np.float32) + 0.5, rgbe[..., 3:4].astype(np.int32) - 136)
            light[rgbe[..., 3] == 0] = 0.0
            shrunk.add(np.minimum(light / exposure, 1e30))
    except (IndexError, ValueError):
        raise images.PictureError(tr("The .hdr picture is cut off, or packed in the old way not read here."))
    light = shrunk.picture()
    if size.group(1) == b"+":
        light = light[::-1]
    return light[:, ::-1] if size.group(3) == b"-" else light


def _hdr_rows(body, height, width, strip=64):
    """The rows' bytes (n x width x 4), some at a time."""
    if not (8 <= width < 32768 and body[0] == 2 and body[1] == 2 and body[2] < 128):
        if len(body) < 4 * height * width:
            raise ValueError("old run lengths or cut off")  # no-tr
        for first in range(0, height, strip):
            last = min(height, first + strip)
            yield body[4 * width * first : 4 * width * last].reshape(last - first, width, 4)
        return
    out = np.empty((strip, 4, width), dtype=np.uint8)
    raw = body.tobytes()
    at = 0
    for row in range(height):
        if raw[at] != 2 or raw[at + 1] != 2 or (raw[at + 2] << 8 | raw[at + 3]) != width:
            raise ValueError("a row of another width")  # no-tr
        at += 4
        line = bytearray()
        while len(line) < 4 * width:
            count = raw[at]
            if count > 128:
                line += raw[at + 1 : at + 2] * (count - 128)
                at += 2
            else:
                if not count:
                    raise ValueError("an empty run")  # no-tr
                line += raw[at + 1 : at + 1 + count]
                at += 1 + count
        out[row % strip] = np.frombuffer(bytes(line), dtype=np.uint8).reshape(4, width)
        if row % strip == strip - 1 or row == height - 1:
            yield out[: row % strip + 1].transpose(0, 2, 1)


def resized(light, height, width):
    """A picture at another size: each new pixel is the mean of what it covers (no light is lost:
    a sun a few pixels wide stays as bright in all)."""
    out = np.asarray(light, dtype=np.float64)
    for axis, count in ((0, int(height)), (1, int(width))):
        had = out.shape[axis]
        if had == count:
            continue
        total = np.concatenate([np.zeros_like(out.take([0], axis)), np.cumsum(out, axis=axis)], axis=axis)
        edge = np.arange(count + 1) * (had / count)
        low = np.minimum(np.floor(edge).astype(int), had - 1)
        part = (edge - low).reshape([-1 if a == axis else 1 for a in range(out.ndim)])
        at = total.take(low, axis) * (1.0 - part) + total.take(low + 1, axis) * part
        out = np.diff(at, axis=axis) * (count / had)
    return out.astype(np.float32)


def surroundings(light, ordinary=False):
    """(map, show): a picture's linear light as a map of all directions (render_images), its light set so
    that a white ground under it is as bright as white paper; what is seen behind the design is the map
    times `show`: an ordinary photo is seen as it is, however much its light was lifted.

    Twice as wide as high: all round. Wider: a panorama, all round but not to the poles, which take the
    color of its edges. Anything else, a photo: the half behind the design, and its mirror image in
    front, so that no edge is seen. Its middle is behind the design seen from the front."""
    light = np.nan_to_num(np.asarray(light, dtype=np.float32)[..., :3], nan=0.0, posinf=65000.0, neginf=0.0)
    light = np.maximum(light, 0.0)
    height, width = light.shape[:2]
    if min(height, width) < 2:
        raise images.PictureError(tr("The picture is too small."))
    shape = width / float(height)
    if shape < ROUND[0]:
        light = np.concatenate([light, light[:, ::-1]], axis=1)  # (its middle a quarter from the left)
        width *= 2
        turn = 0
    else:
        turn = 1  # (its middle from the map's to a quarter from the left)
    wide = min(PICTURE_WIDTH, max(64, width // 4 * 4))
    rows = wide // 2
    covers = rows if ROUND[0] <= shape <= ROUND[1] else int(round(wide * height / float(width)))
    if covers > rows:  # (a photo higher than wide: its middle part)
        cut = int(round(height * (1.0 - rows / float(covers)) / 2.0))
        light, covers = light[cut : height - cut], rows
    out = resized(light, max(2, covers), wide)
    if turn:
        out = np.roll(out, -(wide // 4), axis=1)
    above = (rows - out.shape[0]) // 2
    below = rows - out.shape[0] - above
    if above or below:
        out = np.concatenate([_beyond(out[0], above)[::-1], out, _beyond(out[-1], below)])
    level = images.ground_light(out)
    if not level > 1e-9:
        raise images.PictureError(tr("The picture gives no light: it is black in its upper half."))
    show = min(1.0, level) if ordinary else 1.0
    return np.minimum(out / level, 65000.0).astype(np.float32), float(show)


def _beyond(row, count):
    """`count` rows past a panorama's edge: its color, evened out towards the pole."""
    mean = row.mean(axis=0, keepdims=True)
    share = np.clip((np.arange(count) + 1.0) / max(1.0, 0.7 * count), 0.0, 1.0)[:, None, None]
    return (row[None] * (1.0 - share) + mean[None] * share).astype(np.float32)
