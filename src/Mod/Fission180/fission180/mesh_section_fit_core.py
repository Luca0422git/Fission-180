# SPDX-License-Identifier: LGPL-2.1-or-later
"""The maths of Fit Curves to Mesh Section (sketch_fit_section_tool.py, the AI's
fit_mesh_section): real sketch curves on the jagged line where a plane cuts a mesh.
Numpy only: no FreeCAD, no Qt.

A *section* is {"points": (N, 2) array, "closed": bool, "ids": [the sketch lines, one per
step]}; a closed one does not repeat its first point. A *spot* is a place on it, measured in
mm along the line from its first point.

A *curve* is a dict: {"kind": LINE, "a", "b"}, {"kind": ARC, "a", "m", "b"} (from a over m
to b; "center" and "radius" too), {"kind": CIRCLE, "center", "radius"}, {"kind": ELLIPSE,
"center", "major", "minor", "angle"} (radians), {"kind": SPLINE, "poles", "closed"} (cubic,
even knots, ends on the first and last pole when open).

Lines and arcs of a whole section (`outline`): the section is cut at its corners into the
fewest lines and arcs that stay within the tolerance, by dynamic programming over all pairs
of corners (so one bad corner never spoils the rest), then neighbours are joined at the
point where they meet."""

import math

import numpy as np
from .i18n import tr

LINE, ARC, CIRCLE, ELLIPSE, SPLINE = "line", "arc", "circle", "ellipse", "spline"

MOST_CORNERS = 1100  # more than this: the section is sampled evenly
STEP_ANGLE = math.radians(32.0)  # a 12-sided ring is a circle, an octagon has eight sides
ARC_STEPS = 3  # fewer steps than this are corners cut off, not an arc
ARC_COST = 1.25  # an arc needs a better reason than a line
TANGENT = math.radians(12.0)  # neighbours closer than this in direction run smoothly on
MOST_POLES = 96


class FitError(ValueError):
    pass


# ---------------------------------------------------------------------------- the section
def sections(segments, quantum=1e-4):
    """The section lines in `segments` [(id, a, b)]: steps joined end to end, in order. A
    corner where three or more steps meet ends a section."""
    ends = {}
    nodes = []

    def node(p):
        key = (round(p[0] / quantum), round(p[1] / quantum))
        for dx in (0, -1, 1):
            for dy in (0, -1, 1):
                found = ends.get((key[0] + dx, key[1] + dy))
                if found is not None and math.dist(nodes[found], p) <= quantum:
                    return found
        nodes.append((float(p[0]), float(p[1])))
        ends[key] = len(nodes) - 1
        return len(nodes) - 1

    steps = []
    at = {}
    for ident, a, b in segments:
        i, j = node(a), node(b)
        if i == j:
            continue
        for n in (i, j):
            at.setdefault(n, []).append(len(steps))
        steps.append((ident, i, j))
    used = [False] * len(steps)
    out = []

    def walk(first, start):
        path, ids = [start], []
        step, here = first, start
        while step is not None:
            used[step] = True
            ident, i, j = steps[step]
            here = j if i == here else i
            path.append(here)
            ids.append(ident)
            step = None
            if len(at[here]) == 2 and here != start:
                step = next((s for s in at[here] if not used[s]), None)
        closed = path[0] == path[-1] and len(path) > 3
        points = np.array([nodes[n] for n in (path[:-1] if closed else path)], dtype=float)
        out.append({"points": points, "closed": closed, "ids": ids})

    for n, touching in at.items():
        if len(touching) != 2:
            for s in touching:
                if not used[s]:
                    walk(s, n)
    for s, (_ident, i, _j) in enumerate(steps):
        if not used[s]:
            walk(s, i)
    return out


def path_of(section):
    """(the corners, a closed section's first one repeated at the end; mm along at each)."""
    pts = np.asarray(section["points"], dtype=float)
    if section["closed"]:
        pts = np.vstack([pts, pts[:1]])
    steps = np.hypot(*np.diff(pts, axis=0).T)
    return pts, np.concatenate([[0.0], np.cumsum(steps)])


def length(section):
    return float(path_of(section)[1][-1])


def size(section):
    pts = np.asarray(section["points"])
    return float(np.hypot(*(pts.max(axis=0) - pts.min(axis=0))))


