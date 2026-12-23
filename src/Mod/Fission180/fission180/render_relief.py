# SPDX-License-Identifier: LGPL-2.1-or-later
"""The relief of the patterns, for the RENDER workspace (docs/fission180/dev/briefs/track-f2.md, 2):
how high, in millimetres, the surface stands at each point of a pattern, and what else it does to the
light (a brushed metal stretches a lamp's reflection across the strokes, a pore is duller than
the wood round it). numpy only: no FreeCAD, no Qt, no picture file.

The heights come from the same random grids as the pattern's colors (appearance_textures.MAKERS): a
crease that is dark is a crease that is deep. They belong to Scale 100 %; a pattern twice as large is
twice as deep (render_core multiplies), so that its slopes stay what they are.

    heights(name)   (size x size array 0..1, the depth in mm between 0 and 1) or None: no relief
    relief(name)    the numbers in RELIEFS, or None

The depths are those of common products: a medium knurl has grooves 1.4 mm apart, 90 degrees wide; a
carbon cloth of 200 g/m2 has tows 2 mm wide; open pores of oak are about 0.1 mm deep.
"""

import math

import numpy as np

from . import appearance_textures as textures

SIZE = 1024  # pixels of a height picture: 0.02 to 0.08 mm each
WOOD_SIZE = 2048  # (a wood's repeat is 90 mm, its pores are 0.15 mm wide)

# pattern: (depth in mm, how much duller the deepest place is, how stretched the reflections are
# (0 round .. 1 a line), a clear lacquer lies flat over it, how much of the pattern's drawn light and
# dark stays: the 3D view draws a relief's shading as color, here the lamps make it)
RELIEFS = {
    "brushed": (0.004, 0.0, 0.8, False, 0.35),
    "brushed_long": (0.004, 0.0, 0.85, False, 0.35),
    "knurl": (0.6, 0.0, 0.0, False, 0.12),
    "leather": (0.22, 0.15, 0.0, False, 0.7),
    "leather_coarse": (0.38, 0.15, 0.0, False, 0.7),
    "cloth": (0.22, 0.0, 0.0, False, 0.6),
    "carbon": (0.10, 0.0, 0.75, True, 0.45),
    "carbon_plain": (0.10, 0.0, 0.75, True, 0.45),
    "wood_oak": (0.11, 0.25, 0.0, False, 1.0),
    "wood_fine": (0.06, 0.2, 0.0, False, 1.0),
    "wood_pine": (0.05, 0.1, 0.0, False, 1.0),
    "wood_wavy": (0.06, 0.2, 0.0, False, 1.0),
    "mesh": (0.72, 0.0, 0.0, False, 0.9),
    "mesh_small": (0.3, 0.0, 0.0, False, 0.9),
    "foam": (0.25, 0.0, 0.0, False, 0.7),
    "speckle": (0.02, 0.0, 0.0, False, 0.8),
}
_HEIGHTS = {}


class Relief:
    def __init__(self, name):
        self.name = name
        self.depth, self.duller, self.stretch, self.under_lacquer, self.ink = RELIEFS[name]


def relief(name):
    return Relief(name) if name in RELIEFS else None


def names():
    return sorted(RELIEFS)


# -- the pattern's grids, for whole pictures at once ----------------------------------------------
def _grid(size):
    at = (np.arange(size) + 0.5) / size
    return np.meshgrid(at, at)  # (u along a row, v = 0 in the first row)


def _smooth(t):
    return t * t * (3.0 - 2.0 * t)


def _lattice(nx, ny, seed, u, v):
    """appearance_textures.Lattice.at for arrays."""
    values = np.array(textures.Lattice(nx, ny, seed).values)
    x, y = u * nx, v * ny
    ix, iy = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = _smooth(x - ix), _smooth(y - iy)
    ix, iy = ix % nx, iy % ny
    jx, jy = (ix + 1) % nx, (iy + 1) % ny
    a, b, c, d = values[iy, ix], values[iy, jx], values[jy, ix], values[jy, jx]
    return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy


