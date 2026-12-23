# SPDX-License-Identifier: LGPL-2.1-or-later
"""An AI app working in MANUFACTURE and SIMULATION (the parity round, 2026-12-22): what the jobs
it was given showed (a bracket milled from two sides, an engraved plate with tabs, a shelf
bracket under load, a clip with contact, a heat sink), each case the answer that went wrong,
through the tool layer (fission180/ai/headless.py). In real FreeCAD without a window; run by
Fission180Tests/unit/test_ai_cam_sim_freecad.py. Prints "ai cam sim check BAD <what>" for every
failed check and "ai cam sim check done <n>" at the end. Every expected number is worked out by
hand (the formula is in the case)."""

import json
import math
import os
import re
import tempfile

import FreeCAD as App

_count = [0]
_HOST = []


def _print(ok, what):
    _count[0] += 1
    print("ai cam sim check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _near(got, want, tol, what):
    ok = got is not None and abs(got - want) <= tol
    _print(ok, "%s: %s, by hand %.4f" % (what, got, want))


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for case in (
        case_face_comes_from_outside,
        case_cut_into_the_part_is_said,
        case_heights_in_the_stock,
        case_tap_in_its_hole,
        case_drill_through_the_stock,
        case_tool_numbers,
        case_deep_pass,
        case_open_pocket,
        case_round_open_pocket,
        case_peak_at_a_support,
        case_peak_in_a_sharp_corner,
        case_pushed_by_a_movement,
        case_plans_say_what_is_missing,
    ):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("ai cam sim check done %d" % _count[0], flush=True)


def call(tool, args=None, fails=False):
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost(True))
    answer = headless.call(tool, args or {}, _HOST[0])
    if bool(answer["is_error"]) != fails:
        _print(
            False, "%s %s: %s" % (tool, "is refused" if fails else "works", answer["text"][:300])
        )
    return answer["text"]


def data(text):
    """The JSON of an answer (strict: no Infinity or NaN, which no other program reads)."""

    def refuse(word):
        raise ValueError("%s is not JSON" % word)

    return json.loads(text[text.index("{") :], parse_constant=refuse)


def block(x=80, y=50, z=15, name="Job"):
    call("new_design", {"name": name})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, x, y]}], "name": "Outline"})
    call("extrude", {"profile": "Outline", "distance": z})


def cut(shape, z, depth, name):
    call("create_sketch", {"plane": "XY", "offset": z, "geometry": shape, "name": name})
    call("extrude", {"profile": name, "operation": "cut", "distance": depth, "flip": True})


def setup(side=2, top=1, bottom=0):
    call(
        "cam_setup",
        {
            "stock": {
                "mode": "relative",
                "offset_mode": "sides_top_bottom",
                "side": side,
                "top": top,
                "bottom": bottom,
            }
        },
    )


def path_moves(op_name):
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    op = App.ActiveDocument.getObject(op_name)
    return core.moves(core.iter_gcode(cam.toolpath(op)), feed_scale=60.0)


FLOOR = {"normal": [0, 0, 1], "count": 1}


def floor_at(z):
    return dict(FLOOR, at={"axis": "z", "value": z})


def case_face_comes_from_outside():
    """80 x 50 x 15 with 2 mm at the sides, 4 on top: the stock is 84 x 54, from the middle 42
    and 27. A 40 mm cutter is clear of it with its middle 20 mm outside: |x| >= 62 or |y| >= 47."""
    block()
    setup(top=4)
    for passes in ({}, {"multiple_depths": True, "stepdown": 2}):
        got = data(
            call(
                "cam_operation",
                {
                    "kind": "face",
                    "tool": {"type": "face", "diameter": 40},
                    "options": {"passes": passes},
                },
            )
        )
        downs = []
        levels = set()
        for seg in path_moves(got["id"]):
            for a, b in zip(seg["points"], seg["points"][1:]):
                if b[2] < a[2] - 1e-6 and b[2] < -1e-6:
                    downs.append(max(abs(b[0]) - 42.0, abs(b[1]) - 27.0))
                    levels.add(round(b[2], 3))
        want = {-2.0, -4.0} if passes else {-4.0}
        _print(levels == want, "face goes down to %s, by hand %s" % (sorted(levels), sorted(want)))
        _print(
            bool(downs) and min(downs) >= 20.0,
            "face goes down %s mm outside the stock, by hand at least 20" % downs,
        )
    sim = data(call("cam_simulate"))
    _print(sim["gouges"]["cells"] == 0, "facing leaves the part alone: %s" % sim["gouges"])
    _near(sim["stock_left_on_model"]["max_mm"], 0.0, 0.01, "facing leaves nothing on the top")


