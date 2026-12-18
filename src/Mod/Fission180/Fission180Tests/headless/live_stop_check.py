# SPDX-License-Identifier: LGPL-2.1-or-later
"""The live pictures dragged past what the part can take, in real FreeCAD without a window
(fission180/live_stop.py): Fillet and Chamfer (fillet_live), Press Pull (live_shapes'
OffsetPicture), Shell (ShellPicture), Extrude's taper (ExtrudePicture) and Draft (draft_live).

    freecadcmd -c "from Fission180Tests.headless import live_stop_check; live_stop_check.main()"

For each case: a part, a value that fits, and one far past the largest value the exact step
builds (Luca, 2026-12-17: a fillet dragged to 19.64 mm on the top edges of a 20 mm square
prism). The exact limit is found by bisection with the step's own build (blend.trial,
presspull_core.press_pull, shelling.trial, drafting.draft_shape). The picture is moved from the
value that fits to the far one as the dialog's overlay does (live_stop.Stop over the picture's
trouble()), and is compared with the exact result at the limit:

    [Fission 180] live stop <label>: limit <v> stop <v> raw <mm> shown <mm> short <reason|->

`limit`: the largest value the exact step builds; `stop`: where the picture stops now; `raw`:
how far the picture the dialogs drew before (at the far value) lies outside the exact result
at the limit (mm); `shown`: the same for the picture drawn now; `short`: why the picture would
stop at a value the exact step builds (a little below the limit: "-" when it does not).
Extrude's taper is checked on the picture alone (against the exact extrusion:
extrude_taper_picture_check): `limit` is where the profile closes up, `raw` how far the end
lies outside the profile's box. A
cylinder drafted past its point: OpenCASCADE's draft builds an hourglass, two cones meeting at
a point, that it calls valid (drafting.past_point refuses it since 2026-12-17); `limit` is the
angle of the point (where a real solid ends), and the line adds "(step builds to <v>)": the
steepest angle the step builds, now the point too. At the end:
"[Fission 180] live stop done <cases>". Fission180Tests/unit/test_live_stop_freecad.py runs it
and checks the numbers.
"""

import math

import copy

import FreeCAD as App
import Part

V = App.Vector
STEPS = 14  # bisection steps of an exact limit


def _say(text):
    print("[Fission 180] live stop %s" % text)


def _names(shape, pred, kind="Face"):
    items = shape.Faces if kind == "Face" else shape.Edges
    return ["%s%d" % (kind, i) for i, f in enumerate(items, 1) if pred(f)]


def _limit(works, good, bad):
    """The largest value between `good` (builds) and `bad` (refused) that builds."""
    for _ in range(STEPS):
        mid = 0.5 * (good + bad)
        try:
            ok = bool(works(mid))
        except Exception:
            ok = False
        if ok:
            good = mid
        else:
            bad = mid
    return good


