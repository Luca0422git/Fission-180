# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft angles past what the faces can take, and the step that the Draft dialog, its limit
search, the AI's steps and the recompute must agree on. Real FreeCAD, no window; run by
Fission180Tests/unit/test_draft_past_point_freecad.py. Prints "[Fission 180] draft point check
ok|BAD <what>" for every check and "[Fission 180] draft point check done <n>" at the end.

  past the point   a round boss (cylinder r 5, 10 tall, fixed plane XY) drafted in past the
                   angle where its side closes to a point at the top (atan 0.5 = 26.565 deg):
                   OpenCASCADE built an hourglass (two cones meeting at a point) that
                   isValid() and check() accept, so the step, drafting.trial and the dialog's
                   limit search took it. Now refused with words the limit search knows, just
                   short of the point built (the frustum's volume by hand), FreeCAD's own
                   Draft in the document flagged (the preview refuses it), the dialog's search
                   stops where the live picture stops. The same for a hole drawn closed (a
                   negative angle), a boss on a plate (the hinge at the plate's top), Two Side
                   / Symmetric / a Parting Line plane through the cylinder's middle (each half
                   closes at 45 deg). Flat walls (a square boss's four walls past where its top
                   closes, a block's front and back past each other): OpenCASCADE refuses
                   them; checked to stay refused, just short built.
  no freeze        a cylinder drafted Symmetric about its middle: OpenCASCADE never came back
                   at 2.5, 3.5, 13, 27, 40 deg... (two mirrored cones met); built by halves now
                   (each well under a second; the unit test's time limit catches a hang)
  past the rim     a prism standing 1 mm from the rim of its base, its walls drafted out about
                   XY (the base's bottom) until its foot overhangs the rim: FreeCAD's Draft
                   refuses, Fission 180's own (slab by slab) builds it as Fusion does;
                   drafting.trial, the step and the limit search agree, and a part where
                   FreeCAD's Draft builds costs no extra build
  mended           the same part drafted where FreeCAD's Draft builds, then its base made
                   taller (the foot now past the rim): the step failed on recompute; now it
                   becomes Fission 180's own draft with the same name and label, the step on
                   it and an expression naming it still work; undo, redo, save and reopen
  turned far       a hexagonal prism drafted about YZ (the pull along X, 60 deg off four of its
                   sides): refused at 1 deg with why (not "try a smaller angle"), not a limit,
                   in drafting.trial and in the AI's step
"""

import math
import os
import tempfile
import time

import FreeCAD as App
import Part

V = App.Vector
_count = [0]
APEX = math.degrees(math.atan(0.5))  # cylinder r 5, 10 tall: the top closes at this angle


def _say(ok, what):
    _count[0] += 1
    print("[Fission 180] draft point check %s %s" % ("ok" if ok else "BAD", what), flush=True)
    return ok


def _close(a, b, rel=1e-6):
    return a is not None and b is not None and abs(a - b) <= rel * max(1.0, abs(b))


def _names(shape, pred):
    return ["Face%d" % i for i, f in enumerate(shape.Faces, 1) if pred(f)]


def _kind(face):
    return face.Surface.__class__.__name__


def _spec(angle, sides="one", angle2=None, plane=(V(0, 0, 0), V(0, 0, 1)), kind="fixed"):
    return {
        "type": kind,
        "pull": V(0, 0, 1),
        "sides": sides,
        "angle": float(angle),
        "angle2": float(angle if angle2 is None else angle2),
        "plane": plane,
        "curves": None,
        "sweeps": [],
    }


def _built(shape, names, spec):
    """(solid, None) or (None, the refusal)."""
    from fission180 import drafting

    try:
        return drafting.draft_shape(shape, names, spec), None
    except drafting.DraftError as exc:
        return None, str(exc)


def frustum(r_bottom, r_top, height):
    return math.pi * height / 3.0 * (r_bottom**2 + r_bottom * r_top + r_top**2)


def _limit_word(text):
    from fission180 import value_limits

    return value_limits.is_limit_error(text or "")


POINT_WORDS = "narrow to a point"  # (drafting.CLOSED)
TURN_WORDS = "would have to turn about"  # (drafting.TURNS_FAR)
RIM_WORDS = "would run past the chamfered or rounded rim"  # (drafting.RIM)
TRIANGLE_STEPS = [  # Luca's triangular prism on a D-shaped base (draft_fixed_plane_check)
    {
        "op": "sketch",
        "id": "s1",
        "plane": "XY",
        "geometry": [{"segments": [{"arc": [0, 0, 20, 0, 180]}, {"line": [-20, 0, 20, 0]}]}],
    },
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": 3},
    {
        "op": "sketch",
        "id": "s2",
        "plane": "XY",
        "offset": 3,
        "geometry": [{"polyline": [[-3, 14], [3, 14], [0, 20]]}],
    },
    {"op": "extrude", "id": "e2", "profile": "s2", "distance": 60},
]


def _past_point(shape):
    """drafting.past_point (None on code without it: its checks then fail)."""
    from fission180 import drafting

    check = getattr(drafting, "past_point", None)
    return check(shape) if check is not None else None


def _failed(obj):
    state = list(getattr(obj, "State", []))
    return "Invalid" in state or "Error" in state


def _mend(doc):
    from fission180 import timeline_ops

    mend = getattr(timeline_ops, "mend_drafts", None)
    return mend(doc) if mend is not None else False


# -- past the point --------------------------------------------------------------------------------
def point_cases():
    from fission180 import drafting

    cyl = Part.makeCylinder(5, 10)
    wall = _names(cyl, lambda f: _kind(f) == "Cylinder")
    near = 0.05
    for label, angle in (("just short of the point", APEX - near), ("past the point", APEX + near)):
        solid, why = _built(cyl, wall, _spec(angle))
        if angle < APEX:
            top = 5.0 - 10.0 * math.tan(math.radians(angle))
            _say(solid is not None, "cylinder %s (%.3f deg) builds: %s" % (label, angle, why))
            if solid is not None:
                _say(
                    _close(solid.Volume, frustum(5.0, top, 10.0), 1e-7),
                    "  its volume is the frustum's: %.6f %.6f"
                    % (solid.Volume, frustum(5.0, top, 10.0)),
                )
                _say(_past_point(solid) is None, "  no face through a point")
        else:
            _say(solid is None, "cylinder %s (%.3f deg) is refused" % (label, angle))
            _say(POINT_WORDS in (why or ""), "  with the point's words: %s" % why)
            _say(_limit_word(why), "  a limit the dialog holds the angle at")
    for angle in (30.0, 45.0, 60.0):
        solid, why = _built(cyl, wall, _spec(angle))
        _say(solid is None and _limit_word(why), "cylinder at %g deg refused: %s" % (angle, why))

    # FreeCAD's Draft in a document makes the hourglass: the check sees it (the preview, OK)
    doc = App.newDocument("DraftPastPointNative")
    try:
        from fission180.ai.ops.core import Builder

        import fission180.ai.ops  # noqa: F401

        b = Builder(doc)
        for step in (
            {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"circle": [0, 0, 5]}]},
            {"op": "extrude", "id": "e1", "profile": "s1", "distance": 10},
        ):
            b.run(step)
        doc.recompute()
        base = b.body.Tip
        xy = [o for o in b.body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
        names = _names(base.Shape, lambda f: _kind(f) == "Cylinder")
        options = dict(drafting.default_options(), angle=30.0)
        feature = drafting.make(b.body, base, (xy, ""), names, options)
        doc.recompute()
        _say(feature.TypeId == drafting.NATIVE, "the step is FreeCAD's Draft: %s" % feature.TypeId)
        hourglass = feature.Shape
        _say(
            hourglass.isValid() and _past_point(hourglass) is not None,
            "FreeCAD's Draft at 30 deg: a valid solid (OpenCASCADE's word) that the check flags",
        )
        try:
            drafting.trial(base.Shape, (xy, ""), names, options, base)
            _say(False, "drafting.trial at 30 deg refused")
        except drafting.DraftError as exc:
            _say(POINT_WORDS in str(exc), "drafting.trial at 30 deg refused: %s" % exc)
        drafting.remove(feature)  # (the AI's step works on the cylinder)
        doc.recompute()
        # the AI's step: refused with the same words
        from fission180.ai.ops.core import BuildError

        try:
            b.run(
                {
                    "op": "sf_draft",
                    "id": "d2",
                    "plane": "XY",
                    "faces": {"type": "cylinder", "count": 1},
                    "angle": 30,
                }
            )
            _say(False, "the AI's draft at 30 deg refused")
        except BuildError as exc:
            _say("narrow to a point" in str(exc), "the AI's draft at 30 deg refused: %s" % exc)
    finally:
        App.closeDocument(doc.Name)

    # the dialog's limit search (drafting.trial, value_limits) and the live picture agree
    search_vs_picture("cylinder boss", cyl, wall, 5.0, 60.0, APEX)

    hole = Part.makeBox(20, 20, 10).cut(Part.makeCylinder(3, 10, V(10, 10, 0)))
    hole_wall = _names(hole, lambda f: _kind(f) == "Cylinder")
    closes = -math.degrees(math.atan(0.3))  # radius 3 over 10: -16.699 deg
    solid, why = _built(hole, hole_wall, _spec(closes + 0.05))
    _say(solid is not None, "a hole drawn in just short of closing builds: %s" % why)
    solid, why = _built(hole, hole_wall, _spec(closes - 0.05))
    _say(POINT_WORDS in (why or ""), "a hole drawn in past closing is refused: %s" % why)
    solid, why = _built(hole, hole_wall, _spec(30.0))
    _say(solid is not None, "a hole opened out 30 deg builds (no point): %s" % why)

    plate = Part.makeBox(40, 40, 5).fuse(Part.makeCylinder(5, 10, V(20, 20, 5))).removeSplitter()
    boss = _names(plate, lambda f: _kind(f) == "Cylinder")
    top_plane = (V(0, 0, 5), V(0, 0, 1))
    solid, why = _built(plate, boss, _spec(APEX - 0.05, plane=top_plane))
    _say(solid is not None, "a boss on a plate (hinge on the plate) just short builds: %s" % why)
    if solid is not None:
        top = 5.0 - 10.0 * math.tan(math.radians(APEX - 0.05))
        expect = 40 * 40 * 5 + frustum(5.0, top, 10.0)
        _say(_close(solid.Volume, expect, 1e-7), "  volume %.6f %.6f" % (solid.Volume, expect))
    solid, why = _built(plate, boss, _spec(APEX + 0.05, plane=top_plane))
    _say(POINT_WORDS in (why or ""), "the boss on a plate past the point is refused: %s" % why)
    # hinge under the plate: the boss's foot is at 5, its top at 15: closes at atan(5 / 15)
    under = math.degrees(math.atan(5.0 / 15.0))
    solid, why = _built(plate, boss, _spec(under - 0.05))
    _say(solid is not None, "the boss with the hinge under the plate, just short: %s" % why)
    solid, why = _built(plate, boss, _spec(under + 0.05))
    _say(POINT_WORDS in (why or ""), "  past its point refused: %s" % why)
    return True


def sides_cases():
    """Two Side, Symmetric, a Parting Line plane through the cylinder's middle (z = 5): each
    half closes at 45 deg; the halves are drafted on their own (no freeze)."""
    cyl = Part.makeCylinder(5, 10)
    wall = _names(cyl, lambda f: _kind(f) == "Cylinder")
    middle = (V(0, 0, 5), V(0, 0, 1))
    for angle in (2.5, 3.5, 13.0, 27.0, 40.0):
        solid, why = _built(cyl, wall, _spec(angle, "symmetric", plane=middle))
        top = 5.0 - 5.0 * math.tan(math.radians(angle))
        ok = solid is not None and _close(solid.Volume, 2 * frustum(5.0, top, 5.0), 1e-7)
        _say(ok, "Symmetric %g deg about the middle builds (froze before): %s" % (angle, why))
        if solid is not None:
            _say(len(solid.Faces) == 4, "  top, bottom and two cones: %d faces" % len(solid.Faces))
    solid, why = _built(cyl, wall, _spec(40.0, "two", angle2=20.0, plane=middle))
    expect = frustum(5.0, 5.0 - 5.0 * math.tan(math.radians(40)), 5.0) + frustum(
        5.0, 5.0 - 5.0 * math.tan(math.radians(20)), 5.0
    )
    _say(solid is not None and _close(solid.Volume, expect, 1e-7), "Two Side 40 / 20: %s" % why)
    for label, spec in (
        ("Symmetric", _spec(46.0, "symmetric", plane=middle)),
        ("Two Side (angle 1)", _spec(50.0, "two", angle2=20.0, plane=middle)),
        ("Two Side (angle 2)", _spec(20.0, "two", angle2=50.0, plane=middle)),
        ("Parting Line plane, Two Side", _spec(50.0, "two", plane=middle, kind="parting")),
        ("Parting Line plane, One Side", _spec(50.0, "one", plane=middle, kind="parting")),
    ):
        solid, why = _built(cyl, wall, spec)
        _say(
            solid is None and _limit_word(why),
            "%s past the point refused as a limit: %s" % (label, why),
        )
    solid, why = _built(cyl, wall, _spec(44.9, "one", plane=middle, kind="parting"))
    _say(solid is not None, "Parting Line plane, One Side just short of the point: %s" % why)
    return True


def flat_cases():
    """Flat walls: OpenCASCADE refuses them past where they close (they stay refused)."""
    square = Part.makeBox(10, 10, 10)
    walls = _names(square, lambda f: abs(f.normalAt(0, 0).z) < 0.1)
    closes = math.degrees(math.atan(0.5))
    solid, why = _built(square, walls, _spec(closes - 0.1))
    _say(solid is not None, "a square boss's four walls just short of a point: %s" % why)
    for angle in (closes + 0.1, 30.0, 60.0):
        solid, why = _built(square, walls, _spec(angle))
        _say(
            solid is None and _limit_word(why),
            "a square boss's walls past its point (%.2f) refused: %s" % (angle, why),
        )
    block = Part.makeBox(20, 10, 10)
    front_back = _names(block, lambda f: abs(f.normalAt(0, 0).y) > 0.9)
    solid, why = _built(block, front_back, _spec(closes - 0.1))
    _say(solid is not None, "a block's front and back just short of meeting: %s" % why)
    solid, why = _built(block, front_back, _spec(closes + 0.1))
    _say(solid is None and _limit_word(why), "  drawn past each other refused: %s" % why)
    search_vs_picture("square boss", square, walls, 5.0, 60.0, closes)
    return True


def search_vs_picture(label, shape, names, fits, far, point):
    """The dialog's limit search (value_limits over drafting.trial: how the Draft dialog holds
    an angle) and where the live picture stops (draft_live, live_stop) agree."""
    from fission180 import draft_live, drafting, live_stop, value_limits

    doc = App.newDocument("DraftPastPointSearch")
    try:
        feature = doc.addObject("Part::Feature", "Part")
        feature.Shape = shape
        plane = doc.addObject("App::Plane", "XY")
        doc.recompute()
        options = drafting.default_options()

        def works(angle):
            drafting.trial(shape, (plane, ""), names, dict(options, angle=angle))
            return True

        limit, exact = value_limits.search(works, fits, far, value_limits.step_for("deg"))
        picture = draft_live.Picture(shape, names, _spec(fits))
        stop = live_stop.Stop()
        stop.at((fits, None), lambda v: picture.trouble(*v) is None)
        drawn = stop.at((far, None), lambda v: picture.trouble(*v) is None)
        shown = drawn[0]
        _say(
            exact and limit is not None and point - 0.1 - 1e-6 <= limit <= point,
            "%s: the dialog's search holds the angle at %s (the point %.3f)"
            % (label, limit, point),
        )
        _say(
            limit is not None and abs(shown - limit) <= 0.1 + live_stop.STEP + 1e-6,
            "%s: the live picture stops at %.3f, where the search holds it (%s)"
            % (label, shown, limit),
        )
    finally:
        App.closeDocument(doc.Name)


# -- past the rim: FreeCAD's Draft refuses, Fission 180's own builds ---------------------------
RIM_STEPS = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 40, 40]}]},
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": 5},
    {
        "op": "sketch",
        "id": "s2",
        "plane": "XY",
        "offset": 5,
        "geometry": [{"rect": [29, 15, 39, 25]}],
        "comment": "a 10 x 10 prism 1 mm from the base's rim at x = 40",
    },
    {"op": "extrude", "id": "e2", "profile": "s2", "distance": 10},
]


def rim_part():
    """(doc, builder, xy plane, wall names) of the prism near the rim."""
    from fission180.ai.ops.core import Builder

    import fission180.ai.ops  # noqa: F401

    doc = App.newDocument("DraftPastRim")
    b = Builder(doc)
    for step in RIM_STEPS:
        b.run(step)
    doc.recompute()
    xy = [o for o in b.body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
    walls = _names(
        b.body.Tip.Shape,
        lambda f: _kind(f) == "Plane" and abs(f.normalAt(0, 0).z) < 0.1 and f.BoundBox.ZMin > 4.9,
    )
    return doc, b, xy, walls


def prism_out(angle, foot=5.0, top=15.0, base=40 * 40 * 5.0):
    """The part with the prism's walls drafted out by -`angle` about z = 0: at height z its
    square is 10 + 2 z tan(angle) wide."""
    t = math.tan(math.radians(abs(angle)))

    def f(z):
        return 100.0 * z + 20.0 * t * z * z + 4.0 * t * t * z**3 / 3.0

    return base + f(top) - f(foot)


def rim_cases():
    from fission180 import drafting, value_limits

    doc, b, xy, walls = rim_part()
    try:
        base = b.body.Tip
        shape = base.Shape
        _say(len(walls) == 4, "the prism's four walls: %s" % walls)
        past = dict(drafting.default_options(), angle=-12.0)
        spec = drafting.build_spec((xy, ""), past, base)
        try:
            drafting.native_shape(shape, walls, spec)
            _say(False, "FreeCAD's Draft refuses the foot past the rim (-12 deg)")
        except drafting.DraftError as exc:
            _say(True, "FreeCAD's Draft refuses the foot past the rim (-12 deg): %s" % exc)
        try:
            solid = drafting.trial(shape, (xy, ""), walls, past, base)
        except drafting.DraftError as exc:
            solid = None
            _say(False, "drafting.trial builds the foot past the rim: %s" % exc)
        if solid is not None:
            _say(
                _close(solid.Volume, prism_out(-12.0), 1e-7),
                "drafting.trial builds it (Fission 180's own): volume %.6f %.6f"
                % (solid.Volume, prism_out(-12.0)),
            )
            _say(solid.BoundBox.XMax > 40.0 + 1e-6, "  the foot overhangs the rim")
        _say(
            drafting.needs_own_feature(past, shape, (xy, ""), walls),
            "the step is then Fission 180's own (no build asked)",
        )
        feature = drafting.make(b.body, base, (xy, ""), walls, past)
        doc.recompute()
        _say(
            drafting.is_own(feature) and feature.Shape.isValid(),
            "the step builds as Fission 180's own: %s %s" % (feature.TypeId, list(feature.State)),
        )
        _say(
            _close(feature.Shape.Volume, prism_out(-12.0), 1e-7),
            "  the step's volume: %.6f" % feature.Shape.Volume,
        )
        drafting.remove(feature)
        doc.recompute()

        # the limit search goes past the rim (FreeCAD's Draft refuses there)
        def works(angle):
            drafting.trial(shape, (xy, ""), walls, dict(past, angle=angle), base)
            return True

        rim = -math.degrees(math.atan(1.0 / 5.0))  # the foot reaches the rim: -11.31 deg
        limit, _exact = value_limits.search(works, -5.0, -30.0, 0.1)
        _say(
            limit is not None and limit <= -29.0,
            "the limit search goes on past the rim (%.2f deg) to %s" % (rim, limit),
        )

        # where FreeCAD's Draft builds, nothing more is built for the choice
        counted = _count_builds()
        try:
            fine = dict(past, angle=-5.0)
            drafting.forget()
            drafting.trial(shape, (xy, ""), walls, fine, base)
            trial_builds = counted["n"]
            own = drafting.needs_own_feature(fine, shape, (xy, ""), walls)
            choice_builds = counted["n"] - trial_builds
        finally:
            _count_builds(restore=True)
        _say(
            trial_builds == 1 and choice_builds == 0 and not own,
            "-5 deg (FreeCAD's Draft builds): one build in drafting.trial (%d), none to "
            "choose the step's kind (%d), FreeCAD's Draft" % (trial_builds, choice_builds),
        )
    finally:
        App.closeDocument(doc.Name)
    return True


_SAVED = {}


def _count_builds(restore=False):
    """Count drafting._occ_build calls (FreeCAD's Draft run in the throw-away document)."""
    from fission180 import drafting

    if restore:
        if "build" in _SAVED:
            drafting._occ_build = _SAVED.pop("build")
        return None
    counted = {"n": 0}
    original = drafting._occ_build
    _SAVED["build"] = original

    def build(*args, **kwargs):
        counted["n"] += 1
        return original(*args, **kwargs)

    drafting._occ_build = build
    return counted


def steep_part_cases():
    """The Draft speed scenario's part (draft_perf_parts.PART, ~180 faces, bosses standing on
    its top) with its 8 outer walls past the steepest angle that fits (12 deg): FreeCAD's
    Draft refuses, and Fission 180's own is not worth trying (no wall stands on a face a cut
    would part it from): refused at once, one build, no cutting and joining of the part (5 s
    a try, for every angle the limit search tried past the limit)."""
    from fission180 import drafting
    from Fission180Tests.gui import draft_perf_parts as parts

    doc = App.newDocument("DraftSteepPart")
    try:
        b = parts.build(doc, parts.PART)
        tip = b.body.Tip
        names = parts.outer_sides(tip.Shape)
        xy = [o for o in b.body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
        counted = _count_builds()
        cuts = {"n": 0}
        original = drafting._sliced

        def sliced(*args, **kwargs):
            cuts["n"] += 1
            return original(*args, **kwargs)

        try:
            drafting._sliced = sliced
            drafting.forget()
            start = time.perf_counter()
            try:
                drafting.trial(
                    tip.Shape, (xy, ""), names, dict(drafting.default_options(), angle=12.0), tip
                )
                why = ""
            except drafting.DraftError as exc:
                why = str(exc)
            seconds = time.perf_counter() - start
        finally:
            drafting._sliced = original
            _count_builds(restore=True)
        _say(_limit_word(why), "the part's walls at 12 deg refused as too steep: %s" % why)
        _say(
            counted["n"] == 1,
            "  one build of FreeCAD's Draft (%d), tried slab by slab %d time(s), %.2f s"
            % (counted["n"], cuts["n"], seconds),
        )
    finally:
        App.closeDocument(doc.Name)
    return True


def lip_cases():
    """Fission 180's own draft slab by slab, where it would be wrong: a hole (r 3, through a
    10 mm block) with a chamfered rim (0.8 mm), its wall drafted 5 deg about XY (the hole
    wider toward the top, past the chamfer: FreeCAD's Draft refuses). Cut at the chamfer's
    foot, the slab above (the chamfer, not drafted) kept the hole's old outline: a lip
    undercutting the drafted wall, a valid solid. Refused now (or, if built some day, the
    hole is the whole frustum: the chamfer gone)."""
    block = Part.makeBox(20, 20, 10).cut(Part.makeCylinder(3, 10, V(10, 10, 0)))
    rim = [
        e for e in block.Edges if e.Curve.__class__.__name__ == "Circle" and e.BoundBox.ZMin > 9.9
    ]
    block = block.makeChamfer(0.8, rim)
    wall = _names(block, lambda f: _kind(f) == "Cylinder")
    _say(len(wall) == 1, "a hole with a chamfered rim: its wall %s" % wall)
    angle = 5.0
    t = math.tan(math.radians(angle))
    solid, why = _built(block, wall, _spec(angle))
    if solid is None:
        _say(_limit_word(why), "drafted 5 deg past its chamfer: refused as too steep: %s" % why)
        _say(
            RIM_WORDS in (why or "") and wall[0] in (why or ""),
            "  saying why: the wall would run past its rim (and naming it)",
        )
    else:
        whole = 20 * 20 * 10 - frustum(3.0, 3.0 + 10.0 * t, 10.0)
        _say(
            _close(solid.Volume, whole, 1e-7),
            "drafted 5 deg past its chamfer: the whole frustum, no lip: %.4f %.4f"
            % (solid.Volume, whole),
        )
    # 1 deg: the wall meets the chamfer at z = 9.2 / (1 - tan 1) (the chamfer's cone r = z - 6.2)
    t = math.tan(math.radians(1.0))
    meet = 9.2 / (1.0 - t)
    hole = frustum(3.0, 3.0 + meet * t, meet) + frustum(3.0 + meet * t, 3.8, 10.0 - meet)
    solid, why = _built(block, wall, _spec(1.0))
    _say(
        solid is not None and _close(solid.Volume, 4000.0 - hole, 1e-7),
        "1 deg, short of the rim's edge: built, the chamfer trimmed by the wall (by hand) %s %s"
        % (solid and "%.6f" % solid.Volume, "%.6f" % (4000.0 - hole)),
    )
    return True


def runaway_cases():
    """Faces lying far off the pull turned far where OpenCASCADE builds it anyway: Luca's
    triangular prism with YZ as the fixed plane (the pull along X, 63 deg off its slanted
    sides), its front and right sides at 1 deg: the right side turned about where its plane
    meets YZ, its neighbours stretched to meet it: a wedge many times the part. Not a draft:
    refused with why. The same pick at 30 deg (a turn of 33 deg) is a draft and builds."""
    from fission180 import drafting
    from fission180.ai.ops.core import Builder

    import fission180.ai.ops  # noqa: F401

    doc = App.newDocument("DraftRunaway")
    try:
        b = Builder(doc)
        for step in TRIANGLE_STEPS:
            b.run(step)
        doc.recompute()
        tip = b.body.Tip
        shape = tip.Shape

        def plane_sides(test):
            return _names(
                shape, lambda f: _kind(f) == "Plane" and f.BoundBox.ZMin > 2.9 and test(f)
            )

        front = plane_sides(lambda f: f.normalAt(0, 0).y < -0.99)
        right = plane_sides(lambda f: f.normalAt(0, 0).x > 0.5)
        yz = [o for o in b.body.Origin.OriginFeatures if o.Role == "YZ_Plane"][0]
        for label, angle, flip in (("1 deg", 1.0, False), ("1 deg, the pull flipped", 1.0, True)):
            options = dict(
                drafting.default_options(), angle=angle, flip=flip, angle_mode="absolute"
            )
            try:
                solid = drafting.trial(shape, (yz, ""), front + right, options, tip)
                why = ""
            except drafting.DraftError as exc:
                solid, why = None, str(exc)
            _say(
                solid is None and TURN_WORDS in why,
                "the triangle's front and right sides about YZ, %s: refused with why: %s%s"
                % (label, why[:90], "" if solid is None else " (built %.1f)" % solid.Volume),
            )
        # (Angle Mode Relative, Fusion's default since: 1 deg from how each side stands)
        solid = drafting.trial(shape, (yz, ""), front + right, drafting.default_options(), tip)
        _say(
            solid.isValid() and abs(solid.Volume - shape.Volume) < 0.1 * shape.Volume,
            "the same in Relative builds, 1 deg from how the sides stand: %.1f (the part %.1f)"
            % (solid.Volume, shape.Volume),
        )
        options = dict(drafting.default_options(), angle=30.0, angle_mode="absolute")
        try:
            solid = drafting.trial(shape, (yz, ""), front + right, options, tip)
        except drafting.DraftError as exc:
            solid = None
            _say(False, "the same at 30 deg (a turn of 33 deg) builds: %s" % exc)
        if solid is not None:
            _say(
                solid.Volume < 3.0 * shape.Volume,
                "the same at 30 deg builds, in proportion: %.1f (the part %.1f)"
                % (solid.Volume, shape.Volume),
            )
    finally:
        App.closeDocument(doc.Name)
    pts = [
        V(10 * math.cos(math.radians(60 * k)), 10 * math.sin(math.radians(60 * k)), 0)
        for k in range(7)
    ]
    prism = Part.Face(Part.makePolygon(pts)).extrude(V(0, 0, 20))
    two = _names(prism, lambda f: f.normalAt(0, 0).x > 0.8)
    along_x = (V(0, 0, 0), V(1, 0, 0))

    def spec_x(angle):
        out = _spec(angle, plane=along_x)
        out["pull"] = V(1, 0, 0)
        return out

    solid, why = _built(prism, two, spec_x(1.0))
    _say(
        solid is None and TURN_WORDS in (why or ""),
        "a hexagonal prism's two sides 60 deg off X, 1 deg about YZ: refused (it built a solid "
        "50 times the prism): %s" % (why or (solid and solid.Volume)),
    )
    return True


# -- mended: a step of FreeCAD's Draft that an earlier change broke -------------------------------
MEND_STEPS = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 40, 40]}]},
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": 3},
    {"op": "sketch", "id": "s2", "plane": "XY", "geometry": [{"rect": [29, 15, 39, 25]}]},
    {"op": "extrude", "id": "e2", "profile": "s2", "distance": 15},
]


