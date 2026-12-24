# SPDX-License-Identifier: LGPL-2.1-or-later
"""Threads seen from the side on a drawing (Fusion: Drawing View > Thread Edges; no Qt).

A thread that is not modeled changes nothing in the solid, so TechDraw draws an M20 end as a
plain round bar. drawing_holenote.thread_circles draws it where it is seen end on; this finds
its lines where the view looks square to its axis (ISO 6410-1, ASME Y14.6 simplified):

  outside thread   two thin lines at its root, a line across where it ends before its face does
  inside thread    in a section that cuts it: two thin lines at its major diameter in the cut
                   material, a line across where it ends; in a view that shows hidden edges:
                   the same dashed; else nothing

Only what can be seen is drawn: a line stops where the part ends (a keyway, a counterbore, an
undercut) or where something stands in front of it. Sections with bent cut lines are worked
out run by run (drawing_bent.py). Everything is in the view's own unscaled coordinates.
"""

import math

import FreeCAD as App

from . import drawing
from . import log, shape_id

V = App.Vector
PROP = "Fission180ThreadEdges"
CELLS = 24  # how finely a line is looked at along the thread
SKIN = 0.02  # mm above and below a face it is looked at
MOST = 300  # threads in one view; more are left out (each line is looked at on the parts)
THIN, THICK = 0.18, 0.35


def shown(view):
    """Fusion's Thread Edges box of a view (on by default; a view made from another one starts
    as that one is)."""
    for _ in range(20):
        own = drawing._get(view, PROP, None)
        if own is not None:
            return bool(own)
        view = drawing.parent_of(view)
        if view is None:
            break
    return True


def set_shown(view, on):
    """Thread Edges on or off; the views projected from it follow."""
    for target in drawing._family(view, drawing.OWN_STYLE):
        drawing._add(target, "App::PropertyBool", PROP, bool(on))
        from . import drawing_holenote

        drawing_holenote.sync_thread_marks(target)


# ------------------------------------------------------------------ what is threaded
def threads_of(view, body):
    """[{"point", "way", "length", "major", "inner", "internal", "ends"}] of a body's threads
    that are not modeled, where the view shows them. inner: the drilled hole's radius, or an
    outside thread's root; ends: the lengths along it where it stops before its face does."""
    from . import drawing_holenote as notes
    from . import hole, thread

    found = []
    for feature in notes._holes_of(body):
        try:
            specs = hole.cosmetic_threads(feature)
            if not specs:
                continue
            open_end = hole.goes_through(feature)
        except Exception:
            continue
        spec = specs[0]
        length = float(spec["length"])
        ends = [] if open_end and length >= hole.through_length(feature) - 1e-6 else [length]
        for point, way in notes._repeated(feature, [(s["start"], s["direction"]) for s in specs]):
            point, way = notes._shown(view, body, point, way)
            found.append(
                {
                    "point": point,
                    "way": V(way).normalize(),
                    "length": length,
                    "major": float(spec["major"]),
                    "inner": float(spec["radius"]),
                    "internal": True,
                    "ends": ends,
                }
            )
    place = body.getGlobalPlacement()
    for step in notes._thread_steps(body):
        try:
            if bool(getattr(step, "Modeled", False)):
                continue
            record = thread.computed(step)
        except Exception:
            continue
        major = float(record.get("major") or 0.0) / 2.0
        root = major - 1.22687 * float(record.get("pitch") or 0.0) / 2.0
        for one in record.get("threads", []):
            z0, z1 = float(one["z0"]), float(one["z1"])
            axis = V(*one["axis"])
            point = place.multVec(V(*one["base"]) + axis * z0)
            way = place.Rotation.multVec(axis)
            point, way = notes._shown(view, body, point, way)
            internal = bool(one.get("internal"))
            ends = [0.0] if z0 > float(one.get("f0", z0)) + 1e-6 else []
            if z1 < float(one.get("f1", z1)) - 1e-6:
                ends.append(z1 - z0)
            inner = float(one["radius"]) if internal else root
            if major <= 0 or inner <= 0:
                continue
            found.append(
                {
                    "point": point,
                    "way": V(way).normalize(),
                    "length": z1 - z0,
                    "major": major,
                    "inner": inner,
                    "internal": internal,
                    "ends": ends,
                }
            )
    return found


