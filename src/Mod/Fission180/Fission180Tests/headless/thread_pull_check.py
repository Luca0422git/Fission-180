# SPDX-License-Identifier: LGPL-2.1-or-later
"""Offset Face / Press Pull on the faces of modeled threads (fission180/thread_pull.py) in a
real FreeCAD, run by Fission180Tests/unit/test_thread_pull_freecad.py.

  sizes      M6 to M64x4 and UNC, shafts and holes, both hands, both ways: the solid is valid and
             closed, its volume is the hand calculation's (thread_core.profile_volume), and each
             flank lies `distance` off the old one, along its normal
  sides      only the flanks, the flanks and the crest, the flanks and the root, one flank, the
             root alone: those move, the others stay where they were
  twice      a second pull adds to the first; pulls of different sides add up side by side
  later      steps after the thread (a chamfer at its end, a slot across it, a Move of the body):
             the faces are found on them, the steps are worked out again on the new thread
  part       a thread of part of the length with a chamfer at its end
  fit        a bolt and a nut at the thread's own size, each pulled -0.1: nothing in common, 0.1
             to 0.3 mm apart; pulled +0.1 they overlap
  refused    a distance that leaves no thread, thread faces picked with others, the thread of a
             tapped hole: said at once
  kept       saved, closed, opened: the same thread, and it still recomputes
  ai         press_pull {"offset_face": true} of the four faces: seconds, no new step, one undo;
             the other tools that took over 10 s on the lid of a jar, or answered wrongly
  limit      a Press Pull step the kernel does not come back from: refused in plain words after
             the limit (kernel_limit.py)
"""

import math
import os
import sys
import tempfile
import time
import traceback

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock

V = App.Vector
_count = [0]


def check(ok, text):
    _count[0] += 1
    if not ok:
        print("thread pull BAD %s" % text, flush=True)
    return ok


def near(got, want, tol, text):
    return check(abs(got - want) <= tol, "%s: %.6f, wanted %.6f" % (text, got, want))


def part(internal, designation, tall=12.0, standard="iso", cut_end=0.0, **options):
    """(document, body, Thread step) of a shaft (`cut_end`: with a chamfer at both ends) or a
    tube with a modeled thread."""
    from fission180 import thread, thread_tables

    size = thread_tables.find(standard, designation)
    major = size.diameter
    doc = App.newDocument("Pull")
    body = doc.addObject("PartDesign::Body", "Body")
    base = body.newObject("PartDesign::Feature", "Base")
    if internal:
        bore = major / 2.0 - 0.55 * size.pitch
        base.Shape = Part.makeCylinder(major / 2.0 + 4.0, tall).cut(
            Part.makeCylinder(bore, tall)
        )
    else:
        bore = major / 2.0
        base.Shape = Part.makeCylinder(bore, tall)
        if cut_end:
            ends = [e for e in base.Shape.Edges if e.Curve.TypeId == "Part::GeomCircle"]
            base.Shape = base.Shape.makeChamfer(cut_end, ends)
    doc.recompute()
    name = [
        "Face%d" % i
        for i, f in enumerate(base.Shape.Faces, 1)
        if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - bore) < 1e-9
    ][0]
    given = {"standard": standard, "designation": designation, "modeled": True}
    given.update(options)
    step = thread.make(body, base, [name], given)
    doc.recompute()
    check("Up-to-date" in step.State, "%s built: %s" % (designation, step.getStatusString()))
    return doc, body, step


def sides(step, tip=None):
    """{side: [names of its faces]} of the thread on the solid of `tip`."""
    from fission180 import thread, thread_pull

    tip = tip or step
    found = {}
    place = dict((s.Name, p) for s, p in thread_pull._modeled(tip)).get(step.Name)
    for i, face in enumerate(tip.Shape.Faces, 1):
        side = thread_pull.side_of(thread.layouts(step), face, place)
        if side:
            found.setdefault(side, []).append("Face%d" % i)
    return found


def pull(tip, names, distance):
    """What Press Pull does with these faces of the solid of `tip`."""
    from fission180 import thread_pull

    found = thread_pull.find(tip, [tip.Shape.getElement(n) for n in names])
    if not check(found is not None, "the faces %s are a thread's" % names):
        return None
    thread_pull.pull(found, distance)
    tip.Document.recompute()
    return found


