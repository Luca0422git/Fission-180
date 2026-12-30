# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does a solid reach into a body, told from triangles (fission180/reach_look.py), against OpenCASCADE's own
answer; and which bodies a step meets (extrude_bodies.Way), with the booleans it takes counted. Real FreeCAD, no
window; run by Fission180Tests/unit/test_reach_look_freecad.py. Prints "reach check BAD <what>" for every failed
check and "reach check done <n>" at the end."""

import math
import random
import re
import sys

import FreeCAD as App
import Part

from fission180 import extrude_bodies as eb
from fission180 import reach_look, shape_checks

V = App.Vector
_count, _failed = [0], [0]


def _print(ok, what):
    _count[0] += 1
    _failed[0] += not ok
    print("reach check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def plate():
    found = Part.makeBox(80, 50, 6)
    holes = [Part.makeCylinder(2.5, 6, V(8 + 9 * i, 8 + 11 * j, 0)) for i in range(8) for j in range(4)]
    return found.cut(Part.Compound(holes))


def coil():
    way = Part.makeHelix(6, 36, 9)
    ring = Part.Wire(Part.Circle(V(9, 0, 0), V(0, 1, 0), 1.2).toShape())
    return Part.Wire(way).makePipeShell([ring], True, True)


def bent():
    """A finished form's kind of body: free-form faces."""
    outline = Part.BSplineCurve()
    outline.interpolate([V(0, 0, 0), V(20, 5, 0), V(26, 22, 0), V(8, 30, 0), V(-8, 14, 0)], PeriodicFlag=True)
    low = Part.Wire(outline.toShape())
    high = low.copy()
    high.scale(0.6)
    high.translate(V(4, 5, 24))
    return Part.makeLoft([low, high], True)


BODIES = (("plate", plate), ("coil", coil), ("bent", bent), ("tube", lambda: Part.makeCylinder(13, 40).cut(Part.makeCylinder(11, 40))))
TOOLS = (
    ("box", lambda: Part.makeBox(14, 9, 60)),
    ("bar", lambda: Part.makeCylinder(3, 70)),
    ("ball", lambda: Part.makeSphere(5)),
    ("cone", lambda: Part.makeCone(1, 9, 30)),
    ("bent", bent),
)


def against_the_kernel():
    """At 25 places of each pair: never a yes, nor a "far apart", that the kernel does not give; the volume near its own."""
    dice = random.Random(7)
    told = {"met": 0, "apart": 0, "kernel": 0}
    for body_name, body in BODIES:
        body = body()
        room = body.BoundBox
        for tool_name, tool in TOOLS:
            tool = tool()
            wrong = []
            for _k in range(25):
                turn = App.Rotation(V(*(dice.uniform(-1, 1) for _ in range(3))), dice.choice((0, 0, 90, dice.uniform(0, 180))))
                at = V(*(dice.uniform(a - 8, b + 8) for a, b in ((room.XMin, room.XMax), (room.YMin, room.YMax), (room.ZMin, room.ZMax))))
                here = tool.copy()
                here.Placement = App.Placement(at, turn)
                least = max(1e-6, here.Volume * 1e-6)
                surely = reach_look.shared(body, here, least)
                about = reach_look.shared(body, here, least, True)
                apart = surely is None and about is None and reach_look.apart(body, here, eb._within)
                really = body.common(here).Volume
                if surely is not None and (surely <= least or really < surely):
                    wrong.append("surely %.4g at the least, the kernel says %.4g" % (surely, really))
                if about is not None and (really <= least or abs(about - really) > eb.ROUGHLY * about):
                    wrong.append("shares %.4g, the kernel says %.4g" % (about, really))
                if apart and (really > 0 or body.distToShape(here)[0] <= 0):
                    wrong.append("apart, the kernel says %.4g" % really)
                if tool_name == "bent":  # (fine triangles of a free-form new solid take longer than the boolean)
                    if surely is not None or about is not None or apart:
                        wrong.append("a free-form solid was not left to the kernel")
                else:
                    told["met" if surely is not None else "apart" if apart else "kernel"] += 1
            _print(not wrong, "%s and %s at 25 places: %s" % (body_name, tool_name, "; ".join(wrong[:3])))
    _print(told["met"] >= 130 and told["apart"] >= 150, "most are told without the kernel: %s" % told)
    _print(told["kernel"] <= 40, "at most a tenth of 400 is left to the kernel: %s" % told)


