# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE's Scallop, Pencil, Spiral and Radial in real FreeCAD without a window (run by
Fission180Tests/unit/test_manufacture_surface_freecad.py) on a dome, a bowl, a steep wall with a
fillet and a free-form lofted knob: every path simulated against part and stock, the ball's
distance from the part's real shape measured along it, the ridges it leaves measured on the
shape, and what each option does. Prints "surface check BAD <what>" for every failed check and
"surface check done <n>". FISSION180_SURFACE_FILTER=shapes,tools,... runs only those groups."""

import math
import os
import random
import tempfile
import time
import traceback

import FreeCAD as App

from Fission180Tests.headless.manufacture_hunt_check import make_doc, simulate

V = App.Vector
KINDS = ("scallop", "pencil", "spiral", "radial")
TOLERANCE = 0.01
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "surface check %s %s%s"
        % ("ok" if ok else "BAD", what, (" (%s)" % (detail,)) if not ok and detail != "" else ""),
        flush=True,
    )


def main():
    chosen = [w for w in os.environ.get("FISSION180_SURFACE_FILTER", "").split(",") if w]
    for name, check in GROUPS:
        if chosen and name not in chosen:
            continue
        start = time.time()
        try:
            check()
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s raised %s" % (name, exc))
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
        print("surface check time %s %.0f s" % (name, time.time() - start), flush=True)
    print("surface check done %d" % _count[0], flush=True)


# -- the parts ----------------------------------------------------------------------------------
def dome():
    import Part

    plate = Part.makeBox(60, 50, 6)
    ball = Part.makeSphere(16, V(30, 25, 0))
    return plate.fuse(ball).common(Part.makeBox(60, 50, 30)).removeSplitter()


def bowl():
    import Part

    return Part.makeBox(60, 50, 20).cut(Part.makeSphere(18, V(30, 25, 22))).removeSplitter()


def wall():
    """An upright wall 12 mm high with a 4 mm fillet at its foot."""
    import Part

    s = Part.makeBox(60, 50, 6).fuse(Part.makeBox(24, 50, 18)).removeSplitter()
    foot = [
        e
        for e in s.Edges
        if all(abs(v.Point.x - 24) < 1e-6 and abs(v.Point.z - 6) < 1e-6 for v in e.Vertexes)
    ]
    return s.makeFillet(4.0, foot)


def knob():
    """A free-form knob: a loft through four waved rings."""
    import Part

    def ring(z, rx, ry, wave, turn):
        points = []
        for i in range(24):
            a = 2.0 * math.pi * i / 24.0
            r = 1.0 + wave * math.cos(5.0 * a + turn)
            points.append(V(30 + rx * r * math.cos(a), 25 + ry * r * math.sin(a), z))
        curve = Part.BSplineCurve()
        curve.interpolate(points, PeriodicFlag=True)
        return Part.Wire(curve.toShape())

    rings = [ring(4, 20, 17, 0.06, 0), ring(10, 17, 14, 0.08, 0.3)]
    rings += [ring(16, 11, 10, 0.05, 0.6), ring(20, 5, 4.5, 0.02, 0.9)]
    return Part.makeBox(60, 50, 6).fuse(Part.makeLoft(rings, True, False))


SHAPES = (("dome", dome), ("bowl", bowl), ("wall", wall), ("knob", knob))
# the ways the four strategies are made on the parts (no pencil: the 6 mm ball rolls through
# the bowl and through the wall's 4 mm fillet)
WAYS = {
    "scallop": {"cusp_height": 0.04},
    "pencil": {"pencil_stepovers": 1, "stepover": 0.5},
    "spiral": {"stepover": 1.0},
    "radial": {"angular_step": 6.0, "inner_limit": 1.0},
}
NO_PENCIL = ("bowl", "wall")


# -- helpers ------------------------------------------------------------------------------------
def start(shape, name):
    from fission180 import manufacture as cam

    doc, body = make_doc(shape, name)
    setup = cam.create_setup(doc, {"stock": {"mode": "relative", "side": 2, "top": 1, "bottom": 0}})
    return cam, doc, body, setup


def make(cam, setup, kind, tool, passes, what, geometry=None, heights=None, refs=()):
    options = {"tool": tool, "passes": passes, "geometry": geometry or {}, "heights": heights or {}}
    began = time.time()
    op = cam.add_operation(setup, kind, list(refs), options)
    errors = cam.generate([op])
    if errors:
        _print(False, what + ": made", errors)
        return None
    print("surface check time %s %.1f s" % (what, time.time() - began), flush=True)
    return op


def safe(cam, setup, op, what):
    stats, play, compared = simulate(cam, setup, [op])
    _print(stats["collisions"] == 0, what + ": no rapid move through material", play.collisions[:2])
    gouges = compared["gouges"]
    _print(gouges["cells"] == 0, what + ": nothing cut into the part", gouges)
    return stats, play


def cuts(cam, setup, op):
    """The cutting moves [(from, to)] of an operation, in the design's coordinates."""
    place = cam.frame(setup).placement
    out = []
    for seg in cam.segments(op):
        if seg["kind"] == "cut":
            points = [place.multVec(V(*p)) for p in seg["points"]]
            out += list(zip(points, points[1:]))
    return out


