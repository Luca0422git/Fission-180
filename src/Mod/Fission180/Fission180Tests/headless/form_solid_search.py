# SPDX-License-Identifier: LGPL-2.1-or-later
"""Finish Form, searched for what breaks it, in real FreeCAD without a window (Fission180Tests/unit/
test_form_search_freecad.py runs a few of them).

A case is a seed: a shape (box, tube with its holes filled, ball, ring, quadball, pipe, a bent sheet with
a thickness, a profile turned or drawn out), sometimes with a symmetry, then one to eight edits a person
would do (points, edges and faces moved, turned, scaled; new faces pulled out; lines put in; creases;
bridges and tunnels; a face deleted and the hole filled; bevels; flat faces; thin and nearly flat
ones), sent as the AI connector sends them. So each case is a list of edits one can read and do by hand.

What a closed cage without a note must give (`judge`):
  * one closed solid for each body, the right way out, sound for BRepCheck and for the check with the
    boolean test (`Shape.check(True)`);
  * the volume of the limit surface, measured from its small faces, to 1 in 10,000;
  * no small face of the limit surface runs through another (FreeCAD's Mesh module: not our code), and
    no place on the solid's faces is further from that surface than 2 in 1,000 of the body's size.
What a cage with a note must give: no solid, and a sentence.

    freecadcmd -c "from Fission180Tests.headless import form_solid_search as s; s.search(0, 200)"
    freecadcmd -c "from Fission180Tests.headless import form_solid_search as s; s.shrink(17)"

Each case runs in a process of its own: a crash or a hang of the kernel is a finding, not the end."""

import json
import os
import pickle
import select
import signal
import sys
import time

import numpy as np

LIMIT = 90  # seconds for one case
VOLUME = 1e-4  # how far the solid's volume may be from the surface's
SUMMED = 5e-3  # and FreeCAD's sum of it, which looks at a fixed number of places on a face


# -------------------------------------------------------------------- what a person does
def _r(x, digits=2):
    return round(float(x), digits)


def _some(r, *items):
    return items[int(r.integers(len(items)))]


def start(r):
    """The first edits: a closed body as a rule."""
    kind = _some(r, "box", "box", "box", "tube", "sphere", "torus", "quadball", "pipe", "sheet", "revolve", "extrude")
    n = lambda a=1, b=4: int(r.integers(a, b + 1))  # noqa: E731
    size = lambda a=15, b=70: _r(r.uniform(a, b), 1)  # noqa: E731
    mirror = {"symmetry": "Mirror"} if r.random() < 0.25 else {}
    if kind == "box":
        return [dict(do="box", length=size(), width=size(), height=size(5, 50), length_faces=n(), width_faces=n(),
                     height_faces=n(1, 3), **mirror)]  # fmt: skip
    if kind == "tube":
        d, h = size(), size(10, 80)
        out = [dict(do="cylinder", diameter=d, height=h, diameter_faces=_some(r, 4, 6, 8, 12), height_faces=n())]
        mode = _some(r, "Reduced Star", "Fill Star", "Collapse")
        return out + [{"do": "fill_hole", "pick": {"edges": {"rim": [d / 2, 0, z]}}, "mode": mode} for z in (0, h)]
    if kind == "sphere":
        return [dict(do="sphere", diameter=size(), longitude_faces=_some(r, 4, 6, 8), latitude_faces=_some(r, 3, 4, 8),
                     **mirror)]  # fmt: skip
    if kind == "torus":
        return [dict(do="torus", diameter_1=size(30, 80), diameter_2=size(4, 14),
                     diameter_1_faces=_some(r, 6, 8, 12), diameter_2_faces=_some(r, 4, 6, 8))]  # fmt: skip
    if kind == "quadball":
        return [dict(do="quadball", diameter=size(), span_faces=n(1, 4))]
    if kind == "pipe":
        k = n(2, 4)
        at = np.cumsum(r.uniform(-30, 30, (k, 3)) + [25, 0, 0], axis=0)
        return [dict(do="pipe", curves=[[_r(x, 1) for x in p] for p in at], diameter=size(4, 14),
                     end_type=_some(r, "Square", "Spike"), segments=n(0, 3))]  # fmt: skip
    if kind == "sheet":
        out = [dict(do="plane", length=size(), width=size(), length_faces=n(1, 4), width_faces=n(1, 4))]
        for _ in range(n(0, 3)):
            out.append({"do": "move", "pick": {"points": [_place(r, 20)]}, "by": [0, 0, _r(r.uniform(-15, 15), 1)]})
        return out + [dict(do="thicken", thickness=_r(r.uniform(0.6, 6), 1), kind=_some(r, "Sharp", "Soft"))]
    if kind == "revolve":
        k = n(3, 5)
        z = np.sort(r.uniform(0, 60, k))
        curve = [[_r(r.uniform(6, 30), 1), 0, _r(a, 1)] for a in z]
        return [dict(do="revolve", curves=curve, axis="Z", revolve_faces=_some(r, 6, 8), faces=n(2, 5))] + [
            {"do": "fill_hole", "pick": {"edges": {"rim": p}}, "mode": _some(r, "Fill Star", "Reduced Star")}
            for p in (curve[0], curve[-1])]  # fmt: skip
    k = n(4, 7)
    turn = np.sort(r.uniform(0, 2 * np.pi, k))
    ring = [[_r(a * np.cos(t), 1), _r(a * np.sin(t), 1), 0] for a, t in zip(r.uniform(10, 30, k), turn)]
    h = size(5, 40)
    return [dict(do="extrude", curves=ring + ring[:1], distance=h, faces=2 * n(2, 5), front_faces=n(1, 3))] + [
        {"do": "fill_hole", "pick": {"edges": {"rim": [ring[0][0], ring[0][1], z]}}, "mode": "Fill Star"} for z in (0, h)]


