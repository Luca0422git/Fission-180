# SPDX-License-Identifier: LGPL-2.1-or-later
"""A 3D-printed body in a study: an ESTIMATE of how stiff, strong and heavy it is from its infill, its
walls and the direction of its layers. The rules, without FreeCAD and without Qt.

Every mesh element is a mix of solid print (what lies within the walls' or the top and bottom layers'
thickness of the surface) and infill. The solid print and the infill get their values from published
tests (SOURCES); across the layers a print is softer and much weaker than along them.

The solver side is simulation_print.py. Spec: docs/fission180/dev/briefs/track-e2.md, part 4."""


from . import simulation_core as core
from .i18n import tr, trn

fmt = core.fmt

DEFAULTS = {
    "infill": 20.0,  # %
    "walls": 3,
    "line_width": 0.45,  # mm
    "layers": 5,  # top and bottom
    "layer_height": 0.2,  # mm
    "direction": [0.0, 0.0, 1.0],  # the way the layers were stacked, design coordinates
}
LIMITS_OF = {
    "infill": (0.0, 100.0),
    "walls": (0, 100),
    "line_width": (0.05, 5.0),
    "layers": (0, 1000),
    "layer_height": (0.01, 5.0),
}

# -- the numbers, with where they come from --------------------------------------------------------
# Printed solid (100 % infill) PLA was measured at 2.3 GPa (Prusament PLA data sheet) and 2.65 GPa
# (Materials 2025, 18, 3262); FreeCAD's card says 3.64 GPa: along the layers 0.7 of the card's
# stiffness. Its strength along the layers (51 and 60 MPa) was not below the card's: 1.
ALONG_STIFF = 0.7
# The way a test piece was printed changed its stiffness by up to 25 % (PLA beams, NSF PAR 10087301)
ACROSS_STIFF = 0.8
# Strength across the layers as a share of along them: the lower of the values found, since layers part
# without a warning. PLA 17 of 51 MPa (Prusament data sheet; CNC Kitchen measured half); PETG 18 of 47
# (Prusament; Bambu Lab 0.69); ABS about 14 MPa of about 40 (CNC Kitchen); nylon 0.47 (PA6-CF)
ACROSS_STRONG = {"pla": 0.33, "pet": 0.38, "abs": 0.35, "nylon": 0.47}
ACROSS_STRONG_ELSE = 0.33
# Infill of relative density r: stiffness 0.651 r^1.74 of the solid print (PLA gyroid, Biomimetics 2026,
# 11, 774), strength 0.3 r^1.5 (Gibson and Ashby, open cells), and the solid's own at r = 1
INFILL_STIFF = (0.651, 1.74)
INFILL_STRONG = (0.3, 1.5)
BINS = 10  # how many mixes of solid and infill the elements of a body are sorted into

SOURCES = (
    tr("Prusament PLA and PETG data sheets; Materials 2025, 18, 3262 (PLA at 25 to 100 % infill); "
    "Biomimetics 2026, 11, 774 (PLA gyroid); CNC Kitchen (layer adhesion); Gibson and Ashby, "
    "Cellular Solids")
)
PLASTICS_BELOW = 20000.0  # MPa: stiffer than this is no printed plastic
MARK = ", 3D-printed"


def estimate(body, settings):
    return tr("{body} is 3D-printed ({settings}): its stiffness and strength are an ESTIMATE from published tests of other "
    "prints. The same settings can come out twice as strong or half as strong on another printer: "
    "print a test piece, and keep a safety factor of 4 or more.", body=body, settings=settings)


def without_groups(body):
    return tr("Netgen made the mesh, so Fission 180 could not tell the bodies apart: {body} was taken as an even mix "
    "of walls and infill.", body=body)


def not_a_plastic(body, material):
    return tr("{body} is set as 3D-printed in {material}: the estimate is for plastics.", body=body, material=material)


def options(raw):
    """The whole settings of a printed body, None for one that is not."""
    if not isinstance(raw, dict):
        return None
    out = dict(DEFAULTS, direction=list(DEFAULTS["direction"]))
    for key, (low, high) in LIMITS_OF.items():
        if core._number_ok(raw.get(key)):
            out[key] = type(DEFAULTS[key])(min(max(raw[key], low), high))
    if core._vector_ok(raw.get("direction") or ()):
        out["direction"] = core.unit_vector(raw["direction"])
    return out


