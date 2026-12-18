# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extrude: two touching rectangles drawn in two sketches, tapered together (Fusion: profiles
that touch are one region, a taper leans the outline of the whole, as if they were drawn in
one sketch). 2026-12-17: the two sketches extruded whole (a design step's more_profiles, the
AI's way) failed with "taper angle too steep": the hidden profile binder made one face of
both whose outline ran up the shared side and back down it. Real mouse drags with the button
held (arrow_input.HeldDrag).

  A1  Two sketches on XY: 10 x 10 at the origin and 15 x 10 beside it (the side x = 10 in
      both). Both selected, E: the dialog takes both, two profiles of two sketches.
  A2  10 mm, the taper disc dragged out to about +8 degrees: on every move the picture shows
      one outline, its far end the 25 x 10 rectangle grown by 10 tan(taper) on every side
      (two rectangles tapered one by one would have sides at x = 10 +- that); let go: no red
      message, the extrusion is the tapered 25 x 10 block of the dialog's angle, 6 faces, and
      the picture's far end is its far end.
  A3  Dragged in to about -8: the same, narrower.
  A4  OK: one body, that block.
  B1  The same two sketches extruded whole by a design step with +5 degrees: it builds, the
      tapered 25 x 10 block of +5 (failed before).
  B2  Double-click it in the timeline: the dialog opens without a red message; the disc
      dragged out to about +10: one outline while dragging, the block of the dialog's angle
      when let go; OK: that block.
  C1  The two sketches again, Thin Extrude (1 mm walls inside each area), 6 mm.
  C2  The disc dragged out to about +8: the two walls lean into each other where the areas
      meet, the joined solid has no line where each wall's outline is, so no picture shows
      while dragging (until 2026-12-17 one did, with lines inside the solid); let go: a valid
      solid, no red message.
  C3  Dragged in to about -8: the walls lean apart, the picture shows while dragging and its
      far end lies on the solid's edges; OK.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import arrow_input as a
from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import draft_perf_parts as parts
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

V = App.Vector
S = {}
LENGTH = 10.0
TOL = 2e-3  # mm (the picture's points against the exact outline)
SKETCHES = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]},
    {"op": "sketch", "id": "s2", "plane": "XY", "geometry": [{"rect": [10, 0, 25, 10]}]},
]
WHOLE = {
    "op": "extrude",
    "id": "e1",
    "profile": "s1",
    "more_profiles": ["s2"],
    "distance": LENGTH,
    "taper": 5,
}


def panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


def live_of(p):
    return p.__dict__.get("_live_view") if p is not None else None


def grow(taper):
    return LENGTH * math.tan(math.radians(taper))


def block(taper):
    """The 25 x 10 block LENGTH high whose sides all lean out by `taper` (prismatoid)."""
    d = grow(taper)
    a1, am, a2 = 25.0 * 10.0, (25.0 + d) * (10.0 + d), (25.0 + 2 * d) * (10.0 + 2 * d)
    return LENGTH / 6.0 * (a1 + 4.0 * am + a2)


def off_outline(p, values, taper):
    """How far the picture's far end strays from the one outline at `taper`: the largest
    distance of its points from the grown 25 x 10 rectangle's sides, and from each of the
    rectangle's corners to the nearest of them (both ways: a missing corner counts). None
    when no picture shows."""
    live = live_of(p)
    pics = live.overlay.pictures if live is not None and live.overlay is not None else []
    far = []
    for pic in pics:
        _faces, lines = pic.points_at(values)
        n = V(*pic.normal)
        heights = [V(*q).dot(n) for q in lines]
        if heights:
            top = max(heights)
            far += [V(*q) for q, z in zip(lines, heights) if abs(z - top) < 1e-6]
    if not far:
        return None
    d = grow(taper)
    x0, x1, y0, y1 = -d, 25.0 + d, -d, 10.0 + d

    def to_sides(q):
        dx = min(abs(q.x - x0), abs(q.x - x1))
        dy = min(abs(q.y - y0), abs(q.y - y1))
        inside = x0 - TOL <= q.x <= x1 + TOL and y0 - TOL <= q.y <= y1 + TOL
        return min(dx, dy) if inside else max(dx, dy)

    worst = max(to_sides(q) for q in far)
    for cx, cy in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        worst = max(worst, min(math.hypot(q.x - cx, q.y - cy) for q in far))
    return worst


def red(p):
    text = p.message.text() if p is not None else ""
    return text if text.startswith("⚠") else ""


def built(p):
    target = p.target if p is not None else None
    if target is None or target.Shape.isNull() or "Invalid" in target.State:
        return None
    return target.Shape


# -- A: picked in the dialog ----------------------------------------------------------------
def build():
    for doc in list(App.listDocuments()):
        try:
            App.closeDocument(doc)
        except Exception:
            pass
    doc = App.newDocument("TaperTwoSketches")
    parts.build(doc, SKETCHES)
    S["doc"] = doc
    h.fit()