def mend_cases():
    """The prism stands in the base (sketched on XY, 15 tall, 1 mm from the rim), the base 3
    thick: drafted -12 deg about XY its foot (z = 3) moves out 0.64 mm, FreeCAD's Draft builds
    it. The base made 5 thick: the foot (z = 5) moves out 1.06 mm, past the rim."""
    from fission180 import drafting
    from fission180.ai.ops.core import Builder

    import fission180.ai.ops  # noqa: F401

    doc = App.newDocument("DraftMended")
    b = Builder(doc)
    for step in MEND_STEPS:
        b.run(step)
    doc.recompute()
    path = os.path.join(tempfile.mkdtemp(), "draft_mended.FCStd")
    try:
        doc.UndoMode = 1
        b.run(
            {
                "op": "sf_draft",
                "id": "Draft",
                "plane": "XY",
                "faces": {
                    "type": "plane",
                    "along": [0, 0, 1],
                    "at": {"axis": "z", "value": "max"},
                    "count": 4,
                },
                "angle": -12,
            }
        )
        draft = b.objects["Draft"]
        draft.Label = "Mould draft"
        _say(draft.TypeId == drafting.NATIVE, "made by FreeCAD's Draft: %s" % draft.TypeId)
        start = prism_out(-12.0, foot=3.0, base=40 * 40 * 3.0)
        _say(
            _close(draft.Shape.Volume, start, 1e-7),
            "its volume: %.6f %.6f" % (draft.Shape.Volume, start),
        )
        # a step on it: a boss on the drafted prism's top; an expression naming it
        b.run(
            {
                "op": "sketch",
                "id": "s3",
                "face": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1},
                "geometry": [{"circle": [34, 20, 2]}],
            }
        )
        b.run({"op": "extrude", "id": "e3", "profile": "s3", "distance": 3})
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "=Draft.Angle")
        doc.recompute()
        boss = math.pi * 4.0 * 3.0
        before = start + boss
        _say(
            _close(b.body.Shape.Volume, before, 1e-7),
            "with the boss on top: %.6f %.6f" % (b.body.Shape.Volume, before),
        )
        _say(abs(float(sheet.A1) + 12.0) < 1e-9, "the sheet reads the draft's angle: %s" % sheet.A1)

        # the base made thicker: the foot (now at z = 5) is past the rim
        e1 = b.objects["e1"]
        doc.openTransaction("Edit Extrude")
        e1.Length = 5.0
        doc.recompute()
        broken = _failed(draft) or not draft.Shape.isValid()
        _say(
            broken,
            "FreeCAD's Draft breaks on the thicker base: %s, valid %s"
            % (list(draft.State), draft.Shape.isValid()),
        )
        mended = _mend(doc)
        if mended:
            doc.recompute()
        doc.commitTransaction()
        new = doc.getObject("Draft")
        _say(mended and new is not None, "the step mended itself")
        if new is None:
            return False
        _say(drafting.is_own(new), "  now Fission 180's own draft: %s" % new.TypeId)
        _say(new.Name == "Draft", "  the same name: %s" % new.Name)
        _say(new.Label == "Mould draft", "  the same label: %s" % new.Label)
        _say(
            not _failed(new) and new.Shape.isValid(),
            "  it builds a valid solid: %s" % list(new.State),
        )
        after = prism_out(-12.0) + boss
        _say(
            _close(b.body.Shape.Volume, after, 1e-7),
            "  the part (foot overhanging the rim, boss on top): %.6f %.6f"
            % (b.body.Shape.Volume, after),
        )
        group = [o.Name for o in b.body.Group]
        _say(
            group.index("Draft") < group.index(b.objects["e3"].Name),
            "  in the same place in the timeline: %s" % group,
        )
        e3 = b.objects["e3"]
        _say(not _failed(e3), "  the boss on it builds: %s" % list(e3.State))
        _say(abs(float(sheet.A1) + 12.0) < 1e-9, "  the sheet still reads its angle: %s" % sheet.A1)
        _say(
            _mend(doc) is False,
            "  nothing more to mend",
        )

        doc.undo()
        doc.recompute()
        old = doc.getObject("Draft")
        _say(
            e1.Length.Value == 3.0 and old is not None and old.TypeId == drafting.NATIVE,
            "undo: the base as it was, FreeCAD's Draft again: %s %s"
            % (e1.Length, old.TypeId if old else None),
        )
        _say(
            old is not None and not _failed(old) and old.Label == "Mould draft",
            "  it builds: %s" % (list(old.State) if old else None),
        )
        _say(
            _close(b.body.Shape.Volume, before, 1e-7),
            "  the part as before: %.6f" % b.body.Shape.Volume,
        )
        doc.redo()
        doc.recompute()
        again = doc.getObject("Draft")
        _say(
            again is not None and drafting.is_own(again) and e1.Length.Value == 5.0,
            "redo: Fission 180's own draft on the thicker base again",
        )
        _say(
            _close(b.body.Shape.Volume, after, 1e-7),
            "  the part: %.6f" % b.body.Shape.Volume,
        )

        doc.saveAs(path)
        name = doc.Name
        App.closeDocument(name)
        doc = App.openDocument(path)
        doc.recompute()
        reopened = doc.getObject("Draft")
        body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][0]
        _say(
            reopened is not None and drafting.is_own(reopened) and not _failed(reopened),
            "saved and reopened: Fission 180's own draft builds",
        )
        _say(_close(body.Shape.Volume, after, 1e-7), "  the part: %.6f" % body.Shape.Volume)
        _say(
            abs(float(doc.getObject("Sheet").A1) + 12.0) < 1e-9,
            "  the sheet reads its angle",
        )
    finally:
        try:
            App.closeDocument(doc.Name)
        except Exception:
            pass
    return True


