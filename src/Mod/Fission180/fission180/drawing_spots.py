# SPDX-License-Identifier: LGPL-2.1-or-later
"""Detail and section views stay on the part of the design they were put on (no Qt).

TechDraw keeps a detail's circle as a distance from the middle of its parent view, and a section's
plane as a place in space. So when a plate got longer, and its view another middle, the circle
slid off the hole it was drawn round; when a hole moved, a section through its centre cut beside
it; and the cut line Fission 180 keeps for the DXF stayed where the old middle had it.

Each such view remembers (PROP, JSON), when it is made and whenever a person changes it:
  "at"      the circle's centre, or the plane's place, as last written here
  "middle"  the parent view's middle in the design then
  "anchor"  the hole or corner it is on (drawing_track follows it), and "off" from it
  "runs"    of a cut line with parallel runs (an offset section): [run, anchor] of the hole each
            run goes through; of an aligned one: [-1, anchor] of what its bend is on
  "body"    without one: the part it is on and the place in that part's own coordinates
A view made before this was kept is noted in memory at its first look, and follows from there.
"""

import json
import math

import FreeCAD as App

from . import drawing
from . import drawing_core as core
from . import log, warn

V = App.Vector
PROP = "Fission180Spot"
NEAR = 1e-3  # mm: a cut line this close to a hole's centre goes through it
_SPOTS = {}  # (document, view) -> the record of a view that has none saved


def _follows(view):
    return view.TypeId in (drawing.DETAIL, drawing.SECTION, drawing.COMPLEX)


def _place(view):
    if view.TypeId == drawing.DETAIL:
        return [view.AnchorPoint.x, view.AnchorPoint.y]
    return list(view.SectionOrigin)


def _centre_of(anchor):
    from . import drawing_annot

    return drawing_annot.centre_point(anchor)


def _anchor(parent, name, point):
    """An anchor on an element of the parent view with its source in the design noted."""
    from . import drawing_annot, drawing_track

    anchor = drawing_annot.make_anchor(parent, name, point)
    return drawing_track.follow_anchor(parent, anchor, drawing_annot.elements(parent)) or anchor


def _detail_anchor(view, parent):
    """What a detail's circle is on: the round edge whose centre is nearest its own, else the
    nearest corner, inside the circle."""
    from . import drawing_annot

    at, reach = _place(view), drawing._value(view.Radius)
    best = None
    for name, info in drawing_annot.elements(parent):
        if info["kind"] in ("circle", "arc"):
            point, rank = info["center"], 0
        elif info["kind"] == "vertex":
            point, rank = info["point"], 1
        else:
            continue
        away = math.hypot(point[0] - at[0], point[1] - at[1])
        if away < reach and (best is None or (rank, away) < best[0]):
            best = ((rank, away), name, point)
    return _anchor(parent, best[1], best[2]) if best else None


def _section_anchor(view, parent):
    """The hole whose centre a straight cut line goes through (the first one along it)."""
    from . import drawing_annot

    points = drawing.section_points(view)
    if view.TypeId != drawing.SECTION or len(points) != 2:
        return None
    (x1, y1), (x2, y2) = points
    length = math.hypot(x2 - x1, y2 - y1)
    if length < 1e-6:
        return None
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    best = None
    for name, info in drawing_annot.elements(parent):
        if info["kind"] != "circle":
            continue
        dx, dy = info["center"][0] - x1, info["center"][1] - y1
        along, off = dx * ux + dy * uy, abs(dx * uy - dy * ux)
        if off < NEAR and 0.0 <= along <= length and (best is None or along < best[0]):
            best = (along, name, info["center"])
    return _anchor(parent, best[1], best[2]) if best else None


def _to_design(parent, local):
    return V(*core.to_model(drawing.axes_of(parent), drawing.centre_of(parent), *local))


def _to_view(parent, point):
    return core.to_view(drawing.axes_of(parent), drawing.centre_of(parent), tuple(point))


