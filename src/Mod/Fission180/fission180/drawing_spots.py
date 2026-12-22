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
    return found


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
    if drawing._get(view, PROP, ""):
        setattr(view, PROP, json.dumps(new, sort_keys=True))
    else:
        _SPOTS[(view.Document.Name, view.Name)] = new
    if moved:
        log("%s follows the part" % view.Label)
        from . import drawing_depth

        drawing_depth.draw_again(view, True)
    return moved