def place(section, spot):
    pts, along = path_of(section)
    if section["closed"]:
        spot = spot % along[-1]
    return (
        float(np.interp(spot, along, pts[:, 0])),
        float(np.interp(spot, along, pts[:, 1])),
    )


def nearest(section, point):
    """(distance, spot) of the place on the section nearest to `point`."""
    pts, along = path_of(section)
    a, d = pts[:-1], np.diff(pts, axis=0)
    p = np.asarray(point, dtype=float)
    ll = np.maximum((d * d).sum(axis=1), 1e-300)
    t = np.clip(((p - a) * d).sum(axis=1) / ll, 0.0, 1.0)
    gap = np.hypot(*(a + d * t[:, None] - p).T)
    k = int(np.argmin(gap))
    return float(gap[k]), float(along[k] + t[k] * math.sqrt(ll[k]))


def corners(section, angle=25.0):
    """The spots where the section turns by more than `angle` degrees (picks catch there),
    with the ends of an open one."""
    pts, along = path_of(section)
    if section["closed"]:
        d_in = pts[:-1] - np.vstack([pts[-2:-1], pts[:-2]])
        d_out = np.diff(pts, axis=0)
        spots = along[:-1]
        extra = []
    else:
        d_in, d_out, spots = pts[1:-1] - pts[:-2], pts[2:] - pts[1:-1], along[1:-1]
        extra = [0.0, float(along[-1])]
    turn = np.abs(
        np.arctan2(
            d_in[:, 0] * d_out[:, 1] - d_in[:, 1] * d_out[:, 0], (d_in * d_out).sum(axis=1)
        )
    )
    return sorted(extra + [float(s) for s in spots[turn > math.radians(angle)]])


def piece(section, first, last, far=False):
    """The part of the section from spot `first` to spot `last` (N, 2): of a closed one the
    shorter way round, or with `far` the longer."""
    pts, along = path_of(section)
    total = along[-1]
    if not section["closed"]:
        flip = last < first
        lo, hi = max(min(first, last), 0.0), min(max(first, last), total)
        inside = pts[(along > lo + 1e-9) & (along < hi - 1e-9)]
        out = np.vstack([[place(section, lo)], inside, [place(section, hi)]])
        return out[::-1] if flip else out
    first = first % total
    gap = (last - first) % total
    last = first + (gap if (gap <= total / 2.0) != bool(far) else gap - total)
    flip = last < first
    lo, hi = min(first, last), max(first, last)
    rounds = np.concatenate([along[:-1] + k * total for k in (-1, 0, 1, 2)])
    places = np.vstack([pts[:-1]] * 4)
    inside = places[(rounds > lo + 1e-9) & (rounds < hi - 1e-9)]
    out = np.vstack([[place(section, lo)], inside, [place(section, hi)]])
    return out[::-1] if flip else out


def noise(section):
    """How far the corners jitter about the shape (one standard deviation, mm): from third
    differences, which are nothing on a straight run and on an evenly stepped arc."""
    pts, _along = path_of(section)
    if len(pts) < 40:
        return 0.0
    third = pts[:-3] - 3.0 * pts[1:-2] + 3.0 * pts[2:-1] - pts[3:]
    run = pts[3:] - pts[:-3]
    across = np.abs(third[:, 0] * run[:, 1] - third[:, 1] * run[:, 0])
    across = across / np.maximum(np.hypot(*run.T), 1e-12)
    return float(np.median(across) / 0.6745 / math.sqrt(20.0))


def usual_tolerance(section):
    """The tolerance offered: a thousandth of the size, more on a noisy scan."""
    whole = size(section)
    raw = min(max(whole * 1e-3, 4.0 * noise(section)), whole * 0.02)
    if raw <= 0:
        return 0.01
    step = 10.0 ** math.floor(math.log10(raw))
    return float("%.6g" % (math.ceil(raw / step - 1e-9) * step))


# ---------------------------------------------------------------------------- one curve
def _array(points):
    pts = np.asarray(points, dtype=float)
    if len(pts) < 2:
        raise FitError(tr("That piece of the section is too short."))
    return pts