def the_hard_ones():
    """What triangles must not decide: solids that only touch, a pin in its hole, one inside the other."""
    block = Part.makeBox(20, 20, 20)
    pin, sleeve = Part.makeCylinder(5, 20), Part.makeCylinder(8, 20).cut(Part.makeCylinder(5, 20))
    for name, a, b in (
        ("boxes face to face", block, Part.makeBox(20, 20, 20, V(20, 0, 0))),
        ("a pin that fills its hole", sleeve, pin),
        ("a ball that touches a face", block, Part.makeSphere(5, V(10, 10, 25))),
    ):
        about = reach_look.shared(a, b, 1e-6)
        _print(about is None, "%s share nothing: %s" % (name, about))
        _print(not reach_look.apart(a, b, eb._within), "%s are not apart" % name)
    inside = Part.makeSphere(4, V(10, 10, 10))
    for name, a, b in (("a ball in a block", block, inside), ("a block round a ball", inside, block)):
        about = reach_look.shared(a, b, 1e-3, True)
        _print(about is not None and abs(about - inside.Volume) < 0.1 * inside.Volume, "%s: %s" % (name, about))
        _print(not reach_look.apart(a, b, eb._within), "%s is not apart" % name)
    hollow = block.cut(Part.makeSphere(8, V(10, 10, 10)))
    _print(reach_look.apart(hollow, inside, eb._within), "a ball loose in a hollow block is apart")
    _print(reach_look.shared(hollow, inside, 1e-6) is None, "and shares nothing with it")


class _Body:
    """Enough of a body for a Way."""

    def __init__(self, name):
        self.Name = self.Label = name


def _by_the_kernel(shape, tool):
    """(goes through, touches, shares any volume): each body's boolean, on copies without triangles. Through: more
    than a millionth of the new solid, or of the body where that is less and what they share is no rounding."""
    shape, tool = shape.copy(True, False), tool.copy(True, False)
    both = shape.common(tool)
    share = both.Volume
    through = share > max(eb.VOLUME_TOL, tool.Volume * 1e-6)
    if not through and share > max(eb.VOLUME_TOL, shape.Volume * 1e-6):
        through = 2.0 * share / both.Area > 1e-4
    return through, through or share > eb.VOLUME_TOL or eb._face_contact(shape, tool), share > eb.VOLUME_TOL


def _lists_of_the_kernel(candidates, tool):
    """(through, touching, any volume shared) as every body's boolean gives them."""
    told = [(body.Name, _by_the_kernel(shape, tool)) for body, shape in candidates]
    return tuple([name for name, answer in told if answer[k]] for k in range(3))


