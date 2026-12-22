# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE's four 3D dialogs option by option, in real FreeCAD without a window (run by
Fission180Tests/unit/test_manufacture_options_freecad.py): each option is changed and the toolpath
measured, whether it does what its name says; every path is simulated against part and stock.
Prints "options check BAD <what>" for every failed check and "options check done <n>".
FISSION180_OPTIONS_FILTER=parallel,contour3d,... runs only those operations."""

import math
import os
import time
import traceback

import FreeCAD as App

from Fission180Tests.headless.manufacture_hunt_check import faces, make_doc, simulate
from Fission180Tests.headless.manufacture_limits_check import hills

V = App.Vector
DOME = (22.0, 30.0, 5.2, 14.8)  # its middle and radius, on the part
_count = [0]
_bad = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        _bad[0] += 1
    print(
        "options check %s %s%s"
        % ("ok" if ok else "BAD", what, (" (%s)" % (detail,)) if not ok and detail != "" else ""),
        flush=True,
    )


def main():
    chosen = [w for w in os.environ.get("FISSION180_OPTIONS_FILTER", "").split(",") if w]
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
        print("options check time %s %.0f s" % (name, time.time() - start), flush=True)
    print("options check done %d" % _count[0], flush=True)


class Case:
    """One 3D operation on the hills: made with some options, measured on the part."""

    def __init__(self, kind, tool, base, pocket=False, shape=None, over=1.0):
        from fission180 import manufacture as cam
        from fission180 import manufacture_core as core

        self.cam, self.core, self.kind = cam, core, kind
        self.doc, body = make_doc(shape or hills(), "Options")
        self.setup = cam.create_setup(self.doc, {"stock": {"side": 5, "top": over, "bottom": 0}})
        self.at = cam.frame(self.setup).placement.inverse().multVec(V(0, 0, 0))
        self.radius = tool["diameter"] / 2.0
        self.highest = body.Shape.BoundBox.ZMax + over  # the stock's top, on the part
        self.base = core.merge({"tool": tool}, base)
        self.refs = []
        if pocket:
            floor = faces(
                body.Shape,
                lambda f: abs(f.BoundBox.ZMin - 4) < 1e-6 and f.BoundBox.ZLength < 1e-6,
            )
            self.refs = [(body, floor[0])]

    def path(self, what, sim=True, **groups):
        """The moves of the operation with these options, on the part's own coordinates."""
        op = self.cam.add_operation(
            self.setup, self.kind, self.refs, self.core.merge(self.base, groups)
        )
        errors = self.cam.generate([op])
        what = "%s, %s" % (self.kind, what)
        slack = float((groups.get("passes") or {}).get("tolerance") or 0.0)
        if errors:
            _print(False, what + ": made", errors)
            self.cam.delete_operation(op)
            return None
        if sim:
            stats, play, compared = simulate(self.cam, self.setup, [op])
            _print(stats["collisions"] == 0, what + ": no quick move in it", play.collisions[:2])
            gouges = compared["gouges"]
            _print(
                gouges["cells"] == 0 or gouges["deepest_mm"] <= 0.05 + slack,
                what + ": no gouge",
                gouges,
            )
        at = self.at
        out = [
            dict(s, points=[(p[0] - at.x, p[1] - at.y, p[2] - at.z) for p in s["points"]])
            for s in self.cam.segments(op)
        ]
        self.cam.delete_operation(op)
        return out


def tray():
    """The hills' plate alone: 110 x 60 x 10 with its pocket."""
    import Part

    return hills().common(Part.makeBox(110, 60, 10))


def cut(path):
    return [s for s in path if s["kind"] in ("cut", "lead")]


def length(path):
    return sum(s["length"] for s in cut(path))


def levels(path, least=3.0):
    """The heights at which it cuts more than `least` mm."""
    found = {}
    for s in path:
        if s["kind"] == "cut":
            z = round(s["points"][0][2], 2)
            found[z] = found.get(z, 0.0) + s["length"]
    return sorted((z for z, size in found.items() if size > least), reverse=True)