def by_hand(step):
    """The volume the thread takes away, by hand."""
    from fission180 import thread, thread_core

    lay = thread.layouts(step)[0]
    one = thread.computed(step)["threads"][0]
    return thread_core.profile_volume(
        lay.corners, lay.pitch, lay.internal, lay.crest, one["radius"], lay.length
    )


def whole(shape, text):
    ok = shape.isValid() and len(shape.Solids) == 1 and shape.Solids[0].Shells[0].isClosed()
    check(ok, "%s: one valid, closed solid" % text)


def flank_gap(before, after, side):
    """How far the flank `after` lies from `before`, along the normal of `before` (positive:
    out of the material), at a few points in the middle of the thread."""
    from fission180 import thread_pull

    old = [f for f in before[0].Faces if thread_pull.side_of(before[1], f) == side]
    new = [f for f in after[0].Faces if thread_pull.side_of(after[1], f) == side]
    out = []
    face = max(old, key=lambda f: f.Area)
    u0, u1, v0, v1 = face.ParameterRange
    for a, b in ((0.5, 0.45), (0.45, 0.52), (0.55, 0.58)):
        u, v = u0 + (u1 - u0) * a, v0 + (v1 - v0) * b
        point, normal = face.valueAt(u, v), face.normalAt(u, v)
        line = Part.makeLine(point - normal * 0.5, point + normal * 0.5)
        hits = [
            (p - point).dot(normal)
            for f in new
            for p in [vertex.Point for vertex in f.common(line).Vertexes]
            + [vertex.Point for vertex in line.common(f).Vertexes]
        ]
        if not hits:
            distance, pairs, _info = min(
                (f.distToShape(Part.Vertex(point)) for f in new), key=lambda d: d[0]
            )
            where = pairs[0][0] - point
            hits = [math.copysign(distance, where.dot(normal))]
        out.append(min(hits, key=abs))
    return out


SIZES = (
    # inside?, designation, standard, hand, distances
    (False, "M6x1", "iso", "right", (-0.1, 0.1)),
    (True, "M6x1", "iso", "right", (-0.1, 0.05)),
    (False, "1/4-20 UNC", "ansi", "right", (-0.15,)),
    (True, "1/4-20 UNC", "ansi", "left", (-0.1,)),
    (False, "M20x2.5", "iso", "left", (-0.2, 0.2)),
    (True, "M64x4", "iso", "right", (-0.2, 0.2)),
    (False, "M64x4", "iso", "left", (-0.2,)),
)


def sizes():
    from fission180 import thread

    for internal, name, standard, hand, distances in SIZES:
        doc, _body, step = part(internal, name, standard=standard, direction=hand)
        base = step.BaseFeature.Shape.Volume
        what = "%s %s %s" % (name, "hole" if internal else "shaft", hand)
        near(base - step.Shape.Volume, by_hand(step), 2e-5 * base, "%s before" % what)
        before = (step.Shape.copy(), thread.layouts(step))
        found = sides(step)
        check(sorted(found) == ["crest", "lower", "root", "upper"], "%s sides: %s" % (what, found))
        for distance in distances:
            step.FaceOffset = 0
            doc.recompute()
            names = [n for some in sides(step).values() for n in some]
            started = time.process_time()
            got = pull(step, names, distance)
            took = time.process_time() - started
            check(got is not None and got.whole, "%s: the whole thread" % what)
            text = "%s %+g" % (what, distance)
            check("Up-to-date" in step.State, "%s: %s" % (text, step.getStatusString()))
            check(took < 20.0, "%s took %.1f s" % (text, took))
            whole(step.Shape, text)
            near(base - step.Shape.Volume, by_hand(step), 2e-5 * base, text)
            for side in ("lower", "upper"):
                for gap in flank_gap(before, (step.Shape, thread.layouts(step)), side):
                    near(gap, distance, 5e-4, "%s %s flank" % (text, side))
        App.closeDocument(doc.Name)


