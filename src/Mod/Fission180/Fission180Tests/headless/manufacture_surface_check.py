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
    """The moves [(from, to)] an operation makes at a feed, in the design's coordinates."""
    place = cam.frame(setup).placement
    out = []
    for seg in cam.segments(op):
        if seg["kind"] != "rapid":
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
                    passes = dict(passes, overthickness=4.5)
                op = make(cam, setup, kind, tool, passes, what)
                if op is not None:
                    safe(cam, setup, op, what)
                    cam.delete_operation(op)


# -- the boundary, the heights, stock to leave, rest --------------------------------------------
def check_limits():
    from fission180 import manufacture_core as core

    ball = core.make_tool("ball", 6)
    cam, _doc, body, setup = start(dome(), "SurfaceLimits")
    round_ = [
        "Face%d" % i
        for i, f in enumerate(body.Shape.Faces, 1)
        if f.Surface.TypeId == "Part::GeomSphere"
    ][0]
    rim = math.sqrt(16.0**2 - 6.0**2)  # (where the dome stands on the plate)
    ways = {"scallop": {"stepover": 1.5}, "spiral": {"stepover": 1.5}, "radial": {"angular_step": 9}}

    def reach(op):
        return max(math.hypot(p.x - 30, p.y - 25) for m in cuts(cam, setup, op) for p in m)

    for kind, passes in ways.items():
        for where, more in (("inside", -3.0), ("center", 0.0), ("outside", 3.0)):
            what = "%s, boundary, tool %s" % (kind, where)
            geometry = {"boundary": "selection", "containment": where}
            op = make(cam, setup, kind, ball, passes, what, geometry, refs=[(body, round_)])
            if op is None:
                continue
            far = reach(op)
            _print(abs(far - (rim + more)) < 0.06, what + ": goes up to it", (far, rim + more))
            safe(cam, setup, op, what)
            cam.delete_operation(op)
    geometry = {"boundary": "selection", "containment": "center", "boundary_offset": 2.0}
    op = make(cam, setup, "scallop", ball, ways["scallop"], "offset", geometry, refs=[(body, round_)])
    _print(abs(reach(op) - rim - 2.0) < 0.06, "Additional Offset: 2 mm further", reach(op))
    cam.delete_operation(op)

    # Stock to Leave: the same on walls and floor, and more on the floor
    ways["pencil"] = {}
    for kind, passes in ways.items():
        what = kind + ", stock to leave"
        left = dict(passes, stock_to_leave=True, radial_stock=0.4, axial_stock=0.4)
        op = make(cam, setup, kind, ball, left, what)
        near = nearest(body.Shape, cuts(cam, setup, op), 3.0)
        _print(3.4 - TOLERANCE - 0.002 < near < 3.42, what + ": 0.4 mm everywhere", near - 3.0)
        cam.delete_operation(op)
    left = dict(ways["scallop"], stock_to_leave=True, radial_stock=0.0, axial_stock=0.7)
    op = make(cam, setup, "scallop", ball, left, "axial stock")
    low = min(p.z for m in cuts(cam, setup, op) for p in m)
    _print(abs(low - 6.7) < 0.02, "Axial Stock: 0.7 mm on the floor", low)
    cam.delete_operation(op)

    # the heights: nothing under the Bottom, nothing over the Top
    for kind in ("scallop", "spiral", "radial"):
        heights = {"bottom": {"from": "model_bottom", "offset": 8.0}}
        heights["top"] = {"from": "model_top", "offset": -2.0}
        op = make(cam, setup, kind, ball, ways[kind], kind + ", heights", heights=heights)
        z = [p.z for m in cuts(cam, setup, op) for p in m if m[0].z <= 14.001 and m[1].z <= 14.001]
        _print(min(z) > 7.98 and max(z) > 13.9, kind + ": between Bottom and Top", (min(z), max(z)))
        safe(cam, setup, op, kind + ", heights")
        cam.delete_operation(op)

    # Rest Machining: only the corner a bigger ball did not get into
    for kind in ("scallop", "radial"):
        whole = make(cam, setup, kind, ball, ways[kind], kind + ", all of it")
        geometry = {"rest": True, "rest_diameter": 16.0, "rest_corner": 8.0}
        op = make(cam, setup, kind, ball, ways[kind], kind + ", rest", geometry)
        if op is None:
            continue
        some, all_ = length(cuts(cam, setup, op)), length(cuts(cam, setup, whole))
        _print(0.02 * all_ < some < 0.6 * all_, kind + ", rest: only a part of it", (some, all_))
        safe(cam, setup, op, kind + ", rest")
        cam.delete_operation(op)
        cam.delete_operation(whole)
    before = make(cam, setup, "scallop", core.make_tool("ball", 12), {"stepover": 1.0}, "a big ball")
    geometry = {"rest": True, "rest_source": "operations", "rest_ignore": 0.1}
    op = make(cam, setup, "scallop", ball, ways["scallop"], "rest of operations", geometry)
    if op is not None and before is not None:
        far = [abs(math.hypot(p.x - 30, p.y - 25) - rim) for m in cuts(cam, setup, op) for p in m]
        _print(sum(f < 7.0 for f in far) > 0.9 * len(far), "rest of operations: round the foot")
        stats, play, compared = simulate(cam, setup, [before, op])
        _print(stats["collisions"] == 0, "rest of operations: no rapid through material")
        _print(compared["gouges"]["cells"] == 0, "rest of operations: nothing cut into the part")


