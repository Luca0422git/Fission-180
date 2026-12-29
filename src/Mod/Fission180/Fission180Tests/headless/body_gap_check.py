# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which parts of a design touch, found quickly (fission180/body_gap.py): the same pairs, gaps and shared
volumes as OpenCASCADE's distance between whole shapes gives, on assemblies of every kind; and how
many measurements an assembly of 18 and of 60 parts takes (counted, not timed). Real FreeCAD, no
window; run by unit/test_body_gap_freecad.py.

Prints "gaps BAD <what>" for what is wrong and "gaps done <n>". GAPS_ONLY="..." runs only those."""

import os
import time
import traceback

import FreeCAD as App
import Part

from fission180 import analysis, bodies, body_gap, overlap_look
from fission180 import simulation as sim
from fission180.ai import assembly_facts
from fission180.ai.actions import simulate_actions
from Fission180Tests.fixtures.vex import vex_parts as vp
from Fission180Tests.headless.sim_benchmarks import make_body

V = App.Vector
CASES = []


def case(function):
    CASES.append(function)
    return function


def bad(text):
    print("\ngaps BAD %s" % text, flush=True)


# -- the whole-shape way, as it was until 2026-12-23 -------------------------------------------------
def old_kind(cut, sa, sb):
    kind = "corner" if not cut.Edges else "edge"
    for group in Part.sortEdges(cut.Edges) if cut.Edges else ():
        if Part.Wire(group).isClosed():
            return None
    for fa in sa.Faces:
        box = fa.BoundBox
        box.enlarge(1e-6)
        for fb in sb.Faces:
            if box.intersect(fb.BoundBox) and fa.common(fb).Area > 1e-6 * min(fa.Area, fb.Area):
                return None
    return kind


def old_way(shapes, tol, search):
    """(touching, overlapping, slight, near) of [(name, shape)]."""
    touching, overlapping, slight, near = [], [], [], []
    for i, (a, sa) in enumerate(shapes):
        for b, sb in shapes[i + 1 :]:
            box = sa.BoundBox
            box.enlarge(search + 1e-6)
            if not box.intersect(sb.BoundBox):
                continue
            far = sa.distToShape(sb)[0]
            if tol + 1e-9 < far <= search + 1e-9:
                near.append((a, b, far))
            box = sa.BoundBox
            box.enlarge(tol)
            if not box.intersect(sb.BoundBox):
                continue
            cut, kind = sa.section(sb), None
            if cut.Edges or cut.Vertexes:
                far, kind = 0.0, old_kind(cut, sa, sb)
            if far <= tol + 1e-9:
                touching.append((a, b, "bonded"))
                if kind is not None:
                    slight.append((a, b, kind))
            if far <= 1e-9:
                volume = sa.common(sb).Volume
                if volume > 1e-6 * max(1.0, min(sa.Volume, sb.Volume)):
                    overlapping.append((a, b, volume))
    return touching, overlapping, slight, near


def same(what, old, new, close=1e-6):
    fits = len(old) == len(new) and all(
        x[:2] == y[:2]
        and (x[2] == y[2] if isinstance(x[2], str) else abs(x[2] - y[2]) <= close * max(1.0, abs(x[2])))
        for x, y in zip(old, new)
    )
    if not fits:
        bad("%s: was %s, is %s" % (what, old, new))


def compare(doc, name, search=1.0):
    """Every way that asks which bodies touch, against the whole shapes."""
    study = sim.create_study(doc, "static_stress")
    sim.set_settings(study, {"offset_search": search})
    tol = float(sim.settings(study)["contact_tolerance"])
    found = sim.study_bodies(study)
    shapes = [(b.Name, bodies.global_shape(b)) for b in found]
    wanted = old_way(shapes, tol, search)
    names = lambda rows: [(a.Name, b.Name, v) for a, b, v in rows]  # noqa: E731
    touching, overlapping, slight = (names(rows) for rows in sim._contact_data(study))
    near = names(sim.near_pairs(study))
    for word, old, new in zip(
        ("touching", "overlapping", "slight", "near"), wanted, (touching, overlapping, slight, near)
    ):
        same("%s, %s" % (name, word), old, new)
    # Automatic Contacts and the AI's list, with the default and a larger tolerance
    labels = {b.Name: b.Label for b in found}
    for tolerance in (tol, 0.6):
        whole = []
        for i, (a, sa) in enumerate(shapes):
            for b, sb in shapes[i + 1 :]:
                far = sa.distToShape(sb)[0]
                if far <= tolerance + 1e-9:
                    whole.append((labels[a], labels[b], round(far, 4)))
        rows = [tuple(r["bodies"]) + (r["gap_mm"],) for r in simulate_actions._contacts_at(study, tolerance)]
        same("%s, the AI's contacts at %g" % (name, tolerance), whole, rows, 1e-4)
        measured = [body_gap.Measured(s) for _n, s in shapes]
        pairs = [
            (labels[shapes[i][0]], labels[shapes[j][0]], round(gap, 4))
            for i, j, gap in body_gap.close_pairs(measured, tolerance)
        ]
        same("%s, Automatic Contacts at %g" % (name, tolerance), whole, pairs, 1e-4)
    for i, (a, sa) in enumerate(shapes):
        for j, (b, sb) in enumerate(shapes[i + 1 :], i + 1):
            far, told = sa.distToShape(sb)[0], body_gap.distance(measured[i], measured[j])
            if abs(far - told) > 1e-6 * max(1.0, far):
                bad("%s: %s to %s is %s, not %s" % (name, a, b, told, far))
    # Interference, and every pair of it with the kernel
    named = [(labels[n], s) for n, s in shapes]
    quick = analysis.interference(named, True)
    slow = []
    for i, (a, sa) in enumerate(named):
        for b, sb in named[i + 1 :]:
            if sa.BoundBox.intersect(sb.BoundBox):
                volume, common = analysis._overlap(sa, sb)
                shared = analysis._touching(body_gap.Measured(sa), body_gap.Measured(sb))
                if volume > analysis.VOLUME_EPS or shared is not None:
                    slow.append((a, b, volume if volume > analysis.VOLUME_EPS else 0.0, common))
    same("%s, interference" % name, [r[:3] for r in slow], [r[:3] for r in quick])
    print("%s: %d touch, %d overlap, %d slightly, %d near" % ((name,) + tuple(map(len, wanted))), flush=True)
    return wanted


def expect(name, wanted, counts):
    """(the assembly is what it is meant to be)"""
    if tuple(map(len, wanted)) != counts:
        bad("%s: touching, overlapping, slight, near are %s, not %s"
            % (name, tuple(map(len, wanted)), counts))  # fmt: skip


def put(doc, *shapes):
    return [make_body(doc, shape, "P%d" % k) for k, shape in enumerate(shapes, 1)]


BOX = Part.makeBox(20, 20, 10)


def box(x, y, z, dx=20, dy=20, dz=10):
    return Part.makeBox(dx, dy, dz, V(x, y, z))


SIMPLE = {
    "face on face": ((BOX, box(5, 5, 10)), (1, 0, 0, 0)),
    "a gap inside the tolerance": ((BOX, box(0, 0, 10.05)), (1, 0, 0, 0)),
    "a gap to glue across": ((BOX, box(0, 0, 10.5)), (0, 0, 0, 1)),
    "far apart": ((BOX, box(0, 0, 13)), (0, 0, 0, 0)),
    "overlapping": ((BOX, box(10, 10, 5)), (1, 1, 0, 0)),
    "the same place twice": ((BOX, BOX), (1, 1, 0, 0)),
    "an edge": ((BOX, box(20, 0, 10)), (1, 0, 1, 0)),
    "a corner": ((BOX, box(20, 20, 10)), (1, 0, 1, 0)),
    "a ball on a flat": ((BOX, Part.makeSphere(5, V(10, 10, 15))), (1, 0, 1, 0)),
    "a cylinder lying on a flat": (
        (BOX, Part.makeCylinder(5, 16, V(2, 10, 15), V(1, 0, 0))), (1, 0, 1, 0)),
    "a pin in its hole": (
        (BOX.cut(Part.makeCylinder(4, 10, V(10, 10, 0))), Part.makeCylinder(4, 30, V(10, 10, -5))),
        (1, 0, 0, 0)),
    "a pin with play": (
        (BOX.cut(Part.makeCylinder(4, 10, V(10, 10, 0))), Part.makeCylinder(3.7, 30, V(10, 10, -5))),
        (0, 0, 0, 1)),
    "one inside the solid other": ((BOX, box(5, 5, 3, 4, 4, 4)), (1, 1, 0, 0)),
    "one just inside the solid other": ((BOX, box(0.5, 0.5, 0.5, 4, 4, 4)), (1, 1, 0, 0)),
    "one in the other's hollow": (
        (box(0, 0, 0, 20, 20, 20).cut(box(5, 5, 5, 10, 10, 10)), box(5.4, 5.4, 5.4, 6, 6, 6)),
        (0, 0, 0, 1)),
    "a slanted corner above a flat": (
        (BOX, box(0, 0, 0, 5, 5, 5).rotate(V(0, 0, 0), V(1, 1, 0), 40).translate(V(10, 10, 14.0))),
        None),
    "a ring round a ball": (
        (Part.makeTorus(10, 2), Part.makeSphere(7.6), box(-30, -30, -2.3, 60, 60, 0.2)), (2, 1, 0, 1)),
    # (OpenCASCADE's own boxes of these faces are 0.1 to 0.4 mm short)
    "a cut cone beside a box": (
        (Part.makeCone(3, 12, 10).common(box(4, -10, -5, 20, 20, 20)), box(12.05, -5, 0, 4, 10, 10)), None),
    "a piece of a ring in a box's corner": (
        (Part.makeTorus(10, 3).common(box(2, 2, -5, 20, 20, 10).rotate(V(0, 0, 0), V(1, 1, 0), 20)),
         box(0, 0, -20, 30, 30, 17.05)), None),
    "a body of two pieces": (
        (Part.makeCompound([BOX, box(40, 0, 0)]), box(20, 0, 0)), (1, 0, 0, 0)),
}  # fmt: skip


@case
def simple(doc):
    for name, (shapes, counts) in SIMPLE.items():
        one = App.newDocument("Gap")
        put(one, *shapes)
        wanted = compare(one, name)
        if counts is not None:
            expect(name, wanted, counts)
        App.closeDocument(one.Name)


@case
def short_frame(doc):
    """A short rail with rounded square holes, screws, nuts, a bearing and a shaft."""
    put(doc, *[s for _n, s in frame("c_channel_1x2x1x5_round", 2)])
    compare(doc, "a short frame")


@case
def copies_and_a_mesh(doc):
    """Occurrences of one component (linked copies), turned and moved, and a mesh body beside them (a
    study has no meshes: it is left out, and nothing stumbles over it)."""
    import Mesh

    from fission180 import components, instances

    part = components.new_component(doc, "Block")
    body = make_body(doc, box(0, 0, 0))
    part.addObject(body)
    turn = App.Rotation(V(0, 0, 1), 90)
    for place in (App.Placement(V(5, 0, 10), App.Rotation()), App.Placement(V(20, 0, 20.5), turn),
                  App.Placement(V(12, 12, 5), App.Rotation())):  # fmt: skip
        instances.make_instance(part, None, placement=place)
    lump = doc.addObject("Mesh::Feature", "Lump")
    lump.Mesh = Mesh.createBox(10, 10, 10)
    doc.recompute()
    wanted = compare(doc, "linked copies and a mesh")
    if len(sim.study_bodies(sim.studies(doc)[0])) != 4 or not wanted[0] or not wanted[1] or not wanted[3]:
        bad("linked copies: %s" % (wanted,))


@case
def never_apart_when_they_share(doc):
    """2500 pairs of parts with holes, pins and steps on a coarse grid, where faces fall on each other all the
    time: may_share says "nothing in common" only when the kernel finds nothing."""
    import random

    pick = random.Random(7)
    grid = lambda low, high: float(pick.randint(low, high))  # noqa: E731

    def part():
        size = [grid(1, 6) for _ in "xyz"]
        shape = Part.makeBox(*size)
        for _ in range(pick.randint(0, 2)):
            tool = Part.makeBox(*[grid(1, 5) for _ in "xyz"])
            if pick.random() < 0.5:
                tool = Part.makeCylinder(pick.choice((0.5, 1.0, 1.5)), 8)
            tool.translate(V(grid(-1, 4), grid(-1, 4), grid(-2, 4)))
            made = shape.cut(tool) if pick.random() < 0.7 else shape.fuse(tool)
            shape = made if made.Solids else shape
        if pick.random() < 0.3:
            shape = shape.removeSplitter()
        shape = shape.copy()
        shape.rotate(V(0, 0, 0), V(1, 0, 0), 90 * pick.randint(0, 3))
        if pick.random() < 0.15:
            shape.rotate(V(0, 0, 0), V(1, 2, 3), 30)
        shape.translate(V(grid(-3, 3), grid(-3, 3), grid(-3, 3)))
        return body_gap.Measured(shape)

    parts = [part() for _ in range(120)]
    wrong = said = asked = 0
    while asked < 2500:
        a, b = pick.sample(parts, 2)
        asked += 1
        if body_gap.may_share(a, b):
            continue
        said += 1
        volume = a.shape.common(b.shape).Volume
        if volume > 1e-6 * max(1.0, min(a.volume, b.volume)):
            wrong += 1
            print("they share %g: %s, %s" % (volume, a.box, b.box), flush=True)
    print("%d pairs, %d said to share nothing, %d wrongly" % (asked, said, wrong), flush=True)
    if wrong or said < 200:
        bad("may_share: %d of %d wrong" % (wrong, said))


@case
def interference_stopped(doc):
    """Cancel while Interference compares: said, no result; computed again it is right."""
    put(doc, BOX, box(10, 0, 0), box(30, 0, 0))
    found = analysis.make_interference(doc, bodies.solid_bodies(doc))

    def stop(done, _whole):
        if done:
            raise body_gap.Stopped()

    body_gap.STEP[0] = stop
    try:
        doc.recompute()
    finally:
        body_gap.STEP[0] = None
    if analysis.problem(found) != analysis.STOPPED or analysis.results(found):
        bad("interference stopped: %r, %s" % (analysis.problem(found), analysis.results(found)))
    found.touch()
    doc.recompute()
    if analysis.problem(found) or [round(r[2]) for r in analysis.results(found)] != [2000]:
        bad("interference again: %r, %s" % (analysis.problem(found), analysis.results(found)))


@case
def analyses_of_a_body_with_a_step_in_error(doc):
    """FreeCAD computes nothing that builds on a failed step: Interference said that nothing overlaps."""
    from fission180 import failed_steps  # noqa: F401  (the program's own rules for red steps are on)

    body = doc.addObject("PartDesign::Body", "Red")
    first = doc.addObject("PartDesign::AdditiveBox", "Block")
    body.addObject(first)
    first.Length = first.Width = first.Height = 10
    rounding = doc.addObject("PartDesign::Fillet", "Rounding")
    body.addObject(rounding)
    rounding.Base, rounding.Radius = (first, ["Edge1"]), 1.0
    other = doc.addObject("Part::Box", "Other")
    other.Length = other.Width = other.Height = 10
    other.Placement.Base = V(5, 0, 0)
    doc.recompute()
    rounding.Radius = 1000.0
    doc.recompute()
    if "Invalid" not in rounding.State:
        bad("the rounding did not fail")
    found = analysis.make_interference(doc, [body, other])
    centre = analysis.make_com(doc, [body, other])
    doc.recompute()
    told = [r[2] for r in analysis.results(found)]
    if analysis.problem(found) or analysis.left_out(found) or len(told) != 1 or abs(told[0] - 500) > 5:
        bad("interference beside a red step: %r, %s, %s" % (analysis.problem(found), told, found.State))
    if [n.split(" ")[0] for n in analysis.with_red_steps(found)] != ["Red"]:
        bad("the body with the red step is not named: %s" % analysis.with_red_steps(found))
    if analysis.left_out(centre) or abs(centre.Volume - 2000) > 5:
        bad("centre of mass beside a red step: %s, %s" % (centre.Volume, centre.State))
    other.Placement.Base = V(50, 0, 0)
    doc.recompute()
    if analysis.results(found) or analysis.left_out(found):
        bad("... moved clear of it: %s" % analysis.results(found))


# -- how much is measured ------------------------------------------------------------------------
def at(shape, x, y, z):
    out = shape.copy(False)
    out.translate(V(x, y, z))
    return out


def frame(rail_name, bays):
    """[(name, shape)]: two rails with standoffs between them, screws, nuts, bearings, a shaft."""
    rail = vp.make(rail_name)
    centres = vp.web_hole_centres(rail_name)
    long = len(centres) // 2
    top, post = centres[0][2], vp.standoff(1.0)
    high = post.BoundBox.ZLength
    screw, nut, flat = (vp.make(n) for n in ("screw_8_32_x_0_5", "keps_nut", "bearing_flat"))
    out = [("rail", rail), ("rail 2", at(rail, 0, 0, high + top))]
    step = max(1, (long - 1) // max(1, bays - 1))
    for k in range(bays):
        x, y, _z = centres[min(k * step, long - 1)]
        x2, y2, _z = centres[long + min(k * step, long - 1)]
        out += [
            ("standoff %d" % k, at(post, x, y, top)),
            ("screw %d" % k, at(screw, x2, y2, top)),
            ("nut %d" % k, at(nut, x2, y2, -nut.BoundBox.ZMax)),
        ]
    x, y, _z = centres[long // 2]
    out += [("bearing", at(flat, x, y, top)), ("shaft", at(vp.shaft(3.0), x, y, -20))]
    return out


def counted(doc, bays, parts, sections, commons):
    put(doc, *[s for _n, s in frame("c_channel_1x2x1x25_round", bays)][:parts])
    study = sim.create_study(doc, "static_stress")
    if len(sim.study_bodies(study)) != parts:
        bad("%d parts, not %d" % (len(sim.study_bodies(study)), parts))
    body_gap.reset_counts()
    start = time.time()
    checks = sim.precheck(study)
    sim.near_pairs(study)
    took, seen = time.time() - start, dict(body_gap.COUNTS)
    print("\n%d parts: %s, %.1f s" % (parts, seen, took), flush=True)
    if not checks or not seen["sections"]:
        bad("%d parts: nothing was measured" % parts)
    if seen["distances"] > parts // 10 or seen["sections"] > sections or seen["commons"] > commons:
        bad("%d parts: %s, at most a tenth of them distances, %d sections, %d commons" % (parts, seen, sections, commons))
    sim.precheck(study)
    sim.near_pairs(study)
    if body_gap.COUNTS != seen:
        bad("%d parts: measured again without a change: %s" % (parts, body_gap.COUNTS))
    moved = sim.study_bodies(study)[-1]
    moved.Placement.Base = moved.Placement.Base + V(0, 0, 0.3)
    doc.recompute()
    body_gap.reset_counts()
    sim.contacts(study)
    if not 0 < body_gap.COUNTS["sections"] <= 6:
        bad("%d parts, one moved: %s" % (parts, body_gap.COUNTS))
    # Cancel in the middle: nothing half known is kept, and the next look goes on from there
    moved.Placement.Base = moved.Placement.Base + V(0, 0, 0.3)
    doc.recompute()
    sim._GEOMETRY_CACHE.clear()
    sim._PAIRS.clear()

    def stop(done, _whole):
        if done >= 10:
            raise body_gap.Stopped()

    body_gap.STEP[0] = stop
    try:
        sim.precheck(study)
        bad("%d parts: Cancel was not heard" % parts)
    except body_gap.Stopped:
        pass
    finally:
        body_gap.STEP[0] = None
    if sim._GEOMETRY_CACHE or len(sim._PAIRS) != 10:
        bad("Cancel: %d answers and %d pairs kept" % (len(sim._GEOMETRY_CACHE), len(sim._PAIRS)))
    after_stop = [(a.Name, b.Name, k) for a, b, k in sim.contacts(study)]
    sim._GEOMETRY_CACHE.clear()
    sim._PAIRS.clear()
    if after_stop != [(a.Name, b.Name, k) for a, b, k in sim.contacts(study)]:
        bad("%d parts: other contacts after a Cancel" % parts)
    return study


@case
def eighteen_parts(doc):
    counted(doc, 5, 18, 30, 14)


@case
def sixty_parts(doc):
    counted(doc, 19, 60, 105, 50)
    # the gaps check_design tells of the same parts
    found = bodies.solid_bodies(doc)
    gaps_told([(b.Label, bodies.global_shape(b)) for b in found[:6]])


class Clock:
    """Stands in for assembly_facts' `time`: goes on only when the test says so."""

    now = 0.0

    def monotonic(self):
        return self.now