def open_extrude():
    sketches = [o for o in S["doc"].Objects if o.TypeId == "Sketcher::SketchObject"]
    h.check("A1: two sketches", len(sketches) == 2, [o.Label for o in sketches])
    Gui.Selection.clearSelection()
    for sk in sketches:
        Gui.Selection.addSelection(sk)
    h.press("e")


open_extrude.done = lambda: panel() is not None
open_extrude.done_what = "the Extrude dialog is open"


def type_distance():
    p = panel()
    if not h.check("A1: Extrude open", p is not None):
        return
    names = sorted({obj.Name for obj, _sub in p.profiles})
    h.check(
        "A1: both sketches are the profile", len(p.profiles) == 2 and len(names) == 2, p.profiles
    )
    p.distance.set_value(LENGTH)


type_distance.done = lambda: panel() is not None and panel().draggers.get("taper") is not None
type_distance.done_what = "the taper disc is there"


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
        seen.append((taper, off_outline(p, live.values, taper)))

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
        "%s: the taper went %s" % (label, "out" if sign > 0 else "in"), taper * sign > 3.0, taper
    )
    seen = [(tp, off) for tp, off in S.get("seen", []) if abs(tp) > 0.5]
    h.speed_check("%s: the picture showed while dragging" % label, len(seen) >= 3, len(seen))
    wrong = [(tp, off) for tp, off in seen if off is None or off > TOL]
    h.check(
        "%s: while dragging, the picture is one outline (the 25 x 10 rectangle grown by "
        "10 tan(taper))" % label,
        not wrong,
        "(taper, mm off) %s" % wrong[:4],
    )
    h.check("%s: no red message" % label, not red(p), red(p))
    shape = built(p)
    if not h.check("%s: an extrusion was built" % label, shape is not None and shape.isValid()):
        return
    want = block(taper)
    h.check(
        "%s: the tapered 25 x 10 block of %.2f degrees" % (label, taper),
        abs(shape.Volume - want) < 1e-6 * want and len(shape.Faces) == 6,
        (shape.Volume, want, len(shape.Faces)),
    )
    values = p.live_values()
    off = off_outline(p, values, taper)
    h.check(
        "%s: the picture's far end is the extrusion's" % label,
        off is not None and off < TOL,
        off,
    )


def drag_out():
    _drag("A2", 8.0)


def dragged_out():
    _after("A2", 1.0)


def drag_in():
    _drag("A3", -8.0)


def dragged_in():
    _after("A3", -1.0)
    p = panel()
    S["taper"] = float(p.options["taper"]) if p is not None else None
    S["target"] = p.target if p is not None else None
    h.task_button("OK")


def made():
    h.check("A4: OK closed it", panel() is None and not Gui.Control.activeDialog())
    target, taper = S.get("target"), S.get("taper")
    if not h.check("A4: a solid", target is not None and target.Shape.isValid()):
        return
    want = block(taper)
    h.check(
        "A4: the tapered 25 x 10 block of %.2f degrees" % taper,
        abs(target.Shape.Volume - want) < 1e-6 * want,
        (target.Shape.Volume, want),
    )


# -- B: the two sketches extruded whole by a design step ------------------------------------
def build_whole():
    for doc in list(App.listDocuments()):
        try:
            App.closeDocument(doc)
        except Exception:
            pass
    doc = App.newDocument("TaperTwoSketchesWhole")
    S["doc"] = doc
    error = ""
    try:
        builder = parts.build(doc, SKETCHES + [WHOLE])
        S["whole"] = builder.objects.get("e1") if hasattr(builder, "objects") else None
    except Exception as exc:
        error = str(exc)
    h.fit()
    if S.get("whole") is None:
        found = [o for o in doc.Objects if getattr(o, "Fission180Type", "") == "Extrude"]
        S["whole"] = found[-1] if found else None
    feat = S.get("whole")
    shape = feat.Shape if feat is not None else None
    h.check(
        "B1: the design step builds (two whole sketches, +5 degrees)",
        not error and shape is not None and not shape.isNull() and shape.isValid(),
        error or (feat and feat.State),
    )
    if shape is not None and not shape.isNull():
        want = block(5.0)
        h.check(
            "B1: the tapered 25 x 10 block of +5 degrees",
            abs(shape.Volume - want) < 1e-6 * want and len(shape.Faces) == 6,
            (shape.Volume, want, len(shape.Faces)),
        )


def edit_whole():
    feat = S.get("whole")
    titles = [i.display for i in t.tl().items() if feat is not None and i.name == feat.Name]
    if h.check("B2: the extrude is in the timeline", bool(titles), t.titles()):
        t.double_click(titles[0])


edit_whole.done = lambda: panel() is not None and panel().draggers.get("taper") is not None
edit_whole.done_what = "the extrude is open for editing, with its taper disc"


def edited():
    p = panel()
    h.check("B2: no red message when it opens", not red(p), red(p))
    h.check(
        "B2: it opens at +5 degrees", p is not None and abs(float(p.options["taper"]) - 5.0) < 1e-9
    )


