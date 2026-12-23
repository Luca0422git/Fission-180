# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a stress result is worth, said with it (solve_study, study_results): whether the highest
stress sits on the edge of a support or in a sharp inside corner, where the calculated value
climbs with every finer mesh and says little about the part; what the stress is away from
there; and what the supports carry, which shows a load typed in the wrong unit."""

import math


def _solid_share(shape, point, tangent, radius):
    """How much of a small circle round `point`, square to the edge's `tangent`, is material
    (0.25 at a box's outer edge, 0.5 on a smooth side, 0.75 in a square inside corner)."""
    import FreeCAD as App

    across = tangent.cross(App.Vector(0, 0, 1))
    if across.Length < 1e-6:
        across = tangent.cross(App.Vector(1, 0, 0))
    across.normalize()
    up = tangent.cross(across)
    up.normalize()
    count = 24
    inside = 0
    for k in range(count):
        a = 2.0 * math.pi * (k + 0.5) / count
        probe = point + across * (radius * math.cos(a)) + up * (radius * math.sin(a))
        if shape.isInside(probe, 1e-7, False):
            inside += 1
    return inside / float(count)


def sharp_corner(shape, at, reach):
    """Whether a sharp inside corner's edge passes within `reach` of the place `at`."""
    import FreeCAD as App
    import Part

    spot = Part.Vertex(*at)
    for edge in shape.Edges:
        box = edge.BoundBox
        box.enlarge(reach)
        if not box.isInside(App.Vector(*at)):
            continue
        try:
            gap, pairs, _info = edge.distToShape(spot)
            if gap > reach:
                continue
            on = pairs[0][0]
            tangent = edge.tangentAt(edge.Curve.parameter(on))
            if _solid_share(shape, on, tangent, 0.02) > 0.55:
                return True
        except Exception:
            continue
    return False


def _edge_length(data, node):
    """The mean length of the element edges at a mesh node (mm)."""
    import numpy as np

    rows = np.flatnonzero((data.tets == node).any(axis=1))
    if not len(rows):
        return 0.0
    corners = data.points[data.tets[rows][:, :4]]
    lengths = [
        np.linalg.norm(corners[:, a] - corners[:, b], axis=1)
        for a in range(4)
        for b in range(a + 1, 4)
    ]
    return float(np.mean(lengths))


def about(data, supports, bodies, target=2.0):
    """{"peak_at_support": label or None, "peak_in_sharp_corner": bool, "away_mm", "away_from_it":
    {"safety", "von_mises", "at"}} of a solved study. `supports`: [(label, node indices)]; `bodies`:
    the solid shapes. {} when the results have no stress."""
    import numpy as np

    stress = np.asarray(data.values("von_mises"), dtype=float)
    if not len(stress) or not np.isfinite(stress).any():
        return {}
    try:
        safety = np.asarray(data.values("safety"), dtype=float)
    except Exception:
        safety = None
    peak = int(np.nanargmin(safety)) if safety is not None else int(np.nanargmax(stress))
    size = _edge_length(data, peak)
    out = {"peak_at_support": None, "peak_in_sharp_corner": False}
    held = [(label, nodes) for label, nodes in supports if len(nodes)]
    for label, nodes in held:
        gap = float(np.linalg.norm(data.points[nodes] - data.points[peak], axis=1).min())
        if gap <= 0.75 * size + 1e-6:
            out["peak_at_support"] = label
            break
    if out["peak_at_support"] is None:
        reach = max(0.75 * size, 1e-3)
        out["peak_in_sharp_corner"] = any(
            sharp_corner(shape, [float(c) for c in data.points[peak]], reach) for shape in bodies
        )
    if out["peak_at_support"] is None and not out["peak_in_sharp_corner"]:
        return out
    # away from it: two elements from every support, or from the corner's peak
    away = 2.0 * size
    centres = (
        np.concatenate([data.points[nodes] for _label, nodes in held])
        if out["peak_at_support"] is not None
        else data.points[[peak]]
    )
    far = np.ones(len(stress), dtype=bool)
    for start in range(0, len(centres), 256):  # (in pieces: many nodes on a large support)
        part = centres[start : start + 256]
        gaps = np.linalg.norm(data.points[:, None, :] - part[None, :, :], axis=2)
        far &= gaps.min(axis=1) > away
    far &= np.isfinite(stress)  # (inside a lattice there is none: simulation_lattice)
    if safety is not None:
        far &= np.isfinite(safety)
    if far.any():
        order = np.where(far, stress, -np.inf)
        node = int(np.argmax(order))
        if safety is not None:
            node = int(np.argmin(np.where(far, safety, np.inf)))
        out["away_mm"] = round(away, 2)
        out["away_from_it"] = {
            "safety": float(safety[node]) if safety is not None else None,
            "von_mises": float(order.max()),
            "at": [round(float(c), 3) for c in data.points[node]],
        }
    return out


def words(facts, fmt, target=2.0):
    """The sentence of about() ("" with nothing to say)."""
    if not facts:
        return ""
    if facts.get("peak_at_support"):
        text = (
            "That place is on the edge of the support %r: a perfectly stiff support makes the "
            "calculated stress there climb with every finer mesh: do not judge the part by it alone."
            % facts["peak_at_support"]
        )
        where = "the supports"
    elif facts.get("peak_in_sharp_corner"):
        text = (
            "That place is a sharp inside corner: the calculated stress there climbs with every "
            "finer mesh. Model its real fillet and solve again."
        )
        where = "it"
    else:
        return ""
    far = facts.get("away_from_it")
    if far:
        text += " More than %s mm from %s the largest von Mises stress is %s MPa" % (
            fmt(facts["away_mm"]),
            where,
            fmt(far["von_mises"], 4),
        )
        if far["safety"] is not None:
            text += ", the lowest safety factor %s at (%s): %s %s" % (
                fmt(far["safety"], 3),
                ", ".join(fmt(c, 4) for c in far["at"]),
                "meets" if far["safety"] >= target else "below",
                fmt(target, 3),
            )
        text += "."
    return text


def carried(reactions):
    """The whole force the supports carry: (total N, [x, y, z], the largest one's N, its label);
    None without reactions."""
    rows = {k: [float(r.get(a) or 0.0) for a in "xyz"] for k, r in (reactions or {}).items() if r}
    if not rows:
        return None
    sizes = {k: math.sqrt(sum(c * c for c in v)) for k, v in rows.items()}
    label = max(sizes, key=sizes.get)
    total = [sum(v[i] for v in rows.values()) for i in range(3)]
    return math.sqrt(sum(c * c for c in total)), total, sizes[label], label