def _place(r, half):
    return [_r(x) for x in r.uniform(-half, half, 3)]


def _spot(r, places, kind):
    rows = places.of(kind)
    return [_r(x, 3) for x in rows[int(r.integers(len(rows)))]]


def edit(r, cage):
    """One edit a person might do to this cage now."""
    from fission180 import form_script as fs

    places = fs.Places(cage)
    size = places.size
    spot = lambda kind: _spot(r, places, kind)  # noqa: E731
    way = lambda share: [_r(x) for x in r.normal(size=3) * share * size]  # noqa: E731
    kind = _some(r, "move", "move", "move", "move", "pull", "pull", "pull", "insert", "insert", "subdivide", "crease",
                 "crease", "bridge", "hole", "bevel", "slide", "smooth", "flatten", "flat", "point", "turn", "tunnel",
                 "uncrease", "mirror", "thin", "rough")  # fmt: skip
    if kind == "move":
        what = _some(r, "points", "points", "edges", "faces")
        some = {what: [spot(what) for _ in range(int(r.integers(1, 4)))]}
        if r.random() < 0.5:
            return {"do": "move", "pick": some, "out": _r(r.uniform(-0.25, 0.4) * size)}
        return {"do": "move", "pick": some, "by": way(0.12)}
    if kind == "turn":
        out = {"do": "move", "pick": {"faces": [spot("faces")]}, "turn": [_r(x, 0) for x in r.uniform(-40, 40, 3)]}
        return dict(out, scale=_r(r.uniform(0.4, 1.6))) if r.random() < 0.6 else out
    if kind == "pull":
        out = {"do": "pull_out", "pick": {"faces": [spot("faces")]}, "out": _r(r.uniform(-0.15, 0.5) * size)}
        return dict(out, scale=_r(r.uniform(0.3, 1.3))) if r.random() < 0.5 else out
    if kind == "insert":
        way_ = _some(r, "loop", "loop", None)
        e = spot("edges")
        return {"do": "insert_edge", "pick": {"edges": {way_: e} if way_ else [e]}, "mode": _some(r, "Simple", "Exact"),
                "side": _some(r, "Single", "Both"), "at": _some(r, 0.5, 0.5, 0.2, 0.8, -0.5, 0.05)}  # fmt: skip
    if kind == "subdivide":
        return {"do": "subdivide", "pick": {"faces": [spot("faces")]}, "mode": _some(r, "Simple", "Exact")}
    if kind == "crease":
        e = spot("edges")
        return {"do": "crease", "pick": {"edges": _some(r, {"loop": e}, {"around": [spot("faces")]}, [e])}}
    if kind == "uncrease":
        return {"do": "un_crease", "pick": {"edges": "all"}}
    if kind in ("bridge", "tunnel"):
        a = int(r.integers(len(cage.faces)))
        there, ways = places.of("faces"), places.ways["faces"]
        gap = there - there[a]
        facing = (ways @ ways[a]) + (0.3 * np.linalg.norm(gap, axis=1) / size if kind == "bridge" else 0)
        touch = np.array([bool(set(f) & set(cage.faces[a])) for f in cage.faces])
        facing[touch] = 9
        b = int(np.argmin(facing))
        return {"do": "bridge", "side_one": {"faces": [[_r(x, 3) for x in there[a]]]},
                "side_two": {"faces": [[_r(x, 3) for x in there[b]]]}, "faces": int(r.integers(1, 4))}  # fmt: skip
    if kind == "hole":
        return {"do": "erase_fill", "pick": {"faces": [spot("faces")]}, "mode": _some(r, "Reduced Star", "Fill Star", "Collapse")}
    if kind == "bevel":
        return {"do": "bevel_edge", "pick": {"edges": {"loop": spot("edges")}}, "at": _some(r, 0.5, 0.2, 0.8),
                "segments": int(r.integers(1, 3))}  # fmt: skip
    if kind == "slide":
        return {"do": "slide_edge", "pick": {"edges": {"loop": spot("edges")}}, "at": _some(r, 0.3, -0.3, 0.7)}
    if kind == "smooth":
        return {"do": "smooth", "pick": {"faces": "all" if r.random() < 0.5 else [spot("faces")]}}
    if kind == "rough":  # (a hand that goes over the whole body)
        return {"do": "move", "pick": {"points": [spot("points")]}, "by": way(0.2), "soft": _r(0.5 * size)}
    if kind == "flatten":
        way_ = [0, 0, 0]
        way_[int(r.integers(3))] = _some(r, 1, -1)
        return {"do": "flatten", "pick": {"points": {"facing": way_}}}
    if kind == "flat":  # (nearly flat: a hair's breadth out)
        return {"do": "move", "pick": {"points": [spot("points")]}, "out": _some(r, 1e-3, 1e-4, 1e-6, -1e-5)}
    if kind == "thin":  # (one side pressed towards the other)
        return {"do": "move", "pick": {"points": {"facing": [0, 0, 1], "within": 80}}, "scale": [1, 1, _r(r.uniform(0.05, 0.6))]}
    if kind == "point":
        f = cage.faces[int(r.integers(len(cage.faces)))]
        p = places.points[list(f)]
        ends = [(p[0] + p[1]) / 2, (p[2] + p[len(f) - 1]) / 2] if r.random() < 0.6 else [p[0], p[2]]
        return {"do": "insert_point", "pick": {"points" if ends[0] is p[0] else "edges": [[_r(x, 3) for x in q] for q in ends]}}
    return {"do": "mirror_duplicate", "plane": _some(r, "XY", "XZ", "YZ")}