def _cells(n, seed, u, v):
    """For arrays, with appearance_textures.Cells' points: the distance to the nearest one, and how
    far it is to the border with the next cell (a true distance: where two points lie close
    together the difference of their distances is small everywhere, a pit instead of a crease)."""
    points = np.array(textures.Cells(n, seed).points)
    x, y = u * n, v * n
    ix, iy = np.floor(x).astype(int), np.floor(y).astype(int)
    first, near_x, near_y = np.full(u.shape, 9.0), np.zeros(u.shape), np.zeros(u.shape)
    around = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cx, cy = ix + dx, iy + dy
            p = points[cy % n, cx % n]
            px, py = cx + p[..., 0] - x, cy + p[..., 1] - y
            around.append((px, py))
            closer = np.hypot(px, py) < first
            near_x, near_y = np.where(closer, px, near_x), np.where(closer, py, near_y)
            first = np.hypot(near_x, near_y)
    border = np.full(u.shape, 9.0)
    for px, py in around:
        apart = np.hypot(px - near_x, py - near_y)
        far = np.where(apart > 1e-9, (px**2 + py**2 - first**2) / (2.0 * np.maximum(apart, 1e-9)), 9.0)
        border = np.minimum(border, far)
    return first, border


def _fract(x):
    return x - np.floor(x)


def _ramp(low, high, x):
    return _smooth(np.clip((x - low) / (high - low), 0.0, 1.0))


# -- the reliefs, 0 (deepest) to 1 -------------------------------------------------------------------
def _brushed(u, v, streaks, long_streaks, seed):
    # (strokes along u, finer than the 3D view can draw: 0.08 mm wide)
    fine = _lattice(streaks[0], 480, seed + 5, u, v)
    return 0.6 * fine + 0.4 * _lattice(long_streaks[0], 160, seed + 6, u, v)


KNURL_FLAT = 0.85  # the tips are cut flat at this height, as a knurling wheel leaves them


def _knurl(u, v, lines):
    # two sets of V grooves of 90 degrees: `up` rises from 0 in a groove's middle to 1 half way to
    # the next one (the drawn dark line is 0.16 wide: its middle is at 0.08)
    def up(t):
        return 2.0 * np.abs(_fract(t - 0.08 + 0.5) - 0.5)

    return np.minimum(np.minimum(up((u + v) * lines), up((u - v) * lines)), KNURL_FLAT) / KNURL_FLAT


def _leather(u, v, count, edge, seed):
    first, border = _cells(count, seed, u, v)
    crease = _ramp(0.0, 1.1 * edge, border)
    dome = 1.0 - 0.25 * np.clip(first, 0.0, 1.0) ** 2
    grain = _lattice(160, 160, seed + 9, u, v) - 0.5
    return crease * dome * 0.93 + 0.05 * grain


def _cloth(u, v, threads):
    x, y = u * threads, v * threads
    over = (np.floor(x) + np.floor(y)) % 2 == 0  # the thread along u lies on top

    def round_(t):
        return np.sqrt(np.clip(1.0 - (2.0 * _fract(t) - 1.0) ** 2, 0.0, 1.0))

    along_u = round_(y) * (0.55 + 0.45 * np.sin(math.pi * _fract(x)))
    along_v = round_(x) * (0.55 + 0.45 * np.sin(math.pi * _fract(y)))
    return np.where(over, along_u, along_v)


def carbon_over(u, v, tows, twill):
    """Where the tow that runs along v lies on top (appearance_textures draws it lighter)."""
    iu, iv = np.floor(u * tows), np.floor(v * tows)
    return (iu - iv) % 4 < 2 if twill else (iu + iv) % 2 == 0


def _carbon(u, v, tows, twill):
    over = carbon_over(u, v, tows, twill)
    across = np.where(over, _fract(u * tows), _fract(v * tows))
    crown = 1.0 - np.abs(2.0 * across - 1.0) ** 4
    threads = 0.04 * np.cos(across * 2.0 * math.pi * 12)
    return 0.1 + 0.85 * crown + threads * crown


WOODS = {  # appearance_textures' numbers: rings, wave, sharp, depth, pores, seed, fine, early
    "wood_oak": (12, 2.2, 3, 0.42, 0.18, 81, (6, 12, 0.6), False),
    "wood_fine": (26, 1.2, 2, 0.22, 0.14, 91, (8, 20, 0.4), False),
    "wood_pine": (7, 1.8, 4, 0.4, 0.0, 101, (6, 12, 0.6), True),
    "wood_wavy": (10, 3.6, 2, 0.36, 0.12, 111, (5, 7, 1.2), False),
}