def many_bodies():
    """A long solid through a design of 48 bodies: the lists are the booleans' own, and nearly none is needed."""
    parts = [plate(), coil(), bent()]
    candidates = []
    for i in range(48):
        shape = parts[i % 3].copy()
        shape.Placement = App.Placement(V(0, 0, 45 * (i // 3)), App.Rotation(V(0, 0, 1), 7 * i))
        candidates.append((_Body("Body%d" % i), shape))
    slim, wide = Part.makeCylinder(2.5, 45 * 17, V(9, 0, -10)), Part.makeBox(12, 30, 45 * 17, V(-4, 3, -10))
    shape_checks._COMMONS[:] = []
    calls = [0]
    common = shape_checks.common_volume

    def counted(shape, tool):
        calls[0] += 1
        return common(shape, tool)

    for name, tool in (("a bar", slim), ("a beam", wide)):
        through, touching, sharing = _lists_of_the_kernel(candidates, tool)
        calls[0], shape_checks.common_volume = 0, counted
        try:
            way = eb.Way(candidates, tool, lists=2)
            found = eb.Names(way)
            _print(found[0] == through, "%s goes through %d bodies, not %d" % (name, len(through), len(found[0])))
            _print(calls[0] <= 5, "%s: %d booleans to know it, at most 5 of 48" % (name, calls[0]))
            _print(found[1] == touching, "%s touches %d bodies, not %d" % (name, len(touching), len(found[1])))
            spent = calls[0]
            found = eb.Names(way)[0], eb.Names(way)[1]
            _print(calls[0] == spent, "%s: asked again, nothing is worked out" % name)
            volumes = {met.body.Name: volume for met, volume in eb.Way(candidates, tool, lists=2).volumes(1e9)}
            _print(sorted(volumes) == sorted(sharing), "%s: the same bodies have a volume" % name)
        finally:
            shape_checks.common_volume = common


def _drawn(shape, how):
    """A copy of the shape as the 3D view may have left it: with rough triangles, with fine ones, with none."""
    import MeshPart

    shape = shape.copy(True, False)
    if how != "not at all":
        linear, angle = (6.0, 1.3) if how == "roughly" else (0.005, 0.1)
        MeshPart.meshFromShape(Shape=shape, LinearDeflection=linear, AngularDeflection=angle, Relative=False)
    return shape


def round_and_near():
    """Triangles lie inside a round face and outside a hollow one, by more the rougher it was drawn: a shallow cut,
    a touch, a pin in its hole, one inside the other give the list the booleans give, however the body is drawn."""
    turn = App.Rotation
    across = turn(V(0, 1, 0), 90)
    rod, ball = Part.makeCylinder(10, 40), Part.makeSphere(10)
    plate_with_hole = Part.makeBox(40, 40, 8, V(-20, -20, 0)).cut(Part.makeCylinder(6, 8))
    ring, cone = Part.makeTorus(20, 5), Part.makeCone(12, 6, 30)
    tube = Part.makeCylinder(13, 40).cut(Part.makeCylinder(11, 40))
    cases = []
    for degrees in (0, 4, 11, 45):
        turned = rod.copy()
        turned.Placement = App.Placement(V(), turn(V(0, 0, 1), degrees))
        for deep in (0.0005, 0.02, 0.0, -0.02, 0.3, 2.0):  # (0: it touches; less: beside it)
            tool = Part.makeBox(30, 60, 20, V(10 - deep, -30, 10))
            cases.append(("a rod turned %d, a flat tool %.4g deep" % (degrees, deep), turned, tool))
    for deep in (0.02, 0.0, -0.02, 1.0):
        cases.append(("a ball, a flat tool %.4g deep" % deep, ball, Part.makeBox(30, 60, 60, V(10 - deep, -30, -30))))
        cases.append(("a ring, a flat tool %.4g deep" % deep, ring, Part.makeBox(30, 90, 30, V(25 - deep, -45, -15))))
        cases.append(("a cone, a flat tool %.4g deep" % deep, cone, Part.makeBox(30, 60, 4, V(12 - deep, -30, 0))))
        cases.append(("a rod, a round tool %.4g deep" % deep, rod, Part.makeCylinder(3, 60, V(13 - deep, 0, -10))))
        crossing = Part.makeCylinder(3, 60)
        crossing.Placement = App.Placement(V(-30, 13 - deep, 20), across)
        cases.append(("a rod, a round tool across %.4g deep" % deep, rod, crossing))
        cases.append(("a long tool %.4g deep" % deep, rod, Part.makeBox(30, 60, 4000, V(10 - deep, -30, -2000))))
    for more in (-0.5, -0.02, -0.0005, 0.0, 0.0005, 0.02, 0.5):
        cases.append(("a pin %.4g wider than its hole" % (2 * more), plate_with_hole, Part.makeCylinder(6 + more, 20, V(0, 0, -5))))
        cases.append(("a pin %.4g wider than its tube" % (2 * more), tube, Part.makeCylinder(11 + more, 60, V(0, 0, -10))))
        cases.append(("a sleeve %.4g narrower than its rod" % (2 * more), rod, Part.makeCylinder(16, 20).cut(Part.makeCylinder(10 - more, 20))))
    cases += [
        ("a body inside the tool", Part.makeSphere(4), Part.makeBox(20, 20, 20, V(-10, -10, -10))),
        ("a tube inside the tool", tube, Part.makeCylinder(20, 60, V(0, 0, -10))),
        ("a tool inside a body", ball, Part.makeSphere(3, V(1, 0, 0))),
        ("a small tool inside a body, near its skin", ball, Part.makeSphere(1, V(8.9, 0, 0))),
        ("a tool loose in a hollow body", ball.cut(Part.makeSphere(8)), Part.makeSphere(6)),
        ("a tool that fills a hollow body", ball.cut(Part.makeSphere(8)), Part.makeSphere(8)),
        ("a body loose in a hollow tool", Part.makeSphere(6), ball.cut(Part.makeSphere(8))),
        ("a thin sheet cut across", Part.makeCylinder(30, 0.3), Part.makeCylinder(5, 20, V(9, 0, -10))),
        ("a thin round wall cut across", Part.makeCylinder(20, 30).cut(Part.makeCylinder(19.8, 30)), Part.makeBox(9, 9, 9, V(15, 0, 5))),
    ]
    look = [0, 0, 0]
    for name, body, tool in cases:
        want = _by_the_kernel(body, tool)[:2]
        for how in ("roughly", "finely", "not at all"):
            here = _drawn(body, how)
            shape_checks._COMMONS[:] = []
            least = max(eb.VOLUME_TOL, tool.Volume * 1e-6)
            surely = reach_look.shared(here, tool, least) is not None
            far = reach_look.apart(here, tool, eb._within)
            look[0 if surely else 1 if far else 2] += 1
            if surely:
                _print(want[0], "%s, drawn %s: the triangles say surely in" % (name, how))
            if far:
                _print(want == (False, False), "%s, drawn %s: the triangles say surely apart" % (name, how))
            names = eb.Names(eb.Way([(_Body("It"), here)], tool.copy(), lists=2))
            got = names[0] == ["It"], names[1] == ["It"]
            _print(got == want, "%s, drawn %s: (through, touches) %s, the booleans say %s" % (name, how, got, want))
    print("reach check told in, apart, left to the kernel: %s of %d" % (look, 3 * len(cases)), flush=True)


def a_coil_against_a_wall():
    """Which points of a coil's middle line lie in a body: as the kernel says it, asked for a few points only. (Lying
    against a wall, all are too near for the triangles: each cost a question, again for every value typed.)"""
    from fission180 import coil

    count, kernel = [0], coil._in

    def counted(shape, point):
        count[0] += 1
        return kernel(shape, point)

    room = Part.makeBox(40, 40, 20, V(-20, -20, 0)).cut(Part.makeCylinder(10.3, 16, V(0, 0, 2)))
    round_ways = [2 * math.pi * i / 24.0 for i in range(121)]
    for name, radius, bottom, most in (
        ("against the wall", 10.0, 3.0, 1),
        ("in the middle of the room", 5.0, 4.0, 1),
        ("half a wire deep in the wall", 10.4, 3.0, 1),
        ("all in the wall", 14.0, 3.0, 1),
        ("on the wall's face", 10.3, 3.0, 121),
        ("out of the room, over its edge", 11.0, 15.0, 121),
    ):
        points = [V(radius * math.cos(a), radius * math.sin(a), bottom + 0.3 * a) for a in round_ways]
        line = Part.makePolygon(points)
        want = sum(1 for p in points if room.isInside(p, 1e-6, True))
        for how in ("roughly", "finely", "not at all"):
            count[0], coil._in = 0, counted
            try:
                inside, gap = coil._points_in(_drawn(room, how), points, line)
            finally:
                coil._in = kernel
            _print(inside == want, "a coil %s, drawn %s: %d points in, not %d" % (name, how, inside, want))
            _print(gap is None or abs(gap - room.distToShape(line)[0]) < 1e-9, "a coil %s: its distance" % name)
            _print(count[0] <= most, "a coil %s, drawn %s: %d asked, at most %d" % (name, how, count[0], most))


def a_small_washer():
    """A thin washer in the way of a cut of a metre: all of it is less than a millionth of what the cut takes, and it
    stayed whole without a word. A body that is only touched, or as deep as a rounding, still does not count."""
    long = Part.makeBox(40, 40, 1000, V(-20, -20, -500))
    washer = Part.makeCylinder(1.5, 0.3).cut(Part.makeCylinder(0.8, 0.3))
    least = long.Volume * eb.SLIVER
    _print(washer.Volume < least, "the washer (%.3g) is less than a millionth of the cut (%.3g)" % (washer.Volume, least))
    beside = Part.makeBox(30, 30, 0.3)
    for name, body, want in (
        ("the washer in it", washer, True),
        ("half of the washer in it", washer.translated(V(20, 0, 0)), True),
        ("the washer against it", washer.translated(V(21.5, 0, 0)), False),
        ("the washer beside it", washer.translated(V(22, 0, 0)), False),
        ("the washer a rounding deep in it", washer.translated(V(21.5 - 2e-5, 0, 0)), False),
        ("a sheet against it", beside.translated(V(20, -15, 0)), False),
        ("a sheet a rounding deep in it", beside.translated(V(20 - 5e-5, -15, 0)), False),
        ("a sheet a hundredth deep in it", beside.translated(V(20 - 0.01, -15, 0)), True),
        ("a big block a rounding deep in it", Part.makeBox(90, 90, 900, V(20 - 5e-5, -45, -450)), True),  # (as ever)
        ("a big block against it", Part.makeBox(90, 90, 900, V(20, -45, -450)), False),
    ):
        for how in ("roughly", "finely", "not at all"):
            shape_checks._COMMONS[:] = []
            found = eb.Names(eb.Way([(_Body("It"), _drawn(body, how))], long.copy(), lists=2))
            _print((found[0] == ["It"]) == want, "%s, drawn %s: cut %s" % (name, how, found[0] == ["It"]))
            again = eb.Names(eb.Way([(_Body("It"), _drawn(body, how))], long.copy(), lists=2))
            again[1]  # (asked the other way round: whether it is touched comes first)
            _print((again[0] == ["It"]) == want, "%s, drawn %s: the same after the other list" % (name, how))


class _Measured:
    """How often a step in another body measures a whole body to tell whether its cut reaches it."""

    def __enter__(self):
        self.whole, self.was = 0, shape_checks.volume

        def volume(*args, **named):
            self.whole += sys._getframe(1).f_code.co_name == "_cut_or_kept"
            return self.was(*args, **named)

        shape_checks.volume = volume
        return self

    def __exit__(self, *_exc):
        shape_checks.volume = self.was


def a_washer_is_cut():
    """The same with a real Extrude: the block's cut of a metre takes its half of the washer above the block."""
    from fission180 import bodies, extrude

    doc = App.newDocument("washer")
    try:
        made = []
        for name, shape in (
            ("Block", Part.makeBox(60, 60, 10, V(-30, -30, 0))),
            ("Washer", Part.makeCylinder(1.5, 0.3, V(20, 0, 100)).cut(Part.makeCylinder(0.8, 0.3, V(20, 0, 100)))),
            ("Beside", Part.makeBox(30, 10, 0.3, V(20, 5, 200))),
            ("Bar", Part.makeBox(40, 10, 30, V(0, 5, 300))),
        ):
            body = doc.addObject("PartDesign::Body", name)
            held = doc.addObject("Part::Feature", name + "Shape")
            held.Shape = shape
            body.BaseFeature = held
            made.append((body, shape.Volume))
        doc.recompute()
        block, washer, beside, bar = made
        sketch = block[0].newObject("Sketcher::SketchObject", "Sketch")
        corners = [V(-20, -20, 0), V(20, -20, 0), V(20, 20, 0), V(-20, 20, 0)]
        for i in range(4):
            sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]), False)
        doc.recompute()
        options = {"operation": "cut", "direction": "symmetric", "measurement": "whole", "distance": 1000.0}
        options["bodies"] = "auto"  # (what the dialog and the AI ask for; without it only the block is cut)
        extrude.make(block[0], sketch, options)
        doc.recompute()
        _print(abs(block[0].Shape.Volume - (block[1] - 16000.0)) < 1e-3, "the block is cut: %.6g" % block[0].Shape.Volume)
        _print(abs(washer[0].Shape.Volume - washer[1] / 2.0) < 1e-4, "half the washer is left: %.4g" % washer[0].Shape.Volume)
        _print(abs(bar[0].Shape.Volume - bar[1] / 2.0) < 1e-6, "half the bar is left: %.6g" % bar[0].Shape.Volume)
        _print(abs(beside[0].Shape.Volume - beside[1]) < 1e-9, "the sheet against it is whole: %.6g" % beside[0].Shape.Volume)
        # Moved out of the way, a body stays as it was and its step says so: flat, round and free-form ones.
        note = lambda body: str(getattr(body.Tip, eb.WARNING, ""))
        _print(not any(note(body) for body, _volume in (washer, bar)), "cut: nothing to say")
        for k, shape in enumerate((Part.makeBox(5, 5, 5), Part.makeSphere(4), Part.makeSphere(4).toNurbs())):
            bar[0].BaseFeature.Shape = bodies.baked(shape.translated(V(100, 0, 300)))
            doc.recompute()
            _print("no longer reaches" in note(bar[0]), "beside the cut, body %d: %r" % (k, note(bar[0])))
            bar[0].BaseFeature.Shape = bodies.baked(shape.translated(V(18, 0, 300)))
            doc.recompute()
            _print(not note(bar[0]), "in the cut again, body %d: %r" % (k, note(bar[0])))
        # A notch too shallow for the triangles to tell: the volume shared says that the cut reaches the body. By
        # the rule before (the triangles alone) it was measured whole, twice: the same count has to show that.
        shares = eb._shares
        for rule, wanted in ((lambda shape, tool: eb._about_shared(shape, tool, eb.VOLUME_TOL) is not None, 2), (shares, 0)):
            bar[0].BaseFeature.Shape = Part.makeBox(40, 60, 5, V(20 - 0.01, -30, 300))
            eb._shares = rule
            try:
                with _Measured() as measured:
                    doc.recompute()
            finally:
                eb._shares = shares
            left = bar[0].Shape.Volume
            _print(abs(left - (12000.0 - 0.01 * 40 * 5)) < 1e-6, "a shallow notch: %.9g" % left)
            _print(not note(bar[0]), "the cut reaches it: %r" % note(bar[0]))
            _print(measured.whole == wanted, "measured whole for that %d times, expected %d" % (measured.whole, wanted))
    finally:
        App.closeDocument(doc.Name)