def describe(opts):
    """ "20 % infill, 3 walls, layers along Z"."""
    names = {(1, 0, 0): "X", (0, 1, 0): "Y", (0, 0, 1): "Z"}
    d = tuple(abs(round(c, 6)) for c in opts["direction"])
    along = names.get(d) or "[%s]" % ", ".join(fmt(c, 3) for c in opts["direction"])
    return trn(
        "{infill} % infill, {n} wall, layers stacked along {axis}",
        "{infill} % infill, {n} walls, layers stacked along {axis}",
        opts["walls"], infill=fmt(opts["infill"]), axis=along,
    )  # fmt: skip


def skins(opts):
    """(mm of solid behind an upright face, behind a face on top or below)."""
    return opts["walls"] * opts["line_width"], opts["layers"] * opts["layer_height"]


WALL_SIZE = 1.2  # elements this many times a print's thinnest wall see it well (wall_note()'s sizes)
WALL_ELEMENTS = 40000  # and no more than about this many of them


def wall_sizes(rows):
    """{key: element size} that shows the walls of printed bodies; rows: [(key, options, volume)]. The
    sizes grow together when there would be too many elements."""
    wanted, total = {}, 0.0
    for key, opts, volume in rows:
        thin = thinnest(opts)
        if thin:
            wanted[key] = WALL_SIZE * thin
            total += 8.5 * volume / wanted[key] ** 3  # (tetrahedra in a volume, measured)
    grow = max(total / WALL_ELEMENTS, 1.0) ** (1.0 / 3.0)
    return {key: size * grow for key, size in wanted.items()}


def thinnest(opts):
    """mm of the thinnest solid skin of a print, None without one or without infill behind it."""
    found = [s for s in skins(opts) if s > 0]
    return min(found) if found and opts["infill"] < 100.0 else None


def wall_note(label, opts, size):
    """What elements of `size` mm do to a print's bending, None when they are small enough. Measured on a
    160 x 20 x 12 mm bar without walls, 0.6 to 3 mm of top layers, 10 to 50 % infill, against the sandwich
    beam: the most at 1.6 times the skin 16 %, 2.5 times 34 %, 4 times 46 %, 8 times 68 %, 12 times 82 %."""
    thin = thinnest(opts)
    if not thin or size <= 1.5 * thin:
        return None
    steps = ((1.7, 20), (2.5, 35), (3.1, 40), (4.0, 50), (6.0, 65), (8.0, 70))
    off = next((most for times, most in steps if size <= times * thin), 85)
    return tr("{body}: its printed walls and top layers ({walls} mm) are thinner than the mesh's elements ({size} mm), so it "
    "bends more in the study than it should: up to about {percent} %. A smaller element size (Study "
    "Settings, Mesh) comes closer and takes longer.", body=label, walls=fmt(thin, 3), size=fmt(size, 3), percent=off)


def _open(law, r):
    """The infill's share of the solid's value at relative density r: law c r^n, the solid at 1."""
    factor, power = law
    return r**power * (factor + (1.0 - factor) * r**4)


def infill_shares(opts):
    """(density, stiffness, strength) of the infill as shares of the solid print's."""
    r = opts["infill"] / 100.0
    stiff = _open(INFILL_STIFF, r)
    return r, stiff, min(_open(INFILL_STRONG, r), stiff)


def mixed(share, infill):
    """A value of a mix with this share of solid; infill: the infill's share of the solid's."""
    return share + (1.0 - share) * infill


def across_strong(name):
    """The strength across the layers as a share of along them, by the material's name."""
    low = str(name).lower()
    for key, words in (("pla", ("pla",)), ("pet", ("pet",)), ("abs", ("abs", "asa")), ("nylon", ("pa6", "nylon", "polyamide"))):
        if any(word in low for word in words):
            return ACROSS_STRONG[key]
    return ACROSS_STRONG_ELSE


def conducts(value, r):
    """The conductivity of infill of relative density r: the most a mix with air can have in every
    direction (Hashin and Shtrikman), with still air of 0.026 W/(m K)."""
    if r >= 1.0:
        return value
    air = 0.026
    return value + (1.0 - r) / (1.0 / (air - value) + r / (3.0 * value)) if value > air else value


def effective(name, props, opts, share):
    """(name, props) of a whole printed body, for the lists, its mass and the pre-check; share: how
    much of it is solid. props gets "printed": the settings with what the solve needs."""
    r, stiff, strong = infill_shares(opts)
    out = dict(props)
    solid = {k: props.get(k) for k in ("youngs_mpa", "yield_mpa", "ultimate_mpa", "density", "conductivity")}
    for key, factor in (
        ("youngs_mpa", ALONG_STIFF * mixed(share, stiff)),
        ("yield_mpa", mixed(share, strong)),
        ("ultimate_mpa", mixed(share, strong)),
        ("density", mixed(share, r)),
    ):
        if core._number_ok(props.get(key)):
            out[key] = round(props[key] * factor, 6)
    if core._number_ok(props.get("conductivity")):
        inside = conducts(props["conductivity"], r)
        out["conductivity"] = round(mixed(share, inside / props["conductivity"]) * props["conductivity"], 6)
    out["printed"] = dict(opts, share=round(share, 4), across=across_strong(name), solid=solid)
    return "%s%s, %s %%" % (name, MARK, fmt(opts["infill"])), out


