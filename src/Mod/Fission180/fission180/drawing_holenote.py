# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hole and Thread Notes (Fusion: TEXT > Hole and Thread Note): what a circle of a drawing
view is a hole or a thread of, and the note it gets. No Qt. The note's wording and drawing
are drawing_holenote_core.py; on the sheet it is a drawing_annot annotation of kind
"holenote" whose lines are worked out again whenever the drawing follows the design, so the
note follows the hole (another size, depth, thread or count).

A circle is matched, along the view's line of sight through its centre, with:

  1. a Hole step (FreeCAD's PartDesign::Hole under Fission 180's Hole: hole.py): its drill,
     counterbore or countersink circle, or its thread's: the note says what the Hole dialog
     made (size, depth or THRU, counterbore / countersink, the tapped thread, "4X" for the
     holes of one step);
  2. a Thread step (thread.py) on a hole or a shaft: the thread's designation and class;
  3. any other round hole (an extruded cut): its diameter and depth (THRU when it goes
     through the part).

Fusion puts notes on holes made by its Hole and Thread commands; a round cut gets its size
too here (a guess: how Fusion treats one was not found).
"""

import json
import math

import FreeCAD as App

from . import drawing, log
from . import drawing_core as core
from . import drawing_holenote_core as hc

V = App.Vector
TOL = 1e-3  # mm: a circle this near a hole's (radius, axis) is that hole


def _bodies(view):
    return [s for s in drawing._view_sources(view) if s.TypeId == "PartDesign::Body"]


def _sight(view, local, middle=None):
    """(point, direction) in design coordinates of the line of sight through a view point."""
    axes = drawing.axes_of(view)
    if middle is None:
        middle = drawing.centre_of(view)
    p = core.to_model(axes, middle, local[0], local[1])
    return V(*p), V(*axes[2])


def _shown(view, body, point, direction):
    """A design point and direction as the view shows them (an exploded view moves its
    parts where its storyboard puts them)."""
    try:
        from . import drawing_exploded

        move = drawing_exploded.body_move(view, body)
    except Exception:
        move = None
    if move is None:
        return point, direction
    return move.multVec(point), move.Rotation.multVec(direction)


def _on_sight(point, direction, sight_point, sight_dir):
    """True when a hole's axis (point, direction) is the line of sight."""
    if abs(abs(direction.normalize().dot(sight_dir)) - 1.0) > 1e-6:
        return False
    return (point - sight_point).cross(sight_dir).Length <= TOL


# -- 1 Hole steps ---------------------------------------------------------------------------------
def _mirror_matrix(point, normal):
    n = V(normal).normalize()
    k = 2.0 * n.dot(point)
    return App.Matrix(
        1 - 2 * n.x * n.x, -2 * n.x * n.y, -2 * n.x * n.z, k * n.x,
        -2 * n.y * n.x, 1 - 2 * n.y * n.y, -2 * n.y * n.z, k * n.y,
        -2 * n.z * n.x, -2 * n.z * n.y, 1 - 2 * n.z * n.z, k * n.z,
        0, 0, 0, 1,
    )  # fmt: skip


def _moves_of(feature):
    """Where a step of a body stands once its patterns and mirrors repeated it: matrices in
    the body's coordinates, its own place (the identity) first. A pattern of a pattern and a
    mirror of the whole body repeat the copies too."""
    from . import pattern, pattern_copies

    body = pattern.owner_body(feature)
    every = [App.Matrix()]
    if body is None:
        return every
    made = {feature.Name: list(every)}
    history = pattern.body_history(body)
    if feature in history:
        rolled = history.index(body.Tip) + 1 if body.Tip in history else len(history)
        history = history[history.index(feature) + 1 : rolled]
    for step in history:
        if not pattern.is_pattern(step) or pattern._suppressed(step):
            continue
        try:
            kind, options = pattern.read(step)
            if options["pattern_type"] == "bodies":
                bases = list(every)
            elif options["pattern_type"] == "faces":
                continue
            else:
                bases = [m for o in step.Originals for m in made.get(o.Name, [])]
            if not bases:
                continue
            if kind == "mirror":
                moves = [_mirror_matrix(m[1], m[2]) for m in pattern.placements(kind, options)]
            else:
                copies = pattern_copies._of(step).moves
                moves = [m.toMatrix() for name, m in copies.items() if name != (0, 0)]
        except Exception as exc:
            log("hole note: copies of %s: %s" % (step.Label, exc))
            continue
        made[step.Name] = [move.multiply(base) for move in moves for base in bases]
        every += made[step.Name]
    return every


