# SPDX-License-Identifier: LGPL-2.1-or-later
"""SURFACE tools on shapes the golden models do not have, in real FreeCAD without a window
(Fission180Tests/unit/test_surface_shapes_freecad.py runs it): a patch through curves that go
from rim to rim, a cone extended to its tip and past it, a ball and a ring thickened, a sweep
whose rail is longer or shorter than its path, and a bottle and a tray edited, saved and opened again.
Made with the same code as the dialogs and compared with sizes worked out here by hand.

Prints "surface shapes OK|BAD <what>" and "surface shapes done <n>"."""

import math
import os
import tempfile
import traceback

import FreeCAD as App
import Part

os.environ.setdefault("FISSION180_AI_NAMES", "off")

V = App.Vector
PI = math.pi
_state = {"n": 0}


def _print(ok, what):
    _state["n"] += 1
    print("surface shapes %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _near(what, got, want, tol):
    ok = got is not None and abs(got - want) <= tol
    _print(ok, "%s: %s (by hand %.4f)" % (what, got if got is None else round(got, 4), want))


def _call(tool, **args):
    """The step's id, or "" when Fission 180 refused it (the reason in _state["why"])."""
    from fission180.ai import headless
    from Fission180Tests.headless import runner

    result = headless.call(tool, args, _state["host"])
    _state["why"] = result["text"]
    return "" if result["is_error"] else (runner._ids_from(result) or "")


def _curves(*curves, **where):
    return _call(
        "create_curve_sketch",
        plane=where.get("plane", "XY"),
        offset=where.get("offset", 0),
        curves=list(curves),
    )


def _surface(kind, refs, refs2=None, refs3=None, more=None, **options):
    args = {"kind": kind, "refs": refs}
    if refs2:
        args["refs2"] = refs2
    if refs3:
        args["refs3"] = refs3
    if options:
        args["options"] = options
    args.update(more or {})
    return _call("surface", **args)


def _shape(ident):
    from fission180 import bodies

    obj = App.ActiveDocument.getObject(ident) if ident else None
    if obj is None:
        return None
    return bodies.global_shape(bodies.body_of(obj))


def _circle_at(z):
    return {"type": "circle", "at": {"axis": "z", "value": z}}


def _healthy(what, ident):
    broken = [
        o.Label for o in App.ActiveDocument.Objects if {"Invalid", "Error"} & set(o.State or [])
    ]
    shape = _shape(ident)
    _print(shape is not None and shape.isValid() and not broken, "%s: sound %s" % (what, broken))
    return shape


def _reopened():
    path = os.path.join(tempfile.mkdtemp(), "surface.FCStd")
    App.ActiveDocument.saveAs(path)
    App.closeDocument(App.ActiveDocument.Name)
    App.openDocument(path)
    App.ActiveDocument.recompute(None, True)


# -- Patch -----------------------------------------------------------------------------------------
def patch_through_arches():
    """A round rim (radius 10) and one or two arches over it: refused as broken before."""
    for rise in (2.0, 4.0, 9.0):
        App.newDocument()
        ball = (100 + rise**2) / (2 * rise)
        half = math.degrees(math.asin(10 / ball))
        arch = {"arc": [0, rise - ball, ball, 90 - half, 90 + half]}
        rim = _curves({"circle": [0, 0, 10]})
        one = _curves(arch, plane="XZ")
        made = _shape(_surface("patch", [{"sketch": rim}], [{"sketch": one}]))
        if made is None:
            _print(False, "patch under an arch %g high: %s" % (rise, _state["why"]))
            continue
        curve = App.ActiveDocument.getObject(one).Shape
        off = max(made.distToShape(Part.Vertex(p))[0] for p in curve.discretize(25))
        _near("patch under an arch %g high: off the arch" % rise, off, 0, 0.005)
        _print(made.isValid(), "...a sound face")
        if rise != 4.0:
            continue
        two = _curves(arch, plane="YZ")
        cap = _shape(_surface("patch", [{"sketch": rim}], [{"sketch": one}, {"sketch": two}]))
        # through two arches square to each other: the ball's cap, 2 pi R h = pi (r2 + h2)
        _near("patch under two arches: area", cap.Area if cap else None, PI * 116, 0.3)


# -- Extend ----------------------------------------------------------------------------------------
def cone_to_its_tip():
    """A cone leaning 20 degrees, 2.7206 mm of radius left at the top: 7.954 mm to its tip.
    12 mm more came out as a second skirt past it, 11 mm above the tip."""
    lean = math.radians(20)
    left = 10 - 20 * math.tan(lean)
    for distance, fits in ((7.9, True), (12.0, False)):
        App.newDocument()
        cone = _surface(
            "extrude", [{"sketch": _curves({"circle": [0, 0, 10]})}], distance=20, taper=-20
        )
        top = dict(_circle_at(20), count=1)
        made = _surface("extend", [{"step": cone, "edges": top}], distance=distance)
        if fits:
            end = left - distance * math.sin(lean)
            side = 20 / math.cos(lean) + distance
            shape = _shape(cone)
            _near("cone nearly to its tip: area", shape.Area, PI * (10 + end) * side, 1e-3)
        else:
            _print(not made and "tip" in _state["why"], "cone past its tip: %s" % _state["why"])


# -- Thicken ---------------------------------------------------------------------------------------
def balls_and_rings():
    """A whole ball's or ring's skin is one closed face: "cannot be thickened" before."""
    ball = _surface(
        "revolve",
        [{"sketch": _curves({"arc": [0, 0, 10, -90, 90]}, plane="XZ")}],
        [{"axis": "Z"}],
    )
    for thickness, way, cubes in (
        (2, "one_side", 12**3 - 10**3),
        (-2, "one_side", 10**3 - 8**3),
        (2, "symmetric", 11**3 - 9**3),
    ):
        made = _shape(_surface("thicken", [{"step": ball}], thickness=thickness, direction=way))
        _near(
            "hollow ball, %g mm %s" % (thickness, way),
            made.Volume if made else None,
            4 / 3.0 * PI * cubes,
            1e-3,
        )
    App.newDocument()
    ring = _surface(
        "revolve", [{"sketch": _curves({"circle": [20, 0, 5]}, plane="XZ")}], [{"axis": "Z"}]
    )
    made = _shape(_surface("thicken", [{"step": ring}], thickness=1))
    _near("hollow ring", made.Volume if made else None, 2 * PI * 20 * PI * (36 - 25), 1e-2)


# -- Sweep with a rail -----------------------------------------------------------------------------
BOW = (15**2 + 4**2) / 8.0  # radius of an arc 30 long that bows out 4
TURN = math.degrees(math.asin(15 / BOW))


def _belly(z):
    """The radius of the vase at z: its rail, 5 from the axis at both ends, 9 half way."""
    return 9 - BOW + math.sqrt(BOW**2 - (z - 15) ** 2)


def _flare(z):
    return 5 if z < 20 else 65 - math.sqrt(3600 - (z - 20) ** 2)


def _vase(rail, solid, height=30, scaling="scale", **more):
    App.newDocument()
    path = _curves({"line": [0, 0, 0, height]}, plane="XZ")
    side = _curves(*rail, plane="XZ")
    if not solid:
        ring = _curves({"circle": [0, 0, 5]})
        return _surface(
            "sweep",
            [{"sketch": ring}],
            [{"sketch": path}],
            [{"sketch": side}],
            type="rail",
            scaling=scaling,
            **more
        )
    ring = _call("create_sketch", plane="XY", geometry=[{"circle": [0, 0, 5]}])
    first = App.ActiveDocument.getObject(side).Shape.Edges[0]
    middle = first.valueAt(0.5 * (first.FirstParameter + first.LastParameter))
    return _call(
        "sweep",
        profile=ring,
        path={"sketch": path, "at": [0, height / 2.0]},
        rail={"sketch": side, "at": [middle.x, middle.z]},
        type="rail",
        scaling=scaling,
        **more
    )


def _off(shape, radius, top, places=(2, 7, 11, 15, 19, 24, 28)):
    worst = 0.0
    for z in places:
        if z < top:
            cut = shape.slice(V(0, 0, 1), z)
            got = cut[0].BoundBox.XLength / 2 if cut else 0.0
            worst = max(worst, abs(got - radius(z)))
    return worst


def vases_follow_their_rail():
    """A circle of radius 5 led up a straight path by a rail beside it: the part reaches the
    rail at every height. It was 0.1 mm off a gentle bow, and with a rail higher than the
    path the end leaned over: 45.8 mm high for 30."""
    bow = [{"arc": [9 - BOW, 15, BOW, -TURN, TURN]}]
    high = [{"line": [5, 0, 5, 20]}, {"arc": [65, 20, 60, 140, 180]}]  # it ends at z = 58.6
    low = [{"line": [5, 0, 11, 20]}]
    for solid in (False, True):
        kind = "solid" if solid else "surface"
        made = _shape(_vase(bow, solid))
        _near("%s vase, a bowed rail: off the rail" % kind, _off(made, _belly, 30), 0, 0.005)
        made = _shape(_vase(high, solid))
        _near("%s vase, a rail higher than the path: height" % kind, made.BoundBox.ZMax, 30, 1e-3)
        _near("...off the rail", _off(made, _flare, 30), 0, 0.01)
        made = _shape(_vase(low, solid))
        _near(
            "%s cone, a rail 20 high for a path of 30: height" % kind, made.BoundBox.ZMax, 20, 1e-3
        )
        _near("...off the rail", _off(made, lambda z: 5 + 0.3 * z, 20), 0, 0.01)
    slices = 2000
    volume = sum(PI * _belly((i + 0.5) * 30 / slices) ** 2 for i in range(slices)) * 30 / slices
    made = _shape(_vase(bow, True))
    _near("solid vase: volume", made.Volume, volume, 0.5)


def tube_round_a_bend_with_a_rail():
    """A quarter bend of radius 40, a straight rail from 60 to 70 beside it: at an angle the
    rail is r away from the bend's centre and the tube's radius is 5 (r - 40) / 20."""
    path = _curves({"arc": [0, 0, 40, 0, 90]}, plane="XZ")
    rail = _curves({"line": [60, 0, 0, 70]}, plane="XZ")
    ring = _curves({"circle": [40, 0, 5]})
    made = _shape(
        _surface("sweep", [{"sketch": ring}], [{"sketch": path}], [{"sketch": rail}], type="rail")
    )
    for angle in (10, 45, 80):
        t = math.radians(angle)
        r = 1 / (math.cos(t) / 60 + math.sin(t) / 70)
        cut = made.slice(V(-math.sin(t), 0, math.cos(t)), 0)
        _near(
            "tube round a bend at %d degrees" % angle,
            max(w.BoundBox.YLength for w in cut) / 2,
            5 * (r - 40) / 20,
            0.002,
        )


def where_a_shorter_rail_ends_it():
    """The solid Sweep's Extent row: a rail 20 high beside a path of 30. Perpendicular to Path
    ends at 20, the blue ball there; Full Extents goes to the path's end, the ball at 30."""
    from fission180 import sweep

    low = [{"line": [5, 0, 11, 20]}]
    cone = PI * 20 / 3 * (25 + 55 + 121)  # radius 5 at the bottom, 11 at the top, 20 high

    def ball(ident):
        profiles, path, rail, options = sweep.read(App.ActiveDocument.getObject(ident))
        plan = sweep.plan(profiles, path, options, rail)
        return plan.path.point_at(plan.path.length).z, options["rail_extent"]

    name = _vase(low, True)
    _near("Extent not said: volume of the cone", _shape(name).Volume, cone, 0.5)
    at, extent = ball(name)
    _near("...the ball where the sweep ends", at, 20, 1e-6)
    _print(extent == "perpendicular", "...read back as Perpendicular to Path: %s" % extent)
    name = _vase(low, True, rail_extent="full")
    shape = _healthy("Full Extents", name)
    _print(shape.BoundBox.ZMax > 29, "...it passes the rail's end: %.3f" % shape.BoundBox.ZMax)
    _near("...the ball at the path's end", ball(name)[0], 30, 1e-6)
    _reopened()
    at, extent = ball(name)
    _print(extent == "full" and abs(at - 30) < 1e-6, "...the same after saving and opening")
    step = App.ActiveDocument.getObject(name)
    sweep.update(step, options={"rail_extent": "perpendicular"})
    App.ActiveDocument.recompute()
    _near("...edited to Perpendicular to Path", _shape(name).Volume, cone, 0.5)


def at_any_share_of_the_path():
    """The ball dragged along the path stops anywhere: a rail beside a straight path was refused
    at some lengths (75, 90 and 95 % here) and built at the ones between."""
    low = [{"line": [5, 0, 11, 20]}]
    for solid in (True, False):
        refused, wrong = [], []
        for percent in range(5, 100, 5):
            height = 20 * percent / 100.0
            top = 5 + 0.3 * height
            name = _vase(low, solid, distance=percent / 100.0)
            step = App.ActiveDocument.getObject(name) if name else None
            if step is None or step.Shape.isNull():
                refused.append(percent)
            elif solid:
                hand = PI * height / 3 * (25 + 5 * top + top * top)
                if abs(step.Shape.Volume - hand) > 0.05:
                    wrong.append((percent, step.Shape.Volume, hand))
            else:
                hand = PI * (5 + top) * math.hypot(height, 0.3 * height)
                if abs(step.Shape.Area - hand) > 0.05:
                    wrong.append((percent, step.Shape.Area, hand))
        what = "solid" if solid else "surface"
        _print(not refused, "%s: built at every fifth percent, refused: %s" % (what, refused))
        _print(not wrong, "%s: each the cone of that height, wrong: %s" % (what, wrong))


def older_sweeps_keep_their_shape():
    """A design saved before the rail was met square opens as it was, and follows its rail
    when the step is edited."""
    from fission180 import surface, surface_core

    bow = [{"arc": [9 - BOW, 15, BOW, -TURN, TURN]}]
    name = _vase(bow, False)
    _kind, _refs, options = surface.read(App.ActiveDocument.getObject(name))
    _print(options.get("rail_square") is True, "a new surface sweep meets its rail square")
    read = surface_core.with_saved("sweep", {"type": "rail"})
    _print(read.get("rail_square") is False, "one saved without the choice does not")
    name = _vase(bow, True)
    solid = App.ActiveDocument.getObject(name)
    solid.FollowsRail = False
    App.ActiveDocument.recompute()
    _print(_off(_shape(name), _belly, 30) > 0.05, "an older solid sweep keeps its shape")


# -- edited, saved, opened again -------------------------------------------------------------------
def tray_edited():
    """Four walls, a floor with a hole, stitched, 2 mm thick inwards; width, height and hole
    changed; undone; the trim switched off and on; saved and opened; changed again."""

    def volume(w, h, r):
        return w * 40 * h - (w - 4) * 36 * (h - 2) - PI * r * r * 2

    _call("set_parameter", name="w", value=60)
    base = _call("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 60, 40], "name": "base"}])
    _call("set_sketch_dimension", sketch=base, constraint="base.width", expression="w")
    walls = _surface("extrude", [{"sketch": base}], distance=20)
    bottom = {"type": "line", "at": {"axis": "z", "value": 0}, "count": 4}
    floor = _surface("patch", [{"step": walls, "edges": bottom}])
    hole = _call(
        "create_sketch",
        plane="XY",
        offset=-5,
        geometry=[{"circle": [20, 20, 6], "name": "hole"}],
    )
    cutter = _surface("extrude", [{"sketch": hole}], distance=10)
    trim = _surface(
        "trim", [{"step": cutter}], more={"remove": [{"step": floor, "at": [20, 20, 0]}]}
    )
    skin = _surface("stitch", [{"step": walls}, {"step": floor}])
    tray = _surface("thicken", [{"step": skin}], thickness=2)

    def look(what, w, h, r):
        shape = _healthy(what, tray)
        _near("tray, " + what, shape.Volume if shape else None, volume(w, h, r), 1e-3)

    look("made", 60, 20, 6)
    _call("set_parameter", name="w", value=90)
    look("wider", 90, 20, 6)
    _call("edit_step", step=walls, set={"distance": 35})
    look("higher", 90, 35, 6)
    _call("undo")
    look("undone", 90, 20, 6)
    _call("set_sketch_dimension", sketch=hole, constraint="hole.diameter", value=20)
    look("a bigger hole", 90, 20, 10)
    _call("suppress_step", steps=[trim])
    _call("suppress_step", steps=[trim], suppress=False)
    look("the trim off and on", 90, 20, 10)
    _reopened()
    look("opened again", 90, 20, 10)
    _call("set_parameter", name="w", value=50)
    look("narrower", 50, 20, 10)
    _call("move_step", step=hole, before=walls)
    look("the hole's sketch first", 50, 20, 10)


def bottle_edited():
    """Foot and neck rings, a loft tangent to both, a bottom: stitched, 1.5 mm thick."""
    foot = _call("create_sketch", plane="XY", geometry=[{"circle": [0, 0, 20], "name": "foot"}])
    neck = _call(
        "create_sketch", plane="XY", offset=60, geometry=[{"circle": [0, 0, 8], "name": "neck"}]
    )
    low = _surface("extrude", [{"sketch": foot}], distance=30)
    high = _surface("extrude", [{"sketch": neck}], distance=15)
    middle = _surface(
        "loft",
        [{"step": low, "edges": _circle_at(30)}, {"step": high, "edges": _circle_at(60)}],
        start_condition="tangent",
        end_condition="tangent",
    )
    bottom = _surface("patch", [{"step": low, "edges": _circle_at(0)}])
    skin = _surface("stitch", [{"step": s} for s in (low, high, middle, bottom)])
    glass = _surface("thicken", [{"step": skin}], thickness=1.5)

    def look(what, wide, narrow):
        shape = _healthy("bottle, " + what, glass)
        for z, r in ((10, wide), (70, narrow)):
            rings = shape.slice(V(0, 0, 1), z) if shape else []
            got = sorted(w.BoundBox.XLength / 2 for w in rings)
            ok = len(got) == 2 and abs(got[1] - r) < 1e-3 and abs(got[1] - got[0] - 1.5) < 1e-3
            _print(ok, "...at z = %d: %s (by hand %g and %g)" % (z, got, r - 1.5, r))

    look("made", 20, 8)
    _call("set_sketch_dimension", sketch=foot, constraint="foot.diameter", value=50)
    look("a wider foot", 25, 8)
    _reopened()
    _call("set_sketch_dimension", sketch=neck, constraint="neck.diameter", value=24)
    look("opened again, a wider neck", 25, 12)


CASES = (
    patch_through_arches,
    cone_to_its_tip,
    balls_and_rings,
    vases_follow_their_rail,
    tube_round_a_bend_with_a_rail,
    where_a_shorter_rail_ends_it,
    at_any_share_of_the_path,
    older_sweeps_keep_their_shape,
    tray_edited,
    bottle_edited,
)


def main():
    from Fission180Tests.headless import runner

    _state["host"] = runner.Run(tempfile.mkdtemp()).host
    for case in CASES:
        App.newDocument()
        try:
            case()
        except Exception:
            _print(
                False,
                "%s: %s" % (case.__name__, traceback.format_exc()[-600:].replace("\n", " | ")),
            )
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("surface shapes done %d" % _state["n"], flush=True)