def gaps_told(named):
    """The gaps of an answer: all of them on a quick computer; on a slow one (a clock the test drives) the
    meshes take their time before the first pair, an answer cut short says so and the next one goes on; pairs
    that cannot be measured are told, with one warning."""
    clock, ends, gap = Clock(), overlap_look.Known.ends, body_gap.gap
    warned, printed = [], App.Console.PrintWarning

    def slow_ends(self, place):
        clock.now += 60.0
        return ends(self, place)

    def slow_gap(*args):
        clock.now += 60.0
        return gap(*args)

    def broken(*args):
        raise RuntimeError("made up")

    def told():
        rows = assembly_facts.gaps(named)
        return len(rows), "Not all pairs" in assembly_facts.gaps_text(rows)

    real, assembly_facts.time = assembly_facts.time, clock
    try:
        overlap_look.forget()
        whole, short = told()
        if not whole or short:
            bad("check_design tells no gap (%d, cut short: %s)" % (whole, short))
        overlap_look.forget()
        overlap_look.Known.ends = slow_ends
        if told() != (whole, False):
            overlap_look.forget()
            bad("slow meshes: %s, there are %d gaps" % (told(), whole))
        overlap_look.forget()
        body_gap.gap = slow_gap
        answers = [told() for _ in range(whole + 1)]
        if answers[0] != (1, True) or answers[-1] != (whole, False):
            bad("slow pairs: %s, there are %d gaps" % (answers, whole))
        overlap_look.forget()
        body_gap.gap = broken
        App.Console.PrintWarning = warned.append
        text = assembly_facts.gaps_text(assembly_facts.gaps(named))
        if len(warned) != 1 or "could not be measured" not in text:
            bad("pairs that fail: %s, %r" % (warned, text))
    finally:
        assembly_facts.time, overlap_look.Known.ends, body_gap.gap = real, ends, gap
        App.Console.PrintWarning = printed
        overlap_look.forget()