def _outside(points, exact):
    """How far the furthest point lies outside the solid `exact` (0 inside or on it)."""
    worst = 0.0
    step = max(1, len(points) // 400)
    for p in list(points)[::step]:
        v = V(*p)
        try:
            if exact.isInside(v, 1e-6, True):
                continue
        except Exception:
            pass
        worst = max(worst, exact.distToShape(Part.Vertex(v))[0])
    return worst


def _shown(stop, trouble, near, far):
    """What the overlay draws when the value goes from `near` (fits) to `far` in two moves."""
    stop.at(near, lambda v: trouble(v) is None)
    return stop.at(far, lambda v: trouble(v) is None)


def _report(label, limit, stop_value, raw, shown, short, step=None):
    _say(
        "%s: limit %.4f stop %.4f raw %.4f shown %.4f short %s%s"
        % (
            label,
            limit,
            stop_value,
            raw,
            shown,
            short or "-",
            "" if step is None else " (step builds to %.4f)" % step,
        )
    )
    return 1


def fillet_cases():
    from fission180 import blend, fillet_core, fillet_live, live_stop

    prism = Part.makeBox(20, 20, 40)
    tops = _names(prism, lambda e: abs(e.CenterOfMass.z - 40) < 1e-6, "Edge")
    bar = Part.makeBox(40, 10, 10)
    bar_tops = _names(
        bar,
        lambda e: abs(e.CenterOfMass.z - 10) < 1e-6 and abs(e.CenterOfMass.x - 20) < 1e-6,
        "Edge",
    )
    cyl = Part.makeCylinder(8, 20)
    rim = _names(
        cyl,
        lambda e: e.Curve.__class__.__name__ == "Circle" and e.CenterOfMass.z > 19.9,
        "Edge",
    )
    box = Part.makeBox(40, 30, 10)
    front = _names(
        box, lambda e: abs(e.CenterOfMass.y) < 1e-6 and abs(e.CenterOfMass.z - 10) < 1e-6, "Edge"
    )
    plate = Part.makeBox(60, 40, 5).fuse(
        [Part.makeCylinder(5, 10, V(15, 20, 5)), Part.makeCylinder(5, 10, V(35, 20, 5))]
    )
    plate = plate.removeSplitter()
    feet = _names(
        plate,
        lambda e: e.Curve.__class__.__name__ == "Circle" and abs(e.CenterOfMass.z - 5) < 1e-6,
        "Edge",
    )
    cases = [
        # (label, shape, edges, kind, size name, fits, far)
        (
            "fillet: a square prism's four top edges (Luca's)",
            prism,
            tops,
            "fillet",
            "radius",
            5.0,
            19.64,
        ),
        ("chamfer: a square prism's four top edges", prism, tops, "chamfer", "distance", 5.0, 19.0),
        ("fillet: a bar's two top edges", bar, bar_tops, "fillet", "radius", 2.0, 12.0),
        ("fillet: a cylinder's top circle", cyl, rim, "fillet", "radius", 2.0, 14.0),
        ("fillet: a box's front top edge", box, front, "fillet", "radius", 2.0, 40.0),
        # (inside corners: rounds that overlap between the bosses are built (9 mm builds:
        # `limit` is the size dragged to), so the picture follows: no stop before)
        ("fillet: two bosses' feet", plate, feet, "fillet", "radius", 1.0, 9.0),
    ]
    n = 0
    for label, shape, edges, kind, what, fits, far in cases:
        info = blend.ShapeInfo(shape)
        spec = fillet_core.default_spec(kind)

        def sized(value, spec=spec, what=what):
            out = copy.deepcopy(spec)
            out["sets"][0][what] = float(value)
            return out

        def works(value, info=info, edges=edges, kind=kind, what=what):
            row = fillet_core.new_set(kind)
            row[what] = float(value)
            blend.trial(kind, info, edges, row)
            return True

        limit = _limit(works, fits, far)
        exact = blend.trial(kind, info, edges, sized(limit)["sets"][0])
        picture = fillet_live.Picture(info, spec, [edges])
        stop = live_stop.Stop()
        drawn = _shown(stop, picture.trouble, sized(fits), sized(far))
        value = drawn["sets"][0][what]
        raw = _outside(picture.points(sized(far)), exact)
        shown = _outside(picture.points(drawn), exact)
        below = sized(max(fits, limit - 0.02))
        short = picture.trouble(below)
        n += _report(label, limit, value, raw, shown, short)
    return n


def press_pull_cases():
    from fission180 import live_shapes as ls
    from fission180 import live_stop
    from fission180 import presspull_core as ppc

    box = Part.makeBox(20, 10, 5)
    top = _names(box, lambda f: f.CenterOfMass.z > 4.9)
    boss = Part.makeBox(20, 20, 5).fuse(Part.makeCylinder(3, 5, V(10, 10, 5))).removeSplitter()
    wall = _names(boss, lambda f: f.Surface.__class__.__name__ == "Cylinder")
    hole = Part.makeBox(20, 20, 5).cut(Part.makeCylinder(3, 5, V(10, 10, 0)))
    hole_wall = _names(hole, lambda f: f.Surface.__class__.__name__ == "Cylinder")
    cases = [
        ("press pull: a box's top pushed through its bottom", box, top, -1.0, -9.0),
        ("press pull: a boss's wall pushed in past its axis", boss, wall, -1.0, -6.0),
        ("press pull: a hole's wall pulled in past its axis", hole, hole_wall, 1.0, 6.0),
    ]
    n = 0
    for label, shape, names, fits, far in cases:
        faces = [shape.getElement(x) for x in names]

        def works(d, shape=shape, faces=faces):
            return ppc.press_pull(shape, faces, d) is not None

        limit = _limit(works, fits, far)
        exact = ppc.press_pull(shape, faces, limit)
        picture = ls.OffsetPicture(shape, names)
        stop = live_stop.Stop()
        drawn = _shown(stop, picture.trouble, {"distance": fits}, {"distance": far})
        raw = _outside(picture.points_at({"distance": far})[0], exact)
        shown = _outside(picture.points_at(drawn)[0], exact)
        below = {"distance": limit - (0.02 if limit > 0 else -0.02)}
        n += _report(label, limit, drawn["distance"], raw, shown, picture.trouble(below))
    return n


def shell_cases():
    from fission180 import live_shapes as ls
    from fission180 import live_stop, shelling

    box = Part.makeBox(20, 10, 5)
    top = _names(box, lambda f: f.CenterOfMass.z > 4.9)
    cup = Part.makeCylinder(5, 20)
    cup_top = _names(cup, lambda f: f.CenterOfMass.z > 19.9)
    cases = [
        ("shell: a box's walls thicker than half of it", box, top, 1.0, 8.0),
        ("shell: a cylinder's wall thicker than its radius", cup, cup_top, 1.0, 9.0),
    ]
    n = 0
    for label, shape, names, fits, far in cases:

        def opts(t):
            return dict(shelling.default_options(), direction="inside", inside=t, outside=0.0)

        def works(t, shape=shape, names=names):
            shelling.trial(shape, names, opts(t))
            return True

        limit = _limit(works, fits, far)
        exact = shelling.trial(shape, names, opts(limit))
        picture = ls.ShellPicture(shape, names, "inside")
        stop = live_stop.Stop()
        drawn = _shown(stop, picture.trouble, opts(fits), opts(far))
        raw = _outside(picture.points_at(opts(far))[0], exact)
        shown = _outside(picture.points_at(drawn)[0], exact)
        n += _report(label, limit, drawn["inside"], raw, shown, picture.trouble(opts(limit - 0.02)))
    return n


def extrude_cases():
    """The taper's picture alone: the end of a 10 mm square drawn in (a negative taper: its
    outline moves towards what it encloses) by more than 5 mm turns inside out (its corners
    cross to the other side). What the overlay draws: no trouble() and within fits()."""
    from fission180 import live_shapes as ls
    from fission180 import live_stop

    square = Part.Face(
        Part.makePolygon([V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0), V(0, 0, 0)])
    )
    room = Part.makeBox(10, 10, 20)  # where the profile's extrusion can lie when drawn in
    picture = ls.ExtrudePicture([square], V(0, 0, 1))

    def ends(offset):
        return {"ends": [(0.0, 0.0), (20.0, offset)]}

    def trouble(values):
        return picture.trouble(values) or (None if picture.fits(values) else "past its reach")

    stop = live_stop.Stop()
    drawn = _shown(stop, trouble, ends(-1.0), ends(-16.78))
    raw = _outside(picture.points_at(ends(-16.78))[0], room)
    shown = _outside(picture.points_at(drawn)[0], room)
    return _report(
        "extrude: a taper narrower than the profile",
        -5.0,
        drawn["ends"][1][1],
        raw,
        shown,
        trouble(ends(-4.98)),
    )


