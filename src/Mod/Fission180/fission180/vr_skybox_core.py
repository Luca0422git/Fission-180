# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's skyboxes, the pure part (vr_skybox.py draws them with Coin and QPainter).

Luca (2026-12-12): something to look at in the void, "a vaporwave skybox, a matrix one with
falling text, a gradient, maybe a geometric city. Nothing crazy. Nothing that's going to take
away from GPU and CPU resources" ... "make all of them".

Each is a big inside-out shape around your head (room metres, +Y up, -Z ahead where VR
started): it follows the head's position, never its turn, so it looks infinitely far away.
It is drawn first and without depth (everything else is in front of it), so it never needs a
far plane of its own. A few hundred triangles each:

- gradient: a dome whose colour runs from the ground through a soft glow at the horizon to the
  sky, in the colours of the look Fission uses (Dark, Light, Neon Lights);
- vaporwave: a purple-to-pink sunset dome, a big sun ahead cut into stripes in its lower half,
  a glowing grid on the ground fading into the horizon;
- matrix: a dark dome with strips of falling green characters around you; the characters are
  painted once, and the strips' texture slides down slowly (three speeds), never repainted;
- city: low-poly building silhouettes on the horizon (a far, paler ring and a near ring with
  lit windows painted once) under a dusk sky in the look's colours.