def moved(step, before, text, want):
    """Each side of the thread lies want[side] off where it was (flanks along their normal)."""
    from fission180 import thread

    now = thread.layouts(step)
    for side in ("lower", "upper"):
        for gap in flank_gap(before, (step.Shape, now), side):
            near(gap, want.get(side, 0.0), 5e-4, "%s: %s flank" % (text, side))
    sign = -1.0 if now[0].internal else 1.0
    near(sign * (now[0].crest - before[1][0].crest), want.get("crest", 0.0), 1e-9, text + ": crest")
    old, new = ([r for r, _z in lay.corners] for lay in (before[1][0], now[0]))
    pick = max if now[0].internal else min
    near(sign * (pick(new) - pick(old)), want.get("root", 0.0), 1e-9, text + ": root")


def names_of(step, picked, tip=None):
    found = sides(step, tip)
    return [n for side in picked for n in found.get(side, [])]


def some_sides():
    """Only the flanks, flanks and crest, flanks and root, one flank, the root alone."""
    from fission180 import thread

    for internal in (False, True):
        doc, _body, step = part(internal, "M20x2.5")
        before = (step.Shape.copy(), thread.layouts(step))
        base = step.BaseFeature.Shape.Volume
        clean = (step.OffsetSides, step.SideOffsets)
        for picked in (
            ("lower", "upper"),
            ("crest", "lower", "upper"),
            ("root", "lower", "upper"),
            ("upper",),
            ("root",),
        ):
            text = "%s, only %s" % ("hole" if internal else "shaft", "+".join(picked))
            found = pull(step, names_of(step, picked), -0.1)
            check(found is not None and set(found.sides) == set(picked), text + ": those sides")
            whole(step.Shape, text)
            near(base - step.Shape.Volume, by_hand(step), 2e-5 * base, text)
            moved(step, before, text, dict.fromkeys(picked, -0.1))
            step.OffsetSides, step.SideOffsets = clean
            step.FaceOffset = 0
            doc.recompute()
        near(step.Shape.Volume, before[0].Volume, 1e-6 * base, "put back")
        App.closeDocument(doc.Name)


def twice():
    """A second pull adds to the first; other sides after that keep what they had."""
    from fission180 import thread

    doc, _body, step = part(False, "M20x2.5")
    before = (step.Shape.copy(), thread.layouts(step))
    count = len(doc.Objects)
    pull(step, names_of(step, ("crest", "root", "lower", "upper")), -0.1)
    pull(step, names_of(step, ("crest", "root", "lower", "upper")), -0.05)
    moved(step, before, "twice", dict.fromkeys(("crest", "root", "lower", "upper"), -0.15))
    pull(step, names_of(step, ("lower", "upper")), 0.05)
    want = {"crest": -0.15, "root": -0.15, "lower": -0.1, "upper": -0.1}
    moved(step, before, "then the flanks back", want)
    pull(step, names_of(step, ("crest",)), -0.05)
    want["crest"] = -0.2
    moved(step, before, "then the crest", want)
    whole(step.Shape, "after four pulls")
    check(len(doc.Objects) == count, "no step was added")
    App.closeDocument(doc.Name)


def later():
    """A chamfer at the thread's end, a slot across it and a Move of the body come after the
    thread: its faces are found on their solid, and they are worked out again."""
    from fission180 import move, thread
    from fission180.ai import executor, headless

    host = headless.HeadlessHost()
    rim = {"on_faces": {"normal": [0, 0, 1], "count": 1}, "loop": "outer"}
    box = {"kind": "box", "x": -15, "y": -1.5, "length": 30, "width": 3, "height": 4, "offset": 12}
    for tool, args in (
        ("new_design", {}),
        ("primitive", {"kind": "cylinder", "diameter": 20, "height": 16, "operation": "new_body"}),
        (
            "thread",
            {
                "faces": {"type": "cylinder", "count": 1},
                "designation": "M20x2.5",
                "modeled": True,
            },
        ),
        ("chamfer", {"edges": rim, "distance": 1}),
        ("primitive", dict(box, operation="cut")),
    ):
        text = executor.run(tool, args, host)["text"]
        check(text.startswith(("Done", "New design")), "%s: %s" % (tool, text[:300]))
    doc = App.ActiveDocument
    body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1]
    step = [o for o in doc.Objects if thread.is_thread(o)][0]
    slot = body.Tip
    every = ("crest", "root", "lower", "upper")
    before = (step.Shape.copy(), thread.layouts(step))
    volume = slot.Shape.Volume
    found = sides(step, slot)
    check(sorted(found) == sorted(every), "after a chamfer, a slot: %s" % found)
    area = sum(slot.Shape.getElement(n).Area for some in found.values() for n in some)
    pull(slot, names_of(step, every, slot), -0.15)
    moved(step, before, "under a chamfer and a slot", dict.fromkeys(every, -0.15))
    whole(slot.Shape, "the chamfered and slotted bolt")
    near(volume - slot.Shape.Volume, 0.15 * area, 0.1 * 0.15 * area, "its faces came in 0.15")
    text = executor.run("move_copy", {"bodies": [body.Name], "dx": 30, "rx": 90, "rz": 25}, host)[
        "text"
    ]
    tip = body.Tip
    if check(move.is_move(tip), "the body moved: %s" % text[:200]):
        found = sides(step, tip)
        check(sorted(found) == sorted(every), "after a Move: %s" % found)
        got = pull(tip, names_of(step, every, tip), 0.05)
        check(got is not None and got.step is step, "the Thread under the Move")
        near(thread.face_offset(step), -0.1, 1e-9, "the pull after a Move")
        whole(tip.Shape, "after the Move")
    App.closeDocument(doc.Name)