def mend_alone_cases():
    """The base changed in an undo step already closed when the recompute breaks the step (the
    property editor, a script): the mend is an undo step of its own, "Draft", right after the
    edit's. Ctrl+Z gives the broken step back, and it stays so (nothing is mended while Ctrl+Z
    has stepped back: before, the next recompute mended it again and the edit could not be
    undone); Ctrl+Z again takes the edit back; Ctrl+Y twice gives both back."""
    from fission180 import drafting, preview
    from fission180.ai.ops.core import Builder

    import fission180.ai.ops  # noqa: F401

    doc = App.newDocument("DraftMendedAlone")
    try:
        doc.UndoMode = 1
        b = Builder(doc)
        for step in MEND_STEPS:
            b.run(step)
        b.run(
            {
                "op": "sf_draft",
                "id": "Draft",
                "plane": "XY",
                "faces": {
                    "type": "plane",
                    "along": [0, 0, 1],
                    "at": {"axis": "z", "value": "max"},
                    "count": 4,
                },
                "angle": -12,
            }
        )
        doc.recompute()
        # the edit in an undo step of its own, closed before the recompute (the property
        # editor, a script): the recompute that breaks the step comes after it
        doc.openTransaction("Edit Length")
        doc.getObject("e1").Length = 5.0
        doc.commitTransaction()
        doc.recompute()
        mended = _mend(doc)
        if mended:
            doc.recompute()
        new = doc.getObject("Draft")
        _say(
            bool(mended) and new is not None and drafting.is_own(new),
            "no undo step open: mended all the same",
        )
        names = list(getattr(doc, "UndoNames", []))
        _say(names[:1] == ["Draft"], "  in an undo step of its own: %s" % names[:3])
        doc.undo()
        old = doc.getObject("Draft")
        _say(
            old is not None and old.TypeId == drafting.NATIVE,
            "  undone: FreeCAD's Draft again: %s" % (old.TypeId if old else None),
        )
        doc.recompute()
        again = _mend(doc)
        old = doc.getObject("Draft")
        _say(
            not again and old is not None and old.TypeId == drafting.NATIVE,
            "  and it stays undone after a recompute (nothing mended while Ctrl+Z stepped back)",
        )
        doc.undo()
        _say(
            doc.getObject("e1").Length.Value == 3.0,
            "  a second undo takes the edit back: the base %s" % doc.getObject("e1").Length,
        )
        doc.redo()
        doc.redo()
        new = doc.getObject("Draft")
        _say(
            new is not None and drafting.is_own(new) and doc.getObject("e1").Length.Value == 5.0,
            "  redo twice: the edit and the mend again",
        )
        # the base edited in its dialog: the steps after it wait, the Draft too, and OK computes and mends them
        doc.undo()
        doc.undo()
        doc.recompute()
        preview._HELD[doc.Name] = frozenset(("Draft",))
        doc.openTransaction("Edit Extrude")
        doc.getObject("e1").Length = 5.0
        done = preview.catch_up(doc)
        doc.commitTransaction()
        new = doc.getObject("Draft")
        _say(
            done and new is not None and drafting.is_own(new) and new.Shape.isValid() and not _failed(new),
            "the base edited in its dialog: OK mends the Draft",
        )
        _say(doc.UndoNames[:1] == ["Edit Extrude"], "  in the undo step of the edit: %s" % doc.UndoNames[:2])
    finally:
        App.closeDocument(doc.Name)
    return True