def draft_cases():
    from fission180 import draft_live, drafting, live_stop

    box = Part.makeBox(20, 10, 10)
    sides = _names(box, lambda f: abs(f.normalAt(0, 0).z) < 0.1)
    front_back = _names(box, lambda f: abs(f.normalAt(0, 0).y) > 0.9)
    front = _names(box, lambda f: f.normalAt(0, 0).y < -0.9)
    cyl = Part.makeCylinder(5, 10)
    wall = _names(cyl, lambda f: f.Surface.__class__.__name__ == "Cylinder")
    apex = math.degrees(math.atan(5.0 / 10.0))  # (radius 5, height 10)
    cases = [
        ("draft: a box's four walls drawn in past its top", box, sides, 5.0, 60.0, None),
        (
            "draft: a box's front and back drawn in past each other",
            box,
            front_back,
            5.0,
            60.0,
            None,
        ),
        ("draft: a box's front drawn in past its back", box, front, 5.0, 85.0, None),
        ("draft: a cylinder drawn in to a point and past", cyl, wall, 5.0, 60.0, apex),
    ]
    n = 0
    for label, shape, names, fits, far, point in cases:

        def spec(angle):
            return {
                "type": "fixed",
                "pull": V(0, 0, 1),
                "sides": "one",
                "angle": float(angle),
                "angle2": float(angle),
                "plane": (V(0, 0, 0), V(0, 0, 1)),
                "curves": None,
                "sweeps": [],
            }

        def works(angle, shape=shape, names=names):
            result = drafting.draft_shape(shape, names, spec(angle))
            return result is not None and result.isValid()

        step = _limit(works, fits, far)
        limit = step if point is None else point
        # (at the point itself the draft is refused: the solid just before it)
        exact = drafting.draft_shape(shape, names, spec(limit if point is None else limit - 0.05))
        picture = draft_live.Picture(shape, names, spec(fits))
        stop = live_stop.Stop()
        drawn = _shown(stop, lambda v: picture.trouble(*v), (fits, None), (far, None))
        raw = _outside(picture.points_at(far)[0], exact)
        shown = _outside(picture.points_at(*drawn)[0], exact)
        short = picture.trouble(limit - 0.2)
        n += _report(label, limit, drawn[0], raw, shown, short, None if point is None else step)
    return n


def main():
    n = 0
    for part in (fillet_cases, press_pull_cases, shell_cases, extrude_cases, draft_cases):
        try:
            n += part()
        except Exception as exc:
            import traceback

            _say("ERROR %s: %s %s" % (part.__name__, exc, traceback.format_exc()))
    _say("done %d" % n)
