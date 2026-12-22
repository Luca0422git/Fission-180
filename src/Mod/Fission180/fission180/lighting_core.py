# SPDX-License-Identifier: LGPL-2.1-or-later
"""The lights of the 3D view's environments (Display Settings > Environment), by numbers.

Every environment but Theme has a rig of its own: up to five lights that stand still in the
design's space (Z is up), so a part turned in the view is lit from the same side as before, as
a real object on a table is. No picture and no file: each light is a direction, a colour and a
strength written here (Fusion lights the model from pictures all round it; those are
Autodesk's, and FreeCAD's faces cannot be lit from a picture without a change to its C++).

A weaker lamp beside the camera (FRONT) goes with every rig, so the side you look at is never
black. FreeCAD's own fill light, part of the design's scene, stays on too: it shines from the
right behind the camera and mostly shows on faces seen edge-on.

How glossy a face is stays the body's own (its appearance): Soft Light has many weak lights,
so many faint highlights; Sharp Highlights one strong one.

Pure numbers, no FreeCAD: unit tested (test_lighting_core.py).
"""

import math

# the lamp beside the camera: the way it shines in the camera's own space (-z: ahead), and its
# strength where a rig does not have its own
FRONT = (0.2425, -0.2425, -0.9393)
FRONT_STRENGTH = 0.40
FRONT_OF = {"Rim Highlights": 0.16, "Sharp Highlights": 0.28, "Soft Light": 0.45, "Dark Sky": 0.30}


def light(x, y, z, strength, colour=(1.0, 1.0, 1.0)):
    """A light shining along (x, y, z): z < 0 shines down."""
    size = math.sqrt(x * x + y * y + z * z)
    return ((x / size, y / size, z / size), float(strength), tuple(colour))


# name -> lights. The first light is the key light: Object Shadow falls along it.
RIGS = {
    "Photo Booth": [
        light(-0.45, 0.55, -1.0, 0.75),
        light(0.8, 0.5, -0.45, 0.42),
        light(0.0, -1.0, -0.3, 0.24),
        light(0.0, 0.0, 1.0, 0.27),  # the white floor's bounce
    ],
    "River Rubicon": [
        light(-0.7, 0.35, -0.8, 0.93, (1.0, 0.93, 0.80)),  # low sun
        light(0.4, -0.3, -1.0, 0.30, (0.70, 0.82, 1.0)),  # sky
        light(0.5, -0.8, 0.35, 0.27, (0.95, 0.72, 0.52)),  # the red rock's bounce
    ],
    "Dark Sky": [
        light(0.55, 0.45, -0.9, 0.68, (0.82, 0.89, 1.0)),
        light(-0.9, -0.4, -0.2, 0.33, (0.45, 0.60, 1.0)),
    ],
    "Infinity Pool": [
        light(-0.35, 0.6, -1.0, 0.78, (1.0, 0.98, 0.94)),
        light(0.7, -0.4, -0.5, 0.30, (0.75, 0.90, 1.0)),
        light(0.0, 0.0, 1.0, 0.36, (0.55, 0.82, 0.92)),  # the water's bounce
    ],
    "Grey Room": [
        light(-0.3, 0.4, -1.0, 0.63),
        light(0.9, 0.3, -0.35, 0.30),
        light(-0.6, -0.9, -0.2, 0.21),
    ],
    "Tranquility Blue": [
        light(-0.5, 0.6, -0.9, 0.69, (0.90, 0.95, 1.0)),
        light(0.9, 0.0, -0.3, 0.39, (0.55, 0.75, 1.0)),
        light(0.0, 0.0, 1.0, 0.21, (0.40, 0.60, 0.90)),
    ],
    "Cool Light": [
        light(-0.5, 0.6, -0.9, 0.75, (0.86, 0.93, 1.0)),
        light(0.8, 0.4, -0.4, 0.39, (0.74, 0.86, 1.0)),
        light(0.0, 0.0, 1.0, 0.18, (0.80, 0.88, 1.0)),
    ],
    "Rim Highlights": [
        light(0.15, -0.95, -0.55, 0.93),  # from behind
        light(1.0, -0.35, -0.15, 0.60),
        light(-1.0, -0.35, -0.15, 0.60),
    ],
    "Soft Light": [
        light(0.0, 0.0, -1.0, 0.51),
        light(1.0, 0.0, -0.25, 0.26),
        light(-0.5, 0.87, -0.25, 0.26),
        light(-0.5, -0.87, -0.25, 0.26),
        light(0.0, 0.0, 1.0, 0.27),
    ],
    "Sharp Highlights": [
        light(-0.55, 0.65, -0.85, 1.00),
        light(0.9, -0.2, -0.3, 0.33),
    ],
    "Warm Light": [
        light(-0.6, 0.5, -0.9, 0.83, (1.0, 0.90, 0.74)),
        light(0.8, 0.5, -0.4, 0.36, (1.0, 0.82, 0.62)),
        light(0.0, 0.0, 1.0, 0.18, (1.0, 0.85, 0.70)),
    ],
}