def shown_cases():
    """A step of FreeCAD's Draft that an earlier change breaks without a word and that
    Fission 180's own draft cannot build either: a boss (r 5, 10 tall) drafted 25 deg, then
    made 14 tall, so its side now closes to a point before its top (at 10.7). FreeCAD's Draft
    makes the hourglass and says "Up-to-date". Now the step shows its error (red, the reason
    in it) and passes the boss on undrafted, as a failed step does; Ctrl+Z gives it back."""
    from fission180 import drafting
    from fission180.ai.ops.core import Builder

    import fission180.ai.ops  # noqa: F401

    doc = App.newDocument("DraftShownBroken")
    try:
        doc.UndoMode = 1
        b = Builder(doc)
        for step in (
            {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"circle": [0, 0, 5]}]},
            {"op": "extrude", "id": "e1", "profile": "s1", "distance": 10},
            {
                "op": "sf_draft",
                "id": "Draft",
                "plane": "XY",
                "faces": {"type": "cylinder", "count": 1},
                "angle": 25,
            },
        ):
            b.run(step)
        doc.recompute()
        draft = doc.getObject("Draft")
        _say(draft.TypeId == drafting.NATIVE, "the boss's draft is FreeCAD's: %s" % draft.TypeId)
        doc.openTransaction("Edit Extrude")
        doc.getObject("e1").Length = 14.0
        doc.recompute()
        draft = doc.getObject("Draft")
        _say(
            not _failed(draft) and _past_point(draft.Shape) is not None,
            "made 14 tall: FreeCAD's Draft makes the hourglass and says %s" % list(draft.State),
        )
        changed = _mend(doc)
        if changed:
            doc.recompute()
        doc.commitTransaction()
        draft = doc.getObject("Draft")
        _say(
            bool(changed) and draft is not None and drafting.is_own(draft),
            "the step is switched to say so (same name)",
        )
        status = draft.getStatusString() if draft is not None else ""
        _say(
            draft is not None and _failed(draft) and POINT_WORDS in status,
            "  red in the timeline, with the reason: %s %s" % (list(draft.State), status[:80]),
        )
        whole = math.pi * 25.0 * 14.0
        _say(
            draft is not None and _close(draft.Shape.Volume, whole, 1e-7),
            "  the boss passed on undrafted: %.4f %.4f" % (draft.Shape.Volume, whole),
        )
        doc.undo()
        doc.recompute()
        draft = doc.getObject("Draft")
        _say(
            draft is not None
            and draft.TypeId == drafting.NATIVE
            and doc.getObject("e1").Length.Value == 10.0
            and not _failed(draft)
            and _past_point(draft.Shape) is None,
            "undo: 10 tall, FreeCAD's draft builds it again",
        )
    finally:
        App.closeDocument(doc.Name)
    return True


