# SPDX-License-Identifier: LGPL-2.1-or-later
"""The RENDER workspace's arithmetic (docs/fission180/dev/briefs/track-f.md): the Scene Settings and
what they may be, what a look is made of for the renderer, the camera, the scene file the
renderer reads, its progress lines. numpy only: no FreeCAD, no Qt (unit tested).

The renderer is Cycles' own program; its scene file is XML (its src/app/cycles_xml.cpp). The
design is moved to the middle of the scene and made about 1 large there, so that neither a
0.1 mm nor a 100 m part, nor one far from the origin, meets the limits of its 32 bit numbers.
"""

import copy
import math
import os
import re

import numpy as np

from . import render_images as images
from .i18n import tr

# -- Scene Settings --------------------------------------------------------------------------------
CAMERAS = ("view", "orthographic", "perspective")
BACKGROUNDS = ("environment", "color")
SHAPES = {  # picture shapes: (width, height) shares; None: the 3D view's own shape
    "view": None,
    "16:9": (16, 9),
    "3:2": (3, 2),
    "4:3": (4, 3),
    "1:1": (1, 1),
    "3:4": (3, 4),
    "2:3": (2, 3),
    "9:16": (9, 16),
}
OWN_PICTURE = "picture"  # the environment that is the design's own picture
DEFAULTS = {
    "environment": "studio",
    "rotation": 0.0,  # degrees, counter-clockwise from above
    "brightness": 100.0,  # percent
    "background": "color",
    "color": [1.0, 1.0, 1.0],
    "ground": True,
    "reflections": False,
    "camera": "view",
    "focal_length": 50.0,  # mm, on a 36 x 24 mm picture
    "exposure": 0.0,  # stops
    "blur": False,  # depth of field
    "f_number": 5.6,  # the lens' opening is its length over this
    "focus": [],  # mm: the point that is sharp; none: the design's middle
    "shape": "view",
    "relief": True,  # the patterns' heights (render_relief.py)
    "lamps": [],  # lamps placed in the scene (render_light.LAMP)
    "picture": {},  # the design's own surroundings: {"name": the file's, "show": render_light}
}
LIMITS = {
    "rotation": (-360.0, 360.0),
    "brightness": (0.0, 1000.0),
    "focal_length": (10.0, 500.0),
    "exposure": (-10.0, 10.0),
    "f_number": (0.5, 1000.0),
}
UNITS = {"rotation": tr("deg"), "brightness": "%", "focal_length": "mm", "exposure": tr("stops", about="steps of brightness of a camera"), "f_number": tr("(the f-number)")}
NAMES = {
    "environment": tr("Environment"),
    "rotation": tr("Rotation"),
    "brightness": tr("Brightness"),
    "background": tr("Background"),
    "color": tr("Color"),
    "ground": tr("Ground Plane"),
    "reflections": tr("Reflections"),
    "camera": tr("Camera"),
    "focal_length": tr("Focal Length"),
    "exposure": tr("Exposure"),
    "blur": tr("Depth of Field"),
    "f_number": tr("F-Number"),
    "focus": tr("Focus"),
    "shape": tr("Aspect Ratio"),
    "relief": tr("Surface Relief"),
    "lamps": tr("Lamps"),
    "picture": tr("Picture"),
}

# (key, name, light paths per pixel, tip)
QUALITIES = (
    ("draft", tr("Draft", about="quality of a picture"), 48, tr("For a first look: seconds")),
    ("standard", tr("Standard", about="quality of a picture"), 160, tr("Good for most pictures")),
    ("final", tr("Final", about="quality of a picture"), 640, tr("The cleanest: glass and small lamps without specks")),
)
LIVE_PATHS = 640  # the picture in the 3D view is done after so many light paths per pixel (as Final)
LIVE_AREA = 1500000  # pixels: the biggest it is made; a bigger view shows it enlarged
PREVIEW_SAMPLES = 24  # the Scene Settings dialog's little picture
MIN_PIXELS, MAX_PIXELS, MAX_AREA = 16, 8000, 40000000
# (a picture's numbers are what a screen shows, not amounts of light: without this word for it the
# renderer takes them as light, and every colour comes out pale)
SCREEN_COLORS = 'colorspace="__builtin_srgb"'
FILM = 24.0  # mm: the shorter side of the camera's picture


class RenderError(ValueError):
    """The picture cannot be made (the message says why, in a sentence)."""


def samples(quality):
    if isinstance(quality, int):  # (a pass of the picture in the 3D view: so many light paths)
        return max(1, quality)
    if quality == "preview":
        return PREVIEW_SAMPLES
    for key, _name, count, _tip in QUALITIES:
        if key == quality:
            return count
    raise RenderError(
        tr("There is no quality called {quality}: choose {names}.", quality=quality, names=", ".join(q[0] for q in QUALITIES))
    )


def fineness(paths):
    """What so many light paths per pixel are as good as, in the Render dialog's words."""
    name = tr("rough", about="quality of a picture")
    for _key, label, count, _tip in QUALITIES:
        if paths >= count:
            name = tr("as fine as {quality}", quality=label)
    return name


def live_size(width, height):
    """The size the picture in a 3D view of width x height pixels is made at."""
    width, height = max(MIN_PIXELS, int(width)), max(MIN_PIXELS, int(height))
    less = min(1.0, math.sqrt(LIVE_AREA / float(width * height)))
    return max(MIN_PIXELS, int(width * less)), max(MIN_PIXELS, int(height * less))