# where the shadows of Object Shadow fall under Theme, whose light turns with the camera
THEME_KEY = light(-0.45, 0.55, -1.0, 0.5)[0]


def rig(name):
    """The lights of an environment; [] for Theme (FreeCAD's own lights)."""
    return RIGS.get(name, [])


def front(name):
    """The strength of the lamp beside the camera."""
    return FRONT_OF.get(name, FRONT_STRENGTH) if rig(name) else 0.0


def key_direction(name):
    """The way the environment's strongest light shines (a unit vector)."""
    lights = rig(name)
    return lights[0][0] if lights else THEME_KEY


def brightness(name, normal):
    """(r, g, b) of light the rig puts on a white face with this outward unit normal (without
    the lamp beside the camera)."""
    total = [0.0, 0.0, 0.0]
    for direction, strength, colour in rig(name):
        facing = -sum(d * n for d, n in zip(direction, normal))
        if facing > 0:
            for i in range(3):
                total[i] += facing * strength * colour[i]
    return tuple(total)


# -- the shadow's own camera ---------------------------------------------------------------------
def axes(direction):
    """(right, up, back) unit vectors of a camera looking along `direction` (back = the way it
    does not look): right-handed."""
    back = tuple(-c for c in direction)
    helper = (0.0, 0.0, 1.0) if abs(back[2]) < 0.95 else (0.0, 1.0, 0.0)
    right = _unit(_cross(helper, back))
    return right, _cross(back, right), back


def shadow_matrix(direction, centre, radius):
    """World point -> (0..1, 0..1, 0..1) in the shadow picture: 4 rows of 4. The ball round
    `centre` fills it; depth 0 is nearest the light."""
    right, up, back = axes(direction)
    rows = []
    for axis, sign in ((right, 1.0), (up, 1.0), (back, -1.0)):
        k = sign / (2.0 * radius)
        rows.append([axis[0] * k, axis[1] * k, axis[2] * k, 0.5 - k * _dot(axis, centre)])
    rows.append([0.0, 0.0, 0.0, 1.0])
    return rows


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a):
    size = math.sqrt(_dot(a, a))
    return tuple(c / size for c in a)


# -- a weak graphics card ------------------------------------------------------------------------
SLOW_MS = 12.0  # effects dearer than this rest while the view moves
REST_MS = 180  # ... and are drawn this long after it stopped


class Budget:
    """Whether the effects are drawn in this frame. Their cost is measured (the first frames,
    then every 30th); once it is above SLOW_MS they are left out while the view moves and come
    back when it rests, so turning a big design stays as quick as without them."""

    def __init__(self):
        self.cost = None
        self.frames = 0
        self.last_view = None

    def measure_now(self):
        return self.frames < 3 or self.frames % 30 == 0

    def spent(self, ms):
        # the first frame also compiles the shaders: the lowest of the first three counts
        if self.cost is None or self.frames <= 3:
            self.cost = ms if self.cost is None else min(self.cost, ms)
        else:
            self.cost = 0.5 * self.cost + 0.5 * ms

    def slow(self):
        return self.cost is not None and self.frames >= 2 and self.cost > SLOW_MS

    def wants(self, view_key):
        """True: draw them now. view_key: the camera (any comparable value)."""
        moved = self.last_view is not None and view_key != self.last_view
        self.last_view = view_key
        return not (moved and self.slow())