def even(points, count, closed=False):
    """`count` places evenly along a line of points (a closed one: the end is not repeated)."""
    pts = np.asarray(points, dtype=float)
    if closed:
        pts = np.vstack([pts, pts[:1]])
    along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
    spots = np.linspace(0.0, along[-1], count + 1 if closed else count)
    if closed:
        spots = spots[:-1]
    return np.column_stack([np.interp(spots, along, pts[:, k]) for k in (0, 1)])


def _weights(pts, closed=False):
    """Every corner stands for half of the two steps at it."""
    ring = np.vstack([pts, pts[:1]]) if closed else pts
    step = np.hypot(*np.diff(ring, axis=0).T)
    w = np.zeros(len(ring))
    w[:-1] += step / 2.0
    w[1:] += step / 2.0
    if closed:
        w[0] += w[-1]
        w = w[:-1]
    return np.maximum(w, 1e-12)


def _line_through(pts, w):
    mid = (pts * w[:, None]).sum(axis=0) / w.sum()
    q = pts - mid
    cxx, cyy, cxy = (
        (w * q[:, 0] ** 2).sum(),
        (w * q[:, 1] ** 2).sum(),
        (w * q[:, 0] * q[:, 1]).sum(),
    )
    angle = 0.5 * math.atan2(2.0 * cxy, cxx - cyy)
    d = np.array([math.cos(angle), math.sin(angle)])
    if d @ (pts[-1] - pts[0]) < 0:
        d = -d
    return mid, d


def fit_line(points):
    """The straight line nearest to the points, from beside the first to beside the last."""
    pts = _array(points)
    mid, d = _line_through(pts, _weights(pts))
    a, b = mid + d * (d @ (pts[0] - mid)), mid + d * (d @ (pts[-1] - mid))
    if math.dist(a, b) < 1e-9:
        raise FitError(tr("That piece of the section is too short for a line."))
    return {"kind": LINE, "a": tuple(a), "b": tuple(b)}


def _circle_through(pts, w):
    """(centre, radius): the circle with the least squared distance to the corners."""
    mid = pts.mean(axis=0)
    q = pts - mid
    root = np.sqrt(w)
    system = np.column_stack([q, np.ones(len(q))]) * root[:, None]
    right = (q * q).sum(axis=1) * root
    found, _res, rank, _sv = np.linalg.lstsq(system, right, rcond=1e-12)
    if rank < 3:
        raise FitError(tr("That piece of the section is straight: no circle fits it."))
    c = found[:2] / 2.0
    r = math.sqrt(max(found[2] + c @ c, 1e-18))
    for _ in range(12):  # (the start is pulled inwards on short noisy arcs)
        d = q - c
        gap = np.maximum(np.hypot(*d.T), 1e-12)
        jac = np.column_stack([-d / gap[:, None], -np.ones(len(q))]) * root[:, None]
        step, *_rest = np.linalg.lstsq(jac, -(gap - r) * root, rcond=None)
        c, r = c + step[:2], r + step[2]
        if np.abs(step).max() < 1e-10 * max(r, 1.0):
            break
    if not (math.isfinite(r) and r > 0):
        raise FitError(tr("No circle fits that piece of the section."))
    return mid + c, float(r)


def fit_circle(points):
    pts = _array(points)
    if len(pts) < 3:
        raise FitError(tr("A circle needs more than a straight piece."))
    c, r = _circle_through(pts, _weights(pts, closed=True))
    return {"kind": CIRCLE, "center": tuple(c), "radius": r}


def arc_over(a, m, b):
    """The arc from a over m to b (its centre worked out), or the line when they are in a
    row."""
    a, m, b = (np.asarray(p, dtype=float) for p in (a, m, b))
    u, v = m - a, b - a
    cross = 2.0 * (u[0] * v[1] - u[1] * v[0])
    if abs(cross) < 1e-12 * max(u @ u, v @ v, 1e-12):
        return {"kind": LINE, "a": tuple(a), "b": tuple(b)}
    uu, vv = u @ u, v @ v
    c = np.array([v[1] * uu - u[1] * vv, u[0] * vv - v[0] * uu]) / cross
    return {
        "kind": ARC,
        "a": tuple(a),
        "m": tuple(m),
        "b": tuple(b),
        "center": tuple(a + c),
        "radius": float(np.hypot(*c)),
    }


def _on_circle(c, r, p):
    d = np.asarray(p, dtype=float) - c
    gap = np.hypot(*d)
    return c + d * (r / gap) if gap > 1e-12 else c + np.array([r, 0.0])