def _repeated(feature, spots):
    """[(point, direction)] (global) of `spots` [(point, direction)] and of every copy the
    body's patterns and mirrors made of them, the step's own first. (A patterned counterbored
    hole's note said a plain through hole, once: parity round 2026-12-22.)"""
    from . import pattern

    body = pattern.owner_body(feature)
    if body is None or not spots:
        return list(spots)
    place = body.getGlobalPlacement()
    back = place.inverse()
    found = []
    for move in _moves_of(feature):
        zero = move.multVec(V())
        for point, direction in spots:
            p = move.multVec(back.multVec(V(point)))
            d = move.multVec(back.Rotation.multVec(V(direction))) - zero
            p = place.multVec(p)
            if any((p - q).Length < TOL for q, _d in found):
                continue  # (a copy that fell on another one is one hole)
            found.append((p, place.Rotation.multVec(d)))
    return found


def _spots(feature):
    from . import hole

    return _repeated(feature, hole.centres(feature))


def _hole_info(feature, spots=None):
    from . import hole

    spots = _spots(feature) if spots is None else spots
    o = hole.read(feature)
    info = {
        "count": max(1, len(spots)),
        "diameter": float(o["diameter"]),
        "through": o["extent"] == "all",
        "depth": None if o["extent"] == "all" else float(feature.Depth.Value),
        "hole_type": o["hole_type"],
        "thread": None,
    }
    if o["hole_type"] == "counterbore":
        info["cbore_diameter"] = float(o["cbore_diameter"])
        info["cbore_depth"] = float(o["cbore_depth"])
    elif o["hole_type"] == "countersink":
        info["csink_diameter"] = float(o["csink_diameter"])
        info["csink_angle"] = float(o["csink_angle"])
    if o["tap_type"] == "tapped":
        info["thread"] = {
            "designation": o["designation"],
            "class": o.get("thread_class") or "",
            "depth": None if o["full_tap"] else float(o["tap_depth"]),
            "left": o["direction"] == "left",
            "internal": True,
        }
    elif o["tap_type"] == "taper":
        info["thread"] = {
            "designation": "%s %s" % (str(o.get("taper_size", "")), o["taper_kind"].upper()),
            "class": "",
            "depth": None,
            "left": False,
            "internal": True,
        }
    return info


def _hole_radii(feature, info):
    radii = [info["diameter"] / 2.0]
    for key in ("cbore_diameter", "csink_diameter"):
        if info.get(key):
            radii.append(info[key] / 2.0)
    try:
        from . import hole

        for spec in hole.cosmetic_threads(feature):
            radii.append(float(spec["major"]))
            break
        if info.get("thread") and feature.ThreadType:
            from . import thread_tables as tables

            d = tables.from_freecad(feature.ThreadType, feature.ThreadSize)
            if d is not None:
                radii.append(d.diameter / 2.0)
    except Exception:
        pass
    return radii


def _holes_of(body):
    from . import hole

    return [o for o in body.Group if hole.is_hole(o)]


# -- 2 Thread steps -------------------------------------------------------------------------------
def _thread_steps(body):
    from . import thread

    return [o for o in body.Group if thread.is_thread(o)]


def _thread_info(step, one, record):
    from . import thread

    options = thread.read(step)
    internal = bool(one.get("internal"))
    full = bool(options.get("full_length", True))
    info = {
        "count": 1,
        "diameter": 0.0,
        "through": False,
        "depth": None,
        "hole_type": "simple",
        "thread": {
            "designation": record.get("designation") or options.get("designation", ""),
            "class": options.get("thread_class") or "",
            "depth": None if full else float(options.get("length", 0.0)),
            "left": bool(record.get("left", options.get("direction") == "left")),
            "internal": internal,
        },
    }
    return info


