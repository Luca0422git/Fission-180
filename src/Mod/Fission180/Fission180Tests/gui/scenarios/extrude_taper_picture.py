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


def far_radius(p, values):
    """The widest point of the picture's outline at its far end for these values."""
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
        far = [V(*q) for q, z in zip(lines, heights) if abs(z - top) < 1e-6]
        r = max(math.hypot(q.x, q.y) for q in far)
        best = r if best is None else max(best, r)
    return best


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


def built_far_radius(shape):
    top = max(v.Point.z for v in shape.Vertexes)
    rims = [e for e in shape.Edges if all(abs(v.Point.z - top) < 1e-6 for v in e.Vertexes)]
    radii = [e.Curve.Radius for e in rims if hasattr(e.Curve, "Radius")]
    return max(radii) if radii else None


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
    ],
    paced_by="state",
)