def fit_arc(points):
    """The arc nearest to the points, from beside the first to beside the last."""
    pts = _array(points)
    if len(pts) < 3:
        raise FitError(tr("That piece of the section is straight: pick Line for it."))
    c, r = _circle_through(pts, _weights(pts))
    if r > 1e3 * max(np.ptp(pts, axis=0).max(), 1e-9):
        raise FitError(tr("That piece of the section is straight: pick Line for it."))
    middle = even(pts, 3)[1]
    return arc_over(_on_circle(c, r, pts[0]), _on_circle(c, r, middle), _on_circle(c, r, pts[-1]))


def fit_ellipse(points):
    pts = _array(points)
    if len(pts) < 5:
        raise FitError(tr("An ellipse needs a rounder section."))
    mid = pts.mean(axis=0)
    scale = max(np.abs(pts - mid).max(), 1e-12)
    x, y = ((pts - mid) / scale).T
    w = np.sqrt(_weights(pts, closed=True))
    # a x2 + b xy + c y2 + d x + e y = 1 with the middle inside
    system = np.column_stack([x * x, x * y, y * y, x, y]) * w[:, None]
    a, b, c, d, e = np.linalg.lstsq(system, w, rcond=None)[0]
    det = 4.0 * a * c - b * b
    if det <= 1e-9:
        raise FitError(tr("No ellipse fits that section."))
    cx, cy = (b * e - 2.0 * c * d) / det, (b * d - 2.0 * a * e) / det
    level = 1.0 + a * cx * cx + b * cx * cy + c * cy * cy
    values, vectors = np.linalg.eigh(np.array([[a, b / 2.0], [b / 2.0, c]]))
    if values[0] <= 0 or level <= 0:
        raise FitError(tr("No ellipse fits that section."))
    major, minor = math.sqrt(level / values[0]) * scale, math.sqrt(level / values[1]) * scale
    axis = vectors[:, 0]
    return {
        "kind": ELLIPSE,
        "center": (float(mid[0] + cx * scale), float(mid[1] + cy * scale)),
        "major": major,
        "minor": minor,
        "angle": math.atan2(axis[1], axis[0]) % math.pi,
    }


# ------------------------------------------------------------------------------- splines
def _basis(count, params, closed):
    """The cubic basis (len(params), count) at params 0..1, even knots."""
    params = np.asarray(params, dtype=float)
    spans = count if closed else count - 3
    out = np.zeros((len(params), count))
    rows = np.arange(len(params))
    if closed:
        u = (params % 1.0) * spans
        k = np.minimum(u.astype(int), spans - 1)
        t = u - k
        parts = (
            (1 - t) ** 3 / 6.0,
            (3 * t**3 - 6 * t**2 + 4) / 6.0,
            (-3 * t**3 + 3 * t**2 + 3 * t + 1) / 6.0,
            t**3 / 6.0,
        )
        for i, part in enumerate(parts):
            np.add.at(out, (rows, (k + i) % count), part)
        return out
    knots = np.concatenate([np.zeros(3), np.arange(spans + 1), np.full(3, spans)]).astype(float)
    u = np.clip(params, 0.0, 1.0) * spans
    k = np.minimum(u.astype(int), spans - 1) + 3
    vals = [np.ones(len(u))]
    for p in range(1, 4):
        saved = np.zeros(len(u))
        nxt = []
        for r in range(p):
            right = knots[k + r + 1] - u
            left = u - knots[k + 1 - p + r]
            temp = vals[r] / (right + left)
            nxt.append(saved + right * temp)
            saved = left * temp
        nxt.append(saved)
        vals = nxt
    for i, part in enumerate(vals):
        out[rows, k - 3 + i] = part
    return out