def part_length():
    """8 of 20 mm threaded, a chamfer before the thread at its end: right and left hand."""
    from fission180 import thread

    for hand in ("right", "left"):
        for name, standard in (("M12x1.75", "iso"), ("1/2-13 UNC", "ansi")):
            doc, _body, step = part(
                False,
                name,
                20.0,
                standard,
                direction=hand,
                full_length=False,
                length=8.0,
                cut_end=1.0,
            )
            before = (step.Shape.copy(), thread.layouts(step))
            text = "%s %s, 8 of 20 mm, chamfered end" % (name, hand)
            whole(step.Shape, text)
            for distance in (-0.12, 0.12):
                step.FaceOffset = 0
                doc.recompute()
                pull(step, names_of(step, ("crest", "root", "lower", "upper")), distance)
                whole(step.Shape, "%s %+g" % (text, distance))
                moved(
                    step,
                    before,
                    "%s %+g" % (text, distance),
                    dict.fromkeys(("crest", "root", "lower", "upper"), distance),
                )
            App.closeDocument(doc.Name)


def fit():
    """A bolt and its nut, each at the basic size less 0.1: nothing in common and a gap all the
    way round; each 0.1 the other way: they are in each other (counted along rays, too: the
    kernel answers "nothing" for that at times, overlap_rays.py)."""
    from fission180 import analysis

    doc_a, _b, bolt = part(False, "M20x2.5", 10.0)
    doc_b, _b, nut = part(True, "M20x2.5", 10.0)
    for distance, free in ((-0.1, True), (0.1, False)):
        for step in (bolt, nut):
            step.FaceOffset = 0
            step.Document.recompute()
            pull(step, names_of(step, ("crest", "root", "lower", "upper")), distance)
        a = bolt.Shape.Solids[0]
        # screwed on: the nut moved up a pitch until its ridges lie in the bolt's grooves
        gaps = []
        for k in range(20):
            b = nut.Shape.Solids[0].translated(V(0, 0, 2.5 * k / 20.0))
            gaps.append((a.distToShape(b)[0], k, b))
        gap, _k, b = max(gaps, key=lambda g: g[0])
        found = analysis.interference([("bolt", a), ("nut", b)])
        if free:
            check(gap > 0.15, "each -0.1: a gap of %.3f mm" % gap)
            check(not found, "each -0.1: nothing in common: %s" % [f[2] for f in found])
            near(abs(a.common(b).Volume), 0.0, 1e-9, "the kernel's common")
        else:
            check(gap == 0.0, "each +0.1: they touch at every turn (%.3f)" % gap)
            check(
                found and found[0][2] > 1.0, "each +0.1: in each other: %s" % [f[2] for f in found]
            )
    App.closeDocument(doc_a.Name)
    App.closeDocument(doc_b.Name)


def refused(call, words, text):
    try:
        call()
    except Exception as exc:
        return check(words in str(exc), "%s says: %s" % (text, exc))
    return check(False, "%s was not refused" % text)