# -- 3 any round hole -----------------------------------------------------------------------------
class _Rounds:
    """The round and conical faces of a body, looked up once for many circles of a view (a plate
    with 200 holes took a minute: every circle went through every face)."""

    def __init__(self, body):
        from . import drawing_track

        self.shape = drawing_track._own_shape(body)
        self.place = body.getGlobalPlacement()
        self.found = []
        for face in self.shape.Faces:
            surface = face.Surface
            if getattr(surface, "TypeId", "") in ("Part::GeomCylinder", "Part::GeomCone"):
                self.found.append((face, V(surface.Center), V(surface.Axis)))

    def on(self, point, direction):
        """What stands for the body's shape where only one line of sight is asked for."""
        return _Along(self.shape, [f for f, c, a in self.found if _on_sight(c, a, point, direction)])


class _Along:
    def __init__(self, shape, faces):
        self.Faces = faces
        self.known = []  # [(face, _round_info)]
        self.isInside = shape.isInside


def _round_hole(body, move, sight_point, sight_dir, radius, known=None):
    """(info, centre, axis) of an inner cylinder of `body` on the line of sight with
    `radius` (centre and axis in the body's own coordinates), or None. `move`: where an
    exploded view shows the body (the line is taken back to where the design has it)."""
    if move is not None:
        inverse = move.inverse()
        sight_point = inverse.multVec(sight_point)
        sight_dir = inverse.Rotation.multVec(sight_dir)
    # (body.Shape has the body's own placement in it, and so has getGlobalPlacement: a hole of a
    # body that was moved itself was looked for where nothing is)
    known = {} if known is None else known
    if body.Name not in known:
        known[body.Name] = _Rounds(body)
    place = known[body.Name].place
    local_point = place.inverse().multVec(sight_point)
    local_dir = place.inverse().Rotation.multVec(sight_dir)
    shape = known[body.Name].on(local_point, local_dir)
    for face in shape.Faces:
        surface = face.Surface
        if getattr(surface, "TypeId", "") != "Part::GeomCylinder":
            continue
        if radius is not None and abs(surface.Radius - radius) > TOL:
            continue
        if not _on_sight(surface.Center, surface.Axis, local_point, local_dir):
            continue
        info = _round_info(shape, face)
        if info is not None:
            return _with_steps(shape, face, info), surface.Center, surface.Axis
    return None


def _inner_spans(shape, centre, axis):
    """[(radius, low, high)] along an axis of the round inner faces round it."""
    spans = {}
    for face in shape.Faces:
        surface = face.Surface
        if getattr(surface, "TypeId", "") != "Part::GeomCylinder":
            continue
        if not _on_sight(V(surface.Center), V(surface.Axis), centre, axis):
            continue
        ends = []
        for edge in face.Edges:
            box = [edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)]
            ends += [(p - centre).dot(axis) for p in box]
        if not ends or _round_info(shape, face) is None:
            continue
        key = round(surface.Radius, 6)
        low, high = spans.get(key, (min(ends), max(ends)))
        spans[key] = (min(low, min(ends)), max(high, max(ends)))
    return sorted((radius, low, high) for radius, (low, high) in spans.items())