def fit_spline(points, closed, tolerance):
    """The smooth curve with the fewest control points that stays within `tolerance` of the
    line (the best one of MOST_POLES when none does). An open one starts and ends on it."""
    pts = _array(points)
    if closed and len(pts) < 3:
        raise FitError(tr("A closed spline needs a closed section."))
    best = None
    for count in (4, 5, 6, 8, 10, 12, 16, 20, 26, 34, 44, 56, 72, MOST_POLES):
        if closed and count < 6:
            continue
        samples = even(pts, max(200, 6 * count), closed)
        params = np.arange(len(samples)) / float(len(samples) if closed else len(samples) - 1)
        matrix = _basis(count, params, closed)
        # a little stiffness: control points the line says nothing about stay in a row
        bend = np.diff(np.eye(count), 2, axis=0) * 1e-4
        if closed:
            poles = np.linalg.lstsq(
                np.vstack([matrix, bend]),
                np.vstack([samples, np.zeros((len(bend), 2))]),
                rcond=None,
            )[0]
        else:
            ends = np.zeros((count, 2))
            ends[0], ends[-1] = samples[0], samples[-1]
            full = np.vstack([matrix, bend])
            rest = np.vstack([samples, np.zeros((len(bend), 2))]) - full @ ends
            poles = ends.copy()
            poles[1:-1] = np.linalg.lstsq(full[:, 1:-1], rest, rcond=None)[0]
        curve = {"kind": SPLINE, "poles": [tuple(p) for p in poles], "closed": bool(closed)}
        off = deviation([curve], samples, closed)
        if best is None or off < best[0]:
            best = (off, curve)
        if off <= tolerance:
            break
    return best[1]


# ------------------------------------------------------------------------------ measuring
def sample(curve, count=0):
    """The curve as a row of points (a closed one ends where it starts)."""
    kind = curve["kind"]
    if kind == LINE:
        return np.array([curve["a"], curve["b"]], dtype=float)
    if kind == ARC:
        c = np.asarray(curve["center"])
        start, middle, end = (
            math.atan2(*(np.asarray(curve[k]) - c)[::-1]) for k in ("a", "m", "b")
        )
        full = 2.0 * math.pi
        sweep = (end - start) % full
        if (middle - start) % full > sweep:
            sweep -= full
        t = start + np.linspace(0.0, 1.0, count or max(8, int(abs(sweep) / 0.03))) * sweep
        return c + curve["radius"] * np.column_stack([np.cos(t), np.sin(t)])
    if kind == SPLINE:
        poles = np.asarray(curve["poles"])
        t = np.linspace(0.0, 1.0, count or max(200, 12 * len(poles)))
        return _basis(len(poles), t, curve["closed"]) @ poles
    t = np.linspace(0.0, 2.0 * math.pi, count or 241)
    if kind == CIRCLE:
        return np.asarray(curve["center"]) + curve["radius"] * np.column_stack(
            [np.cos(t), np.sin(t)]
        )
    ca, sa = math.cos(curve["angle"]), math.sin(curve["angle"])
    x, y = curve["major"] * np.cos(t), curve["minor"] * np.sin(t)
    return np.asarray(curve["center"]) + np.column_stack([x * ca - y * sa, x * sa + y * ca])


def distances(curves, points):
    """How far each point is from the nearest curve."""
    pts = np.asarray(points, dtype=float)
    best = np.full(len(pts), np.inf)
    for curve in curves:
        line = sample(curve)
        a, d = line[:-1], np.diff(line, axis=0)
        ll = np.maximum((d * d).sum(axis=1), 1e-300)
        for at in range(0, len(pts), 512):
            p = pts[at : at + 512, None, :]
            t = np.clip(((p - a) * d).sum(axis=2) / ll, 0.0, 1.0)
            gap = a + d * t[..., None] - p
            best[at : at + 512] = np.minimum(
                best[at : at + 512], np.sqrt((gap * gap).sum(axis=2).min(axis=1))
            )
    return best


def deviation(curves, points, closed=False, count=300):
    """The largest distance of the section line from the curves, measured all along it."""
    pts = np.asarray(points, dtype=float)
    return float(distances(curves, np.vstack([pts, even(pts, count, closed)])).max())