def an_edited_step():
    """An edited step's dialog starts from its saved bodies and asks about the others a few at a time
    (extrude_bodies.Saved); what it left out is what every body's boolean says."""
    row = [(_Body("B%d" % i), Part.makeBox(8, 8, 8, V(10 * i, 0, 0))) for i in range(12)]
    row += [(_Body("Touched%d" % i), Part.makeBox(8, 8, 8, V(10 * i, 8, 0))) for i in range(12)]
    row += [(_Body("Over"), Part.makeBox(8, 8, 8, V(0, 0, 20)))]
    tool = Part.makeBox(118, 6, 4, V(0, 2, 2))
    through, touching, _sharing = _lists_of_the_kernel(row, tool)
    calls, kernel = [0], shape_checks.common_volume

    def counted(a, b):
        calls[0] += 1
        return kernel(a, b)

    for operation, all_of_them in (("cut", through), ("join", touching)):
        for kept in (all_of_them[:3], all_of_them[2:], all_of_them, []):
            names = eb.Names(eb.Way(row, tool, lists=2))
            saved = eb.Saved(names, operation, kept)
            calls[0], shape_checks.common_volume = 0, counted
            try:
                listed = saved.listed()
                first = calls[0]
                rounds = 0
                while not saved.advance(0.0):
                    rounds += 1
            finally:
                shape_checks.common_volume = kernel
            what = "%s with %d of %d kept" % (operation, len(kept), len(all_of_them))
            _print(first == 0 and set(kept) <= set(listed), "%s: opens without a boolean (%d)" % (what, first))
            _print(rounds >= min(1, len(all_of_them) - len(kept) - 1), "%s: one after the other" % what)
            _print(saved.listed() == all_of_them, "%s: told %s" % (what, saved.listed()))
            out = saved.left_out()
            _print(out == set(all_of_them) - set(kept), "%s: left out %s" % (what, sorted(out)))
            _print(names[operation == "join"] == all_of_them, "%s: the lists stay" % what)
    # a body whose boolean may take seconds is left for when the answer is needed
    body = coil()
    pin = Part.makeCylinder(0.4, 3, V(9, 0.01, 0), V(0, -1, 0))  # (0.01 mm into it)
    names = eb.Names(eb.Way([(_Body("Coil"), body)], pin, lists=2))
    saved = eb.Saved(names, "cut", [])
    saved.HARD_POLES = 1
    calls[0], shape_checks.common_volume = 0, counted
    try:
        _print(saved.advance(1.0) and calls[0] == 0, "a free-form body: not asked while the dialog opens")
        out = saved.left_out()
    finally:
        shape_checks.common_volume = kernel
    _print(out == {"Coil"} == set(_lists_of_the_kernel([(_Body("Coil"), body)], pin)[0]), "but told: %s" % out)