No Qt, no FreeCAD, no Coin: unit tested in Fission180Tests/unit/test_vr_skybox_core.py.
"""

import math
import random

KINDS = ("gradient", "vaporwave", "matrix", "city")  # (vr_settings_core.SKYBOXES but "off")
RADIUS = 100.0  # metres: the dome around the head (the eye cameras' far plane is at 1000 m)
AROUND = 16  # the dome's sides (its colours change only with height: the sides never show)
# The dome's rings (elevation, degrees): close together near the horizon, where the colours turn.
LATITUDES = (-90.0, -45.0, -15.0, -4.0, -1.0, 0.0, 1.5, 4.0, 9.0, 18.0, 32.0, 52.0, 72.0, 90.0)

# vaporwave
SUN_ELEVATION = 12.0  # degrees: the sun's middle, ahead
SUN_SIZE = 10.0  # degrees: its radius as seen from the head
GRID_DEPTH = 4.0  # metres below the head: the glowing grid (its far edge 2.5 degrees under the horizon)
GRID_STEP = 2.5  # metres between its lines

# matrix
MATRIX_COLUMNS = 16  # glyph columns across the texture
MATRIX_ROWS = 24  # glyph rows down it
STRIP_COLUMNS = 4  # glyph columns per strip (a strip moves as one)
STRIPS = 32
MATRIX_RADIUS = 30.0
MATRIX_SPAN = (-25.0, 25.0)  # metres below and above the head
TILE_M = 24.0  # metres the texture covers, across and down
MATRIX_SPEEDS = (0.03, 0.045, 0.06)  # textures a second, the strips' three speeds
# The strips hide most of the matrix's dome (they are opaque and drawn after it, with no depth
# test): the dome is built without the triangles behind them (matrix_dome), a third of a full
# layer of pixels less per eye. Kept this many degrees inside the strips' top and bottom edges
# as seen from their middle (the dome's triangles are flat; the eyes are off the middle).
MATRIX_HIDDEN_MARGIN = 5.0
GLYPHS = "0123456789ABCDEFHKMNTXZ:=*+<>"

# city
GROUND_DEPTH = 5.0  # metres below the head the buildings stand on
NEAR_RING = (36, 60.0)  # (buildings, metres)
FAR_RING = (48, 80.0)
NEAR_HEIGHTS = (2.0, 13.0)  # metres above the head a building's top reaches: on the horizon
FAR_HEIGHTS = (5.0, 20.0)
WINDOW_TILE_M = 8.0  # metres the window texture covers


# -- colours -------------------------------------------------------------------------------------
def _rgb(value):
    value = (value or "#000000").strip().lower()
    try:
        return tuple(int(value[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    except ValueError:
        return (0.0, 0.0, 0.0)


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(int(min(max(math.floor(c * 255.0 + 0.5), 0), 255)) for c in rgb)


def mix(a, b, t):
    """The colour t of the way from a to b ("#rrggbb")."""
    t = min(max(float(t), 0.0), 1.0)
    return _hex(tuple(x + (y - x) * t for x, y in zip(_rgb(a), _rgb(b))))


def ramp(stops, elevation):
    """The colour (r, g, b 0..1) at an elevation (degrees) of stops [(elevation, "#rrggbb")],
    sorted: straight between two stops, the end ones beyond them."""
    if elevation <= stops[0][0]:
        return _rgb(stops[0][1])
    for (e0, c0), (e1, c1) in zip(stops, stops[1:]):
        if elevation <= e1:
            t = (elevation - e0) / (e1 - e0) if e1 > e0 else 1.0
            a, b = _rgb(c0), _rgb(c1)
            return tuple(x + (y - x) * t for x, y in zip(a, b))
    return _rgb(stops[-1][1])


def palette(kind, look, roles):
    """The colours of a skybox in a look ("dark", "light", "neon"; roles: vr_look.roles of
    it): {"stops": [(elevation, "#rrggbb")] from the ground to the sky, and the kind's own}."""
    roles = roles or {}
    accent = roles.get("laser") or "#3fa9f5"  # Fission blue; Neon Lights' first colour
    second = roles.get("warn") or "#ffb000"  # amber; Neon Lights' second colour
    if kind == "vaporwave":
        grid = accent if look == "neon" else "#ff4fd8"
        return {
            "stops": [(-90.0, "#07010f"), (-15.0, "#12042a"), (-4.0, "#2a0a4a"), (-1.0, "#7a2a7e"),
                      (0.0, "#ff8fb1"), (1.5, "#ff6ec7"), (9.0, "#a3297a"), (32.0, "#3a0f5c"),
                      (90.0, "#0c0320")],
            "sun_top": "#ffe66d",
            "sun_bottom": "#ff3c8e",
            "grid": grid,
            "grid_far": "#4a1466",  # (the ground's colour where the grid ends: no ragged edge)
        }
    if kind == "matrix":
        return {
            "stops": [(-90.0, "#000000"), (-15.0, "#010603"), (0.0, "#03140a"), (18.0, "#010603"),
                      (90.0, "#000000")],
            "glyph": "#00c843",
            "glyph_head": "#c8ffd8",
            "ground": "#000000",
        }
    if kind == "city":
        if look == "light":
            return {
                "stops": [(-90.0, "#6f7a88"), (-4.0, "#a9b3c0"), (0.0, "#f1f4f8"), (9.0, "#cfe0f1"),
                          (32.0, "#9cc0e4"), (90.0, "#6f9cc8")],
                "far": "#9aa8ba",
                "facade": "#5d6b7e",
                "window": "#e8f1fb",
                "window_alt": "#ffffff",
            }
        if look == "neon":
            return {
                "stops": [(-90.0, "#020006"), (-4.0, "#0a0414"), (0.0, mix(accent, "#140626", 0.45)),
                          (4.0, mix(accent, "#0c0418", 0.7)), (18.0, "#0e0520"), (90.0, "#04010a")],
                "far": "#1a0b2e",
                "facade": "#0b0416",
                "window": accent,
                "window_alt": second,
            }
        return {
            "stops": [(-90.0, "#030406"), (-4.0, "#0a0d12"), (0.0, mix(accent, "#1a2433", 0.55)),
                      (4.0, mix(accent, "#141d2c", 0.75)), (18.0, "#0c1422"), (90.0, "#04060b")],
            "far": "#151e2d",
            "facade": "#0a0f18",
            "window": "#ffd27a",
            "window_alt": accent,
        }
    # gradient
    if look == "light":
        return {"stops": [(-90.0, "#8f99a6"), (-4.0, "#bcc5d0"), (0.0, "#e9eef5"), (9.0, "#d3e2f0"),
                          (32.0, "#a7c4e2"), (90.0, "#7fa6cc")]}
    if look == "neon":
        return {"stops": [(-90.0, "#020006"), (-4.0, "#0a0414"), (0.0, mix(accent, "#140626", 0.55)),
                          (4.0, mix(second, "#0c0418", 0.8)), (32.0, "#0b0420"), (90.0, "#05010c")]}
    return {"stops": [(-90.0, "#030406"), (-4.0, "#0b0e14"), (0.0, mix(accent, "#101a2a", 0.72)),
                      (9.0, "#111c2e"), (32.0, "#0a1220"), (90.0, "#04060b")]}


# -- shapes ----------------------------------------------------------------------------------------
def _direction(azimuth, elevation):
    """A direction from the head: azimuth 0 ahead (-Z), turning right (+X); elevation up."""
    ce = math.cos(elevation)
    return (ce * math.sin(azimuth), math.sin(elevation), -ce * math.cos(azimuth))


def _normal(points, tri):
    a, b, c = (points[i] for i in tri)
    u = tuple(y - x for x, y in zip(a, b))
    v = tuple(y - x for x, y in zip(a, c))
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


def _inward(points, tri):
    """tri wound so it faces the head (the middle of the shape)."""
    middle = tuple(sum(points[i][k] for i in tri) for k in range(3))
    n = _normal(points, tri)
    if sum(a * b for a, b in zip(n, middle)) > 0.0:
        return (tri[0], tri[2], tri[1])
    return tuple(tri)


def dome(radius=RADIUS, around=AROUND, rings=None, latitudes=None):
    """A closed sphere around the head, its faces turned in: (points, triangles, elevations).
    latitudes: its rings' elevations (degrees, -90 to 90, the poles included); rings: that many
    even bands instead."""
    if latitudes is None:
        n = int(rings or 8)
        latitudes = [-90.0 + 180.0 * j / n for j in range(n + 1)]
    lats = list(latitudes)
    points = [(0.0, -float(radius), 0.0)]
    elevations = [-90.0]
    for lat in lats[1:-1]:
        for i in range(around):
            d = _direction(2.0 * math.pi * i / around, math.radians(lat))
            points.append(tuple(radius * c for c in d))
            elevations.append(float(lat))
    points.append((0.0, float(radius), 0.0))
    elevations.append(90.0)
    top = len(points) - 1
    circles = len(lats) - 2

    def at(ring, i):
        return 1 + ring * around + (i % around)

    tris = []
    for i in range(around):
        tris.append((0, at(0, i), at(0, i + 1)))
        tris.append((top, at(circles - 1, i + 1), at(circles - 1, i)))
    for ring in range(circles - 1):
        for i in range(around):
            a, b = at(ring, i), at(ring, i + 1)
            c, d = at(ring + 1, i + 1), at(ring + 1, i)
            tris.append((a, b, c))
            tris.append((a, c, d))
    return points, [_inward(points, t) for t in tris], elevations


def sun_bands(radius=RADIUS, elevation=SUN_ELEVATION, size=SUN_SIZE):
    """The vaporwave sun: a disc ahead, in front of the dome, cut into horizontal bands; its
    lower half striped, the gaps growing towards its bottom. (quads, shade): each quad's four
    corners (top left, top right, bottom right, bottom left as seen from the head) and its
    (top, bottom) from 0 (the sun's top) to 1 (its bottom), for its colours."""
    d = radius * 0.9
    el = math.radians(elevation)
    r = d * math.tan(math.radians(size))
    centre = tuple(d * c for c in _direction(0.0, el))
    right = (1.0, 0.0, 0.0)
    up = (0.0, math.cos(el), math.sin(el))
    bands = [(i / 32.0, (i + 1) / 32.0) for i in range(16)]  # the top half: solid
    gaps = (0.012, 0.02, 0.03, 0.04, 0.05)
    for i, gap in enumerate(gaps):
        top = 0.5 + i * 0.1
        bands.append((top, top + 0.1 - gap))

    def half_width(t):
        y = 1.0 - 2.0 * t
        return r * math.sqrt(max(0.0, 1.0 - y * y))

    def point(x, t):
        y = r * (1.0 - 2.0 * t)
        return tuple(c + x * a + y * b for c, a, b in zip(centre, right, up))

    quads, shade = [], []
    for top, bottom in bands:
        wt, wb = half_width(top), half_width(bottom)
        quads.append([point(-wt, top), point(wt, top), point(wb, bottom), point(-wb, bottom)])
        shade.append((top, bottom))
    return quads, shade


def floor_grid(radius=RADIUS, depth=GRID_DEPTH, step=GRID_STEP, pieces=6):
    """The vaporwave ground grid: lines on the plane `depth` below the head, within the dome,
    each cut into pieces so it can fade: [(a, b, fade at a, fade at b)], fade 0 under you, 1
    at the far edge (the horizon)."""
    reach = math.sqrt(max((radius * 0.92) ** 2 - depth * depth, 1.0))
    n = int(reach // step)
    out = []
    for k in range(-n, n + 1):
        c = k * step
        half = math.sqrt(max(reach * reach - c * c, 0.0))
        if half <= 1e-6:
            continue
        for along_x in (False, True):
            for j in range(pieces):
                s0 = -half + 2.0 * half * j / pieces
                s1 = -half + 2.0 * half * (j + 1) / pieces
                if along_x:
                    a, b = (s0, -depth, c), (s1, -depth, c)
                else:
                    a, b = (c, -depth, s0), (c, -depth, s1)
                fa = min(math.hypot(a[0], a[2]) / reach, 1.0)
                fb = min(math.hypot(b[0], b[2]) / reach, 1.0)
                out.append((a, b, fa, fb))
    return out


def strips(radius=MATRIX_RADIUS, bottom=MATRIX_SPAN[0], top=MATRIX_SPAN[1], count=STRIPS, seed=11):
    """The matrix's strips around the head: [(points, uv)], points bottom left, bottom right,
    top right, top left as seen from the head; uv their texture coordinates (whole glyph
    columns per strip, each strip started at its own height so the rows do not line up)."""
    rng = random.Random(seed)
    width = STRIP_COLUMNS / float(MATRIX_COLUMNS)
    out = []
    for i in range(count):
        a0 = 2.0 * math.pi * i / count
        a1 = 2.0 * math.pi * (i + 1) / count
        p0 = (radius * math.sin(a0), 0.0, -radius * math.cos(a0))
        p1 = (radius * math.sin(a1), 0.0, -radius * math.cos(a1))
        points = [(p0[0], bottom, p0[2]), (p1[0], bottom, p1[2]), (p1[0], top, p1[2]), (p0[0], top, p0[2])]
        u0, u1 = i * width, (i + 1) * width
        phase = rng.random()
        v0, v1 = phase + bottom / TILE_M, phase + top / TILE_M
        out.append((points, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]))
    return out


def matrix_hidden(radius=MATRIX_RADIUS, bottom=MATRIX_SPAN[0], top=MATRIX_SPAN[1], margin=MATRIX_HIDDEN_MARGIN):
    """The elevations (low, high: degrees) the strips hide all round, seen from their middle
    (where their corners are farthest: the lowest top edge, the highest bottom edge), less the
    margin."""
    return (math.degrees(math.atan2(bottom, radius)) + margin,
            math.degrees(math.atan2(top, radius)) - margin)


def matrix_dome(radius=RADIUS, around=AROUND, latitudes=LATITUDES, hidden=None):
    """The matrix's dome: dome() without the triangles whose three corners all lie within the
    elevations the strips hide (hidden: (low, high) degrees; matrix_hidden() when None). The
    points stay as they are (the kept triangles' colours unchanged)."""
    low, high = matrix_hidden() if hidden is None else hidden
    points, tris, elevations = dome(radius, around, latitudes=latitudes)
    kept = [t for t in tris if not all(low <= elevations[i] <= high for i in t)]
    return points, kept, elevations


def matrix_glyphs(seed=7, columns=MATRIX_COLUMNS, rows=MATRIX_ROWS):
    """The characters painted on the matrix's texture: per column, rows from the top, each
    (character, brightness 0..1): one or two drops, a bright head (1.0) with a fading trail
    above it; 0 (nothing drawn) between them."""
    rng = random.Random(seed)
    out = []
    for _c in range(columns):
        column = [("", 0.0)] * rows
        for _drop in range(rng.choice((1, 1, 2))):
            head = rng.randrange(rows)
            trail = rng.randint(5, max(6, rows // 2))
            for k in range(trail):
                row = (head - k) % rows
                brightness = 1.0 if k == 0 else max(0.08, 0.85 * (1.0 - k / float(trail)))
                if column[row][1] < brightness:
                    column[row] = (rng.choice(GLYPHS), brightness)
        out.append(column)
    return out


def scroll(t, speed):
    """How far the matrix's texture has slid at time t (seconds), 0..1 of it."""
    return (float(t) * float(speed)) % 1.0


def buildings(seed, count, radius, heights=NEAR_HEIGHTS):
    """A ring of buildings around the horizon: [{"angle" (radians, 0 ahead, turning right),
    "width", "height" (metres above the ground; its top `heights` metres above the head),
    "step": None or (more height, width fraction): a narrower top}]."""
    rng = random.Random(seed)
    spacing = 2.0 * math.pi / count
    out = []
    for i in range(count):
        angle = (i + rng.uniform(-0.3, 0.3)) * spacing
        width = radius * spacing * rng.uniform(0.55, 0.95)
        height = GROUND_DEPTH + rng.uniform(*heights)
        step = (rng.uniform(1.5, 5.0), rng.uniform(0.35, 0.7)) if rng.random() < 0.3 else None
        out.append({"angle": angle % (2.0 * math.pi), "width": width, "height": height, "step": step})
    return out


def building_quads(blds, radius):
    """Each building's face towards the head (and its narrower top): [(points, (width,
    height))], points bottom left, bottom right, top right, top left as seen from the head,
    standing on the ground GROUND_DEPTH below the head."""
    out = []
    for b in blds:
        a = b["angle"]
        centre = (radius * math.sin(a), 0.0, -radius * math.cos(a))
        right = (math.cos(a), 0.0, math.sin(a))

        def quad(width, y0, y1):
            h = width / 2.0
            left = (centre[0] - right[0] * h, centre[2] - right[2] * h)
            rgt = (centre[0] + right[0] * h, centre[2] + right[2] * h)
            return [(left[0], y0, left[1]), (rgt[0], y0, rgt[1]), (rgt[0], y1, rgt[1]), (left[0], y1, left[1])]

        base = -GROUND_DEPTH
        out.append((quad(b["width"], base, base + b["height"]), (b["width"], b["height"])))
        if b["step"]:
            extra, fraction = b["step"]
            width = b["width"] * fraction
            out.append((quad(width, base + b["height"], base + b["height"] + extra), (width, extra)))
    return out


def triangles(kind):
    """How many triangles a skybox draws (its cost)."""
    count = len((matrix_dome() if kind == "matrix" else dome(latitudes=LATITUDES))[1])
    if kind == "vaporwave":
        count += 2 * len(sun_bands()[0])
    elif kind == "matrix":
        count += 2 * STRIPS
    elif kind == "city":
        count += 2 * len(building_quads(buildings(3, *NEAR_RING), NEAR_RING[1]))
        count += 2 * len(building_quads(buildings(4, *FAR_RING, heights=FAR_HEIGHTS), FAR_RING[1]))
    return count


def place(head):
    """Where the skybox's middle goes: the head's position (its turn is left out)."""
    if head is None:
        return None
    return tuple(float(c) for c in head[0])