# -------------------------------------------------------------------- the lines and arcs
def _tables(pts):
    """For every pair i < j of corners: the least squared distance (mm2 x mm) of a line and
    of a circle to the run i..j, and the circle's radius."""
    n = len(pts)
    mid = pts.mean(axis=0)
    unit = max(np.abs(pts - mid).max(), 1e-12)
    x, y = ((pts - mid) / unit).T
    z = x * x + y * y
    step = np.hypot(np.diff(x), np.diff(y))
    parts = np.stack([np.ones(n), x, y, z, x * x, x * y, y * y, x * z, y * z, z * z])
    each = (parts[:, :-1] + parts[:, 1:]) * step / 2.0
    total = np.concatenate([np.zeros((len(parts), 1)), np.cumsum(each, axis=1)], axis=1)
    m = total[:, None, :] - total[:, :, None]  # [part, i, j]
    w = np.maximum(m[0], 1e-15)
    mx, my, mz = m[1] / w, m[2] / w, m[3] / w
    cxx, cxy, cyy = m[4] - w * mx * mx, m[5] - w * mx * my, m[6] - w * my * my
    cxz, cyz, czz = m[7] - w * mx * mz, m[8] - w * my * mz, m[9] - w * mz * mz
    line = 0.5 * (cxx + cyy - np.sqrt((cxx - cyy) ** 2 + 4.0 * cxy * cxy))
    det = cxx * cyy - cxy * cxy
    good = det > 1e-13 * np.maximum(cxx + cyy, 1e-15) ** 2
    safe = np.where(good, det, 1.0)
    p = (cxz * cyy - cyz * cxy) / safe
    q = (cyz * cxx - cxz * cxy) / safe
    a, b = p / 2.0, q / 2.0
    r2 = mz - p * mx - q * my + a * a + b * b
    left = np.maximum(czz - p * cxz - q * cyz, 0.0)
    good &= r2 > 1e-15
    r2 = np.where(good, r2, 1.0)
    circle = np.where(good, left / (4.0 * r2), np.inf)
    longest = np.zeros((n, n))
    for i in range(n - 1):
        longest[i, i + 1 :] = np.maximum.accumulate(step[i:])
    radius = np.sqrt(r2)
    circle[longest > STEP_ANGLE * radius] = np.inf
    circle[radius > 20.0] = np.inf  # (in half sizes of the section: a line then)
    return np.maximum(line, 0.0) * unit**3, circle * unit**3


def _split(pts, tolerance):
    """[(i, j, LINE or ARC)]: the fewest runs of corners that stay within the tolerance."""
    n = len(pts)
    line, circle = _tables(pts)
    whole = np.hypot(*np.diff(pts, axis=0).T).sum()
    price = tolerance * tolerance * whole / 20.0
    ahead = np.arange(n)[None, :] - np.arange(n)[:, None]
    costs = np.stack([1.0 + line / price, ARC_COST + circle / price])
    costs[0][ahead < 1] = np.inf
    costs[1][ahead < ARC_STEPS] = np.inf
    seen = {}
    for _ in range(400):
        best = np.full(n, np.inf)
        best[0] = 0.0
        came = [None] * n
        for j in range(1, n):
            options = best[:j] + costs[:, :j, j]
            k = int(np.argmin(options))
            kind, i = divmod(k, j)
            best[j] = options[kind, i]
            came[j] = (i, kind)
        runs = []
        j = n - 1
        while j > 0:
            i, kind = came[j]
            runs.append((i, j, kind))
            j = i
        runs.reverse()
        bad = False
        for i, j, kind in runs:
            if (i, j, kind) not in seen:
                seen[(i, j, kind)] = _within(pts[i : j + 1], kind, tolerance)
            if not seen[(i, j, kind)]:
                costs[kind][: i + 1, j:] = np.inf  # (nor any longer run over it)
                if kind == 0:
                    costs[0][np.arange(n - 1), np.arange(1, n)] = 1.0
                bad = True
        if not bad:
            break
    return [(i, j, ARC if kind else LINE) for i, j, kind in runs]


def _within(pts, kind, tolerance):
    if len(pts) == 2:
        return kind == 0
    w = _weights(pts)
    if kind == 0:
        mid, d = _line_through(pts, w)
        q = pts - mid
        return bool(np.abs(q[:, 0] * d[1] - q[:, 1] * d[0]).max() <= tolerance)
    try:
        c, r = _circle_through(pts, w)
    except FitError:
        return False
    d = pts - c
    if np.abs(np.hypot(*d.T) - r).max() > tolerance:
        return False
    turn = np.diff(np.unwrap(np.arctan2(d[:, 1], d[:, 0])))
    return abs(turn.sum()) >= 0.6 * np.abs(turn).sum() and abs(turn.sum()) < 2 * math.pi - 0.05