def case_cut_into_the_part_is_said():
    """A pocket 40 x 26, 8 deep, cut 1 mm too deep: 40 x 26 = 1040 mm2 (its corners, round 3,
    take (4 - pi) x 9 = 7.7 mm2 off, the outermost cells are not counted)."""
    block()
    cut([{"rect": [20, 12, 60, 38]}], 15, 8, "Pocket")
    setup()
    tool = {"type": "flat", "diameter": 6}
    folder = tempfile.mkdtemp()
    good = {"kind": "pocket2d", "faces": floor_at(7), "tool": tool}
    call("cam_operation", {"kind": "face", "tool": {"type": "face", "diameter": 40}})
    text = call("cam_operation", good)
    _print("into the part" not in text, "a right pocket gets no warning: %s" % text[:300])
    posted = call("cam_post", {"path": os.path.join(folder, "good.nc")})
    _print(
        data(posted)["check"]["problems"] == []
        and "into the part" not in posted
        and "do not run it" not in posted,
        "a right program has no problem: %s" % posted[:250],
    )
    name = data(text)["id"]
    deep = {"heights": {"bottom": {"from": "selection", "offset": -1}}}
    text = call("cam_edit", {"target": name, "options": deep})
    _print(
        "cuts into the part" in text and "1 mm deep" in text, "said by cam_edit: %s" % text[:400]
    )
    check = data(text).get("part_check") or {}
    _near(check.get("gouge_mm2"), 1040.0, 90.0, "the area cut into")
    _near(check.get("deepest_gouge_mm"), 1.0, 0.01, "how deep")
    posted = call("cam_post", {"path": os.path.join(folder, "bad.nc")})
    _print(
        "do not run it as it is" in posted
        and any("into the part" in p for p in data(posted)["check"]["problems"]),
        "cam_post says it: %s" % posted[:300],
    )
    text = call("cam_operation", dict(good, options=deep))
    _print("cuts into the part" not in text, "the second at the same depth cuts nothing new")
    deep["heights"]["bottom"]["offset"] = -2
    call("cam_edit", {"target": name, "options": deep, "generate": False})
    text = call("cam_generate", {})
    _print("cuts into the part" in text, "said by cam_generate: %s" % text[:400])


def case_heights_in_the_stock():
    """4 mm of stock over the block, the pocket's Feed Height 1 mm over the part: 3 mm inside the
    stock, where the tool goes down at rapid speed. Said by the operation and by the program,
    also by one too long to be played; not after a Face that took those 4 mm."""
    from fission180 import manufacture_check

    block()
    cut([{"rect": [20, 12, 60, 38]}], 15, 8, "Pocket")
    setup(top=4)
    top = {"from": "model_top", "offset": 0}
    low = {"heights": {"top": top, "feed": {"from": "top", "offset": 1}}}
    pocket = {"kind": "pocket2d", "faces": floor_at(7), "tool": {"type": "flat", "diameter": 6}}
    good = call("cam_operation", dict(pocket, options={"heights": {"top": top}}))
    _print("inside the stock" not in good, "heights over the stock: no word: %s" % good[:300])
    call("cam_delete", {"target": data(good)["id"]})
    text = call("cam_operation", dict(pocket, options=low))
    said = " ".join(data(text).get("warnings") or [])
    _print("The Feed Height (-3 mm) is inside the stock" in said, "Feed Height said: %s" % said)
    folder = tempfile.mkdtemp()
    posted = call("cam_post", {"path": os.path.join(folder, "low.nc")})
    problems = " ".join(data(posted)["check"]["problems"])
    _print("at rapid speed (3 mm deep" in problems, "cam_post says it: %s" % problems)
    most, manufacture_check.MOST_MOVES = manufacture_check.MOST_MOVES, 0
    try:
        posted = call("cam_post", {"path": os.path.join(folder, "long.nc")})
    finally:
        manufacture_check.MOST_MOVES = most
    problems = " ".join(data(posted)["check"]["problems"])
    _print(
        "Feed Height (-3 mm) is inside the stock" in problems and "do not run it" in posted,
        "cam_post says it of a program too long to play: %s" % posted[:400],
    )
    name = data(text)["id"]
    low["heights"].update(retract={"from": "stock_top", "offset": -1})
    text = call("cam_edit", {"target": name, "options": low})
    said = " ".join(data(text).get("warnings") or [])
    _print(
        "The Retract Height (-1 mm) and Feed Height (-3 mm) are inside the stock" in said,
        "Retract Height said: %s" % said,
    )
    call("cam_delete", {"target": name})
    call("cam_operation", {"kind": "face", "tool": {"type": "face", "diameter": 40}})
    text = call("cam_operation", dict(pocket, options=low))
    _print("inside the stock" not in text, "that stock is faced off before: %s" % text[:400])