# -- what each option does ----------------------------------------------------------------------
def check_options():
    from fission180 import manufacture_core as core

    ball = core.make_tool("ball", 6)
    cam, _doc, body, setup = start(dome(), "SurfaceOptions")

    def runs(kind, passes, geometry=None, what=None):
        """The operation's stretches of cutting as lists of places."""
        op = make(cam, setup, kind, ball, passes, what or "%s %s" % (kind, passes), geometry)
        out = []
        if op is None:
            return out
        for a, b in cuts(cam, setup, op):
            if math.hypot(b.x - a.x, b.y - a.y) < 1e-6 and abs(b.z - a.z) > 1.0:
                continue  # (straight down into the material)
            if out and (out[-1][-1] - a).Length < 1e-6:
                out[-1].append(b)
            else:
                out.append([a, b])
        cam.delete_operation(op)
        return out

    def flat(places, x=30.0, y=25.0):
        return [math.hypot(p.x - x, p.y - y) for p in places]

    def turned(places, x=30.0, y=25.0):
        """How far round the middle it goes, against the clock, in degrees."""
        total = 0.0
        for a, b in zip(places, places[1:]):
            one, two = math.atan2(a.y - y, a.x - x), math.atan2(b.y - y, b.x - x)
            total += (two - one + math.pi) % (2.0 * math.pi) - math.pi
        return math.degrees(total)

    for kind, passes in (("scallop", {"stepover": 1.5}), ("spiral", {"stepover": 1.5})):
        for order in ("outside_in", "inside_out"):
            for direction in ("climb", "conventional"):
                what = "%s, %s, %s" % (kind, order, direction)
                found = runs(kind, dict(passes, order=order, direction=direction))
                places = [p for r in found for p in r]
                n = max(1, len(places) // 10)
                first, last = sum(flat(places[:n])) / n, sum(flat(places[-n:])) / n
                _print(
                    (first > last + 5) if order == "outside_in" else (last > first + 5),
                    what + ": from the right end",
                    (first, last),
                )
                # climb: what is still to cut on the right. Outwards: against the clock
                round_ = sum(turned(r) for r in found)
                left = (direction == "climb") == (order == "inside_out")
                _print(round_ * (1 if left else -1) > 900, what + ": goes round that way", round_)

    ways = {"angular_step": 10.0, "inner_limit": 4.0, "outer_limit": 12.0}
    found = runs("radial", dict(ways, both_ways=False))
    _print(len(found) == 36, "radial: a pass every 10 degrees", len(found))
    _print(all(r[0].Length and flat(r)[0] < flat(r)[-1] for r in found), "radial: outwards")
    r = [v for some in found for v in flat(some)]
    _print(min(r) > 3.99 and max(r) < 12.01, "radial: between its limits", (min(r), max(r)))
    angles = [math.degrees(math.atan2(some[0].y - 25, some[0].x - 30)) for some in found]
    steps = [(b - a) % 360.0 for a, b in zip(angles, angles[1:])]
    _print(all(abs(s - 350.0) < 0.1 for s in steps), "radial, climb: with the clock", steps[:3])
    found = runs("radial", dict(ways, both_ways=False, direction="conventional"))
    angles = [math.degrees(math.atan2(some[0].y - 25, some[0].x - 30)) for some in found]
    steps = [(b - a) % 360.0 for a, b in zip(angles, angles[1:])]
    _print(all(abs(s - 10.0) < 0.1 for s in steps), "radial, conventional: against it", steps[:3])
    found = runs("radial", dict(ways, both_ways=False, order="outside_in"))
    _print(all(flat(r)[0] > flat(r)[-1] for r in found), "radial: inwards")
    zigzag = runs("radial", dict(ways, both_ways=True))
    _print(len(zigzag) < 4, "radial, Both Ways: from pass to pass without lifting", len(zigzag))
    found = runs("radial", dict(ways, both_ways=False), {"center": [20, 20, 0]})
    r = [v for some in found for v in flat(some, 20, 20)]
    _print(min(r) > 3.99 and max(r) < 12.01, "radial: round the Center Point", (min(r), max(r)))
    found = runs("spiral", {"stepover": 2.0, "inner_limit": 3, "outer_limit": 9}, {"center": [22, 20]})
    r = [v for some in found for v in flat(some, 22, 20)]
    _print(min(r) > 2.99 and max(r) < 9.01, "spiral: center and limits", (min(r), max(r)))
    _print(abs(abs(sum(turned(s, 22, 20) for s in found)) - 1080) < 5, "spiral: a turn a stepover")

    fine, rough = (sum(len(r) for r in runs("spiral", {"stepover": 2.0, "tolerance": t}))
                   for t in (0.005, 0.1))
    _print(fine > 1.7 * rough, "Tolerance: more moves for a finer one", (fine, rough))

    # Cusp Height sets the Stepover, and is not kept itself
    op = cam.add_operation(setup, "scallop", [], {"tool": ball, "passes": {"cusp_height": 0.02}})
    passes = cam.op_data(op)["options"]["passes"]
    _print(
        abs(passes["stepover"] - 0.83 * 2 * math.sqrt(6 * 0.02 - 0.0004)) < 1e-6
        and passes["cusp_height"] is None,
        "Cusp Height: sets the Stepover",
        passes["stepover"],
    )
    cam.delete_operation(op)

    # Pencil: the ring at the dome's foot, 68 degrees sharp
    one = runs("pencil", {})
    ring = flat([p for r in one for p in r])
    want = math.sqrt(19.0**2 - 9.0**2)  # (the ball on the plate and on the dome)
    _print(len(one) == 1 and max(abs(r - want) for r in ring) < 0.02, "pencil: along the foot",
           (min(ring), max(ring), want))
    op = cam.add_operation(setup, "pencil", [], {"tool": ball, "passes": {"bitangency": 75}})
    said = " ".join(cam.generate([op]).values())
    _print("no inner corner" in said, "Bitangency Angle: a shallower corner is left", said)
    cam.delete_operation(op)
    more = runs("pencil", {"pencil_stepovers": 2, "stepover": 0.5})
    ring = flat([p for r in more for p in r])
    long_one, long_more = (sum(length(list(zip(r, r[1:]))) for r in some) for some in (one, more))
    _print(4.4 < long_more / long_one < 6.0, "Number of Stepovers: two passes on each side",
           long_more / long_one)
    _print(want - 1.1 < min(ring) < want - 0.4 and abs(max(ring) - want - 1.0) < 0.1,
           "pencil: a Stepover apart", (min(ring) - want, max(ring) - want))

    cam, _doc, body, setup = start(wall(), "SurfaceThick")
    found = runs("pencil", {"overthickness": 2.0})
    x = [p.x for r in found for p in r]
    # (the ball's middle 1 mm from the round's, 45 degrees down)
    _print(
        bool(x) and max(abs(v - 28 + math.sqrt(0.5)) for v in x) < 0.05,
        "Overthickness: along the middle of the rounded foot",
        (min(x), max(x)) if x else "nothing",
    )


# -- the program, and the design saved and opened again ------------------------------------------
def check_program():
    from fission180 import manufacture_core as core

    folder = tempfile.mkdtemp(prefix="fission180-surface-")
    cam, doc, body, setup = start(knob(), "SurfaceProgram")
    ball = core.make_tool("ball", 6)
    made = {
        kind: make(cam, setup, kind, ball, passes, kind, {"center": [31, 24, 0]})
        for kind, passes in (
            ("scallop", {"stepover": 1.5}),
            ("pencil", {}),
            ("spiral", {"stepover": 2.0}),
            ("radial", {"angular_step": 12.0}),
        )
    }
    paths = {kind: cam.toolpath(op) for kind, op in made.items()}
    for post in ("grbl", "linuxcnc"):
        path = os.path.join(folder, post + ".nc")
        out = cam.post_process(setup, post, "mm", None, None, None, path)
        problems = (out.get("check") or {}).get("problems")
        _print(not problems and os.path.getsize(path) > 10000, post + ": posted", problems)
        text = open(path, encoding="utf-8").read()
        _print(text.count("G1") > 500 and "nan" not in text.lower(), post + ": its moves")
    file = os.path.join(folder, "knob.FCStd")
    doc.saveAs(file)
    names = {kind: op.Name for kind, op in made.items()}
    App.closeDocument(doc.Name)
    doc = App.openDocument(file)
    for kind, name in names.items():
        op = doc.getObject(name)
        _print(cam.state(op) == "valid", kind + ": still up to date after opening", cam.state(op))
        _print(cam.toolpath(op) == paths[kind], kind + ": its path is kept")
        kept = cam.op_data(op)["options"]["geometry"]["center"]
        _print(kept == [[31.0, 24.0, 0.0]], kind + ": its center is kept", kept)
    # the part changes: the paths are out of date, and are made for the new shape
    op = doc.getObject(names["scallop"])
    doc.getObject("Base").Shape = dome()
    doc.recompute()
    _print(cam.state(op) == "stale", "the part changed: out of date", cam.state(op))
    errors = cam.generate([op])
    _print(not errors and cam.toolpath(op) != paths["scallop"], "made again for it", errors)
    safe(cam, cam.setup_of(op), op, "made again")


GROUPS = (
    ("shapes", check_shapes),
    ("tools", check_tools),
    ("limits", check_limits),
    ("options", check_options),
    ("program", check_program),
)