def refusals():
    """No thread left; thread faces with another face; a tapped hole's own thread."""
    from fission180 import thread_pull

    doc, body, step = part(False, "M6x1")
    names = names_of(step, ("crest", "root", "lower", "upper"))
    volume = step.Shape.Volume
    pull(step, names, -0.8)
    check("nothing would be left of the thread" in step.getStatusString(), step.getStatusString())
    step.FaceOffset = 0
    doc.recompute()
    near(step.Shape.Volume, volume, 1e-6, "back at 0")
    end = [n for n in ("Face%d" % i for i in range(1, len(step.Shape.Faces) + 1)) if n not in names]
    faces = [step.Shape.getElement(n) for n in names + end[:1]]
    refused(lambda: thread_pull.find(step, faces), "and some are not", "a mixed pick")
    check(
        thread_pull.find(step, [step.Shape.getElement(end[0])]) is None,
        "an end face is no thread's",
    )
    App.closeDocument(doc.Name)

    doc = App.newDocument("Tapped")
    body = doc.addObject("PartDesign::Body", "Body")
    block = body.newObject("PartDesign::AdditiveBox", "Block")
    block.Length = block.Width = block.Height = 20
    doc.recompute()
    sketch = body.newObject("Sketcher::SketchObject", "Centre")
    sketch.AttachmentSupport, sketch.MapMode = [(block, "Face6")], "FlatFace"
    sketch.addGeometry(Part.Circle(V(10, 10, 0), V(0, 0, 1), 3), False)
    doc.recompute()
    hole = body.newObject("PartDesign::Hole", "Hole")
    hole.Profile = sketch
    hole.DepthType, hole.ThreadType, hole.Threaded = "ThroughAll", "ISOMetricProfile", True
    hole.ThreadSize, hole.ModelThread = "M10x1.5", True
    doc.recompute()
    from fission180 import kernel_limit

    winding = [f for f in hole.Shape.Faces if kernel_limit.winds(f)]
    if check(winding and hole.isValid(), "a tapped hole with its own thread"):
        started = work_clock.start()
        refused(lambda: thread_pull.find(hole, winding), "put a Thread (Modeled)", "a tapped hole")
        check(work_clock.since(started) < 10, "and at once")
    App.closeDocument(doc.Name)


def kept():
    """Saved, closed, opened: the same thread, its sides still known; it recomputes; a
    formula on the distance stays when all the faces are pulled by the dialog's field."""
    from fission180 import thread

    doc, body, step = part(True, "M20x2.5")
    pull(step, names_of(step, ("crest", "root", "lower", "upper")), -0.1)
    pull(step, names_of(step, ("lower", "upper")), -0.05)
    volume, name = step.Shape.Volume, step.Name
    path = os.path.join(tempfile.mkdtemp(), "nut.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    step = doc.getObject(name)
    near(step.Shape.Volume, volume, 1e-9, "opened")
    check(sorted(sides(step)) == ["crest", "lower", "root", "upper"], "its sides are known")
    step.touch()
    doc.recompute()
    near(step.Shape.Volume, volume, 1e-5, "worked out again")
    wanted = (-0.1, -0.1, -0.15, -0.15)
    for got, want in zip(thread.offsets(step), wanted):
        near(got, want, 1e-9, "its offsets")
    App.closeDocument(doc.Name)


LID = (
    ("new_design", {}),
    ("primitive", {"kind": "cylinder", "diameter": 74, "height": 15, "operation": "new_body"}),
    (
        "primitive",
        {"kind": "cylinder", "diameter": 59.8, "height": 12, "offset": 3, "operation": "cut"},
    ),
    (
        "thread",
        {
            "faces": {"type": "cylinder", "radius": 29.9, "count": 1},
            "designation": "M64x4",
            "thread_class": "6H",
            "modeled": True,
        },
    ),
)


def ai():
    """The jar's lid through the AI connector: the pull that ran for a quarter of an hour. Then
    the tools that took over 10 s on it, or answered wrongly."""
    from fission180.ai import executor, headless

    host = headless.HeadlessHost()

    def do(tool, args):
        started = time.process_time()
        answer = executor.run(tool, args, host)
        return answer["text"], time.process_time() - started

    for tool, args in LID:
        text, _took = do(tool, args)
    check("64.16 mm major, 59.97 mm minor diameter (inside thread)" in text, text[:400])
    doc = App.ActiveDocument
    count = len(doc.Objects)
    faces = {"type": "bspline", "count": 4}
    pulled = {"faces": faces, "distance": -0.2, "offset_face": True}
    text, took = do("press_pull", pulled)
    check("all its faces moved -0.2 mm" in text and "64.56 mm major" in text, text[:500])
    check(took < 15.0, "press_pull took %.1f s" % took)
    check(len(doc.Objects) == count, "no step was added")
    text, _took = do("undo", {})
    body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1]
    near(body.Shape.Volume, 28540.8, 0.1, "one undo")
    text, _took = do("press_pull", {"faces": faces, "distance": -0.2, "offset_type": "new"})
    check("all its faces moved -0.2 mm" in text, text[:300])
    do("undo", {})
    # the flat rim above the thread: OpenCASCADE tried to carry the helicoids on for minutes
    top = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}}
    text, took = do("press_pull", {"faces": top, "distance": 2})
    check("31147.2 mm3" in text and took < 20.0, "the rim pulled: %.1f s, %s" % (took, text[:300]))
    do("undo", {})
    text, took = do("shell", {"faces": {"normal": [0, 0, -1], "count": 1}, "thickness": 1})
    check(
        "Walls cannot follow the thread" in text and took < 12.0, "%.1f s %s" % (took, text[:300])
    )
    text, took = do("split_face", {"faces": faces, "tool": "XZ"})
    check("Done" in text and took < 20.0, "split face: %.1f s, %s" % (took, text[:300]))
    do("undo", {})
    # half a turn of a round body keeps its box and its volume: no "nothing changed"
    text, _took = do("move_copy", {"bodies": [body.Name], "rz": 180})
    check("Done" in text and "no solid changed" not in text, text[:300])
    App.closeDocument(doc.Name)