def _with_steps(shape, face, info):
    """A round hole that is no Hole step (an imported part, a revolved bore, a copied body)
    with its counterbore or countersink, when it plainly has one: a wider bore that starts
    where it ends, or a cone that opens from it."""
    try:
        axis = V(face.Surface.Axis).normalize()
        centre = V(face.Surface.Center)
        spans = _inner_spans(shape, centre, axis)
        if len(spans) == 2:
            (r1, low1, high1), (r2, low2, high2) = spans
            if abs(high1 - low2) > TOL and abs(high2 - low1) > TOL:
                return info
            small = [
                f
                for f in shape.Faces
                if getattr(f.Surface, "TypeId", "") == "Part::GeomCylinder"
                and abs(f.Surface.Radius - r1) < 1e-5
                and _on_sight(V(f.Surface.Center), V(f.Surface.Axis), centre, axis)
            ]
            found = _round_info(shape, small[0])
            found["hole_type"] = "counterbore"
            found["cbore_diameter"] = 2.0 * r2
            found["cbore_depth"] = high2 - low2
            if not found["through"]:  # (a depth is measured from the face, as the Hole step's)
                found["depth"] = (high1 - low1) + (high2 - low2)
            return found
        if len(spans) != 1:
            return info
        radius, low, high = spans[0]
        for other in shape.Faces:
            cone = other.Surface
            if getattr(cone, "TypeId", "") != "Part::GeomCone":
                continue
            if not _on_sight(V(cone.Center), V(cone.Axis), centre, axis):
                continue
            rims = []
            for edge in other.Edges:
                if getattr(edge.Curve, "TypeId", "") == "Part::GeomCircle":
                    at = (V(edge.Curve.Center) - centre).dot(axis)
                    rims.append((edge.Curve.Radius, at))
            rims.sort()
            if len(rims) < 2 or abs(rims[0][0] - radius) > TOL or rims[-1][0] < radius + TOL:
                continue
            if min(abs(rims[0][1] - low), abs(rims[0][1] - high)) > TOL:
                continue
            deep = abs(rims[-1][1] - rims[0][1])
            found = dict(info, hole_type="countersink", csink_diameter=2.0 * rims[-1][0])
            found["csink_angle"] = 2.0 * math.degrees(math.atan2(rims[-1][0] - rims[0][0], deep))
            if not found["through"]:
                found["depth"] = (high - low) + deep
            return found
    except Exception as exc:
        log("hole note: steps of a round hole: %s" % exc)
    return info


def _round_info(shape, face):
    """The info of a round hole's cylinder `face` of `shape` (None: a shaft)."""
    if not isinstance(shape, _Along):
        return _measured(shape, face)
    for one, info in shape.known:  # (asking a solid what is inside is the slow part)
        if one.isSame(face):
            break
    else:
        info = _measured(shape, face)
        shape.known.append((face, info))
    return dict(info) if info else None


def _measured(shape, face):
    surface = face.Surface
    axis = V(surface.Axis).normalize()
    centre = V(surface.Center)
    ends = [(v.Point - centre).dot(axis) for v in face.Vertexes] or [0.0]
    lo, hi = min(ends), max(ends)
    for edge in face.Edges:  # (a full cylinder's ends are circles: their centres)
        try:
            c = edge.Curve.Center
        except Exception:
            continue
        t = (V(c) - centre).dot(axis)
        lo, hi = min(lo, t), max(hi, t)
    radius = surface.Radius
    mid = centre + axis * ((lo + hi) / 2.0)
    if shape.isInside(mid, 1e-6, True):
        return None  # material on the axis: a shaft, not a hole
    step = max(0.05, radius * 0.1)
    below = centre + axis * (lo - step)
    above = centre + axis * (hi + step)
    through = not shape.isInside(below, 1e-6, True) and not shape.isInside(above, 1e-6, True)
    return {
        "count": 1,
        "diameter": 2.0 * radius,
        "through": through,
        "depth": None if through else hi - lo,
        "hole_type": "simple",
        "thread": None,
    }


# -- the circle of a view -------------------------------------------------------------------------
def _role_radius(info, role):
    if role == "cbore":
        return (info.get("cbore_diameter") or 0.0) / 2.0
    if role == "csink":
        return (info.get("csink_diameter") or 0.0) / 2.0
    return info.get("diameter", 0.0) / 2.0


def _hole_roles(feature, info):
    """[(role, radius)] of the circles a Hole step shows."""
    roles = [("drill", info["diameter"] / 2.0)]
    for role, key in (("cbore", "cbore_diameter"), ("csink", "csink_diameter")):
        if info.get(key):
            roles.append((role, info[key] / 2.0))
    for radius in _hole_radii(feature, info)[1:]:
        roles.append(("thread", radius))
    return roles