def case(seed):
    """(the edits that were made, the cage)."""
    from fission180 import form_cage as fc, form_script as fs

    r = np.random.default_rng(seed)
    cage, last, done = fc.Cage([], []), None, []
    for one in start(r):
        try:
            cage, last, _note = fs.one(cage, one, last)
        except fc.FormError:  # (a hole that cannot be filled so: a surface then)
            continue
        done.append(one)
    for _ in range(int(r.integers(0, 9))):
        if len(cage.faces) > 400:
            break
        one = edit(r, cage)
        try:
            new, after, _note = fs.one(cage, one, last)
        except fc.FormError:
            continue
        if new.faces:
            cage, last = new, after
            done.append(one)
    return done, cage


def replay(edits):
    from fission180 import form_cage as fc, form_script as fs

    cage, last = fc.Cage([], []), None
    for one in edits:
        try:
            cage, last, _note = fs.one(cage, one, last)
        except fc.FormError:
            continue
    return cage


# -------------------------------------------------------------------- is it right
def surface_mesh(cage):
    """The limit surface as many small triangles, as FreeCAD's own mesh."""
    import FreeCAD as App
    import Mesh
    from fission180 import form_subdiv as fs

    made = fs.Refined(cage, 4 if len(cage.faces) < 150 else 3)
    q = made.quads
    rows = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]).tolist()
    return Mesh.Mesh(([App.Vector(*p) for p in made.points.tolist()], [tuple(r) for r in rows]))