def weakest(props):
    """The yield strength of a body for a rough comparison: of a print, across its layers."""
    limit = core.strength(props, "yield")
    printed = props.get("printed")
    return limit * printed["across"] if limit and printed else limit


def plain_name(name):
    """A material's own name without what a print adds to it."""
    return str(name).split(MARK)[0]


def mark_of(name):
    """ ", 3D-printed, 20 %" of a printed material's name, "" of another."""
    text = str(name)
    mark = text[len(plain_name(text)) :].split("#")[0]
    start, end = MARK + ", ", " %"
    if mark.startswith(start) and mark.endswith(end):  # (as effective() names it)
        return tr(", 3D-printed, {infill} %", about="after a material's name", infill=mark[len(start) : -len(end)])
    return mark


def base_name(name):
    """The name of a body's material from that of one of its mixes ("...#3")."""
    return str(name).split("#")[0]


def rough_share(volume, upright, level, opts):
    """About how much of a body is solid, from its volume and the areas (mm2) of its upright faces and of
    those on top and below: exact for a cube, a guess for other shapes (the solve uses the mesh)."""
    if volume <= 0:
        return 1.0
    side, flat = skins(opts)
    x = (upright * side + level * flat) / volume
    return 1.0 if x >= 3.0 else 1.0 - (1.0 - x / 3.0) ** 3


# -- one mix, as the solver takes it ---------------------------------------------------------------
def elastic_cards(props, share):
    """CalculiX's *ELASTIC card of a mix: along the layers 1 and 2, across them 3."""
    printed = props["printed"]
    _r, stiff, _strong = infill_shares(printed)
    along = printed["solid"]["youngs_mpa"] * ALONG_STIFF * mixed(share, stiff)
    across = along * ACROSS_STIFF
    nu = float(props["poisson"])
    # (nu13 such that a pull along the layers narrows the part across them as the solid does)
    flat, up = along / (2.0 * (1.0 + nu)), across / (2.0 * (1.0 + nu))
    first = "%.8g,%.8g,%.8g,%.6g,%.6g,%.6g,%.8g,%.8g" % (along, along, across, nu, nu, nu, flat, up)
    return "*ELASTIC, TYPE=ENGINEERING CONSTANTS\n%s,\n%.8g\n" % (first, up), along


def orientation(number, direction):
    """(name, CalculiX's card) of the axes of a print: 3 along `direction`."""
    d = core.unit_vector(direction)
    aside = [1.0, 0.0, 0.0] if abs(d[0]) < 0.9 else [0.0, 1.0, 0.0]
    a = core.unit_vector(core._cross(aside, d))
    b = core._cross(d, a)
    name = "SFPRINT%d" % number
    return name, "*ORIENTATION,NAME=%s,SYSTEM=RECTANGULAR\n%s\n" % (
        name,
        ",".join("%.12g" % c for c in list(a) + list(b)),
    )


def bins(shares):
    """[(share, [element ids])]: the elements ({id: share}) sorted into at most BINS mixes, each with the
    mean of its own."""
    found = {}
    for element, share in shares.items():
        found.setdefault(min(int(share * BINS), BINS - 1), []).append(element)
    return [
        (sum(shares[e] for e in elements) / len(elements), sorted(elements))
        for _k, elements in sorted(found.items())
    ]


def safety(stress, share, solid_strength, printed):
    """The safety factor (capped) of places of a print. stress: (places, 6) XX, YY, ZZ, XY, XZ, YZ (MPa,
    of the mix); share: the solid share there; the strength of the solid print along its layers. Two
    ways to break: the plastic itself (von Mises), or the layers part (the pull across them and the shear
    along them against the weaker strength across)."""
    import numpy as np

    _r, _stiff, strong = infill_shares(printed)
    limit = solid_strength * mixed(np.asarray(share, float), strong)
    x, y, z, xy, xz, yz = np.asarray(stress, float).T
    vm = np.sqrt(0.5 * ((x - y) ** 2 + (y - z) ** 2 + (z - x) ** 2) + 3.0 * (xy**2 + yz**2 + xz**2))
    d = core.unit_vector(printed["direction"])
    t = np.column_stack(
        [
            x * d[0] + xy * d[1] + xz * d[2],
            xy * d[0] + y * d[1] + yz * d[2],
            xz * d[0] + yz * d[1] + z * d[2],
        ]
    )
    pull = t @ np.array(d)
    shear2 = np.maximum((t * t).sum(axis=1) - pull**2, 0.0)
    apart = np.sqrt(np.maximum(pull, 0.0) ** 2 + 3.0 * shear2)
    with np.errstate(divide="ignore", invalid="ignore"):
        one = np.where(vm > 1e-12, limit / np.maximum(vm, 1e-300), core.SAFETY_CAP)
        two = np.where(apart > 1e-12, limit * printed["across"] / np.maximum(apart, 1e-300), core.SAFETY_CAP)
    return np.minimum(np.minimum(one, two), core.SAFETY_CAP)