def find(view, centre, radius, middle=None, known=None):
    """(info, identity) of the hole or thread a circle of a view (its centre and radius in
    the view's own unscaled coordinates) shows, or (None, None). The identity says which
    hole it is in the design (its step, which of the step's holes, which of its circles),
    so the note finds it again however the design changes (identify_again). known: a dict kept
    by a caller that asks for many circles of one view (_Rounds)."""
    if view is None:
        return None, None
    sight_point, sight_dir = _sight(view, centre, middle)
    for body in _bodies(view):
        if drawing._shown_placement(view, body) is False:
            continue
        for feature in _holes_of(body):
            try:
                spots = _spots(feature)
                info = _hole_info(feature, spots)
            except Exception as exc:
                log("hole note: %s: %s" % (feature.Label, exc))
                continue
            roles = [r for r, rad in _hole_roles(feature, info) if abs(rad - radius) <= TOL]
            if not roles:
                continue
            for index, (point, direction) in enumerate(spots):
                p, d = _shown(view, body, V(point), V(direction))
                if _on_sight(p, d, sight_point, sight_dir):
                    ident = {"kind": "hole", "body": body.Name, "feature": feature.Name}
                    ident.update({"index": index, "role": roles[0]})
                    return info, ident
        for step in _thread_steps(body):
            try:
                from . import thread

                record = thread.computed(step)
            except Exception:
                continue
            body_place = body.getGlobalPlacement()
            major = float(record.get("major") or 0.0) / 2.0
            for index, one in enumerate(record.get("threads", [])):
                if abs(float(one["radius"]) - radius) > TOL and abs(major - radius) > TOL:
                    continue
                p = body_place.multVec(V(*one["base"]))
                d = body_place.Rotation.multVec(V(*one["axis"]))
                p, d = _shown(view, body, p, d)
                if _on_sight(p, d, sight_point, sight_dir):
                    role = "face" if abs(float(one["radius"]) - radius) <= TOL else "major"
                    ident = {"kind": "thread", "body": body.Name, "feature": step.Name}
                    ident.update({"index": index, "role": role})
                    return _thread_info(step, one, record), ident
        try:
            from . import drawing_exploded

            move = drawing_exploded.body_move(view, body)
        except Exception:
            move = None
        found = _round_hole(body, move, sight_point, sight_dir, radius, known)
        if found is not None:
            info, c, a = found
            ident = {"kind": "round", "body": body.Name, "centre": list(c), "axis": list(a)}
            ident["radius"] = radius
            return info, ident
    return None, None


def info_at(view, centre, radius, middle=None):
    """The note's info for a circle of a view, or None (see find)."""
    return find(view, centre, radius, middle)[0]


def identify_again(view, ident):
    """(info, centre, radius) of the hole `ident` (find) as the design has it now: its centre
    in the view's own coordinates (unscaled) and the radius of the circle the note is on; or
    None when the hole is gone."""
    doc = view.Document
    body = doc.getObject(ident.get("body") or "")
    if not drawing.alive(body) or drawing._shown_placement(view, body) is False:
        return None
    kind = ident.get("kind")
    if kind == "hole":
        feature = doc.getObject(ident.get("feature") or "")
        if not drawing.alive(feature):
            return None
        spots = _spots(feature)
        info = _hole_info(feature, spots)
        if not spots:
            return None
        point, direction = spots[min(int(ident.get("index", 0)), len(spots) - 1)]
        point = V(point)
        radius = _role_radius(info, ident.get("role"))
        if ident.get("role") == "thread":
            radii = _hole_radii(feature, info)
            radius = radii[-1] if len(radii) > 1 else radius
    elif kind == "thread":
        from . import thread

        step = doc.getObject(ident.get("feature") or "")
        if not drawing.alive(step):
            return None
        record = thread.computed(step)
        threads = record.get("threads", [])
        if not threads:
            return None
        one = threads[min(int(ident.get("index", 0)), len(threads) - 1)]
        info = _thread_info(step, one, record)
        point = body.getGlobalPlacement().multVec(V(*one["base"]))
        major = float(record.get("major") or 0.0) / 2.0
        radius = major if ident.get("role") == "major" else float(one["radius"])
    elif kind == "round":
        centre, axis = V(*ident["centre"]), V(*ident["axis"])
        found, was = None, float(ident.get("radius") or 0.0)
        from . import drawing_track

        shape = drawing_track._own_shape(body)
        for face in shape.Faces:
            surface = face.Surface
            if getattr(surface, "TypeId", "") != "Part::GeomCylinder":
                continue
            if abs(abs(V(surface.Axis).normalize().dot(axis.normalize())) - 1.0) > 1e-6:
                continue
            if (V(surface.Center) - centre).cross(axis.normalize()).Length > TOL:
                continue
            if found is not None and abs(found[1] - was) <= abs(surface.Radius - was):
                continue  # (a counterbore's note stays on the circle it was put on)
            info = _round_info(shape, face)
            if info is not None:
                found = (_with_steps(shape, face, info), surface.Radius)
        if found is None:
            return None
        info, radius = found
        point = body.getGlobalPlacement().multVec(centre)
    else:
        return None
    point, _d = _shown(view, body, point, V(0, 0, 1))
    u, v = core.to_view(drawing.axes_of(view), drawing.centre_of(view), (point.x, point.y, point.z))
    return info, (u, v), radius