def crossed(cage, size):
    """How long the longest line is where the surface runs through itself (0: nowhere)."""
    rows = surface_mesh(cage).getSelfIntersections()
    return max([(r[2] - r[3]).Length for r in rows if (r[2] - r[3]).Length > 1e-6 * size], default=0.0)


def off_surface(shape, cage, finer=0):
    """How far the solid's faces are from the surface at most, mm (from places all over them). `finer`: the
    small faces it is held against are halved so many times more."""
    from scipy.spatial import cKDTree

    from fission180 import form_subdiv as fs

    made = fs.Refined(cage, finer + (5 if len(cage.faces) < 60 else 4 if len(cage.faces) < 250 else 3))
    p, q = made.points, made.quads
    tree, spots = cKDTree(p[q].mean(axis=1)), []
    for face in shape.Faces:
        if "Plane" in face.Surface.TypeId:
            continue
        a, b, c, d = face.ParameterRange
        spots += [tuple(face.Surface.value(a + (b - a) * u, c + (d - c) * v))
                  for u in np.linspace(0.02, 0.98, 13) for v in np.linspace(0.02, 0.98, 13)]  # fmt: skip
    if not spots:
        return 0.0
    spots = np.array(spots)
    most = 0.0
    for start_ in range(0, len(spots), 4000):  # (long, narrow small faces: the nearest middle is not the nearest)
        some = spots[start_ : start_ + 4000]
        near = tree.query(some, min(40, len(q)))[1].reshape(len(some), -1)
        gaps = [_to_triangles(some[:, None], p[q[near][..., [0, *two]]]) for two in ((1, 2), (2, 3))]
        most = max(most, float(np.minimum(*gaps).min(axis=1).max()))
    return most


def _to_triangles(place, corner):
    """The distance of places (..., 3) from triangles (..., 3, 3)."""
    a, u, v = corner[..., 0, :], corner[..., 1, :] - corner[..., 0, :], corner[..., 2, :] - corner[..., 0, :]
    dot = lambda x, y: (x * y).sum(axis=-1)  # noqa: E731
    best = np.full(np.broadcast_shapes(place.shape, a.shape)[:-1], np.inf)
    for one, way in ((a, u), (a, v), (a + u, v - u)):  # its sides
        t = np.clip(dot(place - one, way) / np.maximum(dot(way, way), 1e-300), 0, 1)
        best = np.minimum(best, np.linalg.norm(place - one - t[..., None] * way, axis=-1))
    normal = np.cross(u, v)
    whole = np.maximum(dot(normal, normal), 1e-300)
    x, y = dot(np.cross(place - a, v), normal) / whole, dot(np.cross(u, place - a), normal) / whole
    inside = (x >= 0) & (y >= 0) & (x + y <= 1)
    return np.where(inside, np.minimum(best, np.abs(dot(place - a, normal)) / np.sqrt(whole)), best)


def judge(cage):
    """(a word for what is wrong or "", more about it) of a visit's cage, body by body."""
    from fission180 import form_visit

    said = []
    for body, part in form_visit.Visit().with_cage(cage).parts():
        wrong, more = judge_body(part)
        if wrong:
            return wrong, more
        said.append(str(more))
    return "", next((s for s in said if s.startswith("said")), said[0] if said else "empty")


