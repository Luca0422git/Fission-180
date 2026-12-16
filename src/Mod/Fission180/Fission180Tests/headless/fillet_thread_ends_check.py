# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillets and chamfers at both ends of a modeled thread, and refusals that say when no size
fits: run in real FreeCAD without a window (Fission180Tests/unit/test_fillet_thread_ends_freecad
.py runs it).

The independent verifier, 2026-12-16: a 10 mm modeled thread chamfered 1 mm at its top could
not be filleted or chamfered at its bottom at any size (0.2 mm refused too), and the refusal
said "use a smaller size" although nothing smaller fitted. OpenCASCADE cannot blend an edge the
thread's grooves cut through; fillet_robust builds such a blend on the part under the thread
and cuts the grooves again, but only when the step right before the blend was the thread. Now
the fillet / chamfer steps between them are built again on the part under the thread first
(fillet_robust._blank_with_blends).

  A  Thread M10 x 20 (the AI's thread tool, modeled), chamfer 1 at the top, then at the bottom:
     fillet 0.2, 0.5, 1.5 and chamfer 0.5, 1. Each builds one valid solid that is, point by
     point near both ends, the part under the thread with both blends, the grooves cut
     (worked out here from the plain threaded part and Part's own fillet / chamfer of a
     cylinder), and the same as the other order (bottom first, then the top chamfer).
  B  An edge whose face ends right at it (a box with a groove 0.005 mm from its front top
     edge): the refusal says no size fits and why, and has no "smaller" advice; no search
     for the largest size that fits starts (it is not a limit refusal); the AI says the same.

Prints "fillet thread ends OK|BAD <what>" per check, "fillet thread ends done <n>".
"""

import math
import os
import random

import FreeCAD as App
import Part

from fission180 import blend, fillet_robust, value_limits

V = App.Vector
_checks = {"n": 0}
TOP = {"edges": {"at": {"axis": "z", "value": "max"}, "type": "circle", "count": 1}}
BOTTOM = {"edges": {"at": {"axis": "z", "value": "min"}, "type": "circle", "count": 1}}


def _print(ok, what):
    _checks["n"] += 1
    print("fillet thread ends %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _host():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180.ai import headless

    return headless, headless.HeadlessHost(allow_overwrite=True)


def _body(doc):
    return [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1]


def _threaded(headless, host, name):
    """A new design with the 10 mm cylinder, 20 high, threaded (modeled): (doc, thread step)."""
    for tool, args in (
        ("new_design", {"name": name}),
        (
            "primitive",
            {"kind": "cylinder", "plane": "XY", "x": 0, "y": 0, "diameter": 10, "height": 20},
        ),
        ("thread", {"faces": {"type": "cylinder", "radius": 5, "count": 1}, "modeled": True}),
    ):
        answer = headless.call(tool, args, host)
        if answer["is_error"]:
            raise RuntimeError("%s: %s" % (tool, answer["text"]))
    doc = App.ActiveDocument
    from fission180 import thread

    step = [o for o in doc.Objects if thread.is_thread(o)][-1]
    return doc, step


def _call(headless, host, tool, where, size):
    args = dict(TOP if where == "top" else BOTTOM)
    args["radius" if tool == "fillet" else "distance"] = size
    return headless.call(tool, args, host)


def _blank_radius(step):
    """The radius of the part under the thread (a plain cylinder, the thread's major
    diameter), read from the thread's own blank: checked to be one."""
    blank, _grooves = fillet_robust.thread_twin(step)
    radii = [f.Surface.Radius for f in blank.Faces if f.Surface.__class__.__name__ == "Cylinder"]
    ok = len(blank.Faces) == 3 and len(radii) == 1
    _print(
        ok,
        "the part under the thread is a plain cylinder (%d faces, radii %s)"
        % (len(blank.Faces), radii),
    )
    return radii[0] if radii else None


def _expected(radius, threaded, blends):
    """(cylinder with `blends` [(kind, "top" / "bottom", size)] by Part's own fillet /
    chamfer, the plain threaded part): a point is material of the result when it is in both
    (the grooves are what the thread took from the cylinder)."""
    cylinder = Part.makeCylinder(radius, 20)
    for kind, where, size in blends:
        z = 20.0 if where == "top" else 0.0
        edge = [
            e
            for e in cylinder.Edges
            if e.Curve.__class__.__name__ == "Circle" and abs(e.Vertexes[0].Point.z - z) < 1e-9
        ][0]
        cylinder = (
            cylinder.makeFillet(size, [edge])
            if kind == "fillet"
            else cylinder.makeChamfer(size, [edge])
        )
    return cylinder, threaded


def _points(radius, seed):
    rng = random.Random(seed)
    out = []
    for z0 in (0.0, 20.0):
        for _ in range(45):
            r = rng.uniform(radius - 2.0, radius + 0.1)
            a = rng.uniform(0.0, 6.283185307179586)
            z = z0 + (rng.uniform(0.0, 2.0) if z0 == 0.0 else -rng.uniform(0.0, 2.0))
            out.append(V(r * math.cos(a), r * math.sin(a), z))
    return out


def _near(shape, p, gap=1e-4):
    try:
        return any(sh.distToShape(Part.Vertex(p))[0] < gap for sh in shape.Shells)
    except Exception:
        return True


def _same_points(name, result, expected, points):
    blended, threaded = expected
    wrong, looked = [], 0
    for p in points:
        if _near(blended, p) or _near(threaded, p) or _near(result, p):
            continue
        looked += 1
        want = blended.isInside(p, 1e-9, True) and threaded.isInside(p, 1e-9, True)
        if bool(result.isInside(p, 1e-9, True)) != bool(want):
            wrong.append(p)
    return _print(
        looked > 60 and not wrong,
        "%s: point by point near both ends the cylinder with its blends, grooves cut "
        "(%d of %d points wrong%s)"
        % (name, len(wrong), looked, ": %s" % wrong[:2] if wrong else ""),
    )


def case_both_ends():
    headless, host = _host()
    doc, step = _threaded(headless, host, "ThreadEnds")
    threaded = step.Shape.copy()
    radius = _blank_radius(step)
    answer = _call(headless, host, "chamfer", "top", 1.0)
    _print(not answer["is_error"], "chamfer 1 at the top: %s" % answer["text"][:160])
    points = _points(radius or 4.9, 3)
    shapes = {}
    for tool, size in (
        ("fillet", 0.2),
        ("fillet", 0.5),
        ("fillet", 1.5),
        ("chamfer", 0.5),
        ("chamfer", 1.0),
    ):
        name = "%s %g at the bottom after the top's chamfer" % (tool, size)
        answer = _call(headless, host, tool, "bottom", size)
        if not _print(not answer["is_error"], "%s: built: %s" % (name, answer["text"][:200])):
            continue
        result = _body(doc).Shape.copy()
        _print(result.isValid() and len(result.Solids) == 1, "%s: one valid solid" % name)
        text = answer["text"].lower()
        _print("smaller" not in text, "%s: no advice to use a smaller size" % name)
        if radius is not None:
            _same_points(
                name,
                result,
                _expected(radius, threaded, [("chamfer", "top", 1.0), (tool, "bottom", size)]),
                points,
            )
        shapes[(tool, size)] = result
        headless.call("undo", {}, host)
    App.closeDocument(doc.Name)
    # the other order: the bottom first (the thread's own route), then the top's chamfer
    for tool, size in (("fillet", 0.5), ("chamfer", 1.0)):
        doc, step = _threaded(headless, host, "ThreadEndsOther")
        first = _call(headless, host, tool, "bottom", size)
        then = _call(headless, host, "chamfer", "top", 1.0)
        name = "%s %g at the bottom, then chamfer 1 at the top" % (tool, size)
        if not _print(
            not first["is_error"] and not then["is_error"],
            "%s: both built (%s | %s)" % (name, first["text"][:120], then["text"][:120]),
        ):
            App.closeDocument(doc.Name)
            continue
        other = _body(doc).Shape.copy()
        mine = shapes.get((tool, size))
        same = mine is not None and abs(other.Volume - mine.Volume) <= 1e-5 * mine.Volume
        _print(
            same,
            "%s: the same solid as the other order (%.5f vs %s mm3)"
            % (name, other.Volume, "%.5f" % mine.Volume if mine is not None else None),
        )
        if radius is not None:
            _same_points(
                name,
                other,
                _expected(radius, threaded, [("chamfer", "top", 1.0), (tool, "bottom", size)]),
                points,
            )
        App.closeDocument(doc.Name)


def _grooved_box():
    """A box 20 x 10 x 10 with a groove 1 wide and 1 deep along x, 0.005 mm behind its front
    top edge: the top face next to that edge is 0.005 mm wide."""
    box = Part.makeBox(20, 10, 10)
    return box.cut(Part.makeBox(20, 1, 1, V(0, 0.005, 9))).removeSplitter()


def _front_top(shape):
    for i, edge in enumerate(shape.Edges, start=1):
        ends = [v.Point for v in edge.Vertexes]
        if len(ends) == 2 and all(abs(p.y) < 1e-9 and abs(p.z - 10) < 1e-9 for p in ends):
            return "Edge%d" % i
    raise ValueError("no front top edge")


def case_no_size_fits():
    shape = _grooved_box()
    edge = _front_top(shape)
    for kind, options in (
        ("fillet", {"radius": 0.5}),
        ("chamfer", dict(blend.default_options("chamfer"), distance=0.5, distance2=0.5)),
    ):
        try:
            blend.trial(kind, blend.ShapeInfo(shape), [edge], options)
            _print(False, "%s 0.5 next to a 0.005 mm face: refused (it built)" % kind)
            continue
        except blend.BlendError as exc:
            text = str(exc)
        _print(
            "at any size" in text
            and "smaller" not in text.lower()
            and "too big" not in text
            and not value_limits.is_limit_error(text),
            "%s 0.5 next to a 0.005 mm face: refused, no size fits, said so: %s" % (kind, text),
        )
    headless, host = _host()
    for tool, args in (
        ("new_design", {"name": "Groove"}),
        ("primitive", {"kind": "box", "plane": "XY", "length": 20, "width": 10, "height": 10}),
        (
            "create_sketch",
            {"plane": "XY", "offset": 9, "geometry": [{"rect": [0, 0.005, 20, 1.005]}]},
        ),
        ("extrude", {"profile": "Sketch1", "distance": 1, "operation": "cut"}),
    ):
        answer = headless.call(tool, args, host)
        if answer["is_error"]:
            _print(False, "AI setup %s: %s" % (tool, answer["text"]))
            return
    doc = App.ActiveDocument
    made = _body(doc).Shape
    _print(
        abs(made.Volume - shape.Volume) < 1e-6,
        "the AI's grooved box is the same part " "(%.6f vs %.6f mm3)" % (made.Volume, shape.Volume),
    )
    answer = headless.call(
        "fillet",
        {
            "edges": {
                "type": "line",
                "parallel": [1, 0, 0],
                "at": [{"axis": "y", "value": 0}, {"axis": "z", "value": 10}],
                "count": 1,
            },
            "radius": 0.5,
        },
        host,
    )
    text = answer["text"]
    _print(
        answer["is_error"]
        and "at any size" in text
        and "smaller" not in text.lower()
        and "Largest" not in text,
        "AI fillet 0.5 there: refused, no size fits, said so: %s" % text[:300],
    )
    App.closeDocument(doc.Name)


def main():
    for case in (case_both_ends, case_no_size_fits):
        try:
            case()
        except Exception as exc:  # a case that breaks is a failed check, not a crash
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %r" % (case.__name__, exc))
            for doc in list(App.listDocuments().values()):
                App.closeDocument(doc.Name)
    print("fillet thread ends done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
