# SPDX-License-Identifier: LGPL-2.1-or-later
"""The live picture dragged past what the part can take, the first time (its limit not known
yet): Luca, 2026-12-17, a Fillet dragged to 19.64 mm on the four top edges of a 20 mm square
prism: "the live preview overshoots and has strange geometry ... this happens to everything
that goes past its limit". Real mouse input (arrow_input.HeldDrag: the button held, the
program running between the moves). For each tool: the handle dragged far past the limit;
after every move the size the picture draws, its points, and the dialog's own value are kept.

  every case    the picture showed while moving; it never drew a size past the limit the
                exact step finds (a few hundredths over at most: OVER) and it reached it (no stop
                early); the dialog's value went on past it with the mouse (the picture stops,
                not the value: value_limits finds the exact limit on the rest); no point of any
                picture drawn left the part; the picture at its stop lies inside the exact
                result at the limit; let go: the value is held at the limit, the picture gone
  Fillet        Luca's prism 20 x 20 x 40, its top face clicked (its four top edges), the
                radius arrow dragged 30 mm: the limit just under 10 mm
  Press Pull    a box 40 x 30 x 10, its top pushed 25 mm down (through its bottom)
  Shell         the same box, its top taken away, the inside wall dragged 40 mm (the bottom)
  Draft         the same box, fixed plane XY, its front face turned to 85 deg (past its back)
  Extrude       a 20 x 20 square, 10 mm, the taper disc turned in to -80 deg (the end closes
                up at -45 deg); the size drawn is the far end's taper
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import arrow_input as a
from Fission180Tests.gui import draft_perf_parts as parts
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
S = {}
# how far past the limit the picture may stop: the limit is rounded toward the safe side to
# the box's step (0.01 mm, 0.1 deg), the picture's stop found to 0.01 (live_stop.STEP)
OVER = {"mm": 0.04, "deg": 0.15}
INSIDE = 0.02  # mm: how far the picture may lie outside the part / the exact result
PRISM = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 20, 20]}]},
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": 40},
]


# -- helpers --------------------------------------------------------------------------------
def fresh(name, steps):
    try:
        if Gui.Control.activeDialog():
            h.task_button("Cancel")
    except Exception:
        pass
    for doc in list(App.listDocuments()):
        try:
            App.closeDocument(doc)
        except Exception:
            pass
    doc = App.newDocument(name)
    S["b"] = parts.build(doc, steps)
    S["doc"] = doc
    try:
        S["base_box"] = S["b"].body.Tip.Shape.copy(False, False).BoundBox
    except Exception:
        S["base_box"] = None  # (a sketch alone: the case gives its own)
    h.fit()


def body():
    return S["b"].body


def tip_faces(pred):
    shape = body().Tip.Shape
    return ["Face%d" % i for i, f in enumerate(shape.Faces, 1) if pred(f)]


def global_of(obj):
    shape = obj.Shape.copy()
    holder = obj.getParentGeoFeatureGroup()
    if holder is not None:
        shape.Placement = holder.getGlobalPlacement().multiply(shape.Placement)
    return shape


def outside_box(points, box):
    """How far the furthest point lies outside `box` (0: inside)."""
    worst = 0.0
    for x, y, z in points:
        d = max(box.XMin - x, x - box.XMax, box.YMin - y, y - box.YMax, box.ZMin - z, z - box.ZMax)
        worst = max(worst, d)
    return worst


def outside_solid(points, solid):
    """How far the furthest point lies outside the solid (0 inside or on it)."""
    import Part

    worst = 0.0
    step = max(1, len(points) // 300)
    for p in list(points)[::step]:
        v = V(*p)
        if solid.isInside(v, 1e-6, True):
            continue
        worst = max(worst, solid.distToShape(Part.Vertex(v))[0])
    return worst


def held(p, start, end, what, drawn, points, moves=30):
    """Drag with the button held; after every move keep the dialog's value (what()), the size
    the picture draws (drawn(): None when no picture shows) and its points (points())."""
    S["rec"] = rec = {"samples": []}
    try:
        p._timer.stop()
    except Exception:
        pass

    def sample(index):
        try:
            size = drawn()
            rec["samples"].append(
                {
                    "i": index,
                    "value": float(what()),
                    "drawn": size,
                    "points": [tuple(q) for q in points()] if size is not None else [],
                }
            )
        except Exception as exc:  # (a test's sample never stops the drag)
            rec["samples"].append({"i": index, "value": None, "drawn": None, "error": str(exc)})

    S["drag"] = a.HeldDrag(start, end, moves=moves, every_ms=25, hold_ms=150, sample=sample)
    S["drag"].run()


def judged(label, limit, exact, sign=1.0, solid_check=True, unit="mm"):
    """The checks of every case, once the value is held at `limit` (the exact one)."""
    over = OVER[unit]
    rec = S.get("rec") or {}
    samples = [x for x in rec.get("samples", []) if x["i"] > 0]
    errors = [x["error"] for x in samples if x.get("error")]
    h.check("%s: every move looked at" % label, not errors, errors[:3])
    h.check("%s: the handle moved" % label, len(samples) >= 10, len(samples))
    shown = [x for x in samples if x["drawn"] is not None]
    h.speed_check(  # (a frame rate at a hand's pace: real time)
        "%s: the picture showed while moving" % label,
        len(shown) >= 0.5 * max(1, len(samples)),
        "%d of %d" % (len(shown), len(samples)),
    )
    furthest = max([sign * x["drawn"] for x in shown], default=None)
    past = [x["drawn"] for x in shown if sign * x["drawn"] > sign * limit + over]
    h.check(
        "%s: the picture never drew past the limit (%.3f)" % (label, limit),
        not past,
        past[:5],
    )
    h.check(
        "%s: it went up to the limit" % label,
        furthest is not None and furthest >= sign * limit - 0.05,
        (furthest, limit),
    )
    values = [sign * x["value"] for x in samples if x["value"] is not None]
    h.check(
        "%s: the value went on past it with the mouse (only the picture stopped)" % label,
        values and max(values) > sign * limit + 1.0,
        (max(values) if values else None, limit),
    )
    worst = max([outside_box(x["points"], S["base_box"]) for x in shown], default=0.0)
    h.check("%s: no picture left the part" % label, worst <= INSIDE, "%.4f mm" % worst)
    if solid_check and shown:
        at_stop = max(shown, key=lambda x: sign * x["drawn"])
        off = outside_solid(at_stop["points"], exact)
        h.check(
            "%s: the picture at its stop lies in the exact result at the limit" % label,
            off <= INSIDE,
            "%.4f mm (drawn %s)" % (off, at_stop["drawn"]),
        )


# -- Fillet: Luca's prism --------------------------------------------------------------------
def prism_build():
    fresh("PastLimitPrism", PRISM)
    Gui.Selection.clearSelection()
    h.ribbon("Fillet")


def prism_click_top():
    h.fit()
    h.click(V(10, 10, 40))


def blend_panel():
    from Fission180Tests.gui import blend_steps as b

    return b.blend_panel()


def prism_drag():
    p = blend_panel()
    if not h.check("Fillet: the four top edges", p is not None and len(p.arrows) >= 1):
        return
    h.check("four edges", len(p.refs) == 1 or len(p.refs) == 4, p.refs)
    dragger, spot, _origin, direction = p.arrows[0]
    head = a.head_point(dragger)
    grow = direction * (-1.0 if spot.get("per_unit", 1.0) < 0 else 1.0)

    def drawn():
        live = getattr(blend_panel(), "_live", None)
        if live is None or not live.shown or live.spec is None:
            return None
        return float(live.spec["sets"][0]["radius"])

    def points():
        live = blend_panel()._live
        return live.picture.points(live.spec).tolist()

    held(
        p,
        h.screen_point(head),
        h.screen_point(head + grow * 30.0),
        lambda: blend_panel().radius.value(),
        drawn,
        points,
    )


def prism_dragged():
    p = blend_panel()
    if not h.check("Fillet still open", p is not None):
        return
    r = p.radius.value()
    h.check("the radius is held just under 10 mm", 9.0 < r < 10.0, r)
    h.check("let go: the picture is gone", not (p._live and p._live.shown))
    judged("Fillet", r, global_of(p.target))
    h.shot("1-prism-held")
    h.task_button("Cancel")


# -- Press Pull: a box's top pushed through its bottom ------------------------------------------
def pp_panel():
    from fission180 import presspull_ui

    p = presspull_ui.PressPullPanel.last
    return p if p is not None and not p._closed else None


def pp_build():
    fresh("PastLimitPressPull", parts.BOX)
    Gui.Selection.clearSelection()
    top = tip_faces(lambda f: f.Surface.__class__.__name__ == "Plane" and f.normalAt(0, 0).z > 0.99)
    Gui.Selection.addSelection(body().Tip, top[0])


def pp_open():
    h.press("q")


def live_view_of(p):
    return p.__dict__.get("_live_view") if p is not None else None


def shapes_points(p):
    live = live_view_of(p)
    out = []
    for pic in live.overlay.pictures:
        faces, lines = pic.points_at(live.values)
        out += faces + lines
    return out


def pp_drag():
    p = pp_panel()
    if not h.check("Press Pull open on the top", p is not None and p.dragger is not None):
        return
    head = a.head_point(p.dragger)

    def drawn():
        live = live_view_of(pp_panel())
        return float(live.values["distance"]) if live is not None and live.shown else None

    held(
        p,
        h.screen_point(head),
        h.screen_point(head - p.dragger.direction * 25.0),
        lambda: pp_panel().field.value(),
        drawn,
        lambda: shapes_points(pp_panel()),
    )


def pp_dragged():
    p = pp_panel()
    if not h.check("Press Pull still open", p is not None):
        return
    d = p.field.value()
    h.check("the top is held just above the bottom", -10.0 < d < -9.0, d)
    # (the picture of a push is the material taken away: it lies in the part, which the box
    # checks; the exact result at the limit is a thin plate)
    judged("Press Pull", d, None, sign=-1.0, solid_check=False)
    h.task_button("Cancel")


# -- Shell: the inside wall past the bottom ----------------------------------------------------
def shell_build():
    fresh("PastLimitShell", parts.BOX)


def shell_open():
    from fission180 import shell_ui

    top = tip_faces(lambda f: f.Surface.__class__.__name__ == "Plane" and f.normalAt(0, 0).z > 0.99)
    panel = shell_ui.ShellPanel(S["doc"], picks=[(body().Tip, top[0])], body=body())
    Gui.Control.showDialog(panel)


def shell_drag():
    p = sd.shell_panel()
    if not h.check("Shell with an arrow", p is not None and p.arrows):
        return
    dragger, _spot, _origin, direction = p.arrows[0]
    head = a.head_point(dragger)

    def drawn():
        live = live_view_of(sd.shell_panel())
        return float(live.values["inside"]) if live is not None and live.shown else None

    held(
        p,
        h.screen_point(head),
        h.screen_point(head + direction * 40.0),
        lambda: sd.shell_panel().options["inside"],
        drawn,
        lambda: shapes_points(sd.shell_panel()),
    )


def shell_dragged():
    p = sd.shell_panel()
    if not h.check("Shell still open", p is not None):
        return
    t = float(p.options["inside"])
    h.check("the wall is held just under 10 mm (the bottom)", 9.0 < t < 10.0, t)
    judged("Shell", t, global_of(p.target))
    h.task_button("Cancel")


# -- Draft: the front face turned past the back ------------------------------------------------
def draft_build():
    fresh("PastLimitDraft", parts.BOX)
    Gui.Selection.clearSelection()
    sd.modify_menu("Draft")


def draft_click_xy():
    h.fit()
    pl.click_square("XY_Plane")


def draft_click_front():
    h.fit()
    h.click(V(20, 0, 5))


def draft_turn():
    p = sd.draft_panel()
    if not h.check("Draft on the front face", p is not None and p.handle is not None):
        return
    h.fit()
    here, there = p.handle.screen_points(85.0)

    def drawn():
        live = getattr(sd.draft_panel(), "_live", None)
        if live is None or not live.shown or live.angles is None:
            return None
        return float(live.angles[0])

    def points():
        live = sd.draft_panel()._live
        out = []
        for pic in live.pictures:
            faces, lines = pic.points_at(*live.angles)
            out += faces + lines
        return out

    held(
        p,
        h.screen_point(here),
        h.screen_point(there),
        lambda: sd.draft_panel().options["angle"],
        drawn,
        points,
    )


def draft_turned():
    p = sd.draft_panel()
    if not h.check("Draft still open", p is not None):
        return
    deg = float(p.options["angle"])
    h.check("the angle is held at the steepest that works", 30.0 < deg < 85.0, deg)
    judged("Draft", deg, global_of(p.target), unit="deg")
    h.task_button("Cancel")


# -- Extrude: a taper that closes the profile up ------------------------------------------------
SQUARE = [{"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 20, 20]}]}]


def x_panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


def x_build():
    fresh("PastLimitExtrude", SQUARE)
    sketch = [o for o in S["doc"].Objects if o.TypeId == "Sketcher::SketchObject"][0]
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(sketch)
    h.press("e")


x_build.done = lambda: x_panel() is not None
x_build.done_what = "the Extrude dialog is open"


def x_distance():
    p = x_panel()
    if h.check("Extrude open", p is not None):
        p.distance.set_value(10.0)


x_distance.done = lambda: x_panel() is not None and x_panel().draggers.get("taper") is not None
x_distance.done_what = "the taper disc is there"


def x_drag():
    h.fit()
    p = x_panel()
    disc = p.draggers.get("taper") if p is not None else None
    if not h.check("Extrude: the taper disc", disc is not None):
        return

    def drawn():
        q = x_panel()
        live = live_view_of(q)
        if live is None or not live.shown or not live.values:
            return None
        offset = float(live.values["ends"][1][1])
        return math.degrees(math.atan2(offset, float(q.options["distance"])))

    here, there = disc.screen_points(-80.0)
    held(
        p,
        h.screen_point(here),
        h.screen_point(there),
        lambda: x_panel().options["taper"],
        drawn,
        lambda: shapes_points(x_panel()),
    )


def x_dragged():
    p = x_panel()
    if not h.check("Extrude still open", p is not None and p.target is not None):
        return
    t = float(p.options["taper"])
    h.check(
        "the taper is held at the steepest that works (-45 deg closes it)", -45.0 < t < -40.0, t
    )
    S["base_box"] = App.BoundBox(0, 0, 0, 20, 20, 10)  # (drawn in, inside the square's prism)
    judged("Extrude taper", t, global_of(p.target), sign=-1.0, unit="deg")
    h.task_button("Cancel")


def closed():
    h.check("nothing left open", not Gui.Control.activeDialog())


h.run(
    "live_past_limit",
    [
        prism_build,
        prism_click_top,
        prism_drag,
        prism_dragged,
        pp_build,
        pp_open,
        pp_drag,
        pp_dragged,
        shell_build,
        shell_open,
        shell_drag,
        shell_dragged,
        draft_build,
        draft_click_xy,
        draft_click_front,
        draft_turn,
        draft_turned,
        x_build,
        x_distance,
        x_drag,
        x_dragged,
        closed,
    ],
    paced_by="state",
)