@case
def drawn_or_not(doc):
    """What touches, and how, is the same however finely the parts are drawn on the screen; and measuring an egg that
    is drawn does not take FreeCAD down with it."""
    import MeshPart

    stretch = App.Matrix()
    stretch.scale(1.0, 2.0, 1.4)
    egg = Part.makeSphere(10.0).transformGeometry(stretch)
    egg.Placement = App.Placement(V(0, 0, 14.0), App.Rotation())
    pin = Part.makeCylinder(5.0, 20.0)
    pin.Placement = App.Placement(V(40, 0, 0), App.Rotation(V(0, 0, 1), 20))  # (its seam is not where it touches)
    rows = [
        ("Floor", Part.makeBox(40, 40, 5, V(-20, -20, -5))),
        ("Egg", egg),
        ("Pin", pin),
        ("Wall", Part.makeBox(10, 20, 20, V(45, -10, 0))),
    ]
    parts = [make_body(doc, shape, name) for name, shape in rows]
    doc.recompute()
    study = sim.create_study(doc)

    def told():
        body_gap.reset_counts()
        sim._PAIRS.clear()
        sim._MEASURED.clear()
        touching, overlapping, slight = sim._contact_data(study)[:3]
        return [sorted((a.Name, b.Name, str(c)) for a, b, c in rows) for rows in (touching, overlapping, slight)]

    first = told()
    if ("Pin", "Wall", "edge") not in first[2]:
        bad("a pin along a wall touches on a line: %s" % first)
    for away, degrees in ((0.5, 0.5), (0.05, 0.3)):
        for body in parts:
            MeshPart.meshFromShape(Shape=body.Shape, LinearDeflection=away, AngularDeflection=degrees, Relative=False)
        if told() != first:
            bad("drawn %s mm coarse, the contacts are others: %s, not %s" % (away, told(), first))


def main():
    done = 0
    only = os.environ.get("GAPS_ONLY", "").split()
    for function in [f for f in CASES if not only or f.__name__ in only]:
        doc = App.newDocument("Gaps")
        try:
            function(doc)
            done += 1
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\ngaps done %d" % done, flush=True)
    os._exit(0)