def relocate(data, view, elems):
    """The note's arrow onto the circle its hole has now in the view (`elems`:
    drawing_annot.elements(view)). Returns the hole's info, or None when it is gone."""
    from . import drawing_annot

    found = identify_again(view, data["hole3d"])
    if found is None:
        found = _moved_round(data, view, elems)
    if found is None:
        return None
    info, (u, v), radius = found
    best = None
    for name, element in elems:
        if element["kind"] not in ("circle", "arc"):
            continue
        c = element["center"]
        if math.hypot(c[0] - u, c[1] - v) > TOL:
            continue
        score = abs(element["radius"] - radius)
        if best is None or score < best[0]:
            best = (score, name, element)
    anchor = dict(data.get("anchor") or {})
    if best is not None:
        _score, name, element = best
        anchor.update({"ref": name, "kind": element["kind"], "sig": drawing_annot._sig(element)})
        anchor.setdefault("angle", 45.0)
        point = drawing_annot.anchor_point(anchor)
        if point is not None:
            anchor["local"] = [point[0], point[1]]
    if anchor != data.get("anchor"):
        data["anchor"] = anchor
    return info


def _moved_round(data, view, elems):
    """A round hole that is no Hole step is known by its place in the part: moved, it is found by
    the edge the note's arrow is on (drawing_track, as a dimension finds it; the note vanished
    though the dimension of the same hole followed it). As identify_again, or None."""
    from . import drawing_track

    if data["hole3d"].get("kind") != "round" or not (data.get("anchor") or {}).get("src"):
        return None
    if drawing_track.anchor_gone(view, data["anchor"]):
        return None
    new = drawing_track.follow_anchor(view, data["anchor"], elems)
    sig = (new or {}).get("sig") or []
    if len(sig) < 3 or new["kind"] not in ("circle", "arc"):
        return None
    info, ident = find(view, (sig[0], sig[1]), sig[2])
    if info is None or ident.get("kind") != "round":
        return None
    data["anchor"], data["hole3d"] = new, ident
    return info, (sig[0], sig[1]), sig[2]


def _fmt_for(view):
    page = drawing.page_of(view)
    standard = drawing.standard_of(page) if page is not None else "ISO"
    units = drawing.units_of(page) if page is not None else "mm"
    from . import drawing_annot, drawing_dims_core, drawing_settings

    own = drawing_settings.settings(page) if page is not None else None
    if own is not None and drawing_annot._formatted(page):
        # (as the drawing's dimensions: 3 decimals there, 2 in its hole notes)
        return (lambda value: drawing_dims_core.value_text(value, units, own)), standard
    return (lambda value: length_text(value, units)), standard


def lines_for(view, anchor, middle=None):
    """The note's lines (drawing_holenote_core runs) for an anchor on a view's circle, or
    None when the circle is no hole or thread."""
    sig = (anchor or {}).get("sig") or []
    if (anchor or {}).get("kind") not in ("circle", "arc") or len(sig) < 3:
        return None
    info = info_at(view, (sig[0], sig[1]), sig[2], middle)
    if info is None:
        return None
    fmt, standard = _fmt_for(view)
    return hc.note_lines(info, fmt, standard)


def length_text(value_mm, units="mm"):
    """A length as a note writes it, as the drawing's dimensions do: up to 2 decimals in mm, 3
    in inches, no trailing zeros ("8.00" stood beside "100" on one sheet: blind round 1)."""
    from . import drawing_dims_core

    return drawing_dims_core.number(value_mm, None, units)