def judge_body(cage):
    from fission180 import form
    from Fission180Tests.headless import form_solid_measure as m

    made, note = form.shaped(cage)
    shape = made.shape
    closed = cage.is_closed()
    size = float(np.ptp(cage.points, axis=0).max())
    long = crossed(cage, size)
    if note:
        if shape.Solids:
            return "solid with a note", note
        return ("", "said: " + note[:30]) if long else ("said for nothing", note)
    if long:
        return "crosses, not said", "%.3g of %.3g mm" % (long, size)
    if not shape.isValid():
        return "not valid", ""
    if not closed:
        return ("", "open") if not shape.Solids else ("open but a solid", "")
    if len(shape.Solids) != 1 or len(shape.Shells) != 1 or not shape.Shells[0].isClosed():
        return "not one closed solid", (len(shape.Solids), len(shape.Shells))
    try:
        shape.check(True)
    except Exception as err:
        return "boolean check", str(err)[:300].replace("\n", " ")
    true, there = m.volume_of(cage), m.exact_volume(shape)
    if shape.Volume <= 0 or there <= 0:
        return "inside out", (shape.Volume, there)
    if abs(there / abs(true) - 1) > VOLUME:
        return "volume", "%.6g of %.6g: %.1e" % (there, true, there / abs(true) - 1)
    if abs(shape.Volume / there - 1) > SUMMED:
        return "FreeCAD's volume", "%.6g of %.6g: %.1e" % (shape.Volume, there, shape.Volume / there - 1)
    for finer in (0, 1, 2):  # (long faces: the small flat ones are far off themselves)
        off = off_surface(shape, cage, finer)
        if off <= 2e-3 * size:
            break
    else:
        return "off the surface", "%.3g of %.3g mm" % (off, size)
    return "", "good"


# -------------------------------------------------------------------- one process a case
def apart(work, seconds=LIMIT):
    """work()'s answer from a process of its own: ("crash", ...) or ("hang", ...) when it dies."""
    read, write = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(read)
            try:
                out = work()
            except Exception as err:
                import traceback

                out = ("exception", traceback.format_exc(limit=-3)[-600:] or str(err))
            with os.fdopen(write, "wb") as pipe:
                pickle.dump(out, pipe)
        finally:
            os._exit(0)
    os.close(write)
    data, end = b"", time.monotonic() + seconds
    while True:
        ready, _, _ = select.select([read], [], [], max(0.0, end - time.monotonic()))
        if not ready:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
            os.close(read)
            return "hang", "over %d s" % seconds
        more = os.read(read, 1 << 16)
        if not more:
            break
        data += more
    os.close(read)
    _pid, status = os.waitpid(pid, 0)
    return pickle.loads(data) if data else ("crash", "signal %d" % (status & 127))


def run(seed):
    def work():
        began = time.perf_counter()
        edits, cage = case(seed)
        wrong, more = judge(cage)
        return wrong, more, edits, len(cage.faces), time.perf_counter() - began

    out = apart(work)
    return out if len(out) == 5 else (*out, [], 0, 0.0)


def search(first, count):
    """Prints a line for each case that is wrong, and how many there were of each kind."""
    kinds = {}
    for seed in range(first, first + count):
        wrong, more, edits, faces, took = run(seed)
        kind = wrong or str(more).split(":")[0]
        kinds[kind] = kinds.get(kind, 0) + 1
        if wrong:
            print("form search BAD %d: %s (%s), %d faces, %.1f s, %s" % (
                seed, wrong, more, faces, took, [e["do"] for e in edits]))  # fmt: skip
            sys.stdout.flush()
    print("form search done %d: %s" % (count, json.dumps(kinds)))
    sys.stdout.flush()
    return kinds