def _solids(view):
    """The solids the view shows, where it shows them."""
    from . import bodies

    found = []
    for source in drawing._view_sources(view):
        if drawing._shown_placement(view, source) is False:
            continue
        try:
            shape = bodies.global_shape(source)
        except Exception:
            shape = source.Shape
        try:
            from . import drawing_exploded

            move = drawing_exploded.body_move(view, source)
        except Exception:
            move = None
        if move is not None:
            shape = shape.copy()
            shape.transformShape(move.toMatrix())
        found += [(solid, solid.BoundBox) for solid in shape.Solids]
    return found


# ------------------------------------------------------------------ how it is looked at
class _Look:
    """One way the view looks at the parts: towards the viewer, the cut's place along that
    way (None: not cut), where a model point lies in the view, and which points it shows."""

    def __init__(self, toward, plane, spot, along=None, low=None, high=None, deep=None):
        self.toward, self.plane, self.spot = toward, plane, spot
        self.along, self.low, self.high, self.deep = along, low, high, deep

    def holds(self, point):
        if self.along is None:
            return True
        at = point.dot(self.along)
        return (self.low is None or at >= self.low) and (self.high is None or at <= self.high)


def _looks(view):
    axes = drawing.axes_of(view)
    toward = _unit(V(*axes[2]))
    if view.TypeId == drawing.COMPLEX:
        from . import drawing_bent, drawing_depth

        whole = drawing_depth._whole(drawing_depth._sources(view))
        pieces = drawing_bent._pieces_of(view, whole) if whole is not None else []
        if not pieces:
            return []
        drawing_bent._lay_out(view, pieces, drawing_depth.section_lines(view))
        return [
            _Look(p.b * -1.0, None if p.uncut else -p.n0, p.point, p.t, p.lo, p.hi, _depth(view))
            for p in pieces
        ]
    middle = drawing.centre_of(view)

    def spot(p):
        u, v = drawing.core.to_view(axes, middle, (p.x, p.y, p.z))
        return V(u, v, 0)

    if view.TypeId == drawing.SECTION:
        return [_Look(toward, V(view.SectionOrigin).dot(toward), spot, deep=_depth(view))]
    return [_Look(toward, None, spot)]


def _depth(view):
    mode, value = drawing.section_depth(view)
    return {"Slice": 0.0, "Distance": value}.get(mode)


def _unit(vector):
    vector = V(vector)
    vector.normalize()
    return vector


# ------------------------------------------------------------------ the lines
def _inside(solids, point):
    return any(box.isInside(point) and solid.isInside(point, 1e-7, False) for solid, box in solids)


def _free(solids, point, look):
    """Nothing stands between a point and the viewer (or the cut)."""
    import Part

    reach = 1e5 if look.plane is None else look.plane - point.dot(look.toward)
    if reach <= 1e-6:
        return look.plane is None
    far = max([1.0] + [box.DiagonalLength + (box.Center - point).Length for _s, box in solids])
    ray = Part.makeLine(point, point + look.toward * min(reach, far))
    for solid, box in solids:
        if ray.BoundBox.intersect(box) and ray.distToShape(solid)[0] < 1e-7:
            return False
    return True


def _runs(length, seen):
    """[(from, to)] along 0..length where seen(k) holds, its ends found to 0.01 mm or so."""
    step = length / CELLS
    marks = [seen((i + 0.5) * step) for i in range(CELLS)]

    def border(a, b, first):
        for _ in range(10):
            m = (a + b) / 2.0
            if seen(m) == first:
                a = m
            else:
                b = m
        return (a + b) / 2.0

    runs, start = [], 0.0 if marks[0] else None
    for i in range(1, CELLS):
        if marks[i] == marks[i - 1]:
            continue
        edge = border((i - 0.5) * step, (i + 0.5) * step, marks[i - 1])
        if marks[i]:
            start = edge
        else:
            runs.append((start, edge))
            start = None
    if start is not None:
        runs.append((start, length))
    return runs