def refresh(obj, data, view, elems=None):
    """After the design changed: the note's arrow back on its hole's circle (found again in
    3D, not by the view's edge: drawing_annot.follow) and its lines worked out again (the
    hole's size, depth, thread or count changed). True when anything changed."""
    before = (json.dumps(data.get("anchor"), sort_keys=True), data.get("note"))
    try:
        if data.get("hole3d"):
            if elems is None:
                from . import drawing_annot

                elems = drawing_annot.elements(view)
            info = relocate(data, view, elems)
            if info is None:
                return False  # (the hole is gone: the note keeps its last place and text)
            fmt, standard = _fmt_for(view)
            lines = hc.note_lines(info, fmt, standard)
        else:
            lines = lines_for(view, data.get("anchor"))
    except Exception as exc:
        log("hole note %s: %s" % (getattr(obj, "Label", "?"), exc))
        return False
    if lines is None:
        return False
    data["note"] = [[list(r) for r in runs] for runs in lines]
    data["text"] = hc.plain(lines)
    return (json.dumps(data.get("anchor"), sort_keys=True), data.get("note")) != before


NOT_A_HOLE = (
    "That circle is no hole or thread: click the edge of a hole (a circle) on a view, "
    "where you look straight into the hole."
)


def add_note(page, view, anchor, place):
    """A Hole and Thread Note on `view`'s circle `anchor` (drawing_annot.make_anchor of a
    circle), its text at the page point `place`. Raises drawing.DrawingError when the circle
    is no hole or thread."""
    from . import drawing_annot

    sig = (anchor or {}).get("sig") or []
    if (anchor or {}).get("kind") not in ("circle", "arc") or len(sig) < 3:
        raise drawing.DrawingError(NOT_A_HOLE)
    info, ident = find(view, (sig[0], sig[1]), sig[2])
    if info is None:
        raise drawing.DrawingError(NOT_A_HOLE)
    fmt, standard = _fmt_for(view)
    lines = hc.note_lines(info, fmt, standard)
    base = drawing.view_position(view)
    data = {
        "kind": "holenote",
        "anchor": anchor,
        "off": [place[0] - base[0], place[1] - base[1]],
        "note": [[list(r) for r in runs] for runs in lines],
        "text": hc.plain(lines),
        "hole3d": ident,
    }
    return drawing_annot.add_annotation(page, data, view)


# -- cosmetic threads drawn on the view ---------------------------------------------------------
THREAD_TAGS = "Fission180ThreadMarks"
THREAD_KEY = "Fission180ThreadKey"
THREAD_WEIGHT = 0.18  # a thin line
HIDDEN = 2  # TechDraw's dashed line


def thread_circles(view):
    """[(u, v, radius, internal)] of the cosmetic threads (not modeled) a view sees end on,
    in its own unscaled coordinates: an internal thread at its major diameter (seen from the
    side it opens to, or through), an external one at its minor diameter."""
    from . import hole, thread

    if view is None or view.TypeId not in (drawing.PART_VIEW, drawing.ITEM):
        return []
    axes = drawing.axes_of(view)
    toward = V(*axes[2])
    found, middle = [], []

    def add(point, direction, radius, internal):
        if abs(abs(V(direction).normalize().dot(toward)) - 1.0) > 1e-6:
            return
        if not middle:  # (only a view with such a thread needs its middle)
            middle.append(drawing.centre_of(view))
        u, v = core.to_view(axes, middle[0], (point.x, point.y, point.z))
        for f in found:
            if math.hypot(f[0] - u, f[1] - v) < TOL and abs(f[2] - radius) < TOL:
                return
        found.append((u, v, radius, internal))

    for body in _bodies(view):
        if drawing._shown_placement(view, body) is False:
            continue
        for feature in _holes_of(body):
            try:
                specs = hole.cosmetic_threads(feature)
                through = hole.goes_through(feature)
            except Exception:
                continue
            if not specs:
                continue
            for point, direction in _repeated(
                feature, [(spec["start"], spec["direction"]) for spec in specs]
            ):
                p, d = _shown(view, body, point, direction)
                if through or d.dot(toward) < -1e-6:  # (looking into the hole)
                    add(p, d, float(specs[0]["major"]), True)
        for step in _thread_steps(body):
            try:
                if bool(getattr(step, "Modeled", False)):
                    continue
                record = thread.computed(step)
            except Exception:
                continue
            place = body.getGlobalPlacement()
            for one in record.get("threads", []):
                major = float(record.get("major") or 0.0) / 2.0
                internal = bool(one.get("internal"))
                pitch = float(record.get("pitch") or 0.0)
                radius = major if internal else major - 1.22687 * pitch / 2.0
                p = place.multVec(V(*one["base"]))
                d = place.Rotation.multVec(V(*one["axis"]))
                p, d = _shown(view, body, p, d)
                if radius > 0:
                    add(p, d, radius, internal)
    return drawing.seen_end_on(view, found)  # (not over a hole the design has covered)