def next_pass(done, setup, per_path, limit=LIVE_PATHS, turn=4.0):
    """How many light paths the next pass takes: as many as were done before (each pass makes the
    picture a good deal finer, however many there were), but no longer than `turn` seconds, or 2.5
    times what a pass costs besides (setup seconds; per_path: seconds of one path)."""
    if done >= limit:
        return 0
    want = max(4, done)
    if per_path > 0.0 and done:  # (the first one takes its four: with less it is no picture)
        want = min(want, int(max(turn, 2.5 * setup) / per_path))
    return max(1, min(want, limit - done))


def settings(data=None):
    """Complete Scene Settings from what is stored: what is missing or no sense is the default."""
    out = copy.deepcopy(DEFAULTS)
    for key, value in (data or {}).items():
        try:
            out.update(changed({}, {key: value}))
        except RenderError:
            pass
    return out


def changed(current, changes):
    """`current` with `changes` checked and put in; RenderError says what is wrong."""
    out = dict(current)
    for key, value in changes.items():
        if key not in DEFAULTS:
            raise RenderError(
                tr("There is no scene setting called {key}: they are {names}.", key=key, names=", ".join(DEFAULTS))
            )
        name = NAMES[key]
        if key in LIMITS:
            low, high = LIMITS[key]
            try:
                value = float(value)
            except (TypeError, ValueError):
                raise RenderError(tr("{name} is a number.", name=name))
            if not math.isfinite(value) or value < low or value > high:
                raise RenderError(
                    tr("{name} is between {low} and {high} {unit}.", name=name, low="%g" % (low,), high="%g" % (high,), unit=UNITS[key])
                )
        elif key in ("ground", "reflections", "relief", "blur"):
            if not isinstance(value, (bool, int)):
                raise RenderError(tr("{name} is on or off.", name=name))
            value = bool(value)
        elif key == "color":
            value = _color(value)
        elif key == "focus":
            value = _point(value)
        elif key == "lamps":
            from . import render_light

            value = render_light.lamps(value)
        elif key == "picture":
            value = _picture(value)
        else:
            choices = {
                "environment": images.ENVIRONMENT_KEYS + (OWN_PICTURE,),
                "background": BACKGROUNDS,
                "camera": CAMERAS,
                "shape": tuple(SHAPES),
            }[key]
            if value not in choices:
                raise RenderError(tr("{name} is one of: {choices}.", name=name, choices=", ".join(choices)))
        out[key] = value
    return out


def shown_light(scene):
    """What the light around the design is multiplied with where it is seen behind the design."""
    show = scene["picture"].get("show", 1.0) if scene["environment"] == OWN_PICTURE else 1.0
    return float(scene["brightness"] / 100.0 * show)


