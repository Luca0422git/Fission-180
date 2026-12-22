# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE > 2D > Thread in real FreeCAD without a window (run by
Fission180Tests/unit/test_manufacture_thread_freecad.py): the toolpath measured against the
thread. Prints "thread check BAD <what>" for every failed check and "thread check done <n>".

A block 80 x 60 x 20 with two through holes of 8.5 mm (M10 x 1.5's tap drill), one of 5 mm
(M6 x 1) and a boss of 10 mm, 12 high, on top. By hand, with a sharp corner H / 8 outside the
major radius in a hole and H / 4 inside the minor radius on a boss (H = 0.8660 x pitch), less
the tip's width x 0.8660 (tool 6 mm, tip 0.06 mm wide):
- M10 x 1.5 in a hole: the tip at 5 + 0.16238 - 0.05196 = 5.11042, the tool's middle 3 less:
  2.11042 mm from the hole's axis;
- M10 x 1.5 on the boss: the tip at 3.86327 + 0.05196 = 3.91523, the tool's middle 3 more:
  6.91523 mm. (FreeCAD's own crest rule gives 6.811: 0.104 mm too deep.)"""

import math
import traceback

import FreeCAD as App

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    line = "thread check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail)
    print(line.encode("ascii", "backslashreplace").decode(), flush=True)


def part_shape():
    import Part

    V = App.Vector
    s = Part.makeBox(80, 60, 20)
    s = s.cut(Part.makeCylinder(4.25, 20, V(15, 15, 0)))
    s = s.cut(Part.makeCylinder(4.25, 20, V(15, 45, 0)))
    s = s.cut(Part.makeCylinder(2.5, 20, V(40, 15, 0)))
    return s.fuse(Part.makeCylinder(5, 12, V(60, 40, 20))).removeSplitter()


def round_faces(shape, radius):
    return [
        "Face%d" % i
        for i, f in enumerate(shape.Faces, 1)
        if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - radius) < 1e-6
    ]


def turns(cam, op, centre, radius, tol=0.02):
    """The cutting moves on the circle of `radius` round `centre`: (signed degrees round, z at
    the start, z at the end, highest and lowest distance from the axis), one row for each stay."""
    rows = []
    row = None
    for seg in cam.segments(op):
        for a, b in zip(seg["points"], seg["points"][1:]):
            ra = math.hypot(a[0] - centre[0], a[1] - centre[1])
            rb = math.hypot(b[0] - centre[0], b[1] - centre[1])
            on = seg["kind"] != "rapid" and abs(ra - radius) < tol and abs(rb - radius) < tol
            if not on:
                row = None
                continue
            if row is None:
                row = [0.0, a[2], a[2]]
                rows.append(row)
            cross = (a[0] - centre[0]) * (b[1] - centre[1]) - (a[1] - centre[1]) * (
                b[0] - centre[0]
            )
            dot = (a[0] - centre[0]) * (b[0] - centre[0]) + (a[1] - centre[1]) * (b[1] - centre[1])
            row[0] += math.degrees(math.atan2(cross, dot))
            row[2] = b[2]
    return [r for r in rows if abs(r[0]) > 90.0]


def lowest_rapid(cam, op):
    """The lowest place a rapid move goes to (going up from the thread at rapid speed is fine)."""
    return min([s["points"][-1][2] for s in cam.segments(op) if s["kind"] == "rapid"] or [0.0])


def reach(cam, op, centre, near=12.0):
    """The farthest and nearest the cutting moves come to the axis."""
    found = [
        math.hypot(p[0] - centre[0], p[1] - centre[1])
        for s in cam.segments(op)
        if s["kind"] != "rapid"
        for p in s["points"]
        if math.hypot(p[0] - centre[0], p[1] - centre[1]) < near
    ]
    return max(found), min(found)


def _grooves(wall):
    """The heights of a simulated thread's grooves up one side."""
    column = wall.cut_[:, 3]
    return [
        float(wall.heights[i])
        for i in range(1, len(column) - 1)
        if column[i] > 0.6 * wall.depth
        and column[i] >= column[i - 1]
        and column[i] > column[i + 1]
    ]


def refused(cam, setup, refs, options):
    op = cam.add_operation(setup, "thread", refs, options)
    try:
        cam.plan(op)
    except Exception as exc:
        said = str(exc)
    else:
        said = ""
    cam.delete_operation(op)
    return said


def main():
    try:
        _checks()
    except Exception as exc:
        traceback.print_exc()
        _print(False, "raised", exc)
    print("thread check done %d" % _count[0], flush=True)


def _checks():
    from Fission180Tests.headless.manufacture_hunt_check import make_doc, simulate
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    doc, body = make_doc(part_shape(), "ThreadCheck")
    shape = body.Shape
    setup = cam.create_setup(
        doc,
        {
            "wcs": {"origin": "model_origin"},
            "stock": {"mode": "relative", "side": 0, "top": 0, "bottom": 0},
        },
    )
    big, small, boss = (round_faces(shape, r) for r in (4.25, 2.5, 5.0))
    _print((len(big), len(small), len(boss)) == (2, 1, 1), "the faces", (big, small, boss))
    frame = cam.frame(setup)
    found = {round(h["diameter"], 3): h for h in cam.holes_of(setup, frame)}
    up = cam.find_holes(frame.shapes[0], bosses=True)
    _print(len(up) == 1 and up[0]["diameter"] == 10.0, "the boss is found", up)
    first = [h for h in cam.holes_of(setup, frame) if h["diameter"] == 8.5][0]
    tool = core.make_tool("thread", 6.0, shoulder_length=22.0)
    refs = [(body, big[0])]

    # -- the four ways round, in a hole and on the boss ---------------------------------------
    hole_r, boss_r = 2.11042, 6.91523
    for name, picks, thing, radius in (
        ("hole", refs, first, hole_r),
        ("boss", [(body, boss[0])], up[0], boss_r),
    ):
        length = thing["top"] - thing["bottom"]
        for hand in ("right", "left"):
            for direction in ("climb", "conventional"):
                what = "%s %s %s" % (name, hand, direction)
                passes = {"hand": hand, "direction": direction}
                op = cam.add_operation(setup, "thread", picks, {"tool": tool, "passes": passes})
                errors = cam.generate([op])
                _print(not errors, what + ": made", errors)
                rows = turns(cam, op, thing["center"], radius)
                if len(rows) != 1:
                    _print(False, what + ": one pass", rows)
                    continue
                round_, z0, z1 = rows[0]
                _print(
                    abs(abs(round_) / 360.0 - length / 1.5) < 0.01,
                    what + ": one turn each 1.5 mm",
                    (round_ / 360.0, length / 1.5),
                )
                _print(
                    abs(max(z0, z1) - thing["top"]) < 1e-3
                    and abs(min(z0, z1) - thing["bottom"]) < 1e-3,
                    what + ": from the bottom to the top",
                    (z0, z1, thing["bottom"], thing["top"]),
                )
                # right hand: going up turns counterclockwise (seen from above)
                screw = round_ * (z1 - z0) > 0
                _print(screw == (hand == "right"), what + ": the hand", (round_, z0, z1))
                # climb with a right hand cutter: counterclockwise in a hole, clockwise outside
                ccw = round_ > 0
                want = (direction == "climb") == (name == "hole")
                _print(ccw == want, what + ": the way round", round_)
                far, near = reach(cam, op, thing["center"])
                got = far if name == "hole" else near
                _print(abs(got - radius) < 1e-3, what + ": the depth", (got, radius))
                feed_z = cam.op_heights(op, frame)["feed"]
                _print(
                    lowest_rapid(cam, op) >= feed_z - 1e-6,
                    what + ": no rapid below the Feed Height",
                    (lowest_rapid(cam, op), feed_z),
                )

    # -- passes: each takes the same area, so they go sqrt(1/3), sqrt(2/3), 1 of the way ------
    op = cam.add_operation(setup, "thread", refs, {"tool": tool, "passes": {"thread_passes": 3}})
    cam.generate([op])
    start = 4.25 - 3.0
    for n in (1, 2, 3):
        r = start + (hole_r - start) * math.sqrt(n / 3.0)
        rows = turns(cam, op, first["center"], r, tol=0.005)
        _print(len(rows) == 1, "pass %d at %.3f mm" % (n, r), rows)

    # -- a typed stepover, the finishing pass repeated ----------------------------------------
    deep = hole_r - start  # 0.86042
    passes = {"thread_passes": 3, "thread_stepover": 0.2, "repeat_finish": True}
    op = cam.add_operation(setup, "thread", refs, {"tool": tool, "passes": passes})
    cam.generate([op])
    for r, times in ((hole_r - 0.4, 1), (hole_r - 0.2, 1), (hole_r, 2)):
        rows = turns(cam, op, first["center"], r, tol=0.005)
        _print(len(rows) == times, "0.2 apart: %.3f mm, %d time(s)" % (r, times), rows)
    said = refused(
        cam, setup, refs, {"tool": tool, "passes": dict(passes, thread_stepover=deep / 2.0)}
    )
    _print("smaller Stepover" in said, "passes that start outside the face", said)

    # -- two threads side by side: each climbs 3 mm a turn, half a turn apart -----------------
    for name, picks, thing, radius in (
        ("hole", refs, first, hole_r),
        ("boss", [(body, boss[0])], up[0], boss_r),
    ):
        for hand in ("right", "left"):
            what = "double %s %s" % (name, hand)
            passes = {"multiple_threads": True, "thread_starts": 2, "hand": hand}
            op = cam.add_operation(setup, "thread", picks, {"tool": tool, "passes": passes})
            errors = cam.generate([op])
            length = thing["top"] - thing["bottom"]
            rows = turns(cam, op, thing["center"], radius)
            _print(
                not errors
                and len(rows) == 2
                and all(abs(abs(r[0]) / 360.0 - length / 3.0) < 0.01 for r in rows),
                what + ": two, one turn each 3 mm",
                (errors, rows),
            )
            begins = []
            for seg in cam.segments(op):
                p = seg["points"][0]
                away = (p[0] - thing["center"][0], p[1] - thing["center"][1])
                on = abs(math.hypot(*away) - radius) < 1e-3
                low = abs(p[2] - (rows[0][1] if rows else 0.0)) < 1e-6
                if seg["kind"] != "rapid" and on and low:
                    begins.append(math.degrees(math.atan2(away[1], away[0])) % 360.0)
            _print(
                len(begins) == 2 and abs(abs(begins[0] - begins[1]) - 180.0) < 0.01,
                what + ": half a turn apart",
                begins,
            )
            feed_z = cam.op_heights(op, frame)["feed"]
            _print(lowest_rapid(cam, op) >= feed_z - 1e-6, what + ": no rapid in the hole")
            play = cam.playback(setup, [op])
            play.finish()
            walls = [w for w in play.walls if w.started()]
            _print(len(walls) == 1, what + ": Simulate threads one wall", len(walls))
            crests = _grooves(walls[0]) if walls else []
            gaps = [b - a for a, b in zip(crests, crests[1:])]
            _print(
                len(gaps) > 5 and max(abs(g - 1.5) for g in gaps) < 0.2,
                what + ": a groove each 1.5 mm in Simulate",
                crests,
            )

    # -- several sizes at once: each its own thread; both holes of a size --------------------
    thin = core.make_tool("thread", 4.0, shoulder_length=22.0, neck_diameter=2.2)
    op = cam.add_operation(
        setup,
        "thread",
        [(body, big[0]), (body, small[0])],
        {"tool": thin, "geometry": {"same_diameter": True}},
    )
    planned = cam.plan(op)
    _print(
        sorted(p["props"]["Pitch"] for p in planned["parts"]) == [1.0, 1.5],
        "M10 and M6 in one operation",
        planned["parts"],
    )
    _print(any("M6x1" in n for n in planned["notes"]), "it says which", planned["notes"])
    errors = cam.generate([op])
    others = [h for h in cam.holes_of(setup, frame) if h["diameter"] == 8.5]
    made = [turns(cam, op, h["center"], 5.0 + 0.16238 - 0.04 * 0.8660254 - 2.0) for h in others]
    _print(not errors and [len(m) for m in made] == [1, 1], "both 8.5 mm holes", (errors, made))

    # -- a custom thread: half the offset deep ------------------------------------------------
    custom = {"thread": "custom", "thread_pitch": 2.0, "pitch_diameter_offset": 1.6}
    op = cam.add_operation(setup, "thread", refs, {"tool": tool, "passes": custom})
    cam.generate([op])
    rows = turns(cam, op, first["center"], 4.25 + 0.8 - 3.0)
    _print(
        len(rows) == 1 and abs(rows[0][0] / 360.0 - 10.0) < 0.01, "custom: pitch 2, 0.8 deep", rows
    )

    # -- Simulate and the program ------------------------------------------------------------
    drill = cam.add_operation(
        setup,
        "drill",
        refs,
        {"tool": core.make_tool("drill", 8.5, number=1), "passes": {"tip_through": True}},
    )
    thread = cam.add_operation(setup, "thread", refs, {"tool": dict(tool, number=2)})
    cam.generate([drill, thread])
    warned = (cam.result(thread) or {}).get("warnings") or []
    _print(not any("make the hole" in w for w in warned), "after a drill: no warning", warned)
    stats, play, compared = simulate(cam, setup, [drill, thread])
    _print(stats["collisions"] == 0, "no rapid move into the stock", play.collisions[:2])
    wall = play.walls[0] if play.walls else None
    _print(
        stats["threads"] == 1 and wall is not None and abs(wall.deepest() - 0.86042) < 0.06,
        "Simulate shows the thread as deep as it is cut",
        (stats, wall and wall.deepest()),
    )
    _print(compared["gouges"]["cells"] == 0, "nothing cut into the part", compared["gouges"])
    for post in ("linuxcnc", "grbl"):
        posted = cam.post_process(setup, post, ops=[drill, thread])
        arcs = [ln for ln in posted["gcode"].splitlines() if "G3" in ln or "G03" in ln]
        _print(len(arcs) > 26, "posted for %s" % post, posted["gcode"][:300])
        bad = posted["check"].get("problems")
        _print(not bad, "the program's check, %s" % post, bad)

    # -- refusals ------------------------------------------------------------------------------
    one = lambda **passes: {"tool": tool, "passes": passes}  # noqa: E731
    said = refused(cam, setup, refs, one(thread="M20x2.5"))
    _print("17.5 mm" in said, "a hole too small for M20", said)
    said = refused(cam, setup, refs, {"tool": core.make_tool("thread", 9.0)})
    _print("does not fit" in said, "a tool too big for the hole", said)
    said = refused(cam, setup, refs, {"tool": core.make_tool("flat", 5.0)})
    _print("pick a thread mill" in said, "an end mill", said)
    said = refused(cam, setup, [], one())
    _print("a hole or a boss" in said, "nothing picked", said)
    said = refused(cam, setup, refs, {"tool": core.make_tool("thread", 6.0, shoulder_length=10.0)})
    _print("reaches only 10 mm" in said, "a neck too short", said)
    _print(8.5 in found, "the holes")

    # -- the AI tool ---------------------------------------------------------------------------
    from fission180.ai import headless

    host = headless.HeadlessHost()
    args = {
        "setup": setup.Name,
        "kind": "thread",
        "faces": {"type": "cylinder", "radius": 5},
        "tool": {"type": "thread", "diameter": 6},
        "options": {"passes": {"thread": "auto", "direction": "conventional", "thread_passes": 2}},
    }
    answer = headless.call("cam_operation", args, host)["text"]
    _print("M10x1.5: pitch 1.5 mm, right hand" in answer, "the AI tool threads the boss", answer)
    made = cam.operations(setup)[-1]
    rows = turns(cam, made, up[0]["center"], boss_r)
    _print(
        len(rows) == 1 and abs(abs(rows[0][0]) / 360.0 - 8.0) < 0.01, "its last pass: 8 turns", rows
    )
    args["options"]["passes"]["thread"] = "M12x1.75"
    count = len(cam.operations(setup))
    answer = headless.call("cam_operation", args, host)["text"]
    _print("12 mm" in answer, "the AI tool says why M12 does not fit", answer)
    _print(len(cam.operations(setup)) == count, "and nothing was added")
    App.closeDocument(doc.Name)