def case_tap_in_its_hole():
    """M6 x 1 in a hole of 5 mm: the tap takes the thread out of the wall, not the part's top.
    Through 15 mm with a break-through of 2 and the stock 1 above the part: Z -1 - 15 - 2."""
    block()
    call(
        "create_sketch",
        {"plane": "XY", "offset": 15, "geometry": [{"circle": [20, 25, 2.5]}], "name": "Hole"},
    )
    call(
        "hole", {"sketch": "Hole", "through_all": True, "tap_type": "tapped", "designation": "M6x1"}
    )
    setup(top=1, bottom=4)
    holes = {"type": "cylinder", "radius": 2.5, "count": 1}
    tap = {
        "kind": "drill",
        "faces": holes,
        "tool": {"type": "tap", "diameter": 6, "pitch": 1, "flute_length": 20},
        "options": {"passes": {"cycle": "tapping", "break_through": 2}},
    }
    text = call("cam_operation", tap)
    _print("not drilled" in text, "a tap without its hole drilled is said: %s" % text[:400])
    _near(data(text)["toolpath"]["min_cut_z"], -18.0, 0.01, "the tap breaks through")
    call("cam_delete", {"target": data(text)["id"]})
    call(
        "cam_operation",
        {
            "kind": "drill",
            "faces": holes,
            "tool": {"type": "drill", "diameter": 5, "flute_length": 25},
            "options": {"passes": {"tip_through": True, "break_through": 1}},
        },
    )
    text = call("cam_operation", tap)
    _print(
        "not drilled" not in text and "into the part" not in text,
        "after the drill: %s" % text[:400],
    )
    text = call("cam_edit", {"target": data(text)["id"], "tool": {"flute_length": 22}})
    _print("solid material" not in text, "nor after a change of its size: %s" % text[:400])
    sim = data(call("cam_simulate"))
    _print(sim["gouges"]["cells"] == 0, "a tap in its hole is no gouge: %s" % sim["gouges"])


def case_drill_through_the_stock():
    """Plate 5 thick, no stock under it: a 5 mm drill (118 degrees) 1 mm through: its tip
    2.5 / tan(59) = 1.502 + 1 = 2.502 mm below the stock. Nothing to run into on the way out."""
    block(z=5)
    cut([{"circle": [20, 25, 2.5]}, {"circle": [60, 25, 2.5]}], 5, 5, "Holes")
    setup(top=0)
    text = call(
        "cam_operation",
        {
            "kind": "drill",
            "faces": {"type": "cylinder", "radius": 2.5, "count": 2},
            "tool": {"type": "drill", "diameter": 5},
            "options": {"passes": {"break_through": 1}},
        },
    )
    _near(
        data(text)["toolpath"]["min_cut_z"],
        -5.0 - 1.0 - 2.5 / math.tan(math.radians(59)),
        0.01,
        "tip",
    )
    _print("2.502 mm below the stock" in text, "what lies under it is said: %s" % text[:400])
    sim = data(call("cam_simulate"))
    _print(not sim["collisions"], "no crash on the way out: %s" % sim["collisions"])