# -- turned far: a fixed plane the faces do not cross ---------------------------------------------
def turn_cases():
    from fission180 import drafting

    pts = [
        V(10 * math.cos(math.radians(60 * k)), 10 * math.sin(math.radians(60 * k)), 0)
        for k in range(7)
    ]
    prism = Part.Face(Part.makePolygon(pts)).extrude(V(0, 0, 20))
    doc = App.newDocument("DraftTurnedFar")
    try:
        holder = doc.addObject("Part::Feature", "Hex")
        holder.Shape = prism
        yz = doc.addObject("App::Plane", "YZ")
        yz.Placement = App.Placement(V(), App.Rotation(V(0, 1, 0), 90))  # its normal along X
        doc.recompute()
        sides = _names(prism, lambda f: abs(f.normalAt(0, 0).z) < 0.1)
        options = dict(drafting.default_options(), angle=1.0, angle_mode="absolute")
        try:
            drafting.trial(prism, (yz, ""), sides, options)
            why = ""
        except drafting.DraftError as exc:
            why = str(exc)
        _say(TURN_WORDS in why, "hexagonal prism about YZ at 1 deg: why: %s" % why)
        _say("60 degrees off the pull" in why, "  how far its faces lie off the pull")
        _say(not _limit_word(why), "  not a limit (no smaller angle helps)")
        _say(drafting.angle_free(why), "  the dialog shows no live picture for it")
        _say("smaller angle" not in why, "  it does not say to try a smaller angle")
    finally:
        App.closeDocument(doc.Name)
    # the AI's step says the same
    from fission180.ai.ops.core import Builder, BuildError

    import fission180.ai.ops  # noqa: F401

    doc = App.newDocument("DraftTurnedFarAI")
    try:
        b = Builder(doc)
        b.run(
            {
                "op": "sketch",
                "id": "s1",
                "plane": "XY",
                "geometry": [{"polyline": [[p.x, p.y] for p in pts[:-1]]}],
            }
        )
        b.run({"op": "extrude", "id": "e1", "profile": "s1", "distance": 20})
        try:
            b.run(
                {
                    "op": "sf_draft",
                    "id": "d1",
                    "plane": "YZ",
                    "faces": {"along": [0, 0, 1], "count": 6},
                    "angle": 1,
                }
            )
            text = ""
        except BuildError as exc:
            text = str(exc)
        _say(TURN_WORDS in text, "the AI's draft about YZ says why: %s" % text)
    finally:
        App.closeDocument(doc.Name)
    return True


def main():
    parts = (
        point_cases,
        sides_cases,
        flat_cases,
        rim_cases,
        steep_part_cases,
        lip_cases,
        runaway_cases,
        mend_cases,
        mend_alone_cases,
        shown_cases,
        turn_cases,
    )
    for part in parts:
        try:
            part()
        except Exception as exc:
            import traceback

            _say(False, "%s raised %s %s" % (part.__name__, exc, traceback.format_exc()))
    print("[Fission 180] draft point check done %d" % _count[0], flush=True)