def shrink(seed, edits=None):
    """The shortest list of the case's edits that goes wrong in the same way."""
    if edits is None:
        edits = run(seed)[2] or case(seed)[0]
    kind = apart(lambda: judge(replay(edits)))[0]
    k = len(edits) - 1
    while k >= 0 and kind:
        less = edits[:k] + edits[k + 1 :]
        if less and apart(lambda: judge(replay(less)))[0] == kind:
            edits = less
        k -= 1
    print("form search shrunk %s: %s\n  %s" % (seed, kind, "\n  ".join(json.dumps(e) for e in edits)))
    print("  " + str(apart(lambda: judge(replay(edits)))[1]))
    sys.stdout.flush()
    return edits


# What the search found and what was put right: (what, what must come out, the edits)
KNOWN = (
    (
        "a face with two corners left by Bevel Edge: the smoothing there threw the faces 1e12 mm away",
        "good",
        [
            {
                "do": "extrude",
                "curves": [
                    [18.9, 21.7, 0],
                    [13.6, 19.0, 0],
                    [3.3, 25.1, 0],
                    [-8.0, 21.7, 0],
                    [-12.5, -6.8, 0],
                    [3.7, -14.1, 0],
                    [18.9, 21.7, 0],
                ],
                "distance": 12.8,
                "faces": 10,
                "front_faces": 2,
            },
            {"do": "fill_hole", "pick": {"edges": {"rim": [18.9, 21.7, 0]}}, "mode": "Fill Star"},
            {"do": "fill_hole", "pick": {"edges": {"rim": [18.9, 21.7, 12.8]}}, "mode": "Fill Star"},
            {"do": "bevel_edge", "pick": {"edges": {"loop": [-4.214, -9.989, 3.402]}}, "at": 0.8, "segments": 1},
        ],
    ),
    (
        "two picked faces that meet at a corner only (a ball's pole, mirrored) pulled out",
        "good",
        [
            {"do": "sphere", "diameter": 34.3, "longitude_faces": 6, "latitude_faces": 4, "symmetry": "Mirror"},
            {"do": "smooth", "pick": {"faces": [[7.439, 4.295, -15.123]]}},
            {"do": "pull_out", "pick": {"faces": [[6.188, 3.505, -13.561]]}, "out": -4.98},
            {"do": "move", "pick": {"points": [[-5.314, 9.144, -11.024]]}, "out": 2.44},
        ],
    ),
    (
        "a box of long narrow faces, one pulled aside: FreeCAD's own volume is 0.2 % off, the shape is not",
        "good",
        [
            {
                "do": "box",
                "length": 43.6,
                "width": 68.8,
                "height": 13.1,
                "length_faces": 3,
                "width_faces": 3,
                "height_faces": 3,
            },
            {"do": "move", "pick": {"faces": [[21.206, -22.394, 10.814]]}, "by": [8.94, -3.8, -4.44]},
        ],
    ),
    (
        "a face that folds through itself by 0.2 mm",
        "said",
        [
            {
                "do": "pipe",
                "curves": [[30.6, 2.3, 19.2], [35.7, 19.7, 43.7], [39.7, 28.0, 14.9]],
                "diameter": 8.4,
                "end_type": "Spike",
                "segments": 0,
            },
            {
                "do": "move",
                "pick": {"points": [[35.674, 9.439, 35.825], [41.659, 24.237, 14.088], [32.896, 20.935, 45.107]]},
                "by": [-3.88, 1.11, 8.08],
            },
            {"do": "pull_out", "pick": {"faces": [[36.247, 24.076, 44.353]]}, "out": -2.94, "scale": 1.0},
        ],
    ),
)


def main():
    """The cases that once went wrong, and a few seeds more; `search` does hundreds."""
    done = 0
    for what, want, edits in KNOWN:
        wrong, more = apart(lambda: judge(replay(edits)))[:2]  # noqa: B023
        done += 1
        if wrong or str(more).split(":")[0] != want:
            print("form search BAD %s: %s (%s)" % (what, wrong, more))
    kinds = search(1000, 25)
    print("form search all done %d" % (done + sum(kinds.values())))
    sys.stdout.flush()