def case_tool_numbers():
    """Two tools described without a number get their own; the same tool keeps its number."""
    block()
    cut([{"rect": [20, 12, 60, 38]}], 15, 8, "Pocket")
    setup()
    face = data(call("cam_operation", {"kind": "face", "tool": {"type": "flat", "diameter": 16}}))
    pocket = {"kind": "pocket2d", "faces": floor_at(7), "tool": {"type": "flat", "diameter": 6}}
    first = data(call("cam_operation", pocket))
    second = data(call("cam_operation", pocket))
    numbers = [re.match(r"#(\d+)", r["tool"]).group(1) for r in (face, first, second)]
    _print(numbers == ["1", "2", "2"], "tool numbers %s, by hand 1, 2, 2" % numbers)
    text = call("cam_edit", {"target": second["id"], "tool": {"flute_length": 21}})
    _print("6 mm flat" in text, "one size of the tool changed: %s" % text[:300])
    from fission180 import manufacture as cam

    op = App.ActiveDocument.getObject(second["id"])
    tool = cam.op_data(op)["options"]["tool"]
    _print(
        (tool["flute_length"], tool["diameter"], tool["number"]) == (21.0, 6.0, 3),
        "flutes, diameter, number: %s, by hand 21, 6 and 3 (another cutter now)"
        % ((tool["flute_length"], tool["diameter"], tool["number"]),),
    )
    posted = call("cam_post", {"path": os.path.join(tempfile.mkdtemp(), "a.nc")})
    _print(posted.startswith("Posted"), "the program is posted: %s" % posted[:300])


def case_deep_pass():
    """A 6 mm end mill's stepdown is 3 mm: 16 mm (1 of stock, 15 of part) in one go is said."""
    block()
    setup(top=1)
    outline = {
        "kind": "contour2d",
        "faces": {"normal": [0, 0, -1], "count": 1},
        "tool": {"type": "flat", "diameter": 6, "flute_length": 20},
    }
    text = call("cam_operation", outline)
    _print("16 mm deep in one pass" in text, "one deep pass is said: %s" % text[:400])
    outline["options"] = {"passes": {"multiple_depths": True}}
    text = call("cam_operation", outline)
    _print("in one pass" not in text, "steps are fine: %s" % text[:300])


def case_open_pocket():
    """A groove 6 wide and 5 deep over the whole length (y -20 to 20 in the setup), and one 6 deep that ends
    10 mm before the far side: a 4 mm cutter runs out of the open ends, its middle at least on
    the edge (y = 20), and stays 2 mm off the closed end (y = 10 - 2)."""
    block(60, 40, 15)
    cut([{"rect": [10, 0, 16, 40]}], 15, 5, "Through")
    cut([{"rect": [40, 0, 46, 30]}], 15, 6, "Closed")
    # (a groove with a square end: no round tool gets into its two corners)
    setup(side=0, top=0)
    for kind in ("pocket2d", "adaptive2d"):
        for z, far in ((10, 20.0), (9, 8.0)):
            text = call(
                "cam_operation",
                {
                    "kind": kind,
                    "faces": floor_at(z),
                    "tool": {"type": "flat", "diameter": 4},
                    "options": {"passes": {"stock_to_leave": False}},
                },
            )
            ys = [
                p[1]
                for seg in path_moves(data(text)["id"])
                for p in seg["points"]
                if p[2] < -4.99 and seg["kind"] != "rapid"
            ]
            _print(bool(ys) and min(ys) <= -19.99, "%s out of the near end: %s" % (kind, min(ys)))
            if far == 20.0:
                _print(max(ys) >= 19.99, "%s out of the far end: %s" % (kind, max(ys)))
            else:
                _near(max(ys), far, 0.05, "%s up to the closed end" % kind)
            _print("into the part" not in text, "%s stays out of the part: %s" % (kind, text[:200]))
        sim = data(call("cam_simulate"))
        _print(sim["gouges"]["cells"] == 0, "%s: no gouge %s" % (kind, sim["gouges"]))
        # (left: the two square corners of the closed end, (4 - pi) / 4 x 2 x 2, 6 deep, twice, less
        # the outermost cells, which are not counted; 5 mm short of the open ends it was 26 more)
        left = sim["stock_left_on_model"]["volume_mm3"]
        most = 2 * (4 - math.pi) * 6.0
        _print(
            0.0 < left <= most,
            "%s leaves only the square corners: %s mm3, by hand up to %.2f" % (kind, left, most),
        )
        for row in sim["operations"]:
            call("cam_delete", {"target": row["id"]})