def _lines_of(one, look, solids, hidden):
    """[(u1, v1, u2, v2, style, weight)] of one thread in one look."""
    way, major, inner, length = one["way"], one["major"], one["inner"], one["length"]
    if length < 1e-3 or abs(way.dot(look.toward)) > 1e-6:
        return []
    side = way.cross(look.toward)
    height = one["point"].dot(look.toward)
    base = one["point"]
    style = 1
    level = 0.0  # how far above the axis (towards the viewer) the line lies
    cut = look.plane is not None and abs(height - look.plane) < major - 1e-6
    if one["internal"]:
        if cut:
            level = look.plane - height
            if abs(level) >= inner - 1e-6:
                return []  # (the cut only grazes the thread)
            reach = math.sqrt(major**2 - level**2)
            probe = (reach + math.sqrt(inner**2 - level**2)) / 2.0

            def seen(k, sign):
                at = base + way * k + side * (sign * probe) + look.toward * (level - SKIN)
                return look.holds(at) and _inside(solids, at)

        elif hidden and look.plane is None:
            style, reach = drawing.LINE_DASHED, major

            def seen(k, sign):
                at = base + way * k + side * (sign * (major + inner) / 2.0)
                return look.holds(at) and _inside(solids, at)

        else:
            return []
    else:
        top = math.sqrt(max(major**2 - inner**2, 0.0))
        if look.plane is not None and height + top > look.plane - SKIN:
            level = look.plane - height
            if abs(level) >= inner - 1e-6:
                return []
            reach = math.sqrt(inner**2 - level**2)

            def seen(k, sign):
                at = base + way * k + side * (sign * reach) + look.toward * (level - SKIN)
                return look.holds(at) and _inside(solids, at)

        else:
            if look.deep is not None and look.plane - height - major > look.deep:
                return []
            reach, level = inner, top

            def seen(k, sign):
                at = base + way * k + side * (sign * reach) + look.toward * level
                return (
                    look.holds(at)
                    and _inside(solids, at - look.toward * SKIN)
                    and _free(solids, at + look.toward * SKIN, look)
                )

    lines, ended = [], set()
    for sign in (1.0, -1.0):
        for k0, k1 in _runs(length, lambda k, s=sign: seen(k, s)):
            if k1 - k0 < 1e-2:
                continue
            a = look.spot(base + way * k0 + side * (sign * reach))
            b = look.spot(base + way * k1 + side * (sign * reach))
            lines.append((a.x, a.y, b.x, b.y, style, THIN))
            for end in one["ends"]:
                if min(abs(end - k0), abs(end - k1)) < 0.05:
                    ended.add(end)
    across = math.sqrt(max(major**2 - level**2, 0.0)) if cut else major
    for end in sorted(ended):
        a = look.spot(base + way * end + side * across)
        b = look.spot(base + way * end - side * across)
        lines.append((a.x, a.y, b.x, b.y, style, THIN if style != 1 else THICK))
    return lines


_KNOWN = {}  # (document, view) -> (what the lines were worked out from, the lines)


def _made_from(view, threads):
    shapes = []
    for source in drawing._view_sources(view):
        place = drawing._shown_placement(view, source)
        shapes.append((shape_id.of(source.Shape), str(place), str(source.getGlobalPlacement())))
    look = [tuple(view.Direction), tuple(view.XDirection), bool(view.HardHidden)]
    if drawing.is_section(view):
        look += [
            tuple(view.SectionOrigin),
            tuple(view.SectionNormal),
            drawing.section_depth(view),
            str(drawing._get(view, "Fission180Points", "")),
        ]
    said = [
        [tuple(round(c, 6) for c in t["point"]), tuple(round(c, 9) for c in t["way"])]
        + [round(t[k], 6) for k in ("length", "major", "inner")]
        + [t["internal"], t["ends"]]
        for t in threads
    ]
    return shapes, repr((look, said))


def side_lines(view):
    """[(u1, v1, u2, v2, style, weight)] of the threads a view sees from the side."""
    from . import drawing_holenote as notes

    kinds = (drawing.PART_VIEW, drawing.ITEM, drawing.SECTION, drawing.COMPLEX)
    if view is None or view.TypeId not in kinds or drawing.is_isometric(view):
        return []
    threads = []
    for body in notes._bodies(view):
        if drawing._shown_placement(view, body) is not False:
            threads += threads_of(view, body)
    if not threads:
        return []
    if len(threads) > MOST:
        log("thread edges of %s: %d threads, left out" % (view.Label, len(threads)))
        return []
    key = (view.Document.Name, view.Name)
    made_from = _made_from(view, threads)
    known = _KNOWN.get(key)
    if known is not None and known[0] == made_from:
        return known[1]
    if view.TypeId == drawing.COMPLEX and not drawing.has_geometry(view):
        return []  # (an aligned section's place is read from its lines: the next look)
    solids = _solids(view)
    lines = []
    for look in _looks(view):
        for one in threads:
            lines += _lines_of(one, look, solids, bool(view.HardHidden))
    if len(_KNOWN) >= 100 and key not in _KNOWN:  # (each keeps its parts' shapes)
        _KNOWN.pop(next(iter(_KNOWN)))
    _KNOWN[key] = (made_from, lines)
    return lines