def drag_whole():
    _drag("B2", 10.0)


def dragged_whole():
    _after("B2", 1.0)
    p = panel()
    S["taper"] = float(p.options["taper"]) if p is not None else None
    S["target"] = p.target if p is not None else None
    h.task_button("OK")


def made_whole():
    h.check("B2: OK closed it", panel() is None and not Gui.Control.activeDialog())
    target, taper = S.get("target"), S.get("taper")
    if not h.check("B2: a solid", target is not None and target.Shape.isValid()):
        return
    want = block(taper)
    h.check(
        "B2: the tapered 25 x 10 block of %.2f degrees" % taper,
        abs(target.Shape.Volume - want) < 1e-6 * want,
        (target.Shape.Volume, want),
    )


# -- C: thin walls --------------------------------------------------------------------------
def build_thin():
    build()


def open_thin():
    open_extrude()


open_thin.done = open_extrude.done
open_thin.done_what = open_extrude.done_what


def thin_distance():
    p = panel()
    if not h.check("C1: Extrude open", p is not None):
        return
    h.check("C1: choose Type: Thin Extrude", ui.choose(p.kind, "Thin Extrude"))
    ui.type_into(p.distance.widget, "6")


thin_distance.done = lambda: (
    panel() is not None
    and panel().options.get("thin")
    and panel().target is not None
    and panel().draggers.get("taper") is not None
)
thin_distance.done_what = "a thin extrude with its taper disc"


def _thin_drag(label, degrees):
    h.fit()
    p = panel()
    disc = p.draggers.get("taper") if p is not None else None
    if not h.check("%s: the taper disc" % label, disc is not None):
        return
    S["moves"] = moves = []

    def sample(_index):
        live = live_of(p)
        moves.append((float(p.options["taper"]), live is not None and live.shown))

    here, there = disc.screen_points(degrees)
    S["drag"] = a.HeldDrag(
        h.screen_point(here), h.screen_point(there), moves=24, every_ms=25, sample=sample
    )
    S["drag"].run()


def _thin_after(label, sign):
    p = panel()
    if not h.check("%s: Extrude still open" % label, p is not None and p.target is not None):
        return None
    taper = float(p.options["taper"])
    h.check(
        "%s: the taper went %s" % (label, "out" if sign > 0 else "in"), taper * sign > 3.0, taper
    )
    h.check("%s: no red message" % label, not red(p), red(p))
    shape = built(p)
    ok = shape is not None and shape.isValid()
    if ok:
        try:
            shape.check(True)
        except Exception:
            ok = False
    h.check("%s: a valid solid that OpenCASCADE's check finds nothing in" % label, ok)
    return shape


def drag_thin_out():
    _thin_drag("C2", 8.0)


def dragged_thin_out():
    moves = [(tp, shown) for tp, shown in S.get("moves", []) if tp > 0.5]
    h.check("C2: the disc moved the taper out", len(moves) >= 3, S.get("moves"))
    h.check(
        "C2: no picture while the walls lean into each other",
        not any(shown for _tp, shown in moves),
        [m for m in moves if m[1]][:4],
    )
    _thin_after("C2", 1.0)


def drag_thin_in():
    _thin_drag("C3", -8.0)


def dragged_thin_in():
    moves = [(tp, shown) for tp, shown in S.get("moves", []) if tp < -0.5]
    h.speed_check(
        "C3: the picture showed while the walls lean apart",
        sum(1 for _tp, shown in moves if shown) >= 3,
        moves[:6],
    )
    shape = _thin_after("C3", -1.0)
    p = panel()
    live = live_of(p)
    if shape is None or live is None or live.overlay is None:
        h.check("C3: the picture is there to compare", False)
    else:
        import Part

        edges = Part.Compound(shape.Edges)
        worst, count = 0.0, 0
        for pic in live.overlay.pictures:
            _faces, lines = pic.points_at(p.live_values())
            n = V(*pic.normal)
            heights = [V(*q).dot(n) for q in lines]
            top = max(heights) if heights else 0.0
            for q, z in zip(lines, heights):
                if abs(z - top) < 1e-6:
                    worst = max(worst, edges.distToShape(Part.Vertex(V(*q)))[0])
                    count += 1
        h.check(
            "C3: the picture's far end lies on the solid's edges",
            count > 0 and worst < TOL,
            "worst %.5f mm over %d points" % (worst, count),
        )
    h.task_button("OK")


def made_thin():
    h.check("C3: OK closed it", panel() is None and not Gui.Control.activeDialog())


h.run(
    "extrude_taper_two_sketches",
    [
        build,
        open_extrude,
        type_distance,
        drag_out,
        dragged_out,
        drag_in,
        dragged_in,
        made,
        build_whole,
        edit_whole,
        edited,
        drag_whole,
        dragged_whole,
        made_whole,
        build_thin,
        open_thin,
        thin_distance,
        drag_thin_out,
        dragged_thin_out,
        drag_thin_in,
        dragged_thin_in,
        made_thin,
    ],
    paced_by="state",
)