def sync_thread_marks(view):
    """Draw the cosmetic threads a view sees end on (ISO 6410: a thin three-quarter circle,
    its gap up and right; ASME Y14.6: a hidden circle). Before, a tapped hole that was not
    modeled showed its drill only, so its Hole and Thread Note could not stand on its thread.
    And its lines where it is seen from the side (drawing_threads.py), unless the view's
    Thread Edges box is off. True when the view's marks changed (it is drawn again)."""
    from . import drawing_threads

    kinds = (drawing.PART_VIEW, drawing.ITEM, drawing.SECTION, drawing.COMPLEX)
    if view is None or view.TypeId not in kinds or not drawing.has_geometry(view):
        return False  # (TechDraw has not drawn it yet, and refuses lines on it: the next look)
    page = drawing.page_of(view)
    standard = drawing.standard_of(page) if page is not None else "ISO"
    circles, lines = [], []
    if drawing_threads.shown(view):
        circles, lines = thread_circles(view), drawing_threads.side_lines(view)
    key = [standard, "solid"] + [[round(c, 6) for c in circle[:3]] for circle in circles]
    if lines:
        key.append([[round(c, 4) for c in line] for line in lines])
    key = json.dumps(key)
    if drawing._get(view, THREAD_KEY, "") == key:
        return False
    if not circles and not lines and not drawing._get(view, THREAD_TAGS, None):
        # (nothing drawn and nothing to draw: only noted. The view was drawn a second time for
        # this, whatever it shows: half the time every new drawing took)
        waiting = "Touched" in getattr(view, "State", [])
        drawing._add(view, "App::PropertyString", THREAD_KEY, key)
        if not waiting:
            view.purgeTouched()
        return False
    from . import drawing_depth

    gone = drawing_depth.take_off(view, list(drawing._get(view, THREAD_TAGS, []) or []))
    tags, complete = [], True
    for u, v, radius, _internal in circles:
        try:
            if standard == "ASME":
                tag = drawing.cosmetic(
                    HIDDEN, view.makeCosmeticCircle, V(u, v, 0), radius, HIDDEN, THREAD_WEIGHT
                )
            else:
                arc = (V(u, v, 0), radius, 90.0, 360.0, 1, THREAD_WEIGHT)
                tag = drawing.cosmetic(1, view.makeCosmeticCircleArc, *arc)
        except Exception as exc:
            log("thread mark on %s: %s" % (view.Label, exc))
            tag = None
        if tag:
            tags.append(str(tag))
        else:
            complete = False  # (TechDraw has not made the view ready: the next look draws it)
    for x1, y1, x2, y2, style, weight in lines:
        try:
            tag = drawing.cosmetic_line(view, V(x1, y1, 0), V(x2, y2, 0), style, weight)
        except Exception as exc:
            log("thread edge on %s: %s" % (view.Label, exc))
            tag = None
        if tag:
            tags.append(str(tag))
        else:
            complete = False
    if tags or THREAD_TAGS in view.PropertiesList:
        drawing._add(view, "App::PropertyStringList", THREAD_TAGS, tags)
    drawing._add(view, "App::PropertyString", THREAD_KEY, key if complete else "")
    drawing_depth.draw_again(view, gone)  # (a view's added lines show from its last recompute)
    return True
