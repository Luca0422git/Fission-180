# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extrude: the live picture of a dragged taper goes the way the extrusion goes (Luca,
2026-12-17: "The live view of dragging the angle on an extrude is reversed to the actual end
product". His pictures: a circle extruded 19.41 mm, the taper disc held at +15.7 degrees, the
picture narrowing towards the top; let go at +27.1, the extrusion widening). Real mouse
drags with the button held (arrow_input.HeldDrag).

  T1  A circle of radius 10, E, 19.41 mm: the taper disc turns outward (away from the
      circle) for a positive angle.
  T2  The disc dragged out to about +15 degrees: on every move the picture shows, its far
      end is 10 + 19.41 tan(taper) wide, the angle the dialog shows at that move (wider than
      the circle); let go: the extrusion built has that far end too, and the picture at the
      final angle lies on its far rim (not only inside it: a narrower outline lies inside
      the wider top face, which is how the old picture passed live_shapes).
  T3  Dragged in to about -15 degrees: the same, narrower than the circle (a negative taper
      had no picture before).
  T4  OK: the solid is the frustum of the last angle.

A ring (a circle of radius 10 with a hole of radius 4), 10 mm: Fusion's taper leans every
wall away from the material, so a widening taper narrows the hole (2026-12-17).
  T5  The disc dragged out to about +15 degrees: on every move the picture's hole at the far
      end is 4 - 10 tan(taper) wide (narrower than the sketch's), its outline 10 + 10
      tan(taper); let go: the extrusion has that hole, and the picture lies on its edges.
  T6  Dragged on towards +40: the hole would close at 21.8 degrees (10 tan(a) = 4). The
      picture stops before it closes (never a hole of negative size); let go, the angle is
      held at the steepest one that builds, said in the dialog, no error; the hole there.
  T7  OK: the ring's frustum with its narrowing hole.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import arrow_input as a
from Fission180Tests.gui import draft_perf_parts as parts
from Fission180Tests.gui import harness as h

V = App.Vector
S = {}
R = 10.0
LENGTH = 19.41
TOL = 2e-3  # mm (the picture's points against the exact solid's edges)
PROFILE = [{"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"circle": [0, 0, R]}]}]


def panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


def live_of(p):
    return p.__dict__.get("_live_view") if p is not None else None


def want_radius(taper):
    return R + LENGTH * math.tan(math.radians(taper))


def far_radius(p, values, inner=False):
    """The widest point of the picture's outline at its far end for these values (inner:
    the nearest to the axis: a ring's hole)."""
    live = live_of(p)
    pics = live.overlay.pictures if live is not None and live.overlay is not None else []
    best = None
    for pic in pics:
        _faces, lines = pic.points_at(values)
        n = V(*pic.normal)
        heights = [V(*q).dot(n) for q in lines]
        if not heights:
            continue
        top = max(heights)
        far = [math.hypot(q.x, q.y) for q, z in zip(map(lambda q: V(*q), lines), heights)]
        far = [r for r, z in zip(far, heights) if abs(z - top) < 1e-6]
        r = min(far) if inner else max(far)
        best = r if best is None else (min(best, r) if inner else max(best, r))
    return best


def drawn_values(p):
    """The values the picture is drawn at now (it stops short of what cannot be built:
    live_stop), or None."""
    live = live_of(p)
    overlay = live.overlay if live is not None else None
    angles = getattr(overlay, "angles", None) if overlay is not None else None
    return angles[0] if angles else None


def built():
    """The extrusion the dialog built (global coordinates)."""
    p = panel()
    target = p.target if p is not None else None
    if target is None or target.Shape.isNull():
        return None
    shape = target.Shape.copy()
    holder = target.getParentGeoFeatureGroup()
    if holder is not None:
        shape.Placement = holder.getGlobalPlacement().multiply(shape.Placement)
    return shape


def built_far_radius(shape, inner=False):
    top = max(v.Point.z for v in shape.Vertexes)
    rims = [e for e in shape.Edges if all(abs(v.Point.z - top) < 1e-6 for v in e.Vertexes)]
    radii = [e.Curve.Radius for e in rims if hasattr(e.Curve, "Radius")]
    if not radii:
        return None
    return min(radii) if inner else max(radii)


# -- steps --------------------------------------------------------------------------------------
def build():
    for doc in list(App.listDocuments()):
        try:
            App.closeDocument(doc)
        except Exception:
            pass
    doc = App.newDocument("TaperPicture")
    parts.build(doc, PROFILE)
    S["doc"] = doc
    h.fit()


def open_extrude():
    sk = [o for o in S["doc"].Objects if o.TypeId == "Sketcher::SketchObject"][0]
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(sk)
    h.press("e")


open_extrude.done = lambda: panel() is not None
open_extrude.done_what = "the Extrude dialog is open"


def type_distance():
    p = panel()
    if h.check("Extrude open", p is not None):
        p.distance.set_value(LENGTH)  # Luca's distance


type_distance.done = lambda: panel() is not None and panel().draggers.get("taper") is not None
type_distance.done_what = "the taper disc is there"


def disc_leans_out():
    p = panel()
    disc = p.draggers.get("taper") if p is not None else None
    if not h.check("T1: the taper disc", disc is not None):
        return
    out = V(disc.pivot.x, disc.pivot.y, 0.0)  # from the circle's centre to the disc's pivot
    out.normalize()
    moved = disc.point_at(15.0) - disc.point_at(0.0)
    h.check(
        "T1: a positive angle turns the disc away from the circle",
        moved.dot(out) > 0.0,
        "moved %s, outward %s" % (moved, out),
    )
    S["disc"] = disc


def _drag(label, degrees):
    h.fit()  # the extrusion and the disc on the screen (the disc rides at its far end)
    p = panel()
    disc = p.draggers.get("taper") if p is not None else None
    if not h.check("%s: the taper disc" % label, disc is not None):
        return
    S["seen"] = seen = []

    def sample(_index):
        live = live_of(p)
        if live is None or not live.shown or live.values != p.live_values():
            return
        taper = float(p.options["taper"])
        seen.append((taper, far_radius(p, live.values)))

    here, there = disc.screen_points(degrees)
    S["drag"] = a.HeldDrag(
        h.screen_point(here), h.screen_point(there), moves=24, every_ms=25, sample=sample
    )
    S["drag"].run()


def _after(label, sign):
    p = panel()
    drag = S.get("drag")
    h.check(
        "%s: the press went to the 3D view" % label,
        drag is not None and drag.pressed_on == "3D view",
        drag and (drag.pressed_on, drag.start, drag.end),
    )
    if not h.check("%s: Extrude still open" % label, p is not None and p.target is not None):
        return
    taper = float(p.options["taper"])
    h.check(
        "%s: the taper went %s" % (label, "out" if sign > 0 else "in"), taper * sign > 5.0, taper
    )
    seen = [(t, r) for t, r in S.get("seen", []) if abs(t) > 0.5]
    h.speed_check("%s: the picture showed while dragging" % label, len(seen) >= 3, len(seen))
    off = [(t, r, want_radius(t)) for t, r in seen if r is None or abs(r - want_radius(t)) > TOL]
    h.check(
        "%s: while dragging, the picture's far end is 10 + 19.41 tan(taper) wide" % label,
        not off,
        "(taper, drawn, want) %s" % off[:4],
    )
    way = [(t, r) for t, r in seen if r is None or (r - R) * t <= 0.0]
    h.check(
        "%s: wider than the circle for a positive taper, narrower for a negative one" % label,
        not way,
        way[:4],
    )
    live = live_of(p)
    h.check("%s: let go, the picture is gone" % label, live is None or not live.shown)
    shape = built()
    if not h.check("%s: an extrusion was built" % label, shape is not None and shape.isValid()):
        return
    radius = built_far_radius(shape)
    h.check(
        "%s: the extrusion's far end is 10 + 19.41 tan(taper) wide" % label,
        radius is not None and abs(radius - want_radius(taper)) < 1e-6,
        (radius, want_radius(taper), taper),
    )
    # the picture at the final angle on the extrusion's edges (its far rim and its base)
    import Part

    values = p.live_values()
    edges = Part.Compound(shape.Edges)
    worst, count = 0.0, 0
    pics = live.overlay.pictures if live is not None and live.overlay is not None else []
    for pic in pics:
        _faces, lines = pic.points_at(values)
        for q in lines:
            dist = edges.distToShape(Part.Vertex(V(*q)))[0]
            worst = max(worst, dist)
            count += 1
    h.check(
        "%s: the picture's outline lies on the extrusion's edges" % label,
        count > 0 and worst < TOL,
        "worst %.5f mm over %d points, values %s" % (worst, count, values),
    )
    h.check(
        "%s: the picture's far end is the extrusion's" % label,
        abs((far_radius(p, values) or 0.0) - radius) < TOL,
        (far_radius(p, values), radius),
    )


def drag_out():
    _drag("T2", 15.0)


def dragged_out():
    _after("T2", 1.0)
    S["out"] = float(panel().options["taper"]) if panel() is not None else None


def drag_in():
    _drag("T3", -15.0)


def dragged_in():
    _after("T3", -1.0)
    p = panel()
    S["taper"] = float(p.options["taper"]) if p is not None else None
    S["target"] = p.target if p is not None else None
    h.task_button("OK")


def made():
    h.check("T4: OK closed it", panel() is None and not Gui.Control.activeDialog())
    target, taper = S.get("target"), S.get("taper")
    if not h.check("T4: a solid", target is not None and target.Shape.isValid()):
        return
    r1 = want_radius(taper)
    want = math.pi * LENGTH / 3.0 * (R * R + R * r1 + r1 * r1)
    h.check(
        "T4: the frustum of %.1f degrees" % taper,
        abs(target.Shape.Volume - want) < 1e-6 * want,
        (target.Shape.Volume, want),
    )


# -- a ring: its hole narrows under a widening taper (Fusion) -----------------------------------
HOLE = 4.0
RING_LENGTH = 10.0
RING = [
    {
        "op": "sketch",
        "id": "s1",
        "plane": "XY",
        "geometry": [{"circle": [0, 0, R]}, {"circle": [0, 0, HOLE]}],
    }
]
CLOSES = math.degrees(math.atan(HOLE / RING_LENGTH))  # 21.8: the hole closes


def ring_hole(taper):
    return HOLE - RING_LENGTH * math.tan(math.radians(taper))


def ring_build():
    if Gui.Control.activeDialog():
        h.task_button("Cancel")
    for doc in list(App.listDocuments()):
        try:
            App.closeDocument(doc)
        except Exception:
            pass
    doc = App.newDocument("TaperPictureRing")
    parts.build(doc, RING)
    S["doc"] = doc
    h.fit()


ring_build.done = lambda: panel() is None


def ring_distance():
    p = panel()
    if h.check("Extrude open on the ring", p is not None):
        p.distance.set_value(RING_LENGTH)


ring_distance.done = lambda: panel() is not None and panel().draggers.get("taper") is not None
ring_distance.done_what = "the taper disc is there"


def _ring_drag(label, degrees):
    h.fit()
    p = panel()
    disc = p.draggers.get("taper") if p is not None else None
    if not h.check("%s: the taper disc" % label, disc is not None):
        return
    S["seen"] = seen = []

    def sample(_index):
        live = live_of(p)
        values = drawn_values(p)
        if live is None or not live.shown or values is None:
            return
        offset = values["ends"][1][1]  # (the far end's: what the picture shows)
        taper = math.degrees(math.atan(offset / RING_LENGTH))
        seen.append(
            (
                float(p.options["taper"]),
                taper,
                far_radius(p, values, inner=True),
                far_radius(p, values),
            )
        )

    here, there = disc.screen_points(degrees)
    S["drag"] = a.HeldDrag(
        h.screen_point(here), h.screen_point(there), moves=24, every_ms=25, sample=sample
    )
    S["drag"].run()


def ring_drag_out():
    _ring_drag("T5", 15.0)


def ring_dragged_out():
    p = panel()
    if not h.check("T5: Extrude still open", p is not None and p.target is not None):
        return
    taper = float(p.options["taper"])
    h.check("T5: the taper went out", taper > 5.0, taper)
    seen = [x for x in S.get("seen", []) if x[1] > 0.5]
    h.speed_check("T5: the picture showed while dragging", len(seen) >= 3, len(seen))
    off = [
        (t, hole, ring_hole(t))
        for _v, t, hole, _out in seen
        if hole is None or abs(hole - ring_hole(t)) > TOL
    ]
    h.check("T5: while dragging, the picture's hole is 4 - 10 tan(taper)", not off, off[:4])
    h.check(
        "T5: the hole narrows (Fusion), the outline widens",
        all(hole < HOLE and out > R for _v, _t, hole, out in seen),
        seen[:4],
    )
    shape = built()
    if not h.check("T5: an extrusion was built", shape is not None and shape.isValid()):
        return
    hole = built_far_radius(shape, inner=True)
    h.check(
        "T5: the extrusion's hole at its far end is 4 - 10 tan(taper)",
        hole is not None and abs(hole - ring_hole(taper)) < 1e-6,
        (hole, ring_hole(taper), taper),
    )
    import Part

    live = live_of(p)
    values = p.live_values()
    edges = Part.Compound(shape.Edges)
    worst, count = 0.0, 0
    for pic in live.overlay.pictures if live is not None and live.overlay is not None else []:
        _faces, lines = pic.points_at(values)
        for q in lines:
            worst = max(worst, edges.distToShape(Part.Vertex(V(*q)))[0])
            count += 1
    h.check(
        "T5: the picture's outline lies on the extrusion's edges",
        count > 0 and worst < TOL,
        "worst %.5f mm over %d points" % (worst, count),
    )


def ring_drag_far():
    _ring_drag("T6", 40.0)


def _held():
    p = panel()
    return p is not None and 5.0 < float(p.options["taper"]) < CLOSES


ring_drag_far.done = _held
ring_drag_far.done_what = "the taper is held below where the hole closes"
ring_drag_far.timeout_s = 120


def ring_dragged_far():
    p = panel()
    if not h.check("T6: Extrude still open", p is not None and p.target is not None):
        return
    seen = S.get("seen", [])
    h.check(
        "T6: the dialog's angle went past where the hole closes while dragging",
        any(v > CLOSES for v, _t, _hole, _out in seen),
        [round(v, 1) for v, _t, _h, _o in seen],
    )
    h.check(
        "T6: the picture stopped before the hole closed (never past it)",
        bool(seen) and all(t <= CLOSES + 0.01 and (hole or 0.0) > -TOL for _v, t, hole, _o in seen),
        [(round(t, 2), hole) for _v, t, hole, _o in seen if t > CLOSES - 1.0][:6],
    )
    taper = float(p.options["taper"])
    h.check("T6: the angle is held below 21.8", 15.0 < taper < CLOSES, taper)
    note = p.limit_label.text() if p.limit_label.isVisible() else ""
    h.check("T6: and said", "%.1f" % taper in note, note)
    h.check("T6: no error", p.message.text() == "", p.message.text())
    shape = built()
    hole = built_far_radius(shape, inner=True) if shape is not None else None
    h.check(
        "T6: the extrusion has the narrowed hole of that angle",
        hole is not None and abs(hole - ring_hole(taper)) < 1e-6 and hole > 0.0,
        (hole, ring_hole(taper), taper),
    )
    S["ring"] = (p.target, taper)
    h.task_button("OK")


def ring_made():
    h.check("T7: OK closed it", panel() is None and not Gui.Control.activeDialog())
    target, taper = S.get("ring", (None, 0.0))
    if not h.check("T7: a solid", target is not None and target.Shape.isValid()):
        return
    d = RING_LENGTH * math.tan(math.radians(taper))
    want = (
        math.pi
        * RING_LENGTH
        / 3.0
        * (
            (R * R + R * (R + d) + (R + d) ** 2)
            - (HOLE * HOLE + HOLE * (HOLE - d) + (HOLE - d) ** 2)
        )
    )
    h.check(
        "T7: the ring's frustum with its narrowing hole",
        abs(target.Shape.Volume - want) < 1e-6 * want,
        (target.Shape.Volume, want),
    )


h.run(
    "extrude_taper_picture",
    [
        build,
        open_extrude,
        type_distance,
        disc_leans_out,
        drag_out,
        dragged_out,
        drag_in,
        dragged_in,
        made,
        ring_build,
        open_extrude,
        ring_distance,
        ring_drag_out,
        ring_dragged_out,
        ring_drag_far,
        ring_dragged_far,
        ring_made,
    ],
    paced_by="state",
)