def _meet(one, two, at, tolerance):
    """(where two neighbours meet, whether they run smoothly on). `one` and `two` are
    ("line", mid, direction) or ("arc", centre, radius), `at` the corner between them."""
    at = np.asarray(at, dtype=float)

    def heading(shape):
        if shape[0] == LINE:
            return shape[2]
        d = at - shape[1]
        d = d / max(np.hypot(*d), 1e-12)
        return np.array([-d[1], d[0]])

    def beside(shape, p):
        if shape[0] == LINE:
            return shape[1] + shape[2] * (shape[2] @ (p - shape[1]))
        return _on_circle(shape[1], shape[2], p)

    h1, h2 = heading(one), heading(two)
    between = abs(math.asin(min(1.0, abs(h1[0] * h2[1] - h1[1] * h2[0]))))
    kinds = (one[0], two[0])
    if between <= TANGENT and kinds != (LINE, LINE):
        if kinds == (ARC, ARC):
            c1, r1, c2, r2 = one[1], one[2], two[1], two[2]
            u = (c2 - c1) / max(np.hypot(*(c2 - c1)), 1e-12)
            spots = [(c1 + s1 * u * r1 + c2 + s2 * u * r2) / 2 for s1 in (1, -1) for s2 in (1, -1)]
            p = min(spots, key=lambda s: math.dist(s, at))
        else:
            straight, arc = (one, two) if one[0] == LINE else (two, one)
            p = beside(straight, arc[1])
        if math.dist(p, at) <= max(tolerance * 40.0, 1e-6):
            return p, True
    p = at
    for _ in range(60):  # to and fro between the two: the crossing nearest to the corner
        q = p
        a, b = heading_at(one, p), heading_at(two, p)
        pa, pb = beside(one, p), beside(two, p)
        det = a[0] * b[1] - a[1] * b[0]
        if abs(det) < 0.05:
            p = (pa + pb) / 2.0
        else:
            t = ((pb - pa)[0] * b[1] - (pb - pa)[1] * b[0]) / det
            p = pa + a * t
        if math.dist(p, q) < 1e-10:
            break
    if not np.isfinite(p).all() or math.dist(p, at) > max(tolerance * 12.0, 1e-6):
        p = (beside(one, at) + beside(two, at)) / 2.0
    return p, False


def heading_at(shape, p):
    if shape[0] == LINE:
        return shape[2]
    d = p - shape[1]
    d = d / max(np.hypot(*d), 1e-12)
    return np.array([-d[1], d[0]])


def _shape(pts, kind):
    w = _weights(pts)
    if kind == LINE:
        mid, d = _line_through(pts, w)
        return (LINE, mid, d)
    c, r = _circle_through(pts, w)
    return (ARC, c, r)


def join(runs, closed, tolerance):
    """The curves of neighbouring runs [(points, LINE or ARC)], joined where they meet:
    ([curves], [for each curve: "smooth", "corner" or None, how it meets the next one])."""
    shapes = [_shape(np.asarray(p, dtype=float), kind) for p, kind in runs]
    n = len(runs)
    starts, ends, joints = [None] * n, [None] * n, [None] * n
    for k in range(n if closed and n > 1 else n - 1):
        nxt = (k + 1) % n
        p, smooth = _meet(shapes[k], shapes[nxt], runs[k][0][-1], tolerance)
        ends[k] = starts[nxt] = p
        joints[k] = "smooth" if smooth else "corner"
    curves = []
    for k, (points, kind) in enumerate(runs):
        single = (fit_line if kind == LINE else fit_arc)(points)
        a = starts[k] if starts[k] is not None else single["a"]
        b = ends[k] if ends[k] is not None else single["b"]
        if kind == LINE:
            curves.append({"kind": LINE, "a": tuple(map(float, a)), "b": tuple(map(float, b))})
        else:
            middle = _on_circle(shapes[k][1], shapes[k][2], even(points, 3)[1])
            curves.append(arc_over(a, middle, b))
    return curves, joints