def _body_under(parent, point):
    """The one part a view shows, and the point in its own coordinates (None: several parts,
    where a component that moves says nothing of a cut line through the assembly)."""
    bodies = [s for s in drawing._view_sources(parent) if drawing.alive(s)]
    if len(bodies) != 1:
        return None
    local = bodies[0].getGlobalPlacement().inverse().multVec(V(point))
    return [bodies[0].Name] + list(local)


def work_out(view):
    """The record of where a view is now, or None when TechDraw has not drawn its parent."""
    parent = view.BaseView
    if not drawing.alive(parent) or not drawing.has_geometry(parent):
        return None
    at = _place(view)
    detail = view.TypeId == drawing.DETAIL
    found = {"at": at, "middle": list(drawing.centre_of(parent))}
    anchor = _detail_anchor(view, parent) if detail else _section_anchor(view, parent)
    if anchor is not None:
        centre = _centre_of(anchor)
        found["anchor"] = anchor
        found["off"] = [at[0] - centre[0], at[1] - centre[1]] if detail else [0.0, 0.0]
    found["body"] = _body_under(parent, _to_design(parent, at) if detail else V(*at))
    if view.TypeId == drawing.COMPLEX:
        found["runs"] = _bent_anchors(view, parent)
    return found


def _bent_anchors(view, parent):
    """[[run, anchor]]: the holes the runs of a bent cut line go through (the "runs" above)."""
    from . import drawing_annot

    points = drawing.section_points(view)
    rounds = [(n, i["center"]) for n, i in drawing_annot.elements(parent) if i["kind"] == "circle"]
    found = []
    if drawing.section_kind_of(view) == "Aligned":
        bend = points[len(points) // 2]
        for name, centre in rounds:
            if math.hypot(centre[0] - bend[0], centre[1] - bend[1]) < NEAR:
                return [[-1, _anchor(parent, name, centre)]]
        return []
    for run, (p, q) in enumerate(zip(points, points[1:])):
        length = math.hypot(q[0] - p[0], q[1] - p[1])
        ux, uy = (q[0] - p[0]) / length, (q[1] - p[1]) / length
        for name, centre in rounds:
            dx, dy = centre[0] - p[0], centre[1] - p[1]
            if abs(dx * uy - dy * ux) < NEAR and 0.0 <= dx * ux + dy * uy <= length:
                found.append([run, _anchor(parent, name, centre)])
                break
    return found


def moved_runs(points, shifts):
    """The points of a bent line whose runs moved sideways by `shifts` ({run: mm to its left}):
    each corner where its two runs now meet, the free ends with their run."""
    lines = []
    for run, (p, q) in enumerate(zip(points, points[1:])):
        length = math.hypot(q[0] - p[0], q[1] - p[1])
        nx, ny = -(q[1] - p[1]) / length, (q[0] - p[0]) / length
        lines.append((nx, ny, p[0] * nx + p[1] * ny + shifts.get(run, 0.0)))

    def onto(point, line):
        off = line[2] - (point[0] * line[0] + point[1] * line[1])
        return (point[0] + line[0] * off, point[1] + line[1] * off)

    out = [onto(points[0], lines[0])]
    for i in range(1, len(points) - 1):
        (a, b, c), (d, e, f) = lines[i - 1], lines[i]
        det = a * e - b * d
        if abs(det) < 1e-9:
            out.append(onto(points[i], lines[i]))
        else:
            out.append(((c * e - b * f) / det, (a * f - c * d) / det))
    out.append(onto(points[-1], lines[-1]))
    return out


def _follow_bent(view, parent, was):
    """A cut line with bends back on its holes. (points now, runs) or None (not drawn yet)."""
    from . import drawing_annot, drawing_track

    axes, middle = drawing.axes_of(parent), drawing.centre_of(parent)
    old = tuple(was["middle"])
    points = []
    for point in drawing.section_points(view):  # (where they are in the view as it is now)
        points.append(core.to_view(axes, middle, core.to_model(axes, old, *point)))
    body = was.get("body")
    obj = view.Document.getObject(body[0]) if body else None
    if drawing.alive(obj):  # (the one part was moved: the line with it)
        now = _to_view(parent, obj.getGlobalPlacement().multVec(V(*body[1:])))
        before = _to_view(parent, was["at"])
        dx, dy = now[0] - before[0], now[1] - before[1]
        if math.hypot(dx, dy) > 1e-6:
            points = [(x + dx, y + dy) for x, y in points]
    runs, shifts = [], {}
    elems = drawing_annot.elements(parent)
    for run, anchor in was.get("runs") or []:
        if drawing_track.anchor_gone(parent, anchor):
            continue
        new = drawing_track.follow_anchor(parent, anchor, elems)
        if new is None:
            return None
        centre = _centre_of(new)
        runs.append([run, new])
        if run < 0:
            bend = points[len(points) // 2]
            dx, dy = centre[0] - bend[0], centre[1] - bend[1]
            return [(x + dx, y + dy) for x, y in points], runs
        (x1, y1), (x2, y2) = points[run], points[run + 1]
        length = math.hypot(x2 - x1, y2 - y1)
        off = (centre[0] - x1) * -(y2 - y1) / length + (centre[1] - y1) * (x2 - x1) / length
        shifts[run] = off
    return (moved_runs(points, shifts) if shifts else points), runs


def _set_points(view, parent, points):
    """A bent cut line through other points of the parent view (its directions as they were)."""
    import Part

    profile = view.CuttingToolWireObject
    fresh = drawing._plane_sketch(parent, "SectionLine", [], "DrawingProfile")
    profile.Placement = fresh.Placement
    view.Document.removeObject(fresh.Name)
    profile.deleteAllGeometry()
    for a, b in zip(points, points[1:]):
        profile.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    middle = [(points[0][i] + points[1][i]) / 2.0 for i in (0, 1)]
    view.SectionOrigin = _to_design(parent, middle)
    line = drawing.section_line_of(view)
    view.Fission180Line = [json.dumps([list(points[0]), list(points[1]), list(line[2])])]
    view.Fission180Points = json.dumps([list(p) for p in points])
    profile.recompute()


def _bent(view, parent, was):
    """follow() for a cut line with bends."""
    found = _follow_bent(view, parent, was)
    if found is None:
        return False
    points, runs = found
    axes, middle = drawing.axes_of(parent), list(drawing.centre_of(parent))
    old = tuple(was["middle"])
    stay = [core.to_view(axes, middle, core.to_model(axes, old, *p)) for p in
            drawing.section_points(view)]  # fmt: skip
    cut_moved = any(not _same(a, b) for a, b in zip(points, stay))
    if not cut_moved and _same(middle, was["middle"]) and runs == (was.get("runs") or []):
        return False
    if cut_moved:
        _set_points(view, parent, points)
    else:  # (only the view's middle is another: the cut stays, the points are told from there)
        line = drawing.section_line_of(view)
        view.Fission180Line = [json.dumps([list(points[0]), list(points[1]), list(line[2])])]
        view.Fission180Points = json.dumps([list(p) for p in points])
    new = dict(was, at=_place(view), middle=middle, runs=runs)
    new["body"] = _body_under(parent, V(*new["at"]))
    _keep(view, new)
    if cut_moved:
        log("%s follows the part" % view.Label)
        from . import drawing_depth

        drawing_depth.draw_again(view, True)
        if drawing.section_kind_of(view) == "Aligned":
            drawing.wait_for_detail_cuts()
    return True


def _keep(view, found):
    if drawing._get(view, PROP, ""):
        setattr(view, PROP, json.dumps(found, sort_keys=True))
    else:
        _SPOTS[(view.Document.Name, view.Name)] = found


def record(view, save=True):
    """Remember where a detail or section is (made, or changed by a person)."""
    if not _follows(view):
        return
    try:
        found = work_out(view)
        if found is None:
            return
        if save:
            drawing._add(view, "App::PropertyString", PROP, json.dumps(found, sort_keys=True))
        else:
            _SPOTS[(view.Document.Name, view.Name)] = found
    except Exception as exc:
        warn("place of %s: %s" % (view.Label, exc))


def _stored(view):
    text = drawing._get(view, PROP, "")
    if text:
        try:
            return json.loads(text)
        except ValueError:
            pass
    return _SPOTS.get((view.Document.Name, view.Name))


def _now(view, parent, was):
    """(where the view belongs now, its anchor now), or None when that cannot be told yet."""
    from . import drawing_annot, drawing_track

    detail = view.TypeId == drawing.DETAIL
    anchor = was.get("anchor")
    if anchor and not drawing_track.anchor_gone(parent, anchor):
        new = drawing_track.follow_anchor(parent, anchor, drawing_annot.elements(parent))
        if new is None:
            return None  # (the parent is not drawn again yet: the next look)
        centre = _centre_of(new)
        if detail:
            return [centre[0] + was["off"][0], centre[1] + was["off"][1]], new
        normal = V(view.SectionNormal).normalize()
        origin = V(*was["at"])
        return list(origin + normal * (_to_design(parent, centre) - origin).dot(normal)), new
    body = was.get("body")
    obj = view.Document.getObject(body[0]) if body else None
    if drawing.alive(obj):
        point = obj.getGlobalPlacement().multVec(V(*body[1:]))
        return (list(_to_view(parent, point)) if detail else list(point)), anchor
    if detail:  # (several parts: the same place in the design)
        axes = drawing.axes_of(parent)
        point = core.to_model(axes, tuple(was["middle"]), *was["at"])
        return list(_to_view(parent, point)), anchor
    return was["at"], anchor


def _shift_line(view, dx, dy):
    """The cut line as Fission 180 keeps it (parent view coordinates: the DXF, the AI)."""
    line = drawing.section_line_of(view)
    points = [[x + dx, y + dy] for x, y in drawing.section_points(view)]
    if line is not None:
        p1, p2, side = line
        moved = [[p1[0] + dx, p1[1] + dy], [p2[0] + dx, p2[1] + dy], list(side)]
        view.Fission180Line = [json.dumps(moved)]
    if points and "Fission180Points" in view.PropertiesList:
        view.Fission180Points = json.dumps(points)


def _same(a, b, tol=1e-4):
    return len(a) == len(b) and all(abs(p - q) < tol for p, q in zip(a, b))


def follow(view):
    """After the design changed: the view back on its spot of the part. True when it moved."""
    if not _follows(view):
        return False
    parent = view.BaseView
    if not drawing.alive(parent) or not drawing.has_geometry(parent):
        return False
    was = _stored(view)
    at = _place(view)
    if was is None or not _same(was["at"], at):
        # (made before this was kept, or changed by a person or an undo since)
        record(view, save=was is not None and bool(drawing._get(view, PROP, "")))
        return False
    if view.TypeId == drawing.COMPLEX:
        return _bent(view, parent, was)
    found = _now(view, parent, was)
    if found is None:
        return False
    to, anchor = found
    detail = view.TypeId == drawing.DETAIL
    middle = list(drawing.centre_of(parent))
    moved = not _same(to, at)
    if not moved and _same(middle, was["middle"]) and anchor == was.get("anchor"):
        return False
    if moved and detail:
        view.AnchorPoint = V(to[0], to[1], 0)
    elif moved and view.TypeId == drawing.SECTION:
        view.SectionOrigin = V(*to)
    if not detail:
        axes = drawing.axes_of(parent)
        old = core.to_view(axes, tuple(was["middle"]), tuple(at))
        new = core.to_view(axes, tuple(middle), tuple(to if view.TypeId == drawing.SECTION else at))
        if not _same(old, new):
            _shift_line(view, new[0] - old[0], new[1] - old[1])
            moved = True
    new = dict(was, at=_place(view), middle=middle, anchor=anchor)
    new["body"] = _body_under(parent, _to_design(parent, to) if detail else V(*new["at"]))
    _keep(view, new)
    if moved:
        log("%s follows the part" % view.Label)
        from . import drawing_depth

        drawing_depth.draw_again(view, True)
    return moved