def lowest(path, box):
    """How low it cuts inside a box (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = box
    return min(
        p[2] for s in cut(path) for p in s["points"] if x0 < p[0] < x1 and y0 < p[1] < y1
    )


def quick_heights(path):
    return sorted({round(s["points"][-1][2], 3) for s in path if s["kind"] == "rapid"})


def slopes(path):
    """How steep it goes down while it goes sideways, degrees."""
    out = []
    for s in path:
        if s["kind"] != "lead":
            continue
        for a, b in zip(s["points"], s["points"][1:]):
            across = math.hypot(b[0] - a[0], b[1] - a[1])
            if b[2] < a[2] - 1e-6 and across > 1e-6:
                out.append(math.degrees(math.atan2(a[2] - b[2], across)))
    return out


def ups(path):
    """How often it goes up at rapid speed."""
    return sum(1 for s in path if s["kind"] == "rapid" and s["points"][-1][2] > s["points"][0][2] + 1e-6)


def minutes(path):
    """How long it takes, the quick moves at 5000 mm/min."""
    return sum(s["length"] / (s["feed"] or 5000.0) for s in path)


def off_dome(path, radius):
    """How far a ball end mill's middle strays from the dome's own surface: (least, most)."""
    x, y, z, size = DOME
    out = []
    for s in cut(path):
        for a, b in zip(s["points"], s["points"][1:]):
            for f in (0.0, 0.25, 0.5, 0.75):
                p = [a[i] + (b[i] - a[i]) * f for i in range(3)]
                if math.hypot(p[0] - x, p[1] - y) > 9.0:
                    continue
                far = math.sqrt((p[0] - x) ** 2 + (p[1] - y) ** 2 + (p[2] + radius - z) ** 2)
                out.append(far - size - radius)
    return min(out), max(out)


def feeds(path, kind):
    return {round(s["feed"]) for s in path if s["kind"] == kind and s["feed"]}


def common(case, name, heights=True):
    """What every operation has: the heights and the feeds."""
    core = case.core
    if heights:
        path = case.path(
            "heights",
            heights={
                "clearance": {"from": "stock_top", "offset": 23.0},
                "retract": {"from": "stock_top", "offset": 9.0},
                "feed": {"from": "stock_top", "offset": 4.0},
            },
        )
        if path:
            found = quick_heights(path)
            clear, back, feed = (round(case.highest + off, 3) for off in (23.0, 9.0, 4.0))
            _print(clear in found, name + ": Clearance Height", found)
            _print(max(found) == clear, name + ": nothing quick over it", found)
            between = {
                round(s["points"][0][2], 3)
                for s in path
                if s["kind"] == "rapid"
                and math.hypot(
                    s["points"][-1][0] - s["points"][0][0], s["points"][-1][1] - s["points"][0][1]
                )
                > 0.1
            }
            own = {clear, back, feed}
            _print(between <= own, name + ": across at a height of its own", between)
            _print(back in found or feed in found, name + ": Retract / Feed Height", found)
            print("options check heights %s: %s, across at %s" % (name, found, between), flush=True)
    path = case.path(
        "feeds",
        sim=False,
        feeds={"cutting_feed": 777.0, "plunge_feed": 222.0, "ramp_feed": 333.0},
    )
    if path:
        _print(777 in feeds(path, "cut"), name + ": Cutting Feedrate", feeds(path, "cut"))
        plunges = feeds(path, "plunge")
        _print(plunges <= {222}, name + ": Plunge Feedrate", plunges)
        print(
            "options check feeds %s: cut %s plunge %s lead %s"
            % (name, feeds(path, "cut"), plunges, feeds(path, "lead")),
            flush=True,
        )
    return core


# -- parallel -----------------------------------------------------------------------------------
def lines(path):
    """The straight passes of Parallel: [(start, end)] as seen from above, longer than 20 mm."""
    out = []
    for s in path:
        if s["kind"] not in ("cut", "lead"):
            out.append(None)
            continue
        for a, b in zip(s["points"], s["points"][1:]):
            size = math.hypot(b[0] - a[0], b[1] - a[1])
            if size < 1e-6:
                continue
            t = ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
            last = out[-1] if out else None
            if last and abs(last[2][0] * t[1] - last[2][1] * t[0]) < 1e-3 and (
                last[2][0] * t[0] + last[2][1] * t[1] > 0
            ):
                out[-1] = (last[0], b, last[2])
            else:
                out.append((a, b, t))
    return [r for r in out if r and math.hypot(r[1][0] - r[0][0], r[1][1] - r[0][1]) > 20.0]


def check_parallel():
    from fission180 import manufacture_core as core

    ball = core.make_tool("ball", 6)
    case = Case(
        "parallel",
        ball,
        {"heights": {"bottom": {"from": "model_top", "offset": -10.0}}, "passes": {"stepover": 2.0}},
    )
    usual = case.path("as it comes")
    if usual is None:
        return
    size = length(usual)
    found = lines(usual)
    _print(all(abs(r[2][1]) < 1e-3 for r in found), "parallel: along X as it comes", len(found))
    ys = sorted({round(r[0][1], 2) for r in found})
    gaps = [b - a for a, b in zip(ys, ys[1:])]
    _print(gaps and max(gaps) <= 2.05, "parallel, Stepover 2: rows 2 mm apart", gaps[:5])
    ways = [r[2][0] > 0 for r in found]
    _print(True in ways and False in ways, "parallel, Both Ways: there and back", ways[:6])
    path = case.path("Stepover 1", passes={"stepover": 1.0})
    if path:
        _print(1.6 < length(path) / size < 2.4, "parallel, Stepover 1: twice as long", length(path))
    path = case.path("Pass Direction 30", passes={"pass_angle": 30.0})
    if path:
        turns = {round(math.degrees(math.atan2(r[2][1], r[2][0])) % 180.0) for r in lines(path)}
        _print(turns == {30}, "parallel, Pass Direction 30", turns)
    ways = {}
    for direction in ("climb", "conventional"):
        path = case.path(
            "one way, " + direction, passes={"both_ways": False, "direction": direction}
        )
        if path:
            rows = lines(path)
            found = {round(r[2][0]) for r in rows}
            _print(len(found) == 1, "parallel, Both Ways off: one way, " + direction, found)
            ways[direction] = found
            # (climb: what is still to be cut lies on the right of the way)
            step = rows[-1][0][1] - rows[0][0][1]
            right = -rows[0][2][0] * step > 0
            _print(right == (direction == "climb"), "parallel, one way: " + direction, right)
    _print(
        ways.get("climb") != ways.get("conventional"), "parallel, Direction: the other way", ways
    )
    far = {}
    for tolerance in (0.01, 0.2):
        path = case.path("Tolerance %s" % tolerance, passes={"tolerance": tolerance})
        if path:
            far[tolerance] = off_dome(path, 3.0)
            low, high = far[tolerance]
            _print(
                low > -tolerance - 0.02 and high < tolerance + 0.02,
                "parallel, Tolerance %s: this near the dome" % tolerance,
                far[tolerance],
            )
    print("options check tolerance parallel: %s" % far, flush=True)
    if len(far) == 2:
        spread = {k: v[1] - v[0] for k, v in far.items()}
        _print(spread[0.2] > 1.5 * spread[0.01], "parallel, Tolerance: it matters", spread)
    path = case.path("Stock to Leave", passes={"stock_to_leave": True, "axial_stock": 0.5})
    if path:
        plate = (36.5, 2.0, 46.0, 58.0)
        low = lowest(path, plate), lowest(usual, plate)
        _print(abs(low[0] - low[1] - 0.5) < 0.02, "parallel, Axial Stock to Leave 0.5", low)
    path = case.path("Multiple Depths", passes={"multiple_depths": True, "stepdown": 3.0})
    if path:
        found = levels(path, 30.0)
        _print(
            len(found) >= 3 and max(a - b for a, b in zip([21.0] + found, found)) <= 3.02,
            "parallel, Multiple Depths: steps of 3",
            found,
        )
        _print(length(path) > 1.3 * size, "parallel, Multiple Depths: longer", length(path))
    path = case.path("Top Height", heights={"top": {"from": "model_top", "offset": -4.0}})
    if path:
        high = max(p[2] for s in cut(path) for p in s["points"])
        _print(high <= 16.05, "parallel, Top Height 16: no cut over it", high)
    path = case.path("Bottom Height", heights={"bottom": {"from": "model_top", "offset": -6.0}})
    if path:
        low = min(p[2] for s in cut(path) for p in s["points"])
        _print(abs(low - 14.0) < 0.02, "parallel, Bottom Height 14: no deeper", low)
    # (from row to row it stays down: up and down again only where the part stands between)
    _print(ups(usual) < 0.25 * len(ys), "parallel: from row to row without going up", ups(usual))
    common(case, "parallel")


# -- 3D contour ---------------------------------------------------------------------------------
def turning(path, middle, reach):
    """Which way the level rounds about a place go: the angle they turn, summed."""
    total = 0.0
    for s in path:
        if s["kind"] != "cut":
            continue
        for a, b in zip(s["points"], s["points"][1:]):
            u, w = (a[0] - middle[0], a[1] - middle[1]), (b[0] - middle[0], b[1] - middle[1])
            if max(math.hypot(*u), math.hypot(*w)) < reach:
                total += math.atan2(u[0] * w[1] - u[1] * w[0], u[0] * w[0] + u[1] * w[1])
    return total


def check_contour3d():
    from fission180 import manufacture_core as core

    case = Case(
        "contour3d",
        core.make_tool("ball", 6),
        {"heights": {"bottom": {"from": "model_top", "offset": -10.0}}, "passes": {"stepdown": 2.0}},
    )
    usual = case.path("as it comes")
    if usual is None:
        return
    found = levels(usual)
    _print(
        max(a - b for a, b in zip(found, found[1:])) <= 2.02 and len(found) >= 4,
        "contour3d, Maximum Stepdown 2: rounds 2 mm apart",
        found,
    )
    path = case.path("Maximum Stepdown 1", passes={"stepdown": 1.0})
    if path:
        more = levels(path)
        _print(len(more) > 1.6 * len(found), "contour3d, Maximum Stepdown 1: more rounds", more)
    ways = {}
    for direction in ("climb", "conventional"):
        path = usual if direction == "climb" else case.path(direction, passes={"direction": direction})
        if path:
            ways[direction] = turning(path, DOME[:2], 25.0)
    print("options check contour3d turning %s" % ways, flush=True)
    _print(ways["climb"] < -6.0, "contour3d, Climb: clockwise round the dome", ways)
    _print(ways.get("conventional", 0.0) > 6.0, "contour3d, Conventional: the other way", ways)
    path = case.path(
        "in the pocket",
        heights={
            "top": {"from": "model_top", "offset": -8.0},
            "bottom": {"from": "model_top", "offset": -14.0},
        },
    )
    if path:
        inside = turning(path, (93.0, 30.0), 19.5)
        _print(inside > 6.0, "contour3d, Climb: anticlockwise in the pocket", inside)
    far = {}
    for tolerance in (0.01, 0.2):
        path = case.path("Tolerance %s" % tolerance, passes={"tolerance": tolerance})
        if path:
            far[tolerance] = off_dome(path, 3.0)
            low, high = far[tolerance]
            _print(
                low > -tolerance - 0.02 and high < tolerance + 0.02,
                "contour3d, Tolerance %s: this near the dome" % tolerance,
                far[tolerance],
            )
    print("options check tolerance contour3d: %s" % far, flush=True)
    path = case.path("Bottom Height", heights={"bottom": {"from": "model_top", "offset": -6.0}})
    if path:
        low = min(p[2] for s in cut(path) for p in s["points"])
        _print(low >= 13.98, "contour3d, Bottom Height 14: no deeper", low)
    path = case.path("Top Height", heights={"top": {"from": "model_top", "offset": -4.0}})
    if path:
        high = max(p[2] for s in cut(path) for p in s["points"])
        _print(high <= 16.05, "contour3d, Top Height 16: no cut over it", high)
    common(case, "contour3d")


# -- clearing -----------------------------------------------------------------------------------
def clearing(case, name, plate, wall):
    """Depths, stock to leave: 3D Adaptive's and 3D Pocket's. `plate`: a box over its floor (its
    height on the part: `wall`[1]), `wall`: (x of an upright wall to the left, the floor)."""
    usual = case.path("as it comes")
    if usual is None:
        return None
    whole = levels(usual)
    x, floor = wall
    _print(abs(lowest(usual, plate) - floor) < 0.02, name + ": down to the floor", whole)
    path = case.path("Maximum Stepdown 2", passes={"multiple_depths": True, "stepdown": 2.0})
    if path:
        found = levels(path)
        steps = [a - b for a, b in zip(found, found[1:])]
        _print(
            max(steps) <= 2.02 and len(found) > len(whole),
            name + ", Maximum Stepdown 2",
            (found, whole),
        )
    path = case.path(
        "Even Stepdowns", passes={"multiple_depths": True, "stepdown": 2.6, "even_stepdowns": True}
    )
    if path:
        found = levels(path)
        steps = [round(a - b, 2) for a, b in zip([case.top] + found, found)]
        _print(max(steps) - min(steps) < 0.03, name + ", Even Stepdowns: all alike", (found, steps))
    path = case.path("one depth", passes={"multiple_depths": False})
    if path:
        found = levels(path)
        _print(len(found) < len(whole), name + ", Multiple Depths off: fewer", (found, whole))

    def nearest(moves):
        return min(
            p[0]
            for s in cut(moves)
            for a, b in zip(s["points"], s["points"][1:])
            for p in [[a[i] + (b[i] - a[i]) * f / 20.0 for i in range(3)] for f in range(21)]
            if 20 < p[1] < 40 and x < p[0] < x + 9 and p[2] < 9.0
        )

    path = case.path(
        "Stock to Leave",
        passes={"stock_to_leave": True, "radial_stock": 0.8, "axial_stock": 0.3},
    )
    if path:
        low = lowest(path, plate)
        _print(abs(low - floor - 0.3) < 0.02, name + ", Axial Stock to Leave 0.3", low)
        off = nearest(path) - x - case.radius, nearest(usual) - x - case.radius
        _print(
            abs(off[0] - 0.8) < 0.06 and abs(off[1]) < 0.06,
            name + ", Radial Stock to Leave 0.8",
            off,
        )
    return usual


def check_adaptive3d():
    from fission180 import manufacture_core as core

    case = Case(
        "adaptive3d",
        core.make_tool("flat", 6),
        {
            "heights": {"bottom": {"from": "model_top", "offset": -16.0}},
            "passes": {
                "multiple_depths": True,
                "stepdown": 4.0,
                "optimal_load": 2.0,
                "stock_to_leave": False,
            },
        },
    )
    case.top = 21.0
    usual = clearing(case, "adaptive3d", (84.5, 15.0, 101.0, 45.0), (82.0, 4.0))
    if usual is None:
        return
    path = case.path("Optimal Load 1", passes={"optimal_load": 1.0})
    if path:
        ratio = length(path) / length(usual)
        _print(1.5 < ratio < 2.6, "adaptive3d, Optimal Load 1: twice as long", ratio)
    far = {}
    for tolerance in (0.01, 0.4):
        path = case.path("Tolerance %s" % tolerance, passes={"tolerance": tolerance})
        if path:
            far[tolerance] = len([1 for s in cut(path) for _p in s["points"][1:]])
    print("options check tolerance adaptive3d: %s" % far, flush=True)
    _print(
        far.get(0.01, 0) > 1.15 * far.get(0.4, 1e9), "adaptive3d, Tolerance: finer is more moves", far
    )
    for angle in (2.0, 8.0):
        path = case.path("Ramping Angle %s" % angle, linking={"ramp_angle": angle})
        if path:
            found = slopes(path)
            _print(
                found and abs(max(found) - angle) < 0.6,
                "adaptive3d, Ramping Angle %s" % angle,
                max(found or [0]),
            )
    for size in (2.0, 5.0):
        path = case.path("Helix Diameter %s" % size, linking={"helix_diameter": size})
        if path:
            spans = []
            for s in path:
                if s["kind"] == "lead" and s["points"][-1][2] < s["points"][0][2] - 1e-6:
                    spans += [p for p in s["points"]]
            inside = [p for p in spans if 82 < p[0] < 104 and p[2] < 9.0]
            wide = max(p[0] for p in inside) - min(p[0] for p in inside) if inside else 0.0
            _print(
                0.5 * size <= wide <= size + 0.1, "adaptive3d, Helix Diameter %s" % size, wide
            )
            print("options check helix %s: %s wide" % (size, wide), flush=True)
    path = case.path("Keep Tool Down off", linking={"keep_down": False})
    other = case.path("Keep Tool Down on", linking={"keep_down": True})
    if path and other:
        _print(ups(path) > 1.5 * ups(other), "adaptive3d, Keep Tool Down", (ups(path), ups(other)))
        took = minutes(path), minutes(other)
        _print(took[1] < took[0], "adaptive3d, Keep Tool Down: quicker", took)
        print("options check keep down: %.1f min, off %.1f min" % (took[1], took[0]), flush=True)
    path = case.path("Top Height", heights={"top": {"from": "model_top", "offset": -4.0}})
    if path:
        found = levels(path)
        _print(found[0] <= 12.02, "adaptive3d, Top Height 16: the first step under it", found)
    common(case, "adaptive3d")


def check_pocket3d():
    from fission180 import manufacture_core as core

    case = Case(
        "pocket3d",
        core.make_tool("flat", 6),
        {"passes": {"multiple_depths": True, "stepdown": 3.0, "stepover": 2.0}},
        pocket=True,
        shape=tray(),
        over=0.0,
    )
    case.top = 10.0
    usual = clearing(case, "pocket3d", (84.5, 15.0, 101.0, 45.0), (82.0, 4.0))
    if usual is None:
        return
    path = case.path("Stepover 1", passes={"stepover": 1.0})
    if path:
        ratio = length(path) / length(usual)
        _print(1.5 < ratio < 2.6, "pocket3d, Stepover 1: twice as long", ratio)
    ways = {}
    for direction in ("climb", "conventional"):
        path = usual if direction == "climb" else case.path(direction, passes={"direction": direction})
        if path:
            ways[direction] = turning(path, (93.0, 30.0), 40.0)
    print("options check pocket3d turning %s" % ways, flush=True)
    _print(ways["climb"] > 6.0, "pocket3d, Climb: anticlockwise", ways)
    _print(ways.get("conventional", 0.0) < -6.0, "pocket3d, Conventional: the other way", ways)
    for ramp in ("plunge", "zigzag", "profile", "helix"):
        path = case.path("Ramp " + ramp, linking={"ramp": ramp, "ramp_angle": 3.0})
        if path:
            down = [
                s
                for s in path
                if s["kind"] == "plunge" and s["points"][-1][2] < min(9.5, s["points"][0][2] - 0.6)
            ]
            steep = max(slopes(path) or [0.0])
            if ramp == "plunge":
                _print(bool(down), "pocket3d, Ramp Type Plunge: straight down", len(down))
            else:
                _print(
                    not down and 0.0 < steep < 3.2, "pocket3d, Ramp Type " + ramp, (down[:1], steep)
                )
    path = case.path("Ramping Angle 10", linking={"ramp": "profile", "ramp_angle": 10.0})
    if path:
        steep = max(slopes(path) or [0.0])
        _print(abs(steep - 10.0) < 0.6, "pocket3d, Ramping Angle 10", steep)
    path = case.path("Keep Tool Down off", linking={"keep_down": False})
    other = case.path("Keep Tool Down on", linking={"keep_down": True})
    if path and other:
        _print(ups(path) > ups(other), "pocket3d, Keep Tool Down", (ups(path), ups(other)))
    counts = {}
    for tolerance in (0.01, 0.4):
        path = case.path("Tolerance %s" % tolerance, passes={"tolerance": tolerance})
        if path:
            counts[tolerance] = len(cut(path))
    print("options check tolerance pocket3d: %s" % counts, flush=True)
    path = case.path("Bottom Height", heights={"bottom": {"from": "selection", "offset": 2.0}})
    if path:
        low = min(p[2] for s in cut(path) for p in s["points"])
        _print(abs(low - 6.0) < 0.02, "pocket3d, Bottom Height 6: no deeper", low)
    common(case, "pocket3d")


GROUPS = (
    ("parallel", check_parallel),
    ("contour3d", check_contour3d),
    ("adaptive3d", check_adaptive3d),
    ("pocket3d", check_pocket3d),
)