def limit():
    """A Press Pull the kernel does not come back from (a step on a thread's faces, as designs
    saved before have it) ends in a plain refusal after the limit, asked once; a pull that
    works outside gives its solid."""
    from fission180 import kernel_limit, presspull

    doc, body, step = part(True, "M64x4")
    winding = names_of(step, ("crest", "root", "lower", "upper"))
    check(all(kernel_limit.winds(step.Shape.getElement(n)) for n in winding), "the sides wind")
    others = [f for i, f in enumerate(step.Shape.Faces, 1) if "Face%d" % i not in winding]
    check(not any(kernel_limit.winds(f) for f in others), "the other faces do not")
    kernel_limit.LIMIT_S[0] = 8.0
    runs = kernel_limit.STATE["runs"]
    started = work_clock.start()
    pull_step = presspull.make(body, step, winding, -0.2)
    doc.recompute()
    took = work_clock.since(started)
    check(
        "within 8 seconds, so nothing was changed" in pull_step.getStatusString(),
        pull_step.getStatusString(),
    )
    check(took < 40.0, "it took %.0f s" % took)
    pull_step.touch()
    doc.recompute()
    check(kernel_limit.STATE["runs"] == runs + 1, "the same pull is not tried again")
    App.closeDocument(doc.Name)
    # a plain pull goes outside too when it is told to (heavy faces): the same solid
    kernel_limit.LIMIT_S[0] = 120.0
    doc = App.newDocument("Plain")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 20
    doc.recompute()
    heavy, kernel_limit.heavy = kernel_limit.heavy, lambda faces: True
    try:
        pull_step = presspull.make(body, box, ["Face6"], -3)
        doc.recompute()
    finally:
        kernel_limit.heavy = heavy
    near(pull_step.Shape.Volume, 20 * 20 * 17, 1e-9, "worked out by the other program")
    tool = presspull.removed_material(pull_step)
    near(tool.Volume, 20 * 20 * 3, 1e-9, "what it took away, for the red preview")
    App.closeDocument(doc.Name)


CASES = (sizes, some_sides, twice, later, part_length, fit, refusals, kept, ai, limit)


def main():
    wanted = os.environ.get("CASES", "").split()
    for case in CASES:
        if wanted and case.__name__.strip("_") not in wanted:
            continue
        started = time.time()
        try:
            case()
        except Exception:
            check(False, "%s stopped: %s" % (case.__name__, traceback.format_exc()[-900:]))
        print("thread pull case %s %.0f s" % (case.__name__, time.time() - started), flush=True)
    print("\nthread pull done %d" % _count[0], flush=True)
    sys.stdout.flush()
    os._exit(0)