def along(moves, step):
    """Places along the moves, `step` apart."""
    out = []
    for a, b in moves:
        n = max(1, int((b - a).Length / step))
        out += [a + (b - a) * (k / float(n)) for k in range(n)]
    return out


def length(moves):
    return sum((b - a).Length for a, b in moves)


def nearest(shape, moves, radius, most=350):
    """How near the ball's middle comes to the part's real shape along the path."""
    import Part

    places = along(moves, 0.4)
    random.seed(3)
    some = places if len(places) <= most else random.sample(places, most)
    least = 1e9
    for p in some:
        middle = p + V(0, 0, radius)
        far = shape.distToShape(Part.Vertex(middle))[0]
        least = min(least, -far if shape.isInside(middle, 1e-7, False) else far)
    return least


def ridges(shape, moves, radius, count=260):
    """[(what is left on the part, where)] at places all over the part the ball can touch."""
    import numpy as np
    import Part

    places = np.array([[p.x, p.y, p.z + radius] for p in along(moves, 0.08)])
    random.seed(5)
    out, faces = [], [f for f in shape.Faces]
    area = [f.Area for f in faces]
    tries = 0
    while len(out) < count and tries < 40 * count:
        tries += 1
        face = random.choices(faces, area)[0]
        u0, u1, v0, v1 = face.ParameterRange
        u, v = random.uniform(u0, u1), random.uniform(v0, v1)
        if not face.isPartOfDomain(u, v):
            continue
        p, n = face.valueAt(u, v), face.normalAt(u, v)
        middle = p + n * radius
        # (the bottom and the outer sides are not this path's; nor where the ball does not fit)
        if n.z < 0.15 or not (0 <= middle.x <= 60 and 0 <= middle.y <= 50):
            continue
        if shape.distToShape(Part.Vertex(middle))[0] < radius - 1e-3:
            continue
        near = np.sqrt(((places - np.array([p.x, p.y, p.z])) ** 2).sum(axis=1).min()) - radius
        out.append((float(near), p))
    return sorted(out, key=lambda r: -r[0])


# -- every strategy on every part ----------------------------------------------------------------
def check_shapes():
    from fission180 import manufacture_core as core

    ball = core.make_tool("ball", 6)
    for name, shape_of in SHAPES:
        shape = shape_of()
        _print(shape.isValid() and len(shape.Solids) == 1, name + ": a sound part")
        cam, _doc, body, setup = start(shape, "Surface" + name.title())
        for kind in KINDS:
            what = "%s, %s" % (name, kind)
            if kind == "pencil" and name in NO_PENCIL:
                op = cam.add_operation(setup, kind, [], {"tool": ball})
                errors = cam.generate([op])
                said = " ".join(errors.values())
                _print("no inner corner" in said, what + ": says there is no corner", errors)
                cam.delete_operation(op)
                continue
            op = make(cam, setup, kind, ball, WAYS[kind], what)
            if op is None:
                continue
            moves = cuts(cam, setup, op)
            stats, _play = safe(cam, setup, op, what)
            near = nearest(body.Shape, moves, 3.0)
            print("surface check found %s: the ball %.4f mm off, %.0f mm of cuts, %s" % (
                what, near - 3.0, length(moves), "%.0f s" % stats["time_s"]), flush=True)
            _print(near > 3.0 - TOLERANCE - 0.002, what + ": the ball stays off the shape", near)
            data = cam.result(op) or {}
            _print(stats["time_s"] > 0, what + ": a time",
                   stats)
            _print(not data.get("error"), what + ": no error kept", data.get("error"))
            if kind == "scallop":
                left = ridges(body.Shape, moves, 3.0)
                print("surface check found %s: ridges at %d places, middle %.4f, highest %.4f" % (
                    what, len(left), left[len(left) // 2][0], left[0][0]), flush=True)
                _print(len(left) > 200, what + ": ridges measured", len(left))
                _print(
                    left[0][0] <= 0.04 + TOLERANCE,
                    what + ": the ridges are under the Cusp Height",
                    left[:3],
                )
            cam.delete_operation(op)


# -- bull nose and flat end mills ------------------------------------------------------------------
def check_tools():
    from fission180 import manufacture_core as core

    bull = core.make_tool("bull", 6, corner_radius=1.0)
    flat = core.make_tool("flat", 6)
    for name, shape_of in (("wall", wall), ("knob", knob)):
        cam, _doc, body, setup = start(shape_of(), "Tools" + name.title())
        for tool in (bull, flat):
            for kind in KINDS:
                what = "%s, %s, %s" % (name, kind, tool["type"])
                passes = dict(WAYS[kind], cusp_height=None) if kind == "scallop" else WAYS[kind]
                passes = {k: v for k, v in passes.items() if v is not None}
                if kind == "scallop":
                    passes["stepover"] = 0.8
                if kind == "pencil" and name == "wall":
                    passes = dict(passes, overthickness=3.5)
                op = make(cam, setup, kind, tool, passes, what)
                if op is not None:
                    safe(cam, setup, op, what)
                    cam.delete_operation(op)


GROUPS = (
    ("shapes", check_shapes),
    ("tools", check_tools),
)