def all_round(picture_file, width):
    """A scene file that shows nothing but a picture of surroundings, all round: how the renderer
    turns a kind of picture only it reads into one of ours."""
    # (a camera that sees all round takes its directions as the map has them, when it is not turned)
    matrix = "1 0 0 0  0 1 0 0  0 0 1 0  0 0 0 1"
    return (
        '<cycles>\n<integrator use_adaptive_sampling="false" use_denoise="false" />\n'
        '<film filter_type="box" filter_width="1" />\n'
        '<transform matrix="%s">\n<camera width="%d" height="%d" camera_type="panorama" '
        'panorama_type="equirectangular" />\n</transform>\n<background>\n'
        '<environment_texture name="sky" filename="%s" colorspace="scene_linear" />\n'
        '<background name="light" strength="1" />\n<connect from="sky color" to="light color" />\n'
        '<connect from="light background" to="output surface" />\n</background>\n</cycles>\n'
        % (matrix, width, width // 2, picture_file)
    )


def _point(value):
    try:
        out = [float(c) for c in value or []]
    except (TypeError, ValueError):
        out = [0.0]
    if len(out) not in (0, 3) or not all(math.isfinite(c) and abs(c) < 1e9 for c in out):
        raise RenderError(tr("The point in focus is three numbers (x, y, z), or none for the design's middle."))
    return out


def _picture(value):
    """What is known of the design's own surroundings (the picture itself is a file in the design)."""
    if not value:
        return {}
    try:
        name, show = str(value["name"])[:200], float(value.get("show", 1.0))
    except (TypeError, KeyError, ValueError, AttributeError):
        raise RenderError(tr("The picture of the surroundings is said by its file."))
    if not (math.isfinite(show) and 0.0 < show <= 1.0):
        show = 1.0
    return {"name": name, "show": show}


def _color(value):
    if isinstance(value, str):
        text = value.strip().lstrip("#")
        if not re.fullmatch(r"[0-9a-fA-F]{6}", text):
            raise RenderError(tr("A color is written #rrggbb, for example #ffffff for white."))
        return [int(text[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    try:
        out = [float(c) for c in value]
    except (TypeError, ValueError):
        out = []
    if len(out) != 3 or not all(0.0 <= c <= 1.0 for c in out):
        raise RenderError(tr("A color is three numbers from 0 to 1 (red, green, blue), or #rrggbb."))
    return out


def picture_size(width, height):
    """The size checked (whole pixels)."""
    try:
        width, height = int(round(float(width))), int(round(float(height)))
    except (TypeError, ValueError, OverflowError):
        raise RenderError(tr("The picture's width and height are numbers of pixels."))
    if min(width, height) < MIN_PIXELS or max(width, height) > MAX_PIXELS:
        raise RenderError(
            tr("The picture can be {min_pixels} to {max_pixels} pixels wide and high.", min_pixels="%d" % (MIN_PIXELS,), max_pixels="%d" % (MAX_PIXELS,))
        )
    if width * height > MAX_AREA:
        raise RenderError(
            tr("{width} x {height} is more than {limit} million pixels: more memory than most computers have free. "
            "Make it smaller.", width="%d" % (width,), height="%d" % (height,), limit="%d" % (MAX_AREA // 1000000,))
        )
    return width, height


def height_for(width, shape, view=(16, 9)):
    """The height that gives a picture `width` wide its shape (view: the 3D view's size)."""
    w, h = SHAPES.get(shape) or view
    return max(MIN_PIXELS, min(MAX_PIXELS, int(round(float(width) * h / max(1.0, float(w))))))


# -- what a look is made of -----------------------------------------------------------------------
METALS_NOT_BARE = ("steel_rusty", "copper_patina", "bronze_aged")  # a crust, not bare metal


def roughness(shininess):
    """How dull a surface is (0 a mirror, 1 chalk) for a look's shininess (0..1)."""
    s = max(0.0, min(1.0, float(shininess)))
    return round(0.02 + 0.75 * (1.0 - s) ** 1.3, 4)


def _tinted(color, transparency):
    """The colour light takes on when it goes through a see-through look's surface once."""
    strength = min(1.0, 1.6 * (1.0 - transparency))
    return [1.0 - (1.0 - c) * strength for c in color]


def material(look, opacity=1.0):
    """The renderer's numbers for a look of the design (appearance.py's dict):
    {"color" (linear light), "metallic", "roughness", "ior", "transmission", "coat",
    "coat_roughness", "sheen", "glow", "alpha", "texture": the look's pattern or None}."""
    group, key = look.get("group") or "", look.get("key") or ""
    shine = float(look.get("shininess", 0.5) or 0.0)
    clear = max(0.0, min(1.0, float(look.get("transparency", 0.0) or 0.0)))
    glow = max(0.0, min(1.0, float(look.get("emissive", 0.0) or 0.0)))
    color = [float(c) for c in images.to_linear(list(look.get("color") or (0.8, 0.8, 0.8))[:3])]
    out = {
        "color": color,
        "metallic": 0.0,
        "roughness": roughness(shine),
        "ior": 1.5,
        "transmission": 0.0,
        "coat": 0.0,
        "coat_roughness": 0.03,
        "sheen": 0.0,
        "glow": 0.0,
        "alpha": max(0.0, min(1.0, float(opacity))),
        "texture": look.get("texture") or None,
    }
    if key == "mirror":
        out.update(metallic=1.0, roughness=0.0, color=[0.92, 0.93, 0.93])
    elif group == "Metal" and key not in METALS_NOT_BARE:
        out["metallic"] = 1.0
    elif group == "Paint" and shine >= 0.6:  # a colour under clear lacquer
        flakes = look.get("texture") == "flake"
        out.update(coat=1.0, roughness=0.35, metallic=0.75 if flakes else 0.0)
    elif group in ("Ceramic", "Carbon Fibre") and shine >= 0.6:  # glaze, resin
        out.update(coat=1.0, roughness=0.4)
    elif group == "Leather and Cloth" and shine < 0.1:
        out.update(sheen=0.35, roughness=0.95)
    elif group in ("Plastic", "Rubber"):
        out["ior"] = 1.46
    if clear > 0.02 and out["metallic"] < 0.5:
        # (hardly see-through, as wax: mostly its own surface; from 45 % on glass through and through)
        out.update(transmission=min(1.0, clear / 0.45), ior=1.49, coat=0.0)
        out["color"] = _tinted(color, clear)
        if group == "Glass":
            out.update(ior=1.52, roughness=min(out["roughness"], 0.35))  # (frosted: a blur, not milk)
        elif key in ("water", "ice"):
            out["ior"] = 1.33 if key == "water" else 1.31
        if shine >= 0.9:
            out["roughness"] = 0.0  # clear glass and acrylic: seen through without a blur
    if glow > 0.0:
        out["glow"] = 1.2 * glow  # (brighter than paper, not so bright that its colour is white)
        out["glow_color"] = color
        out["color"] = [c * 0.4 for c in color]
    return out


# -- camera -----------------------------------------------------------------------------------------
def _unit(v):
    v = np.asarray(v, dtype=np.float64)
    size = float(np.linalg.norm(v))
    if size < 1e-12:
        raise RenderError(tr("The view has no direction."))
    return v / size


FIT = 1.12  # a view fitted to the design is this much bigger than the design


class Camera:
    """Where the picture is taken from, in design coordinates.

    kind      "orthographic" or "perspective"
    position, forward, up      as the 3D view's camera
    extent    orthographic: the length (mm) the picture's shorter side shows
              perspective: the angle (radians) it covers"""

    def __init__(self, kind, position, forward, up, extent):
        self.kind = kind
        self.position = np.asarray(position, dtype=np.float64)
        self.forward = _unit(forward)
        self.right = _unit(np.cross(self.forward, np.asarray(up, dtype=np.float64)))
        self.up = np.cross(self.right, self.forward)
        self.extent = float(extent)
        if not self.extent > 0.0:
            raise RenderError(tr("The view shows nothing: it has no size."))

    def depth(self, point):
        return float(np.dot(np.asarray(point, dtype=np.float64) - self.position, self.forward))

    def seen(self, middle):
        """The length (mm) the picture's shorter side shows at the design's middle."""
        if self.kind == "orthographic":
            return self.extent
        return 2.0 * max(1e-6, self.depth(middle)) * math.tan(self.extent / 2.0)

    def changed(self, camera, focal_length, middle, box=None, size=(3, 2)):
        """The camera the Scene Settings ask for: another kind or lens shows the design's
        middle at the size the view shows it, from the same side: only the perspective
        changes. A lens makes what is near bigger: with the design's `box` (low, high) and the
        picture's `size` it stands as far back as it takes to keep in the picture what the view
        shows (a board seen from its corner lost that corner)."""
        if camera == "view":
            return self
        seen = self.seen(middle)
        if camera == "orthographic":
            return Camera("orthographic", self.position, self.forward, self.up, seen)
        angle = field_of_view(focal_length)
        away = seen / 2.0 / math.tan(angle / 2.0)
        place = self.position + self.forward * (self.depth(middle) - away)
        found = Camera("perspective", place, self.forward, self.up, angle)
        if box is None:
            return found
        back = found._too_near(self, box, size)
        return Camera("perspective", place - self.forward * back, self.forward, self.up, angle)

    def _too_near(self, before, box, size):
        """How far (mm) this perspective camera must go back so that the corners of `box` that
        the camera `before` has in a picture of this size are in this one's too, no closer to
        the edge than there (or than a fitted view leaves them)."""
        corners = np.array([[x, y, z] for x in (box[0][0], box[1][0])
                            for y in (box[0][1], box[1][1]) for z in (box[0][2], box[1][2])], float)
        half = np.array(size, dtype=np.float64) / 2.0
        if before.kind != "orthographic":  # (behind the lens: not in the picture)
            corners = corners[[before.depth(c) > 1e-9 for c in corners]]
        if not len(corners):
            return 0.0
        was = np.abs(before.project(corners, *size) - half) / half  # (1: at the edge)
        inside = (was <= 1.0).all(axis=1)
        room = np.maximum(was[inside], 1.0 / FIT)
        p = corners[inside] - self.position
        across = np.abs(np.stack([p @ self.right, p @ self.up], axis=1))
        lens = math.tan(self.extent / 2.0) * half / half.min()
        need = across / (room * lens) - (p @ self.forward)[:, None]
        return float(max(0.0, need.max(initial=0.0)))

    def fitted(self, points, size):
        """The camera from the same side, moved so that these points fill a picture of this size,
        with as much room on the left as on the right and above as below. (Fitted to the design's
        box, a knob on a board stood low in the picture: the box's upper corners are empty.)"""
        p = np.asarray(points, dtype=np.float64).reshape(-1, 3) - self.position
        if not len(p):
            return self
        flat = np.stack([p @ self.right, p @ self.up], axis=1)
        deep = p @ self.forward
        sides = np.array(size, dtype=np.float64) / min(size)
        low, high = flat.min(axis=0), flat.max(axis=0)
        if self.kind == "orthographic":
            move, back = (low + high) / 2.0, 0.0
            extent = max(1e-6, FIT * float(((high - low) / sides).max()))
        else:
            # every point between the picture's four sides: |x - move| <= (depth + back) * slope
            slope = math.tan(self.extent / 2.0) * sides / FIT
            over = (flat - deep[:, None] * slope).max(axis=0)
            under = (-flat - deep[:, None] * slope).max(axis=0)
            move, extent = (over - under) / 2.0, self.extent
            thick = float(max((high - low).max(), deep.max() - deep.min(), 1e-6))
            back = max(float(((over + under) / (2.0 * slope)).max()), 0.02 * thick - float(deep.min()))
            # in the direction that has room to spare: as much of it on both sides (what is near
            # counts more there than what is far)
            away = deep + back
            for i in (0, 1):
                for _round in range(40):
                    seen = (flat[:, i] - move[i]) / away
                    first, last = int(seen.argmin()), int(seen.argmax())
                    off = seen[first] + seen[last]
                    if abs(off) < 1e-10:
                        break
                    move[i] += off / (1.0 / away[first] + 1.0 / away[last])
        place = self.position + self.right * move[0] + self.up * move[1] - self.forward * back
        return Camera(self.kind, place, self.forward, self.up, extent)

    def zoomed(self, factor, middle):
        """The same view, the design's middle `factor` times as big."""
        if self.kind == "orthographic":
            return Camera(self.kind, self.position, self.forward, self.up, self.extent / factor)
        away = self.depth(middle)
        place = self.position + self.forward * (away - away / factor)
        return Camera(self.kind, place, self.forward, self.up, self.extent)

    def outside(self, middle, reach):
        """An orthographic camera moved back until the whole design is in front of it (what it
        shows stays the same; the 3D view's may stand inside a part)."""
        if self.kind != "orthographic":
            return self
        back = self.depth(middle) - 3.0 * reach
        place = self.position + self.forward * back
        return Camera(self.kind, place, self.forward, self.up, self.extent)

    def project(self, points, width, height):
        """Where points of the design are in a picture of this size (pixels from its top left
        corner), as the renderer and the 3D view put them."""
        p = np.asarray(points, dtype=np.float64).reshape(-1, 3) - self.position
        x, y, z = p @ self.right, p @ self.up, p @ self.forward
        if self.kind == "orthographic":
            half = self.extent / 2.0
            x, y = x / half, y / half
        else:
            half = math.tan(self.extent / 2.0)
            x, y = x / (z * half), y / (z * half)
        short = min(width, height) / 2.0
        return np.stack([width / 2.0 + x * short, height / 2.0 - y * short], axis=1)


    def looks(self, width, height, first=0, last=None, beside=0):
        """The direction each pixel looks in (rows first..last of a picture of this size, and so
        many columns `beside` it on both sides): the other way round of project."""
        if last is None:
            last = height
        x = (np.arange(-beside, width + beside) + 0.5 - width / 2.0) / (min(width, height) / 2.0)
        y = (height / 2.0 - np.arange(first, last) - 0.5) / (min(width, height) / 2.0)
        half = 0.0 if self.kind == "orthographic" else math.tan(self.extent / 2.0)
        out = (
            self.forward
            + (x * half)[None, :, None] * self.right
            + (y * half)[:, None, None] * self.up
        )
        return out / np.linalg.norm(out, axis=2, keepdims=True)


FLAT_LENS = 50.0  # mm: an orthographic view is blurred as by this lens, standing where it sees as much


def lens(camera, scene, middle):
    """(the radius (mm) of the lens' opening, how far (mm) it is to what is sharp), or None: all is
    sharp. The lens is a real one in the design's own millimetres: 50 mm at f/5.6 opens 8.9 mm wide,
    so a small part taken from near is blurred much and a machine hardly."""
    if not scene["blur"]:
        return None
    away = camera.depth(scene["focus"] or middle)
    length = FLAT_LENS
    if camera.kind == "orthographic":
        away = camera.extent / 2.0 / math.tan(field_of_view(FLAT_LENS) / 2.0)
    else:
        length = focal_length(camera.extent)
    if away <= 1e-9:
        raise RenderError(tr("The point in focus is behind the camera: pick another one."))
    return length / scene["f_number"] / 2.0, away


def far_blur(camera, scene, middle, size):
    """How many pixels the edge of something endlessly far away is spread to each side."""
    found = lens(camera, scene, middle)
    if found is None or camera.kind == "orthographic":
        return 0.0  # (an orthographic picture sees one direction of the surroundings: one color)
    radius, away = found
    return radius / (away * math.tan(camera.extent / 2.0)) * min(size) / 2.0


def field_of_view(focal_length):
    """The angle (radians) the picture's shorter side covers with a lens of this length."""
    return 2.0 * math.atan(FILM / 2.0 / float(focal_length))


def focal_length(angle):
    return FILM / 2.0 / math.tan(float(angle) / 2.0)


# -- the scene file -------------------------------------------------------------------------------
BLOCK = 30000  # numbers written at a time: Python lets the window work between two blocks


def _floats(values):
    flat = np.asarray(values, dtype=np.float64).ravel()
    out = []
    for start in range(0, len(flat), BLOCK):
        part = flat[start : start + BLOCK].tolist()
        out.append(("%.7g " * len(part)) % tuple(part))
    return "".join(out)


def _ints(values):
    flat = np.asarray(values).ravel()
    return " ".join(
        " ".join(map(str, flat[start : start + BLOCK].tolist())) for start in range(0, len(flat), BLOCK)
    )


def _num(value):
    return "%.6g" % float(value)


def corner_normals(points, triangles, keep=math.cos(math.radians(35.0))):
    """Smooth normals for a mesh that has none of its own (a mesh body): (points, triangles,
    normals) with a point doubled where the surface has a real edge (more than 35 degrees
    between two triangles), so that a cube stays a cube and a ball becomes round."""
    points = np.asarray(points, dtype=np.float64)
    triangles = np.asarray(triangles, dtype=np.int64)
    a, b, c = (points[triangles[:, i]] for i in range(3))
    cross = np.cross(b - a, c - a)  # (as long as twice the area: big triangles count more)
    size = np.linalg.norm(cross, axis=1, keepdims=True)
    flat = cross / np.maximum(size, 1e-300)
    total = np.zeros_like(points)
    for i in range(3):
        np.add.at(total, triangles[:, i], cross)
    mean = total / np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-300)
    normals = mean[triangles]  # one per corner
    sharp = np.einsum("ijk,ik->ij", normals, flat) < keep
    # a corner whose triangle looks another way than the mean: the mean of the triangles there
    # that look its way
    if sharp.any():
        at = np.isin(triangles, np.unique(triangles[sharp]))
        tri, corner = np.nonzero(at)
        order = np.argsort(triangles[tri, corner], kind="stable")
        tri, corner = tri[order], corner[order]
        where = triangles[tri, corner]
        starts = np.flatnonzero(np.r_[True, where[1:] != where[:-1]])
        for start, end in zip(starts, np.r_[starts[1:], len(where)]):
            here = tri[start:end]
            if len(here) > 200:  # (a fan of hundreds: its own normals are good enough)
                normals[here, corner[start:end]] = flat[here]
                continue
            alike = (flat[here] @ flat[here].T) >= keep
            normals[here, corner[start:end]] = alike @ cross[here]
    normals /= np.maximum(np.linalg.norm(normals, axis=2, keepdims=True), 1e-300)
    # the same point with the same normal is one vertex again
    keyed = np.concatenate(
        [triangles.reshape(-1, 1), np.round(normals.reshape(-1, 3) * 2000.0).astype(np.int64)], axis=1
    )
    _unique, first, back = np.unique(keyed, axis=0, return_index=True, return_inverse=True)
    return (
        points[triangles.ravel()[first]],
        back.reshape(-1, 3),
        normals.reshape(-1, 3)[first],
    )


def across_strokes(points, triangles, uvs):
    """The direction (unit, one per corner) in which a pattern's v grows on each triangle: strokes
    run along u, the light they stretch goes across them."""
    p = np.asarray(points, dtype=np.float64)[np.asarray(triangles)]
    uv = np.asarray(uvs, dtype=np.float64).reshape(-1, 3, 2)
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    d1, d2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    turn = np.sign(d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1])
    across = (e2 * d1[:, :1] - e1 * d2[:, :1]) * turn[:, None]
    size = np.linalg.norm(across, axis=1, keepdims=True)
    across = np.where(size > 1e-12, across / np.maximum(size, 1e-300), (1.0, 0.0, 0.0))
    return np.repeat(across, 3, axis=0)


def clipped(points, triangles, normals, uvs, base, away):
    """What a Section Analysis leaves of a mesh: the part on the side of the plane through `base` that
    `away` does not point to. The triangles the plane runs through are cut along it; normals (one
    per point) and uvs (3 per triangle, or None) are worked out for the new corners."""
    points = np.asarray(points, dtype=np.float64)
    triangles = np.asarray(triangles, dtype=np.int64).reshape(-1, 3)
    normals = np.asarray(normals, dtype=np.float64)
    high = (points - np.asarray(base, dtype=np.float64)) @ _unit(away)
    over = high[triangles] > 0.0
    count = over.sum(axis=1)
    corner = None if uvs is None else np.asarray(uvs, dtype=np.float64).reshape(-1, 3, 2)
    whole = count == 0
    new_points, new_normals, new_triangles = [points], [normals], [triangles[whole]]
    new_uvs = None if corner is None else [corner[whole]]
    total = len(points)
    for lone_is_over in (True, False):
        rows = np.flatnonzero(count == (1 if lone_is_over else 2))
        if not len(rows):
            continue
        lone = np.argmax(over[rows] == lone_is_over, axis=1)
        order = (lone[:, None] + np.arange(3)) % 3  # (the lone corner first, the way round kept)
        t = np.take_along_axis(triangles[rows], order, axis=1)
        a, b, c = t[:, 0], t[:, 1], t[:, 2]
        share = [high[a] / (high[a] - high[other]) for other in (b, c)]  # (where it is cut)
        n = len(rows)
        ab, ac = total + np.arange(n), total + n + np.arange(n)
        total += 2 * n
        for other, part in zip((b, c), share):
            part = part[:, None]
            new_points.append(points[a] * (1.0 - part) + points[other] * part)
            mixed = normals[a] * (1.0 - part) + normals[other] * part
            size = np.linalg.norm(mixed, axis=1, keepdims=True)
            new_normals.append(np.where(size > 1e-9, mixed / np.maximum(size, 1e-300), normals[a]))
        if lone_is_over:  # (a four-sided rest: two triangles)
            new_triangles += [np.stack([ab, b, c], axis=1), np.stack([ab, c, ac], axis=1)]
        else:
            new_triangles.append(np.stack([a, ab, ac], axis=1))
        if corner is not None:
            u = np.take_along_axis(corner[rows], order[:, :, None], axis=1)
            u_ab, u_ac = (
                u[:, 0] * (1.0 - part[:, None]) + u[:, i] * part[:, None]
                for i, part in zip((1, 2), share)
            )
            if lone_is_over:
                new_uvs += [np.stack([u_ab, u[:, 1], u[:, 2]], axis=1), np.stack([u_ab, u[:, 2], u_ac], axis=1)]
            else:
                new_uvs.append(np.stack([u[:, 0], u_ab, u_ac], axis=1))
    return (
        np.concatenate(new_points),
        np.concatenate(new_triangles),
        np.concatenate(new_normals),
        None if new_uvs is None else np.concatenate(new_uvs).reshape(-1, 2),
    )


class Scene:
    """What goes into the scene file. Points are in design coordinates (mm)."""

    def __init__(self, low, high):
        low, high = np.asarray(low, dtype=np.float64), np.asarray(high, dtype=np.float64)
        self.low, self.high = low, high
        self.middle = (low + high) / 2.0
        self.reach = max(1e-9, float(np.linalg.norm(high - low)) / 2.0)
        self.scale = 1.0 / self.reach
        self.materials = {}  # name -> (material, its texture's file name or None)
        self.decals = {}  # name -> (its picture's file name, 0..1 how solid)
        self.meshes = []
        self.triangles = 0

    def add_material(self, name, made, texture_file=None):
        self.materials[name] = (made, texture_file)

    def add_decal(self, name, picture_file, opacity=1.0):
        """The look of a picture laid on a face: its colours, clear where the picture is clear."""
        self.decals[name] = (picture_file, float(opacity))

    def add_mesh(self, points, triangles, normals, material, uvs=None):
        """normals: one per point, or None (flat triangles); uvs: 3 per triangle, or None."""
        triangles = np.asarray(triangles, dtype=np.int64)
        if not len(triangles):
            return
        self.triangles += len(triangles)
        self.meshes.append((np.asarray(points, dtype=np.float64), triangles, normals, material, uvs))

    def placed(self, points):
        return (np.asarray(points, dtype=np.float64) - self.middle) * self.scale

    # -- its parts, as text
    def _shader(self, name, made, texture_file):
        glass = made["transmission"] > 0.0
        parts = {
            "base_color": " ".join(_num(c) for c in made["color"]),
            "metallic": _num(made["metallic"]),
            "roughness": _num(made["roughness"]),
            "ior": _num(made["ior"]),
            "alpha": _num(made["alpha"]),
        }
        if glass:
            parts["transmission_weight"] = _num(made["transmission"])
        if made["coat"] > 0.0:
            parts["coat_weight"] = _num(made["coat"])
            parts["coat_roughness"] = _num(made["coat_roughness"])
        if made["sheen"] > 0.0:
            parts["sheen_weight"] = _num(made["sheen"])
        if made["glow"] > 0.0:
            parts["emission_color"] = " ".join(_num(c) for c in made["glow_color"])
            parts["emission_strength"] = _num(made["glow"])
        relief = made.get("relief")
        if relief:
            parts["anisotropic"] = _num(relief["stretch"])
        lines = ['<shader name="%s">' % name]
        lines.append(
            '<principled_bsdf name="look" distribution="multi_ggx" %s />'
            % " ".join('%s="%s"' % item for item in sorted(parts.items()))
        )
        if texture_file:
            lines.append(
                '<image_texture name="pattern" filename="%s" %s interpolation="linear" '
                'extension="periodic" />' % (texture_file, SCREEN_COLORS)
            )
            lines.append('<connect from="pattern color" to="look base_color" />')
        if relief:
            lines += self._relief(made, relief)
        lines.append('<connect from="look bsdf" to="output surface" />')
        lines.append("</shader>")
        return "\n".join(lines)

    def _relief(self, made, relief):
        """The nodes that give a look its pattern's heights: {"file" (0..1), "depth" (mm),
        "duller", "stretch", "turns" (a file: where the strokes run the other way), "lacquer"}."""
        lines = [
            '<image_texture name="heights" filename="%s" colorspace="scene_linear" '
            'interpolation="cubic" extension="periodic" />' % relief["file"],
            '<bump name="bumps" distance="%s" />' % _num(relief["depth"] * self.scale),
            '<connect from="heights color" to="bumps height" />',
            '<connect from="bumps normal" to="look normal" />',
        ]
        if made["coat"] > 0.0 and not relief["lacquer"]:
            lines.append('<connect from="bumps normal" to="look coat_normal" />')
        if relief["duller"] > 0.0:  # (the deeper, the duller)
            lines += [
                '<math name="duller" math_type="multiply_add" value2="%s" value3="%s" use_clamp="true" />'
                % (_num(-relief["duller"]), _num(made["roughness"] + relief["duller"])),
                '<connect from="heights color" to="duller value1" />',
                '<connect from="duller value" to="look roughness" />',
            ]
        if relief["stretch"] > 0.0:
            lines += [
                '<tangent name="across" direction_type="uv_map" />',
                '<connect from="across tangent" to="look tangent" />',
            ]
            if relief["turns"]:
                lines += [
                    '<image_texture name="turns" filename="%s" colorspace="scene_linear" '
                    'interpolation="closest" extension="periodic" />' % relief["turns"],
                    '<connect from="turns color" to="look anisotropic_rotation" />',
                ]
        return lines

    def _decal_shader(self, name, picture_file, opacity):
        return "\n".join(
            [
                '<shader name="%s">' % name,
                '<principled_bsdf name="look" roughness="0.45" />',
                '<image_texture name="picture" filename="%s" %s interpolation="linear" '
                'extension="clamp" />' % (picture_file, SCREEN_COLORS),
                '<math name="shows" math_type="multiply" value2="%s" />' % _num(opacity),
                '<connect from="picture color" to="look base_color" />',
                '<connect from="picture alpha" to="shows value1" />',
                '<connect from="shows value" to="look alpha" />',
                '<connect from="look bsdf" to="output surface" />',
                "</shader>",
            ]
        )

    def _mesh(self, points, triangles, normals, material, uvs):
        smooth = normals is not None
        text = ['<state shader="%s" interpolation="%s">' % (material, "smooth" if smooth else "flat")]
        text.append('<mesh P="%s"' % _floats(self.placed(points)))
        if smooth:
            text.append(' N="%s"' % _floats(normals))
        if uvs is not None:
            text.append(' UV="%s"' % _floats(uvs))
            relief = self.materials.get(material, ({},))[0].get("relief")
            if relief and relief["stretch"] > 0.0:
                across = across_strokes(points, triangles, uvs)
                text.append(' tangent="%s" tangent_sign="%s"' % (_floats(across), "1 " * len(across)))  # no-tr
        text.append(' verts="%s"' % _ints(triangles))
        text.append(' nverts="%s"' % " ".join(["3"] * len(triangles)))
        text.append(" />\n</state>")
        return "".join(text)

    def _camera(self, camera, width, height, scene):
        # (an orthographic camera was moved out of the design, but its lens stands where it stood)
        opening = lens(camera, scene, self.middle)
        blur = ""
        if opening is not None:
            sharp = camera.depth(scene["focus"] or self.middle)
            if sharp <= 1e-9:
                raise RenderError(tr("The point in focus is behind the camera: pick another one."))
            radius = opening[0] * sharp / opening[1] * self.scale
            if camera.kind == "orthographic":  # (its matrix makes the picture's half 1 long)
                radius /= camera.extent / 2.0 * self.scale
            blur = ' aperturesize="%s" focaldistance="%.9g"' % (_num(radius), sharp * self.scale)  # no-tr
        place = self.placed(camera.position)[0:3]
        size = 1.0
        kind = 'camera_type="perspective" fov="%s"' % _num(camera.extent)  # no-tr
        if camera.kind == "orthographic":
            size = camera.extent / 2.0 * self.scale
            kind = 'camera_type="orthograph"'  # (its name for it: another one is a perspective)
        rows = [list(camera.right * size) + [0], list(camera.up * size) + [0]]
        rows += [list(camera.forward) + [0], list(place) + [1]]
        matrix = " ".join("%.9g" % v for row in rows for v in row)
        return (
            '<transform matrix="%s">\n<camera width="%d" height="%d" %s%s nearclip="1e-4" '
            'farclip="1e5" />\n</transform>' % (matrix, width, height, kind, blur)
        )

    def _ground(self, reflections):
        """A level plane under the design that shows only the shadow (and mirror image)."""
        far = 60.0
        z = float(self.placed(self.low)[2]) - 1e-4
        corners = "%g %g %.7g  %g %g %.7g  %g %g %.7g  %g %g %.7g" % (
            (-far, -far, z, far, -far, z, far, far, z, -far, far, z)
        )
        look = 'base_color="0.8 0.8 0.8" roughness="%s" specular_ior_level="%s"' % (  # no-tr
            ("0.12", "0.5") if reflections else ("1", "0")
        )
        return (
            '<shader name="ground">\n<principled_bsdf name="look" %s />\n'
            '<connect from="look bsdf" to="output surface" />\n</shader>\n'
            '<object name="ground" is_shadow_catcher="true" />\n'
            '<state shader="ground" object="ground" interpolation="flat">\n'
            '<mesh P="%s" verts="0 1 2 3" nverts="4" />\n</state>' % (look, corners)
        )

    def text(self, camera, size, scene, quality="standard", environment_file="environment.exr",
             open_background=None, denoise=True, seed=0, model_file=None, quick=0):
        """The scene file's text. model_file: the bodies stand in this file already
        (model_text), so that the next picture of the same design has only its few lines to write.
        quick: for a picture somebody waits for, the size of the light's map (its bright places are
        found on it) and the quick way of cleaning; the paths themselves are the same. scene: Scene Settings; open_background: leave the background
        out of the picture (its alpha says where nothing is), default: when it is a colour.
        (render.py always does, and lays the environment behind it itself: where a body's edge
        covers a pixel in part over the ground, Cycles 5.3 makes it darker than both.)"""
        width, height = size
        if open_background is None:
            open_background = scene["background"] == "color"
        camera = camera.outside(self.middle, self.reach)
        ground = scene["ground"] and self.above_ground(camera)
        out = ["<cycles>"]
        out.append(
            '<integrator seed="%d" max_bounce="16" max_diffuse_bounce="5" max_glossy_bounce="8" '
            'max_transmission_bounce="16" transparent_max_bounce="24" sample_clamp_indirect="20" '
            'filter_glossy="0.3" use_adaptive_sampling="%s" adaptive_threshold="%s" '
            'use_denoise="%s" denoiser_type="openimagedenoise" denoiser_quality="%s" '
            'denoise_use_gpu="false" />'
            % (
                int(seed),
                # (a pass counts as many light paths everywhere: they are averaged by their number)
                "false" if isinstance(quality, int) else "true",
                "0.02" if quality in ("draft", "preview") else ("0.01" if quality == "standard" else "0.004"),
                "true" if denoise else "false",
                "fast" if quick else "high",
            )
        )
        out.append(
            '<film filter_type="blackman_harris" filter_width="1.5" '
            'use_approximate_shadow_catcher="true" />'
        )
        out.append(self._camera(camera, width, height, scene))
        out.append(
            '<background transparent="%s">\n'
            '<environment_texture name="sky" filename="%s" colorspace="scene_linear" />\n'
            '<background name="light" strength="%s" />\n'
            '<connect from="sky color" to="light color" />\n'
            '<connect from="light background" to="output surface" />\n</background>'
            % (
                "true" if open_background else "false",
                environment_file,
                _num(scene["brightness"] / 100.0),
            )
        )
        # (so that the renderer looks for the bright places in it: a sun is a few pixels, which
        # the light paths alone hit once in thousands: no shadow, only specks)
        out.append(
            '<state shader="default_background">\n'
            '<light light_type="background" use_mis="true" map_resolution="%d" />\n</state>'
            % (quick or images.ENV_WIDTH)
        )
        if model_file is None:
            out += self._looks()
        else:
            out.append('<include src="%s" />' % model_file)
        if ground:
            out.append(self._ground(scene["reflections"]))
        lit = [made for made in scene["lamps"] if made["on"] and made["brightness"] > 0.0]
        for number, made in enumerate(lit):
            from . import render_light

            out.append(render_light.lamp_text(made, "lamp%d" % number, self.placed, self.scale))
        if model_file is None:
            out += [self._mesh(*mesh) for mesh in self.meshes]
        out.append("</cycles>\n")
        return "\n".join(out)

    def _looks(self):
        out = [self._shader(name, *self.materials[name]) for name in sorted(self.materials)]
        return out + [self._decal_shader(name, *self.decals[name]) for name in sorted(self.decals)]

    def model_text(self):
        """The bodies and their looks alone, as a file of its own (text's model_file)."""
        parts = ["<cycles>"] + self._looks() + [self._mesh(*mesh) for mesh in self.meshes]
        return "\n".join(parts + ["</cycles>\n"])

    def above_ground(self, camera):
        """False when the picture is taken from under the ground: the plane would hide the
        design."""
        if camera.kind == "orthographic":
            return camera.forward[2] <= 1e-9
        return camera.position[2] > self.low[2]


# -- the program ---------------------------------------------------------------------------------
def command(program, scene_file, out_file, quality="standard", threads=0):
    return [
        program,
        "--samples",
        str(samples(quality)),
        "--output",
        out_file,
        "--width",
        "0",
        "--height",
        "0",
        "--threads",
        str(max(0, int(threads))),
        "--background",
        scene_file,
    ]


_PROGRESS = re.compile(r"Progress\s+(\d+(?:\.\d+)?)")


def progress(text):
    """How far the renderer is (0..1) by the last line of its output, or None."""
    found = _PROGRESS.findall(text)
    return max(0.0, min(1.0, float(found[-1]) / 100.0)) if found else None


def complaint(text):
    """What the renderer said was wrong, as one short line ('' when it said nothing)."""
    lines = [line.strip() for line in re.split(r"[\r\n]+", text or "")]
    wrong = [l for l in lines if re.search(r"error|fail|unknown|out of memory", l, re.I)]
    return (wrong[-1] if wrong else "")[:300]


def program_name(windows):
    return "cycles.exe" if windows else "cycles"


def find_program(places, windows):
    """The renderer in the first of `places` that has it (the folder itself, or one called
    fission180-renderer in it), or None."""
    for place in places:
        if not place:
            continue
        for folder in (place, os.path.join(place, "fission180-renderer")):
            path = os.path.join(folder, program_name(windows))
            if os.path.isfile(path):
                return path
    return None