# -- how much of each element is solid -------------------------------------------------------------
def _lattice(n):
    """(weights of the corners at the points of a tetrahedron cut n times along each edge, [rows of 4]
    the straight tetrahedra between them)."""
    eight = ((0, 4, 6, 7), (4, 1, 5, 8), (6, 5, 2, 9), (7, 8, 9, 3))
    eight += ((4, 5, 6, 8), (4, 6, 7, 8), (6, 5, 9, 8), (6, 9, 7, 8))
    tets = [((n, 0, 0, 0), (0, n, 0, 0), (0, 0, n, 0), (0, 0, 0, n))]
    size = n
    while size > 1:
        smaller = []
        for t in tets:
            ten = list(t) + [tuple((x + y) // 2 for x, y in zip(t[i], t[j])) for i, j in _MIDS]
            smaller += [tuple(ten[k] for k in row) for row in eight]
        tets, size = smaller, size // 2
    points = sorted({p for t in tets for p in t}, reverse=True)
    at = {p: k for k, p in enumerate(points)}
    return [[c / float(n) for c in p] for p in points], [[at[p] for p in t] for t in tets]


_MIDS = ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))
_FACES = ((0, 1, 2, 3), (0, 1, 3, 2), (1, 2, 3, 0), (0, 2, 3, 1))  # (+ the corner opposite)


def outside_faces(corners):
    """Rows (element, face) of the faces that only one of the tetrahedra has. corners: (n, 4)."""
    import numpy as np

    keys = np.concatenate([np.sort(corners[:, f[:3]], axis=1) for f in _FACES])
    _u, first, count = np.unique(keys, axis=0, return_index=True, return_counts=True)
    alone = first[count == 1]
    return alone % len(corners), alone // len(corners)


def distances(points, triangles, reach, far):
    """The distance of each point to the nearest of the triangles ((m, 3, 3)), each measured in its own
    `reach` (how thick the skin behind it is): below 1 inside the skin. Right up to `far` mm from
    them, beyond it at least that."""
    import numpy as np

    keep = reach > 0
    triangles, reach = triangles[keep], reach[keep]
    if not len(points) or not len(reach):
        return np.full(len(points), 1e9)
    out = np.full(len(points), far / float(reach.max()))
    low, high = triangles.min(axis=1), triangles.max(axis=1)
    base = points.min(axis=0)
    room = float(np.prod(np.maximum(points.max(axis=0) - base, far)))
    size = max(2.0 * float(reach.max()), (room * 100.0 / len(points)) ** (1.0 / 3.0))
    cell = np.floor((points - base) / size).astype(np.int64)
    _u, group = np.unique(cell, axis=0, return_inverse=True)
    group = group.ravel()
    order = np.argsort(group, kind="stable")
    for rows in np.split(order, np.flatnonzero(np.diff(group[order])) + 1):
        p = points[rows]
        near = np.flatnonzero(
            ((low <= p.max(axis=0) + far) & (high >= p.min(axis=0) - far)).all(axis=1)
        )
        for start in range(0, len(near), 400):
            some = near[start : start + 400]
            gap = _to_triangles(p, triangles[some]) / reach[some]
            out[rows] = np.minimum(out[rows], gap.min(axis=1))
    return out