def case_round_open_pocket():
    """A groove 6 wide and 5 deep across a disc of 40 (round 0, 0): its floor ends on the disc's
    own arcs, its corners 3 from the middle line, sqrt(400 - 9) = 19.774 out. A 4 mm cutter runs out
    over both arcs (its middle past 20 on the middle line); nothing is left, nothing is cut into."""
    call("new_design", {"name": "Disc"})
    call(
        "create_sketch", {"plane": "XY", "geometry": [{"circle": [0, 0, 20]}], "name": "Round"}
    )
    call("extrude", {"profile": "Round", "distance": 15})
    cut([{"rect": [-3, -25, 3, 25]}], 15, 5, "Groove")
    setup(side=0, top=0)
    for kind in ("pocket2d", "adaptive2d"):
        text = call(
            "cam_operation",
            {
                "kind": kind,
                "faces": floor_at(10),
                "tool": {"type": "flat", "diameter": 4},
                "options": {"passes": {"stock_to_leave": False}},
            },
        )
        ys = [
            p[1]
            for seg in path_moves(data(text)["id"])
            for p in seg["points"]
            if p[2] < -4.99 and seg["kind"] != "rapid"
        ]
        _print(min(ys) < -19.99 and max(ys) > 19.99, "%s over the arcs: %s" % (kind, ys and max(ys)))
        sim = data(call("cam_simulate"))
        _print(sim["gouges"]["cells"] == 0, "%s: no cut into the disc %s" % (kind, sim["gouges"]))
        left = sim["stock_left_on_model"]
        _print((left["max_mm"] or 0) < 0.1, "%s leaves nothing: %s" % (kind, left))
        call("cam_delete", {"target": data(text)["id"]})


def case_peak_at_a_support():
    """The shelf bracket: 300 N at x = 100 on a leg 5 thick and 30 wide. The leg bends with
    300 x 97.5 = 29250 N mm, W = 30 x 5 x 5 / 6 = 125 mm3: 234 MPa, and 276 / 234 = 1.18 for
    aluminium 6061. The solve's lowest was 0.55, on the rim of the fixed hole."""
    call("new_design", {"name": "Shelf bracket"})
    side = [[0, 0], [5, 0], [5, 75], [100, 75], [100, 80], [0, 80]]
    call("create_sketch", {"plane": "XZ", "geometry": [{"polyline": side}], "name": "Side"})
    call("extrude", {"profile": "Side", "distance": 30, "name": "Bracket"})
    holes = [{"circle": [15, 15, 2.5]}, {"circle": [15, 55, 2.5]}]
    call("create_sketch", {"plane": "YZ", "offset": 5, "geometry": holes, "name": "Screw holes"})
    call("hole", {"sketch": "Screw holes", "diameter": 5, "through_all": True})
    call("physical_material", {"material": "aluminium_6061"})
    call("create_study", {"label": "Shelf load"})
    screws = {"face": {"type": "cylinder", "radius": 2.5, "count": 2}}
    call("add_constraint", {"kind": "fixed", "on": [screws], "label": "Screws"})
    at = [{"axis": "x", "value": 100}, {"axis": "z", "value": 80}]
    call(
        "add_load",
        {
            "kind": "force",
            "on": [{"edge": {"type": "line", "parallel": [0, 1, 0], "at": at, "count": 1}}],
            "magnitude": 300,
            "vector": [0, 0, -1],
        },
    )
    for text in (call("solve_study"), call("study_results", {"target": 3})):
        _print(
            "edge of the support 'Screws'" in text, "the peak is on the support: %s" % text[:900]
        )
        _print("held only in its holes" in text, "held only in its holes is said")
        _print("carry 300 N in all (0, 0, 300)" in text, "what the supports carry is said")
    worth = data(text)["worth"]
    away = worth["away_from_it"]
    _near(away["von_mises"], 234.0, 47.0, "the stress away from the supports (within 20 %)")
    _near(away["safety"], 276.0 / 234.0, 0.25, "the safety factor away from the supports")