def connect(pieces, tolerance):
    """Curves fitted one by one, joined where two of them end at the same spot. `pieces`:
    [{"points", "kind": LINE, ARC or SPLINE, "first", "last": keys of its end spots}].
    Returns (curves, [(i, "a" or "b", j, "a" or "b", smooth)])."""
    shapes, singles, at = [], [], {}
    for k, one in enumerate(pieces):
        pts = np.asarray(one["points"], dtype=float)
        if one["kind"] == SPLINE:
            shapes.append(None)
            singles.append(fit_spline(pts, False, tolerance))
        else:
            singles.append((fit_line if one["kind"] == LINE else fit_arc)(pts))
            shapes.append(_shape(pts, one["kind"]))
        at.setdefault(one["first"], []).append((k, "a", pts[0]))
        at.setdefault(one["last"], []).append((k, "b", pts[-1]))
    moved, joints = {}, []
    for touching in at.values():
        if len(touching) != 2 or touching[0][0] == touching[1][0]:
            continue
        (i, end_i, spot), (j, end_j, _p) = touching
        if shapes[i] is None or shapes[j] is None:
            p, smooth = spot, False  # (a spline ends on the section: the other one comes to it)
        else:
            p, smooth = _meet(shapes[i], shapes[j], spot, tolerance)
        moved[(i, end_i)] = moved[(j, end_j)] = p
        joints.append((i, end_i, j, end_j, smooth))
    curves = []
    for k, one in enumerate(pieces):
        single = singles[k]
        if one["kind"] == SPLINE:
            curves.append(single)
            continue
        a, b = moved.get((k, "a"), single["a"]), moved.get((k, "b"), single["b"])
        if one["kind"] == LINE:
            curves.append({"kind": LINE, "a": tuple(map(float, a)), "b": tuple(map(float, b))})
        else:
            curves.append(arc_over(a, single["m"], b))
    return curves, joints


def chained(joints):
    """The joints of outline() as connect() gives them."""
    n = len(joints)
    return [(k, "b", (k + 1) % n, "a", how == "smooth") for k, how in enumerate(joints) if how]


def end_heading(curve, end):
    """The direction the curve runs in at its end "a" or "b" (LINE and ARC)."""
    a, b = np.asarray(curve["a"]), np.asarray(curve["b"])
    if curve["kind"] == LINE:
        d = b - a
    else:
        out = (a if end == "a" else b) - np.asarray(curve["center"])
        d = np.array([-out[1], out[0]])
        u, v = np.asarray(curve["m"]) - a, b - a
        if u[0] * v[1] - u[1] * v[0] < 0:
            d = -d
    return d / max(np.hypot(*d), 1e-12)


def outline(section, tolerance):
    """The whole section as lines and arcs (one circle when it is one): (curves, joints as
    in join()). Each piece keeps to the tolerance; joined to its neighbours an arc can leave
    it (a face's soft outline: 0.44 mm for 0.3), then the pieces are made with a tighter one."""
    best = None
    for share in (1.0, 0.7, 0.5, 0.35):
        found = _outline(section, tolerance, tolerance * share)
        off = deviation(found[0], section["points"], section["closed"])
        if best is None or off < best[0]:
            best = (off, found)
        if off <= 1.05 * tolerance:
            return found
    return best[1]


def _outline(section, tolerance, piece_tolerance):
    pts = np.asarray(section["points"], dtype=float)
    closed = section["closed"]
    if tolerance <= 0:
        raise FitError(tr("The tolerance must be more than 0."))
    if closed and len(pts) >= 8:
        try:
            whole = fit_circle(pts)
            c, r = np.asarray(whole["center"]), whole["radius"]
            step = np.hypot(*np.diff(np.vstack([pts, pts[:1]]), axis=0).T).max()
            if (
                np.abs(np.hypot(*(pts - c).T) - r).max() <= tolerance
                and step <= STEP_ANGLE * r
            ):
                return [whole], [None]
        except FitError:
            pass
    if len(pts) > MOST_CORNERS:
        pts = even(pts, MOST_CORNERS, closed)
    if closed:
        ring = np.vstack([pts, pts[:1]])
        runs = _split(ring, piece_tolerance)
        if len(runs) > 1:  # start again at a real corner: the first point was any point
            start = runs[len(runs) // 2][0]
            ring = np.vstack([pts[start:], pts[: start + 1]])
            runs = _split(ring, piece_tolerance)
    else:
        ring = pts
        runs = _split(ring, piece_tolerance)
    return join([(ring[i : j + 1], kind) for i, j, kind in runs], closed, piece_tolerance)