def _to_triangles(p, t):
    """(points, triangles) distances."""
    import numpy as np

    a, ab, ac = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    normal = np.cross(ab, ac)
    size = np.linalg.norm(normal, axis=1)
    normal = normal / np.maximum(size, 1e-300)[:, None]
    ap = p[:, None, :] - a[None]
    up = np.einsum("pti,ti->pt", ap, normal)
    d11, d12, d22 = (ab * ab).sum(1), (ab * ac).sum(1), (ac * ac).sum(1)
    d1, d2 = np.einsum("pti,ti->pt", ap, ab), np.einsum("pti,ti->pt", ap, ac)
    det = np.maximum(d11 * d22 - d12 * d12, 1e-300)
    v, w = (d22 * d1 - d12 * d2) / det, (d11 * d2 - d12 * d1) / det
    inside = (v >= 0) & (w >= 0) & (v + w <= 1)
    best = np.where(inside, np.abs(up), np.inf)
    for q, r in ((t[:, 0], t[:, 1]), (t[:, 1], t[:, 2]), (t[:, 2], t[:, 0])):
        e = r - q
        s = np.einsum("pti,ti->pt", p[:, None, :] - q[None], e) / np.maximum((e * e).sum(1), 1e-300)
        near = q[None] + np.clip(s, 0.0, 1.0)[..., None] * e[None]
        best = np.minimum(best, np.linalg.norm(p[:, None, :] - near, axis=2))
    return best


def part_below(values, limit=1.0):
    """The share of a tetrahedron where a value that changes evenly in it is below `limit`; values: (n, 4)
    at its corners."""
    import numpy as np

    v = np.sort(np.asarray(values, float), axis=1) - limit
    a, b, c, d = v.T
    out = np.where(d <= 0, 1.0, 0.0)
    tiny = 1e-12
    with np.errstate(divide="ignore", invalid="ignore"):
        one = (a < 0) & (b >= 0)
        cut = -a
        out = np.where(
            one,
            cut / np.maximum(b - a, tiny) * cut / np.maximum(c - a, tiny) * cut / np.maximum(d - a, tiny),
            out,
        )
        three = (c < 0) & (d > 0)
        out = np.where(three, 1.0 - d**3 / np.maximum((d - a) * (d - b) * (d - c), tiny), out)
        two = (b < 0) & (c >= 0) & (d > 0)
        # (the piece below is a wedge: two corners' tetrahedra less what they share)
        p, q = -a, -b
        ac, ad = p / np.maximum(c - a, tiny), p / np.maximum(d - a, tiny)
        bc, bd = q / np.maximum(c - b, tiny), q / np.maximum(d - b, tiny)
        out = np.where(two, ac * ad * (1 - bc) + ad * bc * (1 - bd) + bc * bd, out)
    return np.clip(out, 0.0, 1.0)


def solid_shares(xyz, elements, opts):
    """The solid share (0..1) of each element. xyz: (nodes, 3); elements: (n, 4 or 10) rows into it, in
    CalculiX's order; opts: options()."""
    import numpy as np

    corners = elements[:, :4]
    side, flat = skins(opts)
    if opts["infill"] >= 100.0:
        return np.ones(len(elements))
    if side <= 0 and flat <= 0:
        return np.zeros(len(elements))
    rows, faces = outside_faces(corners)
    three = np.array([f[:3] for f in _FACES])[faces]
    triangles = xyz[corners[rows[:, None], three]]
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-300)[:, None]
    level = np.abs(normal @ np.asarray(core.unit_vector(opts["direction"])))
    # (a slanted face: its walls overlap sideways; as thick as their mix)
    reach = side * np.sqrt(np.maximum(1.0 - level**2, 0.0)) + flat * level
    edges = np.linalg.norm(
        np.stack([xyz[corners[:, i]] - xyz[corners[:, j]] for i, j in _MIDS]), axis=2
    ).max(axis=0)
    most = float(reach.max())
    used, at = np.unique(corners, return_inverse=True)
    at = at.reshape(corners.shape)
    found = distances(xyz[used], triangles, reach, float(edges.max()) + most)[at]
    # (an element deep inside has no skin; the ones it can reach are cut into small pieces, the finer
    # the larger they are against the skin)
    out = np.zeros(len(corners))
    touched = np.flatnonzero(found.min(axis=1) - edges / max(float(reach[reach > 0].min()), 1e-9) < 1.0)
    for cuts in (2, 4, 8):
        fits = edges[touched] / most
        rows = touched[(fits > (0 if cuts == 2 else cuts)) & ((fits <= 2 * cuts) | (cuts == 8))]
        weights, tets = (np.array(v) for v in _lattice(cuts))
        for start in range(0, len(rows), 4000):
            some = rows[start : start + 4000]
            places = np.einsum("pk,ekc->epc", weights, xyz[corners[some]])
            far = float(edges[some].max()) / cuts + most
            gaps = distances(places.reshape(-1, 3), triangles, reach, far)
            gaps = gaps.reshape(len(some), -1)
            # (all the small pieces of a tetrahedron are as large)
            out[some] = part_below(gaps[:, tets].reshape(-1, 4)).reshape(len(some), -1).mean(axis=1)
    return out