def case_peak_in_a_sharp_corner():
    """An L, 10 thick, its foot held, pulled 500 N sideways at the top: the peak is in the
    square inside corner. The same with a fillet of 6 mm: no such word, and a stress near the
    beam's: M = 500 x 60 = 30000, W = 20 x 100 / 6 = 333: 90 MPa, times Kt about 1.3 at r / h
    0.6 (Peterson, bending of a stepped bar)."""
    for fillet in (0, 6):
        call("new_design", {"name": "Angle"})
        side = [[0, 0], [60, 0], [60, 10], [10, 10], [10, 80], [0, 80]]
        call("create_sketch", {"plane": "XZ", "geometry": [{"polyline": side}], "name": "Side"})
        call("extrude", {"profile": "Side", "distance": 20, "name": "Angle"})
        if fillet:
            corner = {
                "type": "line",
                "at": [{"axis": "x", "value": 10}, {"axis": "z", "value": 10}],
            }
            call("fillet", {"edges": dict(corner, count=1), "radius": fillet})
        call("physical_material", {"material": "aluminium_6061"})
        call("create_study", {"label": "Pull"})
        foot = {"face": {"normal": [1, 0, 0], "at": {"axis": "x", "value": 60}, "count": 1}}
        call("add_constraint", {"kind": "fixed", "on": [foot], "label": "Foot"})
        top = {"face": {"normal": [0, 0, 1], "at": {"axis": "z", "value": 80}, "count": 1}}
        call("add_load", {"kind": "force", "on": [top], "magnitude": 500, "vector": [1, 0, 0]})
        text = call("solve_study")
        _print(
            ("sharp inside corner" in text) == (not fillet),
            "fillet %s, the corner's word: %s" % (fillet, text[:700]),
        )
        _print("only in its holes" not in text, "a held face is no hole")


def case_pushed_by_a_movement():
    """A face pushed 2 mm loads the model: no "Nothing pushes on the model"; a face held at 0
    without a load does get it."""
    block(40, 10, 3)
    call("create_study", {"label": "Press"})
    left = {"face": {"normal": [-1, 0, 0], "count": 1}}
    right = {"face": {"normal": [1, 0, 0], "count": 1}}
    call("add_constraint", {"kind": "fixed", "on": [left]})
    text = call("precheck_study")
    _print("Nothing pushes" in text, "no load at all is said")
    call("add_constraint", {"kind": "displacement", "on": [right], "z": 2})
    text = call("precheck_study")
    _print("Nothing pushes" not in text, "a movement of 2 mm is a load: %s" % text[:300])
    # (a beam 40 long, 10 x 3, its end moved 2 mm: 3 E I d / L^3 with I = 10 x 27 / 12 = 22.5;
    # steel, 210000: 443 N, and the end is free to turn)
    text = call("solve_study")
    found = re.search(r"balance each other; the largest is ([\d.]+) N", text)
    _near(float(found.group(1)) if found else None, 443.0, 45.0, "what the movement pushes with")


def case_plans_say_what_is_missing():
    """What Fission 180 does not have is said in the plan's first lines, not only in its notes."""
    for request, word in (
        (
            "turn this shaft on a lathe, with a groove and a thread, and give me the program",
            "turning",
        ),
    ):
        text = call("plan_approach", {"request": request})
        head = text[: text.index("{")]
        _print(word in head, "%s: %s" % (request[:30], head[:400]))
    # and what it does have now is planned: the Thermal study (2026-12-23)
    request = "a heat sink with 9 fins for a 10 W chip: will it stay under 70 degrees"
    text = call("plan_approach", {"request": request})
    head = text[: text.index("{")]
    _print("(Thermal)" in head, "a heat sink's temperature is a Thermal study: %s" % head[:400])
    text = call("plan_approach", {"request": "model a heat sink 60 x 40 with 9 fins"})
    _print("thermal" not in text, "only a heat sink's shape: no word about temperatures")
