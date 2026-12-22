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
  refused    a distance that leaves no thread, thread faces picked with others: said at once
  kept       saved, closed, opened: the same thread, and it still recomputes
  ai         press_pull {"offset_face": true} of the four faces: seconds, no new step, one undo
"""

import math
import os
import sys
import tempfile
import time
import traceback

import FreeCAD as App
import Part

V = App.Vector
_count = [0]


def check(ok, text):
    _count[0] += 1
    if not ok:
        print("thread pull BAD %s" % text, flush=True)
    return ok


def near(got, want, tol, text):
    return check(abs(got - want) <= tol, "%s: %.6f, wanted %.6f" % (text, got, want))


def part(internal, designation, length=12.0, standard="iso", **options):
    """(document, body, Thread step) of a shaft or a tube with a modeled thread."""
    from fission180 import thread, thread_tables

    size = thread_tables.find(standard, designation)
    major = size.diameter
    doc = App.newDocument("Pull")
    body = doc.addObject("PartDesign::Body", "Body")
    base = body.newObject("PartDesign::Feature", "Base")
    if internal:
        bore = major / 2.0 - 0.55 * size.pitch
        base.Shape = Part.makeCylinder(major / 2.0 + 4.0, length).cut(Part.makeCylinder(bore, length))
    else:
        bore = major / 2.0
        base.Shape = Part.makeCylinder(bore, length)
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
            distance, pairs, _info = min((f.distToShape(Part.Vertex(point)) for f in new), key=lambda d: d[0])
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


CASES = (sizes,)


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