def the_only_step():
    """The only Extrude of a design, edited: no body is there before it. (The dialog refused every new value.)"""
    from fission180 import extrude

    doc = App.newDocument("only")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        corners = [V(0, 0, 0), V(20, 0, 0), V(20, 10, 0), V(0, 10, 0)]
        for i in range(4):
            sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]), False)
        doc.recompute()
        step = extrude.make(body, sketch, {"operation": "new_body", "distance": 10.0})
        doc.recompute()
        profiles, options = extrude.read(step)
        for name, way in (
            ("an Extrude", eb.in_the_way(profiles, dict(options, distance=12.0), lead=step)),
            ("a solid that cannot be built", eb.bodies_in_way(doc, Part.Shape(), step)),
            ("a Revolve's solid", eb.bodies_in_way(doc, Part.makeBox(5, 5, 5), step)),
        ):
            for operation in ("join", "cut", "intersect"):
                saved = eb.Saved(eb.Names(way), operation, [body.Name])
                got = saved.advance(1.0), saved.listed(), saved.left_out()
                _print(got == (True, [], set()), "%s, the only step, %s: %s" % (name, operation, got))
    finally:
        App.closeDocument(doc.Name)


def spelled(shape, first):
    """{element: its name written out}: without the running numbers of the design's table of texts, and the objects
    counted from the design's first (`first`: its number)."""
    table = shape.Hasher

    def text(name, deep=0):
        if deep > 40:
            return name
        name = re.sub("#([0-9a-f]+)(?::[0-9a-f]+)?", lambda m: "<%s>" % text(table.getID(int(m.group(1), 16)).Data, deep + 1), name)
        return re.sub(":H(-?)([0-9a-f]+)", lambda m: ":H%s(%d)" % (m.group(1), int(m.group(2), 16) - first), name)

    return {element: text(name) for name, element in shape.ElementMap.items()}