def _wood_parts(name, u, v):
    """(the dark of the year rings 0..1, how much of a pore is here 0..1)"""
    rings, wave, sharp, _depth, pores, seed, fine, early = WOODS[name]
    bend, ripple = _lattice(2, 3, seed, u, v), _lattice(fine[0], fine[1], seed + 1, u, v)
    band = _fract(v * rings + wave * (bend - 0.5) + fine[2] * (ripple - 0.5))
    ring = band**sharp if early else (np.abs(band - 0.5) * 2.0) ** sharp
    if not pores:
        return ring, np.zeros(u.shape)
    # short, fine lines along the grain, 0.15 mm wide and 3 mm long, more of them beside a ring
    # (the 3D view, whose picture has 0.7 mm a pixel, draws them as a few thick ones)
    pore = _ramp(0.70, 0.86, _lattice(30, 420, seed + 3, u, v) - 0.10 * (1.0 - ring))
    return ring, pore


def _wood(name, u, v):
    ring, pore = _wood_parts(name, u, v)
    if WOODS[name][7]:  # softwood brushed by use: the soft early wood lies lower than the year's end
        return 0.35 + 0.6 * ring
    seed = WOODS[name][5]
    return 0.92 + 0.08 * _lattice(6, 240, seed + 8, u, v) - 0.9 * pore


def grain(name, size=WOOD_SIZE):
    """A wood's pattern as appearance_textures draws it (-1..1: below 0 darker), with pores as fine
    as they are; None: not a wood."""
    if name not in WOODS:
        return None
    u, v = _grid(int(size))
    ring, pore = _wood_parts(name, u, v)
    depth, pores, seed = WOODS[name][3], WOODS[name][4], WOODS[name][5]
    return -depth * ring + 0.14 * (_lattice(2, 2, seed + 2, u, v) - 0.5) - 1.3 * pores * pore


def _mesh(u, v, cells):
    wire = 0.24

    def bar(t):
        t = _fract(t * cells)
        inside = np.clip(1.0 - (2.0 * t / wire - 1.0) ** 2, 0.0, 1.0)
        return np.where(t < wire, 0.25 + 0.75 * np.sqrt(inside), 0.0)

    return np.maximum(bar(u), bar(v))


def _foam(u, v):
    first, border = _cells(9, 51, u, v)
    return _ramp(0.0, 0.24, border) * (1.0 - 0.3 * np.clip(first, 0.0, 1.0) ** 2)


def _speckle(u, v):
    return 0.75 * _lattice(72, 72, 41, u, v) + 0.25 * _lattice(36, 36, 47, u, v)


MAKERS = {
    "brushed": lambda u, v: _brushed(u, v, (3, 180), (2, 40), 11),
    "brushed_long": lambda u, v: _brushed(u, v, (1, 150), (1, 36), 21),
    "knurl": lambda u, v: _knurl(u, v, 10),
    "leather": lambda u, v: _leather(u, v, 16, 0.2, 61),
    "leather_coarse": lambda u, v: _leather(u, v, 9, 0.18, 71),
    "cloth": lambda u, v: _cloth(u, v, 28),
    "carbon": lambda u, v: _carbon(u, v, 8, True),
    "carbon_plain": lambda u, v: _carbon(u, v, 8, False),
    "wood_oak": lambda u, v: _wood("wood_oak", u, v),
    "wood_fine": lambda u, v: _wood("wood_fine", u, v),
    "wood_pine": lambda u, v: _wood("wood_pine", u, v),
    "wood_wavy": lambda u, v: _wood("wood_wavy", u, v),
    "mesh": lambda u, v: _mesh(u, v, 5),
    "mesh_small": lambda u, v: _mesh(u, v, 12),
    "foam": _foam,
    "speckle": _speckle,
}


def heights(name, size=None):
    """The pattern's heights, 0 (deepest) to 1, rows from v = 0; None: a pattern without relief.
    Cached."""
    size = size or (WOOD_SIZE if name in WOODS else SIZE)
    key = (name, int(size))
    if key not in _HEIGHTS:
        maker = MAKERS.get(name)
        if maker is None:
            return None
        u, v = _grid(int(size))
        _HEIGHTS[key] = np.clip(maker(u, v), 0.0, 1.0).astype(np.float32)
    return _HEIGHTS[key]


def turns(name, size=SIZE):
    """Where the strokes run across u instead of along it (1.0: the carbon tows of the other
    direction), or None: along u everywhere."""
    if name not in ("carbon", "carbon_plain"):
        return None
    u, v = _grid(int(size))
    return carbon_over(u, v, 8, name == "carbon").astype(np.float32)