def a_cut_ahead():
    """A hole through three more bodies: the cuts a dialog works out before the steps are there are the ones the steps
    make themselves, face for face and name for name; a body that changed meanwhile is cut as it is now."""
    from fission180 import hole, hole_bodies, piecewise

    kinds = [Part.makeBox(40, 40, 8), Part.makeSphere(12), bent()]
    plain = eb._cut_or_kept
    cuts = [0]

    @piecewise.in_pieces
    def counted(*args):
        cuts[0] += 1
        return (yield from plain.pieces(*args))

    def drilled(ahead, changed=False):
        doc = App.newDocument("ahead")
        try:
            made = []
            for k, shape in enumerate([Part.makeBox(40, 40, 10)] + kinds):
                held = doc.addObject("Part::Feature", "Held")
                held.Shape = shape.translated(V(-20 if shape.isPartner(kinds[0]) or not k else 0, -20 if not k else 0, -40.0 * k))
                body = doc.addObject("PartDesign::Body", "Body")
                body.BaseFeature = held
                made.append(body)
            doc.recompute()
            home, others = made[0], made[1:]
            top = max(range(6), key=lambda i: home.Shape.Faces[i].CenterOfMass.z)
            step = hole.make_single(home, home.Tip, "Face%d" % (top + 1), V(3, 4, 10), {"diameter": 5.0, "extent": "all"})
            doc.recompute()
            if ahead:
                for body in others:
                    eb.work_ahead(step, body)
            if changed:
                others[0].BaseFeature.Shape = Part.makeBox(40, 40, 3, V(-20, 0, -40))
                doc.recompute()
            before = cuts[0]
            hole_bodies.cut(step, others)
            doc.recompute()
            eb.forget_ahead()
            shapes = [body.Tip.Shape for body in others]
            named = [(x.exportBrepToString(), spelled(x, doc.Objects[0].ID)) for x in shapes]
            return cuts[0] - before, named, [x.Volume for x in shapes]
        finally:
            App.closeDocument(doc.Name)

    eb._cut_or_kept = counted
    try:
        for changed in (False, True):
            word = "one body changed meanwhile" if changed else "as they were"
            took, now, volumes = drilled(False, changed)
            again, ahead, _volumes = drilled(True, changed)
            _print((took, again) == (3, int(changed)), "%s: %d cuts by the steps, %d with the ahead ones" % (word, took, again))
            _print([a[0] for a in now] == [a[0] for a in ahead], "%s: the same shapes" % word)
            _print([a[1] for a in now] == [a[1] for a in ahead] and all(a[1] for a in now), "%s: the same names: %d" % (word, sum(len(a[1]) for a in now)))
            whole = 40.0 * 40.0 * (3 if changed else 8)
            _print(abs(volumes[0] - (whole - math.pi * 6.25 * (3 if changed else 8))) < 1e-6, "%s: %.6g" % (word, volumes[0]))
    finally:
        eb._cut_or_kept = plain
        eb.forget_ahead()


def points():
    """How many points of a coil's middle lie in a body: as the kernel counts them."""
    line = [V(9 * math.cos(k / 6.0), 9 * math.sin(k / 6.0), k / 4.0) for k in range(120)]
    for name, body in BODIES:
        body = body()
        want = sum(1 for p in line if body.isInside(p, 1e-6, True))
        asked = [0]

        def inside(solid, p):
            asked[0] += 1
            return solid.isInside(p, 1e-6, True)

        got = reach_look.holds(body, line, inside)
        _print(got == want, "%s holds %d of the points, not %d" % (name, want, got))
        _print(asked[0] <= 60, "%s: %d points asked of the kernel" % (name, asked[0]))


def main():
    for check in (the_hard_ones, against_the_kernel, round_and_near, many_bodies, a_coil_against_a_wall, a_small_washer, a_washer_is_cut, an_edited_step, the_only_step, a_cut_ahead, points):
        try:
            check()
        except Exception as exc:
            import traceback

            _print(False, "%s raised %s %s" % (check.__name__, exc, traceback.format_exc()[-600:]))
    print("reach check done %d, %d failed" % (_count[0], _failed[0]), flush=True)
    sys.exit(1 if _failed[0] else 0)
